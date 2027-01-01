# SPDX-License-Identifier: GPL-3.0-or-later
"""What the storeys tied to a typical one have in common: bars worked out once
for the forces of them all, drawn once (core/typical.py, calc_sheets.py); the
bars of the model in 3D and how much steel they are (core/bar_rods.py,
piece_look.py, bar_takeoff.py)."""
from __future__ import annotations

from collections import defaultdict

import numpy as np
import pytest
from shapely.geometry import box

from core import (bar_rods, bar_takeoff, bim_link, calc_criteria,
                  calc_design, calc_loads, calc_model, calc_sheets, drafting,
                  footing_strength, form_code, nbr6118, piece_look, storeys)
from core.style import BUILTIN_STYLES, Style
from tests.test_calc_model import ROOM, House, room, solid, solved
from tests.test_calc_run import keep
from tests.test_calc_sheets import armed, kilos
from tests.test_steel_code import real

pytestmark = [real, solved]


@pytest.fixture(scope="module")
def tower():
    """Three storeys, the second and the third tied to the first; the use of
    the second is heavier."""
    h = House(lambda link, level: room(link, level, **solid(link, .17)),
              (0, 3, 6, 9))
    for k in (1, 2):
        h.run(bim_link.BimCommand(lambda link, _s, k=k: [link.run(
            "column_create", position=p, level=link.level_ids[f"n{k}"],
            height=3) for p in ROOM]))
    h.run(storeys.tie("n1", ["n2", "n3"], ("beams", "slabs")))
    h.run(calc_loads.keep(h.scene, "storeys", "n2", use="home.living",
                          finish=3.0))
    return h, *armed(h)


def test_tied_pieces_have_the_bars_of_the_worst_of_them(tower):
    _h, whole, _s, _a = tower
    some = [g for g in whole.groups if g.kind in ("beams", "slabs")]
    firsts = [g for g in some if whole.same(g)[0] is g]
    assert len(firsts) * 3 == len(some) == 15
    for g in firsts:
        same = whole.same(g)
        assert len(same) == 3
        bars = [sorted((r.grade, round(r.diameter, 4), len(r.bars), round(
            r.weight, 1)) for n in o.pieces for r in whole.sets[n])
            for o in same]
        assert bars[0] == bars[1] == bars[2]
        assert not [c.name for o in same for c in whole.look(o).all
                    if c.result == "fail" and "cm²" in c.unit]


def test_a_typical_storey_is_drawn_once_with_the_steel_of_all(tower):
    _h, whole, s, _a = tower
    rows = calc_sheets.drawings(whole, s, ("forms", "beams", "slabs"), "A1")
    by = defaultdict(list)
    for kind, _f, d in rows:
        by[kind].append(d)
    assert len(by["forms"]) == 1 and "3" in by["forms"][0].title
    assert len({d.key[1] for d in by["beams"]}) == 4
    items = [calc_sheets.item_of(whole, d) for _k, _f, d in rows]
    assert calc_sheets.weight(items) == pytest.approx(
        kilos(whole, "beams", "slabs"), rel=.01)
    on = {n for d in by["beams"] for n in d.pieces}
    assert on == {n for g in whole.groups if g.kind == "beams"
                  for n in g.pieces}
    # In the cuts those of the other storeys have the names drawn.
    names = {g.name for g in whole.groups if g.kind == "beams"
             and whole.same(g)[0] is g}
    cuts = [d for _k, _f, d in calc_sheets.drawings(whole, s, ("cuts",),
                                                    "A1")]
    said = {m[3] for d in cuts for m in d.marks if m[0] == "text"
            and m[3].startswith("V")}
    assert said and said <= names


def test_a_sheet_has_the_margins_and_the_title_block_of_the_code(tower):
    """NBR 16752:2020: 20 mm at the left and 10 at the others; 180 mm."""
    _h, whole, s, _a = tower
    rows = calc_sheets.drawings(whole, s, ("forms",), "A1")
    sheet, = calc_sheets.laid(rows, "A1", whole)
    assert sheet.sides_mm() == (20, 10, 10, 10)
    c = sheet.cajetin
    assert c.w_mm == 180 and c.x_mm + c.w_mm == pytest.approx(841 - 10)
    assert not calc_sheets.over_the_paper([sheet])


