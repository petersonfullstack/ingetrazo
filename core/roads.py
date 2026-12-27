# SPDX-License-Identifier: GPL-3.0-or-later
"""Roads laid in the ground (Topography ▸ Road).

A road is a group of its own nested in the terrain's group, as a platform is
(:mod:`core.terrain_platform`). What the user gave it is in ``ext["road"]``:
its line in plan with the radius of each bend, its levels along the line and
the parts of its section. From that, CivilCraft's calculations
(:mod:`core.civil`) work out the whole of it and the terrain is made again from
its base with every road laid in: the paving, gutters, curbs and walks are the
road's own geometry; the slopes out to the ground are the terrain's.

Where a road ends on another or crosses it, the later one is levelled to it
and the corners are rounded."""
from __future__ import annotations

import copy
import json
import logging
import math
from functools import lru_cache

import numpy as np
import shapely

from core import civil
from core.history import Command, CommandRejected
from core.i18n import tr
from core.terrain_platform import AddWorkCommand

KEY = "road"

#: A new road: widths and heights in metres, falls and slopes as ratios.
NEW = {
    "start": 0.0, "width": 7.0, "fall": 0.02, "gutter": 0.3,
    "gutter_fall": 0.05, "curb": 0.15, "curb_width": 0.15, "strip": 0.0,
    "walk": 2.0, "walk_fall": 0.02, "left": True, "right": True,
    "cut": 1.0, "fill": 0.667, "radius": 6.0, "step": 5.0, "thick": 0.0,
    # A side without a walk may have a shoulder; the courses under the paving.
    "shoulder": 0.0, "shoulder_fall": 0.05,
    "surface": 0.0, "binder": 0.0, "base": 0.0, "subbase": 0.0,
    # The transition into each bend, and the paving tilted through it.
    "spiral": 0.0, "super": False, "super_most": 0.06,
    # Another section from a station on; more width along a stretch; lanes to
    # turn at a crossing.
    "spans": [], "widths": [], "turns": [],
    # What is painted on it (core.road_marks).
    "line": "dashed", "line_tone": "white", "line_wide": 0.12, "dash": 2.0,
    "dash_room": 4.0, "edges": False, "corner_walks": True,
    "walk_long": 3.0, "walks": [],
}
#: The parts of a road, by what they are made of.
PARTS = {
    "lane": ("Asphalt", "ground/asphalt.png", 1.5),
    "gutter": ("Concrete", "concrete/concrete_smooth.png", 1.5),
    "curb": ("Concrete", "concrete/concrete_smooth.png", 1.5),
    "walk": ("Paving", "floor/paving_concrete.png", 1.2),
    "strip": ("Grass", "ground/grass_lawn.png", 1.5),
    "shoulder": ("Gravel", "ground/gravel.png", 1.5),
}
#: What a section may have of its own from a station on.
OWN = ("width", "left", "right", "walk", "strip", "gutter", "curb",
       "shoulder")
#: The courses under a paving, from the top.
COURSES = (("surface", "Surface course"), ("binder", "Binder course"),
           ("base", "Base"), ("subbase", "Subbase"))
#: What the slopes and the walls of a work are, among the owners.
SLOPE, WALL, PAD, DUG = "slope", "wall", "pad", "dug"


# ---- What a road is ----------------------------------------------------------

def is_road(group) -> bool:
    ext = getattr(group, "ext", None)
    return isinstance(ext, dict) and isinstance(ext.get(KEY), dict)


def roads_of(terrain) -> list:
    return [c for c in getattr(terrain, "children", None) or ()
            if is_road(c)]


def data(road) -> dict:
    return {**NEW, **road.ext[KEY]}


@lru_cache(maxsize=None)
def _texture(file: str) -> str:
    from core.paths import app_root
    return str(app_root() / "resources" / "textures" / "library" / file)


def paint_of(part: str) -> dict:
    name, file, size = PARTS[part]
    return {"color": (1.0, 1.0, 1.0), "mat": tr(name), "texture": {
        "path": _texture(file), "sw": size, "sh": size}}


def _side(d: dict, walked: bool) -> list:
    """The parts of one side from the middle out, as the calculation takes
    them; one without a walk ends at the paving."""
    parts = [{"type": "lane", "w": d["width"] / 2, "slope": d["fall"],
              "layers": [{"name": key, "course": key, "t": d[key]}
                         for key, _name in COURSES if d[key] > 0]}]
    if not walked and d["shoulder"] > 0:
        parts.append({"type": "shoulder", "w": d["shoulder"],
                      "slope": d["shoulder_fall"]})
    if walked:
        if d["gutter"] > 0:
            parts.append({"type": "gutter", "w": d["gutter"],
                          "slope": d["gutter_fall"]})
        if d["curb"] > 0:
            parts.append({"type": "curb", "h": d["curb"],
                          "w": d["curb_width"], "drop": 0})
        if d["strip"] > 0:
            parts.append({"type": "strip", "w": d["strip"],
                          "slope": -d["walk_fall"]})
        if d["walk"] > 0:
            parts.append({"type": "walk", "w": d["walk"],
                          "slope": -d["walk_fall"]})
    parts.append({"type": "daylight", "cut": 1 / d["cut"],
                  "fill": 1 / d["fill"]})
    return parts


def asked(road_id: str, d: dict) -> dict:
    """The road as :mod:`core.civil` takes it."""
    return {
        "id": road_id, "start": d["start"],
        "pis": [{"x": x, "y": y, "r": r, "ls": _spiral(d, k)}
                for k, (x, y, r) in enumerate(d["pis"])],
        "spans": [{"from": s["from"], "parts": _both({**d, **s})}
                  for s in d["spans"]],
        "widths": d["widths"],
        "pvis": [{"sta": p[0], "z": p[1], "L": p[2]}
                 for p in d.get("laid") or d["pvis"]],
        "corridor": {
            "parts": _both(d), "turns": d["turns"],
            "super": {"on": d["super"], "delta": 0.005, "rate": [
                [r, e and min(e, d["super_most"])] for r, e in TILT]},
            "cut": 1 / d["cut"], "fill": 1 / d["fill"], "step": d["step"],
            "radius": d["radius"]}}


#: The tilt a bend is given by its radius (m), the usual table.
TILT = ((2100, None), (1300, 0.02), (800, 0.03), (550, 0.04), (380, 0.05),
        (0, 0.06))


