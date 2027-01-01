# SPDX-License-Identifier: GPL-3.0-or-later
"""The pieces of concrete held against the fire (NBR 15200): each by the
tables, a column also by how long it stands, and what they do not reach or
refuse, but of a column, by what is left of the section once it is hot. A
piece passes by any one of the methods the code takes; the one it passed by is
told.

The time each has to stand is the user's (:data:`core.calc_criteria`, ``fire``):
it comes from the fire brigade of the state or from NBR 14432. Without it
nothing is said here, and the report tells that fire is not verified."""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np
import shapely

from core import concrete_strength as cs
from core import fire_strength as fire
from core import nbr6118 as code
from core.calc_checks import PASS, UNVERIFIED, Check, compared
from core.fire_strength import HEAT, KC, PART
from core.i18n import tr
from core.units import localized

CODE = "NBR 15200"
#: The names of what is verified.
AXIS = "Fire: from the axis of the bars to the face"
THICK = "Fire: thickness that keeps it on one side"
STANDS = "Fire: how long the column stands"
SIDE = "Fire: least side of the column"
HOT = "Fire: strength of the hot section"
MESH = "Fire: from the bars of the topping to its underside"
#: Those of the steel (:mod:`core.calc_steel_fire`).
HEATED = "Fire: heat of the steel"
SHIELD = "Fire: thickness of the protection"
JOINED = "Fire: protection of the joint"
COLUMN = "Fire: composite column"
NAMES = (AXIS, THICK, STANDS, SIDE, HOT, MESH, HEATED, SHIELD, JOINED, COLUMN)
ADVANCED = "only the advanced method is left (8.4), and it is not done here"
LOOSE = "no slab holds its top, and Table 13 asks for it"
#: Why a column is out of the reach of 8.3.2 and of Annex E.
TIMELESS = {"size": "b' under 190 mm", "steel": "steel over 4 %",
            "eccentricity": "the force is off by more than 0.15 of the side",
            "length": "ℓef,fi over 6 m",
            "axis": "axis of the bars under 25 mm"}
SIDELESS = {"steel": "ω is not between 0.1 and 1.0",
            "load": "νfi over 0.7", "length": "λfi over 80",
            "eccentricity": "the force is off by more than half of the side",
            "bars": "its bars are on two sides alone",
            "side": "it leaves columns this wide to a study of their own"}
#: A beam that is pulled is not one of the tables of beams, which are of
#: bending alone (8.2.5); under this part of its bars it is of the numbers.
PULLED = 1e-3
#: How far from what holds it the edge of a slab may be and still be held.
HELD = .10
#: From this time on the bars on top have to go far into the span (8.2.2).
LONG = 90


@dataclass(frozen=True)
class Shield:
    """What protects the steel, as the criteria say, and how thick the user
    has it on some pieces, m."""

    kind: str = ""
    name: str = ""
    k: float = 0.0
    c: float = 0.0
    rho: float = 0.0
    least: float = 0.0
    own: dict = field(default_factory=dict)

    @property
    def known(self) -> bool:
        return min(self.k, self.c, self.rho) > 0

    @property
    def of(self) -> tuple:
        return self.k, self.c, self.rho


def shield_of(criteria) -> Shield:
    said = criteria["fire"]["steel"]
    return Shield(said["kind"], said["name"], said["k"], said["c"], said[
        "rho"], said["least"], {int(n): v["shield"] for n, v in criteria[
            "pieces"].items() if v.get("shield")})


@dataclass(frozen=True)
class Fire:
    """What the criteria say of the fire for a piece."""

    minutes: int
    #: Whether the floors keep it in one storey.
    parts: bool = True
    #: The plaster over the concrete that counts as concrete, and what is laid
    #: on the slab, m.
    plaster: float = 0.0
    floor: float = 0.0
    #: What protects what is of steel.
    shield: Shield = field(default_factory=Shield, compare=False)


def of(criteria, group: str, piece=None, below: bool = False) -> Fire | None:
    """The fire a piece has to stand; None when the time is not given, or the
    user says it is exempt. ``below``: of a storey under the ground."""
    f = criteria["fire"]
    own = criteria.own(piece).get("fire")
    time = own if own is not None else (
        f["below"] if below and f["below"] is not None else f["time"])
    if not time:
        return None
    worth = {"cement": 1.0, "lime": .67, "gypsum": 2.5}[f["mortar"]]
    return Fire(int(time), bool(f["parts"]), worth * f["plaster"].get(
        group, 0.0), f["floor"], shield_of(criteria))


def _mm(value: float) -> str:
    return localized(f"{value * 1000:.0f}") + " mm"


def _n(value: float, places: int = 1) -> str:
    return localized(f"{value:.{places}f}")


def _said(f: Fire, *more: str) -> str:
    return " · ".join((tr("TRRF {t} min", t=f.minutes), *(m for m in more
                                                          if m)))


def _axis(f: Fire, have: float, want: float, table: str, *more: str
          ) -> Check:
    return compared(AXIS, f"{CODE}, {table}", have, want, unit="mm",
                    used=want / max(have, 1e-6), note=_said(f, tr(
                        "{p} of plaster counted", p=_mm(f.plaster))
                        if f.plaster else "", *more))


def _hot(f: Fire, used: float, *more: str) -> Check:
    used = min(used, 10.0)
    return compared(HOT, f"{CODE}, 8.3.1", used, 1.0,
                    False, "", slack=2e-3, used=used, note=_said(f, *more))


