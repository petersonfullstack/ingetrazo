# SPDX-License-Identifier: GPL-3.0-or-later
"""The sheets the user makes from the navigator: what is put on them, at
which scale it is, the dimensions that hold to it, and how they follow the
model."""
from __future__ import annotations

from types import SimpleNamespace as Plain

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from core import (calc_design, calc_lifts, calc_sheets, drafting,
                  sheet_props, sheet_views)
from core.composition import DesenhoItem, MarcoVista
from tests.test_calc_model import House, room, solid
from tests.test_calc_sheets import armed, said_of


@pytest.fixture(scope="module")
def house():
    h = House(lambda link, level: room(link, level, **solid(link, .12)),
              (0, 3))
    armed(h)
    return h


@pytest.fixture
def shelf(house):
    shelf = sheet_views.Shelf(house.scene)
    assert shelf.load() and shelf.ready()
    yield shelf
    said_of(house)


def a_sheet():
    return calc_sheets.empty("A1", "EST", 1, "x")


def test_the_navigator_lists_every_drawing_and_each_goes_on_a_sheet(shelf):
    comp, branches = a_sheet(), shelf.branches()
    kinds = {b["kind"].partition(":")[2] for b in branches}
    assert {"forms", "beams", "columns", "slabs", "cuts"} <= kinds
    for branch in branches:
        assert branch["views"], branch["name"]
        for view in branch["views"]:
            item = sheet_views.item_for(shelf.scene, shelf, comp, view["key"])
            assert item is not None, view["name"]
            assert view["name"].startswith(item.title) or item.title \
                .startswith(view["name"]), view["name"]
    for view in sheet_views.threes(shelf.whole):
        item = sheet_views.item_for(shelf.scene, shelf, comp, view["key"])
        assert isinstance(item, MarcoVista), view["name"]
    for view in sheet_views.tables():
        assert sheet_views.item_for(shelf.scene, shelf, comp, view[
            "key"]).role == "table"


def test_the_top_of_the_building_has_its_views_in_3d(monkeypatch):
    """A machine room, and a tank over it whose columns are 88 cm high: a
    view as far as each, and one with the whole of them."""
    monkeypatch.setattr(calc_sheets, "_details", lambda _whole: [])
    at = [("A", 0.0, 100), ("B", 3.0, 100), ("C", 4.8, 10), ("D", 5.7, 5),
          ("E", 6.9, 5)]
    whole = Plain(groups=[], storeys={}, structure=Plain(
        storeys=[Plain(key=n, name=n, z=z, flat=True) for n, z, _a in at],
        panels=[Plain(storey=n, area=Plain(area=a)) for n, _z, a in at],
        shells=[Plain(z=(5.7, 6.9))], cases=[], read=Plain(columns=[
            Plain(z=z) for z in ((-.8, 0.0), (0.0, 3.0), (3.0, 4.8),
                                 (4.8, 5.7), (5.7, 6.9))])))
    got = [v["key"] for v in sheet_views.threes(whole)]
    assert [k[2] for k in got if k[1] == "to"] == ["B", "C", "D", "E"]
    assert [k[2] for k in got if k[1] == "top"] == ["all", "C", "D"]
    top = sheet_views.three_view(whole, ("three", "top", "all")).spec
    assert top["z"][0] == 3.0 and top["z"][1] > 6.9


def beam(shelf):
    key = next(v["key"] for b in shelf.branches() if b["kind"]
               == "piece:beams" for v in b["views"])
    return shelf.item(key)


def test_a_drawing_has_a_scale_of_its_own(shelf):
    """Drawn again: its words are as high and say the same, and it is
    larger."""
    item = beam(shelf)
    wide = item.w_mm
    change = sheet_views.rescaled(shelf.scene, shelf, item, 25)
    before = sorted(m[3] for m in item.marks if m[0] == "text")
    high = {m[4] for m in item.marks if m[0] == "text"}
    assert change["scale"].startswith("1:25") and change["w_mm"] > wide
    assert change["own"]["scale"] == 25
    assert sorted(m[3] for m in change["marks"] if m[0] == "text") == before
    assert {m[4] for m in change["marks"] if m[0] == "text"} == high
    for k, v in change.items():
        setattr(item, k, v)
    comp = a_sheet()
    comp.drawings.append(item)
    shelf.scene.compositions = [comp]
    sheet_views.bring_up(shelf.scene, shelf, comp)
    assert item.scale.startswith("1:25")  # and it stays
    shelf.scene.compositions = []


