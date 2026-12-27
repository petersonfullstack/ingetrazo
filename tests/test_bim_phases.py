# SPDX-License-Identifier: GPL-3.0-or-later
"""The phases of the work (core/bim_phases.py) and the windows over the
project (views/engine_dialog.py), against the real engine."""
from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QLineEdit,
                               QPushButton, QWidget)

from core import bim_engine, bim_link, bim_phases, bim_sheet, bim_walls, levels
from core.history import History, SetPluginDataCommand
from core.scene import Scene
from formats import igz
from views.phases_dialog import PhasesDialog
from views.schedule_dialog import ScheduleDialog

os.environ.setdefault(bim_engine.ENV, str(
    Path.home() / "AppData" / "Local" / "IngeTrazo" / "bim-engine"))
pytestmark = pytest.mark.skipif(bim_engine.find_engine() is None,
                                reason="the BIM engine is not installed")


class _Window(QWidget):
    """As much of the main window as those windows ask for."""

    def __init__(self, scene, history) -> None:
        super().__init__()
        self.viewport = SimpleNamespace(scene=scene, history=history)

    def run_bim(self, command) -> bool:
        return self.viewport.history.execute(command)


@pytest.fixture
def model():
    QApplication.instance() or QApplication([])
    scene = Scene()
    history = History(scene)
    history.execute(SetPluginDataCommand(levels.KEY, levels.payload(
        [{"id": "g", "name": "Ground", "z": 0.0},
         {"id": "s", "name": "Slab", "z": 3.0}])))
    for y in (0, 3):
        assert history.execute(bim_walls.add_wall((0, y), (5, y), 0.0))
    yield scene, history
    bim_link.close(scene)


def _do(model, command) -> None:
    assert model[1].execute(command), (model[1].last_rejected
                                       or model[1].last_error)


def _wall(scene, k: int = 0):
    return sorted(scene.bim.shown.values(),
                  key=lambda s: s.points[:, 1].min())[k].group


def _named(dialog, kind, name: str) -> list:
    return [w for w in dialog.findChildren(kind)
            if w.accessibleName() == name]


def _press(dialog, text: str) -> None:
    next(b for b in dialog.findChildren(QPushButton)
         if b.text() == text and b.isEnabled()).click()
    QApplication.processEvents()


def test_what_an_element_is_in_a_phase() -> None:
    row = {"built": 1, "razed": 2}
    assert [bim_phases.status(row, k) for k in range(4)] == [
        None, "new", "demolished", None]
    assert bim_phases.status({"built": 1, "razed": 1}, 1) == "temporary"
    assert bim_phases.status({"built": 0, "razed": None}, 3) == "existing"


def test_a_demolished_wall_leaves_the_model_and_comes_back(model) -> None:
    scene, history = model
    wall = _wall(scene)
    first, last = (p["id"] for p in bim_phases.phases(scene.bim))
    _do(model, bim_phases.set_phase([bim_link.number(
        bim_link.element_id(wall))], created=first))
    assert not wall.hidden
    _do(model, bim_phases.demolish([wall]))
    assert wall.hidden and not _wall(scene, 1).hidden
    # The phase before has it, and not the one built after.
    _do(model, bim_phases.show(first))
    assert not wall.hidden and _wall(scene, 1).hidden
    history.undo()
    assert wall.hidden and scene.bim.phase == (None, None, None)
    history.undo()
    assert not wall.hidden
    history.redo()
    assert wall.hidden


def test_the_phase_shown_is_in_the_file(model, tmp_path) -> None:
    scene, _history = model
    first = bim_phases.phases(scene.bim)[0]["id"]
    _do(model, bim_phases.show(first))
    assert all(s.group.hidden for s in scene.bim.shown.values())
    igz.save_scene(scene, tmp_path / "a.igz")
    other = Scene()
    igz.load_into(other, tmp_path / "a.igz")
    try:
        assert other.bim.phase == (first, None, None)
        assert History(other).execute(bim_phases.show())
        assert not any(g.hidden for g in other.groups)
    finally:
        bim_link.close(other)


