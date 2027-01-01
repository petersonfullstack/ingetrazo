# SPDX-License-Identifier: GPL-3.0-or-later
"""The loads of NBR 6120, how they combine (NBR 6118 and NBR 8800) and what
the document keeps of them: against the printed tables and figures, and the
building of P. S. Bastos, "Lajes de Concreto", 3.17."""
from __future__ import annotations

import pytest

from core import calc_criteria, calc_loads, combinations, nbr6120, presize
from core.combinations import Case
from core.history import History
from core.scene import Scene


# ---- NBR 6120 ----------------------------------------------------------------------

def test_table_10_as_it_is_printed():
    q = {k: u.q for k, u in nbr6120.USES.items()}
    assert [q[k] for k in (
        "home.bedroom", "home.laundry", "home.common_corridor", "roof.upkeep",
        "roof.solar", "balcony.home", "balcony.public", "stairs.home_inside",
        "office.room", "school.class", "market.sales", "technical.lift_pit",
        "garage.i", "garage.v")] == [
            1.5, 2, 3, 1, 1.5, 2.5, 4, 2.5, 2.5, 3, 8, 50, 3, 10]
    # Note a: never less on columns and foundations.
    less = {k for k, u in nbr6120.USES.items() if u.less}
    assert {"home.bedroom", "office.room", "hotel.bedroom",
            "hospital.corridor", "stairs.home_common"} <= less
    assert not less & {"home.party", "roof.upkeep", "garage.i", "shop.general",
                       "school.class", "hospital.lab", "hotel.kitchen"}
    assert nbr6120.USES["library.shelves"].load(3.2) == 8.0
    assert nbr6120.USES["storage.general"].load(2.0) == 7.5
    assert nbr6120.USES["garage.i"].hit == (100.0, 50.0, .5)
    assert {u.sort for u in nbr6120.USES.values()} == set(nbr6120.SORTS)


def test_walls_by_table_2_and_their_mortar():
    # As the table has them with 2 cm on each face; then the mortar's own.
    assert [nbr6120.wall_weight("clay", t, .04) for t in (.09, .14, .19)] == [
        1.6, 1.9, 2.3]
    assert nbr6120.wall_weight("clay", .14, .03) == pytest.approx(1.7)
    assert nbr6120.wall_weight("clay", .14, .06) == pytest.approx(2.28)
    assert nbr6120.wall_weight("concrete", .11) == 1.3   # the next: 11,5
    assert nbr6120.wall_weight("clay", .25) is None


def test_wheels_and_tiles():
    # Table 13, column 5, and Figures 3 to 6.
    assert [round(u.spot[0] * u.spot[2] * u.spot[3], 1) for k, u
            in nbr6120.USES.items() if u.place == "garage"] == [
                12, 60, 100, 255, 170]
    assert calc_loads.roof_weight("clay", .40) == .7
    assert calc_loads.roof_weight("clay", .80) is None
    assert calc_loads.roof_weight("t_steel5", .75) == pytest.approx(.075)
    assert calc_loads.roof_weight(1.1, .80) == 1.1


def test_partitions_and_roofs():
    assert [nbr6120.partitions(p) for p in (1.0, 1.5, 3.0, 3.1)] == [
        .5, .75, 1.0, None]
    assert [nbr6120.roof_use(i) for i in (.01, .02, .025, .03, .3)] == [
        .5, .5, .375, .25, .25]


