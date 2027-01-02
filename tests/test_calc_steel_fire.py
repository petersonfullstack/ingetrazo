# SPDX-License-Identifier: GPL-3.0-or-later
"""The steel in a fire by NBR 14323:2013 (core/steel_fire.py,
calc_steel_fire.py), against a building worked out by the code (a dissertation
of UFMG on an office building of steel, 2023: a column W310x97 and beams
VS650x98 and W360x51 after 30 minutes), sums by hand, and models of the real
engine."""
from __future__ import annotations

import copy
import math
from types import SimpleNamespace

import numpy as np
import pytest
from PySide6.QtWidgets import QLineEdit

from core import (calc_criteria, calc_fire, calc_lightest, calc_memo,
                  calc_read, calc_report, calc_run, calc_slabs, calc_steel,
                  calc_steel_fire, cold_formed, combinations, form_code,
                  nbr6118)
from core import steel_fire as hot
from core import steel_strength as steel
from core.calc_answer import MY, MZ, N, T
from core.calc_checks import FAIL, PASS, UNVERIFIED
from core.composite_strength import Deck, Mixed
from core.i18n import tr
from core.steel_strength import MPA, Profile
from tests.test_calc_dialogs import _Views
from tests.test_calc_model import House, solid
from tests.test_calc_steel import _frame, _kind, _read
from tests.test_steel_code import real
from views import criteria_dialog, steel_bar_dialogs

W310 = Profile("W310x97", "i", .308, .305, .0099, .0154, .016, False)
W360 = Profile("W360x51", "i", .355, .171, .0072, .0116, .016, False)
VS650 = Profile("VS650x98", "i", .650, .300, .008, .0095, 0.0, True)
#: A sprayed mortar: W/m°C, J/kg°C, kg/m³.
SPRAY = (.12, 1100.0, 300.0)


# ---- the rules ---------------------------------------------------------------------------------

@pytest.mark.parametrize("profile,three,mass,heat", [
    (W310, False, 147, 754), (VS650, True, 203, 806), (W360, True, 186, 796)])
def test_how_hot_bare_steel_gets_in_half_an_hour(profile, three, mass, heat):
    assert hot.around(profile, three, False) / profile.a == pytest.approx(
        mass, rel=.04)
    assert hot.bare(mass, hot.shaded(profile, three), 30) == pytest.approx(
        heat, abs=3)


def test_the_column_worked_out_by_the_code():
    """At 754 °C: 438 kN, χfi 0,6193; the flange 82,87 kNm; sideways, by the
    simpler slenderness of the code, 75,16 kNm; its web, 105 kN."""
    k = (.166, .109, .098)
    assert hot.left(754) == pytest.approx(k, abs=.002)
    got = hot.pressed(W310, 345e3, 6.5, 3.2, 3.2)
    assert got.chi == pytest.approx(.6193, abs=5e-4) and not got.local
    assert got.at(k) == pytest.approx(438, rel=.005)
    bent = hot.bent(W310, 345e3, 3.2, 2.17)
    assert bent.critical == pytest.approx(4955.95, rel=.002)
    assert .166 * bent.yields == pytest.approx(82.87, rel=.002)
    simpler = hot.eased(math.sqrt(bent.plastic / .85 / bent.critical), 345e3)
    assert simpler * .166 * bent.plastic == pytest.approx(75.16, rel=.002)
    # By the whole rule, as far as kE is under ky: a little less.
    s = math.sqrt(.166 * bent.plastic / (.109 * bent.critical))
    assert bent.at(k) == pytest.approx(
        hot.eased(s, 345e3) * .166 * bent.plastic)
    assert hot.sheared(W310, 345e3, k) == pytest.approx(
        .6 * .308 * .0099 * .166 * 345e3)
    assert hot.sheared(W360, 345e3, (.114, .091, .072)) == pytest.approx(
        60.3, rel=.002)


def test_a_beam_under_a_slab_gains_by_not_being_as_hot_on_top():
    k = hot.left(600)
    bent = hot.bent(W360, 345e3, 0.0)
    assert bent.at(k) == pytest.approx(.47 * W360.zx * 345e3)
    assert bent.at(k, 1.4) == pytest.approx(1.4 * .47 * W360.zx * 345e3)


def test_plates_that_buckle_lose_more():
    """VS650x98 of A36: h/tw 78,9 over 0,85·1,49·√(E/fy) = 35,8."""
    got = hot.pressed(VS650, 250e3, 3, 3, 3)
    assert got.local
    assert got.at(hot.left(500)) == pytest.approx(.53 * got.force)
    # The web of a deep beam by Annex E of NBR 8800, as soft as it is then.
    deep = Profile("PS1200", "i", 1.20, .30, .0080, .0125, 0.0, True)
    k = hot.left(500)
    got = hot.bent(deep, 250e3, 2.0)
    assert got.thin
    assert got.at((1, 1, 1)) <= steel.strong(deep, 250e3, 2.0, 1, 1).mrd + 1
    assert 0 < got.at(k) < .6 * got.at((1, 1, 1))


def test_what_protects_it():
    """By the sum of the ECCS for light materials, t = 40·(θ − 140)·
    (d/λ·A/u)^0,77, to some tens of degrees; and the thickness is the least
    that does."""
    mass = hot.around(W360, True, False) / W360.a
    for t in (.01, .02, .03):
        q = hot.within(t, mass, *SPRAY, 60)
        simple = 60 / (40 * (t / SPRAY[0] / mass) ** .77) + 140
        assert q == pytest.approx(simple, abs=50)
    t = hot.thick_for(550, mass, *SPRAY, 60)
    assert hot.within(t, mass, *SPRAY, 60) <= 550 < hot.within(
        t - .001, mass, *SPRAY, 60)
    assert hot.thick_for(25, mass, *SPRAY, 180) is None


