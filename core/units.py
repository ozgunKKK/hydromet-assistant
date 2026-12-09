"""Units and thermodynamic conversions.

Physical constants come from scipy.constants (CODATA); none is typed by hand.
Calorie: the NBS tables use the thermochemical calorie; in pint 'calorie' is the thermochemical calorie.
"""
from __future__ import annotations

import math

import pint
from scipy import constants as C

ureg = pint.UnitRegistry()
Q_ = ureg.Quantity

R = C.R                                            # J mol⁻¹ K⁻¹
F = C.physical_constants["Faraday constant"][0]    # C mol⁻¹
LN10 = math.log(10.0)


def to_J_per_mol(value: float, unit: str) -> float:
    """'kJ/mol', 'kcal/mol', 'cal/mol', 'J/mol', 'eV' (per particle) -> J/mol."""
    if unit.strip() == "eV":
        return value * C.e * C.N_A
    return Q_(value, unit).to("J/mol").magnitude


def from_J_per_mol(value: float, unit: str) -> float:
    if unit.strip() == "eV":
        return value / (C.e * C.N_A)
    return Q_(value, "J/mol").to(unit).magnitude


def dG_to_logK(dG_J_per_mol: float, T_K: float = 298.15) -> float:
    """ΔG°r = −RT ln K  ->  log K = −ΔG°r / (RT ln10)."""
    return -dG_J_per_mol / (R * T_K * LN10)


def logK_to_dG(logK: float, T_K: float = 298.15) -> float:
    return -logK * R * T_K * LN10


def E_to_dG(E_V: float, n: int) -> float:
    """ΔG°r = −nFE° (for a reduction half-reaction)."""
    return -n * F * E_V


def dG_to_E(dG_J_per_mol: float, n: int) -> float:
    return -dG_J_per_mol / (n * F)


def nernst_slope(T_K: float = 298.15) -> float:
    """RT ln10 / F  (V per log unit)."""
    return R * T_K * LN10 / F
