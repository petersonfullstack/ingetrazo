# SPDX-License-Identifier: GPL-3.0-or-later
"""The properties of what is laid in a terrain — a road, a platform — for the
Properties panel (views/bim_panel.py), as those of the BIM elements are."""
from __future__ import annotations

import math

from core import lots, pads, roads
from core import site_studies as studies
from core import terrain_platform as tp
from core.bim_sheet import Row, Section, cubic, square
from core.i18n import tr
from core.units import fmt_len


def the_work(scene):
    """The road or the platform selected alone, else None."""
    chosen = list(scene.selection)
    if len(chosen) == 1 and (roads.is_road(chosen[0])
                             or tp.is_platform(chosen[0])
                             or lots.is_block(chosen[0])
                             or studies.is_study(chosen[0])):
        return chosen[0]
    return None


def look(work) -> tuple:
    """``(icon, what it is)``."""
    if lots.is_block(work):
        return "property-line", tr("Block of lots")
    if studies.is_study(work):
        kind = studies.kind_of(work)
        return kind.icon, tr(kind.name)
    return (("ramp", tr("Road")) if roads.is_road(work)
            else ("pad", tr("Platform")))


def sections(scene, work) -> list:
    terrain = roads.terrain_of(scene, work)
    if terrain is None:
        return []
    return (_road if roads.is_road(work) else _block if lots.is_block(work)
            else _study if studies.is_study(work)
            else _platform)(terrain, work)


def _study(terrain, group) -> list:
    from core.site_studies.commands import EditStudyCommand
    kind, d = studies.kind_of(group), studies.data(group)
    made = studies.made(terrain, group)

    def row(f) -> Row:
        def change(value):
            if f.kind not in ("check", "choice", "text") and (
                    (f.least is not None and value < f.least)
                    or (f.most is not None and value > f.most)):
                return None
            return EditStudyCommand(terrain, group, **{f.key: value})
        if f.kind == "lines":             # as many as it takes: a window
            return Row(tr(f.name), "", button=(tr("Edit…"),
                                               "study_lines:" + f.key))
        return Row(tr(f.name), d[f.key], f.kind, change, tuple(
            (key, tr(words)) for key, words in (
                f.choices.now() if hasattr(f.choices, "now")
                else f.choices)))
    out = [Section("study", tr(kind.name), [
        row(f) for f in studies.shown_fields(kind, d)])]
    facts = [Row(name, value, how) for name, value, how in made.facts]
    if made.tables or made.plots:
        facts.append(Row(tr("Tables and graphs"), "", button=(
            tr("Show…"), "study_show")))
    digging = roads.diggers(terrain)
    if group in digging and digging[-1] is not group and not kind.last:
        facts.append(Row("", "", button=(tr("Lay it over the others"),
                                         "study_last")))
    facts += [Row("", "", button=(tr(words), "study_do:" + method))
              for words, method in kind.buttons]
    facts += [Row("", "", button=(tr(words), "study_file:" + method))
              for words, _ext, method in kind.files]
    out.append(Section("results", tr("Results"), facts))
    if made.notes:
        out.insert(0, Section("wrong", tr("To put right"),
                              [Row(text, "", "note")
                               for text in made.notes]))
    return out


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
             for a, b in zip(roads.levels(d), roads.levels(d)[1:])
             if b[0] > a[0]]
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
            *([] if d["left"] and d["right"] else [
                row("shoulder", tr("Shoulder")),
                row("shoulder_fall", tr("Fall of the shoulder"),
                    "percent")]),
            row("radius", tr("Radius of the corners")),
            Row(tr("Another section along it"), str(len(
                d["spans"]) + len(d["widths"]) or ""),
                button=(tr("Widths…"), "road_widths"))]),
        _paving(d, row),
        Section("bends", tr("Bends"), [
            row("spiral", tr("Transition into each bend")),
            row("super", tr("Tilt the bends"), "check"),
            *([row("super_most", tr("Most it may tilt"), "percent", 0.02)]
              if d["super"] else [])]),
        *_crossings(terrain, road, d),
        _marks(terrain, road, d, row),
        Section("slopes", tr("Slopes"), [
            row("cut", tr("Slope of the cut"), "percent", 0.01),
            row("fill", tr("Slope of the fill"), "percent", 0.01)]),
        _earth(terrain, road)]
    wrong = [*(road.ext[roads.KEY].get("problems") or ()),
             *(road.ext[roads.KEY].get("notes") or ())]
    if wrong:
        out.insert(0, Section("wrong", tr("To put right"),
                              [Row(text, "", "note") for text in wrong]))
    return out


def _paving(d, row) -> Section:
    """The courses under the paving, and how much of each it takes."""
    volume: dict = {}
    for name, _t, _area, much in d.get("courses") or ():
        volume[name] = volume.get(name, 0.0) + much
    deep = any(d[key] for key, _name in roads.COURSES)
    return Section("paving", tr("Courses of the paving"), [
        *(row(key, tr(name)) for key, name in roads.COURSES),
        *([] if deep else [row("thick", tr("Thickness of the paving"))]),
        *(Row(tr("Volume: {what}", what=tr(name)), cubic(volume[key]))
          for key, name in roads.COURSES if volume.get(key))])


