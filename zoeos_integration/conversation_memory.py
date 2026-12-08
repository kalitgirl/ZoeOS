"""Owner-only, local, bounded dialogue and reinforced preference memory."""
from __future__ import annotations
import json
import math
import stat
from copy import deepcopy
import os
from pathlib import Path
import re
import tempfile
import threading
import time
import uuid
from .memory_salience import classify, salience
from . import conversation_style, goal_memory, personality_profile, vocabulary_memory, memory_links

DAY = 86400
RECENT_TTL = DAY
CANDIDATE_TTL = 7 * DAY
CONTEXT_TTL = 30 * DAY
LONG_TTL = 180 * DAY
MAX_TURNS = 96
MAX_FACTS = 256
MAX_TEXT = 4000
MAX_FILE_BYTES = 8_000_000
SECRET = re.compile(r"(?i)\b(?:password|passcode|api[ _-]?key|access[ _-]?token|private[ _-]?key|seed phrase|recovery code|credit card|bank account|social security)\b|sk-[A-Za-z0-9_-]{12,}|-----BEGIN ")
STOP = {"the","a","an","to","i","you","we","my","is","it","of","and","in","what","did","do","about","me","that","for","remember","said","previous","conversation"}
PREFERENCE = re.compile(r"^(?:i (?:prefer|like|love|dislike|usually|always|never)\b|my (?:favourite|favorite|preferred)\b)",re.I)


ALIASES = {"colour":"color","favourite":"favorite","preferred":"prefer","prefers":"prefer",
           "preferences":"prefer","colours":"color","colors":"color"}
SLOTS = {"color","language","nickname","music genre","drink"}

def words(text):
    return {ALIASES.get(w,w) for w in re.findall(r"[^\W_]+",text.casefold())}-STOP

# Small, deliberately conservative retrieval-only vocabulary.
RECALL_GROUPS = (
    {"goal", "objective", "aim"},
    {"colour", "color"},
    {"music", "song", "track"},
    {"programming", "coding"},
    {"intention", "plan"},
)

def recall_score(query_tokens, candidate_tokens):
    direct = len(query_tokens & candidate_tokens)
    related = sum(1 for group in RECALL_GROUPS
                  if query_tokens & group and candidate_tokens & group
                  and not (query_tokens & candidate_tokens & group))
    return direct, related

def association(text):
    """Only resolve unambiguous, explicitly single-valued preference slots."""
    value = norm(text)
    match = re.fullmatch(r"my (?:favourite|favorite|preferred) (color|colour|language|nickname|music genre|drink) (?:is|has changed to) (.+)", value)
    if not match:
        return None
    slot = ALIASES.get(match[1],match[1])
    answer = match[2]
    if slot not in SLOTS or len(answer.split()) > 8 or re.search(r"\b(?:or|and|not|maybe|sometimes|if|except|instead)\b",answer):
        return None
    return slot,answer

def fact_key(text):
    slot = association(text)
    return "slot:"+slot[0]+":"+slot[1] if slot else norm(text)


def norm(text):
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def safe(text):
    return isinstance(text,str) and 0<len(text.strip())<=MAX_TEXT and not SECRET.search(text)


def proposal(text):
    """Only owner-originated short preferences or explicit remember statements."""
    if not safe(text) or len(text)>500 or "\n" in text or "?" in text:
        return None
    text=text.strip()
    # Corrections are explicit; ambiguous preferences remain distinct.
    text=re.sub(r"^(?:actually|correction)\s*[:,]?\s+", "", text, flags=re.I)
    match=re.match(r"^(?:please )?remember(?: that)?\s+(.+)$",text,re.I)
    if match:
        return match[1].strip(),3
    if PREFERENCE.match(text):
        return text,2
    if classify(text):
        return text,2
    return None


