"""Runs inside the sandbox only: loopback port to the host relay socket, then the CLI.

The sandbox has no network. This forwards bytes to the Unix socket mounted into it and
replaces itself with the command it was given; the sandbox ends both together. It imports
nothing from KARUSU, because only this file is mounted.
"""

import os
import socket
import sys
import threading
from contextlib import suppress

PORT = 3128
SOCKET = "/run/karusu/relay.sock"


def _pump(source: socket.socket, target: socket.socket) -> None:
    try:
        while data := source.recv(65536):
            target.sendall(data)
    except OSError:
        pass
    finally:
        with suppress(OSError):
            target.shutdown(socket.SHUT_WR)


def _serve(listener: socket.socket) -> None:
    while True:
        client, _ = listener.accept()
        upstream = socket.socket(socket.AF_UNIX)
        try:
            upstream.connect(SOCKET)
        except OSError:
            client.close()
            continue
        for pair in ((client, upstream), (upstream, client)):
            threading.Thread(target=_pump, args=pair, daemon=True).start()


def main(command: list[str]) -> None:
    listener = socket.create_server(("127.0.0.1", PORT))
    if os.fork() == 0:  # The forwarder; the sandbox kills it when the command ends.
        null = os.open(os.devnull, os.O_RDWR)
        for stream in (0, 1, 2):  # Never holds the command's pipes open.
            os.dup2(null, stream)
        _serve(listener)
    listener.close()
    os.execv(command[0], command)


if __name__ == "__main__":
    main(sys.argv[1:])
