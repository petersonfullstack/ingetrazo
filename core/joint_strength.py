# SPDX-License-Identifier: GPL-3.0-or-later
"""What a joint of structural steel takes, by NBR 8800:2024, section 6: bolts,
fillets, plates, the web and the flanges of a column under a beam that is fixed
to it, and column bases. Pure numbers — metres, kN, kNm, kN/m² —, which may be
arrays; each function names its clause."""
from __future__ import annotations

import math
import re

import numpy as np

from core.steel_strength import E, GA1, GA2, MPA, reduction

A1, A2 = GA1[0], GA2[0]
#: fy and fu of plates, by what is written on them (Annex A); of bolts and
#: threaded bars fu, and of electrodes fw.
PLATES = {"A36": (250, 400), "MR 250": (250, 400), "MR250": (250, 400),
          "AR 350": (350, 450), "AR350": (350, 450),
          "A588": (345, 480), "CG-26": (255, 410), "CF-26": (260, 400)}
#: Those of A572 by its grade (Table A.2).
A572 = {"42": (290, 415), "50": (345, 450), "55": (380, 485),
        "60": (415, 520), "65": (450, 550)}
BOLTS = {"A325": 830, "F1852": 830, "A490": 1040, "F2280": 1040, "A307": 415,
         "10.9": 1000, "8.8": 800, "4.6": 400, "A36": 400}
ELECTRODES = {"60": 415, "70": 485, "80": 550}
#: Between a base plate and its grout (6.7.2.2).
FRICTION = .45
#: The least a joint is made for, kN (6.1.5.2).
LEAST = 45.0


def _of(table: dict, words: str):
    words = str(words or "").upper()
    return next((v for k, v in table.items() if k.upper() in words), None)


def plate_steel(words: str) -> tuple | None:
    grade = re.search(r"A572\D*(42|50|55|60|65)?", str(words or "").upper())
    # With no grade said, the least of them.
    got = A572[grade[1] or "42"] if grade else _of(PLATES, words)
    return got and (got[0] * MPA, got[1] * MPA)


def bolt_steel(words: str) -> tuple | None:
    """``(fub, whether the threads may be in the plane of shear)``."""
    got = _of(BOLTS, words)
    return got and (got * MPA, not str(words).upper().rstrip().endswith("X"))


def electrode(words: str) -> float | None:
    got = _of(ELECTRODES, words)
    return got and got * MPA


# ---- bolts (6.3) ------------------------------------------------------------------------

def area(d: float) -> float:
    return math.pi * d * d / 4


def bolt_shear(d: float, fub: float, threads: bool = True,
               grip: float = 0.0, ga2: float = A2) -> float:
    """One plane of a bolt (6.3.3.2); a long grip takes 1 % off for each
    1.5 mm over five diameters (6.3.7)."""
    less = max(1 - .01 * max(grip - 5 * d, 0.0) / .0015, 0.0)
    return (.45 if threads else .56) * area(d) * fub / ga2 * less


def bolt_tension(d: float, fub: float, ga2: float = A2) -> float:
    """6.3.3.1."""
    return .75 * area(d) * fub / ga2


def bearing(clear: float, t: float, d: float, fu: float,
            ga2: float = A2) -> float:
    """The wall of a hole ``clear`` metres from the next one or from the edge
    (6.3.3.3 a), its deformation in service limited."""
    return min(1.2 * clear, 2.4 * d) * t * fu / ga2


def farthest(v, n, e: float, rows: int, apart: float, lines: int = 1,
             across: float = 0.0):
    """The most a bolt of a group takes: a shear ``v`` up a row at ``e`` from
    its middle and a pull ``n`` across it, elastic."""
    ys = (np.arange(rows) - (rows - 1) / 2) * apart
    xs = (np.arange(lines) - (lines - 1) / 2) * across
    polar = lines * float((ys ** 2).sum()) + rows * float((xs ** 2).sum())
    count = rows * lines
    turn = np.abs(v) * e
    if polar <= 0:                        # one alone takes no turn
        return np.hypot(np.abs(v) / count, np.abs(n) / count), turn
    up = np.abs(v) / count + turn * float(xs.max(initial=0.0)) / polar
    side = np.abs(n) / count + turn * float(ys.max(initial=0.0)) / polar
    return np.hypot(up, side), turn * 0.0


def pulled_too(frd: float, shear, takes: float):
    """What a bolt still takes pulled, with that shear on it (6.3.3.4)."""
    return frd * np.sqrt(np.maximum(1 - (np.asarray(shear, float) / takes)
                                    ** 2, 0.0))


