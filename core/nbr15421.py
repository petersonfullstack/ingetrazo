# SPDX-License-Identifier: GPL-3.0-or-later
"""Earthquakes by NBR 15421:2023: its tables and the method of the equivalent
level forces (section 9). Accelerations are parts of that of gravity."""
from __future__ import annotations

from dataclasses import dataclass

from core.i18n import tr

#: The classes of the ground (Table 2).
GROUNDS = {"A": "A: sound rock", "B": "B: rock",
           "C": "C: weathered rock or very stiff soil, N over 50",
           "D": "D: stiff soil, N from 15 to 50",
           "E": "E: soft soil, N up to 15"}
#: Ca and Cv for ag up to 0.10 g and for 0.15 g (Table 3).
AMPLIFIED = {"A": ((.8, .8), (.8, .8)), "B": ((1.0, 1.0), (1.0, 1.0)),
             "C": ((1.2, 1.2), (1.7, 1.7)), "D": ((1.6, 1.5), (2.4, 2.2)),
             "E": ((2.5, 2.1), (3.5, 3.4))}
#: The categories of use: their words, the factor I (Table 4) and how far a
#: storey may go over its height (Table 9).
USES = {1: ("I: what is not of the others", 1.00, .020),
        2: ("II: over 300 people together, schools, clinics", 1.25, .015),
        3: ("III: hospitals with emergencies, fire stations", 1.50, .010)}
#: The systems that resist, detailed as usual: their words, R, Ω0 and Cd
#: (Table 6), and CT and x of their period (9.2).
OTHERS = (.0488, .75)
SYSTEMS = {
    "frames": ("Frames of concrete", 3.0, 3.0, 2.5, (.0466, .9)),
    "walls": ("Walls of concrete", 4.0, 2.5, 4.0, OTHERS),
    "both": ("Frames and walls of concrete together, the frames taking a "
             "quarter at the least", 4.5, 2.5, 4.0, OTHERS),
    "steel": ("Frames of steel", 3.5, 3.0, 3.0, (.0724, .8)),
    "braced": ("Frames of steel braced as trusses", 3.25, 2.0, 3.25,
               (.0731, .75)),
    "mixed": ("Composite frames of steel and concrete", 3.0, 3.0, 2.5,
              OTHERS),
    "masonry": ("Structural masonry", 1.5, 2.5, 1.25, OTHERS),
    "posts": ("Columns that stand alone, an upside down pendulum", 2.5, 2.0,
              2.5, OTHERS)}
#: How much longer than Ta the period may be taken, by zone (Table 10).
LONGER = {2: 1.7, 3: 1.6, 4: 1.5}
#: The least of the weight that pushes: of every analysis (9.1) and, by
#: storey, in zone 1 (7.3.2).
LEAST = .01
#: What goes of the loads of use of storage and of garages in the weight
#: (8.7.2), and how far off the middle each floor is pushed (9.4.2).
STORED, ASIDE = .25, .05
#: Up to here the second order is left out, and never past this (9.6).
CALM, UNSTABLE = .10, .25


def zone(ag: float) -> int:
    """The zone of an acceleration (Table 1)."""
    return 0 if ag <= .025 + 1e-9 else 1 if ag <= .05 + 1e-9 else \
        2 if ag <= .10 + 1e-9 else 3 if ag < .15 - 1e-9 else 4


def category(ag: float) -> str:
    """How much is asked of the structure (Table 5)."""
    return "AABCC"[zone(ag)]


def amplified(ag: float, ground: str) -> tuple[float, float]:
    """Ca and Cv, between 0.10 and 0.15 g in proportion."""
    k = min(max((ag - .10) / .05, 0.0), 1.0)
    return tuple(a + (b - a) * k for a, b in AMPLIFIED[ground])


def grounds(ag: float, ground: str) -> tuple[float, float]:
    """ags0 and ags1, the spectrum at 0 and at 1 s (6.3)."""
    ca, cv = amplified(ag, ground)
    return ca * ag, .75 * cv * ag


def spectrum(t: float, ag: float, ground: str) -> float:
    """Sa of a period (6.3)."""
    ca, cv = amplified(ag, ground)
    s0, s1 = grounds(ag, ground)
    k = cv / ca
    if t <= .04 * k:
        return s0 * (37.5 * t / k + 1)
    if t <= .3 * k:
        return 2.5 * s0
    return s1 / t if t <= 2 * k else 2 * k * s1 / t ** 2


def period(system: str, high: float) -> float:
    """Ta, by the height over the base (9.2)."""
    ct, x = SYSTEMS[system][4]
    return ct * high ** x


@dataclass(frozen=True)
class Push:
    """What pushes a structure along one direction."""

    system: str
    #: The period it is worked out with, and Ta.
    period: float
    about: float
    #: Cs, the part of the weight that pushes, and the power of the height.
    part: float
    power: float
    r: float
    over: float
    cd: float


def push(ag: float, ground: str, use: int, system: str, high: float,
         own: float = 0.0) -> Push:
    """Section 9.1 to 9.3. ``own``: a period found by the modes, which counts
    up to Cup·Ta."""
    _words, r, over, cd, _t = SYSTEMS[system]
    about = period(system, high)
    t = min(own, LONGER.get(zone(ag), 1.7) * about) if own else about
    s0, s1 = grounds(ag, ground)
    worth = USES[use][1] / r
    part = max(min(2.5 * s0 * worth, s1 * worth / t), LEAST)
    power = 1.0 if t < .5 else 2.0 if t > 2.5 else (t + 1.5) / 2
    return Push(system, t, about, part, power, r, over, cd)


def shared(rows, power: float) -> list[float]:
    """The part of the whole each floor takes, ``rows`` of its weight and its
    height over the base (9.3)."""
    worth = [n * max(z, 0.0) ** power for n, z in rows]
    whole = sum(worth)
    return [w / whole if whole else 0.0 for w in worth]


def upright(ag: float, ground: str) -> float:
    """Ev over G: what the quake adds to the weights or takes (8.4)."""
    return .5 * grounds(ag, ground)[0]


def unstable(cd: float) -> float:
    """θmax (9.6)."""
    return min(.5 / cd, UNSTABLE)


def zone_words(ag: float) -> str:
    return tr("Zone {n}, category {c}", n=zone(ag), c=category(ag))