def _not(f: Fire, *why: str) -> Check:
    return Check(HOT, CODE, UNVERIFIED, unit="", note=_said(f, *why))


def _tabled(c1: float | None, size: float) -> str:
    """What the tables would ask for, told beside what fails."""
    if c1 is None:
        return tr("the tables ask for {b} of width at the least", b=_mm(size))
    return tr("the tables ask for {c} to the axis of the bars", c=_mm(c1))


def asked(criteria) -> bool:
    """Whether some piece has a time to stand."""
    f = criteria["fire"]
    return bool(f["time"] or f["below"] or any(
        v.get("fire") for v in criteria["pieces"].values()))


def words(criteria) -> str:
    """What the report says of the fire."""
    f = criteria["fire"]

    def time(t) -> str:
        return tr("exempt") if t == 0 else f"{t} min"
    own = [f"[{n}] {time(v['fire'])}" for n, v in criteria["pieces"].items()
           if v.get("fire") is not None]
    from core.calc_criteria import SHIELDS
    rows = [tr("not verified: the time the structure has to stand was not "
               "given") if f["time"] is None else tr(
                   "not verified: exempt, as the user says")
            if not f["time"] else time(f["time"])]
    if f["below"] is not None:
        rows.append(tr("under the ground, {t}", t=time(f["below"])))
    if own:
        rows.append(tr("with a time of their own: {rows}", rows=", ".join(
            own)))
    if asked(criteria):
        rows.append(tr("the floors taken as keeping the fire in one storey")
                    if f["parts"] else tr(
                        "the floors not taken as keeping the fire in"))
        rows.append(tr("the concrete by NBR 15200:2024, the steel by NBR "
                       "14323:2013; the foundations, in the ground, out of the fire"))
        steel = f["steel"]
        if steel["kind"]:
            rows.append(tr("the steel protected: {w}", w=steel["name"] or tr(
                SHIELDS[steel["kind"]])) + (
                    f" (λ = {_n(steel['k'], 3)} W/m°C, c = "
                    f"{_n(steel['c'], 0)} J/kg°C, ρ = "
                    f"{_n(steel['rho'], 0)} kg/m³)" if steel["k"] else ""))
    return "; ".join(rows)


# ---- beams --------------------------------------------------------------------------------

def _support_steel(run, rods, span, j: int, end: int, top) -> bool:
    """Whether the top bars of a support go on into the span as far as a long
    fire asks (Figure 9)."""
    x0, long = (span.a, span.b)[end], span.b - span.a
    need = float(cs.flexure(run.concrete, code.fyd("CA-50"), float(
        -run.m[run.calm][:, j].min()), float(run.width[j]), .9 * float(
            run.height[j]))[0])
    off = np.abs(run.x - x0)
    here = (off <= .3 * long + 1e-6) & (run.x >= span.a - 1e-6) & (
        run.x <= span.b + 1e-6)
    want = need * (1 - 2.5 * off[here] / long)
    return bool((top[here] >= want * .98).all())


def beam(run, rods) -> list[tuple]:
    """Rows of ``(place, check)`` of a line of beams, span by span."""
    from core.calc_beams import worth
    out = []
    if run.wall:
        x = run.spans[0].middle
        f = run.fires.get(run.stretch(x).member.id)
        return [] if f is None else [(x, _not(f, tr(
            "it lies on a wall, and is heated with it")))]
    low, high = worth(run, rods, True), worth(run, rods, False)
    for span in run.spans:
        k = run.at(span.middle)
        f = run.fires.get(run.stretch(span.middle).member.id)
        if f is not None:
            out.append((span.middle, _span(run, rods, span, k, f, low,
                                           high)))
    return out


