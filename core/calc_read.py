# SPDX-License-Identifier: GPL-3.0-or-later
"""The project as the analysis reads it out of the BIM engine: the structure,
of concrete and of steel, and what lies on it (walls, rooms, roofs). Plain
places and sizes, in metres and kN; numbers are the engine's. What it becomes
is in :mod:`core.calc_model`."""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon

from core import nbr6118 as code
from core import nbr6120
from core.i18n import tr

#: Steel, kN/m² (NBR 8800:2024, 4.5.2.9).
STEEL_E, STEEL_G = 200e6, 77e6


@dataclass
class Section:
    """What a bar is made of: ``i`` about the axis across its height, ``w``
    about the other; the shear areas go the same way."""

    e: float
    g: float
    a: float
    i: float
    w: float
    j: float
    shear: tuple
    #: kN/m.
    weight: float
    #: Width and height.
    size: tuple
    steel: bool = False
    round: bool = False
    #: Of its concrete, MPa.
    fck: float = 0.0


@dataclass
class ColumnPiece:
    id: int
    at: tuple
    turn: float
    z: tuple
    section: Section
    round: bool = False
    pinned: bool = False
    mark: str = ""

    def outline(self, more: float = 0.0) -> Polygon:
        w, d = (s / 2 + more for s in self.section.size)
        c, s = math.cos(self.turn), math.sin(self.turn)
        return Polygon([(self.at[0] + x * c - y * s, self.at[1] + x * s
                         + y * c) for x, y in ((-w, -d), (w, -d), (w, d),
                                               (-w, d))])


@dataclass
class BeamPiece:
    id: int
    #: Its axis in plan (an arc in straight stretches), and its top at the
    #: start and at the end.
    path: list
    z: tuple
    section: Section
    mark: str = ""

    @property
    def flat(self) -> bool:
        return abs(self.z[1] - self.z[0]) < 1e-3

    @property
    def low(self) -> float:
        return min(self.z) - self.section.size[1]


@dataclass
class SlabPiece:
    id: int
    outline: Polygon
    #: Of its concrete; at the first corner when it slopes.
    top: float
    thickness: float
    #: How much it climbs along x and along y.
    slope: tuple
    #: Its own weight, kN/m².
    weight: float
    concrete: object
    #: The engine's system, None when it is solid; and which way it runs,
    #: degrees.
    system: dict | None = None
    span: float = 0.0
    mark: str = ""
    #: What the layers over and under its concrete weigh, kN/m².
    laid: float = 0.0
    #: The holes too small for the analysis, which punching looks at.
    small: tuple = ()

    @property
    def one_way(self) -> bool:
        return self.system is not None and not self.system.get("both") \
            and self.system["kind"] != "Waffle"

    def z(self, x: float, y: float) -> float:
        x0, y0 = self.outline.exterior.coords[0][:2]
        return self.top + self.slope[0] * (x - x0) + self.slope[1] * (y - y0)


@dataclass
class WallPiece:
    id: int
    path: list
    #: Where it stands and its height.
    z: float
    height: float
    #: kN on a metre of it; None, and why, when it is not known.
    load: float | None
    why: str = ""
    type: int = 0


@dataclass
class ShellPiece:
    """A concrete wall: its axis in plan, where it stands and ends."""

    id: int
    path: list
    z: tuple
    thickness: float
    concrete: object
    #: ``(middle along it, width, bottom, top)``, these from its base.
    holes: list = field(default_factory=list)
    mark: str = ""


@dataclass
class RoomPiece:
    id: int
    name: str
    outline: Polygon
    z: float


@dataclass
class RoofPiece:
    id: int
    name: str
    outline: Polygon
    z: float
    slope: float
    #: ``Flat``, ``Shed``, ``Gable`` or ``Hip``; and which way it climbs or
    #: its ridge runs, degrees.
    shape: str = "Flat"
    turn: float = 0.0


@dataclass
class GroundPiece:
    """What stands in or on the ground: its plan, its top and its bottom, and
    the engine's sort (``Pad``, ``Strip``…)."""

    id: int
    outline: Polygon
    top: float
    low: float
    sort: str


