# SPDX-License-Identifier: GPL-3.0-or-later
"""The project's levels: the Project tab's section and their lines."""
from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from core import levels as L
from core.scene import Scene

_app = QApplication.instance() or QApplication([])


@pytest.fixture
def win():
    from views.main_window import MainWindow
    w = MainWindow()
    w.resize(1200, 800)
    yield w
    w._saved_version = w.viewport.scene.version
    w.close()


def _type(win, *texts):
    sec = win.project_dock.levels
    for text in texts:
        sec.entry.setText(text)
        sec.entry.returnPressed.emit()


def _levels(win):
    return [(lv["name"], lv["z"]) for lv in L.levels_of(win.viewport.scene)]


def test_heights_typed_in_any_order_stay_by_height(win):
    from core.i18n import tr
    _type(win, "0", "6", "-1", "3", "6", "nada")
    ground, floor = tr("Ground floor"), lambda n: tr("Floor {n}", n=n)
    assert _levels(win) == [(floor(2), 6.0), (floor(1), 3.0), (ground, 0.0),
                            (tr("Basement {n}", n=1), -1.0)]
    win.viewport.history.undo()
    assert [z for _n, z in _levels(win)] == [6.0, 0.0, -1.0]


def test_a_name_may_go_before_the_height_and_is_kept(win):
    _type(win, "Terreno -1,5", "-3", "0")
    assert _levels(win)[1] == ("Terreno", -1.5)


@pytest.mark.parametrize("typed, z", [("4,5", 4.5), ("-1.5", -1.5),
                                      ("+3,00", 3.0), ("nada", 0.0),
                                      ("6", 0.0)])
def test_a_height_is_typed_over(win, typed, z):
    _type(win, "0", "6")
    win.project_dock.levels.table.item(1, 1).setText(typed)
    QApplication.processEvents()
    assert sorted(x for _n, x in _levels(win)) == sorted([z, 6.0])


def test_the_levels_travel_in_the_file(tmp_path):
    from formats import igz
    scene = Scene()
    scene.plugin_data[L.KEY] = L.payload([{"name": "Terreno", "z": -1.5}])
    igz.save_scene(scene, tmp_path / "a.igz")
    back = Scene()
    igz.load_into(back, tmp_path / "a.igz")
    assert L.levels_of(back) == [{"name": "Terreno", "z": -1.5}]


@pytest.mark.parametrize("view, shown", [
    ("front", True), ("right", True), ("left", True), ("back", True),
    ("top", False), ("bottom", False), ("iso", False)])
def test_the_lines_show_in_the_elevations_only(win, view, shown):
    _type(win, "0")
    vp = win.viewport
    vp.camera.set_view(view)
    img = QImage(vp.size(), QImage.Format_RGB32)
    img.fill(0)
    p = QPainter(img)
    vp._draw_levels(p)
    p.end()
    blank = QImage(vp.size(), QImage.Format_RGB32)
    blank.fill(0)
    assert (img != blank) is shown
