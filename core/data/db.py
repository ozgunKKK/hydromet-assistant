"""Single access point to the data layer.

Profile rules:
    v1           : every status with a value (VERIFIED, SOURCED, DB_INHERITED, ESTIMATED, filled UNVERIFIED)
    v1-verified  : VERIFIED only
A value is always returned together with its source and status (Value object).
"""
from __future__ import annotations

import csv
import sqlite3
from dataclasses import dataclass
from pathlib import Path

SCHEMA = Path(__file__).with_name("schema.sql")
SEED_DIR = Path(__file__).with_name("seed")
DEFAULT_DB = Path(__file__).resolve().parents[2] / "hydromet.sqlite"

STATUSES = ("VERIFIED", "SOURCED", "DB_INHERITED", "ESTIMATED", "UNVERIFIED")
PROFILE_STATUSES = {
    "v1": STATUSES,
    "v1-verified": ("VERIFIED",),
}
# Import order (foreign keys)
SEED_TABLES = ("sources", "species", "thermo_props", "reactions",
               "reaction_constants", "redox_couples", "validation_cases")


@dataclass(frozen=True)
class Value:
    value: float
    unit: str
    status: str
    source_id: str | None
    location: str | None
    note: str | None

    @property
    def is_estimate(self) -> bool:
        return self.status == "ESTIMATED"


class NotAvailable(LookupError):
    """The requested value does not exist in the selected profile (e.g. unverified in v1-verified)."""


def connect(path: Path | str = DEFAULT_DB, check_same_thread: bool = True) -> sqlite3.Connection:
    con = sqlite3.connect(str(path), check_same_thread=check_same_thread)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA.read_text(encoding="utf-8"))
    return con


def _clean(row: dict) -> dict:
    return {k: (None if v is None or str(v).strip() == "" else v) for k, v in row.items()}


def import_seed(con: sqlite3.Connection, seed_dir: Path = SEED_DIR) -> dict[str, int]:
    """Import seed/<table>.csv files. A row violating a constraint aborts the whole import."""
    counts: dict[str, int] = {}
    with con:
        for table in SEED_TABLES:
            f = Path(seed_dir) / f"{table}.csv"
            if not f.exists():
                continue
            with f.open(encoding="utf-8", newline="") as fh:
                rows = [_clean(r) for r in csv.DictReader(fh)]
            for r in rows:
                cols = ", ".join(r)
                ph = ", ".join("?" for _ in r)
                con.execute(f"INSERT OR REPLACE INTO {table} ({cols}) VALUES ({ph})", list(r.values()))
            counts[table] = len(rows)
    return counts


def get_thermo(con: sqlite3.Connection, species_id: str, prop: str = "dGf",
               profile: str = "v1", T_K: float = 298.15) -> Value:
    allowed = PROFILE_STATUSES[profile]
    q = f"""SELECT * FROM thermo_props
            WHERE species_id = ? AND property = ? AND abs(T_K - ?) < 1e-6
              AND value IS NOT NULL AND status IN ({",".join("?" * len(allowed))})
            ORDER BY CASE status {" ".join(f"WHEN '{s}' THEN {i}" for i, s in enumerate(STATUSES))} END,
                     entered_at DESC
            LIMIT 1"""
    row = con.execute(q, [species_id, prop, T_K, *allowed]).fetchone()
    if row is None:
        raise NotAvailable(f"{species_id} {prop} @ {T_K} K, profile {profile}")
    return Value(row["value"], row["unit"], row["status"], row["source_id"], row["location"], row["note"])


def missing_for_profile(con: sqlite3.Connection, species_ids: list[str], prop: str = "dGf",
                        profile: str = "v1-verified") -> list[str]:
    """Species with no value in the profile (for the 'missing' list in v1-verified)."""
    out = []
    for s in species_ids:
        try:
            get_thermo(con, s, prop, profile)
        except NotAvailable:
            out.append(s)
    return out
