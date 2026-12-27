# SPDX-License-Identifier: GPL-3.0-or-later
"""A wall laid in blocks: its elevation filled course by course with whole and
half blocks, cut ones only where nothing else fits, with channel blocks over
and under the openings; what that takes, counted.

Plain geometry in the wall's own elevation — ``s`` along it, ``z`` up — in
metres: :mod:`core.bim_blocks` brings the walls here and shows the result."""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from math import ceil, floor

from shapely import union_all
from shapely.geometry import Polygon, box
from shapely.geometry.base import BaseGeometry

#: A joint may be this much thinner or thicker than asked before a block is
#: cut, and the last one of a run leaves up to :data:`LOOSE` to the mortar.
THINNER, THICKER, LOOSE = 0.002, 0.005, 0.010
#: No piece shorter than this is laid: mortar fills it.
LEAST = 0.04
#: What the saw takes out of a block.
SAW = 0.004
#: Differences under this are of the numbers, not of the wall.
EPS = 1e-4


@dataclass(frozen=True)
class Block:
    """A block as it is sold; the half is that of its module."""

    name: str
    width: float
    height: float
    length: float

    @property
    def half(self) -> float:
        # A block and its joint of 1 cm are the module, whatever is laid.
        return (self.length - 0.01) / 2


@dataclass
class Piece:
    """One block laid: ``kind`` is ``whole``, ``half`` or ``cut``."""

    kind: str
    s0: float
    s1: float
    z0: float
    z1: float
    channel: bool = False
    #: Its outline when a slope cuts it; None: the whole rectangle.
    shape: BaseGeometry | None = None

    @property
    def length(self) -> float:
        return self.s1 - self.s0

    def outline(self) -> BaseGeometry:
        return self.shape or box(self.s0, self.z0, self.s1, self.z1)


@dataclass(frozen=True)
class End:
    """Where the courses begin or end: ``at``, save where another wall meets
    this one, ``(z0, z1, odd, even)``: between those heights the odd courses
    and the even ones have limits of their own."""

    at: float
    meets: tuple = ()

    def limit(self, k: int, middle: float) -> float:
        return next((m[2 + k % 2] for m in self.meets
                     if m[0] <= middle <= m[1]), self.at)

    def all(self) -> list:
        return [self.at, *(v for m in self.meets for v in m[2:])]


@dataclass
class Opening:
    s0: float
    s1: float
    sill: float
    head: float
    #: Whether it goes down to the foot of the wall: a door.
    door: bool


@dataclass
class Laid:
    block: Block
    pieces: list = field(default_factory=list)
    #: Concrete in the strips between an opening and the nearest course.
    fills: list = field(default_factory=list)
    #: Where there are blocks and joints: the mortar shows between them.
    body: BaseGeometry = field(default_factory=Polygon)
    #: The mortar: ``(outline, whether it is a whole bed)`` of each joint.
    joints: list = field(default_factory=list)
    courses: int = 0
    #: What is left between the last course and the top (metres).
    gap: float = 0.0
    #: The volume of the joints and of the fills (m³).
    mortar: float = 0.0
    concrete: float = 0.0
    openings: list = field(default_factory=list)
    #: Openings that found no course for their lintel.
    unlinteled: int = 0
    #: Joints that stand over a joint: no blocks of these sizes break them.
    stacked: int = 0