def _span(run, rods, span, k: int, f: Fire, low, high) -> Check:
    b, h = float(run.width[k]), float(run.height[k])
    flange = float(run.above[1][k])
    # The plaster of its sides counts as concrete (8.2.1).
    wide = b + 2 * f.plaster
    here = (run.x >= span.a - 1e-6) & (run.x <= span.b + 1e-6)
    at = np.flatnonzero(here)
    bends, pulls = run.m[run.calm], np.maximum(run.n[run.calm], 0).max(0)
    sag = bends[:, here].max(0)
    hog = -bends[:, here].min(0)
    peak = int(at[sag.argmax()])
    mains = [r for r in rods if not r.side and r.a <= run.x[peak] <= r.b
             and r.z < h / 2]
    ends = [(e, int(at[0 if e == 0 else -1])) for e in (0, 1)
            if (span.left, span.right)[e] is not None]
    # It is of a frame when what holds it bends it back.
    bent = [(e, j) for e, j in ends if -bends[:, j].min() > 1e-3 * max(
        sag.max(), 1e-6)]
    frame = bool(bent) and span.held and all(
        _support_steel(run, rods, span, j, e, high) for e, j in bent)
    free = not span.held
    why = ""
    tie = bool(mains) and pulls[here].max() > PULLED * sum(
        r.area for r in mains) * code.fyd("CA-50")
    if tie:
        why = tr("pulled along, it is not of the tables of beams")
    if mains and not free and not tie:
        layers = 1 + sum(z2 - z1 > .012 for z1, z2 in zip(
            *(lambda z: (z, z[1:]))(sorted(r.z for r in mains))))
        up = [r.z + f.plaster for r in mains]
        side = [b / 2 - abs(r.v) + f.plaster for r in mains]
        area = [r.area for r in mains]
        ask = fire.beam(f.minutes, wide, frame, layers)
        alone = flange <= 0
        tall = h + 2 * f.plaster
        small = alone and (tall < ask.size - 1e-6 or wide * tall
                           < 2 * ask.size ** 2 - 1e-9)
        if ask.c1 is not None and not small:
            if layers > 1:
                have, want = min(float(np.average(v, weights=area))
                                 for v in (up, side)), ask.c1
            else:
                # The bars of the corners from the side, all from below.
                have, want = min(up), ask.c1
                if min(side) / ask.corner < have / want:
                    have, want = min(side), ask.corner
            row = _axis(f, have, want, ask.table, tr(
                "width {b}", b=_mm(wide)))
            if row.result == PASS:
                return row
        why = tr("alone in the fire, it is too small for the tables") \
            if small else _tabled(ask.c1 and max(
                ask.c1, ask.corner or 0), ask.size)
    # One with a slab parts a storey from another.
    least = fire.web(f.minutes)
    if f.parts and max(flange, float(run.under[1][k])) > 0 \
            and wide < least - 1e-6:
        return compared(THICK, f"{CODE}, 8.2.2", wide, least, used=least
                        / wide, note=_said(f, tr("of the web of the beam")))
    used, place = 0.0, ""
    faces = "lrb" if flange > 0 else "lrbt"
    for lower, m, steel in ((True, sag, low), (False, hog, high)):
        # Where it is bent the most, and where its bars are used the most.
        spots = {int(at[m.argmax()]), int(at[(m / np.maximum(
            steel[here], 1e-7)).argmax()])}
        for j in spots:
            ask_ = PART * float(m[j - at[0]])
            if ask_ <= .02 * max(sag.max(), hog.max()):
                continue
            pull = PART * float(pulls[j]) if tie else 0.0
            part = _beam_used(run, rods, j, f, lower, faces, steel[j], ask_,
                              pull)
            if part > used:
                used = part
                place = tr("{m} kNm at {x} m, {which}", m=_n(ask_), x=_n(
                    float(run.x[j]), 2), which=tr("bars below") if lower
                    else tr("bars on top")) + (tr(", pulled with {n} kN",
                                                  n=_n(pull)) if pull else "")
    return _hot(f, used, place, why)


def _beam_used(run, rods, j: int, f: Fire, lower: bool, faces: str,
               works: float, moment: float, pull: float) -> float:
    """How much of a hot section of a beam a moment takes, and what pulls it
    along."""
    b, h, x = float(run.width[j]), float(run.height[j]), float(run.x[j])
    there = [r for r in rods if not r.side and r.a <= x <= r.b]
    mine = [r for r in there if (r.z < h / 2) == lower]
    if not mine:
        return 10.0
    # Bars that are still growing into their strength do only their part. What
    # pulls it along is of the bars of both faces.
    part = min(works / sum(r.area for r in mine), 1.0)
    mine = there if pull else mine
    bars = np.array([(r.v, r.z - h / 2, r.area * part) for r in mine])
    steel = min((r.steel for r in mine), key=code.YIELD.get)
    flange = float(run.above[1][j])
    cool = None
    if flange > 0 and float(run.above[0][j]) > b + 1e-3:
        # What is within the slab gets hot from below it, not from the side.
        deep = h / 2 - bars[:, 1]
        cool = np.where(deep < flange, fire.at(fire.heated(
            1.0, round(flange + f.plaster, 4), "b", f.minutes), 0.0,
            (flange + f.plaster) / 2 - deep), np.inf)
    hot = fire.Hot.of(run.concrete, steel, code.YIELD[steel], b, h, bars,
                      faces, f.minutes, f.plaster, slow=False, cool=cool)
    if pull:
        return hot.used(-pull, 0.0, moment if lower else -moment)
    return moment / max(hot.takes(0.0, (0.0, 1.0 if lower else -1.0)), 1e-9)


# ---- columns -------------------------------------------------------------------------------

def _length(lift, f: Fire, way: int) -> float:
    """ℓef,fi: half of it between two storeys the fire is kept out of, seven
    tenths in the last one (8.3.2); all of it in a frame that sways."""
    long = lift.buckling[way].length
    if not f.parts or lift.sways > 1.1 or lift.buckling[way].why != "code":
        return long
    return long * {"between": .5, "last": .7}.get(lift.place, 1.0)


def column(lift, bars, steel: str, f: Fire) -> list[Check]:
    """A lift with its bars: pressed, by the methods that are of columns; where
    it is pulled it is a tie, held by what is left of its section."""
    calm = lift.calm
    if not calm.any():
        return [_not(f, tr("no combination without wind"))]
    out = []
    if (pulled := calm & (lift.n < 0)).any():
        out.append(_tie(lift, bars, steel, f, pulled))
    if (pressed := calm & (lift.n >= 0)).any():
        out.append(_not(f, tr("too slender to be calculated"))
                   if lift.slender > 90 + 1e-6 else _pressed(
                       lift, bars, steel, f, pressed))
    return out


