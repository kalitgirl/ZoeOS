"""Read available memory without external commands or network access."""
import platform
import subprocess
import re
from pathlib import Path


def available_ram_mib():
    """Return conservative available RAM, or None when not measurable."""
    if platform.system() == "Darwin":
        return _macos_available_ram_mib()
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


def _macos_available_ram_mib():
    """Conservative free plus speculative pages; excludes compressed memory."""
    try:
        result = subprocess.run(
            ["/usr/bin/vm_stat"], capture_output=True, text=True,
            timeout=3, check=True, shell=False,
        )
        match = re.search(r"page size of (\d+) bytes", result.stdout)
        if not match:
            return None
        pages = {}
        for line in result.stdout.splitlines():
            field = re.fullmatch(r"(Pages free|Pages speculative):\s*(\d+)\.", line.strip())
            if field:
                pages[field[1]] = int(field[2])
        if len(pages) != 2:
            return None
        return sum(pages.values()) * int(match[1]) // (1024 * 1024)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
