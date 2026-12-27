# SPDX-License-Identifier: GPL-3.0-or-later
"""Bars placed by a design and read back bar by bar (core/bim_bars.py).
Against the real engine; skipped where it is not installed."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from core import bim_engine, bim_link, levels
from core.bim_bars import bar_sets
from core.history import History, SetPluginDataCommand
from core.scene import Scene
from formats import igz

# The suite's own LOCALAPPDATA is an empty folder.
os.environ.setdefault(bim_engine.ENV, str(
    Path.home() / "AppData" / "Local" / "IngeTrazo" / "bim-engine"))
pytestmark = pytest.mark.skipif(bim_engine.find_engine() is None,
                                reason="the BIM engine is not installed")


@pytest.fixture
def beam():
    """A scene, its history and the engine's id of a beam of 6 m."""
    scene = Scene()
    history = History(scene)
    history.execute(SetPluginDataCommand(levels.KEY, levels.payload(
        [{"id": "g", "name": "Ground", "z": 0.0},
         {"id": "s", "name": "Slab", "z": 3.0}])))
    made = bim_link.BimCommand(lambda link, _s: link.run(
        "beam_create", start=[0, 0], end=[6, 0],
        level=link.levels()[1]["id"])["id"])
    assert history.execute(made), history.last_error
    yield scene, history, made.result
    bim_link.close(scene)


def _place(history, **given):
    step = bim_link.BimCommand(lambda link, _s: link.run(
        "rebar_place", **given)["ids"])
    assert history.execute(step), (history.last_rejected, history.last_error)
    return [str(i) for i in step.result]


def test_bars_are_placed_read_saved_and_undone(beam, tmp_path):
    scene, history, host = beam
    top, near, far = _place(history, sets=[
        {"host": host, "layout": "top", "diameter": .0125, "count": 2,
         "cover": .03, "from": 4.5, "to": 7.2, "legs": [0, .25]},
        {"host": host, "layout": "stirrups", "diameter": .005, "cover": .03,
         "spacing": .1, "from": .05, "to": 1.05},
        {"host": host, "layout": "stirrups", "diameter": .005, "cover": .03,
         "spacing": .2, "from": 1.25, "to": 5.85}])
    found = {s.id: s for s in bar_sets(scene.bim, [host])}
    assert set(found) == {top, near, far}
    bars = found[top]
    assert bars.host == str(host) and bars.diameter == pytest.approx(.0125)
    assert len(bars.bars) == 2 and not bars.bars[0].closed
    assert bars.bars[0].length == pytest.approx(2.7 + .25)
    assert bars.bars[0].points[:, 0] == pytest.approx([4.5, 7.2, 7.2])
    assert bars.weight == pytest.approx(2 * 2.95 * .963, rel=.01)
    assert len(found[near].bars) == 11 and found[near].bars[0].closed
    assert len(found[far].bars) == 24
    assert bar_sets(scene.bim, [host + 1000]) == []

    igz.save_scene(scene, tmp_path / "a.igz")
    again = Scene()
    igz.load_into(again, tmp_path / "a.igz")
    kept = {s.id: s for s in bar_sets(again.bim)}
    assert kept[top].set == bars.set and len(kept[far].bars) == 24
    bim_link.close(again)

    history.undo()
    assert bar_sets(scene.bim) == []
    history.redo()
    assert len(bar_sets(scene.bim)) == 3
