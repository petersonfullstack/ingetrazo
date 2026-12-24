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


def payload(items) -> dict:
    return {"items": [dict(lv) for lv in items]}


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
