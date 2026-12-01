"""Integrity of the owner's artwork: unchanged originals, honest crops, no hidden metadata."""

import hashlib
import struct
import zlib
from functools import cache
from pathlib import Path

import pytest

CANON = Path(__file__).resolve().parents[1] / "assets" / "canonical"
BOARD = "reference/branding-board.png"

# Byte-for-byte imports, with the checksums the branding package listed for them.
ORIGINALS = {
    BOARD: "b9618c7d7f31c5808337fefee3e963a8c6d22f49c34166f0d39277926b4ab97d",
    "reference/pixel-grid.candidate.json": (
        "2f327a60ffd7b29601f4a34a2ed5775570a2e9c0fea4882ca7be0af5e1eb91cd"
    ),
    "reference/tokens.json": "3fa8aeb52afde8531fa0c49a62de80ebc429b9b68a79110a6a0b10a86c574649",
    "brand/readme-header.png": "7b8c098dc387662a7414bf3910333b3b58727af35c1a6444f9bb1df4a19b4536",
    "brand/icon.png": "f5c3d442c4e14a6c99020949863836cc90dabe3d1f606b917a4b3185a3a9d9be",
    "workspace/dual-mode-concept.png": (
        "f81673f1c8a5e5cdc5af0974d1267ff4dd438d1d4e6f5e65db075e1b7a8a265b"
    ),
    "workspace/quad-mode-wireframe.png": (
        "62b1a25170f7093e7ed3eb084e4322d5fb1bce0ca420b60d5d4c6c5b72417c0c"
    ),
    "workspace/focus-mode-wireframe.png": (
        "e523efeacfa5c5658ed4b2858a382a7500eeab585ff0adb9c23bfedbea89a4ba"
    ),
}
# Files that are a rectangle of the board: x, y, width, height.
REGIONS = {
    "brand/readme-header.png": (0, 0, 1254, 363),
    "brand/icon.png": (24, 680, 116, 80),
    "brand/wordmark-horizontal.png": (168, 706, 246, 47),
    "brand/logo-stacked.png": (450, 672, 200, 112),
    "brand/app-icon.png": (696, 674, 113, 113),
    "reference/mascot-idle.png": (40, 464, 112, 106),
}


def chunks(path: Path) -> list[tuple[str, bytes]]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    found, position = [], 8
    while position < len(data):
        (length,) = struct.unpack(">I", data[position : position + 4])
        kind = data[position + 4 : position + 8].decode("ascii")
        found.append((kind, data[position + 8 : position + 8 + length]))
        position += 12 + length
    return found


@cache
def rows(name: str) -> tuple[bytes, ...]:
    """RGB rows of an 8-bit, non-interlaced PNG. Alpha, where present, must be opaque."""
    parts = chunks(CANON / name)
    width, height, depth, color, _, _, interlace = struct.unpack(">IIBBBBB", parts[0][1])
    assert (depth, interlace) == (8, 0) and color in (2, 6)
    size = 3 if color == 2 else 4
    stride = width * size
    raw = zlib.decompress(b"".join(body for kind, body in parts if kind == "IDAT"))
    previous, result = bytearray(stride), []
    for line in range(height):
        start = line * (stride + 1)
        method, current = raw[start], bytearray(raw[start + 1 : start + 1 + stride])
        if method == 2:  # Up: the common case, done without a branch per byte.
            current = bytearray((a + b) & 255 for a, b in zip(current, previous, strict=True))
        elif method:
            for i in range(stride):
                left = current[i - size] if i >= size else 0
                up = previous[i]
                corner = previous[i - size] if i >= size else 0
                if method == 1:
                    predicted = left
                elif method == 3:
                    predicted = (left + up) // 2
                else:
                    estimate = left + up - corner
                    pa, pb, pc = abs(estimate - left), abs(estimate - up), abs(estimate - corner)
                    predicted = left if pa <= pb and pa <= pc else up if pb <= pc else corner
                current[i] = (current[i] + predicted) & 255
        previous = current
        pixels = bytearray(current)
        if size == 4:
            assert set(pixels[3::4]) == {255}
            del pixels[3::4]
        result.append(bytes(pixels))
    return tuple(result)


def listed() -> dict[str, str]:
    lines = (CANON / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    return {name: digest for digest, name in (line.split(maxsplit=1) for line in lines)}


def test_the_checksum_list_covers_exactly_the_imported_files() -> None:
    present = {
        path.relative_to(CANON).as_posix()
        for path in CANON.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS"
    }
    assert set(listed()) == present == set(ORIGINALS) | set(REGIONS)


@pytest.mark.parametrize("name", sorted(set(ORIGINALS) | set(REGIONS)))
def test_imported_files_are_unchanged(name: str) -> None:
    digest = hashlib.sha256((CANON / name).read_bytes()).hexdigest()
    assert digest == listed()[name]
    assert digest == ORIGINALS.get(name, digest)


@pytest.mark.parametrize("name", sorted(REGIONS))
def test_crops_are_exactly_the_recorded_region_of_the_reference(name: str) -> None:
    x, y, width, height = REGIONS[name]
    expected = tuple(row[x * 3 : (x + width) * 3] for row in rows(BOARD)[y : y + height])
    assert rows(name) == expected


@pytest.mark.parametrize("name", sorted(n for n in set(ORIGINALS) | set(REGIONS) if "png" in n))
def test_images_carry_no_metadata(name: str) -> None:
    assert {kind for kind, _ in chunks(CANON / name)} == {"IHDR", "IDAT", "IEND"}


@pytest.mark.parametrize("name", sorted(set(ORIGINALS) | set(REGIONS)))
def test_the_provenance_record_names_every_imported_file(name: str) -> None:
    record = CANON.parents[1] / "docs" / "product" / "ASSET_PROVENANCE.md"
    text = record.read_text(encoding="utf-8")
    assert f"`{name}`" in text
    assert listed()[name][:16] in text
