# SPDX-License-Identifier: GPL-3.0-or-later
"""The typical details of a structure: how bars are bent, how long they are
anchored and lapped, their cover, what goes round an opening, how a column
starts. Each is read from the criteria of the work, so that what the sheet
says is what the bars were made by. The user's own come from a file of a CAD
(formats/draft_in.py) and are kept in the document."""
from __future__ import annotations

from core import nbr6118 as code
from core.calc_drawings import Drawing, _heading, wrapped
from core.drafting import (BAR, CONCRETE, EARTH, HOOP, INK, THIN, Draft,
                           moved, num)
from core.i18n import tr

#: ``{key: title}`` of those the program draws.
DETAILS = {"hooks": "Hooks and bends", "laps": "Anchorage and laps",
           "cover": "Cover of the bars", "opening": "Opening in a slab",
           "edge": "Free edge of a slab",
           "starter": "Start of a column on its foundation"}


def drawings(whole, own=(), kinds=None) -> list[Drawing]:
    """The details, and the ``own`` ones of the document."""
    out = []
    for key, words in DETAILS.items():
        if kinds is None or key in kinds:
            d = {"hooks": _hooks, "laps": _laps, "cover": _cover,
                 "opening": _opening, "edge": _edge,
                 "starter": _starter}[key](whole.criteria)
            marks, w, h = d.trimmed()
            out.append(Drawing(("details", key, "", 0), tr(words), "", marks,
                               w, h))
    for d in own:
        out.append(Drawing(("details", "own", d["name"], 0), d["name"],
                           d.get("scale", ""), moved(d["marks"], 0, 0),
                           d["w"], d["h"]))
    return out


def _bars(criteria) -> list[tuple[str, float]]:
    """Every size the work uses, once."""
    return sorted({(s, d) for use in criteria["bars"].values()
                   for s, d in use}, key=lambda b: (b[1], b[0]))


def _named(steel: str, d: float) -> str:
    return f"{steel} ø{num(d * 1000)}"


def _said(d: Draft, y: float, wide: float, *lines) -> float:
    """Notes under a figure."""
    for words in lines:
        for line in wrapped(words, 1.9, wide):
            d.text(0, y, line, 1.9, THIN)
            y += 3.3
    return y


def _hooks(c) -> Draft:
    """The pins and the straight ends of hooks (NBR 6118, 9.4.2.3, 9.4.6.1
    and Tables 9.1 and 9.2)."""
    d = Draft()
    # The three hooks of a bar.
    for x, words, points in (
            (6, tr("at a right angle") + ": 8 ø", [(0, 16), (26, 16),
                                                   (26, 4)]),
            (52, "45°: 4 ø", [(0, 16), (26, 16), (19, 9)]),
            (98, tr("half round") + ": 2 ø", [(0, 16), (26, 16), (28, 14.5), (
                28, 10.5), (26, 9), (21, 9)])):
        d.path([(x + u, v) for u, v in points], BAR, .6)
        d.text(x + 13, 21, words, 2.0, INK, "center")
    main = sorted({(s, v) for use in ("beam_main", "column_main",
                                      "foundation_main", "slab_bottom",
                                      "slab_top", "beam_hanger")
                   for s, v in c["bars"][use]}, key=lambda b: (b[1], b[0]))
    y = d.table(0, 27, tr("Bars of the beams, columns and slabs").upper(), [
        tr("Bar"), tr("Pin (cm)"), tr("End at 90° (cm)"), tr(
            "End at 45° (cm)"), tr("End at 180° (cm)")], [
        [_named(s, v), num(code.pin(s, v) * 100), num(800 * v), num(
            400 * v), num(200 * v)] for s, v in main], [30] + [26] * 4)
    hoops = sorted({(s, v) for use, rows in c["bars"].items()
                    if use.endswith("stirrup") for s, v in rows},
                   key=lambda b: (b[1], b[0]))
    y = d.table(0, y + 5, tr("Stirrups").upper(), [
        tr("Bar"), tr("Pin (cm)"), tr("End at 90° (cm)"), tr(
            "End at 135° (cm)")], [
        [_named(s, v), num(code.stirrup_pin(s, v) * 100), num(
            code.stirrup_tail(v, 90) * 100), num(code.stirrup_tail(
                v, 135) * 100)] for s, v in hoops], [35, 33, 33, 33])
    _said(d, y + 5, 134, tr("Ends are the straight length after the bend. "
                            "NBR 6118, {clauses}.",
                            clauses="9.4.2.3, 9.4.6.1"))
    return d


def _laps(c) -> Draft:
    """How long bars are anchored and lapped in each concrete of the work."""
    d = Draft()
    # Two bars beside one another.
    d.line(0, 6, 78, 6, BAR, .6)
    d.line(42, 8, 120, 8, BAR, .6)
    d.dim((42, 14), (78, 14), tr("lap"), 9)
    y, names = 24.0, {"foundation": "foundations", "column": "columns",
                      "beam": "beams", "slab": "slabs"}
    by: dict = {}
    for key, words in names.items():
        by.setdefault(c.concrete(key), []).append(tr(words))
    bars = [b for b in _bars(c) if b[0] != "CA-25"]
    for concrete, where in by.items():
        rows = []
        for steel, v in bars:
            good, bad = (code.basic_anchorage(concrete, steel, v, g)
                         for g in (True, False))
            rows.append([_named(steel, v), *(num(x * 100, 0) for x in (
                good, bad, code.anchorage(good, v, hook=True),
                code.tension_lap(good, v, .5), code.tension_lap(good, v, 1.0),
                code.compression_lap(good, v)))])
        y = d.table(0, y, f"C{concrete.grade} — {', '.join(where)}".upper()
                    + " (cm)", [tr("Bar"), tr("Straight"), tr("Bad bond"), tr(
                        "With hook"), tr("Lap of half"), tr("Lap of all"),
                        tr("Compression")], rows, [28] + [20] * 6) + 5
    _said(d, y, 148, tr(
        "Anchorage of all a bar can take; less where the sheet says so. "
        "Laps with that part of the bars in one section. Bad bond: more than "
        "30 cm of concrete under the bar; the laps there are 1.43 times "
        "these. NBR 6118, {clauses}.", clauses="9.3.1, 9.4.2, 9.5.2"))
    return d


