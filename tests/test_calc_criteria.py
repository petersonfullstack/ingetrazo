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


# ---- what is said of one sort of piece -------------------------------------------------

def test_a_sort_has_what_its_group_has_until_it_is_told():
    c = Criteria(sorts={"7": "wall", "8": "ribbed", "9": "pile"})
    assert c.grade("column", 7) == c.grade("column") == 25
    new, notes = changed(c, exposures={"wall": 3}, cover={"ribbed": .035},
                         gravel={"cap": .025}, rocks={"stair": "basalt"})
    # The concrete of the walls alone went up with their class.
    assert (new.grade("column", 7), new.grade("column", 1)) == (30, 25)
    assert len(notes) == 1 and new.cover("column", 7) == .040
    assert new.cover("slab", 8) == .035 and new.cover("slab", 2) == .025
    assert (new.aggregate("cap"), new.aggregate("foundation")) == (.025, .019)
    assert new.concrete("stair").eci > new.concrete("slab").eci
    # What holds earth is asked for as a foundation, a wall too.
    assert new.sort("foundation", 7) == "foundation"
    # As the group again.
    back, _ = changed(new, exposures={"wall": None}, cover={"ribbed": None})
    assert back.exposure("column", 7) == 2 and back.cover("slab", 8) == .025
    with pytest.raises(Refused):
        changed(c, grade={"wall": 20})
    with pytest.raises(Refused):
        changed(c, gravel={"stair": .040})


def test_bars_of_a_use_nothing_is_said_of():
    c, _ = changed(Criteria(), bars={"beam_main": [["CA-50", .0125],
                                                   ["CA-50", .020]]})
    assert c.bars("rib_low") == [("CA-50", .008), ("CA-50", .0125)]
    assert ("CA-50", .0063) in c.bars("rib_top")
    assert c.bars("wall_up") == c.bars("wall_level") == c.bars("stair")
    new, _ = changed(c, bars={"wall_up": [["CA-50", .010]]})
    assert new.bars("wall_up") == [("CA-50", .010)]
    assert new.bars("wall_level") == c.bars("wall_level")


@pytest.mark.parametrize("change, clause", [
    ({"bars": {"beam_main": [["CA-25", .010]]}}, "9.4.2.1"),
    ({"bars": {"slab_shear": [["CA-25", .0063]]}}, "9.4.2.1"),
    ({"bars": {"beam_stirrup": [["CA-25", .0063]]}, "hook": 90}, "9.4.6.1")])
def test_smooth_bars_are_for_stirrups(change, clause):
    with pytest.raises(Refused) as why:
        changed(Criteria(), **change)
    assert clause in str(why.value)
    c, _ = changed(Criteria(), bars={"beam_stirrup": [["CA-25", .0063]]})
    assert c.bars("beam_stirrup") == [("CA-25", .0063)]


def test_those_of_the_program_are_put_back():
    c = cc.with_piece(changed(Criteria(), grade={"beam": 40, "wall": 35},
                              cover={"slab": .05}, waste=.2)[0], "beam", 3,
                      grade=30)
    back = cc.replaced(c)
    assert back.data == {**cc.SUGGESTED, "pieces": c["pieces"]}
    assert back.grade("beam", 3) == 30 and back.cover("slab") == .025
    # A standard with less in it leaves nothing of what was there.
    assert cc.replaced(c, {"grade": {**cc.SUGGESTED["grade"], "slab": 30}}
                       ).cover("slab") == .025


def test_each_kind_may_lose_another_part_of_its_steel():
    from core import calc_criteria, calc_report
    c, _ = calc_criteria.changed(calc_criteria.Criteria(), losses={
        "slabs": .05})
    assert (c.lost("slabs"), c.lost("beams")) == (.05, .10)
    whole = type("Whole", (), {"criteria": c})()
    rows = [{"kind": "slabs", "kg": 1000.0}, {"kind": "beams", "kg": 1000.0}]
    assert "2150" in calc_report._bought(whole, rows, 2000.0).replace(
        ".", "").replace(",", "")


def test_what_the_review_of_the_criteria_added():
    """A piece hard to cast alone, a steel of the user, a narrower crack."""
    from core import calc_criteria
    from core.calc_criteria import Criteria, Refused, changed
    c, _ = changed(Criteria(), hard={"column": True}, design={"crack": 2e-4},
                   steels={"Mine": {"fy": 300, "fu": 400, "bent": False},
                           "Sheet": {"fy": 300, "fu": 330, "bent": True}})
    assert c.concrete("column").gamma == pytest.approx(1.54)
    assert c.concrete("beam").gamma == pytest.approx(1.4)
    assert c.concrete("wall").gamma == pytest.approx(1.54), "of the columns"
    assert (c.crack(2), c.crack(4)) == (2e-4, 2e-4)
    assert Criteria().crack(1) == 4e-4
    assert c.steels()["Mine"] == (300, 400) and "Sheet" not in c.steels()
    assert c.steels(True)["Sheet"] == (300, 330)
    assert changed(c, steel="Mine")[0]["steel"] == "Mine"
    with pytest.raises(Refused):
        changed(changed(c, steel="Mine")[0], steels={"Mine": None})
    with pytest.raises(Refused):
        changed(c, steels={"Weak": {"fy": 400, "fu": 410, "bent": False}})
    assert calc_criteria.STEELS.get("Mine") is None
