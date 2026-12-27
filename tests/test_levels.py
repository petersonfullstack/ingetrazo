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


# ---- their floor plans, in the navigator -------------------------------------

@pytest.fixture
def plans(win):
    """The window with its engine up, and ``{name: key}`` of its plans."""
    import os
    import time
    from pathlib import Path

    from core import bim_engine, project_views
    os.environ.setdefault(bim_engine.ENV, str(
        Path.home() / "AppData" / "Local" / "IngeTrazo" / "bim-engine"))
    if bim_engine.find_engine() is None:
        pytest.skip("the BIM engine is not installed")
    win.show()
    end = time.monotonic() + 20
    while time.monotonic() < end and not project_views.tree(
            win.viewport.scene):
        QApplication.processEvents()
        time.sleep(0.01)

    def read():
        QApplication.processEvents()
        win.levels_dock.on_scene_changed()
        win.navigator_dock.navigator.on_scene_changed()
        kinds = {k["kind"]: k["views"]
                 for k in project_views.tree(win.viewport.scene)}
        return {v["name"]: v["key"] for v in kinds["FloorPlan"]
                if v["key"][0] == "view"}
    yield read
    from core import bim_link
    bim_link.close(win.viewport.scene)


def _empty(win):
    """Without the levels the engine lent."""
    from core.history import SetPluginDataCommand
    win.viewport.history.execute(SetPluginDataCommand(L.KEY, L.payload([])))


def test_a_new_document_has_the_engines_levels_and_is_still_blank(win, plans):
    assert [z for _n, z in _levels(win)] == [3.0, 0.0]
    assert list(plans()) == [n for n, _z in reversed(_levels(win))]
    assert win._doc_is_blank() and not win.viewport.history.undo_stack


def test_every_level_has_its_floor_plan(win, plans):
    _empty(win)
    _type(win, ("Casa", "0"), ("Cobertura", "3"), ("Garagem", "-1"))
    assert list(plans()) == ["Garagem", "Casa", "Cobertura"]
    win.viewport.history.undo()
    assert list(plans()) == ["Casa", "Cobertura"]


def test_a_floor_plan_is_cut_only_while_open(win, plans):
    from PySide6.QtGui import QVector3D as V
    from core import project_views
    from core.section import SectionPlane
    vp, scene = win.viewport, win.viewport.scene
    own = SectionPlane(V(0, 0, 0), V(1, 0, 0), active=True)
    scene.section_planes.append(own)
    upper = plans()[_levels(win)[0][0]]
    version = scene.version
    win.open_project_view(upper)
    assert scene.plan_cut.level == 3.0 and vp.drawing_view == upper[1]
    assert not vp.camera.perspective and scene.section_planes == [own]
    assert project_views.current(scene, vp) == upper
    win.open_project_view(("section", own.uid))
    assert scene.active_section() is own and vp.drawing_view is None
    three = next(k["views"][0]["key"] for k in project_views.tree(scene)
                 if k["kind"] == "ThreeD")
    win.open_project_view(three)
    assert scene.active_section() is None and vp.camera.perspective
    win.open_project_view(upper)
    win.levels_dock.levels.table.cellClicked.emit(0, 3)   # its level goes
    plans()
    assert scene.plan_cut is None and vp.drawing_view is None
    assert version is not None


def test_a_level_kept_as_a_reference_has_no_floor_plan(win, plans):
    _empty(win)
    _type(win, ("Casa", "0"), ("Viga", "2.8"))
    assert list(plans()) == ["Casa", "Viga"]
    win.levels_dock.levels.table.cellClicked.emit(0, 2)
    assert list(plans()) == ["Casa"]
    assert _levels(win) == [("Viga", 2.8), ("Casa", 0.0)]    # still a level
    win.levels_dock.levels.table.item(0, 0).setText("Verga")  # and stays one
    assert list(plans()) == ["Casa"]
    win.levels_dock.levels.table.cellClicked.emit(0, 2)      # back again
    assert list(plans()) == ["Casa", "Verga"]
    win.viewport.history.undo()
    assert list(plans()) == ["Casa"]


def test_a_level_is_made_with_a_floor_plan_or_as_a_reference(win, plans):
    _empty(win)
    _type(win, ("Casa", "0"))
    win.levels_dock.levels.reference.click()
    _type(win, ("Viga", "2.8"), ("Verga", "2.1"))
    win.levels_dock.levels.with_plan.click()
    _type(win, ("Laje", "3"))
    assert list(plans()) == ["Casa", "Laje"]
    assert [z for _n, z in _levels(win)] == [3.0, 2.8, 2.1, 0.0]


def test_a_drawing_of_the_project_is_moved_round_and_never_turned():
    """8 px of Shift and the wheel took the plan off square, and the model
    showed in colours in its place."""
    from types import SimpleNamespace
    from views.viewport.interaction import InteractionMixin
    camera = SimpleNamespace(part_locked=lambda _part: False)
    locked = InteractionMixin._orbit_locked
    assert locked(SimpleNamespace(drawing_view=7, camera=camera))
    assert not locked(SimpleNamespace(drawing_view=None, camera=camera))
