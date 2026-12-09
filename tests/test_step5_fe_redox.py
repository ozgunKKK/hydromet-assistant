"""Step 5: Fe(III)/Fe(II) redox."""
import math

import pytest

from core import redox_fe as rf
from core import units as u
from core.context import AppContext
from core.speciation import COMPARE_DATABASES, DEFAULT_DATABASE

BG = {"Zn": 0.3}


@pytest.fixture(scope="module")
def con():
    return AppContext().db()


def test_E0_table_matches_parker_khodakovskii(con):
    E0, _ = rf.standard_potential(con)
    ref, unc, _ = rf.reference_potential(con)
    assert E0 == pytest.approx(ref, abs=unc)
    assert E0 == pytest.approx(ref, abs=0.002)


def test_E0_implied_by_every_database_matches_table(con):
    """Eh − S·log(a_Fe3+/a_Fe2+) is the database's E°, whatever the complexation."""
    E0, _ = rf.standard_potential(con)
    for d in COMPARE_DATABASES:
        r = rf.eh_from_ratio(0.01, 0.01, 1.5, background=BG, database=d)
        assert r.standard_potential_phreeqc == pytest.approx(E0, abs=0.005), d


def test_ideal_nernst_slope():
    S = u.nernst_slope(298.15)
    assert rf.nernst_ideal(0.77, 10.0, 1.0) - rf.nernst_ideal(0.77, 1.0, 1.0) == pytest.approx(S)
    assert rf.ratio_ideal(0.77, rf.nernst_ideal(0.77, 3.0, 2.0)) == pytest.approx(1.5)


def test_eh_and_ratio_are_inverse():
    a = rf.eh_from_ratio(0.004, 0.016, 1.5, background=BG)
    b = rf.ratio_from_eh(a.Eh, 0.02, 1.5, background=BG)
    assert b.fe3_total == pytest.approx(0.004, rel=0.01)
    assert b.fe2_total == pytest.approx(0.016, rel=0.01)


def test_sulfate_lowers_eh_below_ideal(con):
    E0, _ = rf.standard_potential(con)
    r = rf.eh_from_ratio(0.01, 0.01, 1.5, background=BG)
    assert r.Eh < rf.nernst_ideal(E0, 0.01, 0.01) - 0.05      # Fe(III)-sulfate complexes
    pts = rf.formal_potential_sweep([0.0, 1.0], pH=1.5)
    assert pts[1][1] < pts[0][1]                              # more sulfate, lower E°'


def test_default_database_reproduces_measured_formal_potential(con):
    checks = [c for c in rf.formal_potential_checks(con, [DEFAULT_DATABASE])]
    assert checks and all(c.passed for c in checks), [(c.case_id, c.computed) for c in checks]


def test_llnl_and_minteq_miss_formal_potential(con):
    """Documented finding: these two under-complex Fe(III) in sulfate (docs/step5_fe_redox.md)."""
    checks = {c.database: c for c in rf.formal_potential_checks(con, ["llnl.dat", "minteq.v4.dat"])}
    assert not checks["llnl.dat"].passed and not checks["minteq.v4.dat"].passed


def test_fe3_precipitation_order():
    """Thermodynamic order for 0.01 mol/kg Fe(III) in 0.3 ZnSO4: hematite/goethite before jarosite(H)
    before ferrihydrite."""
    on = {p: rf.precipitation_onset_pH(p, 0.01, background=BG)
          for p in ("Hematite", "Goethite", "Jarosite(H)", "Ferrihydrite(2L)")}
    assert on["Hematite"] < on["Jarosite(H)"] < on["Ferrihydrite(2L)"]
    assert on["Goethite"] < on["Jarosite(H)"]
    r = rf.eh_from_ratio(0.01, 1e-6, on["Goethite"], background=BG)
    assert abs(r.speciation.saturation["Goethite"][0]) < 0.02


def test_temperature_changes_slope_only_in_ideal():
    assert rf.nernst_ideal(0.77, 10, 1, 333.15) - 0.77 == pytest.approx(u.nernst_slope(333.15))
    assert math.isfinite(rf.eh_from_ratio(0.01, 0.01, 1.5, 60.0, BG).Eh)
