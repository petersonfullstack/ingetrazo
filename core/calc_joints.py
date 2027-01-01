# SPDX-License-Identifier: GPL-3.0-or-later
"""The joints of steel the model has — at the ends of beams and braces, one
column over another, column bases — held against NBR 8800:2024 with the forces
of the analysis: bolts, welds, plates, the end of the member and what it is
joined to. What each part takes is of :mod:`core.joint_strength`."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass

import numpy as np

from core import joint_strength as js
from core import calc_store, cold_formed, steel_code, steel_strength
from core.calc_checks import FAIL, PASS, UNVERIFIED, Check
from core.i18n import tr
from core.cold_formed import Cold
from core.steel_strength import MPA, Profile, Unfit
from core.units import localized

CODE = "NBR 8800, "
#: The part of its plastic moment under which the moment of an end that is
#: free to turn is only of the numbers.
HINGE = 1e-3
#: The washers of anchors, by their diameter (Table 18), mm.
WASHERS = {19: 6.3, 22: 6.3, 25: 8.0, 32: 9.5, 38: 9.5, 44: 12.5, 50: 16.0}
RIGID = ("end_rigid", "end_rigid_both", "flange_welds", "flange_plates",
         "knee")


@dataclass
class Side:
    """What a member is joined to: a column, by its flange or its web, or
    another beam."""

    piece: int
    profile: Profile | None
    fy: float
    fu: float
    column: bool
    flange: bool
    #: Of a column: what presses it there and the shear in it, by
    #: combination; and what the beams at that node turn it with.
    n: np.ndarray | float = 0.0
    v: np.ndarray | float = 0.0
    turn: np.ndarray | float = 0.0
    #: How far the column goes on over the node.
    end: float = 9.0


@dataclass
class Joint:
    """A joint of the model ready to be verified."""

    id: int
    mark: str
    kind: str
    params: dict
    spec: dict
    derived: dict
    piece: int
    profile: Profile | None
    fy: float
    fu: float
    #: By combination: the pull along the member, the shear down its web and
    #: across it, and its moments; exceptional ones already brought to the
    #: factors of the others.
    n: np.ndarray
    v: np.ndarray
    w: np.ndarray
    m: np.ndarray
    mz: np.ndarray
    names: list
    side: Side | None = None
    #: The pieces that meet there.
    meets: tuple = ()
    #: Of a base: the concrete it stands on and √(A2/A1).
    fck: float = 0.0
    spread: float = 1.0
    #: Whether the least force of 6.1.5.2 is not asked of it.
    light: bool = False
    #: Of its member, the end it is at: ``start``, ``end`` or ``base``; and
    #: the moment at that very end: an end free to turn has none there, and
    #: beside it what its shear makes.
    end: str = ""
    tip: float = math.inf

    @property
    def title(self) -> str:
        """What it is, in the user's language."""
        from core import steel_code
        return tr(steel_code.KINDS[self.kind].name)


def _cm(v: float) -> str:
    return localized(f"{v * 100:.1f}") + " cm"


def _kn(v: float) -> str:
    return localized(f"{v:.1f}") + " kN"


def found_of(whole, own: bool = True) -> list[dict]:
    """What the drawings of the joints are told: the most of each force they
    were verified with, and whether they take them all. Without ``own``, not
    those whose forces the user wrote."""
    def most(v) -> float:
        return float(v[np.abs(v).argmax()])
    return [{"id": j.id, "n": most(j.n), "v": most(j.v), "m": most(j.m),
             "passes": bool(checks) and all(c.result == PASS for c in checks)}
            for g in whole.groups if g.kind == "steel"
            for j, checks in whole.look(g).verdict.joints
            if own or not j.spec.get("forces")]


FREE = "Moment in a joint free to turn"


def untold(whole) -> list[Joint]:
    """The joints whose drawings say they are right for other forces than
    those there are, or where they are not right any more."""
    out = []
    for j, said in zip((j for g in whole.groups if g.kind == "steel"
                        for j, _c in whole.look(g).verdict.joints),
                       found_of(whole)):
        kept = j.spec.get("forces") or {}
        if j.spec.get("checked") and (not said["passes"] or any(
                abs(kept.get(k, 0.0) - said[k]) > .06 for k in "nvm")):
            out.append(j)
    return out


def stiff_ends(whole) -> list[Joint]:
    """The joints that let their end turn where the analysis has a moment."""
    return [j for g in whole.groups if g.kind == "steel"
            for j, checks in whole.look(g).verdict.joints
            if any(c.name == FREE and c.result != PASS for c in checks)]


def loose(whole) -> list[Joint]:
    """Every joint that lets its end turn: with some of them free the others
    would take the moment."""
    return [j for g in whole.groups if g.kind == "steel"
            for j, _checks in whole.look(g).verdict.joints
            if j.kind == "base_hinged" or j.end != "base" and j.kind not in (
                *RIGID, "beam_splice", "column_splice", "gusset")]


def freed(scene, joints):
    """The step that says those ends are free to turn."""
    held = json.loads(json.dumps(calc_store.section(
        scene, "restraints") or {}))
    for j in joints:
        where, change = ("columns", {"base": "pinned"}) \
            if j.end == "base" else ("beams", {
                "0" if j.end == "start" else "1": "hinged"})
        held.setdefault(where, {}).setdefault(str(j.piece), {}).update(
            change)
    return calc_store.set_sections(scene, restraints=held)


