# SPDX-License-Identifier: GPL-3.0-or-later
"""What may be put on a sheet, as the navigator lists it: the views and the
tables of the project, the drawings of the structure and its tables, and the
model in 3D; and what keeps a sheet as the model is. Each is known by a key:
``("view", n)`` is the engine's view ``n``, ``("piece", kind, name, storey,
part)`` a drawing of the structure, ``("table", what)`` one of its tables and
``("three", …)`` a view of some of its pieces."""
from __future__ import annotations

import hashlib
import json
import uuid

from core import calc_sheets, sheet_layout, sheet_tables
from core.bim_engine import EngineError, EngineRefused
from core.composition import DesenhoItem, MarcoVista
from core.i18n import tr
from core.sheet_themes import in_3d

#: The kinds of drawings of the structure, as branches of the navigator.
BRANCHES = {"forms": "structural-plan", "cuts": "section",
            "foundation": "foundation-plan", "footings": "drafting-view",
            "columns": "drafting-view", "beams": "drafting-view",
            "slabs": "structural-plan", "walls": "drafting-view",
            "stairs": "drafting-view", "loads": "structural-plan",
            "isolines": "structural-plan", "details": "legend"}
#: After the mark of a sheet: every check of what is on it was made.
CHECKED = "*"
#: The size of a view of the model put on a sheet, mm.
VIEW = (230.0, 170.0)


def uid_of(thing) -> str:
    """The name of a sheet or of an item of one, given when it has none."""
    if not thing.uid:
        thing.uid = uuid.uuid4().hex
    return thing.uid


def sheet_of(scene, uid: str):
    return next((c for c in scene.compositions if c.uid == uid), None)


def mark(scene) -> str:
    """What the drawings of the structure come from: the model, its bars and
    the forces it has."""
    link, kept = scene.bim, scene.calc_results
    up = link is not None and link.awake
    said = scene.plugin_data.get("calc", {})
    key = (link.project["revision"] if up else None, id(said), id(kept))
    was = scene.__dict__.get("_sheet_mark")
    if was is None or was[0] != key:
        # Who signs, the title block and the colours change no drawing.
        said = {**said, "sheets": {
            k: v for k, v in (said.get("sheets") or {}).items() if k not in (
                "engineer", "crea", "signed", "look", "block", "margins",
                "layers", "only", "no_lists")}}
        was = scene.__dict__["_sheet_mark"] = key, hashlib.sha1(json.dumps([
            link.project["elements"] if up else 0, said, kept and kept.mark],
            sort_keys=True, default=str).encode()).hexdigest()[:16]
    return was[1]


