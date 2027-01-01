# SPDX-License-Identifier: GPL-3.0-or-later
"""The model seen by its pieces: a colour for each sort of them — columns,
beams, slabs, foundations, stairs… — (:attr:`core.style.Style.color_by_kind`)
and its reinforcement in 3D (:attr:`core.style.Style.bars`)."""
from __future__ import annotations

from core.bim_link import CLASSES

#: The colour of each structural piece, RGB 0 to 1, and of its bars; of any,
#: the stirrups are grey. No code sets them: each project does. These six are
#: told apart two by two, by those who do not see red or green too (at least
#: 11 of CIE OKLab x 100), on white.
COLORS = {"column": (.180, .357, .694), "beam": (.886, .420, 0.0),
          "floor": (.290, .639, .490), "foundation": (.647, .059, .141),
          "stair": (.702, .467, .851), "wall": (.816, .722, 0.0)}
COLORS |= {"pile": COLORS["foundation"], "ramp": COLORS["stair"]}
#: What is not of the structure.
OTHER = (.82, .83, .84)
_KINDS = {CLASSES[c]: c for c in COLORS if c in CLASSES}


def kind_of(scene, group) -> str:
    """The category of the piece a group is, by its IFC class — the engine
    may not be up yet."""
    return _KINDS.get((getattr(group, "ifc", None) or {}).get("class"), "")


def paint(scene, group) -> dict:
    """What dresses every face of a piece when the model is seen by them:
    the table of the layers, empty, and its own colour
    (:func:`core.materials.effective_attrs`)."""
    return {"by_layer": {}, "color": COLORS.get(kind_of(scene, group), OTHER)}


def bars(scene):
    """The bars of the model that are shown, round and as lines
    (:func:`core.bar_rods.rods`); None when it has none."""
    from core.bar_rods import rods
    from core.bim_bars import bar_sets
    link = getattr(scene, "bim", None)
    if link is None or link.asleep():
        return None
    shown = frozenset(link.shown)
    key = link.project["revision"], link.phase, shown
    kept = getattr(link, "bar_rods", None)
    if kept is not None and kept[0] == key:
        return kept[1]
    rows = link.project["elements"]
    got = rods([s for s in bar_sets(link) if s.host is None or link.id_of(
        int(s.host)) in shown], {n: r["category"] for n, r in rows.items()}) \
        if any(r["category"] == "rebar" for r in rows.values()) else None
    link.bar_rods = key, got
    return got
