# SPDX-License-Identifier: GPL-3.0-or-later
"""The report of the calculation of a piece: its data, the combination that
rules, each formula of NBR 6118 with its numbers and its clause, and how it
ended. As HTML of the few tags a text of Qt draws, which is also printed."""
from __future__ import annotations

from html import escape

import numpy as np

from core import (calc_criteria, calc_fire, calc_footings, calc_lifts,
                  calc_steel)
from core import concrete_strength as cs
from core import nbr6118 as code
from core.calc_checks import (FAIL, FORCE, PASS, RESULTS, UNVERIFIED, code_of)
from core.i18n import tr
from core.units import localized

#: The ink of each result.
INK = {PASS: "#2e7d4f", FAIL: "#c0392b", FORCE: "#a86a00",
       UNVERIFIED: "#6b7480"}
STYLE = ("<style>h2 {font-size: 15pt; margin: 0 0 2px 0;} "
         "h3 {font-size: 11.5pt; margin: 14px 0 4px 0;} "
         "td, th {padding: 3px 10px 3px 0;} th {text-align: left;} "
         "p {margin: 3px 0;}</style>")


def num(value: float, places: int = 2) -> str:
    text = f"{value:.{places}f}"
    return localized(text if float(text) else f"{0:.{places}f}")


def clause_text(clause: str) -> str:
    """A clause in the user's language."""
    return clause.replace("Table", tr("Table")).replace("Annex", tr("Annex"))


def _p(text: str) -> str:
    return f"<p>{text}</p>"


def _table(rows, head=()) -> str:
    out = ["<table>"]
    if head:
        out.append("<tr>" + "".join(f"<th>{escape(h)}</th>" for h in head)
                   + "</tr>")
    for row in rows:
        out.append("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>")
    return "".join(out) + "</table>"


def _formula(name: str, clause: str, formula: str, numbers: str,
             result: str) -> tuple:
    return (escape(name), f"{formula} = {numbers} = <b>{result}</b>",
            f"NBR 6118, {clause}" if clause else "")


def _checks(checks) -> str:
    checks, rows = list(checks), []
    for c in checks:
        used = "" if c.used is None else f"{min(c.used, 9.99) * 100:.0f} %"
        rows.append((
            f'<span style="color: {INK[c.result]}"><b>'
            f"{escape(tr(RESULTS[c.result]))}</b></span>", escape(c.title()),
            escape(c.shown(c.value)), escape(c.limit_text()), used, escape(
                clause_text(c.clause)), "<br>".join(filter(None, (
                    escape(c.note), c.how and f"<i>{escape(c.how)}</i>")))))
    return _table(rows, (tr("Result"), tr("Verified"), tr("Value"), tr(
        "Limit"), tr("Used"), code_of(checks), tr("Note")))


def _materials(c: code.Concrete, cover: float, exposure: int | None) -> str:
    rows = [(tr("Concrete"), f"C{c.grade}: fcd = {c.grade} / "
             f"{num(c.gamma)} = {num(c.fcd / 1000)} MPa; fctm = 0,3·fck^2/3 = "
             f"{num(c.fctm / 1000)} MPa; Ecs = {num(c.ecs / 1e6, 1)} GPa",
             "8.2.5, 8.2.8, 12.3.3"),
            (tr("Steel"), "CA-50: fyd = 500 / 1,15 = 434,8 MPa", "12.3.3"),
            (tr("Cover"), f"{num(cover * 100, 1)} cm" + (
                "" if exposure is None else f" ({tr('class')} "
                f"{('I', 'II', 'III', 'IV')[exposure - 1]})"), tr("Table")
             + " 7.2")]
    return _table(rows)


def _foot(checks, more=()) -> str:
    burnt = any(c.name in calc_fire.NAMES for c in checks)
    return "<h3>" + tr("What is not in it") + "</h3>" + "".join(
        _p(escape(t)) for t in more) + _p(" ".join((
            *(() if burnt else (tr("Fire is not verified."),)),
            tr("An engineer checks this report and signs it."))))


