# SPDX-License-Identifier: GPL-3.0-or-later
"""The bars against the rules of NBR 6118 (core/rebar_check.py): each rule at
its limit and out of it, on pieces made here bar by bar, without the engine."""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from core import nbr6118 as code
from core import rebar_check as rc
from core.bim_bars import Bar, BarSet
from core.bim_members import Beam, Column, Members, Slab, Support
from core.calc_checks import FAIL, FORCE, PASS, UNVERIFIED, Report
from core.calc_criteria import Criteria, changed

CRITERIA = Criteria()                      # C25, class II, gravel of 19 mm
HOOKS = {"angle": 135.0, "tail": 10.0}


def _set(name, layout, lines, d, steel="CA-50", closed=False, cover=.03,
         host=1, **more):
    bars = tuple(Bar(np.array(p, float), closed, float(np.linalg.norm(
        np.diff(np.array(p, float), axis=0), axis=1).sum())) for p in lines)
    return BarSet(str(name), str(host), 1, d, steel, 1.0,
                  {"layout": layout, "cover": cover, **more}, bars)


def _results(m, sets, criteria=CRITERIA, members=(), main=None) -> dict:
    """The result of each verification, the worst of those of one name."""
    every = Members({x.id: x for x in (m, *members)})
    report = rc.report(m, sets, criteria, every, main or {})
    out: dict = {}
    for c in Report(1, m.kind, m.name, report.checks).ordered():
        out.setdefault(c.name, c)
    return out


def _is(found, name, result, value=None):
    assert found[name].result == result, found[name]
    if value is not None:
        assert found[name].value == pytest.approx(value, abs=1e-6)


# ---- columns -------------------------------------------------------------------

def _column(w=.2, d=.2, h=3.0, **more):
    return Column(**{**dict(id=1, kind="column", group="column", name="P1",
                            at=np.zeros(2), size=(w, d), z=(0.0, h)), **more})


def _column_bars(m, d=.010, t=.005, every=.10, cover=.03, spots=None,
                 top=None, first=None, hooks=HOOKS):
    x, y = (s / 2 - cover - t - d / 2 for s in m.size)
    spots = spots or [(-x, -y), (x, -y), (x, y), (-x, y)]
    end = m.height - cover if top is None else top
    x, y = (s / 2 - cover - t / 2 for s in m.size)
    at = np.arange(every / 2 if first is None else first, m.height, every)
    return [
        _set("a", {"Longitudinal": {"face": "Perimeter", "count": 4}},
             [[(*p, 0), (*p, end)] for p in spots], d, cover=cover),
        _set("b", {"Stirrups": {"spacing": every, "hooks": hooks}},
             [[(-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)] for z in at],
             t, "CA-60", True, cover)]


def test_a_right_column_waits_only_for_the_forces():
    m = _column()
    found = _results(m, _column_bars(m))
    waits = {n for n, c in found.items() if c.result == FORCE}
    assert waits == {"Least main steel by the axial force",
                     "Strength (bending, axial force and shear)"}
    assert {n for n, c in found.items() if c.result == UNVERIFIED} == {
        "Starter bars at the base of the column"}
    assert not [n for n, c in found.items() if c.result == FAIL]


@pytest.mark.parametrize("size, side, area", [
    ((.19, .19), PASS, PASS), ((.14, .26), PASS, PASS),
    ((.14, .25), PASS, FAIL), ((.13, .30), FAIL, PASS)])
def test_the_size_of_a_column(size, side, area):
    m = _column(*size)
    found = _results(m, _column_bars(m))
    _is(found, "Least side of the column", side)
    _is(found, "Section of the column", area)
    assert bool(found["Least side of the column"].note) == (
        .14 <= min(size) < .19), "told that the forces grow"


def test_a_column_that_is_a_wall_is_told():
    m = _column(.2, 1.0)
    assert "Column wider than five times its side" not in _results(
        m, _column_bars(m))
    m = _column(.2, 1.05)
    _is(_results(m, _column_bars(m)),
        "Column wider than five times its side", UNVERIFIED)


def test_the_main_bars_of_a_column():
    m = _column()
    _is(_results(m, _column_bars(m, .010)), "Diameter of the main bars", PASS)
    _is(_results(m, _column_bars(m, .008)), "Diameter of the main bars", FAIL)
    _is(_results(m, _column_bars(m, .025, .0063)),
        "Thickest main bar (side / 8)", PASS)
    _is(_results(m, _column_bars(m, .032, .008)),
        "Thickest main bar (side / 8)", FAIL)
    # 4 bars of 10 mm are 3.14 cm²: 0.4 % of 785 cm².
    for depth, ends in ((.39, PASS), (.40, FAIL)):
        m = _column(.2, depth)
        _is(_results(m, _column_bars(m)), "Least main steel (0.4 %)", ends)
    # Bars that stop half way leave the rest without steel.
    m = _column()
    _is(_results(m, _column_bars(m, top=1.5)), "Least main steel (0.4 %)",
        FAIL, 0.0)


