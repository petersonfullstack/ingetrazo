# SPDX-License-Identifier: GPL-3.0-or-later
"""The steel of the structure held against the fire (NBR 14323:2013): how hot
each bar gets in the time it has to stand, how hot it may be with what it
carries then, and how thick what protects it has to be; its joints, composite
columns and slabs on a steel deck. What each resists is of
:mod:`core.steel_fire`; the time and the protection are the user's
(:data:`core.calc_criteria.SHIELDS`).

A bar is never made heavier for the fire: what protects it is made thicker."""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from types import SimpleNamespace

import numpy as np

from core import calc_fire, nbr6118, nbr6120
from core import cold_formed as cold
from core import steel_fire as hot
from core import steel_strength as steel
from core.calc_answer import MY, MZ, N, T, VY, VZ
from core.calc_checks import FAIL, PASS, UNVERIFIED, Check, compared
from core.calc_fire import COLUMN, HEATED, HOT, JOINED, SHIELD, THICK
from core.cold_formed import Cold
from core.i18n import tr
from core.steel_strength import MPA, Unfit
from core.units import localized

CODE = "NBR 14323:2013, "
#: Up to here what else pushes a bar is nothing beside the wind (6.3.2). A
#: diagonal or a tie goes with the frame it braces as its floors are loaded:
#: it is of the wind while the wind is the most of what it has.
NOTHING = {"beam": .10, "column": .10, "bar": 1.0}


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


def asked(s, members, criteria) -> None:
    """Tells each bar what it has to stand, and with what."""
    said = criteria["fire"]["steel"]
    others = {n: m for m in members for n in m.pieces}
    own = {int(n): v["shield"] for n, v in criteria["pieces"].items()
           if v.get("shield")}
    shield = Shield(said["kind"], said["name"], said["k"], said["c"],
                    said["rho"], said["least"], own)
    for m in members:
        m.shield, m.others = shield, others
        for n in m.pieces:
            top = max(s.nodes[node][2] for node in m.ends[n][2:])
            m.fires[n] = calc_fire.of(criteria, m.kind, n, calc_fire.under(
                s, top))


def _n(v: float, places: int = 0) -> str:
    return localized(f"{v:.{places}f}")


# ---- a stretch of a bar ------------------------------------------------------------------------

@dataclass
class _Stretch:
    """A part of a bar of one profile: ``uses(k, even)`` is what is used of it
    with what the heat leaves, ``k``, and the words for it."""

    piece: int
    minutes: int
    uses: object
    #: How much of it the fire reaches, 1/m: bare, and within the protection.
    bare: float
    shade: float
    within: float
    #: κ of it bare, and protected.
    even: tuple = (1.0, 1.0)
    #: What is not worked out of it, that leaves it not verified.
    note: str = ""

    def much(self, q: float, covered: bool) -> float:
        return self.uses(hot.left(q), self.even[covered])[0]

    def critical(self, covered: bool) -> float | None:
        """How hot it may be; None when it does not carry it cold."""
        low, high = 20.0, 1200.0
        if self.much(low, covered) > 1:
            return None
        while high - low > .5:
            q = (low + high) / 2
            low, high = (q, high) if self.much(q, covered) <= 1 else (low, q)
        return math.floor(low)


def _only_wind(m) -> bool:
    """Whether the wind is all that pushes a bar but its own weight
    (6.3.2)."""
    p = next((q.profile for q in m.parts if q.profile), None)
    wind = m.answer.natures("wind")
    if p is None or not wind:
        return False

    def much(n, mx, my) -> float:
        """The stress they make, one over the other."""
        return float(np.max(np.abs(n) / p.a + np.abs(mx) / p.wx
                            + np.abs(my) / p.wy))

    def of(cases) -> float:
        v = m.of.v[cases].sum(0)
        return much(v[:, N], v[:, MY], v[:, MZ])
    w = nbr6120.STEEL * m.kg / 7850
    alone = much(w, w * m.long / 8, 0.0)
    others = max(of(m.answer.natures("dead")) - 1.5 * alone, 0.0) + of(
        m.answer.natures("use"))
    blows = max(of([k]) for k in wind)
    return blows > 1.0 and others <= NOTHING[m.kind] * blows


def _forces(m) -> tuple:
    """The combinations of a fire that are of the bar, their factors and
    what they ask of it."""
    found, rows = m.answer.combos("fire", True, m.of.column)
    windy = _only_wind(m)
    keep = [k for k, c in enumerate(found) if windy or not c.main]
    return [found[k] for k in keep], rows[keep], np.tensordot(
        rows[keep], m.of.v[:, :, :6], 1) * m.margin


