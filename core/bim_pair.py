# SPDX-License-Identifier: GPL-3.0-or-later
"""What is done to one element of the BIM engine by another: trimmed to it,
taken to its line, joined to it. ``PAIRS`` says of each what may be picked and
the command that does it (tools/bim_pair.py picks them)."""
from __future__ import annotations

from dataclasses import dataclass

from core.bim_link import BimCommand, element_id, number
from core.bim_place import Option

LINEAR = ("wall", "beam", "grid")


@dataclass(frozen=True)
class Pair:
    icon: str
    name: str
    #: What to do, for the line under the view.
    about: str
    #: The categories of the first and of the second one picked.
    first: tuple
    second: tuple
    #: ``(first id, where, second id, where, fields) → command, arguments``.
    call: object
    options: tuple = ()
    #: Whether the second one stays to be used with the next.
    keeps: bool = False
    #: Whether one is enough, for the elements selected: ``call(id, where,
    #: selected ids, None, fields)``.
    alone: bool = False


PAIRS = {
    "trim": Pair(
        "trim-corner", "Trim to a Corner", "Click the part to keep of one "
        "wall, beam or grid line, then of the other: they meet at a corner.",
        LINEAR, LINEAR, lambda a, p, b, q, _v: ("trim_corner", {
            "a": a, "b": b, "pick_a": p, "pick_b": q})),
    "extend": Pair(
        "trim-extend", "Trim or Extend", "Click the element to reach, then "
        "the part to keep of each one that goes up to it.", LINEAR, LINEAR,
        lambda a, _p, b, q, _v: ("trim_extend", {
            "reference": a, "id": b, "pick": q}), keeps=True),
    "align": Pair(
        "align", "Align", "Click the line to follow, on a wall, a column or "
        "a grid line, then the side of what goes to it.", (), (),
        lambda a, p, b, q, _v: ("element_align", {
            "reference": a, "reference_pick": p, "id": b, "pick": q}),
        keeps=True),
    "fillet": Pair(
        "draw-fillet", "Round Corner", "Click two walls: a curved one joins "
        "them.", ("wall",), ("wall",),
        lambda a, p, b, q, v: ("wall_fillet", {
            "a": a, "b": b, "pick_a": p, "pick_b": q,
            "radius": v["radius"] or 1.0}),
        (Option("radius", "Radius", default=1.0),)),
    "roof_join": Pair(
        "roof-join", "Join Roofs", "Click the roof whose end runs on, then "
        "the one it meets.", ("roof",), ("roof",),
        lambda a, _p, b, _q, _v: ("roof_join", {"roof": a, "to": b})),
    "mirror": Pair(
        "mirror-pick", "Mirror", "With the elements selected, click the wall, "
        "the beam or the grid line they are mirrored about.",
        (*LINEAR, "railing"), (), lambda a, _p, ids, _q, v: (
            "elements_mirror", {"axis_element": a, "ids": ids,
                                "copy": v["copy"]}),
        (Option("copy", "Copy", "check", True),), alone=True),
}


def join(key: str, first: str, at, second: str, there,
         values: dict) -> BimCommand:
    """The command of the pair ``key`` on the elements ``first`` and
    ``second`` picked ``at`` and ``there`` (x, y)."""
    command, args = PAIRS[key].call(
        number(first), [round(float(c), 5) for c in at[:2]],
        number(second), [round(float(c), 5) for c in there[:2]], values)
    return BimCommand(lambda link, _scene: link.run(command, **args) and None)


def alone(key: str, picked: str, at, groups, values: dict) -> BimCommand:
    """The command of the pair ``key`` that takes one element for all those
    of ``groups``."""
    from core import bim_blocks
    command, args = PAIRS[key].call(
        number(picked), at, [number(element_id(g)) for g in groups], None,
        values)
    # A copy of a wall in blocks is one, too: the engine knows nothing of it.
    known = [bim_blocks.of(g) for g in groups]

    def work(link, _scene):
        rows = link.project["elements"]
        mine = [rows[str(number(element_id(g)))]["category"] for g in groups]
        made = link.run(command, **args) or {}
        now = link._engine.ask("project")["elements"]
        copies = [n for n in made.get("created") or ()
                  if now.get(str(n), {}).get("category") == "wall"]
        walls = [k for k, c in zip(known, mine) if c == "wall"]
        return dict(zip(map(link.id_of, copies), walls)) if len(
            copies) == len(walls) else {}

    def then(link, scene, step):
        given, step.result = step.result, None
        for i, blocks in given.items():
            if blocks and i in link.shown:
                bim_blocks.give(link, scene, step, i, blocks)
        bim_blocks.follow(link, scene, step)
    return BimCommand(work, then)