def test_the_steel_of_the_takeoff_is_that_of_the_model(tower):
    h, whole, _s, _a = tower
    rows = bar_takeoff.rows(h.scene)
    want = kilos(whole, "beams", "slabs", "columns")
    assert sum(r.kg for r in rows) == pytest.approx(want)
    by = bar_takeoff.added(rows, "kind")
    assert by[("beam",)] == pytest.approx(kilos(whole, "beams"))
    assert {r.storey for r in rows if r.kind == "beam"} == {"N1", "N2", "N3"}
    assert bar_takeoff.csv(h.scene).count("\n") == len(rows) + 1


def test_the_bars_in_3d(tower):
    h, whole, _s, _a = tower
    got = piece_look.bars(h.scene)
    assert piece_look.bars(h.scene) is got, "kept until something changes"
    assert len(got.starts) == len(got.lows) + 1 == len(got.thick) + 1
    assert got.starts[-1] == len(got.rods) and got.rods.shape[1] == \
        bar_rods.WIDE
    thickest = max(r.diameter for rows in whole.sets.values() for r in rows)
    assert got.thick.max() == pytest.approx(thickest, rel=1e-5)
    # Seen from far away they are lines; from near, round.
    far = np.diag([1e-3, 1e-3, 1e-3, 1.0])
    assert not len(bar_rods.near(got, far, 1000))
    wide = np.diag([.05, .05, .05, 1.0])
    assert len(bar_rods.near(got, wide, 9000))


def test_a_stirrup_goes_all_round_and_hooks_into_the_core():
    p = np.array([[[0, 0, 0], [.2, 0, 0], [.2, .4, 0], [0, .4, 0]]], float)
    got = bar_rods.hooked(p, .005, "CA-60", 135.0, .05)[0]
    assert len(got) == 7
    assert (got[[0, -1], :2] > .02).all(), "both tips are inside"
    bent = bar_rods.rounded(p, nbr6118.stirrup_pin("CA-50", .0063), .0063)[0]
    corner = np.linalg.norm(bent - p[0, 1], axis=1).min()
    r = (3 * .0063 + .0063) / 2
    assert corner == pytest.approx(r * (2 ** .5 - 1), rel=.02)


def test_each_sort_of_piece_has_its_colour(tower):
    h, *_more = tower
    kinds = {piece_look.kind_of(h.scene, g) for g in h.scene.groups}
    assert {"column", "beam", "floor"} <= kinds
    colours = {piece_look.paint(h.scene, g)["color"]
               for g in h.scene.groups if piece_look.kind_of(h.scene, g)}
    assert len(colours) == 3
    for name in ("Wireframe", "Reinforcement"):
        style = next(s for s in BUILTIN_STYLES if s.name == name)
        assert style.bars and Style.from_dict(style.to_dict()).bars


def test_an_almost_even_pressure_is_not_a_footing_that_turns_over():
    base = box(-1.2, -1.35, 1.2, 1.35)
    for m in (1e-9, 1e-6, 1e-3, .5):
        got = footing_strength.pressure(base, 1700.0, m, -m)
        assert got is not None and got.most == pytest.approx(
            1700 / base.area, rel=.01)
        assert footing_strength.bending(got, (1.0, 0.0), 0.0)[0] == \
            pytest.approx(850, rel=.01)


def test_the_walls_of_a_tank_hold_its_floor():
    """From column to column they stand on the edges of the slab, and it
    hangs from them."""
    def make(link, level):
        out = room(link, level, beams=False, **solid(link, .15))
        kind = next(t["id"] for t in link.project["types"]
                    if t["name"] == "Concrete wall 20 cm")
        for p in ROOM:
            link.run("column_create", position=p, level=level[1], height=3)
        for a, b in zip(ROOM, [*ROOM[1:], ROOM[0]]):
            link.run("wall_create", start=a, end=b, level=level[1],
                     height=2.0, type=kind)
        return out
    h = House(make, (0, 3, 6))
    _whole, _s, _a = armed(h)
    floor = next(g.of for g in _whole.groups if g.kind == "slabs")
    assert not floor.posts, "no column holds it by itself"
    assert {x.kind for x in floor.holders} == {"beam", "column"}
    assert not _whole.look(next(g for g in _whole.groups
                                if g.kind == "slabs")).verdict.fails


