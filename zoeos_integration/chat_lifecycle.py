"""Single-flight chat admission; private local controls remain responsive."""
from functools import wraps
from threading import Lock
import re

LOCAL_CONTROL = re.compile(r"^\s*/(?:memory|style|personality|goal)(?:\s|$)",re.I)


class ChatGate:
    def __init__(self):
        self._lock = Lock()

    def enter(self):
        return self._lock.acquire(blocking=False)

    def leave(self):
        self._lock.release()


def single_chat(method):
    @wraps(method)
    def wrapped(self, text, *args, **kwargs):
        # These exact namespaces are intercepted locally by the runtime even
        # when memory is disabled. They never run a model or skill.
        if isinstance(text,str) and LOCAL_CONTROL.match(text):
            return method(self,text,*args,**kwargs)
        if not self._chat_gate.enter():
            return {"ok":False,"error":"chat_busy","memory_command":True,
                    "message":"Another chat request is still running. Wait for its result before sending another."}
        try:
            return method(self,text,*args,**kwargs)
        finally:
            self._chat_gate.leave()
    return wrapped


def discarded_reply():
    return {"ok":False,"error":"chat_invalidated","memory_command":True,
            "discarded_reply":True,
            "message":"This reply was discarded because conversation memory changed. Any already-started task may still have run; check its status before retrying."}
