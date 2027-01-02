# SPDX-License-Identifier: GPL-3.0-or-later
"""The tables of the sheets of the structure. Some read the drawings on their
sheet each time they are painted — every bar with its form, the steel by size,
the concrete, the formwork —; the others say what the work is: its amounts,
covers, materials, pins and laps, and the notes. Which columns they have, their
title and how they look are of the user (:data:`LOOK`)."""
from __future__ import annotations

import math
import re
from collections import defaultdict

import numpy as np

from core import nbr6118
from core.calc_drawings import cut_text, wrapped
from core.drafting import (AMBER, BAR, DIM, EVERY, GRID, HEAD, INK, NAMED,
                           Draft, num, text_width)
from core.i18n import tr

STEEL = 7850.0
#: How the tables and the drawings of a sheet look, where the user says
#: nothing: colours, heights in mm, and the part more that is bought.
LOOK = {"head": HEAD, "words": AMBER, "names": NAMED, "every": EVERY,
        "grid": GRID, "text": 2.0, "row": 4.5, "waste": .10, "bar": 12.0,
        "rules": True, "columns": {}}
#: The tables that read the drawings of their sheet, and those of the work.
LIVE = {"steel": "Steel, bar by bar", "sizes": "Steel by size",
        "concrete": "Concrete by piece", "forms": "Formwork by piece"}
FIXED = {"kinds": "Materials by piece", "storeys": "Materials by storey",
         "work": "Steel of the whole work", "covers": "Least covers",
         "materials": "Materials", "pins": "Bends: diameter of the pin, cm",
         "laps": "Laps, cm", "blinding": "Lean concrete", "symbols": "How the bars are said",
         "notes": "Notes of the project"}
#: The columns each may have: ``{key: (head, how wide)}``; the first ones, in
#: :data:`FIRST`, are those it has when the user says nothing.
COLUMNS = {
    "steel": {"d": ("Diameter (ø)", 15), "steel": ("Steel", 13),
              "n": ("Bar number", 11), "count": ("Quantity", 15),
              "cut": ("Length of each (cm)", 18),
              "total": ("Length of all (m)", 17),
              "more": ("Length of all + {p} % (m)", 20),
              "kg": ("Weight + {p} % (kg)", 19), "form": ("Shape of the bar", 30)},
    "sizes": {"d": ("Diameter (ø)", 20), "steel": ("Steel", 14),
              "long": ("Length (m)", 18), "bars": ("Bars of {b} m", 20),
              "kg": ("Weight (kg)", 18), "more": ("Weight + {p} % (kg)", 24)},
    "concrete": {"name": ("Piece", 32), "fck": ("fck", 14),
                 "volume": ("Volume (m³)", 22),
                 "more": ("Volume + {p} % (m³)", 26)},
    "forms": {"name": ("Piece", 32), "area": ("Area (m²)", 24)}}
FIRST = {"steel": ("d", "n", "count", "cut", "more", "kg", "form"),
         "sizes": ("d", "steel", "long", "bars", "more"),
         "concrete": ("name", "fck", "volume", "more"),
         "forms": ("name", "area")}
#: The height of the title of a table and of a row with a bent bar, mm.
TITLE, BENT = 6.4, 8.2


def look_of(comp) -> dict:
    return {**LOOK, **(getattr(comp, "look", None) or {})}


def real_storeys(s) -> list:
    """The storeys of the work: not the landings between two of them, that
    have the name of their height, nor what slopes, from the lowest."""
    return sorted((st for st in s.storeys if st.flat and not re.match(
        r"[+±−-]\s*\d", st.name)), key=lambda st: st.z)


def weight(d: float) -> float:
    """Kilos of a metre of bar of ``d`` mm."""
    return STEEL * nbr6118.area(d / 1000)


# ---- what they say ---------------------------------------------------------------------------

def _scope(comp, table: dict) -> list:
    """The drawings of its sheet a table reads: all of them, or those of some
    kinds or storeys."""
    kinds, storeys = table.get("kinds"), table.get("storeys")
    return [d for d in comp.drawings if d.role == "drawing" and not d.hidden
            and (not kinds or d.key and d.key[0] in kinds) and (
                not storeys or len(d.key) > 2 and d.key[2] in storeys)]


def _amount(value: float, places: int = 2) -> str:
    """With all its places, one number under another."""
    from core.units import localized
    return localized(f"{value:.{places}f}")


