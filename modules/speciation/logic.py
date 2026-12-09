"""Table builders for the speciation page. Pure functions over core.speciation results."""
from __future__ import annotations

from core.speciation import Comparison, METALS, free_fraction, free_ion, log_gamma


def summary_rows(cmp: Comparison, metals=METALS) -> list[dict]:
    rows = []
    for r in cmp.results:
        row = {"database": r.label, "activity model": r.model}
        if r.speciation is None:
            row["note"] = r.error
            rows.append(row)
            continue
        s = r.speciation
        row["I (mol/kg)"] = round(s.ionic_strength, 3)
        for m in metals:
            ff = free_fraction(s, m)
            lg = log_gamma(s, free_ion(m))
            row[f"free {m}²⁺ %"] = None if ff is None else round(100 * ff, 1)
            row[f"log γ {m}²⁺"] = None if lg is None else round(lg, 3)
        rows.append(row)
    return rows


def distribution_rows(cmp: Comparison, metal: str, min_fraction: float = 0.005) -> list[dict]:
    """Long table: database, species, % of the metal total."""
    rows = []
    for r in cmp.ok():
        for sp, f in sorted(r.speciation.distribution(metal).items(), key=lambda kv: -kv[1]):
            if f >= min_fraction:
                rows.append({"database": r.label, "species": sp, "percent": round(100 * f, 1)})
    return rows


def saturation_rows(cmp: Comparison, min_si: float = -2.0) -> list[dict]:
    """Phases near or above saturation in any database."""
    phases: dict[str, dict] = {}
    for r in cmp.ok():
        for ph, (si, formula) in r.speciation.saturation.items():
            if si >= min_si and not ph.endswith("(g)") and ph not in ("Ice", "H2O(g)"):
                phases.setdefault(ph, {"phase": ph, "formula": formula})[r.label] = si
    return sorted(phases.values(), key=lambda d: -max(v for k, v in d.items() if k not in ("phase", "formula")))