def _unique_keys(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError("duplicate_memory_key")
        result[key]=value
    return result


def _reject_constant(value):
    raise ValueError("nonfinite_memory_number")


def _finite(value):
    return type(value) in (int,float) and math.isfinite(value)


def _stored_text(value,limit=MAX_TEXT):
    return isinstance(value,str) and 0<len(value.strip())<=limit


def _validate_state(state):
    """Reject malformed core records before pruning or rewriting a saved file."""
    if (not isinstance(state,dict) or type(state.get("version")) is not int
            or state["version"]!=1 or not isinstance(state.get("turns"),list)
            or not isinstance(state.get("facts"),list)
            or len(state["turns"])>MAX_TURNS or len(state["facts"])>MAX_FACTS):
        raise ValueError("invalid_memory_schema")
    ids=set()
    for row in state["turns"]+state["facts"]:
        if not isinstance(row,dict):
            raise ValueError("invalid_memory_record")
        key=row.get("id")
        if not isinstance(key,str) or not re.fullmatch(r"[0-9a-f]{32}",key) or key in ids:
            raise ValueError("invalid_or_duplicate_memory_id")
        ids.add(key)
    for row in state["turns"]:
        if (not _stored_text(row.get("user")) or not _stored_text(row.get("assistant"))
                or not _finite(row.get("at")) or not _finite(row.get("expires"))
                or row["expires"]<row["at"]):
            raise ValueError("invalid_memory_turn")
    for row in state["facts"]:
        tier=row.get("tier")
        expires=row.get("expires")
        if (not _stored_text(row.get("text"),500) or not isinstance(row.get("key"),str)
                or len(row["key"])>1000 or tier not in ("candidate","long","permanent")
                or type(row.get("importance")) is not int or row["importance"] not in (2,3)
                or type(row.get("count")) is not int or row["count"]<1
                or not _finite(row.get("last"))
                or not _finite(row.get("last_counted",row["last"]))
                or "expires" not in row or (tier=="permanent" and expires is not None)
                or (tier!="permanent" and (not _finite(expires) or expires<row["last"]))
                or not isinstance(row.get("days"),list) or not 1<=len(row["days"])<=30
                or any(type(day) is not int for day in row["days"])):
            raise ValueError("invalid_memory_fact")
        if "salience" in row:
            score=row["salience"].get("score") if isinstance(row["salience"],dict) else None
            if not _finite(score) or not 0<=score<=100:
                raise ValueError("invalid_memory_salience")
    goal_memory.validate(state.get("goals",{}))
    vocabulary_memory.validate(state.get("vocabulary",{}))
    memory_links.validate(state.get("links",[]))
    from . import research_memory
    research_memory.validate(state.get("research",[]),safe)
    from . import experiment_history
    experiment_history.validate(state.get("experiments",[]))


class Memory:
    def __init__(self, root, *, clock=time.time, auto_permanent=False):
        self.root=Path(root).expanduser().resolve()
        self.clock=clock
        self.auto_permanent=auto_permanent
        self.lock=threading.RLock()
        if any((p/".git").exists() for p in (self.root,*self.root.parents)):
            raise ValueError("memory_outside_git_required")
        self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        if self.root.stat().st_mode & 0o077:
            raise ValueError("private_memory_directory_required")
        self.path=self.root/"conversation_memory.json"
        if self.path.is_symlink():
            raise ValueError("invalid_memory_path")
        self.state={"version":1,"turns":[],"facts":[]}
        if self.path.exists():
            meta=self.path.stat()
            if not stat.S_ISREG(meta.st_mode) or meta.st_mode & 0o077 or meta.st_size>MAX_FILE_BYTES:
                raise ValueError("invalid_memory_file")
            with self.path.open("rb") as handle:
                raw=handle.read(MAX_FILE_BYTES+1)
            if len(raw)>MAX_FILE_BYTES:
                raise ValueError("invalid_memory_file")
            try:
                state=json.loads(raw.decode("utf-8"),object_pairs_hook=_unique_keys,parse_constant=_reject_constant)
                _validate_state(state)
            except (OverflowError,RecursionError) as exc:
                raise ValueError("invalid_memory_numeric_or_nesting_limit") from exc
            self.state=state
        self._prune()

    def _save(self):
        data=json.dumps(self.state,ensure_ascii=False,allow_nan=False).encode("utf-8")
        if len(data)>MAX_FILE_BYTES:
            raise ValueError("memory_file_limit_exceeded")
        fd,name=tempfile.mkstemp(prefix=".memory-",dir=self.root)
        try:
            with os.fdopen(fd,"wb") as out:
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
            os.replace(name,self.path)
        finally:
            Path(name).unlink(missing_ok=True)

    def _save_or_restore(self, previous):
        try:
            self._save()
        except (OSError, ValueError):
            self.state = previous
            raise

    def _prune(self):
        previous = self.state.copy()
        now=self.clock()
        before=(len(self.state["turns"]),len(self.state["facts"]))
        old_vocabulary=self.state.get('vocabulary',{})
        self.state['vocabulary']=vocabulary_memory.active(old_vocabulary,now)
        old_style=self.state.get('style',{})
        self.state['style']=conversation_style.active(old_style,now)
        self.state["turns"]=[x for x in self.state["turns"] if x["expires"]>now][-MAX_TURNS:]
        self.state["facts"]=[x for x in self.state["facts"] if x["expires"] is None or x["expires"]>now]
        from . import research_memory
        old_research=self.state.get('research',[])
        self.state['research']=research_memory.active(old_research,now,safe)
        from . import experiment_history
        old_experiments=self.state.get('experiments',[])
        self.state['experiments']=experiment_history.active(old_experiments,now)
        old_links=self.state.get('links',[])
        self.state['links']=memory_links.active(old_links,self.state['facts'])
        if before!=(len(self.state["turns"]),len(self.state["facts"])) or old_style!=self.state['style'] or old_vocabulary!=self.state['vocabulary'] or old_links!=self.state['links'] or old_research!=self.state['research'] or old_experiments!=self.state['experiments']:
            self._save_or_restore(previous)

    def record(self,user,assistant):
        """Store a completed dialogue pair, never treat Zoe's own claims as facts."""
        if not safe(user) or not safe(assistant) or user.lstrip().startswith("/") or re.match(r'^(?:please )?(?:forget|do not remember|don.t remember)\b',user.strip(),re.I):
            return False
        with self.lock:
            self._prune()
            previous=deepcopy(self.state)
            now=self.clock()
            turn={"id":uuid.uuid4().hex,"user":user,"assistant":assistant,"at":now,"expires":now+RECENT_TTL}
            self.state["turns"].append(turn)
            self.state["turns"]=self.state["turns"][-MAX_TURNS:]
            candidate=proposal(user)
            if candidate:
                text,importance=candidate
                key=fact_key(text)
                slot=association(text)
                if slot:
                    # A new value supersedes an old value, even if pinned.
                    # Historical dialogue is retained only until its own expiry.
                    self.state["facts"]=[x for x in self.state["facts"]
                        if not (association(x["text"]) and association(x["text"])[0]==slot[0]
                                and fact_key(x["text"])!=key)]
                matches=[x for x in self.state["facts"] if fact_key(x["text"])==key]
                fact=max(matches,key=lambda x:(x["tier"]=="permanent",x["importance"],x["count"],x["last"]),default=None)
                if fact:
                    # Migrate equivalent v1 keys without summing old counts.
                    self.state["facts"]=[x for x in self.state["facts"] if x is fact or x not in matches]
                    fact["key"]=key
                if fact is None:
                    if len(self.state["facts"])>=MAX_FACTS:
                        removable=[x for x in self.state["facts"] if x["tier"]!="permanent"]
                        if removable:
                            self.state["facts"].remove(min(removable,key=lambda x:(x["importance"],x["last"])))
                    if len(self.state["facts"])<MAX_FACTS:
                        fact={"id":uuid.uuid4().hex,"key":key,"text":text,"tier":"candidate","importance":importance,
                              "count":1,"days":[int(now//DAY)],"last":now,"last_counted":now,"expires":now+CANDIDATE_TTL}
                        self.state["facts"].append(fact)
                else:
                    # At most one reinforcement per ten minutes, not echo or recall.
                    if now-fact.get("last_counted",fact["last"])>=600:
                        fact["count"]+=1
                        fact["last_counted"]=now
                        fact["days"]=sorted(set(fact["days"]+[int(now//DAY)]))[-30:]
                    fact["importance"]=max(fact["importance"],importance)
                    fact["last"]=now
                    fact["text"]=text
                if fact:
                    context=classify(text)
                    fact["salience"]=salience(text,fact["importance"],fact["count"],fact["days"])
                    if fact["tier"]!="permanent":
                        if (importance==3 or (fact["count"]>=3 and len(fact["days"])>=2)
                                or (context and fact["salience"]["score"]>=75 and fact["count"]>=2 and len(fact["days"])>=2)):
                            fact["tier"]="long"
                        if (self.auto_permanent and fact["importance"]==3 and fact["count"]>=5
                                and len(fact["days"])>=3 and PREFERENCE.match(text)):
                            fact["tier"]="permanent"
                        fact["expires"]=None if fact["tier"]=="permanent" else now+(LONG_TTL if fact["tier"]=="long" else CONTEXT_TTL if context else CANDIDATE_TTL)
            self.state['links']=memory_links.active(self.state.get('links',[]),self.state['facts'])
            self._save_or_restore(previous)
            return True

    def link_command(self, action, argument):
        with self.lock:
            self._prune()
            old=self.state.get('links',[])
            new,message=memory_links.command(old,self.state['facts'],action,argument)
            if new!=old:
                previous=self.state.copy()
                self.state['links']=new
                self._save_or_restore(previous)
            return message

    def expand_recall(self, facts, *, limit=6):
        with self.lock:
            self._prune()
            return memory_links.expand(self.state.get('links',[]),self.state['facts'],facts,limit=limit)

    def vocabulary_command(self, text):
        with self.lock:
            old=self.state.get("vocabulary",{})
            new,message=vocabulary_memory.command(old,text,self.clock(),safe)
            if new!=old:
                previous=self.state.copy()
                self.state["vocabulary"]=new
                self._save_or_restore(previous)
            return message

    def speech_vocabulary(self):
        with self.lock:
            self._prune()
            return [term for term in vocabulary_memory.confirmed_terms(self.state.get("vocabulary",{}),self.clock()) if safe(term)]

    def record_experiment(self, protocol_raw, baseline_raw, candidate_raw, *, expected_protocol_sha256):
        from . import experiment_history
        with self.lock:
            self._prune()
            old=self.state.get('experiments',[])
            new,view=experiment_history.record(old,self.clock(),protocol_raw,baseline_raw,candidate_raw,
                                               expected_protocol_sha256=expected_protocol_sha256)
            if new!=old:
                previous=self.state.copy()
                self.state['experiments']=new
                self._save_or_restore(previous)
            return view

    def experiment_report(self, **filters):
        from . import experiment_history
        with self.lock:
            self._prune()
            return experiment_history.report(self.state.get('experiments',[]),self.clock(),**filters)

    def research_command(self, argument):
        from . import research_memory
        with self.lock:
            self._prune()
            old=self.state.get('research',[])
            new,message=research_memory.command(old,argument,self.clock(),safe)
            if new!=old:
                previous=self.state.copy()
                self.state['research']=new
                self._save_or_restore(previous)
            return message

    def research_report(self, claim=None):
        from . import research_memory
        with self.lock:
            self._prune()
            return research_memory.report(self.state.get('research',[]),self.clock(),safe,claim)

    def objective_context(self, query, *, focus=None, experience=None):
        from .contextual_reasoning import select
        with self.lock:
            return select(self.state.get("goals",{}), query, focus, experience)

    def goal_command(self, text):
        with self.lock:
            old = self.state.get("goals", {})
            new, message, view = goal_memory.command(old, text, self.clock(), safe)
            if new != old:
                had_goals = "goals" in self.state
                self.state["goals"] = new
                try:
                    self._save()
                except (OSError, ValueError):
                    if had_goals:
                        self.state["goals"] = old
                    else:
                        self.state.pop("goals", None)
                    raise
            return message, view

    def personality_mode(self):
        with self.lock:
            mode=self.state.get("personality_mode","natural")
            return mode if isinstance(mode,str) and mode in personality_profile.MODES else "natural"

    def set_personality_mode(self, mode):
        if not isinstance(mode,str) or mode not in personality_profile.MODES:
            raise ValueError("invalid_personality_mode")
        with self.lock:
            old=self.state.get("personality_mode")
            self.state["personality_mode"]=mode
            try:
                self._save()
            except (OSError,ValueError):
                if old is None:
                    self.state.pop("personality_mode",None)
                else:
                    self.state["personality_mode"]=old
                raise

    def style(self):
        with self.lock:
            self._prune()
            return deepcopy(self.state.get('style',{}))

    def set_style(self,axis,value,*,explicit=False):
        with self.lock:
            self._prune()
            previous=self.state.copy()
            self.state['style']=conversation_style.observe(self.state.get('style',{}),axis,value,self.clock(),explicit=explicit)
            self._save_or_restore(previous)

    def reset_style(self,axis=None):
        if axis is not None and axis not in conversation_style.VALUES:
            raise ValueError('invalid_style_axis')
        with self.lock:
            self._prune()
            previous=self.state.copy()
            style=dict(self.state.get('style',{}))
            if axis is None:
                style={}
            else:
                style.pop(axis,None)
            self.state['style']=style
            self._save_or_restore(previous)

    def recent(self,limit=10):
        with self.lock:
            self._prune()
            return deepcopy(self.state["turns"][-max(1,min(limit,24)): ])

    def recall(self,query,limit=6):
        with self.lock:
            self._prune()
            tokens=words(query)
            facts=[]
            for fact in self.state["facts"]:
                overlap=recall_score(tokens, words(fact["text"]))
                if any(overlap):
                    facts.append((overlap,fact.get("salience",{}).get("score",fact["importance"]*20),fact["last"],fact))
            facts.sort(key=lambda x:x[:3],reverse=True)
            turns=[]
            for turn in self.state["turns"]:
                overlap=recall_score(tokens, words(turn["user"]+" "+turn["assistant"]))
                if any(overlap):
                    turns.append((overlap,turn["at"],turn))
            turns.sort(key=lambda x:x[:2],reverse=True)
            limit=max(1,min(limit,24))
            return deepcopy({"facts":[x[-1] for x in facts[:limit]],"turns":[x[-1] for x in turns[:limit]]})

    def inventory(self):
        with self.lock:
            self._prune()
            return deepcopy({"turns":self.state["turns"],"facts":self.state["facts"]})

    def pin(self,memory_id):
        with self.lock:
            self._prune()
            fact=next((x for x in self.state["facts"] if x["id"]==memory_id),None)
            if fact is None:
                return False
            previous=deepcopy(self.state)
            fact.update(tier="permanent",expires=None)
            self._save_or_restore(previous)
            return True

    def forget(self,memory_id):
        with self.lock:
            self._prune()
            fact=next((x for x in self.state["facts"] if x["id"]==memory_id),None)
            turn=next((x for x in self.state["turns"] if x["id"]==memory_id),None)
            if not fact and not turn:
                return False
            # Remove exact statement occurrences from stored dialogue and related facts.
            previous=self.state.copy()
            source=fact["text"] if fact else turn["user"]
            proposed=proposal(source)
            key=fact_key(proposed[0] if proposed else source)
            literal=norm(source)
            def related(text):
                p=proposal(text)
                return bool((literal and literal in norm(text)) or (p and fact_key(p[0])==key))
            self.state["facts"]=[x for x in self.state["facts"] if x["id"]!=memory_id and fact_key(x["text"])!=key and not related(x["text"])]
            self.state["turns"]=[x for x in self.state["turns"] if x["id"]!=memory_id and not related(x["user"]) and not related(x["assistant"])]
            self.state['links']=memory_links.active(self.state.get('links',[]),self.state['facts'])
            self._save_or_restore(previous)
            return True

    def clear(self):
        with self.lock:
            previous=self.state
            self.state={"version":1,"turns":[],"facts":[]}
            self._save_or_restore(previous)