def _live(comp, table: dict, look: dict) -> tuple:
    """``(columns, rows)``: a row is the name of a piece, or its cells; what
    is under the last line begins with ``Total``."""
    what, more = table["what"], 1 + look["waste"]
    cols = columns_of(table, look)
    items, out = _scope(comp, table), []

    def put(cells: dict) -> None:
        out.append([cells.get(c, "") for c in cols])
    if what == "steel":
        some = [d for d in items if d.steel]
        for d in some:
            if len(some) > 1:
                out.append(re.sub(r" \(\d[\dx.,]*\)", "", d.title))
            for r in d.steel:
                long = r["total"] / 100
                # A girder of trussed bars goes by its name.
                truss = r.get("tag", "").startswith("TR ")
                put({"d": r["tag"] if truss else f"{num(r['d'])} mm",
                     "steel": r["steel"],
                     "n": r["n"], "count": r["count"], "cut": cut_text(r),
                     "total": _amount(long), "more": _amount(long * more),
                     "kg": _amount(long * more * weight(r["d"])),
                     "form": r})
    elif what == "sizes":
        by: dict = defaultdict(float)
        for d in items:
            for r in d.steel:
                by[r["d"], r["steel"]] += r["total"] / 100
        whole = [0, 0.0]
        for (d, steel), long in sorted(by.items()):
            bars = math.ceil(long * more / look["bar"] - 1e-9)
            kg = long * weight(d)
            whole = [whole[0] + bars, whole[1] + kg]
            put({"d": f"{num(d)} mm", "steel": steel, "long": _amount(long, 0),
                 "bars": bars, "kg": _amount(kg, 1),
                 "more": _amount(kg * more, 1)})
        if by:
            put({"bars": whole[0], "kg": _amount(whole[1], 1),
                 "more": _amount(whole[1] * more, 1)})
            out[-1][0] = tr("Total")
    else:
        at = 2 if what == "concrete" else 3
        by = defaultdict(float)
        for d in items:
            for row in d.amounts:
                by[row[0], row[1]] += float(row[at])
        by = {k: v for k, v in by.items() if v > 1e-9}
        rows = [*by.items(), *([((tr("Total"), None), sum(by.values()))]
                               if len(by) > 1 else ())]
        for (name, fck), value in rows:
            put({"name": name, "fck": f"C{fck}" if fck else "",
                 "volume": _amount(value), "area": _amount(value),
                 "more": _amount(value * more)})
    return cols, out


def columns_of(table: dict, look: dict) -> list:
    """The columns of a table: its own, those of the standard of the user, or
    those of the program."""
    what = table["what"]
    return [c for c in table.get("columns") or look["columns"].get(what)
            or FIRST[what] if c in COLUMNS[what]]


def rows_of(comp, what: str) -> list:
    """The rows of a table that reads the drawings of its sheet."""
    return _live(comp, {"what": what}, look_of(comp))[1]


def heads(what: str, cols, look: dict) -> tuple:
    """The words over the columns and how wide each is, as parts."""
    have = COLUMNS[what]
    return [tr(have[c][0], p=num(look["waste"] * 100), b=num(look["bar"]))
            for c in cols], [have[c][1] for c in cols]