def test_the_parts_of_the_loads_in_a_fire():
    """1,2 of what is always there, 0,21, 0,28 or 0,42 of the use, and 0,2 of
    the wind for what nothing else pushes (6.3)."""
    for sort, part in (("home", .21), ("public", .28), ("store", .42)):
        found = combinations.fire([
            combinations.Case("g", "G"), combinations.Case(
                "q", "Q", "use", sort, "q"),
            combinations.Case("w", "W", "wind", "", "w", "x+"),
            combinations.Case("t", "T", "tilt", way="x+")])
        rows = {tuple(sorted(c.factors.items())): c.main for c in found}
        assert rows == {(("g", 1.2),): "", (("g", 1.0),): "",
                        (("g", 1.2), ("q", part)): "",
                        (("g", 1.0), ("q", part)): "",
                        (("g", 1.2), ("w", .2)): "wind",
                        (("g", 1.0), ("w", .2)): "wind"}
    leans = combinations.fire([combinations.Case("g", "G"), combinations.Case(
        "t", "T", "tilt", way="x+")], None, True)
    assert any("t" in c.factors for c in leans)


def _between(bars=.025, side=.30):
    p = Profile("HD", "i", side, side, .011, .019, 0.0, True)
    u, v, a = side / 2 - .055, side / 2 - .074, math.pi * bars ** 2 / 4
    return Mixed(p, "between", 30e3, 27e6, 345e3, (side, side), tuple(
        (x, y, a) for x in (-u, u) for y in (-v, v)))


def test_concrete_between_the_flanges_by_its_parts():
    """B.3.2 at 60 minutes, by hand: u/A 13,3, flanges at 807 °C, 15 mm of
    concrete lost, what is left at 336 °C."""
    c, p = _between(), _between().p
    mass = 4 * .30 / .09
    flange = 680 + 9.55 * mass
    ky, ke, _ks = hot.left(flange)
    rest = 1 - .16 * 770 / 300
    web = (.30 - .038) * math.sqrt(rest)
    q = 300 + (mass - 9) / 12 * 100
    fc = 30e3 * np.interp(q, (300, 400), (.85, .75))
    ec = fc / np.interp(q, (300, 400), (.0070, .0100))
    h, w = .30 - .038 - .030, .30 - .030
    plastic = 2 * .30 * .019 * 345e3 * ky + .011 * web * 345e3 * math.sqrt(
        rest) + .86 * (h * (w - .011) - c.a_s) * fc + c.a_s * 500e3
    bars = c.a_s * .095 ** 2
    stiff = .9 * 200e6 * ke * .019 * .30 ** 3 / 6 + 200e6 * web * .011 ** 3 \
        / 12 + .8 * ec * (h * (w ** 3 - .011 ** 3) / 12 - bars) \
        + .9 * 210e6 * bars * .729
    s = math.sqrt(plastic * 1.5 ** 2 / (math.pi ** 2 * stiff))
    g = .5 * (1 + .49 * (s - .2) + s * s)
    want = plastic / (g + math.sqrt(g * g - s * s))
    assert hot.between(c, 60, 1.5) == pytest.approx(want, rel=1e-3)
    for bad in ((c, 180, 1.5), (c, 60, 3.5), (_between(.010), 60, 1.5),
                (_between(side=.20), 60, 1.5)):
        with pytest.raises(steel.Unfit):
            hot.between(*bad)
    assert p.b == .30


def test_the_tables_of_composite_columns():
    assert hot.asked_of("between", 60, .30) == (200, 50, 4)
    assert hot.asked_of("between", 60, .31) == (300, 50, 4)
    assert hot.asked_of("between", 120, .31) is None
    assert hot.asked_of("filled", 30, .50) == (260, 0, 0)
    assert hot.asked_of("filled", 90, .71) is None


DECK = Deck(.075, .065, .274, .119, .155, .0008, 25 * MPA)


def test_a_slab_on_a_deck():
    """The effective height by hand; its sheet alone is left with little in
    an hour, and a bar in each rib brings it back."""
    want = .065 + .0375 * (.155 + .119) / .274
    assert hot.deck_height(DECK) == pytest.approx(want)
    bare = hot.deck_moment(DECK, 60)
    assert bare < .25 * DECK.moment()
    bar = math.pi * .0125 ** 2 / 4, "CA-50", .035, 0.0
    # The bar: 35 mm up, the webs 50 mm to each side of it.
    u = (.0595 + .018 * 35 / 75) * 1000 * math.sin(math.atan2(75, 18))
    z = 1 / (2 / math.sqrt(u) + 1 / math.sqrt(35))
    long = 119 + 2 * math.hypot(75, 18)
    q = 1191 - 250 * 35 / 75 - 240 * z - 5.01 * 75 * 137 / long \
        + 1.04 * math.degrees(math.atan2(75, 18)) - 925 / 119
    pull = bar[0] * 500e3 * np.interp(q, (400, 500, 600), (1, .78, .47)) / .274
    gain = hot.deck_moment(DECK, 60, (bar,)) - bare
    assert gain == pytest.approx(pull * (.140 - .035 - .004), rel=.05)
    off = hot.deck_moment(DECK, 60, ((*bar[:3], .030),))
    assert off < bare + gain
    with pytest.raises(steel.Unfit):
        hot.deck_moment(DECK, 180)
    thin = Deck(.075, .040, .274, .119, .155, .0008, 25 * MPA)
    with pytest.raises(steel.Unfit):
        hot.deck_height(thin)


