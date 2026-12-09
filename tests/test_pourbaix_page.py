"""The Pourbaix page renders without an exception for single- and multi-element selections."""
from streamlit.testing.v1 import AppTest


def _app():
    import sys
    from pathlib import Path

    import streamlit as st

    sys.path.insert(0, str(Path.cwd()))
    from core.context import AppContext
    from core.registry import discover

    mod = next(m for m in discover(Path("modules")).modules if m.manifest.id == "pourbaix")
    st.session_state.setdefault("ctx", AppContext())
    mod.render(st.session_state.ctx)


def test_pourbaix_page_single_and_multi():
    at = AppTest.from_function(_app, default_timeout=120).run()
    assert not at.exception, at.exception
    assert at.title[0].value == "Pourbaix diagrams"
    at.multiselect[0].set_value(["Co", "Ni", "Cu"]).run()
    assert not at.exception, at.exception
    at.slider[0].set_value(-2.0).run()
    assert not at.exception, at.exception