def test_less_load_of_many_floors():
    """Figures 12 and 13, from the top down."""
    home, other = ("home", 300.0), ("office", 300.0)
    first = [None, None, *[home] * 9, None, None]
    assert nbr6120.reductions(first) == [
        1, 1, 1, 1, 1, .8, .6, .4, .4, .4, .4, 1, 1]
    # Floors that are never less do not break the row.
    second = [None, None, *[home] * 4, None, None, *[home] * 5]
    assert nbr6120.reductions(second)[2:] == [
        1, 1, 1, .8, 1, 1, .6, .4, .4, .4, .4]
    # Another use begins again, and so does another area (Figure 14).
    assert nbr6120.reductions([*[home] * 6, *[other] * 5]) == [
        1, 1, 1, .8, .6, .4, 1, 1, 1, .8, .6]
    assert nbr6120.reductions([*[home] * 4, *[("home", 500.0)] * 4]) == [
        1, 1, 1, .8, 1, 1, 1, .8]


# ---- combinations -------------------------------------------------------------------

OWN = Case("g", "G")
HOME = Case("q", "Q", "use", "home", action="q")
SHOP = Case("s", "S", "use", "store", action="s")
WINDS = [Case(f"w{k}", "W", "wind", action="w", way=str(k)) for k in (0, 1)]


def _factors(found) -> list:
    return [c.factors for c in found]


def test_ultimate_combinations_of_concrete():
    assert _factors(combinations.ultimate([OWN])) == [{"g": 1.4}]
    found = _factors(combinations.ultimate([OWN, HOME, SHOP]))
    assert {"g": 1.4, "q": 1.4, "s": 1.12} in found
    assert {"g": 1.4, "q": .7, "s": 1.4} in found
    assert {"g": 1.4, "q": 1.4} in found
    assert {"g": 1.4} in found, "the use may lighten what is far from it"
    assert len(found) == 5
    found = _factors(combinations.ultimate([OWN, HOME, *WINDS]))
    assert {"g": 1.0, "w1": 1.4} in found, "the own weight may help"
    assert {"g": 1.4, "q": 1.4, "w0": .84} in found
    assert {"g": 1.4, "q": .7, "w0": 1.4} in found
    assert not [f for f in found if {"w0", "w1"} <= set(f)]


def test_the_load_of_use_on_some_panels_and_not_on_others():
    sides = [Case("a", "Q", "use", "home", action="q", side="a"),
             Case("b", "Q", "use", "home", action="q", side="b")]
    found = combinations.ultimate([OWN, *sides])
    assert _factors(found) == [
        {"g": 1.4}, {"g": 1.4, "a": 1.4, "b": 1.4}, {"g": 1.4, "a": 1.4},
        {"g": 1.4, "b": 1.4}]
    assert len({c.text([OWN, *sides]) for c in found}) == 4


def test_steel_special_and_the_users_own():
    assert {"g": 1.35, "q": 1.5, "w0": .84} in _factors(
        combinations.ultimate([OWN, HOME, *WINDS], "steel"))
    hit = Case("h", "H", "exceptional", action="h")
    found = combinations.ultimate([OWN, HOME, hit])
    assert [c.factors for c in found if c.kind == "exceptional"] == [
        {"g": 1.2, "h": 1.0}, {"g": 1.2, "h": 1.0, "q": .5}]
    mine = Case("m", "M", "use", "store", action="m", gamma=1.6,
                psi=(1.0, .9, .8))
    found = _factors(combinations.ultimate([OWN, HOME, mine]))
    assert {"g": 1.4, "q": 1.4, "m": 1.6} in found


def test_combinations_of_service():
    cases = [OWN, HOME, SHOP]
    assert {"g": 1.0, "q": .3, "s": .6} in _factors(
        combinations.service(cases, "quasi"))
    assert {"g": 1.0, "q": .4, "s": .6} in _factors(
        combinations.service(cases, "frequent"))
    assert {"g": 1.0, "q": 1.0, "s": .7} in _factors(
        combinations.service(cases, "rare"))
    wind = _factors(combinations.service([OWN, HOME, WINDS[0]], "frequent"))
    assert {"g": 1.0, "w0": .3, "q": .3} in wind
    text = combinations.service(cases, "rare")[0].text(cases)
    assert text.startswith("1 × G + 1 × Q")