def body(html: str) -> str:
    """What is within a page, to go in another."""
    return html.split("<body>", 1)[-1].rsplit("</body>", 1)[0]


def of(whole, g) -> str:
    """The report of a group of pieces, whatever it is."""
    from core import calc_slab_bars
    found = whole.look(g)
    raft = getattr(g.of, "kind", "") == "raft" and not g.why
    if found.verdict is not None and (g.kind == "slabs" or raft):
        floor = g.of.floor if raft else g.of
        return slab(g.name, floor, found.verdict, calc_slab_bars.sheets_in(
            floor, whole.sets))
    if g.kind == "steel" and found.verdict is not None:
        return steel(found.verdict, whole.storeys.get(g.storey, ""))
    if g.kind not in ("beams", "columns", "slabs") and g.of is not None \
            and not raft:
        return piece(g.name, g.of, found.verdict)
    if g.kind == "beams" and found.verdict is not None:
        return beam(found.verdict, whole.storeys.get(g.storey, ""))
    if found.lifts:
        return column(g.name, found.lifts, whole.storeys)
    why = g.why or (found.all[0].note if found.all else "")
    return page(f"<h2>{escape(g.name)}</h2>{_p(escape(why))}")


def page(body: str) -> str:
    return f"<html><head>{STYLE}</head><body>{body}</body></html>"


# ---- beams -----------------------------------------------------------------------------------

def beam(verdict, storey: str = "") -> str:
    """The report of a line of beams."""
    run, want = verdict.run, verdict.asked
    c, fy = run.concrete, code.fyd("CA-50")
    sizes = sorted({(round(float(b), 3), round(float(h), 3))
                    for b, h in zip(run.width, run.height)})
    out = [f"<h2>{escape(run.name)} — {escape(storey)}</h2>", _p(
        " · ".join(f"{num(b * 100, 0)} × {num(h * 100, 0)} cm"
                   for b, h in sizes)), _materials(c, run.cover,
                                                   run.exposure)]
    out += [_p(escape(n)) for n in run.notes]
    how = run.how
    model = tr("model II, struts at {a}°", a=num(how["angle"], 0)) \
        if how["model"] == 2 else tr("model I, struts at 45°")
    for i, span in enumerate(run.spans):
        name = tr("Span {n}", n=i + 1)
        left, right = (h.name if h else tr("free end")
                       for h in (span.left, span.right))
        out.append(f"<h3>{name}: {escape(left)} – {escape(right)}, "
                   f"{num(span.b - span.a)} m</h3>")
        here = np.flatnonzero((run.x >= span.low - 1e-9)
                              & (run.x <= span.high + 1e-9))
        rows = []
        for low, title in ((True, tr("Bottom steel")), (False, tr(
                "Top steel"))):
            m = run.m[:, here] if low else -run.m[:, here]
            k, j = np.unravel_index(m.argmax(), m.shape)
            if m[k, j] <= .05:
                continue
            rows += _bending(run, want, here[j], k, low, float(m[k, j]),
                             title, fy)
        rows += _shear(run, want, here, i, model)
        out.append(_table(rows))
        s = next((s for s in verdict.sags if s["span"] == i), None)
        if s:
            out.append(_p(tr(
                "Sag: {now} cm at once, {whole} cm in time; the most is "
                "{limit} cm (Table 13.3)", now=num(s["now"] * 100),
                whole=num(s["whole"] * 100), limit=num(s["limit"] * 100))
                + (" · " + tr("camber of {c} cm", c=num(
                    s["camber"] * 100, 1)) if s["camber"] else "")))
    out += ["<h3>" + tr("What was verified") + "</h3>", _checks(
        sorted(verdict.checks, key=lambda c: (list(RESULTS).index(c.result),
                                              -(c.used or 0)))), _foot(
        verdict.checks)]
    return page("".join(out))


