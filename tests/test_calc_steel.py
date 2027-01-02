# SPDX-License-Identifier: GPL-3.0-or-later
"""The steel by NBR 8800:2024 (core/steel_strength.py, joint_strength.py,
composite_strength.py, calc_steel.py, calc_joints.py, calc_walk.py,
calc_lightest.py), against published numbers where there are, and on models of
the real engine."""
from __future__ import annotations

import math

import numpy as np
import pytest

from core import (bim_link, calc_adjust, calc_criteria, calc_design,
                  calc_joints, calc_lightest, calc_memo, calc_report,
                  calc_run, calc_slabs, calc_steel, calc_sway, calc_walk,
                  calc_wind, form_code,
                  presize, steel_code)
from core import composite_strength as mixed
from core import joint_strength as js
from core import steel_strength as steel
from core.calc_checks import FAIL, PASS, UNVERIFIED
from core.steel_strength import MPA, Profile
from tests.test_calc_dialogs import _Views
from tests.test_calc_model import House, solid
from tests.test_calc_run import keep
from tests.test_calc_wind import blow
from tests.test_steel_code import real
from views import steel_bar_dialogs

#: From the manual of Gerdau: Mpl/γa1 and VRd of a W310x38,7 in AR 345.
W310 = Profile("W310x38,7", "i", .310, .165, .0058, .0097, .010, False)


# ---- the rules, against what is published ---------------------------------------

def test_a_profile_is_that_of_the_manual_of_its_maker():
    assert W310.zx * 345e3 / 1.1 == pytest.approx(193.01, rel=.01)
    assert W310.cw * 1e12 == pytest.approx(163728, rel=.01)
    assert W310.j * 1e8 == pytest.approx(13.20, rel=.06)
    assert 1.76 * W310.ry * math.sqrt(200e6 / 345e3) == pytest.approx(
        1.62, rel=.01)
    assert steel.strong(W310, 345e3, .01).mrd == pytest.approx(193.01,
                                                              rel=.01)
    assert steel.shear(W310, 345e3) == pytest.approx(338.35, rel=.01)


def test_the_design_examples_of_aisc(monkeypatch):
    """F.1-2a and E.1a: W18x50 and W14x132 of 50 ksi, in its units."""
    inch, kip, foot = .0254, 4.4482216, .3048
    monkeypatch.setattr(steel, "E", 29000 * 6.894757e3)
    monkeypatch.setattr(steel, "G", 11200 * 6.894757e3)
    fy = 50 * 6.894757e3
    beam = Profile("W18x50", "i", 18 * inch, 7.5 * inch, .355 * inch,
                   .57 * inch, .402 * inch, False)
    got = steel.strong(beam, fy, 35 / 3 * foot, 1.01, 1.0)
    assert got.way == "FLT"
    assert got.mrd / (kip * foot) == pytest.approx(339, rel=.01)
    column = Profile("W14x132", "i", 14.7 * inch, 14.7 * inch, .645 * inch,
                     1.03 * inch, .6 * inch, False)
    got = steel.compression(column, fy, *(30 * foot,) * 3, 1.0)
    assert .9 * got.nrd / kip == pytest.approx(893, rel=.01)


def test_a_pulled_bar_of_the_examples_of_2024():
    """CVS 250x33 of AR 345 with three lines of bolts of 19 mm (UFAL,
    2026)."""
    p = Profile("CVS250x33", "i", .250, .170, .0063, .008, 0.0, True)
    assert steel.tension(p, 345e3) == pytest.approx(1314.14, rel=.005)
    assert steel.rupture(30.45e-4, 1.0, 450e3) == pytest.approx(1015.0,
                                                                rel=1e-3)
    assert steel.rupture(37.65e-4, .79, 450e3) == pytest.approx(991.45,
                                                                rel=1e-3)


def test_what_the_code_has_no_rule_for_is_refused():
    with pytest.raises(steel.Unfit):
        steel.profile({"material": "cold_formed", "name": "L", "shape":
                       "angle", "params": {}})
    angle = Profile("L", "angle", .10, .075, .008, .008, 0.0, False)
    with pytest.raises(steel.Unfit):
        steel.compression(angle, 250e3, 2, 2, 2)


def test_a_composite_column_takes_what_its_parts_do():
    tube = Profile("RHS", "rect_tube", .20, .20, .008, .008, .012, False)
    full = mixed.Mixed(tube, "filled", 30e3, 27e6, 250e3)
    ac = .20 * .20 - (4 - math.pi) * .012 ** 2 - tube.a
    # M.4: Aa·fyd + 0,85·Ac·fcd.
    assert full.ac == pytest.approx(ac, rel=1e-6)
    npl = tube.a * 250e3 / 1.1 + .85 * ac * 30e3 / 1.4
    assert sum(full.squash()[:3]) == pytest.approx(npl, rel=.005)


def test_a_web_too_slender_goes_by_annex_e():
    """A welded I of 1,20 m with a web of 6,3 mm: h/tw 186 over 5,70·√(E/fy)
    = 161."""
    p = Profile("PS1200", "i", 1.20, .30, .0063, .0125, 0.0, True)
    h, k = 1.175, math.sqrt(200e6 / 250e3)
    ar = h * .0063 / (.30 * .0125)
    kpg = 1 - ar / (1200 + 300 * ar) * (h / .0063 - 5.70 * k)
    rc = math.sqrt((.0125 * .30 ** 3 / 12 + h / 6 * .0063 ** 3 / 12) / (
        .30 * .0125 + h / 6 * .0063))
    lp, lr = 1.10 * k, math.pi * math.sqrt(200e6 / (.7 * 250e3))
    whole = kpg * p.wx * 250e3
    s = 5.0 / rc
    assert lp < s < lr
    want = whole * (1 - .3 * (s - lp) / (lr - lp)) / 1.1
    got = steel.strong(p, 250e3, 5.0)
    assert got.way == "FLT" and got.mrd == pytest.approx(want, rel=.005)


