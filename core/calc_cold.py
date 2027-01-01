# SPDX-License-Identifier: GPL-3.0-or-later
"""The bars of steel bent from a sheet — purlins, girts, light trusses — held
against NBR 14762:2010 with the forces of the analysis: what
:mod:`core.calc_steel` asks of a stretch of a bar when its profile is a
:class:`core.cold_formed.Cold`."""
from __future__ import annotations

import math

import numpy as np

from core import cold_formed as cold
from core import steel_strength as steel
from core.calc_answer import MY, MZ, N, T, VY, VZ
from core.calc_checks import FAIL, PASS, UNVERIFIED, Check
from core.cold_formed import CODE
from core.i18n import tr
from core.steel_strength import MPA, Unfit
from core.units import localized


#: In what way it gives, said.
WAYS = {
    "global": lambda: tr("the bar buckles as a whole"),
    "local": lambda: tr("its plates buckle"),
    "dist": lambda: tr("the flange turns with its lip"),
    "roof": lambda: tr("held by the roof on its pulled flange (Annex F)")}


def _of(takes) -> str:
    def n(v) -> str:
        return localized(f"{v:.1f}") if v < math.inf else "—"
    return tr("λ0 = {s}; it buckles as a whole at {e}, its plates at {l}, its "
              "flanges with their lips at {d}; it governs: {w}",
              s=localized(f"{takes.slender:.2f}"), e=n(takes.critical),
              l=n(takes.local), d=n(takes.turning), w=WAYS[takes.way]())


