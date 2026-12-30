# SPDX-License-Identifier: GPL-3.0-or-later
"""The wind of NBR 6123:2023: its speed (section 5), how it pushes a building
as a whole (6.1.2 to 6.1.4) and the walls and roofs of a shed (Tables 6 to 8,
6.3). Figures 4 and 5, which the code has as charts, were measured on them;
between their curves the values go by the logarithm of the height. m, kN/m²."""
from __future__ import annotations

import math

#: Tables 1 and 2, by category and class: ``bm`` and ``p``; and the height the
#: profile goes up to.
CATEGORIES = {
    1: (((1.10, .06), (1.11, .065), (1.12, .07)), 250),
    2: (((1.00, .085), (1.00, .09), (1.00, .10)), 300),
    3: (((.94, .10), (.94, .105), (.93, .115)), 350),
    4: (((.86, .12), (.85, .125), (.84, .135)), 420),
    5: (((.74, .15), (.73, .16), (.71, .175)), 500)}
CATEGORY_NAMES = {
    1: "I · calm sea, lakes, rivers",
    2: "II · open and level: coast, airfields, fields",
    3: "III · few obstacles: farms, low and scattered houses",
    4: "IV · many obstacles: small towns, dense suburbs, industry",
    5: "V · tall and close: centres of large cities"}
GUST = {"A": 1.0, "B": .98, "C": .95}
#: Table 4: the least S3 by what the building is.
GROUPS = {
    1: ("1 · hospitals, fire and police stations, control centres, "
        "inflammables", 1.11),
    2: ("2 · over 300 people in one room, nurseries over 150, schools over "
        "250", 1.06),
    3: ("3 · homes, hotels, shops, industry", 1.00),
    4: ("4 · storage and silos with nobody around", .95),
    5: ("5 · temporary, or being built (up to 2 years)", .83)}
#: 6.3.2: the pressure inside with the wind along X and along Y, all of the
#: values to be looked at.
INSIDE = {
    "four": ("Four faces that let air through alike", ((-.3, 0.0),) * 2),
    "two_x": ("Only the two faces across X let air through",
              ((.2,), (-.3,))),
    "two_y": ("Only the two faces across Y let air through",
              ((-.3,), (.2,))),
    "tight": ("Airtight, its windows fixed", ((-.2, 0.0),) * 2),
    "own": ("Your own values", None)}

#: Figure 4: for each ℓ1/ℓ2, the h/ℓ1 at which Ca is what is said.
_CALM = {
    3.70: ((.80, 1.3), (1.76, 1.4), (3.61, 1.5), (5.95, 1.6), (9.22, 1.7),
           (13.72, 1.8), (18.27, 1.9), (26.35, 2.0), (36.85, 2.1)),
    3.25: ((.85, 1.3), (1.85, 1.4), (3.72, 1.5), (5.95, 1.6), (8.85, 1.7),
           (12.57, 1.8), (16.86, 1.9), (24.25, 2.0), (33.58, 2.1)),
    2.75: ((.50, 1.2), (.94, 1.3), (1.99, 1.4), (3.94, 1.5), (6.01, 1.6),
           (8.56, 1.7), (11.75, 1.8), (15.94, 1.9), (22.75, 2.0),
           (31.31, 2.1)),
    2.25: ((.58, 1.2), (1.08, 1.3), (2.23, 1.4), (4.30, 1.5), (6.30, 1.6),
           (8.58, 1.7), (11.51, 1.8), (15.60, 1.9), (22.04, 2.0),
           (30.52, 2.1), (40.2, 2.2)),
    1.75: ((.73, 1.2), (1.33, 1.3), (2.66, 1.4), (4.98, 1.5), (6.95, 1.6),
           (9.18, 1.7), (12.12, 1.8), (16.42, 1.9), (22.85, 2.0),
           (32.12, 2.1), (40.7, 2.2)),
    1.25: ((.58, 1.1), (1.07, 1.2), (1.91, 1.3), (3.61, 1.4), (6.49, 1.5),
           (8.71, 1.6), (11.54, 1.7), (15.65, 1.8), (21.0, 1.9),
           (28.09, 2.0), (41.6, 2.1)),
    .95: ((.53, 1.0), (.91, 1.1), (1.65, 1.2), (2.87, 1.3), (5.04, 1.4),
          (8.92, 1.5), (12.09, 1.6), (17.34, 1.7), (23.34, 1.8),
          (33.66, 1.9)),
    .85: ((.64, 1.0), (1.15, 1.1), (2.09, 1.2), (3.53, 1.3), (6.01, 1.4),
          (10.62, 1.5), (14.90, 1.6), (21.43, 1.7), (31.38, 1.8)),
    .75: ((.84, 1.0), (1.57, 1.1), (2.95, 1.2), (4.75, 1.3), (7.60, 1.4),
          (13.50, 1.5), (21.71, 1.6), (29.59, 1.7)),
    .65: ((.64, .9), (1.26, 1.0), (2.55, 1.1), (5.05, 1.2), (7.58, 1.3),
          (10.98, 1.4), (20.78, 1.5), (32.22, 1.6)),
    .55: ((.54, .8), (1.03, .9), (2.44, 1.0), (4.60, 1.1), (8.71, 1.2),
          (13.34, 1.3), (19.74, 1.4), (34.35, 1.5)),
    .45: ((.92, .8), (2.18, .9), (4.98, 1.0), (9.51, 1.1), (16.99, 1.2),
          (26.77, 1.3), (38.99, 1.4)),
    .35: ((.62, .7), (1.96, .8), (5.70, .9), (11.93, 1.0), (23.09, 1.1),
          (38.38, 1.2)),
    .275: ((1.14, .7), (4.90, .8), (14.56, .9), (27.88, 1.0))}
