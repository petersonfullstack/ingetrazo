# SPDX-License-Identifier: GPL-3.0-or-later
"""One storey copied to others, and typical storeys: tied to one of them, they
change with it, in the same step to undo.

What goes along is chosen (:data:`KINDS`), with what the structural design
keeps of each piece: its use, how it is held, its own criteria. The ties are
document data (section ``typical`` of :mod:`core.calc_store`): ``of`` a level,
``to`` others, ``what``, and ``made``, by level, the twin of each element with
the mark of what it was made from. An element of a tied storey changed by hand
stays so until the one it copies changes."""
from __future__ import annotations

import copy
import hashlib
import json

from core import calc_store, levels
from core.bim_link import BimCommand
from core.history import CommandRejected, CompoundCommand
from core.i18n import tr

#: What may go along: its name and the engine's categories.
KINDS = {
    "columns": ("Structural columns", ("column",)), "beams": ("Beams", ("beam",)),
    "slabs": ("Slabs", ("floor",)),
    "walls": ("Walls, doors and windows", ("wall",)),
    "rooms": ("Rooms", ("room", "roomseparator")),
    "stairs": ("Stairs", ("stair", "ramp")),
    "loads": ("Uses and loads", ())}
#: What the structure alone is.
STRUCTURE = ("columns", "beams", "slabs", "loads")


def engine_level(link, level: str) -> dict | None:
    """The engine's level of one of the document's."""
    n = link.level_ids.get(level)
    return next((lv for lv in link.project["levels"] if lv["id"] == n), None)


def on_level(link, level: str, what) -> list[int]:
    """The elements of those kinds drawn on a level."""
    own = engine_level(link, level)
    wanted = {c for k in what for c in KINDS[k][1]}
    return [] if own is None else sorted(
        int(n) for n, row in link.project["elements"].items()
        if row["level"] == own["id"] and row["category"] in wanted
        and row["host"] is None and row["razed"] is None)


def height_of(scene, level: str) -> float | None:
    """From a level up to the next that has a plan."""
    rows = sorted(levels.items_of(scene), key=lambda lv: lv["z"])
    own = next((lv for lv in rows if lv["id"] == level), None)
    return None if own is None else next(
        (lv["z"] - own["z"] for lv in rows if lv["z"] > own["z"] + 1.5),
        None)


def _export(link, ids) -> list[dict]:
    return link.query("elements_export", ids=list(ids))["elements"] \
        if ids else []


def _units(elements: list[dict]) -> dict:
    """What is copied as one: an element with those it carries (the doors of a
    wall), by its number."""
    own = {e["id"]: [e] for e in elements}
    out = {}
    for e in elements:
        (_name, params), = e["kind"].items()
        host = params.get("host") if isinstance(params, dict) else None
        if host in own and host != e["id"]:
            own[host].append(e)
        else:
            out[e["id"]] = own[e["id"]]
    return out


def _mark(unit: list[dict]) -> str:
    """What tells whether an element changed; its name in the drawing is its
    own."""
    plain = [{k: v for k, v in e.items() if k not in ("uid", "mark")}
             for e in unit]
    return hashlib.sha1(json.dumps(plain, sort_keys=True).encode()
                        ).hexdigest()[:12]


def _taller(unit: list[dict], was: float | None, now: float | None,
            above: bool) -> list[dict]:
    """The unit as it is in a storey of another height: what hangs from the
    next storey stays at it. ``above``: whether there is one."""
    out = copy.deepcopy(unit)
    more = now - was if was and now else 0.0
    for e in out:
        (name, params), = e["kind"].items()
        if name in ("Beam", "Column", "Floor"):
            e["mark"] = ""                # each storey has its own names
        if name == "Beam" and was and params["top_offset"] > .5 * was:
            params["top_offset"] += more
            if params.get("end_offset") is not None:
                params["end_offset"] += more
        if name == "Wall" and params.get("top") == "Unconnected" and was \
                and params["height"] > .5 * was:
            params["height"] += more
        if name == "Column" and not above and isinstance(
                params.get("top"), dict):
            params["top"] = "Unconnected"
            params["height"] = was or params["height"]
    return out


