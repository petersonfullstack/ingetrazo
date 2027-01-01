# SPDX-License-Identifier: GPL-3.0-or-later
"""The windows of the slabs, the rafts, the foundations, the walls and the
stairs (views/slab_dialogs.py, field_view.py), used as a person does."""
from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication
from shapely.geometry import box

from core import calc_criteria, calc_design, calc_slab_bars
from core.calc_checks import FAIL, PASS
from tests.test_calc_design import _wait
from tests.test_calc_dialogs import _Views
from tests.test_calc_footings import raft_house
from tests.test_calc_model import House, room, solid, solved
from tests.test_calc_run import keep
from tests.test_calc_walls import basement
from tests.test_steel_code import real
from views import design_dialogs, slab_dialogs
from views.field_view import FieldView

pytestmark = [real, solved]


@pytest.fixture
def shown():
    app = QApplication.instance() or QApplication([])

    def make(h, kind=None):
        h.app, h.window = app, _Views(h.scene, h.history)
        if kind is None:
            return h
        d = kind(h.window)
        d.show()
        return d
    yield make
    for d in app.topLevelWidgets():
        if isinstance(d, design_dialogs.WholeDialog):
            d._changed = d._dirty = False
            d.close()


def armed(h, *kinds):
    w = calc_design.read(h.scene)
    plan = calc_design.Arming(w, [g for g in w.groups
                                  if g.kind in kinds]).work()
    h.run(calc_design.put(h.scene, w, plan))
    return plan


def test_a_map_says_what_is_under_the_mouse():
    QApplication.instance() or QApplication([])
    view = FieldView()
    at = np.array([(x, y) for x in range(5) for y in range(5)], float)
    view.show_map([("L1", box(0, 0, 4, 4), at, at[:, 0] * 10 - 20)], "kNm/m",
                  True)
    assert view.value_at(3, 2) == ("L1", pytest.approx(10))
    assert view.value_at(9, 9) is None
    red, grey, blue = view._colours(np.array([-20.0, 0.0, 20.0]))
    assert red[0] > red[2] and blue[2] > blue[0]
    assert np.ptp(grey) < 1               # nothing is of no hue
    image, _box = view._images[0]
    assert image.width() > 50 and image.pixelColor(2, 2).alpha() == 255


def test_the_mesh_of_a_slab_is_chosen_and_changed(shown):
    h = House(lambda link, level: room(link, level, **solid(link, .12)))
    keep(h)
    armed(h, "slabs")
    d = shown(h, slab_dialogs.SlabsDialog)
    g = d._group()
    for what in slab_dialogs.calc_slabs.MAPS:
        d._show(what)
        d.refresh()
        assert d._view.parts, what
    was = len(d._design.sheets)
    assert not d._changed and d._design.verdict and not d._design.verdict.fails
    # A mesh of the user's, too thin alone: more goes where it lacks.
    d._base = {"face": "low", "bar": ("CA-60", .005), "x": .20, "y": .20}
    d._use_base()
    d.refresh()
    assert d._changed
    assert {s.use for s in d._design.sheets} >= {"mesh", "more"}
    low = [s for s in d._design.sheets if s.use == "mesh"
           and s.face == "low"]
    assert [(s.d, s.apart) for s in low] == [(.005, .20)] * 2
    # One of them opened too much does not pass; filled, it does.
    k = d._design.sheets.index(low[0])
    d._pick(k)
    d.refresh()
    d._change(apart=.33)
    d.refresh()
    assert d._design.verdict.fails
    d._undo()
    d.refresh()
    assert len(d._design.sheets) == was and not d._changed
    d._pick(0)
    d._change(d=.010, steel="CA-50")
    d.refresh()
    d._put("slabs")
    w = calc_design.read(h.scene)
    assert w.made[g.pieces[0]] == calc_design.BY_HAND
    own = calc_slab_bars.sheets_in(g.of, w.sets)
    assert any(s.d == pytest.approx(.010) for s in own)


