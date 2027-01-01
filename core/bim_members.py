# SPDX-License-Identifier: GPL-3.0-or-later
"""The pieces of the structure as the checks of the code and the design read
them out of the BIM engine: which are of concrete, their section, where they
stand and what carries them. In metres; numbers are the engine's.

A piece whose form the rules here were not written for keeps ``why``: its
detailing is told as not verified, never as right."""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from functools import cached_property

import numpy as np

from core.i18n import tr

#: The groups of the criteria by the category of the engine.
GROUP = {"column": "column", "beam": "beam", "floor": "slab",
         "foundation": "foundation", "wall": "column", "pile": "pile"}


@dataclass(frozen=True)
class Member:
    id: int
    #: ``column``, ``beam``, ``slab``, ``raft`` (a slab on the ground),
    #: ``foundation``, ``pile`` or ``wall``.
    kind: str
    #: The group of :mod:`core.calc_criteria` it takes its criteria from.
    group: str
    name: str
    #: Why its detailing is not verified ("" when it is).
    why: str = ""
    #: What it is within its kind: a foundation's ``Pad``, ``Strip``,
    #: ``Slab`` or ``PileCap``.
    sort: str = ""


@dataclass(frozen=True)
class Column(Member):
    at: np.ndarray = None
    #: The turn of its section in plan, radians.
    turn: float = 0.0
    #: Width (its own x) and depth; a round one's diameter twice.
    size: tuple = (0.0, 0.0)
    round: bool = False
    z: tuple = (0.0, 0.0)

    @property
    def area(self) -> float:
        w, d = self.size
        return math.pi * w * w / 4 if self.round else w * d

    @property
    def height(self) -> float:
        return self.z[1] - self.z[0]

    def local(self, points) -> np.ndarray:
        """``points`` (model) along its width, its depth and up from its
        base."""
        out = np.array(points, dtype=float).reshape(-1, 3) - (
            *self.at, self.z[0])
        c, s = math.cos(self.turn), math.sin(self.turn)
        return np.stack([out[:, 0] * c + out[:, 1] * s,
                         out[:, 1] * c - out[:, 0] * s, out[:, 2]], 1)

    def model(self, points) -> np.ndarray:
        """Where ``points`` along its width, its depth and up from its base
        are in the model."""
        x, y, z = np.array(points, dtype=float).reshape(-1, 3).T
        c, s = math.cos(self.turn), math.sin(self.turn)
        return np.stack([self.at[0] + x * c - y * s, self.at[1] + x * s
                         + y * c, self.z[0] + z], 1)

    def plan(self) -> np.ndarray:
        """Its outline in plan (a round one's box)."""
        w, d = self.size[0] / 2, self.size[1] / 2
        c, s = math.cos(self.turn), math.sin(self.turn)
        return np.array([(self.at[0] + x * c - y * s,
                          self.at[1] + x * s + y * c)
                         for x, y in ((-w, -d), (w, -d), (w, d), (-w, d))])


@dataclass(frozen=True)
class Support:
    """What holds a beam: ``near`` and ``far`` are its faces along the beam's
    axis, the one on the side of the span first; ``next`` the beams that
    carry on in line beyond it. ``outline`` is its plan in the beam's own
    coordinates."""

    id: int
    near: float
    far: float
    next: tuple = ()
    #: ``column``, ``beam``, ``foundation``, ``wall`` (of blocks too), or
    #: ``other``: a column that is not of concrete.
    kind: str = "column"
    outline: tuple = ()
    #: Whether the engine runs the bars of the beam into it by itself.
    takes: bool = True

    def faces(self, v: float) -> tuple[float, float, bool]:
        """Its faces on the line ``v`` to the left of the axis, and whether
        that line goes through it: one that goes by has those of the whole
        of it."""
        cut = _crossed(np.array(self.outline), (0.0, v), (1.0, 0.0)) \
            if self.outline else None
        if cut is None or cut[1] - cut[0] < 1e-6:
            if self.outline:
                u = [p[0] for p in self.outline]
                cut = (min(u), max(u))
            else:
                return self.near, self.far, True
            inside = False
        else:
            inside = True
        return (*(cut if self.far >= self.near else cut[::-1]), inside)

    def beside(self, u: float, v: float) -> float:
        """How much of it there is from the point ``(u, v)`` inside it to
        its nearest side across the beam."""
        cut = _crossed(np.array(self.outline), (u, 0.0), (0.0, 1.0)) \
            if self.outline else None
        return min(cut[1] - v, v - cut[0]) if cut else 0.0