def _paste(link, scene, units: dict, source: str, target: str) -> dict:
    """The units on ``target``: ``{element: its twin}``."""
    level = engine_level(link, target)
    was, now = height_of(scene, source), height_of(scene, target)
    out = {}
    for unit in units.values():
        # One by one: which became which is then known.
        made = link.run("elements_paste", elements=_taller(
            unit, was, now, now is not None), level=level["id"])["created"]
        out.update(zip((e["id"] for e in unit), made))
    return out


# ---- what the design keeps of each piece -------------------------------------------

def _twins(scene, pairs: dict, source: str, target: str,
           gone=()) -> dict:
    """The sections of the design with what they say of each element said of
    its twin; of ``gone`` nothing any more."""
    uses = copy.deepcopy(calc_store.section(scene, "uses") or {})
    held = copy.deepcopy(calc_store.section(scene, "restraints") or {})
    criteria = copy.deepcopy(calc_store.section(scene, "criteria"))
    loads = copy.deepcopy(calc_store.section(scene, "loads") or {})
    tables = [uses.setdefault(k, {}) for k in ("slabs", "rooms", "roofs")]
    tables += [held.setdefault(k, {}) for k in ("beams", "columns", "slabs")]
    if criteria is not None:
        tables.append(criteria.setdefault("pieces", {}))
    for table in tables:
        for n in gone:
            table.pop(str(n), None)
        for one, other in pairs.items():
            table.pop(str(other), None)
            if str(one) in table:
                table[str(other)] = copy.deepcopy(table[str(one)])
    storeys = uses.setdefault("storeys", {})
    storeys.pop(target, None)
    if source in storeys:
        storeys[target] = copy.deepcopy(storeys[source])
    items = [i for i in loads.get("items", ()) if not (
        i["level"] == target and i.get("twin"))]
    for i in list(items):
        if i["level"] == source:
            items.append({**i, "id": f"{i['id']}@{target}", "level": target,
                          "twin": i["id"]})
    out = {"uses": {k: v for k, v in uses.items() if v != {}} or None,
           "restraints": {k: v for k, v in held.items() if v} or None,
           "loads": {**loads, "items": items} if items or loads.get(
               "cases") else None}
    if criteria is not None:
        out["criteria"] = criteria
    return out


class _Step(CompoundCommand):
    """A change of the engine and, after it, what the document keeps of what
    it made, which is only known then."""

    def __init__(self, bim: BimCommand, after) -> None:
        super().__init__([bim])
        self._after = after
        self.result = None

    def do(self, scene) -> None:
        if self._after is None:
            super().do(scene)
            return
        bim = self.commands[0]
        bim.do(scene)
        self.result = bim.result
        try:
            later = self._after(scene, bim.result)
            if later is not None:
                later.do(scene)
                self.commands.append(later)
        except BaseException:
            bim.undo(scene)
            raise
        self._after = None


def copy_storey(source: str, targets, what=STRUCTURE,
                replace: bool = False) -> _Step:
    """A storey on others, as one step; ``replace``: what they have of those
    kinds is taken away first."""
    targets = [t for t in targets if t != source]

    def work(link, scene):
        if engine_level(link, source) is None or not targets:
            raise CommandRejected(tr("Choose the storey and where it goes"))
        units = _units(_export(link, on_level(link, source, what)))
        out = {}
        for target in targets:
            gone = on_level(link, target, what) if replace else []
            if gone:
                link.run("elements_delete", ids=gone)
            out[target] = (_paste(link, scene, units, source, target), gone)
        return out

    def after(scene, made):
        if "loads" not in what:
            return None
        return _said(scene, source, made)
    return _Step(BimCommand(work), after)


