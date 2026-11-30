"""Design tokens, sprites, mascot states, terminal fallbacks and generated assets."""

import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ElementTree
from itertools import product
from pathlib import Path

import pytest

from karusu.design import (
    BRAND_FONT,
    COLORS,
    INTERFACE_FONT,
    MIN_TEXT_CONTRAST,
    NAME,
    SPRITES,
    STATE_STYLES,
    SURFACES,
    TAGLINE,
    TEXT_ON,
    Cell,
    ColorDepth,
    MascotState,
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
STATES = ["idle", "thinking", "working", "waiting", "completed", "error"]
EVERY_LOOK = list(product(SPRITES, MascotState))


def characters(lines: tuple[tuple[Cell, ...], ...]) -> list[str]:
    return ["".join(cell.char for cell in line) for line in lines]


# Palette and typography


def test_the_palette_is_exactly_the_canonical_one() -> None:
    assert dict(COLORS) == CANONICAL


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
    assert table == CANONICAL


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


# Sprites and states


@pytest.mark.parametrize("candidate", SPRITES)
def test_sprites_are_well_formed(candidate: str) -> None:
    sprite = SPRITES[candidate]
    assert sprite.candidate == candidate
    for grid, size in ((sprite.full, (16, 16)), (sprite.compact, (10, 8))):
        assert (len(grid[0]), len(grid)) == size
        assert {len(row) for row in grid} == {size[0]}
        assert set("".join(grid)) <= {EMPTY, *LEGEND}
        assert EYE in "".join(grid)
    assert set(LEGEND.values()) <= set(COLORS)


def test_the_candidates_are_different_drawings() -> None:
    assert len({sprite.full for sprite in SPRITES.values()}) == len(SPRITES) >= 2


def test_the_states_are_the_six_defined_ones() -> None:
    assert [state.value for state in MascotState] == STATES
    assert list(STATE_STYLES) == list(MascotState)


def test_states_are_distinct_without_color() -> None:
    styles = list(STATE_STYLES.values())
    for attribute in ("badge", "symbol", "ascii_symbol"):
        assert len({getattr(style, attribute) for style in styles}) == len(styles), attribute
    assert all(style.ascii_symbol.isascii() for style in styles)
    for style in styles:
        assert (len(style.badge), {len(row) for row in style.badge}) == (6, {5})
        assert {style.color, style.eye} <= set(COLORS)


@pytest.mark.parametrize("candidate", SPRITES)
@pytest.mark.parametrize("compact", [False, True])
def test_silhouettes_differ_by_state(candidate: str, compact: bool) -> None:
    shapes = {
        tuple(
            tuple(pixel is not None for pixel in row)
            for row in compose(state, candidate=candidate, compact=compact, silhouette=True)
        )
        for state in MascotState
    }
    assert len(shapes) == len(MascotState)


def test_eye_color_changes_only_for_errors() -> None:
    for state in MascotState:
        pixels = compose(state, badge=False)
        used = {pixel for row in pixels for pixel in row}
        assert ("error" in used) == (state is MascotState.ERROR)
        assert ("accent" in used) == (state is not MascotState.ERROR)


def test_an_unknown_candidate_is_refused() -> None:
    with pytest.raises(KeyError):
        compose(MascotState.IDLE, candidate="octopus")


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


@pytest.mark.parametrize(("candidate", "state"), EVERY_LOOK)
@pytest.mark.parametrize("depth", ColorDepth)
@pytest.mark.parametrize("unicode", [True, False])
def test_rendering_never_exceeds_the_space(
    candidate: str, state: MascotState, depth: ColorDepth, unicode: bool
) -> None:
    for width, height in product((0, 1, 3, 15, 16, 21, 22, 60), (0, 1, 4, 5, 8, 9, 20)):
        lines = render_mascot(
            state,
            "A rather long caption about the state",
            width=width,
            height=height,
            depth=depth,
            unicode=unicode,
            candidate=candidate,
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
        (22, 9, 9),  # Full art and caption.
        (21, 9, 5),  # Too narrow for full art.
        (22, 8, 5),  # Too short for full art.
        (16, 5, 5),  # Compact exactly.
        (15, 5, 1),  # Too narrow for any art.
        (16, 4, 1),  # Too short for any art.
    ],
)
def test_layout_degrades_with_space(width: int, height: int, lines: int) -> None:
    assert len(render_mascot(MascotState.IDLE, "Idle", width=width, height=height)) == lines


