# SPDX-License-Identifier: GPL-3.0-or-later
"""Bars put in the model by the criteria of the project and NBR 6118: the
typical reinforcement of beams, columns and slabs, the lengths of every set
(cover, laps, anchorage, hooks), which follow the criteria when they change,
and the one-click repairs of the Check Reinforcement window.

The typical reinforcement is the least the code asks for before the forces are
known: a start, not a design. The engine draws the bars; the lengths it is given
hang on the piece they are in, so they follow it when it moves."""
from __future__ import annotations

import json
import math

import numpy as np

from core import bim_members, calc_criteria
from core import nbr6118 as code
from core.bim_bars import BarSet, bar_sets
from core.bim_link import BimCommand
from core.bim_members import Beam, Column, Member, Members, Slab
from core.calc_criteria import Criteria
from core.history import CommandRejected, CompoundCommand
from core.i18n import tr
from core.rebar_check import (aside, beam_laps, goes_up, known_steel, lap_zones,
                              layout_of, main_lines, stirrup_legs,
                              stirrup_places)


def up(value: float, step: float = .01) -> float:
    """``value`` rounded up to a whole ``step``."""
    return round(math.ceil(value / step - 1e-6) * step, 4)


def down(value: float, step: float = .01) -> float:
    return round(math.floor(value / step + 1e-6) * step, 4)


def _apart(most: float) -> float:
    """A spacing the work can measure: whole 5 cm, or whole centimetres
    under 10."""
    return down(most, .05) if most >= .10 - 1e-9 else max(down(most), .02)


def bar_type(link, steel: str, diameter: float) -> int:
    """The engine's type of that bar, made from the nearest one when the
    project has none; inside a command."""
    known = [(t["id"], link.query("type_get", type=t["id"])["params"])
             for t in link.types("rebar")]
    for n, params in known:
        if params.get("grade") == steel and abs(
                params["diameter"] - diameter) < 1e-6:
            return n
    like = min(known, key=lambda k: abs(k[1]["diameter"] - diameter))[0]
    name = tr("Bar {steel} ø {size} mm", steel=steel,
              size=f"{diameter * 1000:.1f}")
    made = link.run("type_duplicate", type=like, name=name)["id"]
    params = {"diameter": diameter, "grade": steel}
    if "mass" in dict(known)[like]:
        params["mass"] = None
    link.run("type_set", type=made, params=params)
    return made


# ---- the lengths of a set --------------------------------------------------------

def _good(member: Member, layout: dict) -> bool:
    """Whether the bars of a set bond well where they lie."""
    if isinstance(member, Beam):
        low = layout.get("Longitudinal", {}).get("face") == "Bottom"
        return low or code.good_bond(member.height, member.height - .04)
    if isinstance(member, Slab):
        top = layout.get("SlabStraight", {}).get("top", True)
        return not top or code.good_bond(member.thickness,
                                         member.thickness - .03)
    return isinstance(member, Column)


def lengths(member: Member, layout: dict, steel: str, diameter: float,
            criteria: Criteria) -> dict:
    """What the code gives a set of ``member``, as the engine keeps it:
    ``cover``, ``splice``, ``anchorage`` and the ``hooks`` of stirrups, those
    that go with its ``layout``."""
    kind = next(iter(layout))
    out: dict = {"cover": criteria.cover(member.group, member.id)}
    if kind == "Stirrups":
        angle = float(criteria["hook"])
        # The engine never makes them shorter than 5 cm.
        out["hooks"] = {"angle": angle, "tail": round(max(
            code.stirrup_tail(diameter, angle) / diameter, 5.0), 3)}
    if kind in ("Stirrups", "Ties", "WallTies", "CapSides", "PileTies",
                "PileSpiral", "SlabTrim", "StripTransverse"):
        return out
    concrete = criteria.concrete(member.group, member.id)
    lb = code.basic_anchorage(concrete, steel, diameter,
                              _good(member, layout))
    stock = criteria["stock"]
    if diameter > code.MOST_LAPPED + 1e-6:
        return out                       # not to be lapped (9.5.2)
    if isinstance(member, Column):
        out["splice"] = {"lap": up(code.compression_lap(lb, diameter)),
                         "max_length": min(stock, criteria["column"][
                             "long"] or stock)}
        return out
    # The engine laps every other bar at a place: half of them, or one more
    # of an odd number.
    count = layout[kind].get("count", 0) if kind == "Longitudinal" else 0
    share = math.ceil(count / 2) / count if count else .51
    out["splice"] = {"lap": up(code.tension_lap(lb, diameter, share)),
                     "max_length": stock}
    if isinstance(member, Beam) and kind in ("Longitudinal", "Sides"):
        out["anchorage"] = {
            "length": round(min(max(lb / diameter, 10.0), 100.0), 3),
            "hook": "auto",
            "leg": round(max(code.hook_leg(steel, diameter) / diameter,
                             8.0), 3),
            "over": up(code.tension_lap(lb, diameter, 1.0))}
    return out


def _same(kept, wanted) -> bool:
    """Whether what a set keeps is what was ``wanted`` (part of it)."""
    if isinstance(wanted, dict):
        return isinstance(kept, dict) and all(
            _same(kept.get(k), v) for k, v in wanted.items())
    if isinstance(wanted, float) and isinstance(kept, (int, float)):
        return abs(kept - wanted) < 1e-3
    return kept == wanted