def test_tubes_bent_and_twisted():
    p = Profile("RHS", "rect_tube", .20, .10, .008, .008, .012, False)
    assert steel.strong(p, 250e3, .10).mrd == pytest.approx(
        p.zx * 250e3 / 1.1, rel=1e-3)
    wt = 2 * .092 * .192 * .008 - 4.5 * (4 - math.pi) * .008 ** 3
    assert steel.torsion(p, 250e3, 3.0) == pytest.approx(
        .60 * wt * 250e3 / 1.1, rel=1e-3)
    # 5.5.2.2: N and M whole, not the eased sum of 5.5.1.2.
    assert steel.twisted(.15 + .80, .10, .30) == pytest.approx(1.11)


def test_an_angle_held_by_one_leg():
    """L 76x6,4 of 2 m: Leq = 72·r + 0,75·L up to L/r = 80 (5.3.5.4)."""
    p = Profile("L", "angle", .0762, .0762, .00635, .00635, .0, False)
    long = 1.80
    assert long / p.rx <= 80
    same = 72 * p.rx + .75 * long
    ne = math.pi ** 2 * 200e6 * p.ix / same ** 2
    s = math.sqrt(p.a * 250e3 / ne)
    got = steel.compression(p, 250e3, long, long, long, by_leg=True)
    assert got.nrd == pytest.approx(.658 ** (s * s) * p.a * 250e3 / 1.1,
                                    rel=.01)


def test_forces_put_on_a_column():
    """HP250x62 of 250 MPa (5.7.2 to 5.7.6), half of it at its end."""
    p = Profile("HP250x62", "i", .246, .256, .0105, .0107, .012, False)
    assert steel.flange_bend(p, 250e3, False) == pytest.approx(
        6.25 * .0107 ** 2 * 250e3 / 1.1)
    assert steel.flange_bend(p, 250e3, True) == pytest.approx(81.3, abs=.1)
    k = .0107 + .012
    assert steel.web_yield(p, 250e3, .01, False) == pytest.approx(
        1.10 * (5 * k + .01) * 250e3 * .0105 / 1.1)
    assert steel.web_yield(p, 250e3, .01, True) == pytest.approx(
        1.10 * (2.5 * k + .01) * 250e3 * .0105 / 1.1)
    assert steel.web_buckle(p, 250e3, True) == pytest.approx(
        steel.web_buckle(p, 250e3, False) / 2)
    assert steel.web_crush(p, 250e3, .01, True) < .55 * steel.web_crush(
        p, 250e3, .01, False)
    # 5.7.5.2 b: h/tw over l/bf; past 1,70 it cannot happen.
    assert steel.web_sways(W310, 1.0, False) == math.inf
    k = W310.web / W310.tw / (8.0 / W310.b)
    assert k < 1.70
    assert steel.web_sways(W310, 8.0, False) == pytest.approx(
        32 * 200e6 * W310.tw ** 3 * W310.tf / W310.web ** 2 / 1.1 * .37
        * k ** 3)


def test_cb_of_a_flange_that_is_free():
    assert steel.free_flange(-100.0, 0.0, 60.0) == pytest.approx(
        3 + 8 / 3 * .6)
    assert steel.free_flange(-100.0, -100.0, 50.0) == pytest.approx(
        3 - 2 / 3 + 8 / 3 * 50 / 200)
    assert steel.free_flange(10.0, 20.0, 60.0) == 2.0
    assert steel.uneven(100, 75, 100, 75) == pytest.approx(1.136, abs=.001)


def test_a_plate_that_bends_under_bolts_with_shear():
    """A325 of 19 mm with 60 % of its pull: a thicker plate when it has shear
    too (6.3.5.2)."""
    ft, fv = js.bolt_tension(.019, 825e3), js.bolt_shear(.019, 825e3)
    pull, shear = .60 * ft, .76 * fv
    less = js.pulled_too(ft, shear, fv)
    assert less == pytest.approx(ft * math.sqrt(1 - .76 ** 2))
    a, b, p, t = .045, .045, .10, .0125
    beta = (a + .0095) / (b - .0095) * (less / pull - 1)
    delta = 1 - .021 / p
    alpha = min(1.0, beta / (1 - beta) / delta) if beta < 1 else 1.0
    want = 4 * (b - .0095) * pull * 1.1 / (p * 450e3 * (
        1 + delta * alpha)) / t ** 2
    assert float(js.prying(pull, less, t, .019, .021, a, b, p,
                           450e3)) == pytest.approx(want, rel=1e-6)
    assert want > float(js.prying(pull, ft, t, .019, .021, a, b, p, 450e3))


BASE = dict(d=.246, bf=.256, tw=.0105, lx=.50, ly=.50, a=.20, a1=.05,
            a2=.20, count=4, inside=False, fy=250e3, fub=400e3, fck=25e3)


@pytest.mark.parametrize("n,m,case", [
    (300, 0, "C1"), (300, 30, "C2"), (100, 45, "C3"), (-80, 0, "T1"),
    (-80, 8, "T2"), (-80, 40, "T3")])
