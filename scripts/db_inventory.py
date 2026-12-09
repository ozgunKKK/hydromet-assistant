"""PHREEQC database inventory: which file holds the cake elements, with how many species and phases?

Output: docs/db_inventory.md and docs/db_inventory.csv
Parsing is simple: the element symbol is searched in each block's reaction lines.
"""
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.engines.phreeqc_engine import builtin_db_path, load_lock  # noqa: E402

ELEMENTS = ["Zn", "Co", "Ni", "Cu", "Cd", "Fe", "As", "Sb"]
BLOCKS = {"SOLUTION_SPECIES", "PHASES", "SOLUTION_MASTER_SPECIES", "PITZER", "SIT", "EXCHANGE_SPECIES",
          "SURFACE_SPECIES", "SURFACE_MASTER_SPECIES", "EXCHANGE_MASTER_SPECIES", "RATES", "END",
          "LLNL_AQUEOUS_MODEL_PARAMETERS", "NAMED_EXPRESSIONS", "SOLUTION_SPREAD", "SOLID_SOLUTIONS",
          "ISOTOPES", "CALCULATE_VALUES", "ISOTOPE_RATIOS", "ISOTOPE_ALPHAS", "GAS_PHASE", "KNOBS",
          "SELECTED_OUTPUT", "USER_PUNCH", "PRINT", "SURFACE", "EXCHANGE", "SOLUTION", "MEAN_GAMMAS"}


def el_re(el):  # Co but not Cl/Cd/Cu; Sb but not Sr
    return re.compile(rf"{el}(?![a-z])")


def parse(path):
    block = None
    species, phases, pitzer_lines, sit_lines = [], [], [], []
    phase_name = None
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        head = line.strip().split()[0]
        if not raw.startswith((" ", "\t")) and head.upper() in BLOCKS:
            block = head.upper()
            continue
        if block == "SOLUTION_SPECIES" and "=" in line and not line.strip().startswith("-"):
            species.append(line.strip())
        elif block == "PHASES":
            if not raw.startswith((" ", "\t")) and "=" not in line:
                phase_name = line.strip()
            elif "=" in line and phase_name and not line.strip().startswith("-"):
                phases.append((phase_name, line.strip()))
                phase_name = None
        elif block == "PITZER":
            pitzer_lines.append(line.strip())
        elif block == "SIT":
            sit_lines.append(line.strip())
    return species, phases, pitzer_lines, sit_lines


def main():
    lock = load_lock()["databases"]
    rows = []
    for db in lock:
        sp, ph, pz, sit = parse(builtin_db_path(db))
        for el in ELEMENTS:
            r = el_re(el)
            n_sp = sum(1 for s in sp if r.search(s.split("=")[1] if "=" in s else s))
            n_ph = sum(1 for name, rx in ph if r.search(rx.split("=")[0]))
            n_pz = sum(1 for p in pz if r.search(p))
            n_sit = sum(1 for p in sit if r.search(p))
            rows.append(dict(db=db, element=el, aq_species=n_sp, phases=n_ph,
                             pitzer_lines=n_pz, sit_lines=n_sit))
    out = ROOT / "docs"
    out.mkdir(exist_ok=True)
    with (out / "db_inventory.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    dbs = list(lock)
    md = ["# PHREEQC database inventory (cake elements)", "",
          "Cell: aqueous species / phases. Pitzer and SIT counts are parameter lines containing the element.",
          "Counts come from simple text parsing; check the file itself for the exact list.", "",
          "| Element | " + " | ".join(dbs) + " |", "| --- | " + " | ".join("---" for _ in dbs) + " |"]
    for el in ELEMENTS:
        cells = []
        for db in dbs:
            r = next(x for x in rows if x["db"] == db and x["element"] == el)
            c = f"{r['aq_species']} / {r['phases']}"
            if db in ("pitzer.dat",):
                c += f" (Pitzer: {r['pitzer_lines']})"
            if db in ("sit.dat",):
                c += f" (SIT: {r['sit_lines']})"
            cells.append(c)
        md.append(f"| {el} | " + " | ".join(cells) + " |")
    (out / "db_inventory.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