def fixed(whole, what: str) -> dict:
    """A table of the work: ``{head, widths, rows}``."""
    from core import calc_report, calc_sheets
    c = whole.criteria
    if what in ("kinds", "storeys"):
        from core.calc_plans import SORTS
        names = {k: tr(words) for k, _c, words in SORTS}
        got: dict = defaultdict(lambda: [0.0, 0.0, 0.0])
        order = [""]
        if what == "storeys":
            zs = [(st.z, st.key) for st in whole.structure.storeys]
            named = [(st.z, st.key) for st in real_storeys(whole.structure)]
            into = {k: next((n for h, n in named if h > z - .05),
                            named[-1][1] if named else k) for z, k in zs}
            order += [k for _z, k in named]
        for r in calc_report.amounts(whole):
            key = r["kind"] if what == "kinds" else into.get(r["storey"], "")
            for i, k in enumerate(("volume", "forms", "kg")):
                got[key][i] += float(r[k])
        keys = [k for k in (names if what == "kinds" else order) if k in got]
        rows = [[names[k] if what == "kinds" else whole.storeys.get(k)
                 or tr("Foundation"), *_mass(got[k])] for k in keys]
        rows.append([tr("Total"), *_mass([sum(got[k][i] for k in keys)
                                          for i in range(3)])])
        return {"head": [tr("Piece") if what == "kinds" else tr("Storey"),
                         tr("Concrete (m³)"), tr("Formwork (m²)"), tr(
                             "Steel (kg)"), "kg/m³"],
                "widths": [34, 20, 20, 20, 14], "rows": rows}
    if what == "work":
        by: dict = defaultdict(float)
        for sets in whole.sets.values():
            for s in sets:
                by[round(s.diameter * 1000, 1), s.grade] += s.weight
        rows = [[f"{num(d)} mm", steel, _amount(kg / weight(d), 0),
                 _amount(kg, 0)] for (d, steel), kg in sorted(by.items())]
        rows.append([tr("Total"), "", "", _amount(sum(by.values()), 0)])
        return {"head": [tr("Diameter (ø)"), tr("Steel"), tr("Length (m)"),
                         tr("Weight (kg)")], "widths": [20, 16, 20, 20],
                "rows": rows}
    if what == "blinding":
        from core import calc_drawings
        cubic = calc_drawings.lean(whole)
        t = num(c["blinding"] * 100)
        return {"head": [tr("Piece"), tr("Volume (m³)")], "widths": [40, 24],
                "rows": [[tr("Under the foundations, {t} cm", t=t),
                          _amount(cubic)]] if cubic else []}
    if what == "covers":
        return {"head": [tr("Piece"), tr("Cover (cm)")], "widths": [24, 20],
                "rows": [[tr(words), num(c.cover(k) * 100)]
                         for k, words in c.told()]}
    if what == "materials":
        from core import calc_criteria
        some = [c.concrete(k) for k, _w in c.told()]
        steels = sorted({s for use in c["bars"].values() for s, _d in use},
                        reverse=True)
        return {"head": [tr("Property"), tr("Value")], "widths": [26, 20],
                "rows": [["fck", ", ".join(sorted({f"{x.grade} MPa"
                                                   for x in some}))],
                         ["Ecs", ", ".join(sorted({num(x.ecs / 1e6, 1)
                                                   for x in some})) + " GPa"],
                         [tr("Steel"), ", ".join(steels)],
                         [tr("Exposure class"), calc_criteria.class_name(
                             c["exposure"])]]}
    sizes = sorted({(round(d * 1000, 1), s) for use in c["bars"].values()
                    for s, d in use})
    if what == "pins":
        return {"head": ["ø (mm)", *(num(d) for d, _s in sizes)],
                "widths": [26, *[15] * len(sizes)], "rows": [
                    [tr(words), *(num(pin(s, d / 1000) * 100)
                                  for d, s in sizes)] for words, pin in (
                        ("Hook", nbr6118.pin),
                        ("Stirrup", nbr6118.stirrup_pin))]}
    if what == "laps":
        mix = c.concrete("beam")

        def up(v):
            return num(math.ceil(v * 20 - 1e-6) * 5, 0)
        rows = []
        for words, good, press in (("Pulled, good bond", True, False), (
                "Pulled, poor bond", False, False), ("Pressed", True, True)):
            rows.append([tr(words)])
            for d, s in sizes:
                lb = nbr6118.basic_anchorage(mix, s, d / 1000, good)
                rows[-1].append(up(nbr6118.compression_lap(lb, d / 1000)
                                   if press else nbr6118.tension_lap(
                                       lb, d / 1000, 1.0)))
        return {"head": ["ø (mm)", *(num(d) for d, _s in sizes)],
                "widths": [26, *[15] * len(sizes)], "rows": rows}
    if what == "symbols":
        return {"head": [tr("Words on the drawing"), tr("What they say")], "widths": [
            40, 90], "rows": [
                ["30 N3 ø10 c/20 C=691", tr(
                    "30 bars, number 3, ø10 mm, 20 cm apart, 691 cm each")],
                ["20 N12 2 ø16 c/N C=448", tr(
                    "20 bars in all, number 12, 2 of ø16 mm in each rib, "
                    "448 cm each")],
                ["57 | 118", tr("how far to each side of the axis of the "
                                "beam, cm")]]}
    return {"head": [], "widths": [], "rows": calc_sheets.notes_of(c)}


def _mass(v) -> list:
    return [_amount(v[0], 1), _amount(v[1], 0), _amount(v[2], 0),
            _amount(v[2] / v[0], 0) if v[0] > 1e-9 else "—"]


# ---- how they are drawn ------------------------------------------------------------------------