def test_a_window_follows_the_model(shown):
    """Undone in the model, the bars it shows are those there are again; what
    was changed and not kept stays."""
    h = basement(floor=True, door=False)
    keep(h)
    armed(h, "walls")
    d = shown(h, slab_dialogs.PiecesDialog)
    g = next(g for g in d._groups() if g.kind == "walls")
    d.go(g.key)
    k = next(k for k, r in enumerate(d._design.rods) if r.use == "up")
    many = len(d._design.rods[k].lines)
    d._pick(k)
    d._change("CA-50", .0125, many)
    d._put("others")
    d.refresh()
    assert .0125 in {r.d for r in d._design.rods if r.use == "up"}
    h.history.undo()
    d.refresh()
    assert .0125 not in {r.d for r in d._design.rods if r.use == "up"}
    # Changed here, other forces: held against them at once.
    k = next(k for k, r in enumerate(d._design.rods) if r.use == "up")
    d._pick(k)
    d._change("CA-50", .0125, many)
    was = d._design.verdict
    h.run(calc_criteria.keep_values(h.scene, "soil", weight=25))
    keep(h)
    d.refresh()
    assert d._changed and d._design.verdict is not was
    assert .0125 in {r.d for r in d._design.rods if r.use == "up"}


def test_the_ways_of_arming_a_slab_are_compared(shown):
    h = House(lambda link, level: room(link, level, **solid(link, .12)))
    keep(h)
    armed(h, "slabs")
    d = shown(h, slab_dialogs.SlabsDialog)
    d._compare()
    _wait(h, lambda: d._offers is not None, 60)
    kg = [x.kg for _w, x in d._offers if not x.verdict.fails]
    assert len(d._offers) >= 2 and kg == sorted(kg)
    d._take(d._offers[0][1])
    d.refresh()
    assert d._changed


def test_a_raft_is_in_the_same_window(shown):
    h = raft_house(((-1, -1), (11, -1), (11, 6), (-1, 6)), spring=20000,
                   pressure=150)
    armed(h, "columns", "footings")
    d = shown(h, slab_dialogs.SlabsDialog)
    g = next(g for g in d._groups() if g.kind == "footings")
    d.go(g.key)
    assert d._design.verdict and not d._design.verdict.fails
    d._base = {"face": "high", "bar": ("CA-50", .010), "x": .12, "y": .12}
    d._use_base()
    d.refresh()
    assert not d._design.verdict.fails
    d._put("footings")
    w = calc_design.read(h.scene)
    assert w.look(next(o for o in w.groups if o.key == g.key)
                  ).result == PASS