class _Tell:
    """The checks of a joint, the worst of each name."""

    def __init__(self, joint: Joint) -> None:
        self.j, self.rows = joint, {}

    def ask(self, name: str, clause: str, asked, takes: float,
            note: str = "", unit: str = "kN", code: str = CODE) -> None:
        asked = np.abs(np.broadcast_to(np.asarray(asked, float),
                                       self.j.n.shape))
        k = int(asked.argmax())
        used = float(asked[k]) / takes if takes > 0 else math.inf
        self.put(Check(
            name, code + clause, PASS if used <= 1.0005 else FAIL, takes,
            float(asked[k]), True, unit, note, used=min(used, 99.0),
            how=f"{self.j.mark} · {self.j.names[k]}"))

    def share(self, name: str, clause: str, used, note: str = "") -> None:
        used = np.broadcast_to(np.asarray(used, float), self.j.n.shape)
        k = int(used.argmax())
        self.put(Check(
            name, CODE + clause, PASS if used[k] <= 1.0005 else FAIL,
            float(used[k]), 1.0, False, "", note, used=min(float(used[k]),
                                                           99.0),
            how=f"{self.j.mark} · {self.j.names[k]}"))

    def open(self, name: str, clause: str, note: str) -> None:
        self.put(Check(name, CODE + clause, UNVERIFIED, unit="", note=note,
                       how=self.j.mark))

    def put(self, c: Check) -> None:
        had = self.rows.get(c.name)
        if had is None or (c.used or 0) > (had.used or 0) or (
                c.result == UNVERIFIED and had.result == PASS):
            self.rows[c.name] = c


def verify(j: Joint) -> list[Check]:
    """Every part of a joint."""
    tell = _Tell(j)
    steel = js.plate_steel(j.spec.get("steel"))
    bolts = js.bolt_steel(j.spec.get("bolts"))
    fw = js.electrode(j.spec.get("electrode"))
    if steel is None or bolts is None or fw is None:
        tell.open("Strength of the joint", "6", tr(
            "its steel, its bolts or its electrode are not known: {what}",
            what=", ".join(str(j.spec.get(k) or "?") for k in (
                "steel", "bolts", "electrode"))))
        return list(tell.rows.values())
    if j.profile is None:
        tell.open("Strength of the joint", "6", tr(
            "its member is not worked out here"))
        return list(tell.rows.values())
    if j.derived.get("warning"):
        tell.open("Strength of the joint", "6", tr(steel_code.WHY.get(
            j.derived["warning"], j.derived["warning"])))
        return list(tell.rows.values())
    if isinstance(j.profile, Cold) and j.kind not in ("shear_tab", "clip"):
        tell.open("Strength of the joint", "10", tr(
            "of a profile bent from a sheet only the joints with bolts "
            "through its web are worked out (NBR 14762, 10.3)"))
        return list(tell.rows.values())
    try:
        {"base_fixed": _base, "base_hinged": _base, "gusset": _gusset,
         "column_splice": _over}.get(j.kind, _beam)(j, tell, steel, bolts,
                                                    fw)
    except Unfit as why:
        tell.open("Strength of the joint", "6", str(why))
    return list(tell.rows.values())


# ---- the end of a beam --------------------------------------------------------------------------

def _least(j: Joint) -> np.ndarray:
    """The shear a joint is made for: no less than 45 kN (6.1.5.2)."""
    v = np.abs(j.v)
    return v if j.light else np.where(np.hypot(v, j.n) < js.LEAST,
                                      np.maximum(v, js.LEAST), v)


def _clear(params: dict, edge: float) -> float:
    """The least clear distance from a hole to the next one or to the
    edge."""
    hole = params.get("hole") or steel_code._hole(round(
        params["bolt_diameter"] / .001, 1))
    apart = params["spacing"] - hole if params["rows"] > 1 else math.inf
    return max(min(apart, edge - hole / 2), 0.0)


def _beam(j: Joint, tell: _Tell, steel, bolts, fw) -> None:
    p, prof = j.params, j.profile
    v = _least(j)
    if j.kind not in RIGID and j.kind != "beam_splice":
        plastic = prof.zx * j.fy if prof.shape != "angle" else 0.0
        if plastic and min(np.abs(j.m).max(), j.tip) \
                > HINGE * plastic / js.A1:
            tell.share(FREE, "6.1.3", np.abs(
                j.m) / (HINGE * plastic / js.A1), tr(
                    "the analysis has {m} there: say in Supports that this "
                    "end is free to turn, or give it a rigid joint",
                    m=localized(f"{np.abs(j.m).max():.1f}") + " kNm"))
    if np.abs(j.w).max() > max(.05 * float(v.max()), 2.0):
        tell.open("Shear across the joint", "6.1.1.2", tr(
            "{v} push it sideways", v=_kn(float(np.abs(j.w).max()))))
    if j.kind in ("shear_tab", "flange_welds", "flange_plates"):
        _tab(j, tell, steel, bolts, fw, v, j.n if j.kind == "shear_tab"
             else np.zeros_like(j.n), p["standoff"])
    elif j.kind in ("clip", "clip_welded"):
        _angles(j, tell, steel, bolts, fw, v)
    elif j.kind == "end_flexible":
        _thin_plate(j, tell, steel, bolts, fw, v)
    if j.kind in ("end_rigid", "end_rigid_both", "knee"):
        _thick_plate(j, tell, steel, bolts, fw, v)
    if j.kind == "flange_plates":
        _flange_plates(j, tell, steel, bolts)
    if j.kind == "beam_splice":
        _splice(j, tell, steel, bolts)
        return
    if j.kind in RIGID:
        _flanges(j, tell)
        _column_side(j, tell)
    if j.derived.get("copes"):
        _coped(j, tell, v)