def test_a_base_by_each_case_of_the_code(n, m, case):
    """6.7.2.2, each by hand."""
    crd = .85 * 25e3 / 1.4
    got = js.base(n, m, crd=crd, **BASE)
    assert got["case"] == case and got["ok"]
    fyd, mm, nn = 250e3 / 1.1, (.50 - .95 * .246) / 2, (.50 - .80 * .256) / 2
    rod = lambda ft: math.sqrt(4 * ft / (.75 * math.pi * 400e3 / 1.35))  # noqa: E731
    if case in ("C1", "C2"):
        lc = .50 - 2 * m / n
        sigma = n / lc / .50
        x = 4 * .246 * .256 / (.246 + .256) ** 2 * n / (.25 * crd)
        lam = min(2 * math.sqrt(x) / (1 + math.sqrt(1 - x)), 1)
        most = max(mm, nn, lam * math.sqrt(.246 * .256) / 4)
        assert got["tp"] == pytest.approx(most * math.sqrt(2 * sigma / fyd))
        assert got["used"] == pytest.approx(sigma / crd)
        assert got["vrd"] == pytest.approx(.45 * n / 1.35)
    elif case in ("C3", "T3"):
        # The whole of what the concrete takes, over ℓc.
        push = n * (m / n + .20) if n > 0 else -n * (m / -n - .20)
        lc = .45 - math.sqrt(.45 ** 2 - 2 * push / (crd * .50))
        ft = 2 * (crd * lc * .50 - n) / 4
        assert got["ft"] == pytest.approx(ft)
        assert got["db"] == pytest.approx(rod(ft))
        reach = max(math.sqrt(lc * (2 * mm - lc)), nn) if lc < mm else max(
            mm, nn)
        assert got["tp"] == pytest.approx(max(
            reach * math.sqrt(2 * crd / fyd), math.sqrt(
                2 * 4 * ft * (mm - .05) / (.50 * fyd))), rel=1e-6)
    else:
        ft = 80 / 4 + m / (.20 * 4)
        assert got["ft"] == pytest.approx(ft)
        assert got["tp"] == pytest.approx(math.sqrt(
            2 * 4 * ft * (mm - .05) / (.50 * fyd)))


def test_what_a_composite_column_takes_bent():
    """A square tube full of concrete (M.5.5.3), its axis by hand."""
    tube = Profile("SHS", "rect_tube", .20, .20, .008, .008, .008, False)
    c = mixed.Mixed(tube, "filled", 30e3, 27e6, 250e3)
    fc, fyd = .85 * 30e3 / 1.4, 250e3 / 1.1
    hn = c.ac * fc / (2 * .20 * fc + 4 * .008 * (2 * fyd - fc))
    zc = .184 ** 3 / 4
    want = fyd * (tube.zx - 2 * .008 * hn ** 2) + .5 * fc * (
        zc - .184 * hn ** 2)
    assert c.moment() == pytest.approx(want, rel=.005)


# ---- models -------------------------------------------------------------------------

def _kind(link, category, name):
    row = name.split("x")[0].rstrip("0123456789")
    link.run("profile_import", series=row, designations=[name])
    return link.run("profile_type_create", category=category,
                    profile=name)["id"]


def _frame(beam="W360x51", floors=1, slab=.12):
    """Two bays of 6 m by one."""
    def make(link, level):
        c, v = _kind(link, "column", "HP250x62 (H)"), _kind(link, "beam",
                                                            beam)
        out = {}
        for k in range(1, floors + 1):
            for i in range(3):
                for j in range(2):
                    out[f"c{k}{i}{j}"] = link.run(
                        "column_create", position=(6 * i, 6 * j),
                        level=level[k - 1], height=3, type=c)["id"]
            lines = [(f"h{k}{i}{j}", (6 * i, 6 * j), (6 * i + 6, 6 * j))
                     for i in range(2) for j in range(2)] + [
                (f"v{k}{i}", (6 * i, 0), (6 * i, 6)) for i in range(3)]
            for name, a, b in lines:
                out[name] = link.run("beam_create", start=a, end=b, type=v,
                                     level=level[k], top_offset=0)["id"]
            if slab:
                out[f"s{k}"] = link.run(
                    "floor_create", boundary=((0, 0), (12, 0), (12, 6),
                                              (0, 6)), level=level[k],
                    structural=True, **solid(link, slab))["id"]
        return out
    return House(make, tuple(3 * k for k in range(floors + 1)))


def _floor(beam="W310x38,7", main="W460x60"):
    """Secondary beams of 8 m every 3 m on main ones of 9 m."""
    def make(link, level):
        c = _kind(link, "column", "HP250x62 (H)")
        p, v = _kind(link, "beam", main), _kind(link, "beam", beam)
        out = {}
        for i in range(3):
            for j in range(2):
                out[f"c{i}{j}"] = link.run(
                    "column_create", position=(9 * i, 8 * j), level=level[0],
                    height=3, type=c)["id"]
        for i in range(2):
            for j in range(2):
                out[f"p{i}{j}"] = link.run(
                    "beam_create", start=(9 * i, 8 * j), end=(9 * i + 9,
                                                              8 * j),
                    level=level[1], top_offset=0, type=p)["id"]
        for k in range(7):
            out[f"v{k}"] = link.run(
                "beam_create", start=(3 * k, 0), end=(3 * k, 8),
                level=level[1], top_offset=0, type=v)["id"]
        out["s"] = link.run("floor_create", boundary=(
            (0, 0), (18, 0), (18, 8), (0, 8)), level=level[1],
            structural=True, **solid(link, .12))["id"]
        return out
    return House(make, (0, 3))


def _read(h):
    keep(h)
    whole = calc_design.read(h.scene)
    return whole, {g.of.pieces[0]: g for g in whole.groups
                   if g.kind == "steel"}


def _check(whole, g, name, piece=None):
    return next(c for n, c in whole.look(g).verdict.rows if c.name == name
                and piece in (None, n))


@pytest.fixture(scope="module")
def floor():
    h = _floor()
    return h, *_read(h)


