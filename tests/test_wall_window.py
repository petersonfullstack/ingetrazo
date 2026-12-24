# SPDX-License-Identifier: GPL-3.0-or-later
"""Walls on screen (views/wall_panel.py, tools/wall.py): the card, the two
windows and the tools that open them, against the real engine."""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QVector3D
from PySide6.QtWidgets import QApplication, QLabel

from core import bim_engine, bim_link, bim_walls
from core.group import Group
from core.history import DeleteGroupCommand
from core.mesh import Mesh

os.environ.setdefault(bim_engine.ENV, str(
    Path.home() / "AppData" / "Local" / "IngeTrazo" / "bim-engine"))
pytestmark = pytest.mark.skipif(bim_engine.find_engine() is None,
                                reason="the BIM engine is not installed")


def _wait(until, seconds: float = 20.0) -> None:
    end = time.monotonic() + seconds
    while not until() and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)
    assert until()


@pytest.fixture(scope="module")
def window():
    """One window with a 5 m wall and a modelled block of two."""
    from shapely.geometry import box
    from shapely.ops import unary_union
    from views.main_window import MainWindow
    win = MainWindow()
    win.show()
    scene = win.viewport.scene
    scene.groups.clear()
    mesh = Mesh()
    bim_walls._prism(mesh, unary_union([box(0, 6, 8, 6.2),
                                        box(0, 6.2, .15, 9)]), 0.0, 3.0)
    scene.groups.append(Group(mesh, name="Block"))
    assert win.viewport.history.execute(
        bim_walls.add_wall((0, 0), (5, 0), 0.0))
    win.viewport.notify_scene_changed()
    yield win
    win._activate_tool("select")
    win._saved_version = scene.version
    bim_link.close(scene)
    win.close()


@pytest.fixture
def stage(window):
    """The window as it was, before and after each test."""
    history, scene = window.viewport.history, window.viewport.scene
    depth = len(history.undo_stack)
    window._activate_tool("select")
    scene.selection.clear()
    yield window
    window._activate_tool("select")
    QApplication.processEvents()
    while len(history.undo_stack) > depth:
        assert history.undo()
    scene.selection.clear()


def _pick(window, *groups):
    window.viewport.scene.selection.clear()
    window.viewport.scene.selection.update(groups)
    window.viewport.notify_scene_changed()
    QApplication.processEvents()
    window.tray._refresh_info()


def _groups(window):
    """The wall, and the block."""
    scene = window.viewport.scene
    return (next(g for g in scene.groups if bim_link.element_id(g)),
            next(g for g in scene.groups if g.name == "Block"))


def _said(panel) -> str:
    return "|".join(label.text() for label in panel.findChildren(QLabel)
                    if not label.isHidden())


def test_the_card_shows_with_a_wall_and_goes_without(stage):
    wall, block = _groups(stage)
    panel = stage.tray.walls
    _pick(stage, wall)
    assert panel.concerns() and not panel.parentWidget().isHidden()
    assert "15.00 m²" in _said(panel) and "3.000 m³" in _said(panel)
    assert "Ceramic brick" in _said(panel) and panel.kind.count() == 1
    _pick(stage, block)
    assert not panel.concerns() and panel.parentWidget().isHidden()
    # With the tool in hand: the type of the next one.
    _pick(stage)
    stage._activate_tool("wall")
    assert panel.concerns() and panel.kind.currentText().startswith(
        "Wall 20 cm")


def test_the_layers_are_changed_and_dragged_in_their_window(stage):
    from views.wall_panel import LayersDialog
    wall, _block = _groups(stage)
    scene = stage.viewport.scene
    kind = bim_walls.type_of(scene.bim, bim_link.element_id(wall))
    dialog = LayersDialog(scene, kind, 3, 1, stage)
    dialog.show()
    QApplication.processEvents()
    assert dialog.layers() == [dict(lay, color=pytest.approx(lay["color"],
                                                             abs=0.01))
                               for lay in kind["layers"]]
    rows = dialog._rows
    rows[1].thick.setValue(1.25)
    assert dialog.layers()[1]["thickness"] == 0.0125
    rows[3].material.setCurrentText("Concrete block")
    dialog._drag(rows[0], rows[2].mapToGlobal(QPoint(5, 30)))
    assert [lay["material"] for lay in dialog.layers()][:4] == [
        "Cement plaster", "Cement roughcast", "Paint coat", "Concrete block"]
    rows[3].gone.emit(rows[3])             # the core taken out
    assert not dialog.every.isEnabled()
    dialog._rows[0].core.click()
    assert dialog.every.isEnabled() and dialog.one.isVisible()
    dialog.one.click()
    assert dialog.apart and dialog.result()