def test_the_most_steel_counts_the_laps():
    """8 bars of 16 mm in 20 x 20 are 4 %; with as many that come from below,
    8 %, and one more passes it."""
    m, low = _column(), _column(id=2, z=(-3.0, 0.0))
    ring = [(-.05, -.05), (0, -.05), (.05, -.05), (.05, 0), (.05, .05),
            (0, .05), (-.05, .05), (-.05, 0)]
    own = _column_bars(m, .016, spots=ring)
    for more, ends in ((0, FAIL), (-1, PASS)):
        some = ring if not more else ring[:-1]
        below = _set("z", {"Longitudinal": {"face": "Perimeter"}},
                     [[(*p, -3), (*p, .6)] for p in some], .016, host=2)
        found = _results(m, own, members=[low], main={2: [below]})
        _is(found, "Most main steel, laps counted (8 %)", ends)


def test_how_the_bars_stand_around():
    m = _column(.2, .5)
    x, y = .06, .21
    corners = [(-x, -y), (x, -y), (x, y), (-x, y)]
    found = _results(m, _column_bars(m, spots=corners))
    _is(found, "A bar at each corner", PASS)
    _is(found, "Distance between bars", FAIL, .42)
    found = _results(m, _column_bars(m, spots=corners[:3] + [(-x, 0)]))
    _is(found, "A bar at each corner", FAIL, 3)
    # 1.2 x 19 mm clear: 32.8 mm from axis to axis.
    for gap, ends in ((.0329, PASS), (.0320, FAIL)):
        spots = corners + [(x, y - gap)]
        _is(_results(m, _column_bars(m, spots=spots)),
            "Clear distance between bars", ends)
    round_ = _column(.3, .3, round=True)
    for n, ends in ((6, PASS), (5, FAIL)):
        ring = [(.1 * np.cos(a), .1 * np.sin(a))
                for a in 2 * np.pi * np.arange(n) / n]
        _is(_results(round_, _column_bars(round_, spots=ring)),
            "Bars around a round column", ends)


def test_the_stirrups_of_a_column():
    m = _column()
    for every, ends in ((.12, PASS), (.13, FAIL)):       # 12 x 10 mm
        _is(_results(m, _column_bars(m, every=every)),
            "Distance between stirrups", ends)
    # The joint with the beams has them too: none near the top is a gap.
    sets = _column_bars(m)
    sets[1] = replace(sets[1], bars=sets[1].bars[:-3])
    _is(_results(m, sets), "Distance between stirrups", FAIL)
    _is(_results(m, _column_bars(m)[:1]), "Stirrups", FAIL)
    # A quarter of 25 mm is 6.3: with 5 mm of another steel, no.
    _is(_results(m, _column_bars(m, .025, .005)), "Diameter of the stirrups",
        FAIL)
    _is(_results(m, _column_bars(m, .025, .0063)), "Diameter of the stirrups",
        PASS)
    # Of the same steel yes, nearer: 90000 x 5² / 25 / 500 = 180 mm.
    sets = _column_bars(m, .025, .005)
    sets[1] = replace(sets[1], grade="CA-50")
    found = _results(m, sets)
    _is(found, "Diameter of the stirrups", PASS)
    assert found["Distance between stirrups"].limit == pytest.approx(.18)


def test_the_hooks_of_the_stirrups():
    m = _column()
    for hooks, ends in ((None, FAIL), ({"angle": 90.0, "tail": 14.0}, PASS),
                        ({"angle": 90.0, "tail": 10.0}, FAIL),
                        ({"angle": 135.0, "tail": 5.0}, PASS)):
        _is(_results(m, _column_bars(m, hooks=hooks)),
            "Hooks of the stirrups", ends)


def test_bars_held_against_buckling():
    """20 diameters of a 5 mm stirrup: 10 cm from the corner."""
    m, x, y = _column(.2, .4), .06, .16
    corners = [(-x, -y), (x, -y), (x, y), (-x, y)]
    for z, loose in ((y - .10, 0), (y - .11, 2)):
        spots = corners + [(x, z), (-x, z)]
        found = _results(m, _column_bars(m, spots=spots))
        _is(found, "Bars not held against buckling",
            FAIL if loose else PASS, loose)
    tie = _set("t", {"Ties": {"spacing": .1}},
               [[(-x, z, h), (x, z, h)] for h in np.arange(.05, 3, .1)],
               .005, "CA-60")
    found = _results(m, _column_bars(m, spots=spots) + [tie])
    _is(found, "Bars not held against buckling", PASS, 0)
    _is(found, "Distance between ties", PASS)
    # Three bars in the stretch are one too many.
    many = corners + [(x, y - .033 * k) for k in (1, 2, 3)]
    _is(_results(m, _column_bars(m, spots=many)),
        "Bars not held against buckling", FAIL)


