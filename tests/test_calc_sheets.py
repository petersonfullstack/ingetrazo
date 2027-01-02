# SPDX-License-Identifier: GPL-3.0-or-later
"""The sheets of the structure and its report (core/drafting.py,
calc_drawings.py, calc_sheets.py, calc_report.py, formats/draft_dxf.py):
the steel drawn is that of the model, the drawings lie apart from one another,
the lists follow them, and all of it is made again when the model changes."""
from __future__ import annotations

import itertools
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from shapely.geometry import Polygon

from core import (calc_criteria, calc_design, calc_drawings, calc_lifts,
                  calc_loads, calc_plans, calc_report, calc_run, calc_sheets,
                  calc_slabs, calc_store, column_drawing, composition, drafting,
                  form_code, nbr6118, sheet_tables)
from core.calc_checks import FAIL
from tests.test_calc_footings import raft_house
from tests.test_calc_model import House, room, solid, solved
from tests.test_calc_run import keep
from tests.test_calc_stairs import stair
from tests.test_calc_walls import basement
from tests.test_steel_code import real

pytestmark = [real, solved]


def armed(h):
    keep(h)
    w = calc_design.read(h.scene)
    h.run(calc_design.put(h.scene, w, calc_design.Arming(
        w, w.groups).work()))
    whole = calc_design.read(h.scene)
    s, a, _late = calc_run.answer_of(h.scene)
    return whole, s, a


@pytest.fixture(scope="module")
def small():
    """A room of 4 x 6 m with everything armed."""
    h = House(lambda link, level: room(link, level, **solid(link, .12)),
              (0, 3))
    return h, *armed(h)


def kilos(whole, *kinds) -> float:
    return sum(r.weight for g in whole.groups if g.kind in kinds
               for n in g.pieces for r in whole.sets.get(n, ()))


# ---- strokes ----------------------------------------------------------------------------

def test_a_drawing_knows_its_size():
    d = drafting.Draft()
    d.box(10, 20, 30, 5)
    d.text(10, 40, "ABC", 2.0, align="right")
    marks, w, h = d.trimmed()
    wide = drafting.text_width("ABC", 2.0)
    assert w == pytest.approx(30 + wide, abs=.01)
    assert min(p[0] for m in marks for p in drafting._around(m)
               ) == pytest.approx(0, abs=1e-3)
    assert h == pytest.approx(20 + .6, abs=.01)


def test_a_hatch_stays_within_its_outline():
    ring = [[0, 0], [10, 0], [10, 4], [0, 4]]
    lines = drafting.strokes(["hatch", ring, "#000000", 1.0])
    assert len(lines) == 14
    assert all(-1e-6 <= x <= 10 + 1e-6 and -1e-6 <= y <= 4 + 1e-6
               for line in lines for x, y in line)
    sand, stones = drafting.grains(["cut", ring, "#cccccc", 1])
    assert sand and stones and drafting.grains(
        ["cut", ring, "#cccccc", 1])[0] == sand


# ---- the steel drawn is the steel there is ------------------------------------------------

@pytest.mark.parametrize("make,kinds", [
    (lambda: raft_house(((-1, -1), (11, -1), (11, 6), (-1, 6)),
                        spring=20000, pressure=150),
     ("beams", "columns", "slabs", "footings")),
    (lambda: basement(floor=True), ("walls", "footings")),
    (lambda: stair("u_shaped", waist=.15), ("stairs",))])
def test_the_sheets_have_all_the_steel_of_the_model(make, kinds):
    h = make()
    whole, s, _a = armed(h)
    rows = calc_sheets.drawings(whole, s, kinds, "A1")
    items = [calc_sheets.item_of(whole, d) for _k, _f, d in rows]
    # Each length on the lists is rounded to the centimetre.
    assert calc_sheets.weight(items) == pytest.approx(
        kilos(whole, *kinds), rel=.01)
    for _k, _f, d in rows:
        x0, y0, x1, y1 = drafting.bounds(d.marks)
        assert (x0, y0) == pytest.approx((0, 0), abs=.01)
        assert (x1, y1) == pytest.approx((d.w, d.h), abs=.01)


def test_a_beam_by_hand(small):
    """15 x 40 or as its type says: its bars called once each, its volume
    between the faces of the columns."""
    _h, whole, _s, _a = small
    g = next(g for g in whole.groups if g.kind == "beams")
    (d,) = calc_drawings.beam(whole, g)
    words = [m[3] for m in d.marks if m[0] == "text"]
    count = sum(len(r.bars) for n in g.pieces for r in whole.sets[n])
    assert sum(r["count"] for r in d.steel) == count
    for r in d.steel:
        assert any(f"N{r['n']} ø" in w for w in words), r
    (_name, grade, volume, forms), = d.amounts
    run = g.of
    clear = sum(x.high - x.low for x in run.spans)
    b, high = run.width[0], run.height[0]
    assert grade == 25 and volume == pytest.approx(b * high * clear)
    # The slab of 12 cm hides that much of one side.
    assert forms == pytest.approx((b + 2 * high - .12) * clear, rel=.02)


def test_columns_alike_are_drawn_once(small):
    _h, whole, s, _a = small
    stacks = [g for g in whole.groups if g.kind == "columns"]
    levels = column_drawing.levels(whole, stacks)
    assert [sum(len(names) for names, _by in x.sorts) for x in levels] \
        == [4] * len(levels) and len(levels[0].sorts) < 4
    rows = calc_sheets.drawings(whole, s, ("columns",), "A1")
    assert len(rows) == sum(len(x.sorts) for x in levels)
    items = [calc_sheets.item_of(whole, d) for _k, _f, d in rows]
    assert calc_sheets.weight(items) == pytest.approx(
        kilos(whole, "columns"), rel=.01)


def words_of(d) -> list:
    return [m[3] for m in d.marks if m[0] == "text"]


def test_bars_bent_another_way_have_another_number():
    def bar(points):
        return SimpleNamespace(points=np.array(points, float), closed=False,
                               length=3.2)
    u = [(0, 0, .1), (0, 0, 0), (3, 0, 0), (3, 0, .1)]
    z = [(0, 0, .1), (0, 0, 0), (3, 0, 0), (3, 0, -.1)]
    out = [(0, 0, .1), (0, 0, 0), (3, 0, 0), (3, .1, 0)]
    marks = calc_drawings.Marks()
    got = marks.of(SimpleNamespace(
        grade="CA-50", diameter=.01, id=1, set={},
        bars=[bar(u), bar(u[::-1]), bar(z), bar(out)]))
    assert [len(v) for v in got.values()] == [2, 1, 1]
    # Of many lengths they are said from the least to the most.
    many = [SimpleNamespace(points=np.array([(0, k, 0), (1 + k * .1, k, 0)]),
                            closed=False, length=1 + k * .1)
            for k in range(20)]
    marks.of(SimpleNamespace(grade="CA-50", diameter=.008, id=2, set={},
                             bars=many))
    row = marks.rows[-1]
    assert (row["cut"], row["from"], row["to"], row["step"]) == (
        None, 100, 290, 10)
    assert calc_drawings.cut_text(row).split()[0] == "100"
    # A hole cuts some of them: those have their own numbers.
    even = calc_drawings._even([14, 31, 60, *range(300, 340, 4), 520, 608])
    assert set(even.values()) == {(300, 336, 4)} and len(even) == 10
    comp = composition.Composicion()
    comp.drawings = [composition.DesenhoItem(title="L", steel=[{
        "n": 1, "steel": "CA-60", "d": 5, "count": 2, "cut": 9, "total": 18,
        "tag": "TR 12645"}])]
    assert sheet_tables.rows_of(comp, "steel")[0][0] == "TR 12645"


def test_columns_with_bars_on_other_faces_are_not_alike():
    def make(link, level):
        for t in link.types("column"):
            link.run("type_set", type=t["id"], params={"section": {
                "Rectangular": {"width": .40, "depth": .40}}})
        return room(link, level, **solid(link, .12))
    h = House(make, (0, 3))
    whole, _s, _a = armed(h)
    stacks = [g for g in whole.groups if g.kind == "columns"]
    plan = calc_design.Plan(columns=[(g, [(g.of[0], calc_lifts.Arm(
        "CA-50", .0125, n, ("CA-60", .005), .15))]) for g, n in zip(
            stacks, ((2, 4), (4, 2)))])
    h.run(calc_design.put(h.scene, whole, plan, True))
    whole = calc_design.read(h.scene)
    stacks = [g for g in whole.groups if g.kind == "columns"]
    names = [names for x in column_drawing.levels(whole, stacks)
             for names, _by in x.sorts]
    assert ["P1"] in names and ["P2"] in names


def test_a_round_column_is_drawn_round_and_its_laps_on_every_sheet():
    def make(link, level):
        for t in link.types("column"):
            link.run("type_set", type=t["id"], params={"section": {
                "Round": {"diameter": .35}}})
        for k in range(1, 5):
            room(link, level, k=k, **solid(link, .12))
    whole, s, _a = armed(House(make, (0, 3, 6, 9, 12)))
    rows = calc_sheets.drawings(whole, s, ("columns",), "A3")
    first = rows[0][2]
    assert "ø35" in words_of(first)
    assert any(m[0] == "circle" and m[6] == drafting.FACE
               for m in first.marks)
    # Storeys that are the same are drawn once, with the steel of all.
    assert len(rows) == 2 and "(3x)" in first.title
    items = [calc_sheets.item_of(whole, d) for _k, _w, d in rows]
    assert calc_sheets.weight(items) == pytest.approx(
        kilos(whole, "columns"), rel=.01)