def _pressed(lift, bars, steel: str, f: Fire, calm) -> Check:
    """How long it stands (8.3.2), Annex E or, of a wall, Table 13. The hot
    section is not of columns (8.3.1): what none of them reaches asks for the
    advanced method (8.4), and is not verified."""
    if lift.wall and any(b.why == "free" for b in lift.buckling):
        return _not(f, tr(LOOSE), tr(ADVANCED))
    if lift.sways > 1.3 + 1e-9 and not lift.wall:
        return _not(f, tr("γz over 1.30, out of the reach of the methods for "
                          "columns"), tr(ADVANCED))
    # Bent both ways it is off by both, and no less than the least moment of
    # NBR 6118 gives.
    off = np.hypot(*(np.abs(lift.ends[calm]).max(1) / np.maximum(
        lift.n[calm], 1e-6)[:, None]).T)
    off = np.maximum(off, .015 + .03 * min(lift.size))
    lengths = [_length(lift, f, w) for w in (0, 1)]
    c1 = lift.axis(bars) + f.plaster
    if lift.wall:
        mu = PART / _spare(lift, bars, steel, calm)
        found = [_wall(f, min(lift.size), lift.member.height, c1, mu, 2)]
    else:
        found = [_tables(lift, bars, steel, f, calm, off, lengths, c1)]
        if not lift.member.round:
            found.insert(0, _stands(lift, bars, steel, f, calm, off, lengths,
                                    c1))
    for row, _why in found:
        if row is not None and row.result == PASS:
            return row
    rows = [(row, why) for row, why in found if row is not None]
    if not rows:
        return _not(f, *(why for _row, why in found), tr(ADVANCED))
    # What is nearest to do, with what the other says.
    row, why = min(rows, key=lambda r: r[0].used)
    return replace(row, note=" · ".join((row.note, *(
        w for r, w in found if r is not row))))


def _stands(lift, bars, steel: str, f: Fire, calm, off, lengths, c1) -> tuple:
    """How long it stands, and what is said of it beside another."""
    mu = PART / _spare(lift, bars, steel, calm)
    got = fire.stands(mu, c1, max(lengths), *lift.size, lift.area, len(bars),
                      float(bars[:, 2].sum()), float(off.max()))
    if isinstance(got, str):
        return None, tr("out of the reach of 8.3.2: {why}", why=tr(
            TIMELESS[got]))
    return compared(
        STANDS, f"{CODE}, 8.3.2", got.minutes, f.minutes, unit="min",
        slack=.5, used=f.minutes / max(got.minutes, 1e-6), note=_said(f, tr(
            "axis of the bars at {c}", c=_mm(c1))), how=localized(
                f"Rμ {got.load:.1f} + Ra {got.axis:.1f} + Rℓ "
                f"{got.length:.1f} + Rb {got.size:.1f} + Rn {got.bars:.0f}; "
                f"μfi = {mu:.2f}; ℓef,fi = {max(lengths):.2f} m")), tr(
                    "by 8.3.2 it stands {t} min", t=f"{got.minutes:.0f}")


def _tables(lift, bars, steel: str, f: Fire, calm, off, lengths, c1) -> tuple:
    """What the general tables ask for (Annex E), and what is said of it
    beside another."""
    side, whole = min(lift.size), float(bars[:, 2].sum())
    fyd, fcd = code.fyd(steel), lift.concrete.fcd
    slender = max(b.slender * long / max(b.length, 1e-9)
                  for b, long in zip(lift.buckling, lengths))
    load = PART * lift.n[calm] / (.7 * (lift.area * fcd + whole * fyd))
    size = axis = 0.0
    why = "bars" if whole >= .02 * lift.area and f.minutes >= LONG \
        and not lift.member.round and not even(bars) else ""
    for v, e in zip(load, off):
        if why == "bars":
            break
        ask = fire.column(f.minutes, whole * fyd / (lift.area * fcd),
                          float(v), slender, float(e), side, c1)
        if isinstance(ask, str):
            why = ask
        else:
            size, axis = max(size, ask.size), max(axis, ask.c1)
    # What one combination refuses, another out of its reach does not hide.
    if why and size <= side * (1 + 1e-3) and axis <= c1 + 5e-4:
        return None, tr("out of the reach of Annex E: {why}", why=tr(
            SIDELESS[why]))
    told = tr("Annex E asks for no less than {b} of side and {c} to the axis "
              "of the bars", b=_mm(size), c=_mm(axis))
    if c1 < axis - 5e-4:
        return _axis(f, c1, axis, "Annex E"), told
    return compared(SIDE, f"{CODE}, Annex E", side, size, slack=1e-3
                    * side, used=size / side, note=_said(f, tr(
                        "axis of the bars at {c}", c=_mm(c1)))), told


def _tie(lift, bars, steel: str, f: Fire, calm) -> Check:
    """Where nothing but its bars holds what hangs from it (8.3.1)."""
    from core import calc_lifts
    if lift.member.round:
        return _not(f, tr("a round column that is pulled"))
    burnt = replace(
        lift, n=PART * lift.n[calm], ends=PART * lift.ends[calm],
        shear=lift.shear[calm], twist=lift.twist[calm], names=[
            q for q, c in zip(lift.names, calm) if c], by="curvature",
        told=None, concrete=code.Concrete(lift.concrete.grade, 1.0,
                                          lift.concrete.rock))
    hot = fire.Hot.of(lift.concrete, steel, code.YIELD[steel], *lift.size,
                      bars, "lrbt", f.minutes, f.plaster)
    used, p, k = calc_lifts._worst(hot, calc_lifts.points(burnt)[0])
    return _hot(f, used, tr(
        "N {n} kN, Mx {x} kNm, My {y} kNm, {combination}", n=_n(float(p.n[k])),
        x=_n(abs(float(p.mx[k]))), y=_n(abs(float(p.my[k]))),
        combination=p.names[k]))