def test_what_a_slab_on_a_deck_is_told():
    j = SimpleNamespace(a=(0, 0), b=(2.5, 0), x=np.linspace(0, 2.5, 11),
                        wide=1.0)
    j.m_fire = (5.0 * j.x * (2.5 - j.x) / 2)[None]
    one = SimpleNamespace(deck=DECK, piece=1, joists=[j], hangs=False, ribs=
                          None, more=1.0)
    floor = SimpleNamespace(z={1: (2.86, 3.0)})

    def rows(minutes, **more):
        return {c.name: c for c in calc_steel_fire.deck(
            floor, one, [], calc_fire.Fire(minutes, **more))}
    got = rows(30)
    assert {c.result for c in got.values()} == {PASS}
    got = rows(60)
    assert got[calc_fire.THICK].result == PASS
    assert got[calc_fire.HOT].limit == pytest.approx(5 * 2.5 ** 2 / 8)
    assert got[calc_fire.HOT].value == pytest.approx(hot.deck_moment(DECK,
                                                                    60))
    assert rows(120)[calc_fire.THICK].result == FAIL
    assert rows(120, floor=.02)[calc_fire.THICK].result == PASS
    assert rows(120)[calc_fire.HOT].result == UNVERIFIED, "too thin"
    assert rows(180)[calc_fire.HOT].result == UNVERIFIED
    # Where the tables end, its sheet under 350 °C (C.2.2.3).
    shield = calc_fire.Shield("spray", "Mortar", *SPRAY)
    got = rows(180, floor=.06, shield=shield)
    assert got[calc_fire.HOT].result == PASS
    assert got[calc_fire.HOT].value <= 350
    sizes = hot.deck_sizes(DECK)
    thick = got[calc_fire.SHIELD].value
    assert thick < .06 and hot.sheet_heat(
        thick - .001, SPRAY[0], sizes, 180) > 350
    # The corner of the rib, the hottest, by a sum apart of the flow of heat
    # both ways: 536, 565 and 583 °C.
    for t, m, heat in ((.009, 60, 536), (.015, 120, 565), (.020, 180, 583)):
        assert hot.sheet_heat(t, SPRAY[0], sizes, m) == pytest.approx(
            heat, abs=15)
    got = rows(60)
    # A bar that is not all along: where it ends the sheet is by itself.
    one.concrete = nbr6118.Concrete(25)
    one.h = .14

    def bar(a, b):
        mat = calc_slabs.Mat(False, .0125, "CA-50", .274, np.array(
            [[(a, .137 * k), (b, .137 * k)] for k in (-2, 0, 2)]),
            2.86 + .0008 + .035)
        (_t, row) = calc_steel_fire.deck(floor, one, [mat], calc_fire.Fire(
            60))
        return row
    whole_ = bar(0, 2.5)
    assert whole_.value > 2 * got[calc_fire.HOT].value
    short = bar(1.0, 1.5)
    assert short.used > whole_.used
    assert short.value == pytest.approx(hot.deck_moment(DECK, 60), rel=.3)


# ---- on a model -------------------------------------------------------------------------------------

def _burn(h, steel_=None, pieces=(), **fire):
    c = calc_criteria.of(h.scene)
    change = {"time": 60, **fire}
    if steel_ is not None:
        change["steel"] = {**c["fire"]["steel"], **steel_}
    c = calc_criteria.changed(c, fire=change)[0]
    for group, piece, own in pieces:
        c = calc_criteria.with_piece(c, group, piece, **own)
    h.run(calc_criteria.keep(h.scene, c))
    return _read(h)


def _rows(whole, by, piece) -> dict:
    return {c.name: c for n, c in whole.look(by[piece]).verdict.rows
            if n == piece}


SPRAYED = {"kind": "spray", "name": "Mortar", "k": SPRAY[0], "c": SPRAY[1],
           "rho": SPRAY[2], "least": 0.0}


@pytest.fixture(scope="module")
def frame():
    return _frame()


@real
def test_bare_steel_fails_and_what_protects_it_is_as_thick_as_it_needs(frame):
    h = frame
    beam, column = h.ids["h100"], h.ids["c100"]
    whole, by = _burn(h, time=60)
    bare = _rows(whole, by, beam)[calc_fire.HEATED]
    assert bare.result == FAIL and bare.value > 900 > bare.limit
    assert "u/A = 18" in bare.note
    whole, by = _burn(h, SPRAYED)
    for piece in (beam, column):
        rows = _rows(whole, by, piece)
        need = rows[calc_fire.SHIELD]
        heat = rows[calc_fire.HEATED]
        assert need.result == heat.result == PASS
        assert need.value == need.limit and .003 < need.value < .040
        assert heat.value <= heat.limit and heat.used is None
    # A beam under a slab, on three sides, its heat by hand.
    m = by[beam].of
    p = m.parts[0].profile
    thick = _rows(whole, by, beam)[calc_fire.SHIELD].value
    assert _rows(whole, by, beam)[calc_fire.HEATED].value == pytest.approx(
        hot.within(thick, hot.around(p, True, False) / p.a, *SPRAY, 60),
        abs=2)
    text = calc_memo.of(whole, by[beam])
    assert "NBR 14323:2013" in text and "Mortar" in text
    s, answer, _late = calc_run.answer_of(h.scene)
    assert "NBR 14323:2013" in calc_report.report(whole, s, answer)


