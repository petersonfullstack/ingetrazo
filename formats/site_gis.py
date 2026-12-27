# SPDX-License-Identifier: GPL-3.0-or-later
"""What is built in the terrains, for maps: roads, lots, platforms, networks,
points and contour lines as KML, GeoJSON or shapefiles."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np

from core import civil, roads
from core.i18n import tr
from formats import shapefile


class NoPlaceError(RuntimeError):
    """The site is nowhere on the Earth yet."""


@dataclass
class Feature:
    kind: str                       # "points", "lines" or "areas"
    of: str                         # what it is, in words
    name: str
    points: list                    # [QVector3D, ...] in the world
    row: dict = field(default_factory=dict)


def features(scene) -> list:
    from core import lots
    from core import site_studies as studies
    from core import terrain_contours as tc
    from core import terrain_platform as tp
    from core.terrain_mesh import is_terrain
    from tools.road import world
    out = []
    for terrain in scene.groups:
        if not is_terrain(terrain):
            continue
        on = studies.Ground(terrain)

        def put(kind, of, name, pts, levels=None, **row):
            levels = on.heights(pts) if levels is None else levels
            out.append(Feature(kind, of, name, [
                world(terrain, p[0], p[1], z) for p, z in zip(pts, levels)],
                row))
        for road in roads.roads_of(terrain):
            d = roads.data(road)
            line = civil.call("alignment", road=roads.asked("r", d),
                              seg=2)["line"]
            put("lines", tr("Road"), road.name, line, WIDTH=d["width"],
                LENGTH=round(roads.length_of(d), 3))
        for block in lots.blocks_of(terrain):
            for lot in lots.data(block)["lots"]:
                put("areas", tr("Lot"), f"{block.name} {lot['name']}",
                    lot["pts"], AREA=round(lots.measures(lot)["area"], 3))
        for pad in tp.platforms_of(terrain):
            got = tp.describe(pad)
            if got:
                put("areas", tr("Platform"), pad.name, got[0],
                    [got[1]] * len(got[0]), ELEV=got[1])
        for group in studies.studies_of(terrain):
            kind, d = studies.kind_of(group), studies.data(group)
            of, pts = tr(kind.name), [p[:2] for p in d.get("pts") or ()]
            if d.get("rows"):
                for r in d["rows"]:
                    put("points", of, r[0], [r[1:3]],
                        None if r[3] is None else [r[3]], CODE=r[4])
            elif kind.pick == "net":
                names = kind.called(d)
                for name, p in zip(names[0], pts):
                    put("points", of, name, [p])
                for name, (i, j) in zip(names[1], d["links"]):
                    put("lines", of, name, [pts[i], pts[j]])
            elif kind.pick == "points":
                for k, p in enumerate(pts):
                    put("points", of, f"{group.name}.{k + 1}", [p])
            elif len(pts) > 2 and kind.pick == "area":
                put("areas", of, group.name, pts)
            elif len(pts) > 1:
                put("lines", of, group.name, pts)
        wanted = tc.setting(terrain)
        if wanted is not None:
            from core.terrain_sculpt import Ground
            ground = Ground(terrain.mesh, None)
            step = tc.interval(ground.points[:, 2], wanted)
            for line in civil.call(
                    "contoursOf", pts=np.asarray(ground.points, float)
                    .round(5).tolist(), tris=np.asarray(ground.tris)
                    .tolist(), step=step, smooth=tc.smoothing(terrain),
                    base=0.0) if step else ():
                high = line["level"] * step
                put("lines", tr("Contour line"), f"{high:g}", [
                    p[:2] for p in line["pts"]], [high] * len(line["pts"]),
                    ELEV=round(high, 3))
    return out


def _datum(scene):
    datum = getattr(scene, "georef", None)
    if datum is None:
        raise NoPlaceError(tr("Say first where the site is: Search a "
                              "place…, in the Topography tab"))
    return datum


def save(scene, path) -> int:
    """Everything in a file by its extension; how many things went."""
    path, found = Path(path), features(scene)
    if not found:
        return 0
    {".kml": _kml, ".geojson": _geojson, ".json": _geojson,
     ".shp": _shapes, ".gpkg": _package}[path.suffix.lower()](scene, path, found)
    return len(found)


def _kml(scene, path, found) -> None:
    datum, folders = _datum(scene), {}
    for f in found:
        spots = [datum.local_to_geodetic(p) for p in f.points]
        if f.kind == "areas":
            spots.append(spots[0])
        text = " ".join(f"{lon:.9f},{lat:.9f},{alt:.3f}"
                        for lat, lon, alt in spots)
        text = f"<coordinates>{text}</coordinates>"
        shape = {"points": f"<Point>{text}</Point>",
                 "lines": f"<LineString><tessellate>1</tessellate>{text}"
                          "</LineString>",
                 "areas": f"<Polygon><outerBoundaryIs><LinearRing>{text}"
                          "</LinearRing></outerBoundaryIs></Polygon>"}[f.kind]
        extra = "".join(f'<Data name="{k}"><value>{escape(str(v))}</value>'
                        "</Data>" for k, v in f.row.items())
        folders.setdefault(f.of, []).append(
            f"<Placemark><name>{escape(f.name)}</name><ExtendedData>{extra}"
            f"</ExtendedData>{shape}</Placemark>")
    path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns='
        '"http://www.opengis.net/kml/2.2"><Document>' + "".join(
            f"<Folder><name>{escape(k)}</name>{''.join(v)}</Folder>"
            for k, v in folders.items()) + "</Document></kml>\n",
        encoding="utf-8")


def _geojson(scene, path, found) -> None:
    datum, out = _datum(scene), []
    for f in found:
        spots = [[round(lon, 9), round(lat, 9), round(alt, 3)]
                 for lat, lon, alt in map(datum.local_to_geodetic, f.points)]
        if f.kind == "areas":
            if shapefile._signed([tuple(p[:2]) for p in spots]) < 0:
                spots.reverse()
            spots.append(spots[0])
        out.append({"type": "Feature", "properties": {
            "kind": f.of, "name": f.name, **f.row}, "geometry": {
            "type": {"points": "Point", "lines": "LineString",
                     "areas": "Polygon"}[f.kind],
            "coordinates": spots[0] if f.kind == "points" else
            [spots] if f.kind == "areas" else spots}})
    path.write_text(json.dumps({"type": "FeatureCollection",
                                "features": out}, ensure_ascii=False),
                    encoding="utf-8")


def _package(scene, path, found) -> None:
    """A table for each of points, lines and areas, in UTM."""
    import shapely

    from formats import geopackage
    datum, tables = getattr(scene, "georef", None), []
    for kind, code, words, shape in (
            ("points", "POINT", tr("points"), lambda p: shapely.Point(p[0])),
            ("lines", "LINESTRING", tr("lines"), shapely.LineString),
            ("areas", "POLYGON", tr("areas"), shapely.Polygon)):
        rows = [(shape([datum.local_to_utm(p) if datum else p.toTuple()
                        for p in f.points]),
                 {"KIND": f.of, "NAME": f.name, **f.row})
                for f in found if f.kind == kind]
        if rows:
            tables.append((words, code, rows))
    geopackage.write(path, tables, datum and (
        (32600 if datum.northern else 32700) + datum.zone,
        f"WGS 84 / UTM zone {datum.zone}{'N' if datum.northern else 'S'}",
        shapefile.utm_prj(datum.zone, datum.northern)))


def _shapes(scene, path, found) -> None:
    """A shapefile for each of points, lines and areas, in UTM — or, of a
    site that is nowhere yet, in the coordinates of the model."""
    datum = getattr(scene, "georef", None)
    for kind, code, words in (("points", shapefile.POINT, tr("points")),
                              ("lines", shapefile.LINE, tr("lines")),
                              ("areas", shapefile.AREA, tr("areas"))):
        rows = []
        for f in found:
            if f.kind != kind:
                continue
            spots = [datum.local_to_utm(p)[:2] if datum else (p.x(), p.y())
                     for p in f.points]
            rows.append(shapefile.Shape(code, [spots], {
                "KIND": f.of, "NAME": f.name, "Z": round(f.points[0].z(), 3)
                if kind == "points" else None, **f.row}))
        if rows:
            shapefile.write(path.with_name(f"{path.stem}_{words}.shp"), rows,
                            shapefile.utm_prj(datum.zone, datum.northern)
                            if datum else "")