def test_cover_of_a_column():
    m = _column()
    for cover, ends in ((.030, PASS), (.029, FAIL)):
        _is(_results(m, _column_bars(m, cover=cover)), "Cover", ends, cover)
    for top, ends in ((2.97, PASS), (3.0, FAIL)):
        _is(_results(m, _column_bars(m, top=top)),
            "Cover at the top of the main bars", ends)
    harsh, _ = changed(CRITERIA, exposure=3)
    _is(_results(m, _column_bars(m), harsh), "Cover", FAIL)


def test_the_laps_of_a_column():
    """10 mm in C25: 37.7 cm pressed, 75.3 cm pulled with all of them
    lapped."""
    m, low = _column(), _column(id=2, z=(-3.0, 0.0))
    x = .06
    for up, ends in ((.37, FAIL), (.38, FORCE), (.76, PASS)):
        below = _set("z", {"Longitudinal": {"face": "Perimeter"}},
                     [[(*p, -3), (*p, up)] for p in (
                         (-x, -x), (x, -x), (x, x), (-x, x))], .010, host=2)
        found = _results(m, _column_bars(m), members=[low],
                         main={2: [below]})
        _is(found, "Laps of the main bars", ends, up)
        assert "Starter bars at the base of the column" not in found
    high = _column(id=3, z=(3.0, 6.0))
    _is(_results(m, _column_bars(m), members=[high]),
        "Main bars into the column above", FAIL)


# ---- beams ---------------------------------------------------------------------

def Held(n, near, far, beyond=(), half=.3, kind="column"):
    """A support from ``near`` to ``far``, ``half`` each side of the axis."""
    a, b = sorted((near, far))
    return Support(n, near, far, tuple(beyond), kind, (
        (a, -half), (b, -half), (b, half), (a, half)))


def _beam(w=.15, h=.40, length=5.0, supports=None, **more):
    both = (Held(8, .1, -.1), Held(9, length - .1, length + .1))
    return Beam(**{**dict(id=1, kind="beam", group="beam", name="V1",
                          at=np.zeros(3), along=np.array((1.0, 0.0)),
                          length=length, width=w, height=h,
                          supports=both if supports is None else supports),
                   **more})


def _beam_bars(m, low=2, high=2, d=.010, dt=.008, t=.005, every=.20,
               cover=.03, ends=(-.065, None), leg=.11, hooks=HOOKS, v=None,
               steel="CA-60"):
    a, b = ends[0], m.length + .065 if ends[1] is None else ends[1]
    out = []
    for name, face, n, size in (("a", "Bottom", low, d),
                                ("b", "Top", high, dt)):
        x = m.width / 2 - cover - t - size / 2
        z = cover + t + size / 2
        z, turn = (z, leg) if face == "Bottom" else (m.height - z, -leg)
        lines = []
        for y in (v if v and face == "Bottom" else np.linspace(-x, x, n)):
            run = [(a, y, z), (b, y, z)]
            if leg:
                run = [(a, y, z + turn), *run, (b, y, z + turn)]
            lines.append(run)
        if lines:
            out.append(_set(name, {"Longitudinal": {
                "face": face, "count": n}}, lines, size, cover=cover))
    x = m.width / 2 - cover - t / 2
    first, last = m.clear
    n = int(round((last - first) / every))
    out.append(_set("s", {"Stirrups": {"spacing": every, "hooks": hooks}}, [
        [(u, -x, cover + t / 2), (u, x, cover + t / 2),
         (u, x, m.height - cover - t / 2), (u, -x, m.height - cover - t / 2)]
        for u in first + every * (np.arange(n) + .5)], t, steel, True, cover))
    return out


def test_a_right_beam_waits_only_for_the_forces():
    m = _beam()
    found = _results(m, _beam_bars(m))
    assert not [c for c in found.values() if c.result in (FAIL, UNVERIFIED)]
    assert {n for n, c in found.items() if c.result == FORCE} == {
        "Distance between stirrups", "Anchorage of the bottom bars",
        "Anchorage of the top bars",
        "Strength (bending, axial force and shear)"}
    alone = replace(m, supports=(None, None))
    _is(_results(alone, _beam_bars(alone)), "Supports of the beam",
        UNVERIFIED)


def test_the_width_and_the_least_steel_of_a_beam():
    for w, ends in ((.12, PASS), (.11, UNVERIFIED), (.095, FAIL)):
        m = _beam(w)
        _is(_results(m, _beam_bars(m, cover=.02)), "Width of the beam", ends)
    # 0.15 % of 15 x 40: 0.9 cm²; two of 8 mm are 1.01, of 6.3 mm 0.62.
    m = _beam()
    name = "Least bottom steel at mid-span"
    _is(_results(m, _beam_bars(m, d=.008)), name, PASS)
    _is(_results(m, _beam_bars(m, d=.0063)), name, FAIL)
    # A cantilever is pulled on top.
    m = _beam(supports=(Held(8, .1, -.1), None))
    found = _results(m, _beam_bars(m, d=.0063, dt=.0063, ends=(-.065, 4.97)))
    _is(found, name, FORCE)
    _is(found, "Least top steel over the supports", FAIL)


