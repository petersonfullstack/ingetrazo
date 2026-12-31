# SPDX-License-Identifier: GPL-3.0-or-later
"""The sheets of the structure: which drawings there are, how they are laid on
the paper one beside the other, the list and the summary of their steel, and
what keeps them up to date with the model. A drawing is one item of a sheet
(:class:`core.composition.DesenhoItem`): it goes whole to another place or
another sheet, and the lists of both follow it."""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict

from core import calc_drawings, nbr6118
from core.calc_checks import FAIL
from core.composition import (PAPER_SIZES_MM, PT_TO_MM, Cajetin,
                              Composicion, DesenhoItem, expand_fields)
from core.drafting import HEAD, INK, THIN, Draft, num, text_width
from core.history import Command
from core.i18n import tr

PAPERS = ("A0", "A1", "A2", "A3")
#: The margin, the column of the lists at the right of a sheet, the room
#: between drawings and over each for its title, mm.
MARGIN, LISTS, GAP, OVER = 5.0, 120.0, 12.0, 15.0
#: The title block, mm.
BLOCK = (120.0, 46.0)
#: What may be drawn, in the order of the sheets: ``{key: words}``.
KINDS = {"forms": "Formwork plans", "foundation": "Plan of the foundation",
         "footings": "Foundations", "columns": "Structural columns",
         "beams": "Beams", "slabs": "Slabs", "walls": "Concrete walls",
         "stairs": "Stairs"}
STEEL = 7850.0


# ---- what there is to draw ------------------------------------------------------------------------------

def room_of(paper: str) -> tuple:
    """The width and the height a drawing may have on a sheet."""
    h, w = sorted(PAPER_SIZES_MM[paper])
    return w - 2 * MARGIN - LISTS - 16.0, h - 2 * MARGIN - OVER - 10.0


def drawings(whole, s, kinds, paper: str, three: bool = True,
             keys=None) -> list:
    """The drawings of some kinds: ``[(kind, storey, Drawing)]``. ``keys``:
    only those."""
    room = room_of(paper)
    out = []

    def add(sort, words, some) -> None:
        out.extend((sort, words, d) for d in some)

    def asked(*key) -> bool:
        return keys is None or any(k[:len(key)] == key for k in keys)
    if "forms" in kinds:
        for st in s.storeys:
            if not st.alone and asked("forms", st.name, st.key):
                add("forms", st.name, calc_drawings.forms(
                    whole, s, st, room))
    if "foundation" in kinds and asked("foundation"):
        add("foundation", "", calc_drawings.foundation(
            whole, s, room))
    groups: dict = defaultdict(list)
    for g in whole.groups:
        if g.of is not None and any(whole.sets.get(n) for n in g.pieces):
            groups[g.kind].append(g)
    for g in groups["footings"] if "footings" in kinds else ():
        if not asked(g.kind, g.name, g.storey):
            continue
        kind = getattr(g.of, "kind", "")
        add("footings", "", calc_drawings.mat(
            whole, g, s, room)            if kind == "raft" else calc_drawings.base(whole, g, room))
    if "columns" in kinds:
        stacks = [g for g in groups["columns"]]
        for some in calc_drawings.alike(whole, stacks):
            if any(asked(g.kind, g.name) for g in some):
                add("columns", "",
                    calc_drawings.column(whole, some, room, three))
    order = {st.key: k for k, st in enumerate(s.storeys)}
    for g in sorted(groups["beams"], key=lambda g: order.get(
            g.storey, 99)) if "beams" in kinds else ():
        if asked(g.kind, g.name, g.storey):
            add("beams", whole.storeys.get(g.storey, ""),
                calc_drawings.beam(whole, g, room, three))
    for g in groups["slabs"] if "slabs" in kinds else ():
        if asked(g.kind, g.name, g.storey):
            add("slabs", whole.storeys.get(g.storey, ""),
                calc_drawings.slab(whole, g, s, room))
    for kind, draw in (("walls", calc_drawings.wall),
                       ("stairs", calc_drawings.base)):
        for g in groups[kind] if kind in kinds else ():
            if asked(g.kind, g.name, g.storey):
                add(kind, "", draw(whole, g, room))
    return out