def test_a_dimension_reads_the_scale_of_the_part_it_is_on(shelf):
    from views import sheet_drawing
    item = beam(shelf)
    item.x_mm = item.y_mm = 40.0
    x0, y0 = item.x_mm + item.inset[0], item.y_mm + item.inset[1]
    bar = max((m for m in item.marks if m[0] == "line"
               and m[2] == drafting.BAR), key=lambda m: np.ptp([
                   p[0] for p in m[1]]))
    (ax, ay), (bx, by) = min(bar[1]), max(bar[1])
    assert calc_sheets.scale_at(item, x0 + ax, y0 + ay) == 50
    cut = next(z for z in item.zones if z[4] == 20)
    assert calc_sheets.scale_at(item, x0 + cut[0] + 5, y0 + 20) == 20
    # The long bar, from end to end, as the drawing itself says it.
    said = {m[3] for m in item.marks if m[0] == "text"
            and m[5] == drafting.DIM}
    assert f"{abs(bx - ax) * 50 / 10:.0f}" in said
    hit = sheet_drawing.nearest([item], x0 + ax + .4, y0 + ay + .3, 2.0)
    assert hit[:2] == pytest.approx((x0 + ax, y0 + ay), abs=.01)
    # The drawing moves, and what holds to it goes along.
    at, item.x_mm = hit[2], item.x_mm + 30
    assert sheet_drawing.held(item, at, hit[:2])[0] == pytest.approx(
        hit[0] + 30, abs=.01)


def test_the_words_of_a_bar_go_to_another_place_and_say_the_same(shelf):
    item = beam(shelf)
    name, m = calc_sheets.words_of(item)[0]
    item.own = {"moved": {name: [12.0, -5.0]}}
    placed = [x for x in calc_sheets.placed_words(item) if x[0] == "text"
              and x[3] == m[3]]
    assert placed[0][1:3] == [m[1] + 12.0, m[2] - 5.0]
    change = sheet_views.rescaled(shelf.scene, shelf, item, 25)
    assert change["own"]["moved"] == item.own["moved"]


def test_a_sheet_follows_a_column_that_leaves_the_others(house, shelf):
    comp = a_sheet()
    key = next(v["key"] for b in shelf.branches()
               if b["kind"] == "piece:columns" for v in b["views"])
    item = shelf.item(key)
    sheet_views.put_at(comp, item, 200, 200)
    comp.drawings.append(item)
    comp.seen = sheet_views.mark(house.scene)
    house.scene.compositions = [comp]
    assert not sheet_views.late(house.scene, comp)
    on = set(item.pieces)
    whole = shelf.whole
    g = next(g for g in whole.groups if g.kind == "columns"
             and set(g.pieces) & on)
    house.run(calc_design.put(house.scene, whole, calc_design.Plan(columns=[
        (g, [(g.of[0], calc_lifts.Arm("CA-50", .016, (2, 2), (
            "CA-60", .005), .15))])]), True))
    assert sheet_views.late(house.scene, comp) and not shelf.ready()
    n, gone, why = sheet_views.bring_up(house.scene, shelf, comp)
    assert n and not gone and not why
    now = {n for d in comp.drawings for n in d.pieces}
    assert now == on and len(comp.drawings) > 1
    assert not sheet_views.late(house.scene, comp)
    house.history.undo()
    house.scene.compositions = []


def test_the_properties_of_a_sheet_and_of_a_table(shelf):
    comp = a_sheet()
    rows = {r.name: r for s in sheet_props.sheet_sections(comp)
            for r in s.rows}
    rows["Number"].change("EST-07").do()
    assert comp.cajetin.campos[2][1] == "EST-07"
    assert comp.name.startswith("EST-07")
    block = comp.cajetin
    sheet_props.repapered(comp, "A0", True).do()
    w, h = comp.page_size_mm()
    assert (block.x_mm + block.w_mm, block.y_mm + block.h_mm) == (
        w - 10, h - 10)
    comp.drawings.append(beam(shelf))
    table = sheet_views.table_item(shelf, comp, "steel")
    comp.drawings.append(table)
    rows = {r.name: r for s in sheet_props.item_sections(
        shelf.scene, shelf, comp, table) for r in s.rows}
    rows["Title"].change("MY STEEL").do()
    assert sheet_props.title_of(table) == "MY STEEL"
    rows["Shape of the bar"].change(False).do()
    assert "form" not in table.table["columns"]


def test_a_drawing_that_does_not_pass_says_so_and_then_not(shelf):
    item = beam(shelf)
    top, high = item.inset[1], item.h_mm
    assert calc_sheets.stamped(item, True) and item.stamp
    assert item.inset[1] > top and item.h_mm > high
    assert not calc_sheets.stamped(item, True)
    assert calc_sheets.stamped(item, False) and not item.stamp
    assert (item.inset[1], item.h_mm) == (top, high)


