# SPDX-License-Identifier: GPL-3.0-or-later
"""The report of the whole structure: what it was made from, its class of
consequence and what that asks for (NBR 6118:2023, Amendment 1, 5.3), its
loads and combinations, how it stands sideways, the forces, what comes down on
columns and foundations, how much concrete, steel and formwork each storey
takes, what does not pass and what was not verified; then, when asked for,
the report of every piece. As HTML, as core/calc_memo.py."""
from __future__ import annotations

import copy
import csv
from collections import defaultdict
from html import escape
from html.parser import HTMLParser
from pathlib import Path

import numpy as np

from shapely.geometry import Polygon

from core import (calc_drawings, calc_fire, calc_memo, calc_quake, calc_slabs,
                  calc_sway, combinations)
from core.calc_checks import FAIL, UNVERIFIED, code_of
from core.calc_criteria import class_name
from core.cold_formed import Cold
from core.fire_strength import EDITION
from core.calc_memo import _p, _table, clause_text, num
from core.i18n import tr

#: The parts of the report, in their order.
PARTS = {"summary": "Summary", "loads": "Loads and combinations",
         "stability": "Stability", "moved": "How far each column moves",
         "amounts": "Amounts by storey",
         "down": "Loads on the columns and on the foundation",
         "forces": "Forces of the pieces", "checks":
         "What does not pass and what was not verified",
         "pieces": "Report of each piece"}
#: Storeys lived in over which it is CC3, and up to which a house is CC1.
MANY, FEW = 5, 2
KINDS = {"beams": "Beams", "columns": "Structural columns", "slabs": "Slabs",
         "footings": "Foundations", "walls": "Concrete walls",
         "stairs": "Stairs", "steel": "Steel structure"}


# ---- the class of consequence ----------------------------------------------------------------------------

#: What Table 5.1 names: the groups and the uses of NBR 6120 of CC3 and, of
#: the rest, those of a house, which alone may be CC1.
CROWDED = ("stand", "hospital", "school", "industry", "exhibition", "cinema",
           "assembly", "station")
CROWDED_USES = ("club.gym", "club.sports", "shop.food", "shop.food_kitchen")
AT_HOME = ("home.", "roof.", "garage.", "balcony.home", "stairs.home",
           "hall.home")
#: How high a wall may hold the earth in CC2, and how far a cantilever may
#: go, m.
HELD, REACH = 2.50, 3.0


def least_class(s) -> tuple[int, str]:
    """The class Table 5.1 gives at the least to what is seen of the
    structure — what it is used for, its storeys, the earth it holds, its
    cantilevers —, and why."""
    from core import nbr6120
    storeys = [st for st in s.storeys if st.flat and st.slabs]
    uses = {str(u) for some in s.uses.values() for u in some}
    uses |= {str(x.use) for x in s.read.stairs if getattr(x, "use", "")}
    three = [u for u in sorted(uses) if u in CROWDED_USES
             or u.partition(".")[0] in CROWDED
             or u.partition(".")[2].startswith((*CROWDED, "mall"))]
    if three:
        use = nbr6120.USES.get(three[0])
        return 3, tr("it is used as {use}", use=tr(use.name) if use
                     and getattr(use, "name", "") else three[0])
    high = 0.0
    for w in s.shells:
        for x in w.against:
            if x["kind"] == "earth":
                high = max(high, min(max(o["top"] for o in x["loads"]),
                                     w.z[1]) - w.z[0])
    if high and any(st.z > s.foot + 1.5 and st.z <= s.foot + high + 1.0
                    for st in storeys):
        return 3, tr("it has a basement")
    if high > HELD + .01:
        return 3, tr("its walls hold {h} m of earth", h=num(high))
    if len(storeys) > MANY:
        return 3, tr("it has more than {n} storeys", n=MANY)
    far = _reach(s)
    if far > REACH + .01:
        return 3, tr("it has a cantilever of {l} m", l=num(far))
    if high:
        return 2, tr("its walls hold {h} m of earth", h=num(high))
    if len(storeys) > FEW:
        return 2, tr("it has more than {n} storeys", n=FEW)
    other = [u for u in sorted(uses) if not u.startswith(AT_HOME)]
    if other:
        return 2, tr("it is not a house")
    return 1, ""


def _reach(s) -> float:
    """The longest cantilever of its beams, m."""
    from core import presize
    known, most = presize.holding(s), 0.0
    for line in s.lines:
        if line.storey == "bars":
            continue
        held = presize.held_at(s, line, known)
        long = sum(float(np.linalg.norm(np.subtract(s.nodes[a], s.nodes[b])))
                   for a, b in zip(line.nodes, line.nodes[1:]))
        if held:
            most = max(most, held[0], long - held[-1])
    return most


