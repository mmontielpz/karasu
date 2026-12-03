"""Design tokens, the raven, mascot states, terminal fallbacks and generated assets."""

import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ElementTree
from itertools import product
from pathlib import Path

import pytest

from karusu.design import (
    ART_COLORS,
    BRAND_FONT,
    COLORS,
    INTERFACE_FONT,
    MIN_TEXT_CONTRAST,
    NAME,
    PIXEL_COLORS,
    RAVEN,
    STATE_STYLES,
    SURFACES,
    TAGLINE,
    TEXT_ON,
    Cell,
    ColorDepth,
    MascotState,
    SpriteSize,
    assets,
    compose,
    contrast,
    detect,
    half_blocks,
    render_mascot,
    svg,
    to_ansi,
)
from karusu.design.__main__ import main
from karusu.design.sprites import EMPTY, EYE, LEGEND
from karusu.design.terminal import _indexed

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
CANON = ASSETS / "canonical"
HEX = re.compile(r"#[0-9A-Fa-f]{6}\b")

# Written out from the brand brief, independently of the tokens.
CANONICAL = {
    "background": "#0A0E14",
    "surface": "#111827",
    "elevated": "#1F2937",
    "border": "#334155",
    "text-muted": "#94A3B8",
    "text": "#E6EDF3",
    "accent": "#FF4D9A",
    "success": "#10B981",
    "warning": "#F59E0B",
    "error": "#EF4444",
}
# From the branding package's candidate grid, which holds the raven's own colors.
ARTWORK = {
    "raven-ink": "#151421",
    "raven-plumage": "#282638",
    "raven-feather": "#49445F",
    "raven-steel": "#817B9D",
    "raven-glint": "#B9B5CB",
    "raven-rose-shadow": "#A52C70",
}
STATES = ["idle", "thinking", "working", "waiting", "completed", "error"]
EVERY_LOOK = list(product(SpriteSize, MascotState))
SIZES = {SpriteSize.LARGE: (24, 22), SpriteSize.STANDARD: (16, 16), SpriteSize.COMPACT: (12, 8)}


def characters(lines: tuple[tuple[Cell, ...], ...]) -> list[str]:
    return ["".join(cell.char for cell in line) for line in lines]


# Palette and typography


def test_the_palette_is_exactly_the_canonical_one() -> None:
    assert dict(COLORS) == CANONICAL


def test_the_palette_matches_the_branding_package() -> None:
    package = json.loads((CANON / "reference" / "tokens.json").read_text(encoding="utf-8"))
    renamed = {"muted": "text-muted", "primary": "text"}
    assert {renamed.get(name, name): value for name, value in package.items()} == dict(COLORS)


def test_the_artwork_colors_are_the_candidate_grid_colors() -> None:
    grid = json.loads(
        (CANON / "reference" / "pixel-grid.candidate.json").read_text(encoding="utf-8")
    )
    colors = {key: value for key, value in grid["palette"].items() if value is not None}
    assert colors.pop("R") == COLORS["accent"]  # The raven's rose is the interface rose.
    assert sorted(colors.values()) == sorted(ART_COLORS.values())
    assert dict(ART_COLORS) == ARTWORK
    assert dict(PIXEL_COLORS) == CANONICAL | ARTWORK


def test_artwork_colors_never_style_text() -> None:
    assert not set(ART_COLORS) & {name for names in TEXT_ON.values() for name in names}
    assert not set(ART_COLORS) & {style.color for style in STATE_STYLES.values()}


def test_tokens_cannot_be_changed_at_runtime() -> None:
    with pytest.raises(TypeError):
        COLORS["accent"] = "#000000"  # type: ignore[index]


def test_brand_identity_and_typography() -> None:
    assert (NAME, TAGLINE) == ("KARUSU", "Your Agentic Development Workspace.")
    assert (BRAND_FONT[0], BRAND_FONT[-1]) == ("JetBrains Mono", "monospace")
    assert INTERFACE_FONT[0] == "Inter"


