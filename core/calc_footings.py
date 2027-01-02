# SPDX-License-Identifier: GPL-3.0-or-later
"""The foundations held against what the columns bring them, and given their
bars: footings of any outline under one column or several, those at the
boundary of the lot with their strap beams, caps on piles, piles and caissons
(NBR 6122:2022; NBR 6118, 22.6 and 22.7; P. S. Bastos, *Sapatas* and
*Blocos*). :func:`bases_of` reads them once; the rest is of numbers alone.
What the ground takes is said by the user: without it nothing about the
ground is verified. A moment ``mx`` pushes the side of the greater x down.
kN, m."""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import LineString, MultiPoint, Point, Polygon

from core import calc_criteria
from core import concrete_strength as cs
from core import footing_strength as foot
from core import form_code
from core import nbr6118 as code
from core import slab_strength as slab
from core.calc_beam_bars import HOUR_KG, HOURS, MARK_KG, STEEL
from core.calc_beams import _used
from core.calc_checks import FAIL, PASS, UNVERIFIED, Check, Judged, compared
from core.i18n import tr
from core.units import localized

#: The least part of the permanent load the footing itself weighs (5.6).
OWN = .05
#: What the ground takes more of with the wind as the main action, at the most
#: (6.3.2).
WIND = 1.15
#: The least part of the base that presses (7.6.2), characteristic.
PRESSED = 2 / 3
#: The part of what a strap beam takes off the inner column that counts (5.7).
RELIEF = .5
#: Bars of a footing: how far apart, m, and the thinnest (Bastos, 1.6.5.1).
NEAR, FAR, THIN = .10, .20, .010
#: Plain concrete (NBR 6118, 24.5.2.1): its strengths are so much less; how
#: steep a block of it is at the least, degrees (NBR 6122, 7.8.2), its most
#: and its least concrete (24.3) and how high it is in the mean (24.6.2).
PLAIN, BLOCK, PLAIN_GRADES, THICK = 1.2, 60.0, (15, 40), .20
#: What more height puts right in it, and not more ground.
BY_HEIGHT = ("Slope from the column to the edge, degrees",
             "Pull in the concrete of the footing",
             "Shear in the concrete of the footing",
             "Mean height of a footing with no bars")
#: The most of a pile or of a shaft in bars (17.3.5.3.2).
MOST = .08
#: The base of a caisson (NBR 6122, 8.2.3.6.1): how it leans, degrees, and how
#: high it is, m.
LEANS, TALL = 60.0, 1.80
#: The least part of the steel of one way the other has (CEB-70).
OTHER = .20
CONCRETE, FILL = 25.0, 18.0
#: The least cover of what is cast against the ground in a hole.
PILE_COVER = .05


# ---- what a foundation is --------------------------------------------------------------------

@dataclass
class Post:
    """A column on a foundation, with what it brings: rows of the push along
    x and y, the force down and the moments ``mx`` and ``my`` at its foot."""

    piece: int
    name: str
    plan: Polygon
    ultimate: np.ndarray
    rare: np.ndarray
    #: The permanent load alone.
    dead: float
    #: The thickest of its bars, and where they stand: rows of ``x, y, d``.
    bars: np.ndarray = None
    steel: str = "CA-50"
    #: How much of what they take its bars are pulled with at the foot.
    pull: float = 0.0
    #: What the concrete of the column is, for the laps in it.
    concrete: object = None
    #: A wall: its bars are its own (:mod:`core.calc_walls`).
    wall: bool = False
    #: How much of the steel of its bars their laps hand on, and how
    #: high they go when they begin in the foundation; 0: they lap there.
    eased: float = 1.0
    top: float = 0.0
    #: How much of their steel is asked for at the foot, which the foundation
    #: has to hold.
    asked: float = 1.0

    @property
    def at(self) -> np.ndarray:
        return np.array(self.plan.centroid.coords[0])

    def sides(self, way) -> tuple:
        """How long it is along a direction and across it."""
        p = np.array(self.plan.exterior.coords)
        return float(np.ptp(p @ way)), float(np.ptp(
            p @ np.array((-way[1], way[0]))))


@dataclass
class Pile:
    piece: int
    at: tuple
    size: float
    round: bool
    long: float
    kind: str
    #: Of a caisson with a widened base, its diameter; else 0.
    bell: float = 0.0
    z: tuple = (0.0, 0.0)
    #: The base of a caisson as its type has it.
    bell_: dict | None = None


@dataclass
class Base:
    """A foundation with all that stands on it."""

    #: ``footing``, ``strap``, ``cap``, ``caisson``.
    kind: str
    name: str
    pieces: tuple
    plan: Polygon
    #: Its bottom, and the top where the columns stand.
    z: tuple
    #: The height of its straight sides: less than its own when the top
    #: slopes.
    edge: float
    posts: list
    names: list
    #: The combinations of service in which the wind is the main action.
    windy: np.ndarray
    concrete: object
    cover: float
    #: What the user says of the ground: ``pressure``, its own where it has
    #: one, ``piles``, ``friction``…
    soil: dict
    #: How deep its top is under the ground.
    buried: float
    aggregate: float
    piles: list = field(default_factory=list)
    embedment: float = 0.0
    #: Of a footing at the boundary: the beams that hold it, each ``(piece,
    #: from, to, width, height, the inner post)``.
    straps: list = field(default_factory=list)
    #: The class of exposure, for the concrete of the piles.
    exposure: int = 1
    #: The bars its stirrups are made of: ``(steel, diameter)``.
    hoops: tuple = ()
    #: How the bars that go up into the columns are, when the criteria say.
    starter: dict | None = None
    why: str = ""
    #: Which of its combinations of service are of an earthquake.
    quaked: np.ndarray | None = None
    #: The sharpest corner of one of a free outline, degrees.
    angle: float = 90.0
    #: The flat of its top, when it slopes.
    flat: Polygon | None = None
    #: How it is made (:data:`core.calc_criteria.SUGGESTED`, ``footing``), and
    #: whether it is ``laid`` on lean concrete.
    rules: dict = field(default_factory=lambda: {
        **calc_criteria.SUGGESTED["footing"], "laid": True})

    @property
    def plain(self) -> bool:
        """Whether it is of concrete with no bars: none that a beam holds."""
        return self.rules["plain"] and self.kind == "footing"

    @property
    def h(self) -> float:
        return self.z[1] - self.z[0]

    @property
    def d(self) -> float:
        """The depth of the lower layer of its bars, about."""
        return self.h - self.cover - .010

    @property
    def weight(self) -> float:
        """Its own, and that of the ground over it, kN."""
        area = self.plan.area
        solid = area * (self.edge + (self.h - self.edge) / 2)
        over = area * (self.h + self.buried) - solid
        return CONCRETE * solid + FILL * max(over, 0.0)

    def total(self, kind: str) -> np.ndarray:
        """``n, mx, my, hx, hy`` about the middle of its base, by
        combination, without its own weight."""
        c = np.array(self.plan.centroid.coords[0])
        out = 0.0
        for p in self.posts:
            f = p.ultimate if kind == "ultimate" else p.rare
            off = p.at - c
            out = out + np.column_stack([
                f[:, 2], f[:, 3] + f[:, 2] * off[0] + f[:, 0] * self.h,
                f[:, 4] + f[:, 2] * off[1] + f[:, 1] * self.h, f[:, 0],
                f[:, 1]])
        return out

    @property
    def dead(self) -> float:
        return sum(p.dead for p in self.posts)


# ---- reading them --------------------------------------------------------------------------------

def _hull(shown, low: bool = True) -> Polygon:
    p = shown.points
    z = p[:, 2].min() if low else p[:, 2].max()
    at = p[np.abs(p[:, 2] - z) < 2e-3][:, :2]
    return Polygon(MultiPoint(np.round(at, 4)).convex_hull)


#: What the engine calls the kinds of pile, in words.
PILES = dict(zip(("Bored", "ContinuousFlightAuger", "PrecastDriven", "Steel",
                  "Micro"), (words for _k, words in form_code.PILES)))


def pile_name(p: Pile) -> str:
    """Its kind, its size and its length."""
    return f"{tr(PILES.get(p.kind, p.kind))} {pile_size(p)} L " \
        + localized(f"{p.long:.1f}") + " m"


def pile_size(p: Pile) -> str:
    size = localized(f"{p.size * 100:g}")
    return f"ø {size} cm" if p.round else f"{size} x {size} cm"


def _pile(link, n: int, kind: dict, at) -> Pile:
    """The pile ``n`` of the document, of the type ``kind``."""
    shape, size = next(iter(kind["section"].items()))
    points = link.shown[link.id_of(n)].points[:, 2]
    z = float(points.min()), float(points.max())
    return Pile(n, tuple(at), size.get("diameter") or size.get("side")
                or size["width"], shape == "Round", z[1] - z[0], kind["kind"],
                (kind.get("bell") or {}).get("diameter", 0.0), z,
                bell_=kind.get("bell"))


def piles_in(link) -> list[tuple]:
    """The kinds of pile of the document, one :class:`Pile` of each kind,
    size and length with how many there are of it; caissons, which stand on
    their base, are not among them."""
    out: dict = {}
    types = {}
    for n, row in link.project["elements"].items():
        if row["category"] != "pile" or link.id_of(int(n)) not in link.shown:
            continue
        if row["type"] not in types:
            types[row["type"]] = link.query("type_get", type=row["type"])[
                "params"]
        pile = _pile(link, int(n), types[row["type"]], (0, 0))
        if pile.kind != "Caisson":
            first, many = out.get(calc_criteria.pile_key(pile), (pile, 0))
            out[calc_criteria.pile_key(pile)] = first, many + 1
    return sorted(out.values(), key=lambda r: (r[0].kind, r[0].size,
                                               r[0].long))


def bases_of(s, a, link, members, criteria, soil, turned=None) -> list[Base]:
    """The foundations of the document with what comes down on them.
    ``turned``: by the number of a column, pushes along x and y and moments
    for good at its foot that the analysis has not: each way the worse."""
    from core import calc_raft, calc_strips
    rows = link.project["elements"]
    feet = [f for f in a.feet() if f["piece"]]
    for f in feet:
        if turned and f["piece"] in turned and "own" in a.order:
            f["f"] = f["f"].copy()
            k = a.order.index("own")
            hx, hy, mx, my = turned[f["piece"]]
            # Its rows: pushes, weight, and turns about x and about y.
            for col, more in ((0, hx), (1, hy), (4, mx), (3, my)):
                one = f["f"][k, col]
                f["f"][k, col] += math.copysign(more, one or 1.0)
    names, ult = a.combos("ultimate", False, True)
    wind, rare = a.combos("rare", False, True)
    margin = float(criteria["margin"]["foundation"]) / criteria["target"]
    by = {c.id: c.nature == "dead" for c in s.cases}
    dead = np.array([float(by.get(i, False)) for i in a.order])
    windy = np.array([c.main.startswith("wind") for c in wind])
    shaken, more_ = a.combos("shaken", False, True)
    quaked = np.array([False] * len(wind) + [True] * len(shaken))
    windy = np.concatenate([windy, [False] * len(shaken)]).astype(bool)
    rare = np.vstack([rare, more_]) if shaken else rare

    def post(f) -> Post:
        m = members.all.get(f["piece"])
        got = f["f"].astype(float)
        took = np.column_stack([got[:, 0], got[:, 1], got[:, 2], got[:, 4],
                                -got[:, 3]])
        plan = _outline(s, f["piece"])
        out = Post(f["piece"], f["name"], plan, ult @ took * margin,
                   rare @ took, float(dead @ took[:, 2]))
        if m is not None:
            out.concrete = criteria.concrete(m.group, m.id)
        return out
    left = {f["piece"]: f for f in feet}
    out: list[Base] = []
    kinds: dict = {}

    def params(kind):
        if kind not in kinds:
            kinds[kind] = link.query("type_get", type=kind)["params"]
        return kinds[kind]
    ground = _ground(s)
    piles: dict = {}
    alone = []
    for n, row in rows.items():
        if row["category"] != "pile" or link.id_of(int(n)) not in link.shown:
            continue
        own = link.query("element_get", id=int(n))["params"]
        pile = _pile(link, int(n), params(row["type"]), own["position"])
        if own.get("cap"):
            piles.setdefault(own["cap"]["cap"], []).append(pile)
        else:
            alone.append(pile)
    more = dict(names=[c.id for c in names], windy=windy, quaked=quaked,
                hoops=tuple(
        criteria.bars("foundation_stirrup")))

    def of(n) -> None:
        """What a foundation has of its own, or of its sort."""
        more.update(concrete=criteria.concrete("foundation", n),
                    cover=criteria.cover("foundation", n),
                    aggregate=criteria.aggregate("foundation", n),
                    exposure=criteria.exposure("foundation", n),
                    soil=calc_criteria.under(criteria, soil, n))
    walls = calc_strips.coming(s, a)
    points, lines, _floors = walls
    #: What a foundation has taken already is of no other.
    gone: set = set()
    strips = []

    def standing(plan, z) -> list[Post]:
        """The walls over a pad or a cap, together, as a column."""
        mine = [k for k, r in enumerate(points) if k not in gone
                and plan.buffer(.02).contains(Point(r[:2]))
                and abs(r[2] - z[1]) < .60]
        plain = [(path.intersection(plan), load) for path, low, load in lines
                 if abs(low - z[1]) < .60 and path.intersection(
                     plan).length > .10]
        if not mine and not plain:
            return []
        gone.update(mine)
        thick = max((points[k][4] for k in mine), default=.15)
        over = shapely.union_all([Point(points[k][:2]).buffer(
            thick / 2, cap_style="square") for k in mine] + [
                path.buffer(thick / 2, cap_style="flat")
                for path, _q in plain]).intersection(plan)
        over = over if over.geom_type == "Polygon" else over.convex_hull
        c = np.array(over.centroid.coords[0])
        took = np.zeros((len(a.order), 5))
        for k in mine:
            x, y, _z, f, _t = points[k]
            took += np.column_stack([
                f[:, 0], f[:, 1], f[:, 2], f[:, 4] + f[:, 2] * (x - c[0]),
                -f[:, 3] + f[:, 2] * (y - c[1])])
        for path, load in plain:
            if "own" in a.order:
                kn, off = load * path.length, np.array(
                    path.centroid.coords[0]) - c
                took[a.order.index("own")] += (0, 0, kn, *(kn * off))
        return [Post(0, tr("wall"), over, ult @ took * margin, rare @ took,
                     float(dead @ took[:, 2]), wall=True)]
    beams = [(int(n), link.query("element_get", id=int(n))["params"], params(
        r["type"])) for n, r in rows.items() if r["category"] == "beam"]
    for n, row in rows.items():
        i = link.id_of(int(n))
        if row["category"] != "foundation" or i not in link.shown:
            continue
        kind = params(row["type"])
        shown = link.shown[i]
        plan = _hull(shown)
        z = float(shown.points[:, 2].min()), float(shown.points[:, 2].max())
        if kind["kind"] == "Strip":
            strips.append((int(n), kind, plan, z))
            continue
        on = [left[k] for k, f in left.items() if plan.buffer(.02).contains(
            Point(f["at"][:2])) and abs(f["at"][2] - z[1]) < .60]
        if kind["kind"] == "Slab":
            plan = Polygon(link.query("element_get", id=int(n))["params"][
                "shape"]["Slab"]["boundary"])
            on = [f for f in on if plan.buffer(.02).contains(Point(
                f["at"][:2]))]
            # One column in the middle of a sound outline is a footing.
            if len(on) != 1 or plan.convex_hull.area > 1.01 * plan.area:
                gone.update(k for k, r in enumerate(points) if plan.buffer(
                    .02).contains(Point(r[:2])) and abs(r[2] - z[1]) < .60)
                for f in on:
                    left.pop(f["piece"])
                of(n)
                more.pop("rules", None)
                out.append(calc_raft.raft_of(
                    int(n), plan, z, [post(f) for f in on], on, walls, a,
                    criteria, {**more, "buried": max(ground - z[1], 0.0)},
                    margin))
                continue
        taper, haunch = kind.get("taper"), kind.get("haunch")
        posts = [post(f) for f in on]
        for f in on:
            left.pop(f["piece"])
        posts += standing(plan, z)
        of(n)
        more["rules"] = {**criteria.footing(n), "laid": criteria["blinding"]
                         > 0}
        base = Base("cap" if kind["kind"] == "PileCap" else "footing", tr(
            "Footing") + " " + " ".join(p.name for p in posts), (int(n),),
            plan, z, taper["edge"] if taper else haunch["edge_thickness"]
            if haunch else z[1] - z[0], posts, buried=max(
                ground - z[1], 0.0), **more)
        if base.edge < base.h - 1e-3:
            base.flat = _hull(shown, False)
        if base.kind == "cap":
            base.name = tr("Pile cap") + " " + " ".join(
                p.name for p in posts)
            base.piles = sorted(piles.get(int(n), []), key=lambda p: p.piece)
            base.embedment = kind["pile_cap"]["embedment"]
        elif kind["kind"] == "Slab":
            base.angle = _sharpest(plan)
        if not posts:
            base.why = tr("no column stands on it")
            base.name = tr("Footing") + f" [{n}]"
        out.append(base)
    more.pop("rules", None)
    _strapped(out, beams, link)
    for n, kind, plan, z in strips:
        # The columns that no pad has stand on the strip as the walls do.
        columns = [(*f["at"], f["f"].astype(float), min(_sides_of(_outline(
            s, f["piece"])))) for f in left.values()
            if plan.buffer(.02).contains(Point(f["at"][:2]))
            and abs(f["at"][2] - z[1]) < .60]
        of(n)
        strip = calc_strips.strip_of(
            n, link.query("element_get", id=n)["params"], kind, plan, z, [
                r for k, r in enumerate(points) if k not in gone] + columns,
            lines, walls[2], a, {**more, "buried": max(ground - z[1], 0.0)},
            margin)
        if strip is not None:
            if strip.edge < strip.h - 1e-3:
                strip.flat = _hull(link.shown[link.id_of(n)], False)
            strip.columns = tuple(f["name"] for f in left.values() if any(
                f["at"] is c[0] or tuple(f["at"]) == tuple(c[:3])
                for c in columns))
            out.append(strip)
    for pile in alone:
        plan = Point(pile.at).buffer(pile.size / 2, 24)
        on = [f for f in left.values() if plan.buffer(.25).contains(
            Point(f["at"][:2])) and abs(f["at"][2] - pile.z[1]) < 1.0]
        posts = [post(f) for f in on]
        of(pile.piece)
        out.append(Base(
            "caisson", tr("Caisson") + " " + " ".join(
                p.name for p in posts) if posts else tr("Pile")
            + f" [{pile.piece}]", (pile.piece,), plan, pile.z,
            pile.long, posts, buried=max(ground - pile.z[1], 0.0),
            piles=[pile], why="" if posts else tr("no column stands on it"),
            **more))
    for b in out:
        b.starter = criteria["column"]["starter"]
    return out