def _crossings(terrain, road, d) -> list:
    """A lane to turn, before and after each crossing of the road."""
    names = {r.uid: r.name for r in roads.roads_of(terrain)}
    rows = []
    for jid, other, _sta in d.get("meets") or ():
        for approach, words in (("before", tr("Turning lane before {road}")),
                                ("after", tr("Turning lane after {road}"))):
            now = next((t for t in d["turns"] if t["j"] == jid
                        and t["approach"] == approach), None)

            def change(value, jid=jid, approach=approach):
                rest = [t for t in d["turns"] if t["j"] != jid
                        or t["approach"] != approach]
                return roads.EditRoadCommand(terrain, road, turns=[
                    *rest, *([] if value == "none" else [{
                        "j": jid, "approach": approach, "turn": value,
                        "w": 3.0, "taper": 15.0, "storage": 15.0}])])
            rows.append(Row(words.format(road=names.get(other, "")),
                            now["turn"] if now else "none", "choice", change,
                            (("none", tr("None")), ("left", tr("To the left")),
                             ("right", tr("To the right")))))
    return [Section("crossings", tr("Crossings"), rows)] if rows else []


def _block(terrain, block) -> list:
    d = lots.data(block)
    area = sum(lots.measures(lot)["area"] for lot in d["lots"])

    def row(key, name, kind="length", good=lambda v: v > 0):
        return Row(name, d[key], kind, lambda v: lots.EditBlockCommand(
            terrain, block, **{key: v}) if good(v) else None)
    return [
        Section("block", tr("Block of lots"), [
            Row(tr("Lots"), str(len(d["lots"])),
                button=(tr("Table of lots…"), "lots_table")),
            row("front", tr("Front of each lot"), good=lambda v: v >= 1),
            row("deep", tr("Depth of each lot"), good=lambda v: v >= 1),
            Row(tr("First number"), d["first"], "number",
                lambda v: lots.EditBlockCommand(terrain, block,
                                                first=int(v))),
            row("prefix", tr("Before the number"), "text",
                lambda _v: True)]),
        Section("block_area", tr("Areas"), [
            Row(tr("Area of the block"), square(area)),
            Row(tr("Mean area of a lot"), square(area / len(d["lots"])))])]


def _marks(terrain, road, d, row) -> Section:
    def choice(key, name, choices):
        return Row(name, d[key], "choice", lambda v: roads.EditRoadCommand(
            terrain, road, **{key: v}), choices)
    dashed = d["line"] == "dashed"
    return Section("marks", tr("Markings"), [
        choice("line", tr("Line in the middle"), (
            ("none", tr("No line")), ("dashed", tr("Dashed line")),
            ("solid", tr("Unbroken line")), ("double", tr("Double line")))),
        choice("line_tone", tr("Colour of the line"), (
            ("white", tr("White")), ("yellow", tr("Yellow")))),
        row("line_wide", tr("Width of the lines"), least=0.03),
        *([row("dash", tr("Length of each dash"), least=0.2),
           row("dash_room", tr("Room between dashes"), least=0.2)]
          if dashed else []),
        row("edges", tr("Lines along the edges"), "check"),
        row("corner_walks", tr("Crosswalks at the corners"), "check"),
        row("walk_long", tr("Length of the crosswalks"), least=1.0)])


def _platform(terrain, pad) -> list:
    got = tp.describe(pad)
    if got is None:
        return []
    poly, level, slopes = got

    walls, (grade, way) = pads.walls_of(pad, len(poly)), pads.tilt_of(pad)

    def change(level=level, slopes=slopes, walls=walls, tilt=(grade, way)):
        return tp.EditPlatformCommand(pad, poly, level, slopes, walls, tilt)

    def side(k: int) -> list:
        """What holds the side ``k``: its slope, or a wall."""
        long = math.dist(poly[k], poly[(k + 1) % len(poly)])

        def held(by):
            return change(walls=[w if j != k else by == "wall"
                                 for j, w in enumerate(walls)])

        def leaned(value):
            return change(slopes=[s if j != k else value * 100 for j, s in
                                  enumerate(slopes)]) if value > 0 else None
        name = tr("Side {n}", n=k + 1) + f"  ({fmt_len(long)})"
        return [Row(name, "wall" if walls[k] else "slope", "choice", held,
                    (("slope", tr("Slope")), ("wall", tr("Retaining wall")))),
                *([] if walls[k] else [Row(
                    tr("Slope of side {n}", n=k + 1), slopes[k] / 100,
                    "percent", leaned)])]
    measured = pads.quantities(pad)
    same = slopes[0] if max(slopes) - min(slopes) < 1e-6 else None
    import shapely
    area = shapely.Polygon(poly).area
    return [
        Section("platform", tr("Platform"), [
            Row(tr("Level"), level, "length", lambda v: change(level=v),
                button=(tr("Balance the earth"), "pad_balance")),
            Row(tr("Slope of its sides"),
                None if same is None else same / 100, "percent",
                lambda v: change(slopes=[v * 100] * len(slopes))
                if v > 0 else None),
            Row(tr("Fall of the platform"), grade, "percent",
                lambda v: change(tilt=(v, way)) if abs(v) < 1 else None),
            *([Row(tr("Way it rises"), way, "angle",
                   lambda v: change(tilt=(grade, v % 360)))]
              if grade else []),
            Row(tr("Area"), square(area))]),
        Section("sides", tr("Sides"),
                [row for k in range(len(poly)) for row in side(k)]
                if len(poly) <= 12 else []),
        *([Section("walls", tr("Retaining walls"), [
            Row(tr("Length"), measured["length"], "length"),
            Row(tr("Highest point"), measured["maxH"], "length"),
            Row(tr("Face"), square(measured["faceArea"]))])]
          if measured else []),
        _earth(terrain, pad)]
