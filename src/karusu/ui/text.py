"""Making outside text safe to draw."""

from datetime import datetime


def clean(value: str) -> str:
    """Printable text only, so file names, replies and diffs cannot steer the terminal."""
    value = value.replace("\t", "    ")
    return "".join(char for char in value if char == "\n" or char.isprintable())


def one_line(value: str, limit: int = 0) -> str:
    value = " ".join(clean(value).split())
    return f"{value[: limit - 1]}…" if limit and len(value) > limit else value


def clock(moment: datetime) -> str:
    """Local wall-clock time of a recorded moment."""
    return moment.astimezone().strftime("%H:%M:%S")


def bullets(items: tuple[str, ...], empty: str = "none") -> str:
    return "\n".join(f"  • {clean(item)}" for item in items) if items else f"  {empty}"