def stretch(m, part, a, b, x, here, all_, found, first, last, tell) -> float:
    """A stretch of one profile between two points that hold it sideways: the
    greatest part of it that is used."""
    from core import calc_steel as of
    p, fy = part.profile, m.fy
    f = all_[:, here]
    free = of._between(m.weak, (a + b) / 2, first, last)
    pull = np.maximum(f[:, :, N].max(1), 0.0)
    press = np.maximum(-f[:, :, N].min(1), 0.0)
    beta = m.beta((a + b) / 2)
    lx, ax, bx = of._bay(m.strong, (a + b) / 2, first, last, beta[0])
    ly, ay, by = of._bay(m.weak, (a + b) / 2, first, last, beta[1])
    # A free tip turns as it goes sideways: twice as long both ways.
    lz = (by - ay if by - ay > 0 else free[1] - free[0]) * (
        1 if free[2] else 2)

    def at(k) -> str:
        return found[k].id

    def share(name, clause, used, how) -> None:
        tell(Check(name, CODE + clause, PASS if used <= 1.0005 else FAIL,
                   used, 1.0, False, "", used=min(used, 99.0), how=how))

    def ratio(name, clause, asked, takes, unit, how="", note="") -> None:
        used = asked / takes if takes > 0 else math.inf
        tell(Check(name, CODE + clause, PASS if used <= 1.0005 else FAIL,
                   takes, asked, True, unit, note, used=min(used, 99.0),
                   how=how))
    bends = max(np.abs(f[:, :, MY]).max(), np.abs(f[:, :, MZ]).max()) > .05
    wide = max(cold.widths(p, bends and press.max() <= .05),
               key=lambda r: r[0] / r[1])
    tell(Check("Width of a plate over its thickness", CODE + "Table 4",
               PASS if wide[0] <= wide[1] + 1e-6 else FAIL, wide[0], wide[1],
               False, "", used=wide[0] / wide[1]))
    # Pulled (9.6).
    nt = steel.tension(p, fy, cold.BENT)
    k = int(pull.argmax())
    if pull[k] > .05:
        ratio("Pulled", "9.6.2", pull[k], nt, "kN", tr(
            "{c}: Nt,Sd = {n}; A·fy/γ = {a} cm² × {fy} MPa / {g} = {r}",
            c=at(k), n=of._kn(pull[k]), a=localized(f"{p.a * 1e4:.2f}"),
            fy=f"{fy / MPA:.0f}", g=localized(f"{cold.BENT:.2f}"),
            r=of._kn(nt)), tr("its net section is of its connections"))
    slim = max(lx / p.rx, ly / (p.least_r if p.shape == "cold_z" else p.ry))

    def slender(clause, most) -> None:
        tell(Check("Slenderness", CODE + clause, PASS if slim <= most
                   else FAIL, slim, most, False, "n", used=slim / most,
                   how=tr("L/r: {x} / {rx} cm and {y} / {ry} cm", x=of._m(lx),
                          y=of._m(ly), rx=localized(f"{p.rx * 100:.2f}"),
                          ry=localized(f"{p.ry * 100:.2f}"))))
    if pull[k] > .05 and press.max() < .05:
        slender("9.6.3", steel.PULLED)
    # Pressed (Annex C).
    nc = math.inf
    if press.max() > .05:
        c = cold.compression(p, fy, lx, ly, lz)
        nc = c.rd
        k = int(press.argmax())
        ratio("Pressed", "C.3", press[k], nc, "kN", tr(
            "{c}: Nc,Sd = {n}; Lx {lx}, Ly {ly}; ", c=at(k), n=of._kn(
                press[k]), lx=of._m(lx), ly=of._m(ly)) + _of(c))
        if m.kind != "beam" or press[k] / nc > .10:
            slender("9.7.4", steel.PRESSED)
    # Bent, with what the axial force adds (Annex C of NBR 8800).
    up, down = np.maximum(f[:, :, MY].max(1), 0), np.maximum(
        -f[:, :, MY].min(1), 0)
    my = np.abs(f[:, :, MZ]).max(1)
    grows = of.second(m, x, all_, press, MY, VZ, ax, bx, lx, steel.E * p.ix)
    up, down = up * grows, down * grows
    my = my * of.second(m, x, all_, press, MZ, VY, ay, by, ly, steel.E
                        * p.iy)
    mx, used_x, said = _strong(m, p, fy, free, lz, all_, up, down)
    k = int(used_x.argmax())
    if mx[k] > .05:
        takes, note = said[k]
        if takes is None:
            tell(Check("Bent, strong axis", CODE + "C.4", UNVERIFIED, unit="",
                       note=note))
            return 1.0
        ratio("Bent, strong axis", "F.1" if takes.way == "roof" else "C.4",
              mx[k], takes.rd, "kNm", tr(
                  "{c}: MSd = {m}; Lb = {l}; ", c=at(k), m=of._knm(mx[k]),
                  l=of._m(free[1] - free[0])) + _of(takes), note)
    k, used_y = int(my.argmax()), np.zeros(len(my))
    if my[k] > .05:
        side = min((cold.moment(p, fy, w, ly, lz) for w in ("y+", "y-")),
                   key=lambda t: t.rd)
        used_y = my / side.rd
        ratio("Bent, weak axis", "C.4", my[k], side.rd, "kNm", tr(
            "{c}: MSd = {m}; ", c=at(k), m=of._knm(my[k])) + _of(side))
    # Together (9.9).
    axial = np.maximum(pull / nt, press / nc)
    whole = axial + used_x + used_y
    k = int(whole.argmax())
    if sum(v.max() > .005 for v in (axial, used_x, used_y)) > 1:
        share("Axial force and bending", "9.9", float(whole[k]), tr(
            "{c}: N/NRd = {n}; Mx/MRd = {x}; My/MRd = {y}", c=at(k),
            n=localized(f"{axial[k]:.3f}"), x=localized(f"{used_x[k]:.3f}"),
            y=localized(f"{used_y[k]:.3f}")))
    plain = np.maximum(pull, press) / p.a + np.abs(f[:, :, MY]).max(
        1) / p.wx + my / p.wy
    return max(float(whole[k]), _sheared(
        p, fy, f, at, ratio, share, tell, (whole, plain),
        lambda: of.twist_at(m, x, all_, a, b)))


def spans_of(m) -> list:
    """Its spans, ``(from, to, held at both)``, cut where it goes on over a
    bar that carries it."""
    out = []
    for a, b, both in m.of.spans:
        cuts = [a, *(w for w in m.rests if a + .05 < w < b - .05), b]
        out += [(p, q, both) for p, q in zip(cuts, cuts[1:])]
    return out


