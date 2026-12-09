"""Pourbaix page calculations (no Streamlit)."""
from __future__ import annotations

import numpy as np

from core import units as u
from core.data import db


def water_lines(con, profile: str, pH: np.ndarray) -> dict[str, np.ndarray]:
    """H2O stability limits at 25 °C, p(H2) = p(O2) = 1 bar, from the table's ΔG°f(H2O).

    2H+ + 2e- = H2(g):        E = −S·pH                       (ΔG°f(H+) = ΔG°f(H2) = 0)
    O2(g) + 4H+ + 4e- = 2H2O: E = −ΔG°f(H2O)/(2F) − S·pH
    """
    v = db.get_thermo(con, "H2O(l)", "dGf", profile)
    g_w = u.to_J_per_mol(v.value, v.unit)
    S = u.nernst_slope(298.15)
    return {"H2/H2O": -S * pH, "H2O/O2": -g_w / (2 * u.F) - S * pH}


def label_point(vertices: np.ndarray) -> tuple[float, float]:
    """A point inside a convex domain for its label (vertex mean)."""
    return float(vertices[:, 0].mean()), float(vertices[:, 1].mean())


def species_table(result) -> list[dict]:
    return [{"species": e.species_id, "phase": e.phase, "ΔG°f / eV": round(e.dGf_eV, 4),
             "status": e.status, "source": e.source_id} for e in result.entries]