def test_the_properties_have_the_phases(model) -> None:
    scene, _history = model
    wall = _wall(scene)

    def rows():
        return next(s for s in bim_sheet.sections(scene.bim, scene, [wall])
                    if s.key == "phasing").rows
    first, last = (p["id"] for p in bim_phases.phases(scene.bim))
    assert (rows()[0].value, rows()[1].value) == (last, None)
    _do(model, rows()[0].change(first))
    _do(model, rows()[1].change(last))
    assert (rows()[0].value, rows()[1].value) == (first, last)
    _do(model, rows()[1].change(None))
    assert rows()[1].value is None and not wall.hidden


def test_the_window_of_the_phases(model) -> None:
    scene, history = model
    dialog = PhasesDialog(_Window(scene, history))
    word = scene.bim.word
    _press(dialog, word("ph-add"))
    names = [p["name"] for p in bim_phases.phases(scene.bim)]
    assert len(names) == 3
    edit = _named(dialog.tabs.widget(0), QLineEdit, word("prop-name"))[2]
    edit.setText("Phase two")
    edit.editingFinished.emit()
    assert bim_phases.phases(scene.bim)[2]["name"] == "Phase two"
    _press(dialog, bim_phases.named(scene.bim, "ph-delete",
                                    name="Phase two"))
    assert len(bim_phases.phases(scene.bim)) == 2
    _press(dialog, word("ph-new-filter"))
    assert len(bim_phases.filters(scene.bim)) == 8
    combo = _named(dialog, QComboBox, bim_phases.filters(scene.bim)[-1][
        "name"] + " · " + word("phase-status-new"))[0]
    combo.activated.emit(2)
    assert bim_phases.filters(scene.bim)[-1]["new"] == "not_displayed"
    half = _named(dialog.tabs.widget(2), QCheckBox, word("vg-halftone"))[1]
    half.click()
    assert scene.bim.query("phase_graphics_get")["demolished"]["halftone"]
    history.undo()
    assert "halftone" not in scene.bim.query("phase_graphics_get")[
        "demolished"]


def test_the_window_of_a_table(model) -> None:
    scene, history = model
    view = bim_link.BimCommand(lambda link, _s: link.run(
        "view_create", kind="schedule", category="wall")["id"])
    _do(model, view)
    dialog = ScheduleDialog(_Window(scene, history), view.result)
    word = scene.bim.word

    def known():
        return scene.bim.query("schedule_get", view=view.result)
    from PySide6.QtWidgets import QListWidget
    free, taken = dialog.tabs.widget(0).findChildren(QListWidget)
    free.setCurrentRow(0)
    field = free.currentItem().data(256)
    free.itemDoubleClicked.emit(free.currentItem())
    assert known()["fields"][-1] == field
    _press(dialog.tabs.widget(1), word("schedule-filter-add"))
    value = _named(dialog, QLineEdit, word("schedule-filter-value"))[0]
    value.setText("nothing has this")
    value.editingFinished.emit()
    assert known()["filters"][0]["value"] == "nothing has this"
    assert scene.bim.ask("schedule", view=view.result)["rows"] == []
    history.undo()
    _press(dialog.tabs.widget(2), word("schedule-sort-add"))
    _named(dialog, QCheckBox, word("schedule-itemize"))[0].click()
    assert known()["sorting"] and not known()["itemize"]
    _named(dialog, QCheckBox, word("schedule-grid-lines"))[0].click()
    assert not known()["appearance"]["grid_lines"]
    heading = _named(dialog, QLineEdit, word("schedule-heading"))[0]
    heading.setText("Which one")
    heading.editingFinished.emit()
    assert known()["columns"][0]["heading"] == "Which one"