@dataclass
class CoverPiece:
    """A floor that only weighs on the slab under it."""

    id: int
    outline: Polygon
    z: float
    #: kN/m².
    weight: float


@dataclass
class Read:
    columns: list = field(default_factory=list)
    beams: list = field(default_factory=list)
    slabs: list = field(default_factory=list)
    walls: list = field(default_factory=list)
    #: The walls of concrete, and the stairs of it cast in place.
    shells: list = field(default_factory=list)
    stairs: list = field(default_factory=list)
    rooms: list = field(default_factory=list)
    roofs: list = field(default_factory=list)
    ground: list = field(default_factory=list)
    covers: list = field(default_factory=list)
    #: What weighs and is not read, by its category: numbers.
    aside: dict = field(default_factory=dict)
    #: What the analysis does not take: number and why.
    left: list = field(default_factory=list)


def torsion(b: float, h: float) -> float:
    """The torsion constant of a rectangle (Roark)."""
    b, h = min(b, h), max(b, h)
    return h * b ** 3 * (1 / 3 - .21 * b / h * (1 - b ** 4 / (12 * h ** 4)))


def rectangle(w: float, h: float, concrete) -> Section:
    e = concrete.ecs
    a = w * h
    return Section(e, e / 2.4, a, w * h ** 3 / 12, h * w ** 3 / 12,
                   torsion(w, h), (a / 1.2, a / 1.2), a * nbr6120.CONCRETE,
                   (w, h), fck=concrete.fck)


def circle(d: float, concrete) -> Section:
    e, a = concrete.ecs, math.pi * d * d / 4
    i = math.pi * d ** 4 / 64
    return Section(e, e / 2.4, a, i, i, 2 * i, (a / 1.11, a / 1.11),
                   a * nbr6120.CONCRETE, (d, d), round=True,
                   fck=concrete.fck)


def _any(row: dict, box, *, concrete=None) -> Section:
    """A section as the analytical model of the engine has it."""
    a = row["area"]
    if concrete is not None:
        e, g, w = concrete.ecs, concrete.ecs / 2.4, nbr6120.CONCRETE
        shear = (a / 1.2, a / 1.2)
    else:
        # The webs alone take the shear; a tenth of the flanges is little.
        e, g, w = STEEL_E, STEEL_G, nbr6120.STEEL
        shear = (a / 2, a / 2)
    return Section(e, g, a, row["ix"], row["iy"], max(row["j"], 1e-9), shear,
                   a * w, tuple(box), concrete is None,
                   fck=concrete.fck if concrete else 0.0)


def mixed_of(criteria, piece: int, profile):
    """The composite section the user gave a column of steel, None when it
    works alone (:class:`core.composite_strength.Mixed`)."""
    said = criteria.own(piece).get("mixed")
    if not said or profile is None:
        return None
    from core import calc_criteria
    from core.composite_strength import Mixed
    concrete = code.Concrete(int(said.get("fck", 30)), criteria.gamma(),
                             criteria.rock("column", piece))
    kind = said["kind"]
    wide, high = said.get("box") or (0.0, 0.0)
    if kind != "cased":
        wide, high = profile.b, profile.d
    bars, many = [], int(said.get("bars") or 0)
    if many:
        d, off = said.get("d", .0125), said.get("off", .045)
        u, v = wide / 2 - off - (profile.tw if kind == "filled" else 0.0), \
            high / 2 - off - (0.0 if kind == "cased" else profile.tf)
        if profile.shape == "round_tube":
            u = v = u / math.sqrt(2)
        places = [(x, y) for x in (-u, u) for y in (-v, v)]
        if profile.shape == "round_tube" and many >= 8:
            r = u * math.sqrt(2)
            places += [(0.0, -r), (0.0, r), (-r, 0.0), (r, 0.0)]
        elif many >= 8 and kind != "between":
            places += [(0.0, -v), (0.0, v), (-u, 0.0), (u, 0.0)]
        bars = [(x, y, math.pi * d * d / 4) for x, y in places]
    fy = calc_criteria.STEELS[criteria.own(piece).get(
        "steel", criteria["steel"])][0]
    return Mixed(profile, kind, concrete.fck, concrete.ecs,
                 fy * 1000.0, (wide, high), tuple(bars))


