# SPDX-License-Identifier: GPL-3.0-or-later
"""The properties of a sheet and of what is on it, as the Properties panel
lists them (:class:`core.bim_sheet.Section`). What a drawing says of the
structure is only read there: it is of the pieces."""
from __future__ import annotations

from core import calc_drawings, calc_sheets, sheet_tables, sheet_views
from core.bim_sheet import Row, Section
from core.composition import (PAPER_SIZES_MM, CompoundCommand, DesenhoItem,
                              EditItemCommand, MarcoVista)
from core.i18n import tr

PAPERS = ("A0", "A1", "A2", "A3", "A4")


def title_of(item) -> str:
    """What the panel calls a thing of a sheet."""
    if isinstance(item, MarcoVista):
        return item.title_text or tr("Model in 3D")
    if item.role == "table":
        return sheet_tables.title_of(item.table)
    return item.title


def _put_row(comp, k: int, value: str) -> EditItemCommand:
    """A row of the title block with another value."""
    rows = [list(r) for r in comp.cajetin.campos]
    rows[k][1] = value
    return EditItemCommand(comp.cajetin, {"campos": rows})


def repapered(comp, paper: str, landscape: bool):
    """The sheet on another paper: its title block stays in its corner and
    the tables in their column, over it; the rest, where it was."""
    w, h = comp.page_size_mm()
    a, b = sorted(PAPER_SIZES_MM[paper])
    wide, high = (b, a) if landscape else (a, b)
    out = [EditItemCommand(comp, {"paper": paper, "landscape": landscape})]
    dx, dy = wide - w, high - h
    block = comp.cajetin
    if block is not None:
        edge = min(block.x_mm, w - comp.sides_mm()[2] - calc_sheets.SIDE) - .1
        for d in (block, *comp.drawings, *comp.shapes):
            side = d is block or d.x_mm >= edge
            if side:
                low = d is block or getattr(d, "table", {}).get("foot")
                out.append(EditItemCommand(d, {
                    "x_mm": round(d.x_mm + dx, 2),
                    "y_mm": round(d.y_mm + dy * bool(low), 2)}))
    return CompoundCommand(out)


def sheet_sections(comp) -> list[Section]:
    """Of the sheet itself."""
    rows = comp.cajetin.campos if comp.cajetin is not None else []
    ours = comp.cajetin is not None and comp.cajetin.layout == "structure"
    first = []
    if ours and len(rows) > 2:
        number, _, many = str(rows[2][1]).partition("/")

        def renumber(v):
            return CompoundCommand([_put_row(comp, 2, v + (
                f"/{many}" if many else "")), EditItemCommand(comp, {
                    "name": comp.name.replace(number, v, 1)})]) \
                if v.strip() else None
        first.append(Row(tr("Number"), number, "text", renumber))

    def rename(v):
        if not v.strip():
            return None
        out = [EditItemCommand(comp, {"name": v})]
        if ours:
            head = str(rows[2][1]).partition("/")[0]
            words = v[len(head):].strip() if v.startswith(head) else v
            out.append(_put_row(comp, 3, words))
        return CompoundCommand(out)
    first.append(Row(tr("Name"), comp.name, "text", rename))
    paper = comp.paper if comp.paper in PAPERS else None
    w, h = comp.page_size_mm()
    first += [
        Row(tr("Paper"), paper, "choice", lambda v: v and repapered(
            comp, v, comp.landscape), (*((p, p) for p in PAPERS), *(
                ((None, f"{w:g} x {h:g} mm"),) if paper is None else ()))),
        Row(tr("Landscape"), comp.landscape, "check", lambda v: repapered(
            comp, paper, bool(v)) if paper else None)]
    out = [Section("sheet", tr("Drawing sheet"), first)]
    if ours:
        words = []
        for k, row in enumerate(rows):
            if k in (2, 3):
                continue
            label = str(row[0]).capitalize() if k else tr("Under the title")
            words.append(Row(label if label != "Crea" else "CREA", str(
                row[1]), "text", lambda v, k=k: _put_row(comp, k, v)))
        words.insert(0, Row(tr("Title"), str(rows[0][0]), "text",
                            lambda v: _put_title(comp, v)))
        out.append(Section("block", tr("Sheet title block"), words))
    there = [*(d for d in comp.drawings if d.role != "table"), *comp.frames]
    out.append(Section("views", tr("Views on the sheet"), [
        *(Row(calc_sheets.number_of(comp, d) if isinstance(d, DesenhoItem)
              else d.title_number, title_of(d)) for d in there if not (
                  isinstance(d, DesenhoItem) and d.number == "—")),
        Row("", "", button=(tr("Add view…"), "sheet_add"))]))
    return out


