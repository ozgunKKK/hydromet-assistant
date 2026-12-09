"""The speciation page renders, including the Learn tab sweep."""
from streamlit.testing.v1 import AppTest


def _app():
    import sys
    from pathlib import Path

    import streamlit as st

    sys.path.insert(0, str(Path.cwd()))
    from core.context import AppContext
    from core.registry import discover

    mod = next(m for m in discover(Path("modules")).modules if m.manifest.id == "speciation")
    st.session_state.setdefault("ctx", AppContext())
    mod.render(st.session_state.ctx)


def test_speciation_page_renders():
    at = AppTest.from_function(_app, default_timeout=180).run()
    assert not at.exception, at.exception
    assert at.title[0].value == "Speciation (PHREEQC)"
    assert len(at.warning) >= 3          # data-quality flags for the example solution
    at.selectbox[0].set_value("Ni").run()
    assert not at.exception, at.exception