def _said(scene, source: str, made: dict, **more):
    """The step that says of the twins what is said of what they copy."""
    from types import SimpleNamespace
    data = copy.deepcopy(scene.plugin_data.get(calc_store.KEY) or {})
    now = SimpleNamespace(plugin_data={calc_store.KEY: data})
    for target, (pairs, gone) in made.items():
        for name, value in _twins(now, pairs, source, target, gone).items():
            if value is None:
                data.pop(name, None)
            else:
                data[name] = value
    return calc_store.set_sections(scene, **{
        **{k: data.get(k) for k in ("uses", "restraints", "loads",
                                    "criteria")}, **more})


# ---- many at once ----------------------------------------------------------------------

def new_ones(scene, rows, tied: bool = False, **said) -> CompoundCommand:
    """New levels over the highest there is, or from the ground: ``rows`` are
    ``(name, height)`` from the lowest up. ``said``: the use and the loads of
    them all (:func:`core.calc_loads.keep`); ``tied``: what is drawn on the
    first is on the others too, from now on."""
    from core.group import new_uid
    from core.history import SetPluginDataCommand
    there = levels.items_of(scene)
    z = max((lv["z"] for lv in there), default=0.0)
    made = [] if there else [{"id": new_uid(), "name": "", "z": 0.0,
                              "plan": True}]
    new = []
    for name, high in rows:
        if high <= levels.SAME:
            raise CommandRejected(tr("A storey has some height"))
        z = round(z + high, 4)
        new.append({"id": new_uid(), "name": name.strip(), "z": z,
                    "plan": True})
    if not new:
        raise CommandRejected(tr("Say how many storeys"))
    steps = [SetPluginDataCommand(levels.KEY, levels.payload(
        [*there, *made, *new], levels.shown_in(scene)))]
    change = {}
    said = {k: v for k, v in said.items() if v not in (None, "")}
    if said:
        uses = copy.deepcopy(calc_store.section(scene, "uses") or {})
        uses.setdefault("storeys", {}).update({
            lv["id"]: dict(said) for lv in new})
        change["uses"] = uses
    if tied and len(new) > 1:
        to = [lv["id"] for lv in new[1:]]
        change["typical"] = [*ties(scene), {
            "of": new[0]["id"], "to": to, "what": list(STRUCTURE),
            "made": {t: {} for t in to}}]
    if change:
        steps.append(calc_store.set_sections(scene, **change))
    return CompoundCommand(steps)


# ---- tied storeys --------------------------------------------------------------------

def ties(scene) -> list[dict]:
    """The ties of the levels there still are."""
    there = {lv["id"] for lv in levels.items_of(scene)}
    out = []
    for g in calc_store.section(scene, "typical") or ():
        to = [t for t in g["to"] if t in there]
        if g["of"] in there and to:
            out.append({**g, "to": to})
    return out


def master(scene, level: str) -> str | None:
    """The level whose uses and loads those of ``level`` are a copy of."""
    return next((g["of"] for g in ties(scene) if level in g["to"]
                 and "loads" in g["what"]), None)


def tie(source: str, targets, what=STRUCTURE) -> _Step:
    """``targets`` tied to ``source`` from now on: what they had of those
    kinds gives way to a copy of its."""
    targets = [t for t in targets if t != source]

    def work(link, scene):
        if engine_level(link, source) is None or not targets:
            raise CommandRejected(tr("Choose the storey and where it goes"))
        taken = {t for g in ties(scene) for t in (g["of"], *g["to"])
                 if g["of"] != source}
        if taken & {source, *targets}:
            raise CommandRejected(tr("One of them is already tied to another "
                                     "storey"))
        units = _units(_export(link, on_level(link, source, what)))
        out = {}
        for target in targets:
            gone = on_level(link, target, what)
            if gone:
                link.run("elements_delete", ids=gone)
            out[target] = (_paste(link, scene, units, source, target), gone)
        return out, {str(n): _mark(u) for n, u in units.items()}

    def after(scene, result):
        made, marks = result
        kept = [g for g in ties(scene) if g["of"] != source]
        kept.append({"of": source, "to": targets, "what": list(what),
                     "made": {t: _rows(pairs, marks) for t, (pairs, _gone)
                              in made.items()}})
        if "loads" in what:
            return _said(scene, source, made, typical=kept)
        return calc_store.set_sections(scene, typical=kept)
    return _Step(BimCommand(work), after)


