# SPDX-License-Identifier: GPL-3.0-or-later
"""The levels of the project: a height and a name each (Project tab).

They belong to the document — ``scene.plugin_data["levels"]``, written by
``SetPluginDataCommand`` — so they are undone, saved in the .igz and gone
with a new project. A level the user gave no name is called by its place:
the ground floor at zero, the floors above it and the basements below."""
from __future__ import annotations

from core import units
from core.i18n import tr

KEY = "levels"
#: Two levels closer than this (metres) are the same one.
SAME = 1e-4


def items_of(scene) -> list[dict]:
    """The levels as stored, the highest first: ``{"id", "name", "z",
    "plan"}``, the name empty while the user gave none; ``plan`` False for a
    level that is only a reference (the top of a beam, a lintel) and has no
    floor plan. The ``id`` is the level's own whatever becomes of its name
    and height: one stored before levels had it goes by its height."""
    data = (getattr(scene, "plugin_data", None) or {}).get(KEY) or {}
    return sorted(({"id": str(lv.get("id") or f"{float(lv['z']):g}"),
                    "name": str(lv["name"]), "z": float(lv["z"]),
                    "plan": bool(lv.get("plan", True))}
                   for lv in data.get("items", ())), key=lambda lv: -lv["z"])


def levels_of(scene) -> list[dict]:
    """The levels, the highest first, every one with its name."""
    out = items_of(scene)
    floor = basement = 0
    for lv in reversed(out):
        if lv["z"] > SAME:
            floor += 1
            lv["name"] = lv["name"] or tr("Floor {n}", n=floor)
        elif lv["z"] >= -SAME:
            lv["name"] = lv["name"] or tr("Ground floor")
    for lv in out:
        if lv["z"] < -SAME:
            basement += 1
            lv["name"] = lv["name"] or tr("Basement {n}", n=basement)
    return out


def shown_in(scene) -> list[str]:
    """The views the user shows the levels in (:func:`view_key`); none
    until asked."""
    data = (getattr(scene, "plugin_data", None) or {}).get(KEY) or {}
    return [str(k) for k in data.get("shown", ())]


def view_key(scene, camera) -> str | None:
    """The view ``camera`` shows, as the levels remember it: the active
    section, ``"front"``, ``"right"``…, or ``"3d"``; None straight from
    above or below, where a level is no line."""
    if abs(camera.forward().z()) > 1.0 - 1e-7:
        return None
    cut = scene.active_section()
    if cut is not None:
        return f"section:{cut.uid}"
    return camera.standard_view() or "3d"


def payload(items, shown=()) -> dict:
    from core.group import new_uid
    return {"items": [{**lv, "id": lv.get("id") or new_uid()}
                      for lv in items], "shown": sorted(shown)}


def under(scene, z: float) -> float:
    """The height of the level that something at ``z`` stands on: the
    highest not above it, else the lowest; zero without levels."""
    heights = [lv["z"] for lv in items_of(scene)]
    return next((h for h in heights if h <= z + SAME),
                heights[-1] if heights else 0.0)


def outlines(scene, margin: float = 1.0) -> list:
    """Every level in 3D: the four corners of a rectangle round the model at
    its height."""
    from PySide6.QtGui import QVector3D
    lo, hi = scene.bounds()
    x0, y0, x1, y1 = ((-5.0, -5.0, 5.0, 5.0) if lo is None else
                      (lo.x() - margin, lo.y() - margin,
                       hi.x() + margin, hi.y() + margin))
    return [(lv, [QVector3D(x, y, lv["z"]) for x, y in
                  ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])
            for lv in levels_of(scene)]


def read_height(text: str):
    """The metres typed («3», «-1,5», «+3.00»), or None."""
    read = units.parse(text.strip().lstrip("+±").replace("−", "-"), "length",
                       units.model_unit())
    return read.value if read.ok else None