def _both(d: dict) -> dict:
    return {"L": _side(d, d["left"]), "R": _side(d, d["right"])}


def _spiral(d: dict, k: int) -> float:
    """The transition at the bend ``k``: what was asked, or what fits in
    how much the road turns there."""
    if not 0 < k < len(d["pis"]) - 1 or d["spiral"] <= 0:
        return 0.0
    (ax, ay, _q), (bx, by, r), (cx, cy, _s) = d["pis"][k - 1:k + 2]
    turn = abs(math.remainder(math.atan2(cy - by, cx - bx)
                              - math.atan2(by - ay, bx - ax), math.tau))
    return min(d["spiral"], 0.95 * r * turn)


def thick_of(d: dict) -> float:
    """How deep the paving goes: its courses, or what was typed."""
    return sum(d[key] for key, _name in COURSES) or d["thick"]


def at_station(d: dict, sta) -> dict:
    """``d`` with the section it has at the station ``sta``."""
    own = [s for s in d["spans"] if s["from"] <= sta + 1e-6]
    return {**d, **max(own, key=lambda s: s["from"])} if own else d


def levels(d: dict) -> list:
    """``[[station, level, curve, the road it meets there or None]]``: the
    levels it was given and, where it meets a road that was there before,
    that road's — which are not its own to move."""
    return d.get("laid") or [[*p, None] for p in d["pvis"]]


def half_width(d: dict) -> float:
    """From the middle to the outside of the walk."""
    extra = max((w["extra"] for w in d["widths"]), default=0.0)
    return extra + max(sum(p.get("w", 0.0) for p in _side(s, side)[:-1])
                       for s in (d, *({**d, **own} for own in d["spans"]))
                       for side in (s["left"], s["right"]))


def length_of(d: dict) -> float:
    made = civil.call("alignment", road=asked("r", {**d, "pvis": []}))
    return made["length"] if made["ok"] else 0.0


def problems_of(d: dict) -> list:
    """Why the line itself cannot be, in words."""
    made = civil.call("alignment", road=asked("r", {**d, "pvis": []}))
    return [] if made["ok"] else made["problems"]


def levelled(d: dict, key: str) -> dict:
    """``d`` with its levels fitted to its line: a road nobody gave levels
    goes straight from the ground at one end to the ground at the other, and
    one whose line changed length keeps its ends at its ends."""
    d = {**d, "pvis": [list(p) for p in d.get("pvis") or ()]}
    length = length_of(d)
    if length <= 0:
        return d
    first, last = d["start"], d["start"] + length
    ends = civil.call("pointAt", road=asked("r", d), stas=[first, last])
    ground = civil.call("heights", key=key, at=[e[:2] for e in ends])
    if len(d["pvis"]) < 2 or not d.get("given"):
        known = [z for z in ground if z is not None]
        if not known:
            return d
        d["pvis"] = [[first, ground[0] if ground[0] is not None
                      else known[0], 0.0],
                     [last, ground[1] if ground[1] is not None
                      else known[-1], 0.0]]
        return d
    inner = [p for p in d["pvis"][1:-1] if first + 0.5 < p[0] < last - 0.5]
    d["pvis"] = [[first, *d["pvis"][0][1:]], *inner,
                 [last, *d["pvis"][-1][1:]]]
    return d


# ---- The ground as the calculation takes it ---------------------------------

def _up(tris) -> np.ndarray:
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    size = np.linalg.norm(n, axis=1)
    return n[:, 2] > 1e-3 * np.maximum(size, 1e-12)


def send(tris, key: str) -> str:
    from core.site_lay import Soup
    points, index = Soup(tris, np.zeros(len(tris))).indexed()
    return civil.ground(points, index, key)


def _platform_tris(terrain) -> list:
    """``[(platform, its triangles in the terrain's coordinates)]``."""
    from core.site_lay import triangles_of
    from core.terrain_platform import platforms_of
    out = []
    for p in platforms_of(terrain):
        tris, _f = triangles_of(p.mesh)
        out.append((p, placed(p, tris)))
    return out


def placed(group, tris):
    if group.xform is None or not len(tris):
        return tris
    m = np.array(group.xform.data(), dtype=np.float64).reshape(4, 4).T
    return tris @ m[:3, :3].T + m[:3, 3]


def diggers(terrain) -> list:
    """The studies of the terrain that change its ground (a pit, a basin)."""
    from core import site_studies as studies
    return sorted((g for g in studies.studies_of(terrain)
                   if studies.kind_of(g).digs
                   and studies.kind_of(g).digs_now(studies.data(g))),
                  key=lambda g: studies.kind_of(g).last)


def dug_in(group, made=False):
    """The ground a study dug, as a group in its own."""
    from PySide6.QtGui import QMatrix4x4

    from core.group import Group
    found = next((c for c in group.children or ()
                  if isinstance(c.ext, dict) and c.ext.get(DUG)), None)
    if found is None and made:
        found = Group(name=tr("Ground dug"))
        found.ext = {DUG: True}
        found.xform = QMatrix4x4()
        found.component = False
        group.children.append(found)
    return found


def bare(terrain):
    """The triangles of the terrain with no work in it."""
    from core.site_lay import triangles_of
    from core.terrain_platform import base_mesh, has_base, platforms_of
    # (with a base and nothing in it yet, the terrain still is its base)
    mesh = (base_mesh(terrain) if has_base(terrain)
            and (platforms_of(terrain) or roads_of(terrain)
                 or diggers(terrain))
            else terrain.mesh)
    tris, _face = triangles_of(mesh)
    return tris[_up(tris)] if len(tris) else tris


def built(terrain):
    """``(triangles, owner)`` of the terrain with all of its works: each
    owner the uid of a work, or None of what is the terrain's (the ground,
    and the slopes: :func:`_with_slopes`)."""
    from core.site_lay import triangles_of
    tris, _face = triangles_of(terrain.mesh)
    owner = [None] * len(tris)
    parts = [tris]
    for group, more in _platform_tris(terrain):
        parts.append(more)
        owner += [group.uid] * len(more)
    for road in roads_of(terrain):
        more, _f = triangles_of(road.mesh)
        more = placed(road, more)
        parts.append(more)
        owner += [road.uid] * len(more)
    for group in diggers(terrain):
        ground = dug_in(group)
        if ground is not None and ground.mesh.faces:
            more, _f = triangles_of(ground.mesh)
            parts.append(more)
            owner += [group.uid] * len(more)
    tris = np.concatenate(parts)
    up = _up(tris)
    return tris[up], [o for o, good in zip(owner, up) if good]


