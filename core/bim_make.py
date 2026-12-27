# SPDX-License-Identifier: GPL-3.0-or-later
"""The BIM engine's elements made one by one, as the tools of the
Architecture and Structure tabs do, and made **by face**: a wall behind a
modelled vertical face, a floor on a level one, a roof on a sloped or a level
one. Each function returns the command to execute; its ``result`` is the id of
what it made, or a list of them."""
from __future__ import annotations

import numpy as np

from core import bim_types
from core.bim_link import BimCommand, BimLink
from core.i18n import tr


def _points(points) -> list:
    return [[round(float(x), 5), round(float(y), 5)] for x, y in points]


def floor(points, z: float, category: str = "floor") -> BimCommand:
    """A floor (or a ceiling) with that outline (x, y) on the level at
    ``z``."""
    def work(link, scene):
        level = link.level_at(scene, z)
        return link.id_of(link.run(
            f"{category}_create", level=level["id"],
            type=bim_types.next_type(link, category),
            boundary=_points(points),
            offset=round(z - level["z"], 5) if category == "floor"
            else None)["id"])
    return BimCommand(work)


def floor_inside_walls(z: float, category: str = "floor") -> BimCommand:
    """A floor or a ceiling over the whole loop of walls of the level."""
    def work(link, scene):
        return link.id_of(link.run(
            f"{category}_create", level=link.level_at(scene, z)["id"],
            type=bim_types.next_type(link, category), from_walls=True)["id"])
    return BimCommand(work)


def roof(points, z: float, slope: float = 0.35,
         overhang: float = 0.5) -> BimCommand:
    """A two-sloped roof over that outline (x, y), its foot at ``z``."""
    def work(link, scene):
        level = link.level_at(scene, z)
        made = link.run("roof_create", level=level["id"],
                        type=bim_types.next_type(link, "roof"),
                        boundary=_points(points), overhang=overhang,
                        offset=round(z - level["z"], 5))["id"]
        if slope:
            wide = np.ptp(np.array(points, dtype=float), axis=0)
            link.run("element_set", id=made, params={"shape": {"Gable": {
                "slope": slope,
                "ridge_deg": 0.0 if wide[0] >= wide[1] else 90.0}}})
        return link.id_of(made)
    return BimCommand(work)


def roof_over_walls(z: float, slope: float = 0.35) -> BimCommand:
    """A roof over the loop of walls of the level at ``z``, on top of the
    tallest."""
    def work(link, scene):
        made = link.run("roof_create", level=link.level_at(scene, z)["id"],
                        type=bim_types.next_type(link, "roof"),
                        from_walls=True)
        foot = np.array(made["params"]["footprint"])
        wide = np.ptp(foot, axis=0)
        link.run("element_set", id=made["id"], params={"shape": {"Gable": {
            "slope": slope,
            "ridge_deg": 0.0 if wide[0] >= wide[1] else 90.0}}})
        return link.id_of(made["id"])
    return BimCommand(work)


def opening(category: str, wall: int, at) -> BimCommand:
    """A door, a window or a plain opening in the ``wall`` (the engine's
    number) at the point nearest ``at`` (x, y)."""
    def work(link, scene):
        return link.id_of(link.run(
            {"wallopening": "wall_opening"}.get(category, category)
            + "_create", wall=wall, point=_points([at])[0],
            type=bim_types.next_type(link, category))["id"])
    return BimCommand(work)


def room(at, z: float, name: str | None = None) -> BimCommand:
    """The room the walls close round ``at`` (x, y)."""
    def work(link, scene):
        return link.id_of(link.run(
            "room_create", level=link.level_at(scene, z)["id"], name=name,
            point=_points([at])[0])["id"])
    return BimCommand(work)


# ---- By face -----------------------------------------------------------------

def ring_of(face, matrix) -> np.ndarray:
    """The outline of a modelled ``face`` in the world, ``(N, 3)``."""
    return np.array([(p if matrix is None else matrix.map(p)).toTuple()
                     for p in face.vertices], dtype=float)


def normal_of(ring: np.ndarray) -> np.ndarray:
    n = np.cross(ring - ring[0], np.roll(ring, -1, 0) - ring[0]).sum(0)
    return n / (np.linalg.norm(n) or 1.0)


