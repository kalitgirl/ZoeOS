"""Owner-opted-in voice recall using the same records as text chat."""
from datetime import datetime
from .conversation_memory import RECENT_TTL


def build_voice_context(runtime, query, *, owner_authorized=False):
    if owner_authorized is not True or not isinstance(query, str) or not query.strip() or len(query)>4000:
        return None
    if not runtime._lock.acquire(blocking=False):
        return None
    try:
        if runtime.memory is None or runtime.memory_model_context is not True or runtime._attachment_context_used:
            return None
        now = runtime.memory.clock()
        history = []
        for message in runtime._messages[-96:]:
            if message.attachments:
                return None
            try:
                at = datetime.fromisoformat(message.at)
                if at.tzinfo is None or not now-RECENT_TTL < at.timestamp() <= now:
                    continue
            except (ValueError, TypeError, OverflowError, OSError):
                continue
            if message.role in ('user', 'zoe', 'assistant'):
                history.append({'role': 'user' if message.role=='user' else 'assistant', 'content': message.content})
        focus = runtime._working_memory.context(query)
        recalled = runtime._recall_memory(focus['title'] if focus else query)
        return {'history': history[-12:], 'recalled_memory': recalled, 'working_context': focus}
    except (OSError, ValueError):
        return None
    finally:
        runtime._lock.release()