def title_of(table: dict) -> str:
    return table.get("title") or tr({**LIVE, **FIXED}[table["what"]])


def _read(comp, table: dict, look: dict) -> tuple:
    """``(heads, widths, rows, which column is the form)``."""
    if table["what"] in LIVE:
        cols, rows = _live(comp, table, look)
        words, widths = heads(table["what"], cols, look)
        return words, widths, rows, cols.index("form") if "form" in cols \
            else None
    return table.get("head") or [], table.get("widths") or [], table.get(
        "rows") or [], None


def _high(row, form, look: dict) -> float:
    if form is None or isinstance(row, str):
        return look["row"]
    bent = len(row[form].get("form") or ()) > 2
    return max(look["row"], BENT) if bent else look["row"]


def _over(words, widths, w: float) -> float:
    """The height of the heads, of one or two lines."""
    two = any(len(_broken(t, w * v / max(sum(widths), 1e-9) - .8)) > 1
              for t, v in zip(words, widths))
    return 8.8 if two else 6.0


def _broken(words: str, wide: float) -> list:
    return wrapped(words, 2.0, wide)[:2] if text_width(
        words, 2.0, True) > wide else [words]


def split(comp, table: dict, w: float, most: float) -> list[float]:
    """The heights of the parts a long table is drawn in, none higher than
    ``most``."""
    look = look_of(comp)
    if table["what"] == "notes":
        return [_notes_high(table, w)]
    words, widths, rows, form = _read(comp, table, look)
    top = TITLE + _over(words, widths, w)
    out, at = [], top
    for i, r in enumerate(rows):
        # The name of a piece is not left alone at the foot.
        need = _high(r, form, look) + (_high(rows[i + 1], form, look)
                                       if isinstance(r, str) and i + 1
                                       < len(rows) else 0.0)
        if at + need > most + 1e-6 and at > top:
            out.append(at)
            at = top
        at += _high(r, form, look)
    return [*out, at]


def _part(comp, item, rows, form, look: dict, top: float) -> list:
    """The rows of its part: a table too long goes on in the next of its
    ``flow``, in their order."""
    flow = item.table.get("flow")
    if not flow:
        return rows
    some = sorted((d for d in comp.drawings if d.role == "table"
                   and d.table.get("flow") == flow and not d.hidden),
                  key=lambda d: d.table.get("part", 0))
    i = 0
    for d in some:
        last, at, first = d is some[-1], top, i
        while i < len(rows):
            need = _high(rows[i], form, look) + (
                _high(rows[i + 1], form, look) if isinstance(rows[i], str)
                and i + 1 < len(rows) else 0.0)
            if not last and at + need > _size(d)[1] + .05 and i > first:
                break
            at += _high(rows[i], form, look)
            i += 1
        if d is item:
            return rows[first:i]
    return []


def _size(item) -> tuple:
    """The room a table has in its item."""
    x, y = item.inset or (0, 0)
    return item.w_mm - 2 * x, item.h_mm - 2 * y


def strokes(comp, item) -> list:
    """A table from its upper left corner."""
    look, table, (w, tall) = look_of(comp), item.table, _size(item)
    d = Draft()
    if table["what"] == "notes":
        return _notes(d, table, w)
    words, widths, rows, form = _read(comp, table, look)
    top = TITLE + _over(words, widths, w)
    rows = _part(comp, item, rows, form, look, top)
    title = title_of(table) + (f" ({tr('cont.')})" if table.get("part")
                               else "")
    d.box(0, 0, w, TITLE, look["head"], .1, look["head"])
    size = min(3.0, 3.0 * (w - 4) / max(text_width(title, 3.0, True), 1e-6))
    d.text(w / 2, TITLE / 2 + size / 2, title, size, look["words"], "center",
           True)
    k = w / max(sum(widths), 1e-9)
    at = np.concatenate([[0.0], np.cumsum([v * k for v in widths])])
    for i, t in enumerate(words):
        some = _broken(t, widths[i] * k - .8)
        for j, line in enumerate(some):
            fit = min(2.0, 2.0 * (widths[i] * k - .8) / max(text_width(
                line, 2.0, True), 1e-6))
            d.text((at[i] + at[i + 1]) / 2, TITLE + (top - TITLE) / 2 + 1
                   + (j - (len(some) - 1) / 2) * 2.8, line, fit, INK,
                   "center", True)
    d.line(0, top, w, top, INK, .25)
    # Grown longer than its room, all of it is drawn smaller.
    whole = sum(_high(r, form, look) for r in rows)
    fit = min(1.0, (tall - top + .1) / max(whole, 1e-6)) \
        if table.get("flow") else 1.0
    y, n, high = top, 0, look["text"] * fit
    for r in rows:
        h = _high(r, form, look) * fit
        if isinstance(r, str):
            d.box(0, y, w, h, look["grid"], .1, look["names"])
            size = min(high, high * (w - 3) / max(text_width(
                r, high, True), 1e-6))
            d.text(1.8, y + h / 2 + size / 2, r, size, INK, bold=True)
            y, n = y + h, 0
            continue
        total = r[0] == tr("Total")
        if total:
            d.line(0, y, w, y, INK, .25)
        elif n % 2:
            d.box(0, y, w, h, "", 0, look["every"])
        n += 1
        for i, cell in enumerate(r):
            if i == form:
                _bar(d, at[i], y, widths[i] * k, h, cell)
                continue
            text = str(cell)
            size = min(high, high * (widths[i] * k - .8) / max(text_width(
                text, high, total), 1e-6))
            d.text((at[i] + at[i + 1]) / 2, y + h / 2 + size / 2, text, size,
                   INK, "center", total)
        y += h
        d.line(0, y, w, y, look["grid"], .1)
    for x in at:
        d.line(x, TITLE, x, y, look["grid"], .1)
    return d.marks


