"""The Fe redox page renders in both input modes."""
from streamlit.testing.v1 import AppTest


def _app():
    import sys
    from pathlib import Path

    import streamlit as st

    sys.path.insert(0, str(Path.cwd()))
    from core.context import AppContext
    from core.registry import discover

    mod = next(m for m in discover(Path("modules")).modules if m.manifest.id == "fe_redox")
    st.session_state.setdefault("ctx", AppContext())
    mod.render(st.session_state.ctx)


def test_fe_redox_page_both_modes():
    at = AppTest.from_function(_app, default_timeout=180).run()
    assert not at.exception, at.exception
    assert at.title[0].value == "Fe³⁺/Fe²⁺ redox"
    at.radio[0].set_value("Eh and total Fe → Fe(III)/Fe(II)").run()
    assert not at.exception, at.exception
    at.button[0].click().run()
    assert not at.exception, at.exception