class Shelf:
    """The drawings of the structure of a document, made once for a state of
    the model."""

    def __init__(self, scene) -> None:
        self.scene = scene
        self.whole = None
        self._looking = None
        self._mark = ""
        self._rows: dict = {}

    def ready(self) -> bool:
        """Whether they are at hand as the model is now."""
        return self.whole is not None and self._mark == mark(self.scene)

    def there(self) -> bool:
        """Whether the document has a structure worked out."""
        return self.scene.calc_results is not None

    def load(self) -> bool:
        """Reads the design; whether there is one."""
        if self.ready():
            return True
        if self.scene.bim is None or self.scene.bim.asleep() is not None:
            return False
        from core import calc_design
        self.whole, self._rows = calc_design.read(self.scene), {}
        self._mark = mark(self.scene)
        return self.whole is not None

    def checking(self, comp) -> bool:
        """Whether the checks of the pieces on a sheet are still being made,
        beside the program."""
        on = {n for d in comp.drawings for n in d.pieces}
        left = [g for g in self.whole.groups if on & set(g.pieces)
                and self.whole.known(g) is None]
        if left and (self._looking is None or not self._looking.is_alive()):
            from core.calc_design import Looking
            self._looking = Looking(self.whole, left)
            self._looking.start()
        return bool(left)

    def checked(self, item) -> bool | None:
        """Whether the pieces of a drawing pass; None while it is not
        known."""
        bad = calc_sheets._fails(self.whole, item.pieces) \
            if self.whole is not None and item.pieces else None
        return None if bad is None else not bad

    def stamp(self, comp, wait: bool = False) -> bool:
        """The warnings of the drawings of a sheet as the checks are now;
        with ``wait``, once they are all made. Whether any changed."""
        if self.whole is None:
            return False
        if wait:
            on = {n for d in comp.drawings for n in d.pieces}
            for g in self.whole.groups:
                if on & set(g.pieces):
                    self.whole.look(g)
        out = False
        for d in comp.drawings:
            good = self.checked(d)
            if good is not None:
                out |= calc_sheets.stamped(d, not good)
        return out

    def rows(self, kind: str) -> list:
        """Its drawings of a kind: ``[(kind, words, Drawing)]``."""
        if kind not in self._rows:
            w = self.whole
            self._rows[kind] = calc_sheets.drawings(w, w.structure, (kind,),
                                                    "A0")
        return self._rows[kind]

    def names(self, kind: str) -> list[dict]:
        """The drawings of a kind, by name: ``[{"key", "name"}]``."""
        w, out = self.whole, []
        if kind == "slabs":               # their drawing takes its time
            for g in w.groups:
                same = [o for o in w.same(g) if o.of is not None]
                if g.kind != "slabs" or not same or same[0] is not g \
                        or not any(w.sets.get(n) for n in g.pieces):
                    continue
                name = calc_sheets._named(w, [o.storey for o in same])
                out += [{"key": ("piece", kind, g.name, g.storey, part),
                         "name": tr(words, storey=name)} for part, words in (
                             (0, "Slabs of {storey}, bottom bars"),
                             (1, "Slabs of {storey}, top bars"))]
            return out
        for _kind, words, d in self.rows(kind):
            if not d.marks:
                continue
            more = f" — {words}" if words and kind in ("beams",) else ""
            out.append({"key": ("piece", *d.key), "name": d.title + more})
        return out

    def branches(self) -> list[dict]:
        """The branches of the navigator."""
        have = {g.kind for g in self.whole.groups if g.of is not None}
        if "slabs" in have:
            have.add("isolines")
        have |= {"forms", "cuts", "loads", "details"}
        if "footings" in have:
            have.add("foundation")
        return [{"kind": f"piece:{kind}", "name": tr(calc_sheets.KINDS[kind]),
                 "icon": icon, "add": False, "views": self.names(kind)}
                for kind, icon in BRANCHES.items() if kind in have]

    def item(self, key: tuple, scale: int = 0) -> DesenhoItem | None:
        """A drawing of the structure, for a sheet."""
        w = self.whole
        kind = key[1]
        if scale or kind == "slabs":      # the two plans of a storey, once
            what = (*calc_sheets.key_of(key[1:]), scale)
            rows = self._rows.get(what)
            if rows is None:
                rows = self._rows[what] = calc_sheets.drawings(
                    w, w.structure, (kind,), "A0", True, {calc_sheets.key_of(
                        key[1:])}, scale)
        else:
            rows = self.rows(kind)
        d = next((d for _k, _w, d in rows if tuple(d.key) == tuple(
            key[1:])), None)
        if d is None:
            return None
        item = calc_sheets.item_of(w, d)
        if scale:
            item.own = {"scale": int(scale)}
        return item


# ---- tables ------------------------------------------------------------------------------------

def tables() -> list[dict]:
    """The tables of the structure, by name."""
    return [{"key": ("table", k), "name": tr(words)} for k, words in {
        **sheet_tables.LIVE, **sheet_tables.FIXED}.items()]


def table_item(shelf: Shelf, comp, what: str) -> DesenhoItem:
    """A table of the structure for the sheet ``comp``."""
    wide = {"steel": 154.0, "covers": 83.0, "materials": 83.0}.get(
        what, 170.0)
    item = calc_sheets.table_of(shelf.whole, what, 0, 0, wide, 10)
    item.h_mm = high_of(comp, item)
    return item


