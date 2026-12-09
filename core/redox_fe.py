"""Fe(III)/Fe(II) redox in sulfate leach liquors.

Three levels, shown side by side so the user sees what each simplification costs:
  1. ideal Nernst: E = E° + S·log(c_Fe(III) / c_Fe(II)), E° from the ΔG°f table (concentration = activity)
  2. full speciation: PHREEQC (default database) with sulfate/hydroxo complexes and activity coefficients
  3. apparent formal potential E°' = Eh − S·log(c_Fe(III)/c_Fe(II)) from (2), as a function of sulfate

E° here is for Fe³⁺ + e⁻ = Fe²⁺. All numbers come from the table or the PHREEQC database; none typed here.
"""
from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass

from core import units as u
from core.data import db
from core.engines.phreeqc_engine import PhreeqcEngine
from core.engines.phreeqc_output import Speciation
from core.speciation import DEFAULT_DATABASE

COUPLE = "Fe(2)/Fe(3)"
FE3_PHASES = ("Ferrihydrite(2L)", "Ferrihydrite(6L)", "Goethite", "Hematite", "Jarosite(H)", "Schwertmannite")


def standard_potential(con: sqlite3.Connection, profile: str = "v1", T_K: float = 298.15) -> tuple[float, list]:
    """E°(Fe³⁺/Fe²⁺) from the table's ΔG°f values. Returns (E° V, [Value, Value])."""
    g2 = db.get_thermo(con, "Fe+2(aq)", "dGf", profile)
    g3 = db.get_thermo(con, "Fe+3(aq)", "dGf", profile)
    dG = u.to_J_per_mol(g2.value, g2.unit) - u.to_J_per_mol(g3.value, g3.unit)
    return u.dG_to_E(dG, 1), [g2, g3]


def reference_potential(con: sqlite3.Connection) -> tuple[float, float, str]:
    """E° from Parker & Khodakovskii (1995) via the validation_cases table: (E°, ± V, location)."""
    rows = {r[0]: (json.loads(r[1]), r[2]) for r in con.execute(
        "SELECT id, expected_json, location FROM validation_cases WHERE id IN ('PK1995_Fe2','PK1995_Fe3')")}
    e2, e3 = rows["PK1995_Fe2"][0], rows["PK1995_Fe3"][0]
    dG = u.to_J_per_mol(e2["value"], e2["unit"]) - u.to_J_per_mol(e3["value"], e3["unit"])
    unc = math.hypot(e2["uncertainty"], e3["uncertainty"]) * 1000 / u.F
    return u.dG_to_E(dG, 1), unc, f"PK1995 {rows['PK1995_Fe2'][1]}"


def nernst_ideal(E0: float, fe3: float, fe2: float, T_K: float = 298.15) -> float:
    return E0 + u.nernst_slope(T_K) * math.log10(fe3 / fe2)


def ratio_ideal(E0: float, Eh: float, T_K: float = 298.15) -> float:
    """c_Fe(III)/c_Fe(II) from ideal Nernst."""
    return 10 ** ((Eh - E0) / u.nernst_slope(T_K))


@dataclass
class FeRedoxResult:
    Eh: float                 # V vs SHE
    fe3_total: float
    fe2_total: float
    speciation: Speciation
    T_K: float

    @property
    def ratio(self) -> float:
        return self.fe3_total / self.fe2_total

    @property
    def formal_potential(self) -> float:
        """Apparent E°' = Eh − S·log(c_Fe(III)/c_Fe(II)) in this medium."""
        return self.Eh - u.nernst_slope(self.T_K) * math.log10(self.ratio)

    @property
    def standard_potential_phreeqc(self) -> float:
        """E° implied by the database: Eh − S·log(a_Fe³⁺/a_Fe²⁺), independent of complexation."""
        a3 = self.speciation.row("Fe+3").activity
        a2 = self.speciation.row("Fe+2").activity
        return self.Eh - u.nernst_slope(self.T_K) * math.log10(a3 / a2)

    def fe3_phases(self) -> dict[str, tuple[float, str]]:
        return {k: v for k, v in self.speciation.saturation.items() if k in FE3_PHASES}


def _background(background: dict[str, float] | None) -> dict[str, float]:
    bg = dict(background or {})
    bg.setdefault("S(6)", 0.0)
    return bg