def test_two_stairs_of_the_same_name_are_two_drawings():
    from types import SimpleNamespace

    from core import calc_drawings
    a, b = (SimpleNamespace(kind="stairs", name="S", storey="", pieces=(n,))
            for n in (4, 9))
    assert calc_drawings.place_of(a) != calc_drawings.place_of(b)


def test_a_sheet_is_made_and_filled_in_the_window(house, tmp_path):
    """As the user does it: the cross of the navigator, a drawing dropped on
    the sheet, its scale, the PDF, and the sheet taken away."""
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QDragEnterEvent, QDropEvent
    from formats import igz
    from views.main_window import MainWindow
    from views.navigator import NavigatorTree
    path = tmp_path / "casa.igz"
    igz.save_scene(house.scene, path)
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    try:
        scene = win.viewport.scene
        igz.load_into(scene, path)
        from core import bim_link
        assert bim_link.of(scene).asleep() is None
        nav, page = win.navigator_dock.navigator, win.tray.page
        win._read_structure()
        nav.refresh()

        def row(branch, k=0):
            tops = [nav.tree.topLevelItem(i)
                    for i in range(nav.tree.topLevelItemCount())]
            top = next(t for t in tops if t.data(0, NavigatorTree.KEY)[1]
                       == branch)
            return top if k is None else top.child(k)
        nav._add(row("Sheet", None))
        comp, = scene.compositions
        assert page.sheet is comp and not comp.frames and not comp.made
        data = nav.tree.mimeData([row("piece:beams")])
        view = win._composer._view
        spot = QPointF(view.mapFromScene(QPointF(250, 200)))
        for make, at in ((QDragEnterEvent, spot.toPoint()),
                         (QDropEvent, spot)):
            app.sendEvent(view.viewport(), make(
                at, Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier))
        app.processEvents()
        item, = comp.drawings
        assert item.role == "drawing" and item.key[0] == "beams"
        assert page.desk.picked() is item and win.tray.elements.concerns()
        scale = next(r for s in sheet_props.item_sections(
            scene, sheet_views_shelf(scene), comp, item) for r in s.rows
            if r.change is not None and r.kind == "choice")
        assert win.tray.elements.run(scale.change(25))
        assert item.scale.startswith("1:25")
        page.desk.final()
        out = tmp_path / "s.pdf"
        win._composer.export_all_pdf(str(out), [comp])
        assert out.stat().st_size > 1000
        win._on_undo()                    # of the sheet, not of the model
        assert item.scale.startswith("1:50") and comp.seen == ""
        # A measure is of one drawing, at its scale: none between two, out
        # of them or on the model in 3D.
        page.desk.put(next(v["key"] for b in nav.branches()
                           if b["kind"] == "piece:beams"
                           for v in b["views"][1:]), 250, 400)
        page.desk.put(("three", "all"), 600, 200)
        other, frame = comp.drawings[1], comp.frames[0]

        def spot(one, by=12.0):
            return one.x_mm + one.inset[0] + by, one.y_mm + one.inset[1] + 20
        scale = win._composer._drawing_scale
        assert scale(spot(item), spot(item, 40)) == 50
        assert scale(spot(item), spot(other)) == 0
        assert scale(spot(item), (item.x_mm - 9, item.y_mm)) == 0
        assert scale((frame.x_mm + 9, frame.y_mm + 9), (
            frame.x_mm + 50, frame.y_mm + 9)) == 0
        win._composer.tool_mode = "cota"
        ct = win._composer._new_cota(spot(item), spot(other), 8.0)
        assert ct.label() == "not to scale"
        win._composer.tool_mode = "select"
        # Opened again from its file, the cross makes another.
        igz.save_scene(scene, path)
        again = MainWindow()
        try:
            igz.load_into(again.viewport.scene, path)
            assert bim_link.of(again.viewport.scene).asleep() is None
            again.new_sheet()
            assert len(again.viewport.scene.compositions) == 2
        finally:
            again._saved_version = again.viewport.scene.version
            again.close()
        page.close_page()
        assert page.sheet is None and win._composer._canvas_area \
            .parentWidget() is win._composer._splitter
    finally:
        win._saved_version = win.viewport.scene.version
        win.close()


def sheet_views_shelf(scene):
    from views.sheet_page import shelf_of
    return shelf_of(scene)


@pytest.mark.parametrize("kind", ["columns", "slabs", "isolines", "forms"])
def test_another_scale_keeps_every_piece_and_its_steel(shelf, kind):
    """One of four columns alike, drawn larger, is still of the four."""
    key = next(v["key"] for b in shelf.branches()
               if b["kind"] == f"piece:{kind}" for v in b["views"])
    item = shelf.item(key)
    change = sheet_views.rescaled(shelf.scene, shelf, item, 25)
    assert change["scale"].startswith("1:25")
    assert set(change["pieces"]) == set(item.pieces)
    assert sum(r["total"] for r in change["steel"]) == sum(
        r["total"] for r in item.steel)


