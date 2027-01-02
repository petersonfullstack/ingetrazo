# SPDX-License-Identifier: GPL-3.0-or-later
"""The project's views, tables and sheets by kind, as the navigator lists
them: those the BIM engine keeps (core/bim_link.py), with the 3D view and the
section planes of the model among them.

A view is named by a key: ``("view", n)`` is the engine's view ``n``,
``("section", uid)`` a section plane of the model and ``("site",)`` the whole
from above."""
from __future__ import annotations

from core.bim_link import BimCommand
from core.i18n import tr

#: How far above its level a floor plan is cut (metres).
PLAN_CUT = 1.2
#: The engine's kinds of view → the icon of each and whether the user makes
#: more of them.
KINDS = {"FloorPlan": ("floor-plan", True),
         "CeilingPlan": ("ceiling-plan", True), "ThreeD": ("view-3d", False),
         "Elevation": ("elevation", False), "Section": ("section", True),
         "Legend": ("legend", True), "Drafting": ("drafting-view", True),
         "Schedule": ("schedule", True), "Diagram": ("systems", False),
         "Sheet": ("sheet", True)}
#: Categories a table may be made of.
TABLES = ("wall", "door", "window", "room", "floor", "roof", "column", "beam",
          "foundation", "pipe", "conduit")


def tree(scene) -> list[dict]:
    """``[{"kind", "name", "icon", "add", "views": [{"key", "name"}]}]``;
    empty while the engine is not up."""
    link = scene.bim
    if link is None or not link.awake:
        return []
    out = []
    for group in link.query("browser_tree")["tree"]:
        kind = group["value"]
        icon, add = KINDS[kind]
        views = [{"key": ("view", v["view"]), "name": v["name"]}
                 for v in group["children"]]
        if kind == "FloorPlan":
            views.append({"key": ("site",), "name": tr("Site")})
        elif kind == "Section":
            views += [{"key": ("section", sp.uid), "name": " ".join(filter(
                None, (sp.symbol, sp.name))) or tr("Section")}
                for sp in scene.section_planes if sp.owner is None]
        out.append({"kind": kind, "name": group["name"], "icon": icon,
                    "add": add, "views": views})
    return out


def with_sheets(rows: list, scene, shelf) -> list[dict]:
    """The same with the sheets of the document among those of the engine,
    and with the drawings, the tables and the views in 3D of the structure:
    once they are read, or what reads them."""
    from core import sheet_views
    if not rows:                          # the sheets need no engine
        return [{"kind": "Sheet", "name": tr("The sheets"), "icon": "sheet",
                 "add": True, "views": [
                     {"key": ("sheet", sheet_views.uid_of(c)), "name": c.name}
                     for c in scene.compositions]}] if scene.compositions \
            else []
    out, drawn = [], []
    ready = shelf.there() and shelf.ready()
    if ready:
        drawn = shelf.branches()
    elif shelf.there():
        drawn = [{"kind": "piece", "name": tr("Drawings of the structure"),
                  "icon": "structural-plan", "add": False, "views": [
                      {"key": ("read",), "name": tr(
                          "Read the drawings of the structure…")}]}]
    for row in rows:
        views = list(row["views"])
        if row["kind"] == "Sheet":
            # Those of the engine with nothing on them are of its template.
            link = scene.bim
            row = {**row, "name": tr("The sheets")}
            views = [{"key": ("sheet", sheet_views.uid_of(c)),
                      "name": c.name} for c in scene.compositions] + [
                v for v in views if link.query("view_get", view=v["key"][
                    1])["params"]["viewports"]]
        elif row["kind"] == "Schedule" and ready:
            views += sheet_views.tables()
        elif row["kind"] == "ThreeD" and ready:
            views += sheet_views.threes(shelf.whole)
        if row["kind"] == "Schedule":     # the structure, before the tables
            out += drawn
            drawn = []
        out.append({**row, "views": views})
    return out + drawn


def current(scene, viewport) -> tuple | None:
    """The key of the view being shown."""
    drawn = getattr(viewport, "drawing_view", None)
    if drawn is not None:
        return ("view", drawn)
    cut = scene.active_section()
    if cut is not None:
        return ("section", cut.uid)
    if viewport.camera.standard_view() == "top":
        return ("site",)
    three = view_of_kind(scene, "3d")
    return ("view", three) if three is not None else None


def info(link, view: int) -> dict:
    """What the engine knows of a view."""
    return link.query("view_get", view=view)


def view_of_kind(scene, category: str) -> int | None:
    """The first view of an engine's category (``floor_plan``, ``3d``…)."""
    link = scene.bim
    if link is None or not link.awake:
        return None
    return next((v["id"] for v in link.query("views_list")
                 if v["category"] == category), None)


# ---- Made, renamed, taken off --------------------------------------------------

def _make(kind: str, **given) -> BimCommand:
    def work(link, _scene):
        made = link.run("view_create", kind=kind, **given)
        return {"view": made["id"]}
    return BimCommand(work)


def new_entries(scene, kind: str) -> list:
    """``(name, command or tool)`` of what the cross of a kind makes."""
    link = scene.bim
    if kind in ("FloorPlan", "CeilingPlan"):
        what = "floor_plan" if kind == "FloorPlan" else "ceiling_plan"
        return [(lv["name"], _make(what, level=lv["id"]))
                for lv in link.levels()]
    if kind == "Section":
        return [(tr("Section"), "bim_section")]
    if kind == "Schedule":
        return [(link.names_of(c), _make("schedule", category=c))
                for c in TABLES]
    return [(tr("New"), _make({"Legend": "legend", "Drafting": "drafting",
                               "Sheet": "sheet"}[kind]))]


def rename(view: int, name: str) -> BimCommand:
    return BimCommand(lambda link, _scene: link.run(
        "view_set", view=view, name=name))


def duplicate(view: int) -> BimCommand:
    def work(link, _scene):
        return {"view": link.run("view_duplicate", view=view)["id"]}
    return BimCommand(work)


def delete(view: int) -> BimCommand:
    return BimCommand(lambda link, _scene: link.run(
        "view_delete", view=view))


def first_plan(link) -> int | None:
    """The plan of the lowest level, to take a look from."""
    return next((v["id"] for v in link.query("views_list")
                 if v["category"] == "floor_plan"), None)