def _turns(m, f, a: float, b: float, points) -> tuple[float, int]:
    """How much of a length between two floors a column buckles in, in a fire
    that keeps to one storey: what is cold over and under it holds its ends
    from turning (8.4.2.1.6); and at how many of them. Of one held sideways
    at both, among the ``points``: a free top is no column of a braced
    storey."""
    floors = [x for x, _storey in m.of.marks]
    if m.kind != "column" or not all(any(abs(x - p) < .06 for p in points)
                                     for x in (a, b)) or not f.parts or m.answer.sway_of_steel.get(
            "class") != "small" or not all(min(abs(x - v) for v in floors)
                                           < .06 for x in (a, b)):
        return 1.0, 0
    first, last = float(m.of.x[0]), float(m.of.x[-1])
    held = (a > first + .05 or m.rooted) + (b < last - .05)
    return (1.0, .7, .5)[held], held


def _lengths(m, a, b, first, last) -> tuple:
    """Its lengths for buckling about each axis, cold, and between what: and
    what holds it sideways there."""
    from core import calc_steel as of
    middle = (a + b) / 2
    beta = m.beta(middle)
    return of._bay(m.strong, middle, first, last, beta[0]), of._bay(
        m.weak, middle, first, last, beta[1]), of._between(
            m.weak, middle, first, last), beta


def _pushed(m, part, a, b, rows, all_) -> list:
    """What stands on the bar there, ``(force by combination, what its web
    takes of it by what the heat leaves)`` (5.7 of NBR 8800, Annex D of NBR
    14762)."""
    from core import calc_steel as of
    p, fy, out = part.profile, m.fy, []
    sheet = isinstance(p, Cold)
    if p.shape != "i" and not sheet:
        return out
    first, last = float(m.of.x[0]), float(m.of.x[-1])
    for x, by_case, bearing in m.loads:
        if not a - 1e-6 <= x < b - 1e-6 and not (b == last and x >= b - 1e-6):
            continue
        near = min(x - first, last - x)
        # Its flange there, when it is pressed and nothing holds it.
        there = float(of._sampled(m.of.x.astype(float), all_[:, :, MY], [
            x]).max())
        free = (math.inf, math.inf)
        if not sheet and there > 0 and not any(abs(w - x) < .06
                                               for w in m.weak):
            low, high, _both = of._between(m.weak, x, first, last)
            free = tuple(steel.web_sways(p, high - low, yields, 1.0)
                         for yields in (False, True))

        def takes(k, bearing=bearing, near=near, free=free, there=there
                  ) -> float:
            ky, ke, ks = k
            if sheet:
                return cold.crushed(p, fy * ks, bearing, near <= 1.5 * p.web
                                    ) * cold.CRUSHED
            return min(steel.web_yield(p, fy * ky, bearing, near <= p.d, 1.0),
                       ke * steel.web_crush(p, fy * ky / ke, bearing, near
                                            < p.d / 2, 1.0), ke * free[
                                                there >= ky * p.wx * fy])
        out.append((np.maximum(rows @ by_case, 0.0) * m.margin, takes))
    return out


