# SPDX-License-Identifier: GPL-3.0-or-later
"""What the structural design keeps in a document (core/calc_store.py)."""
from __future__ import annotations

import numpy as np
import pytest

from core import calc_store
from core.calc_store import (LaterVersion, Results, SetResultsCommand,
                             section, set_sections)
from core.history import CompoundCommand, History
from core.scene import Scene
from formats import igz

MODEL = {"nodes": [{"id": "1", "at": [0, 0, 0]}], "analyses": []}


def _results(model=MODEL):
    return Results(calc_store.mark(model, "1"), {"V1": {"used": .82}},
                   {"V1/u": np.arange(6.).reshape(2, 3)})


def test_decisions_are_undone_and_others_stay():
    scene = Scene()
    history = History(scene)
    history.execute(set_sections(scene, criteria={"fck": 25}, prices={"kg": 9}))
    history.execute(set_sections(scene, criteria={"fck": 30}))
    assert section(scene, "criteria") == {"fck": 30}
    assert section(scene, "prices") == {"kg": 9}
    history.undo()
    assert section(scene, "criteria") == {"fck": 25}
    history.execute(set_sections(scene, criteria=None, prices=None))
    assert calc_store.KEY not in scene.plugin_data
    assert section(scene, "uses", {}) == {}
    with pytest.raises(KeyError):
        set_sections(scene, colour=1)


def test_a_document_keeps_both(tmp_path):
    scene = Scene()
    history = History(scene)
    history.execute(set_sections(scene, soil={"sigma": 200}))
    history.execute(SetResultsCommand(_results()))
    igz.save_scene(scene, tmp_path / "a.igz")
    again = Scene()
    igz.load_into(again, tmp_path / "a.igz")
    assert section(again, "soil") == {"sigma": 200}
    assert again.calc_results.summary == {"V1": {"used": .82}}
    assert (again.calc_results.numbers["V1/u"]
            == scene.calc_results.numbers["V1/u"]).all()
    assert calc_store.state(again, calc_store.mark(MODEL, "1")) == "current"
    # Opened over it, a document without results leaves none behind.
    igz.save_scene(Scene(), tmp_path / "b.igz")
    igz.load_into(again, tmp_path / "b.igz")
    assert again.calc_results is None
    assert calc_store.state(again, calc_store.mark(MODEL, "1")) == "none"


def test_another_structure_makes_them_stale():
    scene = Scene()
    scene.calc_results = _results()
    same = {"analyses": [], "nodes": [{"at": [0, 0, 0], "id": "1"}]}
    moved = {"nodes": [{"id": "1", "at": [0, 0, .1]}], "analyses": []}
    assert calc_store.state(scene, calc_store.mark(same, "1")) == "current"
    assert calc_store.state(scene, calc_store.mark(moved, "1")) == "stale"
    # Worked out by an analysis put right since.
    assert calc_store.state(scene, calc_store.mark(same, "2")) == "stale"


@pytest.mark.parametrize("name", [calc_store.SUMMARY, calc_store.NUMBERS])
@pytest.mark.parametrize("damage", [lambda b: b[:len(b) // 2],
                                    lambda b: b"", lambda b: b"[]"])
def test_damaged_results_do_not_keep_a_document_shut(name, damage):
    files = calc_store.files(_with(_results()))
    files[name] = damage(files[name])
    scene = _with(_results())
    calc_store.adopt(scene, files)
    assert scene.calc_results is None


def test_an_adjustment_is_one_step():
    scene = Scene()
    scene.calc_results = before = _results()
    history = History(scene)
    history.execute(CompoundCommand([
        set_sections(scene, locks={"V1": True}), SetResultsCommand(None)]))
    assert scene.calc_results is None and section(scene, "locks")
    history.undo()
    assert scene.calc_results is before and section(scene, "locks") is None
    history.redo()
    assert scene.calc_results is None and section(scene, "locks")


def test_a_later_version_is_read_and_not_written_over():
    scene = Scene()
    scene.plugin_data[calc_store.KEY] = {"version": 9, "soil": {"sigma": 1}}
    assert section(scene, "soil") == {"sigma": 1}
    with pytest.raises(LaterVersion):
        set_sections(scene, soil={"sigma": 2})
    files = calc_store.files(_with(_results()))
    files[calc_store.SUMMARY] = files[calc_store.SUMMARY].replace(
        b'"version": 1', b'"version": 9')
    calc_store.adopt(scene, files)
    assert scene.calc_results is None


def _with(results):
    scene = Scene()
    scene.calc_results = results
    return scene
