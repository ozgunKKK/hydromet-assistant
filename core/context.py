"""Context (ctx) passed to modules. Modules reach the core only through it."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from core import engines

DataProfile = Literal["v1", "v1-verified"]


@dataclass
class AppContext:
    profile: DataProfile = "v1"
    case_id: str = "zn_cementation_cake"
    shared: dict[str, Any] = field(default_factory=dict)  # session data shared between modules

    def engine(self, name: str) -> engines.ThermoEngine:
        return engines.get(name)

    @property
    def available_engines(self) -> list[str]:
        return engines.names()
