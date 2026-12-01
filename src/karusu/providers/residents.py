"""Which processes still belong to KARUSU sandboxes. Linux only.

A second look that does not rely on how a process was started: it ignores parents, groups and
sessions, and finds any process whose arguments, working directory or mounts name a run's
directory. A confined process keeps that mount even if it detached.

It can only report what it can read. A process of this user that cannot be read makes the
answer unknown (`OSError`), never "nothing found". Processes outside this process namespace
or of other users are not seen.
"""

import os
from contextlib import suppress
from pathlib import Path

PROC = Path("/proc")
RUN_PREFIX = "karusu-run-"  # Names of the temporary directories every sandbox mounts.
PROBE_PREFIX = "karusu-probe-"


def residents(marker: str) -> set[int]:
    wanted = marker.encode()
    found = set()
    unreadable = 0
    for entry in os.scandir(PROC):
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        for name in ("cmdline", "mountinfo"):
            try:
                if wanted in (PROC / entry.name / name).read_bytes():
                    found.add(int(entry.name))
            except PermissionError:
                with suppress(OSError):  # Gone meanwhile: nothing left to read.
                    unreadable += entry.stat().st_uid == os.getuid()
            except OSError:  # The process ended, or is a zombie with nothing mounted.
                continue
        with suppress(OSError):
            if marker in os.readlink(PROC / entry.name / "cwd"):
                found.add(int(entry.name))
    if unreadable and not found:
        raise PermissionError("a process of this user could not be examined")
    return found


def sandboxed() -> set[int]:
    """Every visible process of any KARUSU sandbox, from any workspace or earlier session."""
    return residents(RUN_PREFIX) | residents(PROBE_PREFIX)


def boot_id() -> str:
    """Identifies the current boot, or empty when that cannot be read."""
    try:
        return (PROC / "sys/kernel/random/boot_id").read_text(encoding="ascii").strip()[:64]
    except (OSError, UnicodeError):
        return ""
