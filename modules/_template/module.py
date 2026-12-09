"""TEMPLATE MODULE. To add a new page:

1. Copy this folder:  modules/_template  ->  modules/<new_id>
   (id: lowercase letters, digits and underscores; starts with a letter)
2. In MANIFEST below, set `id` equal to the folder name and write the title.
3. Put the calculation in logic.py and the drawing in render().
4. Update the test under tests/.
Do not change any other file; the app finds the new module by itself.

Rule: this file may import only `core` and files in its own folder,
never another module (tests/test_import_rule.py enforces this).
"""
from core.registry import ModuleManifest

from . import logic

MANIFEST = ModuleManifest(
    id="_template",
    title="Template",
    group="General",
    order=999,
    description="Starting point for a new module.",
)


def render(ctx) -> None:
    import streamlit as st

    st.title(MANIFEST.title)
    st.write(logic.example_calculation(2.0))