#: Figure 5, for wind of high turbulence.
_ROUGH = {
    3.70: ((.68, 1.2), (1.16, 1.3), (2.56, 1.4), (4.95, 1.5)),
    3.25: ((.53, 1.1), (1.00, 1.2), (1.83, 1.3), (4.01, 1.4)),
    2.75: ((.79, 1.1), (2.00, 1.2), (3.44, 1.3)),
    2.25: ((.54, 1.0), (1.81, 1.1), (3.66, 1.2), (6.04, 1.3)),
    1.75: ((.87, 1.0), (3.24, 1.1), (6.01, 1.2)),
    1.25: ((.56, .9), (2.18, 1.0), (5.28, 1.1)),
    .95: ((.92, .9), (3.66, 1.0)),
    .85: ((1.22, .9), (4.30, 1.0)),
    .75: ((.57, .8), (1.74, .9), (5.05, 1.0)),
    .65: ((.73, .8), (2.50, .9), (5.98, 1.0)),
    .55: ((1.14, .8), (3.62, .9)),
    .45: ((2.18, .8), (5.43, .9)),
    .35: ((.57, .7), (4.04, .8))}


# ---- the speed ------------------------------------------------------------------------

def size_class(largest: float) -> str:
    """5.3.2: by the largest side of the face the wind is on."""
    return "A" if largest <= 20 else "B" if largest <= 50 else "C"


def s2(z: float, category: int, size: str) -> float:
    """5.3.3 and Table 3: the same up to 5 m, and to 10 m in category V."""
    rows, top = CATEGORIES[category]
    bm, p = rows["ABC".index(size)]
    z = min(max(z, 10.0 if category == 5 else 5.0), top)
    return bm * GUST[size] * (z / 10) ** p


def s1(z: float, ground: str = "flat", angle: float = 0.0,
       drop: float = 0.0) -> float:
    """5.2: on ``flat`` ground, in a deep ``valley``, or at the ``top`` of a
    hill or a slope of that mean ``angle`` (degrees) and ``drop`` (m)."""
    if ground == "valley":
        return .9
    if ground != "top" or angle <= 3 or drop <= 0:
        return 1.0

    def gain(a: float) -> float:
        part = 2.5 - z / drop
        return max(part * (.31 if a >= 45 else math.tan(math.radians(
            a - 3))), 0.0)
    for low, high in ((3, 6), (17, 45)):
        if low < angle < high:
            k = (angle - low) / (high - low)
            first = 0.0 if low == 3 else gain(17)
            return 1 + first + (gain(high) - first) * k
    return 1 + gain(angle)