def unborne(s, a, bases) -> list[tuple]:
    """What stands on the ground and no foundation takes, when there are any
    drawn: ``(piece, name)``."""
    if not bases:
        return []

    def taken(p, z) -> bool:
        for b in bases:
            plan = b.plan if hasattr(b, "plan") else LineString(
                [b.a, b.b]).buffer(b.width / 2, cap_style="flat")
            alone = b.kind == "caisson"
            if plan.buffer(.25 if alone else .02).contains(Point(p)) and abs(
                    z - b.z[1]) < (1.0 if alone else .60):
                return True
        return False
    out = {f["piece"]: f["name"] for f in a.feet() if f["piece"]
           and not taken(f["at"][:2], f["at"][2])}
    names = s.names()
    for w, nodes, _took in a.wall_feet():
        free = sum(not taken(s.nodes[n][:2], s.nodes[n][2]) for n in nodes)
        if free > .1 * len(nodes):
            out.setdefault(w.piece, names.get(w.piece) or w.name)
    return list(out.items())


def _sharpest(plan: Polygon) -> float:
    """The least of the angles of an outline, degrees."""
    at = np.array(shapely.geometry.polygon.orient(plan).exterior.coords)[:-1]
    out = []
    for p, q, r in zip(np.roll(at, 1, 0), at, np.roll(at, -1, 0)):
        a, b = p - q, r - q
        out.append(math.degrees(math.acos(np.clip(a @ b / (np.hypot(
            *a) * np.hypot(*b)), -1, 1))))
    return min(out)


def _sides_of(plan: Polygon) -> tuple:
    ring = np.array(plan.minimum_rotated_rectangle.exterior.coords)
    return tuple(np.hypot(*np.diff(ring, axis=0)[:2].T))


def reached(b: Base, columns: dict) -> Base:
    """The foundation with the bars its columns have at their feet:
    ``{piece: (member, rows of x, y, area, steel, pull, how much of the steel
    their laps hand on, how high they go when they are those of the column
    itself, how much of it is asked for at the foot)}``."""
    for p in b.posts:
        got = columns.get(p.piece)
        if got is None:
            p.bars, p.pull = None, 0.0
            continue
        m, rows, p.steel, p.pull, p.eased, p.top, p.asked = got
        c, s = math.cos(m.turn), math.sin(m.turn)
        x, y = rows[:, 0], rows[:, 1]
        p.bars = np.column_stack([
            m.at[0] + x * c - y * s, m.at[1] + x * s + y * c,
            np.sqrt(4 * rows[:, 2] / math.pi)])
    return b


def alike(a: Base, b: Base | None) -> bool:
    """Whether two footings, or two caps with their piles, of a column each
    are one and the same but for where they are."""
    if b is None or a.why or b.why or a.kind != b.kind \
            or a.kind not in ("footing", "cap") \
            or len(a.piles) != len(b.piles) or a.straps or b.straps or len(a.posts) != 1 \
            or len(b.posts) != 1 or a.concrete != b.concrete \
            or a.rules != b.rules:
        return False
    go = _apart(a, b)
    return all(shapely.transform(p, lambda at: at + go).symmetric_difference(
        q).area < .01 for p, q in ((a.plan, b.plan), (
            a.posts[0].plan, b.posts[0].plan))) and all(
                abs(v - w) < .005 for v, w in zip((*a.z, a.edge), (
                    *b.z, b.edge))) and all(
                        p.kind == q.kind and max(
                            abs(p.size - q.size), abs(p.long - q.long),
                            math.dist(np.add(p.at, go), q.at)) < .005
                        for p, q in zip(a.piles, b.piles))


def _apart(a: Base, b: Base) -> np.ndarray:
    return np.array(b.plan.centroid.coords[0]) - a.plan.centroid.coords[0]


def together(rows: list) -> Base:
    """Footings that are :func:`alike` as one, with what all of their columns
    bring."""
    first = rows[0]
    posts = [b.posts[0] for b in rows]
    most = max(posts, key=lambda p: p.pull)
    return replace(
        first, names=[n for b in rows for n in b.names],
        windy=np.concatenate([b.windy for b in rows]), quaked=None
        if first.quaked is None else np.concatenate(
            [b.quaked for b in rows]), posts=[replace(
            posts[0], ultimate=np.concatenate([p.ultimate for p in posts]),
            rare=np.concatenate([p.rare for p in posts]), dead=max(
                p.dead for p in posts), pull=most.pull, eased=max(
                    p.eased for p in posts), asked=max(
                        p.asked for p in posts))])


def moved_to(b: Base, first: Base, d: Design) -> Design:
    """The bars of a footing in another that is like it, held against what
    comes down on this one."""
    go = np.array([*_apart(first, b), 0.0])
    host = dict(zip(*((*o.pieces, o.posts[0].piece, *(
        p.piece for p in o.piles)) for o in (first, b))))
    rods = [replace(r, lines=[np.asarray(v, float) + go for v in r.lines],
                    host=host.get(r.host, r.host)) for r in d.rods]
    return Design(rods, verify(b, rods), list(d.left))


def _outline(s, piece: int) -> Polygon:
    return next(c for c in s.read.columns if c.id == piece).outline()


def _ground(s) -> float:
    """The height of the ground: that of the feet when nothing else is
    said."""
    return 0.0 if s.foot < 0 else s.foot


def _strapped(bases, beams, link) -> None:
    """The beams that hold the footings at the boundary: from over a pad
    whose column is not in its middle to another one."""
    by = {b.pieces[0]: b for b in bases if b.kind == "footing"}
    for n, own, kind in beams:
        if "start" not in own or link.id_of(n) not in link.shown:
            continue
        ends = [np.array(own[k], float) for k in ("start", "end")]
        first = next((b for b in by.values() if len(b.posts) == 1
                      and b.plan.contains(Point(ends[0]))
                      and np.hypot(*(b.posts[0].at - b.plan.centroid.coords[
                          0])) > .05), None)
        last = next((b for b in by.values() if len(b.posts) == 1 and b
                     is not first and b.plan.buffer(.05).contains(
                         Point(ends[1]))), None)
        if first is None or last is None:
            continue
        depths = own.get("depths") or ()
        first.kind = "strap"
        first.pieces = (*first.pieces, n)
        first.name = tr("Footing at the boundary") + " " \
            + first.posts[0].name
        first.straps.append((n, ends[0], ends[1], kind["width"], max(
            [kind["height"], *depths]), last.posts[0], last))


# ---- what the ground gives ------------------------------------------------------------------------

@dataclass
class Verdict(Judged):
    base: Base
    rows: list
    #: What was found of the ground: the most pressure, and where it is, by
    #: characteristic combination; for the drawing.
    pressures: np.ndarray | None = None
    #: What was designed for: ``{name: value}``.
    told: dict = field(default_factory=dict)


def _n(value: float, places: int = 1) -> str:
    return localized(f"{value:.{places}f}")


def _loads(b: Base, kind: str) -> np.ndarray:
    """:meth:`Base.total`; of a footing at the boundary, with what its strap
    beams bring down on it: they take the turning."""
    out = b.total(kind)
    if b.straps:
        out[:, 0] += _brought(b, kind).sum(1)
        # What leans it across a single beam is still the ground's.
        ways = _ways_in(b)
        out[:, 1:3] -= out[:, 1:3] @ np.linalg.pinv(ways) @ ways
    return out


def _ways_in(b: Base) -> np.ndarray:
    """The way each strap beam goes in, a row for each."""
    ways = np.array([s[5].at - b.posts[0].at for s in b.straps])
    return ways / np.hypot(*ways.T)[:, None]


def _brought(b: Base, kind: str) -> np.ndarray:
    """What each strap beam brings down on the footing, and takes off the
    inner column: by combination and beam. Two of them, at a corner, share
    what leans it by their ways."""
    c = np.array(b.plan.centroid.coords[0])
    ways = _ways_in(b)
    turn = -b.total(kind)[:, 1:3] @ np.linalg.pinv(ways)
    reach = [math.dist(s[5].at, b.posts[0].at) - float(
        (c - b.posts[0].at) @ way) for s, way in zip(b.straps, ways)]
    return np.maximum(turn, 0) / np.maximum(reach, .1)


def allowed(b, takes: float) -> np.ndarray:
    """What the ground takes under each combination of service: with the wind
    as the main action, more (NBR 6122, 6.3.2); in an earthquake, what the
    report of the soundings says, or no more."""
    limit = np.where(b.windy, b.soil.get("gust", WIND), 1.0) * takes
    if b.quaked is not None:
        limit = np.where(b.quaked, max(b.soil.get("shock", 0.0), takes),
                         limit)
    return limit


def _on_ground(b: Base, rows: list) -> np.ndarray | None:
    """The pressure on the ground, how much of the base presses, and that it
    neither turns over nor slides (NBR 6122, 6.2.1.1.2, 7.6)."""
    t = _loads(b, "rare")
    own = max(b.weight, OWN * b.dead)
    takes = b.soil.get("pressure")
    most, part, where = np.zeros(len(t)), np.ones(len(t)), 0
    over = [k for k, r in enumerate(t) if r[0] + own <= 0]
    base = shapely.transform(b.plan, lambda p: p - b.plan.centroid.coords[0])
    for k, (n, mx, my, _hx, _hy) in enumerate(t):
        got = foot.pressure(base, n + own, mx, my)
        if got is None:
            over.append(k)
            most[k], part[k] = np.inf, 0
            continue
        most[k], part[k] = got.most, got.part
    if over:
        rows.append(Check(
            "The footing turns over", "NBR 6122, 7.6.2", FAIL, unit="",
            used=10.0, note=tr("the load falls out of its base")))
        return most
    if not takes:
        rows.append(Check(
            "Pressure on the ground", "NBR 6122, 7.6", UNVERIFIED,
            float(most.max()), unit="kN/m²", note=tr(
                "say what the ground takes: Calculation › Project Criteria "
                "› Foundation soil")))
    else:
        limit = allowed(b, takes)
        where = int((most / limit).argmax())
        rows.append(compared(
            "Pressure on the ground", "NBR 6122, 7.6", float(most[where]),
            float(limit[where]), False, "kN/m²", slack=.01,
            used=float(most[where] / limit[where]), how=localized(
                f"N = {t[where, 0]:.1f} + {own:.1f} kN; Mx = "
                f"{t[where, 1]:.1f}, My = {t[where, 2]:.1f} kNm; "
                f"A = {b.plan.area:.2f} m²")))
    k = int(part.argmin())
    rows.append(compared(
        "Part of the base that presses", "NBR 6122, 7.6.2", float(part[k]),
        PRESSED, unit="%", slack=1e-3, used=None if part[k] >= PRESSED
        - 1e-3 else PRESSED / max(part[k], 1e-6)))
    _steady(b, t, own, base, rows, part)
    return most


