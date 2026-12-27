# SPDX-License-Identifier: GPL-3.0-or-later
"""The phases of the work (core/bim_phases.py) and the windows over the
project (views/engine_dialog.py), against the real engine."""
from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QLineEdit,
                               QPushButton, QToolButton, QWidget)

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


_alive: list = []


class _Window(QWidget):
    """As much of the main window as those windows ask for."""

    def __init__(self, scene, history) -> None:
        super().__init__()
        self.viewport = SimpleNamespace(scene=scene, history=history,
                                        flash_status=lambda *_a: None)
        _alive.append(self)               # as long as the program's own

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
    QApplication.processEvents()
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


# ---- what an independent review found ------------------------------------------

def _options(model) -> list:
    made = bim_link.BimCommand(lambda link, _s: link.run(
        "option_set_create", name="Set", options=["A", "B"]))
    _do(model, made)
    return [o["id"] for o in made.result["options"]]


def _reopened(scene, path):
    igz.save_scene(scene, path)
    other = Scene()
    igz.load_into(other, path)
    return other


def test_an_option_deleted_does_not_keep_the_file_shut(model,
                                                       tmp_path) -> None:
    scene, history = model
    _a, b = _options(model)
    _do(model, bim_phases.show(option=b))
    _do(model, bim_phases.run("option_set_delete", set="Set"))
    assert scene.bim.phase == (None, None, None)
    other = _reopened(scene, tmp_path / "a.igz")
    try:
        assert other.bim.asleep() is None
        assert History(other).execute(bim_walls.add_wall((0, 9), (3, 9), 0))
    finally:
        bim_link.close(other)
    history.undo()
    assert scene.bim.phase == (None, None, b)


def test_saved_without_the_engine_the_options_are_told_in_order(
        model, tmp_path, monkeypatch) -> None:
    scene, _history = model
    _a, b = _options(model)
    made = bim_walls.add_wall((0, 9), (3, 9), 0.0)
    _do(model, made)
    _do(model, bim_phases.show(option=b))
    scene.bim._engine._process.kill()
    scene.bim._engine._process.wait()
    with monkeypatch.context() as m:
        m.setattr(bim_link, "find_engine", lambda: None)
        igz.save_scene(scene, tmp_path / "a.igz")
    other = Scene()
    igz.load_into(other, tmp_path / "a.igz")
    try:
        assert other.bim.asleep() is None
        assert other.bim.row(made.result)["option"] is None
        assert other.bim.phase[2] == b
    finally:
        bim_link.close(other)


def test_what_the_user_gave_a_wall_waits_for_its_option(model) -> None:
    from core import bim_blocks
    scene, _history = model
    link = scene.bim
    a, b = _options(model)
    wall = _wall(scene)
    i = bim_link.element_id(wall)
    _do(model, bim_link.BimCommand(lambda link, _s: link.run(
        "elements_option_set", ids=[bim_link.number(i)], option=b) and None))
    assert wall.hidden
    _do(model, bim_phases.show(option=b))
    wall.name = "Mine"
    _do(model, bim_blocks.set_blocks([wall]))
    _do(model, bim_phases.show(option=a))
    assert wall.hidden
    _do(model, bim_phases.show(option=b))
    assert not wall.hidden and wall.name == "Mine"
    assert bim_blocks.bare(wall) and link.shown[i].group is wall


def test_hidden_by_hand_is_not_hidden_by_the_phase(model) -> None:
    from core.history import HideCommand
    from core.saved_views import SavedView
    from core.camera import OrbitCamera
    scene, history = model
    first = bim_phases.phases(scene.bim)[0]["id"]
    mine, other = _wall(scene), _wall(scene, 1)
    assert history.execute(HideCommand([mine], True))
    _do(model, bim_phases.show(first))
    assert mine.hidden and other.hidden
    view = SavedView.capture("One", scene, OrbitCamera())
    assert view.hidden_objects == [mine.uid]
    assert history.execute(HideCommand([other], False))
    assert other.hidden                   # it is of another phase
    _do(model, bim_phases.show())
    assert mine.hidden and not other.hidden


def test_a_component_file_may_be_gone(model, tmp_path) -> None:
    from views import component_library
    scene, _history = model
    link = scene.bim
    kind = next(t for t in link.types("component") if t["sort"] == "Object")
    name = link.query("type_get", type=kind["id"])["params"]["component"]
    path = tmp_path / "one.ccomp"
    link.write("component_save", component=name, path=str(path))
    _do(model, component_library.load(str(path)))
    path.unlink()
    link._engine._process.kill()
    link._engine._process.wait()
    assert link.asleep() is None


def test_a_window_stays_with_its_own_project(model) -> None:
    scene, history = model
    window = _Window(scene, history)
    dialog = PhasesDialog(window)
    other = Scene()
    window.viewport.scene = other
    assert dialog.do("phase_create", name="X") is None
    assert dialog.wrong.text() and len(bim_phases.phases(scene.bim)) == 2
    window.viewport.scene = scene
    assert dialog.do("phase_create", name="X") is not None


def test_a_window_follows_what_is_undone_and_selected(model) -> None:
    from views.project_dialogs import OptionsDialog
    scene, history = model
    link = scene.bim
    _a, b = _options(model)
    dialog = OptionsDialog(_Window(scene, history))
    walls = [_wall(scene), _wall(scene, 1)]
    dialog.show()
    scene.selection.add(walls[1])
    dialog._look()
    _sets, *rows = [w for w in dialog.findChildren(QToolButton)
                    if w.accessibleName() == "Put the selected elements in it"]
    scene.selection.clear()
    scene.selection.add(walls[0])         # what counts is the click
    rows[0].click()
    assert link.row(bim_link.element_id(walls[0]))["option"] == b
    history.undo()
    history.undo()
    dialog._look()
    QApplication.processEvents()
    assert not any(w.isVisible() for w in _named(
        dialog, QLineEdit, link.word("opt-set")))
    dialog.close()


def test_the_window_of_a_view_that_is_gone_closes(model) -> None:
    scene, history = model
    window = _Window(scene, history)
    window.viewport.flash_status = lambda *_a: None
    view = bim_link.BimCommand(lambda link, _s: link.run(
        "view_create", kind="schedule", category="wall")["id"])
    _do(model, view)
    dialog = ScheduleDialog(window, view.result)
    dialog.show()
    history.undo()
    dialog._look()
    assert not dialog.isVisible()


def test_a_button_pressed_on_leaving_a_text_is_clicked(model,
                                                       monkeypatch) -> None:
    from PySide6.QtCore import Qt
    from views import engine_dialog
    scene, history = model
    window = _Window(scene, history)
    dialog = PhasesDialog(window)
    word = scene.bim.word
    button = next(b for b in dialog.findChildren(QPushButton)
                  if b.text() == word("ph-add"))
    held = [Qt.LeftButton]
    monkeypatch.setattr(engine_dialog, "QApplication", SimpleNamespace(
        mouseButtons=lambda: held[0]))
    edit = _named(dialog.tabs.widget(0), QLineEdit, word("prop-name"))[0]
    edit.setText("First")
    edit.editingFinished.emit()           # the press took the focus
    QApplication.processEvents()
    held[0] = Qt.NoButton
    button.click()                        # still the one that was pressed
    assert [p["name"] for p in bim_phases.phases(scene.bim)][0] == "First"
    assert len(bim_phases.phases(scene.bim)) == 3