def _tab(j, tell, steel, bolts, fw, v, n, e: float) -> None:
    """A plate on the support and bolts through the web of the beam, both made
    for the shear at their distance."""
    p, (fy, fu), (fub, threads) = j.params, steel, bolts
    d, t, rows = p["bolt_diameter"], p["thickness"], p["rows"]
    hole = p["hole"] + .002
    high = (rows - 1) * p["spacing"] + 2 * p["edge"]
    most, loose = js.farthest(v, n, e, rows, p["spacing"])
    if np.any(loose):
        tell.open("Bolts", "6.3.3.2", tr("one bolt alone takes no turn"))
        return
    web = j.profile.tw
    tell.ask("Bolts", "6.3.3.2", most, js.bolt_shear(
        d, fub, threads, t + web))
    edge = min(p["edge"], p["edge_end"] or p["edge"])
    tell.ask("Holes of the plate", "6.3.3.3", most, js.bearing(
        _clear(p, edge), t, d, fu))
    beside = _clear(p, max(p["standoff"] - p["clearance"], edge))
    _beam_holes(j, tell, most, d, beside)
    gross, net = high * t, (high - rows * hole) * t
    tell.ask("Plate in shear", "6.5.5", v, js.plate_shear(gross, net, fy, fu))
    if np.abs(n).max() > .05:
        tell.ask("Plate pulled", "6.5.3", n, js.plate_pull(gross, net, fy,
                                                           fu))
    tell.ask("Plate bent", "5.4.2", v * e, t * high ** 2 / 6 * 1.5 * fy
             / js.A1, unit="kNm")
    down = high - p["edge"]
    tell.ask("Plate torn out", "6.5.6", v, js.block(
        down * t, (down - (rows - .5) * hole) * t,
        (edge - hole / 2) * t, fy, fu))
    each = js.lines(v, n, v * e, high)
    tell.ask("Weld of the plate", "6.2.5", each * high * 2, js.fillet(
        p["weld"], fw) * high * 2)
    # Its own metal beside the two fillets.
    tell.ask("Plate beside its weld", "6.5.5", each * 2 * high,
             .60 * fu * t * high / js.A2)


def _beam_holes(j, tell, most, d: float, clear: float) -> None:
    """The holes in the web of the beam; of one bent from a sheet by the rule
    of its own."""
    thin = isinstance(j.profile, Cold)
    tell.ask("Holes of the beam", "10.3.4, 10.3.5" if thin else "6.3.3.3",
             most, cold_formed.bolt_hole(j.profile, j.fu, d, clear) if thin
             else js.bearing(clear, j.profile.tw, d, j.fu),
             code=cold_formed.CODE if thin else CODE)


def _angles(j, tell, steel, bolts, fw, v) -> None:
    """Two angles on the web: bolted or welded to it, bolted to the
    support."""
    p, (fy, fu), (fub, threads) = j.params, steel, bolts
    d, t, rows = p["bolt_diameter"], p["thickness"], p["rows"]
    hole = p["hole"] + .002
    high = (rows - 1) * p["spacing"] + 2 * p["edge"]
    web, e = j.profile.tw, p["gauge"]
    edge = min(p["edge"], p["leg"] - p["gauge"])
    if j.kind == "clip":
        most, loose = js.farthest(v, j.n, e, rows, p["spacing"])
        if np.any(loose):
            tell.open("Bolts on the beam", "6.3.3.2", tr(
                "one bolt alone takes no turn"))
        else:
            tell.ask("Bolts on the beam", "6.3.3.2", most, 2 * js.bolt_shear(
                d, fub, threads, 2 * t + web))
            _beam_holes(j, tell, most, d, _clear(p, p["gauge"] - p[
                "clearance"]))
            tell.ask("Holes of the angles", "6.3.3.3", most / 2, js.bearing(
                _clear(p, edge), t, d, fu))
    else:
        each = js.lines(v, j.n, v * p["leg"] / 2, high)
        tell.ask("Weld on the beam", "6.2.5", each * high * 2, js.fillet(
            p["weld"], fw) * high * 2)
        tell.ask("Web beside the weld", "6.5.5", each * 2 * high,
                 .60 * j.fu * web * high / js.A2)
    # On the support: a line of bolts in each angle, in one plane.
    each, _l = js.farthest(v / 2, 0 * v, e, rows, p["spacing"])
    tell.ask("Bolts on the support", "6.3.3.2", each, js.bolt_shear(
        d, fub, threads))
    _support_holes(j, tell, each, d, fu)
    tell.ask("Angles in shear", "6.5.5", v / 2, js.plate_shear(
        high * t, (high - rows * hole) * t, fy, fu))
    down = high - p["edge"]
    tell.ask("Angles torn out", "6.5.6", v / 2, js.block(
        down * t, (down - (rows - .5) * hole) * t, (edge - hole / 2) * t, fy,
        fu))
    pull = np.maximum(j.n, 0)
    if pull.max() > .05:                  # bolts pulled, the legs bent
        one = pull / (2 * rows)
        frd = js.bolt_tension(d, fub)
        tell.share("Bolts pulled and sheared", "6.3.3.4", (one / frd) ** 2 + (
            each / js.bolt_shear(d, fub, threads)) ** 2)
        tell.share("Angles bent by the pull", "6.3.5.4", js.prying(
            one, js.pulled_too(frd, each, js.bolt_shear(d, fub, threads)), t,
            d, p["hole"], p["leg"] - p["gauge"], p["gauge"] - t, min(p["spacing"], 3.5 * (p["gauge"] - t)), fu))


