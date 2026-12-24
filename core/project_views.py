# SPDX-License-Identifier: GPL-3.0-or-later
"""The project's views by discipline (Project tab, below the levels): each
discipline with its kinds of view, as Revit's browser and Lapin's have them.

Nothing here is stored: the floor plans are the levels' (all but those kept
only as a reference), the sections the
model's section planes, the elevations and the 3D view the camera's own."""
from __future__ import annotations

from core import levels as L
from core.i18n import tr

#: How far above its level a floor plan is cut (metres).
PLAN_CUT = 1.2

#: Discipline → its kinds of view, each with what fills it (None: nothing yet).
DISCIPLINES = (
    ("Architecture", (("Floor plans", "levels"), ("Site plan", "site"),
                      ("Ceiling plans", None), ("Elevations", "elevations"),
                      ("Section views", "sections"))),
    ("Coordination", (("Working plans", None), ("3D views", "3d"))),
    ("Electrical", (("Lighting plans", None), ("Power plans", None),
                    ("Ceiling plans", None))),
    ("Mechanical", (("Mechanical plans", None), ("Ceiling plans", None))),
    ("Plumbing", (("Plumbing plans", None),)),
    ("Structure", (("Structural plans", None),)),
)

ELEVATIONS = (("front", "Front"), ("right", "Right"),
              ("back", "Back"), ("left", "Left"))


def views_of(scene, source) -> list[tuple[tuple, str]]:
    """The views a kind lists: ``(key, name)``, the lowest level first."""
    if source == "levels":
        return [(("plan", lv["z"]), lv["name"])
                for lv in reversed(L.levels_of(scene)) if lv["plan"]]
    if source == "site":
        return [(("site",), tr("Site"))]
    if source == "elevations":
        return [(("elevation", key), tr(name)) for key, name in ELEVATIONS]
    if source == "sections":
        return [(("section", sp.uid), " ".join(filter(None, (
                    sp.symbol, sp.name))) or tr("Section"))
                for sp in scene.section_planes if sp.owner is None]
    if source == "3d":
        return [(("3d",), "3D")]
    return []


def current(scene, camera) -> tuple:
    """The key of the view being shown."""
    if scene.plan_cut is not None:
        return ("plan", scene.plan_cut.level)
    cut = scene.active_section()
    if cut is not None:
        return ("section", cut.uid)
    view = camera.standard_view()
    if view in dict(ELEVATIONS):
        return ("elevation", view)
    return ("site",) if view == "top" else ("3d",)