def consequence(criteria, s) -> tuple[int, str]:
    """The class it is taken as, and what there is to say of it: the user's
    own; in doubt, CC3 (5.3.3)."""
    own = int(criteria["consequence"] or 0)
    least, why = least_class(s)
    if not own:
        return 3, tr("not said in the criteria: in doubt, CC3 is taken "
                     "(5.3.3)")
    if own < least:
        return own, tr("CC{own} was chosen, but by Table 5.1 it is CC{least} "
                       "at the least: {why}", own=own, least=least, why=why)
    return own, ""


def assessment(k: int) -> str:
    """What the class asks of the assessment of the design (5.3)."""
    if k == 3:
        return tr("The technical assessment of the design is mandatory: "
                  "before the work begins, by another engineer, independent, "
                  "with models and analyses of their own, and a written "
                  "opinion that is part of the design (5.3.1, 5.3.4, 5.3.6, "
                  "5.3.9). The author has to tell the client so (5.3.10).")
    return tr("The technical assessment of the design, by another engineer "
              "who goes over this report and its sums, may only be waived by "
              "the author and the client together, in writing, as part of the "
              "design (5.3.4, 5.3.5).")


# ---- how much of it ------------------------------------------------------------------------------------------

def amounts(whole, deduct: bool = True) -> list[dict]:
    """The concrete, the formwork and the steel by storey and kind:
    ``{storey, kind, volume, forms, kg, profile}``, the last the kilos of
    the bars of steel. Without ``deduct`` the formwork of the slabs goes over
    their openings, as some contracts measure it."""
    got: dict = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    for g in whole.groups:
        if g.of is None:
            continue
        rows = [(g.storey, *calc_drawings.bulk(whole, g)[1:], sum(
            r.weight for n in g.pieces for r in whole.sets.get(n, ())))]
        if g.kind == "columns":           # each lift with its storey
            rows = [(k.storey, *calc_drawings.lift_bulk(k), sum(
                r.weight for r in whole.sets.get(k.piece, ()))) for k in g.of]
        for storey, volume, forms, kg in rows:
            row = got[storey, g.kind]
            for i, v in enumerate((volume, forms, kg)):
                row[i] += v
            row[3] += g.of.kg if g.kind == "steel" else 0.0
        if g.kind == "slabs" and not deduct:
            got[g.storey, g.kind][1] += _opened(whole, g)
    order = {k: i for i, k in enumerate(whole.storeys)}
    return [{"storey": st, "kind": kind, "volume": v, "forms": f, "kg": kg,
             "profile": p} for (st, kind), (v, f, kg, p) in sorted(got.items(), key=lambda r: (
                order.get(r[0][0], -1), list(KINDS).index(r[0][1])))]


def _opened(whole, g) -> float:
    """The openings of the slabs of a storey, m²."""
    seen = {p.slab.id: p.slab.outline for p in whole.structure.panels
            if p.piece in g.pieces}
    return sum(Polygon(ring).area for o in seen.values()
               for ring in o.interiors)


def sizes(whole) -> tuple:
    """The steel of the bars by storey and size, kg: ``(sizes, {storey:
    {size: kg}})``, a size as ``(steel, diameter)``."""
    got: dict = defaultdict(lambda: defaultdict(float))
    for g in whole.groups:
        if g.of is None:
            continue
        rows = [(k.storey, k.piece) for k in g.of] if g.kind == "columns" \
            else [(g.storey, n) for n in g.pieces]
        for storey, n in rows:
            for s in whole.sets.get(n, ()):
                got[storey][s.grade or "—", round(s.diameter, 5)] += s.weight
    return sorted({k for r in got.values() for k in r},
                  key=lambda k: (k[1], k[0])), got


def _by_size(whole) -> str:
    every, got = sizes(whole)
    if not every:
        return ""
    names = {"": tr("Foundation"), **whole.storeys}
    rows = [(f"<b>{escape(names.get(st, '') or tr('Foundation'))}</b>", *(
        num(got[st][k], 1) if k in got[st] else "—" for k in every), num(
            sum(got[st].values()), 0)) for st in sorted(got, key=lambda st: [
                *whole.storeys, ""].index(st) if st in whole.storeys else -1)]
    rows.append((f"<b>{tr('The whole')}</b>", *(
        f"<b>{num(sum(r.get(k, 0.0) for r in got.values()), 1)}</b>"
        for k in every), f"<b>{num(sum(sum(r.values()) for r in got.values()), 0)}"
        "</b>"))
    return "<h4>" + tr("Steel by size (kg)") + "</h4>" + _table(rows, (
        tr("Storey"), *(f"ø {num(d * 1000, 1)} {steel}" for steel, d
                        in every), tr("The whole")))