def _lifted(m, x, moments, at: float) -> tuple | None:
    """Between what points of its span the wind lifts the bar, when it does at
    the place ``at``: where its bottom is pressed from one point of no moment
    to the next, the middle of the span between them (F.4); None elsewhere, as
    in a cantilever and beside a support."""
    span = next((s for s in spans_of(m) if s[0] - 1e-6 <= at <= s[1] + 1e-6),
                None)
    if span is None or not span[2]:
        return None
    here = np.flatnonzero((x >= span[0] - 1e-6) & (x <= span[1] + 1e-6))
    k = int(np.abs(x[here] - (span[0] + span[1]) / 2).argmin())
    low = moments[here] < 0
    if not low[k]:
        return None
    first, last = k, k
    while first > 0 and low[first - 1]:
        first -= 1
    while last < len(here) - 1 and low[last + 1]:
        last += 1
    # Pressed up to a support that goes on bending it, it is the spans beside
    # it that do it.
    most = -moments[here].min()
    if first == 0 and moments[here[0]] < -.02 * most or last == len(
            here) - 1 and moments[here[-1]] < -.02 * most:
        return None
    a, b = float(x[here[first]]), float(x[here[last]])
    return (a, b) if a <= at <= b else None


def _strong(m, p, fy, free, lz, all_, up, down, rule=cold.moment) -> tuple:
    """Bent about its strong axis, by combination: the moment that uses the
    most of it, how much, and what it was held against with what there is to
    say of it. ``up`` and ``down`` press its top and its bottom; ``rule`` is
    what says how much it takes."""
    from core import calc_steel as of
    a, b, both = free
    here = of._within(m, a, b)
    along, whole = m.of.x.astype(float), all_[:, :, MY]
    x, all_ = along[here], all_[:, here]
    long = b - a
    spans = [q - r for r, q, _both in spans_of(m)]
    mid = of._sampled(x, all_[:, :, MY], [a + long / 4, a + long / 2,
                                          b - long / 4])
    most = np.abs(all_[:, :, MY]).max(1)
    v = all_[:, :, VZ]
    pushed = np.ptp(v, 1) > .05 * np.abs(v).max(1) + .1
    slab = m.fixed and any(q - 1e-6 <= a + .05 and r >= b - .05
                           for q, r in m.slab)
    mx, used, said = np.zeros(len(up)), np.zeros(len(up)), []
    known: dict = {}
    for k in range(len(up)):
        # A free tip: twice as long, and no relief of its moments.
        cb = steel.uneven(most[k], *mid[k]) if both else 1.0
        if pushed[k]:
            cb *= steel.ON_TOP
        best = None
        for sign, moment in (("x+", up[k]), ("x-", down[k])):
            if moment <= .05:
                continue
            # The roof, or the slab, holds the top flange; the wind that
            # lifts it presses the other one.
            held = (slab or m.tiled) and sign == "x+"
            lifted = m.tiled and sign == "x-" and _lifted(
                m, along, whole[k], float(x[all_[k, :, MY].argmin()])
                ) is not None
            key = sign, held, lifted, round(float(cb), 2)
            if key not in known:
                factor, note = None, ""
                if lifted:
                    try:
                        factor = cold.roof_factor(p, spans, fy)
                        if len(spans) > 1:
                            note = tr("over its supports the purlin is lapped "
                                      "1.5 times its height to each side "
                                      "(F.1 f)")
                    except Unfit as why:  # as one the roof does not help
                        note = str(why)
                known[key] = rule(
                    p, fy, sign, 0.0 if held else long * (1 if both else 2),
                    0.0 if held else lz, key[3], factor), note
            takes, note = known[key]
            if best is None or moment / takes.rd > best[1]:
                best = moment, moment / takes.rd, (takes, note)
        if best is None:
            said.append((None, ""))
            continue
        mx[k], used[k] = best[:2]
        said.append(best[2])
    if not m.tiled and m.kind != "column":
        say = of._holds(m, a, b)
        said = [(t, note or say) for t, note in said]
    return mx, used, said