def pressure(speed: float) -> float:
    """4.2: kN/m² of a speed in m/s."""
    return .613 * speed ** 2 / 1000


# ---- a building as a whole ---------------------------------------------------------------

def _on(rows, h: float) -> float:
    """Ca at a height, along one of the measured columns; past its ends the
    curve goes on."""
    x = math.log(h)
    pts = [(math.log(a), c) for a, c in rows]
    k = next((k for k in range(1, len(pts)) if x <= pts[k][0]),
             len(pts) - 1)
    (x0, c0), (x1, c1) = pts[k - 1], pts[k]
    return c0 + (c1 - c0) * (x - x0) / (x1 - x0) if len(pts) > 1 else c0


def drag(front: float, deep: float, high: float,
         rough: bool = False) -> float:
    """Ca of a building ``front`` wide to the wind, ``deep`` along it and
    ``high`` (Figure 4; ``rough``: Figure 5, for 6.1.3)."""
    table = _ROUGH if rough else _CALM
    r = min(max(front / deep, .25), 4.0)
    h = min(max(high / front, .5), 6.0 if rough else 40.0)
    rs = sorted(table)
    r = min(max(r, rs[0]), rs[-1])
    k = next(k for k in range(1, len(rs)) if r <= rs[k] + 1e-9)
    a, b = rs[k - 1], rs[k]
    t = (math.log(r) - math.log(a)) / (math.log(b) - math.log(a))
    return max(_on(table[a], h) * (1 - t) + _on(table[b], h) * t, .7)


def eccentricity(neighbours: bool) -> float:
    """6.1.4: over the side the wind is on."""
    return .15 if neighbours else .075


def is_rough(front: float, deep: float, high: float) -> bool:
    """6.1.3.1: whether a building may be taken as in rough wind."""
    return deep > front / 3 and high <= 80


def neighbour(gap: float, a: float, b: float, roof: bool = False) -> float:
    """6.4.4: what the drag and the walls along the wind, or the roof, grow by
    for a tall building at ``gap``."""
    d = min(a, b, math.hypot(a, b) / 2)
    first = .5 if roof else 1.0
    return 1.3 - .3 * min(max((gap / d - first) / (3 - first), 0.0), 1.0)


# ---- walls and roofs ----------------------------------------------------------------------

#: Table 6, by h/b (to 1/2, to 3/2, to 6) and a/b (to 3/2, from 2): A1 B1, A2
#: B2, C, D with the wind along a; A, B, C1 D1, C2 D2 with it along b.
_WALLS = (
    ((-.8, -.5, .7, -.4, .7, -.4, -.8, -.4),
     (-.8, -.4, .7, -.3, .7, -.5, -.9, -.5)),
    ((-.9, -.5, .7, -.5, .7, -.5, -.9, -.5),
     (-.9, -.4, .7, -.3, .7, -.6, -.9, -.5)),
    ((-1.0, -.6, .8, -.6, .8, -.6, -1.0, -.6),
     (-1.0, -.5, .8, -.3, .8, -.6, -1.0, -.6)))
WALL_PARTS = ("A1", "A2", "C", "D", "A", "B", "C1", "C2")
#: Table 7, by h/b and by the slope in degrees: EFI and GHJ with the wind
#: across the ridge, EG and FH with it along.
_GABLE = (
    {0: (-.8, -.4, -.8, -.4), 5: (-.9, -.4, -.8, -.4),
     10: (-1.2, -.4, -.8, -.6), 15: (-1.0, -.4, -.8, -.6),
     20: (-.4, -.4, -.7, -.6), 30: (0.0, -.4, -.7, -.6),
     45: (.3, -.5, -.7, -.6), 60: (.7, -.6, -.7, -.6)},
    {0: (-.8, -.6, -1.0, -.6), 5: (-.9, -.6, -.9, -.6),
     10: (-1.1, -.6, -.8, -.6), 15: (-1.0, -.6, -.8, -.6),
     20: (-.7, -.5, -.8, -.6), 30: (-.2, -.5, -.8, -.8),
     45: (.2, -.5, -.8, -.8), 60: (.6, -.5, -.8, -.8)},
    {0: (-.8, -.6, -.9, -.7), 5: (-.8, -.6, -.8, -.8),
     10: (-.8, -.6, -.8, -.8), 15: (-.8, -.6, -.8, -.8),
     20: (-.8, -.6, -.8, -.8), 30: (-1.0, -.5, -.8, -.7),
     40: (-.2, -.5, -.8, -.7), 50: (.2, -.5, -.8, -.7),
     60: (.5, -.5, -.8, -.7)})