def eh_from_ratio(fe3: float, fe2: float, pH: float, temp_C: float = 25.0,
                  background: dict[str, float] | None = None, database: str = DEFAULT_DATABASE) -> FeRedoxResult:
    """Eh of a liquor with given Fe(III) and Fe(II) totals (mol/kgw), via PHREEQC's redox-couple output."""
    totals = {k: v for k, v in _background(background).items() if k != "S(6)"}
    totals.update({"Fe(2)": fe2, "Fe(3)": fe3})
    totals["S(6)"] = max(_background(background)["S(6)"], sum(totals.values()) * 1.5)  # guess; charge balance
    s = PhreeqcEngine(database).speciate(totals, pH, temp_C=temp_C, redox=COUPLE)
    _, Eh = s.redox_couples[COUPLE]
    return FeRedoxResult(Eh, s.totals["Fe(3)"], s.totals["Fe(2)"], s, temp_C + 273.15)


def ratio_from_eh(Eh: float, fe_total: float, pH: float, temp_C: float = 25.0,
                  background: dict[str, float] | None = None, database: str = DEFAULT_DATABASE) -> FeRedoxResult:
    """Fe(III)/Fe(II) split of a total Fe at a fixed Eh (PHREEQC distributes valences by pe)."""
    T_K = temp_C + 273.15
    totals = {k: v for k, v in _background(background).items() if k != "S(6)"}
    totals["Fe"] = fe_total
    totals["S(6)"] = max(_background(background)["S(6)"], sum(totals.values()) * 1.5)
    s = PhreeqcEngine(database).speciate(totals, pH, temp_C=temp_C, pe=Eh / u.nernst_slope(T_K))
    return FeRedoxResult(Eh, s.totals.get("Fe(3)", 0.0), s.totals.get("Fe(2)", 0.0), s, T_K)


def formal_potential_sweep(zn_values, pH: float = 1.5, fe: float = 0.01, temp_C: float = 25.0,
                           database: str = DEFAULT_DATABASE) -> list[tuple[float, float, float]]:
    """E°' vs ZnSO4 background at Fe(III) = Fe(II) = fe. Returns [(Zn, E°', I)]."""
    out = []
    for zn in zn_values:
        r = eh_from_ratio(fe, fe, pH, temp_C, {"Zn": float(zn)} if zn > 0 else None, database)
        out.append((float(zn), r.formal_potential, r.speciation.ionic_strength))
    return out


def precipitation_onset_pH(phase: str, fe3: float, fe2: float = 1e-6, temp_C: float = 25.0,
                           background: dict[str, float] | None = None, database: str = DEFAULT_DATABASE,
                           pH_lo: float = 0.0, pH_hi: float = 6.0, tol: float = 0.005) -> float | None:
    """Lowest pH where SI(phase) = 0 for the given Fe(III) total (bisection; SI rises with pH).
    None if the phase is undersaturated over the whole range, pH_lo if already supersaturated there."""
    def si(pH):
        return eh_from_ratio(fe3, fe2, pH, temp_C, background, database).speciation.saturation[phase][0]

    lo, hi = si(pH_lo), si(pH_hi)
    if lo >= 0:
        return pH_lo
    if hi < 0:
        return None
    a, b = pH_lo, pH_hi
    while b - a > tol:
        m = 0.5 * (a + b)
        if si(m) < 0:
            a = m
        else:
            b = m
    return 0.5 * (a + b)


def formal_potential_in(medium: dict[str, float], database: str = DEFAULT_DATABASE, fe: float = 1e-3,
                        temp_C: float = 25.0) -> FeRedoxResult:
    """E°' in a medium given as totals (e.g. {'S(6)': 1.0} = 1 mol/kg H2SO4); pH set by charge balance,
    trace Fe(III) = Fe(II) = fe."""
    totals = dict(medium)
    totals.update({"Fe(2)": fe, "Fe(3)": fe})
    s = PhreeqcEngine(database).speciate(totals, 0.0, temp_C=temp_C, charge_balance="pH", redox=COUPLE)
    return FeRedoxResult(s.redox_couples[COUPLE][1], s.totals["Fe(3)"], s.totals["Fe(2)"], s, temp_C + 273.15)


@dataclass
class FormalCheck:
    case_id: str
    database: str
    computed: float
    measured: float
    tolerance: float
    source: str

    @property
    def passed(self) -> bool:
        return abs(self.computed - self.measured) <= self.tolerance


def formal_potential_checks(con: sqlite3.Connection, databases) -> list[FormalCheck]:
    """Every E_formal validation case in the table, recomputed with each database."""
    out = []
    for cid, ej, tol, src, loc in con.execute(
            "SELECT id, expected_json, tolerance, source_id, location FROM validation_cases"):
        exp = json.loads(ej)
        if exp.get("property") != "E_formal":
            continue
        for d in databases:
            r = formal_potential_in(exp["medium"], d)
            out.append(FormalCheck(cid, d, r.formal_potential, exp["value"], tol, f"{src}, {loc}"))
    return out