def lay(region, block: Block, head: float = 0.01, bed: float = 0.01,
        bearing: float = 0.20, start: End | None = None,
        end: End | None = None, blocked=()) -> Laid:
    """``region`` — the wall's elevation, its openings and what goes through
    it taken out — in ``block``, with vertical joints of ``head`` and beds of
    ``bed``. ``start`` and ``end``: where the courses begin and end, those of
    the region unless said; ``blocked``: ``(s0, s1, z0, z1)`` that others
    take. Heights are those of the region."""
    out = Laid(block)
    s0, z0, s1, z1 = region.bounds
    start, end = start or End(s0), end or End(s1)
    out.openings = openings_in(region)
    region = _reach(region, min(start.all()), max(end.all()))
    step = block.height + bed
    out.courses = max(0, floor((z1 - z0 + 2e-3) / step))
    out.gap = max(0.0, z1 - z0 - out.courses * step)
    below: list = []
    bodies = []
    rows = []
    for k in range(out.courses):
        low, top = z0 + k * step + bed, z0 + (k + 1) * step
        middle = (low + top) / 2
        rows.append(_runs(
            region, start.limit(k, middle), end.limit(k, middle), low, top,
            out.openings, [(p, q) for p, q, u, v in blocked
                           if v > low + EPS and u < top - EPS]))
    for k, (runs, sloped, strips) in enumerate(rows):
        low, top = z0 + k * step + bed, z0 + (k + 1) * step
        over = rows[k + 1][0] if k + 1 < len(rows) else []
        out.fills += strips
        joints = []
        for left, right in runs:
            row = _fit(right - left, block, head, k % 2 == 1,
                       [j - left for j in below],
                       [(p - left, q - left) for p, q in over
                        if p < right and q > left])
            laid = [Piece(kind, left + p, left + q, low, top)
                    for kind, p, q in row]
            joints += [(one.s1 + two.s0) / 2
                       for one, two in zip(laid, laid[1:])]
            whole = box(left, low - bed, right, top)
            if sloped:
                laid = [p for p in map(lambda p: _clipped(p, region), laid)
                        if p is not None]
                whole = whole.intersection(region)
            out.pieces += laid
            bodies.append(whole)
            bed_ = box(left, low - bed, right, low)
            rest = box(left, low, right, top).difference(
                union_all([p.outline() for p in laid]))
            if sloped:
                bed_, rest = (g.intersection(region) for g in (bed_, rest))
            out.joints += [(g, True) for g in polygons(bed_)]
            out.joints += [(g, False) for g in polygons(rest)]
            out.mortar += block.width * (whole.area - sum(
                p.outline().area for p in laid))
        out.stacked += _stacked(joints, below, block.length / 4 - 0.005)
        below = joints
    out.body = union_all(bodies).simplify(1e-6) if bodies else Polygon()
    out.concrete = block.width * sum(f.area for f in out.fills)
    for hole in out.openings:
        _lintels(out, hole, z0, step, bed, bearing)
    return out


# ---- the courses -------------------------------------------------------------

def _reach(region, s0: float, s1: float):
    """``region`` drawn out to ``s0`` and ``s1``, as high there as it ends."""
    a, z0, b, z1 = region.bounds
    more = []
    for near, far, inside in ((a, s0, a + 2 * EPS), (b, s1, b - 2 * EPS)):
        if (far < near - EPS) if near == a else (far > near + EPS):
            cut = region.intersection(box(min(inside, near), z0,
                                          max(inside, near), z1))
            for part in polygons(cut):
                _s, low, _t, top = part.bounds
                more.append(box(min(near, far) - EPS * (far > near), low,
                                max(near, far) + EPS * (far < near), top))
    return union_all([region, *more]) if more else region


def polygons(shape) -> list:
    return [g for g in getattr(shape, "geoms", (shape,))
            if g.geom_type == "Polygon" and g.area > 1e-9]


def openings_in(region) -> list:
    """The :class:`Opening` of a wall: what is missing from its elevation
    with wall on both its sides — or at one end of it, as high as a door. A
    foot or a top that only steps or slopes has none."""
    s0, z0, s1, z1 = region.bounds
    void = box(s0, z0, s1, z1).difference(region)
    # Where the wall is missing from foot to top something else stands.
    gone = []
    solid = sorted((p.bounds[0], p.bounds[2]) for p in polygons(region))
    reach = s0
    for a, b in solid:
        if a > reach + EPS:
            gone.append(box(reach, z0 - 1, a, z1 + 1))
        reach = max(reach, b)
    if gone:
        void = void.difference(union_all(gone))
    out = []
    for part in polygons(void):
        a, low, b, top = part.bounds
        square = part.area > 0.98 * (b - a) * (top - low)
        inside = a > s0 + 1e-3 and b < s1 - 1e-3
        down, up = low < z0 + 1e-3, top > z1 - 1e-3
        if b - a < 0.05 or top - low < 0.05 or (down and up):
            continue
        if down and not inside and not (square and top - low >= 1.5):
            continue
        # A window up to the top; a beam that goes through is less.
        if up and not (inside and square and b - a >= 0.4
                       and top - low >= 0.6):
            continue
        out.append(Opening(a, b, low, top, down))
    return sorted(out, key=lambda o: (o.s0, o.sill))


