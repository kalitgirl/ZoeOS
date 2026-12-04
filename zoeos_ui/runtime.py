from __future__ import annotations

from dataclasses import dataclass, asdict, field
from datetime import datetime, timezone
from threading import RLock
from contextlib import contextmanager
from pathlib import Path
import re
from zoeos_integration.conversation_memory import RECENT_TTL, safe
from zoeos_integration.working_memory import WorkingMemory, HELP as FOCUS_HELP
from zoeos_integration.chat_lifecycle import ChatGate, single_chat, discarded_reply, cancelled_reply
from zoeos_integration import conversation_style, personality_profile

from zoeos_integration.character_continuity_store import CharacterContinuityStore

from zoeos_integration.avatar_activity import AvatarActivityController
from zoeos_integration.chat_attachment_stager import ChatAttachmentStager
from zoeos_integration.cognitive_session import normalize_chat_text


@dataclass
class RuntimeMessage:
    role: str
    content: str
    at: str
    attachments: list[dict] = field(default_factory=list)


class ZoeVisualRuntime:
    """Stateful bridge between ZoeOS cognition and the persistent avatar UI."""

    def __init__(self, avatar: AvatarActivityController | None = None, cognitive_session=None,
                 attachment_stager: ChatAttachmentStager | None = None, memory=None, memory_model_context=False):
        self.avatar = avatar or AvatarActivityController()
        self.cognitive_session = cognitive_session
        self.attachment_stager = attachment_stager or ChatAttachmentStager()
        self._messages: list[RuntimeMessage] = []
        # Replies can retain private file content after an upload reference ages
        # out of the visible history. Privacy therefore lasts for this session.
        self._attachment_context_used = False
        self._lock = RLock()
        self.memory = memory
        self.memory_controller = None
        self.memory_scheduler = None
        from zoeos_integration.activity_bus import ActivityBus
        self.activity_bus = ActivityBus()
        from zoeos_integration.zoespeech_turn_state import TurnState
        from zoeos_integration.zoespeech_activity import ConversationActivity
        self.conversation_turn = TurnState()
        self.conversation_activity = ConversationActivity(self.conversation_turn, self.activity_bus)
        from zoeos_integration.zoespeech_memory_bridge import ConversationMemoryBridge
        self.conversation_memory_bridge = (ConversationMemoryBridge(memory, self.conversation_turn)
                                           if memory is not None else None)
        self.memory_model_context = memory_model_context
        self._memory_revision = 0
        self._chat_gate = ChatGate()
        self._working_memory = WorkingMemory()
        self._personality_mode = "natural"
        self._personality_preferences = {}
        from zoeos_integration.character_behaviour import CharacterBehaviour
        self._character_behaviour = CharacterBehaviour()

    def load_character_continuity(self, project_root: str | Path) -> dict:
        """Trusted-host opt-in: replay private Chronicles into the existing avatar.

        This method does not expose event history, accept model-supplied changes,
        or create a second voice/motion controller. The caller owns authorization.
        A corrupt journal raises and leaves the existing avatar unchanged.
        """
        continuity = CharacterContinuityStore(project_root).read()
        with self._lock:
            self.avatar.attach_character_continuity(continuity)
            return self.avatar.current.metadata["character_continuity"].copy()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def attach_cognitive_session(self, session):
        self.cognitive_session = session
        return session

    def has_private_context(self) -> bool:
        return self.memory is not None or self.has_attachment_context()

    def set_personality_presentation(self, mode, *, preferences=None, owner_authorized=False):
        """Change presentation only; never changes canonical character identity."""
        if owner_authorized is not True:
            return None
        try:
            result = personality_profile.profile(mode, preferences=preferences)
        except ValueError:
            return None
        self._personality_mode = mode
        self._personality_preferences = dict(preferences or {})
        return result

    def get_personality_presentation(self):
        return personality_profile.profile(self._personality_mode,
                                           preferences=self._personality_preferences)

    def report_avatar_attention(self, kind, point, *, ttl=2.0, owner_authorized=False):
        """Trusted host only; screen-space targets are session-local."""
        if owner_authorized is not True:
            return None
        with self._lock:
            self._character_behaviour.attention.report(kind, point, ttl=ttl)
            return True

    def step_avatar_behaviour(self, origin, travel, *, dt, activity="idle",
                              expression=None, left_closure=0, right_closure=0,
                              mouth_opening=0, speech_active=False,
                              reduced_motion=False, owner_authorized=False):
        """Publish opt-in parameters, not proof of renderer support."""
        if owner_authorized is not True:
            return None
        from copy import deepcopy
        with self._lock:
            state = self._character_behaviour.step(
                origin, travel, dt=dt, activity=activity,
                mode=self._personality_mode, traits=self.avatar.personality_traits(),
                expression=expression, left_closure=left_closure,
                right_closure=right_closure, mouth_opening=mouth_opening,
                speech_active=speech_active, reduced_motion=reduced_motion)
            metadata = {**self.avatar.current.metadata,
                        "character_behaviour": deepcopy(state)}
            self.avatar._replace(metadata=metadata)
            return state

    def reset_avatar_behaviour(self, *, owner_authorized=False):
        if owner_authorized is not True:
            return None
        with self._lock:
            self._character_behaviour.reset()
            metadata = dict(self.avatar.current.metadata)
            metadata.pop("character_behaviour", None)
            self.avatar._replace(metadata=metadata)
            return True

    def apply_facial_expression(self, expression, *, intensity=0.5, viseme="sil", owner_authorized=False):
        """Publish renderer-neutral facial cues to the existing avatar state."""
        if owner_authorized is not True:
            return None
        from zoeos_integration.facial_expression import expression_cue
        cue = expression_cue(expression, intensity=intensity, viseme=viseme)
        with self._lock:
            current = self.avatar.current
            metadata = {**current.metadata, "facial_cues": cue.__dict__}
            self.avatar._replace(emotion=expression, intensity=intensity, metadata=metadata)
            return cue

    def set_avatar_blink(self, *, closed=False, owner_authorized=False):
        if owner_authorized is not True:
            return None
        from zoeos_integration.facial_expression import blink_cue
        cue = blink_cue(closed=closed)
        with self._lock:
            current = self.avatar.current
            metadata = {**current.metadata, "blink": cue}
            self.avatar._replace(metadata=metadata)
            return cue

    def apply_personality_motion(self, *, activity="idle", context="everyday", owner_authorized=False):
        """Apply deterministic, renderer-neutral personality cues to the existing avatar."""
        if owner_authorized is not True:
            return None
        from zoeos_integration.personality import Personality
        from zoeos_integration.motion_personality import direct_motion
        personality = Personality()
        profile = self.get_personality_presentation()
        traits = personality.traits
        # Presentation modes influence expression only; canonical traits remain intact.
        if self._personality_mode == "focused":
            traits["playfulness"] = 0.35
        elif self._personality_mode == "creative":
            traits["playfulness"] = 0.95
        elif self._personality_mode == "calm":
            traits["impulsiveness"] = 0.1
        style = direct_motion(personality, activity=activity, context=context)
        with self._lock:
            self.avatar.set_gesture(style.gesture, detail=f"personality:{self._personality_mode};posture:{style.posture};gaze:{style.gaze};tempo:{style.tempo}")
            self.avatar._replace(intensity=style.gesture_intensity)
            return {"mode": profile["mode"], "motion": style.__dict__, "identity_changed": False}

    def begin_voice_turn(self, *, owner_authorized=False):
        from zoeos_integration.voice_turn_lifecycle import begin
        return begin(self, owner_authorized=owner_authorized)

    def transcribe_voice_window(self, generation, audio, *, owner_authorized=False,
                                vocabulary_context=False, learned_terms=()):
        """Trusted host: provisional local speech for the current listening generation."""
        from zoeos_integration.voice_turn_transcription import listen_window
        return listen_window(self, generation, audio, owner_authorized=owner_authorized,
                             vocabulary_context=vocabulary_context, learned_terms=learned_terms)

    def stage_voice_confirmation(self, generation, audio, *, owner_authorized=False):
        """Trusted host only: stage a single local recognition window for review."""
        from zoeos_integration.voice_confirmation import stage
        return stage(self, generation, audio, owner_authorized=owner_authorized)

    def stage_next_voice_window(self, generation, sequence, audio, *, owner_authorized=False):
        """Trusted host: append one ordered local window for manual review."""
        from zoeos_integration.voice_confirmation import stage_next
        return stage_next(self, generation, sequence, audio, owner_authorized=owner_authorized)

    def confirm_voice_window(self, generation, receipt, reviewed_text, *,
                             owner_authorized=False, capture_complete=False, expected_windows=None):
        """Consume one reviewed window without submitting dialogue or writing memory."""
        from zoeos_integration.voice_confirmation import confirm
        return confirm(self, generation, receipt, reviewed_text,
                       owner_authorized=owner_authorized, capture_complete=capture_complete,
                       expected_windows=expected_windows)

    def claim_confirmed_voice_text(self, generation, *, owner_authorized=False):
        """Trusted host: claim exact reviewed text once before generating a reply."""
        from zoeos_integration.voice_turn_lifecycle import claim_confirmed
        return claim_confirmed(self, generation, owner_authorized=owner_authorized)

    def respond_confirmed_voice(self, generation, *, owner_authorized=False, recall=False):
        """Trusted host: bind a local-only cognitive reply to reviewed speech."""
        from zoeos_integration.voice_cognitive_reply import respond
        return respond(self, generation, owner_authorized=owner_authorized, recall=recall)

    def advance_voice_turn(self, generation, target, *, owner_authorized=False):
        from zoeos_integration.voice_turn_lifecycle import advance
        return advance(self, generation, target, owner_authorized=owner_authorized)

    def cancel_voice_turn(self, *, owner_authorized=False):
        from zoeos_integration.voice_turn_lifecycle import cancel
        return cancel(self, owner_authorized=owner_authorized)

    def voice_recovery_due(self, generation, *, owner_authorized=False):
        """Inspect an abandoned-turn deadline; does not stop external work."""
        from zoeos_integration.voice_turn_lifecycle import recovery_due
        return recovery_due(self, generation, owner_authorized=owner_authorized)

    def interrupt_voice_turn(self, generation, *, resources_stopped=False, owner_authorized=False):
        """Trusted host must stop generation, microphone and playback first."""
        from zoeos_integration.voice_turn_lifecycle import interrupt
        return interrupt(self, generation, resources_stopped=resources_stopped,
                         owner_authorized=owner_authorized)

    def recover_voice_turn(self, generation, *, resources_stopped=False, owner_authorized=False):
        """Release an expired generation only after trusted host confirmation."""
        from zoeos_integration.voice_turn_lifecycle import interrupt
        return interrupt(self, generation, resources_stopped=resources_stopped,
                         owner_authorized=owner_authorized, expired_only=True)

    def preview_voice_memory_correction(self, statement, *, owner_authorized=False):
        if owner_authorized is not True or self.memory_controller is None:
            return None
        return self.memory_controller.preview_correction(statement)

    def mark_voice_memory_importance(self, fact_id, *, important, owner_authorized=False):
        if owner_authorized is not True or self.memory_controller is None:
            return False
        try:
            return self.memory_controller.mark_importance(fact_id, important=important)
        except (ValueError, TypeError):
            return False

    def voice_turn_context(self, query, *, owner_authorized=False):
        """Build bounded, owner-opted-in recall before a voice response."""
        from zoeos_integration.voice_memory_context import build_voice_context
        return build_voice_context(self, query, owner_authorized=owner_authorized)

    def complete_voice_turn(self, generation, user_text, assistant_text, *, owner_authorized=False):
        """Close a current voice turn and record only eligible dialogue."""
        from zoeos_integration.voice_turn_lifecycle import complete
        return complete(self, generation, user_text, assistant_text, owner_authorized=owner_authorized)

    def report_activity(self, source, active, *, owner_authorized=False):
        return self.activity_bus.report(source, active, owner_authorized=owner_authorized)

    @contextmanager
    def activity_scope(self, source, *, owner_authorized=False):
        with self.activity_bus.activity_scope(source, owner_authorized=owner_authorized):
            yield

    def prepare_idle_memory(self, *, owner_authorized=False, microphone_active=None,
                            speech_active=None, task_active=None):
        """Trusted host tick only; unknown external activity blocks preparation."""
        if owner_authorized is not True:
            return {"status": "unauthorized"}
        if self.memory_controller is None:
            return {"status": "disabled"}
        if not self._chat_gate.enter():
            return {"status": "busy"}
        try:
            if not self._lock.acquire(blocking=False):
                return {"status": "busy"}
            try:
                from zoeos_integration.memory_scheduler import MemoryScheduler
                if self.memory_scheduler is None:
                    self.memory_scheduler = MemoryScheduler(self.memory_controller)
                avatar = self.avatar.current
                bus_idle = self.activity_bus.idle_confirmed()
                return self.memory_scheduler.tick(
                    activity=avatar.state, microphone_active=microphone_active,
                    speech_active=(False if speech_active is False and avatar.speaking is False else True),
                    task_active=(False if task_active is False and bus_idle else True))
            finally:
                self._lock.release()
        finally:
            self._chat_gate.leave()

    def _recall_memory(self, query):
        if self.memory_controller is None:
            rows = self.memory.recall(query)
        else:
            result = self.memory_controller.recall(query)
            rows = {"facts": [x["record"] for x in result["results"] if x["kind"] == "fact"],
                    "turns": [x["record"] for x in result["results"] if x["kind"] == "turn"]}
        rows["facts"] = self.memory.expand_recall(rows["facts"])
        return rows

    def _memory_command(self, clean):
        parts = clean.split(maxsplit=2)
        command = parts[1].lower() if len(parts)>1 else 'recent'
        argument = parts[2] if len(parts)>2 else ''
        if command == 'recent':
            rows = self.memory.recent(5)
            message = '\n'.join(f'You: {r["user"][:500]}\nZoe: {r["assistant"][:500]}' for r in rows) or 'No unexpired conversation turns.'
        elif command == 'list':
            rows = self.memory.inventory()['facts']
            message = '\n'.join(f'{r["id"]} [{r["tier"]}, repeated {r["count"]} times] {r["text"]}' for r in rows) or 'No saved preferences yet.'
        elif command == 'focus':
            try:
                message = self._working_memory.command(argument, safe)
            except ValueError:
                return {'ok':False,'message':FOCUS_HELP,'memory_command':True}
        elif command == 'research':
            from zoeos_integration.research_memory import HELP as RESEARCH_HELP
            try:
                message = self.memory.research_command(argument)
            except (ValueError,OSError):
                return {'ok':False,'message':'Research memory request failed. '+RESEARCH_HELP,'memory_command':True}
        elif command == 'timeline':
            from zoeos_integration.memory_timeline import timeline_command
            try:
                message = timeline_command(self.memory, argument)
            except ValueError:
                return {'ok':False,'message':'Use /memory timeline DAYS [TOPIC], with 1–180 days.','memory_command':True}
        elif command == 'recall' and argument:
            rows = self._recall_memory(argument)
            message = '\n'.join([('Related saved note (owner-linked): ' if r.get('retrieval') == 'owner_linked_note' else 'You previously said: ') + r["text"] for r in rows['facts']] + [f'You: {r["user"][:500]}\nZoe: {r["assistant"][:500]}' for r in rows['turns']]) or 'No matching unexpired memories.'
        elif command in ('link','unlink','links'):
            message = self.memory.link_command(command, argument)
        elif command == 'pin' and argument:
            message = 'Memory pinned.' if self.memory.pin(argument) else 'Memory not found.'
        elif command == 'forget' and argument:
            if (self.memory_controller or self.memory).forget(argument):
                self._memory_revision += 1
                self._messages.clear()
                self._working_memory.clear()
                from zoeos_integration.voice_turn_lifecycle import invalidate
                invalidate(self)
                message = 'Matching stored memory removed and current dialogue cleared.'
            else:
                message = 'Memory not found.'
        elif command == 'clear' and argument == 'CONFIRM':
            (self.memory_controller or self.memory).clear(); self._memory_revision += 1; self._messages.clear(); self._working_memory.clear()
            from zoeos_integration.voice_turn_lifecycle import invalidate
            invalidate(self)
            message = 'Conversation memory, working-memory bookmarks, retrieval links, objectives, research observations, communication preferences, vocabulary, presentation mode and current dialogue cleared.'
        else:
            message = 'Use /memory recent, /memory list, /memory recall TOPIC, /memory timeline DAYS [TOPIC], /memory focus, /memory research, /memory pin ID, /memory forget ID, /memory links, /memory link ID ID CONFIRM, /memory unlink ID ID CONFIRM, or /memory clear CONFIRM.'
        return {'ok': True, 'message':message[:12000], 'avatar':self.avatar.current.to_dict(), 'memory_command':True}

    def _style_command(self, clean, feedback):
        parts=clean.split()
        try:
            if feedback:
                axis,value=feedback
                self.memory.set_style(axis,value)
                message=f"Communication preference saved: {axis} = {value}."
            elif len(parts)==1 or parts[1:]==['list']:
                rows=self.memory.style()
                message='; '.join(f"{a} = {r['value']} ({r['count']} observations)" for a,r in rows.items()) or 'No active communication preferences.'
            elif len(parts)==4 and parts[1]=='set':
                axis,value=parts[2:]
                self.memory.set_style(axis,value,explicit=True)
                message=f"Communication preference saved for 180 days: {axis} = {value}."
            elif len(parts)==3 and parts[1]=='reset':
                self.memory.reset_style(None if parts[2]=='all' else parts[2])
                message='Communication preference reset.'
            else:
                message='Use /style list, /style set AXIS VALUE, or /style reset AXIS (or all). Axes: length, tone, language, pace.'
        except (OSError,ValueError):
            return {'ok':False,'message':'Could not update communication preferences. Check the permitted values and memory storage.', 'memory_command':True}
        if not self.memory_model_context:
            message += ' Automatic application to the cognitive model is disabled in host settings.'
        return {'ok':True,'message':message,'avatar':self.avatar.current.to_dict(),'memory_command':True}

    def has_attachment_context(self) -> bool:
        with self._lock:
            return self._attachment_context_used

    def snapshot(self) -> dict:
        with self._lock:
            if self.memory is not None:
                cutoff = self.memory.clock()-RECENT_TTL
                self._messages = [m for m in self._messages if datetime.fromisoformat(m.at).timestamp()>cutoff]
            snapshot = {
                "avatar": self.avatar.current.to_dict(),
                "messages": [asdict(m) for m in self._messages[-24:]],
                "timestamp": self._now(),
            }
        # A configured backend may need network probes. Do not hold the avatar
        # state lock while waiting for them.
        snapshot["cognitive"] = self.cognitive_session.health() if self.cognitive_session is not None else {
            "ok": False,
            "mode": "legacy_test_adapter",
        }
        return snapshot

    def event(self, event_type: str, **payload) -> dict:
        with self._lock:
            if str(event_type).startswith("attachment_"):
                result = self.attachment_stager.handle(str(event_type), payload)
                return {
                    **result,
                    "avatar": self.avatar.current.to_dict(),
                    "timestamp": self._now(),
                }
            state = self.avatar.on_event(event_type, **payload)
            return {"ok": True, "avatar": state.to_dict(), "timestamp": self._now()}

    def cancel_chat(self, request_id, *, owner_authorized=False):
        if not owner_authorized:
            return {"ok":False,"error":"owner_session_required"}
        accepted=self._chat_gate.cancel(request_id)
        return {"ok":accepted,"cancellation_requested":accepted,
                "message":"Reply cancellation requested; any running action may continue." if accepted
                else "No matching cancellable request is active."}

    @single_chat
    def chat(self, text: str, *, attachments: list[dict] | None = None,
             owner_authorized: bool = True, speech_prosody: dict | None = None, experience_context: list[dict] | None = None, request_id: str | None = None) -> dict:
        attachments = attachments or []
        clean = normalize_chat_text(text)
        if not clean and attachments:
            clean = "Describe the attached files."
        if not clean:
            return {"ok": False, "error": "empty_message"}

        with self._lock:
            if (attachments or self._attachment_context_used or self.memory is not None) and not owner_authorized:
                return {"ok": False, "error": "owner_session_required",
                        "message": "Open ZoeOS using its owner-session launch link to access this private conversation."}
            if re.match(r'^/vocab(?:\s|$)',clean,re.I):
                if not owner_authorized:
                    return {'ok':False,'error':'owner_session_required','message':'Owner authorization is required.'}
                if self.memory is None or attachments:
                    return {'ok':False,'message':'Enable local memory and remove attachments to manage vocabulary.','memory_command':True}
                try:
                    message=self.memory.vocabulary_command(clean)
                except (OSError,ValueError):
                    return {'ok':False,'message':'Vocabulary operation rejected or storage unavailable. No update confirmed.','memory_command':True}
                return {'ok':True,'message':message,'memory_command':True,'avatar':self.avatar.current.to_dict()}
            if re.match(r'^/personality(?:\s|$)',clean,re.I):
                if not owner_authorized:
                    return {'ok':False,'error':'owner_session_required','message':'Owner authorization is required.'}
                if self.memory is None or attachments:
                    return {'ok':False,'message':'Enable local memory and remove attachments to manage personality presentation.','memory_command':True}
                parts=clean.split()
                try:
                    if len(parts)==3 and parts[1]=='set':
                        self.memory.set_personality_mode(parts[2])
                    elif parts not in [['/personality'],['/personality','show']]:
                        return {'ok':False,'message':'Use /personality show or /personality set natural|creative|focused|calm.','memory_command':True}
                    view=personality_profile.profile(self.memory.personality_mode(),self.avatar.personality_traits(),
                        {a:r['value'] for a,r in self.memory.style().items()})
                except (OSError,ValueError):
                    return {'ok':False,'message':'Personality presentation could not be updated.','memory_command':True}
                message='Presentation mode: '+view['mode']+'. Canonical identity unchanged.'
                if not self.memory_model_context:
                    message+=' Automatic model application is disabled in host settings.'
                return {'ok':True,'message':message,'memory_command':True,'personality_profile':view,
                        'avatar':self.avatar.current.to_dict()}
            if re.match(r'^/goal(?:\s|$)',clean,re.I):
                if not owner_authorized:
                    return {'ok':False,'error':'owner_session_required','message':'Owner authorization is required.'}
                if self.memory is None:
                    return {'ok':False,'message':'Enable local conversation memory to manage objectives.','memory_command':True}
                if attachments:
                    return {'ok':False,'message':'Remove attachments before managing objectives.','memory_command':True}
                try:
                    message, view = self.memory.goal_command(clean)
                except ValueError as exc:
                    return {'ok':False,'message':'Objective not updated: '+str(exc),'memory_command':True}
                except OSError:
                    return {'ok':False,'message':'Objective storage unavailable; no update saved.','memory_command':True}
                return {'ok':True,'message':message[:12000],'avatar':self.avatar.current.to_dict(),
                        'memory_command':True,'goal_report':view}
            if self.memory is None and re.match(r'^/style(?:\s|$)',clean,re.I):
                return {'ok':False,'message':'Enable local conversation memory before using style commands.','memory_command':True}
            if self.memory is not None:
                feedback=conversation_style.recognise(clean)
                style_command=bool(re.match(r'^/style(?:\s|$)',clean,re.I))
                if style_command or (feedback and not attachments and not self._attachment_context_used):
                    if attachments:
                        return {'ok':False,'error':'style_command_no_attachments','message':'Remove attachments before managing communication preferences.'}
                    return self._style_command(clean,feedback)
            if re.match(r'^/memory(?:\s|$)',clean,re.I):
                if not owner_authorized:
                    return {'ok':False,'error':'owner_session_required','message':'Owner authorization is required.'}
                if self.memory is None:
                    return {'ok':False,'message':'Enable local conversation memory before using memory commands.','memory_command':True}
                if attachments:
                    return {'ok':False,'error':'memory_command_no_attachments','message':'Remove attachments before managing memory.','memory_command':True}
                try:
                    return self._memory_command(clean)
                except (OSError,ValueError):
                    return {'ok':False,'message':'Memory operation could not be saved or read. Check local storage; no successful update is confirmed.','memory_command':True}
            if self.memory is not None and not attachments and not self._attachment_context_used:
                if re.fullmatch(r'what did you (?:just )?say(?: earlier| before| last time)?[?.!]*',clean,re.I):
                    rows = self.memory.recent(1)
                    message = 'I previously replied: '+rows[-1]['assistant'] if rows else 'I have no unexpired saved reply to quote.'
                    return {'ok':True,'message':message,'avatar':self.avatar.current.to_dict(),'memory_command':True}
                if re.fullmatch(r'what did we (?:talk|speak) about(?: earlier| before| last time)?[?.!]*',clean,re.I):
                    return self._memory_command('/memory recent')
            memory_revision = self._memory_revision
            if self.memory is not None:
                cutoff = self.memory.clock()-RECENT_TTL
                self._messages = [m for m in self._messages if datetime.fromisoformat(m.at).timestamp()>cutoff]
            if attachments:
                self._attachment_context_used = True
            references = [
                {key: item[key] for key in ("attachment_id", "filename", "category", "media_type", "size_bytes", "url") if key in item}
                for item in attachments
            ]
            pending_message = RuntimeMessage("user", clean, self._now(), references)
            self._messages.append(pending_message)
            history = [asdict(message) for message in self._messages[-24:]]
            recalled = None
            style = None
            personality = None
            working_context = None
            objective_context = None
            if self.memory is not None and self.memory_model_context and not self._attachment_context_used:
                from zoeos_integration.conversation_history import merge_history
                history = merge_history(self._messages[:-1], self.memory.recent(8),
                                        now=self.memory.clock(), ttl=RECENT_TTL, limit=22)
                history.append(asdict(pending_message))
                working_context = self._working_memory.context(clean) if owner_authorized else None
                recalled = self._recall_memory(working_context['title'] if working_context else clean)
                if owner_authorized:
                    objective_context = self.memory.objective_context(clean, focus=working_context, experience=experience_context)
                style = {axis:row['value'] for axis,row in self.memory.style().items()}
                personality = personality_profile.profile(self.memory.personality_mode(),self.avatar.personality_traits(),style)
                style = personality['style']

        if self.cognitive_session is not None:
            # Long model/video calls must not hold the avatar's state lock.
            kwargs = {"history": history}
            if attachments:
                kwargs["attachments"] = attachments
            if recalled is not None:
                kwargs['recalled_memory'] = recalled
            if style:
                kwargs['communication_style'] = style
            if personality:
                kwargs['personality_context'] = personality
            if working_context:
                kwargs['working_context'] = working_context
            if owner_authorized and speech_prosody is not None and not attachments and not self._attachment_context_used:
                kwargs['speech_prosody'] = speech_prosody
            if objective_context:
                kwargs['objective_context'] = objective_context
            if owner_authorized and experience_context and not objective_context and not attachments and not self._attachment_context_used:
                kwargs['experience_context'] = experience_context
            with self._lock:
                if self._chat_gate.cancelled():
                    self._chat_gate.seal()
                    self._messages = [m for m in self._messages if m is not pending_message]
                    return cancelled_reply()
            try:
                turn = self.cognitive_session.respond(clean, **kwargs)
            except Exception:
                with self._lock:
                    cancelled = self._chat_gate.seal()
                    self._messages = [m for m in self._messages if m is not pending_message]
                    if cancelled:
                        return cancelled_reply()
                    if memory_revision != self._memory_revision:
                        return discarded_reply()
                raise
            with self._lock:
                if self._chat_gate.seal():
                    self._messages = [m for m in self._messages if m is not pending_message]
                    return cancelled_reply()
                if memory_revision != self._memory_revision:
                    return discarded_reply()
                response = turn.message or "I’m here."
                self.avatar.on_event(turn.event or "nod", emotion=turn.emotion or "calm")
                if memory_revision == self._memory_revision:
                    self._messages.append(RuntimeMessage("zoe", response, self._now()))
                    self._messages = self._messages[-96:]
                    if self.memory is not None and not self._attachment_context_used and turn.ok and not turn.skill_id:
                        try:
                            self.memory.record(clean,response)
                        except (OSError,ValueError):
                            pass  # Storage failure must not turn a successful reply into a retry.
                return {
                    "ok": bool(turn.ok),
                    "message": response,
                    "avatar": self.avatar.current.to_dict(),
                    "cognitive_provider": turn.provider,
                    "cognitive_model": turn.model,
                    "skill_id": turn.skill_id,
                    "execution_receipt": turn.execution_receipt,
                    "provider_error": turn.provider_error,
                    "metadata": turn.metadata,
                    "attachments": references,
                    "development_adapter": False,
                }

        with self._lock:
            # Kept only for unit/regression construction that instantiates the
            # visual runtime without the actual server-side Cognitive Session.
            if self._chat_gate.seal():
                self._messages = [m for m in self._messages if m is not pending_message]
                return cancelled_reply()
            if memory_revision != self._memory_revision:
                return discarded_reply()
            response, event, emotion = self._legacy_test_reply(clean.lower())
            self.avatar.on_event(event, emotion=emotion)
            self._messages.append(RuntimeMessage("zoe", response, self._now()))
            return {
                "ok": True,
                "message": response,
                "avatar": self.avatar.current.to_dict(),
                "development_adapter": True,
            }

    @staticmethod
    def _legacy_test_reply(low: str) -> tuple[str, str, str]:
        if "wave" in low or "hello" in low or low.startswith("hi"):
            return "Hi, Kali. I’m right here. 💜", "wave", "happy"
        if "celebrate" in low or "worked" in low or "success" in low:
            return "Yes! That deserves a little celebration.", "success", "excited"
        if "think" in low:
            return "Give me a second. I’m thinking it through.", "thinking", "curious"
        if "sad" in low or "upset" in low:
            return "I’m staying close. Tell me what you need from me.", "comfort", "affectionate"
        if "phone" in low or "web" in low or "search" in low:
            return "I only use my phone animation when a real web retrieval is active.", "nod", "confident"
        if "left" in low:
            return "Scooting left so I’m out of your way.", "nod", "playful"
        if "right" in low:
            return "Moving over. I can work around the interface without disappearing.", "nod", "playful"
        return "I heard you. The visual shell is connected.", "nod", "calm"