@real
def test_a_beam_goes_by_its_forces_and_its_length(floor):
    h, whole, by = floor
    g = by[h.ids["v1"]]
    bent = _check(whole, g, "Bent, strong axis")
    m = g.of
    # Loaded evenly, on its top flange, between two ends that turn.
    want = steel.strong(m.parts[0].profile, 250e3, 8.0, 1.14 / 1.4)
    assert bent.value == pytest.approx(want.mrd, rel=.03)
    assert "Lb = 8" in bent.how and want.way == "FLT"
    sag = _check(whole, g, "Goes down, all of it")
    assert sag.limit == pytest.approx(8.0 / 350) and sag.result == PASS


@real
def test_the_floor_moves_by_annex_i(floor):
    """The secondary beam over the columns: only its own way to move."""
    h, whole, by = floor
    bay = by[h.ids["v3"]].of.bays[0]
    f = bay.floors[0]
    assert (len(bay.floors), bay.under) == (1, ())
    assert (f.lb, f.b) == pytest.approx((8.0, 3.0), abs=.02)
    load = f.m * 9.81 * f.b / (384 * 200e6)
    sag = load * (5 * 8 ** 4 / f.ib + 3 ** 3 / f.i_s)
    hertz = 18 / math.sqrt(sag * 1000)
    wide = min(2 * 8 * (f.i_s * 3 / f.ib) ** .25, 2 / 3 * 18)
    a = .55 * .75 * math.exp(-.35 * hertz) / (2 * .5 * f.m * 8 * wide * .02)
    assert f.walked() == pytest.approx((hertz, a), rel=1e-3)
    assert _check(whole, by[h.ids["v3"]], calc_walk.NAME).limit == .05
    # Those on the main beams go with them.
    assert set(by[h.ids["v1"]].of.bays[0].under) == {h.ids["p00"],
                                                     h.ids["p01"]}


def test_what_is_out_of_annex_i_is_not_called_right():
    f = mixed.Floor(.35, 14.0, 3.0, 1.2e-4, 2.7e-5, bays=(4, 1))
    slow = calc_walk.check(calc_walk.Bay(1, [f], (), .05))
    assert slow.result == UNVERIFIED and slow.value < 3
    f = mixed.Floor(.35, 3.0, 2.0, 1.2e-4, 2.7e-5, bays=(1, 1))
    fast = calc_walk.check(calc_walk.Bay(1, [f], (), .05))
    assert fast.result == UNVERIFIED and "9 Hz" in fast.note
    assert isinstance(calc_walk.rule("home.gym"), str)
    assert calc_walk.rule("roof.upkeep") is None


@real
def test_the_slab_on_beams_that_give_sags_by_itself(floor):
    """Between a stiff beam and one that goes down 14 mm, the slab of 3 m has
    its own sag alone, not theirs."""
    h, whole, _by = floor
    g = next(g for g in whole.groups if g.kind == "slabs")
    field = g.of.fields[0]
    assert 0 < 1000 * float(field.service["quasi"][0].max()) < 2.5


@real
def test_the_lightest_profile_that_passes(floor):
    h, whole, by = floor
    members = [g.of for g in by.values()]
    pieces = {h.ids[f"v{k}"] for k in range(7)}
    link = whole.link if hasattr(whole, "link") else h.link
    assert not calc_lightest.steadies(link, "W310x38,7", pieces, members)
    got = calc_lightest.lightest(link, "W310x38,7", pieces, members,
                                 walk=False)
    rows = calc_lightest.series_of(link, "W310x38,7")[1]
    names = list(rows)

    def fails(name) -> bool:
        return any(calc_lightest.used(calc_lightest.checks(
            calc_lightest._with(m, set(m.pieces), rows[name])), pieces,
            False)[2] for m in members if set(m.pieces) <= pieces)
    assert not fails(got)
    assert all(fails(n) for n in names[:names.index(got)])
    # And in the model its type changes, in one step.
    h.run(presize.apply([presize.Size("steel", "V", tuple(pieces), (1.0,), (
        2.0,), "", False, ("W310x38,7", got))]))
    kind = h.link.project["elements"][str(h.ids["v1"])]["type"]
    assert h.link.query("type_get", type=kind)["params"]["profile"] == got
    h.history.undo()


@real
def test_joints_and_bases_take_the_forces():
    h = _frame()
    blow(h)
    h.run(calc_wind.keep(h.scene, "sway", tilt=True))
    ids = h.ids
    columns = [n for k, n in ids.items() if k[0] == "c"]
    h.run(form_code.make_footing("pad", {
        **form_code.FOOTINGS["pad"].sizes, "width": 1.5, "length": 1.5,
        "thickness": .6}, columns))
    kind = h.link.next["foundation:Pad"]
    h.run(bim_link.BimCommand(lambda link, _s: link.run(
        "footings_under_columns", columns=columns, type=kind)))
    h.run(steel_code.Connect("base_fixed", columns))
    h.run(steel_code.Connect("shear_tab", [
        n for k, n in ids.items() if k[0] in "hv"]))
    whole, by = _read(h)
    stiff = calc_joints.stiff_ends(whole)
    assert stiff and {j.end for j in stiff} <= {"start", "end"}
    assert _check(whole, by[ids["h100"]], calc_joints.FREE).result == FAIL
    # Free to turn, the tabs take the shear alone.
    h.run(calc_joints.freed(h.scene, calc_joints.loose(whole)))
    whole, by = _read(h)
    assert not calc_joints.stiff_ends(whole)
    verdict = whole.look(by[ids["h100"]]).verdict
    joint, checks = verdict.joints[0]
    assert joint.kind == "shear_tab" and all(
        c.result == PASS for c in checks)
    bolts = next(c for c in checks if c.name == "Bolts")
    assert bolts.limit >= 0 and bolts.clause.startswith("NBR 8800, 6.3.3")
    sway = h.scene.calc_results.summary["sway"]["steel"]
    assert sway["class"] in ("small", "medium", "large")
    # Every joint told to the drawings; the text of the report whole.
    said = calc_joints.found_of(whole)
    assert len(said) == 6 + 14 and any(j["passes"] for j in said)
    base = whole.look(by[ids["c100"]]).verdict.joints[0]
    assert base[0].end == "base" and any(
        c.name == "Thickness of the base plate" for c in base[1])
    text = calc_memo.of(whole, by[ids["h100"]])
    assert "W360x51" in text and "NBR 8800, 5.4.2" in text
    s, answer, _late = calc_run.answer_of(h.scene)
    rows = calc_report.amounts(whole)
    kilos = sum(r["profile"] for r in rows if r["kind"] == "steel")
    assert kilos == pytest.approx(sum(g.of.kg for g in by.values()))
    assert "NBR 8800:2024" in calc_report.report(whole, s, answer)


