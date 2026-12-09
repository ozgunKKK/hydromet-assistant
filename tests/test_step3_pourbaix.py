"""Step 3: Pourbaix diagrams from our ΔG°f table, checked against analytic Nernst / mass-action results.

All expected values are computed here from the same table with core.units (CODATA constants):
the tests check that pymatgen's construction reproduces the thermodynamics, not that the data are right
(data are checked in test_step2_data.py).
"""
import math

import pytest
from pymatgen.analysis import pourbaix_diagram as pbx

from core import units as u
from core.data import db
from core.engines.pourbaix_engine import (PourbaixEngine, boundary_pH, boundary_potential, domains,
                                          stable_name)

T = 298.15
S = u.nernst_slope(T)


@pytest.fixture(scope="module")
def con():
    c = db.connect(":memory:")
    db.import_seed(c)
    return c


def G(con, sid):
    v = db.get_thermo(con, sid)
    return u.to_J_per_mol(v.value, v.unit)


@pytest.fixture(scope="module")
def cu(con):
    return PourbaixEngine().build(con, ["Cu"], concentration=1e-6)


def test_constants_patched_to_codata_and_our_water(con, cu):
    assert pbx.PREFAC == pytest.approx(S, rel=1e-12)
    assert pbx.MU_H2O == pytest.approx(u.from_J_per_mol(G(con, "H2O(l)"), "eV"), rel=1e-12)


@pytest.mark.parametrize("logc", [-6, -4, -2, 0])
def test_cu2_cu_boundary_is_nernst(con, logc):
    """Cu2+ + 2e- = Cu: E = −ΔG°r/2F + (S/2) log a(Cu2+), ΔG°r = −ΔG°f(Cu2+)."""
    res = PourbaixEngine().build(con, ["Cu"], concentration=10.0 ** logc)
    expected = G(con, "Cu+2(aq)") / (2 * u.F) + S / 2 * logc
    found = boundary_potential(res, pH=0.0, v_lo=-0.5, v_hi=1.0)
    assert found == pytest.approx(expected, abs=1e-4)
    assert stable_name(res, 0.0, found - 0.01) == "Cu(cr)"
    assert stable_name(res, 0.0, found + 0.01) == "Cu+2(aq)"


def test_cu2o_cu_boundary_slope_and_intercept(con, cu):
    """Cu2O + 2H+ + 2e- = 2Cu + H2O: E = E° − S·pH (no aqueous species, independent of concentration)."""
    dGr = G(con, "H2O(l)") - G(con, "Cu2O(cuprite)")
    E0 = -dGr / (2 * u.F)
    e8 = boundary_potential(cu, 8.0, -0.6, 0.4)
    e10 = boundary_potential(cu, 10.0, -0.8, 0.2)
    assert stable_name(cu, 8.0, e8 + 0.01) == "Cu2O(cuprite)"
    assert (e10 - e8) / 2 == pytest.approx(-S, rel=1e-3)
    assert e8 == pytest.approx(E0 - S * 8, abs=1e-4)


@pytest.mark.parametrize("logc", [-6, -3])
def test_cu2_tenorite_boundary_is_mass_action(con, logc):
    """CuO + 2H+ = Cu2+ + H2O: log K = −ΔG°r/(RT ln10); boundary pH = (log K − log a)/2."""
    res = PourbaixEngine().build(con, ["Cu"], concentration=10.0 ** logc)
    logK = u.dG_to_logK(G(con, "Cu+2(aq)") + G(con, "H2O(l)") - G(con, "CuO(tenorite)"), T)
    expected = (logK - logc) / 2
    assert boundary_pH(res, V=0.8, pH_lo=2.0, pH_hi=9.0) == pytest.approx(expected, abs=1e-4)


def test_water_lines_not_relevant_to_hull_but_domains_cover_window(cu):
    d = domains(cu)
    assert {"Cu(cr)", "Cu+2(aq)", "CuO(tenorite)", "Cu2O(cuprite)"} <= set(d)


@pytest.mark.parametrize("metal,ion", [("Zn", "Zn+2(aq)"), ("Co", "Co+2(aq)"), ("Ni", "Ni+2(aq)"),
                                       ("Cd", "Cd+2(aq)"), ("Fe", "Fe+2(aq)")])
def test_m2_m_boundary_for_all_cake_metals(con, metal, ion):
    res = PourbaixEngine().build(con, [metal], concentration=1e-6)
    expected = G(con, ion) / (2 * u.F) + S / 2 * (-6)
    found = boundary_potential(res, pH=1.0, v_lo=-1.5, v_hi=0.5)
    assert found == pytest.approx(expected, abs=1e-4)


def test_fe3_fe2_couple(con):
    """Fe3+ + e- = Fe2+ (both at the same activity): E = E°, independent of concentration."""
    res = PourbaixEngine().build(con, ["Fe"], concentration=1e-2)
    E0 = (G(con, "Fe+3(aq)") - G(con, "Fe+2(aq)")) / u.F
    assert boundary_potential(res, pH=0.0, v_lo=0.3, v_hi=1.2) == pytest.approx(E0, abs=1e-4)


def test_profile_v1_verified_has_no_data_yet(con):
    with pytest.raises(db.NotAvailable):
        PourbaixEngine().build(con, ["Cu"], profile="v1-verified")


def test_multi_element_cake_diagram_builds(con):
    res = PourbaixEngine().build(con, ["Co", "Ni", "Cu", "Zn"], concentration=1e-4)
    assert math.isfinite(res.diagram.get_hull_energy(3.0, 0.0))
    assert len(domains(res)) > 5
