# SPDX-License-Identifier: GPL-3.0-or-later
"""Elements trimmed, aligned, mirrored and joined (core/bim_pair.py), and the
windows of finishes, units, pipe series and pressure, against the real
engine."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest
from PySide6.QtWidgets import QComboBox, QLineEdit

from core import (bim_blocks, bim_link, bim_pair, bim_place, bim_sheet,
                  bim_types, bim_walls, project_views)
from tests.test_bim_phases import (_do, _named, _press, _wall, _Window,
                                   model, pytestmark)  # noqa: F401
from views import building_dialogs
from views.bim_actions import BimActions


def _made(model, a, b) -> str:  # noqa: F811
    command = bim_walls.add_wall(a, b, 0.0)
    _do(model, command)
    return command.result


def _axis(link, i) -> list:
    return np.array(bim_walls.axis_of(link, i)).round(3).tolist()


def _run(model, command, **args) -> dict:  # noqa: F811
    step = bim_link.BimCommand(lambda link, _s: link.run(command, **args))
    _do(model, step)
    return step.result


def test_two_walls_meet_at_a_corner(model) -> None:  # noqa: F811
    link = model[0].bim
    a, b = _made(model, (0, 10), (3, 10)), _made(model, (5, 11), (5, 14))
    _do(model, bim_pair.join("trim", a, (1, 10), b, (5, 13), {}))
    assert _axis(link, a) == [[0, 10], [5, 10]]
    assert _axis(link, b) == [[5, 10], [5, 14]]


def test_a_wall_goes_up_to_another(model) -> None:  # noqa: F811
    link = model[0].bim
    a, b = _made(model, (0, 10), (3, 10)), _made(model, (5, 8), (5, 14))
    _do(model, bim_pair.join("extend", b, (5, 9), a, (1, 10), {}))
    assert _axis(link, a)[1] == [5, 10]


def test_two_walls_are_rounded(model) -> None:  # noqa: F811
    scene = model[0]
    a, b = _made(model, (0, 10), (5, 10)), _made(model, (5, 10), (5, 14))
    before = len(scene.bim.shown)
    _do(model, bim_pair.join("fillet", a, (1, 10), b, (5, 13),
                             {"radius": 1.0}))
    assert len(scene.bim.shown) == before + 1
    assert _axis(scene.bim, a)[1] == [4, 10]


def test_a_wall_is_aligned_and_mirrored(model) -> None:  # noqa: F811
    scene = model[0]
    link = scene.bim
    a, b = _made(model, (0, 10), (5, 10)), _made(model, (0, 12.3), (5, 12.3))
    _do(model, bim_pair.join("align", a, (1, 10), b, (1, 12.3), {}))
    assert _axis(link, b)[0][1] == pytest.approx(10, abs=0.2)
    c = _made(model, (7, 11), (7, 12))
    _do(model, bim_pair.alone("mirror", a, (1, 10), [
        link.shown[c].group], {"copy": False}))
    assert sorted(p[1] for p in _axis(link, c)) == [8, 9]


def test_a_pinned_wall_stays(model) -> None:  # noqa: F811
    scene, history = model
    wall = _wall(scene)
    scene.selection.add(wall)
    _do(model, bim_place.act("pin", scene, 0.0))
    assert scene.bim.params(bim_link.element_id(wall))["pinned"]
    _do(model, bim_place.act("unpin", scene, 0.0))
    assert not scene.bim.params(bim_link.element_id(wall))["pinned"]


def test_two_roofs_join_and_part(model) -> None:  # noqa: F811
    scene = model[0]
    link = scene.bim
    ids = []
    for outline in ([[0, 20], [10, 20], [10, 26], [0, 26]],
                    [[3, 16], [7, 16], [7, 20], [3, 20]]):
        step = bim_link.BimCommand(lambda link, _s, o=outline: link.id_of(
            link.run("roof_create", boundary=o)["id"]))
        _do(model, step)
        ids.append(step.result)
    for i, ridge in zip(ids, (0.0, 90.0)):
        _run(model, "element_set", id=bim_link.number(i), params={
            "shape": {"Gable": {"slope": 0.4, "ridge_deg": ridge}}})
    before = link.shown[ids[1]].group.mesh
    _do(model, bim_pair.join("roof_join", ids[1], (5, 18), ids[0], (5, 22),
                             {}))
    assert link.shown[ids[1]].group.mesh is not before
    scene.selection.clear()
    scene.selection.add(link.shown[ids[1]].group)
    _do(model, bim_place.act("roof_unjoin", scene, 3.0))


def test_a_room_is_finished_and_measured(model) -> None:  # noqa: F811
    scene, history = model
    link = scene.bim
    for a, b in (((0, 10), (5, 10)), ((5, 10), (5, 14)), ((5, 14), (0, 14)),
                 ((0, 14), (0, 10))):
        _made(model, a, b)
    room = _run(model, "room_create", point=[2, 12])["id"]
    dialog = building_dialogs.FinishesDialog(_Window(scene, history))
    _named(dialog, QComboBox, link.word("fm-new"))[0].activated.emit(0)
    finish, = link.query("finish_list")["finishes"]
    _run(model, "room_finish_set", rooms=[room], finish=finish["id"],
         surface="floor")
    total = link.query("finish_index")["finishes"][0]["total"]
    assert total == pytest.approx(4.85 * 3.85, abs=0.01)
    dialog.refresh()
    assert dialog.tabs.count() == 2


def test_the_units_and_the_information(model) -> None:  # noqa: F811
    scene, history = model
    link, window = scene.bim, _Window(scene, history)
    dialog = building_dialogs.UnitsDialog(window)
    _named(dialog, QComboBox, link.word("col-length") if link.word(
        "units-length") == "units-length" else link.word("units-length"))[
            0].activated.emit(1)
    assert link.query("units_get")["length"]["unit"] == "Centimeter"
    info = building_dialogs.InfoDialog(window)
    client = _named(info, QLineEdit, link.word("info-client"))[0]
    client.setText("Somebody")
    client.editingFinished.emit()
    assert link.query("project_info")["client"] == "Somebody"


def test_a_series_of_pipe_comes_with_its_sizes(model) -> None:  # noqa: F811
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QListWidget
    scene, history = model
    link = scene.bim
    dialog = building_dialogs.PipeSeriesDialog(_Window(scene, history))
    dialog.picked = "BR-PPR-PN20"
    dialog.refresh()
    before = len(link.types("pipe"))
    sizes = _named(dialog, QListWidget, "Sizes")[0]
    sizes.item(1).setCheckState(Qt.Checked)
    _press(dialog, "Use in the project")
    assert len(link.types("pipe")) == before + 1
    assert "BR-PPR-PN20" in {
        s["code"] for s in link.query("pipe_series_list")["series"]}


def test_the_pressure_falls_along_the_pipes(model) -> None:  # noqa: F811
    scene, history = model
    link = scene.bim
    one = _run(model, "pipe_create", start=[0, 30], end=[4, 30])["id"]
    two = _run(model, "pipe_create", start=[4, 30], end=[4, 33])["id"]
    dialog = building_dialogs.PressureDialog(_Window(scene, history))
    for n, button in ((one, "Selected is the source"),
                      (two, "Selected are outlets")):
        scene.selection.clear()
        scene.selection.add(link.shown[link.id_of(n)].group)
        _press(dialog, button)
    answer = dialog._worked()
    assert answer["outlets"][0]["pressure_kpa"] < 100
    assert all(p["flow_m3_h"] == 1 for p in answer["pipes"])
    assert bim_types.count(link, link.row(link.id_of(one))["type"]) == 2


def _rows(model, group, key: str) -> dict:  # noqa: F811
    scene = model[0]
    return {r.name: r for s in bim_sheet.sections(scene.bim, scene, [group])
            if s.key == key for r in s.rows}


def test_a_roof_gets_tiles_and_framing(model) -> None:  # noqa: F811
    scene = model[0]
    link = scene.bim
    roof = _run(model, "roof_create", boundary=[[0, 20], [8, 20], [8, 26],
                                                [0, 26]])["id"]
    _run(model, "element_set", id=roof, params={
        "shape": {"Gable": {"slope": 0.4, "ridge_deg": 0.0}}})
    group = link.shown[link.id_of(roof)].group
    rows = _rows(model, group, "covering")
    _do(model, rows[link.word("prop-covering")].change("CeramicFrench"))
    rows = _rows(model, group, "covering")
    assert int(rows["Tiles"].value) > 500
    _do(model, rows[link.word("prop-framing")].change("TimberTrusses"))
    rows = _rows(model, group, "covering")
    assert int(rows[link.word("prop-truss-count")].value) >= 3
    _do(model, rows[link.word("prop-covering")].change(None))
    assert "Tiles" not in _rows(model, group, "covering")


def test_a_curtain_wall_has_its_grid(model) -> None:  # noqa: F811
    scene = model[0]
    link = scene.bim
    wall = _wall(scene)
    i = bim_link.element_id(wall)
    kind = _run(model, "curtain_type_create", name="Glass")["id"]
    _do(model, bim_types.set_type([wall], kind))
    rows = _rows(model, wall, "curtain")
    before = int(rows["Panels"].value)
    _do(model, rows["Between vertical bars"].change(0.5))
    assert int(_rows(model, wall, "curtain")["Panels"].value) > before
    assert bim_blocks.frame(link, i) is None
    assert len(scene.bim.shown[i].group.mesh.faces) > 20


def test_an_element_is_hidden_in_one_drawing(model) -> None:  # noqa: F811
    scene, history = model
    link = scene.bim
    view = project_views.first_plan(link)
    window = _Window(scene, history)
    window._active_view = lambda: SimpleNamespace(drawing_view=view)
    window.viewport.flash_status = lambda *_a: None
    actions = BimActions(window)
    scene.selection.add(_wall(scene))

    def hidden() -> int:
        return len(link.query("view_graphics_get", view=view)["hidden"])
    actions.in_drawing("view_hide")
    assert hidden() == 1 and not _wall(scene).hidden
    actions.in_drawing("view_show_all")
    assert hidden() == 0
    actions.in_drawing("view_isolate")
    assert hidden() == 1
    history.undo()
    assert hidden() == 0


def test_a_grid_line_is_reached_and_a_hidden_wall_is_not(model) -> None:  # noqa: F811
    from PySide6.QtGui import QVector3D
    from tools.bim_pair import PairTool
    scene = model[0]
    link = scene.bim
    line = link.id_of(_run(model, "grid_create", start=[8, -2],
                           end=[8, 12])["id"])
    wall = _made(model, (0, 10), (3, 10))
    tool = PairTool("extend")
    viewport = SimpleNamespace(scene=scene, pick_group=lambda *_a: None)

    def under(x, y):
        return tool._under(SimpleNamespace(
            viewport=viewport, world=QVector3D(x, y, 0),
            screen=SimpleNamespace(x=lambda: 0, y=lambda: 0)))
    assert under(8.1, 5) == line and under(1, 10.05) == wall
    link.shown[wall].group.hidden = True
    assert under(1, 10.05) is None
    _do(model, bim_pair.join("extend", line, (8, 5), wall, (1, 10), {}))
    assert _axis(link, wall)[1] == [8, 10]