def _together(plain: Section, c, box) -> Section:
    """The section of a composite column for the analysis: its stiffness in
    steel, bending 20 % less (NBR 8800, M.3.4)."""
    return Section(
        STEEL_E, STEEL_G, c.shortens / STEEL_E, .8 * c.bends() / STEEL_E,
        .8 * c.bends(True) / STEEL_E, plain.j, plain.shear,
        plain.weight + (c.ac + c.a_s) * nbr6120.CONCRETE, tuple(
            c.size if c.kind == "cased" else box), True)


def arc(a, b, bulge: float, step: float = math.radians(10)) -> list:
    """The points of an axis from ``a`` to ``b``: two of a straight one."""
    a, b = complex(*a), complex(*b)
    if abs(bulge) < 1e-9:
        return [(a.real, a.imag), (b.real, b.imag)]
    sweep = 4 * math.atan(bulge)
    middle = (a + b) / 2 + (b - a) * 1j / (2 * math.tan(sweep / 2))
    n = max(int(math.ceil(abs(sweep) / step)), 2)
    out = [middle + (a - middle) * complex(math.cos(sweep * k / n),
                                           math.sin(sweep * k / n))
           for k in range(n + 1)]
    return [(p.real, p.imag) for p in out]


def _polygon(ring, holes=()) -> Polygon | None:
    made = Polygon(ring, holes)
    if not made.is_valid:
        made = made.buffer(0)
    return made if made.geom_type == "Polygon" and made.area > 1e-4 else None


def _slope_of(shape) -> float | None:
    """The first ``slope`` anywhere in a roof's shape."""
    if isinstance(shape, dict):
        for key, value in shape.items():
            if key == "slope" and isinstance(value, (int, float)):
                return float(value)
            found = _slope_of(value)
            if found is not None:
                return found
    return None


def _kind_of(shape) -> tuple:
    """The kind of a roof and the way it goes."""
    if not isinstance(shape, dict):
        return shape or "Flat", 0.0
    (kind, more), = shape.items()
    return kind, more.get("ridge_deg", more.get("direction_deg", 0.0))


