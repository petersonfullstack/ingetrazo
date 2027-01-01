# SPDX-License-Identifier: GPL-3.0-or-later
"""How much steel the bars of the model are, by storey, by sort of piece and
by size: for the quantities of the BIM panel and their CSV."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

#: The sorts of pieces, in the order they are told.
KINDS = {"foundation": "Foundations", "column": "Structural columns",
         "beam": "Beams", "floor": "Slabs", "stair": "Stairs",
         "wall": "Concrete walls"}


@dataclass(frozen=True)
class Row:
    storey: str
    kind: str
    piece: str
    steel: str
    #: mm.
    d: float
    count: int
    #: Metres of bar and their kilos, hooks and laps included.
    long: float
    kg: float


def rows(scene) -> list[Row]:
    """Every size of bar of every piece; empty without reinforcement. Kept
    until the project of the engine changes."""
    from core.bim_bars import bar_sets
    link = getattr(scene, "bim", None)
    if link is None or not link.has_project or link.asleep():
        return []
    elements = link.project["elements"]
    key = link.project["revision"]
    kept = getattr(link, "bar_rows", None)
    if kept is not None and kept[0] == key:
        return kept[1]
    got: dict = defaultdict(lambda: [0, 0.0, 0.0])
    names = {lv["id"]: lv["name"] for lv in link.project["levels"]}
    there = any(r["category"] == "rebar" for r in elements.values())
    for s in bar_sets(link) if there else ():
        host = elements.get(s.host) or {}
        row = got[names.get(host.get("level"), ""), host.get(
            "category", ""), host.get("mark") or "", s.grade,
            round(s.diameter * 1000, 1)]
        row[0] += len(s.bars)
        row[1] += sum(b.length for b in s.bars)
        row[2] += s.weight
    order = {n: k for k, n in enumerate(names.values())}
    out = [Row(*k, *v) for k, v in sorted(got.items(), key=lambda r: (
        order.get(r[0][0], -1), *map(str, r[0][1:4]), r[0][4]))]
    link.bar_rows = key, out
    return out


def added(some, *by) -> dict:
    """Their kilos by some of their fields: ``{(storey, d): kg}``."""
    out: dict = defaultdict(float)
    for r in some:
        out[tuple(getattr(r, k) for k in by)] += r.kg
    return dict(out)


def csv(scene) -> str:
    """A line a size of bar of each piece; empty without reinforcement."""
    some = rows(scene)
    return "".join(["storey,element,piece,steel,diameter_mm,bars,length_m,"
                    "weight_kg\n"] * bool(some) + [
        f'"{r.storey}",{r.kind},"{r.piece}",{r.steel},{r.d:g},{r.count},'
        f"{r.long:.2f},{r.kg:.2f}\n" for r in some])
