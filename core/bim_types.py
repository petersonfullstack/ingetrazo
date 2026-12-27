# SPDX-License-Identifier: GPL-3.0-or-later
"""The types of the BIM engine's elements: listed, given and changed, those
of walls, floors and roofs with their layers. Each function that changes the
model returns the command to execute."""
from __future__ import annotations

from dataclasses import replace

from core.bim_link import BimCommand, BimLink, element_id, number
from core.history import CompoundCommand, RestampMaterialCommand
from core.i18n import tr
from core.units import localized

#: The categories whose types are made of layers.
LAYERED = ("wall", "floor", "roof")
#: What a layer is for, by the engine's names.
FUNCTIONS = ("Structure", "Substrate", "Insulation", "Finish", "Membrane")


def centimetres(metres: float) -> str:
    return localized(f"{metres * 100:.2f}".rstrip("0").rstrip("."))


def read(link: BimLink, kind: int) -> dict:
    """The type ``kind``: ``id``, ``name``, ``category``, ``params`` and,
    for one made of them, ``layers`` — ``material``, ``color``,
    ``thickness``, ``function`` of each, from the outside (or the top) in."""
    known = link.query("type_get", type=kind)
    colors = {m["name"]: tuple(c / 255 for c in m["color"])
              for m in link.project["materials"]}
    layers = [{"material": lay["material"], "thickness": lay["thickness"],
               "function": lay.get("function", "Structure"),
               "color": colors.get(lay["material"], (0.8, 0.8, 0.8))}
              for lay in known["params"].get("layers") or ()]
    return {"id": kind, "name": known["name"], "params": known["params"],
            "category": known["category"], "layers": layers}


def of(link: BimLink, element: str) -> dict:
    """The type of ``element``."""
    return read(link, link.row(element)["type"])


def thickness_of(kind: dict) -> float:
    return sum(lay["thickness"] for lay in kind["layers"])


def count(link: BimLink, kind: int) -> int:
    """How many elements have the type ``kind``."""
    return sum(row["type"] == kind
               for row in link.project["elements"].values())


def next_type(link: BimLink, category: str) -> int | None:
    """The type the next element of ``category`` takes: the last one chosen,
    else the project's first; None when it has none."""
    kinds = {t["id"] for t in link.types(category)}
    # Chosen for a tool of one material, or for the category at large.
    for key in (category, category.partition(":")[0]):
        if link.next.get(key) in kinds:
            return link.next[key]
    return min(kinds, default=None)


def free_name(link: BimLink, category: str, name: str,
              but: int | None = None) -> str:
    """``name``, numbered when a type of ``category`` other than ``but`` has
    it."""
    taken = {t["name"] for t in link.types(category) if t["id"] != but}
    free, n = name, 2
    while free in taken:
        free, n = f"{name} ({n})", n + 1
    return free


def make(link: BimLink, scene, like: int, name: str, layers=None,
         **params) -> int:
    """A type more, a copy of ``like`` with other layers or fields; inside a
    command."""
    category = read(link, like)["category"]
    made = link.run("type_duplicate", type=like,
                    name=free_name(link, category, name))["id"]
    _set(link, scene, made, layers, params)
    return made


def _set(link, scene, kind: int, layers, params) -> None:
    if layers is not None:
        for lay in layers:
            link.material(scene, lay["material"], lay["color"])
        params = {**params, "layers": [
            {k: lay[k] for k in ("material", "thickness", "function")}
            for lay in layers]}
    if params:
        link.run("type_set", type=kind, params=params)


def change_type(scene, kind: int, name: str, layers=None,
                **params) -> CompoundCommand:
    """The type ``kind`` with another name, other layers or fields, in every
    element that has it."""
    def work(link, scene):
        known = read(link, kind)
        if name != known["name"]:
            link.run("type_set", type=kind, name=free_name(
                link, known["category"], name, kind))
        _set(link, scene, kind, layers, params)
    return CompoundCommand([*_recolored(scene, layers), BimCommand(work)])


def new_type(scene, like: int, name: str, layers=None, groups=(),
             **params) -> CompoundCommand:
    """A type more, for the elements in ``groups``; with none, for the next
    ones drawn."""
    def work(link, scene):
        kind = make(link, scene, like, name, layers, **params)
        if groups:
            link.run("elements_set_type", type=kind,
                     ids=[number(element_id(g)) for g in groups])
        else:
            category = read(link, kind)["category"]
            for key in [k for k in link.next
                        if k.startswith(category + ":")]:
                del link.next[key]
            link.next[category] = kind
        return kind
    return CompoundCommand([*_recolored(scene, layers), BimCommand(work)])


def set_type(groups, kind: int) -> BimCommand:
    """The type ``kind`` for the elements in ``groups``."""
    return BimCommand(lambda link, _scene: link.run(
        "elements_set_type", type=kind,
        ids=[number(element_id(g)) for g in groups]))


def _recolored(scene, layers) -> list:
    """The document's materials whose colour the layers change."""
    out = {}
    for lay in layers or ():
        mine = scene.materials.get(lay["material"])
        if mine is not None and mine.color is not None and max(
                abs(a - b) for a, b in zip(mine.color, lay["color"])) > 0.004:
            out[mine.name] = RestampMaterialCommand(mine.name, replace(
                mine, color=tuple(lay["color"][:3])))
    return list(out.values())


def selected_ids(scene, *categories) -> list[int]:
    """The engine's numbers of the selected elements (of ``categories``)."""
    return [number(element_id(g)) for g in selected(scene)
            if not categories
            or scene.bim.row(element_id(g))["category"] in categories]


def selected(scene, category: str | None = None) -> list:
    """The selected groups that are elements (of ``category``)."""
    from core.group import Group
    link = scene.bim
    if link is None:
        return []
    groups = [g for g in scene.selection if isinstance(g, Group)
              and element_id(g) in link.shown]
    if category is None or not groups:
        return groups
    if not link.awake:
        from core.bim_link import CLASSES
        return [g for g in groups if (g.ifc or {}).get("class")
                == CLASSES[category]]
    return [g for g in groups
            if link.row(element_id(g))["category"] == category]
