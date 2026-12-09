"""Dependency rule: a module may not import another module."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _imports(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield a.name
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.module


def test_modules_do_not_import_each_other():
    violations = []
    for mod_dir in (ROOT / "modules").iterdir():
        if not mod_dir.is_dir() or mod_dir.name.startswith((".", "__")):
            continue
        for py in mod_dir.rglob("*.py"):
            if "tests" in py.relative_to(mod_dir).parts:
                continue  # tests may import their own module by absolute path
            for name in _imports(py):
                parts = name.split(".")
                if parts[0] == "modules" and (len(parts) < 2 or parts[1] != mod_dir.name):
                    violations.append(f"{py.relative_to(ROOT)} -> {name}")
    assert not violations, violations


def test_core_does_not_import_modules():
    bad = [f"{py.relative_to(ROOT)} -> {n}" for py in (ROOT / "core").rglob("*.py")
           for n in _imports(py) if n.split(".")[0] == "modules"]
    assert not bad, bad
