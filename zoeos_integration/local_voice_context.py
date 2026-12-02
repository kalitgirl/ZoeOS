"""Explicit local voice transport admission and bounded text-only recall."""
from .cognitive_transport import LocalFallbackTransport
from .local_gguf_transport import LocalGGUFTransport


def allows(transport, history=None, attachments=None, recalled_memory=None, working_context=None):
    if attachments:
        return False
    if type(transport) is LocalFallbackTransport:
        return not (history or recalled_memory or working_context)
    if type(transport) is not LocalGGUFTransport:
        return False
    return (not history or isinstance(history, list) and len(history) <= 12
            and all(isinstance(row, dict) and set(row) <= {'role', 'content'}
                    and row.get('role') in {'user', 'assistant', 'zoe'}
                    and isinstance(row.get('content'), str) and len(row['content']) <= 4000
                    for row in history))


def recall_kwargs(runtime, session, text, *, recall=False):
    """Caller holds runtime lock and has already authorised the current turn."""
    if recall is not True or type(getattr(session, 'transport', None)) is not LocalGGUFTransport:
        return {}
    if (getattr(runtime, 'memory_model_context', False) is not True
            or getattr(runtime, '_attachment_context_used', True)):
        return {}
    from .voice_memory_context import build_voice_context
    context = build_voice_context(runtime, text, owner_authorized=True)
    if not context:
        return {}
    history = context.get('history') or []
    if not allows(session.transport, history):
        return {}
    return {key: context[key] for key in ('history', 'recalled_memory', 'working_context')
            if context.get(key)}