def _short(kept, wanted, key: str = "") -> bool:
    """Whether what a set keeps does not reach what the code wants of it; of
    the longest bar, whether it passes it."""
    if isinstance(wanted, dict):
        return not isinstance(kept, dict) or any(
            _short(kept.get(k), v, k) for k, v in wanted.items())
    if isinstance(wanted, (int, float)):
        return not isinstance(kept, (int, float)) or (
            kept > wanted + 1e-3 if key == "max_length"
            else kept < wanted - 1e-3)
    return False


def _most(kept, wanted, key: str = ""):
    """``wanted``, with what ``kept`` has better of."""
    if isinstance(wanted, dict):
        kept = kept if isinstance(kept, dict) else {}
        return {**kept, **{k: _most(kept.get(k), v, k)
                           for k, v in wanted.items()}}
    if isinstance(wanted, (int, float)) and isinstance(kept, (int, float)):
        return (min if key == "max_length" else max)(kept, wanted)
    return wanted if kept is None or not isinstance(wanted, str) else kept


def _params(bars: BarSet, given: dict, raising: bool = False) -> dict:
    """What changes in the set for it to have ``given`` (of
    :func:`lengths`); ``raising`` only what is short of it, never less than
    it has."""
    params, kind = {}, layout_of(bars)
    layout = bars.set["layout"][kind]
    for key, value in given.items():
        kept = layout.get("hooks") if key == "hooks" else bars.set.get(key)
        if _same(kept, value) or raising and not _short(kept, value):
            continue
        if raising and not (key == "hooks" and kept
                            and kept["angle"] != value["angle"]):
            value = _most(kept, value)
        if key == "hooks":
            params["layout"] = {kind: {**layout, "hooks": value}}
        else:
            params[key] = {**(kept or {}), **value} if isinstance(
                value, dict) else value
    return params


def _put(link, changes) -> int:
    """``(set, params)`` of several sets, those that change alike at once:
    how many changed."""
    alike: dict = {}
    for bars, params in changes:
        if params:
            alike.setdefault(json.dumps(params, sort_keys=True), (
                params, []))[1].append(int(bars.id))
    for params, ids in alike.values():
        link.run("elements_set", ids=ids, params=params)
    return sum(len(ids) for _params, ids in alike.values())


def _placed(bars: BarSet) -> bool:
    """Whether a design says where its bars start and end."""
    return bool((bars.set or {}).get("placement"))


def _by_host(link, hosts=None) -> dict:
    """The sets that can be changed here, by the number of their piece."""
    out: dict = {}
    for s in bar_sets(link, hosts):
        if s.host and s.set and layout_of(s):
            out.setdefault(int(s.host), []).append(s)
    return out


def follow(link, before: Criteria, after: Criteria) -> int:
    """The sets whose lengths were those of the code under the criteria
    ``before`` take those of ``after``; what the user changed by hand stays.
    How many changed. Inside a command."""
    members, changes = bim_members.read(link), []
    for n, sets in _by_host(link).items():
        member = members.all.get(n)
        if member is None:
            continue
        for bars in sets:
            if not known_steel(bars):
                continue
            given = _followed(member, bars, bars.grade, bars.diameter,
                              before, after)
            params = _params(bars, given)
            was, now = (_spacing(member, sets, bars, c)
                        for c in (before, after))
            _nearer_as(bars, params, was, now)
            changes.append((bars, params))
    return _put(link, changes) + starters(
        link, after, members, members.of("column"), ask=False)


def _followed(member, bars, steel, diameter, before, after) -> dict:
    """What a set takes when it had the lengths of the code: those of the
    bar ``steel`` and ``diameter`` under ``after``."""
    layout = bars.set["layout"]
    was = lengths(member, layout, bars.grade, bars.diameter, before) \
        if known_steel(bars) else {}
    now = lengths(member, layout, steel, diameter, after)
    kept = {**bars.set, "hooks": layout[layout_of(bars)].get("hooks")}
    return {k: v for k, v in now.items()
            if v != was.get(k) and _same(kept.get(k), was.get(k))
            and not (_placed(bars) and k in ("splice", "anchorage"))}


def _spacing(m: Member, sets: list[BarSet], bars: BarSet,
             criteria: Criteria) -> float | None:
    """How far apart the code lets the stirrups or the ties ``bars`` of the
    piece stand, with its main bars; None for other bars."""
    main = [s for s in sets if layout_of(s) == "Longitudinal"]
    if layout_of(bars) not in ("Stirrups", "Ties") or not main or not all(
            map(known_steel, [*main, bars])) or _placed(bars):
        return None
    thin = min(s.diameter for s in main)
    thick = max(s.diameter for s in main)
    if isinstance(m, Column):
        most = code.column_stirrups(min(m.size), thin, main[0].grade)
        if bars.diameter < thick / 4 - 1e-6:
            most = min(most, 90 * (bars.diameter * 1000) ** 2
                       / (thick * 1000) / (code.YIELD[main[0].grade]
                                           / code.MPA))
    elif isinstance(m, Beam):
        d = m.height - criteria.cover(m.group, m.id) - bars.diameter \
            - thick / 2
        most = min(code.beam_stirrups(d), bars.set.get("legs", 2) * code.area(
            bars.diameter) / (code.least_stirrups(criteria.concrete(
                m.group, m.id), bars.grade) * m.width))
    else:
        return None
    return _apart(most)


def _nearer_as(bars, params, was, now) -> None:
    """The stirrups that stood as far apart as the code let them do so
    still."""
    if was is None or now is None or was == now:
        return
    kind = layout_of(bars)
    layout = params.get("layout", {kind: bars.set["layout"][kind]})[kind]
    if abs(layout["spacing"] - was) < 1e-3:
        params["layout"] = {kind: {**layout, "spacing": now}}