def _steady(b: Base, t, own, base, rows, part) -> None:
    """Turning over about each side, sliding and lifting."""
    at = np.array(base.exterior.coords)
    held = (np.maximum(t[:, 0], 0) + own) / foot.HELPS
    lift = float(-t[:, 0].min())
    if lift > 0:
        rows.append(compared(
            "Its weight against what lifts it", "NBR 6122, 6.2.1.1.2",
            own / foot.HELPS, foot.PUSHES * lift, unit="kN", slack=.01,
            used=foot.PUSHES * lift * foot.HELPS / own))
    worst = 0.0
    for p, q in zip(at, at[1:]):
        way = (q - p) / max(math.dist(p, q), 1e-9)
        out = np.array((way[1], -way[0]))
        if out @ p < 0:
            out = -out
        turns = foot.PUSHES * (t[:, 1:3] @ out)
        worst = max(worst, float((turns / (held * (p @ out))).max()))
    if worst > .02:
        rows.append(compared(
            "Turning over", "NBR 6122, 6.2.1.1.2", worst, 1.0, False, "",
            slack=1e-3, used=worst))
    push = np.hypot(t[:, 3], t[:, 4])
    if push.max() < 1.0:
        return
    rough = b.soil.get("friction")
    k = int((push / held).argmax())
    if not rough:
        rows.append(Check(
            "Sliding", "NBR 6122, 6.2.1.1.2", UNVERIFIED, float(push[k]),
            unit="kN", note=tr("say the friction of the ground: Calculation "
                               "› Project Criteria › Foundation soil")))
        return
    takes = held[k] * rough / foot.GROUND + b.soil.get("grip", 0.0) * float(
        part[k]) * b.plan.area / foot.GROUND
    rows.append(compared(
        "Sliding", "NBR 6122, 6.2.1.1.2", foot.PUSHES * float(push[k]),
        float(takes), False, "kN", slack=.01, used=foot.PUSHES * float(
            push[k]) / float(takes)))


# ---- footings: what they ask for ----------------------------------------------------------------------

@dataclass
class Asked:
    """The steel of a footing along one direction, all across it."""

    way: np.ndarray
    #: At the bottom and on top: the moment, the steel, m², and the band it
    #: goes in, ``(from, to)`` across.
    low: float
    high: float
    m_low: float
    m_high: float
    d: float
    wide: tuple


def ways_of(b: Base) -> tuple:
    """The two directions of the bars: along the longest side, and square to
    it; of a footing with several columns, along them."""
    if len(b.posts) > 1:
        far = max(((p.at, q.at) for p in b.posts for q in b.posts),
                  key=lambda e: math.dist(*e))
        way = far[1] - far[0]
    else:
        box = np.array(b.plan.minimum_rotated_rectangle.exterior.coords)
        sides = np.diff(box, axis=0)[:2]
        way = sides[int(np.hypot(*sides.T).argmax())]
    way = way / np.hypot(*way)
    if way[0] < -1e-6 or abs(way[0]) < 1e-6 and way[1] < 0:
        way = -way
    return way, np.array((-way[1], way[0]))


def _pressed(b: Base) -> list:
    """The plane of the net pressure under each ultimate combination: its own
    weight goes straight to the ground, but where without it the footing
    would turn over."""
    t = _loads(b, "ultimate")
    c = np.array(b.plan.centroid.coords[0])
    base = shapely.transform(b.plan, lambda p: p - c)
    seen: dict = {}
    out = []
    for n, mx, my, *_h in t:
        key = round(n, 1), round(mx, 1), round(my, 1)
        if key not in seen:
            seen[key] = foot.pressure(base, n, mx, my) if n > 0 else None
            if seen[key] is None and n + b.weight > 0:
                seen[key] = foot.pressure(base, n + b.weight, mx, my)
        out.append(seen[key])
    return out


def bent(b: Base, way, planes, face: float = .35) -> tuple:
    """The moments across ``way``: ``(at, the most, the least)`` at places
    along it, of all the combinations, each from what is beyond; at a column,
    from that part of it from its middle."""
    c = np.array(b.plan.centroid.coords[0])
    at = np.array(b.plan.exterior.coords) @ way
    spots = set(np.arange(at.min() + .05, at.max(), .10))
    inside = []
    for p in b.posts:
        side = p.sides(way)[0]
        mid = float(p.at @ way)
        inside.append((mid - face * side, mid + face * side))
        spots |= {mid - face * side, mid + face * side}
    spots = sorted(x for x in spots if not any(
        lo + 1e-6 < x < hi - 1e-6 for lo, hi in inside))
    low, high = np.zeros(len(spots)), np.zeros(len(spots))
    seen: dict = {}
    for k, plane in enumerate(planes):
        if plane is None or id(plane) in seen:
            continue
        seen[id(plane)] = True
        for j, x in enumerate(spots):
            _v, m = foot.bending(plane, way, x - float(c @ way))
            for p in b.posts:
                off = float(p.at @ way) - x
                if off > 0:
                    f = p.ultimate[k]
                    m -= f[2] * off + float(f[3:5] @ way) + float(
                        f[:2] @ way) * b.h
            low[j], high[j] = max(low[j], m), min(high[j], m)
    return np.array(spots), low, -high


def _beside_beam(b: Base, way, planes) -> np.ndarray:
    """What bends a footing at the boundary across its strap beam: from 0.15
    of the beam within its face (Bastos, 1.10.4)."""
    c = np.array(b.plan.centroid.coords[0])
    half = .35 * min(s[3] for s in b.straps)
    out = [0.0]
    for plane in {id(p): p for p in planes if p is not None}.values():
        for sign in (1, -1):
            at = float((b.posts[0].at - c) @ way) * sign + half
            out.append(foot.bending(plane, way * sign, at)[1])
    return np.array(out)


def bands_of(b: Base, ask: Asked) -> list[tuple]:
    """Of a footing under several columns, the strips across it that each one
    bends, half a depth past its faces: ``(post, from, to, steel)`` (Bastos,
    1.12.2)."""
    if len(b.posts) < 2:
        return []
    way = ask.way
    along = np.array((way[1], -way[0]))
    full = float(np.ptp(np.array(b.plan.exterior.coords) @ way))
    at = np.array(b.plan.exterior.coords) @ along
    out = []
    for p in b.posts:
        inner, side = p.sides(way)
        mid = float(p.at @ along)
        lo, hi = (max(mid - side / 2 - ask.d / 2, at.min()), min(
            mid + side / 2 + ask.d / 2, at.max()))
        m = float(p.ultimate[:, 2].max()) / full * (
            (full - inner) / 2) ** 2 / 2
        out.append((p, lo, hi, foot.tie(m, ask.d)))
    return out


def asked(b: Base) -> tuple:
    """What the footing asks for along its two directions."""
    planes = _pressed(b)
    out = []
    held = [(s[5].at - b.posts[0].at) / math.dist(s[5].at, b.posts[0].at)
            for s in b.straps]
    for k, way in enumerate(ways_of(b)):
        d = b.d - .012 * k
        if held and all(abs(float(h @ way)) > .7 for h in held):
            low = high = np.zeros(1)      # the beam takes it that way
        elif held:
            low, high = _beside_beam(b, way, planes), np.zeros(1)
        else:
            _x, low, high = bent(b, way, planes)
        across = np.array(b.plan.exterior.coords) @ np.array((-way[1],
                                                              way[0]))
        wide = float(across.min()), float(across.max())
        m_low, m_high = float(low.max()), float(high.max())
        # On top, between columns, it bends as a beam as wide as it is.
        top, _p, _x = cs.flexure(b.concrete, code.fyd("CA-50"), m_high,
                                 wide[1] - wide[0], d)
        out.append(Asked(way, foot.tie(m_low, d), float(top), m_low, m_high,
                         d, wide))
    return tuple(out)


# ---- the bars of a footing ------------------------------------------------------------------------------

@dataclass
class Rods:
    """Equal bars drawn point by point."""

    use: str
    steel: str
    d: float
    lines: list
    host: int
    apart: float = 0.0

    @property
    def area(self) -> float:
        return len(self.lines) * code.area(self.d) * code.YIELD[
            self.steel] / code.YIELD["CA-50"]

    @property
    def kg(self) -> float:
        return sum(float(np.linalg.norm(np.diff(np.asarray(v), axis=0),
                                        axis=1).sum()) for v in self.lines
                   ) * code.area(self.d) * STEEL


@dataclass
class Design:
    rods: list
    verdict: Verdict | None = None
    left: list = field(default_factory=list)

    @property
    def kg(self) -> float:
        return sum(r.kg for r in self.rods)

    @property
    def hours(self) -> float:
        return sum(r.kg * HOURS.get(round(r.d, 4), .1) for r in self.rods)

    @property
    def marks(self) -> int:
        return len({(r.steel, r.d, r.use) for r in self.rods})

    def cost(self, prices: dict | None = None) -> float:
        p = prices or {}
        steel = p.get("steel") or 1.0
        hour = p.get("labour") if p.get("steel") else None
        return (self.kg + MARK_KG * self.marks) * steel + self.hours * (
            hour or HOUR_KG * steel)


def bends_of(b: Base, layer: int) -> tuple:
    """How the two ends of the bars of a way are bent, as the user has it:
    the one they begin at and the one they go to."""
    said = b.rules["bend"]
    return tuple(said[2 * layer:2 * layer + 2]) if isinstance(
        said, (list, tuple)) else (said, said)


def _top_at(b: Base, x: float, y: float) -> float:
    """How high the concrete is over the bottom at a place of a footing."""
    if b.flat is None:
        return b.h
    p, part = Point(x, y), 1.0
    ring = np.array(b.plan.exterior.coords)[:, :2]
    for u, v in zip(ring, ring[1:]):
        edge = LineString([u, v])
        run = edge.distance(b.flat)
        if run > 1e-6:
            go = (v - u) / max(np.hypot(*(v - u)), 1e-9)
            off = abs(float(go[0] * (y - u[1]) - go[1] * (x - u[0])))
            part = min(part, off / run)
    return b.edge + (b.h - b.edge) * part if not b.flat.contains(p) else b.h


def _under_top(b: Base, line, d: float) -> list:
    """A bar with its upright ends under the cover of the top."""
    return [(x, y, min(z, b.z[0] + _top_at(b, x, y) - b.cover - d / 2))
            for x, y, z in line]


def _across(b: Base, way, wide: tuple, count: int, z: float, bend,
            other=None) -> list:
    """``count`` bars along ``way`` from face to face, spread over the band
    ``wide``, their ends bent: ``bend`` has the points past the end,
    ``(back, up)`` each, and ``other`` those of the end they go to when they
    are not the same."""
    room = b.plan.buffer(-b.cover - .006, join_style="mitre")
    side = np.array((-way[1], way[0]))
    low, high = wide[0] + b.cover, wide[1] - b.cover
    out = []
    for k in range(count):
        v = low + (high - low) * ((k + .5) / count)
        p = side * v
        cut = LineString([p - way * 1e3, p + way * 1e3]).intersection(room)
        for g in shapely.get_parts(cut):
            if g.length < .20:
                continue
            a, e = np.array(g.coords)[[0, -1]]
            if (e - a) @ way < 0:
                a, e = e, a
            first = [(*(a + way * back), z + up) for back, up in bend][::-1]
            last = [(*(e - way * back), z + up) for back, up in (
                bend if other is None else other)]
            out.append([*first, (*a, z), (*e, z), *last])
    return out


def _mesh(b: Base, ask: Asked, area: float, bars, z: float, top: bool,
          use: str, layer: int) -> Rods | None:
    """The bars of one direction, from the sizes of the work."""
    wide = ask.wide[1] - ask.wide[0]
    best = None
    for steel, d in bars:
        if d < THIN - 1e-6:
            continue
        one = code.area(d) * code.YIELD[steel] / code.YIELD["CA-50"]
        count = max(math.ceil(area / one - 1e-3), math.ceil(
            (wide - 2 * b.cover) / FAR - 1e-6), 2)
        apart = (wide - 2 * b.cover) / count
        if apart < NEAR - 1e-6 and d < bars[-1][1] - 1e-6:
            continue
        hold = code.basic_anchorage(b.concrete, steel, d, not top)
        up = max(b.edge - 2 * b.cover - .02, .10)
        rest = max(hold - up, 0.0)
        if top:
            up, rest = -min(max(hold * .7, 10 * d), b.h - 2 * b.cover), 0.0
        lean = _lean(b)
        both = []
        for said in bends_of(b, layer) if not top else (-1.0, -1.0):
            if said >= 0:                 # as the user has it
                both.append([(0.0, min(up, said))] if said > 1e-6 else [])
                continue
            bend = [(0.0, up)]
            if rest > .02 and not top:
                on = min(rest, _aba(b, ask.way) * .8)
                bend.append((on * math.cos(lean), up + on * math.sin(lean)))
            both.append(bend)
        lines = _across(b, ask.way, ask.wide, count, z + (
            -1 if top else 1) * (d / 2 + layer * .012), *both)
        if not top:
            lines = [_under_top(b, v, d) for v in lines]
        got = Rods(use, steel, d, lines, b.pieces[0], round(apart, 4))
        if best is None or got.kg < best.kg - 1e-6:
            best = got
    return best


def _lean(b: Base) -> float:
    """How the top of its sides slopes, radians."""
    run = min((_aba(b, w) for w in ways_of(b)), default=1.0)
    return math.atan2(b.h - b.edge, max(run, .05))


def _aba(b: Base, way) -> float:
    """How far it goes past its columns, the least of the two ends."""
    at = np.array(b.plan.exterior.coords) @ way
    ends = [(float(p.at @ way) - p.sides(way)[0] / 2, float(p.at @ way)
             + p.sides(way)[0] / 2) for p in b.posts]
    if not ends:
        return .5
    return max(min(min(e[0] for e in ends) - float(at.min()), float(
        at.max()) - max(e[1] for e in ends)), .05)


