# SPDX-License-Identifier: GPL-3.0-or-later
"""The sheets of the structure: which drawings there are, how they are laid on
the paper one beside the other, the list and the summary of their steel, and
what keeps them up to date with the model. A drawing is one item of a sheet
(:class:`core.composition.DesenhoItem`): it goes whole to another place or
another sheet, and the lists of both follow it."""
from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections import defaultdict

from core import (calc_criteria, calc_drawings, calc_plans, calc_slabs,
                  nbr6118, slab_drawing)
from core.calc_checks import FAIL
from core.composition import (PAPER_SIZES_MM, PT_TO_MM, Cajetin,
                              Composicion, DesenhoItem, MarcoVista,
                              expand_fields)
from core.drafting import (BAR, DIM, HEAD, HOOP, INK, THIN, Draft, num,
                           scaled, text_width)
from core.history import Command
from core.i18n import tr

PAPERS = ("A0", "A1", "A2", "A3")
#: The least paper the sheets go on, mm: the lists and a drawing beside them.
LEAST_PAPER = (290.0, 200.0)
#: The margins — left, where it is bound, top, right and bottom —, mm
#: (NBR 16752:2020, as ISO 5457).
MARGINS = (20.0, 10.0, 10.0, 10.0)
#: The column of the lists at the right of a sheet, the room between drawings
#: and over each for its title, mm.
LISTS, GAP, OVER = 180.0, 12.0, 15.0
#: The title block, mm: as wide as that of NBR 16752:2020 (ISO 7200).
BLOCK = (180.0, 60.0)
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
#: The lists a sheet may have.
LISTED = {"steel": "List of the steel", "summary": "Summary of the steel",
          "concrete": "Concrete and formwork"}
#: What the strokes of each colour are.
ROLES = {"outline": INK, "bars": BAR, "stirrups": HOOP, "dimensions": DIM,
         "thin": THIN}
#: The fields a title block of the user may have, by the row of
#: :attr:`core.composition.Cajetin.campos` they are filled from.
FIELDS = {"projeto": 1, "project": 1, "numero": 2, "number": 2, "folha": 2,
          "prancha": 2, "desenho": 3, "titulo": 3, "drawing": 3, "escala": 4,
          "scale": 4, "engenheiro": 5, "responsavel": 5, "engineer": 5,
          "crea": 6, "revisao": 7, "revision": 7, "data": 8, "date": 8}