_KNOWN: dict = {}


def ground_key(terrain, works: bool = False) -> str:
    """The name under which the calculation knows the ground of the terrain
    (``works``: with them), sent when it changed."""
    if works:
        from core.terrain_platform import platforms_of
        stamp = [terrain.mesh._mut_serial, id(terrain.mesh)]
        for c in (*roads_of(terrain), *platforms_of(terrain), *filter(
                None, map(dug_in, diggers(terrain)))):
            stamp += [c.uid, id(c.mesh), c.mesh._mut_serial,
                      None if c.xform is None else tuple(c.xform.data())]
    else:
        from core.terrain_platform import _entry, has_base
        stamp = ([id(_entry(terrain)["base"])] if has_base(terrain)
                 else [id(terrain.mesh), terrain.mesh._mut_serial])
    key = f"{terrain.uid}:{'built' if works else 'bare'}"
    if _KNOWN.get(key) != stamp or not civil.call("knows", key=key):
        send(built(terrain)[0] if works else bare(terrain), key)
        _KNOWN[key] = stamp
    return key


# ---- Laying them ------------------------------------------------------------

def _region(item) -> shapely.Geometry:
    """What a road covers in plan: its slopes' feet, and a hair past its ends
    for the ground to meet it there."""
    ring = [p[:2] for p in item["region"]]
    n = len(ring) // 2
    left, right = ring[:n], ring[n:][::-1]
    (ax, ay), (bx, by) = item["ends"]
    return shapely.make_valid(shapely.Polygon([
        *left, (left[-1][0] + bx, left[-1][1] + by),
        (right[-1][0] + bx, right[-1][1] + by), *right[::-1],
        (right[0][0] + ax, right[0][1] + ay),
        (left[0][0] + ax, left[0][1] + ay)]))


class _Bands:
    """Which part of a road a place is on."""

    def __init__(self, bands, gaps: bool = False) -> None:
        shapes, self.part = [], []
        self.gaps = gaps
        for band in bands:
            inner, outer = band["inner"], band["outer"]
            for k in range(len(inner) - 1):
                shapes.append(shapely.Polygon([
                    inner[k][:2], inner[k + 1][:2], outer[k + 1][:2],
                    outer[k][:2]]))
                self.part.append("lane" if band["open"][k]
                                 and band["open"][k + 1] else band["part"])
        self.tree = shapely.STRtree(shapes)

    def of(self, middles) -> list:
        out = [None] * len(middles)
        who, which = self.tree.query(shapely.points(middles[:, :2]),
                                     predicate="intersects")
        for i, k in zip(who.tolist(), which.tolist()):
            out[i] = out[i] or self.part[k]
        # (between two sections of a road there is a hair of nobody)
        lost = [i for i, part in enumerate(out) if part is None]
        if lost and self.gaps:
            who, which = self.tree.query(
                shapely.points(middles[lost, :2]), predicate="dwithin",
                distance=0.03)
            for i, k in zip(who.tolist(), which.tolist()):
                out[lost[i]] = self.part[k]
        return out


class _Paving:
    """The paving of a road as it is laid: its height at a place, or at the
    nearest of its edge and on with its fall."""

    def __init__(self, tris, fall: float) -> None:
        self.tris, self.fall = tris, fall
        self.shapes = shapely.polygons(tris[:, :, :2])
        self.tree = shapely.STRtree(self.shapes)

    def reach(self, places) -> tuple:
        """``(how far, how high)`` for each of ``places``."""
        from core.site_lay import on_planes
        points = shapely.points(places)
        which = self.tree.nearest(points)
        near = shapely.get_coordinates(shapely.shortest_line(
            self.shapes[which], points)).reshape(-1, 2, 2)[:, 0]
        far = np.hypot(*(near - places).T)
        high = on_planes(self.tris[which], near)
        return far, high - far * self.fall


class _Areas:
    """Which part of a corner a place is on: the first area it is in."""

    def __init__(self, areas) -> None:
        self.areas = areas

    def of(self, middles) -> list:
        points = shapely.points(middles[:, :2])
        inside = [(part, shapely.contains(area, points))
                  for part, area in self.areas]
        return [next((part for part, ok in inside if ok[k]), None)
                for k in range(len(points))]


def _past_ends(line: dict, stations, wide) -> tuple:
    """The ground past the two ends of a road, square to it — a corner near
    one stops where the road does, and does not turn round behind it — and
    its paving gone on over a stretch of it, as ``wide`` to the left and to
    the right as it is at each."""
    out, on_it = [], []
    for (x, y, way), sign in zip(civil.call(
            "pointAt", road=line, stas=[stations[0], stations[-1]]),
            (-1, 1)):
        on = np.array((math.cos(way), math.sin(way))) * sign
        side, at = np.array((-on[1], on[0])), np.array((x, y))
        out.append(shapely.Polygon([
            at + side * 30, at + side * 30 + on * 30,
            at - side * 30 + on * 30, at - side * 30]))
        # (looking out of the start, its left is at the right)
        left, right = wide[1] if sign > 0 else wide[0][::-1]
        on_it.append(shapely.Polygon([
            at + side * left - on * 0.02, at + side * left + on * 3,
            at - side * right + on * 3, at - side * right - on * 0.02]))
    return shapely.union_all(out), shapely.union_all(on_it)


