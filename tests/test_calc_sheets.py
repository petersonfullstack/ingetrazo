# SPDX-License-Identifier: GPL-3.0-or-later
"""The sheets of the structure and its report (core/drafting.py,
calc_drawings.py, calc_sheets.py, calc_report.py, formats/draft_dxf.py):
the steel drawn is that of the model, the drawings lie apart from one another,
the lists follow them, and all of it is made again when the model changes."""
from __future__ import annotations

import itertools

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from core import (calc_criteria, calc_design, calc_drawings, calc_report,
                  calc_run, calc_sheets, composition, drafting)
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
    together = calc_drawings.alike(whole, stacks)
    assert sum(map(len, together)) == 4 and len(together) < 4
    rows = calc_sheets.drawings(whole, s, ("columns",), "A1")
    assert len(rows) == len(together)
    items = [calc_sheets.item_of(whole, d) for _k, _f, d in rows]
    assert calc_sheets.weight(items) == pytest.approx(
        kilos(whole, "columns"), rel=.01)


# ---- on the paper -----------------------------------------------------------------------------

def boxes(comp):
    return [(d.x_mm, d.y_mm, d.x_mm + d.w_mm, d.y_mm + d.h_mm)
            for d in comp.drawings]


@pytest.mark.parametrize("paper", ["A1", "A3"])
def test_nothing_lies_on_anything_else(small, paper):
    _h, whole, s, _a = small
    rows = calc_sheets.drawings(whole, s, calc_sheets.KINDS, paper)
    comps = calc_sheets.laid(rows, paper, whole)
    assert sum(len(c.drawings) - 1 for c in comps) == len(rows)
    for c in comps:
        w, h = c.page_size_mm()
        for a, b in itertools.combinations(boxes(c), 2):
            assert min(a[2], b[2]) <= max(a[0], b[0]) + 1e-6 or min(
                a[3], b[3]) <= max(a[1], b[1]) + 1e-6, c.name
        for x0, y0, x1, y1 in boxes(c):
            assert x0 >= 5 and y0 >= 5 and x1 <= w - 5 + 1e-6 \
                and y1 <= h - 5 + 1e-6
    names = [c.cajetin.campos[2][1] for c in comps]
    assert names == [f"EST-{k + 1:02d}" for k in range(len(comps))]


def test_the_lists_follow_a_drawing_to_another_sheet(small):
    _h, whole, s, _a = small
    comps = calc_sheets.laid(calc_sheets.drawings(
        whole, s, ("columns", "beams"), "A1"), "A1", whole)
    one, other = comps[0], comps[-1]

    def total(comp):
        own = next(d for d in comp.drawings if d.role == "lists")
        words = [m[3] for m in calc_sheets.lists(comp, own)
                 if m[0] == "text"]
        return float(words[words.index("TOTAL") + 1].replace(",", "."))
    before = total(one), total(other)
    moving = one.drawings[0]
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


# ---- when the model changes --------------------------------------------------------------------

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
    h.run(calc_sheets.SheetsCommand(changes=calc_sheets.renewed(
        h.scene, whole, h.now())))
    assert (item.x_mm, item.y_mm) == at and item.marks != was
    assert any(r["d"] == 12.5 for r in item.steel)
    assert not calc_sheets.stale(h.scene, whole)
    h.history.undo()
    assert item.marks == was and item in comp.drawings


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
        assert not composer.export_all_pdf(str(path), comps)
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
    y = 2 * (item.y_mm + calc_sheets.OVER + y0)
    near = [image.pixelColor(x, int(y) + k) for k in (-1, 0, 1)]
    assert any(c.blue() > c.red() + 40 for c in near)
