# SPDX-License-Identifier: GPL-3.0-or-later
"""NBR 6118 (core/nbr6118.py) against the worked tables of P. S. Bastos,
Unesp Bauru: *Ancoragem* (2024) A-1 and A-2, *Flexão Simples* (2023) Table 2
and *Fundamentos do Concreto Armado* (2023) 2.4 and 2.6. None of these
figures is changed by Amendment 1 (2026)."""
from __future__ import annotations

import pytest

from core import nbr6118 as code
from core.nbr6118 import MPA, Concrete

GRADES = (20, 25, 30, 35, 40, 45, 50)
#: Diameter (mm): (poor bond, good bond), each (straight, hooked) for C20,
#: C25… C50, in cm.
A1 = {
    6.3: ("39 28 34 24 30 21 27 19 25 17 23 16 21 15",
          "28 19 24 17 21 15 19 13 17 12 16 11 15 10"),
    8: ("50 35 43 30 38 27 34 24 31 22 29 20 27 19",
        "35 24 30 21 27 19 24 17 22 15 20 14 19 13"),
    10: ("62 44 54 38 48 33 43 30 39 28 36 25 34 24",
         "44 31 38 26 33 23 30 21 28 19 25 18 24 17"),
    12.5: ("78 55 67 47 60 42 54 38 49 34 45 32 42 30",
           "55 38 47 33 42 29 38 26 34 24 32 22 30 21"),
    16: ("100 70 86 60 76 53 69 48 63 44 58 41 54 38",
         "70 49 60 42 53 37 48 34 44 31 41 29 38 27"),
    20: ("125 87 108 75 95 67 86 60 79 55 73 51 68 47",
         "87 61 75 53 67 47 60 42 55 39 51 36 47 33"),
    25: ("156 109 135 94 119 83 108 75 98 69 91 64 85 59",
         "109 76 94 66 83 58 75 53 69 48 64 45 59 42"),
    32: ("200 140 172 121 152 107 138 96 126 88 116 81 108 76",
         "140 98 121 84 107 75 96 67 88 62 81 57 76 53"),
    40: ("271 190 234 164 207 145 187 131 171 120 158 111 147 103",
         "190 133 164 115 145 102 131 92 120 84 111 77 103 72")}
A2 = {
    4.2: ("71 50 61 43 54 38 49 34 45 31 41 29 38 27",
          "50 35 43 30 38 26 34 24 31 22 29 20 27 19"),
    5: ("84 59 73 51 64 45 58 41 53 37 49 34 46 32",
        "59 41 51 36 45 32 41 28 37 26 34 24 32 22"),
    8: ("135 94 116 81 103 72 93 65 85 59 79 55 73 51",
        "94 66 81 57 72 50 65 46 59 42 55 38 51 36"),
    9.5: ("160 112 138 97 122 86 110 77 101 71 93 65 87 61",
          "112 78 97 68 86 60 77 54 71 49 65 46 61 43")}


@pytest.mark.parametrize("steel, table", [("CA-50", A1), ("CA-60", A2)])
def test_anchorage_is_that_of_the_tables(steel, table):
    for mm, rows in table.items():
        d = mm / 1000
        for good, row in zip((False, True), rows):
            told = list(map(int, row.split()))
            for grade, straight, hooked in zip(GRADES, told[::2], told[1::2]):
                lb = code.basic_anchorage(Concrete(grade), steel, d, good)
                # In C50 the table leaves out the 25 diameters that equation
                # 3 of the same text (9.4.2.4) asks for: here they are kept.
                if lb == pytest.approx(25 * d):
                    assert lb * 100 >= straight - .5
                    continue
                got = (lb, code.anchorage(lb, d, hook=True))
                assert [100 * v for v in got] == pytest.approx(
                    [straight, hooked], abs=.51), (steel, mm, grade, good)


def test_the_least_anchorage():
    lb = code.basic_anchorage(Concrete(25), "CA-50", .010, True)
    assert code.anchorage(lb, .010, used=.1) == pytest.approx(.3 * lb)
    assert code.anchorage(.20, .008, used=.1) == pytest.approx(.10)
    # 16 mm hooked on a support: r + 5.5 diameters against 10 diameters.
    lb = code.basic_anchorage(Concrete(25), "CA-50", .016, True)
    assert code.least_on_support(lb, .016, "CA-50") == pytest.approx(
        max(.3 * lb, .16))
    assert code.hook_leg("CA-50", .010) == pytest.approx(.110)


def test_laps_by_the_bars_lapped_in_the_section():
    lb = code.basic_anchorage(Concrete(25), "CA-50", .016, True)
    assert lb == pytest.approx(.603, abs=.001)
    # 4 bars of 16 mm in C25, half of them lapped: 108 cm, not 72.
    assert code.tension_lap(lb, .016, .50) == pytest.approx(1.085, abs=.002)
    assert code.tension_lap(lb, .016, .20) == pytest.approx(.723, abs=.002)
    for share, a in ((.21, 1.4), (.33, 1.6), (.34, 1.8), (.51, 2.0), (1, 2)):
        assert code.tension_lap(lb, .016, share) == pytest.approx(a * lb)
    assert code.tension_lap(.1, .008, .5) == pytest.approx(.20)
    assert code.compression_lap(lb, .016) == pytest.approx(lb)
    assert code.compression_lap(lb, .016, .2) == pytest.approx(.6 * lb)