@dataclass(frozen=True)
class Span:
    """A clear span of a beam, from ``start`` to ``end``, with what holds
    each end of it (None: nothing found)."""

    start: float
    end: float
    supports: tuple

    @property
    def clear(self) -> float:
        return self.end - self.start


@dataclass(frozen=True)
class Beam(Member):
    #: The start of its axis at the bottom of the section, and its way.
    at: np.ndarray = None
    along: np.ndarray = None
    length: float = 0.0
    width: float = 0.0
    height: float = 0.0
    #: At the start and at the end; None for an end nothing carries.
    supports: tuple = (None, None)
    #: Those it goes over between its ends, from the start on: ``near`` is
    #: the face towards the start.
    inner: tuple = ()
    #: Whether another beam goes on in line from an end nothing carries.
    meets: tuple = (False, False)
    #: The beams it crosses, both going on: which one carries the other is
    #: not told by how they are drawn.
    crossed: tuple = ()
    #: How much it climbs on a metre in plan.
    rise: float = 0.0
    #: The ledge at its bottom (:class:`core.ledge.Shape`): ``width`` is that
    #: of the web, and ``aside`` how far its middle is to the left of the
    #: line the whole goes along.
    ledge: object = None
    aside: float = 0.0

    @property
    def long(self) -> float:
        """Its length along its slope; ``length`` is in plan."""
        return self.length * math.hypot(1.0, self.rise)

    def local(self, points) -> np.ndarray:
        """``points`` (model) along the axis, to its left and up from the
        bottom: of one that slopes, along its slope and square to it."""
        out = np.array(points, dtype=float).reshape(-1, 3) - self.at
        a, b = self.along
        u, z = out[:, 0] * a + out[:, 1] * b, out[:, 2]
        if self.rise:
            size = math.hypot(1.0, self.rise)
            u, z = (u + z * self.rise) / size, (z - u * self.rise) / size
        return np.stack([u, out[:, 1] * a - out[:, 0] * b, z], 1)

    def model(self, points) -> np.ndarray:
        """Where points of :meth:`local` are in the model."""
        u, v, z = np.array(points, dtype=float).reshape(-1, 3).T
        if self.rise:
            size = math.hypot(1.0, self.rise)
            u, z = (u - z * self.rise) / size, (z + u * self.rise) / size
        a, b = self.along
        return np.stack([self.at[0] + u * a - v * b, self.at[1] + u * b
                         + v * a, self.at[2] + z], 1)

    def plan_of(self, u: float, z: float) -> float:
        """How far along in plan, from its start, a point of :meth:`local`
        is: what the engine places bars by."""
        return (u - z * self.rise) / math.hypot(1.0, self.rise)

    @property
    def clear(self) -> tuple:
        """Where its span begins and ends, between the faces of its
        supports."""
        first, last = self.supports
        return (first.near if first else 0.0,
                last.near if last else self.long)

    @property
    def spans(self) -> list[Span]:
        first, last = self.clear
        out, at, held = [], first, self.supports[0]
        for s in self.inner:
            out.append(Span(at, s.near, (held, s)))
            at, held = s.far, replace(s, near=s.far, far=s.near)
        return [*out, Span(at, last, (held, self.supports[1]))]

    def plan(self) -> np.ndarray:
        a, b = self.along
        x, y, w = self.at[0], self.at[1], self.width / 2
        return np.array([(x + a * u - b * v, y + b * u + a * v)
                         for u, v in ((0, -w), (self.length, -w),
                                      (self.length, w), (0, w))])


@dataclass(frozen=True)
class Slab(Member):
    boundary: np.ndarray = None
    #: The bottom and the top of its concrete.
    z: tuple = (0.0, 0.0)
    #: Whether something is laid over its concrete.
    covered: bool = False
    #: The outlines of its openings.
    holes: tuple = ()
    #: Of one on a steel deck, its system as the engine has it, and the axes
    #: of its ribs in plan, each ``(x, y, x, y)``.
    deck: dict | None = None
    ribs: tuple = ()

    @property
    def thickness(self) -> float:
        return self.z[1] - self.z[0]


class _Places:
    """Pieces found by where they stand in plan."""

    def __init__(self, pieces) -> None:
        self.pieces = list(pieces)
        plans = [np.asarray(m.plan()) for m in self.pieces]
        self.low, self.high = (np.array([f(p, 0) for p in plans]).reshape(
            -1, 2) for f in (np.min, np.max))

    def near(self, point, reach: float) -> list:
        """Those whose box is within ``reach`` of ``point``."""
        there = ((self.low - reach <= point) & (point <= self.high + reach)
                 ).all(1)
        return [self.pieces[k] for k in np.flatnonzero(there)]


