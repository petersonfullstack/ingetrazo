# SPDX-License-Identifier: GPL-3.0-or-later
"""The sheets of the structure: which drawings there are, how they are laid on
the paper one beside the other, the list and the summary of their steel, and
what keeps them up to date with the model. A drawing is one item of a sheet
(:class:`core.composition.DesenhoItem`): it goes whole to another place or
another sheet, and the lists of both follow it."""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import re
import unicodedata
from collections import defaultdict
from types import SimpleNamespace

from core import (beam_drawing, calc_criteria, calc_drawings, calc_plans,
                  calc_slabs, column_drawing, foundation_drawing, sheet_layout,
                  sheet_tables, slab_drawing)
from core.calc_checks import FAIL
from core.composition import (PAPER_SIZES_MM, PT_TO_MM, Cajetin,
                              Composicion, DesenhoItem, FormaItem,
                              cota_line_deg, expand_fields)
from core.drafting import (BAR, DIM, HOOP, INK, THIN, TITLES, Draft, num,
                           scaled, text_width, title_lines)
from core.history import Command
from core.i18n import tr

PAPERS = ("A0", "A1", "A2", "A3")
#: The least paper the sheets go on, mm: the lists and a drawing beside them.
LEAST_PAPER = (290.0, 200.0)
#: The margins — left, where it is bound, top, right and bottom —, mm
#: (NBR 16752:2020, as ISO 5457).
MARGINS = (20.0, 10.0, 10.0, 10.0)
#: The column of the tables and the title block at the right of a sheet, that
#: of the steel beside it, the room between drawings and, on older sheets, over
#: each for its title, mm.
SIDE, STEEL_WIDE, GAP, OVER = 180.0, 160.0, 12.0, 15.0
#: What a drawing has around it in its cell, and under it for its title, mm.
AROUND, FOOT = 5.0, 24.0
#: A sheet with less than this for its drawings has the steel over the title
#: block, mm.
WIDE = 600.0
#: The title block, mm: as wide as that of NBR 16752:2020 (ISO 7200).
BLOCK = (180.0, 86.0)
#: What may be drawn, in the order of the sheets: ``{key: words}``.
KINDS = {"general": "General view", "forms": "Formwork plans", "cuts": "Formwork sections",
         "foundation": "Plan of the foundation",
         "footings": "Foundations", "columns": "Structural columns",
         "beams": "Beams", "slabs": "Slabs", "walls": "Concrete walls",
         "stairs": "Stairs", "loads": "Plans of the loads",
         "isolines": "Lines of equal value",
         "details": "Typical details"}
#: Those that are drawn when the user says nothing.
FIRST = tuple(k for k in KINDS if k not in ("loads", "isolines", "details"))
#: The tables a sheet made by the program may have.
LISTED = {k: words for k, words in {**sheet_tables.LIVE,
                                    **sheet_tables.FIXED}.items()}
#: What the strokes of each colour are.
ROLES = {"outline": INK, "bars": BAR, "stirrups": HOOP, "dimensions": DIM,
         "thin": THIN}
#: The fields a title block of the user may have, by the row of
#: :attr:`core.composition.Cajetin.campos` they are filled from.
FIELDS = {"projeto": 1, "project": 1, "numero": 2, "number": 2, "folha": 2,
          "prancha": 2, "desenho": 3, "titulo": 3, "drawing": 3, "escala": 4,
          "scale": 4, "engenheiro": 5, "responsavel": 5, "engineer": 5,
          "crea": 6, "revisao": 7, "revision": 7, "data": 8, "date": 8}
#: The most water by mass of cement, of reinforced concrete, by class of
#: exposure (NBR 6118:2023, Table 7.1).
WET = {1: .65, 2: .60, 3: .55, 4: .45}
#: The room of the warning over a drawing, mm.
STAMP = 8.5
#: The lines between the cells of a sheet.
DASHED = "#7c8286"


# ---- what there is to draw ------------------------------------------------------------------------------

def size_of(paper: str) -> tuple[float, float]:
    """A paper, mm, as it lies: by its name, or ``900x420``."""
    if paper in PAPER_SIZES_MM:
        h, w = sorted(PAPER_SIZES_MM[paper])
        return w, h
    w, _, h = paper.partition("x")
    return float(w), float(h)


def paper_of(comp) -> str:
    """The paper of a sheet; one too small for the lists: A1."""
    w, h = comp.page_size_mm()
    if w < LEAST_PAPER[0] or h < LEAST_PAPER[1]:
        return "A1"
    return comp.paper if comp.paper in PAPERS and comp.landscape \
        else f"{w:g}x{h:g}"


class _Page:
    """Where things go on a paper: its margins, the title block — at the
    lower right, or along the foot when it is a wide one — and, over it, the
    tables."""

    def __init__(self, paper: str, sheet: dict) -> None:
        self.w, self.h = size_of(paper)
        left, top, right, bottom = self.sides = tuple(
            sheet.get("margins") or MARGINS)
        block = sheet.get("block") or {}
        self.block = bw, bh = (block["w"], block["h"]) if block else BLOCK
        self.strip = bw > max(SIDE, .45 * (self.w - left - right))
        #: The column of the tables, and how high it is.
        self.column = SIDE if self.strip else max(SIDE, bw)
        self.lists = self.h - top - bottom - bh
        #: Where the drawings go.
        self.board = (self.w - left - right - self.column,
                      self.h - top - bottom - (bh if self.strip else 0.0))

    @property
    def room(self) -> tuple:
        """The width and the height a drawing may have."""
        w, h = self.board
        return w - 2 * AROUND - STEEL_WIDE * (w >= WIDE), h - FOOT


def room_of(paper: str, sheet: dict | None = None) -> tuple:
    """The width and the height a drawing may have on a sheet."""
    return _Page(paper, sheet or {}).room


def has_room(paper: str, sheet: dict) -> bool:
    """Whether a paper, its margins and its title block leave room for the
    lists and for a drawing."""
    page = _Page(paper, sheet)
    return page.lists >= 60 and min(page.room) >= 60 and page.block[0] \
        <= page.w - page.sides[0] - page.sides[2] + 1e-6


def chosen(whole, name: str | None = None, storey: str | None = None
           ) -> bool:
    """Whether a piece or a storey is of those the user wants drawn."""
    only = whole.sheet.get("only") or {}
    storeys, names = only.get("storeys"), only.get("pieces")
    if storeys and storey in whole.storeys and storey not in storeys:
        return False
    return not names or name is None or name.casefold() in {
        n.casefold() for n in names}


def drawings(whole, s, kinds, paper: str, three: bool = True,
             keys=None, scale: int = 0) -> list:
    """The drawings of some kinds: ``[(kind, storey, Drawing)]``. ``keys``:
    only those. One that does not fit on the paper is made again smaller.
    How they are to be is in :attr:`core.calc_design.Whole.sheet`; at a
    ``scale`` of their own, as large as they come out."""
    look = {k: v for k, v in whole.sheet.items() if k in calc_drawings.USUAL}
    if scale:
        look["scales"] = {**(look.get("scales") or {}), **{
            k: scale for k in kinds}}
        paper = "9000x9000"
    kept = calc_drawings.LOOK.set(look)
    try:
        return _drawings(whole, s, kinds, paper, three, keys)
    finally:
        calc_drawings.LOOK.reset(kept)