def test_the_bars_of_a_wall_and_of_its_strip(shown):
    h = basement(floor=True, door=False)
    keep(h)
    armed(h, "walls", "footings")
    d = shown(h, slab_dialogs.PiecesDialog)
    assert len(d._groups()) == 8
    wall = next(g for g in d._groups() if g.kind == "walls")
    d.go(wall.key)
    assert not d._design.verdict.fails
    k = next(k for k, r in enumerate(d._design.rods) if r.use == "up")
    d._pick(k)
    d.refresh()
    many = len(d._design.rods[k].lines)
    d._change(*("CA-50", .0063), many // 4)
    d.refresh()
    assert len(d._design.rods[k].lines) == many // 4
    assert "Least upright bars of a face" in {
        c.name for c in d._design.verdict.fails}
    d._again()
    d.refresh()
    assert not d._design.verdict.fails
    strip = next(g for g in d._groups() if g.kind == "footings")
    d._changed = False
    d.go(strip.key)
    d._pick(0)
    r = d._design.rods[0]
    d._change("CA-50", .010, len(r.lines))
    d.refresh()
    d._put("footings")
    w = calc_design.read(h.scene)
    assert w.made[strip.pieces[0]] == calc_design.BY_HAND


def test_the_main_window_has_every_kind(shown):
    h = basement(floor=True)
    keep(h)
    armed(h, "walls", "footings", "slabs")
    d = shown(h, design_dialogs.DesignDialog)
    d.refresh()
    _wait(h, lambda: d.whole.looking() is None, 60)
    d.refresh()
    assert {g.kind for g, _f in d._rows} == {"walls", "footings", "slabs"}
    for kind in ("walls", "slabs", FAIL):
        d._filter(kind)
        d.refresh()
        assert all(g.kind == kind or kind == FAIL for g, _f in d._shown())
    for g in (next(g for g, _f in d._rows if g.kind == k)
              for k in ("walls", "footings", "slabs")):
        d._open(g)
    found = {type(x).__name__ for x in h.app.topLevelWidgets()
             if x.isVisible()}
    assert {"SlabsDialog", "PiecesDialog"} <= found


def test_the_loads_say_what_is_against_the_walls(shown):
    from PySide6.QtWidgets import QComboBox, QLineEdit
    from views import load_dialogs
    h = basement(door=False)
    d = shown(h, load_dialogs.LoadsDialog)

    def named(kind, name):
        return next(w for w in d.findChildren(kind)
                    if w.accessibleName() == name)
    n = h.ids["w0"]
    name = next(w.name for w in h.now().shells if w.piece == n)
    # Earth on one side and water on the other, both at once.
    combo = named(QComboBox, f"{name} · Water inside")
    combo.setCurrentIndex(1)
    combo.activated.emit(1)
    assert h.now().held["walls"][str(n)] == {"earth": "right",
                                             "liquid": "left"}
    assert {"earth", "liquid"} <= {c.id for c in h.now().cases}
    d.refresh()
    named(QComboBox, f"{name} · Water inside").activated.emit(0)
    d.refresh()
    named(QComboBox, f"{name} · Earth").activated.emit(0)
    assert h.now().held["walls"][str(n)] == {"none": True}
    d.refresh()
    named(QComboBox, f"{name} · Earth").activated.emit(1)
    d.refresh()
    edit = named(QLineEdit, f"{name} · On the ground")
    edit.setText("5")
    edit.editingFinished.emit()
    assert h.now().held["walls"][str(n)] == {"earth": "left", "load": 5.0}
    # What pushes it is in its report, with where it comes from.
    keep(h)
    w = calc_design.read(h.scene)
    g = next(g for g in w.groups if g.pieces == (n,))
    from core import calc_memo
    page = calc_memo.piece(g.name, g.of, None)
    assert "K = 0.5" in page.replace(",", ".") and "γ = 18" in page


def test_every_piece_has_its_report(shown):
    from tests.test_calc_stairs import stair
    d = None
    for h in (raft_house(((-1, -1), (11, -1), (11, 6), (-1, 6)),
                         spring=20000, pressure=150), basement(floor=True),
              stair("u_shaped", waist=.15)):
        keep(h)
        w = calc_design.read(h.scene)
        armed(h, *{g.kind for g in w.groups})
        d = shown(h, design_dialogs.MemoDialog)
        for g in d.whole.groups:
            d.of(g.key)
            assert g.name in d._html and "NBR 6118" in d._html, g.name
            assert d._html.count("<tr>") > 8, g.name
    d.of(next(g.key for g in d.whole.groups if g.kind == "stairs"))
    assert "25·(" in d._html              # what a flight weighs, worked out


def test_a_report_is_kept_as_a_pdf(shown, tmp_path):
    from core import calc_memo
    h = House(lambda link, level: room(link, level, **solid(link, .12)))
    keep(h)
    armed(h, "slabs")
    d = shown(h, design_dialogs.MemoDialog)
    d.of(next(g.key for g in d.whole.groups if g.kind == "slabs"))
    path = tmp_path / "laje.pdf"
    calc_memo.saved(d._html, str(path))
    assert path.read_bytes()[:4] == b"%PDF" and path.stat().st_size > 5000


def test_what_walls_strips_and_rafts_were_designed_for_is_kept():
    for h, kinds in (
            (basement(floor=True, door=False), ("walls", "footings")),
            (raft_house(((-1, -1), (11, -1), (11, 6), (-1, 6)), spring=20000,
                        pressure=150), ("footings",))):
        keep(h)
        armed(h, *kinds)
        w = calc_design.read(h.scene)
        mine = [g for g in w.groups if g.kind in kinds and g.of is not None
                and not g.why]
        assert mine
        for g in mine:
            assert calc_design.forces(g) and not w.moved(g), g.name


def test_a_mesh_is_changed_in_every_way_and_comes_back(shown):
    """Another size between, other places, other bends, in two bands and one
    again: what is put in the model is read as it was."""
    h = House(lambda link, level: room(link, level, **solid(link, .12)))
    keep(h)
    armed(h, "slabs")
    d = shown(h, slab_dialogs.SlabsDialog)

    def pick(**want):
        d._chosen = next(k for k, s in enumerate(d._design.sheets) if all(
            getattr(s, n) == v for n, v in want.items()))
        d.refresh()
        return d._design.sheets[d._chosen]
    s = pick(use="mesh", face="low")
    many, apart = len(s.bars()), s.apart
    d._mix(("CA-50", .010))
    d.refresh()
    sheets = d._design.sheets
    k = calc_slab_bars.mate(sheets, d._chosen)
    assert sheets[k].d == .010 and sheets[d._chosen].apart == 2 * apart
    assert abs(len(sheets[k].bars()) + len(sheets[d._chosen].bars())
               - many) <= 1
    d._change(apart=.30)
    d.refresh()
    assert {d._design.sheets[j].apart for j in (d._chosen, calc_slab_bars.mate(
        d._design.sheets, d._chosen))} == {.30}
    d._mix(None)
    d.refresh()
    s = d._design.sheets[d._chosen]
    assert s.apart == .15 and calc_slab_bars.mate(
        d._design.sheets, d._chosen) is None
    # Half a metre less at its start, and bent there alone.
    was = s.spans()[0]
    d._limit(0, 0)((was[0] - d._zero(s)[0] + .5) * 100)
    d.refresh()
    s = d._design.sheets[d._chosen]
    assert s.spans()[0] == pytest.approx((was[0] + .5, was[1]), abs=2e-3)
    d._change(leg=.0, leg_far=.07)
    d.refresh()
    n = len(d._design.sheets)
    d._part()
    d.refresh()
    assert len(d._design.sheets) == n + 1
    d._join()
    d.refresh()
    assert len(d._design.sheets) == n
    s = d._design.sheets[d._chosen]
    for what in ("bars", "sag"):
        d._show(what)
        d.refresh()
    d._sag_line()
    x0, y0, x1, y1 = d._floor(d._group()).fields[0].area.bounds
    d._pointed(x0 + .2, (y0 + y1) / 2)
    d._pointed(x1 - .2, (y0 + y1) / 2)
    d.refresh()
    assert "l/" in d._sagged(d._floor(d._group()), d._design.verdict)
    d._put("slabs")
    back = calc_slab_bars.sheets_in(d._floor(d._group()), {
        n: calc_design.read(h.scene).sets.get(n, ())
        for n in d._group().pieces})
    assert any(b.legs == pytest.approx((0, .07)) and b.apart == s.apart
               and b.region.bounds == pytest.approx(s.region.bounds, abs=.01)
               for b in back)


def test_the_way_of_a_slab_by_a_beam_and_by_two_points(shown):
    from views import load_dialogs
    h = House(lambda link, level: room(link, level, **solid(link, .12)))
    d = shown(h, load_dialogs.StructureDialog)
    d.tabs.setCurrentIndex(2)
    p = d.structure.panels[0]
    d.pick(p.piece)
    d.refresh()
    beam = next(b for b in d.structure.bars.values() if b.kind == "beam"
                and abs(b.b[0] - b.a[0]) < .01)
    d._way = "along"
    d.pick(beam.piece)
    d.refresh()

    def turn():
        return h.now().held["slabs"][str(p.piece)]["turn"]
    assert turn() == pytest.approx(90)
    d._way = []
    d._shown_way(1, 1)
    d._shown_way(3, 3)
    assert turn() == pytest.approx(45)
    keep(h)
    f = next(g for g in calc_design.read(h.scene).groups
             if g.kind == "slabs").of.fields[0]
    assert f.turn == pytest.approx(45)
    d.close()


def test_a_stair_is_set_out_flight_by_flight(shown):
    from tests.test_calc_stairs import stair
    from views import stair_dialogs
    h = shown(stair("u_shaped", landings=False))
    d = stair_dialogs.StairDialog(h.window)
    d._lay(tread=.28, risers=18, gap=.3)
    d.refresh()
    assert d.check["risers"] == 18 and d.check["tread"] == pytest.approx(.28)
    d._to_type(width=1.5, waist=.16)
    d.refresh()
    assert (d.kind["width"], d.kind["build"]["waist"]) == (1.5, .16)
    d._shaped("Free")
    d.refresh()
    assert [r["treads"] for r in d.check["runs"]] == [8, 8]
    d._more()
    d.refresh()
    d._leg(1, bend=90.0, joined=True)
    d.refresh()
    assert len(d.check["runs"]) == 3 and d.check["runs"][1]["center"]
    d._alike(90.0)
    d.refresh()
    assert len(d.check["runs"]) == 3
    assert len(h.now().read.stairs[0].plates) == 5
    d.close()


def test_a_foundation_whose_column_is_gone_is_listed_too():
    h = raft_house(((-1, -1), (11, -1), (11, 6), (-1, 6)), spring=20000,
                   pressure=150)
    w = None
    keep(h)
    w = calc_design.read(h.scene)
    for g in w.groups:
        if g.kind == "footings":
            g.of.posts = []
            assert isinstance(calc_design.forces(g), str)
