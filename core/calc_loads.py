# SPDX-License-Identifier: GPL-3.0-or-later
"""The loads as the user gives them in Calculation › Loads: what each storey,
slab or room is used for and finished with, the blocks of the walls, the
roofs, and loads put by hand.

Document data (:mod:`core.calc_store`): section ``uses`` — ``storeys`` by the
document's level, ``slabs``, ``rooms`` and ``roofs`` by the engine's number,
each an :data:`ENTRY`; ``walls``; ``less``, whether the loads of use are less
on columns and foundations — and section ``loads`` — ``items`` put by hand and
the ``cases`` of the user's own. A room says it before its slab, and the slab
before its storey. Nothing stands for what was not given."""
from __future__ import annotations

import math
from dataclasses import dataclass

from core import calc_store
from core import nbr6120 as code
from core.i18n import tr
from core.units import localized

#: What a storey, a slab or a room says: ``use`` (:data:`core.nbr6120.USES`);
#: ``q``, kN/m², the user's own and never under the table's; ``stock``, the
#: height of the goods, m; ``finish`` and ``under``, a key of ``FLOORS`` and
#: of ``UNDER`` or kN/m²; ``parts``, kN/m of the partitions with no place;
#: ``rail``, the weight of the railing on its free edges, kN/m.
ENTRY = ("use", "q", "stock", "finish", "under", "parts", "rail")
WHERE = ("storeys", "slabs", "rooms", "roofs")
#: What the walls say: the ``block`` of those of masonry; whether doors and
#: windows are taken ``open``, and with which ``frames``; ``types``, by the
#: engine's type, a kind of block or kN/m².
WALLS = {"block": None, "open": True, "frames": "aluminium", "types": {}}
KINDS = {"point": ("Point load", "kN", 1), "line": ("Line load", "kN/m", 2),
         "area": ("Area load", "kN/m²", 3), "tank": ("Water tank", "m", 3)}


class Refused(ValueError):
    """What the code does not take, said to the user."""


@dataclass(frozen=True)
class Loaded:
    """What an entry comes to, kN/m² but where said."""

    place: str = ""
    sort: str = "home"
    less: bool = False
    #: Of use, the partitions with no place in it.
    q: float = 0.0
    #: Of what lies on the slab and under it.
    finish: float = 0.0
    #: What may run into its columns (:attr:`core.nbr6120.Use.hit`).
    hit: tuple = ()
    #: On its free edges, kN/m: down, and the push on the railing; and the
    #: railing's own weight.
    edge: float = 0.0
    push: float = 0.0
    rail: float = 0.0
    #: The use itself (a key of :data:`core.nbr6120.USES`).
    use: str = ""


def uses(scene) -> dict:
    kept = calc_store.section(scene, "uses") or {}
    return {**{w: {} for w in WHERE}, "less": False, **kept,
            "walls": {**WALLS, **(kept.get("walls") or {})}}


def entry(kept: dict, storey=None, slab=None, room=None) -> dict:
    """What is said of a place, the nearest first."""
    out: dict = {}
    for where, key in (("storeys", storey), ("slabs", slab),
                       ("rooms", room)):
        own = kept[where].get(str(key)) or {}
        if "use" in own:                 # another use, another load
            out = {k: v for k, v in out.items() if k not in ("q", "stock")}
        out.update(own)
    return out


def worth(table: dict, value) -> float:
    """What a finish or a roof weighs: by its name in the table, or kN/m²."""
    return table[value][1] if isinstance(value, str) else float(value or 0.0)


def roof_weight(value, slope: float) -> float | None:
    """What a roof of that slope weighs on plan, kN/m²: with its frame, by
    its tiles alone, which lie along the slope, or as given; None when it is
    steeper than the table goes."""
    if value in code.TILES:
        return code.TILES[value][1] * math.hypot(1.0, slope)
    if slope > code.STEEP.get(value, math.inf) + 1e-6:
        return None
    return worth(code.ROOFS, value)


def loaded(said: dict, laid: float = 0.0) -> Loaded | None:
    """What an entry comes to; None while it has no use. ``laid``: what the
    slab's own layers weigh, which stands for a finish that was not said."""
    use = code.USES.get(said.get("use") or "")
    if use is None:
        return None
    q = max(use.load(said.get("stock") or 0.0), said.get("q") or 0.0)
    parts = code.partitions(said["parts"]) if said.get("parts") else 0.0
    return Loaded(
        use.place, use.sort, use.less, q + (parts or 0.0),
        (worth(code.FLOORS, said["finish"]) if "finish" in said else laid)
        + worth(code.UNDER, said.get("under")), use.hit,
        code.EDGE if use.edge else 0.0, use.edge,
        (said.get("rail") or 0.0) if use.edge else 0.0, said["use"])


def _kn(value: float) -> str:
    return localized(f"{value:.2f}".rstrip("0").rstrip("."))


def refusal(said: dict) -> str | None:
    """What the code does not take in an entry."""
    use = code.USES.get(said.get("use") or "")
    least = use.load(said.get("stock") or 0.0) if use else 0.0
    if use and said.get("q") and said["q"] < least - 1e-9:
        return tr("{name}: {q} kN/m² is under the least, {least} (NBR 6120, "
                  "Table 10)", name=tr(use.name), q=_kn(said["q"]),
                  least=_kn(least))
    if said.get("parts") and code.partitions(said["parts"]) is None:
        return tr("Partitions over 3 kN/m are drawn where they stand (NBR "
                  "6120, Table 11)")
    return None


def _kept(old: dict, change: dict) -> dict:
    return {k: v for k, v in {**old, **change}.items() if v not in (
        None, "", 0.0) or (k in ("finish", "under", "way") and v == 0.0)}


