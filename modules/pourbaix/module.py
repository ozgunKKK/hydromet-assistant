"""Eh–pH (Pourbaix) diagrams at 25 °C, computed with pymatgen from the sourced ΔG°f table."""
from core.registry import ModuleManifest

from . import logic

MANIFEST = ModuleManifest(
    id="pourbaix",
    title="Pourbaix diagrams",
    group="Thermodynamics",
    order=10,
    icon=":material/show_chart:",
    requires_engines=("pourbaix",),
    description="Eh–pH diagrams for the cake metals, 25 °C, ideal solution.",
)

ELEMENTS = ["Zn", "Co", "Ni", "Cu", "Cd", "Fe", "As", "Sb"]


def render(ctx) -> None:
    import numpy as np
    import plotly.express as px
    import plotly.graph_objects as go
    import streamlit as st

    from core.data import db
    from core.engines.pourbaix_engine import domains
    from core.ui.badges import badge_markdown

    st.title("Pourbaix diagrams")
    st.warning(
        "25 °C only. Activity = concentration (ideal solution). Metal–H₂O systems: sulfate complexes are not "
        "included here. Thermodynamic stability only, no kinetics.",
        icon=":material/info:",
    )
    c1, c2, c3 = st.columns([2, 1, 1])
    elements = c1.multiselect("Elements", ELEMENTS, default=["Cu"], max_selections=3)
    logc = c2.slider("log a (each dissolved metal)", -8.0, 0.0, -6.0, 0.5)
    show_water = c3.checkbox("Water stability lines", True)
    if not elements:
        st.info("Select at least one element.")
        return
    con = ctx.db()
    try:
        res = ctx.engine("pourbaix").build(con, elements, concentration=10.0 ** logc, profile=ctx.profile)
    except db.NotAvailable as exc:
        st.error(f"No data for this selection in profile '{ctx.profile}': {exc}")
        return

    fig = go.Figure()
    for i, (name, verts) in enumerate(sorted(domains(res).items())):
        closed = np.vstack([verts, verts[:1]])
        palette = px.colors.qualitative.Pastel
        fig.add_trace(go.Scatter(x=closed[:, 0], y=closed[:, 1], fill="toself", mode="lines",
                                 fillcolor=palette[i % len(palette)], line=dict(color="black", width=1),
                                 name=name,
                                 hoverinfo="name", showlegend=False))
        x, y = logic.label_point(verts)
        fig.add_annotation(x=x, y=y, text=name, showarrow=False, font=dict(size=11))
    if show_water:
        pH = np.array([-2.0, 16.0])
        for name, E in logic.water_lines(con, ctx.profile, pH).items():
            fig.add_trace(go.Scatter(x=pH, y=E, mode="lines", line=dict(dash="dash", color="royalblue"),
                                     name=name))
    fig.update_layout(xaxis_title="pH", yaxis_title="E / V vs SHE", height=650,
                      xaxis=dict(range=[-2, 16]), yaxis=dict(range=[-2, 2.5]),
                      title=f"{'–'.join(elements)}–H₂O, 25 °C, log a = {logc:g}")
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Species used")
    rows = logic.species_table(res)
    st.dataframe(rows, use_container_width=True, hide_index=True)
    st.caption("Status legend: " + " ".join(badge_markdown(s) for s in
                                            ("VERIFIED", "SOURCED", "DB_INHERITED", "ESTIMATED", "UNVERIFIED")))
    if res.skipped:
        st.warning(f"Left out (no value in profile '{ctx.profile}'): {', '.join(res.skipped)}")