def prying(pull, frd, t: float, d: float, hole: float, a: float,
           b: float, p: float, fu: float):
    """How much of a plate that bends under its bolts is used, with what it
    adds to them in it (6.3.5.4): the thickness it asks for over its own,
    squared. ``frd``: what each takes, less with shear on it. ``a``, ``b``: from the bolt to the edge and to what pulls."""
    a, reach = min(a, 1.25 * b), max(b - d / 2, 1e-6)
    pull = np.maximum(np.asarray(pull, float), 1e-9)
    beta = (a + d / 2) / reach * (frd / pull - 1)
    delta = max(1 - hole / p, 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        alpha = np.where(beta >= 1, 1.0, np.minimum(
            beta / np.maximum(1 - beta, 1e-9) / max(delta, 1e-9), 1.0))
    alpha = np.maximum(alpha, 0.0)
    asked = 4 * reach * pull * A1 / (p * fu * (1 + delta * alpha))
    return np.where(beta < 0, 99.0, asked / t ** 2)


# ---- welds (6.2) ---------------------------------------------------------------------------

def fillet(leg: float, fw: float, ga2: float = A2) -> float:
    """A metre of fillet, by its throat (Table 9)."""
    return .60 * leg * math.sqrt(.5) * fw / ga2


def long_fillet(leg: float, long: float) -> float:
    """What of its length counts when the stress along it is uneven (6.2.2.2
    d)."""
    if long > 300 * leg:
        return 180 * leg
    return long * min(max(1.2 - .002 * long / leg, .6), 1.0)


def lines(v, n, m, long: float, many: int = 2):
    """The most on a metre of ``many`` fillets along a plate, elastic: a shear
    along them, a pull across and a moment in their plane."""
    along = np.abs(v) / (many * long)
    across = np.abs(n) / (many * long) + 6 * np.abs(m) / (many * long ** 2)
    return np.hypot(along, across)


# ---- plates (6.5) ----------------------------------------------------------------------------

def plate_shear(gross: float, net: float, fy: float, fu: float) -> float:
    """6.5.5."""
    return min(.60 * fy * gross / A1, .60 * fu * net / A2)


def plate_pull(gross: float, net: float, fy: float, fu: float) -> float:
    """6.5.3, of a splice plate."""
    return min(fy * gross / A1, fu * min(net, .85 * gross) / A2)


def plate_press(width: float, t: float, long: float, fy: float) -> float:
    """6.5.4."""
    slim = long / (t / math.sqrt(12))
    if slim <= 25:
        return fy * width * t / A1
    chi = reduction(slim / math.pi * math.sqrt(fy / E))
    return chi * fy * width * t / A1


def block(gv: float, nv: float, nt: float, fy: float, fu: float,
          even: bool = True) -> float:
    """The piece the bolts would tear out (6.5.6): the gross and the net area
    in shear, and the net one in tension, of an ``even`` stress or not."""
    c = 1.0 if even else .5
    return min(.60 * fu * nv + c * fu * nt, .60 * fy * gv + c * fu * nt) / A2


# ---- bases (6.6.5 and 6.7) ----------------------------------------------------------------------

def on_concrete(fck: float, spread: float, gc: float = 1.4) -> float:
    """What the concrete takes under a plate (6.6.5): ``spread`` is
    √(A2/A1)."""
    return .85 * fck / gc * min(max(spread, 1.0), 2.0)


#: How much of the column the plate is held by, across and along: of an I
#: (6.7.2.1), of a round tube and of a rectangular one (NBR 16239, 8.2.1).
HELD = {"i": (.95, .80), "round_tube": (.80, .80), "rect_tube": (.95, .95)}


def base(n: float, m: float, *, d, bf, tw, lx, ly, a, a1, a2, count: int,
         inside: bool, fy: float, fub: float, crd: float, fck: float,
         gc: float = 1.4, shape: str = "i", bolt: float = 0.0) -> dict:
    """A column base of an I or H (6.7.2), or of a tube (NBR 16239, 8.2) with
    anchors of the diameter ``bolt``, under ``n``, pressed positive, and a
    moment about its strong axis: ``{"case", "used", "tp", "db", "ft",
    "vrd", "ok"}`` — how much of the concrete is used, the thickness and the
    diameter it asks for, what each anchor is pulled with and the shear that
    its friction takes. ``inside``: with the anchors between the flanges."""
    m = abs(m)
    fyd = fy / A1
    tube = shape != "i"
    mm = (lx - HELD[shape][0] * d) / 2
    nn = (ly - HELD[shape][1] * bf) / 2
    n0 = math.sqrt(d * bf) / 4
    most = min(.2 * fck / gc, 4000.0) * lx * ly
    out = {"used": 0.0, "tp": 0.0, "db": 0.0, "ft": 0.0, "vrd": 0.0,
           "ok": True}

    def reach(lc: float, lam: float | None) -> float:
        if lc >= mm:
            return max(mm, nn, *(() if lam is None or tube
                                 else (lam * n0,)))
        return max(math.sqrt(max(lc * (2 * mm - lc), 0.0)), nn)

    def rod(ft: float) -> float:
        return math.sqrt(4 * ft / (.75 * math.pi * fub / A2))

    def lifted(ft: float) -> float:
        """The plate over the anchors that are pulled."""
        if inside:
            l0 = min((.5 * count - 1) * a2 + 1.75 * (a2 - tw), d)
            return math.sqrt(count * ft * max(a2 - tw, 0.0) / (l0 * fyd))
        # Of a tube each anchor bends as much plate as is beside it.
        along = min(count * (bolt + mm - a1), ly) if tube else ly
        return math.sqrt(2 * count * ft * max(mm - a1, 0.0) / (max(
            along, 1e-6) * fyd))
    if n > 1e-6:                                                   # C1 to C3
        e = m / n
        x = 0.0 if tube else 4 * d * bf / (d + bf) ** 2 * n / (
            lx * ly * crd)
        lam = 1.0 if x >= 1 else min(2 * math.sqrt(x) / (
            1 + math.sqrt(1 - x)), 1.0)
        if e <= .5 * (lx - n / (crd * ly)) + 1e-9:
            lc = lx - 2 * e
            sigma = n / (lc * ly)
            out.update(case="C1" if e < 1e-6 else "C2", used=sigma / crd,
                       tp=reach(lc, lam) * math.sqrt(2 * sigma / fyd),
                       vrd=min(FRICTION * n / A2, most),
                       ok=x <= 1.0001 and sigma <= crd * 1.0001)
            return out
        half = lx / 2 + a
        root = half ** 2 - 2 * n * (e + a) / (crd * ly)
        # A tube is not let come as near to where it would turn over.
        out.update(case="C3", used=(2.25 if tube else 2) * n * (e + a) / (
            crd * ly) / half ** 2)
        if inside or root < 0 or out["used"] > 1.0005:
            out["ok"] = False
            return out
        lc = half - math.sqrt(root)
        ft = max(2 * (crd * lc * ly - n) / count, 0.0)
        out.update(ft=ft, db=rod(ft), tp=max(reach(
            lc, lam) * math.sqrt(2 * crd / fyd), lifted(ft)),
            vrd=min(FRICTION * crd * lc * ly / A2, most))
        return out
    n = -n                                                         # T1 to T3
    e = m / n if n > 1e-9 else math.inf
    if e <= a:
        ft = n / count + m / (a * count)
        out.update(case="T1" if m < 1e-6 else "T2", ft=ft, db=rod(ft),
                   tp=lifted(ft))
        return out
    half = lx / 2 + a
    pushed = 2 * max(m - n * a, 0.0) / (crd * ly)
    root = half ** 2 - pushed
    # Of a tube with e + a, as it is written.
    out.update(case="T3", used=(2.25 * (m + n * a) / (crd * ly) if tube
                                else pushed) / half ** 2)
    if inside or root < 0 or out["used"] > 1.0005:
        out["ok"] = False
        return out
    lc = half - math.sqrt(root)
    ft = 2 * (crd * lc * ly + n) / count
    out.update(ft=ft, db=rod(ft), tp=max(reach(
        lc, None) * math.sqrt(2 * crd / fyd), lifted(ft)),
        vrd=min(FRICTION * crd * lc * ly / A2, most))
    return out


def welded_washers(bolt: float, tp: float, ta: float, ft: float, count: int,
                   fy: float, fub: float, crd: float) -> float:
    """The shear the anchors take when their washers are welded to the plate
    (6.7.2.5)."""
    alpha = 1.45 * (tp + .5 * ta) / bolt * fub / fy * A1 / A2
    own = bolt_shear(bolt, fub)
    inner = (1 + alpha ** 2) * own ** 2 - (.533 * ft) ** 2
    if inner <= 0:
        return 0.0
    each = (math.sqrt(inner) - alpha * .533 * ft) / (1 + alpha ** 2)
    return count * min(max(each, 0.0), 5 * bolt ** 2 * crd)
