"""Context (ctx) passed to modules. Modules reach the core only through it."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Any, Literal

from core import engines
from core.data import db as _db

DataProfile = Literal["v1", "v1-verified"]


@dataclass
class AppContext:
    profile: DataProfile = "v1"
    case_id: str = "zn_cementation_cake"
    shared: dict[str, Any] = field(default_factory=dict)  # session data shared between modules
    _con: sqlite3.Connection | None = field(default=None, repr=False)

    def db(self) -> sqlite3.Connection:
        """Read-only working copy of the data: an in-memory database built from the seed CSVs.
        (A persistent database for user-entered values comes with the data page.)"""
        if self._con is None:
            self._con = _db.connect(":memory:", check_same_thread=False)
            _db.import_seed(self._con)
        return self._con

    def engine(self, name: str) -> engines.ThermoEngine:
        return engines.get(name)

    @property
    def available_engines(self) -> list[str]:
        return engines.names()
