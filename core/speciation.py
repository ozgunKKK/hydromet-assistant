"""Cross-database speciation: same solution, several PHREEQC databases, side by side.

Purpose: show the user how much the answer depends on the database and its activity model, and catch
database defects automatically instead of trusting one file.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median

from core.engines.phreeqc_engine import ElementNotInDatabase, PhreeqcEngine, activity_model
from core.engines.phreeqc_output import Speciation

THERMODDEM = "PHREEQC_ThermoddemV1.10_15Dec2020.dat"
# Default for sulfate speciation, chosen by the user on 2026-12-09: the only database without a flagged
# defect for the example leach liquor, with per-entry references (docs/step4_speciation.md).
DEFAULT_DATABASE = THERMODDEM
COMPARE_DATABASES = ("llnl.dat", "minteq.v4.dat", "sit.dat", THERMODDEM)
DB_LABELS = {"llnl.dat": "llnl", "minteq.v4.dat": "minteq.v4", "sit.dat": "sit", THERMODDEM: "Thermoddem",
             "phreeqc.dat": "phreeqc", "wateq4f.dat": "wateq4f", "pitzer.dat": "pitzer"}

# Example input only, not plant data: a Zn-purification-type sulfate solution.
EXAMPLE_TOTALS = {"Zn": 0.3, "Cu": 0.02, "Co": 0.02, "Ni": 0.005, "Fe(2)": 0.01, "S(6)": 0.4}
EXAMPLE_PH = 2.0

# Validity ranges of the activity models. Status ESTIMATED: typical textbook guidance recalled by
# Claude, not checked against a primary source. Shown in the UI with that label.
MODEL_NOTES = {
    "ideal": ("γ = 1", "only near infinite dilution", "ESTIMATED"),
    "limiting Debye-Hückel": ("−A z² √I", "I < ~0.005 mol/kg", "ESTIMATED"),
    "Davies": ("no ion-specific parameter", "I < ~0.5 mol/kg", "ESTIMATED"),
    "Davies / WATEQ Debye-Hückel": ("Davies, or extended DH where a species has -gamma a b",
                                    "I < ~0.5 mol/kg", "ESTIMATED"),
    "B-dot": ("ion size å + one Ḃ for NaCl-like media", "I < ~1 mol/kg (NaCl-dominated)", "ESTIMATED"),
    "SIT": ("one ε per cation–anion pair", "I up to ~3–4 mol/kg if ε exist", "ESTIMATED"),
    "Pitzer": ("binary + ternary virial terms", "up to saturation if parameters exist", "ESTIMATED"),
}

METALS = ("Zn", "Cu", "Co", "Ni", "Fe")


@dataclass
class DbResult:
    database: str
    model: str
    speciation: Speciation | None = None
    error: str | None = None

    @property
    def label(self) -> str:
        return DB_LABELS.get(self.database, self.database)


@dataclass
class Comparison:
    results: list[DbResult]
    flags: list[str] = field(default_factory=list)

    def ok(self) -> list[DbResult]:
        return [r for r in self.results if r.speciation is not None]


def free_ion(metal: str) -> str:
    return f"{metal}+2"


def free_fraction(s: Speciation, metal: str) -> float | None:
    if s.element_total(metal) <= 0:
        return None
    return s.distribution(metal).get(free_ion(metal), 0.0)


def log_gamma(s: Speciation, species: str) -> float | None:
    try:
        return s.row(species).log_gamma
    except KeyError:
        return None


def compare(totals: dict[str, float] = EXAMPLE_TOTALS, pH: float = EXAMPLE_PH, temp_C: float = 25.0,
            databases=COMPARE_DATABASES, charge_balance: str = "S(6)") -> Comparison:
    results = []
    for db in databases:
        r = DbResult(db, activity_model(db))
        try:
            r.speciation = PhreeqcEngine(db).speciate(totals, pH, temp_C=temp_C, charge_balance=charge_balance)
        except (ElementNotInDatabase, RuntimeError) as exc:
            r.error = str(exc).strip().splitlines()[0]
        results.append(r)
    cmp = Comparison(results)
    cmp.flags = data_quality_flags(cmp, [m for m in METALS if any(k.split("(")[0] == m for k in totals)])
    return cmp


def data_quality_flags(cmp: Comparison, metals: list[str]) -> list[str]:
    """Automatic warnings. Thresholds are judgement calls (ESTIMATED), chosen to catch order-of-magnitude
    problems, not small disagreements."""
    flags: list[str] = []
    ok = cmp.ok()
    for m in metals:
        ff = {r.label: free_fraction(r.speciation, m) for r in ok}
        ff = {k: v for k, v in ff.items() if v is not None}
        if len(ff) >= 3:
            med = median(ff.values())
            for k, v in ff.items():
                if abs(v - med) > 0.3:
                    flags.append(f"{k}: free {m}²⁺ fraction {v:.2f} vs median {med:.2f} of the other databases. "
                                 f"Check this database's {m}–sulfate complex constant.")
        for k, v in ff.items():
            if v > 0.99 and any(o < 0.9 for o in ff.values()):
                flags.append(f"{k}: {m}²⁺ is ~100 % free. The database has no {m}–sulfate complex, or a very "
                             f"weak one.")
    for r in ok:
        lg = {m: log_gamma(r.speciation, free_ion(m)) for m in metals}
        lg = {m: v for m, v in lg.items() if v is not None}
        if len(lg) >= 2:
            med = median(lg.values())
            odd = [m for m, v in lg.items() if abs(v - med) > 0.3]
            if odd:
                flags.append(f"{r.label}: log γ of {', '.join(f'{m}²⁺ ({lg[m]:.2f})' for m in odd)} differs from "
                             f"the other M²⁺ ions ({med:.2f}). These ions get another activity equation in this "
                             f"file (for example '-gamma 0 0', which is the limiting Debye-Hückel law).")
    for r in cmp.results:
        if r.error:
            flags.append(f"{r.label}: not usable for this solution ({r.error}).")
    return flags


def speciate_default(totals: dict[str, float], pH: float, temp_C: float = 25.0, **kw) -> Speciation:
    """Speciation with the project's default database (Thermoddem)."""
    return PhreeqcEngine(DEFAULT_DATABASE).speciate(totals, pH, temp_C=temp_C, **kw)


def sweep_free_fraction(metal: str, zn_values, database: str, pH: float = EXAMPLE_PH,
                        metal_total: float = 0.01, temp_C: float = 25.0) -> list[tuple[float, float, float]]:
    """Free fraction of `metal`²⁺ and ionic strength as ZnSO4 increases. Sulfate follows charge balance.
    Returns [(Zn molality, free fraction, I)]."""
    eng = PhreeqcEngine(database)
    out = []
    for zn in zn_values:
        totals = {"Zn": float(zn), "S(6)": float(zn) + metal_total}
        if metal != "Zn":
            totals[metal] = metal_total
        s = eng.speciate(totals, pH, temp_C=temp_C)
        out.append((float(zn), free_fraction(s, metal), s.ionic_strength))
    return out