def _support_holes(j, tell, each, d, fu) -> None:
    side = j.side
    if side is None or side.profile is None:
        return
    t = side.profile.tf if side.flange else side.profile.tw
    tell.ask("Holes of the support", "6.3.3.3", each, js.bearing(
        _clear(j.params, math.inf), t, d, side.fu))


def _thin_plate(j, tell, steel, bolts, fw, v) -> None:
    """A thin plate on the end of the beam: free to turn."""
    p, (fy, fu), (fub, threads) = j.params, steel, bolts
    d, t, rows = p["bolt_diameter"], p["thickness"], p["rows"]
    hole = p["hole"] + .002
    count = rows * p["columns"]
    each = v / count
    high = (rows - 1) * p["spacing"] + 2 * p["edge"]
    frd = js.bolt_shear(d, fub, threads)
    tell.ask("Bolts", "6.3.3.2", each, frd)
    tell.ask("Holes of the plate", "6.3.3.3", each, js.bearing(
        _clear(p, p["edge"]), t, d, fu))
    _support_holes(j, tell, each, d, fu)
    tell.ask("Plate in shear", "6.5.5", v / 2, js.plate_shear(
        high * t, (high - rows * hole) * t, fy, fu))
    web = j.profile.d - 2 * j.profile.tf
    tell.ask("Weld of the web", "6.2.5", np.hypot(v, j.n), js.fillet(
        p["weld"], fw) * 2 * web)
    tell.ask("Web beside the weld", "6.5.5", np.hypot(v, j.n),
             .60 * j.fu * j.profile.tw * web / js.A2)
    pull = np.maximum(j.n, 0)
    if pull.max() > .05:
        one, taken = pull / count, js.bolt_tension(d, fub)
        tell.share("Bolts pulled and sheared", "6.3.3.4",
                   (one / taken) ** 2 + (each / frd) ** 2)
        b = p["gauge"] / 2 - j.profile.tw / 2
        tell.share("Plate bent by the pull", "6.3.5.4", js.prying(
            one, js.pulled_too(taken, each, frd), t, d, p["hole"], (p["width"] - p["gauge"]) / 2, b,
            min(p["spacing"], 3.5 * b), fu))


def _couple(j: Joint, high: float) -> np.ndarray:
    """What pulls, or presses, a flange: of the moment and the axial force."""
    return np.abs(j.m) / high + np.abs(j.n) / 2


def _thick_plate(j, tell, steel, bolts, fw, v) -> None:
    """A rigid end plate: four bolts about each flange that is pulled, the
    shear on those of the other."""
    p, prof, (fy, fu), (fub, threads) = j.params, j.profile, steel, bolts
    d, t = p["bolt_diameter"], p["thickness"]
    high = prof.d - prof.tf + (p.get("haunch_depth") or 0.0)
    lines = 4 if p.get("gauge_outer") else 2
    count = 2 * lines
    # The shear goes by the row at the pressed flange; with both alike, by
    # all of them.
    alike = j.kind != "end_rigid"
    each = v / (count if alike else lines)
    cut = js.bolt_shear(d, fub, threads)
    pull = _couple(j, high) / count
    if j.kind == "end_rigid":             # made for the top to be pulled
        up = j.m > .05 * np.abs(j.m).max() + .05
        if np.any(up & (np.abs(j.m) / high > np.abs(j.n) / 2 + 1)):
            k = int(np.where(up, j.m, 0).argmax())
            tell.open("Bottom flange pulled", "6.1.4", tr(
                "in {c} the moment changes sign: the joint has bolts for the "
                "top alone, take the one for both ways", c=j.names[k]))
    frd = js.bolt_tension(d, fub)
    tell.ask("Bolts pulled", "6.3.3.1", pull, frd)
    b = p["pitch"]
    across = p["width"] / lines
    if alike:
        tell.share("Bolts pulled and sheared", "6.3.3.4", (pull / frd) ** 2
                   + (each / cut) ** 2)
    tell.share("Plate bent by the bolts", "6.3.5.4", js.prying(
        pull, js.pulled_too(frd, each, cut) if alike else frd, t, d,
        p["hole"], p["extend_top"] - p["pitch"], b, min(across, 3.5 * b),
        fu))
    tell.ask("Bolts in shear", "6.3.3.2", each, cut)
    tell.ask("Holes of the plate", "6.3.3.3", each, js.bearing(
        p["pitch"], t, d, fu))
    _support_holes(j, tell, each, d, fu)
    web = prof.d - 2 * prof.tf
    if p["weld"]:
        tell.ask("Weld of the web", "6.2.5", v, js.fillet(p["weld"], fw) * 2
                 * web / 2, tr("on the half of the web that is pressed"))
    if p.get("weld_flange"):
        long = 2 * prof.b - prof.tw
        tell.ask("Weld of the flange", "6.2.5", _couple(j, high),
                 js.fillet(p["weld_flange"], fw) * long)


def _flanges(j, tell) -> None:
    """The flange welded through takes the couple (Table 9)."""
    prof = j.profile
    high = prof.d - prof.tf + (j.params.get("haunch_depth") or 0.0)
    if j.kind != "flange_plates":
        tell.ask("Flange of the beam at its weld", "6.2.5", _couple(j, high),
                 prof.b * prof.tf * j.fy / js.A1)