def _stretch(m, part, a, b, x, rows, all_, found, f) -> _Stretch:
    """What a stretch is asked for in a fire, and what it takes by how hot it
    is."""
    from core import calc_cold
    from core import calc_steel as of
    p, fy = part.profile, m.fy
    first, last = float(x[0]), float(x[-1])
    (lx, ax, bx), (ly, ay, by), free, beta = _lengths(m, a, b, first, last)
    long = free[1] - free[0]
    sheet = isinstance(p, Cold)
    lz = by - ay if by - ay > 0 else long
    if sheet and not free[2]:
        lz *= 2
    v = all_[:, of._within(m, a, b)]
    pull, press = (np.maximum(w, 0.0) for w in (v[:, :, N].max(1),
                                                -v[:, :, N].min(1)))
    kx = 1.0 if beta[0] else _turns(m, f, ax, bx, m.strong)[0]
    ky_ = 1.0 if beta[1] else _turns(m, f, ay, by, m.weak)[0]
    stands = _pushed(m, part, a, b, rows, all_)
    angle = p.shape == "angle"
    nc = hot.pressed(p, fy, kx * lx, ky_ * ly, ky_ * lz, angle) \
        if press.max() > .05 else None
    t = np.abs(v[:, :, T]).max(1)
    if p.shape in ("rect_tube", "round_tube"):
        twist = float(t.max()) / steel.torsion(p, fy, long, 1.0) > .20
    else:
        twist = t.max() * max(p.tf, p.tw) / p.j > of.NO_TWIST * .60 * fy
    if twist:
        raise Unfit(tr("what twists it has no rule in a fire"))
    more = [of.second(m, x, all_, press, *w) for w in (
        (MY, VZ, ax, bx, lx, steel.E * p.ix), (MZ, VY, ay, by, ly, steel.E
                                               * p.iy))]
    mx, my = (np.abs(v[:, :, w]).max(1) * g for w, g in zip((MY, MZ), more))
    vz, vy = (np.abs(v[:, :, w]).max(1) for w in (VZ, VY))
    if angle and (m.kind == "column" or max(mx.max(), my.max()) / (
            p.wx * fy) > of.ONLY_ITSELF):
        raise Unfit(tr("a single angle in bending: the code has no rule"))
    up, down = (np.maximum(w, 0.0) * more[0] for w in (
        v[:, :, MY].max(1), -v[:, :, MY].min(1)))

    def bends(k, even) -> tuple:
        """How much of it each moment uses."""
        none = np.zeros(len(mx))
        if angle:
            return none, none
        if sheet:
            def rule(p, fy, what, ly, lz, cb, roof):
                if roof is not None:
                    raise Unfit(tr("a purlin the wind lifts, held by its "
                                   "roof, has no rule in a fire"))
                return SimpleNamespace(rd=max(hot.sheet_at(hot.bent_sheet(
                    p, fy, what, ly, lz, cb), k), 1e-9), way="")
            _m, x_, _said = calc_cold._strong(m, p, fy, free, lz, all_, up,
                                              down, rule)
            side = min(hot.sheet_at(hot.bent_sheet(p, fy, w, ly, lz), k)
                       for w in ("y+", "y-")) if my.max() > .05 else 1.0
            return x_, my / max(side, 1e-9) if my.max() > .05 else none

        def strong(p, fy, lb, cb, _ga):
            return SimpleNamespace(mrd=max(hot.bent(
                p, fy, lb if lb > .011 else 0.0, cb).at(k, even), 1e-9),
                way="")
        takes, _cb, _way = of._bending(m, p, fy, *free, all_, strong)
        side = hot.bent(p, fy, 0.0, 1.0, True).at(k)
        return mx / takes, my / max(side, 1e-9)

    def uses(k, even=1.0) -> tuple:
        if k[0] <= 1e-6 or k[1] <= 1e-6:
            return 99.0, ""
        axial = pull / (k[0] * p.a * fy)
        if nc is not None:
            axial = np.maximum(axial, press / nc.at(k))
        x_, y_ = bends(k, even)
        shear = np.maximum(vz / hot.sheared(p, fy, k, long=long / 2), vy
                           / hot.sheared(p, fy, k, True, long / 2))
        both = axial + x_ + y_ if sheet else np.where(
            axial >= .2, axial + 8 / 9 * (x_ + y_), axial / 2 + x_ + y_)
        whole = np.maximum.reduce([both, axial, shear])
        if sheet:                         # 9.8.4, where each of them is
            at = np.zeros(v.shape[:2])
            for what, moment in (("x+", v[:, :, MY]), ("x-", -v[:, :, MY])):
                if moment.max() > .05:
                    at = np.maximum(at, np.maximum(moment, 0) / max(
                        hot.sheet_at(hot.bent_sheet(p, fy, what, 0.0, 0.0),
                                     k), 1e-9))
            whole = np.maximum(whole, np.hypot(at, np.abs(
                v[:, :, VZ]) / hot.sheared(p, fy, k)).max(1))
        web = np.maximum.reduce([np.zeros(len(mx)), *(
            force / max(takes(k), 1e-9) for force, takes in stands)])
        whole = np.maximum(whole, web)
        i = int(whole.argmax())
        return float(whole[i]), tr(
            "{c}: N/NRd = {n}; Mx/MRd = {x}; My/MRd = {y}; V/VRd = {v}; ky = "
            "{ky}, kE = {ke}", c=found[i].id, n=_n(axial[i], 3), x=_n(x_[
                i], 3), y=_n(y_[i], 3), v=_n(shear[i], 3), ky=_n(k[0], 3),
            ke=_n(k[1], 3)) + (tr("; what stands on its web, {f}", f=_n(
                web[i], 3)) if web[i] > .005 else "")
    three = m.kind != "column" and any(
        q - 1e-6 <= a + .05 and r >= b - .05 for q, r in m.slab)
    note = ""
    if three and f.minutes <= 30 and _kept_from_bending(m, x, all_):
        note = tr("where its ends are held, or it goes on, the heat bends it, "
                  "more below than above, and up to 30 min that counts "
                  "(8.2.2): it is not worked out")
    return _Stretch(
        part.piece, f.minutes, uses, hot.around(p, three, False) / p.a,
        hot.shaded(p, three), hot.around(p, three, m.shield.kind == "board")
        / p.a, (1.40, 1.15) if three and not sheet else (1.0, 1.0), note)