class _Reader:
    def __init__(self, link, criteria, walls: dict, slabs: dict) -> None:
        self.link, self.criteria, self.walls = link, criteria, walls
        #: How the user has some slabs taken.
        self.slabs = slabs
        self.levels = {lv["id"]: lv["z"] for lv in link.project["levels"]}
        self.kinds = {t["id"]: t for t in link.project["types"]}
        self._types: dict = {}
        self._materials: dict = {}
        self._density: dict = {}
        self._sections: dict | None = None
        self._made: dict | None = None
        self.out = Read()
        #: What the engine works out of the element being read.
        self.derived: dict = {}

    def type(self, n: int) -> dict:
        if n not in self._types:
            self._types[n] = self.link.query("type_get", type=n)["params"]
        return self._types[n]

    def profile(self, kind: dict):
        """The profile of a type of steel; None of one with no rules here."""
        from core import steel_strength
        try:
            return steel_strength.profile(self.link.query(
                "profile_get", profile=kind["profile"]))
        except (KeyError, steel_strength.Unfit):
            return None

    def material(self, name) -> str:
        """The class of a material."""
        if name not in self._materials:
            got = self.link.query("material_get", material=name) \
                if name else None
            self._materials[name] = got["identity"]["class"] if got else ""
            self._density[name] = (got["physical"].get("density")
                                   or 0.0) if got else 0.0
        return self._materials[name]

    def heavy(self, layer: dict) -> float:
        """What a layer weighs, kN/m²."""
        self.material(layer["material"])
        return self._density[layer["material"]] * 9.81e-3 * layer[
            "thickness"]

    def section(self, n: int) -> dict:
        """The section of a bar as the engine's analytical model has it."""
        if self._sections is None:
            self._sections = {m["element"]: m["section"] for m in
                              self.link.query("analytical_model")["members"]}
        return self._sections.get(n)

    def made(self, n: int) -> dict:
        """What a slab that is not solid is made of."""
        if self._made is None:
            self._made = {s["id"]: s for s in self.link.query("slab_list")[
                "slabs"]}
        return self._made.get(n) or {}

    # ---- one by one -----------------------------------------------------------------
    def column(self, n, row, params, z) -> None:
        kind = self.type(row["type"])
        if not params.get("structural", True):
            return
        concrete = self.material(kind.get("material")) == "Concrete"
        (shape, size), = kind["section"].items()
        box = ((size["width"], size["depth"]) if "width" in size
               else (size["diameter"],) * 2)
        made = self.criteria.concrete("column", n) if concrete else None
        if concrete and shape == "Rectangular" and not kind.get("profile_id") \
                and kind.get("shape", "Solid") == "Solid":
            section = rectangle(*box, made)
        elif concrete and shape == "Round" and kind.get(
                "shape", "Solid") == "Solid":
            section = circle(box[0], made)
        elif (own := self.section(n)) is not None and (
                concrete or self.kinds[row["type"]]["sort"] == "Steel"):
            section = _any(own, box, concrete=made)
            mixed = mixed_of(self.criteria, n, self.profile(kind)) \
                if not concrete else None
            if mixed is not None:
                section = _together(section, mixed, box)
        else:
            self.out.left.append((n, tr("neither of concrete nor of steel")))
            return
        base = z + params["base_offset"]
        top = params["top"]
        top = (self.levels[top["Level"]["level"]] + top["Level"]["offset"]
               if isinstance(top, dict) else base + params["height"])
        self.out.columns.append(ColumnPiece(
            n, tuple(params["position"]), math.radians(
                params["rotation_deg"]), (base, top), section,
            shape == "Round", params.get("base_support") == "Pinned",
            row["mark"]))

    def beam(self, n, row, params, z) -> None:
        kind = self.type(row["type"])
        concrete = self.material(kind.get("material")) == "Concrete"
        w, h = kind["width"], kind["height"]
        made = self.criteria.concrete("beam", n) if concrete else None
        plain = kind.get("shape", "Solid") == "Solid" and not params.get(
            "depths")
        if concrete and plain:
            section = rectangle(w, h, made)
        elif concrete and params.get("depths"):
            # As deep all along as in its middle; told where it is checked.
            section = rectangle(w, h, made)
        elif (own := self.section(n)) is not None and (
                concrete or self.kinds[row["type"]]["sort"] == "Steel"):
            section = _any(own, (w, h), concrete=made)
        else:
            self.out.left.append((n, tr("neither of concrete nor of steel")))
            return
        path = arc(params["start"], params["end"], params.get("bulge") or 0.0)
        side = {"Left": -1, "Right": 1}.get(params.get("lateral"), 0) * w / 2
        if concrete and isinstance(kind.get("profile"), str):
            from core import ledge
            got = ledge.read(self.link.query("profile_get",
                                             profile=kind["profile"]))
            if got is not None:           # its web is the beam
                section = replace(section, size=(got[0], h))
                side += got[2]
        if side:
            a, b = (complex(*p) for p in (path[0], path[-1]))
            off = (b - a) / abs(b - a) * 1j * side
            path = [(x + off.real, y + off.imag) for x, y in path]
        up = {"Top": 0.0, "Bottom": h}.get(params.get("vertical"), h / 2)
        first = params["top_offset"]
        last = params.get("end_offset")
        self.out.beams.append(BeamPiece(
            n, path, (z + first + up, z + (first if last is None else last)
                      + up), section, row["mark"]))

    def floor(self, n, row, params, z) -> None:
        kind = self.type(row["type"])
        layers = kind["layers"]
        core = [k for k, lay in enumerate(layers) if lay.get(
            "function", "Structure") == "Structure" and self.material(
                lay["material"]) == "Concrete"]
        if not core or (self.slabs.get(str(n)) or {}).get("as") == "weight":
            outline = _polygon(params["boundary"], params.get(
                "openings", ()))
            if outline is not None:
                made = self.made(n) if core and kind.get("system") else {}
                self.out.covers.append(CoverPiece(
                    n, outline, z + params["height_offset"], sum(
                        self.heavy(lay) for k, lay in enumerate(layers)
                        if k not in core) + (made.get("weight") or sum(
                            layers[k]["thickness"] for k in core)
                            * nbr6120.CONCRETE)))
            return
        thick = sum(layers[k]["thickness"] for k in core)
        holes = [h for h in (*params.get("openings", ()),
                             *params.get("cuts", ()))]
        outline = _polygon(params["boundary"], [
            h for h in holes if Polygon(h).area > HOLE])
        if outline is None:
            self.out.left.append((n, tr("its outline crosses itself")))
            return
        made = self.made(n) if kind.get("system") else {}
        # The corners as they were given: a slope is from the first of them.
        self.out.slabs.append(SlabPiece(
            n, outline, z + params["height_offset"] - sum(
                lay["thickness"] for lay in layers[:core[0]]), thick,
            tuple(params.get("slope") or (0.0, 0.0)),
            made.get("weight") or thick * nbr6120.CONCRETE,
            self.criteria.concrete("slab", n),
            kind.get("system"), made.get("span") or 0.0, row["mark"],
            sum(self.heavy(lay) for k, lay in enumerate(layers)
                if k not in core), tuple(
                    Polygon(h) for h in holes if Polygon(h).area <= HOLE)))

    def wall(self, n, row, params, z) -> None:
        kind = self.type(row["type"])
        layers = kind.get("layers") or ()
        core = [lay for lay in layers
                if lay.get("function", "Structure") == "Structure"]
        path = arc(params["start"], params["end"], params.get("bulge") or 0.0)
        base = z + params["base_offset"]
        if any(self.material(lay["material"]) == "Concrete" for lay in core):
            self.out.shells.append(ShellPiece(
                n, _core(path, layers, params["location_line"]),
                (base, base + self.derived["height"]),
                sum(lay["thickness"] for lay in core),
                self.criteria.concrete("column", n), mark=row["mark"]))
            return
        load, why = self.wall_load(row["type"], layers, core, self.derived)
        self.out.walls.append(WallPiece(
            n, path, base, self.derived["height"], load, why, row["type"]))

    def wall_load(self, kind, layers, core, derived):
        """kN on a metre of a wall, its doors and windows taken out or not;
        None and why while it is not known."""
        said = self.walls["types"].get(str(kind))
        length, height = derived["length"], derived["height"]
        if not layers and not isinstance(said, (int, float)):
            return None, tr("say what it weighs")
        whole = length * height
        if isinstance(said, (int, float)):
            square = float(said)
        else:
            classes = {self.material(lay["material"]) for lay in core}
            thick = sum(lay["thickness"] for lay in core)
            coats = sum(lay["thickness"] for lay in layers) - thick
            block = said or self.walls["block"]
            if "Masonry" in classes or said:
                if not block:
                    return None, tr("say which block it is of")
                square = nbr6120.wall_weight(block, thick, coats)
                if square is None:
                    return None, tr("thicker than the table: say what it "
                                    "weighs")
            elif classes & {"Gypsum", "Plaster"}:
                square = nbr6120.DRYWALL
            else:
                return None, tr("say what it weighs")
        # What is left of it, by its layers: the corners are counted once.
        area = max((lay["volume"] / lay["thickness"] for lay in derived[
            "layers"] if lay["thickness"] > 1e-6), default=whole)
        gone = min(max(whole - area, 0.0), whole)
        if not self.walls["open"]:
            gone = 0.0
        frames = nbr6120.FRAMES[self.walls["frames"]][1]
        return ((whole - gone) * square + gone * frames) / length, ""


