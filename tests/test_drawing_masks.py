# SPDX-License-Identifier: GPL-3.0-or-later
"""The drawings under the storeys (core/drawing_masks.py) and their window
(views/mask_dialog.py)."""
from __future__ import annotations

from pathlib import Path

import ezdxf
import numpy as np
import pytest
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication

from core import calc_design, calc_drawings, calc_sheets, calc_store, drawing_masks, levels
from core.history import CommandRejected, History, SetPluginDataCommand
from core.scene import Scene
from formats import igz
from tests.test_calc_beams import solved
from tests.test_calc_model import House, room, solid
from tests.test_calc_run import keep
from tests.test_steel_code import real


def plan(path: Path, side=4000.0, far=(0.0, 0.0), walls=True) -> Path:
    """A square room in millimetres, with its door in a block."""
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 4
    m = doc.modelspace()
    x, y = far
    for name in ("WALLS", "AXES"):
        doc.layers.add(name)
    if walls:
        m.add_lwpolyline([(x, y), (x + side, y), (x + side, y + side),
                          (x, y + side)], close=True,
                         dxfattribs={"layer": "WALLS"})
    m.add_line((x + side / 2, y), (x + side / 2, y + side),
               dxfattribs={"layer": "AXES"})
    door = doc.blocks.new("DOOR")
    door.add_line((0, 0), (800, 0))
    m.add_blockref("DOOR", (x + 1000, y), dxfattribs={"layer": "WALLS"})
    doc.saveas(path)
    return path


class Doc:
    def __init__(self) -> None:
        self.scene = Scene()
        self.history = History(self.scene)
        self.run(SetPluginDataCommand(levels.KEY, levels.payload(
            [{"id": f"n{k}", "name": f"N{k}", "z": 3.0 * k}
             for k in range(3)])))

    def run(self, step) -> None:
        assert self.history.execute(step), (self.history.last_rejected,
                                            self.history.last_error)

    @property
    def one(self):
        (g,) = drawing_masks.of(self.scene)
        return g

    def box(self, level="n1") -> list:
        p = np.concatenate(drawing_masks.lines(self.scene, level)).reshape(
            -1, 2)
        return [round(float(v), 3) for v in (*p.min(0), *p.max(0))]


@pytest.fixture
def doc(tmp_path):
    d = Doc()
    d.path = plan(tmp_path / "floor.dxf")
    d.run(drawing_masks.AddMask(d.scene, "n1", d.path, d.path, .001))
    return d


def test_a_drawing_lies_under_its_level_locked(doc):
    g = doc.one
    assert g.locked and g.xform.column(3).z() == 3
    assert [c.name for c in g.children] == ["AXES", "WALLS"]
    assert doc.box() == [0, 0, 4, 4]
    assert drawing_masks.lines(doc.scene, "n2") == []
    # Points are caught on it, and it is not picked.
    assert doc.scene.group_snappable(g) and not doc.scene.entity_selectable(g)
    # The tags of the file are not put among those of the document.
    assert not {"WALLS", "AXES"} & {ly.name for ly in doc.scene.layers}
    doc.history.undo()
    assert not drawing_masks.of(doc.scene)
    doc.history.redo()
    assert doc.box() == [0, 0, 4, 4]


def test_read_again_it_stays_as_it_was_put(doc):
    doc.run(drawing_masks.show(doc.one, {"AXES"}))
    doc.run(drawing_masks.sized(doc.one, 4.0, 5.0))
    doc.run(drawing_masks.moved(doc.one, (0, 0), (10, 2), 90))
    assert doc.box() == [5, 2, 10, 7]
    uid = doc.one.uid
    plan(doc.path, side=6000.0)
    doc.run(drawing_masks.again(doc.one, doc.path))
    assert doc.box() == [2.5, 2, 10, 9.5]
    g = doc.one
    assert g.uid == uid and g.locked
    assert [c.hidden for c in g.children] == [True, False]
    assert sum(len(p) for p in drawing_masks.lines(doc.scene, "n1")) >= 4
    doc.history.undo()
    assert doc.box() == [5, 2, 10, 7]


def test_a_survey_keeps_its_place_when_its_corner_moves(tmp_path):
    d = Doc()
    path = plan(tmp_path / "far.dxf", far=(5e8, 7e8))
    d.run(drawing_masks.AddMask(d.scene, "n1", path, path, .001))
    own = d.one.ext[drawing_masks.KEY]
    assert own["offset"][0] == 500000
    x0, y0, x1, y1 = d.box()
    # A line far to the left: the corner of the file is another.
    doc = ezdxf.readfile(path)
    doc.modelspace().add_line((5e8 - 9000, 7e8), (5e8, 7e8), dxfattribs={
        "layer": "WALLS"})
    doc.saveas(path)
    d.run(drawing_masks.again(d.one, path))
    assert d.one.ext[drawing_masks.KEY]["offset"][0] == 499991
    a0, b0, a1, b1 = d.box()
    assert (a0, a1, b0, b1) == pytest.approx((x0 - 9, x1, y0, y1), abs=2e-3)


def test_three_drawings_of_one_survey_lie_as_they_do_there(tmp_path):
    """Whatever their order and their levels."""
    d = Doc()
    for name, x, level in (("a", 0, "n1"), ("b", 37, "n2"), ("c", 80, "n0")):
        path = plan(tmp_path / f"{name}.dxf", far=(350e6 + x * 1e3, 7.4e9))
        d.run(drawing_masks.AddMask(d.scene, level, path, path, .001))
    assert [d.box(f"n{k}")[0] for k in (1, 2, 0)] == pytest.approx(
        [0, 37, 80], abs=.01)
    for _k in range(3):
        d.history.undo()
    assert drawing_masks.survey(d.scene) == ()


