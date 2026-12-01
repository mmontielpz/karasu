"""Which processes still belong to a finished run. Linux only.

A second look that does not rely on how the run was started: it ignores parents, groups and
sessions, and finds any process whose arguments, working directory or mounts name the run's
own, uniquely named directory. A confined process keeps that mount even if it detached.
"""

import os
from contextlib import suppress
from pathlib import Path

PROC = Path("/proc")


def residents(marker: str) -> set[int]:
    wanted = marker.encode()
    found = set()
    for entry in os.scandir(PROC):
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        for name in ("cmdline", "mountinfo"):
            with suppress(OSError):
                if wanted in (PROC / entry.name / name).read_bytes():
                    found.add(int(entry.name))
        with suppress(OSError):
            if marker in os.readlink(PROC / entry.name / "cwd"):
                found.add(int(entry.name))
    return found