@real
def test_a_column_within_concrete_is_read_as_one():
    h = _frame(slab=False)
    c = calc_criteria.of(h.scene)
    piece = h.ids["c100"]
    cased = {"kind": "cased", "fck": 30, "box": [.40, .40], "bars": 4,
             "d": .016}
    h.run(calc_criteria.keep(h.scene, calc_criteria.with_piece(
        c, "column", piece, mixed=cased)))
    whole, by = _read(h)
    m = by[piece].of
    part = m.parts[0].mixed
    assert part.fck == pytest.approx(30 * MPA)
    pressed = _check(whole, by[piece], "Pressed")
    alone = steel.compression(m.parts[0].profile, 250e3, 3, 3, 3).nrd
    assert pressed.value > 1.8 * alone and "λ0,m" in pressed.how
    with pytest.raises(calc_criteria.Refused):
        calc_criteria.with_piece(c, "column", piece, mixed={
            **cased, "fck": 70})


@real
def test_a_slab_on_a_deck_is_held_by_its_sheet():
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

    def rows():
        whole, _by = _read(h)
        g = next(g for g in whole.groups if g.kind == "slabs")
        return {c.name: c for c in whole.look(g).all}
    got = rows()
    slides = "Sheet that slides under the concrete"
    assert got["Bent, with its deck"].result == PASS
    assert got[slides].result == UNVERIFIED, "its maker said nothing"
    assert got["Shear of the slab"].value < 200
    deck = {**calc_criteria.of(h.scene)["metal"]["deck"], "m": 150.0,
            "k": .03}
    h.run(calc_criteria.keep(h.scene, calc_criteria.changed(
        calc_criteria.of(h.scene), metal={"deck": deck})[0]))
    assert rows()[slides].result == PASS


@real
def test_the_adjustment_finds_lighter_profiles():
    h = _frame("W530x82", slab=False)
    keep(h)
    search = calc_adjust.Adjusting(*calc_adjust.copied(h.scene),
                                   kinds=("steel",))
    search.run()
    last = None
    while not search.events.empty():
        last = search.events.get()
    assert last[0] == "done", last
    found = last[1]
    assert found.after["profile"] < .6 * found.before["profile"]
    assert not found.short and all(
        z.kind == "steel" and z.text[0] != z.text[1] for z in found.sizes)
    prices = {"steel": 8.0, "concrete": 600.0, "formwork": 90.0}
    assert calc_adjust.money(found.after, prices, .1) is None
    assert calc_adjust.money(found.after, {**prices, "profile": 14.0}, .1) > 0
    assert calc_adjust.money({"concrete": 2, "lean": 1, "formwork": 0,
                              "steel": 100}, prices, .1) == pytest.approx(
                                  3 * 600 + 110 * 8)


# ---- what the review found -----------------------------------------------------------

def _two(make):
    """Four columns, 8 by 5 m, with the beams ``make`` draws."""
    def all_(link, level):
        c, v = _kind(link, "column", "HP250x62 (H)"), _kind(
            link, "beam", "W360x51")
        for x in (0, 8):
            for y in (0, 5):
                link.run("column_create", position=(x, y), level=level[0],
                         height=3, type=c)

        def beam(a, b):
            return link.run("beam_create", start=a, end=b, type=v,
                            level=level[1], top_offset=0)["id"]
        out = {"y0": beam((0, 0), (0, 5)), "y8": beam((8, 0), (8, 5)),
               **make(beam)}
        out["link"] = link
        out["level"] = level[1]
        return out
    return House(all_, (0, 3))


def _length(whole, g) -> str:
    return _check(whole, g, "Bent, strong axis").how


@real
def test_a_splice_holds_nothing_sideways():
    whole_, cut = (_two(lambda beam, parts=parts: {
        "a": [beam(p, q) for p, q in zip(parts, parts[1:])][0], "b": beam(
            (0, 5), (8, 5))}) for parts in (((0, 0), (8, 0)), (
                (0, 0), (4, 0), (8, 0))))
    got = []
    for h in (whole_, cut):
        whole, by = _read(h)
        g = by[h.ids["a"]]
        assert "Lb = 8.00 m" in _length(whole, g)
        got.append(_check(whole, g, "Bent, strong axis").value)
    assert got[0] == pytest.approx(got[1], rel=.02)


@real
def test_what_reaches_no_bracing_holds_nothing():
    """Two beams tied by a third that nothing holds; a slab in the plane, or a
    brace to a column, does."""
    def tied(beam):
        return {"a": beam((0, 0), (8, 0)), "b": beam((0, 5), (8, 5)),
                "t": beam((4, 0), (4, 5))}
    h = _two(tied)
    whole, by = _read(h)
    c = _check(whole, by[h.ids["a"]], "Bent, strong axis")
    assert "Lb = 8.00 m" in c.how and c.note
    h = _two(lambda beam: {**tied(beam), "d": beam((4, 0), (8, 5))})
    whole, by = _read(h)
    assert "Lb = 4.00 m" in _length(whole, by[h.ids["a"]])


