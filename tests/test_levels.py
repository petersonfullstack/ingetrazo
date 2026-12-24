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


def _type(win, *levels):
    """Each level as typed: a height, or (name, height)."""
    sec = win.levels_dock.levels
    for lv in levels:
        name, height = lv if isinstance(lv, tuple) else ("", lv)
        sec.name.setText(name)
        sec.height.setText(height)
        sec.add_button.click()


def _levels(win):
    return [(lv["name"], lv["z"]) for lv in L.levels_of(win.viewport.scene)]


def test_heights_typed_in_any_order_stay_by_height(win):
    from core.i18n import tr
    _type(win, "0", "6", "-1", "3", "6", "")
    ground, floor = tr("Ground floor"), lambda n: tr("Floor {n}", n=n)
    assert _levels(win) == [(floor(2), 6.0), (floor(1), 3.0), (ground, 0.0),
                            (tr("Basement {n}", n=1), -1.0)]
    win.viewport.history.undo()
    assert [z for _n, z in _levels(win)] == [6.0, 0.0, -1.0]


def test_a_level_has_its_name_and_a_height_is_needed(win):
    _type(win, ("Terreno", "-1,5"), "-3", "0")
    assert _levels(win)[1] == ("Terreno", -1.5)
    _type(win, ("Sub Solo", ""))
    assert len(_levels(win)) == 3
    assert win.levels_dock.levels.name.text() == "Sub Solo"   # still there


def test_a_level_is_renamed_and_deleted_in_the_list(win):
    _type(win, ("Casa", "0"), "3")
    table = win.levels_dock.levels.table
    table.item(1, 0).setText("Garagem")
    QApplication.processEvents()
    assert _levels(win)[1] == ("Garagem", 0.0)
    table.cellClicked.emit(0, 3)
    QApplication.processEvents()
    assert _levels(win) == [("Garagem", 0.0)]


@pytest.mark.parametrize("typed, z", [("4,5", 4.5), ("-1.5", -1.5),
                                      ("+3,00", 3.0), ("nada", 0.0),
                                      ("6", 0.0)])
def test_a_height_is_typed_over(win, typed, z):
    _type(win, "0", "6")
    win.levels_dock.levels.table.item(1, 1).setText(typed)
    QApplication.processEvents()
    assert sorted(x for _n, x in _levels(win)) == sorted([z, 6.0])


def test_the_levels_travel_in_the_file(tmp_path):
    from formats import igz
    scene = Scene()
    scene.plugin_data[L.KEY] = L.payload([{"name": "Terreno", "z": -1.5},
                                         {"name": "Viga", "z": 2.8,
                                          "plan": False}])
    igz.save_scene(scene, tmp_path / "a.igz")
    back = Scene()
    igz.load_into(back, tmp_path / "a.igz")
    assert L.items_of(back) == L.items_of(scene)
    assert [(lv["name"], lv["z"], lv["plan"]) for lv in L.levels_of(back)] == [
        ("Viga", 2.8, False), ("Terreno", -1.5, True)]


def _drawn(vp):
    img = QImage(vp.size(), QImage.Format_RGB32)
    img.fill(0)
    blank = QImage(img)
    p = QPainter(img)
    vp._draw_levels(p)
    p.end()
    return img != blank


def test_the_levels_show_only_in_the_views_chosen(win):
    from PySide6.QtGui import QVector3D as V
    from core.section import SectionPlane
    _type(win, "0")
    vp, switch = win.viewport, win.levels_dock.levels.show_here
    views = ("front", "right", "left", "back", "iso")

    def seen():
        out = []
        for view in views:
            vp.camera.set_view(view)
            vp._sync_projection()
            assert switch.isEnabled() and switch.isChecked() is _drawn(vp)
            out += [view] * switch.isChecked()
        return out

    assert seen() == []                        # nowhere until asked
    for view in ("right", "iso"):
        vp.camera.set_view(view)
        vp._sync_projection()
        switch.click()
    assert seen() == ["right", "iso"]
    vp.camera.set_view("top")
    vp._sync_projection()
    assert not switch.isEnabled() and not _drawn(vp)
    vp.scene.section_planes.append(SectionPlane(V(0, 0, 0), V(1, 0, 0)))
    vp.scene.set_active_section(vp.scene.section_planes[0])
    assert seen() == []                        # a section has its own
    switch.click()
    assert seen() == list(views)
    vp.camera.set_view("right")
    vp.scene.set_active_section(None)
    assert seen() == ["right", "iso"]