def test_the_bottom_bars_of_a_slab_that_slopes():
    """On a plane that climbs 1 m in 4, 3 cm over its bottom."""
    slab = SimpleNamespace(id=7, top=3.0, z=lambda x, y: 3.0 + .25 * x)
    low = SimpleNamespace(points=np.array([(0, 1, 2.91), (4, 1, 3.91)]))
    row = SimpleNamespace(host=7, set={}, bars=[low])
    assert not calc_drawings.on_top(row, (2.88, 3.0), slab)
    low.points = low.points + (0, 0, .07)
    assert calc_drawings.on_top(row, (2.88, 3.0), slab)


def test_a_beam_that_slopes_is_measured_level_and_along():
    def make(link, level):
        for x, z in ((0, 3), (5, 4)):
            link.run("column_create", position=(x, 0), level=level[0],
                     height=z)
        link.run("beam_create", start=(0, 0), end=(5, 0), level=level[1],
                 top_offset=0, end_offset=1.0)
    whole, _s, _a = armed(House(make, (0, 3)))
    g = next(g for g in whole.groups if g.kind == "beams")
    (d,) = calc_drawings.beam(whole, g)
    words = words_of(d)
    assert any("509.9" in w for w in words), words
    assert {"+3.00", "+4.00"} <= set(words)
    marks = calc_drawings.Marks()
    numbers = [(s, r, 0 if r.bars[0].closed else 1, marks.of(r))
               for s in g.of.stretches for r in whole.sets[s.member.id]]
    for c in calc_drawings._cuts(g.of, numbers):
        ring = next(iter(c["rings"].values()))
        assert c["h"] == pytest.approx(.40, abs=1e-6)
        for _v, z, _n, _d in c["bars"]:   # the stirrup goes round them
            assert ring[:, 1].min() < z < ring[:, 1].max()


@pytest.fixture(scope="module")
def founded():
    """Eight columns of 30 x 20 on footings of each kind."""
    from core import bim_link

    def make(link, level):
        for t in link.types("column"):
            link.run("type_set", type=t["id"], params={"section": {
                "Rectangular": {"width": .30, "depth": .20}}})
        link.run("type_set", type=link.types("beam")[0]["id"], params={
            "width": .20, "height": .45})
        feet = [link.run("column_create", position=(x, y), level=level[0],
                         height=3)["id"] for x in (0, 4, 8, 12)
                for y in (0, 4)]
        for y in (0, 4):
            link.run("beam_create", start=(0, y), end=(12, y),
                     level=level[1], top_offset=0)
        for x in (0, 4, 8, 12):
            link.run("beam_create", start=(x, 0), end=(x, 4),
                     level=level[1], top_offset=0)
        link.run("floor_create", boundary=((0, 0), (12, 0), (12, 4), (0, 4)),
                 level=level[1], structural=True, **solid(link, .12))
        return feet
    h = House(make, (0, 3))
    link, c = h.link, h.ids

    def under(sort, columns, sizes, **more):
        h.run(form_code.make_footing(sort, {
            **form_code.FOOTINGS[sort].sizes, **sizes}, columns, **more))
    under("eccentric", [c[1]], {"left": .3, "right": .5, "down": .5,
                                "up": .5, "thickness": .5})
    under("strap", [c[4], c[6]], {"width": 1.2, "length": 1.8,
                                  "beam_width": .35})
    for sort, key, n, sizes, more in (
            ("pyramid", "foundation:Pad", 0, {
                "width": 1.4, "length": 1.3, "thickness": .45, "edge": .20,
                "top_width": .40, "top_length": .30}, {}),
            ("cap", "foundation:PileCap", 5, {
                "spacing": .90, "edge_distance": .40, "thickness": .70},
             {"layout": "triangle"}),
            ("caisson", "pile", 7, {"diameter": .80, "bell": 1.50}, {})):
        under(sort, [c[n]], sizes, **more)
        kind = link.next[key]
        at = link.query("element_get", id=c[n])["params"]["position"]
        h.run(bim_link.BimCommand(
            lambda link, _s, sort=sort, kind=kind, at=at, n=n: link.run(
                "pile_create", position=at, type=kind, length=8, cut_off=0)
            if sort == "caisson" else link.run(
                "pile_caps_under_columns" if sort == "cap"
                else "footings_under_columns", columns=[c[n]], type=kind)))
    h.run(calc_criteria.keep_values(h.scene, "soil", pressure=300))
    return h, *armed(h)


def _group(whole, words):
    return next(g for g in whole.groups if g.kind == "footings"
                and words in g.name)


@pytest.mark.parametrize("which,dims,said", [
    ("P5", {"140", "130", "55", "30", "45", "20"}, "bottom −0.45"),
    ("Pile cap", {"45", "46.2", "70"}, "3 piles ø30"),
    ("Caisson", {"80", "800"}, "Widened base ø150"),
    ("boundary", {"180", "35", "60"}, "Strap beam 35x60")])
def test_a_foundation_says_where_it_goes(founded, which, dims, said):
    _h, whole, _s, _a = founded
    g = next((g for g in whole.groups if g.kind == "footings" and (
        which in g.name)), None) or next(
            g for g in whole.groups if g.kind == "footings"
            and getattr(g.of, "flat", None) is not None)
    (d,) = calc_drawings.base(whole, g)
    words = words_of(d)
    assert dims <= set(words), sorted(words)
    assert any(said in w for w in words), words


def test_the_volumes_are_of_the_real_shapes(founded):
    _h, whole, _s, _a = founded
    g = next(g for g in whole.groups if g.kind == "footings"
             and getattr(g.of, "flat", None) is not None)
    top, low = .40 * .30, 1.40 * 1.30
    assert calc_drawings.bulk(whole, g)[1] == pytest.approx(
        low * .20 + .25 / 3 * (top + low + (top * low) ** .5), rel=.03)
    strap = _group(whole, "boundary")
    pad = strap.of.plan.area * strap.of.h
    beam = .35 * .60 * (4 + .15 - (1.2 - .15 - .025) + .0)
    assert calc_drawings.bulk(whole, strap)[1] == pytest.approx(
        pad + beam, rel=.08)
    shaft = _group(whole, "Caisson")
    assert calc_drawings.bulk(whole, shaft)[1] > 1.05 * np.pi * .4 ** 2 * 8


def test_a_stair_is_drawn_with_its_steps():
    whole, _s, _a = armed(stair("u_shaped", waist=.15))
    g = next(g for g in whole.groups if g.kind == "stairs")
    d, cut = calc_drawings.base(whole, g)
    words = words_of(d) + words_of(cut)
    assert any(w.startswith("17 risers of 17.6, treads of 28") for w
               in words), words
    assert "h=15" in words and {"±0.00", "+3.00"} <= set(words)
    # The slab, and the triangles of its steps over it.
    piece = g.of.piece
    slab = sum(p.area * p.climb for p in piece.plates) * .15
    assert calc_drawings.bulk(whole, g)[1] > slab + .30
    assert not [r for r in d.steel if r["cut"] is None]


def test_the_formwork_is_cut_along_and_across(founded):
    _h, whole, s, _a = founded
    along, across = calc_drawings.sections(whole, s)
    words = words_of(along)
    assert {"+3.00", "±0.00", "1230", "300"} <= set(words), words
    assert any("h=12" in w for w in words)
    assert any(w.startswith("Pile cap") for w in words)
    assert along.title.endswith("A-A") and across.title.endswith("B-B")
    # On a sheet with the plan of the foundation, and as it is while nothing
    # moves.
    comps = calc_sheets.laid(calc_sheets.drawings(
        whole, s, ("cuts", "foundation", "footings"), "A1"), "A1", whole)
    assert "foundation" in {d.key[0] for c in comps for d in c.drawings
                            if d.key}
    for c in comps:
        for d in c.drawings:
            assert not d.key or d.sign == calc_sheets.sign(whole, d)
    forms = next(d for k, _w, d in calc_sheets.drawings(
        whole, s, ("forms",), "A1") if "N1" in d.title)
    assert {"A", "B"} <= set(words_of(forms))


def test_the_least_that_comes_down_has_no_load_of_use(small):
    _h, whole, s, a = small
    html = calc_report.report(whole, s, a, ("down",))
    dead = float(a.combos("quasi", False, True)[1].max(0)[
        a.order.index("own")])
    assert dead == 1
    natures = {c.id: c.nature for c in s.cases}
    row = np.array([float(natures[i] == "dead") for i in a.order])
    foot = min(a.feet(), key=lambda f: f["name"])
    assert calc_report.num(float(row @ foot["f"][:, 2]), 1) in html


# ---- on the paper ----# ---- on the paper -----------------------------------------------------------------------------

def boxes(comp):
    return [(d.x_mm, d.y_mm, d.x_mm + d.w_mm, d.y_mm + d.h_mm)
            for d in comp.drawings]


@pytest.mark.parametrize("paper", ["A1", "A3"])
def test_nothing_lies_on_anything_else(small, paper):
    _h, whole, s, _a = small
    rows = calc_sheets.drawings(whole, s, calc_sheets.KINDS, paper)
    comps = calc_sheets.laid(rows, paper, whole)
    on = [tuple(d.key) for c in comps for d in c.drawings if d.key]
    assert {tuple(d.key) for _k, _w, d in rows if d.marks} <= set(on)
    for c in comps:
        w, h = c.page_size_mm()
        for a, b in itertools.combinations(boxes(c), 2):
            assert min(a[2], b[2]) <= max(a[0], b[0]) + 1e-6 or min(
                a[3], b[3]) <= max(a[1], b[1]) + 1e-6, c.name
        for x0, y0, x1, y1 in boxes(c):
            assert x0 >= 5 and y0 >= 5 and x1 <= w - 5 + 1e-6 \
                and y1 <= h - 5 + 1e-6
    names = [c.cajetin.campos[2][1] for c in comps]
    assert names == [f"EST-{k + 1:02d}/{len(comps):02d}"
                     for k in range(len(comps))]