def item_of(whole, d) -> DesenhoItem:
    """A drawing as an item of a sheet, with a warning when its piece does not
    pass."""
    bad = [g.name for g in whole.groups if set(g.pieces) & set(d.pieces)
           and (found := whole.known(g)) is not None and found.result == FAIL]
    return DesenhoItem(
        w_mm=round(d.w, 2), h_mm=round(d.h + OVER, 2), title=d.title,
        scale=d.scale, marks=d.marks, steel=d.steel, amounts=[
            list(a) for a in d.amounts], key=list(d.key), pieces=list(
                d.pieces), sign=sign(whole, d.pieces), stamp=tr(
                    "DOES NOT PASS: not to be built") if bad else "")


def sign(whole, pieces) -> str:
    """What a drawing hangs on: the bars and the shape of its pieces."""
    return hashlib.sha1(json.dumps([
        [str(n), whole.marks.get(n, ""), _form(whole, n)]
        for n in sorted(pieces)]).encode()).hexdigest()[:12]


def _form(whole, n: int) -> str:
    m = whole.members.all.get(n)
    return "" if m is None else repr([getattr(m, k, None) for k in (
        "at", "size", "z", "length", "width", "height")])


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
    board = last = None
    floors: list = []
    for sort, floor, d in rows:
        item = item_of(whole, d)
        spot = None
        if board is not None and sort == last:
            spot = board.put(item.w_mm, item.h_mm)
            if spot is not None and list_height([*out[-1].drawings, item]
                                                ) > _list_room(out[-1]):
                spot = None
        if spot is None:
            comp = empty(paper, prefix, first + len(out), tr(KINDS[sort]),
                         by, notes)
            floors.append([])
            out.append(comp)
            w, h = comp.page_size_mm()
            board, last = _Board(w - 2 * MARGIN - LISTS - 16.0,
                                 h - 2 * MARGIN - 10.0), sort
            spot = board.put(item.w_mm, item.h_mm) or (0.0, 0.0)
        item.x_mm = round(MARGIN + 6.0 + spot[0], 2)
        item.y_mm = round(MARGIN + 5.0 + spot[1], 2)
        out[-1].drawings.insert(len(out[-1].drawings) - 1, item)
        if floor and floor not in floors[-1]:
            floors[-1].append(floor)
    for comp, names in zip(out, floors):
        if names:                         # the storeys it is of
            words = f" — {', '.join(names)}"
            comp.name += words
            comp.cajetin.campos[3][1] += words
        scales = sorted({x for d in comp.drawings if d.scale
                         for x in d.scale.split(" / ")},
                        key=lambda t: float(t[2:]))
        comp.cajetin.campos[4][1] = " / ".join(scales)
    return out


def empty(paper: str, prefix: str, n: int, words: str, by=("", ""),
          notes=()) -> Composicion:
    """A sheet with its title block and its lists, and nothing drawn; ``by``
    is the engineer and their number."""
    number = f"{prefix}-{n:02d}"
    comp = Composicion(name=f"{number} {words}", paper=paper, landscape=True,
                       margin_mm=MARGIN, border=True)
    w, h = comp.page_size_mm()
    comp.cajetin = Cajetin(
        x_mm=w - MARGIN - BLOCK[0], y_mm=h - MARGIN - BLOCK[1],
        w_mm=BLOCK[0], h_mm=BLOCK[1], layout="structure", campos=[
            [tr("Structural Design").upper(), ""], [tr("PROJECT"),
                                                    "{proyecto}"],
            [tr("SHEET"), number], [tr("DRAWING"), words], [tr("SCALE"), ""],
            [tr("RESPONSIBLE ENGINEER"), by[0]], ["CREA", by[1]],
            [tr("REVISION"), "00"], [tr("DATE"), "{fecha}"]])
    comp.drawings = [DesenhoItem(
        x_mm=w - MARGIN - LISTS, y_mm=MARGIN + 6.0, w_mm=LISTS, h_mm=round(
            _list_room(comp), 2), role="lists", notes=list(notes))]
    return comp


def _list_room(comp) -> float:
    return comp.page_size_mm()[1] - 2 * MARGIN - BLOCK[1] - 10.0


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


def list_height(items, row: float = 4.6) -> float:
    rows, summary, _kg, concrete = _amounts(items)
    return (5.6 + row * (len(rows) + 1) + 5) * bool(rows) + (
        5.6 + row * (len(summary) + 2) + 5) * bool(summary) + (
            5.6 + row * (len(concrete) + 1) + 5) * bool(concrete) + 22.0