def _runs(region, a, b, low, top, holes, blocked) -> tuple:
    """``([(s0, s1)] to lay, whether a slope cuts them, [strips of concrete])``
    of the course between ``low`` and ``top``."""
    band = box(a, low, b, top)
    taken, strips, sloped = [], [], False
    taken += [(p, q) for p, q in blocked if q > a and p < b]
    for void in polygons(band.difference(region)):
        p, v0, q, v1 = void.bounds
        if q - p < 1e-3 or v1 - v0 < 4e-3:
            continue
        rest = polygons(box(p, low, q, top).intersection(region))
        if any(r.area < 0.99 * box(*r.bounds).area for r in rest):
            sloped = True
            continue
        taken.append((p, q))
        middle = (p + q) / 2
        if any(o.s0 - 1e-3 <= middle <= o.s1 + 1e-3 for o in holes):
            strips += [r for r in rest if r.bounds[3] - r.bounds[1] > 5e-3
                       and any(abs(r.bounds[1] - o.head) < 1e-3
                               or abs(r.bounds[3] - o.sill) < 1e-3
                               for o in holes)]
    runs, at = [], a
    for p, q in sorted(taken):
        if p - at > EPS:
            runs.append((at, p))
        at = max(at, q)
    if b - at > EPS:
        runs.append((at, b))
    return runs, sloped, strips


def _clipped(piece: Piece, region):
    """``piece`` under a slope: what is left of it, or None."""
    whole = piece.outline()
    left = whole.intersection(region)
    if left.area > 0.98 * whole.area:
        return piece
    parts = polygons(left)
    if not parts or left.area < 0.1 * whole.area:
        return None
    piece.kind, piece.shape = "cut", max(parts, key=lambda p: p.area)
    return piece


def _fit(length: float, block: Block, joint: float, even: bool,
         below: list, over: list) -> list:
    """``[(kind, s0, s1)]`` that fill a run of ``length``: it begins with a
    whole block or a half one, never cut, breaks the joints ``below`` and
    lets the runs ``over`` it break its own."""
    if length < LEAST:
        return []
    b, lap = block.length, block.length / 4 - 0.005
    next_ones = [[[p + j for j in _joints(o)] for o in _options(
        q - p, block, joint)] for p, q in over]

    def cost(option) -> tuple:
        """The lower the better: joints over joints, the half that begins
        the even courses, cuts, pieces too short, halves."""
        joints = _joints(option)
        stacked = _stacked(joints, below, lap) + sum(
            min((_stacked(o, joints, lap) for o in run), default=0)
            for run in next_ones)
        kind, p, q = option[-1]
        return (stacked, (option[0][0] == "half") != even, kind == "cut",
                kind == "cut" and q - p < lap,
                sum(k == "half" for k, _p, _q in option))
    # Shorter than a half, or than a half and a piece worth cutting: one cut.
    return min(_options(length, block, joint), key=cost,
               default=[("cut", 0.0, min(length, b))])


def _joints(option) -> list:
    return [(p[2] + q[1]) / 2 for p, q in zip(option, option[1:])]


def _stacked(joints, below, lap: float) -> int:
    """How many of the ``joints`` stand over one of those ``below``, both in
    order."""
    return sum(bisect_left(below, j - lap) < bisect_right(below, j + lap)
               for j in joints)


