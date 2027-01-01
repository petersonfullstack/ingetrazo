# SPDX-License-Identifier: GPL-3.0-or-later
"""The Brazilian code for concrete structures, NBR 6118:2023 with its
Amendment 1 of 2026: materials, cover, anchorage, laps and the limits of
detailing. Pure numbers, in metres, kN and kN/m² (1 MPa is :data:`MPA`); the
grade of a concrete is the number in its name (C25 is 25).

Each function names the clause it is of. The figures come from the tables P.
S. Bastos (Unesp Bauru, 2023 and 2024) copies from the code, and the tests
compare them with his worked tables. Concretes above C50 are refused: their
diagram and their limits are others."""
from __future__ import annotations

import math
from dataclasses import dataclass

MPA = 1000.0
#: The classes of concrete taken on (8.2.1), MPa.
GRADES = (20, 25, 30, 35, 40, 45, 50)
#: Coefficients of the resistances in normal combinations (12.4.1, Table
#: 12.1), and what multiplies that of the concrete where it is badly cast.
GAMMA_C, GAMMA_S, BADLY_CAST = 1.4, 1.15, 1.1
#: The factor of the modulus by the rock of the aggregate (8.2.8).
ROCKS = {"basalt": 1.2, "granite": 1.0, "limestone": 0.9, "sandstone": 0.7}
#: The largest size of the aggregate, metres: gravel 0, 1 and 2.
AGGREGATES = (0.0095, 0.019, 0.025)
E_S = 210_000 * MPA
#: Yield strength of each steel, kN/m² (NBR 7480), and its bond (Table 8.2).
YIELD = {"CA-25": 250 * MPA, "CA-50": 500 * MPA, "CA-60": 600 * MPA}
BOND = {"CA-25": 1.0, "CA-50": 2.25, "CA-60": 1.0}
#: Nominal diameters sold of each, metres (NBR 7480).
DIAMETERS = {
    "CA-50": (.0063, .008, .010, .0125, .016, .020, .025, .032, .040),
    "CA-60": (.0042, .005, .006, .007, .008, .0095),
    "CA-25": (.0063, .008, .010, .0125, .016, .020, .025, .032, .040)}
#: The classes of aggressiveness (Table 6.1): the least grade and the most
#: water to cement of reinforced concrete (Table 7.1).
CLASSES = (1, 2, 3, 4)
LEAST_GRADE = {1: 20, 2: 25, 3: 30, 4: 40}
MOST_WATER = {1: .65, 2: .60, 3: .55, 4: .45}
#: Nominal cover with 10 mm of tolerance (Table 7.2), metres; "column_soil"
#: is the stretch of a column in the soil by its footing (note d).
COVER = {"slab": (.020, .025, .035, .045), "beam": (.025, .030, .040, .050),
         "column": (.025, .030, .040, .050),
         "foundation": (.030, .030, .040, .050),
         "pile": (.030, .030, .040, .050),
         "column_soil": (.045, .045, .045, .050)}
#: What a grade above the least one takes off the cover (7.4.7.6), and the
#: least cover on top of a slab that will have its screed (note b).
BETTER_GRADE, UNDER_SCREED = .005, .015
#: The longest bar that may be lapped (9.5.2) and the bars sold, metres.
MOST_LAPPED, STOCK = .032, 12.0
#: Piles cast in the ground and caissons (NBR 6122:2022, Table 4): the grade
#: and the coefficient of the concrete in classes I and II, then in III and
#: IV (None: the kind is not used there).
PILES = {
    "auger": ((30, 2.7), (40, 3.6)), "bored_dry": ((25, 3.1), (40, 5.0)),
    "bored_fluid": ((30, 2.7), (40, 3.6)), "strauss": ((20, 2.5), None),
    "franki": ((20, 1.8), (20, 1.8)), "caisson": ((25, 2.2), (40, 3.6)),
    "root": ((20, 1.6), (20, 1.6)), "micro": ((20, 1.8), (20, 1.8)),
    "hollow_auger": ((20, 1.8), (20, 1.8))}