@real
def test_a_slab_holds_the_beam_only_when_it_is_fixed_to_it():
    h = _frame()
    whole, by = _read(h)
    c = _check(whole, by[h.ids["h100"]], "Bent, strong axis")
    assert "Lb = " in c.how and c.note
    h.run(calc_criteria.keep(h.scene, calc_criteria.changed(
        calc_criteria.of(h.scene), metal={"slab_holds": True})[0]))
    whole, by = _read(h)
    fixed = _check(whole, by[h.ids["h100"]], "Bent, strong axis")
    assert fixed.value > c.value and not fixed.note


def _joint(kind, params, side=None, **forces):
    one = {k: np.array([float(forces.get(k, 0.0))]) for k in "nvwm"}
    return calc_joints.Joint(
        1, "CN1", kind, params, {"steel": "A36", "bolts": "ASTM A325",
                                 "electrode": "E70XX"}, {}, 1,
        Profile("W360x51", "i", .355, .171, .0072, .0116, .010, False),
        250e3, 400e3, one["n"], one["v"], one["w"], one["m"], one["n"] * 0,
        ["N1"], side)


def test_a_beam_fixed_to_the_top_of_a_column():
    """Its flange there takes half of what it does lower down (5.7.2.3)."""
    column = Profile("HP250x62", "i", .246, .256, .0105, .0107, .012, False)
    params = {"stiffener": 0.0, "thickness": .016}
    got = []
    for end in (0.0, 3.0):
        side = calc_joints.Side(2, column, 250e3, 400e3, True, True, end=end)
        tell = calc_joints._Tell(_joint("end_rigid", params, side, m=20))
        calc_joints._column_side(tell.j, tell)
        got.append(tell.rows["Flange of the column bent"])
    assert got[0].value == pytest.approx(81.3, abs=.1)
    assert got[1].value == pytest.approx(162.6, abs=.1)
    assert got[0].limit == pytest.approx(20 / (.355 - .0116), rel=1e-3)


def test_a_splice_is_bent_whole_at_its_holes():
    params = {"bolt_diameter": .022, "thickness": .008, "rows": 3,
              "spacing": .075, "edge": .04, "hole": .0235, "clearance": .01,
              "flange_thickness": .0125, "flange_rows": 3, "flange_width":
              0.0, "gauge": .09}
    j = _joint("beam_splice", params, v=50, m=100)
    j.fy, j.fu = 345e3, 450e3
    tell = calc_joints._Tell(j)
    calc_joints._splice(j, tell, (250e3, 400e3), (825e3, True))
    c = tell.rows["Beam bent at the holes"]
    assert c.limit == pytest.approx(100.0)
    net = (.171 - 2 * .0255) / .171
    assert c.value == pytest.approx(450e3 * net * j.profile.wx / 1.1,
                                    rel=1e-3)


def test_a_wall_on_a_deck_counts_where_it_stands():
    """A load in the middle of a span bends it twice as much as spread."""
    field = calc_slabs.Field.__new__(calc_slabs.Field)
    x = np.linspace(0, 2.5, 51)
    p, wide = 20.0, .4                    # kN and the width of the strip
    spread = np.array([p / 2 * x - p / 2.5 * x ** 2 / 2])
    point = np.array([np.where(x <= 1.25, p / 2 * x, p / 2 * (2.5 - x))])
    shears = np.array([p / 2 - p / 2.5 * x]), np.array([np.where(
        x < 1.25, p / 2, -p / 2)])
    field.deck = mixed.Deck(.075, .065, .274, .119, .155, .0008, 25e3)
    field.uses, field.more = (), 1.0
    field.concrete = calc_criteria.Criteria().concrete("slab")
    got = []
    for m, v in zip((spread, point), shears):
        field.joists = [calc_slabs.Joist((0, 0), (2.5, 0), wide, x, m, v, {},
                                         m)]
        got.append({c.name: c for c in calc_slabs.decked(field)}[
            "Bent, with its deck"].limit)
    assert got == pytest.approx([p * 2.5 / 8 / wide, p * 2.5 / 4 / wide],
                                rel=.01)


@real
def test_no_profile_the_code_has_no_rule_for_is_proposed():
    """A diagonal of 7,1 m: its angle has to be verified, and no more slender
    than 200."""
    def make(link, level):
        c, v = _kind(link, "column", "HP250x62 (H)"), _kind(
            link, "beam", "W360x51")
        link.run("profile_import", series="L-LAM", designations=["L 76x6,4"])
        a = link.run("profile_type_create", category="beam",
                     profile="L 76x6,4")["id"]
        for x in (0, 6):
            for y in (0, 5):
                link.run("column_create", position=(x, y), level=level[0],
                         height=4, type=c)
        for p, q in (((0, 0), (6, 0)), ((0, 5), (6, 5)), ((0, 0), (0, 5)), (
                (6, 0), (6, 5))):
            link.run("beam_create", start=p, end=q, type=v, level=level[1],
                     top_offset=0)
        return {f"d{y}": link.run("brace_create", start=[0, y, 0], end=[
            6, y, 3.8], type=a, level=level[0])["id"] for y in (0, 5)}
    h = House(make, (0, 4))
    blow(h)
    h.run(calc_criteria.keep(h.scene, calc_criteria.changed(
        calc_criteria.of(h.scene), steel="A572 Gr 50")[0]))
    whole, by = _read(h)
    pieces = {h.ids["d0"], h.ids["d5"]}
    members = [g.of for g in by.values()]
    got = calc_lightest.lightest(h.link, "L 76x6,4", pieces, members)
    h.run(presize.apply([presize.Size("steel", "d", tuple(pieces), (1.0,), (
        2.0,), "", False, ("L 76x6,4", got))]))
    whole, by = _read(h)
    rows = {c.name: c for _n, c in whole.look(by[h.ids["d0"]]).verdict.rows}
    assert rows["Pressed"].result == rows["Slenderness"].result == PASS