def _kept_from_bending(m, x, all_) -> bool:
    """Whether its supports keep a beam from bending freely with the heat:
    it goes on over them, or an end is fixed. What an overhang puts on a
    support does not."""
    spans = [(a, b) for a, b, both in m.of.spans if both]
    most = .05 * max(float(np.abs(all_[:, :, MY]).max()), 1e-6)

    def bends(at) -> bool:
        from core import calc_steel as of
        return float(np.abs(of._sampled(x, all_[:, :, MY], [at])).max()) \
            > most
    if len(spans) > 1:
        return any(bends(b) for _a, b in spans[:-1]) or bends(
            spans[0][0]) or bends(spans[-1][1])
    return any(bends(v) for s in spans for v, end in zip(s, (x[0], x[-1]))
               if abs(v - end) < .20)


# ---- a piece -------------------------------------------------------------------------------------

@dataclass
class Kept:
    """What a piece needs: its rows, how thick its protection is, m (None
    when it is not known), and whether it stands."""

    rows: list
    thick: float | None = None
    stands: bool = False


def _heated(result, q, limit, used, how="", note="") -> Check:
    return Check(HEATED, CODE + "8.4, 8.5", result, q, limit, False, "°C",
                 note, used=used and min(used, 99.0), how=how)


def _told(row: _Stretch, covered: bool, q: float) -> str:
    return row.uses(hot.left(q), row.even[covered])[1] + "; " + tr(
        "u/A = {m} 1/m, κ = {k}, {t} min", m=_n(
            row.within if covered else row.bare), k=_n(row.even[covered], 2),
        t=row.minutes)


def _untested() -> str:
    return tr("say in Criteria › Fire what the tests of the protection give: "
              "how it conducts, its specific heat and its weight")


def _piece(rows: list, shield: Shield) -> Kept:
    """The worst of the stretches of a piece, bare when it can be."""
    note = next((r.note for r in rows if r.note), "")
    heats = [hot.bare(round(r.bare, 1), round(r.shade, 3), r.minutes)
             for r in rows]
    used = [r.much(q, False) for r, q in zip(rows, heats)]
    k = int(np.argmax(used))
    worst, limit = rows[k], rows[k].critical(False)
    good = UNVERIFIED if note else PASS
    if used[k] <= 1:
        return Kept([_heated(good, heats[k], limit, used[k], _told(
            worst, False, heats[k]), "; ".join(filter(None, (tr(
                "with nothing on it"), note))))], 0.0, not note)
    limits = [r.critical(True) for r in rows]
    if None in limits:
        r = rows[limits.index(None)]
        much, how = r.uses(hot.left(20.0), 1.15 if r.even[1] > 1 else 1.0)
        return Kept([_heated(FAIL, 20.0, None, much, how, tr(
            "what it carries in a fire is more than it takes cold"))])
    asks = tr("u/A = {m} 1/m along its outline, up to {q} °C, {t} min",
              m=_n(max(r.bare for r in rows)), q=_n(min(limits)),
              t=worst.minutes)
    bad = heats[k], limit, used[k], _told(worst, False, heats[k])
    own = shield.own.get(worst.piece)
    if not shield.kind:
        return Kept([_heated(FAIL, *bad, tr(
            "it needs a protection: say which in Criteria › Fire ({a})",
            a=asks))])
    if shield.kind == "paint":
        return Kept([_heated(UNVERIFIED, *bad, tr(
            "painted: the thickness is of the table of its maker, for {a}",
            a=asks) + (tr("; {t} mm, as you say", t=_n(1000 * own, 2))
                       if own else ""))], own)
    if not shield.known:
        return Kept([_heated(UNVERIFIED, *bad, _untested())])
    needs = [hot.thick_for(q, round(r.within, 1), *shield.of, r.minutes)
             for r, q in zip(rows, limits)]
    if None in needs:
        k = needs.index(None)
        thick, need = own or float(hot.THICK[-1]), None
    else:
        k = int(np.argmax(needs))
        need = needs[k]
        thick = own or max(need, shield.least)
    worst = rows[k]
    q = hot.within(thick, round(worst.within, 1), *shield.of, worst.minutes)
    much = worst.much(q, True)
    right = need is not None and thick >= need - 1e-6
    what = shield.name or tr("the protection")
    # A protection made as thick as it needs is always used nearly whole:
    # that says nothing of the bar.
    return Kept([
        _heated(good if right else FAIL, q, limits[k], None if right
                else max(much, 1.001), _told(
            worst, True, q), "; ".join(filter(None, (tr(
                "within {t} mm of {w}", t=_n(1000 * thick), w=what), note)))),
        Check(SHIELD, CODE + "8.5.1.2", good if right else FAIL, thick,
              need, True, "mm", what if need else tr(
                  "no thickness up to {t} mm is enough", t=_n(
                      1000 * hot.THICK[-1])))], thick, right and not note)