def _corner(piece, minor: dict, major: dict, paved, lanes, past):
    """A corner of two roads rounded: ``(region, lines, areas)``. It is taken
    off the outlines of the two as they are, straight or in a bend:
    ``paved`` is what both pave, out to the back of the curbs, and ``lanes``
    their paving proper. None where there is no corner to round."""
    walked = all(d[{"L": "left", "R": "right"}[side]]
                 for d, side in zip((minor, major), piece["sides"]))
    spot, radius = shapely.Point(piece["corner"]), piece["radius"]
    near = spot.buffer(4 * radius + 10)
    mine = shapely.intersection(paved, near)
    # (the slits and the pinholes there may be between the two are not edges)
    mine = shapely.union_all([shapely.Polygon(
        p.exterior, [h for h in p.interiors if shapely.Polygon(h).area > 4])
        for p in shapely.get_parts(mine.buffer(
            0.3, join_style="mitre").buffer(-0.3, join_style="mitre"))])
    # Every hollow corner filled with an arc that touches both sides.
    round_it = mine.buffer(radius, quad_segs=16).buffer(-radius,
                                                        quad_segs=16)
    fills = [f for f in shapely.get_parts(shapely.difference(
        round_it, mine.buffer(1e-4)))
        if f.geom_type == "Polygon" and f.area > 1e-3]
    if not fills:
        return None
    fill = min(fills, key=lambda f: f.distance(spot))
    if fill.distance(spot) > 1.0:
        return None
    whole = shapely.union_all([mine, fill.buffer(2e-4)])
    gutter = minor["gutter"] if walked else 0.0
    curb = minor["curb_width"] if walked and minor["curb"] else 0.0
    out = [(part, minor[part]) for part in ("strip", "walk")
           if walked and minor[part] > 0]
    reach = gutter + curb + sum(w for _p, w in out)
    paving = shapely.union_all([lane.outline for lane in lanes])
    region = shapely.difference(
        fill.buffer(reach + (0.35 if walked else 0.002), quad_segs=6),
        shapely.union_all([paving, past]))
    region = max(shapely.get_parts(region), key=lambda q: q.area)

    def level(places):
        far, high = zip(*(lane.reach(places) for lane in lanes))
        weight = 1.0 / np.maximum(np.array(far), 1e-4) ** 2
        return (np.array(high) * weight).sum(0) / weight.sum(0)
    asphalt = whole.buffer(-(gutter + curb)) if walked else whole
    areas, lines = [("lane", asphalt)], []

    def draw(shape, rise) -> None:
        for ring in (shapely.get_parts(shapely.boundary(shape))):
            here = shapely.intersection(shapely.segmentize(ring, 0.6),
                                        region.buffer(0.5))
            for part in shapely.get_parts(shapely.line_merge(here)):
                xy = shapely.get_coordinates(part)
                if len(xy) < 2:
                    continue
                edge = shapely.get_coordinates(shapely.shortest_line(
                    asphalt, shapely.points(xy))).reshape(-1, 2, 2)[:, 0]
                lines.append(np.column_stack([xy, level(edge) + rise]))
    draw(asphalt, 0.0)
    rise = 0.0
    if gutter:
        rise -= gutter * minor["gutter_fall"]
        flow = whole.buffer(-curb)
        areas.append(("gutter", flow))
        draw(flow, rise)
    if curb:
        rise += minor["curb"]
        areas.append(("curb", whole))
        draw(whole.buffer(-curb + 0.003), rise)
        draw(whole, rise)
    far = 0.0
    for part, wide in out:
        far += wide
        rise += wide * minor["walk_fall"]
        areas.append((part, whole.buffer(far, quad_segs=16)))
        draw(areas[-1][1], rise)
    return region, lines, _Areas(areas)