def _bending(run, want, j: int, k: int, low: bool, m: float, title: str,
             fy: float) -> list:
    c = run.concrete
    d = float((want.d_low if low else want.d_high)[j])
    other = float(run.height[j] - (want.d_high if low else want.d_low)[j])
    from core.calc_beams import axis_most
    limit = float(axis_most(run)[j])
    b = float(run.width[j])
    wide, thick = (run.above if low else run.under)
    n = float(run.n[k, j])
    a, p, x = (float(v) for v in cs.flexure(
        c, fy, m, b, d, d2=other, most=limit, flange=(float(wide[j]), float(thick[j])),
        n=n if abs(n) > .5 else 0.0, arm=d - float(run.height[j]) / 2))
    where = tr("at {x} m, {combination}", x=num(float(run.x[j])),
               combination=run.names[k])
    flange = float(wide[j]) > b + 1e-6 and float(thick[j]) > 0
    rows = [(f"<b>{escape(title)}</b>", f"Md = {num(m, 1)} kNm {escape(where)}"
             + (f"; Nd = {num(n, 1)} kN" if abs(n) > .5 else ""), "")]
    width = float(wide[j]) if flange else b
    if flange:
        rows.append(_formula(tr("Flange"), "14.6.2.2", "bf", (
            f"{num(b * 100, 0)} + {num((width - b) * 100, 0)}"),
            f"{num(width * 100, 0)} cm; hf = {num(float(thick[j]) * 100, 0)}"
            " cm"))
    deep = x * d
    rows.append(_formula(
        tr("Neutral axis"), "17.2.2, 14.6.4.3",
        "x = 1,25·d·(1 − √(1 − 2·Md / (0,85·ηc·fcd·b·d²)))",
        f"b = {num(width * 100, 0)} cm, d = {num(d * 100, 1)} cm",
        f"{num(deep * 100, 1)} cm; x/d = {num(x)} ≤ {num(limit)}"))
    if p > 1e-7:
        rows.append(_formula(
            tr("Pressed steel"), "17.2.2", "A's = M2d / (σ'sd·(d − d'))",
            tr("for what passes the most of x/d"), f"{num(p * 1e4)} cm²"))
        rows.append(_formula(
            tr("Pulled steel"), "17.2.2",
            "As = M1d / (fyd·(d − 0,4x)) + M2d / (fyd·(d − d'))",
            f"fyd = {num(fy / 1e4, 1)} kN/cm²", f"{num(a * 1e4)} cm²"))
    else:
        rows.append(_formula(
            tr("Pulled steel"), "17.2.2", "As = Md / (fyd·(d − 0,4x))",
            f"{num(m * 100, 0)} / ({num(fy / 1e4, 1)}·({num(d * 100, 1)} − "
            f"0,4·{num(deep * 100, 1)}))", f"{num(a * 1e4)} cm²"))
    least = float((want.least_low if low else want.least_high)[j])
    rows.append(_formula(
        tr("Least steel"), "17.3.5.2.1", "As,mín",
        f"ρmín·b·h, b = {num(b * 100, 0)} cm", f"{num(least * 1e4)} cm²"))
    return rows