@dataclass(frozen=True)
class Members:
    all: dict = field(default_factory=dict)

    def of(self, kind: str) -> list:
        return [m for m in self.all.values() if m.kind == kind]

    @cached_property
    def columns(self) -> _Places:
        return _Places(self.of("column"))

    @cached_property
    def carried(self) -> dict:
        """The beams each beam carries, by their numbers."""
        out: dict = {}
        for m in self.of("beam"):
            for s in (*m.supports, *m.inner):
                if s and s.kind == "beam":
                    out.setdefault(s.id, []).append(m.id)
        return out

    def under(self, m: "Column") -> list:
        """The columns ``m`` stands on."""
        return [o for o in self.columns.near(m.at, max(m.size))
                if stands_on(m, o)]

    def over(self, m: "Column") -> list:
        """The columns that stand on ``m``."""
        return [o for o in self.columns.near(m.at, max(m.size))
                if stands_on(o, m)]


def stands_on(high: "Column", low: "Column") -> bool:
    """Whether the column ``high`` stands on ``low``, as the engine has it."""
    return (high.id != low.id and abs(low.z[1] - high.z[0]) <= .05
            and math.hypot(*(high.at - low.at)) <= max(low.size) / 2 + 1e-9)


def _crossed(outline: np.ndarray, at, along) -> tuple | None:
    """Where the line from ``at`` along ``along`` enters and leaves the
    ``outline`` (convex, in plan)."""
    out = []
    for p, q in zip(outline, np.roll(outline, -1, 0)):
        way, gap = q - p, p - np.asarray(at)
        den = along[0] * way[1] - along[1] * way[0]
        if abs(den) < 1e-12:
            continue
        t = (gap[0] * way[1] - gap[1] * way[0]) / den
        u = (gap[0] * along[1] - gap[1] * along[0]) / den
        if -1e-9 <= u <= 1 + 1e-9:
            out.append(t)
    return (min(out), max(out)) if len(out) > 1 else None


def deck_ribs(shown, turn: float, system: dict) -> tuple:
    """The axes of the ribs of a steel deck, each ``(x, y, x, y)``, where the
    engine has them: between the edges of the model under them. None when the
    ribs are as wide as what is between them, and cannot be told apart."""
    a = math.radians(turn)
    u, v = np.array((math.cos(a), math.sin(a))), np.array((-math.sin(a),
                                                           math.cos(a)))
    ends = np.array([(e.v0.position.toTuple(), e.v1.position.toTuple())
                     for e in shown.group.mesh.edges], float)
    rib, room = system["rib"], system["spacing"] - system["rib"]
    if not len(ends) or abs(rib - room) < .004:
        return ()
    on = np.abs(ends[:, :, 2] - ends[:, :, 2].min()).max(1) < 1e-4
    across, along = ends[on][:, :, :2] @ v, ends[on][:, :, :2] @ u
    long = (np.abs(np.ptp(across, 1)) < 1e-3) & (np.ptp(along, 1) > .30)
    at = np.unique(np.round(across[long][:, 0], 3))
    out = []
    for p, q in zip(at, at[1:]):
        if abs(q - p - rib) < .004:
            here = along[long][np.abs(across[long][:, 0] - p) < .002]
            y = (p + q) / 2
            out.append(tuple(map(float, (*(u * here.min() + v * y),
                                         *(u * here.max() + v * y)))))
    return tuple(out)