@real
def test_the_moment_of_a_beam_in_a_fire(frame):
    """Bare, by 1,2 of what is always there and 0,21 of the use: how much of
    it that uses after half an hour, by hand, κ 1,40 and held sideways at its
    ends alone."""
    h = frame
    whole, by = _burn(h, {"kind": ""}, time=60)
    m = by[h.ids["v10"]].of
    row = _rows(whole, by, h.ids["v10"])[calc_fire.HEATED]
    _found, rows = m.answer.combos("fire", True)
    v = np.tensordot(rows, m.of.v[:, :, 4], 1)
    k = int(np.abs(v).max(1).argmax())
    asks = np.abs(v[k]).max()
    x = m.of.x.astype(float)
    at = np.interp(np.linspace(0, x[-1], 5), x, v[k])
    cb = steel.uneven(asks, *at[1:4]) * steel.ON_TOP
    p, fy = m.parts[0].profile, m.fy
    ky, ke, _ks = hot.left(row.value)
    critical = steel.sideways(p, float(x[-1]), cb)
    takes = 1.4 * ky * p.zx * fy * hot.eased(math.sqrt(
        ky * p.zx * fy / (ke * critical)), fy)
    # And the little it is twisted (5.5.2.3), some 2 % of it.
    assert asks / takes < row.used == pytest.approx(asks / takes, rel=.04)


@real
def test_the_thickness_the_user_has_and_the_least_of_the_product(frame):
    h = frame
    beam = h.ids["h100"]
    whole, by = _burn(h, SPRAYED, [("beam", beam, {"shield": .002})])
    got = _rows(whole, by, beam)[calc_fire.SHIELD]
    assert got.result == FAIL and got.value == .002 < got.limit
    assert _rows(whole, by, beam)[calc_fire.HEATED].result == FAIL
    whole, by = _burn(h, {**SPRAYED, "least": .030}, [("beam", beam, {
        "shield": None, "fire": 0})])
    assert calc_fire.HEATED not in _rows(whole, by, beam), "exempt"
    got = _rows(whole, by, h.ids["h101"])[calc_fire.SHIELD]
    assert got.value == .030 > got.limit and got.result == PASS


@real
def test_a_paint_is_of_its_maker_and_a_product_needs_its_tests(frame):
    h = frame
    beam = h.ids["h101"]
    whole, by = _burn(h, {**SPRAYED, "kind": "paint"})
    got = _rows(whole, by, beam)[calc_fire.HEATED]
    assert got.result == UNVERIFIED and "u/A" in got.note
    whole, by = _burn(h, {**SPRAYED, "kind": "board", "rho": 0.0})
    assert _rows(whole, by, beam)[calc_fire.HEATED].result == UNVERIFIED
    with pytest.raises(calc_criteria.Refused):
        calc_criteria.changed(calc_criteria.of(h.scene), fire={"steel": {
            **SPRAYED, "kind": "wool"}})


@real
def test_no_bar_is_made_heavier_for_the_fire(frame):
    h = frame
    beam = h.ids["h101"]
    whole, by = _burn(h, {"kind": ""})
    m = by[beam].of
    assert _rows(whole, by, beam)[calc_fire.HEATED].result == FAIL
    used, rules, fails = calc_lightest.used(calc_lightest.checks(m), {beam})
    assert used < 1 and not fails and "Fire" not in rules


@real
def test_a_joint_is_protected_as_the_thickest_of_what_it_joins():
    h = _frame()
    beam = h.ids["h100"]
    whole, by = _burn(h, SPRAYED)
    m = by[beam].of
    thick = {n: calc_steel_fire.kept(m.others[n])[n].thick
             for n in (beam, h.ids["c100"])}
    m.joints = [SimpleNamespace(piece=beam, side=SimpleNamespace(
        piece=h.ids["c100"]), meets=(beam, h.ids["c100"])),
                SimpleNamespace(piece=beam, side=None, meets=(beam,))]
    ((_n, row),) = [r for r in calc_steel_fire.verify(m)
                    if r[1].name == calc_fire.JOINED]
    assert row.result == PASS and row.value == max(thick.values())


def _small(m, kind="small"):
    m.answer.summary.setdefault("sway", {})["steel"] = {"class": kind}


@real
def test_a_column_of_many_storeys_buckles_in_half_of_one():
    """8.4.2.1.6: held by what is cold over it and under it, when the floors
    keep the fire in one storey and the structure moves little; also of a
    column drawn in one piece, and never of one with its top free."""
    h = _frame(floors=3)
    _whole, by = _burn(h, SPRAYED)
    m = by[h.ids["c100"]].of
    f = m.fires[h.ids["c200"]]

    def turns(a, b, f=f, points=(0, 3, 6, 9)):
        return calc_steel_fire._turns(m, f, a, b, points)
    assert turns(3, 6)[0] == 1, "not worked out"
    _small(m)
    low = (.5, 2) if m.rooted else (.7, 1)
    assert turns(3, 6) == (.5, 2) and turns(6, 9) == (.7, 1)
    assert turns(0, 3) == low
    m.ends = {n: (0, 9, *m.ends[n][2:]) for n in m.ends}
    assert turns(3, 6) == (.5, 2), "drawn in one piece"
    assert turns(6, 9, points=(0, 3, 6)) == (1, 0), "its top is free"
    assert turns(3, 6, calc_fire.Fire(60, False))[0] == 1