def lay_all(terrain, mesh) -> dict:
    """The roads of the ``terrain`` laid in its ``mesh`` (the base, with its
    platforms in it). ``{road: (its mesh, what is wrong with it, what is
    painted on it)}``."""
    from core.site_lay import Soup, lay, triangles_of
    from core import pads as held
    from core.terrain_platform import describe, platforms_of
    roads = roads_of(terrain)
    special = [(p, describe(p)) for p in platforms_of(terrain)
               if held.special(p)]
    special = [(p, got) for p, got in special if got]
    digging = diggers(terrain)
    if not roads and not special and not digging:
        return {}
    tris, face = triangles_of(mesh)
    up = _up(tris)
    soup = Soup(tris[up], face[up])
    owners = list(range(len(mesh.faces)))    # a face of the mesh, or a part

    def number(what) -> int:
        owners.append(what)
        return len(owners) - 1
    apart = {p.uid for p, _got in special}
    on = {group.uid: more for group, more in _platform_tris(terrain)}
    for uid, more in on.items():
        if uid not in apart:
            soup = soup.plus(more, np.full(len(more), number((uid, PAD))))
    stamp = hash(soup.tris.tobytes())
    key = f"{terrain.uid}:levelled"
    if _KNOWN.get(key) != stamp or not civil.call("knows", key=key):
        send(soup.tris, key)
        _KNOWN[key] = stamp
    about = {r.uid: {**data(r), "laid": None} for r in roads}
    for uid, line in civil.call("levels", roads=[
            asked(uid, d) for uid, d in about.items()]).items():
        about[uid]["laid"] = line
    made = civil.call("site", key=key, stamp=str(stamp), pads=[
        held.asked(p, got) for p, got in special], roads=[
        asked(r.uid, about[r.uid]) for r in roads])
    named_pads = {p.uid: p for p, _got in special}
    out: dict = {}
    whose = {r.uid: r for r in roads}
    problems = {r: [] for r in roads}
    backs: dict = {}
    past: dict = {}
    bodies, pads = {}, [shapely.make_valid(shapely.MultiPolygon(
        [shapely.Polygon(t[:, :2]) for t in more]).buffer(1e-4))
        for _g, more in _platform_tris(terrain)]
    for item in made["items"]:
        if item["kind"] == "pad":
            pad, runs = named_pads[item["id"]], (item["walls"] or {}).get(
                "runs", ())
            out[pad] = (held.wall_mesh(runs), item["problems"],
                        (item["walls"] or {}).get("q"))
            if not item["region"]:
                continue
            more, wall = on[pad.uid], held.strips(runs)
            top, slope = number((pad.uid, PAD)), number((pad.uid, SLOPE))
            stand = number((pad.uid, WALL))
            whole = shapely.make_valid(shapely.Polygon(
                [p[:2] for p in item["region"]]))
            flat = shapely.union_all(shapely.polygons(more[:, :, :2]))
            # The walls stand where they cut the ground: nothing under them.
            soup = lay(soup, shapely.union_all([whole, wall, flat]), [],
                       item["breaklines"], lambda middles: np.where(
                           shapely.contains(flat, shapely.points(
                               middles[:, :2])), top, np.where(
                               shapely.contains(wall, shapely.points(
                                   middles[:, :2])), stand, slope)))
            continue
        road = whose[item["id"]]
        problems[road] = item["problems"]
        if not item.get("region"):
            continue
        if item["problems"]:              # what it says cannot be laid
            if shapely.make_valid(shapely.Polygon(
                    [p[:2] for p in item["region"]])).area < 1e-3:
                continue
        region = _region(item)
        taken = [bodies[m] for m in item["majors"] if m in bodies] + pads
        if taken:
            region = shapely.difference(region, shapely.union_all(taken))
        named: dict = {}

        def owner_of(bands):
            def of(middles):
                parts = [p or SLOPE for p in bands.of(middles)]
                for p in parts:
                    if p not in named:
                        named[p] = number((road.uid, p))
                return np.array([named[p] for p in parts])
            return of
        soup = lay(soup, region, item["points"], item["breaklines"],
                   owner_of(_Bands(item["bands"],
                                   bool(about[road.uid]["spans"]))))
        bodies[road.uid] = shapely.make_valid(shapely.Polygon(item["body"]))
        backs[road.uid] = _backs(item["bands"])
        past[road.uid], on = _past_ends(
            asked(road.uid, about[road.uid]), item["stations"], [[
                sum(p["w"] for p in _side(there, there[side])
                    if p["type"] in ("lane", "gutter", "curb"))
                for side in ("left", "right")] for there in (
                    at_station(about[road.uid], item["stations"][k])
                    for k in (0, -1))])
        # (paved on past its ends, for the curb not to turn round there)
        backs[road.uid] = shapely.union_all([backs[road.uid], on])
        for piece in item["more"]:
            pair = road.uid, piece["major"]
            laid = []
            spot = np.array(piece["corner"])
            close = np.flatnonzero(np.abs(
                soup.tris[:, :, :2] - spot).max(2).min(1)
                < 4 * piece["radius"] + 12)
            for uid in pair:
                mine = soup.tris[[k for k in close.tolist() if owners[
                    soup.owner[k]] == (uid, "lane")]]
                if not len(mine):
                    break
                laid.append(_Paving(mine, about[uid]["fall"]))
                laid[-1].outline = shapely.union_all(
                    laid[-1].shapes, grid_size=1e-5)
            made_of = len(laid) == 2 and _corner(
                piece, *(at_station(about[uid], sta) for uid, sta in zip(
                    pair, piece["stations"])),
                shapely.union_all([shapely.clip_by_rect(
                    backs[uid], *(spot - 90), *(spot + 90))
                    for uid in pair]), laid, shapely.union_all(
                    [past[uid] for uid in pair])) or None
            if made_of is not None:
                shape, lines, areas = made_of
                soup = lay(soup, shape, [], lines, owner_of(areas))
    dug: dict = {}
    for group in digging:
        soup, *dug[group] = _dig(terrain, group, soup, number)
    # (told at the end: a later one may have taken some of an earlier one)
    for group, (paints, wrong) in dug.items():
        out[group] = _dug_mesh(soup, paints), wrong, None
    _write(mesh, soup, owners, tris[up], face[up])
    alike = _Alike(soup, owners)
    from core import road_marks as marks
    paving = marks.on_paving(soup.tris[
        [isinstance(owners[k], tuple) and owners[k][1] == "lane"
         for k in soup.owner]], 0.0)
    places = marks.corner_places(made["items"])
    painted = {}
    for road in roads:
        d = about[road.uid]
        line = asked(road.uid, d)
        painted[road] = marks.mesh_of(*marks.tris_of(line, marks.layout(
            line, d, length_of(d), places, road.uid), paving)
            if paving is not None and road.uid in bodies
            else (np.empty((0, 3, 3)), []))
    notes = {item["id"]: item.get("notes") or [] for item in made["items"]}
    courses = {item["id"]: [[q["name"], q["t"], q["area"], q["volume"]]
                            for q in item.get("courses") or ()]
               for item in made["items"] if item["kind"] == "road"}
    for road in roads:
        meets = [[m["id"], m["major"] if m["minor"] == road.uid
                  else m["minor"], m["staMinor"] if m["minor"] == road.uid
                  else m["staMajor"]] for m in made["meets"]
                 if road.uid in (m["minor"], m["major"])]
        road.ext = {**road.ext, KEY: {
            **road.ext[KEY], "laid": about[road.uid]["laid"],
            "meets": meets, "notes": notes.get(road.uid, []),
            "courses": courses.get(road.uid, [])}}
    return {**out, **{road: (_road_mesh(road, soup, owners, alike),
                             problems[road], painted[road])
                      for road in roads}}


def _dig(terrain, group, soup, number) -> tuple:
    """What a study digs laid in the ground: ``(the soup, {owner: the paint
    of its ground}, what is wrong)``."""
    from core import site_studies as studies
    from core.site_lay import lay
    key = f"{terrain.uid}:dug"
    send(soup.tris[_up(soup.tris)], key)
    kind = studies.kind_of(group)
    try:
        cuts = kind.dig(key, studies.data(group), *(
            [terrain] if kind.whole else [])) or ()
    except Exception as wrong:  # noqa: BLE001 — the rest is laid all the same
        if not isinstance(wrong, civil.CivilError):
            logging.getLogger(__name__).exception("dig %s", kind.key)
        return soup, {}, [str(wrong) or type(wrong).__name__]
    mine: dict = {}
    for region, points, lines, paint in cuts:
        who = number((group.uid, DUG))
        mine[who] = paint
        soup = lay(soup, region, points, lines,
                   lambda middles, who=who: np.full(len(middles), who))
    return soup, mine, []


def _dug_mesh(soup, mine: dict):
    from core.mesh import Mesh
    mesh = Mesh()
    rows = np.flatnonzero(np.isin(soup.owner, list(mine))
                          & _thick(soup.tris))
    if len(rows):
        mesh.add_faces_bulk(
            soup.tris[rows].reshape(-1, 3), np.full(len(rows), 3),
            np.ones(len(rows)),
            [_own(mine[k]) for k in soup.owner[rows].tolist()])
        for e in mesh.edges:
            if len(e.faces) > 1:
                e.soft = float(np.dot(*(f.normal().toTuple()
                                        for f in e.faces[:2]))) > 0.98
    return mesh