def test_what_was_not_calculated_again_is_not_said_to_be_up_to_date(house):
    from core import calc_loads
    shelf, comp = sheet_views.Shelf(house.scene), a_sheet()
    assert shelf.load()
    comp.drawings.append(beam(shelf))
    comp.seen = sheet_views.mark(house.scene) + sheet_views.CHECKED
    house.scene.compositions = [comp]
    house.run(calc_loads.keep(house.scene, "storeys", "n1", use="club.dance",
                              finish="none"))
    assert sheet_views.late(house.scene, comp)
    assert sheet_views.finished(house.scene, shelf, comp)
    assert not sheet_views.final(house.scene, comp)
    house.history.undo()
    assert not sheet_views.finished(house.scene, shelf, comp)
    assert sheet_views.final(house.scene, comp)
    house.scene.compositions = []


def test_the_title_of_the_user_stays(house, shelf):
    comp, item = a_sheet(), beam(shelf)
    comp.drawings.append(item)
    row = next(r for s in sheet_props.item_sections(
        house.scene, shelf, comp, item) for r in s.rows
        if r.name == "Title")
    row.change("BEAM OF THE CLIENT").do()
    change = sheet_views.rescaled(house.scene, shelf, item, 25)
    assert change["title"] == "BEAM OF THE CLIENT"
    plan = next(v["id"] for v in house.scene.bim.query("views_list")
                if v["category"] == "floor_plan")
    view = sheet_views.view_item(house.scene.bim, plan)
    view.title, view.own, view.stamp = "MINE", {"title": "MINE"}, "gone"
    comp.drawings.append(view)
    sheet_views.refresh_views(house.scene, comp)
    assert view.title == "MINE" and not view.stamp


def test_a_table_put_first_grows_with_what_comes(shelf):
    comp = a_sheet()
    table = sheet_views.table_item(shelf, comp, "steel")
    comp.drawings.append(table)
    small = table.h_mm
    comp.drawings.append(beam(shelf))
    sheet_views.regrow(comp)
    assert table.h_mm > small


def test_the_words_moved_stay_when_the_bar_is_another(shelf):
    item = beam(shelf)
    name, m = calc_sheets.words_of(item)[0]
    item.own = {"moved": {name: [9.0, 9.0]}}
    at = item.marks.index(m)
    other = [*m[:3], m[3].replace("ø10", "ø16"), *m[4:]]
    item.marks = [*item.marks[:at], other, *item.marks[at + 1:]]
    assert [x for x in calc_sheets.placed_words(item) if x[0] == "text"
            and x[3] == other[3]][0][1] == m[1] + 9.0


def test_the_sheets_are_listed_without_the_engine():
    from types import SimpleNamespace

    from core import project_views
    scene = SimpleNamespace(compositions=[a_sheet()], calc_results=None)
    row, = project_views.with_sheets([], scene, sheet_views.Shelf(scene))
    assert row["kind"] == "Sheet" and len(row["views"]) == 1


def test_a_dimension_goes_out_in_the_strokes_of_the_sheet():
    from core.composition import CotaItem
    comp = a_sheet()
    lines = sum(m[0] == "line" for m in calc_sheets.sheet_marks(comp))
    comp.cotas.append(CotaItem(x_mm=100, y_mm=100, dx_mm=80, scale_n=50,
                               sep_mm=-8))
    marks = calc_sheets.sheet_marks(comp)
    assert comp.cotas[0].label() in [m[3] for m in marks if m[0] == "text"]
    assert sum(m[0] == "line" for m in marks) >= lines + 5
    assert not calc_sheets.not_in_files([comp])


def test_a_view_of_the_project_goes_on_a_sheet_and_to_a_file(house):
    pytest.importorskip("ezdxf")
    from formats import draft_dxf
    link = house.scene.bim
    plan = next(v["id"] for v in link.query("views_list")
                if v["category"] == "floor_plan")
    item = sheet_views.view_item(link, plan)
    larger = sheet_views.view_item(link, plan, 25)
    assert item.role == "view" and larger.w_mm > item.w_mm
    comp = a_sheet()
    comp.drawings = [item]
    assert calc_sheets.number_of(comp, item) == "1"
    bare = a_sheet()
    some = len(draft_dxf.document([comp], None, link).modelspace())
    assert some > len(draft_dxf.document([bare], None, link).modelspace()) + 9
    assert isinstance(item, DesenhoItem)