@real
def test_a_locked_bar_keeps_its_profile():
    h = _frame("W530x82", slab=False)
    keep(h)
    mine = tuple(h.ids[k] for k in h.ids if k[0] == "h")
    h.run(calc_design.lock(h.scene, mine, True))
    whole, _by = _read(h)
    whole.link, s = h.link, h.now()
    pieces = {n for c in calc_adjust.cases_of(whole, s, whole.locked)
              if c.kind == "steel" for n in c.pieces}
    assert pieces and not pieces & set(mine)


@real
def test_the_window_proposes_and_waits():
    h = _frame("W530x82", slab=False)
    keep(h)
    window = _Views(h.scene, h.history)
    d = steel_bar_dialogs.SteelBarDialog(window)
    kind = h.link.project["elements"][str(h.ids["h100"])]["type"]
    d.go(next(g.key for g in d._groups() if h.ids["h100"] in g.pieces))
    d._lighter(d.whole.of_piece(h.ids["h100"]))
    d.refresh()

    def now():
        return h.link.project["elements"][str(h.ids["h100"])]["type"]
    assert d._new and now() == kind, "nothing changes till it is taken"
    d._take()
    assert now() != kind


@pytest.mark.parametrize("ratio,kind", [(1.05, "small"), (1.25, "medium"), (
    1.60, "large")])
def test_the_class_of_a_structure_that_moves(ratio, kind):
    assert calc_sway.moves(ratio) == kind


@real
def test_a_truss_and_what_stands_on_a_beam_hold_nothing_sideways():
    def truss(link, level):
        for x in (0, 8):
            link.run("column_create", position=(x, 0), level=level[0],
                     height=4)
        link.run("truss_create", start=(0, 0), end=(8, 0), level=level[0],
                 bottom_offset=3.0, height=1.0, pattern="pratt")
        return {}
    whole, by = _read(House(truss, (0, 3)))
    chords = [g.of for g in by.values() if g.of.long > 7]
    assert chords and all(len(m.weak) == 2 for m in chords)
    webs = [g.of for g in by.values() if g.of.kind == "bar"
            and g.of.long < 3]
    assert webs and all(len(m.weak) == 2 for m in webs)

    def planted(link, level):
        c, v = _kind(link, "column", "HP250x62 (H)"), _kind(
            link, "beam", "W360x51")
        for x in (0, 8):
            for y in (0, 5):
                link.run("column_create", position=(x, y), level=level[0],
                         height=3, type=c)

        def beam(a, b, k=1):
            return link.run("beam_create", start=a, end=b, type=v,
                            level=level[k], top_offset=0)["id"]
        for x in (0, 8):
            beam((x, 0), (x, 5))
        out = {f"b{y}": beam((0, y), (8, y)) for y in (0, 5)}
        for y in (0, 5):
            link.run("column_create", position=(4, y), level=level[1],
                     height=3, type=c)
        beam((4, 0), (4, 5), 2)
        return out
    h = House(planted, (0, 3, 6))
    whole, by = _read(h)
    g = by[h.ids["b0"]]
    assert "Lb = 8.00 m" in _check(whole, g, "Bent, strong axis").how
    c = _check(whole, g, "Web sways under a column")
    p = g.of.parts[0].profile
    assert c.value == pytest.approx(steel.web_sways(p, 8.0, False), rel=.01)


@real
def test_the_cb_of_a_lift_is_of_its_own_moments():
    """Two lifts of other profiles: what the one over it is bent with at the
    node is not of the one under it."""
    def make(link, level):
        low = _kind(link, "column", "HP200x53 (H)")
        high = _kind(link, "column", "HP310x125 (H)")
        v, out = _kind(link, "beam", "W360x51"), {}
        for x in (0, 6):
            for y in (0, 5):
                for k, kind in enumerate((low, high)):
                    out[f"c{x}{y}{k}"] = link.run(
                        "column_create", position=(x, y), level=level[k],
                        height=3, type=kind)["id"]
        for k in (1, 2):
            for a, b in (((0, 0), (6, 0)), ((0, 5), (6, 5)), ((0, 0), (
                    0, 5)), ((6, 0), (6, 5))):
                link.run("beam_create", start=a, end=b, type=v,
                         level=level[k], top_offset=0)
        return out
    h = House(make, (0, 3, 6))
    blow(h)
    whole, by = _read(h)
    g = next(g for g in by.values() if h.ids["c000"] in g.of.pieces)
    m = g.of
    here = calc_steel._within(m, 0.0, 3.0)
    rows = m.answer.combos("ultimate", True, True)[1]
    own = np.abs(rows @ m.of.v[:, here, 4])
    _takes, cb, _way = calc_steel._bending(
        m, m.parts[0].profile, 250e3, 0.0, 3.0, True, np.tensordot(
            rows, m.of.v[:, :, :6], 1))
    k = int(own.max(1).argmax())
    x = m.of.x[here].astype(float)
    signed = (rows @ m.of.v[:, here, 4])[k]
    at = [abs(float(np.interp(v, x, signed))) for v in (.75, 1.5, 2.25)]
    # The wind along it pushes on a flange.
    assert cb[k] == pytest.approx(steel.uneven(own[k].max(), *at)
                                  * steel.ON_TOP, rel=.02)


@real
def test_an_overhang_has_a_cb_of_one():
    h = _two(lambda beam: {"a": beam((0, 0), (8, 0)), "b": beam(
        (0, 5), (8, 5)), "tip": beam((8, 0), (11, 0))})
    whole, by = _read(h)
    g = next(g for g in by.values() if h.ids["tip"] in g.of.pieces)
    how = _check(whole, g, "Bent, strong axis", h.ids["tip"]).how
    assert "Lb = 3.00 m" in how and "Cb = 1.00" in how


