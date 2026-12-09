import numpy as np
import pytest

from core import units as u
from core.data import db
from modules.pourbaix.logic import water_lines


def test_water_window_width_is_from_table():
    con = db.connect(":memory:")
    db.import_seed(con)
    lines = water_lines(con, "v1", np.array([0.0, 14.0]))
    g = db.get_thermo(con, "H2O(l)")
    width = -u.to_J_per_mol(g.value, g.unit) / (2 * u.F)
    assert np.allclose(lines["H2O/O2"] - lines["H2/H2O"], width)
    assert lines["H2/H2O"][1] == pytest.approx(-14 * u.nernst_slope(298.15))