def area(diameter: float) -> float:
    return math.pi * diameter ** 2 / 4


# ---- materials ---------------------------------------------------------------

@dataclass(frozen=True)
class Concrete:
    """A concrete of a class, its strengths and moduli in kN/m²."""

    grade: int
    gamma: float = GAMMA_C
    rock: str = "granite"

    def __post_init__(self) -> None:
        if self.grade not in GRADES:
            raise ValueError(f"C{self.grade}: only C20 to C50")

    @property
    def fck(self) -> float:
        return self.grade * MPA

    @property
    def fcd(self) -> float:
        return self.fck / self.gamma

    @property
    def eta(self) -> float:
        """What the stress of a section is multiplied by above C40
        (8.2.10.1, 17.2.2)."""
        return min(1.0, (40 / self.grade) ** (1 / 3))

    @property
    def fctm(self) -> float:
        """Mean strength in tension (8.2.5)."""
        return 0.3 * self.grade ** (2 / 3) * MPA

    @property
    def fctk_low(self) -> float:
        return 0.7 * self.fctm

    @property
    def fctk_high(self) -> float:
        return 1.3 * self.fctm

    @property
    def fctd(self) -> float:
        return self.fctk_low / self.gamma

    @property
    def eci(self) -> float:
        """Initial modulus (8.2.8)."""
        return ROCKS[self.rock] * 5600 * math.sqrt(self.grade) * MPA

    @property
    def ecs(self) -> float:
        """Secant modulus (8.2.8)."""
        return min(1.0, 0.8 + 0.2 * self.grade / 80) * self.eci


def fyd(steel: str) -> float:
    return YIELD[steel] / GAMMA_S


# ---- cover -------------------------------------------------------------------

def cover(member: str, exposure: int, grade: int, *, reduced: bool = False,
          dry_inside: bool = False) -> float:
    """The nominal cover of ``member`` (a key of :data:`COVER`) in the class
    ``exposure``. ``dry_inside`` takes the milder class next to it, inside
    dry rooms (Table 6.1, note 1), never in the soil; ``reduced`` takes 5 mm
    off when the concrete is better than the least one (7.4.7.6)."""
    soil = member in ("foundation", "pile", "column_soil")
    k = max(exposure - (dry_inside and not soil), 1)
    out = COVER[member][k - 1]
    if reduced and grade > LEAST_GRADE[k] and member != "column_soil":
        out -= BETTER_GRADE
    return round(out, 4)


def most_aggregate(nominal: float) -> float:
    """The largest aggregate a cover allows (7.4.7.6)."""
    return 1.2 * nominal


# ---- anchorage and laps --------------------------------------------------------

def good_bond(height: float, above: float) -> bool:
    """Whether a flat bar ``above`` metres over the bottom of a piece
    ``height`` high is well placed to bond (9.3.1)."""
    return above <= 0.30 + 1e-9 if height < 0.60 - 1e-9 \
        else height - above >= 0.30 - 1e-9


def bond(concrete: Concrete, steel: str, diameter: float,
         good: bool) -> float:
    """The bond strength fbd (9.3.2.1)."""
    size = 1.0 if diameter < .032 - 1e-9 else (132 - diameter * 1000) / 100
    return BOND[steel] * (1.0 if good else 0.7) * size * concrete.fctd


def basic_anchorage(concrete: Concrete, steel: str, diameter: float,
                    good: bool) -> float:
    """lb, the straight length that anchors all a bar can take (9.4.2.4)."""
    return max(diameter / 4 * fyd(steel) / bond(concrete, steel, diameter,
                                                good), 25 * diameter)


def anchorage(lb: float, diameter: float, *, hook: bool = False,
              used: float = 1.0) -> float:
    """lb,nec (9.4.2.5): ``used`` is the steel asked for over the steel
    there; ``hook`` a bar in tension hooked, its cover square to the hook at
    least three diameters."""
    return max((0.7 if hook else 1.0) * lb * used, 0.3 * lb, 10 * diameter,
               0.10)