def lists(comp, own: DesenhoItem) -> list:
    """The strokes of the lists of a sheet, from the drawings that are on it
    now: every bar by piece and number, the steel by size, the concrete and
    the formwork; and the notes."""
    items = [d for d in comp.drawings if d.role == "drawing"
             and not d.hidden]
    rows, summary, kg, concrete = _amounts(items)
    d = Draft()
    room = own.h_mm
    row = min(4.6, max(2.6, 4.6 * room / max(list_height(items), 1e-6)))
    size = 2.0 * row / 4.6
    y = 0.0
    if rows:
        cells = [[r, "", "", "", "", ""] if isinstance(r, str) else [
            r["steel"], r["n"], num(r["d"]), r["count"],
            tr("varies") if r["cut"] is None else r["cut"], r["total"]]
            for r in rows]
        y = _titled(d, y, tr("List of the steel").upper(), [
            tr("STEEL"), "N", "ø (mm)", tr("COUNT"), tr("EACH (cm)"),
            tr("TOTAL (cm)")], cells, [18, 10, 17, 18, 27, 30], size, row)
    if summary:
        cells = [[steel, num(dd), num(long), num(w)]
                 for steel, dd, long, w in summary]
        y = d.table(0, y, tr("Summary of the steel").upper(), [
            tr("STEEL"), "ø (mm)", tr("LENGTH (m)"), tr("WEIGHT (kg)")],
            [*cells, ["", "", "TOTAL", num(kg)]], [30] * 4, size, row,
            (len(cells),)) + 5
    if concrete:
        cells = [[f"C{grade}", num(v, 2), num(f, 1),
                  num(kg / v, 0) if len(concrete) == 1 and v and kg else "—"]
                 for grade, (v, f) in sorted(concrete.items())]
        y = d.table(0, y, tr("Concrete and formwork").upper(), [
            "fck", tr("VOLUME (m³)"), tr("FORMWORK (m²)"), tr(
                "STEEL (kg/m³)")], cells, [30] * 4, size, row) + 5
    notes = [n for n in own.notes if n]
    if notes:
        lines = []
        for k, words in enumerate(notes):
            lines += _wrapped(f"{k + 1}. {words}", 1.9, LISTS - 2)
        y = max(y + 3, room - 3.4 * len(lines))
        d.text(0, y - 1.5, tr("NOTES"), 2.3, INK, bold=True)
        for k, words in enumerate(lines):
            d.text(0, y + 3 + 3.4 * k, words, 1.9)
    return d.marks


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


def _wrapped(words: str, height: float, wide: float) -> list[str]:
    out, line = [], ""
    for w in words.split():
        if line and text_width(f"{line} {w}", height) > wide:
            out.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    return [*out, line]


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
            + " " + item.scale)
    d.add(item.marks, 0, OVER)
    if item.stamp:
        wide = text_width(item.stamp, 3.0, True) + 6
        y = OVER + 1
        d.box(0, y, wide, 6.5, "#c62828", .4, "#ffffff")
        d.text(wide / 2, y + 4.7, item.stamp, 3.0, "#c62828", "center", True)
    return d.marks


def title_block(rows, w: float, h: float) -> list:
    """The title block of the structure, from its rows with their fields
    filled."""
    d = Draft()
    got = {k: (str(r[0]), str(r[1])) for k, r in enumerate(rows)}
    k, m = w / BLOCK[0], h / BLOCK[1]
    d.box(0, 0, w, h, INK, .5, "#ffffff")
    d.box(0, 0, w, 11 * m, INK, .5, HEAD)
    d.text(4, 7.2 * m, got.get(0, ("", ""))[0], 3.3, "#ffffff", bold=True)
    if got.get(0, ("", ""))[1]:
        d.text(w - 4, 7 * m, got[0][1], 2.4, "#f5a35c", "right", True)

    def cell(i, x, y, wide, high, size) -> None:
        name, value = got.get(i, ("", ""))
        d.box(x * k, y * m, wide * k, high * m, INK, .2)
        d.text(x * k + 1.5, y * m + 2.8, name, 1.4, THIN)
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
    m = comp.margin_mm
    d.box(0, 0, w, h, THIN, .13)
    d.box(m, m, w - 2 * m, h - 2 * m, INK, .5)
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
        x0, y0, x1, y1 = f.x_mm, f.y_mm, f.x_mm + f.w_mm, f.y_mm + f.h_mm
        if f.hidden:
            continue
        if f.kind in ("linea", "flecha"):
            d.line(x0, y1 if f.invert else y0, x1, y0 if f.invert else y1,
                   f.color, f.stroke_mm)
        elif f.kind == "rect":
            d.box(x0, y0, f.w_mm, f.h_mm, f.color, f.stroke_mm,
                  f.fill_color if f.fill else None)
    c = comp.cajetin
    if c is not None and c.layout == "structure" and not c.hidden:
        d.add(title_block([[a, expand_fields(str(b or ""))]
                           for a, b in c.campos], c.w_mm, c.h_mm), c.x_mm,
              c.y_mm)
    return d.marks