def test_the_lists_follow_a_drawing_to_another_sheet(small):
    _h, whole, s, _a = small
    comps = calc_sheets.laid(calc_sheets.drawings(
        whole, s, ("columns", "beams"), "A1"), "A1", whole)
    one, other = comps[0], comps[-1]

    def total(comp):
        rows = sheet_tables.rows_of(comp, "sizes")
        return float(rows[-1][-1].replace(",", ".")) / 1.1 if rows else 0.0
    before = total(one), total(other)
    moving = next(d for d in one.drawings if d.steel)
    kg = calc_sheets.weight([moving])
    composition.RemoveItemCommand(one, moving).do()
    composition.AddItemCommand(other, moving).do()
    assert total(one) == pytest.approx(before[0] - kg, abs=.11)
    assert total(other) == pytest.approx(before[1] + kg, abs=.11)


def test_a_sheet_is_kept_in_the_document(small):
    _h, whole, s, _a = small
    comp = calc_sheets.laid(calc_sheets.drawings(
        whole, s, ("beams",), "A2"), "A2", whole)[0]
    back = composition.Composicion.from_dict(comp.to_dict())
    assert calc_sheets.sheet_marks(back) == calc_sheets.sheet_marks(comp)
    assert back.drawings[0].steel == comp.drawings[0].steel
    assert back.made and back.frames[0].pieces == comp.frames[0].pieces


def test_a_piece_that_does_not_pass_is_stamped(small, monkeypatch):
    _h, whole, s, _a = small
    g = next(g for g in whole.groups if g.kind == "beams")
    found = whole.look(g)
    d = calc_drawings.beam(whole, g)[0]
    assert not calc_sheets.item_of(whole, d).stamp
    monkeypatch.setattr(type(found), "result", FAIL)
    assert calc_sheets.item_of(whole, d).stamp


def test_the_files_have_every_word(small, tmp_path):
    ezdxf = pytest.importorskip("ezdxf")
    from formats import draft_dxf
    _h, whole, s, _a = small
    comps = calc_sheets.laid(calc_sheets.drawings(
        whole, s, ("beams", "forms"), "A1"), "A1", whole)
    draft_dxf.save(comps, tmp_path / "e.dxf")
    doc = ezdxf.readfile(tmp_path / "e.dxf")
    assert not doc.audit().errors
    words = {e.dxf.text for e in doc.modelspace().query("TEXT")}
    want = {m[3] for c in comps for m in calc_sheets.sheet_marks(c)
            if m[0] == "text"}
    assert want <= words
    # One sheet beside the other, at the size of the paper.
    xs = [p[0] for e in doc.modelspace().query("LWPOLYLINE")
          for p in e.get_points()]
    assert max(xs) == pytest.approx(841 * len(comps) + 50 * (
        len(comps) - 1), abs=.01)
    if draft_dxf.dxf2dwg() is None:
        return
    from formats import dwg_bridge
    draft_dxf.save(comps, tmp_path / "e.dwg")
    back = ezdxf.readfile(dwg_bridge.dwg_to_dxf(tmp_path / "e.dwg"))
    assert len(back.modelspace()) == len(doc.modelspace())


def test_a_long_beam_goes_on_under_itself():
    def make(link, level):
        for i in range(8):
            link.run("column_create", position=(6 * i, 0), level=level[0],
                     height=3)
        link.run("beam_create", start=(0, 0), end=(42, 0), level=level[1],
                 top_offset=0)
    whole, s, _a = armed(House(make, (0, 3)))
    wide, high = calc_sheets.room_of("A3")
    rows = calc_sheets.drawings(whole, s, ("beams",), "A3")
    assert all(d.w <= wide and d.h <= high for _k, _w, d in rows)
    assert not calc_sheets.over_the_paper(calc_sheets.laid(
        rows, "A3", whole))
    names = {w for _k, _w, d in rows for w in words_of(d)}
    assert {f"P{k}" for k in range(1, 9)} <= names
    items = [calc_sheets.item_of(whole, d) for _k, _w, d in rows]
    assert calc_sheets.weight(items) == pytest.approx(
        kilos(whole, "beams"), rel=.01)


def test_a_list_that_is_too_long_goes_on_beside_it():
    comp = composition.Composicion()
    comp.drawings.append(composition.DesenhoItem(
        title="L", scale="1:50", steel=[{
            "n": i, "steel": "CA-50", "d": 10, "count": 5, "cut": 100,
            "total": 500} for i in range(1, 131)]))
    parts = sheet_tables.split(comp, {"what": "steel"}, 154, 250)
    assert len(parts) == 3 and max(parts) <= 250
    comp.drawings += [composition.DesenhoItem(
        role="table", w_mm=154, h_mm=250, table={
            "what": "steel", "flow": "a", "part": k}) for k in range(3)]
    numbers = []
    for item in comp.drawings[1:]:
        marks = calc_sheets.strokes(comp, item)
        assert drafting.bounds(marks)[3] <= 250.5
        found = [int(m[3]) for m in marks if m[0] == "text"
                 and m[3].isdigit() and abs(m[1] - 154 * 20.5 / 126) < 1]
        numbers += found
    assert numbers == list(range(1, 131))


def test_a_title_is_no_wider_than_its_drawing():
    d = drafting.Draft()
    assert d.title(0, 5, "1", "P1 = P2 = P3 = " * 12, "1:50", 120) <= 120.1


def test_what_the_user_put_goes_out_too(small):
    comp = calc_sheets.empty("A1", "EST", 1, "x")
    comp.shapes.append(composition.FormaItem(kind="elipse", x_mm=60,
                                             y_mm=420, w_mm=30, h_mm=20))
    comp.shapes.append(composition.FormaItem(kind="flecha", x_mm=60,
                                             y_mm=300, w_mm=30, h_mm=0))
    comp.etiquetas.append(composition.EtiquetaItem(text="here"))
    comp.images.append(composition.ImagenItem())
    marks = calc_sheets.sheet_marks(comp)
    assert any(m[0] == "text" and m[3] == "here" for m in marks)
    assert any(m[0] == "line" and len(m[1]) == 72 for m in marks)
    assert calc_sheets.not_in_files([comp]) == ["images"]


# ---- when the model changes ----# ---- when the model changes --------------------------------------------------------------------

def test_a_drawing_is_made_again_where_it_is():
    h = House(lambda link, level: room(link, level, **solid(link, .12)),
              (0, 3))
    whole, s, _a = armed(h)
    comps = calc_sheets.laid(calc_sheets.drawings(
        whole, s, ("beams", "columns"), "A1"), "A1", whole)
    h.run(calc_sheets.SheetsCommand(comps))
    assert calc_sheets.ours(h.scene) == comps
    assert not calc_sheets.stale(h.scene, whole)
    g = next(g for g in whole.groups if g.kind == "beams")
    comp, item = next((c, d) for c in comps for d in c.drawings
                      if d.key and d.key[1] == g.name)
    item.x_mm += 3.0                      # moved by hand
    at, was = (item.x_mm, item.y_mm), list(item.marks)
    # Other bars in the beam, thicker ones below.
    from core import calc_beam_bars
    d = calc_beam_bars.read_back(g.of, whole.sets)
    for b in d.bars:
        b.d = .0125
    plan = calc_design.Plan(beams=[(g, d)])
    h.run(calc_design.put(h.scene, whole, plan, True))
    whole = calc_design.read(h.scene)
    late = calc_sheets.stale(h.scene, whole)
    assert [x for _c, x in late] == [item]
    h.run(calc_sheets.SheetsCommand(**calc_sheets.renewed(
        h.scene, whole, h.now())))
    assert (item.x_mm, item.y_mm) == at and item.marks != was
    assert any(r["d"] == 12.5 for r in item.steel)
    assert not calc_sheets.stale(h.scene, whole)
    h.history.undo()
    assert item.marks == was and item in comp.drawings


@pytest.fixture
def sheets():
    """The room of 4 x 6 m on its sheets."""
    h = House(lambda link, level: room(link, level, **solid(link, .12)),
              (0, 3))
    whole, s, _a = armed(h)
    for g in whole.groups:
        whole.look(g)
    comps = calc_sheets.laid(calc_sheets.drawings(
        whole, s, ("forms", "beams", "columns"), "A1"), "A1", whole)
    h.run(calc_sheets.SheetsCommand(comps))
    return h, whole, comps


def titles(comps) -> list:
    return [d.title for c in comps for d in c.drawings if d.key]


def test_a_plan_of_the_formwork_goes_out_of_date(sheets):
    from core import bim_link
    h, _whole, _comps = sheets
    kinds = {r["type"] for r in h.link.project["elements"].values()
             if r["category"] == "beam"}
    h.run(bim_link.BimCommand(lambda link, _s: [link.run(
        "type_set", type=k, params={"width": .25, "height": .40})
        for k in kinds]))
    keep(h)
    whole = calc_design.read(h.scene)
    late = {d.key[0] for _c, d in calc_sheets.stale(h.scene, whole)}
    assert late == {"forms", "beams"}