def _by_metre(whole, rows) -> str:
    """What each storey takes on a square metre of its slabs."""
    area: dict = defaultdict(float)
    for p in whole.structure.panels:
        area[p.storey] += p.area.area
    out = []
    for st, name in whole.storeys.items():
        mine = [r for r in rows if r["storey"] == st]
        if not mine or not area[st]:
            continue
        v, f, kg = (sum(r[k] for r in mine) for k in ("volume", "forms",
                                                      "kg"))
        out.append((f"<b>{escape(name)}</b>", num(area[st], 1), num(
            v / area[st], 3), num(f / area[st]), num(kg / area[st], 1)))
    return "<h4>" + tr("On a square metre of slab") + "</h4>" + _table(out, (
        tr("Storey"), "m²", "m³/m²", tr("Formwork") + " (m²/m²)",
        "kg/m²")) if out else ""


def _amounts(whole, deduct: bool = True) -> str:
    rows = amounts(whole, deduct)
    body, last = [], None
    whole_ = np.zeros(3)
    beside = sum(r["profile"] for r in rows)
    for r in rows:
        name = whole.storeys.get(r["storey"], "") or tr("Foundation")
        body.append((f"<b>{escape(name)}</b>" if name != last else "", tr(
            KINDS[r["kind"]]), num(r["volume"]), num(r["forms"], 1), num(
                r["kg"], 0), num(r["kg"] / r["volume"], 0)
            if r["volume"] else "—", *((num(r["profile"], 0),)
                                       if beside else ())))
        last = name
        whole_ += (r["volume"], r["forms"], r["kg"])
    magro = calc_drawings.lean(whole)
    if magro:
        body.append((f"<b>{tr('Foundation')}</b>", tr(
            "Lean concrete, {t} cm", t=num(whole.criteria["blinding"] * 100, 0)
            ), num(magro), *["—"] * (4 if beside else 3)))
    body.append((f"<b>{tr('The whole')}</b>", "", *(
        f"<b>{num(v, k)}</b>" for v, k in zip(whole_, (2, 1, 0))), "<b>" + (
            num(whole_[2] / whole_[0], 0) if whole_[0] else "—") + "</b>",
        *((f"<b>{num(beside, 0)}</b>",) if beside else ())))
    return _table(body, (tr("Storey"), "", tr("Concrete (m³)"), tr(
        "Formwork (m²)"), tr("Steel (kg)"), "kg/m³", *((tr(
            "Profiles (kg)"),) if beside else ()))) + _p(tr(
            "Beams and columns by their own height, slabs between them; steel "
            "without what is lost in cutting, and the whole without the lean "
            "concrete. Formwork: only what touches no other concrete of beams "
            "and slabs.") + ("" if deduct else " " + tr(
                "The openings of the slabs are not deducted from it."))) \
        + _by_metre(whole, rows) + _by_size(whole) + _p(_bought(
            whole, rows, whole_[2])) + _left_out(whole)


def _bought(whole, rows, kg: float) -> str:
    """The steel of the bars with what is lost in cutting."""
    c = whole.criteria
    lost = sum(r["kg"] * c.lost(r["kind"]) for r in rows)
    waste = lost / kg if kg else c["waste"]
    return tr("Steel to buy, with {p} % lost in cutting: {kg} kg", p=num(
        waste * 100, 1 if waste * 1000 % 10 else 0), kg=num(kg * (
            1 + waste), 0))


def _left_out(whole) -> str:
    """What is in the model and not in the amounts, or has no steel in
    them."""
    out = [g.name + (f" ({g.why})" if g.why else "")
           for g in whole.groups if g.of is None]
    bare = [g.name for g in whole.groups if g.of is not None
            and g.kind != "steel" and not any(
                whole.sets.get(n) for n in g.pieces)]
    return (_p(f"<b>{tr('Not counted, for they were not worked out')}:</b> "
               + escape("; ".join(out))) if out else "") + (
                   _p(f"<b>{tr('Without bars yet: their steel is not here')}"
                      f":</b> {escape(', '.join(bare))}") if bare else "")


# ---- the parts -------------------------------------------------------------------------------------------------