def _shear(run, want, here, i: int, model: str) -> list:
    from core.calc_beams import shear_of
    c = run.concrete
    v = np.abs(run.v[:, here])
    k, j = np.unravel_index(v.argmax(), v.shape)
    d = float(np.minimum(want.d_low, want.d_high)[here].min())
    b = float(run.width[here[j]])
    s = shear_of(run, d, b)
    most = float(v[k, j])
    held = "CA-60"
    need = float(want.hoops[here].max())
    rows = [(f"<b>{escape(tr('Shear'))}</b>", f"Vd = {num(most, 1)} kN "
             + escape(tr("at {x} m, {combination}", x=num(float(
                 run.x[here[j]])), combination=run.names[k])) + f"; {model}",
             "")]
    rows.append(_formula(
        tr("Pressed struts"), "17.4.2.2", "VRd2 = 0,27·αv2·fcd·b·d"
        if not s.second else "VRd2 = 0,54·αv2·fcd·b·d·sen²θ·cotg θ",
        f"αv2 = 1 − {c.grade}/250", f"{num(s.strut, 1)} kN"))
    rows.append(_formula(
        tr("What the concrete takes"), "17.4.2.2",
        "Vc" if s.second else "Vc = 0,6·fctd·b·d",
        f"0,6·{num(c.fctd / 1e4, 3)}·{num(b * 100, 0)}·{num(d * 100, 1)}",
        f"{num(float(s.concrete_takes(most)), 1)} kN"))
    t = float(np.abs(run.t[:, here]).max())
    if want.leg[here].max() > 0:
        rows.append((escape(tr("Torsion")), f"Td = {num(t, 1)} kNm; A90/s = "
                     f"Td·tg θ / (2·Ae·fywd) = <b>"
                     f"{num(float(want.leg[here].max()) * 1e4)} cm²/m</b> "
                     + escape(tr("in each leg")), "NBR 6118, 17.5.1.6"))
    rows.append(_formula(
        tr("Stirrups"), "17.4.2.2",
        "Asw/s = (Vd − Vc) / (0,9·d·fywd)" + (
            "·tg θ" if s.second else ""),
        tr("the shear near the columns taken d/2 from their face")
        if run.how["near"] else "…",
        f"{num(max(need, 0) * 1e4)} cm²/m"))
    rows.append(_formula(
        tr("Least stirrups"), "17.4.1.1.1", "Asw,mín/s = 0,2·fctm/fywk·b",
        f"b = {num(b * 100, 0)} cm, {held}",
        f"{num(float(want.least_hoops[here].max()) * 1e4)} cm²/m"))
    rows.append(_formula(
        tr("The diagram goes along"), "17.4.2.2 c",
        "al = d·Vd / (2·(Vd − Vc)) ≤ d", "…",
        f"{num(want.shift[i] * 100, 0)} cm"))
    return rows


# ---- columns ----------------------------------------------------------------------------------

