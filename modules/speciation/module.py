"""Aqueous speciation in sulfate media with PHREEQC, compared across databases and activity models."""
from core.registry import ModuleManifest

from . import logic

MANIFEST = ModuleManifest(
    id="speciation",
    title="Speciation (PHREEQC)",
    group="Thermodynamics",
    order=20,
    icon=":material/science:",
    requires_engines=("phreeqc",),
    description="Free ions, sulfate complexes, activity coefficients and saturation indices in one solution, "
                "computed with four PHREEQC databases side by side.",
)


def render(ctx) -> None:
    import numpy as np
    import plotly.graph_objects as go
    import streamlit as st

    from core import activity
    from core.speciation import (COMPARE_DATABASES, DB_LABELS, EXAMPLE_PH, EXAMPLE_TOTALS, MODEL_NOTES,
                                 compare, sweep_free_fraction)
    from core.ui.badges import badge_markdown

    st.title("Speciation (PHREEQC)")
    st.info("Default composition is an **example input**, not plant data. Sulfate is set by charge balance.",
            icon=":material/info:")

    @st.cache_data(show_spinner="Running PHREEQC with four databases…")
    def _compare(totals_items, pH, T):
        return compare(dict(totals_items), pH, T)

    @st.cache_data(show_spinner="Sweeping ZnSO₄ concentration…")
    def _sweep(metal, db):
        return sweep_free_fraction(metal, np.geomspace(0.01, 1.5, 12), db)

    cols = st.columns(7)
    totals = {}
    for c, key in zip(cols[:5], ("Zn", "Cu", "Co", "Ni", "Fe(2)")):
        totals[key] = c.number_input(f"{key} (mol/kg)", 0.0, 3.0, float(EXAMPLE_TOTALS[key]), 0.001,
                                     format="%.3f")
    pH = cols[5].number_input("pH", -1.0, 7.0, EXAMPLE_PH, 0.1)
    T = cols[6].number_input("T (°C)", 5.0, 95.0, 25.0, 5.0)
    totals["S(6)"] = sum(totals.values())          # initial guess, adjusted by charge balance
    totals = {k: v for k, v in totals.items() if v > 0}

    cmp = _compare(tuple(sorted(totals.items())), pH, T)

    tab_res, tab_learn = st.tabs(["Results", "Learn: activity models"])
    with tab_res:
        st.subheader("Same solution, four databases")
        st.dataframe(logic.summary_rows(cmp), use_container_width=True, hide_index=True)
        if cmp.flags:
            st.markdown("**Data-quality warnings (automatic)**")
            for f in cmp.flags:
                st.warning(f, icon=":material/warning:")
        metal = st.selectbox("Species distribution of", ["Zn", "Cu", "Co", "Ni", "Fe"], index=2)
        rows = logic.distribution_rows(cmp, metal)
        fig = go.Figure()
        for sp in dict.fromkeys(r["species"] for r in rows):
            fig.add_bar(name=sp, x=[r["database"] for r in rows if r["species"] == sp],
                        y=[r["percent"] for r in rows if r["species"] == sp])
        fig.update_layout(barmode="stack", yaxis_title=f"% of total {metal}", height=380)
        st.plotly_chart(fig, use_container_width=True)
        st.subheader("Saturation indices (SI ≥ −2 in any database)")
        st.caption("SI > 0: supersaturated, the solid can precipitate. Phase names differ between databases.")
        st.dataframe(logic.saturation_rows(cmp), use_container_width=True, hide_index=True)

    with tab_learn:
        st.markdown(
            "An activity coefficient γ corrects concentration to the 'effective' concentration that enters "
            "every equilibrium constant: *a = γ·m*. In a 0.3 mol/kg ZnSO₄ leach liquor, γ of a 2+ ion is "
            "about 0.2–0.3, so the choice of model moves solubility and redox potentials noticeably.")
        z = 2
        curves = activity.log_gamma_curves(z=z, species="Zn+2")
        fig = go.Figure()
        for name, y in curves.items():
            if name != "I":
                fig.add_scatter(x=curves["I"], y=y, mode="lines", name=name)
        for r in cmp.ok():
            lg = r.speciation.row("Zn+2").log_gamma if "Zn" in totals else None
            if lg is not None:
                fig.add_scatter(x=[r.speciation.ionic_strength], y=[lg], mode="markers",
                                marker=dict(size=11, symbol="diamond"), name=f"PHREEQC {r.label}: Zn²⁺")
        fig.update_layout(xaxis_title="Ionic strength I (mol/kg)", yaxis_title="log γ (z = 2)",
                          yaxis=dict(range=[-3, 0.3]), height=450)
        st.plotly_chart(fig, use_container_width=True)
        p = activity.dh_parameters("llnl.dat")
        st.caption(f"Curves: A = {p.A}, B = {p.B}, Ḃ = {p.bdot} and å(Zn²⁺) read from llnl.dat at 25 °C. "
                   "Diamonds: what PHREEQC computed for your solution with each database.")
        st.markdown("**Why it matters: free Co²⁺/Ni²⁺ as ZnSO₄ rises**")
        m2 = st.selectbox("Metal (0.01 mol/kg)", ["Co", "Ni", "Cu", "Fe"], index=0)
        fig = go.Figure()
        for db in COMPARE_DATABASES:
            try:
                pts = _sweep(m2, db)
            except Exception as exc:  # database cannot speciate this system
                st.caption(f"{DB_LABELS[db]}: {str(exc).splitlines()[0]}")
                continue
            fig.add_scatter(x=[p_[0] for p_ in pts], y=[100 * p_[1] for p_ in pts], mode="lines+markers",
                            name=DB_LABELS[db])
        fig.update_layout(xaxis_type="log", xaxis_title="Zn (mol/kg, as ZnSO₄)",
                          yaxis_title=f"free {m2}²⁺ (% of total)", height=420)
        st.plotly_chart(fig, use_container_width=True)
        st.markdown("**Models at a glance**")
        st.dataframe([{"model": k, "idea": v[0], "rough validity": v[1], "status": v[2]}
                      for k, v in MODEL_NOTES.items()], use_container_width=True, hide_index=True)
        st.caption(badge_markdown("ESTIMATED") + " Validity ranges are textbook rules of thumb recalled by "
                   "Claude, not checked against a primary source.")
