"""Owner-opted-in voice recall using the same records as text chat."""
from .conversation_history import merge_history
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
        history = merge_history(runtime._messages, runtime.memory.recent(8),
                                now=now, ttl=RECENT_TTL, limit=12)
        focus = runtime._working_memory.context(query)
        recalled = runtime._recall_memory(focus['title'] if focus else query)
        return {'history': history[-12:], 'recalled_memory': recalled, 'working_context': focus}
    except (OSError, ValueError):
        return None
    finally:
        runtime._lock.release()