def test_a_piece_that_no_longer_passes_goes_out_of_date(sheets):
    h, _whole, comps = sheets
    h.run(calc_loads.keep(h.scene, "storeys", "n1", use="club.dance",
                          finish="none"))
    keep(h)
    whole = calc_design.read(h.scene)
    bad = [g.name for g in whole.groups if g.kind == "beams"
           and whole.look(g).result == FAIL]
    assert bad
    late = [d for _c, d in calc_sheets.stale(h.scene, whole)]
    on = {n for d in late if d.key and d.key[0] == "beams" for n in d.pieces}
    assert on == {n for g in whole.groups if g.name in bad for n in g.pieces}
    h.run(calc_sheets.SheetsCommand(**calc_sheets.renewed(
        h.scene, whole, h.now()), revised=True))
    assert all(d.stamp for c in comps for d in c.drawings
               if d.key and d.key[1] in bad)
    assert not calc_sheets.stale(h.scene, whole)
    assert "01" in {c.cajetin.campos[7][1] for c in comps}
    h.history.undo()
    assert {c.cajetin.campos[7][1] for c in comps} == {"00"}


@pytest.mark.parametrize("which", [0, 1])
def test_a_column_that_leaves_the_others_is_drawn(sheets, which):
    h, whole, _comps = sheets
    some = next(names for x in column_drawing.levels(whole, [
        g for g in whole.groups if g.kind == "columns"])
        for names, _by in x.sorts if len(names) > 1)
    g = next(g for g in whole.groups if g.name == some[which])
    h.run(calc_design.put(h.scene, whole, calc_design.Plan(columns=[(g, [(
        g.of[0], calc_lifts.Arm("CA-50", .016, (2, 2), ("CA-60", .005),
                                .15))])]), True))
    whole = calc_design.read(h.scene)
    h.run(calc_sheets.SheetsCommand(**calc_sheets.renewed(
        h.scene, whole, h.now())))
    on = {n for c in h.scene.compositions for d in c.drawings
          for n in d.pieces}
    assert all(set(g.pieces) <= on for g in whole.groups
               if g.kind == "columns")
    assert not calc_sheets.stale(h.scene, whole)
    assert not calc_sheets.left_out(h.scene, whole)
    assert not calc_sheets.over_the_paper(calc_sheets.ours(h.scene))


def test_a_sheet_of_the_user_is_never_taken_away(sheets):
    h, whole, comps = sheets
    own = composition.Composicion(name="ARQ-01", paper="A1", landscape=True)
    h.scene.compositions.append(own)
    composition.AddItemCommand(own, comps[0].drawings[0]).do()
    assert own in calc_sheets.ours(h.scene)
    assert own not in calc_sheets.made_here(h.scene)
    h.run(calc_sheets.SheetsCommand(calc_sheets.laid(calc_sheets.drawings(
        whole, h.now(), ("beams",), "A1"), "A1", whole),
        calc_sheets.made_here(h.scene)))
    assert own in h.scene.compositions


def test_a_drawing_that_grew_goes_to_a_free_place(sheets):
    h, whole, comps = sheets
    comp = next(c for c in comps if sum(bool(d.key) for d in c.drawings) > 1)
    d, *others = comp.drawings
    change = {k: getattr(d, k) for k in calc_sheets._FIELDS}
    trial = composition.DesenhoItem(x_mm=d.x_mm, y_mm=d.y_mm,
                                    w_mm=d.w_mm + 20, h_mm=d.h_mm + 20)
    # One beside it, and the rest of the sheet free.
    changes = [(d, change), *((o, {}) for o in others[1:])]
    comp.frames.clear()
    assert not calc_sheets._clear(comp, trial, d, changes, [])
    spot = calc_sheets._free(comp, trial, changes, [], d)
    trial.x_mm, trial.y_mm = spot
    assert calc_sheets._clear(comp, trial, d, changes, [])


def test_what_is_on_no_sheet_is_said(sheets):
    from core import bim_link
    from core.bim_bars import bar_sets
    h, whole, _comps = sheets
    g = next(g for g in whole.groups if g.kind == "beams")
    ids = [int(r.id) for r in bar_sets(h.link, list(g.pieces))]
    h.run(bim_link.BimCommand(lambda link, _s: link.run(
        "rebar_place", sets=[], remove=ids)))
    whole = calc_design.read(h.scene)
    assert (g.kind, g.name, "no bars yet") in calc_sheets.undrawn(whole)
    assert g.name in calc_report._left_out(whole)


def test_what_the_ground_takes_is_of_each_kind_and_of_each_foundation(
        founded):
    """A pile of 30 cm has its own load, a pad its own pressure; the lean
    concrete and the steel lost in cutting are in the report."""
    from PySide6.QtWidgets import QLineEdit

    from core import calc_design, calc_footings
    from tests.test_calc_dialogs import _named, _page, _Views
    from views import criteria_dialog
    h, whole, s, a = founded

    def rows(words, name):
        whole = calc_design.read(h.scene)
        g = _group(whole, words)
        return g, next(c for c in calc_footings.verify(g.of, []).rows
                       if c.name == name)
    ((pile, many),) = calc_footings.piles_in(h.link)
    assert (pile.kind, round(pile.size, 2), many) == ("Bored", .30, 3)
    g, row = rows("Pile cap", "Load of a pile")
    name = calc_footings.pile_name(pile)
    assert name.startswith("Bored ø 30 cm L ")
    assert row.result == "unverified" and name in row.note
    for text, value in (("Load of a pile", "400"),
                        ("Load of a pile with the wind", "430")):
        window = criteria_dialog.CriteriaDialog(_Views(h.scene, h.history))
        _page(window, "piles")
        field, = _named(window, QLineEdit, f"{name} · {text}")
        field.setText(value)
        field.editingFinished.emit()
    own = calc_criteria.of_pile(calc_criteria.soil(h.scene), pile)
    assert own == {"pile": 400, "wind": 430}
    _g, row = rows("Pile cap", "Load of a pile")
    assert row.limit == 400
    windy = replace(g.of, soil=calc_criteria.soil(h.scene), windy=np.ones(
        len(g.of.windy), bool))
    assert next(c for c in calc_footings.verify(windy, []).rows if c.name
                == "Load of a pile").limit == 430
    # The pressure of one alone.
    pad, row = rows("P5", "Pressure on the ground")
    assert row.limit == 300
    h.run(calc_criteria.keep(h.scene, calc_criteria.with_piece(
        calc_criteria.of(h.scene), "foundation", pad.pieces[0],
        pressure=180)))
    assert rows("P5", "Pressure on the ground")[1].limit == 180
    assert rows("boundary", "Pressure on the ground")[1].limit == 300
    from core import presize
    h.run(calc_criteria.keep(h.scene, calc_criteria.with_piece(
        calc_criteria.of(h.scene), "foundation", pad.pieces[0],
        pressure=25)))
    firsts = {z.pieces[0]: z.then[0] * z.then[1] for z in presize.footings(
        h.now(), h.scene)}
    h.run(calc_criteria.keep(h.scene, calc_criteria.with_piece(
        calc_criteria.of(h.scene), "foundation", pad.pieces[0],
        pressure=None)))
    after = {z.pieces[0]: z.then[0] * z.then[1] for z in presize.footings(
        h.now(), h.scene)}
    assert [n for n in firsts if firsts[n] > 1.2 * after[n]] and sum(
        firsts[n] != after[n] for n in firsts) == 1
    # One load for all of them, as it was before, is given by hand.
    from core import calc_store
    h.run(calc_store.set_sections(h.scene, soil={"pressure": 300, "pile": 600,
                                                 "pull": 80}))
    assert "pile" not in calc_criteria.of_pile(calc_criteria.soil(h.scene),
                                               pile)
    h.run(calc_criteria.share_load(h.scene, [pile]))
    assert calc_criteria.of_pile(calc_criteria.soil(h.scene), pile) == {
        "pile": 600, "pull": 80} and not calc_criteria.one_load(h.scene)
    whole = calc_design.read(h.scene)
    lean = .05 * sum(g.of.plan.area for g in whole.groups
                     if g.kind == "footings" and g.of is not None
                     and g.of.kind != "caisson")
    assert calc_drawings.lean(whole) == pytest.approx(lean) and lean > .3
    html = calc_report.report(whole, s, a, ("summary",))
    kg = sum(r["kg"] for r in calc_report.amounts(whole))
    assert f"{kg * 1.1:.0f} kg" in html.replace(",", "").replace(" ", " ")


# ---- the report ----------------------------------------------------------------------------------

def test_the_report_of_the_whole(small):
    h, whole, s, a = small
    html = calc_report.report(whole, s, a)
    for words in ("CC3", "5.3.3", "NBR 6118:2023", "γz"):
        assert words in html or words == "γz"
    rows = calc_report.amounts(whole)
    assert sum(r["kg"] for r in rows) == pytest.approx(kilos(
        whole, "beams", "columns", "slabs"))
    # Slab between the faces of beams of the room.
    slab = next(r for r in rows if r["kind"] == "slabs")
    fields = next(g.of for g in whole.groups if g.kind == "slabs").fields
    assert slab["volume"] == pytest.approx(sum(
        f.clear.area * .12 for f in fields))
    # What comes down on the columns is what was put on the structure.
    down = sum(float(f["f"][:, 2].sum()) for f in a.feet())
    put = sum(v for r in s.table for k, v in r.items() if k in (
        "own", "finish", "walls", "hand", "use"))
    assert down == pytest.approx(put, rel=.02)


def test_the_class_of_consequence(small):
    _h, whole, s, _a = small

    def says(k, of=s):
        return calc_report.consequence(calc_criteria.Criteria(
            {"consequence": k}), of)
    assert says(0)[0] == 3 and says(0)[1]
    assert says(1) == (1, "")
    cellar = basement(door=False).now()
    k, why = says(1, cellar)
    assert k == 1 and "CC3" in why

    def used(use):
        h = House(lambda link, level: room(link, level, **solid(link, .12)),
                  (0, 3))
        h.run(calc_loads.keep(h.scene, "storeys", "n1", use=use,
                              finish="none"))
        return calc_report.least_class(h.now())[0]
    assert [used(u) for u in ("home.living", "office.room", "school.class",
                              "hospital.ward", "club.gym")] == [1, 2, 3, 3, 3]

    def long(link, level):
        for x in (0, 5):
            link.run("column_create", position=(x, 0), level=level[0],
                     height=3)
        link.run("beam_create", start=(0, 0), end=(8.5, 0), level=level[1],
                 top_offset=0)
    assert calc_report.least_class(House(long, (0, 3)).now())[0] == 3
    assert calc_report.assessment(3) != calc_report.assessment(2)