def _drawings(whole, s, kinds, paper: str, three: bool, keys) -> list:
    whole_room = room_of(paper, whole.sheet)
    out = []

    def add(sort, words, make) -> None:
        for part in (1.0, .85, .7, .55, .4):
            some = make(tuple(v * part for v in whole_room))
            if all(d.w <= whole_room[0] + .1 and d.h <= whole_room[1] + .1
                   for d in some):
                break
        out.extend((sort, words, d) for d in some)

    def asked(*key) -> bool:
        return keys is None or any(k[:len(key)] == key for k in keys)

    if "general" in kinds and asked("general"):
        out.append(("general", "", calc_drawings.Drawing((
            "general", "", "", 0), tr(KINDS["general"]), "", [], 0, 0)))

    def once(g) -> list:
        """A piece of a typical storey and the same one in those tied to it;
        none for these, drawn with it."""
        same = [o for o in whole.same(g) if o.of is not None]
        return same if same and same[0] is g else []
    floors = sheet_tables.real_storeys(s)
    for kind, draw in (("forms", calc_drawings.forms), ("loads",
                                                        calc_plans.loads)):
        for st in s.storeys if kind in kinds else ():
            first, *others = typical(whole, st.key)
            if kind == "forms" and not (st.flat and any(
                    x.storey == st.key for x in s.panels) or st in floors):
                continue                  # a landing, a ramp
            if not st.alone and asked(kind, st.name, st.key) and (
                    keys is not None or chosen(whole, storey=st.key)) \
                    and first == st.key:
                at = len(out)
                add(kind, st.name, lambda room, st=st, draw=draw:
                    draw(whole, s, st, room))
                if others:
                    _of_all(whole, out[at:], [first, *others])
    if "cuts" in kinds and asked("cuts"):
        add("cuts", "", lambda room: calc_drawings.sections(
            # The model in 3D goes under them.
            whole, s, (room[0], room[1] * (.7 if "general" in kinds else 1))))
    if "foundation" in kinds and asked("foundation"):
        add("foundation", "", lambda room: foundation_drawing.drawings(
            whole, s, room))
    groups: dict = defaultdict(list)
    for g in whole.groups:
        # What is on a sheet already is made again whatever is chosen now.
        if g.of is None or keys is None and not chosen(whole, g.name,
                                                       g.storey) \
                or g.kind in ("beams", "slabs", "stairs") and not once(g):
            continue
        if any(whole.sets.get(n) for n in g.pieces):
            groups[g.kind].append(g)
        if g.kind == "slabs":             # what it is asked, bars or not
            groups["isolines"].append(g)
    for same in calc_drawings.alike_bases(whole, groups["footings"]) \
            if "footings" in kinds else ():
        if not any(asked(g.kind, g.name, g.storey) for g in same):
            continue
        g, at = same[0], len(out)
        kind = getattr(g.of, "kind", "")
        add("footings", "", (lambda room, g=g: calc_drawings.mat(
            whole, g, s, room)) if kind == "raft" else (
                lambda room, g=g: calc_drawings.base(whole, g, room, three)))
        if len(same) > 1:
            _of_all(whole, out[at:], [], same, named=False)
            words = " = ".join([g.name, *(o.name.rpartition(" ")[2]
                                          for o in same[1:])])
            for _k, _f, d in out[at:]:
                d.title = d.title.replace(g.name, words, 1)
                d.amounts = [(a[0].replace(g.name, words, 1), *a[1:])
                             for a in d.amounts]
    if "columns" in kinds and asked("columns"):
        # Those alike first, and then those asked: one is drawn with all of
        # its like.
        some = [g for g in groups["columns"] if asked("columns", g.name)
                or chosen(whole, g.name)]
        for level in column_drawing.levels(whole, some):
            out += [("columns", column_drawing.words_of(level), d)
                    for d in column_drawing.drawings(whole, level, whole_room)
                    if _any_asked(asked, some, d)]

    def repeated(some: list, at: int) -> None:
        same = [once(g) for g in some]
        if len(same[0]) > 1:
            _of_all(whole, out[at:], [o.storey for o in same[0]], [
                o for row in same for o in row], len(same[0]))
    floor: dict = defaultdict(list)
    for g in groups["beams"] if "beams" in kinds else ():
        floor[g.storey, len(once(g))].append(g)
    order = {st.key: k for k, st in enumerate(s.storeys)}
    for (storey, _n), mine in sorted(floor.items(), key=lambda r: order.get(
            r[0][0], 99)):
        if keys is not None and not any(asked("beams", g.name, storey)
                                        for g in mine):
            continue
        for some in beam_drawing.alike(whole, mine):
            at = len(out)
            add("beams", whole.storeys.get(storey, ""),
                lambda room, some=some: beam_drawing.beam(
                    whole, some, room, three))
            repeated(some, at)
    for g in groups["slabs"] if "slabs" in kinds else ():
        if asked(g.kind, g.name, g.storey):
            at = len(out)
            add("slabs", whole.storeys.get(g.storey, ""),
                lambda room, g=g: slab_drawing.slab(whole, g, s, room))
            repeated([g], at)
    for kind, draw in (("walls", calc_drawings.wall),
                       ("stairs", calc_drawings.base)):
        for g in groups[kind] if kind in kinds and asked(kind) else ():
            if asked(g.kind, g.name, calc_drawings.place_of(g)) \
                    or kind == "walls" and chosen(whole, g.name):
                at = len(out)
                add(kind, "", lambda room, g=g, draw=draw: draw(
                    whole, g, room, three))
                repeated([g], at)
    _as_one(out, "walls")
    out = [r for r in out if r[0] != "walls" or _any_asked(
        asked, groups["walls"], r[2])]
    for g in groups["isolines"] if "isolines" in kinds else ():
        storey = whole.storeys.get(g.storey, "")
        maps = [m for m in calc_plans.MAPS if (
            m in maps_of(whole) if keys is None else asked(
                "isolines", storey, g.storey, m))]
        if maps:
            add("isolines", storey, lambda room, g=g, maps=maps:
                calc_plans.isolines(whole, g, s, room, maps))
    if "details" in kinds and (keys is None or asked("details")):
        out += [("details", "", d) for d in _details(whole)
                if asked("details", d.key[1], d.key[2])]
    return out


def typical(whole, storey: str) -> list:
    """A storey and those that are one with it, the one they copy first: all
    that is on each of them is tied (:meth:`core.calc_design.Whole.same`)."""
    some = [[o.storey for o in whole.same(g)] for g in whole.groups
            if g.kind in ("beams", "slabs") and g.storey == storey]
    return some[0] if some and all(len(r) > 1 and r == some[0]
                                   for r in some) else [storey]


def _named(whole, storeys: list) -> str:
    """Storeys in a few words: ``N2 to N9``."""
    names = [whole.storeys.get(k, "") or k for k in dict.fromkeys(storeys)
             if k]
    return "".join(names) if len(names) < 2 else tr(
        "{first} to {last}", first=names[0], last=names[-1])


def _any_asked(asked, groups, d) -> bool:
    """Whether a drawing is of one of the pieces asked."""
    return any(asked(g.kind, g.name) for g in groups
               if set(g.pieces) & set(d.pieces))


def _as_one(rows: list, sort: str) -> None:
    """Drawings of some pieces that are the same: one, of them all."""
    first: dict = {}
    for row in [r for r in rows if r[0] == sort]:
        d = row[2]
        was = first.setdefault(json.dumps([round(d.w), round(d.h), d.scale, [
            [r["d"], r["count"], r["cut"], r["total"]] for r in d.steel]]), d)
        if was is d or not d.steel:
            continue
        rows.remove(row)
        name, *size = was.title.split(" (", 1)
        was.title = " (".join((f"{name} = {d.key[1]}", *size))
        was.steel = [{**a, "count": a["count"] + b["count"], "total": a[
            "total"] + b["total"]} for a, b in zip(was.steel, d.steel)]
        was.amounts = [(was.title, a[1], a[2] + b[2], a[3] + b[3])
                       for a, b in zip(was.amounts, d.amounts)]
        was.pieces = (*was.pieces, *d.pieces)


def _of_all(whole, rows: list, storeys: list, groups=(), many: int = 0,
            named: bool = True) -> None:
    """Drawings of a typical storey are of all of its storeys: their titles
    say so, and their steel and their concrete are of them all."""
    names, many = _named(whole, storeys), many or len(groups) or len(storeys)
    own = whole.storeys.get(storeys[0], "") if storeys else ""
    for _sort, _floor, d in rows:
        d.title = d.title.replace(own, names, 1) if own and names \
            and own in d.title else d.title
        d.title += f" · {many}x" * named
        d.steel = [{**r, "count": r["count"] * many,
                    "total": r["total"] * many} for r in d.steel]
        d.amounts = [(a, b, c * many, e * many) for a, b, c, e in d.amounts]
        if groups and d.pieces:
            d.pieces = tuple(dict.fromkeys(
                [*d.pieces, *(n for g in groups for n in g.pieces)]))


def maps_of(whole) -> tuple:
    return tuple(whole.sheet.get("maps") or ("low_x", "low_y"))


def _details(whole) -> list:
    from core import typical_details
    said = whole.sheet.get("details") or {}
    return typical_details.drawings(whole, said.get("own") or (), [
        k for k in typical_details.DETAILS if k not in (
            said.get("off") or ())])


def undrawn(whole, kinds=tuple(KINDS)) -> list[tuple]:
    """The groups that go on no sheet, and why: ``(kind, name, why)``."""
    out = []
    for g in whole.groups:
        if g.kind not in kinds or g.kind == "footings" and "footings" \
                not in kinds or not chosen(whole, g.name, g.storey):
            continue
        if g.of is None:
            out.append((g.kind, g.name, g.why or tr("not worked out")))
        elif not any(whole.sets.get(n) for n in g.pieces):
            out.append((g.kind, g.name, tr("no bars yet")))
    return out


