"""Modularity tests: a new module enters the menu without touching any other file."""
import shutil
from pathlib import Path

from core.registry import discover

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "modules" / "_template"


def _copy_template(dest_root: Path, new_id: str) -> Path:
    dest = dest_root / new_id
    shutil.copytree(TEMPLATE, dest, ignore=shutil.ignore_patterns("__pycache__"))
    mf = dest / "module.py"
    mf.write_text(mf.read_text(encoding="utf-8").replace('id="_template"', f'id="{new_id}"'), encoding="utf-8")
    return dest


def test_real_modules_load_without_errors():
    res = discover(ROOT / "modules")
    assert not res.broken, [b.error for b in res.broken]
    ids = [m.manifest.id for m in res.modules]
    assert "home" in ids
    assert "_template" not in ids  # the template never shows in the menu


def test_new_module_from_template_is_discovered(tmp_path):
    # Copy of the real modules/ folder + a new module from the template; nothing else changes.
    modules = tmp_path / "modules"
    shutil.copytree(ROOT / "modules", modules, ignore=shutil.ignore_patterns("__pycache__"))
    before = {m.manifest.id for m in discover(modules).modules}
    _copy_template(modules, "trial_page")
    after = {m.manifest.id for m in discover(modules).modules}
    assert after - before == {"trial_page"}


def test_broken_module_is_isolated(tmp_path):
    modules = tmp_path / "modules"
    _copy_template(modules, "healthy")
    bad = modules / "broken"
    bad.mkdir()
    (bad / "module.py").write_text("raise RuntimeError('deliberate error')\n", encoding="utf-8")
    res = discover(modules)
    assert [m.manifest.id for m in res.modules] == ["healthy"]
    assert [b.folder for b in res.broken] == ["broken"]


def test_id_must_match_folder(tmp_path):
    modules = tmp_path / "modules"
    dest = _copy_template(modules, "right_name")
    dest.rename(modules / "wrong_name")
    res = discover(modules)
    assert not res.modules and res.broken[0].folder == "wrong_name"