def _changed(win):
    win.levels_dock.on_scene_changed()
    win.project_dock.on_scene_changed()


def _views(win):
    """``{key: item}`` of the Project tab's tree of views."""
    from PySide6.QtCore import Qt
    return {tuple(item.data(0, Qt.UserRole)): item
            for kind, _source in win.project_dock.views._kinds
            for item in map(kind.child, range(kind.childCount()))}


def _open(win, key):
    win.project_dock.views._activated(_views(win)[key])
    win.viewport._sync_projection()
    assert [k for k, item in _views(win).items()
            if item.data(0, win.project_dock.views.tree.SHOWN)] == [key]


def test_every_level_has_its_floor_plan(win):
    def plans():
        _changed(win)
        return [(k[1], item.text(0)) for k, item in _views(win).items()
                if k[0] == "plan"]
    assert plans() == []
    _type(win, ("Casa", "0"), ("Cobertura", "3"), ("Garagem", "-1"))
    assert plans() == [(-1.0, "Garagem"), (0.0, "Casa"), (3.0, "Cobertura")]
    win.viewport.history.undo()
    assert plans() == [(0.0, "Casa"), (3.0, "Cobertura")]


def test_a_floor_plan_is_cut_only_while_open(win):
    from PySide6.QtGui import QVector3D as V
    from core.section import SectionPlane
    _type(win, "0", "3")
    _changed(win)
    vp, scene = win.viewport, win.viewport.scene
    own = SectionPlane(V(0, 0, 0), V(1, 0, 0), active=True)
    scene.section_planes.append(own)
    _changed(win)
    version = scene.version
    _open(win, ("plan", 3.0))
    assert scene.active_section().point.z() == pytest.approx(4.2)
    assert vp.camera.standard_view() == "top" and not vp.camera.perspective
    assert scene.version == version and scene.section_planes == [own]
    vp.camera.yaw += 0.3                       # turned: the plan is left
    vp._sync_projection()
    assert scene.active_section() is own
    _open(win, ("plan", 0.0))
    win._on_standard_view("top")
    assert scene.active_section() is own
    _open(win, ("elevation", "right"))
    assert scene.active_section() is None
    _open(win, ("section", own.uid))
    assert scene.active_section() is own
    _open(win, ("3d",))
    assert scene.active_section() is None and vp.camera.perspective
    _open(win, ("plan", 3.0))
    table = win.levels_dock.levels.table
    table.cellClicked.emit(0, 3)               # the open plan's level goes
    QApplication.processEvents()
    _changed(win)
    assert scene.plan_cut is None


def test_a_level_kept_as_a_reference_has_no_floor_plan(win):
    _type(win, ("Casa", "0"), ("Viga", "2.8"))
    dock, scene = win.project_dock, win.viewport.scene

    def plans():
        QApplication.processEvents()
        _changed(win)
        return [k[1] for k in _views(win) if k[0] == "plan"]
    assert plans() == [0.0, 2.8]
    _open(win, ("plan", 2.8))
    dock.views.remove_plan(_views(win)[("plan", 2.8)])
    assert plans() == [0.0] and scene.plan_cut is None
    assert _levels(win) == [("Viga", 2.8), ("Casa", 0.0)]    # still a level
    win.levels_dock.levels.table.item(0, 0).setText("Verga")  # and stays one
    assert plans() == [0.0]
    win.levels_dock.levels.table.cellClicked.emit(0, 2)      # back again
    assert plans() == [0.0, 2.8]
    win.viewport.history.undo()
    assert plans() == [0.0]


def test_a_level_is_made_with_a_floor_plan_or_as_a_reference(win):
    _type(win, "0")
    win.levels_dock.levels.reference.click()
    _type(win, ("Viga", "2.8"), ("Verga", "2.1"))
    win.levels_dock.levels.with_plan.click()
    _type(win, "3")
    _changed(win)
    assert [k[1] for k in _views(win) if k[0] == "plan"] == [0.0, 3.0]
    assert [z for _n, z in _levels(win)] == [3.0, 2.8, 2.1, 0.0]