def change(scene, criteria: Criteria):
    """The step that keeps ``criteria`` in the document, the bars drawn by
    the ones before following them."""
    before = calc_criteria.of(scene)
    if scene.bim is not None and scene.bim.awake:
        criteria = calc_criteria.pruned(
            criteria, scene.bim.project["elements"])
    steps = [calc_criteria.keep(scene, criteria)]
    if before is not None and scene.bim is not None \
            and scene.bim.has_project:
        steps.append(_following(scene, before, criteria))
    return CompoundCommand(steps)


def _following(scene, before: Criteria, after: Criteria):
    """The step that has the bars follow the criteria; those of the
    calculation are still its own after it."""
    from core import calc_design, calc_store
    from core.storeys import _Step
    armed = calc_store.section(scene, "armed") or {}

    def work(link, _scene):
        now = calc_design.signs(link, [
            int(n) for n in armed if n in link.project["elements"]])
        own = [n for n, mark in now.items() if armed.get(n) == mark]
        follow(link, before, after)
        return own

    def then(scene, own):
        now = calc_design.signs(scene.bim, [int(n) for n in own])
        return calc_store.set_sections(scene, armed={
            **armed, **now}) if any(armed[n] != m for n, m in now.items()) \
            else None
    return _Step(BimCommand(work), then)


# ---- the typical reinforcement ------------------------------------------------------

class NoBar(CommandRejected):
    """No bar of the criteria serves the piece."""


def _pick(criteria: Criteria, use: str, fits, member: Member):
    """The thinnest bar of ``use`` that ``fits``, with what it says of it."""
    for steel, d in criteria.bars(use):
        found = fits(steel, d)
        if found is not None:
            return steel, d, found
    raise NoBar(tr("{piece}: none of the bars of “{use}” serves it; change "
                   "them in Project Criteria", piece=member.name,
                   use=tr(calc_criteria.USES[use][1])))


def _create(link, member, layout: str, steel, d, criteria, key: dict,
            **given) -> int:
    """A set of the engine with the lengths of the code; ``key`` is its
    layout as the engine will keep it."""
    took = lengths(member, key, steel, d, criteria)
    args = {"host": member.id, "layout": layout, "cover": took["cover"],
            "type": bar_type(link, steel, d), **given}
    if "hooks" in took:
        args |= {"hook": took["hooks"]["angle"],
                 "tail": took["hooks"]["tail"]}
    if "splice" in took:
        args["lap"] = took["splice"]["lap"]
        if isinstance(member, Beam):
            args["max_length"] = took["splice"]["max_length"]
    if "anchorage" in took:
        a = took["anchorage"]
        args |= {"anchor": a["length"], "anchor_leg": a["leg"],
                 "anchor_over": a["over"]}
    return link.run("rebar_create", **args)["id"]


def column_bars(m: Column, criteria: Criteria) -> tuple:
    """The typical bars of a column: the main ones, with how many on each
    face, the stirrups, and how far apart they stand."""
    cover = criteria.cover(m.group, m.id)
    aggregate, side = criteria.aggregate(m.group, m.id), min(m.size)

    def faces(d: float, thin: float) -> tuple:
        """The bars on the sides across the width and on those along the
        depth, near enough to one another."""
        inset = 2 * (cover + thin + d / 2)
        most = code.column_apart(side)
        return tuple(max(2, 1 + math.ceil((s - inset) / most - 1e-6))
                     for s in m.size)

    def main(steel, d):
        if d > side / 8 + 1e-6 or d < .010 - 1e-6:
            return None
        thin = .005
        if m.round:
            around = math.pi * (m.size[0] - 2 * (cover + thin) - d)
            count = max(6, math.ceil(around / code.column_apart(side)))
            count = max(count, math.ceil(code.COLUMN_LEAST * m.area
                                         / code.area(d) - 1e-6))
            return (count,) if around / count - d >= code.clear_between(
                d, aggregate) else None
        w, depth = faces(d, thin)
        while (2 * (w + depth) - 4) * code.area(d) < \
                code.COLUMN_LEAST * m.area - 1e-9:
            # One more on the pair of faces with the bars farthest apart.
            if m.size[0] / (w - 1) >= m.size[1] / (depth - 1):
                w += 1
            else:
                depth += 1
        for n, s in zip((w, depth), m.size):
            if (s - 2 * (cover + thin) - d) / (n - 1) - d < \
                    code.clear_between(d, aggregate):
                return None
        return w, depth
    steel, d, count = _pick(criteria, "column_main", main, m)
    held, t, _ = _pick(criteria, "column_stirrup", lambda _s, t: True
                       if t >= max(.005, d / 4) - 1e-6 else None, m)
    return (steel, d, count), (held, t), _apart(
        code.column_stirrups(side, d, steel))


def typical_column(link, m: Column, criteria: Criteria,
                   bars: tuple | None = None) -> list[int]:
    """The typical bars of a column, or those ``bars``, told as
    :func:`column_bars` does."""
    (steel, d, count), (held, t), apart = bars or column_bars(m, criteria)
    given = {"count": count[0]} if m.round else {
        "faces": [count[0], count[1], count[0], count[1]]}
    made = [_create(link, m, "perimeter", steel, d, criteria,
                    {"Longitudinal": {"face": "Perimeter"}},
                    lap_at_joins=True, **given),
            _create(link, m, "stirrups", held, t, criteria,
                    {"Stirrups": {"hooks": None}}, spacing=apart)]
    if not m.round and max(count) > 2:
        made.append(_create(link, m, "ties", held, t, criteria,
                            {"Ties": {}}, spacing=apart))
    return made