def _flange_plates(j, tell, steel, bolts, whole=None) -> None:
    """``whole``: the moment of the beam there, when its web has a part."""
    p, prof, (fy, fu), (fub, threads) = j.params, j.profile, steel, bolts
    d, t, rows = p["bolt_diameter"], p["flange_thickness"], p["flange_rows"]
    wide = p["flange_width"] or prof.b
    hole = p["hole"] + .002
    force = np.abs(j.m) / prof.d + np.abs(j.n) / 2
    each = force / (2 * rows)
    tell.ask("Bolts of the flange plates", "6.3.3.2", each, js.bolt_shear(
        d, fub, threads, t + prof.tf))
    clear = _clear({**p, "rows": rows}, p["edge"])
    tell.ask("Holes of the flange plates", "6.3.3.3", each, js.bearing(
        clear, t, d, fu))
    tell.ask("Holes of the flanges", "6.3.3.3", each, js.bearing(
        clear, prof.tf, d, j.fu))
    tell.ask("Flange plates pulled", "6.5.3", force, js.plate_pull(
        wide * t, (wide - 2 * hole) * t, fy, fu))
    tell.ask("Flange plates pressed", "6.5.4", force, js.plate_press(
        wide, t, p["flange_first"] + p["clearance"], fy))
    down = p["edge"] + (rows - 1) * p["spacing"]
    side = (wide - p["gauge"]) / 2
    tell.ask("Flange plates torn out", "6.5.6", force, js.block(
        2 * down * t, 2 * (down - (rows - .5) * hole) * t,
        2 * (side - hole / 2) * t, fy, fu))
    tell.ask("Flange torn out", "6.5.6", force, js.block(
        2 * down * prof.tf, 2 * (down - (rows - .5) * hole) * prof.tf,
        2 * (side - hole / 2) * prof.tf, j.fy, j.fu))
    _pierced(j, tell, hole, j.m if whole is None else whole)


def _pierced(j, tell, hole: float, m) -> None:
    """The flange with holes, pulled by the bending (5.4.2.6)."""
    prof = j.profile
    net = (prof.b - 2 * hole) * prof.tf
    gross = prof.b * prof.tf
    yt = 1.0 if j.fy / j.fu <= .8 else 1.10
    if j.fu * net < yt * j.fy * gross:
        tell.ask("Beam bent at the holes", "5.4.2.6", m, j.fu * net / gross
                 * prof.wx / js.A1, unit="kNm")


def _splice(j, tell, steel, bolts) -> None:
    """Two beams in line, by plates on the flanges and on the web."""
    p, prof, (fy, fu), (fub, threads) = j.params, j.profile, steel, bolts
    v = _least(j)
    whole = prof.ix
    web_i = prof.tw * (prof.d - 2 * prof.tf) ** 3 / 12
    part = web_i / whole                  # of the moment, that of the web
    d, t, rows = p["bolt_diameter"], p["thickness"], p["rows"]
    hole = p["hole"] + .002
    high = (rows - 1) * p["spacing"] + 2 * p["edge"]
    e = p["clearance"] / 2 + p["edge"]
    turn = v * e + np.abs(j.m) * part
    ys = (np.arange(rows) - (rows - 1) / 2) * p["spacing"]
    polar = float((ys ** 2).sum())
    most = np.hypot(v / rows, turn * float(ys.max()) / polar)
    tell.ask("Bolts of the web", "6.3.3.2", most, 2 * js.bolt_shear(
        d, fub, threads, 2 * t + prof.tw))
    clear = _clear(p, p["edge"])
    tell.ask("Holes of the web", "6.3.3.3", most, js.bearing(
        clear, prof.tw, d, j.fu))
    tell.ask("Holes of the web plates", "6.3.3.3", most / 2, js.bearing(
        clear, t, d, fu))
    tell.ask("Web plates in shear", "6.5.5", v / 2, js.plate_shear(
        high * t, (high - rows * hole) * t, fy, fu))
    tell.ask("Web plates bent", "5.4.2", turn / 2, 1.5 * t * high ** 2 / 6
             * fy / js.A1, unit="kNm")
    n, m = j.n, j.m
    j.m, j.n = np.abs(m) * (1 - part), n
    q = {**p, "flange_first": p["edge"]}
    j.params = q
    _flange_plates(j, tell, steel, bolts, m)
    j.params, j.m = p, m


def _coped(j, tell, v) -> None:
    """The end of a beam cut about the flanges of the one it meets."""
    prof, p = j.profile, j.params
    cuts = j.derived["copes"]
    deep = sum(float(c.get("depth", 0.0)) for c in cuts)
    long = max((float(c.get("length", 0.0)) for c in cuts), default=0.0)
    left = prof.d - deep
    if not deep or left <= 0:
        return
    tell.ask("End of the beam in shear", "5.4.3", v, .60 * j.fy * left
             * prof.tw / js.A1)
    # What is left of it, bent at the end of the cut: elastic, as a web
    # alone when both flanges are gone.
    both = len(cuts) > 1
    w = prof.tw * left ** 2 / 6 if both else _tee(prof, left)
    tell.ask("End of the beam bent", "5.4.2", v * (long + p["clearance"]), w
             * j.fy / js.A1, unit="kNm")
    if j.kind != "clip_welded":
        rows, hole = p["rows"], p["hole"] + .002
        down = (rows - 1) * p["spacing"] + p["edge"]
        across = max(p.get("gauge") or p["standoff"], .02) - p["clearance"]
        tell.ask("End of the beam torn out", "6.5.6", v, js.block(
            down * prof.tw, (down - (rows - .5) * hole) * prof.tw,
            (across - hole / 2) * prof.tw, j.fy, j.fu))


