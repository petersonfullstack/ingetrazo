# SPDX-License-Identifier: GPL-3.0-or-later
"""A structure made from what others drew: from the lines of a drawing under a
storey (core/drawing_masks.py) — columns by their outlines, beams by their two
faces or by their axis, a slab over what the beams close — and from an IFC,
which the BIM engine reads apart from the project. What is found is shown
first and goes into the project as one step; what is not understood is told,
and what the project has already stays as it is."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np
import shapely
import shapely.affinity
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import polygonize_full, unary_union

from core import levels
from core.history import (Command, CommandRejected, CompoundCommand,
                          SetPluginDataCommand)
from core.i18n import tr
from core.units import localized

#: The sides of a column, and how far apart the faces of a beam are, m.
SIDES, FACES = (.08, 5.0), (.08, .80)
#: Lines nearer than this are one; a beam this near to what holds it is on it.
SAME, NEAR = 2e-3, .05
#: The slab of a stair that no landing tells how thick it is.
WAIST = .12
#: The longest part of a beam hidden under a column or by another beam.
HIDDEN = 1.5


@dataclass(frozen=True)
class Profile:
    """A section that is no rectangle and no circle: its outline, metres, and
    where it comes from in the catalogue of the engine."""

    name: str
    outline: tuple = ()
    series: str = ""
    steel: bool = True


@dataclass
class Column:
    at: tuple
    #: Degrees.
    turn: float
    #: Width and depth, or the diameter alone, or a :class:`Profile`.
    size: object
    z: tuple

    def outline(self) -> Polygon:
        if isinstance(self.size, Profile):
            ring = np.array(self.size.outline or ((-.1, -.1), (.1, -.1), (
                .1, .1), (-.1, .1)), float)
            ring = ring - (ring.min(0) + ring.max(0)) / 2
            return shapely.affinity.translate(shapely.affinity.rotate(
                Polygon(ring), self.turn, origin=(0, 0)), *self.at)
        elif len(self.size) == 1:
            return Point(self.at).buffer(self.size[0] / 2)
        else:
            w, d = self.size
        box = shapely.box(-w / 2, -d / 2, w / 2, d / 2)
        return shapely.affinity.translate(shapely.affinity.rotate(
            box, self.turn, origin=(0, 0)), *self.at)


@dataclass
class Beam:
    a: tuple
    b: tuple
    #: Width and depth, or a :class:`Profile`.
    size: object
    #: Its top at each end.
    z: tuple
    bulge: float = 0.0


@dataclass
class Slab:
    ring: list
    holes: list
    top: float
    thick: float
    #: How much it climbs along x and y; its ``top`` is where the engine has
    #: it, and the sort and sizes of one with ribs
    #: (:data:`core.form_code.SLABS`).
    slope: tuple = (0.0, 0.0)
    ribs: tuple = ()


@dataclass
class Wall:
    """One of concrete: its axis, how thick, and where it stands and ends."""

    a: tuple
    b: tuple
    thick: float
    z: tuple
    bulge: float = 0.0
    #: The openings through it: ``(from its start to their middle, width,
    #: height, from its foot up)``.
    holes: list = field(default_factory=list)


@dataclass
class Foot:
    """A pad, or a cap with its piles: its middle, its turn, degrees, its two
    sides and its height, and its top."""

    at: tuple
    turn: float
    size: tuple
    top: float
    #: The axes of its piles in plan, and ``(diameter or side, length under
    #: the cap, how far into it, kind, whether square)``.
    piles: list = field(default_factory=list)
    pile: tuple = ()
    #: Its outline as it was drawn, when it is no rectangle.
    ring: object = None

    def outline(self) -> Polygon:
        if self.ring is not None:
            return self.ring
        w, d = self.size[:2]
        return shapely.affinity.translate(shapely.affinity.rotate(shapely.box(
            -w / 2, -d / 2, w / 2, d / 2), self.turn, origin=(0, 0)),
            *self.at)


@dataclass
class Stair:
    """As the engine draws one: where the first step begins, which way it
    goes up, degrees, and how."""

    at: tuple
    way: float
    z: tuple
    width: float
    tread: float
    risers: int
    waist: float
    shape: str = "straight"
    turn: str = "left"
    split: int = 0
    landing: float = 0.0
    gap: float = 0.0


@dataclass
class _Flight:
    """Steps one after another: the edge of the first, the way up, and its
    first and its last tread."""

    at: np.ndarray
    way: np.ndarray
    z: tuple
    width: float
    tread: float
    rise: float
    many: int


@dataclass
class Found:
    columns: list = field(default_factory=list)
    beams: list = field(default_factory=list)
    slabs: list = field(default_factory=list)
    walls: list = field(default_factory=list)
    feet: list = field(default_factory=list)
    stairs: list = field(default_factory=list)
    #: ``(name, z)`` of the levels the pieces stand on.
    levels: list = field(default_factory=list)
    #: What was not understood, and what was taken for granted, told.
    left: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    #: What was taken off the X and Y of a survey.
    off: tuple = ()


def _at(x: float, y: float) -> str:
    return localized(f"({x:.2f}; {y:.2f})")


def _spot(c) -> tuple:
    return round(c.x, 4) + 0.0, round(c.y, 4) + 0.0


# ---- the lines of a drawing ------------------------------------------------------------

def columns_of(lines, z: tuple) -> tuple[list, list]:
    """The columns closed outlines draw, and what is left."""
    lines = np.round(np.asarray(lines, float).reshape(-1, 2, 2), 4)
    lines = lines[np.linalg.norm(lines[:, 1] - lines[:, 0], axis=1) > 1e-4]
    if not len(lines):
        return [], []
    faces, cuts, dangles, _bad = polygonize_full(
        unary_union(shapely.linestrings(lines)))

    small = [f for f in faces.geoms if max(_box_of(f)[2]) <= SIDES[1]]
    whole = unary_union(small)
    out, left = [], []
    for f in shapely.get_parts(whole):
        f = Polygon(f.exterior)
        c, turn, (s, t) = _box_of(f)
        if min(s, t) < SIDES[0]:
            continue                      # a mark, a letter
        if f.area >= .985 * s * t:
            out.append(Column(_spot(c), round(turn, 2) + 0.0,
                              (round(s, 3), round(t, 3)), z))
        elif abs(s - t) < .03 * s and abs(
                f.area / (math.pi * s * t / 4) - 1) < .04:
            d = 2 * max(math.dist(p, (c.x, c.y)) for p in f.exterior.coords)
            out.append(Column(_spot(c), 0.0, (
                round(d, 3),), z))
        elif f.area >= .25 * s * t:       # an L, a U, a T: as it is drawn
            out.append(_shaped(f, z, steel=False))
        else:
            left.append(tr("an outline at {at} is no section of a column",
                           at=_at(c.x, c.y)))
    loose = len(shapely.get_parts(dangles)) + len(shapely.get_parts(cuts))
    if loose:
        left.append(tr("{n} lines in the layer of the columns close no "
                       "outline", n=loose))
    out.sort(key=lambda c: (-round(c.at[1], 1), c.at[0]))
    return out, left


def _shaped(f, z: tuple, steel: bool, turn: float = 0.0) -> Column:
    """A column of any section, from its outline in plan."""
    x0, y0, x1, y1 = f.bounds
    c = Point((x0 + x1) / 2, (y0 + y1) / 2)
    ring = [(round(x - c.x, 4) + 0.0, round(y - c.y, 4) + 0.0)
            for x, y in f.simplify(1e-4).exterior.coords[:-1]]
    name = tr("Section {n}", n=" x ".join(localized(f"{v * 100:.0f}") for v in (
        x1 - x0, y1 - y0)) + " cm")
    return Column(_spot(c), turn, Profile(name, tuple(ring), steel=steel), z)


@dataclass
class _Strip:
    """A stretch of a beam: along ``way``, ``off`` to its left, from ``t0``
    to ``t1``."""

    way: np.ndarray
    off: float
    wide: float
    t0: float
    t1: float
    #: The beam it was, and whether that went the other way.
    own: object = None
    turned: bool = False

    def point(self, t: float) -> np.ndarray:
        return self.way * t + np.array((-self.way[1], self.way[0])) * self.off

    def axis(self) -> LineString:
        return LineString([self.point(self.t0), self.point(self.t1)])

    def outline(self, more: float = 0.0) -> Polygon:
        return self.axis().buffer(self.wide / 2 + more, cap_style="flat")


def _merged(rows, gap: float = SAME) -> list:
    out: list = []
    for a, b in sorted(rows):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def _less(rows, a: float, b: float) -> list:
    """Intervals without ``a`` to ``b``."""
    out = []
    for p, q in rows:
        out += [[u, v] for u, v in ((p, min(q, a)), (max(p, b), q))
                if v - u > SAME]
    return out


def _directions(lines) -> list:
    """The lines by the way they go: ``(way, {place across: intervals})``."""
    d = lines[:, 1] - lines[:, 0]
    long = np.linalg.norm(d, axis=1)
    lines, d = lines[long > .02], d[long > .02]
    turn = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180
    turn[turn > 179.75] -= 180
    out = []
    left = np.argsort(turn)
    while len(left):
        mine = left[turn[left] - turn[left[0]] < .5]
        left = left[len(mine):]
        # That of the longest: a short line is drawn less well.
        size = np.linalg.norm(d[mine], axis=1)
        a = math.radians(float(turn[mine[size.argmax()]]))
        way = np.array((math.cos(a), math.sin(a)))
        way[np.abs(way) < 1e-9] = 0.0
        side = np.array((-way[1], way[0]))
        by: dict = {}
        for p in lines[mine]:
            o = float((p @ side).mean())
            key = next((k for k in by if abs(k - o) < SAME), o)
            t = p @ way
            by.setdefault(key, []).append((float(t.min()), float(t.max())))
        out.append((way, {k: _merged(v) for k, v in by.items()}))
    return out


def _strips(lines, wide: float | None) -> list[_Strip]:
    """The stretches of beams that pairs of lines draw, or lines alone as
    their axis, ``wide`` across."""
    out = []
    ways = _directions(lines)
    # How much each distance from a line to the next one repeats: the widths
    # of beams side by side are one more than what is between them.
    often: dict = {}
    for _way, by in [] if wide else ways:
        places = sorted(by)
        for i, p in enumerate(places):
            rest = [list(r) for r in by[p]]
            for q in places[i + 1:]:
                if q - p > FACES[1] or not rest:
                    break
                key = round(q - p, 2)
                for c, e in by[q]:
                    often[key] = often.get(key, 0.0) + sum(max(
                        0.0, min(b, e) - max(a, c)) for a, b in rest)
                    rest = _less(rest, c, e)
    for way, by in ways:
        if wide:
            out += [_Strip(way, o, wide, a, b) for o, rows in by.items()
                    for a, b in rows]
            continue
        places = sorted(by)
        # What is left of each line for a beam at its left and at its right:
        # a line is the face of one beam at the most.
        free = {o: [list(r) for r in rows] for o, rows in by.items()}
        pairs = [(q - p, p, q) for i, p in enumerate(places)
                 for q in places[i + 1:] if FACES[0] <= q - p <= FACES[1]]
        for w, p, q in sorted(pairs, key=lambda r: (
                -round(often.get(round(r[0], 2), 0.0), 2), round(r[0], 3), r[1])):
            for a, b in list(free[p]):
                for c, e in list(free[q]):
                    t0, t1 = max(a, c), min(b, e)
                    if t1 - t0 < max(.20, w * .5):
                        continue
                    out.append(_Strip(way, (p + q) / 2, round(w, 3), t0, t1))
                    free[p] = _less(free[p], t0, t1)
                    free[q] = _less(free[q], t0, t1)
    return out


def _joined(strips, solids) -> list[_Strip]:
    """Stretches in line made one where what hides the beam between them is a
    column or another beam, be it cut there too."""
    out: list[_Strip] = []
    most = max((s.wide for s in strips), default=0.0) + NEAR
    wide = [_Strip(s.way, s.off, s.wide, s.t0 - most, s.t1 + most).outline(
        NEAR) for s in strips]
    within, across = shapely.STRtree(solids), shapely.STRtree(wide)
    for s in sorted(strips, key=lambda s: (round(s.way[0], 3), round(
            s.way[1], 3), round(s.off, 2), s.t0)):
        last = next((o for o in reversed(out) if abs(o.way - s.way).max()
                     < 1e-6 and abs(o.off - s.off) < .01
                     and abs(o.wide - s.wide) < .011), None)
        if last is not None and s.t0 - last.t1 < HIDDEN:
            gap = s.t0 - last.t1
            if gap <= NEAR:
                hidden = True
            else:
                line = LineString([last.point(last.t1), last.point(s.t0)])
                over = [solids[k] for k in within.query(line)] + [
                    wide[k] for k in across.query(line)
                    if abs(strips[k].way @ s.way) < .999]
                hidden = line.difference(unary_union(over)).length \
                    < .1 * gap if over else False
            if hidden:
                last.t1 = max(last.t1, s.t1)
                continue
        out.append(_Strip(s.way, s.off, s.wide, s.t0, s.t1))
    return out


def beams_of(lines, columns, deep: float, z: float,
             wide: float | None = None) -> tuple[list, list]:
    """The beams of a layer: by their two faces, or ``wide`` about their axis;
    from the middle of a column to that of the next, or to the axis of the
    beam they end on."""
    lines = np.round(np.asarray(lines, float).reshape(-1, 2, 2), 4)
    if not len(lines):
        return [], []
    solids = [(c, c.outline().buffer(NEAR)) for c in columns]
    strips = _joined(_strips(lines, wide), [p for _c, p in solids])
    ends, free = [], []
    within = shapely.STRtree([p for _c, p in solids])
    wides = [s.outline(NEAR).buffer(NEAR) for s in strips]
    among = shapely.STRtree(wides)
    for s in strips:
        got = []
        for t, out in ((s.t0, -1), (s.t1, 1)):
            p = Point(s.point(t))
            own = [float(np.array(c.at) @ s.way) for c, shape in (
                solids[k] for k in within.query(p)) if shape.contains(p)]
            over = []
            for k in among.query(p):
                o = strips[k]
                cross = float(s.way[0] * o.way[1] - s.way[1] * o.way[0])
                if o is s or abs(cross) < .02 or not wides[k].contains(p):
                    continue
                # Where the axis of the other is, along this one.
                side = np.array((-o.way[1], o.way[0]))
                base = s.point(0.0) @ side
                over.append((o.off - base) / float(s.way @ side))
            spots = own or over
            if spots:
                got.append(min(spots, key=lambda u: abs(u - t)))
            else:
                got.append(t)
                free.append(s.point(t))
        ends.append(got)
    out = []
    for s, (t0, t1) in zip(strips, ends):
        if t1 - t0 < .15:
            continue
        a, b = s.point(t0), s.point(t1)
        out.append(Beam(tuple(np.round(a, 4).tolist()), tuple(np.round(
            b, 4).tolist()), (s.wide, deep), (z, z)))
    left = [tr("the end of a beam at {at} is held by nothing: a cantilever", at=_at(*p))
            for p in free]
    out.sort(key=lambda b: (abs(b.b[0] - b.a[0]) < abs(b.b[1] - b.a[1]),
                            -b.a[1], b.a[0]))
    return out, left


def _meetings(beams, columns) -> list:
    """Where the axes of beams that come to one column cross, each taken up
    to there: flush with its faces, they do not meet at its middle."""
    out = []
    axes = [LineString([b.a, b.b]) for b in beams]
    tree = shapely.STRtree(axes)
    for c in columns:
        shape = c.outline().buffer(NEAR)
        here = [beams[k] for k in tree.query(shape)
                if axes[k].intersects(shape)]
        for i, p in enumerate(here):
            for q in here[i + 1:]:
                u, v = np.subtract(p.b, p.a), np.subtract(q.b, q.a)
                cross = float(u[0] * v[1] - u[1] * v[0])
                if abs(cross) < .02 * np.hypot(*u) * np.hypot(*v):
                    continue
                w = np.subtract(q.a, p.a)
                x = np.add(p.a, u * float(w[0] * v[1] - w[1] * v[0]) / cross)
                if not shape.envelope.contains(Point(x)):
                    continue
                for b in (p, q):
                    end = min((b.a, b.b), key=lambda e: math.dist(e, x))
                    if shape.contains(Point(end)) and math.dist(end, x) > 1e-4:
                        out.append(LineString([end, x]))
    return out


def slabs_of(beams, top: float, thick: float, columns=()) -> list[Slab]:
    """A slab over all that the axes of the beams close."""
    axes = unary_union([LineString([b.a, b.b]) for b in beams]
                       + _meetings(beams, columns))
    faces = polygonize_full(shapely.set_precision(axes, 1e-3))[0] \
        if beams else None
    if faces is None or faces.is_empty:
        return []
    out = []
    for p in shapely.get_parts(unary_union(faces)):
        p = p.simplify(1e-3)
        out.append(Slab([tuple(q) for q in p.exterior.coords[:-1]], [
            [tuple(q) for q in h.coords[:-1]] for h in p.interiors], top,
            thick))
    return out


def from_lines(columns, beams, z: tuple, deep: float = .40,
               thick: float = 0.0, wide: float | None = None) -> Found:
    """The structure of a storey from the lines of the layer of its columns
    and of that of its beams; the columns go from ``z[0]`` to ``z[1]``, where
    the top of the rest is. ``thick`` 0: no slab."""
    out = Found()
    out.columns, out.left = columns_of(columns, z)
    out.beams, left = beams_of(beams, out.columns, deep, z[1], wide)
    out.left += left
    if thick:
        out.slabs = slabs_of(out.beams, z[1], thick, out.columns)
        if not out.slabs and out.beams:
            out.left.append(tr("the beams close no slab"))
    return out


# ---- an IFC --------------------------------------------------------------------------------

def from_ifc(path, scene=None) -> Found:
    """The columns, beams and slabs of an IFC (2x3 or 4), read by the engine
    in a project of its own. One at the coordinates of a survey comes near
    the origin: by what was taken off the drawings of ``scene`` when that
    does, else by its own corner."""
    from core.bim_engine import EngineError, EngineRefused
    from core.bim_link import BimLink
    from core.scene import Scene
    apart = Scene()
    link = BimLink(apart)
    try:
        link.ready()
        told = link.write("ifc_import", path=str(path))
        link.project = link.ask("project")
        found = _understood(link, told, _ribs_told(path), _caps_told(path))
        if found.walls and (n := _empty(path)):
            found.notes.append(tr(
                "{n} openings of walls have neither a door nor a window in "
                "the file: cut them in the walls", n=n))
        return _near(found, scene)
    except (EngineError, EngineRefused) as why:
        raise CommandRejected(tr("The IFC could not be read: {reason}",
                                 reason=why)) from why
    finally:
        link.close()


#: What the name of a material says it is; concrete is looked for first
#: ("reinforced" has nothing of steel in it).
MADE_OF = (
    ("concrete", r"concret|b[eé]ton|hormig|\bfck|\bC ?\d\d\b|\bC\d\d/"),
    ("steel", r"a[çc]o\b|acero|acier|steel|stahl|\bA ?-?(36|572|588|992)\b"
              r"|MR ?-?250|\bAR ?-?\d{3}|\bS ?(235|275|355|460)"),
    ("other", r"madeira|wood|timber|holz|glulam|glt|alvenaria|masonry|brick"
              r"|tijolo|bloco|block|alum|vidro|glass"))


def material_of(name: str) -> str:
    """``concrete``, ``steel``, ``other``, or "" when its name says none."""
    return next((what for what, words in MADE_OF
                 if re.search(words, name or "", re.IGNORECASE)), "")


class _Geometry:
    """The pieces of a project of the engine, each in its place."""

    def __init__(self, link) -> None:
        self.link = link
        self.levels = {lv["id"]: float(lv["z"])
                       for lv in link.project["levels"]}
        self._types: dict = {}
        #: How many pieces have no material the file tells, and how many bits
        #: of beams there are at their joints.
        self.unsaid = self.bits = 0

    def kind(self, n: int) -> dict:
        if n not in self._types:
            self._types[n] = self.link.query("type_get", type=n)["params"]
        return self._types[n]

    def size(self, row, plain) -> object:
        """``plain`` of a piece of concrete that is a rectangle or a circle,
        else its profile; None of one of another material."""
        kind = self.kind(row["type"])
        got = self.link.query("profile_get", profile=kind["profile"]) \
            if kind.get("profile") else {}
        ring = np.array((got.get("outline") or {}).get("outer") or plain_box(
            plain), float)
        holes = (got.get("outline") or {}).get("holes")
        w, h = np.ptp(ring, axis=0)
        area = Polygon(ring).area
        simple = not holes and (abs(area - w * h) < .01 * w * h or len(
            plain) == 1 and len(ring) > 8)
        made = material_of(kind.get("material")) or material_of(
            str(kind.get("profile") or ""))
        if not made:
            # A plain section of a file that does not say is taken as of
            # concrete, and told; a thin one as of steel.
            self.unsaid += 1
            made = "concrete" if simple or area > .30 * w * h else "steel"
        if made == "other":
            return None
        if made == "concrete" and simple:
            return tuple(round(float(v), 4) for v in plain)
        if holes:
            return None
        return Profile(str(got.get("name") or kind.get("profile") or ""),
                       tuple(map(tuple, ring.tolist())),
                       (got.get("catalog") or {}).get("series") or "",
                       made == "steel")

    def column(self, row, params) -> Column | None:
        (_shape, size), = self.kind(row["type"])["section"].items()
        size = self.size(row, (size["width"], size["depth"]) if "width"
                         in size else (size["diameter"],))
        if size is None:
            return None
        base = self.levels[row["level"]] + params["base_offset"]
        top = params["top"]
        top = self.levels[top["Level"]["level"]] + top["Level"]["offset"] \
            if isinstance(top, dict) else base + params["height"]
        return Column(tuple(params["position"]), params["rotation_deg"],
                      size, (base, top))

    def beam(self, row, params) -> Beam | None:
        kind = self.kind(row["type"])
        w, h = kind["width"], kind["height"]
        size = self.size(row, (w, h))
        if size is None or params.get("depths"):
            return None
        a, b = (np.array(params[k], float) for k in ("start", "end"))
        side = {"Left": -1, "Right": 1}.get(params.get("lateral"), 0) * w / 2
        d = (b - a) / max(np.linalg.norm(b - a), 1e-9)
        a, b = (p + side * np.array((-d[1], d[0])) for p in (a, b))
        up = self.levels[row["level"]] + {"Top": 0.0, "Bottom": h}.get(
            params.get("vertical"), h / 2)
        last = params.get("end_offset")
        return Beam(tuple(a.tolist()), tuple(b.tolist()), size, (
            up + params["top_offset"], up + (params["top_offset"] if last
                                             is None else last)),
            float(params.get("bulge") or 0.0))

    def floor(self, row, params) -> Slab | None:
        """Its concrete: the layers said to be of it, or the thickest of its
        structure where none says what it is."""
        layers = self.kind(row["type"])["layers"]
        made = [material_of(lay["material"]) for lay in layers]
        core = [k for k, m in enumerate(made) if m == "concrete"]
        if not core:
            core = sorted((k for k, m in enumerate(made) if not m and layers[
                k].get("function", "Structure") == "Structure"),
                key=lambda k: -layers[k]["thickness"])[:1]
            self.unsaid += len(core)
        if not core:
            return None
        ring = [tuple(p[:2]) for p in params["boundary"]]
        if len(ring) < 3 or not Polygon(ring).is_valid:
            return None
        over = sum(lay["thickness"] for lay in layers[:core[0]])
        return Slab(ring, [[tuple(p[:2]) for p in h] for h in (
            *params.get("openings", ()), *params.get("cuts", ()))],
            self.levels[row["level"]] + params["height_offset"] - over,
            sum(layers[k]["thickness"] for k in core), tuple(
                params.get("slope") or (0.0, 0.0)))

    def wall(self, row, params) -> Wall | None:
        layers = self.kind(row["type"]).get("layers") or ()
        core = [lay["thickness"] for lay in layers
                if material_of(lay["material"]) == "concrete"]
        if not core or params.get("spline") or params.get("profile"):
            return None
        a, b = (np.array(params[k], float) for k in ("start", "end"))
        if math.dist(a, b) < .05:
            return None
        whole = sum(lay["thickness"] for lay in layers)
        side = {"FinishExterior": -1, "FinishInterior": 1}.get(
            params.get("location_line"), 0) * whole / 2
        d = (b - a) / np.linalg.norm(b - a)
        a, b = (p + side * np.array((-d[1], d[0])) for p in (a, b))
        base = self.levels[row["level"]] + params["base_offset"]
        top = params["top"]
        top = self.levels[top["Level"]["level"]] + top["Level"]["offset"] \
            if isinstance(top, dict) else base + params["height"]
        return Wall(tuple(a.tolist()), tuple(b.tolist()), round(sum(core), 4),
                    (base, top), float(params.get("bulge") or 0.0))

    def foundation(self, row, params) -> Foot | None:
        kind, shape = self.kind(row["type"]), params.get("shape") or {}
        if kind["kind"] not in ("Pad", "PileCap") or "Pad" not in shape:
            return None
        return Foot(tuple(shape["Pad"]["position"]), shape["Pad"][
            "rotation_deg"], (kind["width"], kind["length"], kind[
                "thickness"]), self.levels[row["level"]] + params[
                    "top_offset"])

    def pile(self, row, params) -> tuple | None:
        """``(at, head, toe, diameter, kind)``."""
        kind, z = self.kind(row["type"]), self.levels[row["level"]]
        d = (kind["section"].get("Round") or {}).get("diameter")
        side = (kind["section"].get("Square") or {}).get("side")
        return (d or side) and (
            tuple(params["position"]), z + params["cut_off"], z + params[
                "toe"], d or side, kind["kind"].lower(), not d)

    def plate(self, row, params) -> Slab | None:
        """A slab that came as a solid, as one that slopes does: its top one
        plane, its bottom another along it."""
        items = (self.kind(row["type"]).get("def") or {}).get("items") or ()
        mesh = (items[0].get("shape") or {}).get("Mesh") if len(items) == 1 \
            and isinstance(items[0].get("shape"), dict) else None
        made = material_of(items[0].get("material") or "") if items else ""
        if mesh is None or made != "concrete":
            return None
        turn = math.radians(params.get("rotation_deg") or 0.0)
        c, s = math.cos(turn), math.sin(turn)
        at = np.array(mesh["vertices"], float)
        at = np.column_stack([
            c * at[:, 0] - s * at[:, 1] + params["position"][0],
            s * at[:, 0] + c * at[:, 1] + params["position"][1], at[:, 2]
            + self.levels[row["level"]] + params["base_offset"]])
        tops, lows = [], []
        for f in mesh["faces"]:
            p = at[f]
            q = np.roll(p, -1, axis=0)
            n = np.cross(p - p[0], q - p[0]).sum(0)
            if abs(n[2]) > .5 * np.linalg.norm(n):
                (tops if n[2] > 0 else lows).append(p)
        if not tops or not lows:
            return None
        planes = []
        for some in (tops, lows):
            p = np.concatenate(some)
            a = np.column_stack([p[:, :2], np.ones(len(p))])
            fit = np.linalg.lstsq(a, p[:, 2], rcond=None)[0]
            if np.abs(a @ fit - p[:, 2]).max() > .005:
                return None
            planes.append(fit)
        (a, b, d), low = planes
        shape = unary_union([Polygon(p[:, :2]).buffer(0) for p in tops])
        thick = (d - low[2]) / math.sqrt(1 + a * a + b * b)
        if shape.geom_type != "Polygon" or np.abs(planes[0][:2] - low[
                :2]).max() > .005 or not .06 <= thick <= 2:
            return None
        ring = [tuple(map(float, p)) for p in shape.exterior.coords[:-1]]
        return Slab(ring, [[tuple(map(float, p)) for p in h.coords[:-1]]
                           for h in shape.interiors], float(
                               a * ring[0][0] + b * ring[0][1] + d), round(
                                   float(thick), 4), (round(float(a), 5),
                                                      round(float(b), 5)))

    def _extruded(self, row, params) -> tuple | None:
        """The outline in plan of a piece that is one, its bottom and its
        top."""
        items = (self.kind(row["type"]).get("def") or {}).get("items") or ()
        shape = items[0]["shape"].get("Extrusion") if len(items) == 1 \
            and isinstance(items[0].get("shape"), dict) else None
        if shape is None or material_of(items[0].get("material") or ""
                                        ) in ("steel", "other"):
            return None
        try:
            ring = Polygon([[float(v) for v in p] for p in shape["points"]])
            low, high = float(shape["z"]), float(shape["height"])
        except (TypeError, ValueError):
            return None
        if not ring.is_valid:
            return None
        ring = shapely.affinity.translate(shapely.affinity.rotate(
            ring, params.get("rotation_deg") or 0.0, origin=(0, 0)),
            *params["position"])
        z = self.levels[row["level"]] + params["base_offset"] + low
        return ring, z, z + high

    def below(self, what: str, row, params) -> Foot | tuple | None:
        """A footing or a pile that came as it was drawn."""
        got = self._extruded(row, params)
        if got is None:
            return None
        ring, low, high = got
        c, turn, (w, d) = _box_of(ring)
        if what == "IFCPILE":
            # A round one comes with few sides.
            out = 2 * max(c.distance(Point(q)) for q in ring.exterior.coords)
            square = len(ring.exterior.coords) < 7
            return (c.x, c.y), high, low, round(math.sqrt(
                w * d) if square else out, 3), "precast" if square \
                else "bored", square
        return Foot((c.x, c.y), turn, (w, d, round(high - low, 4)), high,
                    ring=ring)

    def steps(self, row, params) -> list | None:
        """The flights of a stair, or of a part of one, and its landings, each
        ``(outline, top, thickness)``, 0 when it is not known."""
        flat = self._extruded(row, params)
        if flat is not None:
            return [(flat[0], flat[2], flat[2] - flat[1])]
        items = (self.kind(row["type"]).get("def") or {}).get("items") or ()
        up: dict = {}
        turn = math.radians(params.get("rotation_deg") or 0.0)
        c, s = math.cos(turn), math.sin(turn)
        base = self.levels[row["level"]] + params["base_offset"]
        for item in items:
            mesh = (item.get("shape") or {}).get("Mesh") if isinstance(
                item.get("shape"), dict) else None
            if mesh is None or material_of(item.get("material") or ""
                                           ) in ("steel", "other"):
                return None
            at = np.array(mesh["vertices"], float)
            for f in mesh["faces"]:
                p = at[f]
                if np.ptp(p[:, 2]) > 1e-4:
                    continue
                x, y = p[:, 0], p[:, 1]
                area = float((x * np.roll(y, -1) - y * np.roll(x, -1)).sum())
                if area > .01:            # it looks up
                    q = np.column_stack([c * x - s * y, s * x + c * y]
                                        ) + params["position"]
                    up.setdefault(round(base + float(p[0, 2]), 3), []).append(
                        Polygon(q))
        treads = [(z, unary_union(r)) for z, r in sorted(up.items())]
        if len(treads) < 3:
            return None
        usual = float(np.median([t.area for _z, t in treads]))
        treads = [(z, t) for z, t in treads if t.area > .5 * usual]
        # What levels the last of them with its landing is no step.
        treads = [r for k, r in enumerate(treads) if not k or r[0]
                  - treads[k - 1][0] > .05]
        out, run = [], []
        for z, t in [*treads, (0.0, None)]:
            if t is not None and t.area < 1.6 * usual:
                run.append((z, t))
                continue
            if run:
                got = self._flight(run)
                if got is None:
                    return None
                out.append(got)
                run = []
            if t is not None:
                out.append((t, z, 0.0))
        return out

    @staticmethod
    def _flight(treads) -> _Flight | None:
        rises = np.diff([z for z, _t in treads])
        if len(treads) < 2 or np.ptp(rises) > .015:
            return None
        mid = np.array([t.centroid.coords[0] for _z, t in treads])
        way = mid[-1] - mid[0]
        long = float(np.linalg.norm(way))
        way = way / max(long, 1e-9)
        side = np.array(treads[0][1].exterior.coords) @ (-way[1], way[0])
        tread = long / (len(treads) - 1)
        if not .15 <= tread <= .60:
            return None
        return _Flight(mid[0] - way * tread / 2, way, (treads[0][0], treads[
            -1][0]), round(float(np.ptp(side)), 3), round(tread, 4), float(
                np.mean(rises)), len(treads))

    def raised(self, row, params) -> Beam | Column | None:
        """A beam or a column the engine kept as it was drawn: an outline in
        plan raised so much, as other programs write them."""
        made = self.kind(row["type"]).get("def") or {}
        what = ((made.get("ifc") or {}).get("entity") or "").upper()
        items = made.get("items") or ()
        shape = items[0]["shape"].get("Extrusion") if len(items) == 1 \
            and isinstance(items[0].get("shape"), dict) else None
        if shape is None or what not in ("IFCBEAM", "IFCCOLUMN"):
            return None
        own = material_of(items[0].get("material") or "")
        try:
            ring = np.array([[float(v) for v in p] for p in shape["points"]])
            low, high = float(shape["z"]), float(shape["height"])
        except (TypeError, ValueError):   # a size that follows a parameter
            return None
        if own in ("steel", "other") or not Polygon(ring).is_valid:
            return None
        self.unsaid += not own
        outline = shapely.affinity.translate(shapely.affinity.rotate(Polygon(
            ring), params.get("rotation_deg") or 0.0, origin=(0, 0)),
            *params["position"])
        z = self.levels[row["level"]] + params["base_offset"] + low
        c, turn, (w, d) = _box_of(outline)
        if max(w, d) < .30 and what == "IFCBEAM":
            self.bits += 1                # a wedge at a joint
            return None
        if what == "IFCCOLUMN":
            if outline.area > .97 * w * d:
                size = (w, d)
            else:
                return _shaped(outline, (z, z + high), steel=False)
            return Column(_spot(c), turn, size, (z, z + high))
        if outline.area < .70 * w * d:
            return None
        if d > w:                         # it goes along its longest side
            turn, w, d = turn + 90, d, w
        a = math.radians(turn)
        half = np.array((math.cos(a), math.sin(a))) * w / 2
        at = np.array((c.x, c.y))
        return Beam(tuple((at - half).tolist()), tuple((at + half).tolist()),
                    (round(d, 3), round(high, 3)), (z + high, z + high))


def _box_of(f) -> tuple:
    """The least box around an outline: its middle, its turn — the side
    nearest to X of the plan, degrees — and its sides, that one first."""
    box = f.minimum_rotated_rectangle
    ring = np.array(box.exterior.coords)
    s, t = (float(v) for v in np.linalg.norm(ring[1:3] - ring[:2], axis=1))
    way = math.degrees(math.atan2(*(ring[1] - ring[0])[::-1]))
    turn = (way + 45) % 90 - 45
    if round((way - turn) / 90) % 2:
        s, t = t, s
    return box.centroid, round(turn, 3) + 0.0, (round(s, 4), round(t, 4))


def _mended(beams, columns) -> list[Beam]:
    """Beams written from face to face, each stretch alone, taken to the
    middle of the columns and to the axis of the beams they end on. What ends
    well inside another piece stays as it is."""
    out = [b for b in beams if not _straight(b)]
    strips: list = []
    plans = [c.outline() for c in columns]
    tree = shapely.STRtree(plans)

    def holds(c, b) -> bool:
        """Whether a column is where the beam is, in height."""
        return c.z[0] < b.z[0] - .05 and c.z[1] > b.z[0] - b.size[1]
    for b in beams:
        if not _straight(b):
            continue
        a, c = np.array(b.a), np.array(b.b)
        way = (c - a) / np.linalg.norm(c - a)
        turned = way[0] < -1e-9 or abs(way[0]) <= 1e-9 and way[1] < 0
        if turned:
            way, a, c = -way, c, a
        side = np.array((-way[1], way[0]))
        s = _Strip(way, float(a @ side), float(b.size[0]), float(a @ way),
                   float(c @ way))
        s.own, s.turned = b, turned
        here = s.outline()
        if any(holds(columns[k], b) and plans[k].intersection(here).area
               > .6 * here.area for k in tree.query(here)):
            continue                      # the part of it inside a column
        strips.append(s)

    def near(s, o) -> bool:
        return abs(s.own.z[0] - o.own.z[0]) < .60
    # A stub between two crossings is a part of the stretch beside it.
    for s in sorted(strips, key=lambda s: s.t1 - s.t0):
        if s.t1 - s.t0 > max(.60, 2 * s.wide):
            break
        o = next((o for o in strips if o is not s and abs(o.way - s.way)
                  .max() < 1e-3 and abs(o.off - s.off) < .02 and o.own.size
                  == s.own.size and o.own.z == s.own.z and min(abs(
                      o.t1 - s.t0), abs(s.t1 - o.t0)) < NEAR), None)
        if o is not None:
            o.t0, o.t1 = min(o.t0, s.t0), max(o.t1, s.t1)
            strips = [q for q in strips if q is not s]
    faces = [s.outline() for s in strips]
    among = shapely.STRtree(faces)
    for s in strips:
        ends = []
        for t in (s.t0, s.t1):
            p = Point(s.point(t))
            round_ = p.buffer(NEAR)
            on = [(plans[k], float(np.array(columns[k].at) @ s.way))
                  for k in tree.query(round_) if holds(columns[k], s.own)]
            for k in among.query(round_):
                o = strips[k]
                cross = float(s.way[0] * o.way[1] - s.way[1] * o.way[0])
                if o is s or abs(cross) < .02 or not near(s, o):
                    continue
                side = np.array((-o.way[1], o.way[0]))
                on.append((faces[k], (o.off - float(
                    s.point(0.0) @ side)) / float(s.way @ side)))
            if any(shape.buffer(-.02).contains(p) for shape, _u in on):
                ends.append(t)
                continue
            there = [u for shape, u in on if shape.buffer(NEAR).contains(p)]
            ends.append(min(there, key=lambda u: abs(u - t))
                        if there else t)
        if ends[1] - ends[0] < .15:
            continue
        a, c = (tuple((np.round(s.point(t), 4) + 0.0).tolist())
                for t in ends)
        b = s.own
        out.append(Beam(*((c, a) if s.turned else (a, c)), b.size, b.z))
    return out


def _in_one(slabs: list) -> int:
    """Slabs that lie one right on the other, as the topping over the forms,
    made one as thick as both; how many."""
    done, shapes = 0, {id(s): Polygon(s.ring) for s in slabs}
    for s in sorted(slabs, key=lambda s: -s.top):
        if not any(s is o for o in slabs):
            continue
        a = shapes[id(s)]
        while True:
            low = next((o for o in slabs if o is not s and abs(
                s.top - s.thick - o.top) < .005 and a.intersection(
                    b := shapes[id(o)]).area > .9 * max(a.area, b.area)),
                       None)
            if low is None:
                break
            s.thick = round(s.thick + low.thick, 4)
            if low.holes:                 # a hole in either goes through
                s.holes = [[tuple(q) for q in h.exterior.coords[:-1]]
                           for h in shapely.get_parts(unary_union([
                               Polygon(h) for h in (*s.holes, *low.holes)]))]
            slabs[:] = [o for o in slabs if o is not low]
            done += 1
    return done


def _straight(b) -> bool:
    return not isinstance(b.size, Profile) and not b.bulge and abs(
        b.z[0] - b.z[1]) < 1e-3 and math.dist(b.a, b.b) > 1e-3


def plain_box(size) -> list:
    w, h = (size * 2)[:2] if len(size) == 1 else size
    return [(0, 0), (w, 0), (w, h), (0, h)]


def _near(found: Found, scene) -> Found:
    from core import drawing_masks
    from formats.recenter import survey_offset
    pts = [c.at for c in found.columns] + [
        p for b in found.beams for p in (b.a, b.b)] + [
            p for s in found.slabs for p in s.ring] + [
                p for w in found.walls for p in (w.a, w.b)] + [
                    f.at for f in (*found.feet, *found.stairs)]
    if not pts:
        return found
    pts = np.array(pts, float)
    low, high = (*pts.min(0), 0.0), (*pts.max(0), 0.0)
    off = survey_offset(low, high)
    if off is None:
        return found
    own = drawing_masks.survey(scene) if scene is not None else ()
    if own and survey_offset([a - b for a, b in zip(low, (*own, 0.0))], [
            a - b for a, b in zip(high, (*own, 0.0))]) is None:
        off = own
    x, y = found.off = float(off[0]), float(off[1])

    def to(p) -> tuple:
        return round(p[0] - x, 4) + 0.0, round(p[1] - y, 4) + 0.0
    for c in found.columns:
        c.at = to(c.at)
    for b in found.beams:
        b.a, b.b = to(b.a), to(b.b)
    for s in found.slabs:
        s.ring = [to(p) for p in s.ring]
        s.holes = [[to(p) for p in h] for h in s.holes]
    for w in found.walls:
        w.a, w.b = to(w.a), to(w.b)
    for f in (*found.feet, *found.stairs):
        f.at = to(f.at)
    for f in found.feet:
        f.piles = [to(p) for p in f.piles]
        f.ring = f.ring and shapely.affinity.translate(f.ring, -x, -y)
    found.notes.append(tr("it is at the coordinates of a survey: {x} and {y} "
                          "m were taken off X and Y", x=localized(f"{x:.0f}"),
                          y=localized(f"{y:.0f}")))
    return found


def _leaf(kind: dict) -> tuple | None:
    """The width and the height of a door or a window by the values of its
    component."""
    said = {}
    for p in (kind.get("def") or {}).get("params") or ():
        v = p.get("default", p.get("value"))
        v = next(iter(v.values()), None) if isinstance(v, dict) else v
        if isinstance(v, (int, float)):
            said[str(p.get("name", "")).lower()] = float(v)
    for a, b in (("width", "height"), ("largura", "altura")):
        if a in said and b in said:
            return said[a], said[b]
    return None


def _with_piles(feet: list, piles: list) -> int:
    """Gives each cap the piles under it; how many have none."""
    left = list(piles)
    for f in feet:
        room, low = f.outline().buffer(.05), f.top - f.size[2]
        mine = [p for p in left if room.contains(Point(p[0]))
                and low - .10 < p[1] < f.top]
        if not mine:
            continue
        left = [p for p in left if p not in mine]
        _at, head, toe, d, kind, square = mine[0]
        f.piles = [p[0] for p in mine]
        f.pile = d, round(head - toe, 3), round(max(
            head - low, 0.0), 3), kind, square
    return len(left)


def _cap(f: Foot) -> tuple | None:
    """How the engine has the piles of a cap: ``(layout, count, rows, from one
    to the next, from a pile to the edge, turn, from a row to the next)``."""
    p = np.array(f.piles, float)
    n, far = len(p), np.linalg.norm(p[:, None] - p[None], axis=2)
    a = math.radians(f.turn)
    frame = np.array(((math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))))
    here = (p - f.at) @ frame.T
    edge = round(min(f.outline().exterior.distance(Point(q)) for q in p), 3)
    if n == 1:
        return "single", 1, 1, 3 * f.pile[0], round(min(f.size[:2]) / 2, 3), \
            f.turn, 0.0
    near = float(np.sort(far + np.eye(n) * 99, axis=1)[:, 0].mean())
    near = round(near, 3)
    lined = np.linalg.matrix_rank(p - p.mean(0), tol=.03) == 1
    i, j = np.unravel_index(far.argmax(), far.shape)
    way = math.degrees(math.atan2(*(p[j] - p[i])[::-1]))
    if lined:
        return "pair" if n == 2 else "line", n, 1, near, edge, way \
            % 180, 0.0
    if n == 3 and np.ptp(far[np.triu_indices(3, 1)]) < .04:
        tip = p - p.mean(0)
        # Any of the three: the one the cap is turned to.
        ways = np.degrees(np.arctan2(tip[:, 1], tip[:, 0]))
        return "triangle", 3, 1, near, edge, float(ways[0]) % 360, 0.0
    xs, ys = (1 + int((np.diff(np.sort(here[:, k])) > .1).sum())
              for k in (0, 1))
    if xs * ys != n:
        return None
    sides = [np.diff(sorted(here[:, k]))[np.diff(sorted(here[:, k])) > .1]
             for k in (0, 1)]
    if max(np.ptp(s) for s in sides) > .05:
        return None
    a, b = (round(float(s.mean()), 3) for s in sides)
    if n == 4 and abs(a - b) < .01:
        return "square", 4, 1, a, edge, f.turn, 0.0
    return "grid", xs, ys, a, edge, f.turn, b


def _stairs(parts: list, tops: list) -> tuple[list, int]:
    """The flights that go on one from another, by their landings, made
    stairs; and how many parts are of none."""
    flights = sorted((p for p in parts if isinstance(p, _Flight)),
                     key=lambda p: p.z[0])
    flats = [p for p in parts if not isinstance(p, _Flight)]
    out, left = [], 0

    def level(z) -> float:
        return min(tops, key=lambda v: abs(v - z), default=z)
    while flights:
        one = flights.pop(0)
        foot, rest = one.z[0] - one.rise, one.z[1] + one.rise
        waist = WAIST
        flat = next((f for f in flats if abs(f[1] - rest) < .05
                     and f[0].distance(Point(one.at + one.way * one.tread
                                             * (one.many + .5))) < .60), None)
        two = next((f for f in flights if flat is not None and abs(
            f.z[0] - f.rise - rest) < .05 and flat[0].distance(Point(
                f.at)) < .60), None)
        if abs(foot - level(foot)) > .25:
            left += 1
            continue
        if two is None:
            if abs(rest - level(rest)) > .25:
                left += 1
                continue
            out.append(Stair(tuple(one.at.tolist()), math.degrees(math.atan2(
                *one.way[::-1])), (foot, rest), one.width, one.tread,
                one.many + 1, waist))
            continue
        if abs(two.z[1] + two.rise - level(two.z[1] + two.rise)) > .25:
            left += 1                     # it goes on, by a third flight
            continue
        flights.remove(two)
        flats = [f for f in flats if f is not flat]
        turn = one.way[0] * two.way[1] - one.way[1] * two.way[0]
        same = float(one.way @ two.way)
        across = np.array((-one.way[1], one.way[0]))
        off = float((two.at - one.at) @ across)
        shape = "u_shaped" if same < -.9 else "straight_landing" \
            if same > .9 else "l_shaped"
        ring = np.array(flat[0].exterior.coords) @ one.way
        left_ = off > 0 if shape == "u_shaped" else turn > 0
        out.append(Stair(
            tuple(one.at.tolist()), math.degrees(math.atan2(
                *one.way[::-1])), (foot, two.z[1] + two.rise), min(one.width, two.width),
            one.tread, one.many + two.many + 2, round(flat[2], 3) or WAIST,
            shape,
            "left" if left_ else "right", one.many + 1, round(float(
                np.ptp(ring)), 3), round(max(abs(off) - one.width, 0.0), 3)
            if shape == "u_shaped" else 0.0))
    return out, left + len(flats)


#: What TQS says of a slab, in the property sets of its IFC: cm.
_TOLD = re.compile(
    r"^#(\d+)\s*=\s*(IFCSLAB|IFCPROPERTYSINGLEVALUE|IFCPROPERTYSET"
    r"|IFCRELDEFINESBYPROPERTIES)\((.*)\);", re.IGNORECASE)


def _ribs_told(path) -> dict:
    """The ribs of the slabs of an IFC of TQS: ``{(storey, topping, ribs,
    m): (sort, sizes) or None where two of them differ}``."""
    from pathlib import Path
    values, sets, of, slabs = {}, {}, {}, set()
    with open(Path(path), encoding="latin-1") as lines:
        for line in lines:
            got = _TOLD.match(line)
            if got is None:
                continue
            n, what, rest = got[1], got[2].upper(), got[3]
            if what == "IFCSLAB":
                slabs.add(n)
            elif what == "IFCPROPERTYSINGLEVALUE":
                v = re.match(r"'([^']*)',[^,]*,\w+\('?([^')]*)'?\)", rest)
                if v:
                    values[n] = v[1], v[2]
            elif what == "IFCPROPERTYSET":
                if "Pset_TQS" in rest:
                    sets[n] = re.findall(r"#(\d+)", rest.rsplit("(", 1)[1])
            else:
                refs = re.findall(r"#(\d+)", rest)
                for m in refs[1:-1]:
                    of.setdefault(m, []).append(refs[-1])
    out: dict = {}
    for n in slabs:
        said = dict(values[v] for k in of.get(n, ()) for v in sets.get(k, ())
                    if v in values)

        def size(key) -> float:
            try:
                return round(float(said.get(key) or 0) / 100, 4)
            except ValueError:
                return 0.0
        top, deep = size("Capa_cm"), size("Altura_Nervura_cm")
        web, gap = (size(f"{k}_inferior_X_cm") for k in (
            "Largura", "Distancia"))
        web2, gap2 = (size(f"{k}_inferior_Y_cm") for k in (
            "Largura", "Distancia"))
        if min(top, deep, web, gap) <= 0 or size("CapaInf_cm"):
            continue
        both = min(web2, gap2) > 0
        sizes = {"fill": deep, "topping": top, "spacing": round(web + gap, 4),
                 "rib": web}
        sort = "waffle" if both else "cast"
        if both:
            sizes |= {"rib_top": web, "cross_spacing": round(web2 + gap2, 4),
                      "cross_rib": web2, "solid_column": 0.0,
                      "solid_edge": 0.0}
        key = _plain(said.get("Planta", "")), top, deep
        row = sort, tuple(sorted(sizes.items()))
        out[key] = row if out.get(key, row) == row else None
    return out


def _caps_told(path) -> tuple[int, int]:
    """How many footings of an IFC are caps of piles, and how many are not:
    the engine makes a pad of a cap whose piles the file has not."""
    caps = others = 0
    with open(path, encoding="latin-1") as lines:
        for line in lines:
            if re.match(r"^#\d+\s*=\s*IFCFOOTING\(", line, re.IGNORECASE):
                caps += ".PILE_CAP." in line.upper()
                others += ".PILE_CAP." not in line.upper()
    return caps, others


def _empty(path) -> int:
    """How many openings through walls an IFC has with neither a door nor a
    window in them, which the engine does not bring."""
    walls, voids, filled = set(), [], set()
    row = re.compile(r"^#(\d+)\s*=\s*(IFCWALL\w*|IFCRELVOIDSELEMENT"
                     r"|IFCRELFILLSELEMENT)\((.*)\);", re.IGNORECASE)
    with open(path, encoding="latin-1") as lines:
        for line in lines:
            got = row.match(line)
            if got is None:
                continue
            refs = re.findall(r"#(\d+)", got[3])
            if got[2].upper().startswith("IFCWALL"):
                walls.add(got[1])
            elif "VOIDS" in got[2].upper():
                voids.append(refs[-2:])
            else:
                filled.add(refs[-2])
    return sum(w in walls and o not in filled for w, o in voids)


def _plain(name: str) -> str:
    """A name without what the two ways of writing it may differ in."""
    name = re.sub(r"\\X2?\\[0-9A-F]+(\\X0\\)?", "", name)
    return re.sub(r"[^A-Za-z0-9]", "", name.encode("ascii", "ignore").decode()
                  ).upper()


def _understood(link, told: dict, ribs: dict | None = None,
                caps: tuple = (0, 0)) -> Found:
    out, read = Found(), _Geometry(link)
    names = {lv["id"]: (lv["name"], float(lv["z"]))
             for lv in link.project["levels"]}
    others: dict = {}
    raised: dict = {}
    on = set()
    piles, steps = [], []
    into = {"column": out.columns, "beam": out.beams, "floor": out.slabs,
            "wall": out.walls, "foundation": out.feet, "pile": piles}
    floors: list = []                     # and the storey each slab is of
    walls: dict = {}
    for key, row in link.project["elements"].items():
        what = row["category"]
        params = link.query("element_get", id=int(key))["params"] \
            if what in into or what == "component" else {}
        entity = ((read.kind(row["type"]).get("def") or {}).get("ifc") or {}
                  ).get("entity", "").upper() if what == "component" else ""
        made = getattr(read, what)(row, params) if what in into else \
            read.below(entity, row, params) if entity in (
                "IFCFOOTING", "IFCPILE") else read.steps(row, params) \
            if entity in ("IFCSTAIR", "IFCSTAIRFLIGHT") else \
            read.plate(row, params) if entity == "IFCSLAB" else \
            read.raised(row, params) if params else None
        if made is not None:
            if what == "component":       # no more told as left out
                one = {"IFCFOOTING": "Footing", "IFCPILE": "Pile", "IFCSTAIR":
                       "Stair", "IFCSTAIRFLIGHT": "StairFlight"}.get(
                           entity) or type(made).__name__
                what = {"Footing": "foundation", "Pile": "pile", "Slab":
                        "floor"}.get(one, one.lower())
                raised[f"Ifc{one}"] = raised.get(f"Ifc{one}", 0) + 1
            if what.startswith("stair"):
                steps += made
                on.add(row["level"])
                continue
            if what == "wall":
                walls[int(key)] = made
            if what == "floor":
                floors.append((made, _plain(names[row["level"]][0])))
            into[what].append(made)
            on.add(row["level"])
        elif what != "component":         # told by what they are in the IFC
            others[what] = others.get(what, 0) + 1
    out.levels = sorted((names[n] for n in on), key=lambda r: r[1])
    if read.unsaid:
        out.notes.append(tr("{n} pieces have no material the IFC tells: taken "
                            "as of concrete, or of steel where the section is "
                            "thin", n=read.unsaid))
    for what, n in sorted(others.items()):
        out.left.append(f"{n} × " + tr(KINDS.get(what, what)))
    if read.bits:
        raised["IfcBeam"] = raised.get("IfcBeam", 0) + read.bits
        out.notes.append(tr("{n} bits of beams under 30 cm, at their joints, "
                            "are left out", n=read.bits))
    for what, n in sorted({**(told.get("generic") or {}), **(
            told.get("skipped") or {})}.items()):
        if n := n - raised.get(what, 0):
            out.left.append(f"{n} × {what}")
    out.beams = _mended(out.beams, out.columns)
    for key, row in link.project["elements"].items():
        if row["category"] in ("door", "window", "wall_opening"):
            p = link.query("element_get", id=int(key))["params"]
            kind = read.kind(row["type"])
            wall = walls.get(p.get("host"))
            if wall is None:
                continue
            size = [next((float(kind[k]) for k in names_ if isinstance(
                kind.get(k), (int, float))), None) for names_ in (
                    ("width", "Largura", "Width"), (
                        "height", "Altura", "Height"))]
            if None in size:
                size = _leaf(kind)
            if size is None:
                out.notes.append(tr("an opening of a wall came without its "
                                    "size: look at it"))
                continue
            wall.holes.append((p["offset"], *size, p.get("sill_height") or p.get(
                "sill") or 0.0))
    was = {id(s): (s.thick, k) for s, k in floors}
    if n := _in_one(out.slabs):
        ribbed = 0
        for s in out.slabs:
            thick, storey = was[id(s)]
            row = (ribs or {}).get((storey, round(thick, 4), round(
                s.thick - thick, 4)))
            if row:
                s.ribs, ribbed = row, ribbed + 1
        if ribbed:
            out.notes.append(tr("{n} slabs with the ribs the file tells",
                                n=ribbed))
        if n > ribbed:
            out.notes.append(tr(
                "{n} slabs written in layers were made one, solid: give them "
                "their kind if they have joists", n=n - ribbed))
    if n := _with_piles(out.feet, piles):
        out.left.append(tr("{n} piles under no cap", n=n))
    bare = [f for f in out.feet if not f.piles]
    if caps[0] and bare and not caps[1]:
        out.feet = [f for f in out.feet if f.piles]
        out.left.append(tr("{n} pile caps whose piles the file has not",
                           n=len(bare)))
    elif caps[0] > len(out.feet) - len(bare):
        out.notes.append(tr(
            "{n} footings of the file are pile caps with no piles in it: look "
            "among the pads", n=caps[0] - len(out.feet) + len(bare)))
    odd = [f for f in out.feet if f.piles and _cap(f) is None]
    if odd:
        out.feet = [f for f in out.feet if not any(f is o for o in odd)]
        out.left.append(tr("{n} caps with their piles in no order the engine "
                           "has", n=len(odd)))
    if any(f.piles for f in out.feet):
        out.notes.append(tr("the kind of the piles is not in the file where "
                            "they came as drawn: they are taken as bored"))
    out.stairs, n = _stairs(steps, [lv[1] for lv in names.values()] + [
        s.top for s in out.slabs])
    if n:
        out.left.append(tr("{n} parts of stairs that make no stair", n=n))
    if guessed := sum(s.waist == WAIST for s in out.stairs):
        out.notes.append(tr("the slab of {n} stairs was taken 12 cm thick: "
                            "the file does not say it", n=guessed))
    return out


#: What an IFC has that is not made here, in words.
KINDS = {"wall": "walls that are not of concrete", "door": "doors", "window": "windows",
         "roof": "roofs", "stair": "stairs", "foundation": "foundations",
         "pile": "piles", "room": "rooms", "ceiling": "ceilings",
         "column": "columns of other materials or hollow",
         "beam": "beams of other materials, hollow or of changing depth",
         "floor": "floors that have no concrete",
         "railing": "railings", "grid": "grid lines"}


# ---- into the project --------------------------------------------------------------------

def _new_levels(scene, found: Found) -> Command | None:
    """The levels of ``found`` the document has not."""
    from core.group import new_uid
    there = levels.items_of(scene)
    link = getattr(scene, "bim", None)
    if link is not None and (scene.plugin_data or {}).get(
            levels.KEY) is link.lent_levels and not link.project["elements"]:
        there = []                        # those a new project came with
    more = [{"id": new_uid(), "name": name, "z": round(z, 4), "plan": True}
            for name, z in found.levels if not any(
                abs(lv["z"] - z) < .05 for lv in there)]
    if not more:
        return None
    return SetPluginDataCommand(levels.KEY, levels.payload(
        [*there, *more], levels.shown_in(scene)))


def _type(link, category: str, size, made: dict) -> int:
    """The type of the engine of a size, made once."""
    from core import presize
    key = (category, size)
    if key not in made:
        kinds = link.types(category)
        like = next((t for t in kinds if t["sort"] == "Concrete"), kinds[0])
        if not isinstance(size, Profile):
            made[key] = presize._sized(link, category, like["id"], tuple(
                round(float(v), 4) for v in size))
        else:
            made[key] = _of_profile(link, category, size, kinds, like)
    return made[key]


def _alike(got: dict, size: Profile) -> bool:
    """Whether a profile of the engine has the outline of ``size``."""
    ring = (got.get("outline") or {}).get("outer") or ()
    if len(ring) < 3 or not size.outline:
        return not size.outline
    a, b = (Polygon(np.array(r, float)[:, :2] - (np.min(r, 0)[:2] + np.max(
        r, 0)[:2]) / 2) for r in (ring, size.outline))
    return a.symmetric_difference(b).area < .01 * b.area


def _of_profile(link, category: str, size: Profile, kinds, like) -> int:
    known = {p["name"] for p in link.write("profiles_list")}
    # One of that name may be of another shape: its outline tells.
    for k in range(1, 1000):
        name = size.name if k == 1 else f"{size.name} ({k})"
        if name not in known or _alike(link.write(
                "profile_get", profile=name), size):
            break
    if name not in known:
        if size.series:
            link.run("profile_import", series=size.series,
                     designations=[name])
        else:
            pts = [tuple(map(float, p)) for p in size.outline]
            link.run("profile_create", name=name, material="steel"
                     if size.steel else "concrete", curves=[
                         {"kind": "line", "start": a, "end": b}
                         for a, b in zip(pts, [*pts[1:], pts[0]])])
    of = next((t for t in kinds if t["sort"] == (
        "Steel" if size.steel else "Concrete")), like)
    found = next((t["id"] for t in kinds if t["name"] == name and link.query(
        "type_get", type=t["id"])["params"].get("profile") == name), None)
    return found or link.run(
        "profile_type_create", profile=name, category=category, name=name,
        material=link.query("type_get", type=of["id"])["params"].get(
            "material"))["id"]


def _along(paths, b: Beam) -> bool:
    """Whether a beam lies all along those that there are, one or several in
    line."""
    if b.bulge:
        return any(min(math.dist(path[0], p) + math.dist(path[-1], q)
                       for p, q in ((b.a, b.b), (b.b, b.a))) < .10
                   for path in paths)
    line = LineString([b.a, b.b])
    way = np.subtract(b.b, b.a) / line.length
    beside = []
    for path in paths:
        d = np.subtract(path[-1][:2], path[0][:2])
        if abs(way[0] * d[1] - way[1] * d[0]) < .02 * np.hypot(*d):
            beside.append(LineString([p[:2] for p in path]).buffer(
                .05, cap_style="flat"))
    return bool(beside) and line.difference(unary_union(
        beside)).length < max(.02 * line.length, .05)


def _wall_type(link, thick: float) -> int:
    """The type of a wall of concrete that thick, made when missing."""
    like = None
    for t in link.types("wall"):
        layers = link.query("type_get", type=t["id"])["params"]["layers"]
        if len(layers) != 1 or material_of(layers[0]["material"]
                                           ) != "concrete":
            continue
        if abs(layers[0]["thickness"] - thick) < 1e-4:
            return t["id"]
        like = like or (t["id"], layers[0])
    if like is None:
        raise CommandRejected(tr("The project has no wall of concrete"))
    made = link.run("type_duplicate", type=like[0], name=tr(
        "Concrete wall {cm} cm", cm=localized(f"{100 * thick:g}")))["id"]
    link.run("type_set", type=made, params={"layers": [{
        **like[1], "thickness": thick}]})
    return made


def _put_foot(link, f: Foot, level: int, z: float) -> None:
    from core import form_code
    w, d, h = f.size
    if not f.piles:
        kind = link.run("footing_type_create", width=round(w, 3), length=round(
            d, 3), thickness=round(h, 3))["type"]
        link.run("footing_create", position=f.at, rotation=f.turn, type=kind,
                 level=level, top_offset=round(f.top - z, 4))
        return
    layout, n, rows, apart, edge, turn, across = _cap(f)
    size, long, into, kind, square = f.pile
    kind = kind if kind in dict(form_code.PILES) else "bored"
    sizes = {"diameter": size, "spacing": apart, "edge_distance": edge,
             "thickness": round(h, 3), "pile_length": long, "embedment": into}
    pile = form_code._named_type(
        link, "pile", f"{tr(dict(form_code.PILES)[kind])} "
        f"{'□' if square else 'Ø'}{form_code._cm(size)}", "pile_type_create",
        kind=kind, **{"side" if square else "diameter": size})
    wide = across and abs(across - apart) > .001
    cap = form_code._named_type(
        link, "foundation", form_code.foot_name("cap", sizes, layout, (
            n, rows), kind) + (f", {tr('rows')} {form_code._cm(across)}"
                               if wide else ""), "pile_cap_type_create", layout=layout,
        pile_type=pile, **({"count": n} if layout == "line" else {
            "count": n, "rows": rows, **({"row_spacing": across} if wide
                                         else {})} if layout == "grid"
            else {}), **{k: v for k, v in sizes.items() if k != "diameter"})
    at = np.mean(f.piles, axis=0)
    link.run("pile_cap_create", position=tuple(map(float, at)), rotation=turn,
             type=cap, level=level, top_offset=round(f.top - z, 4))


def put(scene, found: Found, columns: bool = True, beams: bool = True,
        slabs: bool = True, walls: bool = True, feet: bool = True,
        stairs: bool = True) -> Command:
    """The step that makes what was found. Its result: how many were made of
    each, and how many were there already."""
    from core import calc_loads, calc_read, drawing_masks, form_code
    from core.bim_link import BimCommand
    from core.calc_criteria import Criteria
    want = (found.columns if columns else [], found.beams if beams else [],
            found.slabs if slabs else [], found.walls if walls else [],
            found.feet if feet else [], found.stairs if stairs else [])
    if not any(want):
        raise CommandRejected(tr("There is nothing to create"))

    def work(link, scene_):
        there = calc_read.read(link, Criteria(), calc_loads.WALLS)
        rows = [(link.level_ids[lv["id"]], float(lv["z"]))
                for lv in levels.levels_of(scene)
                if lv["id"] in link.level_ids]
        if not rows:
            raise CommandRejected(tr("Create the levels first."))

        def level(z):
            return min(rows, key=lambda r: abs(r[1] - z))
        kinds: dict = {}
        done = dict.fromkeys(("columns", "beams", "slabs", "walls", "feet",
                              "stairs", "there"), 0)
        new: tuple = ([], [], [])         # a file may have a piece twice
        for c in want[0]:
            if any(math.dist(m.at, c.at) < .05 and min(m.z[1], c.z[1]) - max(
                    m.z[0], c.z[0]) > .30 for m in (*there.columns, *new[0])):
                done["there"] += 1
                continue
            at, z = level(c.z[0])
            n = link.run("column_create", position=c.at, level=at,
                         rotation=c.turn, height=c.z[1] - c.z[0],
                         type=_type(link, "column", c.size, kinds))["id"]
            top = level(c.z[1])
            params = {"base_offset": round(c.z[0] - z, 4)}
            # Its top is with the level it goes up to.
            if top[0] != at and abs(top[1] - c.z[1]) < .60:
                params["top"] = {"Level": {"level": top[0], "offset": round(
                    c.z[1] - top[1], 4)}}
            else:
                params["top"] = "Unconnected"
            link.run("element_set", id=n, params=params)
            done["columns"] += 1
            new[0].append(c)
        for b in want[1]:
            if _along([path for path, z in (
                    *((m.path, m.z) for m in there.beams),
                    *(((m.a, m.b), m.z) for m in new[1]))
                    if abs(max(z) - max(b.z)) < .05], b):
                done["there"] += 1
                continue
            at, z = level(b.z[0])
            link.run("beam_create", start=b.a, end=b.b, level=at,
                     top_offset=round(b.z[0] - z, 4), end_offset=round(
                         b.z[1] - z, 4) if abs(b.z[1] - b.z[0]) > 1e-3
                     else None, bulge=b.bulge or None,
                     type=_type(link, "beam", b.size, kinds))
            done["beams"] += 1
            new[1].append(b)
        for p in want[2]:
            shape = Polygon(p.ring)
            # What is laid on it may be in the file with it.
            if any(-.02 < p.top - top < .06 and over.intersection(shape).area
                   > .95 * shape.area for over, top in (
                       *((Polygon(m.outline.exterior), m.top)
                         for m in there.slabs),
                       *((Polygon(m.ring), m.top) for m in new[2]))):
                done["there"] += 1
                continue
            at, z = level(p.top)
            key = "floor", p.thick, p.ribs
            if key not in kinds:
                kinds[key] = form_code.slab_type(link, p.ribs[0], {
                    **form_code.SLABS[p.ribs[0]].sizes, **dict(p.ribs[1])}) \
                    if p.ribs else form_code.slab_type(link, "solid", {
                        "thickness": round(p.thick, 4)})
            made = link.run("floor_create", boundary=p.ring, openings=p.holes,
                            level=at, offset=round(p.top - z, 4),
                            structural=True, type=kinds[key])["id"]
            if max(map(abs, p.slope)) > 1e-4:
                link.run("element_set", id=made, params={"slope": list(
                    p.slope)})
            done["slabs"] += 1
            new[2].append(p)
        rest = {"wall": [], "foundation": [], "stair": []}
        heights = dict(rows)
        for n, row in link.project["elements"].items():
            if row["category"] in rest and link.id_of(int(n)) in link.shown:
                own = link.query("element_get", id=int(n))["params"]
                rest[row["category"]].append((own, row))
        for w in want[3]:
            line = LineString([w.a, w.b])
            if any(max(line.distance(Point(q)) for q in (
                    o["start"], o["end"])) < .05 and abs(math.dist(
                        o["start"], o["end"]) - line.length) < .05
                   and abs(o["base_offset"] + heights[r["level"]] - w.z[0])
                   < .05 for o, r in rest["wall"]):
                done["there"] += 1
                continue
            at, z = level(w.z[0])
            made = link.run(
                "wall_create", level=at, start=w.a, end=w.b, height=round(
                    w.z[1] - w.z[0], 4), base_offset=round(w.z[0] - z, 4),
                bulge=w.bulge or None, structural=True,
                type=_wall_type(link, w.thick))["id"]
            for far, wide, high, sill in w.holes:
                link.run("wall_opening_create", wall=made, offset=round(
                    far, 4), width=round(wide, 4), height=round(high, 4),
                    sill=round(sill, 4))
            done["walls"] += 1
        for f in want[4]:
            if any(math.dist((o["shape"].get("Pad") or {"position": (
                    1e9, 0)})["position"], f.at) < .20
                   for o, _r in rest["foundation"]):
                done["there"] += 1
                continue
            _put_foot(link, f, *level(f.top))
            done["feet"] += 1
        for t in want[5]:
            at, z = level(t.z[0])
            if any(math.dist(o["start"], t.at) < .20 and r["level"] == at
                   for o, r in rest["stair"]):
                done["there"] += 1
                continue
            from core.bim_place import concrete_stair_type
            more = {} if t.shape == "straight" else {
                "turn": t.turn, "split": t.split, "landing": t.landing}
            if t.shape == "u_shaped":
                more["gap"] = t.gap
            top = level(t.z[1])
            made = link.run(
                "stair_create", start=t.at, direction=t.way, level=at,
                **({"top_level": top[0]} if top[0] != at and abs(
                    top[1] - t.z[1]) < .25 else {"height": round(
                        t.z[1] - t.z[0], 4)}), shape=t.shape,
                risers=t.risers, tread=t.tread, type=concrete_stair_type(
                    link, scene_, t.width, t.waist), **more)["id"]
            if abs(t.z[0] - z) > .005:
                link.run("element_set", id=made, params={
                    "base_offset": round(t.z[0] - z, 4)})
            done["stairs"] += 1
        return done
    step = BimCommand(work)
    first = [s for s in (_new_levels(scene, found),) if s is not None]
    if found.off and not drawing_masks.survey(scene):
        # The next file of the same work goes by it.
        first.append(SetPluginDataCommand(drawing_masks.SURVEY,
                                          list(found.off)))
    if not first:
        return step
    both = CompoundCommand([*first, step])
    both.told = step
    return both


def told(command) -> dict:
    """What a step of :func:`put` made."""
    return getattr(command, "told", command).result or {}