def put_column(link, m: Column, criteria: Criteria, arm, top: float = 0.0
               ) -> list[int]:
    """The bars of a lift as they were designed (:class:`core.calc_lifts.Arm`):
    two sets where those between the corners are thinner; and the stirrups and
    the ties drawn one by one where they are not one round all the bars and a
    tie for each of the others. ``top``: how far up from its foot its main bars
    go when they are those of the lift over it too."""
    from core import calc_lifts, column_ties
    rules = criteria["column"]
    dense = rules["dense"]
    usual = not arm.thin and (m.round or rules["ties"] == calc_criteria.SUGGESTED[
        "column"]["ties"]) and not (dense["long"] and dense["apart"])
    if usual and not top and not arm.from_below and not arm.free:
        return typical_column(link, m, criteria, (
            (arm.steel, arm.d, arm.count), arm.hold, arm.spacing))
    given = {"count": arm.count[0]} if m.round else {
        "faces": [*arm.count, *arm.count]}
    held, t = arm.hold
    cover = criteria.cover(m.group, m.id)
    # The engine leaves room for stirrups of its own alone.
    made = [] if arm.from_below else [
        _create(link, m, "perimeter", arm.steel, d, criteria,
                {"Longitudinal": {"face": "Perimeter"}}, **{
                    **part, **given, "cover": cover + t},
                lap_at_joins=not top)
            for d, part in ([(arm.d, {"part": "corners"}), (
                arm.thin, {"part": "between"})] if arm.thin else [(
                    arm.d, {})])]
    if top:
        link.run("elements_set", ids=made, params={"splice": None, "placement":
                                                   {"span": [0.0, top]}})
    at = calc_lifts.levels(m.height, cover, arm.spacing, dense)
    shapes = arm.shapes
    if m.round:
        r = m.size[0] / 2 - cover - t / 2
        turn = np.arange(24) * math.tau / 24
        shapes = [column_ties.Shape(tuple(zip(
            r * np.cos(turn), r * np.sin(turn))), True, True)]
    rows = []
    for use in ("hoop", "tie", "free"):
        lines = [m.model([(*q, z) for q in s.drawn(t)]).round(4).tolist()
                 for z in at for s in shapes if use == (
                     "hoop" if s.main else "free" if s.free else "tie")]
        if lines:
            rows.append({"host": m.id, "layout": "drawn", "type": bar_type(
                link, held, t), "cover": cover, "spacing": round(
                    arm.spacing, 4), "partition": use, "bars": lines})
    return made + list(link.run("rebar_place", sets=rows)["ids"])


def put_starters(link, m: Column, criteria: Criteria, arm, rows, lap: float,
                 stub: float) -> None:
    """The starter bars of a column that stands on what is not drawn, ``stub``
    high: beside its own, bent at their foot."""
    cover = criteria.cover("foundation")
    at = np.asarray(rows, float)
    sets = []
    for area in sorted({round(float(a), 9) for a in at[:, 2]}, reverse=True):
        d = math.sqrt(4 * area / math.pi)
        lb = code.basic_anchorage(criteria.concrete("foundation"), arm.steel,
                                  d, True)
        leg = max(code.hook_leg(arm.steel, d), criteria["column"]["starter"][
            "bend"] or min(lb * .25, .30))
        foot = -stub + cover + .03
        lines = []
        for x, y, a in at:
            if abs(a - area) > 1e-8:
                continue
            out = np.array((x, y)) / max(math.hypot(x, y), 1e-6)
            p = np.array((x, y)) - out * d
            lines.append(m.model([(*(p + out * leg), foot), (*p, foot), (
                *p, lap)]).round(4).tolist())
        sets.append({"host": m.id, "layout": "drawn", "type": bar_type(
            link, arm.steel, round(d, 5)), "cover": cover, "spacing": 0.0,
            "partition": "starter", "bars": lines})
    from core import calc_footings, column_ties
    rules = criteria["column"]["starter"]
    own = np.sqrt(4 * at[:, 2] / math.pi)
    steel, t, apart, many = calc_footings.starter_hoops(
        rules, float(own.max()), float(own.min()), min(m.size), arm.steel)
    low, high = -stub + cover + .06, -.05
    if rules["hoops"] != "none" and high - low > .05:
        n = many or max(int((high - low) / apart + 1e-6) + 1, 2)
        half = np.abs(at[:, :2]).max(0) - own.max() / 2
        ring = [(a * half[0], b * half[1]) for a, b in (
            (-1, -1), (1, -1), (1, 1), (-1, 1))] if not m.round else [
                (half[0] * math.cos(k * math.tau / 24),
                 half[0] * math.sin(k * math.tau / 24)) for k in range(24)]
        sets.append({
            "host": m.id, "layout": "drawn", "type": bar_type(link, steel, t),
            "cover": cover, "spacing": round(apart, 3), "partition": "ring",
            "bars": [m.model([(*q, z) for q in column_ties.Shape(
                tuple(ring), True).drawn(t)]).round(4).tolist()
                for z in np.linspace(low, high, n)]})
    link.run("rebar_place", sets=sets)


def _lap(lb: float, diameter: float, pull: float, eased: float = 1.0
         ) -> float:
    """The lap of bars of a column pulled with that part of what they take;
    pressed, ``eased`` to the steel that is asked for."""
    pressed = code.compression_lap(lb, diameter, eased)
    return max(pressed, code.tension_lap(lb, diameter, 1.0, used=pull)) \
        if pull else pressed