def _tee(prof: Profile, left: float) -> float:
    """The least elastic modulus of what is left with one flange."""
    from shapely.geometry import box
    whole = prof.outline
    y0 = -prof.d / 2
    part = whole.intersection(box(-9, y0, 9, y0 + left))
    a, _sx, sy, ixx = steel_strength._sums(part)[:4]
    c = sy / a
    return (ixx - a * c * c) / max(y0 + left - c, c - y0)


def _column_side(j, tell) -> None:
    """The column where a beam is fixed to it (5.7)."""
    side, prof = j.side, j.profile
    if side is None or not side.column or side.profile is None \
            or side.profile.shape != "i":
        tell.open("The column at the joint", "5.7", tr(
            "no column of I or H is seen there"))
        return
    if not side.flange:
        tell.open("The column at the joint", "5.7", tr(
            "the beam is fixed to the web of the column: it asks for plates "
            "between its flanges, which are not worked out"))
        return
    c, fy = side.profile, side.fy
    high = prof.d - prof.tf + (j.params.get("haunch_depth") or 0.0)
    force = _couple(j, high)
    t = j.params.get("stiffener") or 0.0
    wide = prof.tf + (2 * j.params["thickness"] if j.kind.startswith(
        "end") or j.kind == "knee" else 0.0)
    takes = {
        "Flange of the column bent": ("5.7.2", steel_strength.flange_bend(
            c, fy, side.end < 10 * c.tf)),
        "Web of the column yields": ("5.7.3", steel_strength.web_yield(
            c, fy, wide, side.end <= c.d)),
        "Web of the column wrinkles": ("5.7.4", steel_strength.web_crush(
            c, fy, wide, side.end < c.d / 2)),
        "Web of the column buckles": ("5.7.6", steel_strength.web_buckle(
            c, fy, side.end < c.d / 2))}
    short = {k: v for k, v in takes.items() if force.max() > v[1] * 1.0005}
    if t and short:
        # Stiffeners on both sides take what is over; as wide as the beam.
        b = (min(prof.b, c.b) - c.tw) / 2
        over = force - min(v[1] for v in short.values())
        tell.ask("Stiffeners of the column", "5.7.9", np.maximum(over, 0.0),
                 js.plate_press(2 * b, t, .75 * c.web, js.PLATES["A36"][0]
                                * MPA))
        tell.share("Slenderness of the stiffeners", "5.4.3.1.3", b / t / (
            .56 * math.sqrt(steel_strength.E / (250 * MPA))))
        takes = {k: v for k, v in takes.items() if k not in short}
    for name, (clause, frd) in takes.items():
        tell.ask(name, clause, force, frd, tr(
            "give the column stiffeners there") if name in short else "")
    # The panel between the flanges of the beams.
    squash = c.a * fy
    v = np.abs(np.abs(side.turn) / high - np.abs(side.v))
    press = np.maximum(np.abs(side.n), 0) / squash
    frd = steel_strength.shear(c, fy) * np.where(press <= .4, 1.0, 1.4
                                                 - press)
    tell.share("Web of the column in shear", "5.7.7", v / np.maximum(
        frd, 1e-6), tr("a doubler plate on the web, or slanted stiffeners")
        if np.any(v > frd) else "")


# ---- braces ---------------------------------------------------------------------------------------

def _gusset(j, tell, steel, bolts, fw) -> None:
    p, prof, (fy, fu), (fub, threads) = j.params, j.profile, steel, bolts
    n = np.where(np.abs(j.n) < js.LEAST, np.where(j.n < 0, -1, 1) * (
        0.0 if j.light else js.LEAST) + (j.n if j.light else 0.0), j.n)
    pull, whole = np.maximum(n, 0), np.abs(n)
    t = p["thickness"]
    welds = [w for w in j.derived.get("welds", ()) if w["kind"] == "fillet"]
    if prof.shape in ("rect_tube", "round_tube"):
        long = p["length"]
        tell.ask("Weld of the tube", "6.2.5", whole, 4 * js.fillet(
            p["weld"], fw) * js.long_fillet(p["weld"], long))
        tell.ask("Wall beside the weld", "6.5.5", whole, 4 * long * prof.tw
                 * .60 * j.fu / js.A2)
        if prof.shape == "round_tube":
            off = prof.d / math.pi - t / 2
        else:
            # The plate goes along the depth of the tube (Figure 6).
            h, b = prof.b, prof.d
            off = (h * h + 2 * h * b) / (4 * (h + b)) - t / 2
            if long < b:
                tell.open("Tube on the plate", "5.2.5", tr(
                    "it goes {l} onto the plate and the code asks for its "
                    "depth, {b}", l=_cm(long), b=_cm(b)))
        net = prof.a - 2 * (t + .002) * prof.tw
        tell.ask("Net section of the brace", "5.2.5", pull,
                 steel_strength.rupture(net, steel_strength.slotted(
                     off, long), j.fu))
        wide = min(prof.d + 2 * long * math.tan(math.radians(30)), _wide(j))
        free = p["clearance"]
    elif prof.shape == "angle":
        d, count, apart = p["bolt_diameter"], p["columns"], p["spacing"]
        hole = p["hole"] + .002
        each = whole / count
        tell.ask("Bolts", "6.3.3.2", each, js.bolt_shear(
            d, fub, threads, t + prof.tw))
        clear = _clear({**p, "rows": count}, p["edge"])
        tell.ask("Holes of the brace", "6.3.3.3", each, js.bearing(
            clear, prof.tw, d, j.fu))
        tell.ask("Holes of the plate", "6.3.3.3", each, js.bearing(
            clear, t, d, fu))
        long = (count - 1) * apart
        ct = steel_strength.shear_lag(prof.far[0], long, max(
            prof.d, prof.b) * prof.tw / prof.a)
        tell.ask("Net section of the brace", "5.2.5", pull,
                 steel_strength.rupture(prof.a - hole * prof.tw, ct, j.fu))
        down = p["edge"] + long
        tell.ask("Brace torn out", "6.5.6", pull, js.block(
            down * prof.tw, (down - (count - .5) * hole) * prof.tw,
            (prof.d / 2 - hole / 2) * prof.tw, j.fy, j.fu))
        tell.ask("Plate torn out", "6.5.6", pull, js.block(
            2 * down * t, 2 * (down - (count - .5) * hole) * t, 0.0, fy, fu))
        wide = min(2 * long * math.tan(math.radians(30)) + prof.d / 2,
                   _wide(j))
        free = p["clearance"] + p["edge"]
    else:
        raise Unfit(tr("a brace of this shape on a plate"))
    tell.open("Plate pulled and pressed", "6.5.3, 6.5.4", tr(
        "the code does not say how much of the plate works with the brace "
        "nor how it buckles"))
    long = sum(w["length"] * (2 if w["both"] else 1) for w in welds)
    if long:
        tell.ask("Weld of the plate", "6.2.5", whole, js.fillet(
            p["weld"], fw) * long)
        tell.ask("Plate beside its weld", "6.5.5", whole, .60 * fu * t
                 * long / 2 / js.A2)