def _summary(whole, s, _a) -> str:
    c = whole.criteria
    k, note = consequence(c, s)
    counts = defaultdict(lambda: [0, 0, 0])
    for g in whole.groups:
        found = whole.look(g)
        row = counts[g.kind]
        row[0] += 1
        row[1] += found.result == FAIL
        row[2] += any(x.result == UNVERIFIED for x in found.all)
    rows = amounts(whole)
    volume, forms, kg = (sum(r[key] for r in rows)
                         for key in ("volume", "forms", "kg"))
    profiles = sum(r["profile"] for r in rows)
    metal = [g.of for g in whole.groups if g.kind == "steel"]
    area = sum(p.area.area for p in s.panels)
    over = sum(r["volume"] for r in rows if r["kind"] in (
        "beams", "columns", "slabs"))
    out = [_table([
        (f"<b>{tr('Codes')}</b>", "NBR 6118:2023 + Em. 1:2026, NBR 6120:2019, "
         "NBR 6122:2022, NBR 6123:2023, NBR 8681:2003, NBR 7480"
         + (", NBR 15421:2023" if s.wind.quake is not None else "")
         + (", NBR 8800:2024" if metal else "")
         + (", NBR 14762:2010" if any(isinstance(p.profile, Cold)
                                      for m in metal for p in m.parts)
            else "")
         + (", NBR 16239:2013" if any(
             p.profile and "tube" in p.profile.shape for m in metal
             for p in m.parts) else "")
         + (f", {EDITION}" + (", NBR 14323:2013" if metal or any(
             f.deck for g in whole.groups if g.kind == "slabs" and g.of
             for f in g.of.fields) else "")
            if calc_fire.asked(whole.criteria) else "")),
        (f"<b>{tr('Class of consequence')}</b>", f"<b>CC{k}</b>" + (
            f" — {escape(note)}" if note else "")),
        (f"<b>{tr('Assessment of the design')}</b>", assessment(k)),
        (f"<b>{tr('Aggressiveness')}</b>", tr(
            "class {k} (NBR 6118, Table 6.1)", k=class_name(c["exposure"]))
         + "".join(f"; {tr(words).lower()} {class_name(c.exposure(kind))}"
                   for kind, words in c.told(True)
                   if c["exposures"].get(kind))),
        (f"<b>{tr('Concrete')}</b>", ", ".join(
            f"{tr(words).lower()} C{c.concrete(kind).grade}"
            for kind, words in c.told())),
        *([(f"<b>{tr('Steel of the profiles')}</b>", ", ".join(sorted({
            f"fy = {num(m.fy / 1000, 0)} MPa" for m in metal})))]
          if metal else ()),
        (f"<b>{tr('Cover')}</b>", ", ".join(
            f"{tr(words).lower()} {num(c.cover(kind) * 100, 1)} cm"
            for kind, words in c.told())),
        (f"<b>{tr('Storeys')}</b>", ", ".join(
            f"{escape(st.name)} ({num(st.z)} m)" for st in s.storeys
            if not st.alone)),
        (f"<b>{tr('In all')}</b>", f"{num(volume)} m³; {num(forms, 1)} m²; "
         f"{num(kg, 0)} kg" + (f"; {num(kg / volume, 0)} kg/m³; "
                               f"{num(over / area * 100, 1)} cm "
                               + tr("of concrete on a metre of slab")
                               if volume and area else "") + (
             f"; {num(profiles, 0)} kg " + tr("of profiles") + (
                 f", {num(profiles / area, 1)} kg/m²" if area else "")
             if profiles else "") + (f"<br>{_bought(whole, rows, kg)}" if kg
                                     else "")),
        (f"<b>{tr('Fire')}</b>", escape(calc_fire.words(c))),
    ])]
    out.append(_table([(tr(KINDS[k_]), n, bad or "—", open_ or "—")
                       for k_, (n, bad, open_) in counts.items()], (
        "", tr("How many"), tr("Do not pass"), tr("With something not "
                                                  "verified"))))
    return "".join(out)


def _loads(_whole, s, _a) -> str:
    from core.calc_model import TABLE
    heads = {"own": tr("Own weight"), "finish": tr("Finishes"), "walls": tr(
        "Walls"), "hand": tr("By hand"), "use": tr("Use")}
    body = []
    for r in s.table:
        all_ = sum(r[k] for k in TABLE)
        body.append((escape(r["name"]), num(r["area"], 1), *(
            num(r[k], 1) for k in TABLE), f"<b>{num(all_, 1)}</b>", num(
                all_ / r["area"], 1) if r["area"] else "—"))
    out = [_table(body, (tr("Storey"), "m²", *(f"{heads[k]} (kN)"
                                               for k in TABLE),
                         tr("The whole") + " (kN)", "kN/m²"))]
    out.append("<h4>" + tr("Cases") + "</h4>" + _table([
        (escape(c.name), tr({"dead": "permanent", "use": "of use", "wind":
                             "wind", "tilt": "out of plumb", "set":
                             "imposed", "heat": "temperature", "quake":
                             "earthquake"}.get(
                                 c.nature, c.nature)), " / ".join(
                                     num(v, 2) for v in combinations.psis_of(
                                         c, s.factors))
         if c.nature in ("use", "wind", "heat") else "—") for c in s.cases], (
             tr("Case"), "", "ψ0 / ψ1 / ψ2")))
    metal = any(b.section.steel for b in s.bars.values())
    for kind, name in (("normal", tr("Ultimate")), *((("steel", tr(
            "Ultimate, of the steel")),) if metal else ()), ("quasi", tr(
            "Service, almost permanent")), ("frequent", tr(
                "Service, frequent")), ("rare", tr("Service, rare"))):
        found = combinations.ultimate(
            s.cases, "steel" if kind == "steel" else "concrete",
            lighter=True, own=s.factors) if kind in ("normal", "steel") \
            else combinations.service(s.cases, kind, s.factors)
        out.append(f"<h4>{name}</h4>" + _table([(
            escape(c.id), escape(c.text(s.cases)), escape(c.clause.replace(
                "Table", tr("Table")))) for c in found[:60]], (
                    "", tr("What adds up"), "")))
        if len(found) > 60:
            out.append(_p(tr("and {n} more", n=len(found) - 60)))
    return "".join(out)