def test_no_color_is_defined_outside_the_tokens() -> None:
    offenders = [
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "src").rglob("*.py")
        if path.name != "tokens.py" and HEX.search(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_the_design_system_documents_the_same_palette() -> None:
    document = (ROOT / "docs" / "product" / "DESIGN_SYSTEM.md").read_text(encoding="utf-8")
    table = dict(re.findall(r"^\| `([a-z-]+)` \| `(#[0-9A-F]{6})` \|", document, re.MULTILINE))
    assert table == CANONICAL | ARTWORK


def test_contrast_matches_the_wcag_extremes() -> None:
    assert contrast("#000000", "#FFFFFF") == pytest.approx(21)
    assert contrast("#FFFFFF", "#000000") == pytest.approx(21)
    assert contrast("#123456", "#123456") == pytest.approx(1)


@pytest.mark.parametrize("surface", SURFACES)
def test_permitted_text_colors_meet_the_minimum_contrast(surface: str) -> None:
    assert {"text", "text-muted", "accent"} <= set(TEXT_ON[surface])
    for name in TEXT_ON[surface]:
        assert contrast(COLORS[name], COLORS[surface]) >= MIN_TEXT_CONTRAST, name


def test_only_a_failing_pair_is_withheld() -> None:
    foregrounds = {"text", "text-muted", "accent", "success", "warning", "error"}
    withheld = [(s, n) for s in SURFACES for n in foregrounds - set(TEXT_ON[s])]
    assert withheld == [("elevated", "error")]
    assert contrast(COLORS["error"], COLORS["elevated"]) < MIN_TEXT_CONTRAST


# The raven and its states


@pytest.mark.parametrize("size", SpriteSize)
def test_raven_grids_are_well_formed(size: SpriteSize) -> None:
    grid = RAVEN[size]
    assert (len(grid[0]), len(grid)) == SIZES[size]
    assert {len(row) for row in grid} == {SIZES[size][0]}
    assert set("".join(grid)) <= {EMPTY, *LEGEND}
    assert set(LEGEND.values()) <= set(PIXEL_COLORS)


@pytest.mark.parametrize("size", SpriteSize)
def test_every_size_keeps_the_identifying_features(size: SpriteSize) -> None:
    grid = RAVEN[size]
    width, height = SIZES[size]
    eyes = [(x, y) for y, row in enumerate(grid) for x, char in enumerate(row) if char == EYE]
    assert len(eyes) == 1 and LEGEND[EYE] == "accent"
    ((x, y),) = eyes
    assert x >= width / 2 and y < height / 2  # Upper right: the raven faces right.
    around = (grid[y][x - 1], grid[y][x + 1], grid[y - 1][x], grid[y + 1][x])
    assert set(around) == {"K"}  # A rose eye set in a dark patch.
    # The gray beak reaches the right edge, beside and below the eye.
    tip = [row for row in grid[y : y + 4] if row.rstrip(EMPTY)[-1] in "LB"]
    assert any(len(row.rstrip(EMPTY)) == width for row in tip)
    # The rose wing stripe lies below the eye, in the left half.
    stripe = [(i, j) for j, row in enumerate(grid) for i, char in enumerate(row) if char == "R"]
    assert len(stripe) >= 3
    assert all(j > y and i < x for i, j in stripe)


@pytest.mark.parametrize("size", SpriteSize)
def test_the_silhouette_keeps_the_eye_in_its_dark_patch(size: SpriteSize) -> None:
    shape = compose(MascotState.IDLE, size=size, badge=False, silhouette=True)
    ((x, y),) = [(r.index(EYE), j) for j, r in enumerate(RAVEN[size]) if EYE in r]
    assert shape[y][x] is not None
    assert [shape[y][x - 1], shape[y][x + 1], shape[y - 1][x], shape[y + 1][x]] == [None] * 4


def test_the_states_are_the_six_defined_ones() -> None:
    assert [state.value for state in MascotState] == STATES
    assert list(STATE_STYLES) == list(MascotState)


def test_states_are_distinct_without_color() -> None:
    styles = list(STATE_STYLES.values())
    for attribute in ("badge", "symbol", "ascii_symbol"):
        assert len({getattr(style, attribute) for style in styles}) == len(styles), attribute
    assert all(style.ascii_symbol.isascii() for style in styles)
    for style in styles:
        assert (len(style.badge), {len(row) for row in style.badge}) == (8, {9})
        assert style.color in COLORS


@pytest.mark.parametrize("size", SpriteSize)
def test_a_state_never_changes_the_raven(size: SpriteSize) -> None:
    ravens = {compose(state, size=size, badge=False) for state in MascotState}
    assert len(ravens) == 1
    assert any("accent" in row for row in ravens.pop())


@pytest.mark.parametrize("size", SpriteSize)
def test_silhouettes_differ_by_state(size: SpriteSize) -> None:
    shapes = {
        tuple(
            tuple(pixel is not None for pixel in row)
            for row in compose(state, size=size, silhouette=True)
        )
        for state in MascotState
    }
    assert len(shapes) == len(MascotState)


def test_state_colors_keep_their_meaning() -> None:
    colors = {state: style.color for state, style in STATE_STYLES.items()}
    assert colors[MascotState.WAITING] == "warning"
    assert colors[MascotState.COMPLETED] == "success"
    assert colors[MascotState.ERROR] == "error"
    assert colors[MascotState.WORKING] == "accent"


# Terminal rendering


def test_half_blocks_encode_two_pixels_per_cell() -> None:
    pixels = ((None, "text", None, "text", "text"), (None, None, "text", "text", "accent"))
    (line,) = half_blocks(pixels)
    assert line == (
        Cell(" "),
        Cell("▀", fg="text"),
        Cell("▄", fg="text"),
        Cell("█", fg="text"),
        Cell("▀", fg="text", bg="accent"),
    )
    assert characters(half_blocks(pixels, color=False)) == [" ▀▄██"]
    assert characters(half_blocks(pixels, unicode=False)) == [' "_##']


def test_an_odd_pixel_row_is_padded() -> None:
    assert characters(half_blocks((("text",),))) == ["▀"]


@pytest.mark.parametrize(("size", "state"), EVERY_LOOK)
@pytest.mark.parametrize("depth", ColorDepth)
@pytest.mark.parametrize("unicode", [True, False])
def test_rendering_never_exceeds_the_space(
    size: SpriteSize, state: MascotState, depth: ColorDepth, unicode: bool
) -> None:
    widths, heights = (0, 1, 3, 21, 22, 25, 26, 33, 34, 60), (0, 1, 4, 5, 8, 9, 11, 12, 20)
    for width, height in product(widths, heights):
        lines = render_mascot(
            state,
            "A rather long caption about the state",
            width=width,
            height=height,
            depth=depth,
            unicode=unicode,
            largest=size,
        )
        assert len(lines) <= height
        assert all(len(line) <= width for line in lines)
        assert bool(lines) == (width > 0 and height > 0)
        if not unicode:
            assert "".join(characters(lines)).isascii()
        if depth is ColorDepth.NONE:
            assert all(cell.fg is None and cell.bg is None for line in lines for cell in line)


@pytest.mark.parametrize(
    ("width", "height", "lines"),
    [
        (34, 12, 12),  # Large art and caption.
        (33, 12, 9),  # Too narrow for large.
        (34, 11, 9),  # Too short for large.
        (26, 9, 9),  # Standard exactly.
        (25, 9, 5),  # Too narrow for standard.
        (26, 8, 5),  # Too short for standard.
        (22, 5, 5),  # Compact exactly.
        (21, 5, 1),  # Too narrow for any art.
        (22, 4, 1),  # Too short for any art.
    ],
)
def test_layout_degrades_with_space(width: int, height: int, lines: int) -> None:
    assert len(render_mascot(MascotState.IDLE, "Idle", width=width, height=height)) == lines


@pytest.mark.parametrize(("largest", "lines"), list(zip(SpriteSize, (12, 9, 5), strict=True)))
def test_the_largest_art_can_be_limited(largest: SpriteSize, lines: int) -> None:
    drawn = render_mascot(MascotState.IDLE, "Idle", width=80, height=40, largest=largest)
    assert len(drawn) == lines


def test_the_caption_survives_in_every_layout() -> None:
    for state, (width, height) in product(MascotState, ((34, 12), (26, 9), (22, 5), (30, 1))):
        style = STATE_STYLES[state]
        lines = render_mascot(state, "Ready", width=width, height=height)
        assert characters(lines)[-1] == f"{style.symbol} Ready"
        plain = render_mascot(state, "Ready", width=width, height=height, unicode=False)
        assert characters(plain)[-1] == f"{style.ascii_symbol} Ready"


@pytest.mark.parametrize(("size", "state"), EVERY_LOOK)
def test_ascii_draws_the_silhouette_whatever_the_color_depth(
    size: SpriteSize, state: MascotState
) -> None:
    def art(depth: ColorDepth) -> list[str]:
        lines = render_mascot(
            state, "x", width=34, height=12, depth=depth, unicode=False, largest=size
        )
        return characters(lines)

    silhouette = compose(state, size=size, silhouette=True)
    expected = characters(half_blocks(silhouette, color=False, unicode=False))
    for depth in ColorDepth:
        assert art(depth)[:-1] == expected


def test_long_captions_are_marked_as_cut() -> None:
    (line,) = render_mascot(MascotState.IDLE, "abcdefghij", width=8, height=1)
    assert characters((line,)) == ["· abcde…"]


def test_captions_cannot_inject_terminal_control() -> None:
    lines = render_mascot(MascotState.IDLE, "a\x1b[31m\nb\x07 é", width=40, height=1)
    assert characters(lines) == ["· a[31m b é"]
    plain = render_mascot(MascotState.IDLE, "é", width=40, height=1, unicode=False)
    assert characters(plain) == [". ?"]


def test_ansi_output_per_color_depth() -> None:
    lines = half_blocks((("accent",), ("background",)))
    assert to_ansi(lines, ColorDepth.TRUECOLOR) == ("\x1b[38;2;255;77;154;48;2;10;14;20m▀\x1b[0m")
    indexed = f"\x1b[38;5;{_indexed(COLORS['accent'])};48;5;{_indexed(COLORS['background'])}m"
    assert to_ansi(lines, ColorDepth.INDEXED) == f"{indexed}▀\x1b[0m"
    assert to_ansi(lines, ColorDepth.NONE) == "▀"


def test_indexed_colors_keep_the_raven_distinguishable() -> None:
    assert _indexed("#000000") == 16
    assert _indexed("#FFFFFF") == 231
    used = set(LEGEND.values())
    assert len({_indexed(PIXEL_COLORS[name]) for name in used}) == len(used)


@pytest.mark.parametrize(
    ("environment", "encoding", "expected"),
    [
        ({"COLORTERM": "truecolor"}, "utf-8", (ColorDepth.TRUECOLOR, True)),
        ({"COLORTERM": "24bit"}, "UTF-8", (ColorDepth.TRUECOLOR, True)),
        ({"TERM": "xterm-256color"}, "utf-8", (ColorDepth.INDEXED, True)),
        ({"TERM": "xterm"}, "utf-8", (ColorDepth.NONE, True)),
        ({"TERM": "dumb", "COLORTERM": "truecolor"}, "utf-8", (ColorDepth.NONE, False)),
        ({"NO_COLOR": "1", "COLORTERM": "truecolor"}, "utf-8", (ColorDepth.NONE, True)),
        ({"NO_COLOR": "", "COLORTERM": "truecolor"}, "utf-8", (ColorDepth.TRUECOLOR, True)),
        ({"COLORTERM": "truecolor"}, "ascii", (ColorDepth.TRUECOLOR, False)),
        ({}, "latin-1", (ColorDepth.NONE, False)),
        ({}, "no-such-encoding", (ColorDepth.NONE, False)),
    ],
)
def test_terminal_detection(environment: dict, encoding: str, expected: tuple) -> None:
    assert detect(environment, encoding) == expected


# SVG assets


def generated_svgs() -> dict[str, str]:
    return {name: text for name, text in assets.build().items() if name.endswith(".svg")}


def test_every_expected_asset_is_generated() -> None:
    names = set(assets.build())
    for size in SpriteSize:
        assert f"brand/mark-{size}.svg" in names
        assert {f"mascot/raven-{size}-{state}.svg" for state in STATES} <= names
    assert {"previews/mascot-sheet.svg", "previews/palette.svg", "README.md"} <= names
    assert not any(name.startswith("canonical/") for name in names)  # Imported, not built.
    assert not any("perch" in name or "crest" in name for name in names)


@pytest.mark.parametrize("name", generated_svgs())
def test_svg_is_valid_self_contained_and_on_palette(name: str) -> None:
    text = generated_svgs()[name]
    root = ElementTree.fromstring(text)
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    width, height = int(root.get("width")), int(root.get("height"))
    assert root.get("viewBox") == f"0 0 {width} {height}"
    elements = list(root.iter())
    tags = {element.tag.split("}")[1] for element in elements}
    assert tags <= {"svg", "title", "g", "rect", "text"}
    assert root[0].tag.endswith("title") and root[0].text
    for element in elements:
        assert not any(
            key.endswith(("href", "style")) or key.startswith("on") for key in element.attrib
        )
        assert not any("url(" in value for value in element.attrib.values())
        if "fill" in element.attrib:
            assert element.get("fill") in (CANONICAL | ARTWORK).values()
        if element.tag.endswith("rect") and element.get("width") != "100%":
            x, y = int(element.get("x")), int(element.get("y"))
            assert x >= 0 and x + int(element.get("width")) <= width
            assert y >= 0 and y + int(element.get("height")) <= height
        if element.tag.endswith("text"):
            assert element.get("font-family").startswith("'JetBrains Mono'")
            assert int(element.get("x")) + int(element.get("textLength")) <= width


@pytest.mark.parametrize(("size", "state"), EVERY_LOOK)
def test_mascot_svg_draws_exactly_the_canonical_pixels(
    size: SpriteSize, state: MascotState
) -> None:
    root = ElementTree.fromstring(svg.mascot(state, size))
    pixels = compose(state, size=size)
    drawn = [[None] * len(pixels[0]) for _ in pixels]
    for rect in root.iter("{http://www.w3.org/2000/svg}rect"):
        x, y, width, height = (int(rect.get(k)) // 8 for k in ("x", "y", "width", "height"))
        assert height == 1
        for column in range(x, x + width):
            assert drawn[y][column] is None  # No overlap.
            drawn[y][column] = rect.get("fill")
    assert drawn == [[None if p is None else PIXEL_COLORS[p] for p in row] for row in pixels]


# Determinism


def test_building_twice_gives_identical_files() -> None:
    assert assets.build() == assets.build()


def test_the_build_ignores_environment_and_hash_order() -> None:
    code = (
        "import hashlib, json; from karusu.design import assets; "
        "print(hashlib.sha256(json.dumps(assets.build()).encode()).hexdigest())"
    )
    digests = set()
    for seed, locale, zone in (("1", "C", "UTC"), ("2", "C.UTF-8", "Asia/Tokyo")):
        environment = os.environ | {
            "PYTHONHASHSEED": seed,
            "LC_ALL": locale,
            "TZ": zone,
            "NO_COLOR": seed,
        }
        result = subprocess.run(
            [sys.executable, "-c", code],
            env=environment,
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        digests.add(result.stdout)
    assert len(digests) == 1


def test_committed_assets_match_the_definitions() -> None:
    assert assets.differences(ASSETS) == [], "run: uv run python -m karusu.design build"


def test_check_notices_changed_missing_and_unexpected_files(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["build", str(tmp_path)]) == 0
    assert main(["check", str(tmp_path)]) == 0
    (tmp_path / "brand" / "mark-large.svg").write_text("changed")
    (tmp_path / "previews" / "palette.svg").unlink()
    (tmp_path / "mascot" / "stray.svg").write_text("hand made")
    assert assets.differences(tmp_path) == [
        "missing or changed: brand/mark-large.svg",
        "missing or changed: previews/palette.svg",
        "not generated: mascot/stray.svg",
    ]
    assert main(["check", str(tmp_path)]) == 1
    assert "stray.svg" in capsys.readouterr().err
    assert (tmp_path / "mascot" / "stray.svg").exists()  # Nothing is ever deleted.


@pytest.mark.parametrize("terminal", [True, False])
def test_show_colors_only_an_interactive_terminal(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], terminal: bool
) -> None:
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.setenv("COLORTERM", "truecolor")
    monkeypatch.setattr(sys.stdout, "isatty", lambda: terminal)
    assert main(["show"]) == 0
    output = capsys.readouterr().out
    assert ("color: truecolor" if terminal else "color: none") in output
    assert ("\x1b[38;2;" in output) == terminal
    assert all(f"[large / {state}]" in output for state in STATES)


def test_the_module_runs_from_the_command_line(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-W", "error", "-m", "karusu.design", "check", str(ASSETS)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert (result.returncode, result.stderr) == (0, "")


def test_documentation_links_every_asset_it_names() -> None:
    gallery = (ASSETS / "README.md").read_text(encoding="utf-8")
    targets = re.findall(r"\]\(([^)]+)\)", gallery)
    assert targets
    for target in targets:
        assert (ASSETS / target).is_file(), target
    assert "canonical/brand/readme-header.png" in targets


def test_the_readme_opens_with_the_canonical_header() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert (
        "![KARASU — Your terminal. Your agents. Your workspace.]"
        "(docs/engineering/karasu-readme-header.png)"
    ) in readme