def _wide(j) -> float:
    """The width of the plate in the corner."""
    plates = [x for x in j.derived.get("plates", ()) if x["part"] == "gusset"]
    return min((min(x["length"], x["width"]) for x in plates),
               default=math.inf)


# ---- columns ----------------------------------------------------------------------------------------

def _over(j, tell, steel, bolts, fw) -> None:
    """One column on another: by contact what presses it (6.1.6)."""
    prof = j.profile
    press = np.maximum(-j.n, 0)
    # Where the moment pulls a side of it off.
    lift = np.abs(j.m) / prof.wx + np.abs(j.mz) / prof.wy - press / prof.a
    if j.params["penetration"]:
        tell.ask("Weld of the upper column", "6.2.5", np.maximum(
            press / prof.a + np.abs(j.m) / prof.wx + np.abs(j.mz) / prof.wy,
            np.maximum(lift, 0)) / MPA, j.fy / js.A1 / MPA, unit="MPa")
    else:
        tell.ask("Contact between the columns", "6.6.2", press, 1.8 * prof.a
                 * j.fy / js.A2)
    d, (fub, threads) = j.params["bolt_diameter"], bolts
    count = 2 * j.params["columns"]
    if lift.max() > 0:
        tell.open("Bolts between the columns", "6.1.6.1", tr(
            "the moment, or the wind, pulls a side of the column up: these "
            "bolts only keep it in place"))
    v = np.hypot(j.v, j.w)
    tell.ask("Shear between the columns", "6.3.3.2", v, count
             * js.bolt_shear(d, fub, threads))