def test_the_caption_survives_in_every_layout() -> None:
    for state, (width, height) in product(MascotState, ((22, 9), (16, 5), (30, 1))):
        style = STATE_STYLES[state]
        lines = render_mascot(state, "Ready", width=width, height=height)
        assert characters(lines)[-1] == f"{style.symbol} Ready"
        plain = render_mascot(state, "Ready", width=width, height=height, unicode=False)
        assert characters(plain)[-1] == f"{style.ascii_symbol} Ready"


@pytest.mark.parametrize(("candidate", "state"), EVERY_LOOK)
def test_ascii_draws_the_silhouette_whatever_the_color_depth(
    candidate: str, state: MascotState
) -> None:
    def art(depth: ColorDepth) -> list[str]:
        lines = render_mascot(
            state, "x", width=22, height=9, depth=depth, unicode=False, candidate=candidate
        )
        return characters(lines)

    silhouette = compose(state, candidate=candidate, silhouette=True)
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
    used = {"accent", *LEGEND.values()}
    assert len({_indexed(COLORS[name]) for name in used}) == len(used)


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
    for candidate in SPRITES:
        assert f"brand/mark-{candidate}.svg" in names
        for wordmark in svg.WORDMARKS:
            assert f"brand/logo-{candidate}-{wordmark}.svg" in names
            assert f"brand/readme-header-{candidate}-{wordmark}.svg" in names
        assert {f"mascot/{candidate}-{state}.svg" for state in STATES} <= names
    assert {"previews/mascot-sheet.svg", "previews/palette.svg", "README.md"} <= names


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
            assert element.get("fill") in CANONICAL.values()
        if element.tag.endswith("rect") and element.get("width") != "100%":
            x, y = int(element.get("x")), int(element.get("y"))
            assert x >= 0 and x + int(element.get("width")) <= width
            assert y >= 0 and y + int(element.get("height")) <= height
        if element.tag.endswith("text"):
            assert element.get("font-family").startswith("'JetBrains Mono'")
            assert int(element.get("x")) + int(element.get("textLength")) <= width


@pytest.mark.parametrize(("candidate", "state"), EVERY_LOOK)
def test_mascot_svg_draws_exactly_the_canonical_pixels(candidate: str, state: MascotState) -> None:
    root = ElementTree.fromstring(svg.mascot(candidate, state))
    pixels = compose(state, candidate=candidate)
    drawn = [[None] * len(pixels[0]) for _ in pixels]
    for rect in root.iter("{http://www.w3.org/2000/svg}rect"):
        x, y, width, height = (int(rect.get(k)) // 8 for k in ("x", "y", "width", "height"))
        assert height == 1
        for column in range(x, x + width):
            assert drawn[y][column] is None  # No overlap.
            drawn[y][column] = rect.get("fill")
    assert drawn == [[None if p is None else COLORS[p] for p in row] for row in pixels]


@pytest.mark.parametrize("candidate", SPRITES)
@pytest.mark.parametrize("wordmark", svg.WORDMARKS)
def test_headers_carry_the_name_and_tagline(candidate: str, wordmark: str) -> None:
    text = svg.readme_header(candidate, wordmark)
    assert f"<title>{NAME}: {TAGLINE}</title>" in text
    assert f">{TAGLINE}</text>" in text
    assert (f">{NAME}</text>" in text) == (wordmark == "type")


def test_the_pixel_letters_spell_the_name() -> None:
    assert set(svg.PIXEL_LETTERS) == set(NAME)
    for rows in svg.PIXEL_LETTERS.values():
        assert (len(rows), {len(row) for row in rows}) == (7, {5})
        assert set("".join(rows)) == {".", "x"}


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
    (tmp_path / "brand" / "mark-perch.svg").write_text("changed")
    (tmp_path / "previews" / "palette.svg").unlink()
    (tmp_path / "mascot" / "stray.svg").write_text("hand made")
    assert assets.differences(tmp_path) == [
        "missing or changed: brand/mark-perch.svg",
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
    assert all(f"[perch / full / {state}]" in output for state in STATES)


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