def kinds_for(ring: np.ndarray) -> tuple:
    """What may be made on a face: its first is the likely one."""
    up = abs(normal_of(ring)[2])
    if up < 0.05:
        return ("wall",)
    if up > 0.999:
        return ("floor", "roof", "ceiling")
    return ("roof",)


def by_face(category: str, faces) -> BimCommand:
    """An element behind each of ``faces`` (:func:`ring_of`): walls standing
    behind them, their outside on the face; floors with their top on it;
    roofs lying on it. All of them, or none."""
    def work(link, scene):
        make = {"wall": _wall, "floor": _slab, "ceiling": _slab,
                "roof": _roof}[category]
        return [make(link, scene, ring, category) for ring in faces]
    return BimCommand(work)


def _wall(link: BimLink, scene, ring, _category) -> str:
    """A wall whose finished outside is the vertical face ``ring``, up its
    height; one that is no upright rectangle keeps its outline."""
    n = normal_of(ring)
    # Seen from outside, exterior at the left of the way: end to start.
    way = np.array((n[1], -n[0]))
    way /= np.linalg.norm(way)
    along = ring[:, :2] @ way
    low, high = ring[:, 2].min(), ring[:, 2].max()
    a = ring[along.argmin(), :2]
    b = a + way * float(np.ptp(along))
    level = link.level_at(scene, low)
    top = next((lv["id"] for lv in link.levels()
                if lv["id"] in link.level_ids.values()
                and abs(lv["z"] - high) < 1e-3), None)
    square = len(ring) == 4 and all(
        min(abs(z - low), abs(z - high)) < 1e-4 for z in ring[:, 2])
    profile = None if square else [
        {"kind": "line", "start": p, "end": q} for p, q in _sides(
            np.stack([along - along.min(), ring[:, 2] - low], 1))]
    return link.id_of(link.run(
        "wall_create", level=level["id"], start=a.round(5).tolist(),
        end=b.round(5).tolist(), location_line="FinishExterior",
        type=bim_types.next_type(link, "wall"), profile=profile,
        base_offset=round(float(low) - level["z"], 5),
        top_level=top if square else None,
        height=None if top and square else round(float(high - low), 5))["id"])


def _sides(points) -> list:
    rows = points.round(5).tolist()
    return list(zip(rows, rows[1:] + rows[:1]))


def _slab(link: BimLink, scene, ring, category) -> str:
    z = float(ring[:, 2].mean())
    level = link.level_at(scene, z)
    return link.id_of(link.run(
        f"{category}_create", level=level["id"], boundary=_points(ring[:, :2]),
        type=bim_types.next_type(link, category),
        offset=round(z - level["z"], 5))["id"])


def _roof(link: BimLink, scene, ring, _category) -> str:
    """A flat roof on a level face; on a sloped one, a roof with that one
    slope."""
    n = normal_of(ring)
    n = n if n[2] > 0 else -n
    low = float(ring[:, 2].min())
    level = link.level_at(scene, low)
    made = link.run("roof_create", level=level["id"], overhang=0.0,
                    boundary=_points(ring[:, :2]),
                    type=bim_types.next_type(link, "roof"),
                    offset=round(low - level["z"], 5))["id"]
    if n[2] < 0.999:
        rise = float(np.hypot(n[0], n[1]) / n[2])
        link.run("element_set", id=made, params={"shape": {"Shed": {
            "slope": round(rise, 6), "direction_deg": round(float(
                np.degrees(np.arctan2(-n[1], -n[0]))) % 360, 5)}}})
    return link.id_of(made)


def attach_tops(walls, to: int) -> BimCommand:
    """The tops of the ``walls`` (the engine's numbers) taken up to the roof,
    the ceiling or the floor ``to``."""
    return BimCommand(lambda link, _scene: link.run(
        "wall_attach", ids=list(walls), top=to))


def name_of(category: str) -> str:
    """What the tools and the panels call a category."""
    return {"wall": tr("Wall"), "floor": tr("Floor"),
            "ceiling": tr("Ceiling"), "roof": tr("Roof"),
            "column": tr("Column"), "beam": tr("Beam"), "door": tr("Door"),
            "window": tr("Window"), "wallopening": tr("Opening"),
            "room": tr("Room")}[category]