def _stability(_whole, s, a) -> str:
    w = a.summary.get("sway")
    if not w or not w["cases"]:
        return _p(tr("No load pushes it sideways: neither the wind nor what "
                     "is out of plumb was asked for."))
    names = a.summary["names"]
    out = [_table([(
        escape(names.get(case, case)), f"{num(r['alpha'])} / "
        f"{num(r['alpha_limit'])}", "∞" if r["gz"] is None else num(
            r["gz"], 3), num(r["first"], 0), num(r["second"], 0), escape(
                calc_sway.words(r["how"])))
        for case, r in w["cases"].items()], (
            tr("Case"), "α", "γz", tr("Pushed over by") + " (kNm)", tr(
                "Its second order") + " (kNm)", tr("What was done")))]
    if w.get("steel"):
        out.append(_p(calc_sway.of_steel(w["steel"])))
    if w["period"]:
        out.append(_p(tr("It swings in {t} s (NBR 6123, 9).", t=num(
            w["period"]))))
    out.append(_quake(s, w.get("quake")))
    floors = {st.key: st.name for st in s.storeys}
    if w["drift"]:
        whole_, between = w["limits"]
        out.append("<h4>" + tr("How far it moves aside") + "</h4>" + _table([
            (escape(floors.get(r["storey"], "—")), "XY"[r["axis"]], num(
                1000 * r["between"], 1), num(1000 * r["high"] / between, 1)
             if between else "—", num(1000 * r["whole"], 1), escape(
                 str(r["column"]))) for r in w["drift"]], (
                     tr("Storey"), "", tr("From the one below") + " (mm)",
                     tr("Its limit") + " (mm)", tr("From the foot") + " (mm)",
                     tr("Column"))) + (_p(tr(
                         "At the top, H/{n} at the most (Table 13.3).",
                         n=whole_)) if whole_ else ""))
    return "".join(out)


def _quake(s, got: dict | None) -> str:
    """The earthquake: where it comes from, what pushes each floor and how far
    each goes."""
    rep = getattr(s.wind, "quake", None)
    if rep is None:
        return ""
    out = ["<h4>" + tr("Earthquake") + " (NBR 15421:2023)</h4>", *(
        _p(escape(line)) for line in calc_quake.told(rep))]
    if rep.floors:
        out.append(_table([(escape(f.name), num(f.z), num(f.weight, 0), *(
            num(v, 1) for v in f.force)) for f in reversed(rep.floors)], (
                tr("Storey"), "z (m)", tr("Weight of it") + " (kN)", "Fx (kN)",
                "Fy (kN)")))
    if got and got["rows"]:
        out.append(_table([(
            escape(r["name"]), "XY"[r["axis"]], num(1000 * r["between"], 1),
            num(1000 * r["limit"], 1), num(r["theta"], 3), num(
                r["unstable"], 3), num(r["uneven"], 2), "; ".join(
                    tr(calc_quake.WRONG[w]) for w in r["bad"]) or tr("good"))
            for r in got["rows"]], (
                tr("Storey"), "", "Δx (mm)", tr("Its limit") + " (mm)", "θ",
                "θmax", "δmax/δ", "")))
        out.append(_p(tr(
            "Irregularities of Tables 7 and 8 other than the twist are for "
            "the engineer to look at.")))
    return "".join(out)


