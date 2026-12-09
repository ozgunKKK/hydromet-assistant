"""PHREEQC adapter (pip package `phreeqc`, IPHREEQC bindings).

Database files are locked by SHA-256 in `thermo_db/lock.yaml`: if a package update
changes a .dat file, calculations refuse to run.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.resources
from pathlib import Path

import yaml

LOCK_FILE = Path(__file__).resolve().parents[2] / "thermo_db" / "lock.yaml"


def builtin_db_path(name: str) -> Path:
    return Path(str(importlib.resources.files("phreeqc") / "databases" / name))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_lock() -> dict:
    return yaml.safe_load(LOCK_FILE.read_text(encoding="utf-8"))


class DatabaseHashMismatch(RuntimeError):
    pass


class PhreeqcEngine:
    name = "phreeqc"

    def __init__(self, database: str = "phreeqc.dat") -> None:
        self.database = database

    def version(self) -> str:
        return importlib.metadata.version("phreeqc")

    def verify_database(self, database: str | None = None) -> str:
        database = database or self.database
        lock = load_lock()["databases"]
        if database not in lock:
            raise DatabaseHashMismatch(f"{database} is not in lock.yaml")
        actual = sha256(builtin_db_path(database))
        if actual != lock[database]["sha256"]:
            raise DatabaseHashMismatch(
                f"{database} changed: expected {lock[database]['sha256'][:12]}, found {actual[:12]}"
            )
        return actual

    def run(self, phreeqc_input: str, database: str | None = None) -> dict[str, list]:
        """Run PHREEQC input and return SELECTED_OUTPUT as a column dict."""
        from phreeqc import Phreeqc

        database = database or self.database
        self.verify_database(database)
        p = Phreeqc()
        if p.LoadDatabase(str(builtin_db_path(database))) != 0:
            raise RuntimeError(p.GetErrorString())
        if p.RunString(phreeqc_input) != 0:
            raise RuntimeError(p.GetErrorString())
        return p.GetSelectedOutput()