def high_of(comp, item: DesenhoItem) -> float:
    """How high a table is; with nothing in it yet, its heads alone."""
    if "flow" in item.table:
        return item.h_mm
    return round(sheet_tables.split(comp, item.table, item.w_mm, 1e9)[0], 2)


def schedule(link, view: int) -> dict:
    """A table of the project, as one of a sheet."""
    got = link.ask("schedule", view=view)
    rows = [row["cells"][0] if row["heading"] else list(row["cells"])
            for row in got["rows"]]
    if any(got["totals"]):
        rows.append([tr("Total"), *got["totals"][1:]])
    n = len(got["headers"])
    wide = [max([len(got["headers"][i]), *(len(str(r[i])) for r in rows
                                           if not isinstance(r, str))]) + 4
            for i in range(n)]
    return {"what": "schedule", "view": view, "title": link.query(
        "view_get", view=view)["name"], "head": list(got["headers"]),
        "widths": wide, "rows": rows}


# ---- the views of the project ----------------------------------------------------------------

def view_item(link, view: int, scale: float = 0) -> DesenhoItem:
    """A plan, an elevation, a section… of the project for a sheet."""
    known = link.query("view_get", view=view)
    if known["category"] == "schedule":
        table = schedule(link, view)
        item = DesenhoItem(role="table", table=table, w_mm=min(max(
            sum(table["widths"]) * 1.9, 60.0), 260.0))
        item.h_mm = high_of(None, item)
        return item
    got = link.ask("drawing", view=view)
    n = float(scale or got["scale"])
    wide, high = (v * 1000 / n for v in _size(got))
    words = known["name"]
    return DesenhoItem(
        role="view", key=["view", view], title=words, scale=f"1:{n:g}",
        w_mm=round(max(wide + 2 * calc_sheets.AROUND, min(
            calc_sheets._title_wide(words), 100.0)), 2),
        h_mm=round(high + calc_sheets.AROUND + 1 + calc_sheets.FOOT - 6, 2),
        inset=[calc_sheets.AROUND, calc_sheets.AROUND + 1],
        own={"scale": n} if scale else {})


def _size(answer: dict) -> tuple:
    from views.drawing_paint import Drawing
    box = Drawing(answer).box or (0.0, 0.0, 1.0, 1.0)
    return box[2] - box[0], box[3] - box[1]


# ---- the model in 3D ---------------------------------------------------------------------------

def threes(whole) -> list[dict]:
    """The views of the structure in 3D, by name."""
    out = [{"key": ("three", "all"), "name": tr("Structure")}]
    if any(g.kind == "footings" for g in whole.groups):
        out.append({"key": ("three", "base"), "name": tr("Foundation")})
    floors = sheet_tables.real_storeys(whole.structure)
    done: set = set()

    def stands(st) -> bool:
        """Whether columns go up to it: not the ground, where they start;
        over it, also the low storey under a tank."""
        low = 1.0 if st is floors[0] else .3
        return any(c.z[0] < st.z - low and c.z[1] > st.z - .5
                   for c in whole.structure.read.columns)
    for st in floors:
        if not stands(st):
            continue
        # One for each: the building rises storey by storey.
        up = {"key": ("three", "to", st.key), "name": tr(
            "As far as {storey}", storey=st.name)}
        names = calc_sheets.typical(whole, st.key)
        if names[0] in done:
            out.append(up)
            continue
        done.add(names[0])
        name = calc_sheets._named(whole, names)
        kinds = {g.kind for g in whole.groups if g.storey == st.key}
        out += [{"key": ("three", kind, st.key), "name": tr(
            words, storey=name)} for kind, words in (
                ("beams", "Beams of {storey}"), ("slabs", "Slabs: {storey}"))
            if kind in kinds]
        out.append(up)
    for key, view in _parts(whole).items():
        out.append({"key": ("three", *key), "name": view.title})
    return out


