# Step 3: Pourbaix engine (pymatgen, 25 °C)

![Pourbaix diagrams from the sourced ΔG°f table](img/step3_pourbaix_grid.png)

Cu, Co, Ni, Fe, Sb at log a = −6 and Co–Ni at log a = −3; dashed lines are the H₂/H₂O and H₂O/O₂ limits
computed from our ΔG°f(H₂O). Generated with `core/engines/pourbaix_engine.py`.

## What the tests check (`tests/test_step3_pourbaix.py`)

| Check | Expected value computed from | Tolerance |
| --- | --- | --- |
| M²⁺/M boundary for Zn, Co, Ni, Cu, Cd, Fe | Nernst, ΔG°f(M²⁺)/2F + (S/2) log a | 0.1 mV |
| Cu²⁺/Cu at log a = −6, −4, −2, 0 | same | 0.1 mV |
| Cu₂O/Cu boundary: slope and intercept | E° − S·pH from ΔG°f(Cu₂O), ΔG°f(H₂O) | slope 0.1 %, 0.1 mV |
| Cu²⁺/CuO boundary pH at log a = −6, −3 | mass action, (log K − log a)/2 | 1e-4 pH |
| Fe³⁺/Fe²⁺ | E° from ΔG°f(Fe³⁺) − ΔG°f(Fe²⁺) | 0.1 mV |
| Constants | S = RT ln10/F from CODATA; μ(H₂O) from our table | exact |

S is the Nernst slope computed from CODATA constants.

## Pitfalls found and handled

- pymatgen hard-codes `PREFAC = 0.0591` and its own μ(H₂O). The adapter replaces both, so slopes and
  water lines come from CODATA and from our water value.
- pymatgen resets every ion to 10⁻⁶ unless `conc_dict` is given. Without the fix the concentration
  slider had no effect; the Nernst tests caught it.
- `get_pourbaix_domains` returns vertices unordered; they are ordered by angle (domains are convex).

## Observations to review

- NiOOH (Beverskog & Puigdomenech value) has no stability domain in the Ni–H₂O diagram at 25 °C,
  not even above the O₂ line.
- Co–Ni at log a = −3 shows a narrow window where Co²⁺(aq) + Ni(cr) is stable: the thermodynamic basis of
  Ni cementing before Co.

## Not done yet

- Comparison with a published diagram (Pourbaix Atlas or Beverskog & Puigdomenech). This needs a
  digitised figure; not available in this session.
- Sulfate complexes and temperature: PHREEQC engine, step 4.