class _Alike:
    """What is the same on both sides of an edge where two roads meet goes on
    from one to the other: no line across it."""

    def __init__(self, soup, owners) -> None:
        kinds = [o[1] if isinstance(o, tuple) and o[1] in PARTS else None
                 for o in owners]
        self.trees = {}
        part = np.array([kinds[k] or "" for k in soup.owner])
        for kind in PARTS:
            tris = soup.tris[part == kind]
            if len(tris):
                self.trees[kind] = shapely.STRtree(
                    shapely.polygons(tris[:, :, :2]))

    def hide(self, mesh) -> None:
        for kind, tree in self.trees.items():
            rim = [e for e in mesh.edges if len(e.faces) == 1
                   and e.faces[0].attrs[KEY] == kind]
            if not rim:
                continue
            a = np.array([e.v0.position.toTuple()[:2] for e in rim])
            b = np.array([e.v1.position.toTuple()[:2] for e in rim])
            own = np.array([np.mean([v.position.toTuple()[:2]
                                     for v in e.faces[0].loop], axis=0)
                            for e in rim])
            middle, way = (a + b) / 2, b - a
            out = np.column_stack([way[:, 1], -way[:, 0]])
            out /= np.maximum(np.hypot(*out.T), 1e-9)[:, None]
            out[((own - middle) * out).sum(1) > 0] *= -1
            # (a step past the edge: there it is the other's)
            there, _which = tree.query(
                shapely.points(middle + out * 0.03), predicate="intersects")
            for k in np.unique(there).tolist():
                rim[k].hidden = True


def _backs(bands) -> shapely.Geometry:
    """What the bands of a road pave, out to the back of its curbs."""
    shapes = [shapely.Polygon([a[:2], b[:2], c[:2], d[:2]])
              for band in bands
              for k, (a, b, c, d) in enumerate(zip(
                  band["inner"], band["inner"][1:], band["outer"][1:],
                  band["outer"]))
              if band["part"] in ("lane", "gutter", "curb")
              or (band["open"][k] and band["open"][k + 1])]
    return shapely.union_all(shapely.make_valid(shapes), grid_size=1e-5)


def _write(mesh, soup, owners, tris, face) -> None:
    """The soup in the ``mesh``: the faces it still has whole stay the ones
    they were; the pieces of one that was cut wear what it wore."""
    count = len(mesh.faces)
    had = np.bincount(face, minlength=count)
    mine = soup.owner < count
    has = np.bincount(soup.owner[mine], minlength=count)
    area_had = np.bincount(face, _plan_area(tris), minlength=count)
    area_has = np.bincount(soup.owner[mine],
                           _plan_area(soup.tris[mine]), minlength=count)
    changed = np.flatnonzero((had > 0) & ((had != has) | (
        np.abs(area_had - area_has) > 1e-7)))
    if not len(changed) and not any(
            isinstance(o, tuple) and o[1] == SLOPE for o in owners):
        return
    faces = list(mesh.faces)
    hard = []
    worn: dict = {}
    for k in changed.tolist():
        f = faces[k]
        for loop in (f.loop, *f.hole_loops):
            for a, b in zip(loop, loop[1:] + loop[:1]):
                e = mesh.find_edge(a, b)
                if e is not None and not e.soft and len(e.faces) > 1:
                    hard.append((a.position.toTuple(), b.position.toTuple()))
        text = repr(sorted((f.attrs or {}).items(), key=str))
        worn.setdefault(text, [0, f.attrs])[0] += 1
    common = max(worn.values(), key=lambda w: w[0])[1] if worn else None
    gone = set(changed.tolist())
    new = np.flatnonzero((np.isin(soup.owner, changed)
                          | (soup.owner >= count)) & _thick(soup.tris))
    rows, attrs = [], []
    for n in new.tolist():
        o = owners[soup.owner[n]]
        if isinstance(o, tuple):
            if o[1] != SLOPE:
                continue
            attrs.append(_own(common) or None)
        else:
            attrs.append(_own(faces[o].attrs) or None)
        rows.append(soup.tris[n])
    loose = set()
    for k in gone:
        f = faces[k]
        for loop in (f.loop, *f.hole_loops):
            for a, b in zip(loop, loop[1:] + loop[:1]):
                e = mesh.find_edge(a, b)
                if e is not None:
                    loose.add(e)
                    if f in e.faces:
                        e.faces.remove(f)
    mesh._chunk_dirty = True
    mesh._mut_serial += 1
    mesh.faces[:] = [f for k, f in enumerate(faces) if k not in gone]
    if rows:
        before = set(mesh.edges)
        mesh.add_faces_bulk(np.array(rows).reshape(-1, 3),
                            np.full(len(rows), 3), np.ones(len(rows)), attrs)
        lines = [shapely.LineString([a[:2], b[:2]]) for a, b in hard]
        tree = shapely.STRtree(lines) if lines else None
        for e in mesh.edges:
            if (e in before and e not in loose) or len(e.faces) < 2:
                continue
            e.soft = True
            if tree is not None:
                a, b = e.v0.position.toTuple(), e.v1.position.toTuple()
                if len(tree.query(shapely.LineString([a[:2], b[:2]]).buffer(
                        1e-4), predicate="contains")) or any(
                        lines[k].distance(shapely.Point(a[:2])) < 1e-4
                        and lines[k].distance(shapely.Point(b[:2])) < 1e-4
                        for k in tree.query(shapely.Point(a[:2]).buffer(
                            1e-3))):
                    e.soft = False
    for e in [e for e in loose if not e.faces]:
        mesh.remove_edge(e)
    mesh.prune_orphan_vertices()


def _own(attrs) -> dict:
    """What a face wears, for another face to have as its own."""
    return {k: dict(v) if isinstance(v, dict) else v
            for k, v in (attrs or {}).items()}


def _thick(tris) -> np.ndarray:
    """Those that are more than a line: thinner than the points of a mesh
    are told apart, one would only fold on its neighbours."""
    side = np.linalg.norm(np.roll(tris, -1, 1) - tris, axis=2).max(1)
    area = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0],
                                   tris[:, 2] - tris[:, 0]), axis=1)
    return area / np.maximum(side, 1e-12) > 3e-4


def _plan_area(tris):
    a, b, c = tris[:, 0, :2], tris[:, 1, :2], tris[:, 2, :2]
    return np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1])
                  - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) / 2


