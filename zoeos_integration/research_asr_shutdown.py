"""Trusted application shutdown for an optional research ASR host."""
from contextlib import ExitStack


def shutdown_research(runtime):
    """Seal attachment, then detach without holding the runtime lock.

    A concurrent detach or failed cleanup is not reported as success.
    The ownership slot remains available for an explicit retry.
    """
    with runtime._lock:
        runtime._research_asr_shutdown = True
        host = getattr(runtime, '_research_asr_host', None)
    if host is None:
        return
    host.detach(owner_authorized=True)
    with runtime._lock:
        if getattr(runtime, '_research_asr_host', None) is not None:
            raise RuntimeError('research_asr_cleanup_incomplete')


def shutdown_application(runtime, *closers):
    """Attempt every registered cleanup, preserving the supplied order."""
    with ExitStack() as stack:
        for close in reversed(closers):
            stack.callback(close)
        stack.callback(shutdown_research, runtime)