def column(name: str, rows, storeys: dict) -> str:
    """The report of a stack of columns: ``rows`` of ``(lift, bars or None,
    checks)`` from the foot up."""
    out = [f"<h2>{escape(name)}</h2>"]
    if rows:
        out.append(_materials(rows[0][0].concrete, rows[0][0].cover, None))
    for lift, got, checks in rows:
        w, h = lift.size
        size = f"ø {num(w * 100, 0)}" if lift.member.round else \
            f"{num(w * 100, 0)} × {num(h * 100, 0)}"
        out.append(f"<h3>{escape(storeys.get(lift.storey, ''))}: {size} cm"
                   "</h3>")
        out += [_p(escape(n)) for n in lift.notes]
        _all, told = calc_lifts.points(lift)
        k = int(lift.n.argmax())
        nd = float(lift.n[k])
        ratio = nd / (lift.area * lift.concrete.fcd)
        lines = [(f"<b>{escape(tr('Most N'))}</b>", f"Nd = {num(nd, 1)} kN "
                  f"({escape(lift.names[k])}); ν = Nd / (Ac·fcd) = "
                  f"{num(ratio)}", "NBR 6118, 15.8.3.3.2")]
        for t in told:
            b, side = lift.buckling[t.way], lift.size[t.way]
            words = tr("Across its width") if t.way == 0 else tr(
                "Along its depth")
            root = "4" if lift.member.round else "3,46"
            lines.append((f"<b>{escape(words)}</b>", (
                f"λ = {root}·ℓe/h = {root}·{num(b.length)}/{num(side)} = "
                f"<b>{num(t.slender, 1)}</b>; αb = {num(t.alpha)}; λ1 = "
                f"{num(t.from_, 1)}"), "NBR 6118, 15.6, 15.8.2"))
            lines.append(_formula(
                tr("Least moment"), "11.3.3.4.3", "M1d,mín = Nd·(0,015 + "
                "0,03·h)", f"{num(nd, 1)}·(0,015 + 0,03·{num(side)})",
                f"{num(t.least, 1)} kNm"))
            second = b.slender > t.from_
            if second and lift.by == "curvature" or lift.member.round:
                r = cs.curvature(nd, side, lift.area, lift.concrete)
                lines.append(_formula(
                    tr("Second order"), "15.8.3.3.2",
                    "Md,tot = αb·M1d,A + Nd·ℓe²/10·1/r",
                    f"1/r = {num(r, 5)} m⁻¹; M1d,A = {num(abs(t.first), 1)}",
                    f"{num(t.whole, 1)} kNm"))
            elif second:
                lines.append(_formula(
                    tr("Second order"), "15.8.3.3.3",
                    "Md,tot = αb·M1d,A / (1 − λ²/(120·κ/ν))",
                    f"M1d,A = {num(abs(t.first), 1)}",
                    f"{num(t.whole, 1)} kNm"))
            else:
                lines.append((escape(tr("Second order")), escape(tr(
                    "λ is under λ1: it may be left out")),
                    "NBR 6118, 15.8.2"))
        out.append(_table(lines))
        if got is not None:
            area = float(got[0][:, 2].sum())
            out.append(_p(tr(
                "{n} bars, {area} cm², {ratio} % of the section; stirrups "
                "ø {t} every {s} cm", n=len(got[0]), area=num(area * 1e4),
                ratio=num(area / lift.area * 100), t=num(
                    got[2][1] * 1000, 1), s=num(got[2][2] * 100, 0))))
        out.append(_checks(checks))
    out.append(_foot([c for _l, _g, checks in rows for c in checks]))
    return page("".join(out))


# ---- slabs -------------------------------------------------------------------------------------

def slab(name: str, floor, verdict, sheets=()) -> str:
    """The report of the slabs of a storey, or of a raft: each panel with
    what bends it the most and the steel it asks for."""
    first = floor.fields[0]
    out = [f"<h2>{escape(name)}</h2>", _materials(
        first.concrete, first.cover[0], floor.exposure)]
    rows = verdict.rows if isinstance(verdict.rows, dict) else {
        f.name: verdict.rows for f in floor.fields}
    for f in floor.fields:
        spans = f"{num(f.spans[0])} × {num(f.spans[1])} m"
        kind = tr("joists") if f.joists else tr("a plate")
        out.append(f"<h3>{escape(f.name)}: {num(f.h * 100, 0)} cm, {spans}, "
                   f"{escape(kind)}</h3>")
        if f.m is not None and not f.why:
            out.append(_table(_plate(f)))
        mine = [s for s in sheets if f.name in s.panel.split(" | ")]
        if mine:
            out.append(_p(escape(tr("Bars")) + ": " + "; ".join(dict.fromkeys(
                f"ø {num(s.d * 1000, 1)} c/ {num(s.apart * 100, 1)} "
                + escape(tr("below") if s.face == "low" else tr("on top"))
                for s in mine))))
        out.append(_checks(sorted(rows.get(f.name, ()), key=_order)))
    out.append(_foot([c for some in rows.values() for c in some]))
    return page("".join(out))


def _order(c) -> tuple:
    return list(RESULTS).index(c.result), -(c.used or 0)