def even(bars) -> bool:
    """Whether the bars of a rectangle go along its four sides, and not at
    its corners and along two of them alone (E.2)."""
    return all(int((np.abs(bars[:, k] - edge) < .012).sum()) > 2
               for k in (0, 1) for edge in (bars[:, k].min(),
                                            bars[:, k].max()))


def _wall(f: Fire, t: float, high: float, c1: float, mu: float, faces: int
          ) -> tuple:
    """A wall mostly pressed, by Table 13, and what is said of it."""
    if high > fire.HIGHEST * t + 1e-6:
        return None, tr("higher than 40 times its thickness, out of the reach "
                        "of Table 13")
    ask = fire.wall(f.minutes, mu, faces)
    if ask is None:
        return None, tr("pressed over what Table 13 goes to")
    note = _said(f, tr("side {b}, the least is {least}; μfi = {mu}", b=_mm(t),
                       least=_mm(ask.size), mu=_n(mu, 2)))
    if t < ask.size - 1e-3 * ask.size:
        return compared(SIDE, f"{CODE}, Table 13", t, ask.size,
                        used=ask.size / t, note=note), ""
    return compared(AXIS, f"{CODE}, Table 13", c1, ask.c1, unit="mm",
                    slack=1e-3 * ask.c1, used=max(ask.size / t, ask.c1 / max(
                        c1, 1e-6)), note=note), ""


def _spare(lift, bars, steel: str, calm) -> float:
    """How many times its forces without wind a column takes: NRd/NSd, with
    its second order."""
    from core import calc_lifts
    all_ = calc_lifts.points(lift)[0]
    return _times(calc_lifts.cut_of(lift, bars, steel), *(np.concatenate([
        getattr(p, w)[calm] for p in all_]) for w in ("n", "mx", "my")))


def _times(cut, n, mx, my) -> float:
    """How many times those forces a section takes."""
    low, high = 0.0, 1.0
    while high < 64 and float(cut.used_all(high * n, high * mx, high * my
                                           ).max()) <= 1:
        low, high = high, 2 * high
    for _k in range(12):
        mid = (low + high) / 2
        if float(cut.used_all(mid * n, mid * mx, mid * my).max()) <= 1:
            low = mid
        else:
            high = mid
    return max(low, 1e-3)


# ---- slabs and stairs ------------------------------------------------------------------------

def strip(concrete, h: float, d: float, pull: float, field: tuple,
          top: bool) -> float:
    """What a metre of plate takes bent: ``pull`` is the force of its bars,
    hot as they are, ``d`` how deep they stand and ``field`` how hot the
    strip is, heated below. A ``top`` bar presses the hot face."""
    if pull <= 0:
        return 0.0
    many = 60
    y = (np.arange(many) + .5) / many * .8 * d
    at = (-h / 2 + y) if top else (h / 2 - y)
    f = np.interp(fire.at(field, np.zeros(many), at), HEAT, KC) \
        * concrete.eta * concrete.fck * (.8 * d / many)
    sum_ = np.cumsum(f)
    if sum_[-1] < pull:
        pull = float(sum_[-1])
    k = int(np.searchsorted(sum_, pull - 1e-9))
    part = f[:k + 1].copy()
    part[-1] -= sum_[k] - pull
    return float((part * (d - y[:k + 1])).sum())


def _plate_hot(f_: Fire, concrete, h: float) -> tuple:
    """The strip of a plate, heated below, its plaster with it: rows from the
    bottom of the concrete."""
    gx, gy, q = fire.heated(1.0, round(h + f_.plaster, 4), "b", f_.minutes)
    return gx, gy - f_.plaster / 2, q


def _pull(steel: str, heat: float) -> float:
    """What a bar takes, kN/m² of it, as hot as it is."""
    return code.YIELD[steel] * float(np.interp(heat, HEAT, fire.PULL.get(
        steel, fire.PULL["CA-60"])))


def _all_round(floor, field) -> bool:
    """Whether a panel is held on its four sides."""
    held = shapely.union_all([q.plan.buffer(HELD) for q in floor.holders])
    edge = field.area.exterior
    return edge.difference(held).length <= .05 * edge.length


