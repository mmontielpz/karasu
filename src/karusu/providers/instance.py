"""One KARUSU at a time may use a live provider, enforced by the kernel. Linux only.

The claim is an abstract Unix socket name bound per user. Binding is atomic, a second bind
fails, and the kernel releases it when the holding process ends in any way, so there is no
stale state and no file to remove. It excludes processes in the same network namespace only.
"""

import os
import socket

DEFAULT_NAME = f"karusu-live-{os.getuid()}"


class LiveInstance:
    """A counted claim: it is held until every `acquire` has been matched by `release`."""

    def __init__(self, name: str | None = None) -> None:
        self._name = name
        self._socket: socket.socket | None = None
        self._holders = 0

    def acquire(self) -> bool:
        if self._socket is None:
            claim = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                claim.bind(f"\0{self._name or DEFAULT_NAME}")
            except OSError:
                claim.close()
                return False
            self._socket = claim
        self._holders += 1
        return True

    def release(self) -> None:
        self._holders = max(0, self._holders - 1)
        if not self._holders and self._socket is not None:
            self._socket.close()
            self._socket = None
