"""Single-flight chat admission and targeted cooperative reply cancellation."""
from functools import wraps
from threading import Lock
import re

LOCAL_CONTROL = re.compile(r"^\s*/(?:memory|style|personality|goal|vocab)(?:\s|$)",re.I)
REQUEST_ID = re.compile(r"[a-f0-9]{32}")


def valid_request_id(value):
    return isinstance(value,str) and REQUEST_ID.fullmatch(value) is not None


class ChatGate:
    def __init__(self):
        self._lock = Lock()
        self._state = Lock()
        self._id = None
        self._accepting = False
        self._cancelled = False
        self._voice = False

    def enter(self, request_id=None):
        with self._state:
            if not self._lock.acquire(blocking=False):
                return False
            self._id = request_id if valid_request_id(request_id) else None
            self._accepting = self._id is not None
            self._cancelled = False
            return True

    def enter_voice(self):
        """Reserve the same admission slot for a host-managed voice turn."""
        with self._state:
            if not self._lock.acquire(blocking=False):
                return False
            self._voice = True
            self._id = None
            self._accepting = False
            self._cancelled = False
            return True

    def leave_voice(self):
        """Never release a text-chat reservation from a voice callback."""
        with self._state:
            if not self._voice:
                return False
            self._voice = False
            self._lock.release()
            return True

    def cancel(self, request_id):
        with self._state:
            if not valid_request_id(request_id) or request_id != self._id or not self._accepting:
                return False
            self._cancelled = True
            return True

    def cancelled(self):
        with self._state:
            return self._cancelled

    def seal(self):
        """Linearise completion against cancellation before committing a reply."""
        with self._state:
            self._accepting = False
            return self._cancelled

    def leave(self):
        with self._state:
            if self._voice:
                raise RuntimeError('voice_reservation_requires_voice_release')
            self._id = None
            self._accepting = False
            self._cancelled = False
            self._lock.release()


def single_chat(method):
    @wraps(method)
    def wrapped(self, text, *args, **kwargs):
        if isinstance(text,str) and LOCAL_CONTROL.match(text):
            return method(self,text,*args,**kwargs)
        request_id = kwargs.get('request_id') if kwargs.get('owner_authorized') is True else None
        if not self._chat_gate.enter(request_id):
            return {"ok":False,"error":"chat_busy","memory_command":True,
                    "message":"Another conversation or background request is active. Finish or cancel it before sending another."}
        try:
            return method(self,text,*args,**kwargs)
        finally:
            self._chat_gate.leave()
    return wrapped


def discarded_reply():
    return {"ok":False,"error":"chat_invalidated","memory_command":True,
            "discarded_reply":True,
            "message":"This reply was discarded because conversation memory changed. Any already-started task may still have run; check its status before retrying."}


def cancelled_reply():
    return {"ok":False,"error":"chat_cancelled","memory_command":True,
            "discarded_reply":True,
            "message":"Reply stopped. An already-started task may still have run; check its status before retrying."}
