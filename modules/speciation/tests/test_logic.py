from core.speciation import compare
from modules.speciation.logic import distribution_rows, saturation_rows, summary_rows


def test_tables_from_example():
    cmp = compare(databases=("llnl.dat", "phreeqc.dat"))
    rows = summary_rows(cmp)
    assert rows[0]["database"] == "llnl" and 0 < rows[0]["free Zn²⁺ %"] < 100
    assert "note" in rows[1]          # phreeqc.dat has no Co/Ni -> refused, not silently dropped
    dist = distribution_rows(cmp, "Zn")
    assert abs(sum(r["percent"] for r in dist if r["database"] == "llnl") - 100) < 1.5
    assert isinstance(saturation_rows(cmp), list)