def starters(link, criteria: Criteria, members: Members,
             columns: list[Column], ask: bool = True,
             pulls: dict | None = None, eased: dict | None = None) -> int:
    """How the bars of the ``columns`` go on into the one above. Those that
    fit in it run a lap up, longer where they stand aside of its own; for
    those that do not, starter bars of the one above come down into them,
    which stop the cover short of their top. Without ``ask`` only what is
    already so is put right: the starter bars there are, and the laps.
    ``pulls``: how much of what they take the bars of a column are pulled
    with at its foot, by its number; ``eased``: how much of their steel is
    asked for there. How many sets changed."""
    sets = _by_host(link)
    changes, more, gone = [], [], []

    def high_pull(above) -> float:
        return max((pulls or {}).get(h.id, 0.0) for h in above)

    def part(above) -> float:
        return max((eased or {}).get(h.id, 1.0) for h in above)

    def parted(m: Column) -> tuple:
        """Its main bars, those at the corners and the others by themselves
        when they are two sets, and its starter ones."""
        main, down = [], []
        for s in sets.get(m.id, []):
            if layout_of(s) == "Longitudinal" and known_steel(s):
                (down if min(b.start for b in main_lines(m, [s])) < -.05
                 else main).append(s)
        return main, down
    for m in columns:
        mains, above = parted(m)[0], members.over(m)
        if not mains or not above:
            continue
        lines = main_lines(m, mains)
        if all(any(goes_up(high, m, b, criteria.cover(high.group, high.id))
                   for high in above) for b in lines):
            for own in mains:
                if _placed(own):
                    continue
                params = {} if own.set.get("lap_at_joins") or not ask else {
                    "lap_at_joins": True}
                far = []
                for high in above:
                    theirs = parted(high)[0]
                    if theirs:
                        far += [aside(high, m, b, main_lines(high, theirs))
                                for b in main_lines(m, [own])]
                lb = code.basic_anchorage(criteria.concrete(
                    m.group, m.id), own.grade, own.diameter, True)
                want = up(_lap(lb, own.diameter, high_pull(above), part(
                    above)) + max(far, default=0.0))
                splice = own.set.get("splice") or {
                    "max_length": criteria["stock"], "lap": 0.0}
                if (max(far, default=0.0) or high_pull(above)) and splice[
                        "lap"] < want - 1e-3 or ask and part(above) < 1 \
                        and splice["lap"] > want + 1e-3:
                    params["splice"] = {**splice, "lap": want}
                changes.append((own, params))
            continue
        there = [d for high in above for d in parted(high)[1]]
        if not ask and not there:
            continue
        for own in mains:
            if not _placed(own):
                changes.append((own, {"lap_at_joins": False, "placement": {
                    "span": [0.0, round(m.height - criteria.cover(
                        m.group, m.id), 4)]}}))
        for high in above:
            theirs_, down = parted(high)
            wanted = []
            for theirs in theirs_:
                deep, lap = (code.basic_anchorage(criteria.concrete(
                    c.group, c.id), theirs.grade, theirs.diameter, True)
                    for c in (m, high))
                faces = [f["count"] for f in theirs.set.get("faces") or ()]
                which = theirs.set.get("part")
                wanted.append(({
                    "host": high.id, "layout": "perimeter",
                    "type": theirs.type, "cover": theirs.set["cover"],
                    "from": -up(deep),
                    "to": up(_lap(lap, theirs.diameter, high_pull([high]),
                                  part([high]))),
                    **({"part": which.lower()} if which else {}),
                    **({"faces": faces} if faces else {"count": len(
                        theirs.bars)})}, theirs))
            if not wanted or all(any(_serves(d, *w) for d in down)
                                 for w in wanted):
                continue
            gone += [int(d.id) for d in down]
            more += [given for given, _t in wanted]
    changed = _put(link, changes)
    if more or gone:
        link.run("rebar_place", sets=more, remove=gone)
    return changed + len(more)


def _serves(bars: BarSet, given: dict, main: BarSet) -> bool:
    """Whether the starter bars ``bars`` are as good as those ``given`` for
    the bars ``main``."""
    a, b = bars.set["placement"]["span"]
    return (bars.type == main.type and a <= given["from"] + 1e-3
            and b >= given["to"] - 1e-3
            and bars.set["cover"] >= main.set["cover"] - 1e-3
            and (bars.set.get("faces") or []) == (
                main.set.get("faces") or [])
            and bars.set.get("part") == main.set.get("part")
            and len(bars.bars) == len(main.bars))


def beam_bars(m: Beam, criteria: Criteria) -> dict:
    """The typical bars of a beam: ``(steel, diameter, count)`` of the
    bottom, the top and the skin, and of the stirrups with how far apart they
    stand and their legs."""
    cover, aggregate = criteria.cover(m.group, m.id), criteria.aggregate(m.group, m.id)
    concrete = criteria.concrete(m.group, m.id)
    held, t, _ = _pick(criteria, "beam_stirrup", lambda _s, t: True
                       if .005 - 1e-6 <= t <= m.width / 10 + 1e-6 else None,
                       m)

    def main(steel, d):
        """How many of them the least steel asks for, in one layer: where
        there is no room beside them, their laps go over one another."""
        if d < t - 1e-6:
            return None
        count = max(2, math.ceil(code.least_ratio(concrete, steel)
                                 * m.width * m.height / code.area(d) - 1e-6))
        room = (m.width - 2 * (cover + t) - d) / (count - 1)
        return count if room - d >= code.clear_between(d, aggregate) \
            else None
    out = {"bottom": _pick(criteria, "beam_main", main, m)}
    try:
        out["top"] = _pick(criteria, "beam_hanger", main, m)
    except NoBar:
        # The hangers alone are not enough: the main bars go there too.
        out["top"] = _pick(criteria, "beam_main", main, m)
    d = out["bottom"][1]
    deep = m.height - cover - t - d / 2      # to the middle of the bars
    legs = 2
    while (m.width - 2 * cover - t) / (legs - 1) > code.beam_legs(
            deep) + 1e-6:
        legs += 2
    out["stirrups"] = (held, t, _apart(min(
        code.beam_stirrups(deep), legs * code.area(t) / (
            code.least_stirrups(concrete, held) * m.width))), legs)
    if m.height > code.BEAM_SKIN + 1e-6:
        most = min(deep / 3, code.SKIN_APART)

        def skin(_steel, s):
            """How many on each face."""
            inside = m.height - 2 * (cover + t + d / 2)
            count = max(math.ceil(inside / most - 1e-6) - 1, math.ceil(
                code.least_skin(m.width, m.height) / code.area(s) - 1e-6))
            return count if inside / (count + 1) >= .08 else None
        out["sides"] = _pick(criteria, "beam_skin", skin, m)
    return out


