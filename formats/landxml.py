# SPDX-License-Identifier: GPL-3.0-or-later
"""LandXML, the file surveyors and road designers hand on: the grounds as
their triangles, the points measured, and the roads by their line and their
levels. Read and written by CivilCraft's own code (core/civil.py)."""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import numpy as np

from core import civil
from core.i18n import tr

#: Where a terrain was before it was brought near the origin.
SURVEY = "survey"


class LandXmlError(RuntimeError):
    pass


def read(path: Path) -> dict:
    """What the file has, in metres: ``{points, surfaces, alignments,
    notes}``."""
    try:
        return civil.call("readXml", text=Path(path).read_text(
            encoding="utf-8-sig", errors="replace"))
    except civil.CivilError as exc:
        raise LandXmlError(str(exc)) from exc


def _plan(points, shift) -> np.ndarray:
    out = np.array([[p["x"], p["y"], p["z"]] for p in points
                    if p.get("z") is not None], dtype=np.float64)
    return out.reshape(-1, 3) - (*shift, 0.0)


def _ground(surface, shift) -> tuple:
    """``(points, triangles)`` of a surface: its own, or those over its
    breaklines."""
    if surface["faces"]:
        points = _plan(surface["pts"], shift)
        faces = np.array([f for f in surface["faces"] if min(f) >= 0])
        return points, faces.reshape(-1, 3)
    lines = [_plan(b["pts"], shift).tolist() for b in surface["breaklines"]]
    made = civil.call("mesh", lines=lines,
                      points=_plan(surface["pts"], shift).tolist())
    return np.array(made["pts"]).reshape(-1, 3), np.array(
        made["tris"], dtype=int).reshape(-1, 3)


def bring(scene, history, path: Path) -> dict:
    """The file's grounds as terrains and its roads laid in them, in one
    step each. ``{terrains, roads, notes, moved}``."""
    from PySide6.QtGui import QVector3D

    from core import roads
    from core import terrain_platform as tp
    from core.history import CompoundCommand, InsertGroupCommand
    from core.terrain_mesh import set_grid_shown, terrain_group
    from formats.recenter import Bounds
    found = read(path)
    box = Bounds()
    surfaces = found["surfaces"]
    if not surfaces and len(found["points"]) > 2:
        surfaces = [{"name": tr("Terrain"), "pts": found["points"],
                     "faces": [], "breaklines": []}]
    for surface in surfaces:
        box.add_array(_plan([*surface["pts"], *(
            p for b in surface["breaklines"] for p in b["pts"])], (0, 0)))
    if not surfaces:
        raise LandXmlError(tr("There is no ground in the file"))
    moved = box.offset()
    shift = moved[:2] if moved else (0.0, 0.0)
    groups = []
    for surface in surfaces:
        points, faces = _ground(surface, shift)
        if not len(faces):
            continue
        a, b, c = (points[faces[:, k], :2] for k in range(3))
        turn = ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1])
                - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))
        faces = faces[np.abs(turn) > 1e-9]
        down = turn[np.abs(turn) > 1e-9] < 0
        faces[down] = faces[down][:, ::-1]
        group = terrain_group([QVector3D(*p) for p in points.tolist()],
                              [tuple(f) for f in faces.tolist()],
                              surface["name"] or None)
        set_grid_shown(group, False)
        if moved:
            tp._set_entry(group, **{SURVEY: list(shift)})
        groups.append(group)
    if not groups:
        raise LandXmlError(tr("There is no ground in the file"))
    history.execute(CompoundCommand([InsertGroupCommand(g)
                                     for g in groups]))
    laid = 0
    for line in found["alignments"]:
        levels = next((p["pvis"] for p in line["profiles"]
                       if len(p["pvis"]) > 1), None)
        if levels is None or len(line["pis"]) < 2:
            continue
        command = roads.AddRoadCommand(
            groups[0], [(p["x"] - shift[0], p["y"] - shift[1], p["r"] or 0.0)
                        for p in line["pis"]], start=line["start"],
            pvis=[[v["sta"], v["z"], v["L"] or 0.0] for v in levels],
            given=True)
        if history.execute(command):
            command.group.name = line["name"] or command.group.name
            laid += 1
    return {"terrains": groups, "roads": laid, "notes": found["notes"],
            "moved": moved}


def _surface(name: str, tris, shift) -> dict:
    from core.site_lay import Soup
    points, index = Soup(tris, np.zeros(len(tris))).indexed()
    return {"name": name, "pts": [
        {"x": x + shift[0], "y": y + shift[1], "z": z}
        for x, y, z in points.tolist()], "faces": index.tolist()}


def save(scene, path: Path) -> int:
    """The terrains of the ``scene`` — the ground as it was and, where
    something is built, as it is to be — with their roads. How many terrains
    were written."""
    from core import roads
    from core import terrain_platform as tp
    from core.terrain_mesh import is_terrain
    surfaces, lines, count = [], [], 0
    for terrain in scene.groups:
        if not is_terrain(terrain) or not terrain.mesh.faces:
            continue
        count += 1
        shift = tp._entry(terrain).get(SURVEY) or (0.0, 0.0)
        surfaces.append(_surface(terrain.name, roads.placed(
            terrain, roads.bare(terrain)), shift))
        if roads.roads_of(terrain) or tp.platforms_of(terrain):
            surfaces.append(_surface(
                f"{terrain.name} - {tr('as built')}", roads.placed(
                    terrain, roads.built(terrain)[0]), shift))
        for road in roads.roads_of(terrain):
            d = roads.asked(road.name, roads.data(road))
            for p in d["pis"]:
                p["x"] += shift[0]
                p["y"] += shift[1]
            lines.append(d)
    if not count:
        raise LandXmlError(tr("There is no terrain to export"))
    text = civil.call("writeXml", name=Path(path).stem, surfaces=surfaces,
                      roads=lines, date=datetime.now().isoformat())
    from core.version import __version__
    text = re.sub(r"<Application [^>]*/>", '<Application name="IngeTrazo" '
                  f'version="{__version__}"/>', text, count=1)
    Path(path).write_text(text, encoding="utf-8")
    return count
