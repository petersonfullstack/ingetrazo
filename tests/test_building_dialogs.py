# SPDX-License-Identifier: GPL-3.0-or-later
"""Elements trimmed, aligned, mirrored and joined (core/bim_pair.py), and the
windows of finishes, units, pipe series and pressure, against the real
engine."""
from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtWidgets import QComboBox, QLineEdit

from core import bim_link, bim_pair, bim_place, bim_types, bim_walls
from tests.test_bim_phases import (_do, _named, _press, _wall, _Window,
                                   model, pytestmark)  # noqa: F401
from views import building_dialogs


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