def test_a_waffle_slab_is_solid_round_the_columns_of_its_beams():
    def make(link, level):
        kind = form_code.slab_type(link, "waffle", {
            **form_code.sizes_of("waffle"), "solid_column": .9})
        return room(link, level, ((0, 0), (7, 0), (7, 7), (0, 7)),
                    type=kind)
    h = House(make, (0, 3))
    whole, s, _a = armed(h)
    g = next(g for g in whole.groups if g.kind == "slabs")
    f = g.of.fields[0]
    for j in f.joists:
        at = np.array(j.a) + np.outer(j.x / j.x[-1], np.subtract(j.b, j.a))
        near = (np.abs(at - (0, 0)).max(1) < .9)
        assert j.solid[near].all()
    assert any(not j.solid.all() for j in f.joists)
    names = {c.name for c in whole.look(g).all}
    assert "Shear of the solid part of a waffle slab" in names
    # The holes of its forms are on the plan, as they are in the model.
    d, = (d for _k, _f, d in calc_sheets.drawings(whole, s, ("forms",),
                                                  "A1"))
    words = " ".join(m[3] for m in d.marks if m[0] == "text")
    assert "80" in words and calc_model.now(h.scene) is not None
    assert sum(m[0] == "line" and m[4] and len(m[1]) == 4
               for m in d.marks) > 30


def test_the_first_sheet_has_the_model_and_what_it_is_made_of(tower):
    _h, whole, s, _a = tower
    rows = calc_sheets.drawings(whole, s, ("general", "forms"), "A1")
    first, *_more = calc_sheets.laid(rows, "A1", whole)
    assert [f.style for f in first.frames] == [
        "style:Colours by piece", "style:Reinforcement"]
    table = first.drawings[0]
    words = [m[3] for m in table.marks if m[0] == "text"]
    steel = drafting.num(kilos(whole, "beams", "slabs", "columns"), 0)
    assert steel in words
    _left, _top, right, _bottom = first.sides_mm()
    assert first.cajetin.campos[4][1] == calc_sheets.tr("not to scale")
    for f in first.frames:
        assert f.y_mm + f.h_mm < table.y_mm
        assert f.x_mm + f.w_mm < 841 - right - first.cajetin.w_mm
    assert not calc_sheets.stale(_h.scene, whole)


def test_footings_under_columns_alike_are_one():
    """The same bars for the worst of them, and one drawing for all."""
    h = House(lambda link, level: room(link, level, **solid(link, .17)),
              (0, 3))
    ids = [h.ids[f"c{k}"] for k in range(4)]
    h.run(form_code.make_footing("pad", {
        **form_code.FOOTINGS["pad"].sizes, "width": 1.4, "length": 1.4,
        "thickness": .40}, ids))
    kind = max(t["id"] for t in h.link.types("foundation"))
    h.run(bim_link.BimCommand(lambda link, _s: link.run(
        "footings_under_columns", columns=ids, type=kind)))
    h.run(calc_criteria.keep_values(h.scene, "soil", pressure=200.0))
    keep(h)
    w = calc_design.read(h.scene)
    h.run(calc_design.group(h.scene, w, [
        g for g in w.groups if g.kind == "columns"]))
    whole, s, _a = armed(h)
    feet = [g for g in whole.groups if g.kind == "footings"]
    assert len(feet) == 4
    (only,) = [d for k, _f, d in calc_sheets.drawings(
        whole, s, ("footings",), "A1") if k == "footings"]
    assert set(only.pieces) == {n for g in feet for n in g.pieces}
    assert only.title.count("=") == 3
    item = calc_sheets.item_of(whole, only)
    assert calc_sheets.weight([item]) == pytest.approx(
        kilos(whole, "footings"), rel=.01)
    assert not [c.name for g in feet for c in whole.look(g).all
                if c.result == "fail"]