class _Reader:
    def __init__(self, link) -> None:
        self.link = link
        self.levels = {lv["id"]: lv["z"] for lv in link.project["levels"]}
        self.types = {t["id"]: t for t in link.project["types"]}
        self._params: dict = {}
        self._concrete: dict = {}

    def type_params(self, kind: int) -> dict:
        if kind not in self._params:
            self._params[kind] = self.link.query("type_get", type=kind)[
                "params"]
        return self._params[kind]

    def concrete(self, material: str | None) -> bool:
        """Whether a material of the project is a concrete."""
        if material not in self._concrete:
            self._concrete[material] = bool(material) and self.link.query(
                "material_get", material=material)["identity"][
                    "class"] == "Concrete"
        return self._concrete[material]

    def member(self, n: int, row: dict) -> Member | None:
        """The piece ``n``; None for what is not of concrete."""
        kind = row["category"]
        params = self.type_params(row["type"])
        structure = [k for k, lay in enumerate(params.get("layers") or ())
                     if lay.get("function", "Structure") == "Structure"
                     and self.concrete(lay["material"])]
        if kind in ("floor", "wall"):
            if not structure:
                return None
        elif self.types[row["type"]]["sort"] != "Concrete" and (
                kind in ("column", "beam") or not self.concrete(
                    params.get("material"))):
            return None
        named = {"id": n, "group": GROUP[kind], "name":
                 f"{row['mark'] or self.types[row['type']]['name']} [{n}]",
                 "sort": self.types[row["type"]]["sort"] or ""}
        known = self.link.query("element_get", id=n)["params"]
        z = self.levels[row["level"]]
        if kind == "column":
            return self.column(named, params, known, z)
        if kind == "beam":
            return self.beam(named, params, known, z)
        if kind == "floor":
            layers = params["layers"]
            top = z + known["height_offset"] - sum(
                lay["thickness"] for lay in layers[:structure[0]])
            thick = sum(layers[k]["thickness"] for k in structure)
            system = params.get("system") or {}
            deck = {}
            if system.get("kind") == "SteelDeck":
                turn = next((r["span"] for r in self.link.query("slab_list")[
                    "slabs"] if r["id"] == n), 0.0)
                shown = self.link.shown.get(self.link.id_of(n))
                deck = {"deck": system, "ribs": deck_ribs(
                    shown, turn, system) if shown is not None else ()}
            return Slab(kind="slab", boundary=np.array(known["boundary"]),
                        z=(top - thick, top), covered=structure[0] > 0,
                        holes=tuple(np.array(h) for h in (
                            *known.get("openings", ()),
                            *known.get("cuts", ()))),
                        why=tr("a slab with joists, ribs or panels")
                        if params.get("system") else
                        tr("a sloping slab") if known.get("slope")
                        else "", **deck, **named)
        if kind == "foundation" and "Slab" in known["shape"]:
            top = z + known["top_offset"]
            return Slab(kind="raft", boundary=np.array(
                known["shape"]["Slab"]["boundary"]),
                z=(top - params["thickness"], top), **named)
        return Member(kind=kind, why=tr("its detailing comes with the "
                                        "design of this kind of piece"),
                      **named)

    def column(self, named, params, known, z) -> Column | None:
        if not known.get("structural", True):
            return None
        section = params["section"]
        (shape, size), = section.items()
        why = "" if shape in ("Rectangular", "Round") else tr(
            "its section is neither a rectangle nor a circle")
        if params.get("profile_id") or params.get("shape", "Solid") != "Solid":
            why = tr("its section is neither a rectangle nor a circle")
        box = ((size["width"], size["depth"]) if "width" in size
               else (size["diameter"],) * 2)
        base = z + known["base_offset"]
        top = known["top"]
        top = (self.levels[top["Level"]["level"]] + top["Level"]["offset"]
               if isinstance(top, dict) else base + known["height"])
        return Column(kind="column", at=np.array(known["position"]),
                      turn=math.radians(known["rotation_deg"]), size=box,
                      round=shape == "Round", z=(base, top), why=why,
                      **named)

    def beam(self, named, params, known, z) -> Beam:
        a, b = np.array(known["start"]), np.array(known["end"])
        length = float(np.hypot(*(b - a)))
        along = (b - a) / (length or 1.0)
        w, h = params["width"], params["height"]
        why = ""
        if params.get("shape", "Solid") != "Solid" or params.get("profile"):
            why = tr("its section is not a rectangle")
            if isinstance(params.get("profile"), str) and params.get(
                    "shape", "Solid") == "Solid":
                why = ""                     # the name of a plain one
        if known.get("bulge"):
            why = tr("a curved beam")
        elif known.get("depths"):
            why = tr("a beam that changes of depth")
        side = {"Left": -1, "Right": 1}.get(known.get("lateral"), 0) * w / 2
        shape, aside = None, 0.0
        if isinstance(params.get("profile"), str) and not why \
                and not params.get("profile_mirror") \
                and not params.get("profile_rotation_deg"):
            from core import ledge
            got = ledge.read(self.link.query("profile_get",
                                             profile=params["profile"]))
            if got is not None:
                w, shape, aside = got
                side += aside
        up = {"Top": -h, "Bottom": 0.0}.get(known.get("vertical"), -h / 2)
        end = known.get("end_offset")
        rise = (end - known["top_offset"]) / (length or 1.0) \
            if end is not None else 0.0
        if abs(rise) < 1e-6:
            rise = 0.0
        up *= math.hypot(1.0, rise)
        at = a + side * np.array((-along[1], along[0]))
        return Beam(kind="beam", at=np.array(
            (*at, z + known["top_offset"] + up)), along=along,
            length=length, width=w, height=h, rise=rise, why=why,
            ledge=shape, aside=aside, **named)