def _parts(whole) -> dict:
    """Of each stair that is another, and of what is small over the roof — a
    machine room, a tank —: ``{key: view}``."""
    from types import SimpleNamespace

    from core.sheet_themes import _Sorted
    made, out = _Sorted(whole, []), {}
    for g in whole.groups:
        same = [o for o in whole.same(g) if o.of is not None]
        if g.kind == "stairs" and same and same[0] is g:
            view = made._stair(SimpleNamespace(pieces=g.pieces))
            view.title = f"{tr('Stair')} {g.name}" + (
                f" · {len(same)}x" if len(same) > 1 else "")
            out["stair", str(g.pieces[0])] = view
    small = made._small()
    if len(small) > 1:
        view = made._of_top()
        view.title = view.title.replace(in_3d(""), "")
        out["top", "all"] = view
    for group in small:
        zs = group[0].z - .3, group[-1].z + .3
        walls = any(w.z[0] <= zs[1] and w.z[1] >= zs[0]
                    for w in whole.structure.shells)
        view = made._top(group, [], walls).views[0][0]
        view.title = view.title.replace(in_3d(""), "")
        out["top", group[0].key] = view
    return out


def three_view(whole, key: tuple) -> sheet_layout.View:
    """What a view in 3D shows."""
    from core.sheet_themes import ALL
    what, *more = key[1:]
    floors = sheet_tables.real_storeys(whole.structure)
    name = next((t["name"] for t in threes(whole) if t["key"] == tuple(key)),
                "")
    if what in ("stair", "top"):
        return _parts(whole)[tuple(key[1:])]
    if what == "all":
        return sheet_layout.View(name, kinds=ALL)
    if what == "base":
        return sheet_layout.View(name, (-1e6, floors[0].z if floors else 0),
                                 ("foundation", "beam", "column"))
    st = next(st for st in whole.structure.storeys if st.key == more[0])
    if what == "to":
        return sheet_layout.View(name, (-1e6, st.z), ALL)
    under = max((f.z for f in floors if f.z < st.z - .1), default=st.z - 3)
    return sheet_layout.View(name, (under, st.z), ("beam", "column") if what
                             == "beams" else ("beam", "floor", "column"))


def three_item(whole, key: tuple, size=VIEW) -> MarcoVista | None:
    view = three_view(whole, key)
    return sheet_layout.framed(view, sheet_layout.boxes(whole), 0, 0, *size)


# ---- on a sheet --------------------------------------------------------------------------------

def item_for(scene, shelf: Shelf, comp, key: tuple):
    """What a key of the navigator is on a sheet; None when it is nothing any
    more."""
    if key[0] == "view":
        return view_item(scene.bim, key[1])
    if not shelf.load():
        return None
    if key[0] == "table":
        return table_item(shelf, comp, key[1])
    if key[0] == "three":
        return three_item(shelf.whole, key)
    return shelf.item(tuple(key))


def put_at(comp, item, x: float | None, y: float | None) -> bool:
    """Puts an item with its middle at a place of a sheet, within its
    margins, or in the first free one; whether there was one."""
    view = isinstance(item, MarcoVista)
    cell = DesenhoItem(w_mm=item.w_mm + 10, h_mm=item.h_mm + 22) if view \
        else item
    w, h = comp.page_size_mm()
    left, top, right, bottom = comp.sides_mm()
    free = True
    if x is None:
        spot = calc_sheets._free(comp, cell, [], [])
        free, spot = spot is not None, spot or (left, top)
    else:
        spot = (max(left, min(x - cell.w_mm / 2, w - right - cell.w_mm)),
                max(top, min(y - cell.h_mm / 2, h - bottom - cell.h_mm)))
    dx, dy = (5, 4) if view else (0, 0)
    item.x_mm, item.y_mm = round(spot[0] + dx, 2), round(spot[1] + dy, 2)
    return free


