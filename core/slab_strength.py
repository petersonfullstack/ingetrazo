# SPDX-License-Identifier: GPL-3.0-or-later
"""The strength of plates of concrete by NBR 6118: the moments their bars are
worked out for, the shear they take without stirrups (19.4.1) and punching at
a column (19.5). Slabs, rafts, footings and walls all use it. kN and m, by
the metre of plate."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon

from core.nbr6118 import MPA, Concrete

#: How many straight pieces a quarter of a circle is drawn with.
ROUND = 24
#: The part of the moment a column passes by shear, by C1/C2 (Table 19.2).
PASSED = ((.5, 1.0, 2.0, 3.0), (.45, .60, .70, .80))
#: The most between the rings of bars against punching, and from the face of
#: the column to the first, in depths (Figure 19.9).
RING, FIRST = .75, .50


# ---- moments -----------------------------------------------------------------------------

def turned(m, degrees: float) -> tuple:
    """``mx, my, mxy`` in axes turned ``degrees``."""
    mx, my, mxy = (np.asarray(v, float) for v in m)
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    return (mx * c * c + my * s * s + 2 * mxy * c * s,
            mx * s * s + my * c * c - 2 * mxy * c * s,
            (my - mx) * c * s + mxy * (c * c - s * s))


def wood(mx, my, mxy) -> tuple:
    """The moments the bars of the bottom are worked out for, along x and
    along y, with what the twisting moment asks of them (Wood and Armer).
    Those of the top are these of the moments with their signs changed."""
    mx, my, mxy = (np.asarray(v, float) for v in (mx, my, mxy))
    t = np.abs(mxy)
    x, y = mx + t, my + t
    with np.errstate(divide="ignore", invalid="ignore"):
        x_alone = np.where(my < 0, mx + mxy ** 2 / np.abs(my), x)
        y_alone = np.where(mx < 0, my + mxy ** 2 / np.abs(mx), y)
    x_out, y_out = x < 0, y < 0
    return (np.maximum(np.where(y_out & ~x_out, x_alone, x), 0.0) * ~x_out,
            np.maximum(np.where(x_out & ~y_out, y_alone, y), 0.0) * ~y_out)


# ---- shear without stirrups --------------------------------------------------------------

def shear_alone(concrete: Concrete, d, ratio, width=1.0, *, pressed=0.0,
                kept: float = 1.0):
    """VRd1 (19.4.1). ``ratio`` is that of the pulled steel that goes on past
    the place, ``pressed`` the stress of an axial force, ``kept`` how much of
    the steel of the span gets to the support."""
    d = np.asarray(d, float)
    k = np.maximum(1.6 - d, 1.0) if kept > .5 else 1.0
    return (.25 * concrete.fctd * k * (1.2 + 40 * np.minimum(ratio, .02))
            + .15 * pressed) * width * d


def stirrup_stress(thickness: float) -> float:
    """fywd of the stirrups of a slab (19.4.2)."""
    return float(np.interp(thickness, (.15, .35), (250, 435))) * MPA


# ---- punching ------------------------------------------------------------------------------

def passed(ratio: float) -> float:
    """K of Table 19.2, by C1/C2."""
    return float(np.interp(ratio, *PASSED))


def strut(concrete: Concrete, inner: bool = False) -> float:
    """τRd2, at the face of the column (19.5.3.1); ``inner``: a column inside
    the floor whose spans are alike and with no opening beside it."""
    return .27 * (1 - concrete.grade / 250) * concrete.fcd * (
        1.2 if inner else 1.0)


def _size(d: float) -> float:
    return min(1 + math.sqrt(.20 / d), 2.0)


def alone(concrete: Concrete, d: float, ratio: float) -> float:
    """τRd1, without bars against punching (19.5.3.2)."""
    return .13 * _size(d) * (100 * min(ratio, .02) * concrete.grade) ** (
        1 / 3) * MPA


def with_rings(concrete: Concrete, d: float, ratio: float, ring: float,
               apart: float, around: float, stress: float) -> float:
    """τRd3, with ``ring`` m² of steel in each ring, ``apart`` one from the
    other (19.5.3.3); ``around`` is the perimeter it is of."""
    return .10 * _size(d) * (100 * min(ratio, .02) * concrete.grade) ** (
        1 / 3) * MPA + 1.5 * d / apart * ring * stress / (around * d)


@dataclass(frozen=True)
class Around:
    """The critical contour about a column."""

    #: What stands on the plate, and the plate it has around it.
    column: Polygon
    plate: Polygon
    d: float
    #: How far from the face it is, m.
    away: float
    #: The free edges beside the column, each by the way out of the plate.
    edges: tuple
    #: The contour, and the shorter one for a column at an edge.
    line: object
    short: object

    @property
    def place(self) -> str:
        return ("inside", "edge", "corner")[min(len(self.edges), 2)]

    @property
    def length(self) -> float:
        """u, or u* at an edge."""
        return self.short.length

    def modulus(self, way) -> float:
        """Wp, for a moment that pushes along ``way``."""
        return _spread(self.line, self.column.centroid, way)

    def off(self, way) -> float:
        """How far the middle of the shorter contour is from that of the
        column, along ``way``."""
        c, o = self.short.centroid, self.column.centroid
        return (c.x - o.x) * way[0] + (c.y - o.y) * way[1]

    @property
    def inside(self) -> Polygon:
        """The part of the plate within it."""
        return self.column.buffer(self.away, ROUND).intersection(self.plate)

    def sides(self, way) -> tuple:
        """C1, along ``way``, and C2, across it."""
        at = np.array(self.column.exterior.coords)
        along = at @ np.asarray(way, float)
        across = at @ np.array((-way[1], way[0]), float)
        return float(np.ptp(along)), float(np.ptp(across))

    def stress(self, force: float, moments) -> float:
        """τSd (19.5.2). ``moments`` along x and along y: that along x pushes
        the side of the greater x."""
        out = force / (self.length * self.d)
        if self.place == "inside":
            for m, way in zip(moments, ((1.0, 0.0), (0.0, 1.0))):
                if m:
                    c1, c2 = self.sides(way)
                    k = .6 if len(self.column.exterior.coords) > 6 \
                        else passed(c1 / c2)
                    out += k * abs(m) / (self.modulus(way) * self.d)
            return out
        m = np.asarray(moments, float)

        def square(way) -> float:
            # What pushes the inner side is less by how far in the shorter
            # contour is; what pushes the outer one is more.
            inner = -float(m @ way)
            star = -force * self.off(way)
            rest = max(inner - star, 0.0) if inner >= 0 else star - inner
            c1, c2 = self.sides(way)
            return passed(c1 / c2) * rest / (self.modulus(way) * self.d)
        outs = [np.asarray(e, float) for e in self.edges]
        if self.place == "corner":
            return out + max(square(way) for way in outs)
        out += square(outs[0])
        beside = np.array((-outs[0][1], outs[0][0]))
        along = abs(float(m @ beside))
        c1, c2 = self.sides(outs[0])
        return out + passed(c2 / (2 * c1)) * along / (
            self.modulus(beside) * self.d)


def _pieces(line) -> tuple:
    """The middles and the lengths of the straight pieces of lines."""
    mids, longs = [], []
    for part in shapely.get_parts(line):
        at = np.array(part.coords)
        way = np.diff(at, axis=0)
        long = np.hypot(*way.T)
        # Cut small, for what changes of sign along a piece.
        for p, w, n in zip(at, way, long):
            k = max(int(n / .01), 1)
            t = (np.arange(k) + .5) / k
            mids.append(p + t[:, None] * w)
            longs.append(np.full(k, n / k))
    return np.concatenate(mids), np.concatenate(longs)


def _spread(line, centre, way) -> float:
    mids, longs = _pieces(line)
    return float(np.abs((mids - (centre.x, centre.y)) @ np.asarray(
        way, float)) @ longs)


def _straight(plate: Polygon, column: Polygon, reach: float) -> list:
    """The edges of the plate the column is beside of: ``(way out, how far
    from its face)``."""
    out = []
    at = np.array(shapely.geometry.polygon.orient(plate).exterior.coords)
    c = np.array(column.centroid.coords[0])
    for p, q in zip(at, at[1:]):
        way = q - p
        long = np.hypot(*way)
        if long < 1e-6:
            continue
        way = way / long
        away = np.array((way[1], -way[0]))
        u = (c - p) @ way
        gap = (p - np.array(column.exterior.coords)) @ away
        if -reach < u < long + reach and gap.min() < reach and (
                p - c) @ away > -1e-6 and not any(
                    np.allclose(away, o, atol=.05) for o, _g in out):
            out.append((away, max(float(gap.min()), 0.0)))
    return sorted(out, key=lambda e: e[1])


def about(column: Polygon, plate: Polygon, d: float, holes=(),
          away: float | None = None) -> Around:
    """The critical contour ``away`` (2d) from a column on a plate, the
    ``holes`` near it taken off (19.5.2.6). A column so near an edge that the
    contour is shorter when it goes out to it is of that edge."""
    away = 2 * d if away is None else away
    ring = column.buffer(away, ROUND).exterior
    solid = Polygon(plate.exterior)
    best = (ring.length, (), ring, ring)
    near = _straight(solid, column, away + .5)
    for some in ([e] for e in near):
        best = min(best, _open(column, solid, some, d, away), key=_long)
    if len(near) > 1:
        for k, e in enumerate(near):
            for o in near[k + 1:]:
                if abs(float(np.dot(e[0], o[0]))) < .5:
                    best = min(best, _open(column, solid, [e, o], d, away),
                               key=_long)
    _l, edges, line, short = best
    centre = column.centroid
    for hole in holes:
        if hole.distance(column) >= 8 * d:
            continue
        cone = _shadow(centre, hole, away * 4 + column.length)
        line, short = line.difference(cone), short.difference(cone)
    return Around(column, plate, d, away, edges, line, short)


def _long(found: tuple) -> tuple:
    # Of the same length, that of more edges.
    return round(found[0], 6), -len(found[1])


def _open(column, plate, edges, d, away) -> tuple:
    """The contour that goes out to some edges, and the shorter one, whose
    straight parts beside the column are at most the lesser of 1.5d and half
    its side."""
    grown = column
    for out, gap in edges:
        at = np.array(column.exterior.coords)
        grown = grown.union(Polygon(at + out * (gap + 1.0))).convex_hull
    line = grown.buffer(away, ROUND).exterior.intersection(plate)
    if line.is_empty:
        return math.inf, (), line, line
    line = shapely.line_merge(line) if line.geom_type != "LineString" \
        else line
    short = line
    centre = np.array(column.centroid.coords[0])
    for out, _gap in edges:
        at = np.array(column.exterior.coords) @ out
        side = float(np.ptp(at))
        # From the face within, only so much of the straight part.
        reach = float(at.min()) + min(1.5 * d, .5 * side)
        far = 1e3
        beside = np.array((-out[1], out[0]))
        base = centre + out * (reach - centre @ out)
        keep = Polygon([base - beside * far, base + beside * far,
                        base + beside * far - out * far,
                        base - beside * far - out * far])
        short = short.intersection(keep)
    return line.length, tuple(tuple(map(float, e[0])) for e in edges), \
        line, short


def _shadow(centre: Point, hole: Polygon, far: float) -> Polygon:
    """Between the two lines from the middle of the column that touch an
    opening."""
    at = np.array(hole.exterior.coords) - (centre.x, centre.y)
    mid = np.array(hole.centroid.coords[0]) - (centre.x, centre.y)
    turn = np.angle((at[:, 0] + 1j * at[:, 1]) / complex(*mid))
    base = math.atan2(mid[1], mid[0])
    a, b = base + turn.min(), base + turn.max()
    return Polygon([(centre.x, centre.y)] + [
        (centre.x + far * math.cos(t), centre.y + far * math.sin(t))
        for t in np.linspace(a, b, 9)])


def beside(column: Polygon, ways, d: float, plate: Polygon) -> tuple:
    """How far each side of a column the ratio of the steel is taken: its own
    side and 3d more each way, or up to the edge (19.5.3.2): the band across
    each of ``ways``."""
    out = []
    solid = Polygon(plate.exterior)
    at = np.array(column.exterior.coords)
    c = np.array(column.centroid.coords[0])
    for way in ways:
        across = np.array((-way[1], way[0]), float)
        reach = float(np.ptp(at @ across)) / 2 + 3 * d
        line = LineString([c - across * reach, c + across * reach])
        got = line.intersection(solid)
        out.append(got.length)
    return tuple(out)