def typical_beam(link, m: Beam, criteria: Criteria) -> list[int]:
    bars = beam_bars(m, criteria)
    made = []
    for face, name in (("bottom", "Bottom"), ("top", "Top")):
        steel, d, count = bars[face]
        made.append(_create(link, m, face, steel, d, criteria, {
            "Longitudinal": {"face": name, "count": count}}, count=count))
    held, t, apart, legs = bars["stirrups"]
    made.append(_create(link, m, "stirrups", held, t, criteria,
                        {"Stirrups": {"hooks": None}}, spacing=apart,
                        legs=legs))
    more_legs(link, m, criteria)
    if "sides" in bars:
        steel, s, count = bars["sides"]
        made.append(_create(link, m, "sides", steel, s, criteria,
                            {"Sides": {}}, count=count))
    return made


def more_legs(link, m: Beam, criteria: Criteria) -> int:
    """The stirrups of a wide beam with the legs the code asks for: their
    inner loops go round the bars there are, not evenly."""
    changed = 0
    while True:
        sets = _by_host(link, [m.id]).get(m.id, [])
        low = [s for s in sets if layout_of(s) == "Longitudinal"
               and s.set["layout"]["Longitudinal"]["face"] == "Bottom"]
        hoops = [s for s in sets if layout_of(s) == "Stirrups"]
        if not low or not hoops:
            return changed
        d = m.height - criteria.cover(m.group, m.id) - hoops[0].diameter \
            - low[0].diameter / 2
        some = [(s, {"legs": s.set.get("legs", 2) + 2}) for s in hoops
                if stirrup_legs(m, s)[1] > code.beam_legs(d) + 5e-4
                and s.set.get("legs", 2) < 20]
        if not some:
            return changed
        changed += _put(link, some)


def lap_stirrups(link, beams: list[Beam]) -> list[int]:
    """The stirrups the laps of the ``beams`` ask for beside those they
    have, all put in at once."""
    sets = _by_host(link, [m.id for m in beams]) if beams else {}
    more = [s for m in beams for s in _lap_stirrups(m, sets.get(m.id, []))]
    return link.run("rebar_place", sets=more)["ids"] if more else []


def _lap_stirrups(m: Beam, sets: list[BarSet]) -> list[dict]:
    """The stirrups a beam lacks across its laps (9.5.2.4.1), in the widest
    gap of each zone."""
    own = next((s for s in sets if layout_of(s) == "Stirrups"), None)
    if own is None or not all(map(known_steel, sets)):
        return []
    places = stirrup_places(m, sets)
    force = code.area(own.diameter) * code.fyd(own.grade)
    hooks = own.set["layout"]["Stirrups"].get("hooks") or {}
    more = []
    for a, b, bar, share in beam_laps(m, sets):
        zones, pull = lap_zones(a, b, bar, share)
        for low, high in zones:
            there = [x for x, _f in places if low <= x <= high]
            lacking = pull - sum(f for x, f in places if low <= x <= high)
            count = math.ceil(lacking / force - 1e-6)
            if count <= 0:
                continue
            edges = [low, *there, high]
            gap = max(range(len(edges) - 1),
                      key=lambda k: edges[k + 1] - edges[k])
            step = (edges[gap + 1] - edges[gap]) / (count + 1)
            at = [edges[gap] + step * (k + 1) for k in range(count)]
            places = sorted([*places, *((x, force) for x in at)])
            more.append({
                "host": m.id, "layout": "stirrups", "cover": own.set["cover"],
                "type": own.type, "spacing": max(step, .02),
                "from": round(at[0] - 1e-3, 4),
                "to": round(at[-1] + 1e-3, 4),
                "stirrup_legs": own.set.get("legs", 2),
                "hook": hooks.get("angle", 135.0),
                "tail": hooks.get("tail", 10.0)})
    return more


def slab_mesh(m: Slab, criteria: Criteria, top: bool) -> tuple:
    """``(steel, diameter, spacing)`` of the least mesh of a slab: the code's
    ratio in both directions."""
    concrete = criteria.concrete(m.group, m.id)

    def fits(steel, d):
        if d > m.thickness / 8 + 1e-6:
            return None
        area = code.least_ratio(concrete, steel) * m.thickness
        apart = _apart(min(code.slab_apart(m.thickness, d),
                           code.area(d) / area))
        return apart if apart >= .10 - 1e-6 else None
    return _pick(criteria, "foundation_main" if m.kind == "raft" else
                 "slab_top" if top else "slab_bottom", fits, m)