def test_the_most_steel_and_the_room_between_bars():
    m = _beam()                                     # 4 %: 24 cm²
    _is(_results(m, _beam_bars(m, 2, 2, .025, .025)),
        "Most main steel (4 %)", PASS)
    _is(_results(m, _beam_bars(m, 3, 3, .025, .025)),
        "Most main steel (4 %)", FAIL)
    for gap, ends in ((.0329, PASS), (.0320, FAIL)):
        _is(_results(m, _beam_bars(m, v=[-.03, -.03 + gap])),
            "Clear distance between bars", ends)
    # Lapped where a second bar does not fit beside: it goes over.
    m = _beam(length=14.0)
    lines = [[(a, y, .04), (b, y, .04)] for y in (-.02, .02)
             for a, b in ((-.06, 8), (7, 14.06))]
    sets = _beam_bars(m)
    sets[0] = _set("a", {"Longitudinal": {"face": "Bottom", "count": 2}},
                   lines, .010)
    found = _results(m, sets)["Clear distance between bars"]
    assert found.result == PASS and "over the other" in found.note


def test_the_stirrups_of_a_beam():
    m = _beam()                                     # d = 36 cm
    name = "Distance between stirrups"
    for every, ends in ((.10, PASS), (.20, FORCE), (.24, FAIL)):
        _is(_results(m, _beam_bars(m, every=every)), name, ends)
    _is(_results(m, _beam_bars(m)[:2]), "Stirrups", FAIL)
    # C25 and CA-60 in 15 cm: 1.28 cm²/m, that is 5 mm every 30.6 cm.
    m = _beam(h=.8)
    _is(_results(m, _beam_bars(m, every=.30)), "Least stirrups", PASS)
    _is(_results(m, _beam_bars(m, every=.32)), "Least stirrups", FAIL)
    # Two sets, one between the stirrups of the other, work together.
    both = _beam_bars(m, every=.48)
    more = replace(both[2], id="s2", bars=tuple(replace(
        b, points=b.points + (.24, 0, 0)) for b in both[2].bars[:-1]))
    _is(_results(m, both), "Least stirrups", FAIL)
    _is(_results(m, both + [more]), "Least stirrups", PASS)
    m = _beam()
    _is(_results(m, _beam_bars(m, t=.0042)), "Diameter of the stirrups", FAIL)
    m = _beam(.12)
    _is(_results(m, _beam_bars(m, t=.0125, cover=.03)),
        "Thickest stirrup (width / 10)", FAIL)
    _is(_results(_beam(), _beam_bars(_beam(), dt=.0063, t=.008)),
        "Bars at the corners of the stirrups", FAIL)


def test_the_legs_of_the_stirrups_of_a_wide_beam():
    for w, ends in ((.25, PASS), (.40, FORCE), (.50, FAIL)):
        m = _beam(w)
        _is(_results(m, _beam_bars(m, 4, 4)),
            "Distance between legs of the stirrups", ends)


def test_skin_bars_of_a_deep_beam():
    m = _beam(h=.60)
    assert "Skin bars on each face" not in _results(m, _beam_bars(m))
    m = _beam(h=.70)
    _is(_results(m, _beam_bars(m)), "Skin bars on each face", FAIL, 0.0)

    def skin(n):
        z = np.linspace(.04, .66, n + 2)[1:-1]
        return _set("k", {"Sides": {"count": n, "spacing": 0}},
                    [[(-.05, s * .035, h), (5.05, s * .035, h)]
                     for h in z for s in (-1, 1)], .008)
    found = _results(m, _beam_bars(m) + [skin(3)])   # every 15.5 cm
    _is(found, "Skin bars on each face", PASS)
    _is(found, "Distance between skin bars", PASS)
    found = _results(m, _beam_bars(m) + [skin(2)])   # every 20.7 cm
    _is(found, "Distance between skin bars", FAIL)
    _is(found, "Skin bars on each face", FAIL)       # 1.01 of 1.05 cm²
    # Bars that do not come to the supports leave them without.
    short = skin(3)
    short = replace(short, bars=tuple(replace(b, points=np.array(
        ((2.0, *b.points[0, 1:]), (3.0, *b.points[1, 1:]))))
        for b in short.bars))
    _is(_results(m, _beam_bars(m) + [short]), "Skin bars on each face",
        FAIL, 0.0)
    # Never more than 5 cm² a metre of height.
    assert code.least_skin(.6, 1.0) == pytest.approx(5e-4)


def test_the_cover_of_a_beam():
    m = _beam()
    for cover, ends in ((.030, PASS), (.028, FAIL)):
        found = _results(m, _beam_bars(m, cover=cover))
        _is(found, "Cover", ends, cover)
    # The outside of the legs, 3 cm from the far face at 10 cm.
    _is(_results(m, _beam_bars(m)), "Cover at the ends of the bars", PASS)
    _is(_results(m, _beam_bars(m, ends=(-.075, None))),
        "Cover at the ends of the bars", FAIL)