def slab(floor, field, mats, f: Fire) -> list[Check]:
    """A panel: the height that keeps the fire below and its bars."""
    if field.deck is not None:
        from core import calc_steel_fire
        return calc_steel_fire.deck(floor, field, mats, f)
    if field.why:
        return []
    if field.joists:
        return _ribs(floor, field, mats, f)
    from core import calc_slabs
    z = floor.z[field.piece]
    flat = any(p.panel == field.name and not p.born for p in floor.posts)
    out = []
    one = field.hangs or not field.two_way or not _all_round(floor, field)
    goes = any(s.left and s.right and field.name in (s.left, s.right)
               for s in floor.sides)
    ratio = field.spans[1] / max(field.spans[0], 1e-6)
    # Without bars on top as long as a fire of 90 minutes asks, a slab that
    # goes on is as one that does not, and a flat one as of one way.
    kind = "flat" if flat else "continuous" if goes and f.minutes < LONG \
        else "one" if one else "simple"
    ask = fire.slab(f.minutes, kind, ratio)
    want = fire.slab(f.minutes, "one").c1 if flat and f.minutes >= LONG \
        else ask.c1
    if f.parts or flat:
        # What is laid on it and below it counts, but not of a flat slab.
        have = field.h + (0.0 if flat else f.floor + f.plaster)
        out.append(compared(THICK, f"{CODE}, {ask.table}", have, ask.size,
                            used=ask.size / have, note=_said(f)))
    below = [m for m in mats if not m.top and m.host in (0, field.piece)
             and m.over(field.spot, 1e-3).any()]
    used, row = 0.0, None
    if below and not field.hangs:
        c1 = min(m.z - z[0] for m in below) + f.plaster
        if kind == "one":
            want -= max(fire.spare(_cold(field, mats, z), 1.0), 0.0)
        row = _axis(f, c1, want, ask.table)
        if row.result == PASS:
            return [*out, row]
    warm = _plate_hot(f, field.concrete, field.h)
    place = ""
    for top in (False, True):
        ask_, _by = field.shifted[top]
        have = np.zeros_like(ask_)
        for m in mats:
            if m.top != top:
                continue
            part = m.over(field.spot, calc_slabs.hold_of(field, m))
            if not part.any():
                continue
            heat = float(fire.at(warm, 0.0, m.z - z[0] - field.h / 2)[0])
            takes = strip(field.concrete, field.h, calc_slabs.depth(m, z),
                          m.area * _pull(m.steel, heat), warm, top)
            turn = math.degrees(math.atan2(*m.way[::-1]))
            have += np.cos(np.radians(calc_slabs.WAYS - turn))[
                :, None] ** 2 * takes * part
        u = np.where((ask_ > calc_slabs._plain(field)) & field.inner,
                     PART * ask_ / np.maximum(have, 1e-9), 0.0)
        k, j = np.unravel_index(u.argmax(), u.shape)
        if u[k, j] > used:
            used = float(u[k, j])
            place = tr("{m} kNm on a metre at {at}", m=_n(
                PART * float(ask_[k, j])), at=calc_slabs._place(field.at[j]))
    out.append(_hot(f, used, place, _tabled(want, 0) if row
                    is not None else ""))
    return out


def _cold(field, mats, z) -> float:
    """How much of the bars below a panel uses at the most, cold."""
    from core import calc_slabs
    ask, _by = field.shifted[False]
    have = calc_slabs.taken(field, mats, field.spot, z, False)
    u = np.where((ask > calc_slabs._plain(field)) & field.inner,
                 ask / np.maximum(have, 1e-9), 0.0)
    return float(u.max(initial=0.0))


def _ribs(floor, field, mats, f: Fire) -> list[Check]:
    """A floor of joists: its topping as a slab, its ribs by their own
    table."""
    from core import calc_slabs
    z = floor.z[field.piece]
    forms = [j.rib or calc_slabs.rib_of(field) for j in field.joists]
    rib = min(forms, key=lambda r: r["web"])
    ways = {round(math.degrees(math.atan2(j.b[1] - j.a[1], j.b[0] - j.a[0])))
            % 180 for j in field.joists}
    both = len(ways) > 1
    goes = any(float(-j.m.min()) > .1 * max(float(j.m.max()), 1e-6)
               for j in field.joists)
    out = []
    top = fire.topping(f.minutes, not both)
    if f.parts:
        have = rib["top"] + f.floor
        out.append(compared(
            THICK, f"{CODE}, {top.table}", have, top.size, used=top.size
            / have, note=_said(f, tr("of the topping"))))
    out += _mesh(field, mats, z, rib, top, f)
    ask = fire.rib(f.minutes, rib["web"], "one" if not both else "continuous"
                   if goes and f.minutes < LONG else "simple")
    below = [m for m in mats if not m.top]
    c1 = None
    if below:
        c1 = min(min(m.z - z[0] for m in below), rib["web"] / 2) + f.plaster
        if ask.c1 is not None:
            row = _axis(f, c1, ask.c1, ask.table, tr("ribs of {b}", b=_mm(
                rib["web"])))
            if row.result == PASS:
                return [*out, row]
    warm = fire.heated(round(rib["web"] + 2 * f.plaster, 4), round(
        field.h + f.plaster, 4), "lrb", f.minutes)
    slab_ = fire.heated(1.0, round(rib["top"], 4), "b", f.minutes)
    used, place = 0.0, ""
    for top_ in (False, True):
        for j in field.joists:
            m = j.m.max(0) if not top_ else -j.m.min(0)
            form = j.rib or rib
            a, b = np.array(j.a, float), np.array(j.b, float)
            at = a + (b - a) * (j.x / max(j.x[-1], 1e-9))[:, None]
            ask_ = PART * np.maximum(m * form["pitch"] / j.wide * field.more,
                                     0.0)
            pull, depths = np.zeros(len(at)), []
            for mat in calc_slabs._along(j, mats, top_):
                if top_:
                    heat = float(fire.at(slab_, 0.0, max(
                        mat.z - (z[1] - rib["top"]), 0.0) - rib["top"] / 2
                        )[0])
                else:
                    heat = float(fire.at(warm, 0.0, mat.z - z[0]
                                         - field.h / 2 + f.plaster / 2)[0])
                mine = calc_slabs.in_rib(field, j, mat, at, form["pitch"])
                pull += mine * _pull(mat.steel, heat)
                # Of those in it, and not of other panels.
                depths.append((float(mine.max()), calc_slabs.depth(mat, z)))
            all_ = sum(u for u, _d in depths)
            deep = sum(u * d for u, d in depths) / all_ if all_ > 1e-9 \
                else .9 * field.h
            takes = _rib_takes(field, form, warm, slab_, deep, pull, top_)
            u = np.where(ask_ > .02, ask_ / np.maximum(takes, 1e-9), 0.0)
            k = int(u.argmax())
            if u[k] > used:
                used = float(u[k])
                place = tr("{m} kNm of a joist at {at}", m=_n(float(ask_[k])),
                           at=calc_slabs._place(at[k]))
    out.append(_hot(f, used, place, _tabled(ask.c1, ask.size)))
    return out


