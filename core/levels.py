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
    """The levels as stored, the highest first: ``{"name", "z"}``, the name
    empty while the user gave none."""
    data = (getattr(scene, "plugin_data", None) or {}).get(KEY) or {}
    return sorted(({"name": str(lv["name"]), "z": float(lv["z"])}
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
    return {"items": [dict(lv) for lv in items], "shown": sorted(shown)}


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


def read_entry(text: str):
    """What the field takes: a height, or a name and then a height
    («Terreno -1,5»), as ``(name, z)``; None when there is no height."""
    z = read_height(text)
    if z is not None:
        return "", z
    name, _space, last = text.strip().rpartition(" ")
    z = read_height(last) if name else None
    return None if z is None else (name.strip(), z)
