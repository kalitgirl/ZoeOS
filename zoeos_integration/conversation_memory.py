"""Owner-only, local, bounded dialogue and reinforced preference memory."""
from __future__ import annotations
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
import uuid

DAY = 86400
RECENT_TTL = DAY
CANDIDATE_TTL = 7 * DAY
LONG_TTL = 180 * DAY
MAX_TURNS = 96
MAX_FACTS = 256
MAX_TEXT = 4000
SECRET = re.compile(r"(?i)\b(?:password|passcode|api[ _-]?key|access[ _-]?token|private[ _-]?key|seed phrase|recovery code|credit card|bank account|social security)\b|sk-[A-Za-z0-9_-]{12,}|-----BEGIN ")
STOP = {"the","a","an","to","i","you","we","my","is","it","of","and","in","what","did","do","about","me","that","for","remember","said","previous","conversation"}
PREFERENCE = re.compile(r"^(?:i (?:prefer|like|love|dislike|usually|always|never)\b|my (?:favourite|favorite|preferred)\b)",re.I)


def words(text):
    return set(re.findall(r"[^\W_]+",text.casefold()))-STOP


def norm(text):
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def safe(text):
    return isinstance(text,str) and 0<len(text.strip())<=MAX_TEXT and not SECRET.search(text)


def proposal(text):
    """Only owner-originated short preferences or explicit remember statements."""
    if not safe(text) or len(text)>500 or "\n" in text or "?" in text:
        return None
    text=text.strip()
    match=re.match(r"^(?:please )?remember(?: that)?\s+(.+)$",text,re.I)
    if match:
        return match[1].strip(),3
    if PREFERENCE.match(text):
        return text,2
    return None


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
            if self.path.stat().st_mode & 0o077 or self.path.stat().st_size>8_000_000:
                raise ValueError("invalid_memory_file")
            state=json.loads(self.path.read_text(encoding="utf-8"))
            if state.get("version")!=1 or not isinstance(state.get("turns"),list) or not isinstance(state.get("facts"),list):
                raise ValueError("invalid_memory_schema")
            self.state=state
        self._prune()

    def _save(self):
        fd,name=tempfile.mkstemp(prefix=".memory-",dir=self.root)
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as out:
                json.dump(self.state,out,ensure_ascii=False,allow_nan=False)
                out.flush()
                os.fsync(out.fileno())
            os.replace(name,self.path)
        finally:
            Path(name).unlink(missing_ok=True)

    def _prune(self):
        now=self.clock()
        before=(len(self.state["turns"]),len(self.state["facts"]))
        self.state["turns"]=[x for x in self.state["turns"] if x["expires"]>now][-MAX_TURNS:]
        self.state["facts"]=[x for x in self.state["facts"] if x["expires"] is None or x["expires"]>now]
        if before!=(len(self.state["turns"]),len(self.state["facts"])):
            self._save()

    def record(self,user,assistant):
        """Store a completed dialogue pair, never treat Zoe's own claims as facts."""
        if not safe(user) or not safe(assistant) or user.lstrip().startswith("/") or re.match(r'^(?:please )?(?:forget|do not remember|don.t remember)\b',user.strip(),re.I):
            return False
        with self.lock:
            self._prune()
            now=self.clock()
            turn={"id":uuid.uuid4().hex,"user":user,"assistant":assistant,"at":now,"expires":now+RECENT_TTL}
            self.state["turns"].append(turn)
            self.state["turns"]=self.state["turns"][-MAX_TURNS:]
            candidate=proposal(user)
            if candidate:
                text,importance=candidate
                key=norm(text)
                fact=next((x for x in self.state["facts"] if x["key"]==key),None)
                if fact is None:
                    if len(self.state["facts"])>=MAX_FACTS:
                        removable=[x for x in self.state["facts"] if x["tier"]!="permanent"]
                        if removable:
                            self.state["facts"].remove(min(removable,key=lambda x:(x["importance"],x["last"])))
                    if len(self.state["facts"])<MAX_FACTS:
                        fact={"id":uuid.uuid4().hex,"key":key,"text":text,"tier":"candidate","importance":importance,
                              "count":1,"days":[int(now//DAY)],"last":now,"expires":now+CANDIDATE_TTL}
                        self.state["facts"].append(fact)
                else:
                    # At most one reinforcement per ten minutes, not echo or recall.
                    if now-fact["last"]>=600:
                        fact["count"]+=1
                        fact["days"]=sorted(set(fact["days"]+[int(now//DAY)]))[-30:]
                    fact["importance"]=max(fact["importance"],importance)
                    fact["last"]=now
                if fact:
                    if fact["tier"]!="permanent":
                        if importance==3 or (fact["count"]>=3 and len(fact["days"])>=2):
                            fact["tier"]="long"
                        if (self.auto_permanent and fact["importance"]==3 and fact["count"]>=5
                                and len(fact["days"])>=3 and PREFERENCE.match(text)):
                            fact["tier"]="permanent"
                        fact["expires"]=None if fact["tier"]=="permanent" else now+(LONG_TTL if fact["tier"]=="long" else CANDIDATE_TTL)
            self._save()
            return True

    def recent(self,limit=10):
        with self.lock:
            self._prune()
            return [dict(x) for x in self.state["turns"][-max(1,min(limit,24)): ]]

    def recall(self,query,limit=6):
        with self.lock:
            self._prune()
            tokens=words(query)
            facts=[]
            for fact in self.state["facts"]:
                overlap=len(tokens & words(fact["text"]))
                if overlap:
                    facts.append((overlap,fact["importance"],fact["last"],fact))
            facts.sort(key=lambda x:x[:3],reverse=True)
            turns=[]
            for turn in self.state["turns"]:
                overlap=len(tokens & words(turn["user"]+" "+turn["assistant"]))
                if overlap:
                    turns.append((overlap,turn["at"],turn))
            turns.sort(key=lambda x:x[:2],reverse=True)
            return {"facts":[dict(x[-1]) for x in facts[:limit]],"turns":[dict(x[-1]) for x in turns[:limit]]}

    def inventory(self):
        with self.lock:
            self._prune()
            return {"turns":[dict(x) for x in self.state["turns"]],"facts":[dict(x) for x in self.state["facts"]]}

    def pin(self,memory_id):
        with self.lock:
            self._prune()
            fact=next((x for x in self.state["facts"] if x["id"]==memory_id),None)
            if fact is None:
                return False
            fact.update(tier="permanent",expires=None)
            self._save()
            return True

    def forget(self,memory_id):
        with self.lock:
            self._prune()
            fact=next((x for x in self.state["facts"] if x["id"]==memory_id),None)
            turn=next((x for x in self.state["turns"] if x["id"]==memory_id),None)
            if not fact and not turn:
                return False
            # Remove exact statement occurrences from stored dialogue and related facts.
            key=fact["key"] if fact else norm(turn["user"])
            self.state["facts"]=[x for x in self.state["facts"] if x["id"]!=memory_id and not (key and key in x["key"])]
            self.state["turns"]=[x for x in self.state["turns"] if x["id"]!=memory_id and not (key and key in norm(x["user"]+" "+x["assistant"]))]
            self._save()
            return True

    def clear(self):
        with self.lock:
            self.state={"version":1,"turns":[],"facts":[]}
            self._save()