def _sheared(p, fy, f, at, ratio, share, tell, others, twist) -> float:
    """The shear, alone and with the moment beside it (9.8.3, 9.8.4), and the
    torsion with the ``others``, which the code of these profiles leaves to
    the theory of elasticity, as that of the rest has it."""
    from core import calc_steel as of
    top = 0.0
    vz, vy = np.abs(f[:, :, VZ]), np.abs(f[:, :, VY])
    for name, v, takes in (("Shear", vz, cold.shear(p, fy)), (
            "Shear along the flanges", vy, cold.shear(p, fy, True))):
        k = int(v.max(1).argmax())
        worst = float(v[k].max())
        top = max(top, worst / takes)
        if worst > .05:
            ratio(name, "9.8.3", worst, takes, "kN", tr(
                "{c}: VSd = {v}; VRd = {r}", c=at(k), v=of._kn(worst),
                r=of._kn(takes)))
    both = np.zeros(vz.shape)
    for sign, moment in (("x+", f[:, :, MY]), ("x-", -f[:, :, MY])):
        if moment.max() <= .05:
            continue
        takes = cold.moment(p, fy, sign).rd
        both = np.maximum(both, (np.maximum(moment, 0) / takes) ** 2)
    both = np.sqrt(both + (vz / cold.shear(p, fy)) ** 2)
    k = int(both.max(1).argmax())
    if vz.max() > .05 and np.abs(f[:, :, MY]).max() > .05:
        share("Bending and shear", "9.8.4", float(both.max()), at(k))
    top = max(top, float(both.max()))
    t = np.abs(f[:, :, T]).max(1)
    if t.max() * p.tw / p.j > of.NO_TWIST * .60 * fy / cold.BENT:
        used, how = of.turned(p, fy / cold.BENT, others, vz.max(1)
                              / cold.shear(p, fy), twist(), t, at)
        tell(Check("Torsion", "NBR 8800, 5.5.2.3", PASS if used <= 1.0005
                   else FAIL, used, 1.0, False, "", "" if used <= 1 else tr(
                       "take what comes to it to its middle, or give it a "
                       "tube"), used=min(used, 99.0), how=how))
        top = max(top, used)
    return top


def softer(p, moments) -> float:
    """Ief/Ig by the moments of service (C.5)."""
    return min(cold.softer(p, sign, float(np.max(m, initial=0.0)))
               for sign, m in (("x+", moments), ("x-", -moments)))


def joint_force(p, fy: float, long: float, n, m) -> np.ndarray:
    """The axial force the joint of a bar is made for, by combination: of one
    that is pulled or pressed more than it is bent, by the moments ``m`` all
    along it, no less than half of what it takes the way that rules it
    (10.1 a)."""
    n = np.asarray(n, float)
    takes = {1: steel.tension(p, fy, cold.BENT), -1: cold.compression(
        p, fy, long, long, long).rd}
    used = {1: float(n.max(initial=0)) / takes[1],
            -1: float((-n).max(initial=0)) / takes[-1]}
    bends = float(np.abs(m).max(initial=0)) / (p.wx * fy / cold.BENT)
    way = max(used, key=used.get)
    if used[way] <= bends or used[way] < 1e-4:
        return n
    out = n.copy()
    k = int((way * n).argmax())
    out[k] = way * max(way * n[k], .5 * takes[way])
    return out


def crushed(m, p, force, bearing, near, tell) -> None:
    """The web under what stands on the bar (Annex D)."""
    from core import calc_steel as of
    try:
        takes = cold.crushed(p, m.fy, bearing, near <= 1.5 * p.web)
    except Unfit as why:
        tell(Check("Web crushed by a force on it", CODE + "D.2", UNVERIFIED,
                   unit="", note=str(why)))
        return
    used = force / takes
    tell(Check("Web crushed by a force on it", CODE + "D.2", PASS if used
               <= 1.0005 else FAIL, takes, force, True, "kN", "" if used
               <= 1.0005 else tr("give it stiffeners there, on both sides of "
                                 "the web"), used=min(used, 99.0), how=tr(
                   "FSd = {f} over {l}; FRd = {r}", f=of._kn(force),
                   l=of._m(bearing), r=of._kn(takes))))