def item_of(whole, d) -> DesenhoItem:
    """A drawing as an item of a sheet, its title under it, with a warning
    when its piece does not pass."""
    bad = _fails(whole, d.pieces)
    over = AROUND + 1 + STAMP * bool(bad)
    # The tables of a plan say themselves what they are.
    bare = d.key[0] in ("forms", "foundation") and d.key[3] > 0
    wide = max(d.w + 2 * AROUND, 0 if bare else min(
        _title_wide(d.title), 100.0))
    two = not bare and len(title_lines(d.title, wide - AROUND - 12)) > 1
    return DesenhoItem(
        w_mm=round(wide, 2), h_mm=round(d.h + over + (
            AROUND if bare else FOOT - AROUND - 1 + 6.6 * two), 2),
        inset=[AROUND, over], number="—" if bare else "", title=d.title,
        scale=d.scale, marks=d.marks if d.key[:2] == (
            "details", "own") else inked(d.marks, whole.sheet.get(
                "pens")), steel=d.steel, amounts=[
            list(a) for a in d.amounts], key=list(d.key), zones=d.zones,
        pieces=list(d.pieces), sign=sign(whole, d), stamp=tr(
                    "DOES NOT PASS: not to be built") if bad else "")


def stamped(item: DesenhoItem, bad: bool) -> bool:
    """Puts or takes off the warning of a drawing already on a sheet; whether
    anything changed."""
    if bad == bool(item.stamp) or item.role != "drawing":
        return False
    item.stamp = tr("DOES NOT PASS: not to be built") if bad else ""
    by = STAMP if bad else -STAMP
    if item.inset:
        item.inset = [item.inset[0], round(item.inset[1] + by, 2)]
    item.h_mm = round(item.h_mm + by, 2)
    return True


def inked(marks, pens: dict | None) -> list:
    """Strokes with the thickness the user wants of each colour: ``{role:
    part of what it is}``."""
    by = {ROLES[k]: v for k, v in (pens or {}).items() if k in ROLES}
    if not by:
        return marks
    at = {"line": (2, 3), "circle": (4, 5)}
    out = []
    for m in marks:
        where = at.get(m[0])
        if where and m[where[0]] in by:
            m = list(m)
            m[where[1]] = round(m[where[1]] * by[m[where[0]]], 3)
        out.append(m)
    return out


def _title_wide(words: str, height: float = 4.6) -> float:
    return text_width(words, height, face=TITLES) + 20.0


def _fails(whole, pieces) -> bool | None:
    """Whether one of the pieces does not pass; None while it is not
    known."""
    on, known = set(pieces), False
    for g in whole.groups:
        if on & set(g.pieces) and (found := whole.known(g)) is not None:
            known = True
            if found.result == FAIL:
                return True
    return False if known else None


def sign(whole, d) -> str:
    """What a drawing hangs on: the bars and the shape of its pieces; a plan
    or a cut, all it shows; and how the user wants it."""
    if d.pieces:
        rows = [[str(n), whole.marks.get(n, ""), _form(whole, n)]
                for n in sorted(d.pieces)]
    else:
        rows = _shown(whole, *d.key[:4])
    if look := _look(whole, d.key[0]):
        rows.append(look)
    if d.key[0] == "forms" and whole.sheet.get("mask"):
        from core import drawing_masks
        st = next((st for st in whole.structure.storeys
                   if st.key == d.key[2]), None)
        rows.append(drawing_masks.sign(whole.scene, st.level if st else ""))
    return hashlib.sha1(json.dumps(rows).encode()).hexdigest()[:12]


def _look(whole, kind: str) -> list:
    """How a kind of drawing is to be, where it is not as usual."""
    usual, sheet = calc_drawings.USUAL, whole.sheet
    scales = sheet.get("scales") or {}
    plan = kind in ("forms", "cuts", "foundation", "loads", "isolines",
                    "details")
    out = [[k, scales[k]] for k in (kind, *(("section",) if kind == "beams"
                                            else ())) if scales.get(k)]
    out += [[k, sheet[k]] for k in (("below", "coordinates", "mask") if kind
                                    == "forms" else () if plan else (
                                        "pulled", "bends"))
            if sheet.get(k, usual[k]) != usual[k]]
    pens = {k: v for k, v in (sheet.get("pens") or {}).items() if v != 1}
    return out + [["pens", sorted(pens.items())]] * bool(pens)


def _shown(whole, kind: str, name: str, storey: str, part) -> list:
    """Every piece of a plan of the formwork (of a ``storey``), of a cut or of
    the foundation, by where it is and how big, and what comes down on it;
    and what else such a drawing says."""
    if kind == "general":                 # of the whole model
        return sorted([str(n), m] for n, m in whole.marks.items())
    if kind == "details":
        return next(([d.title, d.scale, *d.marks] for d in _details(whole)
                     if tuple(d.key) == (kind, name, storey, part)), [])
    s = whole.structure
    names = s.names()

    def r(v):
        v = v.tolist() if hasattr(v, "tolist") else v
        return [r(x) for x in v] if isinstance(v, (list, tuple)) else round(
            float(v), 3) + 0.0
    rows = []
    st = next((st for st in s.storeys if st.key == storey), None)
    for c in s.read.columns if kind != "foundation" else ():
        if st is None or c.z[0] - .10 < st.z <= c.z[1] + .10:
            rows.append(["c", names.get(c.id, ""), r([
                *c.at, c.turn, *c.z, *c.section.size])])
    for b in s.read.beams if kind != "foundation" else ():
        if st is None or any(b is o or b.id == o.id for o in st.beams):
            rows.append(["b", names.get(b.id, ""), r([*b.path, b.z,
                                                      b.section.size])])
    for p in s.panels if kind != "foundation" else ():
        if st is None or p.storey == st.key:
            rows.append(["s", p.name, r([
                *p.area.exterior.coords, *(q for i in p.slab.outline.interiors
                                           for q in i.coords)]),
                         r([p.slab.top, p.slab.thickness, *p.slab.slope])])
    if kind == "cuts":
        rows += [["w", w.name, r([w.a, w.b, w.z, w.thickness])]
                 for w in s.shells]
    if kind in ("cuts", "foundation"):
        for g in whole.groups:
            b = g.of
            if g.kind != "footings" or b is None:
                continue
            row = ["f", g.name, r([list(q) for ring in calc_drawings.outlines(
                g)[0] for q in ring]), r(b.z)]
            if kind == "foundation":
                row.append([[q.name, r(q.rare.max(0)), r(q.rare.min(0)), r(
                    q.dead)] for q in getattr(b, "posts", ())])
            rows.append(row)
    if kind == "foundation":              # and the beams that tie them
        rows += [["b", names.get(b.id, ""), r([*b.path, b.z, b.section.size])]
                 for b in foundation_drawing.ground_beams(s, [
                     g for g in whole.groups if g.kind == "footings"
                     and g.of is not None])]
    if kind == "loads" and st is not None:
        rows += calc_plans.said_of(s, st)
    if kind == "isolines":
        rows += [["m", f.name, r(at), [r(float(x)) for x in v]]
                 for g in whole.groups if g.kind == "slabs"
                 and g.storey == storey and g.of is not None
                 for f, at, v in calc_slabs.mapped(g.of, None, part)]
    return rows


def _form(whole, n: int) -> str:
    m = whole.members.all.get(n)
    return "" if m is None else repr([getattr(m, k, None) for k in (
        "at", "along", "turn", "size", "z", "length", "width", "height",
        "rise", "boundary")])


# ---- side by side on the paper ---------------------------------------------------------------------------

def laid(rows, paper: str, whole, prefix: str = "EST", first: int = 1,
         by=("", ""), notes=(), views: bool = True, taken=()
         ) -> list[Composicion]:
    """The sheets of some drawings (:func:`drawings`), each with what goes
    together (:mod:`core.sheet_themes`) and, with ``views``, the model in 3D;
    more than one when they do not fit. They are numbered from ``first`` on,
    but for the numbers ``taken``."""
    from core import sheet_themes
    numbers = (n for n in itertools.count(first) if n not in taken)
    page = _Page(paper, whole.sheet)
    boxes = sheet_layout.boxes(whole) if views else []
    out: list[Composicion] = []
    for theme in sheet_themes.themes(whole, rows):
        for k, (blocks, steel) in enumerate(_pages(
                whole, theme, paper, page, boxes)):
            words = theme.words + (f" ({tr('cont.')})" if k else "")
            comp = empty(paper, prefix, next(numbers), words, by,
                         whole.sheet)
            _filled_in(comp, whole, page, theme, blocks, steel, boxes, notes)
            out.append(comp)
    counted(out)
    return out


def _pages(whole, theme, paper: str, page: _Page, boxes: list) -> list:
    """What goes on each sheet of a theme: ``[(cells, (columns of steel, all
    of it in them?))]``."""
    def cell(row) -> sheet_layout.Block:
        item = item_of(whole, row[2])
        return sheet_layout.Block(item.w_mm, item.h_mm, item)

    def seen(view, w, h) -> list:
        return [sheet_layout.Block(w, h, view)] if any(
            sheet_layout.within(view.spec, *b) for b in boxes) else []
    steps = [[*seen(*view), *map(cell, some)] for view, some in theme.steps]
    units = steps or [[b] for b in map(cell, theme.rows)]
    extra = [b for v in theme.views for b in seen(*v)]

    def placed(some: list, more=()) -> tuple | None:
        return _placed(paper, page, [*some, *([b] for b in more)],
                       bool(steps), theme)
    if not units and not extra:
        return []
    for part in (1.0, .8, .65):
        small = [sheet_layout.Block(b.w * part, b.h * part, b.item)
                 for b in extra]
        if got := placed(units, small):
            return [got]
    out, left = [], list(units)
    while left:
        n = next((n for n in range(len(left), 0, -1) if placed(left[:n])), 0)
        if not n and len(left[0]) > 1:    # a step too large: piece by piece
            left[:1] = [[b] for b in left[0]]
            continue
        some, left = left[:max(n, 1)], left[max(n, 1):]
        more = []
        for b in extra:
            if n and placed(some, [*more, b]):
                more.append(b)
        extra = [b for b in extra if not any(b is o for o in more)]
        out.append(placed(some, more) or _alone(page, some[0][0]))
    return out