@dataclass(frozen=True)
class _Rest:
    """A foundation or a wall a beam may rest on: its plan and its height."""

    id: int
    kind: str
    outline: np.ndarray
    z: tuple
    takes: bool = False

    def plan(self) -> np.ndarray:
        return self.outline


def _rests(link, found: dict, there) -> list[_Rest]:
    """The foundations, the walls and the columns of other materials of
    ``there`` (the numbers of what shows), as the model shows them."""
    import shapely
    rows, out = link.project["elements"], []
    for n in there:
        m, kind = found.get(n), rows[str(n)]["category"]
        if kind not in ("foundation", "wall", "column") or isinstance(
                m, (Column, Slab)):
            continue
        shown = link.shown[link.id_of(n)]
        if len(shown.points) < 4:
            continue
        hull = shapely.convex_hull(shapely.MultiPoint(shown.points[:, :2]))
        if hull.geom_type == "Polygon":
            out.append(_Rest(
                n, "other" if kind == "column" else kind,
                np.array(hull.exterior.coords)[:-1], (
                    float(shown.points[:, 2].min()),
                    float(shown.points[:, 2].max())),
                m is not None and m.sort == "PileCap"))
    return out


def read(link) -> Members:
    """Every piece of concrete of the project that the model shows in its
    phase and its option; those only hidden by hand are there too."""
    reader = _Reader(link)
    found, there = {}, []
    away = link.put_away
    for n, row in link.project["elements"].items():
        i = link.id_of(int(n))
        if row["category"] not in GROUP or i in away \
                or i not in link.shown or (
                    row["razed"] is not None and link.phase[0] is None):
            continue
        there.append(int(n))
        member = reader.member(int(n), row)
        if member is not None:
            found[member.id] = member
    beams = [m for m in found.values() if m.kind == "beam"
             and m.length > 1e-6]
    if beams:
        places = _Places([m for m in found.values() if m.kind == "column"]
                         + beams + _rests(link, found, there))
        for beam in beams:
            found[beam.id] = _held(beam, places)
    return Members(found)


#: How far past the end of a beam its support may begin, and how near its
#: bottom the top of one it rests on may stand.
_REACH, _TOUCH = 0.05, 0.02
#: What the engine cuts a beam at, the first of them.
_ORDER = ("column", "other", "foundation", "beam", "wall")