def least_on_support(lb: float, diameter: float, steel: str) -> float:
    """The least a hooked bar goes past the face of an end support, whatever
    the force in it (18.3.2.4.1, Amendment 1)."""
    return max(0.3 * lb, 10 * diameter, 0.10,
               hook_on_support(diameter, steel))


def hook_on_support(diameter: float, steel: str) -> float:
    """What of it is of the hook itself (18.3.2.4.1)."""
    return max(0.06, pin(steel, diameter) / 2 + 5.5 * diameter)


def pin(steel: str, diameter: float) -> float:
    """The diameter a hook is bent on (Table 9.1)."""
    small = {"CA-25": 4, "CA-50": 5, "CA-60": 6}[steel]
    large = {"CA-25": 5, "CA-50": 8, "CA-60": 8}[steel]
    return diameter * (small if diameter < .020 - 1e-9 else large)


def stirrup_pin(steel: str, diameter: float) -> float:
    """The diameter a stirrup is bent on (Table 9.2)."""
    if diameter <= .010 + 1e-9:
        return 3 * diameter
    if diameter < .020 - 1e-9:
        return diameter * (4 if steel == "CA-25" else 5)
    return diameter * (5 if steel == "CA-25" else 8)


def hook_leg(steel: str, diameter: float) -> float:
    """The leg of a hook at a right angle, measured to the line of the bar:
    its straight end of 8 diameters (9.4.2.3) past the bend."""
    return 8 * diameter + pin(steel, diameter) / 2 + diameter / 2


def stirrup_tail(diameter: float, angle: float) -> float:
    """The straight end of the hooks of a stirrup (9.4.6)."""
    return max(10 * diameter, .07) if angle < 135 - 1e-6 \
        else max(5 * diameter, .05)


#: α0t by the most of the bars lapped in one section (Table 9.4).
LAPPED = ((.20, 1.2), (.25, 1.4), (1 / 3, 1.6), (.50, 1.8))


def tension_lap(lb: float, diameter: float, share: float, *,
                hook: bool = False, used: float = 1.0) -> float:
    """l0t (9.5.2.2.1) with ``share`` of the bars lapped in the section. Of
    two diameters, the smaller one's (9.5.2.1, 2023)."""
    a = next((a for most, a in LAPPED if share <= most + 1e-6), 2.0)
    return max(a * anchorage(lb, diameter, hook=hook, used=used),
               0.3 * a * lb, 15 * diameter, 0.20)


def compression_lap(lb: float, diameter: float, used: float = 1.0) -> float:
    """l0c (9.5.2.3)."""
    return max(anchorage(lb, diameter, used=used), 0.6 * lb, 15 * diameter,
               0.20)


#: Two laps closer than this part of their length are in one section
#: (9.5.2.1).
SAME_SECTION = 0.20


def lapped_share(laps, bars: int) -> float:
    """The most of ``bars`` lapped in one section: ``laps`` are the ``(from,
    to)`` of each lap along the piece."""
    most = 0
    for a, b in laps:
        near = SAME_SECTION * (b - a) - 1e-9
        most = max(most, sum(c - b < near and a - d < near
                             for c, d in laps))
    return most / bars if bars else 0.0


# ---- least steel ---------------------------------------------------------------

#: ρmin of Table 17.3, for CA-50 and a coefficient of 1.4.
LEAST_RATIO = {20: .00150, 25: .00150, 30: .00150, 35: .00164, 40: .00179,
               45: .00194, 50: .00208}


def least_ratio(concrete: Concrete, steel: str = "CA-50") -> float:
    """ρmin of a rectangular section in bending: Table 17.3, or where it
    does not serve (its note a) the steel for the moment 0.8·W0·fctk,sup with
    d = 0.8·h, at least 0.15 % (17.3.5.2.1)."""
    if steel == "CA-50" and concrete.gamma == GAMMA_C:
        return LEAST_RATIO[concrete.grade]
    moment = 0.8 * concrete.fctk_high / 6            # of a section 1 x 1
    d, stress = 0.8, 0.85 * concrete.eta * concrete.fcd
    y = d - math.sqrt(d * d - 2 * moment / stress)
    return max(moment / (d - y / 2) / fyd(steel), 0.0015)


