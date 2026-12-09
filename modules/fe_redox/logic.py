"""Table builders for the Fe(III)/Fe(II) page."""
from __future__ import annotations

from core.redox_fe import FE3_PHASES, FeRedoxResult


def fe_species_rows(r: FeRedoxResult, min_fraction: float = 0.001) -> list[dict]:
    s = r.speciation
    total = s.element_total("Fe")
    rows = []
    for row in s.species_in("Fe"):
        f = row.molality * (2 if row.species.startswith("Fe2") else 3 if row.species.startswith("Fe3") else 1) / total
        if f >= min_fraction:
            rows.append({"species": row.species, "valence": row.group, "% of total Fe": round(100 * f, 2),
                         "molality": row.molality, "log γ": row.log_gamma})
    return sorted(rows, key=lambda d: -d["% of total Fe"])


def phase_rows(r: FeRedoxResult) -> list[dict]:
    return [{"phase": p, "formula": r.speciation.saturation[p][1], "SI": r.speciation.saturation[p][0],
             "state": "supersaturated" if r.speciation.saturation[p][0] > 0 else "undersaturated"}
            for p in FE3_PHASES if p in r.speciation.saturation]