def _put_title(comp, words: str) -> EditItemCommand:
    rows = [list(r) for r in comp.cajetin.campos]
    rows[0][0] = words
    return EditItemCommand(comp.cajetin, {"campos": rows})


def item_sections(scene, shelf, comp, item) -> list[Section]:
    """Of a drawing, a table or a view in 3D on the sheet."""
    if isinstance(item, MarcoVista):
        return [Section("view", tr("View on the sheet"), [
            Row(tr("Title"), item.title_text, "text", lambda v:
                EditItemCommand(item, {"title_text": v})),
            Row(tr("Number"), item.title_number, "text", lambda v:
                EditItemCommand(item, {"title_number": v})),
            Row(tr("Scale"), tr("not to scale")),
            Row("", "", button=(tr("Frame the model"), "sheet_frame"))])]
    if item.role == "table":
        return _of_table(comp, item)
    scale = item.scale.partition(" ")[0]
    now = int(float(scale[2:])) if scale.startswith("1:") else None
    # Its own title stays when it is drawn again; left empty, that of the
    # piece comes back.
    rows = [Row(tr("Title"), item.title, "text", lambda v: EditItemCommand(
        item, {"title": v or item.title, "own": {
            k: x for k, x in {**item.own, "title": v}.items() if x}}))]
    if item.number != "—":
        rows.append(Row(tr("Number"), calc_sheets.number_of(comp, item),
                        "text", lambda v: EditItemCommand(
                            item, {"number": v.strip()})))
    if now and not (item.key and item.key[0] == "details"):
        sizes = sorted({*calc_drawings.SCALES, now})

        def rescale(v):
            change = sheet_views.rescaled(scene, shelf, item, v)
            return EditItemCommand(item, change) if change else None
        rows.append(Row(tr("Scale"), now, "choice", rescale, tuple(
            (n, f"1:{n}") for n in sizes)))
    else:
        rows.append(Row(tr("Scale"), item.scale or tr("not to scale")))
    out = [Section("view", tr("View on the sheet"), rows)]
    if item.own.get("moved"):
        rows.append(Row("", "", button=(tr("Put the words back"),
                                        "sheet_words")))
    return out + _of_design(item, shelf)


def _of_design(item, shelf) -> list[Section]:
    """The steel and the concrete of a drawing, to read."""
    if not item.steel:
        return []
    from core.units import localized
    kg = calc_sheets.weight([item])
    vol = sum(float(a[2]) for a in item.amounts)
    return [Section("steel", tr("From the design"), [
        Row(tr("Steel"), localized(f"{kg:.1f} kg")),
        Row(tr("Concrete"), localized(f"{vol:.2f} m³")),
        Row(tr("State"), item.stamp or (tr("passes") if
            shelf.checked(item) else tr("being checked…")))])]


def read_sections(item, shelf) -> list[Section]:
    """Of a drawing that is only looked at."""
    if item is None or item.role == "table":
        return []
    return [Section("view", tr("View on the sheet"), [Row(tr(
        "Scale"), item.scale or tr("not to scale"))]), *_of_design(item, shelf)]


def _of_table(comp, item) -> list[Section]:
    table, what = item.table, item.table["what"]
    look = sheet_tables.look_of(comp)

    def put(wide=None, **change):
        now = {k: v for k, v in {**table, **change}.items()
               if v is not None}
        trial = DesenhoItem(role="table", table=now, w_mm=wide or item.w_mm,
                            h_mm=item.h_mm)
        return EditItemCommand(item, {
            "table": now, "w_mm": trial.w_mm,
            "h_mm": sheet_views.high_of(comp, trial)})
    out = [Section("table", tr("Table"), [
        Row(tr("Title"), sheet_tables.title_of(table), "text",
            lambda v: put(title=v or None)),
        Row(tr("Width (mm)"), round(item.w_mm), "number",
            lambda v: put(max(float(v), 30.0)))])]
    have = sheet_tables.COLUMNS.get(what)
    if have:
        shown = sheet_tables.columns_of(table, look)
        words, _w = sheet_tables.heads(what, list(have), look)

        def tick(key, on):
            now = [k for k in have if (k in shown and k != key)
                   or (k == key and on)]
            return put(columns=now) if now else None
        out.append(Section("columns", tr("Columns"), [
            Row(w, k in shown, "check", lambda on, k=k: tick(k, on))
            for k, w in zip(have, words)]))
    return out
