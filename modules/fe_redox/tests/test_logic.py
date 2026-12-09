import pytest

from core.redox_fe import eh_from_ratio
from modules.fe_redox.logic import fe_species_rows, phase_rows


def test_species_rows_sum_to_100():
    r = eh_from_ratio(0.01, 0.01, 1.5, background={"Zn": 0.3})
    assert sum(x["% of total Fe"] for x in fe_species_rows(r, 0.0)) == pytest.approx(100, abs=0.5)
    assert {x["phase"] for x in phase_rows(r)} >= {"Goethite", "Ferrihydrite(2L)", "Jarosite(H)"}