def least_stirrups(concrete: Concrete, steel: str) -> float:
    """ρsw of the least stirrups of a beam (17.4.1.1.1)."""
    return 0.2 * concrete.fctm / YIELD[steel]


# ---- limits of detailing ---------------------------------------------------------

def clear_between(diameter: float, aggregate: float,
                  upright: bool = False) -> float:
    """The least clear distance between bars side by side, or one over the
    other (18.3.2.2; of columns, 18.4.2.2)."""
    return max(.02, diameter, (0.5 if upright else 1.2) * aggregate)


#: Columns: the least side, the one that asks for γn, the least section
#: (13.2.3); the least steel (17.3.5.3.1) and the most, laps counted
#: (17.3.5.3.2); the most sides for it not to be a wall (18.5).
COLUMN_SIDE, COLUMN_THIN, COLUMN_AREA = .19, .14, .036
COLUMN_LEAST, COLUMN_MOST, COLUMN_WALL = .004, .08, 5.0
#: Beams: the most steel out of the laps (17.3.5.2.4); the height from which
#: they have skin bars, their least on each face and how far apart
#: (17.3.5.2.3, 18.3.5); the least width (13.2.2).
BEAM_MOST, BEAM_SKIN, SKIN_LEAST, SKIN_APART = .04, .60, .0010, .20
BEAM_WIDTH, BEAM_THIN = .12, .10
#: The skin of a face need not pass this much a metre of height
#: (17.3.5.2.3).
SKIN_MOST = 5e-4
#: The clear span over the height under which a beam is a deep one: simple,
#: and continuous (22.4.1).
DEEP_SIMPLE, DEEP_CONTINUOUS = 2.0, 3.0


def least_skin(width: float, height: float) -> float:
    """The least skin bars of each face of a deep beam (17.3.5.2.3)."""
    return min(SKIN_LEAST * width, SKIN_MOST) * height


def thin_column(side: float) -> float:
    """γn of a column thinner than 19 cm (Table 13.1)."""
    return max(1.0, 1.95 - 0.05 * side * 100)


def column_apart(side: float) -> float:
    """The most from bar to bar of a column, centre to centre (18.4.2.2)."""
    return min(2 * side, .40)


def column_stirrups(side: float, diameter: float, steel: str) -> float:
    """The most between the stirrups of a column (18.4.3)."""
    return min(.20, side, (24 if steel == "CA-25" else 12) * diameter)


def buckling_reach(stirrup: float) -> float:
    """How far from the corner of a stirrup the bars are held (18.2.4)."""
    return 20 * stirrup


def beam_stirrups(d: float, much: bool = False) -> float:
    """The most between stirrups; ``much`` when the shear passes 0.67·VRd2
    (18.3.3.2)."""
    return min(.3 * d, .20) if much else min(.6 * d, .30)


def beam_legs(d: float, much: bool = False) -> float:
    """The most between the legs of a stirrup across the beam; ``much`` when
    the shear passes 0.20·VRd2 (18.3.3.2)."""
    return min(.6 * d, .35) if much else min(d, .80)


def slab_apart(thickness: float, diameter: float) -> float:
    """The most between the main bars of a slab (20.1)."""
    return 15 * diameter if diameter >= .020 - 1e-9 \
        else min(2 * thickness, .20)


#: The most between the secondary bars of a slab (20.1), their least part of
#: the main ones and least area a metre (Table 19.1).
SECONDARY_APART, SECONDARY_PART, SECONDARY_LEAST = .33, .20, .9e-4
#: The least of a solid slab by its use (13.2.4.1).
SLAB_LEAST = {"roof": .07, "floor": .08, "cantilever": .10, "cars": .10,
              "trucks": .12, "flat": .16}
#: Parts of ρmin a slab needs (Table 19.1): in two directions below, and at
#: an edge without another slab beyond.
SLAB_TWO_WAY = SLAB_EDGE = .67