def test_the_same_on_a_column():
    many = Case("q", "Q", "use", "home", action="q", less=.4)
    one = combinations.ultimate([OWN, many])[1]
    assert combinations.on_columns(one, [OWN, many]).factors == {
        "g": 1.4, "q": .56}


# ---- first sizes ----------------------------------------------------------------------

def test_sizes_of_the_books():
    # Bastos, Lajes, Table 15.
    for short, long, held, h in (
            (5.86, 6.06, 2, 12), (5.86, 6.56, 2, 13), (2.86, 7.86, 2, 9),
            (4.86, 4.86, 4, 10), (2.56, 4.86, 4, 8), (3.86, 4.86, 3, 10),
            (2.86, 4.86, 3, 9), (2.56, 2.86, 3, 8), (2.86, 3.86, 2, 9)):
        assert presize.slab_thickness(short, long, held, .02, .08) == \
            pytest.approx(h / 100), (short, long)
    # Vigas, 19.1: 719 cm goes on: 59,9, 60 cm.
    assert presize.beam_height(7.19, True) == .60
    assert presize.beam_height(1.8, False) == .25
    # Pilares, 15: 700 kN, 14 cm wide, C30, 645 cm².
    assert presize.column_area(700, 30, .14, True) * 1e4 == pytest.approx(
        645, abs=1)
    # The e-book's of 503,8 kN in C25: 422 cm² by its own rule.
    assert presize.column_area(503.8, 25, .19, True) * 1e4 == pytest.approx(
        422, rel=.02)
    # Sapatas, 1.8: 1.600 kN, 300 kPa, column of 20 x 100: B = 200.
    assert presize.footing(1600, 300, (.2, 1.0)) == (2.0, 2.8, .6)


# ---- the document -------------------------------------------------------------------------

@pytest.fixture
def doc():
    scene = Scene()
    return scene, History(scene)


def test_the_nearest_says_it(doc):
    scene, history = doc
    keep = calc_loads.keep
    history.execute(keep(scene, "storeys", "a", use="home.living", q=2.0,
                         finish="home5"))
    history.execute(keep(scene, "slabs", 7, use="home.laundry"))
    history.execute(keep(scene, "rooms", 9, finish=.3))
    kept = calc_loads.uses(scene)
    on = calc_loads.loaded(calc_loads.entry(kept, "a"))
    assert (on.q, on.finish, on.sort, on.less) == (2.0, 1.0, "home", True)
    # Another use has its own load; the finish is still the storey's.
    on = calc_loads.loaded(calc_loads.entry(kept, "a", 7))
    assert (on.q, on.finish) == (2.0, 1.0)
    assert "q" not in calc_loads.entry(kept, "a", 7)
    assert calc_loads.loaded(calc_loads.entry(kept, "a", 7, 9)).finish == .3
    assert calc_loads.loaded(calc_loads.entry(kept, "b")) is None
    # What the slab's own layers weigh, until the finish is said.
    assert calc_loads.loaded({"use": "home.living"}, .53).finish == .53
    assert calc_loads.loaded({"use": "home.living", "finish": "none"},
                             .53).finish == 0
    history.undo()
    assert calc_loads.uses(scene)["rooms"] == {}
    history.execute(keep(scene, "slabs", 7, use=None))
    assert calc_loads.uses(scene)["slabs"] == {}


def test_what_the_code_does_not_take_is_refused(doc):
    scene, history = doc
    history.execute(calc_loads.keep(scene, "storeys", "a",
                                    use="school.class"))
    for change in ({"q": 2.0}, {"parts": 3.5}):
        with pytest.raises(calc_loads.Refused):
            calc_loads.keep(scene, "storeys", "a", **change)
    with pytest.raises(calc_loads.Refused):
        calc_loads.put_item(scene, {"kind": "line", "name": "x", "level": "a",
                                    "points": [[0, 0]], "value": 1})
    with pytest.raises(calc_loads.Refused):
        calc_loads.put_case(scene, {"name": "x", "nature": "use",
                                    "psi": [.5, .6, .3]})