def keep(scene, where: str, key, **change):
    """The step that keeps what a storey, a slab, a room or a roof says (None
    takes it away: as what it is in). Raises :class:`Refused`."""
    if where not in WHERE:
        raise KeyError(where)
    kept = uses(scene)
    own = _kept(kept[where].get(str(key)) or {}, change)
    if "use" in change:
        own = {k: v for k, v in own.items() if k not in ("q", "stock")
               or k in change}
    if where != "roofs" and (why := refusal(own)):
        raise Refused(why)
    of = {k: v for k, v in kept[where].items() if k != str(key)}
    return calc_store.set_sections(scene, uses={
        **kept, where: {**of, str(key): own} if own else of})


def keep_walls(scene, **change):
    kept = uses(scene)
    return calc_store.set_sections(scene, uses={
        **kept, "walls": {**kept["walls"], **change}})


def keep_less(scene, on: bool):
    return calc_store.set_sections(scene, uses={**uses(scene),
                                                "less": bool(on)})


# ---- put by hand --------------------------------------------------------------

def by_hand(scene) -> dict:
    kept = calc_store.section(scene, "loads") or {}
    return {"items": list(kept.get("items") or ()),
            "cases": list(kept.get("cases") or ()),
            **({"factors": kept["factors"]} if kept.get("factors") else {})}


def put_factors(scene, **change):
    """The step that keeps the factors of the user's own: ``gamma`` ``{code:
    {kind: [permanent, of use, wind, temperature]}}``, None where the code's
    stands; ``psi`` ``{sort: [ψ0, ψ1, ψ2]}``; and ``mine``, combinations
    ``{"name", "state", "factors": {group: factor}}`` added to those of the
    code (:func:`core.combinations.groups`)."""
    kept = by_hand(scene)
    now = {**(kept.pop("factors", None) or {}), **change}
    for rows in (now.get("gamma") or {}).values():
        if any(k is not None and not 0 <= k <= 3 for row in rows.values()
               for k in row):
            raise Refused(tr("The factor of the loads goes from 0 to 3"))
    for row in (now.get("psi") or {}).values():
        if not 1.0 >= row[0] >= row[1] >= row[2] >= 0.0:
            raise Refused(tr("Of the three factors each is no larger than the "
                             "one before it, and none is over 1"))
    now = {k: v for k, v in now.items() if v}
    return _keep_loads(scene, {**kept, **({"factors": now} if now else {})})


def _keep_loads(scene, kept: dict):
    return calc_store.set_sections(scene, loads=kept if any(
        kept.values()) else None)


def _free_id(rows, letter: str) -> str:
    taken = {r["id"] for r in rows}
    return next(i for n in range(1, 10_000) if (i := f"{letter}{n}")
                not in taken)


def bad_item(item: dict) -> str | None:
    kind = KINDS.get(item.get("kind"))
    if kind is None or len(item.get("points") or ()) < kind[2]:
        return tr("Click where it is first")
    if not item.get("value"):
        return tr("Say how large it is")
    if item["kind"] == "line":
        (a, b), (c, d) = item["points"][:2]
        if (c - a) ** 2 + (d - b) ** 2 < 1e-4:
            return tr("The two points are the same")
    if kind[2] == 3:
        ring = item["points"]
        area = sum(p[0] * q[1] - p[1] * q[0] for p, q in zip(
            ring, [*ring[1:], ring[0]])) / 2
        if abs(area) < 1e-3:
            return tr("The outline has no area")
    return None


def put_item(scene, item: dict):
    """The step that keeps a load put by hand: a new one, or the one with its
    ``id``. ``level`` is the document's, ``up`` how high over it the
    storey is that it was put on; ``value`` in the unit of its kind (a
    tank: the height of the water), ``end`` that at the other end of a line;
    ``nature`` ``dead`` or ``use``, with its ``sort``, or a ``case`` of the
    user's own; ``weight``, of the empty tank, kN/m²."""
    return put_items(scene, [item])


def put_items(scene, new):
    """The step that keeps some of them at once."""
    kept = by_hand(scene)
    items = kept["items"]
    for item in new:
        if why := bad_item(item):
            raise Refused(why)
        item = dict(item)
        item.setdefault("id", _free_id(items, "c"))
        items = [item if o["id"] == item["id"] else o for o in items]
        if item not in items:
            items.append(item)
    return calc_store.set_sections(scene, loads={**kept, "items": items})


def drop_item(scene, i: str):
    kept = by_hand(scene)
    return _keep_loads(scene, {**kept, "items": [
        o for o in kept["items"] if o["id"] != i]})




def put_case(scene, case: dict):
    """The step that keeps a case of the user's own: ``name``, ``nature``
    (:data:`core.combinations.NATURES`), ``sort`` of one of use, and its own
    ``gamma`` and ``psi`` when they are not the code's."""
    kept = by_hand(scene)
    case = dict(case)
    if case.get("psi") and not (1.0 >= case["psi"][0] >= case["psi"][1]
                                >= case["psi"][2] >= 0.0):
        raise Refused(tr("Of the three factors each is no larger than the one "
                         "before it, and none is over 1"))
    if case.get("gamma") is not None and case["gamma"] < 1.0:
        raise Refused(tr("The factor of the loads is not under 1"))
    case.setdefault("id", _free_id(kept["cases"], "k"))
    cases = [case if o["id"] == case["id"] else o for o in kept["cases"]]
    if case not in cases:
        cases.append(case)
    return calc_store.set_sections(scene, loads={**kept, "cases": cases})


def drop_case(scene, i: str):
    """The step that takes away a case and what was put in it."""
    kept = by_hand(scene)
    return _keep_loads(scene, {
        **kept, "cases": [o for o in kept["cases"] if o["id"] != i],
        "items": [o for o in kept["items"] if o.get("case") != i]})