def test_laps_near_one_another_are_in_one_section():
    one = [(0, 1), (0, 1), (3, 4), (3, 4)]
    assert code.lapped_share(one, 4) == .5
    assert code.lapped_share([(0, 1), (.9, 1.9), (3, 4)], 4) == .5
    # Their nearest ends 0.15 of a lap apart, then 0.25.
    assert code.lapped_share([(0, 1), (1.15, 2.15)], 4) == .5
    assert code.lapped_share([(0, 1), (1.25, 2.25)], 4) == .25
    assert code.lapped_share([], 4) == 0


def test_bond_by_the_place_of_the_bar():
    assert code.good_bond(.40, .30) and not code.good_bond(.40, .36)
    assert code.good_bond(.60, .30) and not code.good_bond(.60, .31)
    assert code.good_bond(1.0, .65)


def test_materials():
    for grade, fctm in zip(GRADES, (2.21, 2.56, 2.90, 3.21, 3.51, 3.80,
                                    4.07)):
        c = Concrete(grade)
        assert c.fctm / MPA == pytest.approx(fctm, abs=.006)
        assert c.fctk_low == pytest.approx(.7 * c.fctm)
    c25, c45 = Concrete(25), Concrete(45, rock="basalt")
    assert c25.fcd / MPA == pytest.approx(17.857, abs=.001)
    assert c25.eci / MPA == pytest.approx(28000)
    assert c25.ecs / MPA == pytest.approx(.8625 * 28000)
    assert (c25.eta, Concrete(40).eta) == (1, 1)
    assert c45.eta == pytest.approx(.9615, abs=1e-4)
    assert c45.eci / MPA == pytest.approx(1.2 * 5600 * 45 ** .5)
    assert Concrete(50).ecs == pytest.approx(.925 * Concrete(50).eci)
    assert code.fyd("CA-50") / MPA == pytest.approx(434.78, abs=.01)
    for bad in (15, 28, 55):
        with pytest.raises(ValueError):
            Concrete(bad)


def test_the_least_steel_is_that_of_table_17_3():
    for grade, told in zip(GRADES, (.150, .150, .150, .164, .179, .194,
                                    .208)):
        assert 100 * code.least_ratio(Concrete(grade)) == pytest.approx(
            told, abs=.0011), grade
    # Another steel or coefficient asks for the sum again (note a).
    assert code.least_ratio(Concrete(50), "CA-60") < code.least_ratio(
        Concrete(50))
    assert 1e6 * code.least_stirrups(Concrete(25), "CA-60") == \
        pytest.approx(855, abs=1)


def test_cover_by_exposure():
    assert [code.cover("slab", k, 20) for k in code.CLASSES] == [
        .020, .025, .035, .045]
    assert [code.cover("beam", k, 20) for k in code.CLASSES] == [
        .025, .030, .040, .050]
    assert [code.cover("foundation", k, 20) for k in code.CLASSES] == [
        .030, .030, .040, .050]
    assert code.cover("column_soil", 1, 50, reduced=True) == .045
    # Better than the least grade, 5 mm less; the least one, none.
    assert code.cover("beam", 2, 30, reduced=True) == .025
    assert code.cover("beam", 2, 25, reduced=True) == .030
    assert code.cover("beam", 3, 30, dry_inside=True) == .030
    assert code.cover("foundation", 3, 30, dry_inside=True) == .040
    assert code.most_aggregate(.020) == pytest.approx(.024)


def test_limits_of_detailing():
    assert code.clear_between(.010, .019) == pytest.approx(.0228)
    assert code.clear_between(.025, .019) == .025
    assert code.clear_between(.010, .019, upright=True) == .02
    assert code.thin_column(.14) == pytest.approx(1.25)
    assert code.thin_column(.19) == pytest.approx(1.0)
    assert code.column_apart(.19) == .38 and code.column_apart(.3) == .40
    assert code.column_stirrups(.2, .010, "CA-50") == pytest.approx(.12)
    assert code.column_stirrups(.15, .016, "CA-50") == .15
    assert code.column_stirrups(.4, .010, "CA-25") == .20
    assert code.beam_stirrups(.36) == pytest.approx(.216)
    assert code.beam_stirrups(.9) == .30
    assert code.beam_stirrups(.9, True) == .20
    assert code.beam_legs(.5) == .5 and code.beam_legs(.5, True) == .30
    assert code.slab_apart(.08, .008) == .16
    assert code.slab_apart(.12, .008) == .20
    assert code.slab_apart(.12, .020) == pytest.approx(.30)
    assert code.stirrup_tail(.005, 135) == .05
    assert code.stirrup_tail(.0125, 135) == pytest.approx(.0625)
    assert code.stirrup_tail(.005, 90) == .07