def test_loads_by_hand_and_cases_of_ones_own(doc):
    scene, history = doc
    history.execute(calc_loads.put_case(scene, {
        "name": "Crane", "nature": "use", "sort": "store"}))
    history.execute(calc_loads.put_item(scene, {
        "kind": "point", "name": "A", "level": "a", "points": [[1, 1]],
        "value": 5.0, "case": "k1"}))
    history.execute(calc_loads.put_item(scene, {
        "kind": "point", "name": "B", "level": "a", "points": [[2, 1]],
        "value": 6.0, "nature": "dead"}))
    first = calc_loads.by_hand(scene)["items"][0]
    history.execute(calc_loads.put_item(scene, {**first, "value": 7.0}))
    kept = calc_loads.by_hand(scene)
    assert [(i["id"], i["value"]) for i in kept["items"]] == [
        ("c1", 7.0), ("c2", 6.0)]
    history.execute(calc_loads.drop_case(scene, "k1"))
    assert [i["name"] for i in calc_loads.by_hand(scene)["items"]] == ["B"]


def test_criteria_kept_for_other_projects():
    assert calc_criteria.own_standard() is None
    made, _notes = calc_criteria.changed(calc_criteria.Criteria(), exposure=3,
                                         aggregate=.0095)
    made = calc_criteria.with_piece(made, "beam", 12, grade=40)
    calc_criteria.keep_standard(made)
    kept = calc_criteria.own_standard()
    assert (kept["exposure"], kept.grade("beam", 12), kept["aggregate"]) == (
        3, 30, .0095)
    from PySide6.QtCore import QSettings
    QSettings().setValue("calc/criteria", "{}x")
    assert calc_criteria.own_standard() is None
    QSettings().remove("calc/criteria")


# ---- factors and combinations of the user's own ------------------------------------------

def test_the_users_own_factors_by_limit_state():
    cases = [OWN, HOME, *WINDS]
    own = {"gamma": {"concrete": {"normal": [1.5, None, None, None]}},
           "psi": {"home": [.7, .6, .4]}}
    found = _factors(combinations.ultimate(cases, own=own))
    assert {"g": 1.5, "q": 1.4, "w0": .84} in found
    assert {"g": 1.5, "q": round(1.4 * .7, 6), "w0": 1.4} in found
    # Of that code alone, and the service by the ψ of the user.
    assert {"g": 1.35, "q": 1.5, "w0": .84} in _factors(
        combinations.ultimate(cases, "steel", own=own))
    assert {"g": 1.0, "q": .4} in _factors(
        combinations.service(cases, "quasi", own))


def test_a_combination_of_the_users_own():
    sides = [Case("a", "Use", "use", "home", action="q", side="a"),
             Case("b", "Use", "use", "home", action="q", side="b")]
    cases = [OWN, *sides, *WINDS]
    assert {k: v[1] for k, v in combinations.groups(cases).items()} == {
        "g": ["g"], "q": ["a", "b"], "w0": ["w0"], "w1": ["w1"]}
    own = {"mine": [{"name": "Crane", "state": "ultimate", "factors": {
        "g": 1.3, "q": 1.1, "w1": 1.0, "gone": 2.0}},
                    {"name": "Later", "state": "rare", "factors": {"g": 1}}]}
    (c,) = [c for c in combinations.ultimate(cases, own=own)
            if c.id.startswith("U")]
    assert c.factors == {"g": 1.3, "a": 1.1, "b": 1.1, "w1": 1.0}
    assert (c.id, c.clause) == ("U1", "Crane")
    assert [c.id for c in combinations.service(cases, "rare", own)
            if c.clause == "Later"] == ["U2"]
    assert not [c for c in combinations.service(cases, "quasi", own)
                if c.id.startswith("U")]
