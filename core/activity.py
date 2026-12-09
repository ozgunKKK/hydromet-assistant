"""Activity-coefficient equations, for teaching and for checking PHREEQC.

The equations are the ones PHREEQC implements. Every parameter (A, B, B-dot, ion size) is read from a
PHREEQC database file at run time, never typed here. PHREEQC's own output is the validation:
tests/test_step4_speciation.py recomputes PHREEQC's log γ with these functions.

  ideal          log γ = 0
  limiting DH    log γ = -A z² √I                                    (what '-gamma 0 0' gives)
  Davies         log γ = -A z² (√I / (1 + √I) - 0.3 I)
  B-dot          log γ = -A z² √I / (1 + B å √I) + Ḃ I               (LLNL / Thermoddem files)

SIT and Pitzer need ion-pair interaction parameters, so they are only shown through PHREEQC results.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from core.engines.phreeqc_engine import builtin_db_path

# The 0.3 in the Davies equation is part of the equation's definition (Davies 1962, "Ion Association"),
# as implemented in PHREEQC (Parkhurst & Appelo 2013, TM 6-A43, eq. 18). Test: davies() reproduces
# PHREEQC's log γ(Zn+2) in minteq.v4.dat.
DAVIES_LINEAR = 0.3


@dataclass(frozen=True)
class DHParameters:
    A: float        # kg^0.5 mol^-0.5
    B: float        # kg^0.5 mol^-0.5 Å^-1
    bdot: float     # kg mol^-1
    database: str
    temperature_C: float


def _numbers(lines: list[str]) -> list[float]:
    out: list[float] = []
    for line in lines:
        out += [float(x) for x in line.split()]
    return out


def dh_parameters(database: str = "llnl.dat", temperature_C: float = 25.0) -> DHParameters:
    """Debye–Hückel A, B and B-dot from a database's LLNL_AQUEOUS_MODEL_PARAMETERS block, interpolated
    linearly in T (the same block PHREEQC reads)."""
    text = builtin_db_path(database).read_text(encoding="utf-8", errors="replace").splitlines()
    try:
        start = next(i for i, l in enumerate(text) if l.strip() == "LLNL_AQUEOUS_MODEL_PARAMETERS")
    except StopIteration as exc:
        raise ValueError(f"{database} has no LLNL_AQUEOUS_MODEL_PARAMETERS block") from exc
    blocks: dict[str, list[str]] = {}
    key = None
    for line in text[start + 1:]:
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("-"):
            key = s.split()[0]
            blocks[key] = [s[len(key):]] if len(s.split()) > 1 else []
            continue
        if s[0].isalpha():
            break
        if key:
            blocks[key].append(s)
    temps = _numbers(blocks["-temperatures"])
    n = len(temps)

    def at(name: str) -> float:
        return float(np.interp(temperature_C, temps, _numbers(blocks[name])[:n]))

    return DHParameters(at("-dh_a"), at("-dh_b"), at("-bdot"), database, temperature_C)


def ion_size(species: str, database: str = "llnl.dat") -> float:
    """Ion-size parameter å (Å) from a species' -llnl_gamma line."""
    lines = builtin_db_path(database).read_text(encoding="utf-8", errors="replace").splitlines()
    for i, line in enumerate(lines):
        if line.strip().replace(" ", "") == f"{species}={species}":
            for nxt in lines[i + 1:i + 6]:
                if nxt.strip().startswith("-llnl_gamma"):
                    return float(nxt.split()[1])
    raise KeyError(f"No -llnl_gamma for {species} in {database}")


def ideal(I, z):
    return np.zeros_like(np.asarray(I, dtype=float))


def limiting_dh(I, z, A):
    return -A * z**2 * np.sqrt(I)


def davies(I, z, A):
    s = np.sqrt(I)
    return -A * z**2 * (s / (1 + s) - DAVIES_LINEAR * np.asarray(I))


def bdot(I, z, A, B, a_ion, b_dot):
    s = np.sqrt(I)
    return -A * z**2 * s / (1 + B * a_ion * s) + b_dot * np.asarray(I)


def ionic_strength(molalities_and_charges: list[tuple[float, int]]) -> float:
    return 0.5 * sum(m * z**2 for m, z in molalities_and_charges)


def log_gamma_curves(z: int = 2, species: str = "Zn+2", I_max: float = 3.0, n: int = 120,
                     database: str = "llnl.dat") -> dict[str, np.ndarray]:
    """log γ vs I for one ion with the analytic models; parameters from `database`."""
    p = dh_parameters(database)
    a_ion = ion_size(species, database)
    I = np.linspace(1e-4, I_max, n)
    return {
        "I": I,
        "ideal": ideal(I, z),
        "limiting Debye-Hückel": limiting_dh(I, z, p.A),
        "Davies": davies(I, z, p.A),
        f"B-dot (å = {a_ion:g} Å)": bdot(I, z, p.A, p.B, a_ion, p.bdot),
    }


def gamma_from_log(log_g: float) -> float:
    return math.pow(10.0, log_g)
