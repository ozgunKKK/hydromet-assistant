"""Pluggable calculation engines. A module asks for an engine by name and does not
know which library runs behind it."""
from __future__ import annotations

from typing import Callable, Protocol, runtime_checkable


@runtime_checkable
class ThermoEngine(Protocol):
    name: str

    def version(self) -> str: ...


_FACTORIES: dict[str, Callable[[], ThermoEngine]] = {}
_INSTANCES: dict[str, ThermoEngine] = {}


def register(name: str, factory: Callable[[], ThermoEngine]) -> None:
    _FACTORIES[name] = factory


def names() -> list[str]:
    return sorted(_FACTORIES)


def get(name: str) -> ThermoEngine:
    if name not in _FACTORIES:
        raise KeyError(f"Unknown engine: {name}. Available: {names()}")
    if name not in _INSTANCES:
        _INSTANCES[name] = _FACTORIES[name]()
    return _INSTANCES[name]


def _register_builtin() -> None:
    from core.engines.phreeqc_engine import PhreeqcEngine

    from core.engines.pourbaix_engine import PourbaixEngine

    register("phreeqc", PhreeqcEngine)
    register("pourbaix", PourbaixEngine)


_register_builtin()