@real
def test_columns_with_concrete_in_a_fire():
    h = _frame(floors=3)
    piece = h.ids["c200"]

    def told(mixed, minutes, kind="small", change=None, **steel_):
        whole, by = _burn(h, {**SPRAYED, **steel_}, [(
            "column", piece, {"mixed": mixed})], time=minutes)
        m = by[h.ids["c100"]].of
        _small(m, kind)
        m.burnt = None
        if change is not None:
            m.of.v = m.of.v.copy()
            change(m)
        return calc_steel_fire.kept(m)[piece].rows[0]
    cased = {"kind": "cased", "fck": 30, "box": [.40, .40], "bars": 4,
             "d": .016}
    got = told(cased, 60)
    assert got.result == PASS and got.clause.endswith("Table B.1")
    assert told(cased, 60, "large").result == UNVERIFIED
    got = told({**cased, "box": [.34, .33]}, 120)
    assert got.result == PASS and got.clause.endswith("Table B.2"), got
    between = {"kind": "between", "fck": 30, "bars": 4, "d": .025,
               "off": .050}
    got = told(between, 30)
    assert got.result == PASS and got.clause.endswith("Table B.3")
    assert told({**between, "bars": 0}, 120).result != PASS
    # Table B.3 asks for 4 % of bars: by its parts.
    def straight(m):
        m.of.v[:, :, MY] = 0
    got = told(between, 60, change=straight)
    assert got.clause.endswith("B.3.2") and got.result == PASS

    def turned(m):
        m.of.v[:, :, MY] = 0
        m.of.v[:, :, MZ] *= 40
    got = told(between, 60, change=turned)
    assert got.result == UNVERIFIED and "B.3.2.7.2" in got.note, got

    def strong(m):
        straight(m)
        m.strong = [0.0, 6.0, 9.0]
    assert "strong axis" in told(between, 60, change=strong).note


@real
def test_what_pulls_and_what_presses_and_bends_a_bar(frame):
    """A bar pulled by 300 kN alone; one pressed and bent by 5.5.1.2; one
    with a column on it, its web at 600 °C."""
    h = frame
    beam = h.ids["v10"]
    _whole, by = _burn(h, {"kind": ""}, time=30)
    m = copy.copy(by[beam].of)
    p, fy = m.parts[0].profile, m.fy
    m.of = copy.copy(m.of)
    v = m.of.v = np.zeros_like(m.of.v)
    own = m.answer.order.index("own")
    v[own, :, N] = 300

    def uses(q, even=1.0):
        found, rows, all_ = calc_steel_fire._forces(m)
        x = m.of.x.astype(float)
        return calc_steel_fire._stretch(
            m, m.parts[0], float(x[0]), float(x[-1]), x, rows, all_, found,
            calc_fire.Fire(60)).uses(hot.left(q), even)[0]
    assert uses(600) == pytest.approx(360 / (.47 * p.a * fy), rel=1e-3)
    v[own, :, N], v[own, :, MZ] = -200, 2
    long = float(m.of.x[-1] - m.of.x[0])
    k = hot.left(500)
    axial = 240 / hot.pressed(p, fy, long, long, long).at(k)
    b1 = 1 / (1 - 240 / (math.pi ** 2 * 200e6 * p.iy / long ** 2))
    bends = 2.4 * b1 / hot.bent(p, fy, 0.0, 1.0, True).at(k)
    assert axial > .2
    assert uses(500) == pytest.approx(axial + 8 / 9 * bends, rel=.01)
    v[:] = 0
    by_case = np.zeros(len(v))
    by_case[own], v[own, :, MY] = 400, 1
    m.loads = [(long / 2, by_case, .25)]
    web = min(steel.web_yield(p, .47 * fy, .25, False, 1.0),
              .31 * steel.web_crush(p, fy * .47 / .31, .25, False, 1.0),
              .31 * steel.web_sways(p, 6.0, False, 1.0))
    assert uses(600) == pytest.approx(480 / web, rel=1e-3)


def test_the_wind_is_only_of_what_nothing_else_pushes():
    places = {"dead": [0], "use": [1], "wind": [2, 3]}

    def bar(dead, use, wind, kind="beam", profile=W360):
        """Each of them ``(N, M)``; the wind from two sides."""
        v = np.zeros((4, 2, 9))
        for k, f in zip((0, 1, 2, 3), (dead, use, wind, wind)):
            v[k, :, N], v[k, :, MY] = f
        return calc_steel_fire._only_wind(SimpleNamespace(
            answer=SimpleNamespace(natures=places.get), long=6.0,
            kg=6 * profile.mass,
            of=SimpleNamespace(v=v), kind=kind, parts=[SimpleNamespace(
                profile=profile)]))
    assert bar((0, 2), (0, 0), (0, 10)) and not bar((0, 2), (0, 5), (0, 10))
    assert not bar((0, 2), (0, 1.5), (0, 10)), "its two sides do not add up"
    assert not bar((0, 30), (0, 0), (0, 10)), "it carries something"
    # A diagonal: 31,4 kN of wind, 0,2 kN and 0,53 kNm of the floors.
    brace = Profile("W150x22,5", "i", .152, .152, .0058, .0066, .010, False)
    assert bar((.73, 0), (.2, .53), (31.4, 0), "bar", brace)
    assert not bar((60, 0), (20, 0), (31.4, 0), "bar", brace), "of a truss"