def _plate(f) -> list:
    from core.calc_slabs import least_of
    rows, c, fy = [], f.concrete, code.fyd("CA-50")
    for axis, way in enumerate(("x", "y")):
        for top, title in ((False, tr("Bottom steel")), (True, tr(
                "Top steel"))):
            m = (-1 if top else 1) * f.m[axis] + np.abs(f.m[2])
            m = np.where(f.inner, m, 0.0)
            k, j = np.unravel_index(m.argmax(), m.shape)
            most = float(m[k, j])
            if most <= .05:
                continue
            d = f.h - f.cover[top] - .005 - .010 * axis
            a, _p2, x = (float(v) for v in cs.flexure(c, fy, most, 1.0, d))
            rows.append(_formula(
                f"{title}, {way}", "17.2.2",
                "As = Md / (fyd·(d − 0,4x))",
                f"Md = m{way} + |mxy| = {num(most, 1)} kNm/m ("
                f"{escape(f.names[k]) if f.names else ''}); d = "
                f"{num(d * 100, 1)} cm; x/d = {num(x)}",
                f"{num(a * 1e4)} cm²/m"))
    if not f.system:
        rows.append(_formula(
            tr("Least steel"), tr("Table") + " 19.1", "As,mín = ρmín·h",
            f"{num(code.least_ratio(c) * 100, 3)} %·{num(f.h * 100, 0)} cm",
            f"{num(least_of(f)['top'] * 1e4)} cm²/m"))
    return rows


# ---- foundations, walls and stairs -----------------------------------------------------------

def piece(name: str, of, verdict) -> str:
    """The report of a foundation, a concrete wall or a stair: what it is,
    what comes on it, and each check with its numbers."""
    kind = getattr(of, "kind", "wall")
    c = of.concrete
    out = [f"<h2>{escape(name)}</h2>", _materials(c, of.cover, None)]
    rows = []
    if kind == "wall":
        rows = _wall(of)
    elif kind == "stair":
        rows = _stair(of)
    elif kind == "strip":
        n = of.rare[:, :, 0]
        rows = [(tr("Strip"), f"{num(of.width)} × {num(of.h)} m"), (
            tr("The most it takes, on a metre"), f"N = {num(n.max(), 1)} "
            f"kN/m; M = {num(np.abs(of.rare[:, :, 1]).max(), 1)} kNm/m; H = "
            f"{num(np.abs(of.rare[:, :, 2]).max(), 1)} kN/m"), (
                tr("Its own weight and the earth over it"),
                f"{num(of.weight, 1)} kN/m")]
    else:
        x0, y0, x1, y1 = of.plan.bounds
        rows = [(tr("In plan"), f"{num(x1 - x0)} × {num(y1 - y0)} m; A = "
                 f"{num(of.plan.area)} m²; h = {num(of.h * 100, 0)} cm")]
        for p in of.posts:
            k = int(p.rare[:, 2].argmax())
            f = p.rare[k]
            rows.append((escape(p.name), f"N = {num(f[2], 1)} kN; Mx = "
                         f"{num(f[3], 1)}, My = {num(f[4], 1)} kNm; H = "
                         f"{num(float(np.hypot(*f[:2])), 1)} kN"))
        if kind != "raft":
            rows.append((tr("Its own weight and the earth over it"),
                         f"{num(of.weight, 1)} kN"))
        if of.piles:
            rows.append((tr("Piles"), f"{len(of.piles)} "
                         f"{calc_footings.pile_size(of.piles[0])}, "
                         f"{num(of.piles[0].long, 1)} m"))
    soil = getattr(of, "soil", None) or {}
    for p in {calc_criteria.pile_key(p): p for p in getattr(
            of, "piles", None) or ()}.values():
        own = calc_criteria.of_pile(soil, p)
        rows += [(f"{tr(t)} ({calc_footings.pile_size(p)})",
                  f"{num(own[k], 0)} kN") for k, t in (
                      ("pile", "Load of a pile"),
                      ("wind", "Load of a pile with the wind"),
                      ("pull", "Pull on a pile")) if own.get(k)]
    words = {"pressure": (tr("Admissible pressure"), "kN/m²"), "friction": (tr(
            "Friction under the footings"), ""), "spring": (tr(
                "Coefficient of the ground"), "kN/m³")}
    rows += [(t, f"{num(soil[k], 2 if k == 'friction' else 0)} {u}")
             for k, (t, u) in words.items() if soil.get(k)]
    out.append(_table([(f"<b>{a}</b>", b) for a, b in rows]))
    if getattr(of, "why", ""):
        out.append(_p(escape(of.why)))
    out += ["<h3>" + tr("What was verified") + "</h3>", _checks(sorted(
        verdict.checks if verdict is not None else (), key=_order)), _foot(
        verdict.checks if verdict is not None else ())]
    return page("".join(out))


