"""Read available memory without external commands or network access."""
import platform
from pathlib import Path


def available_ram_mib():
    """Return available RAM on Linux, or None when not reliably measurable."""
    if platform.system() != "Linux":
        return None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            fields = line.split()
            if len(fields) == 3 and fields[0] == "MemAvailable:" and fields[2] == "kB":
                value = int(fields[1])
                return value // 1024 if value > 0 else None
    except (OSError, ValueError):
        pass
    return None
