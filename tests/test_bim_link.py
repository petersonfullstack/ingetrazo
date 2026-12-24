# SPDX-License-Identifier: GPL-3.0-or-later
"""The BIM engine behind the model (core/bim_link.py): walls drawn, undone,
moved, saved and opened again, and the levels that carry them. Against the
real engine; skipped where it is not installed."""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from PySide6.QtGui import QVector3D

from core import bim_engine, bim_link, levels
from core.group import copy_group
from core.history import (DeleteGroupCommand, History, InsertGroupCommand,
                          MoveGroupCommand, RotateGroupCommand,
                          SetPluginDataCommand)
from core.scene import Scene
from formats import igz

# The suite's own LOCALAPPDATA is an empty folder.
os.environ.setdefault(bim_engine.ENV, str(
    Path.home() / "AppData" / "Local" / "IngeTrazo" / "bim-engine"))
pytestmark = pytest.mark.skipif(bim_engine.find_engine() is None,
                                reason="the BIM engine is not installed")


def _levels(top: float):
    return SetPluginDataCommand(levels.KEY, levels.payload(
        [{"name": "Ground", "z": 0.0}, {"name": "House", "z": 0.2},
         {"name": "Slab", "z": top}]))


@pytest.fixture
def model():
    """A scene with three levels and a 5 m wall on the second."""
    scene = Scene()
    history = History(scene)
    history.notices = []
    history.on_notice = history.notices.append
    history.execute(_levels(3.05))
    assert history.execute(bim_link.add_wall((0, 0), (5, 0), 0.2))
    yield scene, history
    bim_link.close(scene)


def _box(group):
    pts = [v.position for v in group.mesh.vertices]
    return tuple(round(f(getattr(p, k)() for p in pts), 3)
                 for f in (min, max) for k in "xyz")


def _walls(scene):
    """The engine's walls: their ends."""
    return sorted([n["props"]["start"] + n["props"]["end"]
                   for n in scene.bim.nodes.values()
                   if n["type"] == "IfcWall"])


def _volume(scene) -> float:
    """The walls' volume in the engine's own table."""
    row = scene.bim.ask("schedule.csv", id=scene.quantities).split("\n")[1]
    return float(row.split(",")[-1])


def test_a_wall_goes_from_its_level_to_the_next_in_layers(model):
    scene, history = model
    wall, = scene.groups
    assert _box(wall) == (0, -0.1, 0.2, 5, 0.1, 3.05)
    assert {f.attrs["mat"] for f in wall.mesh.faces} == set(scene.materials)
    assert len(scene.materials) == 4
    history.undo()
    assert scene.groups == [] and not scene.materials and not _walls(scene)
    history.redo()
    assert scene.groups == [wall] and _walls(scene) == [[0, 0, 5, 0]]


def test_the_top_level_and_a_near_level_do_not_flatten_a_wall(model):
    scene, history = model
    # The pavement at 0.20 is no ceiling for a wall on the ground.
    history.execute(bim_link.add_wall((0, 5), (5, 5), 0.0))
    assert _box(scene.groups[-1])[2::3] == (0, 3.05)
    # Over the last level there is nothing to go up to.
    history.execute(bim_link.add_wall((0, 9), (5, 9), 3.05))
    assert _box(scene.groups[-1])[2::3] == (3.05, 6.05)


def test_a_level_raised_takes_the_walls_with_it_in_one_undo(model):
    scene, history = model
    history.execute(_levels(3.4))
    assert _box(scene.groups[0])[5] == 3.4
    history.undo()
    assert _box(scene.groups[0])[5] == 3.05
    assert [s["z"] for s in scene.bim.storeys()] == [0, 0.2, 3.05]