def _base(j, tell, steel, bolts, fw) -> None:
    """A base plate with its anchors (6.7)."""
    p, prof, (fy, _fu) = j.params, j.profile, steel
    fub = bolts[0]
    tube = prof.shape in ("rect_tube", "round_tube")
    code, clauses = (CODE, ("6.7.1.3", "6.7.2", "6.7.2.2")) if not tube \
        else ("NBR 16239, ", ("8.1.4", "8.2.2", "8.2.2"))
    if prof.shape != "i" and not tube:
        raise Unfit(tr("the base of a column that is neither an I, an H nor a "
                       "tube"))
    if tube and max(prof.d, prof.b) > .51:
        raise Unfit(tr("the base of a tube over 510 mm (NBR 16239, 8.1.1)"))
    if not j.fck:
        raise Unfit(tr("no foundation is seen under it"))
    inside = p["rows"] == 1
    count = p["rows"] * p["columns"]
    lx, ly = p["length"], p["width"]
    crd = js.on_concrete(j.fck * MPA, j.spread)
    if not (inside or 4 <= count <= 8):
        raise Unfit(tr("a base with {n} anchors: the code has from 4 to 8",
                       n=count))
    plastic = prof.zx * j.fy / js.A1
    weak = prof.zy * j.fy / js.A1
    both = tube and count == 4 and not inside
    if np.abs(j.mz).max() > HINGE * weak and not both:
        tell.open("Moment about the weak axis", clauses[0], tr(
            "the code has bases bent about one axis alone; there are "
            "{m}", m=localized(f"{np.abs(j.mz).max():.1f}") + " kNm"))
    # With an anchor at each corner a tube is bent both ways: the moments go
    # together on each axis, which asks for no less than they do apart.
    m = np.abs(j.m) + (np.abs(j.mz) if both else 0.0)
    way = prof.d, prof.b, lx, ly, p["spacing"], p["gauge"] or p["spacing"]
    ways = [way]
    if both and np.abs(j.mz).max() > HINGE * weak:
        ways.append((way[1], way[0], way[3], way[2], way[5], way[4]))
    if inside:
        if m.max() > HINGE * plastic:
            tell.share(FREE, "6.1.3", m / (
                HINGE * plastic), tr(
                    "the analysis has {m} there: say in Supports that this "
                    "end is free to turn, or give it a rigid joint",
                    m=localized(f"{m.max():.1f}") + " kNm"))
        m = 0 * m
    v = np.hypot(j.v, j.w)
    if tube:                              # 8.2.1
        tell.put(Check(
            "Base plate past the tube", code + "8.2.1", PASS if min(
                lx - prof.d, ly - prof.b) >= .0245 else FAIL,
            min(lx - prof.d, ly - prof.b), .025, True, "mm"))
    worst: dict = {}
    ta = next((t for d, t in WASHERS.items() if abs(
        d - p["bolt_diameter"] / .001) < .6), 6.3) * .001
    slides = []
    for k, (d, b, wide, other, apart, gauge) in (
            (k, way) for k in range(len(j.n)) for way in ways):
        got = js.base(
            -float(j.n[k]), float(m[k]), d=d, bf=b, tw=prof.tw,
            lx=wide, ly=other, a=1.0 if inside else apart / 2, a1=(
                wide - apart) / 2 if not inside else 0.0,
            a2=gauge, count=count, inside=inside, fy=fy,
            fub=fub, crd=crd, fck=j.fck * MPA, shape=prof.shape,
            bolt=p["bolt_diameter"])
        for key in ("used", "tp", "db", "ft"):
            if got[key] >= worst.get(key, (-1,))[0]:
                worst[key] = got[key], k, got["case"]
        if not got["ok"]:
            worst["bad"] = 1, k, got["case"]
        takes = got["vrd"]
        by = ""
        if v[k] > takes * 1.0005:         # with its washers welded instead
            takes = js.welded_washers(p["bolt_diameter"], p["thickness"], ta,
                                      got["ft"], count, fy, fub, crd)
            by = "washers"
        slides.append((v[k] / takes if takes > 0 else 99.0, k, by, takes))
    if "bad" in worst:
        _one, k, case = worst["bad"]
        tell.put(Check("Plate of the base", code + clauses[1], FAIL, unit="",
                       used=1.5, note=tr(
                           "case {c}: the plate is too small for {n} and {m}",
                           c=case, n=_kn(-float(j.n[k])), m=localized(
                               f"{m[k]:.1f}") + " kNm"),
                       how=f"{j.mark} · {j.names[k]}"))
        return
    for name, clause, key, has, unit, scale in (
            ("Concrete under the plate", "6.6.5", "used", 1.0, "", 1),
            ("Thickness of the base plate", clauses[2], "tp", p["thickness"],
             "mm", 2),
            ("Diameter of the anchors", clauses[2], "db", p["bolt_diameter"],
             "mm", 2)):
        asked, k, case = worst[key]
        if key != "used" and asked <= 0:
            continue
        used = (asked / has) ** scale
        if key == "used":
            tell.put(Check(
                name, CODE + clause, PASS if asked <= 1.0005 else FAIL,
                asked, 1.0, False, "", tr("case {c}", c=case),
                used=min(asked, 99.0), how=f"{j.mark} · {j.names[k]}"))
            continue
        tell.put(Check(name, code + clause, PASS if used <= 1.0005 else FAIL,
                       has, asked, True, unit, used=min(used, 99.0),
                       note=tr("case {c}", c=case),
                       how=f"{j.mark} · {j.names[k]}"))
    if inside and worst["ft"][0] > 0 and count != 4:
        tell.open("Anchors between the flanges, pulled", "6.7.1.4", tr(
            "the code has four of them; here there are {n}", n=count))
    used, k, by, takes = max(slides)
    tell.put(Check(
        "Shear at the base", CODE + "6.7.2.5" if by else code + clauses[2],
        PASS if used <= 1.0005 else FAIL, takes, float(v[k]), True, "kN",
        used=min(used, 99.0), how=f"{j.mark} · {j.names[k]}", note=tr(
            "only with the washers of the anchors welded to the plate")
        if by and used <= 1.0005 else tr(
            "it asks for a shear plate under the base (6.7.2.4)")
        if used > 1.0005 else ""))
    if tube:                              # one fillet all round it
        if not p["penetration"]:
            size = p["weld_flange"] or p["weld"]
            round_ = prof.shape == "round_tube"
            long = math.pi * prof.d if round_ else 2 * (prof.d + prof.b)
            wx, wy = (math.pi * prof.d ** 2 / 4,) * 2 if round_ else (
                prof.d * (prof.b + prof.d / 3),
                prof.b * (prof.d + prof.b / 3))
            pulled = np.maximum(j.n, 0) / long + np.abs(j.m) / wx + np.abs(
                j.mz) / wy
            tell.ask("Weld of the tube", "6.2.5", np.hypot(
                pulled, 2 * v / long) * long, js.fillet(size, fw) * long)
        return
    if not p["penetration"]:              # the fillets about the column
        off = m / (prof.d - prof.tf) + j.n * prof.b * prof.tf / prof.a
        if off.max() > 0 and p["weld_flange"]:
            tell.ask("Weld of the flange", "6.2.5", np.maximum(off, 0),
                     js.fillet(p["weld_flange"], fw) * (2 * prof.b
                                                        - prof.tw))
    if p["weld"]:
        tell.ask("Weld of the web", "6.2.5", v, js.fillet(p["weld"], fw) * 2
                 * (prof.d - 2 * prof.tf))
