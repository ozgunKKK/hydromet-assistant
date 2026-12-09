"""PHREEQC smoke test: the pH of pure water must be self-consistent with Kw from the same database.

No constant is typed from memory: log Kw is read from the selected database with LK_SPECIES("OH-")
(OH- is defined by H2O = OH- + H+). In pure water charge balance gives [H+] = [OH-] and the
ionic strength is ~1e-7, so activity coefficients are ~1 and pH = -1/2 log Kw is expected.
"""
import pytest

from core import engines
from core.engines.phreeqc_engine import DatabaseHashMismatch, PhreeqcEngine

PURE_WATER = """
SOLUTION 1
    temp {temp}
    pH 7 charge
SELECTED_OUTPUT 1
    -reset false
USER_PUNCH 1
    -headings pH logKw mu
    10 PUNCH -LA("H+"), LK_SPECIES("OH-"), MU
END
"""


@pytest.mark.parametrize("db", ["phreeqc.dat", "llnl.dat", "minteq.v4.dat"])
@pytest.mark.parametrize("temp", [25, 60])
def test_pure_water_ph_matches_db_kw(db, temp):
    out = engines.get("phreeqc").run(PURE_WATER.format(temp=temp), database=db)
    ph, logkw, mu = out["pH"][0], out["logKw"][0], out["mu"][0]
    assert mu < 1e-5
    assert ph == pytest.approx(-0.5 * logkw, abs=1e-3)


def test_temperature_changes_neutral_ph():
    eng = engines.get("phreeqc")
    ph25 = eng.run(PURE_WATER.format(temp=25))["pH"][0]
    ph60 = eng.run(PURE_WATER.format(temp=60))["pH"][0]
    assert ph60 < ph25  # water ionisation is endothermic: neutral pH falls with temperature


def test_unlocked_database_is_refused():
    with pytest.raises(DatabaseHashMismatch):
        PhreeqcEngine().verify_database("Amm.dat")