def test_the_anchorage_at_the_end_supports():
    """10 mm in C25, below: 37.7 cm straight, 26.4 with a hook, never under
    11.3 (0.3 lb); a column of 60 cm takes the bar straight."""
    name = "Anchorage of the bottom bars"
    m = _beam()
    for into, ends in ((.11, FAIL), (.115, FORCE)):
        _is(_results(m, _beam_bars(m, ends=(.1 - into, 4.9 + into))), name,
            ends, into)
    deep = _beam(supports=(Held(8, .3, -.3), Held(9, 4.7, 5.3)))
    for into, leg, ends in ((.27, .11, PASS), (.27, 0, FORCE),
                            (.38, 0, PASS)):
        _is(_results(deep, _beam_bars(
            deep, ends=(.3 - into, 4.7 + into), leg=leg)), name, ends)
    # On top only a negative moment asks for it, which the forces tell.
    found = _results(m, _beam_bars(m, ends=(-.005, 4.99)))
    _is(found, "Anchorage of the top bars", FORCE)
    # 16 mm ask for 18.1 cm: no hook puts them in a support of 20 cm less
    # 3 cm of cover.
    found = _results(m, _beam_bars(m, d=.016, ends=(-.062, None)))
    _is(found, name, FAIL)
    assert found[name].note and not found[name].fix
    # The bars that stop short of the support carry nothing into it.
    found = _results(m, _beam_bars(m, ends=(.13, 4.87), leg=0))
    _is(found, "Bottom steel carried into the supports", FAIL, 0.0)
    assert found["Bottom steel carried into the supports"].fix == "anchor"
    assert name not in _results(_beam(supports=(None, None)), _beam_bars(
        _beam(supports=(None, None))))


def test_a_hook_needs_concrete_beside_it():
    """16 mm at 3.5 cm of the side of a support as wide as the beam: under
    three diameters, it anchors as a straight one, 60.3 cm."""
    m = _beam(.2, .5, 6.0, (Held(8, .3, -.3, half=.1),
                            Held(9, 5.7, 6.3, half=.1)))
    sets = _beam_bars(m, d=.016, ends=(-.124, 6.124), leg=.176)
    found = _results(m, sets)["Anchorage of the bottom bars"]
    assert found.result == FORCE and "beside the hook" in found.note
    assert found.limit == pytest.approx(.603, abs=.001)
    wide = replace(m, supports=(Held(8, .3, -.3), Held(9, 5.7, 6.3)))
    _is(_results(wide, sets), "Anchorage of the bottom bars", PASS)
    # A straight end of 5.5 diameters is no hook.
    sets = _beam_bars(m, d=.010, ends=(.03, 5.97), leg=.085)
    _is(_results(wide, sets), "Anchorage of the bottom bars", FORCE)


def test_bars_cut_in_the_span():
    """Two bars go into the supports and two are cut in the span: right, but
    only the moments say where they may be."""
    m = _beam(.2, .5, 6.0)
    sets = _beam_bars(m)
    more = _set("c", {"Longitudinal": {"face": "Bottom", "count": 2}},
                [[(1.2, y, .08), (4.8, y, .08)] for y in (-.05, .05)], .010)
    found = _results(m, [*sets, more])
    _is(found, "Bars cut before the supports", FORCE, 2)
    _is(found, "Bottom steel carried into the supports", PASS)
    assert not [c for c in found.values() if c.result == FAIL]
    # Between a quarter and a third of the steel of the span, the moment
    # over the support tells; under a quarter it is wrong.
    for d, ends in ((.016, FORCE), (.020, FAIL)):
        thick = replace(more, diameter=d, bars=more.bars)
        name = "Bottom steel carried into the supports"
        _is(_results(m, [*sets, thick]), name, ends)
    # None of them goes in.
    _is(_results(m, [replace(more, bars=more.bars), *sets[1:]]), name, FAIL,
        0.0)


def test_a_beam_drawn_whole_over_three_columns():
    m = _beam(.2, .5, 8.0)
    m = replace(m, inner=(Held(7, 3.9, 4.1),))
    assert [(round(s.start, 2), round(s.end, 2)) for s in m.spans] == [
        (.1, 3.9), (4.1, 7.9)]
    sets = _beam_bars(m, dt=.010)
    found = _results(m, sets)
    assert not [c for c in found.values() if c.result == FAIL]
    # Without top bars over the middle column.
    cut = _set("b", {"Longitudinal": {"face": "Top", "count": 2}}, [
        [(a, y, .461), (b, y, .461)] for y in (-.05, .05)
        for a, b in ((-.06, 2), (6, 8.06))], .010)
    found = _results(m, [sets[0], cut, *sets[2:]])
    _is(found, "Least top steel over the supports", FAIL, 0.0)
    assert "Laps of the top bars" not in found, "two bars, not one cut"


def test_a_beam_as_high_as_a_wall_is_told():
    deep = _beam(.2, 1.2, 2.2)
    _is(_results(deep, _beam_bars(deep)), "Beam as high as a wall",
        UNVERIFIED)
    m = _beam(.2, .5, 1.3)
    assert "Beam as high as a wall" not in _results(m, _beam_bars(m))