def _starters(b: Base) -> list[Rods]:
    """The bars that go up from the footing into each column: beside its own
    ones, held down here and lapped there."""
    out = []
    for p in b.posts:
        if p.bars is None or not len(p.bars):
            continue
        foot_ = b.z[0] + b.cover + .030
        c, rules = p.at, getattr(
            b, "starter", None) or calc_criteria.SUGGESTED["column"]["starter"]
        for d in sorted({round(float(v), 4) for v in p.bars[:, 2]},
                        reverse=True):
            lb = code.basic_anchorage(b.concrete, p.steel, d, True)
            there = code.basic_anchorage(p.concrete or b.concrete, p.steel, d,
                                         True)
            lap = code.compression_lap(there, d, p.eased)
            if p.pull:
                lap = max(lap, code.tension_lap(there, d, 1.0, used=p.pull))
            leg = max(code.hook_leg(p.steel, d), rules["bend"] or min(
                lb * .25, .30))
            lines = []
            for x, y, own in p.bars:
                if abs(own - d) > 2e-4:
                    continue
                out_ = np.array((x, y)) - c
                out_ = out_ / max(np.hypot(*out_), 1e-6)
                beside = np.array((x, y)) - out_ * (0.0 if p.top else d)
                lines.append([(*(beside + out_ * leg), foot_), (
                    *beside, foot_), (*beside, p.top or b.z[1] + math.ceil(
                        lap * 100) / 100)])
            out.append(Rods("starter", p.steel, d, lines, b.pieces[0]))
        d = float(p.bars[:, 2].max())
        thin = float(p.bars[:, 2].min())
        side = min(p.sides((1.0, 0.0)))
        steel, t, apart, many = starter_hoops(rules, d, thin, side, p.steel)
        rings = [] if rules["hoops"] == "none" else _rings(p, b, d, apart,
                                                           many)
        if rings:
            out.append(Rods("ring", steel, t,
                            rings, b.pieces[0], round(apart, 3)))
    return out


def starter_hoops(rules: dict, d: float, thin: float, side: float, steel: str
                  ) -> tuple:
    """The stirrups of starter bars by the criteria: ``(steel, diameter, how
    far apart, how many of them or 0)``. ``d`` and ``thin`` are the thickest
    and the thinnest of the bars, ``side`` the least of the column."""
    t, apart = {"code": (max(.005, d / 4), code.column_stirrups(
        side, thin, steel)), "own": (rules["d"], rules["apart"])}.get(
            rules["hoops"], (.005, .20))
    t = next(v for v in (.005, .0063, .008, .010, .0125) if v >= t - 1e-6)
    return "CA-60" if t < .0055 else "CA-50", t, apart, 3 if rules[
        "hoops"] == "three" else 0


def _rings(p: Post, b: Base, d: float, apart: float, many: int) -> list:
    """The stirrups that keep the starters in place inside the footing, so
    far ``apart``, or so ``many``."""
    xy = MultiPoint(p.bars[:, :2]).convex_hull
    if xy.geom_type != "Polygon":
        return []
    ring = [(*q, 0.0) for q in xy.buffer(-d / 2, join_style="mitre")
            .exterior.coords]
    low, top = b.cover + .06, b.h - b.cover
    if many:
        apart = (top - .01 - low) / (many - 1)
    n = many or max(int((b.h - 2 * b.cover) / apart), 2)
    return [[(x, y, b.z[0] + low + k * apart) for x, y, _z in ring]
            for k in range(n) if low + k * apart < top]


# ---- footings: the checks -------------------------------------------------------------------------------

def _steel(rods, use: str, way) -> tuple:
    """The steel of a use along a direction, how deep it is held, the
    thickest bar and the distance between them."""
    area, d, apart, leg = 0.0, 0.0, 0.0, math.inf
    for r in rods:
        if r.use != use:
            continue
        mine = [v for v in r.lines if abs(float(_flat(v)[2] @ way)) > .95]
        if mine:
            area += len(mine) * code.area(r.d) * code.YIELD[r.steel] \
                / code.YIELD["CA-50"]
            d = max(d, r.d)
            apart = max(apart, r.apart)
            leg = min(leg, _flat(mine[0])[3])
    return area, d, apart, leg


def _within(rods, way, lo: float, hi: float) -> float:
    """The bottom steel along ``way`` in a strip across it."""
    along = np.array((way[1], -way[0]))
    area = 0.0
    for r in rods:
        if r.use not in ("mesh", "mesh_more"):
            continue
        for v in r.lines:
            p, _q, go, _rest = _flat(v)
            if abs(float(go @ way)) > .95 and lo - .01 <= float(
                    p[:2] @ along) <= hi + .01:
                area += code.area(r.d)
    # The strip has as many as its width takes, not as the rule falls.
    for r in rods:
        if r.use == "mesh" and r.lines and abs(float(_flat(r.lines[0])[
                2] @ way)) > .95:
            return max(area, code.area(r.d) / r.apart * (hi - lo) + sum(
                q.area for q in rods if q.use == "mesh_more" and abs(float(
                    _flat(q.lines[0])[2] @ way)) > .95 and lo - .05 <= float(
                        _flat(q.lines[0])[0][:2] @ along) <= hi + .05))
    return area


def _flat(line) -> tuple:
    """The lying part of a bar: its two ends, the way it goes, and how long
    what follows its end is."""
    p = np.asarray(line, float)
    way = np.hypot(*np.diff(p[:, :2], axis=0).T)
    k = int(way.argmax())
    go = (p[k + 1] - p[k])[:2]
    rest = float(np.linalg.norm(np.diff(p[k + 1:], axis=0), axis=1).sum()) \
        if len(p) > k + 2 else 0.0
    return p[k], p[k + 1], go / max(np.hypot(*go), 1e-9), rest


def verify(b: Base, rods) -> Verdict:
    """A foundation and its bars held against what stands on it."""
    if b.kind == "strip":
        from core import calc_strips
        return calc_strips.verify(b, rods)
    if b.why:
        return Verdict(b, [Check("Strength of the piece", "", UNVERIFIED,
                                 unit="", note=b.why)])
    if b.kind == "cap":
        return _cap(b, rods)
    if b.kind == "caisson":
        return _caisson(b, rods)
    if b.plain:
        return _bare(b)
    rows: list = []
    most = _on_ground(b, rows)
    _sized(b, rows)
    want = asked(b)
    told = {}
    stiff = _stiff(b)
    for name, ask in zip(("along", "across"), want):
        way = ask.way
        have, d, apart, leg = _steel(rods, "mesh", way)
        low = max(ask.low, OTHER * max(w.low for w in want))
        rows.append(compared(
            "Bottom steel of the footing", "17.2.2, 22.6.4", have, low,
            unit="cm²", slack=1e-6 + .001 * low, used=_used(low, have),
            note=tr("{m} kNm on {w} m", m=_n(ask.m_low), w=_n(
                ask.wide[1] - ask.wide[0], 2)), how=(
                    f"As = Md/(0,85·d·fyd) = {_n(ask.m_low * 100, 0)}/(0,85·"
                    f"{_n(ask.d * 100)}·43,48) = {_n(ask.low * 1e4, 2)} "
                    "cm²")))
        if apart:
            rows.append(compared(
                "Distance between the bars of the footing", "20.1", apart,
                FAR, False, slack=2e-3))
            hold = code.basic_anchorage(b.concrete, "CA-50", d, True)
            aba = _aba(b, way)
            rows.append(compared(
                "Bars held at the edge of the footing", "22.6.4.1.1",
                leg if aba <= b.h else leg + aba - b.h, hold * min(
                    _used(low, have), 1.0), slack=5e-3))
        for p, lo, hi, need in bands_of(b, ask) if name == "across" else ():
            got = _within(rods, way, lo, hi)
            rows.append(compared(
                "Bottom steel across the footing at a column", "17.2.2", got,
                need, unit="cm²", slack=1e-6 + .001 * need, used=_used(
                    need, got), note=tr("{name}, on {w} m", name=p.name,
                                        w=_n(hi - lo, 2))))
        if ask.m_high > .02 * ask.m_low and ask.high > 1e-6:
            top, *_rest = _steel(rods, "top", way)
            rows.append(compared(
                "Top steel of the footing", "17.2.2", top, ask.high,
                unit="cm²", slack=1e-6 + .001 * ask.high, used=_used(
                    ask.high, top), note=tr("{m} kNm between the columns",
                                            m=_n(ask.m_high))))
        told[name] = ask
    _pressed_struts(b, rows)
    if not stiff:
        _flexible(b, want, rods, rows)
    rows.append(Check(
        "The footing is stiff" if stiff else "The footing is flexible",
        "22.6.1", PASS, unit="", note=tr(
            "its height is a third of what it goes past the columns, or more")
        if stiff else tr("it was held against shear and punching")))
    _held(b, rows)
    for strap in b.straps:
        _strap(b, strap, rods, rows, told)
    return Verdict(b, rows, most, told)


def _sized(b: Base, rows) -> None:
    """Its sides and its corners."""
    box = np.array(b.plan.minimum_rotated_rectangle.exterior.coords)
    side = min(np.hypot(*np.diff(box, axis=0)[:2].T))
    rows.append(compared("Least side of a footing", "NBR 6122, 7.7.1",
                         float(side), b.rules["side"]))
    if b.angle < 89.0:
        # No code gives the least: it is told, by what the user asked.
        if b.angle < b.rules["corner"] - .1:
            rows.append(Check(
                "Sharpest corner of the footing, degrees", "", UNVERIFIED,
                b.angle, b.rules["corner"], unit="", note=tr(
                    "sharper than that the bars do not reach it")))


# ---- footings of plain concrete ------------------------------------------------------------------------

def _pressed_on(b: Base, rows) -> None:
    """The concrete under each column, pressed on a part of the top alone
    (21.2.1), with what plain concrete takes."""
    top = b.flat if b.flat is not None else b.plan
    for p in b.posts:
        c, sides = p.plan.centroid, sorted(_sides_of(p.plan))
        # Of no more than twice as long as it is wide.
        small = p.plan.area * min(1.0, 2 * sides[0] / sides[1])
        low, high = 1.0, 3.3
        for _k in range(20):
            mid = (low + high) / 2
            grown = affinity.scale(p.plan, mid, mid, origin=c)
            low, high = (mid, high) if top.buffer(1e-3).contains(
                grown) else (low, mid)
        takes = small * low * b.concrete.fcd / PLAIN
        n = float(p.ultimate[:, 2].max())
        rows.append(compared(
            "Concrete pressed under the column", "21.2.1", takes, n,
            unit="kN", slack=.01, used=n / takes, note=p.name))


def _at_faces(b: Base, way, planes) -> list[tuple]:
    """At each face of each column across ``way``: what pulls the bottom and
    the top, kNm, the shear, and the section there (:func:`_cut_through`)."""
    c = np.array(b.plan.centroid.coords[0])
    out = []
    for sign in (1, -1):
        go = np.asarray(way) * sign
        for p in b.posts:
            x = float(p.at @ go) + p.sides(way)[0] / 2
            low = high = shear = 0.0
            for k, plane in enumerate(planes):
                if plane is None:
                    continue
                v, m = foot.bending(plane, go, x - float(c @ go))
                for q in b.posts:
                    off = float(q.at @ go) - x
                    if off > 0:
                        f = q.ultimate[k]
                        v -= f[2]
                        m -= f[2] * off + float(f[3:5] @ go) + float(
                            f[:2] @ go) * b.h
                low, high, shear = (max(low, m), max(high, -m), max(
                    shear, abs(v)))
            out.append((low, high, shear, _cut_through(b, go, x)))
    return out


def _cut_through(b: Base, way, at: float) -> tuple:
    """The section of a footing across ``way``, ``at`` along it: its area and
    its moduli, of the bottom and of the top. Cast against the ground, with
    no lean concrete, its lowest 5 cm do not count (24.5.3)."""
    side = np.array((-way[1], way[0]))

    def across(plan) -> float:
        cut = LineString([way * at - side * 1e3, way * at + side * 1e3])
        return plan.intersection(cut).length
    wide = across(b.plan)
    top = min(across(b.flat), wide) if b.flat is not None else wide
    low = 0.0 if b.rules.get("laid") else .05
    ring = Polygon([(-wide / 2, low), (wide / 2, low), (wide / 2, b.edge), (
        top / 2, b.h), (-top / 2, b.h), (-wide / 2, b.edge)])
    parts = foot.spread(shapely.transform(ring, lambda p: p - (
        0.0, ring.centroid.y)))
    y = ring.centroid.y
    return ring.area, parts[2, 2] / (y - low), parts[2, 2] / (b.h - y)


def _bare(b: Base) -> Verdict:
    """A footing of plain concrete: steep enough for the column to spread in
    it, and its concrete alone against what bends and cuts it (NBR 6118, 24;
    NBR 6122, 7.8.2)."""
    rows: list = []
    most = _on_ground(b, rows)
    _sized(b, rows)
    _pressed_on(b, rows)
    rows.append(Check("Concrete of a footing with no bars", "24.3", PASS if
                      b.concrete.grade <= PLAIN_GRADES[1] else FAIL,
                      b.concrete.grade, PLAIN_GRADES[1], False, ""))
    past = 0.0
    for way in ways_of(b):
        at = np.array(b.plan.exterior.coords) @ way
        for p in b.posts:
            mid, half = float(p.at @ way), p.sides(way)[0] / 2
            for end, sign in ((at.min(), -1), (at.max(), 1)):
                if len(b.posts) == 1 or all(
                        (float(q.at @ way) - mid) * sign < 1e-6
                        for q in b.posts):
                    past = max(past, (end - mid) * sign - half)
    lean = math.degrees(math.atan2(b.h, max(past, 1e-6)))
    rows.append(compared(
        "Slope from the column to the edge, degrees", "NBR 6122, 7.8.2", lean,
        BLOCK, unit="", slack=.05, used=math.tan(math.radians(BLOCK))
        / math.tan(math.radians(min(lean, 89.9)))))
    rows.append(compared("Mean height of a footing with no bars", "24.6.2",
                         (b.h + b.edge) / 2, THICK))
    pull = .85 * b.concrete.fctd / PLAIN
    cut = .30 * b.concrete.fctd / PLAIN
    planes = _pressed(b)
    told = {}
    for name, way in zip(("along", "across"), ways_of(b)):
        faces = _at_faces(b, way, planes)
        stress, m, _a = max(((max(low / under, high / over), max(
            low, high), area) for low, high, _v, (area, under, over)
            in faces), key=lambda f: f[0])
        rows.append(compared(
            "Pull in the concrete of the footing", "24.5.2.2", pull, stress,
            unit="MPa", slack=1e-3, used=stress / pull, note=tr(
                "{m} kNm at the face of the column", m=_n(m)), how=(
                f"σ = M/W = {_n(stress / 1000, 2)} MPa ≤ 0,85·fctd = "
                f"{_n(pull / 1000, 2)} MPa")))
        v, area = max(((v, c[0]) for _l, _h, v, c in faces),
                      key=lambda f: f[0] / f[1])
        rows.append(compared(
            "Shear in the concrete of the footing", "24.6.2", area * cut, v,
            unit="kN", slack=.01, used=v / (area * cut)))
        told[name] = Asked(way, 0.0, 0.0, max(f[0] for f in faces), max(
            f[1] for f in faces), b.h, (0.0, 0.0))
    _held(b, rows)
    return Verdict(b, rows, most, told)