def _open(name: str, why: str, clause: str = "8") -> Check:
    return Check(name, CODE + clause, UNVERIFIED, unit="", note=why)


def kept(m) -> dict:
    """What each piece of a bar needs in the fire, ``{piece: Kept}``."""
    if m.burnt is not None:
        return m.burnt
    from core import calc_steel as of
    out: dict = {}
    m.burnt = out
    if not any(m.fires.values()):
        return out
    found, factors, all_ = _forces(m)
    x = m.of.x.astype(float)
    cuts = of._merged([float(x[0]), float(x[-1]), *m.weak, *(
        e for p in m.parts for e in (p.a, p.b))])
    for part in {p.piece: p for p in m.parts}.values():
        f = m.fires.get(part.piece)
        if f is None or part.profile is None:
            continue
        rows, why, mixed = [], "", []
        for a, b in zip(cuts, cuts[1:]):
            here = next((p for p in m.parts if p.piece == part.piece and p.a
                         - 1e-6 <= (a + b) / 2 <= p.b + 1e-6), None)
            if here is None:
                continue
            try:
                if here.mixed is not None:
                    mixed.append(_mixed(m, here, a, b, x, all_, f))
                else:
                    rows.append(_stretch(m, here, a, b, x, factors, all_,
                                         found, f))
            except Unfit as no:
                why = str(no)
        if rows:
            try:
                mixed.append(_piece(rows, m.shield))
            except Unfit as no:
                why = str(no)
        if why:                           # unless another part of it fails
            mixed.append(_shut(why) if part.mixed else Kept([_open(
                HEATED, why)]))
        if mixed:
            out[part.piece] = max(mixed, key=_bad)
    return out


def _bad(k: Kept) -> tuple:
    """The order of what was found of the parts of a piece, the worst
    last."""
    results = [c.result for c in k.rows]
    return FAIL in results, UNVERIFIED in results, k.thick is None, \
        k.thick or 0.0, max((c.used or 0.0 for c in k.rows), default=0.0)


def verify(m) -> list:
    """``(piece, check)`` of a bar and of its joints."""
    if not any(m.fires.values()):
        return []
    mine = kept(m)
    out = [(n, c) for n, k in mine.items() for c in k.rows]
    for n in mine:
        joints = [j for j in m.joints if j.piece == n]
        if not joints:
            continue
        ends = [mine[n]]
        for far in {p for j in joints for p in j.meets} - {n}:
            other = m.others.get(far)
            if other is not None and far in (there := kept(other)):
                ends.append(there[far])
        thick = [k.thick for k in ends]
        if None in thick or not all(k.stands for k in ends):
            out.append((n, _open(JOINED, tr(
                "it is protected as the thickest of what it joins, which does "
                "not stand or is not known yet"), "8.4.5")))
            continue
        out.append((n, Check(
            JOINED, CODE + "8.4.5", PASS, max(thick), max(thick), True, "mm",
            tr("the protection over its joints, the thickest of what meets "
               "there") if max(thick) else tr("bare, as what it joins"))))
    return out


# ---- composite columns (Annex B) ---------------------------------------------------------------------

def _level(c, press, mx, my, lx, ly) -> np.ndarray:
    """How much of what it takes cold is asked of it, its force and its
    moments growing together (B.2.3.2, B.2.3.3)."""
    n = press / c.pressed(lx, ly).nrd
    b = mx / c.moment() + my / c.moment(True)
    return np.where(n >= .2 * (n + 8 / 9 * b), n + 8 / 9 * b, n / 2 + b)