def test_other_levels_and_what_is_refused(doc):
    doc.run(drawing_masks.copied(doc.scene, doc.one, "n2"))
    two = drawing_masks.of(doc.scene)
    assert [g.xform.column(3).z() for g in two] == [6, 3]
    assert two[0].uid != two[1].uid
    doc.run(drawing_masks.to_level(doc.scene, two[0], "n0"))
    assert doc.box("n0") == [0, 0, 4, 4]
    low = drawing_masks.of(doc.scene)[-1]
    assert low.xform.column(3).z() == 0
    doc.run(drawing_masks.visible(low, False))
    assert drawing_masks.lines(doc.scene, "n0") == []
    doc.run(drawing_masks.remove([drawing_masks.of(doc.scene)[-1]]))
    assert len(drawing_masks.of(doc.scene)) == 1
    with pytest.raises(CommandRejected):
        drawing_masks.to_level(doc.scene, doc.one, "no such")
    with pytest.raises(CommandRejected):
        drawing_masks.sized(doc.one, 0.0, 4.0)


def test_it_goes_up_and_down_with_its_level(doc):
    def heights(*z):
        doc.run(SetPluginDataCommand(levels.KEY, levels.payload(
            [{"id": f"n{k}", "name": f"N{k}", "z": v}
             for k, v in enumerate(z)])))
    heights(0.0, 3.5, 6.5)
    assert doc.one.xform.column(3).z() == 3.5
    doc.run(drawing_masks.to_level(doc.scene, doc.one, "n2"))
    assert doc.one.xform.column(3).z() == 6.5
    doc.history.undo()
    doc.history.undo()
    assert doc.one.xform.column(3).z() == 3


def test_one_that_says_no_height_is_where_it_stands(doc):
    del doc.one.ext[drawing_masks.KEY]["z"]
    assert drawing_masks.follow(doc.scene) == []
    doc.run(drawing_masks.to_level(doc.scene, doc.one, "n2"))
    assert doc.one.xform.column(3).z() == 6


def test_it_is_kept_in_the_document(doc, tmp_path):
    doc.run(drawing_masks.show(doc.one, {"AXES"}))
    path = tmp_path / "a.igz"
    igz.save_scene(doc.scene, path)
    back = Scene()
    igz.load_into(back, path)
    (g,) = drawing_masks.of(back)
    assert g.ext == doc.one.ext and g.locked
    assert [c.hidden for c in g.children] == [True, False]
    plan(doc.path, side=2000.0)
    History(back).execute(drawing_masks.again(g, doc.path))
    p = np.concatenate(drawing_masks.lines(back, "n1")).reshape(-1, 2)
    assert p.max() == pytest.approx(2)


@real
def test_the_window_of_the_drawings(tmp_path):
    from tests.test_calc_dialogs import _Views
    from views.mask_dialog import MasksDialog
    QApplication.instance() or QApplication([])
    h = House(lambda link, level: room(link, level, slab=False), (0, 3))
    window = _Views(h.scene, h.history)
    window._dxf_failure_text = lambda why, path: f"{path.name}: {why}"
    d = MasksDialog(window)
    d.show()
    path = plan(tmp_path / "floor.dxf")
    d._level = "n1"
    d._put(path, .001)
    assert d.wrong.text() == ""
    QApplication.processEvents()
    d.refresh()
    (g,) = drawing_masks.of(h.scene)
    # Two corners clicked near: what is measured is from one to the other.
    view = d._view
    for at in ((0, 0), (4, 0)):
        view = d._view
        view.placed.emit(*view.snapped(view.to(*at) + QPointF(3, 2)))
        QApplication.processEvents()
        d.refresh()
    assert d._points == [(0, 0), pytest.approx((4, 0))]
    d._true = 8.0
    d._run(lambda: drawing_masks.sized(g, 4.0, d._true))
    (g,) = drawing_masks.of(h.scene)
    assert drawing_masks.scale_of(g) == pytest.approx(2)
    path.unlink()
    d._again(g)
    assert str(path) in d.wrong.text()
    path.write_text("nothing")
    d._again(g)
    assert "floor.dxf" in d.wrong.text()
    d.close()


@real
@solved
def test_the_formwork_over_the_drawing(tmp_path):
    h = House(lambda link, level: room(link, level, **solid(link, .12)),
              (0, 3))
    path = plan(tmp_path / "floor.dxf")
    h.run(drawing_masks.AddMask(h.scene, "n1", path, path, .001))
    keep(h)

    def forms():
        w = calc_design.read(h.scene)
        (d,) = [d for _k, _s, d in calc_sheets.drawings(
            w, w.structure, ("forms",), "A2")]
        return w, d, [m for m in d.marks if calc_drawings.MASK in str(m)]
    w, d, under = forms()
    assert not under
    before = calc_sheets.sign(w, d)
    h.run(calc_store.set_sections(h.scene, sheets={"mask": True}))
    w, d, under = forms()
    assert len(under) >= 5
    first = calc_sheets.sign(w, d)
    assert first != before
    # The sheet follows when the drawing is another.
    h.run(drawing_masks.show(drawing_masks.of(h.scene)[0], {"WALLS"}))
    w, d, less = forms()
    assert 0 < len(less) < len(under) and calc_sheets.sign(w, d) != first
    # And when its file is, with nothing else changed.
    h.run(drawing_masks.show(drawing_masks.of(h.scene)[0], set()))
    w, d, _same = forms()
    assert calc_sheets.sign(w, d) == first
    plan(path, side=5000.0)
    h.run(drawing_masks.again(drawing_masks.of(h.scene)[0], path))
    w, d, _more = forms()
    assert calc_sheets.sign(w, d) != first