def test_moved_turned_copied_and_erased_with_the_common_tools(model):
    scene, history = model
    wall = scene.groups[0]
    history.execute(MoveGroupCommand(wall, QVector3D(0, -2, 0)))
    assert _walls(scene) == [[0, -2, 5, -2]]
    history.execute(RotateGroupCommand(
        wall, QVector3D(0, -2, 0), QVector3D(0, 0, 1), 90))
    assert _walls(scene) == [pytest.approx([0, -2, 0, 3], abs=1e-4)]
    history.undo()
    history.execute(InsertGroupCommand(copy_group(wall, QVector3D(0, 6, 0))))
    assert _walls(scene) == [[0, -2, 5, -2], [0, 4, 5, 4]]
    assert len({bim_link.element_id(g) for g in scene.groups}) == 2
    history.execute(DeleteGroupCommand(wall))
    assert _walls(scene) == [[0, 4, 5, 4]]
    history.undo()
    history.undo()
    history.undo()
    assert _walls(scene) == [[0, 0, 5, 0]]
    assert _box(wall) == (0, -0.1, 0.2, 5, 0.1, 3.05)
    assert not history.notices


def test_a_wall_reshaped_by_hand_becomes_a_plain_group(model):
    scene, history = model
    from core.history import ReplaceGroupMeshCommand
    from core.mesh import Mesh
    other = Mesh()
    other.add_face([QVector3D(0, 0, 0), QVector3D(1, 0, 0),
                    QVector3D(1, 1, 0)])
    wall = scene.groups[0]
    history.execute(ReplaceGroupMeshCommand(wall, other))
    assert bim_link.element_id(wall) is None and not _walls(scene)
    assert history.notices
    history.undo()
    assert bim_link.element_id(wall) and _walls(scene) == [[0, 0, 5, 0]]


@pytest.mark.parametrize("fmt", ("auto", "json"))
def test_saved_and_opened_again(model, tmp_path, fmt):
    scene, history = model
    history.execute(bim_link.add_wall((5, 0), (5, 4), 0.2))
    igz.save_scene(scene, tmp_path / "house.igz", fmt=fmt)
    other = Scene()
    igz.load_into(other, tmp_path / "house.igz")
    try:
        assert [_box(g) for g in other.groups] == [
            _box(g) for g in scene.groups]
        again = History(other)
        # The engine is asleep until the levels need it.
        assert other.bim.nodes == {}
        again.execute(_levels(3.4))
        assert [_box(g)[5] for g in other.groups] == [3.4, 3.4]
        assert _walls(other) == _walls(scene)
        again.undo()
        assert [_box(g)[5] for g in other.groups] == [3.05, 3.05]
    finally:
        bim_link.close(other)


def test_an_engine_that_stops_comes_back_with_its_undo(model):
    scene, history = model
    history.execute(bim_link.add_wall((5, 0), (5, 4), 0.2))
    scene.bim._engine._process.kill()
    scene.bim._engine._process.wait()
    history.undo()
    assert _walls(scene) == [[0, 0, 5, 0]]
    history.undo()
    assert not _walls(scene) and not scene.groups
    history.redo()
    history.redo()
    assert _walls(scene) == [[0, 0, 5, 0], [5, 0, 5, 4]]
    assert {bim_link.element_id(g) for g in scene.groups} <= set(
        scene.bim.nodes)


def test_without_the_engine_the_wall_is_refused_and_says_why(monkeypatch):
    monkeypatch.setenv(bim_engine.ENV, "nowhere")
    scene = Scene()
    history = History(scene)
    assert not history.execute(bim_link.add_wall((0, 0), (5, 0), 0.0))
    assert "not installed" in history.last_rejected
    assert not scene.groups and not history.undo_stack


def test_the_engines_table_measures_the_wall(model):
    scene, _history = model
    made = {}
    history = _history
    history.execute(bim_link.BimCommand(lambda link, _s: made.update(link.run(
        "architecture.createSchedule", kind="quantities", name="Q"))))
    scene.quantities = made["id"]
    assert _volume(scene) == pytest.approx(5 * 2.85 * 0.2, abs=1e-3)