def test_what_keeps_a_beam_from_bowing_with_the_heat():
    """8.2.2 by hand: two equal spans take 3/2 of E·I·φ over the middle; a
    fixed one the whole of it; and its heat by the flanges."""
    assert hot.held_bow([6, 6], False, False) == pytest.approx([0, 1.5, 0])
    assert hot.held_bow([6], True, True) == pytest.approx([1, 1])
    assert hot.held_bow([6], False, False) == [0, 0]
    low, top = hot.flanges(W360)
    assert low == pytest.approx(2 * (.171 + .0116) / (.171 * .0116))
    assert top == pytest.approx((.171 + 2 * .0116) / (.171 * .0116))
    more = 1.2e-5 * 200 + .4e-8 * (400 ** 2 - 200 ** 2)
    assert hot.bows(W360, 400, 200) == pytest.approx(
        .8 * 200e6 * W360.ix * more / (.355 - .0116), rel=1e-3)


@real
def test_up_to_half_an_hour_the_uneven_heat_counts(frame):
    h = frame
    beam = h.ids["h101"]
    _whole, by = _burn(h, SPRAYED, time=30)
    m = by[beam].of
    found = calc_steel_fire.kept(m)[beam]
    assert {c.result for c in found.rows} == {PASS} and found.stands
    # Thicker than its loads alone would ask for, and no more than an hour
    # asks for, when that does not count.
    def thick(minutes, **more):
        _whole, by = _burn(h, {**SPRAYED, **more}, time=minutes)
        k = calc_steel_fire.kept(by[beam].of)[beam]
        return k.thick, k.rows[0].note
    (half, note), (hour, no) = thick(30), thick(60)
    assert half <= hour and "8.2.2" not in no
    found, rows, all_ = calc_steel_fire._forces(m)
    x = m.of.x.astype(float)
    parts = [calc_steel_fire._stretch(
        m, next(p for p in m.parts if p.a <= (a + b) / 2 <= p.b), a, b, x,
        rows, all_, found, calc_fire.Fire(30)) for a, b in ((0, 6), (6, 12))]
    assert all(s.bow for s in parts)
    need = max(hot.thick_for(s.critical(True), s.within, *SPRAY, 30)
               for s in parts)
    got = calc_steel_fire._thicker(parts, m.shield, need)
    assert need <= got <= hour
    assert calc_steel_fire._bowed(parts, m.shield, got)[0] <= 1
    _t, note = thick(30, kind="board")
    assert "8.2.2" not in note, "in a box it is as hot all over"
    m.decked = [(0.0, 12.0)]
    assert not calc_steel_fire._stretch(
        m, m.parts[0], 0, 6, x, rows, all_, found, calc_fire.Fire(30)).bow
    # An overhang bends its support, and keeps nothing from bowing.
    x = np.linspace(0, 8, 9)
    over = np.zeros((1, 9, 6))
    over[0, :, MY] = (0, 5, 8, 5, 0, -5, -9, -4, 0)
    one = SimpleNamespace(of=SimpleNamespace(spans=[
        (0.0, 6.0, True), (6.0, 8.0, False)]))
    assert not calc_steel_fire._held_from_bowing(one, x, over).any()
    over[0, 0, MY] = -4
    assert calc_steel_fire._held_from_bowing(one, x, over)[0] == \
        pytest.approx(1.5)


@real
def test_a_filled_tube_and_a_purlin_bent_from_a_sheet():
    def make(link, level):
        link.run("profile_import", series="NBR6355-Ue",
                 designations=["Ue 300x85x25x3,00"])
        sheet = link.run("profile_type_create", category="beam",
                         profile="Ue 300x85x25x3,00")["id"]
        post = _kind(link, "column", "HP250x62 (H)")
        out = {}
        for x in (0, 6):
            for y in (0, 3):
                out[f"c{x}{y}"] = link.run(
                    "column_create", position=(x, y), level=level[0],
                    height=3, type=post)["id"]
        for y in (0, 3):
            out[f"v{y}"] = link.run(
                "beam_create", start=(0, y), end=(6, y), level=level[1],
                top_offset=0, type=sheet)["id"]
        for x in (0, 6):
            link.run("beam_create", start=(x, 0), end=(x, 3), level=level[1],
                     top_offset=0, type=sheet)
        out["s"] = link.run("floor_create", boundary=(
            (0, 0), (6, 0), (6, 3), (0, 3)), level=level[1],
            structural=True, **solid(link, .08))["id"]
        return out
    h = House(make, (0, 3))
    whole, by = _burn(h, SPRAYED, time=30)
    got = _rows(whole, by, h.ids["v0"])
    p = by[h.ids["v0"]].of.parts[0].profile
    assert got[calc_fire.SHIELD].result in (PASS, FAIL)
    assert got[calc_fire.HEATED].value == pytest.approx(hot.within(
        got[calc_fire.SHIELD].value, hot.around(p, True, False) / p.a,
        *SPRAY, 30), abs=2)
    # Held all along, its plates buckle: by kσ and what is left of them.
    takes = hot.bent_sheet(p, 300e3, "x+", 0.0, 0.0)
    whole_, _e, part_, turned, local, _fy = takes
    assert whole_ == pytest.approx(p.wx * 300e3) and local
    assert hot.sheet_at(takes, hot.left(500)) == pytest.approx(
        .53 * min(part_, turned) * p.wx * 300e3)
    # Pressed: the curve of a fire on what its plates leave.
    got = hot.pressed(p, 300e3, 3.0, 1.5, 1.5)
    cold_ = cold_formed.compression(p, 300e3, 3.0, 1.5, 1.5)
    assert got.local and got.slender == pytest.approx(cold_.slender / .85)
    assert got.force <= hot.eased(got.slender, 300e3) * p.a * 300e3
    # The tube, alone: no bars in it, by Table B.4 for half an hour and
    # kept under 350 °C for more.
    tube = Profile("RHS", "rect_tube", .30, .30, .0095, .0095, .019, False)
    full = Mixed(tube, "filled", 30e3, 27e6, 250e3)
    part = SimpleNamespace(profile=tube, piece=1, mixed=full)
    m = SimpleNamespace(shield=calc_fire.Shield(
        "board", "Board", .2, 1000.0, 800.0))
    got = calc_steel_fire._cooled(m, part, calc_fire.Fire(90), "")
    assert got.stands and got.rows[0].value <= 350
    assert got.thick == hot.thick_for(350, round(1.2 / tube.a, 1), .2,
                                      1000.0, 800.0, 90)
    for shield in (calc_fire.Shield("paint"), calc_fire.Shield(
            "spray")):
        m.shield = shield
        got = calc_steel_fire._cooled(m, part, calc_fire.Fire(90), "")
        assert got.rows[0].result == UNVERIFIED and not got.stands
    # Bars in a tube, and how deep they are in its concrete.
    c = calc_criteria.with_piece(calc_criteria.Criteria(), "column", 1,
                                 mixed={"kind": "filled", "fck": 30, "bars": 8,
                                        "d": .025, "off": .05})
    for q in (tube, Profile("CHS", "round_tube", .30, .30, .0095, .0095, 0.0,
                            False)):
        full = calc_read.mixed_of(c, 1, q)
        assert len(full.bars) == 8
        assert calc_steel_fire._depth(full) == pytest.approx(50)