def test_a_turned_support_has_its_faces_at_each_bar():
    slant = Support(8, .2, -.2, (), "column", (
        (-.2, -.3), (.4, .3), (.2, .3), (-.4, -.3)))
    near, far, inside = slant.faces(0.0)
    assert (near, far, inside) == (pytest.approx(.1), pytest.approx(-.1),
                                   True)
    assert slant.faces(.1)[0] == pytest.approx(.2)
    # A line that goes by it has the faces of the whole of it.
    assert slant.faces(.5) == (.4, -.4, False)
    assert Held(1, 0, .2).beside(.1, .25) == pytest.approx(.05)


def test_the_top_bars_over_an_inner_support():
    """8 mm in C25, on top: 86.1 cm, all of them lapped there."""
    m = _beam(supports=(Held(8, .1, -.1), Held(9, 4.9, 5.1, (2,))))
    name = "Top bars over the inner supports"
    for lap, ends in ((.87, PASS), (.85, FAIL)):
        far = 5 + lap / 2
        there = [_set("n", {"Longitudinal": {"face": "Top", "count": 2}},
                      [[(5 - lap / 2, y, .361), (9, y, .361)]
                       for y in (-.036, .036)], .008, host=2)]
        found = _results(m, _beam_bars(m, ends=(-.065, far), leg=0),
                         main={2: there})
        _is(found, name, ends, lap)
    _is(_results(m, _beam_bars(m)), name, UNVERIFIED)    # nothing beyond
    low = [_set("n", {"Longitudinal": {"face": "Bottom", "count": 1}},
                [[(4, 0, .04), (9, 0, .04)]], .010, host=2)]
    _is(_results(m, _beam_bars(m), main={2: low}), name, FAIL)
    # Below, 10 diameters are the least past an inner support's face.
    _is(_results(m, _beam_bars(m, ends=(-.065, 4.99), leg=0)),
        "Anchorage of the bottom bars", FAIL)


def _lapped(m, lap, shift, every=.10):
    """Two bottom bars of 16 mm, each of two pieces that lap by ``lap``, the
    laps ``shift`` apart."""
    lines = []
    for y, x in ((-.03, 5.0), (.03, 5.0 + shift)):
        lines += [[(-.06, y, .043), (x + lap, y, .043)],
                  [(x, y, .043), (m.length + .06, y, .043)]]
    sets = _beam_bars(m, every=every)
    sets[0] = _set("a", {"Longitudinal": {"face": "Bottom", "count": 2}},
                   lines, .016)
    return sets


def test_the_laps_of_a_beam_by_how_many_are_together():
    """16 mm in C25: 60.3 cm x 1.8 with half of them, x 2.0 with both."""
    m = _beam(.2, .4, 14.0)
    name = "Laps of the bottom bars"
    for lap, shift, ends in ((1.09, 5.0, PASS), (1.08, 5.0, FAIL),
                             (1.09, 0.0, FAIL), (1.21, 0.0, PASS)):
        _is(_results(m, _lapped(m, lap, shift)), name, ends, lap)
    # Half the force of a bar in each outer third: 2.01 / 2 of CA-50 are
    # 4.3 legs of 5 mm of CA-60 in 40 cm.
    name = "Stirrups across the laps"
    _is(_results(m, _lapped(m, 1.21, 0, .075)), name, PASS)
    _is(_results(m, _lapped(m, 1.21, 0, .10)), name, FAIL)


def test_the_longest_bar():
    m = _beam(length=11.8, supports=(None, None))
    _is(_results(m, _beam_bars(m, ends=(.03, 11.77))), "Longest bar", PASS)
    m = _beam(length=12.4, supports=(None, None))
    _is(_results(m, _beam_bars(m, ends=(.03, 12.37))), "Longest bar", FAIL)


# ---- slabs ---------------------------------------------------------------------

def _slab(h=.12, **more):
    return Slab(**{**dict(id=1, kind="slab", group="slab", name="L1",
                          boundary=np.array(((0, 0), (4, 0), (4, 5), (0, 5))),
                          z=(0.0, h)), **more})


def _one_way(m, d=.0063, every=.15, cover=.025, top=False, steel="CA-50",
             angle=0.0, part=(0, 0, 4, 5)):
    z = m.z[1] - cover - d / 2 if top else cover + d / 2
    x0, y0, x1, y1 = part
    if angle:
        lines = [[(x, y0 + .03, z), (x, y1 - .03, z)]
                 for x in np.arange(x0 + .05, x1, every)]
    else:
        lines = [[(x0 + .03, y, z), (x1 - .03, y, z)]
                 for y in np.arange(y0 + .05, y1, every)]
    return _set(f"{top}{angle}", {"SlabStraight": {
        "top": top, "angle_deg": angle, "spacing": every}}, lines, d, steel,
        cover=cover)


def _mesh(m, *args, **given):
    """The mesh in both directions, with the other sets of a slab."""
    return [_one_way(m, *args, **given),
            _one_way(m, *args, **given, angle=90.0)]


