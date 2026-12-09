from core.context import AppContext
from modules.home.logic import engine_rows


def test_engine_rows_reports_phreeqc_lock_ok():
    rows = engine_rows(AppContext())
    phreeqc = [r for r in rows if r["engine"] == "phreeqc"]
    assert phreeqc and phreeqc[0]["database lock"] == "ok"
