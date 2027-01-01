# SPDX-License-Identifier: GPL-3.0-or-later
"""Bars bent from a sheet by NBR 14762 (core/cold_formed.py, core/calc_cold.py)
and the bases of tubes by NBR 16239: against the tables of the codes, two
published programs of finite strips (UFMG, 2025: CUFSM and INSTAB) and the
girt worked out by Silva, Pierin and Silva (2014)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from core import calc_lightest, calc_memo, calc_criteria, calc_design, steel_code
from core import cold_formed as cold
from core import joint_strength as js
from core.calc_checks import FAIL, PASS, UNVERIFIED
from core.steel_strength import E, MPA, Unfit
from tests.test_calc_model import House, solid, solved
from tests.test_steel_code import real


def ue(d, b, lip, t, ri=None, shape="cold_lipped_u", angle=90.0):
    """In millimetres."""
    return cold._cold(f"{shape} {d}x{b}x{lip}x{t}", shape, d / 1e3, b / 1e3,
                      t / 1e3, (t if ri is None else ri) / 1e3, lip / 1e3,
                      angle)


# ---- the section ---------------------------------------------------------------------------

def test_the_section_of_the_guide():
    """9CS2.5x059 of the design guide of the AISI, in inches."""
    i = .0254
    p = cold._cold("9CS", "cold_lipped_u", 9 * i, 2.5 * i, .059 * i,
                   .1875 * i, .773 * i, 90.0)
    assert p.a / i ** 2 == pytest.approx(.881, rel=.005)
    assert p.ix / i ** 4 == pytest.approx(10.3, rel=.005)
    assert p.iy / i ** 4 == pytest.approx(.698, rel=.005)
    assert p.j / i ** 4 == pytest.approx(.00102, rel=.01)
    assert p.off / i == pytest.approx(1.66, rel=.01)
    # What it buckles with, over what it yields with.
    n, m = p.a * 55 * 6894.757, p.wx * 55 * 6894.757
    local, turning = cold.buckles(p, "n")
    assert (local / n, turning / n) == (pytest.approx(.12, rel=.05),
                                        pytest.approx(.27, rel=.06))
    local, turning = cold.buckles(p, "x+")
    assert (local / m, turning / m) == (pytest.approx(.67, rel=.05),
                                        pytest.approx(.85, rel=.06))


def test_the_shear_centre_is_that_of_annex_e():
    a, b, c = .197, .072, .0235          # the middle line, its corners sharp
    p = ue(200, 75, 25, 3.0, 1e-3)
    low = a + 2 * b + 2 * c
    xm = b * (b + 2 * c) / low
    x0 = b * (3 * a * a * b + c * (6 * a * a - 8 * c * c)) / (
        a ** 3 + 6 * a * a * b + c * (8 * c * c - 12 * a * c + 6 * a * a)
        ) + xm
    assert p.off == pytest.approx(x0, rel=.003)


@pytest.mark.parametrize("eta,plain,lipped", [
    (.2, 4.52, 6.04), (.4, 3.71, 5.55), (.6, 2.17, 5.26), (.8, 1.32, 4.89),
    (1.0, .88, 4.10)])
def test_the_plates_buckle_as_table_10_says(eta, plain, lipped):
    bw, t = 200, 2
    unit = math.pi ** 2 * E / (12 * .91 * (bw / t) ** 2)
    u = ue(bw + t, eta * bw + t / 2, 0, t, .01, "cold_u")
    for p, want in ((u, plain), *((ue(
            bw + t, eta * bw + t, .2 * bw + t / 2, t, .01, s), lipped)
            for s in ("cold_lipped_u", "cold_z"))):
        assert cold.buckles(p, "n")[0] / p.a / unit == pytest.approx(
            want, rel=.035)


@pytest.mark.parametrize("eta,plain,lipped", [
    (.2, 18.4, 32.0), (.4, 5.6, 24.8), (.6, 2.6, 13.6), (.8, 1.5, 7.9),
    (1.0, 1.0, 5.1)])
def test_the_plates_buckle_bent_as_table_13_says(eta, plain, lipped):
    bw, t = 200, 2
    unit = math.pi ** 2 * E / (12 * .91 * (bw / t) ** 2)
    for p, want in ((ue(bw + t, eta * bw + t / 2, 0, t, .01, "cold_u"),
                     plain), (ue(bw + t, eta * bw + t, .2 * bw + t / 2, t,
                                 .01), lipped)):
        got = cold.buckles(p, "x+")[0] / (p.ix / (bw / 2000)) / unit
        assert got == pytest.approx(want, rel=.05, abs=.06)


@pytest.mark.parametrize("sizes,local,turning,bent,turned", [
    ((50, 25, 10, 1.2), (86.96, 82.59), (95.51, 106.37), (4.51, 4.71),
     (2.81, 3.08)),
    ((300, 85, 25, 2.0), (47.88, 48.12), None, (23.06, 23.13),
     (28.30, 29.84)),
    ((300, 100, 25, 2.65), (115.74, 116.67), None, (56.14, 56.52),
     (47.04, 48.92)),
    ((300, 100, 25, 4.75), (657.05, 671.65), (818.06, 964.58),
     (312.46, 323.10), (169.28, 172.72))])
def test_two_programs_of_finite_strips(sizes, local, turning, bent, turned):
    """INSTAB and CUFSM, as the work of the UFMG gives them: no more than
    they say, and not much less."""
    p = ue(*sizes)
    n, m = cold.buckles(p, "n"), cold.buckles(p, "x+")
    for got, want in ((n[0], local), (n[1], turning), (m[0], bent),
                      (m[1], turned)):
        if want:
            assert .90 * min(want) < got < 1.02 * max(want)


@pytest.mark.parametrize("shape,d,b,lip,t", [
    ("cold_lipped_u", 300, 100, 25, 2.65), ("cold_z", 200, 75, 20, 2),
    ("cold_hat", 100, 100, 30, 2), ("cold_u", 150, 50, 0, 3)])
def test_the_whole_bar_buckles_as_the_strips_say(shape, d, b, lip, t):
    """The formulas of 9.7.2 and 9.8.2.2 against the analysis itself, of a
    long bar."""
    p = ue(d, b, lip, t, .01, shape)
    long = 40 * max(d, b) / 1e3
    at = p.folds - cold._middle(p)
    at = np.array([at[0], *(q + (r - q) * k / 4 for q, r in zip(at, at[1:])
                            for k in range(1, 5))])

    def least(stress, whole):
        parts = cold._put(at, p.tw, stress)
        return cold._waves(parts, [long])[0][0, 0] * whole
    got = cold.compression(p, 250 * MPA, long, long, long).critical
    assert got == pytest.approx(least(np.ones(len(at)), p.a), rel=.015)
    what = "x-" if shape == "cold_hat" else "x+"
    bent = cold._sideways(p, what, long, long, 1.0)
    by = least(cold.bending(p, at, what), p.ix)
    # Of a zed the code takes half.
    assert bent == pytest.approx(by * (.52 if shape == "cold_z" else 1),
                                 rel=.02)


def test_the_girt_of_the_manual():
    """Ue 300 x 85 x 25 x 3.00, 10.29 m by 2.57 m, Cb = 1.45, 240 MPa."""
    p, fy = ue(300, 85, 25, 3.0), 240 * MPA
    n = cold.compression(p, fy, 10.29, 2.5725, 2.5725)
    assert n.critical == pytest.approx(276.48, rel=.005)
    assert n.way == "local" and n.rd == pytest.approx(136.59, rel=.015)
    m = cold.moment(p, fy, "x+", 2.5725, 2.5725, 1.45)
    assert m.way == "dist" and m.rd == pytest.approx(28.28, rel=.02)
    side = min(cold.moment(p, fy, w, 2.5725, 2.5725).rd
               for w in ("y+", "y-"))
    assert side == pytest.approx(4.64, rel=.07)
    # 0.18 tf, 1.02 tfm and 0.26 tfm: 0.90 there, 0.98 by the effective
    # widths of the manual.
    g = 9.81
    assert .90 < .18 * g / n.rd + 1.02 * g / m.rd + .26 * g / side < .98


def test_by_hand():
    p, fy = ue(200, 75, 25, 2.0), 260 * MPA
    assert p.web == pytest.approx(.192)
    # 96 is over 1.4·√(5·E/fy) = 86.8.
    assert cold.shear(p, fy) == pytest.approx(
        .905 * E * 5 * .002 ** 3 / .192 / 1.10)
    assert cold.shear(ue(100, 50, 17, 3.0), fy) == pytest.approx(
        .6 * fy * .088 * .003 / 1.10)
    # Annex D: an end, a flange not fastened, over 50 mm.
    assert cold.crushed(p, fy, .05, True) == pytest.approx(
        4.3 * .002 ** 2 * fy * (1 - .14) * (1 + .35 * 5) * (
            1 - .02 * math.sqrt(96)) / 1.35)
    with pytest.raises(Unfit):
        cold.crushed(ue(200, 75, 0, 2.0, 4.0, "cold_u"), fy, .05, False)
    # Annex F: a purlin with lips, 250 mm high; the one of 200 x 75 is not
    # 2.8 times as high as wide.
    assert cold.roof_factor(ue(250, 85, 25, 2.65, shape="cold_z"), [5.0],
                            fy) == .50
    with pytest.raises(Unfit):
        cold.roof_factor(p, [5.0], fy)
    with pytest.raises(Unfit):
        cold.roof_factor(ue(200, 75, 0, 2.0, 2.0, "cold_u"), [5.0], fy)
    lifted = cold.moment(p, fy, "x-", 5.0, 5.0, roof=.65)
    whole = p.wx * fy
    s = math.sqrt(whole / cold.buckles(p, "x-")[0])
    assert lifted.rd == pytest.approx(.65 * whole * (
        1 if s <= .673 else (1 - .22 / s) / s) / 1.10)
    # A bolt of 12.5 mm in 2 mm: crushed at 1.896·d·t·fu/1.55.
    assert cold.bolt_hole(p, 400 * MPA, .0125, .050) == pytest.approx(
        (.183 * 2 + 1.53) * .0125 * .002 * 400e3 / 1.55)
    assert cold.bolt_hole(p, 400 * MPA, .0125, .010) == pytest.approx(
        .002 * .01625 * 400e3 / 1.45)
    # In service it is softer only when its plates buckle then.
    assert cold.softer(p, "x+", 1.0) == 1.0
    assert cold.softer(ue(300, 85, 25, 1.2), "x+", 12.0) < .9


def test_shapes_without_a_rule():
    with pytest.raises(Unfit):
        cold.profile({"name": "L 50x3", "shape": "angle", "params": {}})


# ---- the base of a tube (NBR 16239, 8.2) ---------------------------------------------------

TUBE = {"lx": .40, "ly": .40, "a": .15, "a1": .05, "a2": .30, "count": 4,
        "inside": False, "fy": 250e3, "fub": 400e3, "fck": 25e3,
        "tw": .008, "bolt": .025}


@pytest.mark.parametrize("shape,held", [("rect_tube", .95),
                                        ("round_tube", .80)])
@pytest.mark.parametrize("n,m,case", [
    (400, 0, "C1"), (400, 20, "C2"), (100, 40, "C3"), (-80, 0, "T1"),
    (-80, 8, "T2"), (-40, 30, "T3")])
def test_the_base_of_a_tube(shape, held, n, m, case):
    crd, fyd, d = .85 * 25e3 / 1.4, 250e3 / 1.1, .20
    got = js.base(n, m, d=d, bf=d, crd=crd, shape=shape, **TUBE)
    assert got["case"] == case and got["ok"]
    mm = (.40 - held * d) / 2
    along = min(4 * (.025 + mm - .05), .40)

    def lifted(ft):
        return math.sqrt(2 * 4 * ft * (mm - .05) / (along * fyd))
    if case in ("C1", "C2"):
        lc = .40 - 2 * m / n
        reach = mm if lc >= mm else max(mm, math.sqrt(lc * (2 * mm - lc)))
        assert got["tp"] == pytest.approx(
            reach * math.sqrt(2 * n / lc / .40 / fyd))
    elif case in ("C3", "T3"):
        push = m + abs(n) * .15 * (1 if n > 0 else -1)
        lc = .35 - math.sqrt(.35 ** 2 - 2 * push / (crd * .40))
        ft = 2 * (crd * lc * .40 - n) / 4
        assert got["ft"] == pytest.approx(ft)
        # Never under the side of the other way.
        assert got["tp"] == pytest.approx(max(
            mm * math.sqrt(2 * crd / fyd), lifted(ft)))
    else:
        ft = 80 / 4 + m / (.15 * 4)
        assert got["ft"] == pytest.approx(ft)
        assert got["tp"] == pytest.approx(lifted(ft))


def test_a_base_of_a_tube_near_to_turning_over():
    """(ℓx/2 + a)² has to be 2.25 times, and not 2, what pushes it."""
    crd = .85 * 25e3 / 1.4
    most = .35 ** 2 * crd * .40          # of N·(e + a)
    for part, good in ((1 / 2.30, True), (1 / 2.20, False)):
        m = most * part - 100 * .15
        got = js.base(100, m, d=.20, bf=.20, crd=crd, shape="rect_tube",
                      **TUBE)
        assert got["ok"] is good


# ---- in the model ------------------------------------------------------------------------------

def _kind(link, category, series, name):
    link.run("profile_import", series=series, designations=[name])
    return link.run("profile_type_create", category=category,
                    profile=name)["id"]


def floor(series="NBR6355-Ue", name="Ue 300x85x25x3,00"):
    """Joists of 4 m every 1.5 m under a thin slab, on two beams."""
    from tests.test_calc_steel import _kind as rolled

    def make(link, level):
        c = rolled(link, "column", "HP250x62 (H)")
        p = rolled(link, "beam", "W360x51")
        v, out = _kind(link, "beam", series, name), {}
        for x in (0, 6):
            for y in (0, 4):
                out[f"c{x}{y}"] = link.run(
                    "column_create", position=(x, y), level=level[0],
                    height=3, type=c)["id"]
        for y in (0, 4):
            out[f"p{y}"] = link.run(
                "beam_create", start=(0, y), end=(6, y), level=level[1],
                top_offset=0, type=p)["id"]
        for k in range(5):
            out[f"v{k}"] = link.run(
                "beam_create", start=(1.5 * k, 0), end=(1.5 * k, 4),
                level=level[1], top_offset=0, type=v)["id"]
        out["s"] = link.run("floor_create", boundary=(
            (0, 0), (6, 0), (6, 4), (0, 4)), level=level[1],
            structural=True, **solid(link, .08))["id"]
        return out
    return House(make, (0, 3))


@real
@solved
def test_a_joist_bent_from_a_sheet():
    from tests.test_calc_steel import _read
    h = floor()
    h.run(steel_code.Connect("shear_tab", [h.ids["v1"]]))
    whole, by = _read(h)
    g = by[h.ids["v1"]]
    found = whole.look(g)
    rows = {c.name: c for _n, c in found.verdict.rows}
    bent = rows["Bent, strong axis"]
    assert bent.clause == "NBR 14762, C.4" and bent.result == PASS
    m = g.of
    assert m.fy == 260 * MPA               # CF-26, as proposed
    p = m.parts[0].profile
    # Held only at its ends; loaded evenly, on its top.
    want = cold.moment(p, m.fy, "x+", 4.0, 4.0, 1.14 / 1.4)
    assert bent.value == pytest.approx(want.rd, rel=.02)
    holes = rows["Holes of the beam"]
    assert holes.clause.startswith("NBR 14762, 10.3")
    text = calc_memo.of(whole, g)
    assert "Ue 300x85x25x3,00" in text and "NBR 14762, 9.8.3" in text
    lighter = calc_lightest.lightest(
        h.link, "Ue 300x85x25x3,00", (h.ids["v1"],),
        [q.of for q in whole.groups if q.kind == "steel"])
    assert lighter.startswith("Ue ") and lighter != "Ue 300x85x25x3,00"
    # A slab fixed to it, and another steel.
    c = calc_criteria.changed(calc_criteria.of(h.scene), metal={
        "slab_holds": True, "cold": "ZAR 345"})[0]
    h.run(calc_criteria.keep(h.scene, c))
    whole = calc_design.read(h.scene)
    g = next(q for q in whole.groups if h.ids["v1"] in q.pieces)
    assert g.of.fy == 345 * MPA
    held = next(c for _n, c in whole.look(g).verdict.rows
                if c.name == "Bent, strong axis")
    assert held.value > 1.5 * bent.value


@real
@solved
@pytest.mark.parametrize("series,name", [
    ("NBR6355-Ze", "Z90 200x75x20x2,25"),
    ("NBR6355-Cartola", "Cr 50x100x20x3,00")])
def test_zeds_and_hats(series, name):
    from tests.test_calc_steel import _read
    h = floor(series, name)
    whole, by = _read(h)
    rows = {c.name: c for _n, c in whole.look(by[h.ids["v1"]]).verdict.rows}
    assert rows["Bent, strong axis"].clause.startswith("NBR 14762")
    assert not [c for c in rows.values() if c.result == UNVERIFIED]


@real
@solved
def test_the_base_of_a_column_that_is_a_tube():
    from core import bim_link, form_code
    from tests.test_calc_steel import _kind as rolled
    from tests.test_calc_steel import _read

    def make(link, level):
        kind = link.run("profile_create", name="T 150x150x8", shape="rect_tube",
                        params={"h": .15, "b": .15, "t": .008, "ro": .012},
                        material="steel")
        c = link.run("profile_type_create", category="column",
                     profile=kind.get("name", "T 150x150x8"))["id"]
        v, out = rolled(link, "beam", "W310x38,7"), {}
        for x in (0, 5):
            for y in (0, 4):
                out[f"c{x}{y}"] = link.run(
                    "column_create", position=(x, y), level=level[0],
                    height=3, type=c)["id"]
        for a, b in (((0, 0), (5, 0)), ((0, 4), (5, 4)), ((0, 0), (0, 4)), (
                (5, 0), (5, 4))):
            link.run("beam_create", start=a, end=b, level=level[1], type=v,
                     top_offset=0)
        link.run("floor_create", boundary=((0, 0), (5, 0), (5, 4), (0, 4)),
                 level=level[1], structural=True, **solid(link, .10))
        return out
    h = House(make, (0, 3))
    columns = list(h.ids.values())
    h.run(form_code.make_footing("pad", {
        **form_code.FOOTINGS["pad"].sizes, "width": 1.2, "length": 1.2,
        "thickness": .5}, columns))
    kind = h.link.next["foundation:Pad"]
    h.run(bim_link.BimCommand(lambda link, _s: link.run(
        "footings_under_columns", columns=columns, type=kind)))
    h.run(steel_code.Connect("base_fixed", columns))
    whole, by = _read(h)
    joint, checks = whole.look(by[columns[0]]).verdict.joints[0]
    assert joint.end == "base"
    rows = {c.name: c for c in checks}
    assert rows["Thickness of the base plate"].clause == "NBR 16239, 8.2.2"
    assert "Strength of the joint" not in rows
    assert {c.result for c in checks} <= {PASS, FAIL}


# ---- what the review found --------------------------------------------------------------------

def strong(p, x, rows, weak, spans, tiled=True, fy=260 * MPA):
    """A bar alone with its moments and shears: what its stretch between the
    points ``weak`` takes, by combination."""
    from types import SimpleNamespace

    from core import calc_cold, calc_steel
    from core.calc_answer import MY, VZ
    all_ = np.zeros((len(rows), len(x), 6))
    for k, m in enumerate(rows):
        all_[k, :, MY] = m
        all_[k, :, VZ] = np.gradient(np.asarray(m, float), x)
    m = SimpleNamespace(tiled=tiled, fixed=False, slab=[], kind="beam",
                        idle=[], rests=[], weak=weak, of=SimpleNamespace(
                            x=x, middle=None, spans=spans))
    middle = (min(weak) + (max(weak) if len(weak) > 1 else x[-1])) / 2
    free = calc_steel._between(weak, middle, x[0], x[-1])
    up = np.maximum(all_[:, :, MY].max(1), 0)
    down = np.maximum(-all_[:, :, MY].min(1), 0)
    lz = (free[1] - free[0]) * (1 if free[2] else 2)
    return calc_cold._strong(m, p, fy, free, lz, all_, up, down)[2]


def test_the_roof_does_not_help_a_cantilever_nor_a_support():
    """F.4: nor one the annex is not for."""
    fy = 260 * MPA
    for p in (ue(250, 85, 25, 2.65), ue(200, 75, 20, 2.0)):
        x = np.linspace(0, 2.0, 41)
        tip = strong(p, x, [-(2.0 - x) ** 2], [0.0], [(0.0, 2.0, False)])
        free = cold.moment(p, fy, "x-", 4.0, 4.0, 1 / 1.4)
        assert tip[0][0].way != "roof"
        assert tip[0][0].rd == pytest.approx(free.rd, rel=.01)
    # Two spans of 8 m pressed down, held 2 m from the support.
    p = ue(250, 85, 25, 2.65)
    x = np.linspace(0, 16, 161)
    y = np.minimum(x, 16 - x)
    m = 1.5 * (.75 * 8 * y - y ** 2)
    assert m[80] < 0 < m[40]
    near = strong(p, x, [m], [6.0, 8.0], [
        (0.0, 8.0, True), (8.0, 16.0, True)])
    assert near[0][0].way != "roof"
    # Lifted, a span is of Annex F.
    x = np.linspace(0, 8, 81)
    lifted = strong(p, x, [-x * (8 - x)], [0.0, 8.0], [(0.0, 8.0, True)])
    assert lifted[0][0].way == "roof"


def test_the_spans_of_the_roof():
    """Table F.1, a; F.1 f and g: by the spans, not by what holds it."""
    p, fy = ue(250, 85, 25, 2.65), 260 * MPA
    assert cold.roof_factor(p, [6.0], fy) == .40
    assert cold.roof_factor(p, [6.0, 6.0], fy) == .60
    assert cold.roof_factor(p, [6.0, 8.0], fy) == .40
    with pytest.raises(Unfit):
        cold.roof_factor(p, [12.0], fy)


def test_an_axial_bar_has_a_joint_for_half_of_what_it_takes():
    """10.1 a."""
    from core import calc_cold
    p, fy = ue(100, 50, 17, 2.0), 260 * MPA
    pulled = np.array([10.0, 4.0])
    got = calc_cold.joint_force(p, fy, 2.0, pulled, np.zeros(2))
    assert got.max() == pytest.approx(.5 * p.a * fy / 1.10)
    pressed = calc_cold.joint_force(p, fy, 2.0, -pulled, np.zeros(2))
    assert -pressed.min() == pytest.approx(
        .5 * cold.compression(p, fy, 2.0, 2.0, 2.0).rd)
    # A joist, which the axial force does not rule, as it is.
    bent = calc_cold.joint_force(p, fy, 2.0, pulled, np.full(2, 5.0))
    assert bent.max() == 10.0


def test_the_text_of_the_base_of_a_tube():
    crd = .85 * 25e3 / 1.4
    got = js.base(-250, 100, d=.20, bf=.20, crd=crd, shape="rect_tube",
                  **{**TUBE, "lx": .50, "a": .20})
    assert got["case"] == "T3" and got["used"] == pytest.approx(
        2.25 * (100 + 250 * .20) / (crd * .40) / .45 ** 2)


@real
@solved
def test_the_roof_holds_the_purlins_and_not_what_carries_them():
    from tests.test_calc_steel import _kind as rolled
    from tests.test_calc_steel import _read

    def make(link, level):
        c = rolled(link, "column", "HP250x62 (H)")
        v = _kind(link, "beam", "NBR6355-Ue", "Ue 300x85x25x3,00")
        out = {}
        for x in (0, 6):
            for y in (0, 4):
                link.run("column_create", position=(x, y), level=level[0],
                         height=3, type=c)
        for y in (0, 4):
            out[f"p{y}"] = link.run(
                "beam_create", start=(0, y), end=(6, y), level=level[1],
                top_offset=0, type=v)["id"]
        for k in range(5):
            out[f"v{k}"] = link.run(
                "beam_create", start=(1.5 * k, 0), end=(1.5 * k, 4),
                level=level[1], top_offset=0, type=v)["id"]
        out["s"] = link.run("floor_create", boundary=(
            (0, 0), (6, 0), (6, 4), (0, 4)), level=level[1],
            structural=True, **solid(link, .06))["id"]
        return out
    from core import calc_loads
    h = House(make, (0, 3))
    h.run(calc_loads.keep(h.scene, "slabs", h.ids["s"], use="roof.upkeep"))
    c = calc_criteria.changed(calc_criteria.of(h.scene), metal={
        "tiles_hold": True})[0]
    h.run(calc_criteria.keep(h.scene, c))
    whole, by = _read(h)
    assert by[h.ids["v1"]].of.tiled
    assert not by[h.ids["p0"]].of.tiled


def test_a_short_span_between_long_ones_is_not_lifted():
    """6, 4 and 9 m pressed down: the bottom of the middle one is pressed from
    support to support, which is no work of the wind."""
    p = ue(140, 40, 12, 1.25)
    x = np.linspace(0, 19, 191)
    m = np.interp(x, [0, 3, 6, 8, 10, 14.5, 19], [0, 3, -5, -2, -7, 8, 0])
    got = strong(p, x, [m], [6.0, 10.0], [(0.0, 6.0, True), (6.0, 10.0, True),
                                          (10.0, 19.0, True)])
    assert got[0][0].way != "roof"


def test_the_web_under_a_force_is_told():
    from types import SimpleNamespace

    from core import calc_cold
    p, out = ue(200, 75, 25, 2.0), []
    m = SimpleNamespace(fy=260 * MPA)
    calc_cold.crushed(m, p, 3.0, .05, .10, out.append)
    calc_cold.crushed(m, p, 30.0, .05, 2.0, out.append)
    assert [c.result for c in out] == [PASS, FAIL]
    assert out[0].value == pytest.approx(cold.crushed(p, m.fy, .05, True))
    assert out[1].value == pytest.approx(cold.crushed(p, m.fy, .05, False))


@real
@solved
@pytest.mark.parametrize("long", [6, 10])
def test_who_carries_whom(long):
    """Purlins of 2 x 4 m over three beams, shorter and longer than them."""
    from core import calc_loads
    from tests.test_calc_steel import _kind as rolled
    from tests.test_calc_steel import _read

    def make(link, level):
        c = rolled(link, "column", "HP250x62 (H)")
        v, out = _kind(link, "beam", "NBR6355-Ue", "Ue 300x85x25x3,00"), {}
        for x in (0, 4, 8):
            for y in (0, long):
                link.run("column_create", position=(x, y), level=level[0],
                         height=3, type=c)
            out[f"p{x}"] = link.run(
                "beam_create", start=(x, 0), end=(x, long), level=level[1],
                top_offset=0, type=v)["id"]
        for k in range(1, long // 2):
            out[f"v{k}"] = link.run(
                "beam_create", start=(0, 2 * k), end=(8, 2 * k),
                level=level[1], top_offset=0, type=v)["id"]
        out["s"] = link.run("floor_create", boundary=(
            (0, 0), (8, 0), (8, long), (0, long)), level=level[1],
            structural=True, **solid(link, .06))["id"]
        return out
    h = House(make, (0, 3))
    h.run(calc_loads.keep(h.scene, "slabs", h.ids["s"], use="roof.upkeep"))
    c = calc_criteria.changed(calc_criteria.of(h.scene), metal={
        "tiles_hold": True})[0]
    h.run(calc_criteria.keep(h.scene, c))
    _whole, by = _read(h)
    for name, n in h.ids.items():
        if name != "s":
            m = by[n].of
            assert m.tiled == (name[0] == "v"), name
            assert m.rests == ([pytest.approx(4.0)] if name[0] == "v"
                               else [])


@real
@solved
def test_columns_bent_from_a_sheet_and_a_purlin_over_three_beams():
    from core import calc_loads
    from tests.test_calc_steel import _read, blow

    def make(link, level):
        c = _kind(link, "column", "NBR6355-Ue", "Ue 200x75x25x3,00")
        v = _kind(link, "beam", "NBR6355-Ue", "Ue 300x85x25x3,00")
        out = {}
        for x in (0, 4, 8):
            for y in (0, 4):
                out[f"c{x}{y}"] = link.run(
                    "column_create", position=(x, y), level=level[0],
                    height=3, type=c)["id"]
            out[f"p{x}"] = link.run(
                "beam_create", start=(x, 0), end=(x, 4), level=level[1],
                top_offset=0, type=v)["id"]
        for k in range(3):
            out[f"v{k}"] = link.run(
                "beam_create", start=(0, 2 * k), end=(8, 2 * k),
                level=level[1], top_offset=0, type=v)["id"]
        out["s"] = link.run("floor_create", boundary=(
            (0, 0), (8, 0), (8, 4), (0, 4)), level=level[1],
            structural=True, **solid(link, .06))["id"]
        return out
    h = House(make, (0, 3))
    h.run(calc_loads.keep(h.scene, "slabs", h.ids["s"], use="roof.upkeep"))
    c = calc_criteria.changed(calc_criteria.of(h.scene), metal={
        "tiles_hold": True})[0]
    h.run(calc_criteria.keep(h.scene, c))
    blow(h)
    whole, by = _read(h)
    # The one in the middle goes on over the beam under it, which carries it.
    purlin = by[h.ids["v1"]].of
    assert purlin.tiled and not by[h.ids["p4"]].of.tiled
    assert purlin.rests == [pytest.approx(4.0)]
    # Over that beam its own weight presses its bottom: not the wind.
    bent = next(c for _n, c in whole.look(by[h.ids["v1"]]).verdict.rows
                if c.name == "Bent, strong axis")
    assert bent.clause == "NBR 14762, C.4"
    rows = {c.name: c for c in whole.look(by[h.ids["c00"]]).checks[
        h.ids["c00"]]}
    assert rows["Pressed"].clause == "NBR 14762, C.3"
    assert rows["Axial force and bending"].clause == "NBR 14762, 9.9"
    m = by[h.ids["c00"]].of
    p = m.parts[0].profile
    takes = cold.compression(p, m.fy, 3.0, 3.0, 3.0).rd
    assert rows["Pressed"].value == pytest.approx(takes, rel=.02)