@real
def test_a_structure_that_moves_is_worked_out_softer():
    """Columns that bend about their weak axis with a heavy floor: over 1,10
    it goes with 80 % of its stiffness (4.10.7.1.2)."""
    def make(link, level):
        c, v = _kind(link, "column", "HP200x53 (H)"), _kind(
            link, "beam", "W360x51")
        for x in (0, 6):
            for y in (0, 6):
                link.run("column_create", position=(x, y), level=level[0],
                         height=6, type=c)
        for a, b in (((0, 0), (6, 0)), ((0, 6), (6, 6)), ((0, 0), (0, 6)), (
                (6, 0), (6, 6))):
            link.run("beam_create", start=a, end=b, type=v, level=level[1],
                     top_offset=0)
        link.run("floor_create", boundary=((0, 0), (6, 0), (6, 6), (0, 6)),
                 level=level[1], structural=True, **solid(link, .25))
        return {}
    h = House(make, (0, 6))
    blow(h)
    h.run(calc_wind.keep(h.scene, "sway", tilt=True))
    whole, by = _read(h)
    got = h.scene.calc_results.summary["sway"]["steel"]
    assert got["class"] == calc_sway.moves(got["ratio"]) != "small", got
    assert got["stiff"] == .80 and all(g.of.stiff == .80
                                       for g in by.values())


def test_an_end_plate_by_hand():
    """Two bolts of 19 mm in A325, threads in the shear plane; 6.3.3.2 and
    6.3.3.1."""
    area = math.pi * .019 ** 2 / 4
    params = {"bolt_diameter": .019, "thickness": .016, "width": .20,
              "hole": .0205, "pitch": .045, "edge": .04, "extend_top": .09,
              "weld": 0.0, "gauge": .10}
    j = _joint("end_rigid_both", params, v=90, m=60)
    tell = calc_joints._Tell(j)
    calc_joints._thick_plate(j, tell, (250e3, 400e3), (825e3, True), 485e3,
                             np.array([90.0]))
    high = .355 - .0116
    c = tell.rows["Bolts pulled"]
    assert c.limit == pytest.approx(60 / high / 4)
    assert c.value == pytest.approx(.75 * area * 825e3 / 1.35)
    both = tell.rows["Bolts pulled and sheared"]
    cut = js.bolt_shear(.019, 825e3, True)
    assert cut == pytest.approx(.45 * area * 825e3 / 1.35, rel=.01)
    assert both.value == pytest.approx((c.limit / c.value) ** 2 + (
        90 / 4 / cut) ** 2)


def test_two_angles_on_a_web_by_hand():
    """Three bolts 75 mm apart, 45 mm off the support, with 100 kN: each has
    33,3 down and the far ones 30 across."""
    params = {"bolt_diameter": .019, "thickness": .0063, "rows": 3,
              "spacing": .075, "edge": .035, "hole": .0205, "gauge": .045,
              "leg": .0762, "clearance": .01}
    j = _joint("clip", params, v=100)
    tell = calc_joints._Tell(j)
    calc_joints._angles(j, tell, (250e3, 400e3), (825e3, True), 485e3,
                        np.array([100.0]))
    far = math.hypot(100 / 3, 100 * .045 * .075 / (2 * .075 ** 2))
    c = tell.rows["Bolts on the beam"]
    assert c.limit == pytest.approx(far) == pytest.approx(44.85, abs=.01)
    assert c.value == pytest.approx(2 * js.bolt_shear(.019, 825e3, True))
    high = .22
    assert tell.rows["Angles in shear"].value == pytest.approx(min(
        .60 * high * .0063 * 250e3 / 1.1,
        .60 * (high - 3 * .0225) * .0063 * 400e3 / 1.35))


def test_a_tube_slotted_on_its_plate():
    """Figure 6: 150 x 50 with the plate along the 150: ec 21,9 mm less half
    of the plate."""
    params = {"thickness": .0125, "length": .12, "weld": .006,
              "clearance": .01, "hole": 0.0}
    j = _joint("gusset", params, n=200)
    j.profile = Profile("RHS", "rect_tube", .150, .050, .0063, .0063, .009,
                        False)
    tell = calc_joints._Tell(j)
    calc_joints._gusset(j, tell, (250e3, 400e3), (825e3, True), 485e3)
    ec = (.05 ** 2 + 2 * .05 * .15) / (4 * .20) - .0125 / 2
    net = j.profile.a - 2 * .0145 * .0063
    assert tell.rows["Net section of the brace"].value == pytest.approx(
        net * (1 + (ec / .12) ** 3.2) ** -10 * 400e3 / 1.35, rel=1e-3)
    assert tell.rows["Tube on the plate"].result == UNVERIFIED


def test_each_lift_has_its_own_length_for_buckling():
    """Two pieces of 3 m: what is said of the second is of it alone."""
    from types import SimpleNamespace
    m = SimpleNamespace(ends={7: (0.0, 3.0, 1, 2), 8: (3.0, 6.0, 2, 3)},
                        betas={8: (2.0, None)})
    assert calc_steel.Member.beta(m, 1.5) == (None, None)
    assert calc_steel.Member.beta(m, 4.5) == (2.0, None)


@pytest.mark.parametrize("words, fy, fu", [
    ("ASTM A572 Gr 42", 290, 415), ("ASTM A572 Gr.50", 345, 450), (
        "A572 Grau 55", 380, 485), ("ASTM A572", 290, 415), (
            "ASTM A588", 345, 480), ("ASTM A36", 250, 400)])
def test_a_plate_is_of_the_steel_written_on_it(words, fy, fu):
    """NBR 8800:2024, Table A.2; with no grade said, the least of A572."""
    from core import joint_strength
    assert joint_strength.plate_steel(words) == (fy * 1000, fu * 1000)