def typical_slab(link, m: Slab, criteria: Criteria) -> list[int]:
    made = []
    for top in (False, True):
        steel, d, apart = slab_mesh(m, criteria, top)
        took = lengths(m, {"SlabStraight": {"top": top}}, steel, d, criteria)
        made += link.run(
            "slab_rebar_create", slabs=[m.id], layers="top" if top
            else "bottom", spacing=apart, cover=took["cover"],
            lap=took["splice"]["lap"],
            max_length=took["splice"]["max_length"],
            **{"type": bar_type(link, steel, d)})["created"]
    return made


#: What each command of the engine takes of :func:`lengths` for the pieces
#: the criteria only give lengths to: how it calls them, which they are, and
#: the use its bars are of.
OTHERS = {
    "wall_rebar_create": ("walls", lambda m: m.kind == "wall",
                          "wall_up"),
    "strip_rebar_create": ("strips", lambda m: m.sort == "Strip",
                           "foundation_main"),
    "pile_cap_rebar_create": ("caps", lambda m: m.sort == "PileCap",
                              "foundation_main"),
    "pile_rebar_create": ("piles", lambda m: m.kind == "pile",
                          "foundation_main")}


class Needed(ValueError):
    """The criteria are to be confirmed first."""


def needed(scene) -> Criteria:
    criteria = calc_criteria.of(scene)
    if criteria is None:
        raise Needed(tr("Confirm the project's criteria first: the concrete, "
                        "the exposure and the bars of the work "
                        "(Calculation › Project Criteria)"))
    return criteria


def _section(link, m: Member, criteria: Criteria) -> tuple:
    """What the typical bars of a piece hang on."""
    size = (m.thickness,) if isinstance(m, Slab) else (
        m.width, m.height) if isinstance(m, Beam) else (*m.size, m.round)
    return (m.kind, link.project["elements"][str(m.id)]["type"], *size,
            criteria.grade(m.group, m.id), criteria.cover(m.group, m.id))


def typical(scene, ids, kinds, level=None) -> BimCommand:
    """The typical reinforcement of the pieces ``ids`` of ``kinds`` without
    any (with none, of all those of ``level``). Its result is what was made;
    those no bar serves are left as they are, and told (``left``)."""
    criteria = needed(scene)
    makers = {"column": typical_column, "beam": typical_beam,
              "slab": typical_slab, "raft": typical_slab}

    def work(link, _scene):
        members = bim_members.read(link)
        have = {int(s.host) for s in bar_sets(link) if s.host}
        rows = link.project["elements"]
        made, left = [], []
        #: Those of one section and with the same criteria have the same bars.
        alike: dict = {}
        for n, m in members.all.items():
            if m.kind not in kinds or n in have or (
                    n not in ids if ids else rows[str(n)]["level"] != level):
                continue
            if m.why or getattr(m, "ledge", None):
                left.append(f"{m.name}: " + (m.why or tr(
                    "the bars of a beam with a ledge come with its design")))
                continue
            try:
                {"column": column_bars, "beam": beam_bars}.get(
                    m.kind, lambda m, c: [slab_mesh(m, c, top) for top in (
                        False, True)])(m, criteria)
            except NoBar as why:
                left.append(str(why))
                continue
            alike.setdefault(_section(link, m, criteria), []).append(m)
        for some in alike.values():
            first, *rest = some
            made += makers[first.kind](link, first, criteria)
            if rest and isinstance(first, Slab):
                for m in rest:         # the engine copies none of theirs
                    made += makers[m.kind](link, m, criteria)
            elif rest:
                made += link.run("rebar_copy", **{
                    "from": first.id, "to": [m.id for m in rest]})[
                        "created"]
        columns = {m.id for some in alike.values() for m in some
                   if isinstance(m, Column)}
        # Those above a new one, and those a new one stands on.
        if columns:
            starters(link, criteria, members, [
                m for m in members.of("column") if m.id in columns or any(
                    o.id in columns for o in members.over(m))])
        made += lap_stirrups(link, [m for some in alike.values()
                                    for m in some if isinstance(m, Beam)])
        work.left = left
        return [link.id_of(n) for n in made]
    work.left = []
    step = BimCommand(work)
    #: The pieces left without bars, and why, once it is done.
    step.left = lambda: work.left
    return step


def others(scene, command: str, ids, level=None) -> BimCommand:
    """The bars the engine lays by itself in walls, strips, caps and piles,
    with the cover and the laps of the code."""
    criteria = needed(scene)
    given, serves, use = OTHERS[command]

    def work(link, _scene):
        members = bim_members.read(link)
        rows = link.project["elements"]
        some = [m for m in members.all.values() if serves(m) and (
            m.id in ids if ids else rows[str(m.id)]["level"] == level)]
        if not some:
            raise CommandRejected(tr(
                "None of the selected pieces takes these bars: they go in "
                "pieces of concrete") if ids else tr(
                "There are no pieces of concrete for these bars on the "
                "level"))
        made = []

        def size(use):
            """Of a wall, the thickest: its own, or of the mesh of slabs."""
            if not use.startswith("wall"):
                return criteria.bars(use)[0]
            own = (criteria.data.get("bars") or {}).get(use)
            return criteria.bars(use if own else "slab_bottom")[-1]
        steel, d = size(use)
        kind = bar_type(link, steel, d)
        types = {"wall_rebar_create": {
            "horizontal": {"type": bar_type(link, *size("wall_level"))},
            "vertical": {"type": kind}},
                 "strip_rebar_create": {"type": kind,
                                        "longitudinal_type": kind}}.get(
                                            command, {"type": kind})
        # One call for each cover: a piece may have its own.
        groups: dict = {}
        for m in some:
            groups.setdefault((criteria.cover(m.group, m.id), criteria.grade(
                m.group, m.id)), []).append(m)
        for (cover, _grade), alike in groups.items():
            took = lengths(alike[0], {"Longitudinal": {}}, steel, d, criteria)
            answer = link.run(
                command, cover=cover, lap=took["splice"]["lap"],
                max_length=took["splice"]["max_length"],
                **{given: [m.id for m in alike]}, **types)
            made += next((v for v in answer.values() if isinstance(v, list)
                          and all(isinstance(n, int) for n in v)), [])
        return [link.id_of(n) for n in made]
    return BimCommand(work)