def _moved(_whole, s, a) -> str:
    """Each column from its foot up: how far it goes under the wind, and from
    one storey to the next, against its height."""
    w = a.summary.get("sway") or {}
    each = w.get("columns") or ()
    if not each:
        return _p(tr("No wind was asked for, or it was worked out before this "
                     "was kept: calculate again."))
    floors = {st.key: st.name for st in s.storeys}
    between = w["limits"][1]
    by: dict = {}
    for r in each:
        by.setdefault((r["column"], r["storey"]), {})[r["axis"]] = r
    rows, last = [], None
    for (name, storey), both in sorted(by.items(), key=lambda r: (
            calc_drawings._order(r[0][0]), -max(
                v["z"] for v in r[1].values()))):
        high = next(iter(both.values()))["high"]
        cells = [f"<b>{escape(name)}</b>" if name != last else "", escape(
            floors.get(storey, "—")), num(high)]
        for axis in (0, 1):
            r = both.get(axis)
            part = high / r["between"] if r and r["between"] > 1e-7 else None
            bad = part is not None and between and part < between
            cells += [num(1000 * r["whole"], 1) if r else "—", num(
                1000 * r["between"], 1) if r else "—", "—" if part is None
                or part > 99999 else f"<b>H/{part:.0f}</b>" if bad
                else f"H/{part:.0f}"]
        rows.append(tuple(cells))
        last = name
    return _table(rows, (
        tr("Column"), tr("Storey"), "H (m)", *(f"{words} {axis}{unit}"
        for axis in "XY" for words, unit in (
            (tr("From the foot"), " (mm)"), (tr("From the one below"),
                                             " (mm)"), (tr("Of its height"),
                                                        ""))))) + _p(
        tr("The most of all the winds, under {part} % of them, of the whole "
           "section and in the first order.", part=num(100 * w["part"], 0))
        + (" " + tr("From storey to storey H/{n} at the most (Table 13.3).",
                    n=between) if between else ""))


def _down(whole, s, a) -> str:
    natures = {c.id: c.nature for c in s.cases}
    rows = []
    weights = {k: np.array([float(natures.get(i) in some) for i in a.order])
               for k, some in (("dead", ("dead",)), ("use", ("use",)))}
    rare = a.combos("rare", False, True)[1]
    ult = a.combos("ultimate", False, True)[1]
    whole_ = np.zeros(3)
    for f in sorted(a.feet(), key=lambda f: calc_drawings._order(f["name"])):
        got = f["f"].astype(float)
        dead, use = (float(weights[k] @ got[:, 2]) for k in ("dead", "use"))
        r, u = rare @ got, ult @ got
        k = int(r[:, 2].argmax())
        whole_ += dead, use, r[k, 2]
        rows.append((escape(f["name"]), num(dead, 1), num(use, 1), num(
            r[k, 2], 1), num(min(float(r[:, 2].min()), dead), 1), num(float(u[:, 2].max(
            )), 1), num(float(np.abs(r[:, 3]).max()), 1), num(float(np.abs(
                r[:, 4]).max()), 1), num(float(np.hypot(
                    r[:, 0], r[:, 1]).max()), 1)))
    rows.append((f"<b>{tr('The whole')}</b>", *(
        f"<b>{num(v, 1)}</b>" for v in whole_), "", "", "", "", ""))
    out = ["<h4>" + tr("On the foundation") + "</h4>", _table(rows, (
        tr("Column"), tr("Permanent"), tr("Use"), "N", tr("least N"), "Nd",
        "Mx", "My", "H")), _p(tr(
            "kN and kNm. Characteristic but for Nd; the use with what NBR "
            "6120, 6.12 lets off; N under the worst rare combination."))]
    lifts = [k for g in whole.groups if g.kind == "columns"
             for k in g.of or ()]
    if lifts:
        by: dict = {}
        floors: list = []
        for k in lifts:
            name = whole.storeys.get(k.storey, "")
            by.setdefault(k.name, {})[name] = k.most
            if name not in floors:
                floors.append(name)
        out += ["<h4>" + tr("Nd of the columns, by storey (kN)") + "</h4>",
                _table([(escape(n), *(num(v[f], 1) if f in v else "—"
                                      for f in floors)) for n, v in sorted(
                    by.items(), key=lambda r: calc_drawings._order(r[0]))],
                    (tr("Column"), *map(escape, floors)))]
    return "".join(out)