def _in_table(c, most: float):
    """The same column with no more bars than the table counts, and none when
    they are under 1 %."""
    part = c.a_s / (c.ac + c.a_s)
    k = 0.0 if part < .01 else min(1.0, most / part)
    return replace(c, bars=tuple((x, y, a * k) for x, y, a in c.bars if k))


def _mixed(m, part, a, b, x, all_, f) -> Kept:
    from core import calc_steel as of
    c, p = part.mixed, part.profile
    first, last = float(x[0]), float(x[-1])
    (lx, ax, bx), (ly, ay, by), _free, _beta = _lengths(m, a, b, first, last)
    wide, high = (1000 * v for v in c.size)
    least = min(wide, high)
    if not f.parts:
        raise Unfit(tr("the rules of a composite column are of a fire that "
                       "keeps to one storey (B.2.1.2 b)"))
    kind = m.answer.sway_of_steel.get("class")
    if kind not in ("small", "medium"):
        raise Unfit(tr("the rules of a composite column are of a structure "
                       "that moves little sideways, and that has to be worked "
                       "out (B.2.1.2 a)"))
    if 1000 * max(bx - ax, by - ay) > 30 * least:
        raise Unfit(tr("it is longer than 30 times its least side (B.2.1.2 "
                       "c)"))
    (kx, held_x), (ky, held) = _turns(m, f, ax, bx, m.strong), _turns(
        m, f, ay, by, m.weak)
    v = all_[:, of._within(m, a, b)]
    press = np.maximum(-v[:, :, N].min(1), 0.0)
    if press.max() <= .05:
        raise Unfit(tr("the rules are of a column that is pressed"))
    mx, my = (np.abs(v[:, :, w]).max(1) * of.second(
        m, x, all_, press, w, s, lo, hi, long, .8 * c.bends(way))
        for w, s, lo, hi, long, way in (
            (MY, VZ, ax, bx, lx, False), (MZ, VY, ay, by, ly, True)))

    def row(clause, right, note, **more) -> Kept:
        return Kept([Check(COLUMN, CODE + clause, PASS if right else FAIL,
                           unit=more.pop("unit", ""), note=note, **more)],
                    0.0, right)
    if c.kind == "cased":
        return _cased(m, part, a, b, x, f, min(held, held_x), row)
    filled = c.kind == "filled"
    deep = _depth(c)
    steel_part = 100 * c.a_s / (c.ac + c.a_s)
    table = "Table B.4" if filled else "Table B.3"
    ask = level = None
    fits = 25 * p.tw <= min(p.b, p.d) + 1e-9 if filled else (
        250 * MPA <= c.fy <= 350 * MPA and 400 * MPA <= m.fu <= 500 * MPA
        and p.tw >= .5 * p.tf)
    if fits:
        counted = _in_table(c, .03 if filled else .06)
        if filled:
            counted = replace(counted, fy=min(c.fy, 250 * MPA))
        try:
            level = float(_level(counted, press, mx, my, 2 * kx * lx, 2 * ky
                                 * ly).max())
            ask = hot.asked_of(c.kind, f.minutes, level)
        except Unfit:
            pass
    said = "" if ask is None else tr(
        "used {u} of what it takes cold, it asks for sides of {s} mm, bars "
        "{d} mm deep and {r} % of them", u=_n(level, 2), s=ask[0], d=ask[1],
        r=localized(f"{ask[2]:g}"))
    if ask is not None and least >= ask[0] - .5 and deep >= ask[1] - .5 \
            and steel_part >= ask[2] - .005:
        return row(table, True, said, value=level, used=level)
    if filled:
        return _cooled(m, part, f, said or tr(
            "Table B.4 does not reach it"))
    # By its parts as hot as they are, bent about its weak axis (B.3.2).
    try:
        if (mx / c.moment()).max() > .05:
            raise Unfit(tr("it is bent about its strong axis, and B.3.2 is "
                           "of the weak one"))
        if c.pressed(kx * lx, ky * ly).way != "y":
            raise Unfit(tr("it buckles about its strong axis, and B.3.2 is "
                           "of the weak one"))
        if (my > press * p.b / 2 + .05).any():
            raise Unfit(tr("its force falls out of the section (B.3.2.7.2)"))
        takes = hot.between(c, f.minutes, max(kx * lx, ky * ly))
    except Unfit as why:
        return row(table, False, f"{said}; {why}") if ask is not None \
            else _shut(str(why))
    n = press / c.pressed(lx, ly).nrd
    off = _level(c, press, np.zeros(len(my)), my, lx, ly)
    takes = takes * n / np.maximum(off, 1e-9)
    k = int((press / np.maximum(takes, 1e-9)).argmax())
    used = float(press[k] / max(takes[k], 1e-9))
    return row("B.3.2", used <= 1.0005, "", value=float(takes[k]),
               limit=float(press[k]), unit="kN", used=min(used, 99.0))


