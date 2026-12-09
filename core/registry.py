"""Module discovery and manifest validation.

To add a page, copy a folder under `modules/`:
    modules/<id>/module.py   -> MANIFEST (ModuleManifest) + render(ctx)
The shell (app.py) finds it without any other file changing.
Folders starting with `_` (e.g. `_template`) are skipped.
"""
from __future__ import annotations

import importlib
import importlib.util
import re
import sys
import traceback
import types
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

_ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_NS = "hydromet_modules"


@dataclass(frozen=True)
class ModuleManifest:
    id: str                       # unique, equal to the folder name, used in the URL
    title: str                    # menu title
    group: str = "General"        # menu group
    order: int = 100              # order within the group (lower first)
    icon: str | None = None       # e.g. ":material/science:", optional
    requires_engines: tuple[str, ...] = ()   # e.g. ("phreeqc",)
    cases: tuple[str, ...] = ()   # supported case ids; empty = all
    description: str = ""


@dataclass
class LoadedModule:
    manifest: ModuleManifest
    render: Callable
    path: Path


@dataclass
class BrokenModule:
    folder: str
    path: Path
    error: str


@dataclass
class DiscoveryResult:
    modules: list[LoadedModule] = field(default_factory=list)
    broken: list[BrokenModule] = field(default_factory=list)


def _validate(manifest: object, folder: str) -> ModuleManifest:
    if not isinstance(manifest, ModuleManifest):
        raise TypeError("MANIFEST must be a ModuleManifest")
    if not _ID_RE.match(manifest.id):
        raise ValueError(f"Invalid module id: {manifest.id!r}")
    if manifest.id != folder:
        raise ValueError(f"Module id ({manifest.id}) must equal the folder name ({folder})")
    if not manifest.title.strip():
        raise ValueError("Title must not be empty")
    return manifest


def _import_module_package(folder: Path):
    """Load the folder as a package (so relative imports like `from . import logic` work)
    and return its module.py. Stale copies from a previous load are dropped first."""
    if _NS not in sys.modules:
        ns = types.ModuleType(_NS)
        ns.__path__ = []  # type: ignore[attr-defined]
        sys.modules[_NS] = ns
    pkg_name = f"{_NS}.{folder.name}"
    for key in [k for k in sys.modules if k == pkg_name or k.startswith(pkg_name + ".")]:
        del sys.modules[key]
    init = folder / "__init__.py"
    if not init.exists():
        raise ImportError(f"{folder.name}/__init__.py is missing (copy it from the template)")
    pkg_spec = importlib.util.spec_from_file_location(
        pkg_name, init, submodule_search_locations=[str(folder)]
    )
    pkg = importlib.util.module_from_spec(pkg_spec)
    sys.modules[pkg_name] = pkg
    pkg_spec.loader.exec_module(pkg)
    return importlib.import_module(f"{pkg_name}.module")


def discover(modules_dir: Path) -> DiscoveryResult:
    """Find all modules under `modules_dir`. A broken module does not stop the others."""
    result = DiscoveryResult()
    seen: set[str] = set()
    for folder in sorted(p for p in Path(modules_dir).iterdir() if p.is_dir()):
        name = folder.name
        if name.startswith(("_", ".")):
            continue
        if not (folder / "module.py").exists():
            continue
        try:
            mod = _import_module_package(folder)
            manifest = _validate(getattr(mod, "MANIFEST", None), name)
            render = getattr(mod, "render", None)
            if not callable(render):
                raise TypeError("render(ctx) is not defined")
            if manifest.id in seen:
                raise ValueError(f"Duplicate module id: {manifest.id}")
            seen.add(manifest.id)
            result.modules.append(LoadedModule(manifest, render, folder))
        except Exception:  # a broken module never takes the shell down
            result.broken.append(BrokenModule(name, folder, traceback.format_exc(limit=3)))
    result.modules.sort(key=lambda m: (m.manifest.group, m.manifest.order, m.manifest.title))
    return result
