# SPDX-License-Identifier: GPL-3.0-or-later
"""The windows of the project: graphics of a view, filters, templates, design
options, clash tests, zones, parameters and systems, against the real
engine."""
from __future__ import annotations

import pytest
from PySide6.QtWidgets import QCheckBox, QComboBox, QLineEdit

from core import bim_link, bim_phases, bim_sheet, bim_walls, project_views
from tests.test_bim_phases import (_do, _named, _press, _wall, _Window,
                                   model, pytestmark)  # noqa: F401
from views import graphics_dialog, project_dialogs



def test_a_view_hides_a_category_and_applies_a_filter(model) -> None:  # noqa: F811
    scene, history = model
    link, window = scene.bim, _Window(scene, history)
    view = project_views.first_plan(link)
    names = dict(graphics_dialog.categories(link))

    def known():
        return link.query("view_graphics_get", view=view)
    dialog = graphics_dialog.GraphicsDialog(window, view=view)
    next(c for c in dialog.findChildren(QCheckBox)
         if c.text() == names["wall"]).click()
    assert not known()["categories"][0]["visible"]
    history.undo()
    filters = graphics_dialog.FiltersDialog(window)
    _press(filters, link.word("vg-new-filter"))
    _press(filters, link.word("vg-add-rule"))
    value = _named(filters, QLineEdit, link.word("vg-value"))[0]
    value.setText("W1")
    value.editingFinished.emit()
    mine, = link.query("filters_list")
    assert mine["rules"] == [{"param": "mark", "op": "contains",
                              "value": "W1"}]
    dialog.refresh()
    add = _named(dialog, QComboBox, link.word("vg-add-filter"))[0]
    add.activated.emit(0)
    assert known()["filters"][0]["filter"] == mine["id"]


def test_a_template_is_followed(model) -> None:  # noqa: F811
    scene, history = model
    link = scene.bim
    view = project_views.first_plan(link)
    dialog = graphics_dialog.TemplatesDialog(_Window(scene, history), view)
    _press(dialog, link.word("vg-template-from-view"))
    _press(dialog, link.word("vg-assign-template"))
    scale = _named(dialog, QComboBox, link.word("prop-scale"))[0]
    scale.activated.emit(scale.findText("1:200"))
    assert link.query("view_get", view=view)["scale"] == 200


def test_the_options_take_turns_in_the_model(model) -> None:  # noqa: F811
    scene, history = model
    link, window = scene.bim, _Window(scene, history)
    dialog = project_dialogs.OptionsDialog(window)
    _press(dialog, link.word("opt-new-set"))
    first, second = link.query("options_list")["sets"][0]["options"]
    wall = _wall(scene)
    row = next(s for s in bim_sheet.sections(link, scene, [wall])
               if s.key == "design-options").rows[0]
    _do(model, row.change(first["id"]))
    assert not wall.hidden
    number = bim_link.element_id(wall)
    _do(model, bim_phases.show(option=second["id"]))
    assert number not in link.shown and wall not in scene.groups
    history.undo()
    assert link.shown[number].group is wall
    history.redo()
    made = bim_walls.add_wall((0, 8), (5, 8), 0.0)
    _do(model, made)                      # goes into the one worked on
    assert link.row(made.result)["option"] == second["id"]
    _do(model, bim_phases.show())
    assert number in link.shown and made.result not in link.shown
    link._engine._process.kill()          # started again, it knows as much
    link._engine._process.wait()
    _do(model, bim_phases.show(option=second["id"]))
    assert number not in link.shown and made.result in link.shown


def test_a_clash_is_found_and_reviewed(model) -> None:  # noqa: F811
    scene, history = model
    link = scene.bim
    _do(model, bim_walls.add_wall((2, -1), (2, 1), 0.0))
    dialog = project_dialogs.ClashDialog(_Window(scene, history))
    _press(dialog, link.word("clash-test-add"))
    _press(dialog, link.word("clash-run"))
    status = _named(dialog, QComboBox, link.word("clash-status"))
    assert len(status) == 1
    status[0].activated.emit(3)
    test, = link.query("clash_tests_list")
    assert test["counts"]["approved"] == 1


def test_a_parameter_is_in_the_properties(model) -> None:  # noqa: F811
    scene, history = model
    link = scene.bim
    dialog = project_dialogs.ParametersDialog(_Window(scene, history))
    _press(dialog, link.word("pp-add"))
    name = _named(dialog, QLineEdit, link.word("prop-name"))[0]
    name.setText("Supplier")
    name.editingFinished.emit()
    wall = _wall(scene)

    def row():
        return next(r for s in bim_sheet.sections(link, scene, [wall])
                    for r in s.rows if r.name == "Supplier")
    _do(model, row().change("Someone"))
    assert row().value == "Someone"


@pytest.mark.parametrize("word, kind", [
    ("systems-add-circuit", "power"), ("systems-add-system", "cold_water")])
def test_a_system_is_made_and_named(model, word, kind) -> None:  # noqa: F811
    scene, history = model
    link = scene.bim
    dialog = project_dialogs.SystemsDialog(_Window(scene, history))
    _press(dialog, link.word(word))
    name = _named(dialog, QLineEdit, link.word("prop-name"))[0]
    name.setText("Kitchen")
    name.editingFinished.emit()
    assert [s["kind"] for s in link.query("systems_list")
            if s["name"] == "Kitchen"] == [kind]


def test_a_zone_is_made(model) -> None:  # noqa: F811
    scene, history = model
    link = scene.bim
    dialog = project_dialogs.ZonesDialog(_Window(scene, history))
    _press(dialog, link.word("zone-add"))
    assert len(link.query("zones_list")) == 1
    _press(dialog, bim_phases.named(
        link, "zone-delete", name=link.query("zones_list")[0]["name"]))
    assert link.query("zones_list") == []
