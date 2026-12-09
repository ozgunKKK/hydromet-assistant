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


class ElementNotInDatabase(ValueError):
    """PHREEQC silently drops elements that a database does not define; we refuse instead."""


def activity_model(database: str) -> str:
    """Activity model a database uses, read from the database file's own keyword blocks."""
    text = builtin_db_path(database).read_text(encoding="utf-8", errors="replace")
    keywords = {line.split()[0] for line in text.splitlines() if line[:1].isalpha()}
    if "PITZER" in keywords:
        return "Pitzer"
    if "SIT" in keywords:
        return "SIT"
    if "LLNL_AQUEOUS_MODEL_PARAMETERS" in keywords:
        return "B-dot"
    return "Davies / WATEQ Debye-Hückel"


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

    def run_text(self, phreeqc_input: str, database: str | None = None) -> str:
        """Run PHREEQC input and return the full text output."""
        from phreeqc import Phreeqc

        database = database or self.database
        self.verify_database(database)
        p = Phreeqc()
        if p.LoadDatabase(str(builtin_db_path(database))) != 0:
            raise RuntimeError(p.GetErrorString())
        p.SetOutputStringOn(True)
        if p.RunString(phreeqc_input) != 0:
            raise RuntimeError(p.GetErrorString())
        return p.GetOutputString()

    def speciate(self, totals: dict[str, float], pH: float, temp_C: float = 25.0, pe: float | None = None,
                 charge_balance: str | None = "S(6)", database: str | None = None,
                 extra_lines: str = "", redox: str | None = None):
        """Equilibrium speciation of one solution.

        totals: element (PHREEQC master names, e.g. 'Zn', 'Fe(2)', 'S(6)') -> mol/kgw
        pe: fixed pe; None keeps PHREEQC's default
        redox: couple that defines pe for distributing total elements, e.g. 'Fe(2)/Fe(3)'; its Eh is reported
               in Speciation.redox_couples
        charge_balance: element adjusted to charge balance, 'pH' to adjust pH (None = no adjustment)
        Returns core.engines.phreeqc_output.Speciation.
        """
        from core.engines.phreeqc_output import parse

        lines = ["SOLUTION 1", f"    temp {temp_C}",
                 f"    pH {pH}" + (" charge" if charge_balance == "pH" else ""), "    units mol/kgw"]
        if pe is not None:
            lines.append(f"    pe {pe}")
        if redox:
            lines.append(f"    redox {redox}")
        for el, c in totals.items():
            lines.append(f"    {el} {c:.10g}" + (" charge" if el == charge_balance else ""))
        lines += [extra_lines, "END"]
        result = parse(self.run_text("\n".join(lines), database))
        missing = [el for el, c in totals.items()
                   if c > 0 and result.element_total(el.split("(")[0]) == 0]
        if missing:
            raise ElementNotInDatabase(f"{database or self.database} does not define: {', '.join(missing)}")
        return result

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