def _held(beam: Beam, places: _Places) -> Beam:
    """``beam`` with what carries its ends, and what it goes over."""
    def level(m, u: float) -> bool:
        """Whether ``m`` stands as high as the beam does at ``u``."""
        low = beam.at[2] + beam.rise * u
        there = m.at[2] + m.rise * _flat(m, [(
            *(beam.at[:2] + beam.along * u), 0.0)])[0, 0] \
            if m.kind == "beam" else 0.0
        base, top = m.z if hasattr(m, "z") else (there, there + m.height)
        return base < low + beam.height - 1e-6 and top > low - _TOUCH

    def support(m, u: float, end: int):
        """``m`` at the end (0 or 1) of the beam at ``u``."""
        outline = _outline(beam, m)
        cut = _crossed(outline, (0.0, 0.0), (1.0, 0.0))
        if cut is None or not cut[0] - _REACH <= u <= cut[1] + _REACH:
            return None
        near, far = cut if end else cut[::-1]
        return Support(m.id, float(near), float(far), kind=m.kind,
                       outline=tuple(map(tuple, outline.round(5).tolist())),
                       takes=getattr(m, "takes", True))
    ends, meets = [], []
    for end, u in enumerate((0.0, beam.length)):
        there = beam.at[:2] + beam.along * u
        best = None
        for m in places.near(there, _REACH):
            if m.id == beam.id or not level(m, u) or (
                    m.kind == "beam" and not _runs_on(m, beam, u)):
                continue
            if best is None or _ORDER.index(m.kind) < _ORDER.index(
                    best.kind):
                best = support(m, u, end) or best
        if best is not None:
            deep = abs(best.far - best.near)
            best = replace(best, next=tuple(
                o.id for o in places.near(there, deep + _REACH)
                if o.kind == "beam" and o.id != beam.id
                and _in_line(beam, o, u, deep)))
        ends.append(best)
        meets.append(best is None and any(
            o.kind == "beam" and o.id != beam.id
            and _in_line(beam, o, u, 0.0)
            for o in places.near(there, _REACH)))
    taken = {s.id for s in ends if s}
    # Columns and what it rests on in between; a beam it crosses may as well
    # be carried by it, and only the design says which.
    inner, crossed = [], []
    middle = beam.at[:2] + beam.along * beam.length / 2
    for m in places.near(middle, beam.length / 2 + _REACH):
        if m.id == beam.id or m.id in taken:
            continue
        outline = _outline(beam, m)
        cut = _crossed(outline, (0.0, 0.0), (1.0, 0.0))
        if cut is None or cut[0] < _REACH or cut[1] > beam.length - _REACH \
                or cut[1] - cut[0] > beam.length / 2 \
                or not level(m, (cut[0] + cut[1]) / 2):
            continue
        if m.kind == "beam":
            if _runs_on(m, beam, (cut[0] + cut[1]) / 2):
                crossed.append(m)
            continue
        s = Support(m.id, float(cut[0]), float(cut[1]), kind=m.kind,
                    outline=tuple(map(tuple, outline.round(5).tolist())),
                    takes=getattr(m, "takes", True))
        inner.append(s)
    inner.sort(key=lambda s: s.near)
    apart: list = []
    for s in inner:                       # a wall over its own footing
        if not apart or s.near > apart[-1].far + _REACH:
            apart.append(s)
    if beam.rise:
        ends = [s and _climbing(s, beam.rise) for s in ends]
        apart = [_climbing(s, beam.rise) for s in apart]
    return replace(beam, supports=tuple(ends), inner=tuple(apart),
                   meets=tuple(meets), crossed=tuple(
                       m.id for m in crossed if not any(
                           s.near - _REACH <= u <= s.far + _REACH
                           for s in apart for u in [float(np.mean(_crossed(
                               _outline(beam, m), (0.0, 0.0), (1.0, 0.0))))]
                       )))


def _climbing(s: Support, rise: float) -> Support:
    """What holds a beam that slopes, along its slope."""
    size = math.hypot(1.0, rise)
    return replace(s, near=s.near * size, far=s.far * size, outline=tuple(
        (u * size, v) for u, v in s.outline))


def _flat(beam: Beam, points) -> np.ndarray:
    """``points`` along a beam and to its left, in plan."""
    out = np.array(points, dtype=float).reshape(-1, 3)[:, :2] - beam.at[:2]
    a, b = beam.along
    return np.stack([out[:, 0] * a + out[:, 1] * b,
                     out[:, 1] * a - out[:, 0] * b], 1)


def _outline(beam: Beam, m) -> np.ndarray:
    """The plan of ``m`` along ``beam`` and to its left."""
    plan = m.plan()
    if m.kind == "column" and m.round:
        turn = np.arange(64) * math.tau / 64
        plan = m.at + m.size[0] / 2 * np.stack([np.cos(turn),
                                                np.sin(turn)], 1)
    return _flat(beam, np.column_stack([plan, np.zeros(len(plan))]))


def _runs_on(main: Beam, beam: Beam, u: float) -> bool:
    """Whether ``main`` runs on both ways past the end of ``beam`` at
    ``u``."""
    t, v = _flat(main, [(*(beam.at[:2] + beam.along * u), 0.0)])[0]
    half = main.width / 2
    return half < t < main.length - half and abs(v) <= half + .02 and abs(
        float(main.along @ beam.along)) < .985


def _in_line(beam: Beam, other: Beam, u: float, deep: float) -> bool:
    """Whether ``other`` carries on from the end of ``beam`` at ``u``."""
    if abs(float(beam.along @ other.along)) < .985:
        return False
    low = beam.at[2] + beam.rise * u
    there = other.at[2] + other.rise * _flat(other, [(
        *(beam.at[:2] + beam.along * u), 0.0)])[0, 0]
    if there > low + beam.height or low > there + other.height:
        return False
    ends = _flat(beam, [(*(other.at[:2] + other.along * t), 0.0)
                       for t in (0.0, other.length)])
    near, away = sorted(ends[:, 0], key=lambda t: abs(t - u))
    past = away - u
    return (abs(near - u) <= deep / 2 + _REACH
            and past * (1 if u else -1) > deep
            and abs(ends[:, 1]).max() <= beam.width)