def worn_by(road) -> dict:
    """What each part of the road is painted with: what most of it has."""
    count: dict = {}
    for f in road.mesh.faces:
        part = (f.attrs or {}).get(KEY)
        if part:
            rest = {k: v for k, v in f.attrs.items() if k != KEY}
            entry = count.setdefault(part, {}).setdefault(
                repr(sorted(rest.items(), key=str)), [0, rest])
            entry[0] += 1
    return {part: max(options.values(), key=lambda o: o[0])[1]
            for part, options in count.items()}


def _repainted(road) -> bool:
    """Whether something of the road wears other than what it was laid in."""
    given = {json.dumps(paint_of(part), sort_keys=True) for part in PARTS}
    return any(json.dumps({k: f.attrs.get(k) for k in ("color", "mat",
                                                       "texture")},
                          sort_keys=True, default=list) not in given
               for f in road.mesh.faces)


def name_parts(terrain, needed=False) -> None:
    """Say again which part each face of the roads is: a file keeps what they
    wear, not that. Only when it matters — one was painted otherwise, or
    ``needed``."""
    lost = [r for r in roads_of(terrain)
            if any(KEY not in (f.attrs or {}) for f in r.mesh.faces)
            and (needed or _repainted(r))]
    if not lost:
        return

    def middle(f):
        return tuple(round(c, 2) for c in f.centroid().toTuple()[:2])
    from core.terrain_platform import rebuilt
    bodies = lay_all(terrain, rebuilt(terrain))
    for road in lost:
        named = {middle(f): f.attrs[KEY] for f in bodies[road][0].faces}
        for f in road.mesh.faces:
            part = named.get(middle(f))
            if part is not None:
                f.attrs[KEY] = part


def _road_mesh(road, soup, owners, alike):
    from core.mesh import Mesh
    worn = worn_by(road)
    for part in PARTS:
        worn.setdefault(part, paint_of(part))
    rows, attrs = [], []
    for n in np.flatnonzero(_thick(soup.tris)).tolist():
        o = owners[soup.owner[n]]
        if isinstance(o, tuple) and o[0] == road.uid and o[1] in PARTS:
            rows.append(soup.tris[n])
            attrs.append({**_own(worn[o[1]]), KEY: o[1]})
    mesh = Mesh()
    if not rows:
        return mesh
    mesh.add_faces_bulk(np.array(rows).reshape(-1, 3),
                        np.full(len(rows), 3), np.ones(len(rows)), attrs)
    alike.hide(mesh)
    for e in mesh.edges:
        if len(e.faces) < 2 or len({f.attrs[KEY] for f in e.faces}) > 1:
            continue
        # A curb has two faces that are seen apart: its side and its top.
        e.soft = e.faces[0].attrs[KEY] != "curb" or float(np.dot(
            *(f.normal().toTuple() for f in e.faces[:2]))) > 0.9
    return mesh


# ---- What the terrain is made again from ------------------------------------

def signature(terrain) -> list:
    return [[KEY, r.uid, json.dumps(_plain(r.ext[KEY]), sort_keys=True),
             None if _still(r) else list(r.xform.data())]
            for r in roads_of(terrain)] + [
        ["study", g.uid, json.dumps(g.ext["study"], sort_keys=True)]
        for g in diggers(terrain)]


def _plain(d: dict) -> dict:
    return {k: v for k, v in d.items() if k not in (
        "problems", "laid", "meets", "courses", "notes")}


def _still(road) -> bool:
    return road.xform is None or road.xform.isIdentity()


def take_moves(terrain) -> None:
    """A road moved, turned or copied elsewhere as any group is: its line and
    its levels go there."""
    from PySide6.QtGui import QMatrix4x4, QVector3D
    for road in roads_of(terrain):
        if _still(road):
            continue
        d = {**copy.deepcopy(road.ext[KEY]), "laid": None}
        there = [road.xform.map(QVector3D(x, y, 0.0)) for x, y, _r in
                 d["pis"]]
        rise = sum(p.z() for p in there) / len(there)
        d["pis"] = [[p.x(), p.y(), r[2]] for p, r in zip(there, d["pis"])]
        d["pvis"] = [[s, z + rise, long] for s, z, long in d["pvis"]]
        if abs(rise) > 1e-6:
            d["given"] = True
        d = levelled({**NEW, **d}, ground_key(terrain))
        road.ext = {**road.ext, KEY: d}
        road.xform = QMatrix4x4()


# ---- Commands ----------------------------------------------------------------

class AddRoadCommand(AddWorkCommand):
    """A road along ``pis`` (``[(x, y, radius)]`` in the terrain's
    coordinates) nested in ``terrain``; the history's follow-up lays it."""

    def __init__(self, terrain, pis, **values) -> None:
        super().__init__(terrain)
        self.data = {**NEW, **values,
                     "pis": [[float(x), float(y), float(r)]
                             for x, y, r in pis]}

    def check(self) -> None:
        wrong = problems_of(self.data)
        if wrong:
            raise CommandRejected(wrong[0])

    def make(self):
        names = {c.name for c in self.terrain.children or ()}
        return self.nested(next(
            n for n in (tr("Road {n}", n=k) for k in range(1, 9999))
            if n not in names), {KEY: levelled(
                self.data, ground_key(self.terrain))})


class EditRoadCommand(Command):
    """Other values for some of what a road is."""

    keeps_paint = True

    def __init__(self, terrain, road, **values) -> None:
        self.terrain, self.road, self.values = terrain, road, values
        self._before = self._after = None

    def do(self, scene) -> None:
        from core import terrain_platform as tp
        road = self.road
        self._before = road.ext
        if self._after is None:
            d = {**data(road), **copy.deepcopy(self.values), "laid": None}
            if "pvis" in self.values:
                d["given"] = True
            wrong = problems_of(d)
            if wrong:
                raise CommandRejected(wrong[0])
            if {"pis", "start"} & set(self.values):
                old = data(road)["start"]
                if d["start"] != old:
                    d["pvis"] = [[s + d["start"] - old, z, long]
                                 for s, z, long in d["pvis"]]
                d = levelled(d, ground_key(self.terrain))
            name_parts(self.terrain)      # (while the road is as it was)
            self._after = {**road.ext, KEY: d}
        road.ext = self._after
        tp._dirty(scene)

    def undo(self, scene) -> None:
        from core import terrain_platform as tp
        self.road.ext = self._before
        tp._dirty(scene)


