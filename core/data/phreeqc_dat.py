"""Minimal reader for PHREEQC .dat files: PHASES entries (reaction, log_k, references comment).

Values are read from the locked files at run time; nothing is typed by hand.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from core.engines.phreeqc_engine import builtin_db_path

_KEYWORDS = {
    "SOLUTION_MASTER_SPECIES", "SOLUTION_SPECIES", "PHASES", "EXCHANGE_MASTER_SPECIES",
    "EXCHANGE_SPECIES", "SURFACE_MASTER_SPECIES", "SURFACE_SPECIES", "RATES", "END", "PITZER", "SIT",
    "LLNL_AQUEOUS_MODEL_PARAMETERS", "NAMED_EXPRESSIONS", "ISOTOPES", "CALCULATE_VALUES",
    "ISOTOPE_RATIOS", "ISOTOPE_ALPHAS", "MEAN_GAMMAS", "SOLID_SOLUTIONS", "KNOBS", "PRINT",
}
PHASE_KEY = "__phase__"
_TERM_SPLIT = re.compile(r"\s+\+\s+")
_COEF = re.compile(r"^(\d+(?:\.\d+)?)?\s*(\S.*)$")


@dataclass(frozen=True)
class Phase:
    name: str
    reaction: str
    stoich: dict[str, float]   # products positive, reactants negative; the phase itself is PHASE_KEY
    log_k: float
    references: str


def parse_reaction(text: str, phase: bool = False) -> dict[str, float]:
    """Parse 'a A + b B = c C'. With phase=True the first left-hand term is stored as PHASE_KEY
    (needed for entries like 'O2 = O2' where the gas and the aqueous species share a formula)."""
    left, right = text.split("=", 1)
    out: dict[str, float] = {}
    first = phase
    for side, sign in ((left, -1.0), (right, 1.0)):
        for term in _TERM_SPLIT.split(side.strip()):
            term = term.strip()
            if not term:
                continue
            m = _COEF.match(term)
            coef = float(m.group(1)) if m.group(1) else 1.0
            sp = m.group(2).strip()
            if first:
                sp, first = PHASE_KEY, False
            out[sp] = out.get(sp, 0.0) + sign * coef
    return out


@lru_cache(maxsize=None)
def _phases(db_file: str) -> dict[str, Phase]:
    lines = Path(builtin_db_path(db_file)).read_text(encoding="utf-8-sig", errors="replace").splitlines()
    out: dict[str, Phase] = {}
    in_phases = False
    i = 0
    while i < len(lines):
        raw = lines[i]
        code = raw.split("#", 1)[0].rstrip()
        head = code.strip().split()[0] if code.strip() else ""
        if code and not raw[:1].isspace() and head in _KEYWORDS:
            in_phases = head == "PHASES"
            i += 1
            continue
        if in_phases and code.strip() and not raw[:1].isspace() and "=" not in code:
            name = code.strip().split()[0]
            reaction, log_k, refs = None, None, ""
            j = i + 1
            while j < len(lines):
                r2 = lines[j]
                c2 = r2.split("#", 1)[0].strip()
                if r2.strip() and not r2[:1].isspace() and "=" not in r2 and j > i + 1:
                    break
                if reaction is None and "=" in c2:
                    reaction = c2
                elif c2.lower().startswith("log_k") and log_k is None:
                    log_k = float(c2.split()[1])
                if "References" in r2:
                    refs = r2.split("References", 1)[1].lstrip(" =").strip()
                j += 1
            if reaction is not None and log_k is not None:
                out[name] = Phase(name, reaction, parse_reaction(reaction, phase=True), log_k, refs)
            i = j
            continue
        i += 1
    return out


def get_phase(db_file: str, name: str) -> Phase:
    phases = _phases(db_file)
    if name not in phases:
        raise KeyError(f"{name} not found in PHASES of {db_file}")
    return phases[name]


@dataclass(frozen=True)
class Reaction:
    reaction: str
    stoich: dict[str, float]
    log_k: float
    source_note: str


def find_reaction(db_file: str, reaction_text: str) -> Reaction:
    """Find a reaction line (SOLUTION_SPECIES or PHASES) whose text equals `reaction_text`
    (whitespace-insensitive), with its log_k and any 'log K source' comment that follows."""
    norm = lambda s: re.sub(r"\s+", "", s)  # noqa: E731
    target = norm(reaction_text)
    lines = Path(builtin_db_path(db_file)).read_text(encoding="utf-8-sig", errors="replace").splitlines()
    for i, line in enumerate(lines):
        if norm(line.split("#", 1)[0]) == target:
            log_k, src = None, ""
            for nxt in lines[i + 1:i + 10]:
                c = nxt.split("#", 1)[0].strip()
                if log_k is None and c.lower().startswith("log_k"):
                    log_k = float(c.split()[1])
                if "log K source" in nxt:
                    src = nxt.split(":", 1)[1].strip()
                if c and "=" in c:
                    break
            if log_k is None:
                raise KeyError(f"no log_k after {reaction_text!r} in {db_file}")
            return Reaction(line.strip(), parse_reaction(line.split("#", 1)[0]), log_k, src)
    raise KeyError(f"{reaction_text!r} not found in {db_file}")