def _forces(whole, _s, _a) -> str:
    out = []
    rows = []
    for g in whole.groups:
        if g.kind != "beams" or g.of is None:
            continue
        run = g.of
        for i, span in enumerate(run.spans):
            here = (run.x >= span.low - 1e-9) & (run.x <= span.high + 1e-9)
            if not here.any():
                continue
            rows.append((escape(g.name) if i == 0 else "", i + 1, num(
                span.b - span.a), num(float(run.m[:, here].max()), 1), num(
                    float(run.m[:, here].min()), 1), num(float(np.abs(
                        run.v[:, here]).max()), 1), num(float(np.abs(
                            run.t[:, here]).max()), 1), num(float(np.abs(
                                run.n[:, here]).max()), 1)))
    if rows:
        out += ["<h4>" + tr("Beams") + "</h4>", _table(rows, (
            "", tr("Span"), "m", "Md+", "Md−", "Vd", "Td", "Nd"))]
    rows = []
    for g in whole.groups:
        for k in g.of or () if g.kind == "columns" else ():
            m = np.abs(k.ends).reshape(-1, k.ends.shape[-1])
            rows.append((escape(k.name), escape(whole.storeys.get(
                k.storey, "")), num(float(k.n.max()), 1), num(float(
                    k.n.min()), 1), num(float(m[:, 0].max()), 1), num(float(
                        m[:, -1].max()), 1), num(k.slender, 0)))
    if rows:
        out += ["<h4>" + tr("Structural columns") + "</h4>", _table(rows, (
            "", tr("Storey"), "Nd", tr("least N"), "Mxd", "Myd", "λ"))]
    rows = []
    for g in whole.groups:
        for f in g.of.fields if g.kind == "slabs" and g.of else ():
            if f.m is None:
                continue
            here = f.m[:, :, f.inner]
            rows.append((escape(f.name), escape(whole.storeys.get(
                g.storey, "")), *(num(float(v), 1) for v in (
                    here[0].max(), here[0].min(), here[1].max(),
                    here[1].min(), f.q[:, f.inner].max()))))
    if rows:
        out += ["<h4>" + tr("Slabs") + "</h4>", _table(rows, (
            "", tr("Storey"), "mxd+", "mxd−", "myd+", "myd−", "vd")), _p(tr(
                "On a metre, between the faces of what holds them."))]
    rows = []
    for g in whole.groups:
        for f in g.of.fields if g.kind == "slabs" and g.of else ():
            if not f.joists:
                continue
            most = [0.0, 0.0, 0.0]
            for j in f.joists:
                part = (j.rib or calc_slabs.rib_of(f))["pitch"] / j.wide
                for i, v in enumerate((j.m.max(), -j.m.min(), np.abs(
                        j.v).max())):
                    most[i] = max(most[i], float(v) * part)
            pitch = calc_slabs.rib_of(f)["pitch"]
            rows.append((escape(f.name), escape(whole.storeys.get(
                g.storey, "")), num(pitch * 100, 1), *(num(v, 2)
                                                       for v in most), *(
                num(v / pitch, 1) for v in most)))
    if rows:
        out += ["<h4>" + tr("Floors of joists") + "</h4>", _table(rows, (
            "", tr("Storey"), tr("Axis to axis (cm)"), *(
                f"{k} {tr('of a joist')}" for k in ("Md+", "Md−", "Vd")), *(
                    f"{k} {tr('on a metre')}" for k in ("md+", "md−",
                                                        "vd"))))]
    rows = []
    for g in whole.groups:
        if g.kind != "steel":
            continue
        m = g.of
        f = np.tensordot(m.answer.combos("ultimate", True, m.of.column)[1],
                         m.of.v[:, :, :6], 1) * m.margin
        rows.append((escape(m.name), escape(whole.storeys.get(
            m.storey, "")), escape(" · ".join(dict.fromkeys(
                p.profile.name if p.profile else "—" for p in m.parts))),
            num(m.long), num(float(f[:, :, 0].max()), 1), num(float(
                f[:, :, 0].min()), 1), *(num(float(np.abs(f[:, :, k]).max(
                )), 1) for k in (1, 4, 5)), f"{100 * whole.look(g).used:.0f} "
            "%"))
    if rows:
        out += ["<h4>" + tr("Steel structure") + "</h4>", _table(rows, (
            "", tr("Storey"), tr("Profile"), "m", tr("Nd, pulled"), tr(
                "Nd, pressed"), "Vd", "Mxd", "Myd", tr("Used")))]
    out.append(_p(tr("kN and kNm, of design.")))
    return "".join(out)


def _open(whole, s, _a) -> str:
    out = []
    for result, title in ((FAIL, tr("Does not pass")), (UNVERIFIED, tr(
            "Not verified"))):
        rows, seen, those = [], set(), []
        for g in whole.groups:
            for c in whole.look(g).all:
                key = g.name, c.name, c.note
                if c.result != result or key in seen:
                    continue
                seen.add(key)
                those.append(c)
                rows.append((escape(g.name), escape(c.title()), c.shown(
                    c.value) if c.value is not None else "", c.limit_text()
                    if c.limit is not None else "", escape(clause_text(c.clause)), escape(c.note)))
        out.append(f"<h4>{title}</h4>" + (_table(rows, (
            "", tr("Verified"), tr("Value"), tr("Limit"), code_of(those), tr(
                "Note"))) if rows else _p(tr("nothing"))))
    told = [p.text for p in s.problems]
    if told:
        out.append("<h4>" + tr("What the model says") + "</h4><ul>" + "".join(
            f"<li>{escape(t)}</li>" for t in told) + "</ul>")
    out.append(_p(tr("Fire") + ": " + escape(calc_fire.words(
        whole.criteria)) + ". " + tr("An engineer checks this report and "
                                     "signs it.")))
    return "".join(out)


