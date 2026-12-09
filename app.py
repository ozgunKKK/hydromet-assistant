"""Shell: discovers modules and builds the menu. This file does NOT change when a page is added."""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.context import AppContext  # noqa: E402
from core.registry import discover  # noqa: E402

st.set_page_config(page_title="Hydromet Assistant", layout="wide")

if "ctx" not in st.session_state:
    st.session_state.ctx = AppContext()
ctx: AppContext = st.session_state.ctx

found = discover(ROOT / "modules")
ctx.shared["module_rows"] = [
    {"module": m.manifest.id, "title": m.manifest.title, "group": m.manifest.group}
    for m in found.modules
]
ctx.shared["broken_modules"] = [{"folder": b.folder, "error": b.error} for b in found.broken]

with st.sidebar:
    ctx.profile = st.radio(
        "Data profile",
        ["v1", "v1-verified"],
        index=["v1", "v1-verified"].index(ctx.profile),
        help="v1: database constants and estimates, labelled. v1-verified: verified values only.",
    )
    if found.broken:
        st.warning(f"{len(found.broken)} module(s) failed to load; details on the Home page.")


def _page_for(module):
    def _run():
        try:
            module.render(ctx)
        except Exception as exc:  # one page's error does not affect the others
            st.error(f"Error on page '{module.manifest.title}': {exc}")
            st.exception(exc)

    return st.Page(
        _run,
        title=module.manifest.title,
        icon=module.manifest.icon,
        url_path=module.manifest.id,
        default=(module.manifest.id == "home"),
    )


groups: dict[str, list] = {}
for m in found.modules:
    groups.setdefault(m.manifest.group, []).append(_page_for(m))

st.navigation(groups).run()