#: Table 8: H I and L J with the wind on the high side; H L near and far with
#: it along; H I and L J with it on the low side.
_SHED = {5: (-1.0, -.5, -1.0, -.5, -.5, -1.0),
         10: (-1.0, -.5, -1.0, -.5, -.4, -1.0),
         15: (-.9, -.5, -1.0, -.5, -.3, -1.0),
         20: (-.8, -.5, -.9, -.5, -.2, -1.0),
         25: (-.7, -.5, -.8, -.5, -.1, -.9),
         30: (-.5, -.5, -.8, -.5, 0.0, -.6)}


def _tall(h: float, b: float) -> int | None:
    r = h / b
    return 0 if r <= .5 + 1e-9 else 1 if r <= 1.5 + 1e-9 else \
        2 if r <= 6 + 1e-9 else None


def _between(table: dict, at: float) -> tuple:
    keys = sorted(table)
    at = min(max(at, keys[0]), keys[-1])
    k = next(k for k in range(1, len(keys)) if at <= keys[k] + 1e-9)
    a, b = keys[k - 1], keys[k]
    t = (at - a) / (b - a)
    return tuple(p + (q - p) * t for p, q in zip(table[a], table[b]))


def walls(a: float, b: float, h: float) -> dict | None:
    """Ce of each part of the walls of ``a`` by ``b`` (the lesser), ``h``
    high (Table 6); None out of the table."""
    k, r = _tall(h, b), a / b
    if k is None or r > 4 + 1e-9:
        return None
    t = min(max((r - 1.5) / .5, 0.0), 1.0)
    out = {name: p + (q - p) * t for name, p, q in zip(WALL_PARTS,
                                                       *_WALLS[k])}
    out["A3"] = far(out["A2"], r)
    return out


def far(near: float, r: float) -> float:
    """What the farther half has, with the wind along the longer side (notes
    3 of Table 6 and of Table 7, 1 of Table 8)."""
    return near + (-.2 - near) * min(max(r - 1, 0.0), 1.0)


def gable(a: float, b: float, h: float, angle: float) -> dict | None:
    """Ce of a roof of two slopes, its ridge along ``a`` (Table 7)."""
    k = _tall(h, b)
    if k is None or angle > 60:
        return None
    efi, ghj, eg, fh = _between(_GABLE[k], angle)
    return {"EFI": efi, "GHJ": ghj, "EG": eg, "FH": fh,
            "IJ": far(fh, a / b)}


def shed(a: float, b: float, h: float, angle: float) -> dict | None:
    """Ce of a roof of one slope across ``b`` (Table 8)."""
    if h / b >= 2 or angle > 30:
        return None
    if angle < 5:                         # note 2: a flat one is of Table 7
        flat = gable(a, b, h, 0.0)
        t = angle / 5
        low = (flat["EFI"], flat["GHJ"], flat["EG"], flat["FH"],
               flat["GHJ"], flat["EFI"])
        got = tuple(p + (q - p) * t for p, q in zip(low, _SHED[5]))
    else:
        got = _between(_SHED, angle)
    return {**dict(zip(("H", "L", "near", "far", "H-", "L-"), got)),
            "IJ": far(got[3], a / b)}


def end_zone(a: float, b: float, h: float) -> float:
    """How deep the first part goes with the wind along ``a`` (Tables 6 and
    7)."""
    return min(max(b / 3, a / 4), 2 * h)


def side_zone(b: float, h: float) -> float:
    """The same of the ends with the wind along ``b`` (Table 6)."""
    return min(2 * h, b / 2)


#: Table 31: what the period of a building is about, from its height.
def period(h: float, steel: bool = False, walls_: bool = False) -> float:
    return .29 * math.sqrt(h) - .4 if steel else .05 + (
        .012 if walls_ else .015) * h
