"""Module boundaries from docs/architecture/ARCHITECTURE.md."""

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1] / "src" / "karusu"


def imported_modules(path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"relative import in {path}"
            modules.add(node.module or "")
    return modules


def is_within(module: str, package: str) -> bool:
    return module == package or module.startswith(f"{package}.")


@pytest.mark.parametrize(
    ("package", "allowed_packages"),
    [
        ("domain", ("karusu.domain",)),
        ("storage", ("karusu.domain", "karusu.storage")),
        ("providers", ("karusu.domain", "karusu.providers")),
        ("design", ("karusu.design",)),
        (
            "app",
            (
                "karusu.app",
                "karusu.dispatch",
                "karusu.domain",
                "karusu.environment",
                "karusu.providers",
                "karusu.repository",
                "karusu.storage",
            ),
        ),
        # The UI never reaches storage or providers: only the application layer and the
        # event and domain types it passes through.
        (
            "ui",
            (
                "textual",
                "karusu.app",
                "karusu.design",
                "karusu.dispatch",
                "karusu.domain",
                "karusu.ui",
            ),
        ),
    ],
)
def test_layers_import_only_the_standard_library_and_allowed_packages(
    package: str, allowed_packages: tuple[str, ...]
) -> None:
    files = list((SOURCE / package).rglob("*.py"))
    assert files
    for path in files:
        for module in imported_modules(path):
            allowed = module.split(".")[0] in sys.stdlib_module_names or any(
                is_within(module, name) for name in allowed_packages
            )
            assert allowed, f"{path.name} may not import {module}"


def test_domain_loads_without_persistence_or_ui() -> None:
    code = (
        "import sys, karusu.domain; "
        "print(sorted({'sqlite3', 'textual', 'karusu.storage'} & set(sys.modules)))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=30
    )
    assert (result.returncode, result.stdout) == (0, "[]\n")


def test_design_loads_without_a_ui_toolkit() -> None:
    code = (
        "import sys, karusu.design.assets; "
        "print(sorted({'rich', 'textual', 'karusu.domain'} & set(sys.modules)))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=30
    )
    assert (result.returncode, result.stdout) == (0, "[]\n")


def test_only_the_ui_imports_the_ui_toolkit() -> None:
    for path in SOURCE.rglob("*.py"):
        if SOURCE / "ui" not in path.parents:
            toolkit = [m for m in imported_modules(path) if is_within(m, "textual")]
            assert not toolkit, path.relative_to(SOURCE)


def test_domain_and_dispatch_name_no_vendor() -> None:
    vendors = ("claude", "anthropic", "codex", "openai", "gemini", "kern")
    layers = ("domain", "providers", "design", "ui")
    vendor_dirs = (
        SOURCE / "providers" / "claude_code",
        SOURCE / "providers" / "codex",
    )  # Vendor knowledge lives only here, and in the composition point, `app/providers.py`.
    assert all(d.is_dir() for d in vendor_dirs)
    paths = [
        path
        for layer in layers
        for path in (SOURCE / layer).rglob("*.py")
        if not any(vendor_dir in path.parents for vendor_dir in vendor_dirs)
    ]
    singles = ("dispatch.py", "repository.py", "environment.py")
    for path in [*paths, *(SOURCE / name for name in singles)]:
        words = set(re.findall(r"[a-z]+", path.read_text(encoding="utf-8").lower()))
        assert not words & set(vendors), path.name


@pytest.mark.parametrize(
    ("module", "internal"),
    [("repository.py", ()), ("environment.py", ("karusu.repository",))],
)
def test_inspection_depends_only_on_the_standard_library(
    module: str, internal: tuple[str, ...]
) -> None:
    for name in imported_modules(SOURCE / module):
        assert name.split(".")[0] in sys.stdlib_module_names or name in internal, name


def test_processes_start_only_in_known_places_and_never_through_a_shell() -> None:
    starts = re.compile(r"create_subprocess|subprocess\.(run|Popen|call|check_)|os\.(exec|spawn)")
    shell = re.compile(r"create_subprocess_shell|shell\s*=\s*True|os\.(system|popen)\(")
    starters, shells = set(), []
    for path in SOURCE.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        name = path.relative_to(SOURCE).as_posix()
        if starts.search(text):
            starters.add(name)
        if shell.search(text):
            shells.append(name)
    assert shells == []
    # The third replaces itself with the CLI inside the sandbox (ADR-004); nothing else.
    assert starters == {
        "repository.py",
        "providers/process.py",
        "providers/relay.py",
    }