def _pressed_struts(b: Base, rows) -> None:
    """The struts at the face of each column (19.5.3.1)."""
    worst = max(b.posts, key=lambda p: p.ultimate[:, 2].max()
                / p.plan.exterior.length)
    force = float(worst.ultimate[:, 2].max())
    around = shapely.length(worst.plan.exterior.intersection(
        b.plan.buffer(-1e-3)))
    pressed = force / (max(around, 1e-6) * b.d)
    takes = slab.strut(b.concrete)
    rows.append(compared(
        "Struts at the face of the column", "19.5.3.1", takes, pressed,
        unit="MPa", slack=1e-3, used=pressed / takes, note=worst.name,
        how=f"τSd = {_n(force, 0)}/({_n(around * 100, 0)}·"
            f"{_n(b.d * 100)}) kN/cm²"))


def _stiff(b: Base) -> bool:
    """Whether it is a third as high as it goes past its columns, on both
    sides of each (22.6.1)."""
    for name, way in zip(("along", "across"), ways_of(b)):
        at = np.array(b.plan.exterior.coords) @ way
        ends = sorted(float(q.at @ way) for q in b.posts)
        for p in b.posts:
            mid, half = float(p.at @ way), p.sides(way)[0] / 2
            far = max(mid - half - at.min(), at.max() - mid - half)
            if len(b.posts) > 1 and name == "along":
                far = max(ends[0] - at.min(), at.max() - ends[-1]) - half
            if not foot.rigid(b.h, 2 * far, 0.0):
                return False
    return True


def _as_beam(b: Base, ask: Asked) -> cs.Shear | None:
    """A flexible footing under a row of columns and less than 5d wide takes
    shear as a beam, with stirrups (17.4; Bastos, *Sapatas*, 1.12.5)."""
    wide = ask.wide[1] - ask.wide[0]
    if len(b.posts) < 2 or wide >= 5 * ask.d or _stiff(b) or abs(float(
            ways_of(b)[0] @ ask.way)) < .99:
        return None
    return cs.Shear(b.concrete, wide, ask.d)


def _most_shear(b: Base, way, past: float) -> float:
    """The most shear across ``way``, ``past`` the faces of the columns."""
    c = np.array(b.plan.centroid.coords[0])
    worst = 0.0
    for sign in (1, -1):
        for p in b.posts:
            x = float(p.at @ way) * sign + p.sides(way)[0] / 2 + past
            for k, plane in enumerate(_pressed(b)):
                if plane is None:
                    continue
                v, _m = foot.bending(plane, way * sign, x - float(
                    c @ way) * sign)
                v -= sum(q.ultimate[k][2] for q in b.posts
                         if float(q.at @ way) * sign > x)
                worst = max(worst, abs(v))
    return worst


def _flexible(b: Base, want, rods, rows) -> None:
    """Shear at d from the columns and punching at 2d (22.6.2.3)."""
    planes = _pressed(b)
    c = np.array(b.plan.centroid.coords[0])
    for ask in want:
        way = ask.way
        wide = ask.wide[1] - ask.wide[0]
        s = _as_beam(b, ask)
        if s is not None:
            most = _most_shear(b, way, 0.0)
            rows.append(compared(
                "Pressed struts of the footing", "17.4.2.2", most / s.strut,
                1.0, False, "", slack=1e-3, used=most / s.strut))
            ask_for = max(float(s.stirrups(most, "CA-50")), s.least("CA-50"))
            x = np.array(b.plan.exterior.coords) @ way
            got = _hoops_in([r for r in rods if r.use == "foot_hoop"], b,
                            way, x - x.min())
            rows.append(compared(
                "Stirrups of the footing", "17.4.2.2", got, ask_for,
                unit="cm²/m", slack=1e-6 + .001 * ask_for, used=_used(
                    ask_for, got), note=tr("{v} kN at a column", v=_n(
                        most, 0))))
            continue
        worst = _most_shear(b, way, ask.d)
        d = _depth_at(b, ask.d)
        have = _steel(rods, "mesh", way)[0]
        takes = float(slab.shear_alone(b.concrete, d, have / (wide * d),
                                       wide))
        rows.append(compared(
            "Shear of the footing without stirrups", "19.4.1", takes, worst,
            unit="kN", slack=.01, used=worst / takes))
    d = _depth_at(b, b.d)
    ratio = math.sqrt(max(np.prod([_steel(rods, "mesh", w.way)[0] / (
        (w.wide[1] - w.wide[0]) * d) for w in want]), 1e-9))
    for p in b.posts:
        rows.append(punched(
            p, b.plan, b.d, d, ratio, b.concrete, lambda ring, k: planes[
                k].over(shapely.transform(ring, lambda q: q - c))[0]
            if planes[k] is not None else 0.0))


def punched(p: Post, plan, d: float, there: float, ratio: float, concrete,
            under) -> Check:
    """A column against punching at 2d from it, or as far as there is footing
    (19.5.3.2; nearer than 2d, by 2d over how far it is: Bastos, *Sapatas*,
    Eq. 1.21): ``there`` is the depth at that place and ``under(ring, k)``
    what the ground takes within it."""
    at = np.array(plan.exterior.coords)
    far = min(shapely.distance(p.plan, LineString(e)) for e in zip(
        at, at[1:]))
    away = min(2 * d, max(far, .3 * d))
    ring = p.plan.buffer(away, 24)
    line = ring.exterior.intersection(plan.buffer(1e-6))
    around = slab.Around(p.plan, plan, there, away, (), line, line)
    worst = max(around.stress(max(f[2] - under(ring, k), 0.0), tuple(f[3:5]))
                for k, f in enumerate(p.ultimate))
    takes = min(slab.alone(concrete, there, ratio) * 2 * d / away,
                .5 * .6 * (1 - concrete.grade / 250) * concrete.fcd)
    return compared(
        "Punching of the footing", "19.5.3.2", takes, worst, unit="MPa",
        slack=1e-3, used=worst / takes, note=p.name)


def _depth_at(b: Base, d: float) -> float:
    """The depth at 2d from the column: that of its sides when the top
    slopes down to them."""
    return d if b.edge >= b.h - 1e-6 else max(b.edge - (b.h - d), .05)


def _held(b: Base, rows) -> None:
    """The bars of the columns held in the footing (22.6.4.1.2)."""
    for p in b.posts:
        if p.wall:
            continue
        if p.bars is None or not len(p.bars):
            rows.append(Check(
                "Bars of the column held in the foundation", "22.6.4.1.2",
                UNVERIFIED, note=tr("{name} has no bars yet", name=p.name)))
            continue
        d = float(p.bars[:, 2].max())
        lb = code.basic_anchorage(b.concrete, p.steel, d, True)
        # Pressed, they are held with no hook, by as much of their steel as is
        # asked for there (9.4.2.1, 9.4.2.5).
        rows.append(compared(
            "Bars of the column held in the foundation", "22.6.4.1.2",
            b.h - b.cover - .030, code.anchorage(lb, d, used=min(
                p.asked, 1.0)), note=p.name))


# ---- the strap beam ---------------------------------------------------------------------------------------

def strap_forces(b: Base, strap) -> tuple:
    """Along a strap beam from the outer face of the footing: the places, the
    least and the most moment and shear of all the combinations."""
    _piece, _a, _e, _w, _h, inner, _last = strap
    p = b.posts[0]
    way = inner.at - p.at
    long = float(np.hypot(*way))
    way = way / long
    at = np.array(b.plan.exterior.coords) @ way
    start, stop = float(at.min()), float(at.max())
    mid = float(p.at @ way)
    half = p.sides(way)[0] / 2
    far = mid + long
    x = np.unique(np.concatenate([np.linspace(start, far, 200), [
        mid - half, mid + half, stop]]))
    t = b.total("ultimate")
    r = t[:, 0] + _brought(b, "ultimate")[:, next(
        k for k, s in enumerate(b.straps) if s is strap)]
    v, m = [], []
    for k, n in enumerate(t[:, 0]):
        got = foot.along(x, [(start, stop, r[k] / (stop - start)), (
            mid - half, mid + half, -n / (2 * half))])
        # What the column turns it with, all from its axis on.
        turn = float(b.posts[0].ultimate[k, 3:5] @ way
                     + b.posts[0].ultimate[k, :2] @ way * b.h)
        v.append(got[0])
        m.append(got[1] + np.where(x > mid, turn, 0.0))
    return x - start, np.array(v), np.array(m)


def _strap(b: Base, strap, rods, rows, told) -> None:
    """The beam that ties a footing at the boundary to an inner column
    (Bastos, *Sapatas*, 1.10)."""
    piece, _a, _e, wide, high, inner, _last = strap
    x, v, m = strap_forces(b, strap)
    d = high - b.cover - .015
    top = float(-m.min())
    need, _p, deep = cs.flexure(b.concrete, code.fyd("CA-50"), max(top, 0),
                                wide, d)
    least = code.least_ratio(b.concrete) * wide * high
    need = max(float(need), least)
    way = (inner.at - b.posts[0].at) / math.dist(inner.at, b.posts[0].at)
    mine = [r for r in rods if r.host == piece]
    have = _steel(mine, "strap_top", way)[0]
    note = tr("{m} kNm, tied to {name}", m=_n(top), name=inner.name)
    rows.append(compared(
        "Top steel of the strap beam", "17.2.2", have, need, unit="cm²",
        slack=1e-6 + .001 * need, used=_used(need, have), note=note))
    _half_way(b, strap, mine, x, m, d, least, rows)
    rows.append(compared("Neutral axis of the strap beam", "14.6.4.3",
                         float(deep), cs.DEEPEST, False, ""))
    s = cs.Shear(b.concrete, wide, d)
    most = float(np.abs(v).max())
    rows.append(compared(
        "Pressed struts of the strap beam", "17.4.2.2", most / s.strut, 1.0,
        False, "", slack=1e-3, used=most / s.strut))
    hoops = [r for r in mine if r.use == "strap_hoop"]
    end = float(np.ptp(np.array(b.plan.exterior.coords) @ way))
    for near, zone in ((True, x <= end + 1e-6), (False, x > end)):
        if not zone.any():
            continue
        ask = max(float(s.stirrups(np.abs(v[:, zone]).max(), "CA-50")),
                  s.least("CA-50"))
        got = _hoops_in(hoops, b, way, x[zone])
        rows.append(compared(
            "Stirrups of the strap beam", "17.4.2.2", got, ask,
            unit="cm²/m", slack=1e-6 + .001 * ask, used=_used(ask, got),
            note=tr("under the footing") if near else tr(
                "from the footing to the column")))
    told["strap", piece] = x, v, m
    # What it takes off the inner column counts by half (5.7).
    relief = _brought(b, "rare")[:, next(
        k for k, s in enumerate(b.straps) if s is strap)]
    _pulled_up(strap, relief, rows)
    k = int((relief / np.maximum(inner.rare[:, 2], 1e-6)).argmax())
    rows.append(Check(
        "Relief of the inner column", "NBR 6122, 5.7", PASS, RELIEF * float(
            relief[k]), unit="kN", note=tr(
                "half of it, at the most, is taken off what goes to the "
                "footing of {name}; here nothing is", name=inner.name)))


def _half_way(b: Base, strap, mine, x, m, d: float, least: float, rows
              ) -> None:
    """The bars on top of a strap beam past where some of them stop, as a
    tie."""
    wide, inner = strap[3], strap[5]
    way = (inner.at - b.posts[0].at) / math.dist(inner.at, b.posts[0].at)
    start = float((np.array(b.plan.exterior.coords) @ way).min())
    tops = [(float(np.max(np.asarray(v)[:, :2] @ way)), r)
            for r in mine if r.use == "strap_top" for v in r.lines]
    far = max((u for u, _r in tops), default=0.0)
    short = [(u, r) for u, r in tops if u < far - .30]
    if not short:
        return
    end, r = min(short, key=lambda s: s[0])
    hold = code.basic_anchorage(b.concrete, r.steel, r.d, code.good_bond(
        strap[4], strap[4] - .05))
    rest = x + start >= end - hold - d
    need, _p, _x = cs.flexure(b.concrete, code.fyd("CA-50"), max(float(
        -m[:, rest].min()), 0), wide, d)
    need = max(float(need), least)
    have = sum(code.area(q.d) * code.YIELD[q.steel] / code.YIELD["CA-50"]
               for u, q in tops if u >= far - .30)
    rows.append(compared(
        "Top steel of the half that only ties", "17.2.2, 18.3.2.3.1", have,
        need, unit="cm²", slack=1e-6 + .001 * need, used=_used(need, have)))


def _legs(r: Rods) -> int:
    """Upright legs of one stirrup."""
    p = np.asarray(r.lines[0], float)
    up = np.abs(np.diff(p[:, 2])) > .5 * np.ptp(p[:, 2])
    return int(up.sum())


def _hoop_worth(steel: str, d: float) -> float:
    """What a leg of a stirrup is worth in steel CA-50, which is as much as
    any may take (NBR 6118, 17.4.2.2)."""
    return code.area(d) * min(1.0, code.fyd(steel) / code.fyd("CA-50"))


def _hoop_sizes(b: Base) -> list:
    return sorted((q for q in b.hoops or [(
        "CA-50", d) for d in (.0063, .008, .010, .0125)] if q[1] >= .005
        - 1e-6), key=lambda q: (_hoop_worth(*q), q[1]))


def _hoops_in(hoops, b, way, x) -> float:
    """The steel of the stirrups on a metre in a part of a strap beam."""
    start = float((np.array(b.plan.exterior.coords) @ way).min())
    # Rings side by side, each with its legs, are one stirrup.
    there: dict = {}
    for r in hoops:
        for line in r.lines:
            at = round(float(np.asarray(line)[0, :2] @ way) - start, 2)
            if x.min() - .01 <= at <= x.max() + .01:
                there[at] = there.get(at, 0.0) + _legs(r) * _hoop_worth(
                    r.steel, r.d)
    if len(there) < 2:
        return 0.0
    return float(np.median(list(there.values())) / np.median(np.diff(sorted(
        there))))


# ---- the design of a footing ---------------------------------------------------------------------------------