def _pieces(whole, _s, _a) -> str:
    return "".join(calc_memo.body(calc_memo.of(whole, g))
                   for g in whole.groups)


def of_storeys(whole, storeys) -> object:
    """The structure with the pieces of some storeys alone, for its tables;
    the foundation goes as the storey ``""``."""
    keep = set(storeys)
    out = copy.copy(whole)
    out.groups = []
    for g in whole.groups:
        if g.kind == "columns" and g.of:
            lifts = [k for k in g.of if k.storey in keep]
            if lifts:
                mine = copy.copy(g)
                mine.of, mine.pieces = lifts, tuple(k.piece for k in lifts)
                out.groups.append(mine)
        elif g.storey in keep:
            out.groups.append(g)
    out.storeys = {k: v for k, v in whole.storeys.items() if k in keep}
    return out


def report(whole, s, a, parts=tuple(PARTS), title: str = "", storeys=None,
           deduct: bool = True) -> str:
    """The report with some of its parts; of some ``storeys`` alone what goes
    by storey and by piece. ``deduct``: :func:`amounts`."""
    everything = whole
    if storeys is not None:
        whole = of_storeys(whole, storeys)
    made = {"summary": _summary, "loads": _loads, "stability": _stability,
            "moved": _moved, "amounts": _amounts, "down": _down, "forces": _forces,
            "checks": _open, "pieces": _pieces}
    out = [f"<h1>{escape(title or tr('Report of the Structure'))}</h1>"]
    if storeys is not None:
        out.append(_p(tr("Of: {names}", names=escape(", ".join([
            *whole.storeys.values(), *([tr("Foundation")] if "" in storeys
                                       else [])])))))
    for n, key in enumerate(k for k in PARTS if k in parts):
        make = made[key]
        out.append(f"<h2>{n + 1}. {escape(tr(PARTS[key]))}</h2>" + (
            make(whole, deduct) if key == "amounts" else make(
                everything if key in ("summary", "loads", "stability")
                else whole, s, a)))
    return calc_memo.page("".join(out))


# ---- in other files ---------------------------------------------------------------------------------------

class _Cells(HTMLParser):
    """The titles and the tables of a report, row by row."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list = []
        self._cells: list | None = None
        self._words: list | None = None

    def handle_starttag(self, tag, _attrs) -> None:
        if tag == "tr":
            self._cells = []
        elif tag in ("td", "th", "h1", "h2", "h3", "h4", "p", "li"):
            self._words = []
        elif tag == "br" and self._words is not None:
            self._words.append(" ")

    def handle_endtag(self, tag) -> None:
        words = " ".join("".join(self._words or ()).split())
        if tag in ("td", "th") and self._cells is not None:
            self._cells.append(words)
        elif tag == "tr" and self._cells is not None:
            self.rows.append(self._cells)
            self._cells = None
        elif tag == "table":
            self.rows.append([])
        elif tag in ("h1", "h2", "h3", "h4", "p", "li") and words:
            self.rows.append([words])
        if tag in ("td", "th", "h1", "h2", "h3", "h4", "p", "li"):
            self._words = None

    def handle_data(self, data) -> None:
        if self._words is not None:
            self._words.append(data)


def saved(html: str, path) -> None:
    """A report in a file, by its name: PDF, HTML or a CSV of its tables, for
    a spreadsheet."""
    path = Path(path)
    kind = path.suffix.lower()
    if kind in (".html", ".htm"):
        path.write_text(html, encoding="utf-8")
    elif kind == ".csv":
        got = _Cells()
        got.feed(html)
        # With the separator and the letters the spreadsheets here expect.
        with path.open("w", encoding="utf-8-sig", newline="") as out:
            csv.writer(out, delimiter=";").writerows(got.rows)
    else:
        calc_memo.saved(html, str(path))


def problems(s, rows, title: str) -> str:
    """What the model says, as a report of its own: ``rows`` of
    :class:`core.calc_model.Problem`."""
    names = {st.key: st.name for st in s.storeys}
    return calc_memo.page(f"<h1>{escape(title)}</h1>" + (_table([(
        escape(names.get(p.storey, "—")), tr("Stops the calculation")
        if p.weight == "stops" else tr("To be looked at"), escape(p.text))
        for p in rows], (tr("Storey"), "", tr("What"))) if rows
        else _p(tr("nothing"))))