@real
def test_the_deck_of_a_model_in_a_fire():
    def make(link, level):
        c = _kind(link, "column", "HP250x62 (H)")
        v = _kind(link, "beam", "W360x51")
        for x in (0, 8):
            for y in (0, 5):
                link.run("column_create", position=(x, y), level=level[0],
                         height=3, type=c)
        for y in (0, 2.5, 5):
            link.run("beam_create", start=(0, y), end=(8, y), level=level[1],
                     top_offset=0, type=v)
        for x in (0, 8):
            link.run("beam_create", start=(x, 0), end=(x, 5), level=level[1],
                     top_offset=0, type=v)
        return {"s": link.run(
            "floor_create", boundary=((0, 0), (8, 0), (8, 5), (0, 5)),
            level=level[1], structural=True, type=form_code.slab_type(
                link, "deck", form_code.SLABS["deck"].sizes))["id"]}
    h = House(make, (0, 3))
    whole, _by = _burn(h)
    g = next(g for g in whole.groups if g.kind == "slabs")
    got = {c.name: c for c in whole.look(g).all}
    row = got[calc_fire.HOT]
    assert row.result in (PASS, FAIL) and row.limit > 0
    # 1,2·G + 0,21·Q on 2,5 m.
    f = g.of.fields[0]
    q = 1.2 * f.lasting + .21 * 1.5
    assert row.limit == pytest.approx(q * 2.5 ** 2 / 8, rel=.15)


@real
def test_the_windows_ask_for_the_protection_and_tell_it(frame):
    h = frame
    beam = h.ids["h101"]
    _whole, by = _burn(h, {**SPRAYED, "least": 0.0})
    views = _Views(h.scene, h.history)
    window = criteria_dialog.CriteriaDialog(views)
    window.change(fire={"steel": {**SPRAYED, "k": .15}})
    assert calc_criteria.of(h.scene)["fire"]["steel"]["k"] == .15
    bars = steel_bar_dialogs.SteelBarDialog(views)
    bars.go(next(g.key for g in bars._groups() if beam in g.pieces))
    bars.refresh()
    fields = {e.accessibleName() for e in bars.findChildren(QLineEdit)}
    assert tr("Its protection") in fields
    bars._put(bars.whole.of_piece(beam), shield=.025)
    assert calc_criteria.of(h.scene).own(beam)["shield"] == .025


def test_a_deck_past_its_last_beam_goes_by_the_bars_on_top():
    """C.2.1.3.3: the bars cold, on the concrete the fire leaves; cold, by
    its plastic moment."""
    bars = math.pi * .01 ** 2 / 4 / .15 * .274
    pull = bars / .274 * 500e3
    cold_ = hot.deck_hogging(DECK, 0, bars, "CA-50", .115)
    x = pull / 1.15 / (.85 * 25e3 / 1.4 * .119 / .274)
    assert cold_ == pytest.approx(pull / 1.15 * (.115 - x / 2), rel=.03)
    takes = [hot.deck_hogging(DECK, t, bars, "CA-50", .115)
             for t in (60, 90, 120)]
    assert pull * .115 > takes[0] > takes[1] > takes[2] > .5 * pull * .115
    j = SimpleNamespace(a=(0, 0), b=(1.5, 0), x=np.linspace(0, 1.5, 7),
                        wide=1.0)
    j.m_fire = -(6.0 * (1.5 - j.x) ** 2 / 2)[None]
    j.m, j.v = 1.5 * j.m_fire, -(9.0 * (1.5 - j.x))[None]
    one = SimpleNamespace(
        deck=DECK, piece=1, joists=[j], hangs=True, ribs=None, more=1.0,
        uses=("home.living",), h=.14, concrete=nbr6118.Concrete(25))
    floor = SimpleNamespace(z={1: (2.86, 3.0)})
    top = calc_slabs.Mat(True, .010, "CA-50", .15, np.array(
        [[(-1.5, .15 * k), (1.5, .15 * k)] for k in range(-3, 4)]), 2.975)
    for mats, good in (([], FAIL), ([top], PASS)):
        row = calc_steel_fire.deck(floor, one, mats, calc_fire.Fire(60))[-1]
        assert row.name == calc_fire.HOT and row.result == good
        assert row.limit == pytest.approx(6 * 1.5 ** 2 / 2)
        got = {c.name: c for c in calc_slabs.decked(one, mats, 2.86)}
        assert got["Bent, over its support"].result == good
    crowded = calc_slabs.Mat(True, .010, "CA-50", .07, top.lines, 2.975)
    got = {c.name: c for c in calc_slabs.decked(one, [crowded], 2.86)}
    assert "0.45" in got["Bent, over its support"].note


