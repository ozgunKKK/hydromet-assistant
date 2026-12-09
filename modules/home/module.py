"""Home page: project status, loaded modules and calculation engines."""
from core.registry import ModuleManifest

from . import logic

MANIFEST = ModuleManifest(
    id="home",
    title="Home",
    group="General",
    order=0,
    icon=":material/home:",
    description="App status, modules and engines.",
)


def render(ctx) -> None:
    import streamlit as st

    st.title("Hydrometallurgy Process Design Assistant")
    st.caption("MVP case: Zn purification cementation cake (Co, Ni, Cu, Cd, As, Sb, Zn⁰ + Fe)")
    st.info("This build is the skeleton. Thermodynamic data and calculation pages are added in later steps.")
    st.subheader("Calculation engines")
    st.table(logic.engine_rows(ctx))
    st.subheader("Loaded modules")
    st.table(ctx.shared.get("module_rows", []))
    broken = ctx.shared.get("broken_modules", [])
    if broken:
        st.subheader("Modules that failed to load")
        for b in broken:
            st.error(f"{b['folder']}: module failed to load")
            st.code(b["error"])