def _mesh(field, mats, z, rib: dict, ask, f: Fire) -> list[Check]:
    """The bars of the topping, over the fire between the ribs: by the table,
    or by what the topping, hot, takes from rib to rib."""
    under = z[1] - rib["top"]
    bars = [m for m in mats if m.top and m.z > under and m.over(
        np.array(field.area.representative_point().coords), 1e-3)[0] > 0]
    if not bars:
        return []
    low = min(bars, key=lambda m: m.z)
    c1 = low.z - under + f.plaster
    row = compared(MESH, f"{CODE}, {ask.table}", c1, ask.c1, unit="mm",
                   used=ask.c1 / c1, note=_said(f))
    clear = rib["pitch"] - rib["web"]
    if row.result == PASS or field.load <= 0:
        return [row]
    h = rib["top"]
    warm = _plate_hot(f, field.concrete, h)
    pull = low.area * _pull(low.steel, float(fire.at(
        warm, 0.0, low.z - under - h / 2)[0]))
    used = max(PART * field.load * clear ** 2 / k / max(strip(
        field.concrete, h, d, pull, warm, top), 1e-9) for k, d, top in (
            (12, low.z - under, True), (24, z[1] - low.z, False)))
    return [compared(MESH, f"{CODE}, 8.3.1", min(
        used, 10.0), 1.0, False, "", slack=2e-3, used=min(used, 10.0),
        note=_said(f, _tabled(ask.c1, 0)))]


def _rib_takes(field, form: dict, warm, slab_, d: float, pull, top: bool):
    """What a rib takes bent: below, the topping is pressed, cooler than its
    web; on top, the web is, as hot as it is."""
    many = 80
    y = (np.arange(many) + .5) / many * .8 * d
    fc = field.concrete.eta * field.concrete.fck
    if top:
        px = ((np.arange(9) + .5) / 9 - .5) * form["web"]
        kc = np.array([np.interp(fire.at(warm, px, np.full(
            9, -field.h / 2 + v)), HEAT, KC).mean() for v in y])
        wide = np.full(many, form["web"])
    else:
        in_ = y < form["top"]
        kc = np.where(in_, np.interp(fire.at(slab_, np.zeros(many), np.clip(
            form["top"] / 2 - y, -form["top"] / 2, None)), HEAT, KC), 0.0)
        wide = np.full(many, form["pitch"])
    f = np.cumsum(kc * fc * wide * .8 * d / many)
    arm = np.cumsum(kc * fc * wide * .8 * d / many * (d - y))
    pull = np.minimum(pull, f[-1])
    return np.interp(pull, np.concatenate([[0], f]), np.concatenate([[0],
                                                                     arm]))


def stair(g, rods, f: Fire) -> list[Check]:
    """A stair, as a slab that spans one way."""
    mains = [r for r in rods if r.use == "along" and r.apart]
    if g.why or not mains:
        return []
    c1 = g.cover + min(r.d for r in mains) / 2 + f.plaster
    ask = fire.slab(f.minutes, "one")
    row = _axis(f, c1, ask.c1, ask.table)
    if row.result == PASS:
        return [row]
    warm = _plate_hot(f, g.concrete, g.h)
    used = 0.0
    for face, use in (("low", "along"), ("high", "top")):
        some = [r for r in rods if r.use == use and r.apart]
        m = PART * g.m.get((face, "along"), 0.0)
        if m <= 1e-3 * g.concrete.fctd * g.h ** 2:
            continue
        # What the folds pull is taken by part of the bars.
        bent = float(cs.flexure(g.concrete, code.fyd("CA-50"), m / PART, 1.0,
                                g.d)[0])
        part = min(bent / max(g.steel[face, "along"], 1e-12), 1.0)
        off = g.cover + .005 - g.h / 2
        heat = float(fire.at(warm, 0.0, off if face == "low" else -off)[0])
        pull = part * sum(code.area(r.d) / r.apart * _pull(r.steel, heat)
                          for r in some)
        used = max(used, m / max(strip(g.concrete, g.h, g.d, pull, warm,
                                       face == "high"), 1e-9))
    return [_hot(f, used, _tabled(ask.c1, 0))]


# ---- walls -----------------------------------------------------------------------------------

