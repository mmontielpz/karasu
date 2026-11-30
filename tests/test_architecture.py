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
    ("package", "internal"),
    [
        ("domain", ("karusu.domain",)),
        ("storage", ("karusu.domain", "karusu.storage")),
        ("providers", ("karusu.domain", "karusu.providers")),
    ],
)
def test_layers_import_only_the_standard_library_and_allowed_packages(
    package: str, internal: tuple[str, ...]
) -> None:
    files = list((SOURCE / package).rglob("*.py"))
    assert files
    for path in files:
        for module in imported_modules(path):
            allowed = module.split(".")[0] in sys.stdlib_module_names or any(
                is_within(module, name) for name in internal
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


def test_domain_and_dispatch_name_no_vendor() -> None:
    vendors = ("claude", "anthropic", "codex", "openai", "gemini", "kern")
    paths = [*(SOURCE / "domain").glob("*.py"), *(SOURCE / "providers").glob("*.py")]
    assert (SOURCE / "providers" / "claude_code").is_dir()  # Vendor knowledge lives only here.
    for path in [*paths, SOURCE / "dispatch.py"]:
        words = set(re.findall(r"[a-z]+", path.read_text(encoding="utf-8").lower()))
        assert not words & set(vendors), path.name
