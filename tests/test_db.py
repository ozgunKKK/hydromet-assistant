"""Data layer tests: status rules and profile filter."""
import sqlite3

import pytest

from core.data import db


@pytest.fixture
def con(tmp_path):
    c = db.connect(tmp_path / "t.sqlite")
    db.import_seed(c)
    c.execute("INSERT INTO species (id, formula, phase, charge) VALUES ('X+2(aq)', 'X+2', 'aq', 2)")
    return c


def _ins(con, **kw):
    row = dict(species_id="X+2(aq)", property="dGf", unit="kJ/mol")
    row.update(kw)
    cols = ", ".join(row)
    con.execute(f"INSERT INTO thermo_props ({cols}) VALUES ({', '.join('?' * len(row))})", list(row.values()))


def test_seed_sources_import(con):
    ids = {r[0] for r in con.execute("SELECT id FROM sources")}
    assert {"NBS1982", "CLAUDE_ESTIMATE", "PHREEQC_phreeqc.dat"} <= ids


def test_hash_in_sources_matches_lock(con):
    from core.engines.phreeqc_engine import load_lock
    lock = load_lock()["databases"]
    for (sid, h) in con.execute("SELECT id, file_hash FROM sources WHERE id LIKE 'PHREEQC_%'"):
        assert lock[sid.removeprefix("PHREEQC_")]["sha256"] == h


@pytest.mark.parametrize("kw", [
    dict(value=1.0, status="VERIFIED", source_id="NBS1982", location="p.2-50"),          # no verified_by
    dict(value=1.0, status="SOURCED", source_id="NBS1982"),                              # no location
    dict(value=1.0, status="SOURCED", location="p.1"),                                   # no source
    dict(value=1.0, status="ESTIMATED", source_id="CLAUDE_ESTIMATE"),                    # no basis
    dict(value=1.0, status="DB_INHERITED"),                                              # no database source
    dict(value=None, status="SOURCED", source_id="NBS1982", location="p.1"),             # no value
    dict(value=1.0, status="MADE_UP"),                                                   # invalid status
    dict(value=1.0, status="SOURCED", source_id="NO_SUCH", location="p.1"),              # foreign key
])
def test_invalid_rows_rejected(con, kw):
    with pytest.raises(sqlite3.IntegrityError):
        _ins(con, **kw)


def test_unverified_may_be_empty(con):
    _ins(con, value=None, status="UNVERIFIED")


def test_profiles(con):
    _ins(con, value=-10.0, status="ESTIMATED", source_id="CLAUDE_ESTIMATE", note="analogy: test")
    v = db.get_thermo(con, "X+2(aq)", profile="v1")
    assert v.status == "ESTIMATED" and v.is_estimate
    with pytest.raises(db.NotAvailable):
        db.get_thermo(con, "X+2(aq)", profile="v1-verified")
    assert db.missing_for_profile(con, ["X+2(aq)"]) == ["X+2(aq)"]

    _ins(con, value=-11.0, status="VERIFIED", source_id="NBS1982", location="table 1", verified_by="Ozgun")
    assert db.get_thermo(con, "X+2(aq)", profile="v1-verified").value == -11.0
    assert db.get_thermo(con, "X+2(aq)", profile="v1").status == "VERIFIED"  # most reliable first