def test_the_thickness_of_a_slab():
    for h, ends in ((.08, PASS), (.07, UNVERIFIED), (.065, FAIL)):
        m = _slab(h)
        _is(_results(m, _mesh(m, .005, steel="CA-60")),
            "Thickness of the slab", ends)
    assert "Thickness by the use of the slab" in _results(
        _slab(.12), _mesh(_slab(.12)))
    raft = _slab(.3, kind="raft", group="foundation")
    assert "Thickness of the slab" not in _results(raft, _mesh(raft))


def test_the_mesh_of_a_slab():
    m = _slab()
    name = "Distance between the bars of the mesh"
    for every, ends in ((.20, PASS), (.21, UNVERIFIED), (.33, UNVERIFIED),
                        (.34, FAIL)):
        _is(_results(m, _mesh(m, .010, every)), name, ends)
    m = _slab(.08)                                    # 2 h: 16 cm
    _is(_results(m, _mesh(m, .008, .16)), name, PASS)
    _is(_results(m, _mesh(m, .008, .17)), name, UNVERIFIED)
    _is(_results(m, _mesh(m, .010, .15)), "Thickest bar (thickness / 8)",
        PASS)
    _is(_results(m, _mesh(m, .0125, .15)), "Thickest bar (thickness / 8)",
        FAIL)


def test_the_least_steel_of_a_slab():
    """0.15 % of 12 cm: 1.8 cm²/m; 1.21 in two directions; 0.9 secondary."""
    m = _slab()
    name = "Least bottom steel of the slab"
    for every, ends in ((.17, PASS), (.18, UNVERIFIED), (.33, UNVERIFIED),
                        (.36, FAIL)):
        _is(_results(m, _mesh(m, .0063, every)), name, ends)
    name = "Least top steel of the slab"
    _is(_results(m, _mesh(m)), name, FORCE)
    for every, ends in ((.17, PASS), (.25, UNVERIFIED), (.26, FAIL)):
        _is(_results(m, _mesh(m) + _mesh(m, .0063, every, top=True)), name,
            ends)


def test_a_slab_needs_both_directions_everywhere():
    m, name = _slab(), "Least bottom steel of the slab"
    top = _mesh(m, top=True)
    _is(_results(m, _mesh(m) + top), name, PASS)
    found = _results(m, [_one_way(m), *top])
    _is(found, name, FAIL, 0.0)
    assert found[name].note == "bars in one direction only"
    _is(_results(m, top), name, FAIL, 0.0)
    # A mesh in a corner is not that of the slab.
    found = _results(m, _mesh(m, part=(0, 0, 2, 2)) + top)
    _is(found, name, FAIL, 0.0)
    assert "without bars" in found[name].note
    # Two sets, one between the bars of the other, are one mesh.
    far = _mesh(m, every=.30)
    near = [replace(s, id=s.id + "b", bars=tuple(replace(
        b, points=b.points + ((.15, 0, 0) if k else (0, .15, 0)))
        for b in s.bars)) for k, s in enumerate(far)]
    _is(_results(m, far + near), name, PASS)
    _is(_results(m, far + near), "Distance between the bars of the mesh",
        PASS)
    # No bars are asked for in an opening.
    hole = np.array(((1, 1), (3, 1), (3, 4), (1, 4)))
    cut = [replace(s, bars=tuple(b for b in s.bars if not (
        1 < b.points[0, 1 - k] < (3 if k else 4))))
        for k, s in enumerate(_mesh(m))]
    assert _results(m, cut)[name].result == FAIL
    lined = _slab(holes=(hole,))
    assert "in one direction" in _results(m, cut)[name].note
    assert _results(lined, _mesh(lined))[name].result == PASS


def test_the_cover_of_a_slab_is_at_least_its_bar():
    m, mild = _slab(.25), changed(CRITERIA, exposure=1, grade={
        "slab": 25})[0]
    name = "Cover of the main bars (their diameter)"
    _is(_results(m, _mesh(m, .025, .15, .020), mild), name, FAIL, .020)
    _is(_results(m, _mesh(m, .020, .15, .020), mild), name, PASS)


def test_the_cover_of_a_slab_under_a_screed():
    m = _slab(covered=True)
    sets = _mesh(m) + _mesh(m, cover=.015, top=True)
    _is(_results(m, sets), "Cover on top of the slab", FAIL, .015)
    screed, _ = changed(CRITERIA, screed=True)
    found = _results(m, sets, screed)
    _is(found, "Cover on top of the slab", PASS, .015)
    _is(found, "Cover under the slab", PASS, .025)
    _is(_results(_slab(), sets, screed), "Cover on top of the slab", FAIL)


# ---- what is not looked at -----------------------------------------------------------

def test_bars_of_a_steel_that_is_not_told_are_not_verified():
    m = _beam()
    for steel in ("", "Grade 60"):
        sets = _beam_bars(m)
        sets[2] = replace(sets[2], grade=steel)
        found = _results(m, sets)
        _is(found, "Steel of the bars", UNVERIFIED)
        assert "Least stirrups" not in found
        assert found["Cover"].result == PASS