# ---- repairs ---------------------------------------------------------------------

#: What each repair puts right (the ``fix`` of a check), as it is shown.
FIXES = {"cover": "Cover of the code", "lap": "Laps of the code",
         "anchor": "Anchorage of the code", "hooks": "Hooks of the code",
         "stirrups": "Distance of the code",
         "legs": "Legs of the code",
         "starters": "Starter bars of the column above",
         "lap_steel": "Stirrups across the laps"}


def fix(criteria: Criteria, wanted: dict) -> BimCommand:
    """The repairs of each piece, ``{piece: keys}``, done to its bars: what
    is short of the code, never less than it had."""
    wanted = {n: set(keys) for n, keys in wanted.items()}
    taken = {"cover": "cover", "hooks": "hooks", "lap": "splice",
             "anchor": "anchorage"}

    def work(link, _scene):
        members = bim_members.read(link)
        changes, changed = [], 0
        for n, sets in _by_host(link, list(wanted)).items():
            m, keys = members.all[n], set(wanted[n])
            for bars in filter(known_steel, sets):
                took = lengths(m, bars.set["layout"], bars.grade,
                               bars.diameter, criteria)
                given = {taken[k]: took[taken[k]] for k in keys & set(taken)
                         if taken[k] in took and not (
                             _placed(bars) and k in ("lap", "anchor"))}
                params = _params(bars, given, raising=True)
                if "lap" in keys and isinstance(m, Column) and layout_of(
                        bars) == "Longitudinal" and not _placed(
                            bars) and not bars.set.get("lap_at_joins"):
                    params["lap_at_joins"] = True
                most = _spacing(m, sets, bars, criteria) \
                    if "stirrups" in keys else None
                kind = layout_of(bars)
                if most and bars.set["layout"][kind]["spacing"] > most + 1e-6:
                    params["layout"] = {kind: {**params.get("layout", {
                        kind: bars.set["layout"][kind]})[kind],
                        "spacing": most}}
                changes.append((bars, params))
        changed += _put(link, changes)
        some = [members.all[n] for n in wanted]
        for m in some:
            if "legs" in wanted[m.id] and isinstance(m, Beam):
                changed += more_legs(link, m, criteria)
        # Of the column itself and of those it stands on: they share them.
        asked = {o.id: o for m in some if isinstance(m, Column)
                 and wanted[m.id] & {"starters", "lap", "cover"}
                 for o in (m, *members.under(m))}
        changed += starters(link, criteria, members, list(asked.values()))
        changed += len(lap_stirrups(link, [
            m for m in some if "lap_steel" in wanted[m.id]
            and isinstance(m, Beam)]))
        return changed
    return BimCommand(work)


# ---- a set changed by hand -----------------------------------------------------------

def set_bar(criteria: Criteria, bars: BarSet, steel: str,
            diameter: float) -> BimCommand:
    """The set with another bar; the lengths that were the code's are those
    of the new one."""
    def work(link, _scene):
        n = int(bars.host)
        m = bim_members.read(link).all.get(n)
        link.run("elements_set_type", type=bar_type(link, steel, diameter),
                 ids=[int(bars.id)])
        if m is None:
            return
        before = _by_host(link, [n])[n]
        # The stirrups that stood as far apart as the old bar let them.
        old = [bars if s.id == bars.id else s for s in before]
        changes = []
        for s, was in zip(before, old):
            params = {}
            if s.id == bars.id:
                params = _params(bars, _followed(m, bars, steel, diameter,
                                                 criteria, criteria))
            _nearer_as(was, params, _spacing(m, old, was, criteria),
                       _spacing(m, before, s, criteria))
            changes.append((s, params))
        _put(link, changes)
        if isinstance(m, Column):
            members = bim_members.read(link)
            starters(link, criteria, members, [m, *members.under(m)],
                     ask=False)
    return BimCommand(work)


def set_layout(criteria: Criteria, bars: BarSet, **change) -> BimCommand:
    """The set with another ``count`` or ``spacing``, its laps following."""
    kind = layout_of(bars)
    layout = {kind: {**bars.set["layout"][kind], **change}}
    params = {"layout": layout}
    if kind == "Longitudinal":
        params["faces"] = []

    def work(link, _scene):
        m = bim_members.read(link).all.get(int(bars.host))
        was = now = {}
        if m is not None and known_steel(bars):
            was, now = (lengths(m, one, bars.grade, bars.diameter, criteria)
                        for one in (bars.set["layout"], layout))
        if "splice" in now and _same(bars.set.get("splice"),
                                     was["splice"]):
            params["splice"] = {**(bars.set.get("splice") or {}),
                                **now["splice"]}
        link.run("element_set", id=int(bars.id), params=params)
        if isinstance(m, Column):
            members = bim_members.read(link)
            starters(link, criteria, members, [m, *members.under(m)],
                     ask=False)
    return BimCommand(work)


def remove(bars: BarSet) -> BimCommand:
    return BimCommand(lambda link, _s: link.run(
        "rebar_place", remove=[int(bars.id)]))