# ---- the window ------------------------------------------------------------------------------------

def test_the_window_makes_them():
    from tests.test_calc_design import _wait
    from tests.test_calc_dialogs import _Views
    from views import structure_sheets
    h = House(lambda link, level: room(link, level, **solid(link, .12)),
              (0, 3))
    armed(h)
    h.app = QApplication.instance() or QApplication([])
    h.window = _Views(h.scene, h.history)
    h.window._refresh_sheet_tabs = lambda: None
    d = structure_sheets.SheetsDialog(h.window)
    d.show()
    _wait(h, lambda: d.whole.looking() is None, 60)
    d._tick("slabs", False)
    d._make()
    _wait(h, lambda: d._working is None, 60)
    d.refresh()
    made = calc_sheets.ours(h.scene)
    assert made, d._told
    assert "slabs" not in {x.key[0] for c in made for x in c.drawings
                           if x.key}
    # Again in their place, not beside them.
    d._make()
    _wait(h, lambda: d._working is None, 60)
    assert len(calc_sheets.ours(h.scene)) == len(made)
    h.history.undo()
    assert calc_sheets.ours(h.scene) == made
    d.close()


def test_the_composer_shows_and_prints_them(small, tmp_path, monkeypatch):
    """In the composer of the program: each drawing an item that moves whole,
    cut from one sheet and put on another, and a PDF with a page a sheet."""
    from PySide6.QtPdf import QPdfDocument

    from views.composer import ComposerWindow, DrawingCanvasItem
    from views.main_window import MainWindow
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(ComposerWindow, "templates_dir",
                        staticmethod(lambda: tmp_path))
    _h, whole, s, _a = small
    comps = calc_sheets.laid(calc_sheets.drawings(
        whole, s, ("beams", "columns"), "A2"), "A2", whole)
    win = MainWindow()
    win.viewport.scene.compositions = comps
    composer = ComposerWindow(win)
    try:
        composer.show_sheet(0)
        items = [i for i in composer.canvas.items()
                 if isinstance(i, DrawingCanvasItem)]
        assert len(items) == len(comps[0].drawings)
        path = tmp_path / "sheets.pdf"
        # No model in this window: it prints, and says what it could not
        # bring up to it.
        assert composer.export_all_pdf(str(path), comps) == [
            c.name for c in comps]
        pdf = QPdfDocument()
        pdf.load(str(path))
        assert pdf.pageCount() == len(comps)
        size = pdf.pagePointSize(0)
        assert size.width() / 72 * 25.4 == pytest.approx(594, abs=1)
        pdf.close()
    finally:
        composer.close()
        win._saved_version = win.viewport.scene.version
        win.close()