def test_a_column_that_gets_thinner():
    """Bars at 16 cm from the axis come up outside a column of 20 cm."""
    low, high = _column(.4, .4), _column(id=2, z=(3.0, 6.0))
    bars = _column_bars(low, .012, top=3.38)
    found = _results(low, bars, members=[high], main={1: bars[:1]})
    name = "Main bars into the column above"
    _is(found, name, FAIL)
    assert found[name].fix == "starters"
    above = _results(high, _column_bars(high), members=[low],
                     main={1: bars[:1]})
    _is(above, "Laps of the main bars", FAIL)
    # Starter bars of the one above, down into it: 45 cm for 12 mm.
    x = .06
    for deep, ends in ((.46, PASS), (.40, FAIL)):
        down = _set("d", {"Longitudinal": {"face": "Perimeter"}},
                    [[(*p, 3 - deep), (*p, 3.46)] for p in (
                        (-x, -x), (x, -x), (x, x), (-x, x))], .012, host=2)
        found = _results(low, _column_bars(low, .012), members=[high],
                         main={2: [down]})
        _is(found, name, ends, deep)


def test_a_lap_has_no_room_over_it_with_a_second_layer():
    m = _beam(.13, .5, 14.0)
    lines = [[(a, y, .043), (b, y, .043)] for y in (-.022, .022)
             for a, b in ((-.06, 8), (6.9, 14.06))]
    sets = _beam_bars(m)
    sets[0] = _set("a", {"Longitudinal": {"face": "Bottom", "count": 2}},
                   lines, .016)
    name = "Clear distance between bars"
    _is(_results(m, sets), name, PASS)
    over = _set("c", {"Longitudinal": {"face": "Bottom", "count": 2}},
                [[(1, y, .079), (13, y, .079)] for y in (-.022, .022)], .016)
    _is(_results(m, [*sets, over]), name, FAIL)


def test_the_bottom_bars_of_a_cantilever_may_stop_at_the_column():
    m = _beam(.2, .5, 2.5, (Held(8, .1, -.1), None))
    sets = _beam_bars(m, d=.008, dt=.016, ends=(.1, 2.47), leg=0)
    _is(_results(m, sets), "Bottom steel carried into the supports", FORCE,
        0.0)
    # On top, what counts is over the column, not at the free end.
    found = _results(m, _beam_bars(m, dt=.016, ends=(-.065, 1.5)))
    assert found["Least top steel over the supports"].value > 3e-4


def test_what_is_not_of_concrete_holds_it_and_is_told():
    post = _beam(supports=(Held(8, .1, -.1, kind="other"),
                           Held(9, 4.9, 5.1, kind="other")))
    found = _results(post, _beam_bars(post, ends=(.13, 4.87)))
    _is(found, "Anchorage of the bottom bars", UNVERIFIED)
    assert not [c for c in found.values() if c.result == FAIL]
    assert "Supports of the beam" not in found
    # A wall takes no bars by itself: the beam is to be drawn over it.
    wall = replace(Held(8, .1, -.1, kind="wall"), takes=False)
    m = _beam(supports=(wall, Held(9, 4.9, 5.1)))
    c = _results(m, _beam_bars(m, ends=(.03, None)))[
        "Anchorage of the bottom bars"]
    assert c.result == FAIL and not c.fix and "far face" in c.note


def test_a_crossing_is_told():
    m = replace(_beam(), crossed=(7,))
    _is(_results(m, _beam_bars(m)), "Crossing with another beam", UNVERIFIED)


def test_a_main_beam_waits_for_its_hanging_steel():
    m = _beam()
    small = _beam(id=5, supports=(Held(1, .1, -.1, kind="beam"), None))
    name = "Hanging steel where other beams rest on it"
    _is(_results(m, _beam_bars(m), members=[small]), name, FORCE)
    assert name not in _results(m, _beam_bars(m))


def test_nothing_is_told_right_that_was_not_looked_at():
    found = _results(_beam(), [])
    assert found["Reinforcement"].result == UNVERIFIED
    bent = _beam(why="a curved beam")
    found = _results(bent, _beam_bars(bent))
    assert found["Detailing of the piece"].result == UNVERIFIED
    assert "a curved beam" == found["Detailing of the piece"].note
    report = rc.report(_beam(), _beam_bars(_beam()), CRITERIA,
                       Members({}), {})
    assert report.result == FORCE and report.count(FAIL) == 0
    assert report.ordered()[0].result == FORCE
    assert [c.result for c in report.ordered()] == sorted(
        [c.result for c in report.checks],
        key=(FAIL, FORCE, UNVERIFIED, PASS).index)


def test_the_words_of_a_check():
    m = _beam()
    c = _results(m, _beam_bars(m, cover=.028))["Cover"]
    assert c.shown(c.value) == "2.8 cm" and c.limit_text() == "≥ 3 cm"
    assert c.fix == "cover" and code.COVER["beam"][1] == c.limit