STEEL = 7850.0
#: The most water by mass of cement, of reinforced concrete, by class of
#: exposure (NBR 6118:2023, Table 7.1).
WET = {1: .65, 2: .60, 3: .55, 4: .45}
#: The room of the warning over a drawing, mm.
STAMP = 8.5
#: The height of a row of the lists, and the least of it, mm.
ROW, LEAST_ROW = 5.2, 2.6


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
    lists."""

    def __init__(self, paper: str, sheet: dict) -> None:
        self.w, self.h = size_of(paper)
        left, top, right, bottom = self.sides = tuple(
            sheet.get("margins") or MARGINS)
        block = sheet.get("block") or {}
        self.block = bw, bh = (block["w"], block["h"]) if block else BLOCK
        strip = bw > max(LISTS, .45 * (self.w - left - right))
        #: The column of the lists, and what the title block leaves over it.
        self.column = LISTS if strip else max(LISTS, bw)
        self.lists = self.h - top - bottom - bh - 10.0
        self.board = (self.w - left - right - self.column - 16.0, self.h - top
                      - bottom - 10.0 - (bh + 4.0 if strip else 0.0))

    @property
    def room(self) -> tuple:
        """The width and the height a drawing may have."""
        return self.board[0], self.board[1] - OVER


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
             keys=None) -> list:
    """The drawings of some kinds: ``[(kind, storey, Drawing)]``. ``keys``:
    only those. One that does not fit on the paper is made again smaller.
    How they are to be is in :attr:`core.calc_design.Whole.sheet`."""
    kept = calc_drawings.LOOK.set({
        k: v for k, v in whole.sheet.items() if k in calc_drawings.USUAL})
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
        add("general", "", lambda room: calc_plans.general(whole, room))

    def once(g) -> list:
        """A piece of a typical storey and the same one in those tied to it;
        none for these, drawn with it."""
        same = [o for o in whole.same(g) if o.of is not None]
        return same if same and same[0] is g else []
    for kind, draw in (("forms", calc_drawings.forms), ("loads",
                                                        calc_plans.loads)):
        for st in s.storeys if kind in kinds else ():
            first, *others = typical(whole, st.key)
            if not st.alone and asked(kind, st.name, st.key) and (
                    keys is not None or chosen(whole, storey=st.key)) \
                    and first == st.key:
                at = len(out)
                add(kind, st.name, lambda room, st=st, draw=draw:
                    draw(whole, s, st, room))
                if others:
                    _of_all(whole, out[at:], [first, *others])
    if "cuts" in kinds and asked("cuts"):
        add("cuts", "", lambda room: calc_drawings.sections(whole, s, room))
    if "foundation" in kinds and asked("foundation"):
        add("foundation", "", lambda room: calc_drawings.foundation(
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
            _of_all(whole, out[at:], [], same)
            for _k, _f, d in out[at:]:
                d.title = d.title.replace(g.name, " = ".join(
                    [g.name, *(o.name.rpartition(" ")[2] for o in same[1:])]),
                    1)
    if "columns" in kinds:
        stacks = [g for g in groups["columns"] if asked(g.kind, g.name)]
        for some in calc_drawings.alike(whole, stacks):
            if any(asked(g.kind, g.name) for g in some):
                add("columns", "", lambda room, some=some:
                    calc_drawings.column(whole, some, room, three))
    def repeated(g, at: int) -> None:
        same = once(g)
        if len(same) > 1:
            _of_all(whole, out[at:], [o.storey for o in same], same)
    order = {st.key: k for k, st in enumerate(s.storeys)}
    for g in sorted(groups["beams"], key=lambda g: order.get(
            g.storey, 99)) if "beams" in kinds else ():
        if asked(g.kind, g.name, g.storey):
            at = len(out)
            add("beams", whole.storeys.get(g.storey, ""),
                lambda room, g=g: calc_drawings.beam(whole, g, room, three))
            repeated(g, at)
    for g in groups["slabs"] if "slabs" in kinds else ():
        if asked(g.kind, g.name, g.storey):
            at = len(out)
            add("slabs", whole.storeys.get(g.storey, ""),
                lambda room, g=g: slab_drawing.slab(whole, g, s, room))
            repeated(g, at)
    for kind, draw in (("walls", calc_drawings.wall),
                       ("stairs", calc_drawings.base)):
        for g in groups[kind] if kind in kinds else ():
            if asked(g.kind, g.name, g.storey):
                at = len(out)
                add(kind, "", lambda room, g=g, draw=draw: draw(
                    whole, g, room, three))
                repeated(g, at)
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


def _of_all(whole, rows: list, storeys: list, groups=()) -> None:
    """Drawings of a typical storey are of all of its storeys: their titles
    say so, and their steel and their concrete are of them all."""
    names, many = _named(whole, storeys), len(groups) or len(storeys)
    own = whole.storeys.get(storeys[0], "") if storeys else ""
    for _sort, _floor, d in rows:
        words = tr("{storeys}: {n} times", storeys=names, n=many) \
            if names else tr("{n} times", n=many)
        d.title = d.title.replace(own, words, 1) if own and own in d.title \
            else f"{d.title} ({words})"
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
    """A drawing as an item of a sheet, with a warning when its piece does not
    pass."""
    bad = _fails(whole, d.pieces)
    return DesenhoItem(
        w_mm=round(max(d.w, min(_title_wide(d.title), 170.0)), 2),
        h_mm=round(d.h + OVER + STAMP * bool(bad), 2), title=d.title,
        scale=d.scale, marks=d.marks if d.key[:2] == (
            "details", "own") else inked(d.marks, whole.sheet.get(
                "pens")), steel=d.steel, amounts=[
            list(a) for a in d.amounts], key=list(d.key), pieces=list(
                d.pieces), sign=sign(whole, d), stamp=tr(
                    "DOES NOT PASS: not to be built") if bad else "")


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


def _title_wide(words: str, height: float = 2.3) -> float:
    return text_width(words.upper(), height, True) + 18.0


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

class _Board:
    """What is free on a sheet, as the height already taken along it."""

    def __init__(self, w: float, h: float) -> None:
        self.w, self.h = w, h
        self.line = [(0.0, 0.0)]          # from x on, taken down to y

    def put(self, w: float, h: float) -> tuple | None:
        """The highest place, the leftmost of them, where it fits."""
        best = None
        for x, _y in self.line:
            if x + w > self.w + 1e-6:
                continue
            y = max(b for (a, b), end in zip(self.line, [
                *(p[0] for p in self.line[1:]), self.w]) if a < x + w - 1e-6
                    and end > x + 1e-6)
            if y + h <= self.h + 1e-6 and (best is None or (y, x) < best):
                best = y, x
        if best is None:
            return None
        y, x = best
        cut = x + w + GAP
        after = next((b for a, b in reversed(self.line) if a <= cut), 0.0)
        self.line = sorted([(a, b) for a, b in self.line if a < x - 1e-6
                            or a > cut + 1e-6] + [(x, y + h + GAP)] + (
                                [(cut, after)] if cut < self.w else []))
        return x, y


def laid(rows, paper: str, whole, prefix: str = "EST", first: int = 1,
         by=("", ""), notes=()) -> list[Composicion]:
    """The sheets of some drawings (:func:`drawings`): a new one for each
    sort, and when one is full."""
    out: list[Composicion] = []
    page = _Page(paper, whole.sheet)
    shown = lists_of(whole)
    board = last = None
    floors: list = []
    for sort, floor, d in rows:
        item = item_of(whole, d)
        spot = None
        if board is not None and sort == last:
            spot = board.put(item.w_mm, item.h_mm)
            if spot is not None and list_height(
                    [*out[-1].drawings, item], shown=shown) > page.lists:
                spot = None
        if spot is None:
            comp = empty(paper, prefix, first + len(out), tr(KINDS[sort]),
                         by, notes, whole.sheet)
            floors.append([])
            out.append(comp)
            more = max(LISTS * _columns([item], page.lists, shown)
                       - page.column, 0.0)
            board, last = _Board(page.board[0] - more, page.board[1]), sort
            spot = board.put(item.w_mm, item.h_mm)
            if spot is None:              # over the paper: alone, and said
                spot, board = (0.0, 0.0), None
        item.x_mm = round(page.sides[0] + 6.0 + spot[0], 2)
        item.y_mm = round(page.sides[1] + 5.0 + spot[1], 2)
        if sort == "general":             # the model itself, over its table
            high = page.board[1] - item.h_mm - 30.0
            item.y_mm = round(item.y_mm + high + 25.0, 2)
            out[-1].frames += _views(page, high)
        out[-1].drawings.insert(len(out[-1].drawings) - 1, item)
        if floor and floor not in floors[-1]:
            floors[-1].append(floor)
    for comp, names in zip(out, floors):
        if names:                         # the storeys it is of
            words = f" — {', '.join(names)}"
            comp.name += words
            comp.cajetin.campos[3][1] += words
        _scaled(comp)
    return out


def _views(page: _Page, high: float) -> list:
    """The model by its pieces and by its bars, one beside the other."""
    wide = (page.board[0] - GAP) / 2
    return [MarcoVista(
        x_mm=round(page.sides[0] + 6.0 + k * (wide + GAP), 2),
        y_mm=page.sides[1] + 6.0, w_mm=round(wide, 2), h_mm=round(high, 2),
        view_key="std:iso", style=f"style:{style}", paper_bg=True,
        perspective=True, annotations=False, show_title=True,
        title_source="custom", title_text=tr(words), title_scale=False,
        title_number=str(k + 2)) for k, (style, words) in enumerate((
            ("Colours by piece", "Structure by its pieces"),
            ("Reinforcement", "Reinforcement")))]


def _scaled(comp) -> None:
    """The scales of its drawings, in its title block."""
    scales = sorted({x for d in comp.drawings if d.scale
                     for x in d.scale.split(" / ")},
                    key=lambda t: float(t[2:]))
    comp.cajetin.campos[4][1] = " / ".join(scales) or tr("not to scale")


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


def _columns(items, room: float, shown=()) -> int:
    """How many columns the lists of some drawings take, beside one
    another."""
    return max(-(-int(list_height(items, LEAST_ROW, shown)) // int(room)), 1)


def empty(paper: str, prefix: str, n: int, words: str, by=("", ""),
          notes=(), sheet: dict | None = None) -> Composicion:
    """A sheet with its title block and its lists, and nothing drawn; ``by``
    is the engineer and their number, ``sheet`` how the user wants it."""
    number, sheet = f"{prefix}-{n:02d}", sheet or {}
    page = _Page(paper, sheet)
    _left, top, right, bottom = page.sides
    comp = Composicion(name=f"{number} {words}", landscape=True, border=True,
                       margin_mm=page.sides[0], margins_mm=[] if len(set(
                           page.sides)) == 1 else list(page.sides))
    if paper in PAPER_SIZES_MM:
        comp.paper = paper
    else:
        comp.set_custom_page_mm(page.w, page.h)
    w, h, (bw, bh) = page.w, page.h, page.block
    comp.cajetin = Cajetin(
        x_mm=w - right - bw, y_mm=h - bottom - bh, w_mm=bw, h_mm=bh,
        layout="structure", drawn={k: v for k, v in (sheet.get(
            "block") or {}).items() if k in ("marks", "w", "h")}, campos=[
            [tr("Structural Design").upper(), ""], [tr("PROJECT"),
                                                    "{archivo}"],
            [tr("SHEET"), number], [tr("DRAWING"), words], [tr("SCALE"), ""],
            [tr("RESPONSIBLE ENGINEER"), by[0]], ["CREA", by[1]],
            [tr("REVISION"), "00"], [tr("DATE"), "{fecha}"]])
    comp.drawings = [DesenhoItem(
        x_mm=w - right - LISTS, y_mm=top + 6.0, w_mm=LISTS, h_mm=round(
            page.lists, 2), role="lists", notes=list(notes), key=_listed(
                sheet))]
    return comp


def _listed(sheet: dict) -> list:
    """The lists of the sheets; empty when they are all there."""
    off = sheet.get("no_lists") or ()
    return [k for k in LISTED if k not in off] or ["none"] if off else []


def lists_of(whole) -> list:
    return _listed(whole.sheet)


# ---- the lists of a sheet ----------------------------------------------------------------------------------

def _amounts(items) -> tuple:
    """``(rows of the list, rows of the summary, whole kg, amounts)``."""
    rows, by = [], defaultdict(float)
    for d in items:
        if d.steel:
            rows.append(d.title)
        for r in d.steel:
            rows.append(r)
            by[r["steel"], r["d"]] += r["total"] / 100
    summary = [(steel, d, long, long * STEEL * nbr6118.area(d / 1000))
               for (steel, d), long in sorted(by.items())]
    concrete: dict = {}
    for d in items:
        for _name, grade, volume, forms in d.amounts:
            old = concrete.get(grade, (0.0, 0.0))
            concrete[grade] = old[0] + volume, old[1] + forms
    return rows, summary, sum(r[3] for r in summary), concrete


def weight(items) -> float:
    """The steel of some drawings, kg."""
    return _amounts(items)[2]


def _of(items, shown) -> tuple:
    """:func:`_amounts`, without the lists that are not ``shown``."""
    rows, summary, kg, concrete = _amounts(items)
    return (rows if not shown or "steel" in shown else [],
            summary if not shown or "summary" in shown else [], kg,
            concrete if not shown or "concrete" in shown else {})


def list_height(items, row: float = ROW, shown=()) -> float:
    rows, summary, _kg, concrete = _of(items, shown)
    return (5.6 + row * (len(rows) + 1) + 5) * bool(rows) + (
        5.6 + row * (len(summary) + 2) + 5) * bool(summary) + (
            5.6 + row * (len(concrete) + 1) + 5) * bool(concrete) + 22.0


def lists(comp, own: DesenhoItem) -> list:
    """The strokes of the lists of a sheet, from the drawings that are on it
    now: every bar by piece and number, the steel by size, the concrete and
    the formwork; and the notes."""
    items = [d for d in comp.drawings if d.role == "drawing"
             and not d.hidden]
    shown = own.key
    rows, summary, kg, concrete = _of(items, shown)
    d = Draft()
    room = own.h_mm
    row = min(ROW, max(LEAST_ROW, ROW * room / max(list_height(
        items, shown=shown), 1e-6)))
    size = 2.3 * row / ROW
    y = 0.0
    # What does not fit goes on at the left, column after column.
    many = max(int((room - 5.6 - row) / row), 5)
    first = max(many - int((list_height(items, row, shown) - 5.6 - row * (
        len(rows) + 1)) / row), 5)
    aside = -(LISTS + 4.0)
    rest, rows = (rows[first:], rows[:first]) if len(rows) > many \
        else ([], rows)
    while rest:
        part = Draft()
        _titled(part, 0.0, tr("List of the steel").upper(), _HEADS(), [
            _row(r) for r in rest[:many]], _WIDE, size, row)
        d.add(part, aside, 0)
        rest, aside = rest[many:], aside - (LISTS + 4.0)
    if rows:
        y = _titled(d, y, tr("List of the steel").upper(), _HEADS(), [
            _row(r) for r in rows], _WIDE, size, row)
    if summary:
        cells = [[steel, num(dd), num(long), num(w)]
                 for steel, dd, long, w in summary]
        y = d.table(0, y, tr("Summary of the steel").upper(), [
            tr("STEEL"), "ø (mm)", tr("LENGTH (m)"), tr("WEIGHT (kg)")],
            [*cells, ["", "", "TOTAL", num(kg)]], [45] * 4, size, row,
            (len(cells),)) + 5
    if concrete:
        cells = [[f"C{grade}", num(v, 2), num(f, 1),
                  num(kg / v, 0) if len(concrete) == 1 and v and kg else "—"]
                 for grade, (v, f) in sorted(concrete.items())]
        y = d.table(0, y, tr("Concrete and formwork").upper(), [
            "fck", tr("VOLUME (m³)"), tr("FORMWORK (m²)"), tr(
                "STEEL (kg/m³)")], cells, [45] * 4, size, row) + 5
    notes = [n for n in own.notes if n]
    if notes:
        lines = []
        for k, words in enumerate(notes):
            lines += calc_drawings.wrapped(f"{k + 1}. {words}", 2.2, LISTS - 2)
        y = max(y + 3, room - 3.9 * len(lines))
        d.text(0, y - 1.5, tr("NOTES"), 2.8, INK, bold=True)
        for k, words in enumerate(lines):
            d.text(0, y + 3.4 + 3.9 * k, words, 2.2)
    return d.marks


_WIDE = [26, 14, 26, 26, 42, 46]


def _HEADS() -> list:
    return [tr("STEEL"), "N", "ø (mm)", tr("COUNT"), tr("EACH (cm)"), tr(
        "TOTAL (cm)")]


def _row(r) -> list:
    return [r, "", "", "", "", ""] if isinstance(r, str) else [
        r["tag"] if r.get("tag", "").startswith("TR ") else r["steel"],
        r["n"], num(r["d"]), r["count"], calc_drawings.cut_text(r),
        r["total"]]


def _titled(d: Draft, y, title, head, cells, widths, size, row) -> float:
    """A table whose rows with one cell alone are the names of the pieces."""
    names = [k for k, c in enumerate(cells) if c[1] == ""]
    plain = [[""] * len(c) if k in names else c for k, c in enumerate(cells)]
    top = y + 5.6 + row
    end = d.table(0, y, title, head, plain, widths, size, row, names)
    for k in names:
        at = top + row * k
        d.box(0, at, sum(widths), row, INK, .13, "#f3f5f6")
        words = str(cells[k][0])
        fit = min(size, size * (sum(widths) - 3) / max(text_width(
            words, size, True), 1e-6))
        d.text(1.5, at + row / 2 + fit / 2, words, fit, INK, bold=True)
    return end + 5


def strokes(comp, item: DesenhoItem) -> list:
    """What an item of a sheet is made of, from its upper left corner: its
    title with its number on the sheet, and its drawing."""
    if item.role == "lists":
        return lists(comp, item)
    d = Draft()
    others = [x for x in comp.drawings if x.role == "drawing"]
    n = next((k for k, x in enumerate(others) if x is item), 0) + 1
    name, *sizes = item.title.split(" (", 1)
    d.title(0, 5.2, str(n), " (".join((name.upper(), *sizes)), tr("SCALE")
            + " " + item.scale if item.scale else tr("not to scale"), max(
                item.w_mm, 60.0))
    d.add(item.marks, 0, OVER + STAMP * bool(item.stamp))
    if item.stamp:
        wide = text_width(item.stamp, 3.0, True) + 6
        y = OVER - 2
        d.box(0, y, wide, 6.5, "#c62828", .4, "#ffffff")
        d.text(wide / 2, y + 4.7, item.stamp, 3.0, "#c62828", "center", True)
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
    k, m = w / 120.0, h / 46.0
    d.box(0, 0, w, h, INK, .5, "#ffffff")
    d.box(0, 0, w, 11 * m, INK, .5, HEAD)
    d.text(4, 7.2 * m, got.get(0, ("", ""))[0], 4.0, "#ffffff", bold=True)
    if got.get(0, ("", ""))[1]:
        d.text(w - 4, 7 * m, got[0][1], 2.4, "#f5a35c", "right", True)

    def cell(i, x, y, wide, high, size) -> None:
        name, value = got.get(i, ("", ""))
        d.box(x * k, y * m, wide * k, high * m, INK, .2)
        size *= min(k, m)
        d.text(x * k + 1.5, y * m + 3.2, name, 1.8, THIN)
        fit = min(size, size * (wide * k - 3) / max(text_width(
            value, size, True), 1e-6))
        d.text(x * k + 1.5, (y + high) * m - 1.8, value, fit, INK, bold=True)
    cell(1, 0, 11, 90, 11.5, 2.6)
    cell(2, 90, 11, 30, 11.5, 3.4)
    cell(3, 0, 22.5, 90, 11.5, 2.6)
    cell(4, 90, 22.5, 30, 11.5, 2.2)
    cell(5, 0, 34, 56, 12, 2.0)
    cell(6, 56, 34, 22, 12, 2.0)
    cell(7, 78, 34, 18, 12, 2.4)
    cell(8, 96, 34, 24, 12, 2.0)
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
    for e in comp.etiquetas:
        if not e.hidden:
            _label(d, e)
    c = comp.cajetin
    if c is not None and c.layout == "structure" and not c.hidden:
        d.add(title_block([[a, expand_fields(str(b or ""))]
                           for a, b in c.campos], c.w_mm, c.h_mm, c.drawn),
              c.x_mm, c.y_mm)
    return d.marks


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
          "cotas": "dimensions", "cotas_ang": "dimensions", "cotas_rad":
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
    away when all are made again. One of the user's own that took a drawing
    has no lists."""
    return [c for c in ours(scene) if any(d.role == "lists"
                                          for d in c.drawings)]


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
        self._drawings = [(c, list(c.drawings)) for c in self._before]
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
            c.drawings.insert(max(len(c.drawings) - 1, 0), item)
            touched.append(c)
        for c in {id(c): c for c in touched}.values():
            if c.cajetin is None or c.cajetin.layout != "structure":
                continue
            _scaled(c)
            if self.revised:
                row = c.cajetin.campos[7]
                if str(row[1]).isdigit():
                    row[1] = f"{int(row[1]) + 1:0{len(row[1])}d}"
        scene.version += 1

    def undo(self, scene) -> None:
        scene.compositions[:] = self._before
        for c, drawings_ in self._drawings:
            c.drawings[:] = drawings_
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
            own = next((d for d in c.drawings if d.role == "lists"), None)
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
            self._before.append((c, c.cajetin, c.margin_mm, c.margins_mm,
                                 [(d, d.x_mm, d.y_mm, d.h_mm)
                                  for d in c.drawings]))
            was, now = c.sides_mm(), new.sides_mm()
            for d in c.drawings:
                if d.role == "drawing":
                    d.x_mm = round(d.x_mm + now[0] - was[0], 2)
                    d.y_mm = round(d.y_mm + now[1] - was[1], 2)
            c.cajetin, c.margin_mm = block, new.margin_mm
            c.margins_mm = new.margins_mm
            if own is not None:
                at = new.drawings[0]
                own.x_mm, own.y_mm, own.h_mm = at.x_mm, at.y_mm, at.h_mm
        scene.version += 1

    def undo(self, scene) -> None:
        for c, block, margin, sides, places in self._before:
            c.cajetin, c.margin_mm, c.margins_mm = block, margin, sides
            for d, x, y, h in places:
                d.x_mm, d.y_mm, d.h_mm = x, y, h
        scene.version += 1