def _options(length: float, block: Block, joint: float) -> list:
    b, h = block.length, block.half
    out = []
    for first in ("whole", "half"):
        for half in (False, True):
            base = [first] + ["half"] * half
            fixed = sum(b if k == "whole" else h for k in base) + joint * (
                len(base) - 1)
            most = floor((length - fixed + EPS) / (b + joint))
            for wholes in (most + 1, most, most - 1):
                if wholes < 0:
                    continue
                kinds = [first] + ["whole"] * wholes + ["half"] * half
                option = _spread(kinds, length, b, h, joint)
                if option is not None:
                    out.append(option)
    return out


def _spread(kinds: list, length: float, b: float, h: float, joint: float):
    """The blocks in a run: what is left over goes to the joints, or is a cut
    piece at the end; None when neither can be."""
    sizes = [b if k == "whole" else h for k in kinds]
    gaps = len(sizes) - 1
    left = length - sum(sizes) - gaps * joint
    if left < -gaps * min(THINNER, joint) - EPS:
        return None
    # Room for another half is no leftover.
    if left <= min(gaps * THICKER + LOOSE, h + joint - THINNER) + EPS:
        if gaps:
            joint += min(left / gaps, THICKER)
    else:
        piece = left - joint
        if piece < LEAST or piece > b - EPS:
            return None
        kinds, sizes = [*kinds, "cut"], [*sizes, piece]
    out, at = [], 0.0
    for kind, size in zip(kinds, sizes):
        out.append((kind, at, at + size))
        at += size + joint
    return out


# ---- over and under the openings -----------------------------------------------

def _lintels(out: Laid, hole: Opening, z0: float, step: float, bed: float,
             bearing: float) -> None:
    """Channel blocks in the first course over ``hole`` and, under a window,
    in the last one below it, ``bearing`` past each side."""
    rows = [ceil((hole.head - z0 - 2e-3) / step)]
    if rows[0] >= out.courses:
        out.unlinteled += 1
    if not hole.door:
        rows.append(floor((hole.sill - z0 + 2e-3) / step) - 1)
    for k in rows:
        low = z0 + k * step + bed
        for piece in out.pieces:
            if (abs(piece.z0 - low) < 1e-3
                    and piece.s1 > hole.s0 - bearing + 0.01
                    and piece.s0 < hole.s1 + bearing - 0.01):
                piece.channel = True


# ---- what it takes -------------------------------------------------------------

def count(walls) -> dict:
    """What the :class:`Laid` ``walls``, all of one block, take together:
    ``whole``, ``half`` and ``cut`` blocks; the same of the ``channel`` ones;
    ``buy`` and ``buy_channel``, whole blocks to buy, the cut pieces taken out
    of as few as they fit in; ``loss``, the share of the blocks bought that is
    thrown away; ``mortar`` and ``concrete`` (m³)."""
    out = dict.fromkeys(("whole", "half", "cut", "channel_whole",
                         "channel_half", "channel_cut"), 0)
    cuts: dict = {False: [], True: []}
    laid = 0.0
    for wall in walls:
        for p in wall.pieces:
            out["channel_" * p.channel + p.kind] += 1
            # Under a slope, what is left of the piece.
            laid += p.outline().area / (p.z1 - p.z0)
            if p.kind == "cut":
                cuts[p.channel].append(p.length)
    length = walls[0].block.length if walls else 1.0
    bins = {k: _bins(v, length) for k, v in cuts.items()}
    out["buy"] = out["whole"] + bins[False]
    out["buy_channel"] = out["channel_whole"] + bins[True]
    bought = (out["buy"] + out["buy_channel"]) * length + (
        out["half"] + out["channel_half"]) * (
            walls[0].block.half if walls else 0.0)
    out["loss"] = round(max(0.0, 1 - laid / bought), 6) if bought else 0.0
    out["mortar"] = sum(w.mortar for w in walls)
    out["concrete"] = sum(w.concrete for w in walls)
    return out


def _bins(pieces: list, length: float) -> int:
    """How many blocks the cut ``pieces`` come out of, the longest first."""
    left: list = []
    for piece in sorted(pieces, reverse=True):
        for k, rest in enumerate(left):
            if piece <= rest + EPS:
                left[k] = rest - piece - SAW
                break
        else:
            left.append(length - piece - SAW)
    return len(left)
