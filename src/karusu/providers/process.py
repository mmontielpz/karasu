"""Run a child process without a shell and take its whole process tree down. Linux only."""

import asyncio
import os
import signal
from collections.abc import Mapping, Sequence
from contextlib import suppress
from pathlib import Path

from karusu.providers.contract import StopUnconfirmed

PROC = Path("/proc")
_POLL = 0.01


def _processes() -> dict[int, tuple[str, int, int, int, int]]:
    """pid -> (state, parent, process group, session, start time)."""
    found = {}
    for entry in os.scandir(PROC):
        if not entry.name.isdigit():
            continue
        try:
            # The command name may contain spaces or parentheses; fields follow the last ")".
            fields = (PROC / entry.name / "stat").read_bytes().rsplit(b")", 1)[1].split()
        except (OSError, IndexError):
            continue
        found[int(entry.name)] = (
            fields[0].decode(),
            int(fields[1]),
            int(fields[2]),
            int(fields[3]),
            int(fields[19]),
        )
    return found


class ProcessTree:
    """A child that leads its own session, plus everything traceably descended from it."""

    def __init__(
        self, process: asyncio.subprocess.Process, *, term_grace: float, kill_grace: float
    ) -> None:
        self.process = process
        self._term_grace = term_grace
        self._kill_grace = kill_grace
        leader = _processes().get(process.pid)
        self._leader_started = None if leader is None else leader[4]
        self._known: set[tuple[int, int]] = set()  # (pid, start time), so reuse is not hit.

    @classmethod
    async def spawn(
        cls,
        argv: Sequence[str],
        *,
        cwd: str,
        env: Mapping[str, str],
        line_limit: int = 64 * 1024,
        term_grace: float = 1.0,
        kill_grace: float = 2.0,
    ) -> "ProcessTree":
        process = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=cwd,
            env=dict(env),
            limit=line_limit,
            start_new_session=True,
        )
        return cls(process, term_grace=term_grace, kill_grace=kill_grace)

    def members(self) -> set[int]:
        """Living processes of the tree. Remembers them, so later re-parenting loses none."""
        table = _processes()
        leader = self.process.pid
        # If the leader's pid now belongs to someone else, its group and session are not ours.
        reused = leader in table and table[leader][4] != self._leader_started
        found = {pid for pid, started in self._known if pid in table and table[pid][4] == started}
        if not reused:
            found |= {p for p, info in table.items() if leader in (p, info[2], info[3])}
        grew = True
        while grew:
            children = {p for p, info in table.items() if info[1] in found} - found
            grew = bool(children)
            found |= children
        alive = {pid for pid in found if table[pid][0] not in ("Z", "X")}
        self._known |= {(pid, table[pid][4]) for pid in alive}
        return alive

    async def exit_code(self, timeout: float) -> int | None:
        """The leader's exit code, or None if it is still running after `timeout`."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while self.process.returncode is None and loop.time() < deadline:
            await asyncio.sleep(_POLL)
        return self.process.returncode

    async def terminate(self) -> None:
        """SIGTERM, then SIGKILL. Raises `StopUnconfirmed` if anything survives.

        Finishes even if the caller is cancelled while it is working.
        """
        work = asyncio.ensure_future(self._terminate())
        try:
            await asyncio.shield(work)
        except asyncio.CancelledError:
            await work
            raise

    async def _terminate(self) -> None:
        loop = asyncio.get_running_loop()
        survivors = self.members()
        for signum, grace in (
            (signal.SIGTERM, self._term_grace),
            (signal.SIGKILL, self._kill_grace),
        ):
            deadline = loop.time() + grace
            signalled: set[int] = set()
            while survivors and loop.time() < deadline:
                for pid in survivors - signalled:
                    with suppress(ProcessLookupError, PermissionError):
                        os.kill(pid, signum)
                    signalled.add(pid)
                await asyncio.sleep(_POLL)
                survivors = self.members()
            if not survivors:
                break
        exited = await self.exit_code(self._kill_grace) is not None
        if self.process.stdin is not None:
            self.process.stdin.close()
        # A process that escaped the tree could hold the pipes open for ever. asyncio offers
        # no public way to close them.
        transport = getattr(self.process, "_transport", None)
        if transport is not None and exited:
            transport.close()
        if survivors or not exited:
            raise StopUnconfirmed("provider processes survived termination")