def wall(w, rods, f: Fire) -> list[Check]:
    """A wall of a basement or of the building, with the faces that have no
    earth heated: where it is mostly pressed it is a column, of Table 13;
    where it is bent, a metre of it, hot."""
    from core import calc_walls
    if w.why or not w.parts:
        return []
    faces = "".join(k for k, hot in zip("tb", w.heated) if hot)
    if not faces:
        return []
    if not w.calm.any():
        return [_not(f, tr("no combination without wind"))]
    used, place, bent, out = 0.0, "", False, []
    zero = ("CA-50", code.YIELD["CA-50"])
    for p in w.parts:
        have = calc_walls.mats(w, rods, p)
        # Mostly pressed it is a column, but where it is pulled.
        column_ = calc_walls.pressed(w, p, w.calm)
        if column_:
            out.append(_part(w, p, have, f, faces))
        bent |= not column_
        _s, more, least = calc_walls.leans(w, p)
        for way, mk, nk, deep in (("up", 1, 6, .008), ("along", 0, 5, .020)):
            got = [calc_walls._have(w, have.get((face, way), ()), p.spot)
                   for face in ("left", "right")]
            n = calc_walls._shared(p, -p.f[:, :, nk], way)
            m = p.f[:, :, mk] + np.sign(p.f[:, :, mk]) * (
                np.abs(p.f[:, :, 2]) + (more if way == "up" else 0))
            if way == "up":
                m = np.where(np.abs(m) < least, np.where(
                    m >= 0, 1, -1) * least, m)
            m = np.where(p.inner, calc_walls._shared(p, m, way), 0.0)
            mine = w.calm[:, None] & p.inner
            if column_ and way == "up":
                mine = mine & (n < 0)
            m, n = m * mine, n * mine
            spots = {tuple(int(v) for v in np.unravel_index(q, m.shape))
                     for q in (m.argmax(), m.argmin(), n.argmax(),
                               n.argmin())}
            for c, j in spots:
                bars = [(x, y * (w.t / 2 - cover - deep), steel[j] / 4)
                        for steel, y, cover in ((got[0], 1, w.covers[0]), (
                            got[1], -1, w.covers[1])) for x in (
                                -.375, -.125, .125, .375)]
                hot = fire.Hot.of(w.concrete, *zero, 1.0, w.t, bars, faces,
                                  f.minutes, f.plaster, slow=bool(
                                      n[c, j] > 0))
                # ``left`` is up in the section; pulled there, it presses below.
                u = hot.used(PART * float(n[c, j]), 0.0, -PART * float(
                    m[c, j]))
                if u > used:
                    used = float(u)
                    place = tr("{n} kN and {m} kNm at {place}", n=_n(
                        PART * float(n[c, j]), 0), m=_n(abs(PART * float(
                            m[c, j]))), place=calc_walls._place(p.at[j]))
    return [*out, _hot(f, used, place)] if bent or used > 1e-3 else out


def _part(w, p, have: dict, f: Fire, faces: str) -> Check:
    """A part of a wall that is mostly pressed: how much of it the force
    without wind takes, with what it leans, and Table 13."""
    from core import calc_walls
    if w.free:
        return _not(f, tr(LOOSE), tr(ADVANCED))
    _s, more, least = calc_walls.leans(w, p)
    n = calc_walls._shared(p, -p.f[:, :, 6], "up")
    here = (n > 0) & p.inner & w.calm[:, None]
    hot = [v for face, k in (("left", "t"), ("right", "b")) if k in faces
           for v in have.get((face, "up"), ())]
    if not here.any():
        return _not(f, tr("nothing presses it without the wind"))
    if not hot:
        return _not(f, tr("no upright bars on the face that is heated"))
    times = math.inf
    for m, sign, q in ((m, sign, np.where(here, q, -1)) for m, sign in zip(
            calc_walls.upright(w, p, more, least), (-1, 1)) for q in (n, m)):
        c, j = np.unravel_index(q.argmax(), q.shape)
        bars = [(x, y * (w.t / 2 - cover - .012), float(calc_walls._have(
            w, have.get((face, "up"), ()), p.spot[[j]])[0]) / 4)
                for face, y, cover in (("left", 1, w.covers[0]), (
                    "right", -1, w.covers[1])) for x in (
                        -.375, -.125, .125, .375)]
        cut = cs.Cut.rectangle(w.concrete, code.fyd("CA-50"), 1.0, w.t, bars)
        times = min(times, _times(cut, n[[c], [j]], np.zeros(1), sign
                                  * m[[c], [j]]))
    row, why = _wall(f, w.t, max(b - a for a, b, _free in w.spans), w.t / 2
                     - max(v.z for v in hot) + f.plaster, PART / times,
                     len(faces))
    return row if row is not None else _not(f, why, tr(ADVANCED))


# ---- of a group ---------------------------------------------------------------------------------

def group(whole, g, bars) -> dict:
    """What the fire asks of a group with its ``bars``, by piece, or by panel
    of its slabs: the rods of a line of beams, of a wall or of a stair; the
    mats of a floor; ``{piece: (bars, steel)}`` of the lifts of a column."""
    c, s = whole.criteria, whole.structure
    if g.kind == "beams":
        out: dict = {}
        for x, row in beam(g.of, bars):
            out.setdefault(g.of.stretch(x).member.id, []).append(row)
        return out
    if g.kind == "columns":
        return {k.piece: column(k, *bars[k.piece], k.fire) for k in g.of
                if k.fire is not None and k.piece in bars}
    if g.kind == "slabs":
        fires = {f.name: of(c, "slab", f.piece, under(s, max(
            g.of.z[f.piece]))) for f in g.of.fields}
        return {f.name: slab(g.of, f, bars, fires[f.name])
                for f in g.of.fields if fires[f.name] is not None}
    if g.kind == "walls":
        rows = wall(g.of, bars, g.of.fire) if g.of.fire is not None else []
        return {n: rows for n in g.pieces}
    if g.kind == "stairs":
        f = of(c, "slab", g.pieces[0], under(s, max(
            float(v[2]) for p in g.of.piece.plates for v in p.ring)))
        rows = stair(g.of, bars, f) if f is not None else []
        return {n: rows for n in g.pieces}
    return {}


def under(s, z: float) -> bool:
    """Whether a floor at that height, or what stands on it, is of a storey
    under the ground: one with earth against its walls up to there."""
    return any(x["kind"] == "earth" and z <= min(max(
        o["top"] for o in x["loads"]), w.z[1]) + .30
        for w in s.shells for x in w.against)