def _depth(c) -> float:
    """From the axis of the bars to the nearest face of the concrete, mm, of
    what is within a tube or between flanges."""
    p = c.p
    if p.shape == "round_tube":
        far = [p.d / 2 - p.tw - math.hypot(u, w) for u, w, _s in c.bars]
    else:
        side = p.tw if c.tube else 0.0
        far = [min(p.b / 2 - side - abs(u), p.d / 2 - p.tf - abs(w))
               for u, w, _s in c.bars]
    return 1000 * min(far, default=0.0)


def _shut(why: str) -> Kept:
    return Kept([_open(COLUMN, why, "Annex B")])


def _cased(m, part, a, b, x, f, held, row) -> Kept:
    """One within its concrete: by Table B.1 when its two ends are kept from
    turning; by Table B.2, its concrete no more than a protection, when its
    steel does by itself."""
    from core import calc_steel as of
    c, p = part.mixed, part.profile
    wide, high = (1000 * v for v in c.size)
    over = min(wide - 1000 * p.b, high - 1000 * p.d) / 2
    deep = min((min(wide / 2 - 1000 * abs(u), high / 2 - 1000 * abs(w))
                for u, w, _s in c.bars), default=0.0)
    barred = len(c.bars) >= 4 and min(
        s for _u, _w, s in c.bars) >= nbr6118.area(.0125) - 1e-9
    has = tr("it has {s} mm, {c} over the profile and bars {d} mm deep",
             s=_n(min(wide, high)), c=_n(over), d=_n(deep))
    if held == 2 and barred:
        for side, cover, axis in hot.CASED[f.minutes]:
            if min(wide, high) >= side - .5 and over >= cover - .5 and deep \
                    >= axis - .5:
                return row("Table B.1", True, has)
    found, rows = m.answer.combos("ultimate", True, True)
    all_ = np.tensordot(rows, m.of.v[:, :, :6], 1) * m.margin
    first, last = float(x[0]), float(x[-1])
    bad: list = []
    alone = of._stretch(
        m, replace(part, mixed=None), a, b, x, of._within(m, a, b), all_,
        np.array([q.kind == "exceptional" for q in found]), found, first,
        last, lambda q: bad.append(q) if q.result != PASS else None)
    apart = max((wide, high)) - 2 * deep
    if len(c.bars) >= 8:
        apart /= 2
    if alone <= 1.0005 and not bad and over >= hot.KEPT[f.minutes] - .5 and (
            f.minutes == 30 or barred and 19.5 <= deep <= 50.5
            and apart <= 250.5):
        return row("Table B.2", True, tr(
            "its steel does by itself, and the concrete protects it; ")
            + has)
    asks = " / ".join(tr("sides of {s} mm, {c} over the profile, bars {d} mm "
                         "deep", s=s, c=v, d=d)
                      for s, v, d in hot.CASED[f.minutes])
    return row("Table B.1", False, "; ".join((has, tr("it asks for {a}",
                                                      a=asks), *(
        () if held == 2 else (tr("and for both its ends kept from "
                                 "turning"),)))))


def _cooled(m, part, f, said: str) -> Kept:
    """A filled tube that what protects it keeps under 350 °C (B.3.3)."""
    p, shield = part.profile, m.shield
    asks = tr("u/A = {m} 1/m along its outline, up to {q} °C, {t} min",
              m=_n(hot.around(p, False, False) / p.a), q=_n(hot.COOL),
              t=f.minutes)
    if not shield.kind:
        return Kept([Check(COLUMN, CODE + "Table B.4", FAIL, unit="", note=(
            said + "; " + tr("it needs a protection: say which in Criteria › "
                             "Fire ({a})", a=asks)))])
    if shield.kind == "paint":
        return Kept([_open(COLUMN, tr(
            "painted: the thickness is of the table of its maker, for {a}",
            a=asks), "B.3.3")], shield.own.get(part.piece))
    if not shield.known:
        return Kept([_open(COLUMN, _untested(), "B.3.3")])
    mass = round(hot.around(p, False, shield.kind == "board") / p.a, 1)
    need = hot.thick_for(hot.COOL, mass, *shield.of, f.minutes)
    own = shield.own.get(part.piece)
    thick = own or max(need or float(hot.THICK[-1]), shield.least)
    right = need is not None and thick >= need - 1e-6
    q = hot.within(thick, mass, *shield.of, f.minutes)
    what = shield.name or tr("the protection")
    return Kept([
        Check(COLUMN, CODE + "B.3.3", PASS if right else FAIL, q, hot.COOL,
              False, "°C", tr("within {t} mm of {w}", t=_n(1000 * thick),
                              w=what)),
        Check(SHIELD, CODE + "8.5.1.2", PASS if right else FAIL, thick,
              need, True, "mm", what)], thick, right)