def _rows(pairs: dict, marks: dict) -> dict:
    """``{element: [its twin, the mark, the twins of what it carries]}``."""
    return {str(n): [twin, marks.get(str(n), "")]
            for n, twin in pairs.items()}


def untie(scene, source: str):
    """The step that lets the storeys tied to ``source`` go their own way, as
    they are."""
    kept = [g for g in ties(scene) if g["of"] != source]
    return calc_store.set_sections(scene, typical=kept or None)


def follow(scene) -> list:
    """After a change: the tied storeys made as the one they copy is now. The
    commands come back applied, for the history to fold into the same step."""
    groups, link = ties(scene), scene.bim
    if not groups or link is None or not link.awake:
        return []
    said = json.dumps({k: v for k, v in scene.plugin_data[
        calc_store.KEY].items() if k not in ("typical", "soil", "prices")},
                      sort_keys=True)
    now = (link.project["revision"], said, str(levels.items_of(scene)))
    if link.tied == now:
        return []
    out = []
    for g in groups:
        if engine_level(link, g["of"]) is not None:
            out += _follow(scene, link, g)
    link.tied = (link.project["revision"], json.dumps(
        {k: v for k, v in scene.plugin_data[calc_store.KEY].items()
         if k not in ("typical", "soil", "prices")}, sort_keys=True), now[2])
    return out


def _follow(scene, link, g: dict) -> list:
    units = _units(_export(link, on_level(link, g["of"], g["what"])))
    marks = {str(n): _mark(u) for n, u in units.items()}
    rows = link.project["elements"]
    plan = {}
    for target in g["to"]:
        if engine_level(link, target) is None:
            continue
        made = g["made"].get(target) or {}
        inside = {str(e["id"]) for u in units.values() for e in u}
        # An element that a wall carries has no mark: it goes with the wall.
        stale = [n for n, (_twin, mark) in made.items()
                 if mark and marks.get(n) != mark]
        fresh = [n for n in marks if n not in made or n in stale]
        gone = [n for n in made if n not in inside]
        if stale or fresh or gone:
            plan[target] = (made, stale, fresh, gone)
    if not plan and "loads" not in g["what"]:
        return []
    result: dict = {}
    steps = []
    if plan:
        def work(link, scene):
            for target, (made, stale, fresh, gone) in plan.items():
                away = [made[n][0] for n in {*stale, *gone}
                        if str(made[n][0]) in rows]
                if away:
                    link.run("elements_delete", ids=away)
                result[target] = (_paste(link, scene, {
                    n: units[int(n)] for n in fresh}, g["of"], target), away)
            return result
        step = BimCommand(work)
        step.do(scene)
        steps.append(step)
    new = copy.deepcopy(g)
    every = {}
    for target in g["to"]:
        pairs, away = result.get(target, ({}, []))
        old = {n: r for n, r in (g["made"].get(target) or {}).items()
               if target not in plan or n not in {
                   *plan[target][1], *plan[target][3]}}
        new["made"][target] = {**old, **_rows(pairs, marks)}
        every[target] = ({int(n): r[0] for n, r in new["made"][
            target].items()}, away)
    kept = [new if o["of"] == g["of"] else o for o in ties(scene)]
    try:
        later = _said(scene, g["of"], every, typical=kept) \
            if "loads" in g["what"] else calc_store.set_sections(
                scene, typical=kept)
        before = scene.plugin_data.get(calc_store.KEY)
        later.do(scene)
        if scene.plugin_data.get(calc_store.KEY) != before:
            steps.append(later)
    except BaseException:
        for step in reversed(steps):
            step.undo(scene)
        raise
    return steps