# ---- kept up to date ------------------------------------------------------------------------------------------

def stale(scene, whole) -> list:
    """The drawings of the sheets that are not as the model is: their pieces
    changed, or pass no more, or pass again; and the notes that no longer say
    what the criteria do."""
    out, notes, shown = [], notes_of(whole.criteria), lists_of(whole)
    for comp in scene.compositions:
        for d in comp.drawings:
            if d.role == "lists" and (d.notes and d.notes != notes
                                      or d.key != shown):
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


_FIELDS = ("w_mm", "h_mm", "title", "scale", "marks", "steel", "amounts",
           "key", "pieces", "sign", "stamp")


def renewed(scene, whole, s, three: bool = True) -> dict:
    """What brings the sheets up to date, for :class:`SheetsCommand`:
    ``changes`` ``(item, {field: value})``, empty for one whose piece is gone;
    ``more`` ``(sheet, item)`` of those that were on none — a column that is
    no longer like the others —, and ``new`` sheets for what fits on none.
    One that grew over another goes to a free place."""
    late = [d for _c, d in stale(scene, whole)]
    lost = left_out(scene, whole)
    comps = [c for c in scene.compositions if any(
        d.role == "drawing" and d.key for d in c.drawings)]
    changes, more, new = [], [], []
    done: set = set()
    for paper in dict.fromkeys(map(paper_of, comps)):
        here = [(c, d) for c in comps if paper_of(c) == paper for d in c.drawings
                if d.role == "drawing" and d.key]
        mine = [(c, d) for c, d in here if any(d is x for x in late)]
        keys = {tuple(d.key[:4 if d.key[0] == "isolines" else 3])
                for _c, d in mine}
        # Columns are drawn by those alike: one that changes, all of them.
        columns = any(k[0] == "columns" for k in keys) or any(
            g.kind == "columns" and g.name in lost for g in whole.groups)
        columns = columns and any(d.key[0] == "columns" for _c, d in here)
        if columns:
            on = {n for _c, d in here for n in d.pieces}
            keys |= {("columns", g.name, "") for g in whole.groups
                     if g.kind == "columns" and (chosen(whole, g.name)
                                                 or on & set(g.pieces))}
            mine = [(c, d) for c, d in here if d.key[0] == "columns"
                    or any(d is x for _c2, x in mine)]
        for g in whole.groups:
            if g.name in lost and g.kind != "columns" and any(
                    d.key[0] == g.kind for _c, d in here):
                keys.add((g.kind, g.name, g.storey))
        if not keys:
            continue
        rows = drawings(whole, s, {k[0] for k in keys}, paper, three, keys)
        made = {tuple(d.key): (sort, words, d) for sort, words, d in rows}
        for _c, d in mine:
            got = made.pop(tuple(d.key), None)
            if got is None:
                changes.append((d, {}))
                continue
            fresh = item_of(whole, got[2])
            change = {k: getattr(fresh, k) for k in _FIELDS}
            if any(change[k] != getattr(d, k) for k in _FIELDS):
                changes.append((d, change))
        for key, (sort, words, d) in made.items():
            if key in done:
                continue
            done.add(key)
            item = item_of(whole, d)
            where = next((c for c in reversed(comps) if paper_of(c) == paper and (
                any(x.key and x.key[0] == key[0] for x in c.drawings))), None)
            spot = _free(where, item, changes, more) if where else None
            if spot is not None:
                item.x_mm, item.y_mm = spot
                more.append((where, item))
                continue
            new += _another(scene, whole, paper, [(sort, words, d)], new)
    notes, shown = notes_of(whole.criteria), lists_of(whole)
    said = [(d, {"notes": notes if d.notes else [], "key": shown})
            for c in scene.compositions for d in c.drawings
            if d.role == "lists" and any(d is x for x in late)]
    # What grew over another, or over the edge of its sheet.
    for i, (d, change) in enumerate(changes):
        if not change:
            continue
        c = next(c for c in comps if any(x is d for x in c.drawings))
        if (change["w_mm"], change["h_mm"]) == (d.w_mm, d.h_mm):
            continue
        trial = DesenhoItem(x_mm=d.x_mm, y_mm=d.y_mm, w_mm=change["w_mm"],
                            h_mm=change["h_mm"])
        if _clear(c, trial, d, changes, more):
            continue
        spot = _free(c, trial, changes, more, d)
        if spot is not None:
            change.update(x_mm=spot[0], y_mm=spot[1])
            continue
        # Nowhere on its sheet: on another.
        sort = d.key[0]
        fresh = DesenhoItem(x_mm=0, y_mm=0)
        for k in _FIELDS:
            setattr(fresh, k, change[k])
        changes[i] = (d, {})
        comp = empty(paper_of(c), *_numbered(scene, new), tr(KINDS[sort]),
                     _signed(c), _noted(c), whole.sheet)
        left, top, *_more = comp.sides_mm()
        fresh.x_mm, fresh.y_mm = left + 6.0, top + 5.0
        comp.drawings.insert(0, fresh)
        _scaled(comp)
        new.append(comp)
    return {"changes": changes + said, "more": more, "new": new}


def _numbered(scene, new) -> tuple[str, int]:
    """The prefix and the number of the next sheet."""
    names = [str(c.cajetin.campos[2][1]) for c in [*made_here(scene), *new]
             if c.cajetin is not None and len(c.cajetin.campos) > 2]
    best = ("EST", 0)
    for words in names:
        head, _, tail = words.rpartition("-")
        if tail.isdigit() and int(tail) > best[1]:
            best = head, int(tail)
    return best[0], best[1] + 1


def _signed(comp) -> tuple:
    rows = comp.cajetin.campos if comp.cajetin is not None else ()
    return (rows[5][1], rows[6][1]) if len(rows) > 6 else ("", "")


def _noted(comp) -> list:
    return next((d.notes for d in comp.drawings if d.role == "lists"), [])


def _another(scene, whole, paper, rows, new) -> list:
    like = next(iter(made_here(scene)), None)
    prefix, n = _numbered(scene, new)
    return laid(rows, paper, whole, prefix, n,
                _signed(like) if like else ("", ""), _noted(like)
                if like else ())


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

