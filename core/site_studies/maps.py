# SPDX-License-Identifier: GPL-3.0-or-later
"""What came from a map laid on the terrain, with its table: coloured and
raised by its columns; and the ground no work may touch."""
from __future__ import annotations

import csv
import io

import numpy as np
import shapely

from core.bim_sheet import square
from core.i18n import tr
from core.site_studies import (Field, Ground, Made, Study, Table, shapes,
                               study)
from core.site_studies.road import number

TONES = ((0.36, 0.55, 0.78), (0.90, 0.55, 0.25), (0.45, 0.68, 0.40),
         (0.80, 0.35, 0.35), (0.60, 0.48, 0.72), (0.62, 0.47, 0.38),
         (0.85, 0.60, 0.75), (0.55, 0.55, 0.55), (0.74, 0.72, 0.30),
         (0.30, 0.70, 0.75))
WHAT = {"buildings": (0.88, 0.85, 0.80), "streets": (0.35, 0.36, 0.38),
        "water": (0.30, 0.55, 0.80), "green": (0.45, 0.65, 0.35),
        "rails": (0.35, 0.28, 0.24)}


def _value(text):
    try:
        return float(str(text).replace(",", "."))
    except ValueError:
        return None


def _column(rows, name) -> str | None:
    """The column that is meant, whatever its capitals."""
    name = str(name or "").strip().lower()
    return next((k for r in rows for k in r if k.lower() == name), None)


@study
class MapLayer(Study):
    key, name, icon = "maplayer", "Map with its Table", "area-plan"
    about = ("Points, lines and areas of a map file laid on the terrain, "
             "with the table they bring: colour and height by its columns.")
    pick = "none"
    fields = (
        Field("only", "Only those with (column=value)", "", "text"),
        Field("tone", "Colour by the column", "", "text"),
        Field("tall", "Height by the column", "", "text"),
        Field("said", "Write the column", "", "text"),
        Field("wide", "Width of the lines, with no column", 0.3),
        Field("broad", "Width by the column", "", "text"))

    def chosen(self, d) -> list:
        found = d.get("features") or []
        for part in str(d["only"]).split(";"):
            name, has, value = part.partition("=")
            column = _column([f["row"] for f in found], name)
            if has and column:
                value = value.strip().lower()
                found = [f for f in found if str(f["row"].get(
                    column, "")).strip().lower() == value]
        return found

    def make(self, on, d):
        found = self.chosen(d)
        if not found:
            return Made(notes=[tr("Nothing of the map is left")] if d.get(
                "features") else [tr("Bring a map file first")])
        rows = [f["row"] for f in found]
        by, tall, said, broad = (_column(rows, d[k]) for k in (
            "tone", "tall", "said", "broad"))
        out = Made()
        for key, column in (("tone", by), ("tall", tall), ("said", said),
                            ("broad", broad)):
            if str(d[key]).strip() and column is None:
                out.notes.append(tr("There is no column “{name}”",
                                    name=d[key]))
        classes = list(dict.fromkeys(str(r.get(by, "")) for r in rows)
                       ) if by else [""]
        plain = WHAT.get(d.get("what"), TONES[0])
        groups: dict = {}
        count = {"points": 0, "lines": 0, "areas": 0}
        size = {c: [0, 0.0, 0.0] for c in classes}
        for f in found:
            mine = str(f["row"].get(by, "")) if by else ""
            count[f["kind"]] += 1
            size[mine][0] += 1
            high = _value(f["row"].get(tall)) if tall else None
            if f["kind"] == "points":
                shape = shapely.Point(f["pts"][0]).buffer(0.4, quad_segs=3)
            elif f["kind"] == "lines":
                line = shapely.LineString(f["pts"])
                wide = _value(f["row"].get(broad)) if broad else None
                shape = line.buffer(max(wide or d["wide"], 0.05) / 2,
                                    cap_style="flat")
                size[mine][2] += line.length
            else:
                shape = shapely.make_valid(shapely.Polygon(f["pts"]))
                size[mine][1] += shape.area
            groups.setdefault((mine, bool(high)), []).append((shape, high,
                                                              f))
        known = {c: TONES[k % len(TONES)] for k, c in enumerate(classes)}
        for (mine, raised), those in groups.items():
            paint = shapes.paint(mine or tr(self.name),
                                 known[mine] if by else plain)
            if raised:
                solids = []
                for shape, high, f in those:
                    levels = on.heights(f["pts"])
                    for part in shapely.get_parts(shape):
                        if part.geom_type == "Polygon" and part.area > 0.01:
                            solids.append(shapes.prism(part, min(
                                levels) - 0.3, max(levels) + high))
                if solids:
                    out.solids.append((np.concatenate(solids), paint))
                continue
            whole = shapely.intersection(on.outline, shapely.union_all(
                [s for s, _h, _f in those], grid_size=1e-3))
            if not whole.is_empty:
                out.flat.append((shapes.draped(on, whole, 0.04), paint))
        if said:
            for f in found[:800]:
                p = (shapely.Polygon(f["pts"]).representative_point()
                     if f["kind"] == "areas" and len(f["pts"]) > 2 else
                     shapely.LineString(f["pts"]).interpolate(
                         0.5, normalized=True) if len(f["pts"]) > 1
                     else shapely.Point(f["pts"][0]))
                high = _value(f["row"].get(tall)) if tall else 0
                text = str(f["row"].get(said) or "")
                if text:
                    out.labels.append((text, (p.x, p.y, on.heights(
                        [(p.x, p.y)])[0] + (high or 0) + 0.5)))
        out.facts = [(tr(name), str(count[k]), "info") for k, name in (
            ("points", "Points"), ("lines", "Lines"), ("areas", "Areas"))
            if count[k]]
        if d.get("credit"):
            out.facts.append((tr("Where it comes from"), d["credit"], "info"))
        columns = list(dict.fromkeys(k for r in rows for k in r))
        out.tables = [Table(tr("Table of the map"), columns or ["–"], [[
            "" if r.get(k) is None else str(r.get(k)) for k in columns]
            for r in rows[:5000]])]
        if by:
            out.tables.insert(0, Table(by, [
                tr("Value"), tr("How many"), tr("Area (m²)"),
                tr("Length (m)")], [[c or "–", str(n), number(a, 1),
                                     number(long, 1)] for c, (n, a, long)
                                    in size.items()]))
        return out

    def write_table(self, terrain, group) -> str:
        from core.site_studies import data
        (table,) = self.make(Ground(terrain), {
            **data(group), "tone": ""}).tables
        out = io.StringIO()
        csv.writer(out, lineterminator="\n").writerows(
            [table.heads, *table.rows])
        return out.getvalue()

    def _roads(self, scene, terrain, group):
        """Its streets as roads of the terrain."""
        from core.history import CompoundCommand
        from core.site_studies import data
        from core.site_studies.road import road_from
        site, commands = Ground(terrain).outline, []
        d = data(group)
        for f in self.chosen(d):
            row = f["row"]
            if f["kind"] != "lines" or row.get("class") in (
                    "footway", "path", "steps", "cycleway", "pedestrian",
                    "corridor", "track"):
                continue
            inside = shapely.intersection(shapely.LineString(f["pts"]),
                                          site.buffer(-1.0))
            for part in shapely.get_parts(inside):
                if part.geom_type == "LineString" and part.length > 15:
                    commands.append(road_from(
                        terrain, list(part.coords),
                        width=max(_value(row.get("width")) or 7.0, 3.0)))
        return CompoundCommand(commands[:40]) if commands else None

    files = (("Write the table…", "csv", "write_table"),)
    buttons = (("Make roads of its lines", "_roads"),)