# ---- a slab on a steel deck (Annex C) --------------------------------------------------------------

def _bars_at(field_, mats, j, k: int, low: float) -> tuple:
    """The bars in the ribs at a place along a strip, as
    :func:`core.steel_fire.deck_moment` takes them."""
    from core import calc_slabs
    d = field_.deck
    a, b = np.array(j.a, float), np.array(j.b, float)
    way = (b - a) / max(np.linalg.norm(b - a), 1e-9)
    at = (a + way * float(j.x[k]))[None]
    ribs = np.reshape(np.array(field_.ribs if field_.ribs is not None
                               else (), float), (-1, 2, 2))
    out = []
    for mat in mats:
        up = mat.z - low - d.sheet
        if mat.top or mat.host not in (0, field_.piece) or not 0 < up \
                < d.rib or abs(float(mat.way @ way)) < .99:
            continue
        part = float(mat.over(at, calc_slabs.hold_of(field_, mat))[0])
        if part <= 0:
            continue
        p = mat.lines.mean(1)
        off = 0.0
        if len(ribs):
            go = ribs[:, 1] - ribs[:, 0]
            go = go / np.linalg.norm(go, axis=1)[:, None]
            gap = p[:, None] - ribs[None, :, 0]
            off = float(np.abs(gap[:, :, 0] * go[None, :, 1] - gap[:, :, 1]
                               * go[None, :, 0]).min(1).max())
        out.append((round(mat.area * d.pitch * part, 8), mat.steel, up, off))
    return tuple(out)


def deck(floor, field_, mats, f) -> list[Check]:
    """A panel on a steel deck: the height that keeps the fire below, and what
    its sheet and the bars in its ribs take."""
    from core import calc_slabs
    d, low = field_.deck, floor.z[field_.piece][0]
    try:
        have = hot.deck_height(d) + f.floor
    except Unfit as why:
        return [_open(THICK, str(why), "C.2.1.2")]
    want = hot.KEEPS[f.minutes]
    thick = compared(THICK, CODE + "Table C.1", have, want, used=want / have,
                     note=tr("{t} min", t=f.minutes))
    out = [thick] if f.parts or f.minutes == 30 else []
    if f.minutes == 30:                   # C.2.1.1.3
        if thick.result == PASS:
            out.append(Check(HOT, CODE + "C.2.1.1.3", PASS, unit="", note=tr(
                "thick enough to keep the fire below, it stands 30 min")))
        return out
    if thick.result == FAIL:              # A.2.2.1
        return [*out, _open(HOT, tr("it is too thin for the heat in it to be "
                                    "known (A.2.2.1)"), "Annex C")]
    if not field_.joists:
        return [*out, _open(HOT, tr("its ribs were not worked out"),
                            "Annex C")]
    if field_.hangs:
        return [*out, _open(HOT, tr("a slab on a deck past its last beam has "
                                    "no rule in a fire"), "Annex C")]
    worst = None
    for j in field_.joists:
        if float(j.x[-1] - j.x[0]) < .30:
            continue
        m = np.abs(calc_slabs.between_ends(j, j.m_fire)).max(0) \
            * field_.more / j.wide
        for k in np.flatnonzero(m >= .05 * m.max()):
            bars = _bars_at(field_, mats, j, k, low)
            try:
                takes = hot.deck_moment(d, f.minutes, bars)
            except Unfit as why:
                return [*out, _open(HOT, str(why), "Annex C")]
            used = float(m[k]) / max(takes, 1e-9)
            if worst is None or used > worst[0]:
                worst = used, float(m[k]), takes, sum(b[0] for b in bars)
    if worst is not None:
        used, asks, takes, steel_ = worst
        out.append(Check(
            HOT, CODE + "C.2.1.3", PASS if used <= 1.0005 else FAIL, takes,
            asks, True, "kNm", tr(
                "on a metre, each span on its two ends alone; {a} cm² of bars "
                "in each rib", a=_n(1e4 * steel_, 2)) + (
                    "" if used <= 1.0005 else "; " + tr(
                        "put more in its ribs")), used=min(used, 99.0)))
    return out