def terrain_of(scene, road):
    from core.terrain_platform import terrain_of as of
    return of(scene, road)


# ---- What it takes to build ---------------------------------------------------

def volumes(terrain) -> dict:
    """``{uid: {cut, fill, area, …}}`` of every work of the terrain against
    the ground as it was, in cubic metres; the earth under a paving goes down
    to the bottom of it."""
    key = ground_key(terrain)
    tris, owner = built(terrain)
    owner = _with_slopes(terrain, key, tris, owner)
    out = {}
    from core.site_lay import Soup
    deep = {r.uid: thick_of(data(r)) for r in roads_of(terrain)}
    if any(deep.values()):
        name_parts(terrain, needed=True)
    for uid in dict.fromkeys(o for o in owner if o is not None):
        mine = tris[[o == uid for o in owner]]
        points, index = Soup(mine, np.zeros(len(mine))).indexed()
        got = civil.call("volume", key=key, pts=points.tolist(),
                         tris=index.tolist())
        if deep.get(uid):
            got = _with_box(terrain, uid, deep[uid], key, tris, owner)
        out[uid] = got
    return out


def _with_box(terrain, uid, thick, key, tris, owner) -> dict:
    """The volumes of a road whose paving is ``thick``."""
    from core.site_lay import Soup, triangles_of
    road = next(r for r in roads_of(terrain) if r.uid == uid)
    mine, face = triangles_of(road.mesh)
    mine = placed(road, mine)
    paved = np.array([road.mesh.faces[k].attrs.get(KEY) == "lane"
                      for k in face], dtype=bool)
    mine[paved, :, 2] -= thick
    own = tris[[o == uid for o in owner]]
    more = own[:len(own) - int(_up(mine).sum())]      # the slopes come first
    total = {"cut": 0.0, "fill": 0.0, "area": 0.0, "maxCut": 0.0,
             "maxFill": 0.0}
    for part in (mine[paved], mine[~paved], more):
        if not len(part):
            continue
        part = part[_up(part)]
        points, index = Soup(part, np.zeros(len(part))).indexed()
        got = civil.call("volume", key=key, pts=points.tolist(),
                         tris=index.tolist())
        for k in ("cut", "fill", "area"):
            total[k] += got[k]
        for k in ("maxCut", "maxFill"):
            total[k] = max(total[k], got[k])
    return total


def _with_slopes(terrain, key, tris, owner) -> list:
    """``owner`` with the slopes, that nothing says whose they are: of the
    nearest work, where the ground is not as it was."""
    plans = shapely.polygons(tris[:, :, :2])
    works: dict = {}
    for k, o in enumerate(owner):
        if o is not None:
            works.setdefault(o, []).append(k)
    loose = np.array([k for k, o in enumerate(owner) if o is None])
    if not works or not len(loose):
        return owner
    places, where = np.unique(tris[loose].reshape(-1, 3), axis=0,
                              return_inverse=True)
    was = civil.call("heights", key=key, at=places[:, :2].tolist())
    moved = np.array([z is not None and abs(z - p[2]) > 1e-4
                      for z, p in zip(was, places)])[where.reshape(-1, 3)]
    changed = loose[moved.any(1)]
    if not len(changed):
        return owner
    middles = shapely.points(tris[changed][:, :, :2].mean(1))
    far = np.array([shapely.distance(shapely.union_all(
        plans[rows], grid_size=1e-3), middles) for rows in works.values()])
    out, names = list(owner), list(works)
    for k, n in zip(changed.tolist(), far.argmin(0).tolist()):
        out[k] = names[n]
    return out


#: What the colours of the earthwork go to, and where nothing is moved.
CUT, FILL, SAME = (0.80, 0.27, 0.20), (0.16, 0.42, 0.78), (0.90, 0.90, 0.87)


def shows_earth(terrain) -> bool:
    from core.terrain_platform import _entry
    return _entry(terrain).get("look") == "earth"


def depths(terrain, points) -> np.ndarray:
    """How much higher (+) or lower (−) than the bare ground each of
    ``points`` of the world is."""
    if terrain.xform is not None:
        m = np.array(terrain.xform.inverted()[0].data(),
                     dtype=np.float64).reshape(4, 4).T
        points = points @ m[:3, :3].T + m[:3, 3]
    was = civil.call("heights", key=ground_key(terrain),
                     at=np.asarray(points)[:, :2].tolist())
    return np.array([0.0 if z is None else p - z
                     for p, z in zip(points[:, 2].tolist(), was)])


def earth_step(deep) -> float:
    """The depth each band of the colours stands for."""
    most = float(np.abs(deep).max()) if len(deep) else 0.0
    return next((s for s in (0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0)
                 if most <= 4 * s), 20.0)


def earth_colours(deep, step: float) -> np.ndarray:
    share = np.clip(np.abs(deep) / (4 * step), 0.0, 1.0)[:, None]
    share = np.where(np.abs(deep)[:, None] < 0.005, 0.0, 0.18 + 0.82 * share)
    tone = np.where(np.asarray(deep)[:, None] < 0, np.array(CUT),
                    np.array(FILL))
    return np.array(SAME) * (1 - share) + tone * share


def earth_bands(deep) -> list:
    """The legend of the colours: ``[(low, high, colour), ...]``."""
    step = earth_step(deep)
    if not len(deep):
        return []
    low = math.floor(min(float(deep.min()), 0.0) / step + 1e-6)
    high = math.ceil(max(float(deep.max()), 0.0) / step - 1e-6)
    return [(k * step, (k + 1) * step, tuple(earth_colours(
        np.array([(k + 0.5) * step]), step)[0].tolist()))
        for k in range(max(low, -4), min(max(high, low + 1), 4))]


def grade_text(rise: float) -> str:
    from core.units import localized
    return localized(f"{rise * 100:+.2f} %")


def station_text(sta: float) -> str:
    """A station as roads are staked: 20 m stakes and what is over."""
    from core.units import localized
    stake = math.floor(sta / 20 + 1e-9)
    return localized(f"{stake} + {max(sta - stake * 20, 0.0):.2f}")