def steel(verdict, storey: str = "") -> str:
    """The report of a bar of steel: its profiles, where it is held, the most
    it takes, and each check of it and of its joints with its numbers."""
    m = verdict.member
    out = [f"<h2>{escape(m.name)}" + (f" · {escape(storey)}" if storey
                                      else "") + "</h2>"]
    rows = []
    for p in {p.piece: p for p in m.parts}.values():
        q = p.profile
        if q is None:
            rows.append((escape(str(p.piece)), escape(p.why), *[""] * 8))
            continue
        rows.append((f"<b>{escape(q.name)}</b>" + (
            " " + tr("in concrete C{g}", g=round(p.mixed.fck / code.MPA))
            if p.mixed is not None else ""), num(p.b - p.a), num(q.mass, 1),
            *(num(v * k, n) for v, k, n in (
                (q.a, 1e4, 1), (q.ix, 1e8, 0), (q.iy, 1e8, 0), (q.zx, 1e6, 0),
                (q.zy, 1e6, 0), (q.j, 1e8, 1), (q.cw, 1e12, 0)))))
    out.append(_table(rows, (tr("Profile"), "L (m)", "kg/m", "A (cm²)",
                             "Ix (cm⁴)", "Iy (cm⁴)", "Zx (cm³)", "Zy (cm³)",
                             "J (cm⁴)", "Cw (cm⁶)")))

    start = float(min(m.of.x[0], *m.strong, *m.weak))

    def held(at) -> str:
        return " · ".join(num(x - start) for x in at) or "—"
    found, rows = m.answer.combos("ultimate", True, m.of.column)
    f = np.tensordot(rows, m.of.v[:, :, :6], 1) * m.margin
    said = [(tr("Steel"), f"fy = {num(m.fy / code.MPA, 0)} MPa; fu = "
             f"{num(m.fu / code.MPA, 0)} MPa; γa1 = 1,10; γa2 = 1,35"),
            (tr("Held, bent about its strong axis, at"), held(m.strong)
             + " m"),
            (tr("Held, bent about its weak axis and against turning, at"),
             held(m.weak) + " m"), (tr("Weight"), f"{num(m.kg, 0)} kg")]
    if m.stiff != 1.0:
        said.append((tr("Its stiffness in the analysis"),
                     f"{num(100 * m.stiff, 0)} %"))
    for key, name, k in (("N", "N", 0), ("Vz", "V", 1), ("My", "Mx", 4), (
            "Mz", "My", 5)):
        v = f[:, :, k]
        i, j = np.unravel_index(np.abs(v).argmax(), v.shape)
        if abs(v[i, j]) > .05:
            said.append((tr("The most {name}, of design", name=f"{name}d"),
                         f"{num(float(v[i, j]), 1)} "
                         f"{'kNm' if k > 3 else 'kN'}; {found[i].id}, x = "
                         f"{num(float(m.of.x[j]) - start)} m"))
    out.append(_table([(f"<b>{a}</b>", b) for a, b in said]))
    joined = {id(c) for _j, own in verdict.joints for c in own}
    out += ["<h3>" + tr("What was verified") + "</h3>", _checks(sorted((
        c for _n, c in verdict.rows if id(c) not in joined), key=_order))]
    for j, own in verdict.joints:
        out += [f"<h3>{tr('Joint')} {escape(j.mark)} · {escape(j.title)}"
                "</h3>", _checks(sorted(own, key=_order))]
    if not verdict.joints:
        out.append(_p(tr("No joint is drawn at its ends: they are not "
                         "verified.")))
    out.append(_foot((), calc_steel.left_out(m)))
    return page("".join(out))