def _alone(page: _Page, block) -> tuple:
    """A drawing larger than the paper: alone, and said."""
    return [(block, 0.0, 0.0, block.w, block.h)], (0, False)


def _placed(paper: str, page: _Page, units: list, steps: bool, theme
            ) -> tuple | None:
    """The cells of some drawings and of their steel on one sheet, or
    None."""
    comp = Composicion()
    blocks = [b for unit in units for b in unit]
    comp.drawings = [b.item for b in blocks if isinstance(
        b.item, DesenhoItem)]
    wide, high = page.board
    parts = sheet_tables.split(comp, {"what": "steel"}, STEEL_WIDE - 6, high
                               - 8) if weight(comp.drawings) else []
    ways = [(len(parts), False)]
    if len(parts) > 1 and parts[-1] < .18 * high:
        ways.append((len(parts) - 1, False))    # the last a little smaller
    if parts and wide < WIDE:             # over the title block, if it fits
        over = sum(h + 4 for h in _side_heights(comp, page, theme))
        long = sheet_tables.split(comp, {"what": "steel"}, page.column - 10,
                                  1e9)[0]
        if over + long + 8 <= page.lists or len(blocks) == 1:
            ways.insert(0, (0, True))
    for many, side in ways:
        free = wide - STEEL_WIDE * many
        if free < max((b.w for b in blocks), default=0.0) and len(blocks) > 1:
            continue
        if steps:
            _in_rows(units, free)
        cells, tall = sheet_layout.arrange(blocks, free, high)
        if cells is not None and tall <= high + .01:
            return [(b, *c) for b, c in zip(blocks, cells)], (many, side)
    if len(blocks) == 1 and blocks[0].w <= wide + .01 \
            and blocks[0].h <= high + .01:
        # Its steel takes what it leaves, smaller.
        many = int((wide - blocks[0].w) // STEEL_WIDE)
        return [(blocks[0], 0.0, 0.0, wide - STEEL_WIDE * many, high)], (
            many, not many)
    return None


def _in_rows(units: list, wide: float) -> None:
    """Steps go one under another, two in a row when they are narrow."""
    row, used = 0, 0.0
    for unit in units:
        w = sum(b.w for b in unit)
        if used and used + w > wide:
            row, used = row + 1, 0.0
        used += w
        for b in unit:
            b.row = f"{row}"


def _side_heights(comp, page: _Page, theme) -> list:
    out = []
    for what in theme.side:
        if what in sheet_tables.LIVE and sheet_tables.rows_of(comp, what):
            out.append(sheet_tables.split(comp, {"what": what}, page.column
                                          - 10, 1e9)[0])
    return out


def _in_cell(item: DesenhoItem, w: float, h: float) -> None:
    """A drawing in the middle of a cell larger than it; tables of a plan, in
    its corner."""
    if item.number != "—":
        free = h - item.h_mm
        item.inset = [round((w - item.w_mm) / 2 + item.inset[0], 2), round(
            item.inset[1] + (free / 2 if free < 60 else 6), 2)]
    item.w_mm, item.h_mm = round(w, 2), round(h, 2)


def _filled_in(comp, whole, page: _Page, theme, blocks: list, steel: tuple,
               boxes: list, notes) -> None:
    """Puts on a sheet its cells, its tables and its notes."""
    left, top, _right, _bottom = page.sides
    wide, high = page.board
    (many, side), n = steel, 0
    edge = wide - STEEL_WIDE * many
    rules = sheet_tables.look_of(comp)["rules"]
    for b, x, y, w, h in sorted(blocks, key=lambda c: (round(c[2]), c[1])):
        rule = "" if not rules else "r" * (x + w < wide - 1) + "b" * (y + h < high - 1)
        if isinstance(b.item, DesenhoItem):
            item = b.item
            bare = item.number == "—"
            n += not bare
            _in_cell(item, w, h)
            item.x_mm, item.y_mm = round(left + x, 2), round(top + y, 2)
            item.number, item.rule = item.number or str(n), rule
            comp.drawings.append(item)
            continue
        n += 1
        frame = sheet_layout.framed(b.item, boxes, left + x, top + y, w, h,
                                    str(n))
        frame.rule = rule
        comp.frames.append(frame)
    shown = set(LISTED) - set(whole.sheet.get("no_lists") or ())
    if "steel" not in shown:
        many, side = 0, False
    title = (lambda what: f"{tr(LISTED[what])} · {theme.short}"
             if theme.short else tr(LISTED[what]))
    for k in range(many):
        item = table_of(whole, "steel", left + edge + STEEL_WIDE * k, top,
                        STEEL_WIDE, high, title=title("steel"), flow="steel",
                        part=k)
        item.inset, item.rule = [3.0, 4.0], "l" * bool(k and rules)
        comp.drawings.append(item)
    _side(comp, whole, page, [*theme.side, *["steel"] * side], shown, title,
          notes)
    x = left + wide
    comp.shapes.append(FormaItem(
        kind="linea", x_mm=x, y_mm=top, w_mm=0.0, h_mm=high, stroke_mm=.35,
        color=INK, list_name=tr("Edge of the tables")))
    _scaled(comp)


#: The tables at the foot of their column, from the title block up: of those
#: together, side by side.
FOOT_TABLES = (("notes",), ("covers", "materials"), ("pins",), ("laps",))


def _side(comp, whole, page: _Page, whats: list, shown: set, title, notes
          ) -> None:
    """The column of the tables: those of the sheet from the top, those of
    the work on the title block, while there is room."""
    left, top, right, _bottom = page.sides
    x, w = page.w - right - page.column + 5, page.column - 10
    y, end = top + 4, top + page.lists - 4
    for what in whats:
        if what not in shown or what in sheet_tables.LIVE \
                and not sheet_tables.rows_of(comp, what):
            continue
        item = table_of(whole, what, x, y, w, 10)
        if what in sheet_tables.LIVE or what == "blinding":
            item.table["title"] = title(what)
        if not item.table.get("rows", True):
            continue
        h = sheet_tables.split(comp, item.table, w, 1e9)[0]
        if what == "steel":               # the last: what is left
            h = min(h, end - y)
            item.table["flow"] = "steel"
        elif y + h > end + .1:
            continue
        item.h_mm = round(h, 2)
        comp.drawings.append(item)
        y += h + 6
    rows, free = [], end - y
    for some in FOOT_TABLES:
        some = [k for k in some if k in shown and (k != "notes" or notes)]
        each = (w - 4 * (len(some) - 1)) / max(len(some), 1)
        row = [table_of(whole, k, x + (each + 4) * i, 0, each, 0, foot=True)
               for i, k in enumerate(some)]
        for item in row:
            item.h_mm = round(sheet_tables.split(comp, item.table, each,
                                                 1e9)[0], 2)
        h = max((item.h_mm for item in row), default=0.0)
        if row and h <= free:
            rows.append((h, row))
            free -= h + 4
    y = end
    for h, row in reversed(rows):
        for item in row:
            item.y_mm = round(y - h, 2)
        comp.drawings += row
        y -= h + 4


def _scaled(comp) -> None:
    """The scales of its drawings, in its title block."""
    scales = sorted({x for d in comp.drawings if d.scale
                     for x in d.scale.split(" / ")},
                    key=lambda t: float(t[2:]))
    comp.cajetin.campos[4][1] = tr("as said") if len(scales) > 3 \
        else " / ".join(scales) or tr("not to scale")


def block_scale(comp) -> None:
    """The scale in the title block follows what is on the sheet, unless the
    user wrote another thing."""
    c = comp.cajetin
    if c is None or c.layout != "structure" or len(c.campos) < 5:
        return
    was = str(c.campos[4][1])
    if was in ("", tr("as said"), tr("not to scale")) or re.fullmatch(
            r"1:[\d.]+( / 1:[\d.]+)*", was):
        if any(d.role in ("drawing", "view") for d in comp.drawings) \
                or comp.frames:
            _scaled(comp)
        else:
            c.campos[4][1] = ""


_NUMBER = re.compile(r"(.*-)(\d+)(?:/\d+)?$")


def counted(comps) -> None:
    """The number of each sheet says how many there are."""
    some = [(c.cajetin.campos[2], m) for c in comps if c.cajetin is not None
            and len(c.cajetin.campos) > 2
            and (m := _NUMBER.match(str(c.cajetin.campos[2][1])))]
    for row, m in some:
        row[1] = f"{m[1]}{m[2]}/{len(some):02d}"


def empty(paper: str, prefix: str, n: int, words: str, by=("", ""),
          sheet: dict | None = None) -> Composicion:
    """A sheet with its title block and nothing drawn; ``by`` is the engineer
    and their number, ``sheet`` how the user wants it."""
    number, sheet = f"{prefix}-{n:02d}", sheet or {}
    page = _Page(paper, sheet)
    _left, _top, right, bottom = page.sides
    comp = Composicion(name=f"{number} {words}", landscape=True, border=True,
                       margin_mm=page.sides[0], margins_mm=[] if len(set(
                           page.sides)) == 1 else list(page.sides))
    comp.made, comp.look = True, dict(sheet.get("look") or {})
    if paper in PAPER_SIZES_MM:
        comp.paper = paper
    else:
        comp.set_custom_page_mm(page.w, page.h)
    w, h, (bw, bh) = page.w, page.h, page.block
    comp.cajetin = Cajetin(
        x_mm=w - right - bw, y_mm=h - bottom - bh, w_mm=bw, h_mm=bh,
        layout="structure", drawn={k: v for k, v in (sheet.get(
            "block") or {}).items() if k in ("marks", "w", "h")}, campos=[
            [tr("Structural Design").upper(), tr(
                "Reinforced concrete · construction drawings")],
            [tr("PROJECT"), "{archivo}"], [tr("SHEET"), number],
            [tr("DRAWING"), words], [tr("SCALE"), ""],
            [tr("RESPONSIBLE ENGINEER"), by[0]], ["CREA", by[1]],
            [tr("REVISION"), "00"], [tr("DATE"), "{fecha}"],
            [tr("DESCRIPTION"), tr("First issue")]])
    return comp


def over_the_paper(comps) -> list[str]:
    """The drawings that go out of their sheet or lie on another one."""
    out = []
    for c in comps:
        w, h = c.page_size_mm()
        left, top, right, bottom = c.sides_mm()
        some = [d for d in c.drawings if not d.hidden]
        for d in some:
            if d.role != "drawing":
                continue
            if d.x_mm + d.w_mm > w - right + .1 or d.y_mm + d.h_mm > h \
                    - bottom + .1 or d.x_mm < left - .1 or d.y_mm \
                    < top - .1 or any(_on(d, o) for o in some if o is not d):
                out.append(f"{c.name.partition(' ')[0]}: {d.title}")
    return out


def _on(a, b) -> bool:
    return min(a.x_mm + a.w_mm, b.x_mm + b.w_mm) > max(a.x_mm, b.x_mm) + .1 \
        and min(a.y_mm + a.h_mm, b.y_mm + b.h_mm) > max(a.y_mm, b.y_mm) + .1


def table_of(whole, what: str, x: float, y: float, w: float, h: float,
             **more) -> DesenhoItem:
    """A table as an item of a sheet: one that reads its drawings, or one of
    the work as it is now."""
    table = {"what": what, **more}
    if what in sheet_tables.FIXED and "rows" not in table:
        table.update(sheet_tables.fixed(whole, what))
    return DesenhoItem(x_mm=round(x, 2), y_mm=round(y, 2), w_mm=round(w, 2),
                       h_mm=round(h, 2), role="table", table=table)


def weight(items) -> float:
    """The steel of some drawings, kg."""
    return sum(r["total"] / 100 * sheet_tables.weight(r["d"])
               for d in items for r in d.steel)


def number_of(comp, item) -> str:
    """The number of a drawing on its sheet: its own, or the first that no
    other has."""
    if item.number == "—":
        return ""
    some = [(x, x.number) for x in comp.drawings
            if x.role in ("drawing", "view")]
    some += [(f, f.title_number) for f in comp.frames
             if f.title_style == "badge"]
    taken: set = set()
    bare = []
    for x, n in some:
        if n == "—":
            continue
        if n and n not in taken:
            taken.add(n)
            if x is item:
                return n
        else:
            bare.append(x)
    k = 0
    for x in bare:
        k = next(i for i in range(k + 1, 9999) if str(i) not in taken)
        if x is item:
            return str(k)
    return ""


def words_of(item: DesenhoItem) -> list:
    """The words of the bars of a drawing, that the user may take to another
    place: ``[(name, stroke)]``."""
    out, seen = [], defaultdict(int)
    for m in item.marks:
        n = re.search(r"\bN\d+", str(m[3])) if m[0] == "text" else None
        if n:                             # by its bar: what it says changes
            seen[n[0]] += 1
            out.append((f"{n[0]}|{seen[n[0]]}", m))
    return out


def placed_words(item: DesenhoItem) -> list:
    """Its strokes with the words where the user took them, and a line to
    where they were when it is far."""
    moved_ = item.own.get("moved")
    if not moved_:
        return item.marks
    names = {id(m): name for name, m in words_of(item)}
    out = []
    for m in item.marks:
        by = moved_.get(names.get(id(m)))
        if by:
            x, y = m[1], m[2]
            m = [m[0], x + by[0], y + by[1], *m[3:]]
            if math.hypot(*by) > 7:
                out.append(["line", [[x, y], [m[1], m[2] + .6]], THIN, .13,
                            False, None, ""])
        out.append(m)
    return out


def scale_at(item: DesenhoItem, x: float, y: float) -> float:
    """1 to how many a drawing is at a place of its sheet; 0 where it is of
    no scale."""
    x, y = x - item.x_mm - (item.inset or [0])[0], y - item.y_mm - (
        item.inset or [0, OVER])[1]
    for a, b, c, e, n in reversed(item.zones):
        if a <= x <= c and b <= y <= e:
            return float(n)
    m = re.match(r"1:([\d.]+)", item.scale)
    return float(m[1]) if m else 0.0


def strokes(comp, item: DesenhoItem) -> list:
    """What an item of a sheet is made of, from its upper left corner: its
    title with its number on the sheet, and its drawing."""
    d = Draft()
    w, h = item.w_mm, item.h_mm
    if "r" in item.rule:
        d.line(w, 0, w, h, DASHED, .25, "dash")
    if "b" in item.rule:
        d.line(0, h, w, h, DASHED, .25, "dash")
    if "l" in item.rule:
        d.line(0, 0, 0, h, DASHED, .25, "dash")
    if item.role == "table":
        d.add(sheet_tables.strokes(comp, item), *(item.inset or (0, 0)))
        return d.marks
    n = number_of(comp, item)
    scale = tr("Scale") + " " + item.scale if item.scale \
        else tr("not to scale")
    x, y = item.inset or (0, OVER + STAMP * bool(item.stamp))
    if n and item.inset:
        d.title(AROUND - 1, h - 7.8, n, item.title, scale, w - AROUND)
    elif n:
        d.title(0, 5.2, n, item.title, scale, max(w, 60.0))
    d.add(placed_words(item), x, y)
    if item.stamp:
        wide = text_width(item.stamp, 3.0, True) + 6
        x, y = (AROUND, 3) if item.inset else (0, OVER - 2)
        d.box(x, y, wide, 6.5, "#c62828", .4, "#ffffff")
        d.text(x + wide / 2, y + 4.7, item.stamp, 3.0, "#c62828", "center",
               True)
    return d.marks


def field_of(name: str) -> int | None:
    """The row a field of a title block is filled from (:data:`FIELDS`)."""
    return FIELDS.get("".join(c for c in unicodedata.normalize(
        "NFD", name.casefold()) if c.isalpha() or c == "_"))


def _filled(words: str, rows) -> str:
    """The words of a title block of the user with their ``{fields}``."""
    def one(found) -> str:
        row = field_of(found.group(1))
        return found.group(0) if row is None or row >= len(rows) \
            else str(rows[row][1])
    return expand_fields(re.sub(r"\{([^{}]+)\}", one, words))


def title_block(rows, w: float, h: float, drawn: dict | None = None) -> list:
    """The title block of the structure, from its rows with their fields
    filled; or the one the user ``drawn``."""
    if drawn:
        out, k = [], min(w / drawn["w"], h / drawn["h"])
        for m in scaled(drawn["marks"], k):
            if m[0] == "text":
                whole = _filled(m[3], rows)
                if whole != m[3]:         # as wide as it goes, no wider
                    at = m[1]
                    left = {"left": w - at, "right": at,
                            "center": 2 * min(at, w - at)}[m[6]]
                    m[3] = whole
                    m[4] = round(min(m[4], m[4] * (left - 1) / max(
                        text_width(whole, m[4], m[7]), 1e-6)), 3) \
                        if left > 3 else m[4]
            out.append(m)
        return out
    d = Draft()
    got = {k: (str(r[0]), str(r[1])) for k, r in enumerate(rows)}
    k, m = w / BLOCK[0], h / BLOCK[1]
    d.box(0, 0, w, h, INK, .35, "#ffffff")

    def text(x, y, words, size, ink=INK, wide=1e9) -> None:
        size *= min(k, m)
        size = min(size, size * (wide * k - 6) / max(text_width(
            words, size), 1e-6))
        d.text(x * k, y * m, words, size, ink)
    for x, i, words in ((5, 7, ""), (35, 8, ""), (70, 9, "")):
        name, words = got.get(i, ("", ""))
        text(x, 4.6, name, 1.7, THIN)
        text(x, 9.2, words, 2.0, wide=110 if i == 9 else 34)
    d.line(5 * k, 11 * m, w - 5 * k, 11 * m, "#c9ccce", .13)
    d.line(0, 16 * m, w, 16 * m, INK, .35)
    name, under = got.get(0, ("", ""))
    text(5, 25.5, name, 5.2, wide=180)
    text(5, 30.2, under, 2.4, THIN, 180)

    def cell(i, x, y, wide, high, size=2.8) -> None:
        name, value = got.get(i, ("", ""))
        d.line(x * k, y * m, (x + wide) * k, y * m, INK, .18)
        if x:
            d.line(x * k, y * m, x * k, (y + high) * m, INK, .18)
        text(x + 5, y + 3.7, name, 1.7, THIN)
        text(x + 5, y + high - 2.6, value, size, wide=wide)
    cell(1, 0, 34, 180, 12)
    cell(3, 0, 46, 180, 12, 3.2)
    cell(5, 0, 58, 120, 13)
    cell(6, 120, 58, 60, 13)
    cell(4, 0, 71, 44, 15)
    cell(8, 44, 71, 44, 15)
    cell(7, 88, 71, 32, 15)
    cell(2, 120, 71, 60, 15, 5.4)
    return d.marks


def sheet_marks(comp) -> list:
    """Everything a sheet of the structure has, from its corner: its border,
    its drawings, its lists, its title block, and the words and the lines that
    were put on it by hand."""
    w, h = comp.page_size_mm()
    d = Draft()
    left, top, right, bottom = comp.sides_mm()
    d.box(0, 0, w, h, THIN, .13)
    d.box(left, top, w - left - right, h - top - bottom, INK, .5)
    for item in comp.drawings:
        if not item.hidden:
            d.add(strokes(comp, item), item.x_mm, item.y_mm)
    for t in comp.texts:
        size = t.size_pt * PT_TO_MM
        at = {"left": 0.0, "center": t.w_mm / 2, "right": t.w_mm}[t.align]
        for k, words in enumerate(expand_fields(t.text).split("\n")):
            if not t.hidden:
                d.text(t.x_mm + at, t.y_mm + size * (1 + 1.3 * k), words,
                       size * .72, t.color, t.align, t.bold)
    for f in comp.shapes:
        if not f.hidden:
            _shape(d, f)
    for ct in comp.cotas:
        if not ct.hidden:
            _dimension(d, ct)
    for e in comp.etiquetas:
        if not e.hidden:
            _label(d, e)
    c = comp.cajetin
    if c is not None and c.layout == "structure" and not c.hidden:
        d.add(title_block([[a, expand_fields(str(b or ""))]
                           for a, b in c.campos], c.w_mm, c.h_mm, c.drawn),
              c.x_mm, c.y_mm)
    return d.marks


def _dimension(d: Draft, ct) -> None:
    """A dimension the user put on the sheet."""
    a, b = (0.0, 0.0), (ct.dx_mm, ct.dy_mm)
    p, q = ct.line_points()
    x, y = ct.x_mm, ct.y_mm
    for s, e in ((a, p), (b, q)):
        long = math.dist(s, e)
        if long > .05:
            u, v = (e[0] - s[0]) / long, (e[1] - s[1]) / long
            d.line(x + s[0] + u, y + s[1] + v, x + e[0] + 1.2 * u,
                   y + e[1] + 1.2 * v, ct.color, ct.stroke_mm)
    d.line(x + p[0], y + p[1], x + q[0], y + q[1], ct.color, ct.stroke_mm)
    long = max(math.dist(p, q), 1e-6)
    u, v = (q[0] - p[0]) / long, (q[1] - p[1]) / long
    for (ex, ey), way in ((p, 1), (q, -1)):
        ex, ey = x + ex, y + ey
        if ct.ends == "arrow":
            _head(d, (ex + 3 * u * way, ey + 3 * v * way), (ex, ey), ct.color,
                  2.0)
        elif ct.ends == "tick":
            d.line(ex - .8 * (u - v), ey - .8 * (v + u), ex + .8 * (u - v),
                   ey + .8 * (v + u), ct.color, ct.stroke_mm * 1.6)
    turn = cota_line_deg(ct)
    r = math.radians(turn)
    off = ct.offset_mm
    d.text(x + (p[0] + q[0]) / 2 + math.sin(r) * off + ct.text_dx_mm,
           y + (p[1] + q[1]) / 2 - math.cos(r) * off + ct.text_dy_mm,
           ct.label(), ct.text_mm, ct.text_color or ct.color, "center",
           angle=turn)


def _shape(d: Draft, f) -> None:
    """A shape the user drew on the sheet."""
    x0, y0, x1, y1 = f.x_mm, f.y_mm, f.x_mm + f.w_mm, f.y_mm + f.h_mm
    fill = f.fill_color if f.fill else None
    if f.kind in ("linea", "flecha", "terreno"):
        a, b = ((x0, y1), (x1, y0)) if f.invert else ((x0, y0), (x1, y1))
        d.line(*a, *b, f.color, f.stroke_mm)
        if f.kind == "flecha":
            _head(d, a, b, f.color)
    elif f.kind == "rect":
        d.box(x0, y0, f.w_mm, f.h_mm, f.color, f.stroke_mm, fill)
    else:                                 # an ellipse, or a regular outline
        n = 72 if f.kind == "elipse" else max(int(f.sides), 3)
        d.path([((x0 + x1) / 2 + f.w_mm / 2 * math.sin(2 * math.pi * k / n),
                 (y0 + y1) / 2 - f.h_mm / 2 * math.cos(2 * math.pi * k / n))
                for k in range(n)], f.color, f.stroke_mm, True, fill)


def _head(d: Draft, a, b, color, size: float = 3.0) -> None:
    """The head of an arrow from ``a`` to ``b``."""
    long = math.dist(a, b)
    if long < 1e-6:
        return
    u, v = (b[0] - a[0]) / long, (b[1] - a[1]) / long
    d.path([b, (b[0] - size * u - size * .3 * v, b[1] - size * v
                + size * .3 * u), (b[0] - size * u + size * .3 * v,
                                   b[1] - size * v - size * .3 * u)], color,
           .1, True, color)


def _label(d: Draft, e) -> None:
    """Words with their arrows."""
    size = e.size_pt * PT_TO_MM
    lines = expand_fields(e.text).split("\n")
    for k, words in enumerate(lines):
        d.text(e.x_mm, e.y_mm + size * (1 + 1.3 * k), words, size * .72,
               e.color, "left", e.bold)
    wide = max(text_width(words, size * .72, e.bold) for words in lines)
    high = size * 1.3 * len(lines)
    for ax, ay in [(e.ax_mm, e.ay_mm), *((r.get("ax_mm", 0.0), r.get(
            "ay_mm", 0.0)) for r in e.leaders)]:
        start = (e.x_mm + (wide + 1 if ax > wide / 2 else -1),
                 e.y_mm + high / 2)
        tip = (e.x_mm + ax, e.y_mm + ay)
        d.line(*start, *tip, e.color, e.stroke_mm)
        if e.arrow:
            _head(d, start, tip, e.color, 2.4)


#: What a sheet may have that does not go out as strokes, in words.
OTHERS = {"frames": "views of the model", "images": "images", "scalebars":
          "scale bars", "nortes": "north arrows", "leyendas": "legends",
          "cotas_ang": "dimensions", "cotas_rad":
          "dimensions", "perfiles": "ground profiles", "niveles":
          "height marks", "llamadas": "callouts", "indices":
          "tables of sheets", "bim_tables": "tables of the model"}


def not_in_files(comps) -> list[str]:
    """What the user put on the sheets that a DXF does not take: it goes in
    the PDF."""
    return list(dict.fromkeys(tr(words) for key, words in OTHERS.items()
                              if any(not x.hidden for c in comps
                                     for x in getattr(c, key, ()))))


def ours(scene) -> list:
    """The sheets of the document with drawings of the structure."""
    return [c for c in scene.compositions if c.drawings]


def made_here(scene) -> list:
    """Of them, those that were made by :func:`laid`: they alone are taken
    away when all are made again."""
    return [c for c in ours(scene) if c.made]


class SheetsCommand(Command):
    """New sheets in the document in place of ``gone``; drawings of those
    there are made again, ``changes`` as :func:`renewed` has them — one whose
    piece is gone leaves its sheet —; and ``more``, drawings put on sheets
    there are: ``(sheet, item)``. Sheets that change take the number of
    their next revision when ``revised``."""

    keeps_paint = keeps_groups = True

    def __init__(self, new=(), gone=(), changes=(), more=(),
                 revised: bool = False) -> None:
        self.new, self.gone = list(new), list(gone)
        self.changes, self.more = list(changes), list(more)
        self.revised = revised
        self._before: list | None = None

    def do(self, scene) -> None:
        self._before = list(scene.compositions)
        self._drawings = [(c, list(c.drawings), list(c.frames))
                          for c in self._before]
        self._fields = [(d, {k: getattr(d, k) for k in change})
                        for d, change in self.changes]
        self._blocks = [(c, [list(r) for r in c.cajetin.campos])
                        for c in self._before if c.cajetin is not None]
        kept = [c for c in self._before if not any(c is g
                                                   for g in self.gone)]
        scene.compositions[:] = kept + self.new
        touched = []
        for d, change in self.changes:
            for k, v in change.items():
                setattr(d, k, v)
            for c in kept:
                if any(x is d for x in c.drawings):
                    touched.append(c)
                    if not change:
                        c.drawings[:] = [x for x in c.drawings if x is not d]
        for c, item in self.more:
            (c.drawings if isinstance(item, DesenhoItem)
             else c.frames).append(item)
            touched.append(c)
        for c in {id(c): c for c in touched}.values():
            if c.cajetin is None or c.cajetin.layout != "structure":
                continue
            _scaled(c)
            if self.revised:
                row = c.cajetin.campos[7]
                if str(row[1]).isdigit():
                    row[1] = f"{int(row[1]) + 1:0{len(row[1])}d}"
                    if len(c.cajetin.campos) > 9:
                        c.cajetin.campos[9][1] = tr("Brought up to date "
                                                    "with the model")
        counted(_numbers(scene))
        scene.version += 1

    def undo(self, scene) -> None:
        scene.compositions[:] = self._before
        for c, drawings_, frames in self._drawings:
            c.drawings[:], c.frames[:] = drawings_, frames
        for d, was in self._fields:
            for k, v in was.items():
                setattr(d, k, v)
        for c, rows in self._blocks:
            c.cajetin.campos[:] = rows
        scene.version += 1


class DressCommand(Command):
    """The title block, the margins and the engineer said now, on the sheets
    there are already; their drawings go along with the upper left corner."""

    keeps_paint = keeps_groups = True

    def __init__(self, comps, sheet: dict) -> None:
        self.comps, self.sheet = list(comps), sheet
        self._before: list = []

    def do(self, scene) -> None:
        self._before = []
        for c in self.comps:
            new = empty(paper_of(c), "", 0, "", sheet=self.sheet)
            block = new.cajetin
            if c.cajetin is not None:
                block.campos = [list(row) for row in c.cajetin.campos]
                for k, key in ((5, "engineer"), (6, "crea")):
                    now = self.sheet.get(key) or ""
                    # Left empty, only what was said in the window goes.
                    if len(block.campos) > k and (now or block.campos[k][
                            1] in (self.sheet.get("signed") or ())):
                        block.campos[k][1] = now
            items = [*c.drawings, *c.frames, *c.shapes]
            self._before.append((c, c.cajetin, c.margin_mm, c.margins_mm,
                                 c.look,
                                 [(d, d.x_mm, d.y_mm, d.h_mm)
                                  for d in items]))
            was, now = c.sides_mm(), new.sides_mm()
            old = c.cajetin or block
            edge = c.page_size_mm()[0] - was[2] - max(old.w_mm, SIDE) - .1
            for d in items:
                # The tables go with the title block under them.
                side = d.x_mm >= edge
                low = side and d in c.drawings and d.table.get("foot")
                d.x_mm = round(d.x_mm + (was[2] - now[2] if side
                                         else now[0] - was[0]), 2)
                d.y_mm = round(d.y_mm + (
                    block.y_mm - old.y_mm if low else now[1] - was[1]), 2)
            c.cajetin, c.margin_mm = block, new.margin_mm
            c.margins_mm, c.look = new.margins_mm, new.look
        scene.version += 1

    def undo(self, scene) -> None:
        for c, block, margin, sides, look, places in self._before:
            c.cajetin, c.margin_mm, c.margins_mm = block, margin, sides
            c.look = look
            for d, x, y, h in places:
                d.x_mm, d.y_mm, d.h_mm = x, y, h
        scene.version += 1


# ---- kept up to date ------------------------------------------------------------------------------------------

def stale(scene, whole) -> list:
    """The drawings of the sheets that are not as the model is: their pieces
    changed, or pass no more, or pass again; and the tables of the work that
    no longer say what it is."""
    out, now = [], {}
    for comp in scene.compositions:
        for d in comp.drawings:
            what = d.table.get("what")
            if d.role == "table" and what in sheet_tables.FIXED:
                if what not in now:
                    now[what] = sheet_tables.fixed(whole, what)
                if any(d.table.get(k) != v for k, v in now[what].items()):
                    out.append((comp, d))
            if d.role != "drawing" or not d.key:
                continue
            bad = _fails(whole, d.pieces) if d.pieces else None
            if d.sign != sign(whole, d) or (
                    bad is not None and bad != bool(d.stamp)):
                out.append((comp, d))
    return out


def left_out(scene, whole) -> list[str]:
    """The pieces that have bars and are on no sheet, of the kinds that
    are on some."""
    items = [d for c in scene.compositions for d in c.drawings
             if d.role == "drawing" and d.key]
    kinds = {d.key[0] for d in items}
    on = {n for d in items for n in d.pieces}
    return [g.name for g in whole.groups if g.kind in kinds
            and chosen(whole, g.name, g.storey) and g.of is not None and not set(g.pieces) & on and any(
                whole.sets.get(n) for n in g.pieces)]


#: On a drawing of the user's sheet whose piece was taken from the model.
GONE = "No longer in the structure"


def key_of(key) -> tuple:
    """What a drawing is asked by, of its key: a map by its sort too."""
    return tuple(key[:4 if key[0] == "isolines" else 3])


_FIELDS = ("w_mm", "h_mm", "inset", "title", "scale", "marks", "steel", "amounts",
           "key", "pieces", "sign", "stamp", "zones")


def renewed(scene, whole, s, three: bool = True, only=None) -> dict:
    """What brings the sheets up to date, for :class:`SheetsCommand`:
    ``changes`` ``(item, {field: value})``, empty for one whose piece is gone;
    ``more`` ``(sheet, item)`` of those that were on none — a column that is
    no longer like the others —, and ``new`` sheets for what fits on none.
    One that grew over another goes to a free place. With ``only``, a sheet,
    what is on it alone and where it is."""
    def sort_of(key) -> tuple:
        """Drawn by those alike: one that changes, all of its sort — of its
        storey, if a beam."""
        return key[0], key[2] if key[0] == "beams" else ""
    late = [d for c, d in stale(scene, whole) if only is None or c is only]
    lost = left_out(scene, whole) if only is None else []
    comps = [c for c in scene.compositions if any(
        d.role == "drawing" and d.key for d in c.drawings) and (
            only is None or c is only)]
    changes, more, new = [], [], []
    done: set = set()
    rows_of: dict = {}
    for paper in dict.fromkeys(map(paper_of, comps)):
        here = [(c, d) for c in comps if paper_of(c) == paper for d in c.drawings
                if d.role == "drawing" and d.key]
        keys = {key_of(d.key) for _c, d in here if any(d is x for x in late)}
        kinds = {d.key[0] for _c, d in here}
        keys |= {(g.kind, g.name, calc_drawings.place_of(g)) for g in whole.groups
                 if g.name in lost and g.kind in kinds}
        if not keys:
            continue
        sorts = {sort_of(k) for k in keys
                 if k[0] in ("columns", "beams", "walls")}
        on = {n for _c, d in here for n in d.pieces}
        keys |= {(g.kind, g.name, calc_drawings.place_of(g)) for g in whole.groups
                 if sort_of((g.kind, g.name, g.storey)) in sorts and (
                     chosen(whole, g.name, g.storey) or on & set(g.pieces))}
        mine = [(c, d) for c, d in here if any(d is x for x in late)
                or sort_of(d.key) in sorts]
        rows = drawings(whole, s, {k[0] for k in keys}, paper, three, keys)
        made = {tuple(r[2].key): r for r in rows}
        for _c, d in mine:
            got = made.get(tuple(d.key))
            if got is None and only is not None:   # one of others alike now
                got = next((r for r in rows if r[0] == d.key[0] and r[
                    2].key[3] == d.key[3] and set(r[2].pieces) & set(
                        d.pieces)), None)
            if got is not None and d.own.get("scale"):
                got = next((r for r in drawings(
                    whole, s, {d.key[0]}, paper, three, {key_of(d.key)},
                    d.own["scale"]) if r[2].key == got[2].key), got)
            if got is None and only is not None:
                gone = {"stamp": tr(GONE), "steel": [], "amounts": []}
                if any(getattr(d, k) != v for k, v in gone.items()):
                    changes.append((d, gone))
                continue
            if got is None:
                changes.append((d, {}))
                continue
            done.add(tuple(d.key))
            rows_of[id(d)] = got
            fresh = item_of(whole, got[2])
            if d.inset and fresh.w_mm <= d.w_mm + .1 \
                    and fresh.h_mm <= d.h_mm + .1:
                _in_cell(fresh, d.w_mm, d.h_mm)
            change = {k: getattr(fresh, k) for k in _FIELDS}
            change["title"] = d.own.get("title") or change["title"]
            if any(change[k] != getattr(d, k) for k in _FIELDS):
                changes.append((d, change))
        if only is not None:              # no longer alike: on it as well
            then = {id(d): change.get("pieces", ()) for d, change in changes}
            lost_ = {n for _c, d in here for n in d.pieces} - {
                n for _c, d in here for n in then.get(id(d), d.pieces)}
            for key, row in made.items():
                if lost_ & set(row[2].pieces) and key not in done:
                    item = item_of(whole, row[2])
                    item.x_mm, item.y_mm = _free(only, item, changes, more) \
                        or only.sides_mm()[:2]
                    more.append((only, item))
        for key, row in made.items() if only is None else ():
            if key in done:
                continue
            done.add(key)
            item = item_of(whole, row[2])
            where = next((c for c in reversed(comps) if paper_of(c) == paper and (
                any(x.key and x.key[0] == key[0] for x in c.drawings))), None)
            spot = _free(where, item, changes, more) if where else None
            if spot is not None:
                item.x_mm, item.y_mm = spot
                more.append((where, item))
                continue
            new += _another(scene, whole, paper, [row], new)
    # What grew over another, or over the edge of its sheet.
    for i, (d, change) in enumerate(changes):
        if only is not None or not change or (
                change["w_mm"], change["h_mm"]) == (d.w_mm, d.h_mm):
            continue
        c = next(c for c in comps if any(x is d for x in c.drawings))
        trial = DesenhoItem(x_mm=d.x_mm, y_mm=d.y_mm, w_mm=change["w_mm"],
                            h_mm=change["h_mm"])
        if _clear(c, trial, d, changes, more):
            continue
        spot = _free(c, trial, changes, more, d)
        if spot is not None:
            change.update(x_mm=spot[0], y_mm=spot[1])
            continue
        # Nowhere on its sheet: on another.
        changes[i] = (d, {})
        new += _another(scene, whole, paper_of(c), [rows_of[id(d)]], new)
    said = [(d, {"table": {**d.table, **sheet_tables.fixed(
        whole, d.table["what"])}}) for d in late if d.role == "table"]
    return {"changes": changes + said, "more": more, "new": new}


def _numbers(scene) -> list:
    """The sheets that are numbered together: those with the title block of
    the structure."""
    return [c for c in scene.compositions if c.cajetin is not None
            and c.cajetin.layout == "structure"]


def as_another(scene, comp) -> None:
    """A copy of a sheet is another: with a number of its own, and the
    user's."""
    comp.uid, comp.made = "", False
    others = [c for c in _numbers(scene) if c is not comp]
    if comp.cajetin is None or len(comp.cajetin.campos) < 4 or not others:
        return
    prefix, n = _numbered(SimpleNamespace(compositions=others), [])
    rows = comp.cajetin.campos
    rows[2][1] = f"{prefix}-{n:02d}"
    comp.name = f"{rows[2][1]} {rows[3][1]}"
    counted(_numbers(scene))


def taken(comps, prefix: str) -> set[int]:
    """The numbers some sheets have, of those that begin with ``prefix``."""
    found = (_NUMBER.match(str(c.cajetin.campos[2][1])) for c in comps
             if c.cajetin is not None and len(c.cajetin.campos) > 2)
    return {int(m[2]) for m in found if m and m[1] == f"{prefix}-"}


def _numbered(scene, new) -> tuple[str, int]:
    """The prefix and the number of the next sheet."""
    names = [str(c.cajetin.campos[2][1]) for c in [*_numbers(scene), *new]
             if c.cajetin is not None and len(c.cajetin.campos) > 2]
    best = ("EST", 0)
    for words in names:
        m = _NUMBER.match(words)
        if m and int(m[2]) > best[1]:
            best = m[1][:-1], int(m[2])
    return best[0], best[1] + 1


def _signed(comp) -> tuple:
    rows = comp.cajetin.campos if comp.cajetin is not None else ()
    return (rows[5][1], rows[6][1]) if len(rows) > 6 else ("", "")


def _another(scene, whole, paper, rows, new) -> list:
    like = next(iter(made_here(scene)), None)
    prefix, n = _numbered(scene, new)
    noted = like is None or any(d.table.get("what") == "notes"
                                for d in like.drawings)
    return laid(rows, paper, whole, prefix, n,
                _signed(like) if like else ("", ""), notes_of(
                    whole.criteria) if noted else (), False)


def _boxes(comp, changes, more, but=None) -> list:
    """What takes room on a sheet once it is changed."""
    then = {id(d): change for d, change in changes}
    out = []
    for d in [*comp.drawings, *(d for c, d in more if c is comp)]:
        change = then.get(id(d))
        if d is but or d.hidden or change == {}:
            continue
        out.append(tuple((change or {}).get(k, getattr(d, k)) for k in (
            "x_mm", "y_mm", "w_mm", "h_mm")))
    out += [(f.x_mm - 5, f.y_mm - 4, f.w_mm + 10, f.h_mm + 22)
            if f.title_style == "badge" else (f.x_mm, f.y_mm, f.w_mm, f.h_mm)
            for f in comp.frames if not f.hidden]
    c = comp.cajetin
    if c is not None and not c.hidden:
        out.append((c.x_mm, c.y_mm, c.w_mm, c.h_mm))
    return out


def _clear(comp, item, but, changes, more) -> bool:
    w, h = comp.page_size_mm()
    a, b, c, e = comp.sides_mm()
    if item.x_mm < a or item.y_mm < b or item.x_mm + item.w_mm > w - c \
            or item.y_mm + item.h_mm > h - e:
        return False
    return not any(
        min(item.x_mm + item.w_mm, x + u) > max(item.x_mm, x) + .1
        and min(item.y_mm + item.h_mm, y + v) > max(item.y_mm, y) + .1
        for x, y, u, v in _boxes(comp, changes, more, but))


def _free(comp, item, changes, more, but=None) -> tuple | None:
    """The first free place for an item on a sheet, from its upper left."""
    boxes = _boxes(comp, changes, more, but)
    left, top, *_more = comp.sides_mm()
    xs = sorted({left + 6.0, *(x + u + GAP for x, _y, u, _v in boxes)})
    ys = sorted({top + 5.0, *(y + v + GAP for _x, y, _u, v in boxes)})
    for y in ys:
        for x in xs:
            trial = DesenhoItem(x_mm=round(x, 2), y_mm=round(y, 2),
                                w_mm=item.w_mm, h_mm=item.h_mm)
            if _clear(comp, trial, but, changes, more):
                return trial.x_mm, trial.y_mm
    return None


def notes_of(criteria) -> list[str]:
    """What the sheets say of the materials."""
    covers = [f"{tr(words).lower()} {num(criteria.cover(k) * 100)} cm"
              for k, words in criteria.told()]
    return [tr("Dimensions in centimetres, bars in millimetres, levels in "
               "metres."),
            tr("Concrete") + ": " + ", ".join(sorted({
                f"C{criteria.concrete(k).grade}"
                for k, _words in criteria.told()}))
            + ", Ecs " + ", ".join(sorted({num(criteria.concrete(
                k).ecs / 1e6, 1) for k, _words in criteria.told()}))
            + " GPa. " + tr("Steel") + " " + ", ".join(sorted({
                s for use in criteria["bars"].values() for s, _d in use},
                reverse=True)) + ".",
            tr("Cover") + ": " + ", ".join(covers) + ".",
            tr("Exposure class {name}: water/cement ratio by mass up to "
               "{ratio} (NBR 6118:2023, Tables 6.1 and 7.1). Gravel up to "
               "{gravel} mm.", name=calc_criteria.class_name(
                   criteria["exposure"]), ratio=num(WET[criteria[
                       "exposure"]], 2), gravel=num(
                           criteria["aggregate"] * 1000)),
            tr("Codes: NBR 6118:2023, NBR 6120:2019, NBR 6122:2022, "
               "NBR 6123:2023 and NBR 8681:2003."),
            tr("Bars, lengths and amounts read from the model; buy the steel "
               "with {p} % more, lost in cutting.", p=num(
                   criteria["waste"] * 100)),
            tr("Lean concrete of {t} cm under the foundations.", t=num(
                criteria["blinding"] * 100))]