def test_what_twists_an_open_section():
    """A torque in the middle of 6 m: the stress of its warping by case 3 of
    the Design Guide 9 of the AISC; one all along, by Saint-Venant; and the
    root of a cantilever whose flanges are kept from bending, E·Cw·φ' = T·a·
    tanh(L/a)."""
    parts = ((0, 6, W360),)
    x = np.linspace(0, 6, 61)
    a = math.sqrt(steel.E * W360.cw / (steel.G * W360.j))
    _at, normal, _v = steel.turning(parts, x, np.where(x < 3, .5, -.5))
    want = steel.E * W360.sector / (2 * steel.G * W360.j * a) * math.tanh(
        3 / a)
    assert normal.max() == pytest.approx(want, rel=.03)
    _at, normal, along = steel.turning(parts, x, np.ones(61))
    assert normal.max() == pytest.approx(0, abs=1)
    assert along.max() == pytest.approx(W360.tf / W360.j, rel=1e-3)
    x = np.linspace(0, 2, 41)
    _at, normal, _v = steel.turning(((0, 2, W360),), x, np.full(41, 2.0), (
        0,))
    assert normal.max() == pytest.approx(steel.E * W360.sector * 2 / (
        steel.G * W360.j * a) * math.tanh(2 / a), rel=.03)
    # An I by its plates is what its formula says.
    h, b = W360.d - W360.tf, W360.b
    assert W360.slides == pytest.approx(h * b * b / 16)
    u = Profile("U", "channel", .254, .066, .0061, .0111, .0, False)
    w = u.b - u.tw / 2
    e = 3 * w * w * u.tf / (6 * w * u.tf + (u.d - u.tf) * u.tw)
    assert u.slides >= (w - e) ** 2 * (u.d - u.tf) / 4 * .99


@real
def test_a_bar_that_is_twisted_is_told_so(frame):
    """A steady torsion does not vanish between the points that hold the bar
    sideways; cold, and with what the heat leaves, of an I, of a tube and of
    a profile bent from a sheet."""
    h = frame
    _whole, by = _burn(h, {"kind": ""}, time=60)
    m = copy.copy(by[h.ids["v10"]].of)
    m.of, m.turned, m.joints = copy.copy(m.of), {}, []
    m.of.v = m.of.v.copy()
    own = m.answer.order.index("own")
    m.of.v[own, :, T] += 1.0
    p, x = m.parts[0].profile, m.of.x.astype(float)
    found, rows = m.answer.combos("ultimate", True)
    all_ = np.tensordot(rows, m.of.v[:, :, :6], 1)
    _n, along = calc_steel.twist_at(m, x, all_, 0.0, 6.0)
    assert along.max() >= .95 * 1.35 * max(p.tf, p.tw) / p.j
    got = {c.name: c for _n, c in calc_steel.verify(m).rows}
    assert got["Torsion"].used > .1 and "TSd" in got["Torsion"].how
    _f, rows, all_ = calc_steel_fire._forces(m)

    def much(profile, twist):
        one = copy.copy(m)
        one.parts = [calc_steel.Part(0.0, 6.0, 1, profile)]
        one.turned, one.of = {}, copy.copy(m.of)
        one.of.v = m.of.v.copy()
        one.of.v[own, :, T] = twist
        found, rows, all_ = calc_steel_fire._forces(one)
        return calc_steel_fire._stretch(
            one, one.parts[0], 0.0, 6.0, x, rows, all_, found, calc_fire.Fire(
                60)).uses(hot.left(500))[0]
    tube = Profile("RHS", "rect_tube", .20, .15, .008, .008, .012, False)
    sheet = cold_formed._cold("Ue", "cold_u", .30, .085, .003, .003, .025,
                              90.0)
    for profile, t in ((p, 1.0), (tube, 30.0), (sheet, .05)):
        assert much(profile, t) > much(profile, 0.0), profile.name


def test_a_purlin_the_wind_lifts_as_hot_as_that():
    """R of Annex F on what its plates leave; by ky while they do not buckle
    (8.4.3.3.4)."""
    thin, thick = (cold_formed._cold("Ue", "cold_u", .20, .075, t, t, .025,
                                     90.0) for t in (.0020, .00475))
    for p in (thin, thick):
        row = hot.bent_sheet(p, 300e3, "x-", 0.0, 0.0, 1.0, .60)
        local, _d = cold_formed.buckles(p, "x-")
        q = math.sqrt(p.wx * 300e3 / local)
        part = 1.0 if q <= .673 else (1 - .22 / q) / q
        k = hot.left(600)
        want = .60 * part * p.wx * 300e3 * (k[2] if q > .85 * .673 else k[0])
        assert hot.sheet_at(row, k) == pytest.approx(want, rel=1e-3)
    assert not hot.bent_sheet(thick, 300e3, "x-", 0.0, 0.0, 1.0, .6)[4]
