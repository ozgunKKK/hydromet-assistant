"""pymatgen Pourbaix adapter, fed with ΔG°f values from our SQLite table (25 °C only).

pymatgen hard-codes two constants in pymatgen.analysis.pourbaix_diagram:
  PREFAC = 0.0591   (RT ln10 / F, rounded)
  MU_H2O            (ΔG°f of liquid water, eV, from pymatgen's own data)
For consistency with our data both are replaced, at import of this module, by
  PREFAC  = core.units.nernst_slope(298.15)          (CODATA constants)
  MU_H2O  = ΔG°f(H2O(l)) of our table                 (set per diagram, see _set_water)
The patch is process-wide; nothing else in this app uses pymatgen's Pourbaix code.
"""
from __future__ import annotations

import importlib.metadata
import sqlite3
from dataclasses import dataclass, field

import numpy as np
from pymatgen.analysis import pourbaix_diagram as pbx
from pymatgen.analysis.phase_diagram import PDEntry
from pymatgen.core import Composition
from pymatgen.core.ion import Ion

from core import units as u
from core.data import db

T_REF = 298.15
pbx.PREFAC = u.nernst_slope(T_REF)

# Species handled implicitly by the Pourbaix formalism (H+, e-, H2O, O2/H2 references)
IMPLICIT = {"H2O(l)", "H+(aq)", "OH-(aq)", "O2(g)", "H2(g)"}


def _eV(value: float, unit: str) -> float:
    return u.from_J_per_mol(u.to_J_per_mol(value, unit), "eV")


def _set_water(con: sqlite3.Connection, profile: str) -> float:
    w = db.get_thermo(con, "H2O(l)", "dGf", profile)
    mu = _eV(w.value, w.unit)
    pbx.MU_H2O = mu
    return mu


@dataclass
class EntryInfo:
    species_id: str
    formula: str
    phase: str
    dGf_eV: float
    status: str
    source_id: str | None


@dataclass
class PourbaixResult:
    diagram: pbx.PourbaixDiagram
    entries: list[EntryInfo]
    skipped: list[str] = field(default_factory=list)   # no value in the selected profile
    elements: tuple[str, ...] = ()
    concentration: float = 1e-6


class PourbaixEngine:
    name = "pourbaix"

    def version(self) -> str:
        return importlib.metadata.version("pymatgen")

    def build(self, con: sqlite3.Connection, elements: list[str], concentration: float = 1e-6,
              profile: str = "v1", comp: dict[str, float] | None = None,
              exclude: set[str] | None = None) -> PourbaixResult:
        """Pourbaix diagram for the given metals + H2O. Species containing S are left out (metal–H2O system).

        concentration: activity (= concentration, ideal) of every aqueous metal species, mol/kg.
        comp: element ratio for multi-element diagrams (default equal).
        """
        _set_water(con, profile)
        elements = sorted(set(elements))
        allowed = set(elements) | {"H", "O"}
        exclude = exclude or set()
        rows = con.execute("SELECT id, formula, phase FROM species ORDER BY id").fetchall()
        entries, infos, skipped = [], [], []
        for r in rows:
            sid, formula, phase = r["id"], r["formula"], r["phase"]
            if sid in IMPLICIT or sid in exclude or phase == "g":
                continue
            comp_obj = Ion.from_formula(formula).composition if phase == "aq" else Composition(formula)
            els = {e.symbol for e in comp_obj.elements}
            if not els <= allowed or not (els & set(elements)):
                continue
            try:
                v = db.get_thermo(con, sid, "dGf", profile)
            except db.NotAvailable:
                skipped.append(sid)
                continue
            g = _eV(v.value, v.unit)
            if phase == "aq":
                e = pbx.PourbaixEntry(pbx.IonEntry(Ion.from_formula(formula), g, name=sid), entry_id=sid,
                                      concentration=concentration)
            else:
                e = pbx.PourbaixEntry(PDEntry(Composition(formula), g, name=sid), entry_id=sid)
            entries.append(e)
            infos.append(EntryInfo(sid, formula, phase, g, v.status, v.source_id))
        if not entries:
            raise db.NotAvailable(f"No data for {elements} in profile {profile}")
        comp_dict = comp or {e: 1.0 / len(elements) for e in elements}
        # conc_dict must be given: pymatgen otherwise resets every ion to 1e-6
        diagram = pbx.PourbaixDiagram(entries, comp_dict=comp_dict if len(elements) > 1 else None,
                                      conc_dict={e: concentration for e in elements}, filter_solids=True)
        return PourbaixResult(diagram, infos, skipped, tuple(elements), concentration)


def stable_name(result: PourbaixResult, pH: float, V: float) -> str:
    entry = result.diagram.get_stable_entry(pH, V)
    if isinstance(entry, pbx.MultiEntry):
        return " + ".join(sorted(e.entry_id for e in entry.entry_list))
    return entry.entry_id


def boundary_potential(result: PourbaixResult, pH: float, v_lo: float, v_hi: float, tol: float = 1e-6) -> float:
    """Potential at which the stable phase changes between v_lo and v_hi (bisection)."""
    a, b = stable_name(result, pH, v_lo), stable_name(result, pH, v_hi)
    if a == b:
        raise ValueError(f"No boundary between {v_lo} and {v_hi} V at pH {pH}: {a}")
    lo, hi = v_lo, v_hi
    while hi - lo > tol:
        mid = 0.5 * (lo + hi)
        if stable_name(result, pH, mid) == a:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def boundary_pH(result: PourbaixResult, V: float, pH_lo: float, pH_hi: float, tol: float = 1e-6) -> float:
    a, b = stable_name(result, pH_lo, V), stable_name(result, pH_hi, V)
    if a == b:
        raise ValueError(f"No boundary between pH {pH_lo} and {pH_hi} at {V} V: {a}")
    lo, hi = pH_lo, pH_hi
    while hi - lo > tol:
        mid = 0.5 * (lo + hi)
        if stable_name(result, mid, V) == a:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def domains(result: PourbaixResult, limits=((-2.0, 16.0), (-2.0, 2.5))) -> dict[str, np.ndarray]:
    """Stable-domain polygons {name: vertices (pH, V)} for plotting."""
    lim = [list(limits[0]), list(limits[1])]
    out = {}
    for entry, verts in result.diagram.get_pourbaix_domains(result.diagram.stable_entries, limits=lim)[1].items():
        name = (" + ".join(sorted(e.entry_id for e in entry.entry_list))
                if isinstance(entry, pbx.MultiEntry) else entry.entry_id)
        v = np.asarray(verts, dtype=float)
        c = v.mean(axis=0)                                    # domains are convex: order by angle
        out[name] = v[np.argsort(np.arctan2(v[:, 1] - c[1], v[:, 0] - c[0]))]
    return out
