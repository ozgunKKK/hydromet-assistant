"""Unit and conversion tests: analytic identities only, no numbers from memory."""
import math

import pytest
from scipy import constants as C

from core import units as u


@pytest.mark.parametrize("unit", ["kJ/mol", "kcal/mol", "cal/mol", "J/mol", "eV"])
def test_energy_round_trip(unit):
    x = -123.456
    assert u.from_J_per_mol(u.to_J_per_mol(x, unit), unit) == pytest.approx(x, rel=1e-12)


def test_kcal_is_thermochemical_calorie():
    # The thermochemical calorie is 4.184 J by definition (a unit definition, not a thermodynamic constant).
    assert u.to_J_per_mol(1, "kcal/mol") == pytest.approx(4184.0, rel=1e-12)


def test_ev_per_particle_uses_codata():
    assert u.to_J_per_mol(1, "eV") == pytest.approx(C.e * C.N_A, rel=1e-12)
    assert u.to_J_per_mol(1, "eV") / u.F == pytest.approx(1.0, rel=1e-6)  # 1 eV/particle = F J/mol


@pytest.mark.parametrize("T", [273.15, 298.15, 333.15, 363.15])
def test_dG_logK_round_trip_and_sign(T):
    assert u.logK_to_dG(u.dG_to_logK(-50_000, T), T) == pytest.approx(-50_000)
    assert u.dG_to_logK(-1.0, T) > 0           # ΔG < 0  ->  K > 1
    assert u.dG_to_logK(0.0, T) == 0           # ΔG = 0  ->  K = 1


def test_E_dG_logK_consistency():
    # log K = nFE/(RT ln10) must agree along both paths
    E, n, T = 0.3, 2, 298.15
    via_dG = u.dG_to_logK(u.E_to_dG(E, n), T)
    direct = n * E / u.nernst_slope(T)
    assert via_dG == pytest.approx(direct, rel=1e-12)
    assert u.dG_to_E(u.E_to_dG(E, n), n) == pytest.approx(E)


def test_nernst_slope_definition():
    T = 298.15
    assert u.nernst_slope(T) == pytest.approx(C.R * T * math.log(10) / u.F, rel=1e-15)
    assert u.nernst_slope(2 * T) == pytest.approx(2 * u.nernst_slope(T))