def rescaled(scene, shelf: Shelf, item: DesenhoItem, scale: float) -> dict:
    """What changes of a drawing when it is put at another scale, its upper
    left corner where it was; empty when it cannot be drawn."""
    if item.role == "view":
        new = view_item(scene.bim, item.key[1], scale)
    else:
        new = shelf.item(("piece", *item.key), int(scale)) \
            if shelf.load() else None
    if new is None:
        return {}
    change = {k: getattr(new, k) for k in calc_sheets._FIELDS}
    change["own"] = {**item.own, "scale": scale}
    change["title"] = item.own.get("title") or change["title"]
    return change


def late(scene, comp) -> bool:
    """Whether the drawings of a sheet may not be as the model is."""
    return any(d.role in ("drawing", "table") for d in comp.drawings) \
        and comp.seen.removesuffix(CHECKED) != mark(scene)


def final(scene, comp) -> bool:
    """Whether a sheet is as the model is, with its checks made."""
    return comp.seen == mark(scene) + CHECKED


def finished(scene, shelf: Shelf, comp) -> str:
    """The sheet as it goes out: as the model is, with every check made;
    what keeps it from being so, in words."""
    why = bring_up(scene, shelf, comp)[2] if of_structure(comp) \
        and not final(scene, comp) else ""
    refresh_views(scene, comp)
    link = scene.bim
    if any(d.role == "view" for d in comp.drawings) and (
            link is None or not link.awake):
        return tr("The BIM engine is not running: the views of the project "
                  "on the sheet cannot be drawn.")
    return why


def of_structure(comp) -> bool:
    return any(d.role == "drawing" for d in comp.drawings)


def regrow(comp) -> None:
    """The tables that read their sheet are as high as what they have."""
    for d in comp.drawings:
        if d.role == "table" and d.table.get("what") in sheet_tables.LIVE:
            d.h_mm = high_of(comp, d)


def refresh_views(scene, comp) -> int:
    """The views and the tables of the project on a sheet as they are now;
    how many changed."""
    link, n = scene.bim, 0
    regrow(comp)
    for d in comp.drawings:
        if link is None or not link.awake or d.role != "view" \
                and d.table.get("what") != "schedule":
            continue
        try:
            if d.role == "view":
                new = view_item(link, d.key[1], d.own.get("scale") or 0)
                fields = {k: getattr(new, k) for k in (
                    "title", "scale", "w_mm", "h_mm")} | {"stamp": ""}
                fields["title"] = d.own.get("title") or fields["title"]
            else:
                now = schedule(link, d.table["view"])
                fields = {"stamp": "", "table": {**d.table, **{
                    k: now[k] for k in ("head", "rows")}}}
        except (EngineError, EngineRefused):
            fields = {"stamp": tr("Its view is no longer in the project")}
        if any(getattr(d, k) != v for k, v in fields.items()):
            n += 1
            for k, v in fields.items():
                setattr(d, k, v)
            if d.role == "table":
                d.h_mm = high_of(comp, d)
    return n


def bring_up(scene, shelf: Shelf, comp) -> tuple[int, list, str]:
    """Draws again what changed of the structure on a sheet: how many were
    drawn, the names of those whose piece is gone, and why it could not, in
    words. What could not be read is not said to be as the model is."""
    if not of_structure(comp) and not any(
            d.table.get("what") in sheet_tables.FIXED for d in comp.drawings):
        return 0, [], ""
    if not shelf.there() or not shelf.load():
        return 0, [], tr("The structure changed and was not calculated "
                         "again: the drawings of the sheet are of the last "
                         "calculation.")
    w = shelf.whole
    stamped = shelf.stamp(comp, True)
    got = calc_sheets.renewed(scene, w, w.structure, True, comp)
    changes, more = got["changes"], got["more"]
    if changes or more:
        calc_sheets.SheetsCommand(changes=changes, more=more).do(scene)
        shelf.stamp(comp, True)
    refresh_views(scene, comp)
    comp.seen = mark(scene) + CHECKED
    gone = [d.title for d, change in changes
            if change.get("stamp") == tr(calc_sheets.GONE)]
    return len(changes) + len(more) + stamped, gone, ""