def ours(scene) -> list:
    """The sheets of the document with drawings of the structure."""
    return [c for c in scene.compositions if c.drawings]


class SheetsCommand(Command):
    """New sheets in the document in place of ``gone``, and drawings of those
    there are made again: ``changes`` as :func:`renewed` has them. One whose
    piece is gone leaves its sheet."""

    keeps_paint = keeps_groups = True

    def __init__(self, new=(), gone=(), changes=()) -> None:
        self.new, self.gone = list(new), list(gone)
        self.changes = list(changes)
        self._before: list | None = None

    def do(self, scene) -> None:
        self._before = list(scene.compositions)
        self._drawings = [(c, list(c.drawings)) for c in self._before]
        self._fields = [(d, {k: getattr(d, k) for k in change})
                        for d, change in self.changes]
        kept = [c for c in self._before if not any(c is g
                                                   for g in self.gone)]
        scene.compositions[:] = kept + self.new
        for d, change in self.changes:
            for k, v in change.items():
                setattr(d, k, v)
            if not change:
                for c in kept:
                    c.drawings[:] = [x for x in c.drawings if x is not d]
        scene.version += 1

    def undo(self, scene) -> None:
        scene.compositions[:] = self._before
        for c, drawings_ in self._drawings:
            c.drawings[:] = drawings_
        for d, was in self._fields:
            for k, v in was.items():
                setattr(d, k, v)
        scene.version += 1


# ---- kept up to date ------------------------------------------------------------------------------------------

def stale(scene, whole) -> list:
    """The drawings of the sheets whose pieces changed since."""
    out = []
    for comp in scene.compositions:
        for d in comp.drawings:
            if d.role == "drawing" and d.key and d.sign != sign(
                    whole, d.pieces):
                out.append((comp, d))
    return out


def renewed(scene, whole, s, items=None) -> list[tuple]:
    """``(item, {field: value})`` for the drawings to be made again where they
    are; those whose piece is gone have an empty change."""
    some = items if items is not None else [
        d for _c, d in stale(scene, whole)]
    papers = {id(d): c.paper for c in scene.compositions for d in c.drawings}
    out = []
    for paper in {papers.get(id(d), "A1") for d in some}:
        mine = [d for d in some if papers.get(id(d), "A1") == paper]
        keys = {tuple(d.key[:3]) for d in mine}
        made = {tuple(d.key): d for _s, _w, d in drawings(
            whole, s, {k[0] for k in keys}, paper if paper in PAPERS
            else "A1", keys=keys)}
        for d in mine:
            new = made.get(tuple(d.key))
            if new is None:
                out.append((d, {}))
                continue
            fresh = item_of(whole, new)
            out.append((d, {k: getattr(fresh, k) for k in (
                "w_mm", "h_mm", "title", "scale", "marks", "steel",
                "amounts", "pieces", "sign", "stamp")}))
    return out


def notes_of(criteria) -> list[str]:
    """What the sheets say of the materials."""
    covers = [f"{tr(words)} {num(criteria.cover(k) * 100)} cm"
              for k, words in (("slab", "slabs"), ("beam", "beams"), (
                  "column", "columns"), ("foundation", "foundations"))]
    return [tr("Dimensions in centimetres, bars in millimetres, levels in "
               "metres."),
            tr("Concrete") + ": " + ", ".join(sorted({
                f"C{criteria.concrete(k).grade}" for k in (
                    "slab", "beam", "column", "foundation")}))
            + ". " + tr("Steel") + " CA-50, CA-60.",
            tr("Cover") + ": " + ", ".join(covers) + ".",
            tr("Bars, lengths and amounts read from the model.")]

