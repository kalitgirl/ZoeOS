"""Process-scoped research timing helpers; not live microphone measurements."""
import sys


def peak_rss_bytes():
    """Peak RSS for this process only; Linux reports KiB, macOS bytes."""
    if sys.platform not in ('linux', 'darwin'):
        return None
    import resource
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(value * (1024 if sys.platform == 'linux' else 1)) if value > 0 else None
