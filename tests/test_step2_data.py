"""Step 2: the ΔG°f table is complete, traceable and consistent with independent compilations."""
from pathlib import Path

import pytest
import yaml

from core.data import consistency as c
from core.data import db

ROOT = Path(__file__).resolve().parents[1]
CASE = yaml.safe_load((ROOT / "cases" / "zn_cementation_cake.yaml").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def con():
    con = db.connect(":memory:")
    db.import_seed(con)
    return con


def test_seed_is_up_to_date(tmp_path):
    """seed CSVs must equal what scripts/build_seed.py produces from the case file."""
    import subprocess
    import sys
    seed = ROOT / "core" / "data" / "seed"
    before = {f: (seed / f).read_bytes() for f in ("species.csv", "thermo_props.csv")}
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_seed.py")], check=True, capture_output=True)
    after = {f: (seed / f).read_bytes() for f in before}
    assert before == after, "Run scripts/build_seed.py and commit the result"


def test_every_case_species_has_a_dGf_row(con):
    rows = {r[0] for r in con.execute("SELECT species_id FROM thermo_props WHERE property='dGf'")}
    assert {s["id"] for s in CASE["species"]} <= rows


def test_missing_values_are_exactly_the_declared_ones(con):
    declared = {s["id"] for s in CASE["species"] if "missing" in s}
    empty = {r[0] for r in con.execute("SELECT species_id FROM thermo_props WHERE value IS NULL")}
    assert empty == declared


def test_no_value_without_source(con):
    bad = con.execute("SELECT species_id FROM thermo_props WHERE value IS NOT NULL AND source_id IS NULL").fetchall()
    assert not bad


def test_obigt_rows_name_their_primary_reference(con):
    rows = con.execute("SELECT species_id, note FROM thermo_props WHERE source_id='OBIGT_2_3_0' "
                       "AND location NOT LIKE 'computed%'").fetchall()
    assert rows and all(r[1].startswith("Primary: ") and len(r[1]) > 12 for r in rows)


def test_v1_verified_has_nothing_yet(con):
    # Nothing has been reviewed by a second person yet: the verified profile must be empty.
    ids = [s["id"] for s in CASE["species"]]
    assert set(db.missing_for_profile(con, ids, profile="v1-verified")) == set(ids)


def test_water_against_llnl(con):
    chk = c.water_check(con)
    assert abs(chk.diff) < 0.2, chk     # kJ/mol


def _metal_checks():
    con = db.connect(":memory:")
    db.import_seed(con)
    return c.metal_dissolution_checks(con)


@pytest.mark.parametrize("chk", _metal_checks(), ids=lambda k: k.name.split()[2])
def test_metal_dissolution_against_llnl(chk):
    # llnl.dat and OBIGT share SUPCRT lineage for these ions: this guards transcription and
    # unit errors (cal vs J, sign) rather than proving independent agreement.
    assert abs(chk.diff) < 0.05, chk    # log K


def test_thermoddem_derivations_close_to_obigt(con):
    # Mixed-compilation derivation must stay within 1 log unit (≈5.7 kJ/mol at 25 °C) of a direct value.
    for chk in c.thermoddem_vs_obigt(con):
        assert abs(chk.diff) < 5.7, chk


def test_literature_validation_cases(con):
    checks = c.validation_case_checks(con)
    assert {k.name.split(" vs ")[1] for k, _ in checks} >= {"PK1995_Fe2", "PK1995_Fe3", "HUANG2017_Ni2_Beverskog"}
    for chk, tol in checks:
        assert abs(chk.diff) <= tol, chk


def test_sb_v_and_oxyhydroxides_present(con):
    for sid in ("Sb(OH)6-(aq)", "Sb2O5(cr)", "CoOOH(cr)", "NiOOH(cr)"):
        assert db.get_thermo(con, sid).value is not None
