"""Confinement of the vendor CLI: a bubblewrap sandbox and a three-host relay.

Inside the sandbox there is no network, no host home and no repository. The CLI sees the
system directories, its own binary, an empty read-only working directory, a throwaway HOME
in memory and the dedicated configuration directory, which only the CLI reads and writes.
This reduces what the CLI can reach. It does not protect the sign-in from the CLI itself or
from other programs of the same user.
"""

import asyncio
import ipaddress
import socket
from collections.abc import Mapping
from pathlib import Path

BUBBLEWRAP = "/usr/bin/bwrap"
BINARY = "/opt/claude/claude"
CONFIG = "/opt/karusu/config"
HOME = "/home/karusu"
PROXY = "http://127.0.0.1:3128"
ALLOWED_HOSTS = ("api.anthropic.com", "platform.claude.com", "claude.ai")


def command(
    executable: Path,
    arguments: list[str],
    environment: Mapping[str, str],
    *,
    config: Path,
    work: Path,
    relay: Path | None,
) -> list[str]:
    """The sandboxed argument vector. Without `relay` there is no way out at all."""
    line = [BUBBLEWRAP, "--unshare-all", "--die-with-parent", "--new-session", "--clearenv"]
    line += ["--ro-bind", "/usr", "/usr"]
    for link, target in (("/bin", "usr/bin"), ("/lib", "usr/lib"), ("/lib64", "usr/lib64")):
        line += ["--symlink", target, link]
    for name in ("/etc/ssl", "/etc/ca-certificates", "/etc/pki"):
        line += ["--ro-bind-try", name, name]
    line += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--tmpfs", HOME]
    line += ["--ro-bind", str(executable), BINARY, "--ro-bind", str(work), "/work"]
    line += ["--bind", str(config), CONFIG]
    inner = [BINARY, *arguments]
    values = dict(environment) | {"HOME": HOME, "CLAUDE_CONFIG_DIR": CONFIG}
    if relay is not None:
        script = Path(__file__).with_name("relay.py")
        line += ["--ro-bind", str(script), "/opt/karusu/relay.py"]
        line += ["--ro-bind", str(relay), "/run/karusu"]
        inner = ["/usr/bin/python3", "-I", "-B", "/opt/karusu/relay.py", *inner]
        values["HTTPS_PROXY"] = PROXY
    for name, value in values.items():  # Never a secret: none is ever held here.
        line += ["--setenv", name, value]
    return [*line, "--chdir", "/work", "--", *inner]


async def dial_public(host: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """Connect to an allowed host, and only at public addresses."""
    found = await asyncio.get_running_loop().getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    addresses = [entry[4][0] for entry in found]
    if not addresses or not all(ipaddress.ip_address(a).is_global for a in addresses):
        raise OSError("the name resolved to a non-public address")
    for address in addresses:
        try:
            return await asyncio.wait_for(asyncio.open_connection(address, 443), 10)
        except (OSError, TimeoutError):
            continue
    raise OSError("the host could not be reached")


async def start_relay(directory: Path, dial=dial_public) -> asyncio.Server:
    """A CONNECT tunnel on a Unix socket. It sees host names and encrypted bytes only."""

    async def pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while data := await reader.read(65536):
                writer.write(data)
                await writer.drain()
        except OSError:
            pass
        finally:
            writer.close()

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 10)
            words = head.split(b"\r\n")[0].decode("latin-1").split(" ")
            host = next((h for h in ALLOWED_HOSTS if words[1:2] == [f"{h}:443"]), None)
            if words[0] != "CONNECT" or host is None:
                writer.write(b"HTTP/1.1 403 Forbidden\r\ncontent-length: 0\r\n\r\n")
                return
            try:
                up_reader, up_writer = await dial(host)
            except OSError:
                writer.write(b"HTTP/1.1 502 Bad Gateway\r\ncontent-length: 0\r\n\r\n")
                return
            writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            await asyncio.gather(pipe(reader, up_writer), pipe(up_reader, writer))
        except (OSError, TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            pass
        except asyncio.CancelledError:
            pass  # The run ended; the tunnel ends with it.
        finally:
            writer.close()

    return await asyncio.start_unix_server(handle, path=str(directory / "relay.sock"))
