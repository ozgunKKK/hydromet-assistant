# Hydrometallurgy Process Design Assistant

A locally run Streamlit app. MVP case: Zn purification cementation cake
(Co, Ni, Cu, Cd, As, Sb, Zn⁰ + Fe), H₂SO₄ / sulfate leaching.

## Setup

Python 3.11 or newer.

```bash
git clone https://github.com/ozgunKKK/hydromet-assistant.git
cd hydromet-assistant
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run

```bash
streamlit run app.py             # opens http://localhost:8501
python -m pytest                 # all tests (a few minutes)
```

Pages so far: Home, Pourbaix diagrams, Speciation (PHREEQC), Fe³⁺/Fe²⁺ redox.

## Adding a page

1. Copy `modules/_template` to `modules/<new_id>`.
2. In `module.py`, set `MANIFEST.id` equal to the folder name and write the title.
3. Put the calculation in `logic.py` and the drawing in `render(ctx)`; add tests under `tests/`.

No other file changes. Rules:
- A module imports only `core` and its own folder (`tests/test_import_rule.py`).
- A broken module never takes the app down; it is listed with its error on the Home page.

## Data rules

- Every constant carries a source, a table/page location and a status: `VERIFIED`, `SOURCED`,
  `DB_INHERITED`, `ESTIMATED` (Claude's estimate, with its basis), `UNVERIFIED`.
- The `v1-verified` profile uses `VERIFIED` values only.
- PHREEQC database files are locked by SHA-256 in `thermo_db/lock.yaml`. If a package update
  changes a file, calculations refuse to run. For a deliberate update run
  `python scripts/lock_databases.py`.

## Layout

| Folder | Content |
| --- | --- |
| `app.py` | Shell: discovers modules, builds the menu |
| `core/` | Registry, context, engines (PHREEQC), data layer, units, shared UI |
| `modules/` | One folder per page; `_template` for new pages |
| `cases/` | Case definitions (YAML), from step 2 |
| `thermo_db/` | Database lock file and external data |
| `docs/` | Generated reports (e.g. `db_inventory.md`) |
| `tests/` | Core, modularity and engine tests |
