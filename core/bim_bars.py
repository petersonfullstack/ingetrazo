# SPDX-License-Identifier: GPL-3.0-or-later
"""Where the reinforcement of the model lies, bar by bar, as the BIM engine
has it (``bars`` of rust/ingetrazo_bim): what the checks of the code and the
design read. Bars are placed with the engine's ``rebar_place``."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Bar:
    #: Its center line, model metres, a row a point.
    points: np.ndarray
    #: Whether it closes on itself (a stirrup).
    closed: bool
    #: Of steel, hooks included, metres.
    length: float


@dataclass(frozen=True)
class BarSet:
    id: str
    #: The element the bars are in; None for bars read from an IFC file.
    host: str | None
    type: int
    diameter: float
    #: Grade of the steel, as its type says ("" when it does not).
    grade: str
    #: kg of a metre of bar.
    mass: float
    #: The set as the engine keeps it: layout, cover, splice, placement…
    #: (None for bars read from an IFC file).
    set: dict | None
    bars: tuple[Bar, ...]

    @property
    def weight(self) -> float:
        return sum(b.length for b in self.bars) * self.mass


def bar_sets(link, hosts=None) -> list[BarSet]:
    """The sets of bars in the elements ``hosts`` (of all when None)."""
    given = {} if hosts is None else {"hosts": [int(h) for h in hosts]}
    out = []
    for name, row in link.ask("bars", **given).items():
        cuts = np.cumsum(row["count"])[:-1]
        lines = np.split(np.reshape(row["points"], (-1, 3)), cuts) \
            if len(row["count"]) else []
        out.append(BarSet(
            name, None if row["host"] is None else str(row["host"]),
            row["type"], row["diameter"], row["grade"], row["mass"],
            row["set"],
            tuple(Bar(p, c, float(n)) for p, c, n in
                  zip(lines, row["closed"], row["length"]))))
    return out
