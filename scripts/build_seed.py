"""Build core/data/seed/species.csv and thermo_props.csv from a case file.

No thermodynamic number is written in this script. Values come from:
  - thermo_db/obigt/*.csv (OBIGT, CHNOSZ 2.3.0), with the primary reference of each row
  - the locked PHREEQC database files (log K of PHASES entries)
  - core/data/seed/manual/thermo_props.csv (CODATA values read from the NIST WebBook)
  - conventions (ΔG°f = 0 for elements and H+)

Usage: python scripts/build_seed.py [cases/zn_cementation_cake.yaml]
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import units as u  # noqa: E402
from core.data.phreeqc_dat import PHASE_KEY, find_reaction, get_phase  # noqa: E402

SEED = ROOT / "core" / "data" / "seed"
OBIGT = ROOT / "thermo_db" / "obigt"
T0 = 298.15


def load_obigt() -> tuple[dict, dict]:
    rows = {}
    for f in ("inorganic_aq", "inorganic_cr"):
        with (OBIGT / f"{f}.csv").open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                rows[(f, r["name"], r["state"])] = r
    with (OBIGT / "refs.csv").open(encoding="utf-8") as fh:
        refs = {r["key"]: r for r in csv.DictReader(fh)}
    return rows, refs


def ref_text(refs: dict, key: str) -> str:
    if not key or key == "NA":
        return ""
    r = refs.get(key) or refs.get(key.split(".")[0])
    if not r:
        return key
    return f"{key}: {r['author']} ({r['year']}) {r['citation']}"


def phreeqc_name_to_id(name: str) -> str:
    return {"H+": "H+(aq)", "H2O": "H2O(l)", "e-": "e-"}.get(name, f"{name}(aq)")


def main(case_file: Path) -> None:
    case = yaml.safe_load(case_file.read_text(encoding="utf-8"))
    obigt, refs = load_obigt()
    with (SEED / "manual" / "thermo_props.csv").open(encoding="utf-8") as fh:
        manual = list(csv.DictReader(fh))

    def manual_value(sid, prop):
        r = next(r for r in manual if r["species_id"] == sid and r["property"] == prop)
        return float(r["value"]), r["unit"]

    species_rows, props = [], list(manual)
    dGf_J: dict[str, float] = {"e-": 0.0}   # J/mol, for derivations (electron convention)

    def add(sid, value, unit, source, location, status, note):
        props.append(dict(species_id=sid, property="dGf", value=repr(value), unit=unit, T_K=T0,
                          std_state="1 bar", uncertainty="", source_id=source, location=location,
                          status=status, verified_by="", entered_by="build_seed.py", note=note))

    pending = []
    for sp in case["species"]:
        sid = sp["id"]
        species_rows.append(dict(id=sid, formula=sp["formula"], phase=sp["phase"], charge=sp["charge"],
                                 mineral_name=sp.get("mineral_name", ""), form=sp.get("form", ""), note=""))
        if sp.get("element") or sp.get("convention"):
            dGf_J[sid] = 0.0
            what = "element in its standard state" if sp.get("element") else "hydrogen-ion convention"
            add(sid, 0.0, "kJ/mol", "CONVENTION", f"definition ({what})", "SOURCED", "")
        elif sp.get("codata_water"):
            dH, _ = manual_value("H2O(l)", "dHf")
            S_w, _ = manual_value("H2O(l)", "S")
            S_h2, _ = manual_value("H2(g)", "S")
            S_o2, _ = manual_value("O2(g)", "S")
            dS = S_w - S_h2 - 0.5 * S_o2                     # J/mol/K
            g = u.to_J_per_mol(dH, "kJ/mol") - T0 * dS        # J/mol
            dGf_J[sid] = g
            add(sid, g / 1000, "kJ/mol", "CODATA1984",
                "computed: ΔfG = ΔfH − T(S°H2O − S°H2 − ½S°O2) from the CODATA rows of this table",
                "SOURCED", "Derived in scripts/build_seed.py from four CODATA values (NIST WebBook)")
        elif sp.get("manual"):
            r = next(r for r in manual if r["species_id"] == sid and r["property"] == "dGf")
            dGf_J[sid] = u.to_J_per_mol(float(r["value"]), r["unit"])
        elif "obigt" in sp:
            o = sp["obigt"]
            r = obigt[(o["file"], o["name"], o["state"])]
            unit = "cal/mol" if r["E_units"] == "cal" else "J/mol"
            val = float(r["G"])
            dGf_J[sid] = u.to_J_per_mol(val, unit)
            add(sid, val, unit, "OBIGT_2_3_0", f"{o['file']}.csv: name={o['name']}, state={o['state']}",
                "DB_INHERITED", "Primary: " + "; ".join(x for x in (ref_text(refs, r["ref1"]), ref_text(refs, r["ref2"])) if x))
        else:
            pending.append(sp)

    # second pass: sums and derivations need the first-pass values
    for sp in pending:
        sid = sp["id"]
        if "sum" in sp:
            g = sum(c * dGf_J[k] for k, c in sp["sum"].items())
            dGf_J[sid] = g
            terms = " + ".join(f"{c}×{k}" for k, c in sp["sum"].items())
            add(sid, g / 1000, "kJ/mol", "OBIGT_2_3_0", f"computed: ΔG°f = {terms}", "DB_INHERITED",
                "Hydration identity; inherits the sources of the summed species")
        elif "derive" in sp:
            d = sp["derive"]
            ph = get_phase(d["db"], d["phase"])
            assert ph.stoich[PHASE_KEY] == -1.0, ph.reaction
            others = {phreeqc_name_to_id(k): v for k, v in ph.stoich.items() if k != PHASE_KEY}
            # ΔG°r = Σν·ΔG°f(others) − ΔG°f(phase) = −RT ln10 log K  ->  ΔG°f(phase) = Σν·ΔG°f(others) + RT ln10 log K
            g = sum(v * dGf_J[k] for k, v in others.items()) - u.logK_to_dG(ph.log_k, T0)
            dGf_J[sid] = g
            src = "PHREEQC_" + d["db"]
            add(sid, g / 1000, "kJ/mol", src, f"PHASES {d['phase']}: {ph.reaction}; log_k {ph.log_k}",
                "DB_INHERITED",
                f"Derived from the database log K (refs: {ph.references}) and the ΔG°f of "
                f"{', '.join(others)} from this table. Mixes compilations: check consistency.")
        elif "reaction" in sp:
            d = sp["reaction"]
            rx = find_reaction(d["db"], d["text"])
            nu_t = rx.stoich[d["target"]]
            others = {phreeqc_name_to_id(k): v for k, v in rx.stoich.items() if k != d["target"]}
            # ΔG°r = Σν·ΔG°f = −RT ln10 log K  ->  ΔG°f(target) = (ΔG°r − Σν_others·ΔG°f) / ν_target
            g = (u.logK_to_dG(rx.log_k, T0) - sum(v * dGf_J[k] for k, v in others.items())) / nu_t
            dGf_J[sid] = g
            add(sid, g / 1000, "kJ/mol", "PHREEQC_" + d["db"], f"{rx.reaction}; log_k {rx.log_k}", "DB_INHERITED",
                f"Derived from the database log K (log K source: {rx.source_note or 'not given in file'}) and the "
                f"ΔG°f of {', '.join(k for k in others if k != 'e-')} from this table. Mixes compilations: check consistency.")
        elif "missing" in sp:
            props.append(dict(species_id=sid, property="dGf", value="", unit="kJ/mol", T_K=T0, std_state="1 bar",
                              uncertainty="", source_id="", location="", status="UNVERIFIED", verified_by="",
                              entered_by="build_seed.py", note=sp["missing"]))
        else:
            raise ValueError(f"No data rule for {sid}")

    with (SEED / "species.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(species_rows[0]))
        w.writeheader()
        w.writerows(species_rows)
    fields = ["species_id", "property", "value", "unit", "T_K", "std_state", "uncertainty", "source_id",
              "location", "status", "verified_by", "entered_by", "note"]
    with (SEED / "thermo_props.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(props)
    n_missing = sum(1 for p in props if p["status"] == "UNVERIFIED")
    print(f"{len(species_rows)} species, {len(props)} property rows, {n_missing} missing")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "cases" / "zn_cementation_cake.yaml")
