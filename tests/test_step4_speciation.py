"""Step 4: PHREEQC speciation engine, activity models, and a cross-engine check against pymatgen."""
import pytest

from core import activity
from core import units as u
from core.context import AppContext
from core.engines.phreeqc_engine import ElementNotInDatabase, PhreeqcEngine, activity_model
from core.engines.phreeqc_output import _atoms
from core.speciation import EXAMPLE_PH, EXAMPLE_TOTALS, compare, sweep_free_fraction

T = 298.15


@pytest.fixture(scope="module")
def llnl():
    return PhreeqcEngine("llnl.dat").speciate(EXAMPLE_TOTALS, EXAMPLE_PH)


def test_parser_reads_solution_and_mass_balance(llnl):
    assert llnl.pH == pytest.approx(2.0)
    assert llnl.temperature_C == pytest.approx(25.0)
    assert 0.3 < llnl.ionic_strength < 1.5
    for el, total in EXAMPLE_TOTALS.items():
        if el != "S(6)":
            assert llnl.element_total(el.split("(")[0]) == pytest.approx(total, rel=1e-3)
            assert sum(llnl.distribution(el.split("(")[0]).values()) == pytest.approx(1.0, abs=2e-3)
    assert "Cu" in llnl.saturation


def test_atom_count():
    assert _atoms("Cu2(OH)2+2", "Cu") == 2
    assert _atoms("Zn(SO4)2-2", "S") == 2
    assert _atoms("Zn(SO4)2-2", "Zn") == 1


def test_charge_balance_sets_sulfate(llnl):
    # 2·Σ M²⁺ + free H⁺ + H⁺ bound in HSO4⁻ ≈ 2·SO4 total: S(6) a little above the metal sum at pH 2
    metals = sum(v for k, v in EXAMPLE_TOTALS.items() if k != "S(6)")
    assert metals < llnl.element_total("S") < metals + 0.05


def test_missing_element_is_refused_not_dropped():
    with pytest.raises(ElementNotInDatabase, match="Co"):
        PhreeqcEngine("phreeqc.dat").speciate(EXAMPLE_TOTALS, EXAMPLE_PH)
    with pytest.raises(ElementNotInDatabase):
        PhreeqcEngine("pitzer.dat").speciate({"Zn": 0.1, "S(6)": 0.1}, 3.0)


def test_activity_model_detected_from_file():
    assert activity_model("llnl.dat") == "B-dot"
    assert activity_model("sit.dat") == "SIT"
    assert activity_model("pitzer.dat") == "Pitzer"
    assert activity_model("minteq.v4.dat").startswith("Davies")


def test_bdot_equation_reproduces_phreeqc(llnl):
    p = activity.dh_parameters("llnl.dat")
    a = activity.ion_size("Zn+2", "llnl.dat")
    calc = activity.bdot(llnl.ionic_strength, 2, p.A, p.B, a, p.bdot)
    assert calc == pytest.approx(llnl.row("Zn+2").log_gamma, abs=0.005)


def test_davies_and_limiting_law_reproduce_minteq():
    s = PhreeqcEngine("minteq.v4.dat").speciate(EXAMPLE_TOTALS, EXAMPLE_PH)
    A = activity.dh_parameters("llnl.dat").A
    assert activity.davies(s.ionic_strength, 2, A) == pytest.approx(s.row("Zn+2").log_gamma, abs=0.005)
    # '-gamma 0 0' (Co+2 in minteq.v4) is the limiting law: log γ = -A z² √I
    assert activity.limiting_dh(s.ionic_strength, 2, A) == pytest.approx(s.row("Co+2").log_gamma, abs=0.01)
    # z² scaling, no constants involved
    assert s.row("Co+2").log_gamma == pytest.approx(4 * s.row("Cu+").log_gamma, abs=0.01)


def test_comparison_flags_known_database_defects():
    flags = " | ".join(compare().flags)
    assert "sit: Zn²⁺ is ~100 % free" in flags          # sit.dat: no Zn–SO4 complex
    assert "llnl: Co²⁺ is ~100 % free" in flags         # llnl.dat: CoSO4 log K 0.04
    assert "minteq.v4: log γ of Co²⁺" in flags          # minteq.v4: '-gamma 0 0' on Co+2


def test_complexation_grows_with_zinc_sulfate():
    pts = sweep_free_fraction("Ni", [0.01, 0.3, 1.0], "PHREEQC_ThermoddemV1.10_15Dec2020.dat")
    fractions = [f for _, f, _ in pts]
    assert fractions[0] > fractions[1] > fractions[2]


def test_cross_engine_cu2_cu_boundary_matches_pymatgen():
    """PHREEQC (llnl.dat, activities) vs pymatgen (OBIGT table, ideal) for Cu²⁺/Cu at pH 2.

    Find the pe where SI(Cu metal) = 0, convert to Eh, and compare with the pymatgen boundary at the
    Cu²⁺ activity PHREEQC reports. Both data sets descend from SUPCRT (Shock & Helgeson 1988), so this
    checks the plumbing (units, pe↔Eh, activities), not the data independently.
    """
    from core.engines.pourbaix_engine import PourbaixEngine, boundary_potential, stable_name

    eng = PhreeqcEngine("llnl.dat")

    def run(pe):
        r = eng.run(f"SOLUTION 1\n pH 2\n pe {pe}\n units mol/kgw\n Cu 1e-3\n S(6) 1e-2 charge\n"
                    "SELECTED_OUTPUT\n -reset false\n -saturation_indices Cu\n -activities Cu+2\nEND")
        return r["si_Cu"][-1], 10 ** r["la_Cu+2"][-1]

    pe = 6.0
    for _ in range(40):
        si, a_cu = run(pe)
        if abs(si) < 1e-7:
            break
        pe += si / 2          # Cu = Cu+2 + 2e-: SI changes by -2 per pe unit
    eh_phreeqc = pe * u.nernst_slope(T)
    res = PourbaixEngine().build(AppContext().db(), ["Cu"], concentration=a_cu)
    eh_pymatgen = boundary_potential(res, 2.0, -0.5, 1.0)
    assert stable_name(res, 2.0, eh_pymatgen + 0.01) == "Cu+2(aq)"
    assert eh_phreeqc == pytest.approx(eh_pymatgen, abs=0.002)   # 2 mV


def test_default_database_is_thermoddem_and_unflagged():
    from core.speciation import DEFAULT_DATABASE, DB_LABELS, speciate_default
    assert DEFAULT_DATABASE == "PHREEQC_ThermoddemV1.10_15Dec2020.dat"
    assert speciate_default(EXAMPLE_TOTALS, EXAMPLE_PH).element_total("Co") == pytest.approx(0.02, rel=1e-3)
    assert not any(f.startswith(DB_LABELS[DEFAULT_DATABASE]) for f in compare().flags)