def design(b: Base, criteria) -> Design:
    """The bars of a foundation."""
    if b.kind == "strip":
        from core import calc_strips
        return calc_strips.design(b, criteria)
    if b.kind == "raft":
        from core import calc_raft
        return calc_raft.design(b, criteria)
    if b.why:
        return Design([], verify(b, []), [b.why])
    if b.kind == "cap":
        return _cap_bars(b, criteria)
    if b.kind == "caisson":
        return _caisson_bars(b)
    if b.plain:
        rods = _starters(b)
        return Design(rods, _bare(b))
    bars = criteria.bars("foundation_main")
    want = asked(b)
    rods, left = [], []
    for k, ask in enumerate(want):
        low = max(ask.low, OTHER * max(w.low for w in want))
        got = _mesh(b, ask, low * 1.001, bars, b.z[0] + b.cover, False,
                    "mesh", k)
        if got is None:
            left.append(b.name)
            continue
        rods += [got, *_banded(b, ask, got)]
        if ask.m_high > .02 * ask.m_low and ask.high > 1e-6:
            top = _mesh(b, ask, ask.high * 1.001, bars, b.z[1] - b.cover,
                        True, "top", k)
            if top is not None:
                rods.append(top)
                rods.append(_held_up(b, want[1 - k], top))
        beam = _as_beam(b, ask)
        if beam is not None:
            rods.append(_foot_hoops(b, ask, beam))
    if b.rules["top"]:
        rods += top_mesh(b, want, bars[0], FAR, [r for r in rods if r.use in (
            "top", "spread")])
    if b.rules["belt"]:
        rods.append(_belt(b, 0.0, rods))
    for strap in b.straps:
        rods += _strap_bars(b, strap, criteria)
    rods += _starters(b)
    out = Design(rods, None, left)
    out.verdict = verify(b, rods)
    return out


def top_mesh(b: Base, want, bar: tuple, apart: float, there=()) -> list[Rods]:
    """A mesh on top, asked for by the user and not by a moment, in the ways
    that have none ``there``; bent down at its ends."""
    steel, d = bar
    flat = b if b.flat is None else Base(**{
        **vars(b), "plan": b.flat.buffer(.02, join_style="mitre")})
    out = []
    for k, ask in enumerate(want):
        if any(abs(float(_flat(r.lines[0])[2] @ ask.way)) > .95
               for r in there if r.lines):
            continue
        side = np.array(flat.plan.exterior.coords) @ np.array(
            (-ask.way[1], ask.way[0]))
        wide = float(side.min()), float(side.max())
        size = wide[1] - wide[0] - 2 * b.cover
        n = max(math.ceil(size / apart - 1e-6), 2)
        lines = _across(flat, ask.way, wide, n, b.z[1] - b.cover - d / 2
                        - k * d, [(0.0, -min(.15, b.h - 2 * b.cover))])
        if lines:
            out.append(Rods("top", steel, d, lines, b.pieces[0], round(
                size / n, 4)))
    return out


def _foot_hoops(b: Base, ask: Asked, s: cs.Shear) -> Rods:
    """The stirrups of a footing that takes shear as a beam, side by side
    across it."""
    v = _most_shear(b, ask.way, 0.0)
    need = max(float(s.stirrups(v, "CA-50")), s.least("CA-50")) * 1.001
    side = np.array((-ask.way[1], ask.way[0]))
    lo, hi = ask.wide[0] + b.cover, ask.wide[1] - b.cover
    between = code.beam_legs(s.d, v > .20 * s.strut)
    apart = code.beam_stirrups(s.d, v > .67 * s.strut)
    legs = math.ceil((hi - lo) / between) + 1
    legs += legs % 2
    for steel, t in _hoop_sizes(b):
        step = max(min(legs * _hoop_worth(steel, t) / need, apart), .05)
        if step >= .10:
            break
    at = np.linspace(lo, hi, legs)
    ends = np.array(b.plan.exterior.coords) @ ask.way
    first, last = ends.min() + b.cover + .03, ends.max() - b.cover - .03
    n = math.ceil((last - first) / (math.floor(step * 100) / 100))
    low, top = b.z[0] + b.cover, b.z[1] - b.cover
    lines = [[(*(ask.way * u + side * w), z) for w, z in (
        (at[k], low), (at[k + 1], low), (at[k + 1], top), (at[k], top), (
            at[k], low))] for u in np.linspace(first, last, n + 1)
        for k in range(0, legs, 2)]
    return Rods("foot_hoop", steel, t, lines, b.pieces[0], round(
        (last - first) / n, 4))


def _banded(b: Base, ask: Asked, mesh: Rods) -> list[Rods]:
    """More bars across a footing under several columns, near each of
    them."""
    if abs(float(ways_of(b)[1] @ ask.way)) < .99:
        return []
    out = []
    for _p, lo, hi, need in bands_of(b, ask):
        lack = need * 1.001 - code.area(mesh.d) / mesh.apart * (hi - lo)
        if lack <= 0:
            continue
        n = math.ceil(lack / code.area(mesh.d))
        z = float(np.asarray(mesh.lines[0])[1][2]) + mesh.d + .002
        # Turned: the band is measured the other way of the bars' side.
        side = np.array((-ask.way[1], ask.way[0]))
        along = -side
        wide = sorted((float((along * v) @ side) for v in (lo, hi)))
        part = Base(**{**vars(b), "cover": .02})
        out.append(Rods("mesh_more", mesh.steel, mesh.d, _across(
            part, ask.way, tuple(wide), n, z, [(0.0, .10)]), b.pieces[0],
            round((hi - lo) / n, 3)))
    return out


def _held_up(b: Base, ask: Asked, top: Rods) -> Rods:
    """The bars across those on top, a fifth of them (20.1)."""
    size = float(np.ptp(np.array(b.plan.exterior.coords) @ np.array(
        (-ask.way[1], ask.way[0]))))
    area = max(.2 * top.area, code.SECONDARY_LEAST * size)
    n = max(math.ceil(area / code.area(.008)), math.ceil(
        size / code.SECONDARY_APART))
    return Rods("spread", "CA-50", .008, _across(
        b, ask.way, ask.wide, n, b.z[1] - b.cover - top.d - .006,
        [(0.0, -.10)]), b.pieces[0], round(size / n, 3))


def _pulled_up(strap, relief, rows) -> None:
    """An inner column the beam lifts more than it brings down: its footing
    holds all of that (NBR 6122, 5.7)."""
    inner, last = strap[5:]
    net = relief - inner.rare[:, 2]
    if last is None or net.max() <= 0:
        return
    pull = foot.PUSHES * float(net.max())
    held = last.weight / foot.HELPS
    rows.append(compared(
        "The inner footing holds what lifts it", "NBR 6122, 5.7", held, pull,
        unit="kN", slack=.01, used=pull / held, note=inner.name))