@study
class KeepGround(Study):
    key, name, icon = "keep", "Ground to Keep", "edit-boundary"
    about = ("An area no road, platform or slope may touch: the ground there "
             "stays as it is — an old tree, a house, a neighbour.")
    pick = "area"
    #: It goes over every other work, and wants the terrain itself.
    last = whole = True

    def dig(self, key, d, terrain=None):
        from core import roads
        ring = shapely.make_valid(shapely.Polygon(
            [p[:2] for p in d["pts"]]))
        tris = roads.bare(terrain)
        plan = shapely.polygons(tris[:, :, :2])
        near = tris[shapely.intersects(plan, ring)]
        if not len(near):
            return None
        edges = np.concatenate([near[:, (k, (k + 1) % 3)] for k in range(3)])
        lines, seen = [], set()
        for a, b in edges:
            name = tuple(sorted((tuple(a.round(4)), tuple(b.round(4)))))
            if name in seen:
                continue
            seen.add(name)
            whole = shapely.LineString([a[:2], b[:2]])
            for part in shapely.get_parts(shapely.intersection(whole, ring)):
                if part.geom_type != "LineString" or part.length < 1e-3:
                    continue
                xy = np.array(part.coords)
                t = np.hypot(*(xy - a[:2]).T) / whole.length
                lines.append(np.column_stack([
                    xy, a[2] + (b[2] - a[2]) * t]).tolist())
        edge = shapes.dense(list(ring.exterior.coords)[:-1]
                            if ring.geom_type == "Polygon" else d["pts"],
                            1.0, True)
        high = Ground(terrain).heights(edge, bare=True)
        lines.append([(*p, z) for p, z in zip(edge, high)])
        return [(ring.buffer(0.03, join_style="mitre"), [], lines,
                 dict(terrain.mesh.faces[0].attrs))]

    def make(self, on, d):
        ring = shapely.make_valid(shapely.Polygon(
            [p[:2] for p in d["pts"]]))
        return Made(lines=[shapes.on_ground(on, d["pts"], closed=True)],
                    facts=[(tr("Area"), square(ring.area), "info")])