def opening_of(kind: dict, derived: dict) -> tuple | None:
    """How wide and how high a door, a window or an opening is: as it is
    made, or as the component of its type says; None when it does not."""
    for of in (derived, kind):
        if of.get("width") and of.get("height"):
            return of["width"], of["height"]
    made = kind.get("def") or {}
    own = {p["name"]: p["value"] for p in made.get("params", ())}
    size = made.get("opening") or {}
    got = [own.get(str(size.get(k))) for k in ("width", "height")]
    return tuple(got) if all(got) else None


def _core(path, layers, line: str) -> list:
    """The middle of the concrete of a wall whose ``line`` is drawn, its
    outer face on the left."""
    parts = np.cumsum([0.0, *(lay["thickness"] for lay in layers)])
    on = [k for k, lay in enumerate(layers)
          if lay.get("function", "Structure") == "Structure"]
    first, last, whole = parts[on[0]], parts[on[-1] + 1], parts[-1]
    drawn = {"Centerline": whole / 2, "FinishExterior": 0.0,
             "FinishInterior": whole, "CoreExterior": first,
             "CoreInterior": last}.get(line, (first + last) / 2)
    off = drawn - (first + last) / 2      # to the left
    if abs(off) < 1e-6:
        return list(path)
    return list(LineString(path).offset_curve(off, join_style="mitre")
                .coords)