def _strap_bars(b: Base, strap, criteria) -> list[Rods]:
    """The bars of a strap beam: those on top go round under the column of
    the boundary, the stirrups are closer under the footing."""
    piece, _a, _e, wide, high, inner, _last = strap
    x, v, m = strap_forces(b, strap)
    way = (inner.at - b.posts[0].at) / math.dist(inner.at, b.posts[0].at)
    side = np.array((-way[1], way[0]))
    d = high - b.cover - .015
    need, _p, _x = cs.flexure(b.concrete, code.fyd("CA-50"), max(
        float(-m.min()), 0), wide, d)
    least = code.least_ratio(b.concrete) * wide * high
    need = max(float(need), least) * 1.001
    start = float((np.array(b.plan.exterior.coords) @ way).min())
    middle = float(b.posts[0].at @ side)
    a, e = start + b.cover + .01, float(inner.at @ way) + inner.sides(
        way)[0] / 2 - .03
    top, low = b.z[1] - b.cover - .008, b.z[1] - high + b.cover + .008
    out = []
    room = wide - 2 * b.cover - .02

    def at(u, w, z):
        return (*(way * u + side * (middle + w)), z)
    for steel, s in criteria.bars("foundation_beam"):
        n = max(math.ceil(need / code.area(s) - 1e-3), 2)
        gap = code.clear_between(s, b.aggregate)
        row = int((room + gap) / (s + gap))
        if row >= 2 and n <= 2 * row:
            break
    # Those a tie needs go on to the inner column; the others stop where the
    # moment has fallen, a depth and their anchorage past it (18.3.2.3.1).
    whole, stop = n, e
    if b.rules["halves"]:
        half = (float(b.posts[0].at @ way) + float(inner.at @ way)) / 2
        rest = x + start >= half - d
        less, _p, _x = cs.flexure(b.concrete, code.fyd("CA-50"), max(
            float(-m[:, rest].min()), 0), wide, d)
        whole = min(max(math.ceil(max(float(less), least) * 1.001
                                  / code.area(s) - 1e-3), 2), n)
        stop = half + code.basic_anchorage(
            b.concrete, steel, s, code.good_bond(high, high - .05))
    lines = []
    for k in range(n):
        layer, i = divmod(k, row)
        many = min(n - layer * row, row)
        w = 0.0 if many == 1 else -room / 2 + room * i / (many - 1)
        z = top - s / 2 - layer * (s + .02)
        # The ones that go on are at the corners first.
        rank = min(i, many - 1 - i) * 2 + (i > many - 1 - i) + layer * row
        on = rank < whole or stop > e - .30
        lines.append([at(a, w, max(z - min(high - 2 * b.cover, 35 * s),
                                   low)), at(a, w, z), *([at(e, w, z), at(
                                       e, w, z - max(.15, 10 * s))] if on
                                       else [at(stop, w, z)])])
    out.append(Rods("strap_top", steel, s, lines, piece))
    n = max(math.ceil(least / code.area(.0125) - 1e-3), 2)
    out.append(Rods("strap_low", "CA-50", .0125, [[at(a, w, low + .15), at(
        a, w, low), at(e, w, low), at(e, w, low + .15)] for w in (
            np.linspace(-room / 2, room / 2, n))], piece))
    # The skin, and the seam beside the top ones: 0.4 of them (Bastos, 5.4).
    skin = max(code.least_skin(wide, high) if high > code.BEAM_SKIN else 0.0,
               .2 * n * code.area(s))
    many = max(math.ceil(skin / code.area(.008)), math.ceil(
        (high - .2) / .20))
    out.append(Rods("strap_side", "CA-50", .008, [
        [at(a, w, z), at(e, w, z)] for z in np.linspace(
            low, top, many + 2)[1:-1] for w in (-room / 2, room / 2)],
        piece, .20))
    end = float((np.array(b.plan.exterior.coords) @ way).max())
    shear = cs.Shear(b.concrete, wide, d)
    for lo, hi in ((a + .02, end), (end, e - .05)):
        if hi - lo < .15:
            continue
        zone = (x >= lo - start - .02) & (x <= hi - start + .02)
        most = float(np.abs(v[:, zone]).max())
        ask = max(float(shear.stirrups(most, "CA-50")), shear.least("CA-50"))
        for legs, steel, t in ((n, *q) for n in (2, 4, 6)
                               for q in _hoop_sizes(b)):
            apart = max(min(legs * _hoop_worth(steel, t) / ask, code.beam_stirrups(
                d, most > .67 * shear.strut)), .05)
            if apart >= .08 and (wide - 2 * b.cover) / (
                    legs - 1) <= code.beam_legs(d, most > .20 * shear.strut):
                break
        apart = math.floor(apart * 100) / 100
        n = max(math.ceil((hi - lo) / apart), 1)
        lines = []
        for u in np.linspace(lo, hi, n + 1):
            for k in range(legs // 2):
                half = room / 2 + .008 - k * room / legs
                ring = [(-half, low - .008), (half, low - .008), (
                    half, top + .004), (-half, top + .004), (
                        -half, low - .008)]
                lines.append([at(u, w, z) for w, z in ring])
        out.append(Rods("strap_hoop", steel, t, lines, piece, round(
            (hi - lo) / n, 4)))
    return out


# ---- caps on piles ------------------------------------------------------------------------------------------

def _middle(b: Base) -> np.ndarray:
    return np.array([p.at for p in b.piles], float).mean(0)


def _reactions(b: Base, kind: str) -> np.ndarray | None:
    """What each pile takes, by combination, with the weight of the cap;
    None when they do not hold a moment across them."""
    t = b.total(kind)
    c, mid = np.array(b.plan.centroid.coords[0]), _middle(b)
    own = max(b.weight, OWN * b.dead) * (1.4 if kind == "ultimate" else 1.0)
    off = c - mid
    at = np.array([p.at for p in b.piles], float)
    if len(at) == 1:
        return t[:, :1] + own
    out = []
    for n, mx, my, *_h in t:
        m = np.array((mx, my)) + n * off
        try:
            out.append(foot.shared(at, n + own, *m))
        except foot.Unheld:
            line = at - mid
            way = line[int(np.hypot(*line.T).argmax())]
            way = way / np.hypot(*way)
            out.append(foot.shared(at, n + own, *((m @ way) * way)))
    return np.array(out)


def _hogs(b: Base, way) -> float:
    """What the piles that are pulled bend a cap with, its top pulled, at the
    faces of what stands on it, with the weight past them; kNm."""
    if len(b.piles) < 2:
        return 0.0
    down = np.maximum(-_reactions(b, "ultimate"), 0.0)
    if down.max() <= 0:
        return 0.0
    at = np.array([p.at for p in b.piles], float) @ way
    ring = np.array(b.plan.exterior.coords)
    over = np.concatenate([np.array(p.plan.exterior.coords) @ way
                           for p in b.posts])
    wide = float(np.ptp(ring @ np.array((-way[1], way[0]))))
    out = 0.0
    for sign in (1, -1):
        face = float((sign * over).max())
        arm = np.maximum(sign * at - face, 0.0)
        past = max(float((sign * (ring @ way)).max()) - face, 0.0)
        m = float((down @ arm).max())
        if m > 0:
            out = max(out, m + 1.4 * CONCRETE * b.h * wide * past ** 2 / 2)
    return out


def _top_need(b: Base, way) -> float:
    """The steel on top of a cap whose piles are pulled, m²."""
    m = _hogs(b, way)
    wide = float(np.ptp(np.array(b.plan.exterior.coords) @ np.array(
        (-way[1], way[0]))))
    need, _p, _x = cs.flexure(b.concrete, code.fyd("CA-50"), m, wide,
                              b.h - b.cover - .02)
    return max(float(need), code.least_ratio(b.concrete) * wide * b.h) \
        if m > 0 else 0.0


def _loose(b: Base) -> float:
    """The moment, characteristic, that the piles in a line do not hold: the
    beams that tie the cap take it."""
    at = np.array([p.at for p in b.piles], float) - _middle(b)
    if len(at) == 1:
        t = b.total("rare")
        return float(np.hypot(t[:, 1], t[:, 2]).max())
    if np.linalg.matrix_rank(at, tol=1e-3) > 1:
        return 0.0
    way = at[int(np.hypot(*at.T).argmax())]
    way = way / np.hypot(*way)
    t = b.total("rare")
    return float(np.abs(t[:, 1:3] @ np.array((-way[1], way[0]))).max())


def _cap_depth(b: Base) -> float:
    """From the top of the cap to the middle of its ties, over the heads of
    the piles."""
    return b.h - max(b.embedment + .02, b.cover) - .015


def _carries(b: Base, piles, rows, rods) -> None:
    """What each pile takes against what the ground lets it, and the pile
    itself (NBR 6122, 8.6.3, Table 4)."""
    rare = _reactions(b, "rare")
    ult = _reactions(b, "ultimate")
    said = [calc_criteria.of_pile(b.soil, p) for p in piles]
    known = [j for j, r in enumerate(said) if r.get("pile")]
    if len(known) < len(piles):
        j = max(set(range(len(piles))) - set(known), key=lambda j: rare[
            :, j].max())
        rows.append(Check(
            "Load of a pile", "NBR 6122, 6.2.1.2", UNVERIFIED, float(
                rare[:, j].max()), unit="kN", note=tr(
                    "say what these piles take: {name}: Calculation › "
                    "Project Criteria › Foundation soil", name=pile_name(
                        piles[j]))))
    if known:
        limit = np.full(rare.shape, np.inf)
        for j in known:
            r = said[j]
            limit[:, j] = np.where(b.windy, min(r.get(
                "wind") or math.inf, WIND * r["pile"]), r["pile"])
        k, j = np.unravel_index((rare / limit).argmax(), rare.shape)
        rows.append(compared(
            "Load of a pile", "NBR 6122, 6.2.1.2", float(rare[k, j]), float(
                limit[k, j]), False, "kN", slack=.01, used=float(
                    rare[k, j] / limit[k, j])))
    # Of those that are pulled, the one with the least to spare.
    lows = rare.min(0)
    j = max(range(len(piles)), key=lambda j: (
        max(-lows[j], 0) / (said[j].get("pull") or 1e-9)))
    low = float(lows[j])
    if low < 0:
        pull = said[j].get("pull")
        rows.append(compared(
            "Pull on a pile", "NBR 6122, 6.2.1.2", -low, pull, False, "kN",
            slack=.01, used=-low / pull) if pull else Check(
                "Pull on a pile", "NBR 6122, 6.2.1.2", UNVERIFIED, -low,
                unit="kN", note=tr("say what pulls a pile out")))
    pile = max(piles, key=lambda p: p.long)
    made = CAST.get(pile.kind)
    if made is None:
        rows.append(Check(
            "The pile itself", "NBR 6122, 8.6", UNVERIFIED, unit="",
            note=tr("its strength comes from its maker")))
        return
    grade, gamma = _pile_concrete(b, made)
    if grade is None:
        rows.append(Check("The pile itself", "NBR 6122, Table 4", FAIL,
                          unit="", note=tr("this kind is not used in this "
                                           "class of exposure")))
        return
    for own, forces in zip(piles, ult.T):
        _itself(b, own, made, float(forces.max()), float(-forces.min()),
                grade, gamma, rods, rows, "The pile itself")
    _unseen(b, rows)


def _itself(b: Base, pile: Pile, made: str, most: float, pull: float,
            grade: float, gamma: float, rods, rows, name: str) -> None:
    """A pile or a shaft pressed and pulled, with the bars it has."""
    mine = [r for r in rods if r.use == "pile" and r.host == pile.piece]
    have = sum(r.area for r in mine)
    down = max(min((pile.z[1] - float(np.asarray(v)[:, 2].min())
                    for r in mine for v in r.lines), default=0.0), 0.0)
    into = min((float(np.asarray(v)[:, 2].max()) - pile.z[1] for r in mine
                for v in r.lines), default=0.0)
    area = math.pi * pile.size ** 2 / 4 if pile.round else pile.size ** 2
    steel, long = foot.pile_steel(made, pile.size, most, grade, gamma)
    takes = foot.pile_takes(pile.size, grade, gamma, min(
        have, MOST * area) if not long else 0.0, pile.round)
    rows.append(compared(
        name, "NBR 6122, 8.6.3, Table 4", most, takes, False, "kN",
        slack=.5, used=most / takes, note=tr(
            "C{grade}, γc {gamma}; {steel} cm² {long}", grade=grade,
            gamma=_n(gamma), steel=_n(have * 1e4), long=tr(
                "in the first {m} m", m=_n(down)))))
    need = steel
    if pull > 0:                          # all along, up to the cap
        need, long = max(steel, pull / code.fyd("CA-50")), 0.0
        rows.append(compared(
            "Bars of the pile that is pulled", "NBR 6118, 17.2.2", have,
            pull / code.fyd("CA-50"), unit="cm²", slack=1e-7, used=_used(
                pull / code.fyd("CA-50"), have), note=tr(
                    "{f} kN up", f=_n(pull))))
        d = max((r.d for r in mine), default=.010)
        rows.append(compared(
            "Bars of the pile held in the cap", "9.4.2", max(into, 0.0),
            code.basic_anchorage(b.concrete, "CA-50", d, True) * min(
                pull / code.fyd("CA-50") / max(have, 1e-9), 1.0),
            slack=5e-3))
    rows.append(compared(
        "Bars of the pile", "NBR 6122, Table 4", have, need, unit="cm²",
        slack=1e-7 + .001 * need, used=_used(need, have)))
    rows.append(compared(
        "Bars of the pile, how far down", "NBR 6122, Table 4", down,
        min(long or pile.long - .20, pile.long - .20), slack=.02))
    if need > MOST * area:
        rows.append(Check(
            "Most steel in a pile", "17.3.5.3.2", FAIL, need, MOST * area,
            False, "cm²", used=need / MOST / area, note=tr(
                "a thicker pile, or more of them")))


def _unseen(b: Base, rows) -> None:
    """What hangs on what the user says of the ground round the piles."""
    if not b.soil.get("sound"):
        rows.append(Check(
            "Ground that settles round the piles, or leaves them free",
            "NBR 6122, 5.8, 8.6.1", UNVERIFIED, unit="", note=tr(
                "say that it does neither, or work out the negative friction "
                "and the second order apart: Calculation › Project Criteria "
                "› Foundation soil")))


#: How the engine calls the piles cast in the ground, and Table 4.
CAST = {"Bored": "bored_dry", "ContinuousFlightAuger": "auger",
        "Caisson": "caisson", "Micro": "micro"}


def _pile_concrete(b: Base, made: str) -> tuple:
    row = code.PILES[made][0 if b.exposure <= 2 else 1]
    return row if row else (None, None)


def _bands(b: Base) -> tuple:
    """The struts of the worst combination and, by band of piles, the force
    that pulls it, of all of them: ``(struts, {(a, b): force}, forces)``."""
    ult = _reactions(b, "ultimate")
    own = 1.4 * max(b.weight, OWN * b.dead) / len(b.piles)
    d = _cap_depth(b)
    at = [p.at for p in b.piles]
    column = shapely.union_all([p.plan for p in b.posts])
    if column.geom_type != "Polygon":
        column = column.convex_hull
    size = b.piles[0].size
    top = b.total("ultimate")[:, 0]
    bands: dict = {}
    worst = None
    for row, n in zip(ult, top):
        # With a moment, as if every pile had the most (Bastos, *Blocos*, 8).
        n = max(n, len(at) * (float(row.max()) - own))
        got = foot.struts(at, np.maximum(row, 0), column, d, size, max(n, 0))
        for p, q, f in got.ties:
            bands[p, q] = max(bands.get((p, q), 0.0), f)
        if worst is None or got.pile + got.column > worst.pile \
                + worst.column:
            worst = got
    if len(at) == 2:
        bands = {k: f * foot.TWO for k, f in bands.items()}
    return worst, bands, ult


def _cap(b: Base, rods) -> Verdict:
    """A cap by struts and ties (22.7)."""
    rows: list = []
    if not b.piles:
        return Verdict(b, [Check("Strength of the piece", "", UNVERIFIED,
                                 unit="", note=tr("no piles under it"))])
    _carries(b, b.piles, rows, rods)
    push = np.hypot(*b.total("rare")[:, 3:5].T)
    if push.max() > 1.0:
        rows.append(Check(
            "Push on the piles of the cap", "NBR 6122, 8.4.2", UNVERIFIED,
            float(push.max() / len(b.piles)), unit="kN", note=tr(
                "on each pile: what the ground gives sideways asks for its "
                "spring; raked piles or tie beams take it")))
    loose = _loose(b)
    if loose > 1.0:
        rows.append(Check(
            "Moment the piles in a line do not hold", "NBR 6122, 8.5.6.1",
            UNVERIFIED, loose, unit="kNm", note=tr(
                "the beams that tie the cap take it: they are designed as "
                "beams")))
    worst, bands, _ult = _bands(b)
    angles = [a for a in worst.angles if a is not None]
    if angles:
        rows.append(compared(
            "Struts of the cap, degrees", "22.7.2.1", min(angles), foot.FLAT,
            unit="", slack=.1, note=tr(
                "deeper than 55° it works as if it were at 55°")))
    top, low = foot.strut_most(b.concrete, len(b.piles))
    rows.append(compared(
        "Struts at the column", "22.7.3", worst.column, top, False, "MPa",
        slack=1e-3, used=worst.column / top))
    rows.append(compared(
        "Struts over the piles", "22.7.3", worst.pile, low, False, "MPa",
        slack=1e-3, used=worst.pile / low))
    fy = code.fyd("CA-50")
    most = max(bands.values(), default=0.0)
    for (p, q), f in bands.items():
        have = _band_steel(b, rods, p, q)
        need = f / fy
        if f > 1e-3 * most:
            rows.append(compared(
                "Bars of the cap over its piles", "22.7.4.1.1", have, need,
                unit="cm²", slack=1e-6 + .001 * need, used=_used(need, have),
                note=tr("{f} kN from pile to pile", f=_n(f))))
    if len(b.piles) > 1:
        _cap_more(b, rods, bands, rows)
    for way in ways_of(b):
        need = _top_need(b, way)
        if need > 0:
            have = _steel(rods, "top", way)[0]
            rows.append(compared(
                "Top bars of the cap over the piles that are pulled",
                "17.2.2", have, need, unit="cm²", slack=1e-6 + .001 * need,
                used=_used(need, have)))
    _held(b, rows)
    if len(b.piles) == 2:
        need = .00075 * _hoop_width(b)
        have = min((_hoop_worth(r.steel, r.d) / r.apart for r in rods if r.use == "hoop" and r.apart),
            default=0.0)
        rows.append(compared(
            "Stirrups of the cap, in each face", "Bastos, 6.4", have, need,
            unit="cm²/m", slack=1e-6 + .001 * need, used=_used(need, have)))
    worst_first: dict = {}

    def bad(c) -> tuple:
        return c.result == FAIL, c.result == UNVERIFIED, c.used or 0
    for c in rows:                        # the worst of each
        if c.name not in worst_first or bad(c) > bad(worst_first[c.name]):
            worst_first[c.name] = c
    return Verdict(b, list(worst_first.values()), None, {
        "bands": bands, "struts": worst})


def _band_steel(b: Base, rods, p: int, q: int) -> float:
    """The bars that go from one pile over another."""
    a, e = (np.array(b.piles[k].at, float) for k in (p, q))
    way = (e - a) / math.dist(a, e)
    side = np.array((-way[1], way[0]))
    area = 0.0
    for r in rods:
        if r.use != "band":
            continue
        for v in r.lines:
            x, y, go, _rest = _flat(v)
            if abs(float(go @ way)) < .99 or abs(float((x[:2] - a) @ side)) \
                    > .6 * b.piles[p].size + .05:
                continue
            ends = sorted((float(x[:2] @ way), float(y[:2] @ way)))
            if ends[0] <= float(a @ way) + .01 and ends[1] >= float(
                    e @ way) - .01:
                area += code.area(r.d)
    return area


def _cap_more(b: Base, rods, bands, rows) -> None:
    """The mesh, the hanging bars, those of the sides and of the top
    (22.7.4.1.2 to 22.7.4.1.5)."""
    whole = sum(bands.values()) / code.fyd("CA-50")
    side = max(bands.values(), default=0.0) / code.fyd("CA-50")
    if len(b.piles) > 2:
        for way in ways_of(b):
            have = _steel(rods, "mesh", way)[0]
            rows.append(compared(
                "Mesh of the cap", "22.7.4.1.2", have, .2 * side,
                unit="cm²", slack=1e-6, used=_used(.2 * side, have)))
    far = max((math.dist(b.piles[p].at, b.piles[q].at) for p, q in bands),
              default=0.0)
    if far > 3 * b.h:
        rows.append(Check(
            "Hanging bars of the cap", "22.7.4.1.3", UNVERIFIED, far, 3
            * b.h, False, note=tr("the piles are farther apart than three "
                                  "times its height")))
    hold = 0.0
    for r in rods:
        if r.use == "band":
            hold = max(hold, code.basic_anchorage(b.concrete, r.steel, r.d,
                                                  True))
    if hold:
        # From the inner face of the pile to the end, bent up there (Bastos,
        # 6.5).
        size = b.piles[0].size
        ring = b.plan.exterior
        room = min(ring.distance(Point(p.at)) for p in b.piles)
        into = room + size / 2 - b.cover
        have = sum(_band_steel(b, rods, *k) for k in bands)
        want = .7 * hold * min(_used(whole, have), 1.0)
        rows.append(compared(
            "Bars held over the piles", "22.7.4.1.1", into, want,
            slack=5e-3))


def _cap_bars(b: Base, criteria) -> Design:
    """The bars of a cap: bands over the piles, a mesh, the sides and the
    top."""
    if not b.piles:
        return Design([], _cap(b, []), [b.name])
    rods: list = []
    fy = code.fyd("CA-50")
    bars = criteria.bars("foundation_main")
    z = b.z[0] + max(b.embedment + .02, b.cover)
    size = b.piles[0].size
    room = b.plan.buffer(-b.cover - .006, join_style="mitre")
    if len(b.piles) > 1:
        _worst, bands, _ult = _bands(b)
        most = max(bands.values())
        for n, ((p, q), f) in enumerate(sorted(bands.items())):
            # Bands alike have the same bars.
            f = most if f > .85 * most else max(f, .3 * most)
            a, e = (np.array(b.piles[k].at, float) for k in (p, q))
            way = (e - a) / math.dist(a, e)
            side = np.array((-way[1], way[0]))
            band = 1.2 * size - .04
            for steel, d in [*bars, ("CA-50", .025)]:
                count = max(math.ceil(f / fy / code.area(d) - 1e-3), 2)
                if band / max(count - 1, 1) >= d + code.clear_between(
                        d, b.aggregate) - 1e-6:
                    break
            up = min(b.h - (z - b.z[0]) - b.cover - .02, max(
                .7 * code.basic_anchorage(b.concrete, steel, d, True), .15))
            level = z + d / 2 + (n % 2) * (d + .003)
            spots = []
            for k in range(count):
                mid = a + side * (band * (k / (count - 1) - .5))
                cut = LineString([mid - way * 1e3, mid + way * 1e3]
                                 ).intersection(room)
                spots += [(mid, sorted(float((np.array(q) - a) @ way)
                                       for q in (g.coords[0], g.coords[-1])))
                          for g in shapely.get_parts(cut) if g.length > .30]
            # All of a band are cut alike: as long as its shortest.
            lo = max((t[0] for _m, t in spots), default=0.0)
            hi = min((t[1] for _m, t in spots), default=0.0)
            if lo > -.5 * size or hi < math.dist(a, e) + .5 * size:
                lo, hi = -1e9, 1e9        # that would leave a pile bare
            lines = []
            for mid, (t0, t1) in spots:
                off = float((mid - a) @ way)
                x, y = (mid + way * (t - off) for t in (max(t0, lo), min(
                    t1, hi)))
                lines.append([(*x, level + up), (*x, level), (*y, level), (
                    *y, level + up)])
            rods.append(Rods("band", steel, d, lines, b.pieces[0], round(
                band / max(count - 1, 1), 3)))
        area = most / fy
        if len(b.piles) > 2:
            for k, way in enumerate(ways_of(b)):
                rods.append(_laid(b, way, .25 * area, z + .045 + k * .010,
                                  max(b.h - .25, .15), "mesh"))
        for k, way in enumerate(ways_of(b)):
            rods.append(_laid(b, way, max(.2 * area * (
                2 if len(b.piles) > 2 else 1), _top_need(b, way)), b.z[1]
                - b.cover - .006 - k * .010, -min(b.h - .20, .25), "top"))
        rods.append(_belt(b, max(bands.values()) * len(bands) / fy / 8))
        if len(b.piles) == 2:
            rods.append(_round(b))
    else:
        for k, way in enumerate(ways_of(b)):
            t = float(b.total("ultimate")[:, 0].max())
            # What splits it between the column and the pile (Bastos, 16.4).
            c = b.posts[0].sides(way)[0]
            pull = .25 * t * (1 - min(c, size) / max(c, size))
            rods.append(_laid(b, way, max(pull / fy, .10e-2 * b.plan.area
                                          * .15), z + .006 + k * .010,
                              max(b.h - .20, .15), "mesh"))
        rods.append(_belt(b, 2e-4, rods))
    rods += _starters(b) + _pile_bars(b)
    out = Design(rods)
    out.verdict = _cap(b, rods)
    return out


def _laid(b: Base, way, area: float, z: float, bend: float, use: str
          ) -> Rods:
    """A light mesh along a direction, bent at the ends."""
    across = np.array(b.plan.exterior.coords) @ np.array((-way[1], way[0]))
    wide = float(across.min()), float(across.max())
    size = wide[1] - wide[0]
    for d in (.0063, .008, .010, .0125, .016, .020, .025):
        n = max(math.ceil(area / code.area(d)), math.ceil(size / .20))
        if size / n >= .10:
            break
    return Rods(use, "CA-50", d, _across(b, way, wide, n, z, [(0.0, bend)]),
                b.pieces[0], round(size / n, 3))


def _belt(b: Base, area: float, there=()) -> Rods:
    """The lying bars round the sides, a face's worth of ``area``, inside the
    upright ends of the mesh ``there``."""
    mesh = max((r.d for r in there if r.use == "mesh" and any(
        len(v) > 2 for v in r.lines)), default=0.0)
    mesh += .006 * bool(mesh) + .002
    clear = max(b.edge - 2 * b.cover - .10, .05)
    for d in (.0063, .008, .010, .0125):
        n = max(math.ceil(area / code.area(d)), math.ceil(clear / .20), 2)
        if clear < .08:
            n = 1
        if clear / n >= .08:
            break
    ring = b.plan.buffer(-b.cover - mesh - d / 2,
                         join_style="mitre").exterior
    lines = [[(x, y, b.z[0] + b.cover + .05 + clear * (k + .5) / n)
              for x, y in ring.coords] for k in range(n)]
    return Rods("side", "CA-50", d, lines, b.pieces[0], round(clear / n, 3))


def _hoop_width(b: Base) -> float:
    """How wide a cap is across the line of its piles."""
    way = ways_of(b)[0]
    return float(np.ptp(np.array(b.plan.exterior.coords) @ np.array(
        (-way[1], way[0]))))


def _round(b: Base) -> Rods:
    """The upright stirrups of a cap on two piles: 0.075 % of its width in
    each face (Bastos, 6.4)."""
    way = ways_of(b)[0]
    side = np.array((-way[1], way[0]))
    at = np.array(b.plan.exterior.coords)
    u, v = at @ way, at @ side
    wide = float(np.ptp(v))
    for steel, d in _hoop_sizes(b):
        apart = max(min(math.floor(_hoop_worth(steel, d) / (.00075 * wide) * 100)
                        / 100, .20), .05)
        if apart >= .08:
            break
    a, e = u.min() + b.cover + .02, u.max() - b.cover - .02
    n = max(math.ceil((e - a) / apart), 2)
    lo, hi = v.min() + b.cover, v.max() - b.cover
    z0, z1 = b.z[0] + b.cover, b.z[1] - b.cover
    lines = []
    for x in np.linspace(a, e, n + 1):
        ring = [(lo, z0), (hi, z0), (hi, z1), (lo, z1), (lo, z0)]
        lines.append([(*(way * x + side * w), z) for w, z in ring])
    return Rods("hoop", steel, d, lines, b.pieces[0], round((e - a) / n, 3))


def _pile_bars(b: Base) -> list[Rods]:
    """The bars of the piles, up into the cap, and their spirals."""
    out = []
    ult = _reactions(b, "ultimate")
    for pile, most, pull in zip(b.piles, ult.max(0), -ult.min(0)):
        made = CAST.get(pile.kind)
        if made is None:
            continue
        grade, gamma = _pile_concrete(b, made)
        if grade is None:
            continue
        steel, long = foot.pile_steel(made, pile.size, float(most), grade,
                                      gamma)
        if pull > 0:
            steel, long = max(steel, pull / code.fyd("CA-50")), 0.0
        long = min(long or pile.long - .10, pile.long - .10)
        cover = max(b.cover, PILE_COVER)
        r = pile.size / 2 - cover - .012
        for d in (.010, .0125, .016, .020, .025):
            n = max(math.ceil(steel / code.area(d) - 1e-3), 6 if pile.round
                    else 4)
            if math.tau * r / n >= d + .03:
                break
        lb = code.basic_anchorage(b.concrete, "CA-50", d, True)
        up = min(lb, b.z[1] - b.cover - pile.z[1]) if b.kind == "cap" \
            else -.05
        x, y = pile.at
        turn = np.arange(n) * math.tau / n
        out.append(Rods("pile", "CA-50", d, [[
            (x + r * math.cos(t), y + r * math.sin(t), pile.z[1] + up), (
                x + r * math.cos(t), y + r * math.sin(t), pile.z[1] - long)]
            for t in turn], pile.piece))
        ring = [(x + (r + d / 2 + .0025) * math.cos(t), y + (
            r + d / 2 + .0025) * math.sin(t)) for t in np.linspace(
                0, math.tau, 25)]
        many = max(int(long / .20), 1)
        out.append(Rods("pile_ring", "CA-60", .005, [
            [(p, q, pile.z[1] - .05 - k * long / many) for p, q in ring]
            for k in range(many)], pile.piece, round(long / many, 3)))
    return out


# ---- caissons and piles alone -----------------------------------------------------------------------------------

def _caisson(b: Base, rods) -> Verdict:
    """A caisson, or a pile straight under a column: its base on the ground,
    and its shaft, whose bars are those of Table 4."""
    rows: list = []
    pile = b.piles[0]
    t = b.total("rare")
    area = math.pi * pile.size ** 2 / 4
    own = max(CONCRETE * area * pile.long, OWN * b.dead)
    if pile.kind == "Caisson":
        takes = b.soil.get("pressure")
        base = math.pi * max(pile.bell, pile.size) ** 2 / 4
        most = (t[:, 0] + own) / base
        if not takes:
            rows.append(Check(
                "Pressure under the caisson", "NBR 6122, 8.2.3", UNVERIFIED,
                float(most.max()), unit="kN/m²", note=tr(
                    "say what the ground takes: Calculation › Project "
                    "Criteria › Foundation soil")))
        else:
            limit = allowed(b, takes)
            k = int((most / limit).argmax())
            rows.append(compared(
                "Pressure under the caisson", "NBR 6122, 8.2.3", float(
                    most[k]), float(limit[k]), False, "kN/m²", slack=.01,
                used=float(most[k] / limit[k])))
        _bell(pile, rows)
        grade, gamma = _pile_concrete(b, "caisson")
        ult = b.total("ultimate")[:, 0]
        _itself(b, pile, "caisson", float(ult.max()) + 1.4 * CONCRETE * area
                * pile.long, float(-ult.min()), grade, gamma, rods, rows,
                "The shaft itself")
        _unseen(b, rows)
    else:
        _carries(b, [pile], rows, rods)
    push = np.hypot(t[:, 3], t[:, 4])
    if push.max() > 1.0 or np.hypot(t[:, 1], t[:, 2]).max() > 1.0:
        rows.append(Check(
            "Push and moment at the head of the pile", "NBR 6122, 8.4.2",
            UNVERIFIED, float(push.max()), unit="kN", note=tr(
                "the beams that tie its head take the moment; what goes to "
                "the ground asks for its spring")))
    _held_in_shaft(b, pile, rows)
    return Verdict(b, rows)


def _bell(pile: Pile, rows) -> None:
    """The form of the base of a caisson (NBR 6122, 8.2.3.6.1)."""
    of = pile.bell_ or {}
    out = (pile.bell - pile.size) / 2
    if out <= 1e-3:
        return
    tall = of.get("height") or 0.0
    lean = math.degrees(math.atan2(max(tall - (of.get("foot") or 0.0), 0.0),
                                   out))
    rows.append(compared("Lean of the base of the caisson, degrees",
                         "NBR 6122, 8.2.3.6.1", lean, LEANS, unit="",
                         slack=.1))
    rows.append(compared("Height of the base of the caisson",
                         "NBR 6122, 8.2.3.6.1", tall, TALL, False))


def _held_in_shaft(b: Base, pile: Pile, rows) -> None:
    p = b.posts[0]
    c = Point(pile.at).buffer(pile.size / 2 - b.cover)
    rows.append(Check(
        "The column stands within the shaft", "NBR 6118, 22.7",
        PASS if c.contains(p.plan) else FAIL, unit="", note=tr(
            "else it asks for a cap between them")))


def _caisson_bars(b: Base) -> Design:
    rods = _pile_bars(b) + _starters(b)
    return Design(rods, _caisson(b, rods))


# ---- in the model ---------------------------------------------------------------------------------------------------

def lapped(line, stock: float, lap: float) -> list:
    """A bar longer than those that are sold as pieces that lap, cut in its
    longest straight part."""
    p = np.asarray(line, float)
    runs = np.linalg.norm(np.diff(p, axis=0), axis=1)
    if runs.sum() <= stock + 1e-6:
        return [line]
    k = int(runs.argmax())
    before, long = float(runs[:k].sum()), float(runs[k])
    after = float(runs[k + 1:].sum())
    n = math.ceil((long + before + after - lap) / (stock - lap) - 1e-9)
    each = (long + before + after + (n - 1) * lap) / n
    way = (p[k + 1] - p[k]) / long
    out, u = [], each - before
    out.append([*p[:k + 1], p[k] + way * u])
    for _i in range(n - 2):
        out.append([p[k] + way * (u - lap), p[k] + way * (u - lap + each)])
        u += each - lap
    out.append([p[k] + way * (u - lap), *p[k + 1:]])
    return out


def placed(b: Base, d: Design, types: dict, stock: float = 12.0) -> list:
    """The sets the engine is given (``rebar_place``)."""
    piles = {p.piece for p in b.piles}

    def cut(r) -> list:
        lap = code.tension_lap(code.basic_anchorage(
            b.concrete, r.steel, r.d, True), r.d, 1.0)
        return [v for line in r.lines for v in lapped(line, stock, lap)]
    return [{"host": r.host, "cover": max(
        b.cover, PILE_COVER) if r.host in piles else b.cover,
             "layout": "drawn", "type": types[r.steel, r.d], "spacing": r.apart, "partition": r.use, "bars": [
                 [[round(float(v), 4) for v in p] for p in line]
                 for line in cut(r)]} for r in d.rods if r.lines]


def remade(r: Rods, steel: str, d: float, count: int | None = None) -> Rods:
    """Bars of another size, or as many as ``count`` in the same place: each
    where those there would have it between them."""
    lines = [np.asarray(v, float) for v in r.lines]
    apart = r.apart
    if count and count != len(lines) and len({len(v) for v in lines}) == 1 \
            and len(lines) > 1:
        at = np.linspace(0, len(lines) - 1, count)
        low = np.minimum(at.astype(int), len(lines) - 2)
        apart = r.apart * (len(lines) - 1) / max(count - 1, 1)
        lines = [lines[k] + (lines[k + 1] - lines[k]) * (u - k)
                 for u, k in zip(at, low)]
    return Rods(r.use, steel, d, [[tuple(map(float, p)) for p in v]
                                  for v in lines], r.host, round(apart, 4))


def joined(lines) -> list:
    """Bars whose pieces were lapped (:func:`lapped`), whole again: one that
    goes on in line over the end of another is the same."""
    left = [np.asarray(v, float) for v in lines]
    out = []
    while left:
        bar = left.pop(0)
        going = True
        while going:
            going = False
            for k, o in enumerate(left):
                for p, q in ((bar, o), (o, bar), (bar, o[::-1]), (
                        o[::-1], bar)):
                    if _goes_on(p, q):
                        bar = np.vstack([p[:-1], q[1:]])
                        del left[k]
                        going = True
                        break
                if going:
                    break
        out.append(bar)
    return out


def _goes_on(p, q) -> bool:
    """Whether ``q`` begins over the last of ``p`` and goes on past it."""
    a, b = p[-1] - p[-2], q[1] - q[0]
    u, v = (np.linalg.norm(x) for x in (a, b))
    if u < 1e-6 or v < 1e-6 or a @ b < .9999 * u * v:
        return False
    way = a / u
    off = p[-1] - q[0]
    over = float(off @ way)
    return .10 < over < min(u, v, 2.5) and float(np.linalg.norm(
        off - way * over)) < 2e-3


def read_back(b: Base, sets: dict) -> list[Rods]:
    """The bars the model has in a foundation, those lapped as one."""
    from core.rebar_check import layout_of
    out = []
    hosts = {*b.pieces, *(p.piece for p in b.piles)}
    for n in hosts:
        for s in sets.get(n, ()):
            if layout_of(s) != "Drawn":
                continue
            out.append(Rods(
                s.set.get("partition") or "", s.grade, s.diameter, [
                    np.vstack([v.points, v.points[:1]]) for v in s.bars
                    if v.closed] + joined([v.points for v in s.bars
                                           if not v.closed]), n, s.set[
                                               "layout"]["Drawn"].get(
                                                   "spacing", 0.0)))
    return out
