"""Fe(III)/Fe(II): Eh ↔ ratio, sulfate complexation, formal potential, Fe(III) precipitation."""
from core.registry import ModuleManifest

from . import logic

MANIFEST = ModuleManifest(
    id="fe_redox",
    title="Fe³⁺/Fe²⁺ redox",
    group="Thermodynamics",
    order=30,
    icon=":material/swap_vert:",
    requires_engines=("phreeqc",),
    description="Converts Eh and the Fe(III)/Fe(II) ratio, compares ideal Nernst with sulfate speciation, "
                "and shows when Fe(III) phases become supersaturated.",
)


def render(ctx) -> None:
    import numpy as np
    import plotly.graph_objects as go
    import streamlit as st

    from core import redox_fe as rf
    from core.speciation import COMPARE_DATABASES, DB_LABELS, DEFAULT_DATABASE
    from core.ui.badges import badge_markdown

    st.title("Fe³⁺/Fe²⁺ redox")
    st.info("Default values are an **example input**. Speciation database: Thermoddem (project default). "
            "Sulfate is set by charge balance.", icon=":material/info:")
    con = ctx.db()
    E0, vals = rf.standard_potential(con, ctx.profile)
    E0_ref, E0_unc, E0_loc = rf.reference_potential(con)

    mode = st.radio("Input", ["Fe(III) and Fe(II) → Eh", "Eh and total Fe → Fe(III)/Fe(II)"], horizontal=True)
    c = st.columns(5)
    zn = c[0].number_input("Zn background (mol/kg, as ZnSO₄)", 0.0, 2.0, 0.3, 0.05)
    pH = c[1].number_input("pH", -0.5, 4.0, 1.5, 0.1)
    T = c[2].number_input("T (°C)", 5.0, 95.0, 25.0, 5.0)
    bg = {"Zn": zn} if zn > 0 else None
    if mode.startswith("Fe(III)"):
        fe3 = c[3].number_input("Fe(III) (mol/kg)", 1e-6, 1.0, 0.01, 0.001, format="%.4f")
        fe2 = c[4].number_input("Fe(II) (mol/kg)", 1e-6, 1.0, 0.01, 0.001, format="%.4f")
        r = st.cache_data(rf.eh_from_ratio)(fe3, fe2, pH, T, bg)
    else:
        Eh_in = c[3].number_input("Eh (V vs SHE)", 0.3, 1.2, 0.70, 0.01)
        fe_tot = c[4].number_input("Total Fe (mol/kg)", 1e-6, 1.0, 0.02, 0.001, format="%.4f")
        r = st.cache_data(rf.ratio_from_eh)(Eh_in, fe_tot, pH, T, bg)

    ideal_Eh = rf.nernst_ideal(E0, r.fe3_total, r.fe2_total, r.T_K)
    m = st.columns(4)
    m[0].metric("Eh, PHREEQC (complexes + γ)", f"{r.Eh:.3f} V")
    m[1].metric("Eh, ideal Nernst", f"{ideal_Eh:.3f} V", f"{1000 * (ideal_Eh - r.Eh):+.0f} mV vs PHREEQC",
                delta_color="off")
    m[2].metric("Fe(III)/Fe(II)", f"{r.ratio:.3g}")
    m[3].metric("Apparent E°' here", f"{r.formal_potential:.3f} V")
    st.caption(f"E° = {E0:.4f} V from the ΔG°f table (Fe²⁺ {vals[0].status}, Fe³⁺ {vals[1].status}, {vals[0].source_id}). "
               f"Parker & Khodakovskii 1995: {E0_ref:.4f} ± {E0_unc:.3f} V. "
               f"E° implied by Thermoddem: {r.standard_potential_phreeqc:.4f} V."
               + (" Ideal Nernst uses 25 °C ΔG°f; only the slope follows T." if T != 25 else ""))

    t1, t2, t3, t4 = st.tabs(["Species", "Formal potential vs sulfate", "Fe(III) precipitation", "Validation"])
    with t1:
        st.dataframe(logic.fe_species_rows(r), use_container_width=True, hide_index=True)
        st.caption("Ideal Nernst assumes every Fe(III) and Fe(II) is a free ion with γ = 1. Sulfate binds Fe³⁺ "
                   "much more strongly than Fe²⁺, which lowers the real Eh at a given ratio.")
    with t2:
        zs = np.array([0.0, 0.03, 0.1, 0.3, 0.6, 1.0, 1.5])
        fig = go.Figure()
        for d in COMPARE_DATABASES:
            try:
                pts = st.cache_data(rf.formal_potential_sweep)(tuple(zs), pH, 0.01, T, d)
            except Exception as exc:  # noqa: BLE001
                st.caption(f"{DB_LABELS[d]}: {str(exc).splitlines()[0]}")
                continue
            fig.add_scatter(x=[p[0] for p in pts], y=[p[1] for p in pts], mode="lines+markers",
                            name=DB_LABELS[d] + (" (default)" if d == DEFAULT_DATABASE else ""))
        fig.add_hline(y=E0, line_dash="dash", annotation_text="E° (no complexes, γ = 1)")
        fig.update_layout(xaxis_title="Zn (mol/kg, as ZnSO₄)", yaxis_title="E°' (V vs SHE)", height=430,
                          title=f"Apparent formal potential at pH {pH}, Fe(III) = Fe(II) = 0.01 mol/kg")
        st.plotly_chart(fig, use_container_width=True)
        st.caption("All four databases agree on E° within 3 mV. The spread is entirely Fe(III)–sulfate and "
                   "hydrolysis complexation plus activity coefficients.")
    with t3:
        st.dataframe(logic.phase_rows(r), use_container_width=True, hide_index=True)
        if st.button("Find onset pH for each Fe(III) phase"):
            rows = []
            for ph in rf.FE3_PHASES:
                onset = rf.precipitation_onset_pH(ph, r.fe3_total, max(r.fe2_total, 1e-9), T, bg)
                rows.append({"phase": ph, "SI = 0 at pH": None if onset is None else round(onset, 2)})
            st.dataframe(rows, use_container_width=True, hide_index=True)
        st.warning("Thermodynamics only. Goethite and hematite are the stable phases, but at 25 °C "
                   "ferrihydrite, schwertmannite or jarosite usually precipitate first, and Fe²⁺ oxidation by "
                   "air/O₂ is slow in acid. " + badge_markdown("ESTIMATED") +
                   " (Claude's process note, not from a source.)", icon=":material/schedule:")
    with t4:
        checks = st.cache_data(lambda: rf.formal_potential_checks(ctx.db(), COMPARE_DATABASES))()
        st.dataframe([{"case": c.case_id, "database": DB_LABELS[c.database], "computed V": round(c.computed, 4),
                       "measured V": c.measured, "± V": c.tolerance, "pass": c.passed, "source": c.source}
                      for c in checks], use_container_width=True, hide_index=True)
        st.caption("Measured value from a secondary compilation (SOURCED, not VERIFIED): the primary paper "
                   "for this entry is not named in the table.")