def _cover(c) -> Draft:
    """A corner with its cover, and the cover of each piece."""
    d = Draft()
    d.cut([(0, 0), (46, 0), (46, 30), (0, 30)], CONCRETE, .4)
    d.path([(6, 0), (6, 24), (46, 24)], HOOP, .8)
    for x in (9, 24, 39):
        d.circle(x, 21.4, 1.6, BAR, .2, BAR)
    d.dim((20, 24.4), (20, 30), "c", None, side=-1)
    d.dim((0, 12), (5.6, 12), "c")
    rows = []
    for key, words in (("slab", "slabs"), ("beam", "beams"), (
            "column", "columns"), ("foundation", "foundations")):
        cover = c.cover(key)
        rows.append([tr(words), f"C{c.concrete(key).grade}", num(cover * 100),
                     num(code.most_aggregate(cover) * 1000, 0)])
    y = d.table(54, 0, tr("Cover").upper(), [
        tr("Piece"), tr("Concrete"), "c (cm)", tr("Aggregate, at most (mm)")
        ], rows, [28, 20, 16, 36])
    _said(d, max(y, 30) + 6, 150, tr(
        "The cover is of the outermost bar, the stirrup too, kept by spacers "
        "of that height. NBR 6118, {clauses}.", clauses="7.4.7"))
    return d


def _opening(c) -> Draft:
    """What goes round an opening (20.2)."""
    d = Draft()
    d.box(0, 0, 110, 76, THIN, .18)
    d.box(38, 26, 34, 24, INK, .4, "#ffffff")
    d.line(38, 26, 72, 50, THIN, .13)
    d.line(72, 26, 38, 50, THIN, .13)
    for y in (20.5, 23, 53, 55.5):        # two on each side, past its edges
        d.line(18, y, 92, y, BAR, .5)
    for x in (32.5, 35, 75, 77.5):
        d.line(x, 8, x, 68, BAR, .5)
    d.dim((18, 62), (38, 62), "≥ lb, 2 h", 57)
    d.leader(88, 20.5, 98, 12, tr("on each side, half of what is cut"), BAR)
    _said(d, 84, 110, tr(
        "The bars cut by the opening are put back beside it, half on each "
        "side and no fewer than one, lb past its edges; its faces are closed "
        "by bars in U. NBR 6118, {clauses}.", clauses="20.2"))
    return d


def _edge(c) -> Draft:
    """The bars that close a free edge (20.2)."""
    d = Draft()
    d.cut([(0, 0), (80, 0), (80, 22), (0, 22)], CONCRETE, .4)
    d.path([(44, 3.5), (76.5, 3.5), (76.5, 18.5), (44, 18.5)], HOOP, .6)
    for x, y in ((74.5, 5.5), (74.5, 16.5)):
        d.circle(x, y, 1.1, BAR, .2, BAR)
    d.line(0, 19.7, 76.5, 19.7, BAR, .6)
    d.dim((44, 28), (76.5, 28), "2 h", 23)
    d.dim((-6, 0), (-6, 22), "h", -1)
    _said(d, 37, 110, tr(
        "Bars in U along the edge, two slab depths into it, and one bar in "
        "each of their corners. NBR 6118, {clauses}.", clauses="20.2"))
    return d


def _starter(c) -> Draft:
    """A column that starts on a footing, on its lean concrete."""
    d = Draft()
    lean = c["blinding"]
    d.path([(-14, 62), (94, 62), (94, 72), (-14, 72)], EARTH, .05, True,
           EARTH)
    if lean:
        d.box(-4, 62, 88, 3.5, INK, .2, "#e7e2d6")
    d.cut([(0, 40), (80, 40), (80, 62), (0, 62)], CONCRETE, .4)
    d.box(28, 0, 24, 40, INK, .4, "#d9dde1")
    d.path([(4, 53), (4, 59), (76, 59), (76, 53)], BAR, .6)
    for x in range(9, 76, 6):
        d.circle(x, 57.6, .9, BAR, .2, BAR)
    for x, way in ((31, -1), (49, 1)):
        d.path([(x, 8), (x, 56), (x + way * 9, 56)], BAR, .7)
        d.line(x - way * 1.6, 0, x - way * 1.6, 38, BAR, .7)
    for y in (4, 11, 18, 25, 32, 45, 51):
        d.line(30, y, 50, y, HOOP, .3)
    d.dim((60, 8), (60, 40), tr("lap"), 53, side=-1)
    base = num(c.cover("foundation") * 100)
    d.leader(70, 60.5, 92, 52, tr("cover {cm} cm", cm=base))
    if lean:
        d.leader(70, 64, 92, 80, tr("lean concrete, {cm} cm", cm=num(
            lean * 100)))
    _heading(d, 0, -8, tr("Column and footing"), tr("not to scale"))
    _said(d, 90, 120, tr(
        "The starter bars stand on the mesh of the footing, held by their "
        "stirrups, and go over the joint by the lap of the column. NBR 6118, "
        "{clauses}.", clauses="9.5.2, 22.6.4.1"))
    return d


