# SPDX-License-Identifier: GPL-3.0-or-later
"""The criteria of the structural design (core/calc_criteria.py): what the
code refuses, what follows a change, and what the document keeps."""
from __future__ import annotations

import pytest

from core import calc_criteria as cc
from core.calc_criteria import Criteria, Refused, changed
from core.history import History
from core.scene import Scene
from formats import igz


def test_there_are_none_until_they_are_confirmed():
    scene = Scene()
    history = History(scene)
    assert cc.of(scene) is None and not cc.confirmed(scene)
    assert cc.shown(scene).grade("beam") == 25
    assert cc.refusal(Criteria()) is None, "what is proposed is allowed"
    history.execute(cc.keep(scene, Criteria()))
    assert cc.of(scene).cover("beam") == .030
    history.undo()
    assert cc.of(scene) is None


@pytest.mark.parametrize("change, clause", [
    ({"grade": {"beam": 20}}, "7.1"),              # C25 in class II
    ({"grade": {"slab": 55}}, "8.2.1"),
    ({"aggregate": .040}, "7.4.7.6"),
    ({"bars": {"beam_main": []}}, None),
    ({"bars": {"beam_main": [["CA-60", .016]]}}, "7480"),
    ({"bars": {"column_main": [["CA-50", .008]]}}, "18.4.2.1"),
    ({"bars": {"beam_stirrup": [["CA-60", .0042]]}}, "18.3.3.2")])
def test_what_the_code_does_not_allow_is_refused(change, clause):
    with pytest.raises(Refused) as why:
        changed(Criteria(), **change)
    assert clause is None or clause in str(why.value)


def test_gravel_against_the_cover():
    # A slab in class I with a grade over the least one and 5 mm less: 15 mm.
    dry = changed(Criteria(), exposure=1)[0]
    thin, _ = changed(dry, reduced_cover=True, aggregate=.0095)
    assert thin.cover("slab") == .015
    assert changed(thin, aggregate=.0095)[0]
    with pytest.raises(Refused):
        changed(thin, aggregate=.019)              # over 1.2 x 15 = 18 mm


def test_a_harsher_class_raises_the_concretes_and_says_so():
    base, _ = changed(Criteria(), grade={"column": 40})
    new, notes = changed(base, exposure=3)
    assert [new.grade(g) for g in cc.GROUPS] == [30, 40, 30, 30]
    assert len(notes) == 3 and all("7.1" in n for n in notes)
    assert base.grade("beam") == 25, "the ones before stay as they were"
    # Dry rooms take the class next to it, but not in the soil.
    mild, _ = changed(new, dry_inside=True)
    assert (mild.exposure("beam"), mild.exposure("foundation")) == (2, 3)
    assert mild.cover("beam") == .030 and mild.cover("foundation") == .040


def test_what_the_user_asks_for_is_never_less_than_the_code():
    c, _ = changed(Criteria(), cover={"beam": .020, "slab": .035})
    assert c.cover("beam") == .030 and c.cover("slab") == .035
    c, _ = changed(c, badly_cast=True)
    assert c.concrete("beam").gamma == pytest.approx(1.54)


def test_a_piece_of_its_own():
    c = cc.with_piece(Criteria(), "beam", 120, grade=40, cover=.05)
    assert c.concrete("beam", 120).grade == 40
    assert c.cover("beam", 120) == .05 and c.cover("beam", 121) == .030
    with pytest.raises(Refused):
        cc.with_piece(c, "beam", 120, exposure=4, grade=30)
    assert cc.with_piece(c, "beam", 120, grade=None, cover=None)[
        "pieces"] == {}


def test_bars_come_thinnest_first():
    c, _ = changed(Criteria(), bars={"beam_main": [
        ["CA-50", .020], ["CA-50", .010]]})
    assert c.bars("beam_main") == [("CA-50", .010), ("CA-50", .020)]
    assert c.bars("beam_stirrup")[0] == ("CA-60", .005)


def test_soil_and_prices_are_never_supposed_and_all_is_saved(tmp_path):
    scene = Scene()
    history = History(scene)
    assert cc.soil(scene) == {} and cc.prices(scene) == {}
    history.execute(cc.keep(scene, changed(Criteria(), exposure=3)[0]))
    history.execute(cc.keep_values(scene, "soil", pressure=200.0))
    history.execute(cc.keep_values(scene, "prices", steel=9.5))
    with pytest.raises(KeyError):
        cc.keep_values(scene, "soil", colour=1)
    igz.save_scene(scene, tmp_path / "a.igz")
    again = Scene()
    igz.load_into(again, tmp_path / "a.igz")
    assert cc.of(again)["exposure"] == 3 and cc.of(again).grade("beam") == 30
    assert cc.soil(again) == {"pressure": 200.0}
    assert cc.prices(again) == {"steel": 9.5}
    history.execute(cc.keep_values(scene, "soil", pressure=0))
    assert cc.soil(scene) == {}