def _convert(window, group):
    _pick(window, group)
    window._activate_tool("wall_convert")
    tool = window._tools["wall_convert"]
    _wait(lambda: tool._dialog is not None and tool._dialog._ready)
    return tool, tool._dialog


def test_a_block_is_looked_over_and_turned_into_walls(stage):
    _wall, block = _groups(stage)
    scene = stage.viewport.scene
    tool, dialog = _convert(stage, block)
    assert dialog.table.rowCount() == 2 and tool.rubber_band_lines()
    # The common type of a thickness is the one the project has.
    twenty = dialog._types[0.2]
    assert twenty.currentData() == bim_walls.masonry(scene.bim, 0.2)
    assert dialog._types[0.15].currentData() is None
    marked = len(tool.rubber_band_lines())
    dialog.table.item(1, 0).setCheckState(Qt.Unchecked)
    assert len(tool.rubber_band_lines()) < marked
    dialog.table.item(1, 0).setCheckState(Qt.Checked)
    dialog.apply.click()
    assert sum(1 for g in scene.groups if bim_link.element_id(g)) == 3
    assert len(scene.selection) == 2
    assert stage.viewport.active_tool is stage._tools["select"]


def test_what_was_read_must_still_be_there(stage):
    _wall, block = _groups(stage)
    scene, history = stage.viewport.scene, stage.viewport.history
    _tool, dialog = _convert(stage, block)
    history.execute(DeleteGroupCommand(block))
    dialog.apply.click()
    assert sum(1 for g in scene.groups if bim_link.element_id(g)) == 1
    assert "changed meanwhile" in stage.statusBar().currentMessage()


def test_undo_closes_the_list_and_the_camera_does_not(stage):
    _wall, block = _groups(stage)
    tool, dialog = _convert(stage, block)
    stage.viewport.set_nav_mode("orbit")
    QApplication.processEvents()
    assert tool._dialog is dialog and dialog.isVisible()
    stage._activate_tool("wall_convert")
    assert tool._dialog is dialog
    depth = len(stage.viewport.history.undo_stack)
    stage._on_undo()
    assert tool._dialog is None
    assert len(stage.viewport.history.undo_stack) == depth


def test_what_is_no_block_of_walls_says_why(stage):
    wall, _block = _groups(stage)
    _pick(stage, wall)
    stage._activate_tool("wall_convert")
    assert "No straight walls" in stage.statusBar().currentMessage()
    house = Group(Mesh(), name="Open")
    house.mesh.add_face([QVector3D(0, 0, 0), QVector3D(3, 0, 0),
                         QVector3D(3, 0, 3), QVector3D(0, 0, 3)])
    stage.viewport.scene.groups.append(house)
    try:
        stage._activate_tool("select")
        _pick(stage, house)
        stage._activate_tool("wall_convert")
        assert "faces missing" in stage.statusBar().currentMessage()
    finally:
        stage.viewport.scene.groups.remove(house)


def test_a_click_splits_the_wall_under_it(stage, monkeypatch):
    from tools.base import ToolContext
    wall, _block = _groups(stage)
    viewport = stage.viewport
    stage._activate_tool("wall_split")
    tool = viewport.active_tool
    monkeypatch.setattr(type(viewport), "pick_group", lambda *_a: wall)
    at = ToolContext(viewport, QVector3D(2, 0.1, 1), QPointF(0, 0),
                     Qt.NoModifier, None)
    tool.on_hover(at)
    assert len(tool.rubber_band_lines()) == 4
    tool.on_click(at)
    assert len(viewport.scene.selection) == 2
    assert bim_walls.count(viewport.scene.bim, bim_walls.type_of(
        viewport.scene.bim, bim_link.element_id(wall))["id"]) == 2