#: A hole smaller than this is not one for the analysis, m².
HOLE = .25


def read(link, criteria, walls: dict, slabs: dict | None = None) -> Read:
    """What the project has, as the model shows it in its phase and its
    option. ``walls``: what is said of them (:data:`core.calc_loads.WALLS`);
    ``slabs``: how those of the user's choice go in."""
    reader = _Reader(link, criteria, walls, slabs or {})
    out = reader.out
    away = link.put_away
    for key, row in link.project["elements"].items():
        n, kind = int(key), row["category"]
        i = link.id_of(n)
        if i in away or (row["razed"] is not None and link.phase[0] is None):
            continue
        if kind in ("column", "beam", "floor", "wall"):
            if i not in link.shown:
                continue
            got = link.query("element_get", id=n)
            reader.derived = got["derived"]
            getattr(reader, kind)(n, row, got["params"],
                                  reader.levels[row["level"]])
        elif kind == "room":
            got = link.query("element_get", id=n)
            ring = got["derived"].get("boundary") or ()
            made = _polygon(ring) if len(ring) > 2 else None
            if made is not None:
                out.rooms.append(RoomPiece(
                    n, got["params"]["name"], made,
                    reader.levels[row["level"]]))
        elif kind == "roof":
            got = link.query("element_get", id=n)
            params = got["params"]
            made = _polygon(params.get("footprint") or ())
            if made is not None:
                made = made.buffer(params.get("overhang") or 0.0,
                                   join_style="mitre")
                slope = _slope_of(params.get("shape")) or 0.0
                out.roofs.append(RoofPiece(
                    n, got["type"]["name"], made, reader.levels[row["level"]]
                    + (params.get("base_offset") or 0.0), slope,
                    *_kind_of(params.get("shape"))))
        elif kind in ("foundation", "pile") and i in link.shown:
            points = link.shown[i].points
            hull = shapely.convex_hull(shapely.MultiPoint(points[:, :2]))
            if hull.geom_type == "Polygon":
                out.ground.append(GroundPiece(
                    n, hull, float(points[:, 2].max()),
                    float(points[:, 2].min()),
                    reader.kinds[row["type"]]["sort"] or ""))
        elif kind in ("railing", "ceiling") and i in link.shown:
            out.aside.setdefault(kind, []).append(n)
        elif kind == "stair" and i in link.shown:
            from core import calc_stairs
            got = calc_stairs.read(link, n, row, reader.type(row["type"]),
                                   criteria)
            if isinstance(got, str):
                out.left.append((n, got))
            else:
                out.stairs.append(got)
        elif kind == "ramp" and i in link.shown:
            out.left.append((n, tr(
                "a ramp: draw it as a slab that slopes to have it "
                "calculated")))
    shells = {w.id: w for w in out.shells}
    for key, row in link.project["elements"].items() if shells else ():
        if row["category"] in ("door", "window", "wallopening") \
                and link.id_of(int(key)) not in away:
            got = link.query("element_get", id=int(key))
            wall = shells.get(got["params"]["host"])
            if wall is not None:
                size = opening_of(reader.type(row["type"]), got["derived"])
                low = got["params"].get("sill_height") or 0.0
                if size is not None:
                    wall.holes.append((got["params"]["offset"], size[0], low,
                                       low + size[1]))
    out.columns.sort(key=lambda c: (c.z, c.id))
    return out
