# SPDX-License-Identifier: GPL-3.0-or-later
"""The properties of what is laid in a terrain — a road, a platform — for the
Properties panel (views/bim_panel.py), as those of the BIM elements are."""
from __future__ import annotations

from core import roads
from core import terrain_platform as tp
from core.bim_sheet import Row, Section, cubic, square
from core.i18n import tr


def the_work(scene):
    """The road or the platform selected alone, else None."""
    chosen = list(scene.selection)
    if len(chosen) == 1 and (roads.is_road(chosen[0])
                             or tp.is_platform(chosen[0])):
        return chosen[0]
    return None


def look(work) -> tuple:
    """``(icon, what it is)``."""
    return (("ramp", tr("Road")) if roads.is_road(work)
            else ("pad", tr("Platform")))


def sections(scene, work) -> list:
    terrain = roads.terrain_of(scene, work)
    if terrain is None:
        return []
    return (_road if roads.is_road(work) else _platform)(terrain, work)


def _earth(terrain, work) -> Section:
    got = roads.volumes(terrain).get(work.uid)
    if got is None:
        return Section("earth", tr("Earthwork"), [])
    return Section("earth", tr("Earthwork"), [
        Row(tr("Earth cut"), cubic(got["cut"])),
        Row(tr("Earth fill"), cubic(got["fill"])),
        Row(tr("Balance"), balance(got["cut"] - got["fill"])),
        Row(tr("Deepest cut"), got["maxCut"], "length"),
        Row(tr("Highest fill"), got["maxFill"], "length"),
        Row(tr("Area moved"), square(got["area"]))])


def balance(spare: float) -> str:
    if abs(spare) < 0.05:
        return tr("Balanced")
    return (tr("{size} left over", size=cubic(spare)) if spare > 0
            else tr("{size} missing", size=cubic(-spare)))


def _road(terrain, road) -> list:
    d = roads.data(road)

    def row(key: str, name: str, kind: str = "length", least=0.0) -> Row:
        def change(value):
            if kind != "check" and value < least:
                return None
            return roads.EditRoadCommand(terrain, road, **{key: value})
        return Row(name, d[key], kind, change)
    long = roads.length_of(d)
    rises = [(b[1] - a[1]) / (b[0] - a[0])
             for a, b in zip(d["pvis"], d["pvis"][1:]) if b[0] > a[0]]
    out = [
        Section("road", tr("Road"), [
            Row(tr("Length"), long, "length"),
            Row(tr("Steepest"), roads.grade_text(max(rises, key=abs))
                if rises else "", button=(tr("Profile…"), "road_profile")),
            row("start", tr("First station"), least=-1e9)]),
        Section("section", tr("Section of the road"), [
            row("width", tr("Width of the paving"), least=0.5),
            row("fall", tr("Fall to the sides"), "percent"),
            row("left", tr("Walk at the left"), "check"),
            row("right", tr("Walk at the right"), "check"),
            row("walk", tr("Width of the walk")),
            row("walk_fall", tr("Fall of the walk"), "percent"),
            row("strip", tr("Grass strip")),
            row("gutter", tr("Width of the gutter")),
            row("curb", tr("Height of the curb")),
            row("curb_width", tr("Width of the curb"), least=0.02),
            row("thick", tr("Thickness of the paving")),
            row("radius", tr("Radius of the corners"))]),
        Section("slopes", tr("Slopes"), [
            row("cut", tr("Slope of the cut"), "percent", 0.01),
            row("fill", tr("Slope of the fill"), "percent", 0.01)]),
        _earth(terrain, road)]
    wrong = road.ext[roads.KEY].get("problems") or ()
    if wrong:
        out.insert(0, Section("wrong", tr("To put right"),
                              [Row(text, "") for text in wrong]))
    return out


def _platform(terrain, pad) -> list:
    got = tp.describe(pad)
    if got is None:
        return []
    poly, level, slopes = got

    def change(level=level, slopes=slopes):
        return tp.EditPlatformCommand(pad, poly, level, slopes)
    same = slopes[0] if max(slopes) - min(slopes) < 1e-6 else None
    import shapely
    area = shapely.Polygon(poly).area
    return [
        Section("platform", tr("Platform"), [
            Row(tr("Level"), level, "length", lambda v: change(level=v),
                button=(tr("Balance"), "pad_balance")),
            Row(tr("Slope of its sides"),
                None if same is None else same / 100, "percent",
                lambda v: change(slopes=[v * 100] * len(slopes))
                if v > 0 else None),
            Row(tr("Area"), square(area))]),
        _earth(terrain, pad)]