def _pushes(w) -> list:
    """What is said to push a wall, with what it comes from."""
    rows = []
    for push in w.parts[0].shell.against:
        side = tr("outer face") if push["side"] == "left" else tr(
            "inner face")
        first = push["loads"][0]
        if push["kind"] == "liquid":
            rows.append((tr("Water inside"), f"{side}; " + tr(
                "up to {z} m", z=num(first["top"])) + f"; {num(first['more'])}"
                " kN/m³"))
            continue
        soil = push["soil"]
        text = [side, f"γ = {num(soil['weight'], 1)} kN/m³, φ = "
                f"{num(soil['angle'], 0)}°", tr("at rest, K₀ = 1 − sin φ")
                if push["rest"] else tr(
                    "active, Kₐ = tan²(45° − φ/2)"), "K = " + num(
                        first["more"] / soil["weight"], 3), tr(
                            "ground at {z} m", z=num(first["top"]))]
        if push["load"]:
            text.append(tr("{q} kN/m² on the ground", q=num(push["load"],
                                                            1)))
        text += [tr("water from {z} m down", z=num(x["top"]))
                 for x in push["loads"][1:]]
        rows.append((tr("Earth against it"), "; ".join(text)))
    return rows


def _wall(w) -> list:
    rows = [(tr("Thickness"), f"{num(w.t * 100, 0)} cm"), *_pushes(w)]
    for k, p in enumerate(w.parts):
        here = p.f[:, p.inner]
        rows.append((f"{tr('Stretch')} {k + 1}", (
            f"{num(p.shell.long)} × {num(p.high)} m; mv = "
            f"{num(np.abs(here[:, :, 1]).max(), 1)}, mh = "
            f"{num(np.abs(here[:, :, 0]).max(), 1)} kNm/m; n = "
            f"{num(-here[:, :, 6].min(), 1)} kN/m; q = "
            f"{num(np.hypot(here[:, :, 3], here[:, :, 4]).max(), 1)} kN/m")))
    return rows


def _stair(g) -> list:
    p = g.piece
    if not g.m:
        return []
    flight = next(x for x in p.plates if x.steps)
    return [
        (tr("Slab"), f"{num(p.waist * 100, 0)} cm; " + tr(
            "steps of {h} cm", h=num(p.riser * 100, 1))),
        (tr("Load, on plan"), f"g = 25·({num(p.waist)}·{num(flight.climb)} + "
         f"{num(p.riser, 3)}/2) + {num(p.finish)} = {num(p.dead(flight))}; "
         f"q = {num(p.q)} kN/m²"),
        (tr("Between what holds it"), f"{num(g.span)} m"),
        (tr("Moments"), "; ".join(
            f"{escape(t)} {num(g.m[k], 1)}" for k, t in (
                (("low", "along"), tr("along, below")),
                (("high", "along"), tr("along, on top")),
                (("low", "across"), tr("across, below")))) + " kNm/m")]


def saved(html: str, path: str) -> None:
    """The report on paper: a PDF of A4 sheets."""
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import (QFont, QPageLayout, QPageSize, QPdfWriter,
                               QTextDocument)
    writer = QPdfWriter(path)
    writer.setPageLayout(QPageLayout(
        QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(
            15, 15, 15, 15), QPageLayout.Millimeter))
    writer.setResolution(96)
    text = QTextDocument()
    text.setDefaultFont(QFont("Arial", 9))
    text.setHtml(html)
    text.setPageSize(writer.pageLayout().paintRectPixels(96).size().toSizeF()
                     if hasattr(writer.pageLayout().paintRectPixels(
                         96).size(), "toSizeF") else text.pageSize())
    text.print_(writer)