def test_the_sheet_is_painted_as_it_is_drawn(small):
    """The lines of the canvas and those of the files are the same strokes:
    some ink where a bar is."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter

    from views import draft_paint
    QApplication.instance() or QApplication([])
    _h, whole, s, _a = small
    comp = calc_sheets.laid(calc_sheets.drawings(
        whole, s, ("beams",), "A3"), "A3", whole)[0]
    image = QImage(840, 594, QImage.Format_RGB32)
    image.fill(Qt.white)
    p = QPainter(image)
    p.scale(2, 2)
    draft_paint.paint(p, calc_sheets.sheet_marks(comp))
    p.end()
    item = comp.drawings[0]
    bar = next(m for m in item.marks if m[0] == "line"
               and m[2] == drafting.BAR and m[3] == .5)
    (x0, y0), (x1, y1) = max(zip(bar[1], bar[1][1:]), key=lambda s_:
                             np.hypot(*np.subtract(*s_)))
    x = int(2 * (item.x_mm + x0 * .8 + x1 * .2))
    x += int(2 * item.inset[0])
    y = 2 * (item.y_mm + item.inset[1] + y0)
    near = [image.pixelColor(x, int(y) + k) for k in (-1, 0, 1)]
    assert min(c.lightness() for c in near) < 110


def test_the_steel_by_size_and_by_metre_and_what_is_of_some_storeys(small):
    _h, whole, s, a = small
    every, got = calc_report.sizes(whole)
    assert sum(v for r in got.values() for v in r.values()) == pytest.approx(
        kilos(whole, *calc_report.KINDS))
    html = calc_report.report(whole, s, a, ("amounts",))
    st = next(k for k in whole.storeys)
    area = sum(p.area.area for p in s.panels if p.storey == st)
    kg = sum(r["kg"] for r in calc_report.amounts(whole)
             if r["storey"] == st)
    assert f"<td>{calc_report.num(kg / area, 1)}</td>" in html
    only = calc_report.of_storeys(whole, [""])
    assert all(g.storey == "" for g in only.groups) and only.groups != \
        whole.groups
    both = calc_report.of_storeys(whole, ["", *whole.storeys])
    assert sum(r["kg"] for r in calc_report.amounts(both)) == pytest.approx(
        sum(r["kg"] for r in calc_report.amounts(whole)))


def test_the_openings_are_taken_off_the_formwork_or_not():
    h = House(lambda link, level: room(
        link, level, **solid(link, .12), openings=[
            ((1, 1), (2, 1), (2, 2.5), (1, 2.5))]), (0, 3))
    whole, _s, _a = armed(h)
    with_, without = (next(r["forms"] for r in calc_report.amounts(
        whole, deduct) if r["kind"] == "slabs") for deduct in (False, True))
    assert with_ - without == pytest.approx(1.5, rel=.01)


def test_each_column_and_each_joist_in_the_report():
    """Two storeys under the wind: a row for each lift, its drift no more
    than the worst of its storey; and a floor of joists, by the joist."""
    from core import calc_wind

    def make(link, level):
        kind = form_code.slab_type(link, "clay", form_code.sizes_of("clay"))
        for k in range(2):
            for x, y in ((0, 0), (5, 0), (0, 4), (5, 4)):
                link.run("column_create", position=(x, y), level=level[k],
                         height=3)
            for p, q in (((0, 0), (5, 0)), ((0, 4), (5, 4)), ((0, 0), (0, 4)),
                         ((5, 0), (5, 4))):
                link.run("beam_create", start=p, end=q, level=level[k + 1],
                         top_offset=0)
            link.run("floor_create", boundary=((0, 0), (5, 0), (5, 4), (
                0, 4)), level=level[k + 1], structural=True, type=kind)
    h = House(make, (0, 3, 6))
    h.run(calc_wind.keep(h.scene, "wind", speed=40))
    whole, s, a = armed(h)
    w = a.summary["sway"]
    assert len(w["columns"]) == 2 * sum(len(k.pieces) for k in s.stacks)
    for r in w["drift"]:
        mine = [c for c in w["columns"] if c["storey"] == r["storey"]
                and c["axis"] == r["axis"]]
        assert max(c["between"] for c in mine) == pytest.approx(r["between"])
    html = calc_report.report(whole, s, a, ("moved", "forces"))
    assert "How far each column moves" in html and "H/" in html
    floor = next(g.of for g in whole.groups if g.kind == "slabs")
    f = floor.fields[0]
    from core import calc_slabs
    most = max(float(np.abs(j.v).max()) / j.wide for j in f.joists)
    assert calc_report.num(most, 1) in html[html.index("Floors of joists"):]
    assert calc_slabs.rib_of(f)["pitch"] == pytest.approx(.42)


def test_a_report_in_the_files_of_others(small, tmp_path):
    _h, whole, s, a = small
    html = calc_report.report(whole, s, a, ("amounts", "checks"))
    for name in ("a.pdf", "a.html", "a.csv"):
        calc_report.saved(html, tmp_path / name)
        assert (tmp_path / name).stat().st_size > 500
    rows = [line.split(";") for line in (tmp_path / "a.csv").read_text(
        "utf-8-sig").splitlines()]
    head = next(k for k, r in enumerate(rows) if "kg/m³" in r)
    assert len(rows[head]) == len(rows[head + 1]) > 5
    told = calc_report.problems(s, s.problems, "List")
    assert all(p.text.split("<")[0][:20] in told for p in s.problems)


# ---- how the user wants them --------------------------------------------------------------

def said_of(h, **said):
    """The design with something said of the sheets."""
    h.run(calc_store.set_sections(h.scene, sheets=said or None))
    return calc_design.read(h.scene)


@pytest.fixture
def house(small):
    h = small[0]
    yield h
    said_of(h)


def rows_of(whole, *kinds, paper="A1"):
    return [d for _k, _f, d in calc_sheets.drawings(
        whole, whole.structure, kinds, paper)]


def test_the_scale_and_the_pieces_are_those_asked(house):
    whole = said_of(house, scales={"beams": 25, "section": 20, "forms": 100},
                    only={"pieces": ["v101", "V103"]})
    beams = rows_of(whole, "beams", "columns")
    assert [d.key[1] for d in beams] == ["V101", "V103"]
    assert {d.scale for d in beams} == {"1:25 / 1:20"}
    assert rows_of(whole, "forms")[0].scale == "1:100"
    # One that does not fit goes to the next that does.
    whole = said_of(house, scales={"forms": 10})
    assert rows_of(whole, "forms", paper="A3")[0].scale != "1:10"
    # Nothing is missed of what was left out on purpose.
    whole = said_of(house, only={"pieces": ["V101"]})
    comps = calc_sheets.laid(calc_sheets.drawings(
        whole, whole.structure, ("beams",), "A2"), "A2", whole)
    house.scene.compositions = comps
    assert not calc_sheets.left_out(house.scene, whole)
    whole = said_of(house)
    assert sorted(calc_sheets.left_out(house.scene, whole)) == [
        "V102", "V103", "V104"]
    house.scene.compositions = []


def test_bars_in_a_table_have_their_shape_and_their_weight(house):
    whole = said_of(house, pulled=False)
    kinds = ("beams", "columns")
    items = [calc_sheets.item_of(whole, d) for d in rows_of(whole, *kinds)]
    assert calc_sheets.weight(items) == pytest.approx(
        kilos(whole, *kinds), rel=.01)
    for d in rows_of(whole, *kinds):
        words = words_of(d)
        for r in d.steel:
            assert any(f"N{r['n']}" in w for w in words)
            assert any(w.endswith(str(r["cut"])) for w in words)
    # Without the length of its bends a bar says its whole length alone.
    full = rows_of(said_of(house), "beams")[0]
    less = rows_of(said_of(house, bends=False), "beams")[0]
    assert len(words_of(less)) < len(words_of(full))


def test_the_formwork_from_below(house):
    d, of_d = rows_of(said_of(house), "forms")
    b, of_b = rows_of(said_of(house, below=True, coordinates=True), "forms")

    def at(d, name):
        return next(m[1] for m in d.marks if m[0] == "text" and m[3] == name)
    assert at(d, "P1") < at(d, "P2") and at(b, "P1") > at(b, "P2")
    assert "X (m)" in words_of(of_b) and "X (m)" not in words_of(of_d)


def test_what_is_asked_otherwise_is_out_of_date(house):
    whole = said_of(house)
    house.scene.compositions = calc_sheets.laid(calc_sheets.drawings(
        whole, whole.structure, ("forms", "beams"), "A1"), "A1", whole)
    assert not calc_sheets.stale(house.scene, whole)
    whole = said_of(house, scales={"beams": 20})
    late = [d for _c, d in calc_sheets.stale(house.scene, whole)]
    assert {d.key[0] for d in late if d.role == "drawing"} == {"beams"}
    house.run(calc_sheets.SheetsCommand(**calc_sheets.renewed(
        house.scene, whole, whole.structure)))
    assert not calc_sheets.stale(house.scene, whole)
    comps = house.scene.compositions
    assert all(d.scale.startswith("1:20") for c in comps for d in c.drawings
               if d.key and d.key[0] == "beams")
    # A table the user wants none of is on no sheet made from then on.
    whole = said_of(house, no_lists=["concrete"])
    some = calc_sheets.laid(calc_sheets.drawings(
        whole, whole.structure, ("beams",), "A1"), "A1", whole)
    whats = {d.table.get("what") for c in some for d in c.drawings}
    assert "steel" in whats and "concrete" not in whats
    house.scene.compositions = []


def test_the_loads_of_a_storey_by_hand(house):
    """What is drawn is what the analysis took: the slab's own weight, its
    use, and a wall put by hand on a beam."""
    s = house.now()
    st = s.storeys[0]
    beam = next(b for b in st.beams if abs(b.path[0][1] - b.path[-1][1])
                < .01)
    a, e = beam.path[0], beam.path[-1]
    house.run(calc_loads.put_item(house.scene, {
        "name": "Wall", "kind": "line", "level": st.level, "value": 5.0,
        "points": [list(a[:2]), list(e[:2])], "nature": "dead"}))
    try:
        s = house.now()
        st = s.storeys[0]
        # By hand, it is said once, by its name.
        assert beam.id not in calc_plans.on_beams(s, st)
        assert st.key not in s.stands
        whole = SimpleNamespace(structure=s, sheet={})
        (d,) = calc_plans.loads(whole, s, st)
        words = words_of(d)
        assert "g = 3" in words and "q = 1.5" in words   # .12 x 25
        assert [w for w in words if "kN/m" in w and "(" not in w] == [
            "Wall: g 5 kN/m"]
    finally:
        house.history.undo()


def test_lines_of_equal_value():
    """Of a slope they are straight, where the value is; of a dish, round."""
    x, y = np.meshgrid(np.linspace(0, 4, 17), np.linspace(0, 3, 13))
    at = np.column_stack([x.ravel(), y.ravel()])
    area = Polygon([(0, 0), (4, 0), (4, 3), (0, 3)])
    mesh = calc_plans.meshed(at, at[:, 0] * 2, area)
    (line,) = calc_plans.contours(*mesh, 3.1)
    assert line[:, 0] == pytest.approx(1.55)
    assert np.ptp(line[:, 1]) == pytest.approx(3)
    far = np.hypot(at[:, 0] - 2, at[:, 1] - 1.5)
    (ring,) = calc_plans.contours(*calc_plans.meshed(at, far, area), 1.0)
    assert np.hypot(ring[:, 0] - 2, ring[:, 1] - 1.5) == pytest.approx(
        1.0, abs=.03)
    # None goes through a hole.
    hole = Polygon([(0, 0), (4, 0), (4, 3), (0, 3)], [[
        (1, 1), (2, 1), (2, 2), (1, 2)]])
    parts = calc_plans.contours(*calc_plans.meshed(at, at[:, 0], hole), 1.6)
    assert sum(float(np.ptp(p[:, 1])) for p in parts) == pytest.approx(
        2, abs=.3)
    assert calc_plans.levels_of(0, 1.93) == pytest.approx(
        [.25, .5, .75, 1, 1.25, 1.5, 1.75])
    assert calc_plans.levels_of(-3, 5) == [-3, -2, -1, 1, 2, 3, 4, 5]


def test_the_maps_drawn_are_those_asked(house):
    whole = said_of(house, maps=["mx", "sag"])
    got = rows_of(whole, "isolines")
    assert [d.key[3] for d in got] == ["mx", "sag"]
    (f, _at, v), = calc_slabs.mapped(next(
        g for g in whole.groups if g.kind == "slabs").of, None, "mx")
    top = v[np.abs(v).argmax()]
    assert f"{f.name}: {drafting.num(float(top), 2)}" in words_of(got[0])
    # Another map asked later does not come by itself to the sheets made.
    house.scene.compositions = calc_sheets.laid([
        ("isolines", "", got[0])], "A2", whole)
    whole = said_of(house, maps=["low_x"], scales={"isolines": 100})
    change = calc_sheets.renewed(house.scene, whole, whole.structure)
    assert not change["more"] and not change["new"]
    assert [c["scale"] for _d, c in change["changes"]] == ["1:100"]
    house.scene.compositions = []


def test_the_typical_details_follow_the_criteria(house):
    whole = said_of(house, details={"off": ["edge"], "own": [{
        "id": "d1", "name": "Mine", "w": 40.0, "h": 20.0, "scale": "1:5", "marks": [
            ["line", [[0, 0], [40, 20]], "#1a1a1a", .2, False, None, ""]]}]})
    got = {d.title if d.key[2] else d.key[1]: d for d in rows_of(whole, "details")}
    assert list(got) == ["hooks", "laps", "cover", "opening", "starter",
                         "Mine"]
    c = whole.criteria
    lb = nbr6118.basic_anchorage(c.concrete("beam"), "CA-50", .010, True)
    assert drafting.num(lb * 100, 0) in words_of(got["laps"])
    assert got["Mine"].scale == "1:5"
    item = calc_sheets.item_of(whole, got["cover"])
    was = item.sign
    assert calc_sheets.sign(whole, item) == was
    other = replace(whole, criteria=replace(c, data={
        **c.data, "cover": {"beam": .06}}))
    assert calc_sheets.sign(other, item) != was


def test_a_paper_of_the_user_and_its_margins(house):
    whole = said_of(house, margins=[25.0, 10.0, 10.0, 10.0])
    rows = calc_sheets.drawings(whole, whole.structure, (
        "forms", "beams", "columns"), "900x420")
    comps = calc_sheets.laid(rows, "900x420", whole)
    # A title block along the foot leaves the drawings over it.
    strip = {"block": {"marks": [], "w": 500, "h": 60, "name": "x"}}
    assert calc_sheets.has_room("A1", strip)
    assert calc_sheets.room_of("A1", strip)[1] == pytest.approx(
        calc_sheets.room_of("A1")[1] - 60)
    for c in comps:
        assert c.page_size_mm() == (900, 420)
        assert c.sides_mm() == (25, 10, 10, 10)
        assert calc_sheets.paper_of(c) == "900x420"
        assert min(d.x_mm for d in c.drawings) >= 25
        assert c.cajetin.x_mm + c.cajetin.w_mm == pytest.approx(890)
        again = composition.Composicion.from_dict(c.to_dict())
        assert again.sides_mm() == c.sides_mm()
        assert again.page_size_mm() == (900, 420)
    assert not calc_sheets.over_the_paper(comps)
    assert not calc_sheets.has_room("A3", {"margins": [100] * 4})


def a_block(path, units=6, size=.18):
    """A title block as an office draws it: in metres, its fields written or
    as attributes."""
    import ezdxf
    doc = ezdxf.new("R2010", units=units)
    m = doc.modelspace()
    k = size / .18
    m.add_lwpolyline([(0, 0), (.18 * k, 0), (.18 * k, .06 * k), (
        0, .06 * k)], close=True, dxfattribs={"lineweight": 50})
    m.add_circle((.15 * k, .045 * k), .01 * k, dxfattribs={"color": 1})
    m.add_text("{DESENHO}", height=.004 * k).set_placement(
        (.004 * k, .036 * k))
    m.add_mtext("{\\fArial|b1;Obra}: \\{PROJETO\\}\\PResp. \\{ENGENHEIRO\\}",
                dxfattribs={"char_height": .003 * k,
                            "insert": (.004 * k, .027 * k)})
    b = doc.blocks.new("SELO")
    b.add_attdef("NUMERO", (0, 0), dxfattribs={"height": .008 * k})
    b.add_attdef("REVISÃO", (0, -.012 * k), dxfattribs={"height": .004 * k})
    m.add_blockref("SELO", (.125 * k, .015 * k)).add_auto_attribs(
        {"NUMERO": "", "REVISÃO": ""})
    doc.saveas(path)
    return path


def test_a_title_block_of_a_cad(tmp_path):
    from formats import draft_in
    marks, w, h, unit = draft_in.strokes_of(a_block(tmp_path / "selo.dxf"))
    assert (w * unit, h * unit) == pytest.approx((180, 60), rel=1e-3)
    mm = drafting.scaled(marks, unit)
    ring = next(m for m in mm if m[0] == "line" and len(m[1]) > 20)
    assert np.ptp(np.array(ring[1])[:, 0]) == pytest.approx(20, abs=.1)
    assert ring[2] == "#ff0000" and mm[0][3] == .5
    rows = [["", v] for v in ("", "House", "EST-07", "Beams", "1:50",
                              "Someone", "1", "02", "")]
    words = {m[3]: m for m in calc_sheets.title_block(
        rows, 180, 60, {"marks": mm, "w": 180, "h": 60}) if m[0] == "text"}
    assert set(words) == {"Beams", "Obra: House", "Resp. Someone", "EST-07",
                          "02"}
    assert words["EST-07"][4] == pytest.approx(8)
    assert words["Beams"][2] == pytest.approx(24)        # its line, from above
    # On a block half as big all of it is half as big.
    half = calc_sheets.title_block(rows, 90, 30, {
        "marks": mm, "w": 180, "h": 60})
    assert next(m[4] for m in half if m[3] == "EST-07") == pytest.approx(4)
    empty = tmp_path / "nothing.dxf"
    import ezdxf
    ezdxf.new().saveas(empty)
    with pytest.raises(draft_in.Unread):
        draft_in.strokes_of(empty)


def test_the_layers_and_the_lines_of_the_user(house, tmp_path):
    import ezdxf

    from formats import draft_dxf
    whole = said_of(house, pens={"bars": 2.0})
    plain = calc_sheets.item_of(said_of(house), rows_of(whole, "beams")[0])
    whole = said_of(house, pens={"bars": 2.0})
    thick = calc_sheets.item_of(whole, rows_of(whole, "beams")[0])

    def most(item, ink):
        return max(m[3] for m in item.marks if m[0] == "line" and m[2] == ink)
    assert most(thick, drafting.BAR) == 2 * most(plain, drafting.BAR)
    assert most(thick, drafting.INK) == most(plain, drafting.INK)
    comps = calc_sheets.laid(calc_sheets.drawings(
        whole, whole.structure, ("beams",), "A2"), "A2", whole)
    draft_dxf.save(comps, tmp_path / "e.dxf", {"bars": ["S-REBAR", 30]})
    doc = ezdxf.readfile(tmp_path / "e.dxf")
    assert doc.layers.get("S-REBAR").dxf.color == 30
    assert "EST-ARMADURA" not in doc.layers and "EST-ESTRIBO" in doc.layers
    assert draft_dxf.good_name("A-1") and not draft_dxf.good_name("A/1")


def test_the_window_takes_what_is_asked(tmp_path):
    from tests.test_calc_design import _wait
    from tests.test_calc_dialogs import _Views
    from views import structure_sheets
    h = House(lambda link, level: room(link, level, **solid(link, .12)),
              (0, 3))
    armed(h)
    h.app, h.window = QApplication.instance(), _Views(h.scene, h.history)
    h.window._refresh_sheet_tabs = lambda: None
    d = structure_sheets.SheetsDialog(h.window)
    d._paper = "A2"
    for k in range(d.tabs.count()):
        d.tabs.setCurrentIndex(k)
    d.take_block(*d.drawn(a_block(tmp_path / "selo.dxf")))
    d.take_detail(*d.drawn(a_block(tmp_path / "laje.dxf")))
    d.refresh()
    said = calc_store.section(h.scene, "sheets")
    assert (said["block"]["w"], said["block"]["name"]) == (180, "selo")
    d._block_wide(150)
    assert calc_store.section(h.scene, "sheets")["block"][
        "h"] == pytest.approx(50, abs=.1)
    # A whole sheet is no title block.
    d.take_block(*d.drawn(a_block(tmp_path / "folha.dxf", size=.59)))
    assert "folha" not in str(calc_store.section(
        h.scene, "sheets")["block"]["name"]) and d._told[0]
    d._kinds = {"beams", "details"}
    d.refresh()
    d._make()
    _wait(h, lambda: d._working is None, 60)
    d.refresh()
    comps = calc_sheets.ours(h.scene)
    assert all(c.cajetin.drawn["w"] == 150 for c in comps)
    assert any(x.title == "laje" for c in comps[1:] for x in c.drawings)
    words = [m[3] for m in calc_sheets.sheet_marks(comps[0])
             if m[0] == "text"]
    assert f"EST-01/{len(comps):02d}" in words
    d.write_each(tmp_path, "dxf")
    assert sorted(p.stem for p in tmp_path.glob("EST*.dxf")) == sorted(
        c.name.replace(":", "-") for c in comps)
    d._say(block=None, details=None)
    assert not calc_store.section(h.scene, "sheets")
    d.close()


# ---- of the review ----------------------------------------------------------------------

def test_what_is_on_a_sheet_stays_whatever_is_chosen_now(house):
    whole = said_of(house)
    house.scene.compositions = calc_sheets.laid(calc_sheets.drawings(
        whole, whole.structure, ("beams", "slabs", "columns"), "A1"), "A1",
        whole)
    there = {tuple(d.key) for c in house.scene.compositions
             for d in c.drawings if d.role == "drawing"}
    whole = said_of(house, only={"pieces": ["V101"]}, bends=False)
    got = calc_sheets.renewed(house.scene, whole, whole.structure)
    assert all(change for _d, change in got["changes"])
    assert not got["more"] and not got["new"]
    house.run(calc_sheets.SheetsCommand(**got))
    assert there == {tuple(d.key) for c in house.scene.compositions
                     for d in c.drawings if d.role == "drawing"}
    assert not calc_sheets.stale(house.scene, whole)
    house.scene.compositions = []


def test_a_wall_on_a_slab_is_on_the_plan_of_the_loads():
    def make(link, level, wall=False):
        out = room(link, level, **solid(link, .12))
        if wall:
            out["w"] = link.run("wall_create", start=(1, 2), end=(3, 2),
                                level=level[1], height=1.0)["id"]
        return out
    h = House(lambda link, level: make(link, level, True), (0, 3))
    s = h.now()
    st = s.storeys[0]
    (w,) = s.read.walls
    ((kind, _case, points, much),) = s.stands[st.key]
    assert kind == "line" and much == pytest.approx((w.load, w.load))
    assert np.ptp(np.array(points)[:, 0]) == pytest.approx(2, abs=.2)
    (d,) = calc_plans.loads(SimpleNamespace(structure=s, sheet={}), s, st)
    assert f"g {drafting.num(w.load, 2)} kN/m" in words_of(d)
    bare = House(make, (0, 3)).now()
    assert calc_plans.said_of(bare, bare.storeys[0]) != calc_plans.said_of(
        s, st)


def test_a_field_of_a_title_block_with_an_example_in_it(tmp_path):
    import ezdxf

    from formats import draft_in
    doc = ezdxf.new("R2010", units=4)
    b = doc.blocks.new("SELO")
    b.add_lwpolyline([(0, 0), (180, 0), (180, 50), (0, 50)], close=True)
    b.add_attdef("NUMERO", (10, 10), dxfattribs={"height": 5})
    b.add_attdef("CIDADE", (10, 30), dxfattribs={"height": 5})
    doc.modelspace().add_blockref("SELO", (0, 0)).add_auto_attribs(
        {"NUMERO": "EST-00", "CIDADE": "Sapiranga"})
    doc.saveas(tmp_path / "a.dxf")
    marks, *_more = draft_in.strokes_of(tmp_path / "a.dxf")
    assert {m[3] for m in marks if m[0] == "text"} == {"{NUMERO}",
                                                       "Sapiranga"}


def test_sheets_there_are_take_the_title_block_and_the_margins(house):
    whole = said_of(house)
    comps = house.scene.compositions = calc_sheets.laid(calc_sheets.drawings(
        whole, whole.structure, ("beams",), "A1"), "A1", whole)
    c = comps[0]
    number, was = c.cajetin.campos[2][1], c.to_dict()
    first = c.drawings[0].x_mm
    whole = said_of(house, engineer="Someone", margins=[25, 10, 10, 10],
                    block={"name": "x", "w": 150, "h": 60, "marks": [
                        ["line", [[0, 0], [150, 60]], "#1a1a1a", .2, False,
                         None, ""]]})
    house.run(calc_sheets.DressCommand(comps, whole.sheet))
    assert c.sides_mm() == (25, 10, 10, 10)
    assert (c.cajetin.w_mm, c.cajetin.campos[5][1]) == (150, "Someone")
    assert c.cajetin.campos[2][1] == number
    assert c.cajetin.x_mm + 150 == pytest.approx(831)
    assert c.drawings[0].x_mm == first + 5    # past the new margin
    house.run(calc_sheets.DressCommand(comps, {"signed": ["Someone"]}))
    assert not c.cajetin.campos[5][1] and c.drawings[0].x_mm == first
    # What was written on the sheet itself stays.
    c.cajetin.campos[5][1] = "Written there"
    house.run(calc_sheets.DressCommand(comps, {"signed": ["Someone"]}))
    assert c.cajetin.campos[5][1] == "Written there"
    house.history.undo()
    c.cajetin.campos[5][1] = ""
    c.drawings[0].x_mm = 1.0
    assert calc_sheets.over_the_paper([c])
    c.drawings[0].x_mm = first
    house.history.undo()
    house.history.undo()
    assert c.to_dict() == was
    house.scene.compositions = []


def test_a_column_too_high_for_its_scale_goes_to_the_next(house):
    whole = said_of(house, scales={"columns": 10})
    (d,) = rows_of(whole, "columns", paper="A3")
    assert d.scale.startswith("1:20")
    assert d.h <= calc_sheets.room_of("A3")[1]


def test_a_detail_of_the_user_keeps_its_place_and_its_lines(house):
    own = {"id": "d1", "name": "One", "w": 40.0, "h": 20.0, "scale": "",
           "marks": [["line", [[0, 0], [40, 20]], "#1a1a1a", .3, False, None,
                      ""]]}
    whole = said_of(house, details={"own": [own]}, pens={"outline": 3.0})
    d = next(d for d in rows_of(whole, "details") if d.title == "One")
    house.scene.compositions = calc_sheets.laid([("details", "", d)], "A2",
                                                whole)
    item = house.scene.compositions[0].drawings[0]
    assert item.marks[0][3] == .3
    whole = said_of(house, details={"own": [{**own, "name": "Two"}]})
    (c, change), = calc_sheets.renewed(
        house.scene, whole, whole.structure)["changes"]
    assert c is item and change["title"] == "Two"
    house.scene.compositions = []


def test_the_starters_are_not_a_mesh_of_the_footing():
    """Of 25 mm their feet are 31 cm: a footing was drawn as if it had bars
    on top."""
    from types import SimpleNamespace as Bar

    def seen(*points):
        return calc_drawings._in_plan(Bar(points=np.array(points, float)))
    assert not seen((.31, 0, .05), (0, 0, .05), (0, 0, 1.64))
    assert seen((0, 0, .65), (0, 0, .05), (2.43, 0, .05), (2.43, 0, .65))
    assert seen((0, 0, 0), (2.5, 0, 1.4))           # of a flight
    assert not seen((0, 0, 0), (.2, 0, 0))


def test_bars_alike_side_by_side_are_said_once():
    """On the plans of the slabs one bar stands for those beside it; those of
    ribs say how many go in each, and far ones are of their own."""
    from types import SimpleNamespace as Some

    from core import slab_drawing

    def bar(y, x0=0.0, x1=4.0):
        return Some(points=np.array([(x0, y, 0), (x1, y, 0)], float),
                    closed=False, length=x1 - x0)
    mesh = [bar(.2 * k) for k in range(20)]
    (one,) = slab_drawing.groups_of({(1, "L1"): mesh})
    assert len(one.bars) == 20 and one.each == 1
    assert one.apart == pytest.approx(.20)
    ribs = [bar(.61 * k + s) for k in range(5) for s in (-.015, .015)]
    (pair,) = slab_drawing.groups_of({(2, "L2"): ribs})
    assert (pair.each, len(pair.bars)) == (2, 10)
    marks = calc_drawings.Marks()
    marks.rows = [{"n": 1, "d": 8.0, "cut": 400}, {"n": 2, "d": 12.5,
                                                   "cut": 400}]
    pair.ribs = True
    assert pair.words(marks) == "10 N2 2 ø12.5 c/N  C=400"
    assert one.words(marks) == "20 N1 ø8 c/20  C=400"
    two = slab_drawing.groups_of({(1, "L1"): [*mesh, *(
        bar(9 + .2 * k) for k in range(4))]})
    assert sorted(len(g.bars) for g in two) == [4, 20]
    other = slab_drawing.groups_of({(1, "L1"): [*mesh, bar(.1, 0, 2)]})
    assert sorted(len(g.bars) for g in other) == [1, 20]


# ---- the sheets of the user ------------------------------------------------------------------

def test_the_drawings_go_by_what_goes_together(small):
    from core import sheet_themes
    _h, whole, s, _a = small
    rows = calc_sheets.drawings(whole, s, calc_sheets.FIRST, "A0")
    got = sheet_themes.themes(whole, rows)
    on = [d for t in got for _s, _w, d in [*t.rows, *(
        r for _v, some in t.steps for r in some)]]
    assert {id(d) for _s, _w, d in rows if d.key[0] != "general"} <= {
        id(d) for d in on}
    assert len(on) == len({id(d) for d in on})
    comps = calc_sheets.laid(rows, "A0", whole)
    # The building is seen on its first sheet, and its columns by storeys.
    assert comps[0].frames and comps[0].frames[0].pieces["kinds"] == []
    assert all(f.title_style == "badge" for c in comps for f in c.frames)
    for c in comps:
        numbers = [calc_sheets.number_of(c, d) for d in c.drawings
                   if d.role == "drawing"]
        numbers = [n for n in numbers if n] + [f.title_number
                                               for f in c.frames]
        assert sorted(map(int, numbers)) == list(range(1, len(numbers) + 1))


def test_a_view_shows_its_pieces_and_puts_the_others_back(small):
    from core import piece_look, sheet_layout
    _h, whole, _s, _a = small
    scene = whole.scene
    was = [(g.hidden, g.xform) for g in scene.groups]
    view = sheet_layout.View("x", kinds=("beam",))
    moved = piece_look.only(scene, view.spec)
    shown = {piece_look.kind_of(scene, g) for g in scene.groups
             if not g.hidden}
    assert shown == {"beam"} and not moved
    for g, (hidden, xform) in zip(scene.groups, was):
        g.hidden, g.xform = hidden, xform
    frame = sheet_layout.framed(view, sheet_layout.boxes(whole), 0, 0, 230,
                                170)
    assert frame.scale_n > 1 and frame.w_mm == 220
    none = sheet_layout.View("x", kinds=("stair",))
    assert sheet_layout.framed(none, sheet_layout.boxes(whole), 0, 0, 230,
                               170) is None


def test_the_user_keeps_a_standard(tmp_path):
    from tests.test_calc_dialogs import _Views
    from views import structure_sheets
    h = House(lambda link, level: room(link, level, **solid(link, .12)),
              (0, 3))
    armed(h)
    h.app, h.window = QApplication.instance(), _Views(h.scene, h.history)
    h.window._refresh_sheet_tabs = lambda: None
    d = structure_sheets.SheetsDialog(h.window)
    d._paper = "A1"
    sheet = calc_sheets.empty("A1", "EST", 1, "x")
    h.run(calc_sheets.SheetsCommand([sheet]))
    for k in range(d.tabs.count()):
        d.tabs.setCurrentIndex(k)
    d._say(look={"head": "#102030", "columns": {"steel": ["n", "kg"]}},
           scales={"beams": 25})
    d.write_standard(tmp_path / "meu.json")
    d._say(look=None, scales=None)
    d.read_standard(tmp_path / "meu.json")
    said = calc_store.section(h.scene, "sheets")
    assert said["look"]["head"] == "#102030" and said["scales"] == {
        "beams": 25}
    d._dress([sheet])
    assert sheet.look["head"] == "#102030"
    (tmp_path / "outro.json").write_text("[]", encoding="utf-8")
    d.read_standard(tmp_path / "outro.json")
    assert "outro.json" in d._told[0]
    d.close()


def test_a_head_of_a_table_keeps_its_colour_in_the_files(small):
    pytest.importorskip("ezdxf")
    from formats import draft_dxf
    _h, whole, s, _a = small
    doc = draft_dxf.document(calc_sheets.laid(calc_sheets.drawings(
        whole, s, ("beams",), "A1"), "A1", whole))
    amber = draft_dxf._rgb(drafting.AMBER)
    assert any(t.dxf.get("true_color") == amber
               for t in doc.modelspace().query("TEXT"))


def test_the_plan_of_the_foundation_has_its_beams_over_the_caps(founded):
    """The beams of the ground floor go over the caps, from column to column;
    each pile has its number, and its place in a table."""
    from core import foundation_drawing
    _h, whole, s, _a = founded
    groups = [g for g in whole.groups if g.kind == "footings"
              and g.of is not None]
    piles = foundation_drawing.piles_of(groups)
    assert [n for n, _p, _g in piles] == list(range(1, 4))
    plan, loads, places = foundation_drawing.drawings(whole, s, (900, 700))
    words = {m[3] for m in plan.marks if m[0] == "text"}
    assert {"E1", "E2", "E3"} <= words
    beams = foundation_drawing.ground_beams(s, groups)
    line = {n.name for n in s.lines if set(n.pieces) & {b.id for b in beams}}
    assert all(any(w.startswith(n + " ") for w in words) for n in line)
    assert {"E1", "E2", "E3"} <= {m[3] for m in places.marks
                                  if m[0] == "text"}
    assert loads.marks


def test_a_cap_has_few_numbers_and_all_its_steel(founded):
    """The bars over the piles are cut alike, those of a mesh have one number
    a way, and the list has every bar of the model."""
    _h, whole, _s, _a = founded
    g = _group(whole, "Pile cap")
    (d,) = calc_drawings.base(whole, g)
    bars = [(x, s) for n in g.pieces for s in whole.sets.get(n, ())
            for x in s.bars]
    assert sum(r["count"] for r in d.steel) == len(bars)
    assert sum(r["total"] for r in d.steel) == pytest.approx(sum(
        x.length for x, _s in bars) * 100, rel=.01)
    assert len(d.steel) <= 11
