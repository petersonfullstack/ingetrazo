# SPDX-License-Identifier: GPL-3.0-or-later
"""The structural analysis asked for from Python (core/calc_engine.py). What
it answers is proved in rust/ingetrazo_calc/src/proofs.rs; here, that it is
asked, heard, refused and stopped. Skipped where it is not installed."""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

import pytest

from core import calc_engine
from core.bim_engine import EngineError
from core.calc_engine import Calc, CalcRefused

# The suite's own LOCALAPPDATA is an empty folder.
os.environ.setdefault(calc_engine.ENV, str(
    Path.home() / "AppData" / "Local" / "IngeTrazo" / "bim-engine"))
pytestmark = pytest.mark.skipif(calc_engine.find_calc() is None,
                                reason="the analysis is not installed")

HELD = [True] * 6


def _beam(**more) -> dict:
    return {
        "nodes": [{"id": "1", "at": [0, 0, 0]}, {"id": "2", "at": [6, 0, 0]}],
        "supports": [{"node": "1", "fix": HELD}, {"node": "2", "fix": HELD}],
        "members": [{"id": "b", "kind": "beam", "i": "1", "j": "2",
                     "e": 25e6, "g": 1e7, "a": .1, "iy": 2.0833e-3,
                     "iz": 3.3333e-4, "it": 1e-3,
                     "release": [[None] * 4 + [0, None]] * 2}],
        "cases": [{"id": "q", "loads": [
            {"type": "line", "member": "b", "dir": [0, 0, -1],
             "q": [10, 10]}]}],
        "analyses": [{"id": "elu", "sets": [
            {"id": "u", "factors": {"q": 1.4}}]}], **more}


def test_a_beam_is_solved_and_read_along():
    calc = Calc()
    heard = []
    got = calc.analyse(_beam(), told=heard.append)
    one = got["analyses"][0]["sets"][0]
    assert one["applied"][2] == pytest.approx(-84)
    assert one["reacted"][2] == pytest.approx(84)
    assert one["reactions"].reshape(-1, 6)[:, 2] == pytest.approx([42, 42])
    assert [h["doing"] for h in heard] == ["mesh", "solve", "solve"]
    assert heard[-1]["done"] == heard[-1]["all"] == 1
    rows = calc.bars("elu")["b"]["u"]
    assert rows[:, 5].max() == pytest.approx(1.4 * 45)
    calc.close()


def test_a_refusal_says_why_and_the_next_is_answered():
    calc = Calc()
    loose = _beam(supports=[{"node": "1", "fix": HELD}])
    with pytest.raises(CalcRefused) as why:
        calc.analyse(loose)
    assert why.value.code == "loose" and why.value.about.startswith("2")
    with pytest.raises(CalcRefused) as why:
        calc.analyse({"nodes": 3})
    assert why.value.code == "words"
    assert calc.analyse(_beam())["analyses"]
    calc.close()


def test_it_is_stopped_from_another_thread():
    # A floor of 40 × 40 m cut small: seconds of work.
    side = 40
    model = {
        "nodes": [{"id": f"{x}{y}", "at": [x * side, y * side, 0]}
                  for x in (0, 1) for y in (0, 1)],
        "supports": [{"node": f"{x}{y}", "fix": HELD}
                     for x in (0, 1) for y in (0, 1)],
        "slabs": [{"id": "s", "t": .5, "e": 25e6, "nu": .2, "outline": [
            [0, 0, 0], [side, 0, 0], [side, side, 0], [0, side, 0]]}],
        "mesh": .1, "analyses": [{"id": "a", "sets": []}]}
    calc = Calc()
    began = time.monotonic()
    threading.Timer(.5, calc._process.kill).start()
    with pytest.raises(EngineError):
        calc.analyse(model)
    assert time.monotonic() - began < 5
    assert not calc.alive


def test_who_stops_listening_does_not_get_the_answer_later():
    calc = Calc()

    def give_up(_doing):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        calc.analyse(_beam(), told=give_up)
    assert not calc.alive
    with pytest.raises(EngineError):
        calc.analyse(_beam())


def test_what_may_not_be_meant_is_told():
    calc = Calc()
    model = _beam()
    model["analyses"][0]["bending"] = {"bean": .4}
    got = calc.analyse(model)
    assert got["warnings"] == [{"code": "kind-unknown", "about": "elu: bean"}]
    assert got["version"]
    calc.close()