def _bar(d: Draft, x: float, y: float, w: float, h: float, r: dict) -> None:
    """A bar with the lengths of its parts, not to scale."""
    p = np.array(r.get("form") or ((0, 0), (1, 0)), float)
    mid = x + w / 2
    if len(p) < 3:
        half = min(w - 8, 20) / 2
        d.line(mid - half, y + h - 1.3, mid + half, y + h - 1.3, BAR, .35)
        d.text(mid, y + h - 1.9, cut_text(r), 1.5, DIM, "center")
        return
    s = np.maximum(np.ptp(p, axis=0), 1e-6)
    room = h - 4.0
    if r.get("closed"):
        wide = max(8.0, min(18.0, room * s[0] / s[1]))
        q = np.column_stack([mid - wide / 2 + p[:, 0] / s[0] * wide,
                             y + 2.9 + p[:, 1] / s[1] * room])
        d.path(q, BAR, .3, True)
        a, b = q.min(0)
        d.line(a, b + .5, a + 1.3, b + 1.8, BAR, .25)
        d.line(a + .5, b, a + 1.8, b + 1.3, BAR, .25)
        d.text(mid, y + 2.3, num(s[0] * 100, 0), 1.5, DIM, "center")
        d.text(q[:, 0].max() + .8, y + h / 2 + 1.2, num(s[1] * 100, 0), 1.5,
               DIM)
        return
    wide = min(w - 12, 18)
    q = np.column_stack([mid - wide / 2 + p[:, 0] / s[0] * wide,
                         y + h - 1.2 - p[:, 1] / s[1] * room])
    d.path(q, BAR, .35)
    long = np.hypot(*np.diff(p, axis=0).T)
    top = int(long.argmax())
    for i, (a, b) in enumerate(zip(q, q[1:])):
        if long[i] < .03:
            continue
        m = (a + b) / 2
        words = num(long[i] * 100, 0)
        if i == top:
            d.text(m[0], m[1] + (-.6 if m[1] > y + h / 2 else 2.0), words,
                   1.5, DIM, "center")
        elif abs(b[1] - a[1]) > 1e-3:
            out = -1 if m[0] < mid else 1
            d.text(m[0] + out * .7, m[1] + .6, words, 1.5, DIM,
                   "left" if out > 0 else "right")


def _lines(table: dict, w: float) -> list:
    return [line for k, n in enumerate(table.get("rows") or ())
            for line in wrapped(f"{k + 1}. {n}", 2.2, w - 8)]


def _notes_high(table: dict, w: float) -> float:
    return 7 + 3.9 * len(_lines(table, w)) + 3


def _notes(d: Draft, table: dict, w: float) -> list:
    d.box(0, 0, w, 7, GRID, .1, "#c9ccce")
    d.text(3, 4.9, title_of(table).upper(), 2.9, INK, bold=True)
    lines = _lines(table, w)
    d.box(0, 7, w, 3.9 * len(lines) + 3, GRID, .15)
    for k, words in enumerate(lines):
        d.text(3, 11.2 + 3.9 * k, words, 2.2, INK)
    return d.marks
