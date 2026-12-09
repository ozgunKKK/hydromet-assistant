"""Cross-checks of the ΔG°f table against independent compilations (step 2 validation).

Each check returns rows with our value, the independent value and the difference, so the same
code feeds the tests and the generated report docs/consistency_step2.md.
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from core import units as u
from core.data import db
from core.data.phreeqc_dat import PHASE_KEY, get_phase
from core.engines.phreeqc_engine import builtin_db_path

T0 = 298.15


@dataclass
class Check:
    name: str
    ours: float          # log K or kJ/mol, see unit
    independent: float
    unit: str
    independent_source: str

    @property
    def diff(self) -> float:
        return self.ours - self.independent


def _g(con, sid, profile="v1") -> float:
    v = db.get_thermo(con, sid, "dGf", profile)
    return u.to_J_per_mol(v.value, v.unit)


def species_log_k(db_file: str, reaction_regex: str) -> float:
    """log_k of a SOLUTION_SPECIES reaction matched by regex (first match)."""
    lines = Path(builtin_db_path(db_file)).read_text(encoding="utf-8-sig", errors="replace").splitlines()
    pat = re.compile(reaction_regex)
    for i, line in enumerate(lines):
        if pat.search(line.split("#", 1)[0]):
            for nxt in lines[i + 1:i + 8]:
                c = nxt.split("#", 1)[0].strip()
                if c.lower().startswith("log_k"):
                    return float(c.split()[1])
    raise KeyError(reaction_regex)


def o2_gas_to_aq_log_k(db_file: str = "llnl.dat") -> float:
    """log K of O2(g) = O2(aq) from the database's O2(g) phase."""
    ph = get_phase(db_file, "O2(g)")
    assert ph.stoich == {PHASE_KEY: -1.0, "O2": 1.0}, ph.reaction
    return ph.log_k


def water_check(con: sqlite3.Connection, db_file: str = "llnl.dat") -> Check:
    # 2H2O = O2(aq) + 4H+ + 4e- (K1);  O2(g) = O2(aq) (K2)  ->  2H2O = O2(g) + 4H+ + 4e-: log K1 − log K2
    k1 = species_log_k(db_file, r"^\s*2\s*H2O\s*=\s*O2\s*\+\s*4\s*H\+\s*\+\s*4\s*e-")
    k2 = o2_gas_to_aq_log_k(db_file)
    g_indep = -u.logK_to_dG(k1 - k2, T0) / 2      # ΔG°r = −2ΔG°f(H2O)
    return Check("ΔG°f H2O(l)", _g(con, "H2O(l)") / 1000, g_indep / 1000, "kJ/mol", f"{db_file}: O2 master reaction + O2(g)")


METAL_PHASES = {"Zn": "Zn+2(aq)", "Co": "Co+2(aq)", "Ni": "Ni+2(aq)", "Cu": "Cu+2(aq)",
                "Cd": "Cd+2(aq)", "Fe": "Fe+2(aq)"}


def metal_dissolution_checks(con: sqlite3.Connection, db_file: str = "llnl.dat") -> list[Check]:
    """M(cr) + 2H+ + ½O2(g) = M+2 + H2O: log K from our table vs the database's metal phase."""
    k2 = o2_gas_to_aq_log_k(db_file)
    out = []
    for metal, ion in METAL_PHASES.items():
        ph = get_phase(db_file, metal)
        assert ph.stoich.get("O2") == -0.5 and ph.stoich.get("H+") == -2.0, ph.reaction
        indep = ph.log_k + 0.5 * k2                       # switch O2(aq) -> O2(g)
        ours = u.dG_to_logK(_g(con, ion) + _g(con, "H2O(l)"), T0)
        out.append(Check(f"log K {metal}(cr) + 2H⁺ + ½O₂(g) = {metal}²⁺ + H₂O", ours, indep, "log K", db_file))
    return out


# Thermoddem solids that also have an OBIGT ΔG°f in the case file: derive and compare.
OVERLAP = {"Zincite": "ZnO(zincite)", "Goethite": "FeOOH(goethite)", "Tenorite": "CuO(tenorite)",
           "Bunsenite": "NiO(bunsenite)", "Monteponite": "CdO(monteponite)", "Co(OH)2(pink-pc)": "Co(OH)2(cr)",
           "Cd(OH)2": "Cd(OH)2(cr)", "CoO": "CoO(cr)"}


def thermoddem_vs_obigt(con: sqlite3.Connection,
                        db_file: str = "PHREEQC_ThermoddemV1.10_15Dec2020.dat") -> list[Check]:
    """Shows how far the mixed-compilation derivation drifts from a direct OBIGT value."""
    out = []
    for phase, sid in OVERLAP.items():
        ph = get_phase(db_file, phase)
        others = {({"H+": "H+(aq)", "H2O": "H2O(l)"}.get(k, f"{k}(aq)")): v for k, v in ph.stoich.items() if k != PHASE_KEY}
        derived = sum(v * _g(con, k) for k, v in others.items()) - u.logK_to_dG(ph.log_k, T0)
        out.append(Check(f"ΔG°f {sid}", derived / 1000, _g(con, sid) / 1000, "kJ/mol",
                         f"derived from {db_file} {phase} vs OBIGT"))
    return out


def validation_case_checks(con: sqlite3.Connection) -> list[tuple[Check, float]]:
    """Literature values stored in validation_cases, compared with the table.
    Returns (check, tolerance) pairs; values and tolerance are in the case's own unit."""
    import json

    out = []
    for row in con.execute("SELECT * FROM validation_cases ORDER BY id"):
        exp = json.loads(row["expected_json"])
        if exp.get("property") != "dGf":
            continue
        ours_J = _g(con, exp["species_id"])
        ours = u.from_J_per_mol(ours_J, exp["unit"])
        out.append((Check(f"ΔG°f {exp['species_id']} vs {row['id']}", ours, exp["value"], exp["unit"],
                          f"{row['source_id']}, {row['location']}"), row["tolerance"]))
    return out
