"""Explicit ownership of an optional research ASR supervisor, never live routing."""
from modules.ZoeVoiceGen.voxlock_asr_admission import Admission
from .research_asr_handoff import ResearchHandoff
from .zoespeech_turn_state import State


class ResearchHost:
    def __init__(self, runtime, supervisor):
        self._runtime = runtime
        self._admission = Admission(supervisor)
        self._handoff = ResearchHandoff(runtime, self._admission)
        self._closing = False

    @classmethod
    def attach(cls, runtime, supervisor, *, owner_authorized=False):
        """Transfer supervisor ownership only on successful idle attachment."""
        if owner_authorized is not True:
            return None
        with runtime._lock:
            if (getattr(runtime, '_research_asr_shutdown', False)
                    or runtime.conversation_turn.state is not State.IDLE
                    or getattr(runtime, '_research_asr_host', None) is not None
                    or getattr(runtime, '_research_asr_handoff', None) is not None):
                return None
            host = cls(runtime, supervisor)
            runtime._research_asr_host = host
            runtime._research_asr_handoff = host._handoff
            runtime._research_asr_hook_failed = False
            return host

    def measure(self, generation, path, *, timeout=45, owner_authorized=False):
        """Measure one current listening utterance; return research metrics only."""
        if owner_authorized is not True:
            raise PermissionError('owner_required')
        r = self._runtime
        with r._lock:
            if (getattr(r, '_research_asr_host', None) is not self or self._closing
                    or getattr(r, '_research_asr_handoff', None) is not self._handoff
                    or type(generation) is not int or generation != r.conversation_turn.generation
                    or r.conversation_turn.state is not State.LISTENING):
                raise RuntimeError('research_not_current')
            binding = self._handoff.sync(owner_authorized=True)
        result = self._admission.transcribe(binding.asr_generation, path, timeout=timeout)
        with r._lock:
            if (self._closing or getattr(r, '_research_asr_host', None) is not self
                    or not self._handoff.claim(binding, result['ticket'], owner_authorized=True)):
                raise InterruptedError('stale_research_result')
            return {'turn_generation': generation, 'response': result['response'],
                    'research_only': True, 'production_ready': False}

    def detach(self, *, owner_authorized=False):
        """Disable hook, then stop owned worker without holding the runtime lock."""
        if owner_authorized is not True:
            return False
        r = self._runtime
        with r._lock:
            if getattr(r, '_research_asr_host', None) is not self or self._closing:
                return False
            self._closing = True
            if getattr(r, '_research_asr_handoff', None) is self._handoff:
                r._research_asr_handoff = None
        try:
            self._admission.close()
        except BaseException:
            with r._lock:
                self._closing = False
            raise
        with r._lock:
            r._research_asr_host = None
        return True
