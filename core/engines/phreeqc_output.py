"""Parser for PHREEQC's text output: description of solution, species distribution, saturation indices."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_NUM = r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?"


@dataclass
class SpeciesRow:
    species: str
    molality: float
    activity: float
    log_gamma: float
    group: str            # element/valence header it was listed under, e.g. 'Co(2)'


@dataclass
class Speciation:
    pH: float | None = None
    pe: float | None = None
    ionic_strength: float | None = None
    temperature_C: float | None = None
    totals: dict[str, float] = field(default_factory=dict)        # group header -> total molality
    species: list[SpeciesRow] = field(default_factory=list)
    saturation: dict[str, tuple[float, str]] = field(default_factory=dict)   # phase -> (SI, formula)
    redox_couples: dict[str, tuple[float, float]] = field(default_factory=dict)  # 'Fe(2)/Fe(3)' -> (pe, Eh V)

    def species_in(self, group_prefix: str) -> list[SpeciesRow]:
        """Rows listed under an element header, e.g. 'Cu' matches 'Cu(1)' and 'Cu(2)'."""
        return [r for r in self.species if r.group.split("(")[0] == group_prefix]

    def element_total(self, element: str) -> float:
        """Total molality of an element summed over its valence groups (e.g. Cu(1) + Cu(2))."""
        return sum(v for k, v in self.totals.items() if k.split("(")[0] == element)

    def distribution(self, element: str) -> dict[str, float]:
        """Species -> fraction of the element total (by molality, per atom of the element)."""
        total = self.element_total(element)
        if total <= 0:
            return {}
        out: dict[str, float] = {}
        for r in self.species_in(element):
            n = _atoms(r.species, element)
            out[r.species] = out.get(r.species, 0.0) + n * r.molality / total
        return out

    def row(self, species: str) -> SpeciesRow:
        for r in self.species:
            if r.species == species:
                return r
        raise KeyError(species)


def _atoms(species: str, element: str) -> int:
    """Number of `element` atoms in a PHREEQC species name, e.g. Cu2(OH)2+2 -> 2. Parentheses groups with
    a multiplier, e.g. Zn(SO4)2-2, multiply only what is inside them."""
    name = re.sub(r"[+-]\d*$", "", species.split(":")[0])
    total = 0
    # expand (..)n groups
    while "(" in name:
        name = re.sub(r"\(([^()]*)\)(\d*)", lambda m: m.group(1) * int(m.group(2) or 1), name)
    for m in re.finditer(r"([A-Z][a-z]?)(\d*)", name):
        if m.group(1) == element:
            total += int(m.group(2) or 1)
    return max(total, 1)


def _section(text: str, title: str) -> str:
    i = text.rfind(title)       # last occurrence = final (equilibrated) state
    if i < 0:
        return ""
    j = text.find("----\n", i + len(title) + 40)
    nxt = re.search(r"\n[A-Z][a-z].*-{10,}", text[i + len(title):])
    end = i + len(title) + nxt.start() if nxt else len(text)
    return text[i:end]


def parse(text: str) -> Speciation:
    out = Speciation()
    desc = _section(text, "Description of solution")
    for key, attr in (("pH", "pH"), ("pe", "pe"), ("Ionic strength (mol/kgw)", "ionic_strength"),
                      ("Temperature (°C)", "temperature_C")):
        m = re.search(rf"^\s*{re.escape(key)}\s*=\s*({_NUM})", desc, re.M)
        if m:
            setattr(out, attr, float(m.group(1)))
    dist = _section(text, "Distribution of species")
    group = ""
    for line in dist.splitlines()[1:]:
        if not line.strip() or line.strip().startswith(("Species", "Log", "Distribution")):
            continue
        parts = line.split()
        if not line.startswith(" ") and len(parts) >= 2:
            group = parts[0]
            try:
                out.totals[group] = float(parts[1])
            except ValueError:
                pass
            continue
        if len(parts) >= 6:
            try:
                out.species.append(SpeciesRow(parts[0], float(parts[1]), float(parts[2]), float(parts[5]), group))
            except ValueError:
                continue
    for line in _section(text, "Redox couples").splitlines()[1:]:
        parts = line.split()
        if len(parts) == 3 and "/" in parts[0]:
            try:
                out.redox_couples[parts[0]] = (float(parts[1]), float(parts[2]))
            except ValueError:
                continue
    sat = _section(text, "Saturation indices")
    for line in sat.splitlines():
        parts = line.split()
        if len(parts) >= 5 and not line.strip().startswith(("Phase", "**", "For")):
            try:
                out.saturation[parts[0]] = (float(parts[1]), parts[4])
            except ValueError:
                continue
    return out
