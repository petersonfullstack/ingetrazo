# SPDX-License-Identifier: GPL-3.0-or-later
"""The site as IFC 4.3: the terrain, the roads with their alignments, the lots,
the platforms and every other work, in their place on the Earth."""
from __future__ import annotations

import datetime
import math
import uuid
from pathlib import Path

import numpy as np

from core import civil, roads
from core import site_studies as studies
from core.i18n import tr
from formats.ifc import _f, _header, _s, _Writer
from formats.ifc import compressed_guid

#: ``(class, predefined type)`` of each kind of study; the rest are proxies.
CLASSES = {
    "fence": ("IFCRAILING", ".FENCE."), "gardenwall": ("IFCWALL",
                                                       ".SOLIDWALL."),
    "mass": ("IFCBUILTELEMENT", None), "path": ("IFCPAVEMENT",
                                                ".FLEXIBLE."),
    "paving": ("IFCPAVEMENT", ".FLEXIBLE."),
    "parking": ("IFCPAVEMENT", ".FLEXIBLE."), "steps": ("IFCSTAIR", "$"),
    "accessramp": ("IFCRAMP", "$"),
    "trees": ("IFCGEOGRAPHICELEMENT", ".VEGETATION."),
    "treerow": ("IFCGEOGRAPHICELEMENT", ".VEGETATION."),
    "bed": ("IFCGEOGRAPHICELEMENT", ".VEGETATION."),
    "drains": ("IFCPIPESEGMENT", ".GUTTER."),
    "sewer": ("IFCPIPESEGMENT", ".CULVERT."),
    "mains": ("IFCPIPESEGMENT", ".RIGIDSEGMENT."),
    "solarfield": ("IFCSOLARDEVICE", ".SOLARPANEL."),
    "basin": ("IFCEARTHWORKSCUT", ".EXCAVATION."),
    "pit": ("IFCEARTHWORKSCUT", ".EXCAVATION."),
    "ditch": ("IFCEARTHWORKSCUT", ".TRENCH."),
    "mound": ("IFCEARTHWORKSFILL", ".EMBANKMENT."),
    "lineslope": ("IFCEARTHWORKSFILL", ".SLOPEFILL."),
}


class _Site(_Writer):
    def __init__(self, scene) -> None:
        super().__init__()
        self.scene = scene
        point = self.add("IFCCARTESIANPOINT", "(0.,0.,0.)")
        axes = self.add("IFCAXIS2PLACEMENT3D", f"#{point}", "$", "$")
        self.zero = self.add("IFCLOCALPLACEMENT", "$", f"#{axes}")
        datum = getattr(scene, "georef", None)
        north = "$"
        if datum is not None:
            v = datum.north_vector()
            north = "#%d" % self.add("IFCDIRECTION",
                                     f"({_f(v.x())},{_f(v.y())})")
        context = self.add("IFCGEOMETRICREPRESENTATIONCONTEXT", "$",
                           "'Model'", "3", "1.E-05", f"#{axes}", north)
        self.body, self.axis = (self.add(
            "IFCGEOMETRICREPRESENTATIONSUBCONTEXT", f"'{name}'", "'Model'",
            "*", "*", "*", "*", f"#{context}", "$", ".MODEL_VIEW.", "$")
            for name in ("Body", "Axis"))
        units = [self.add("IFCSIUNIT", "*", kind, "$", name)
                 for kind, name in ((".LENGTHUNIT.", ".METRE."),
                                    (".AREAUNIT.", ".SQUARE_METRE."),
                                    (".VOLUMEUNIT.", ".CUBIC_METRE."),
                                    (".PLANEANGLEUNIT.", ".RADIAN."))]
        listed = ",".join(f"#{u}" for u in units)
        unit = self.add("IFCUNITASSIGNMENT", f"({listed})")
        self.project = self.add(
            "IFCPROJECT", self.guid("project"), "$", _s(tr("Site")), "$",
            "$", "$", "$", f"(#{context})", f"#{unit}")
        lat = lon = high = "$"
        if datum is not None:
            from formats.ifc import _compound_angle
            lat, lon = _compound_angle(datum.lat), _compound_angle(datum.lon)
            high = _f(datum.alt)
            code = (32600 if datum.northern else 32700) + datum.zone
            crs = self.add(
                "IFCPROJECTEDCRS", _s(f"EPSG:{code}"), _s(
                    f"WGS 84 / UTM {datum.zone}{datum.hemisphere}"),
                "'WGS84'", "$", "'UTM'", _s(f"{datum.zone}"
                                            f"{datum.hemisphere}"),
                f"#{units[0]}")
            east, up, _z = datum.local_to_utm(_vector(0, 0, 0))
            c, s = datum.local_to_grid_xy(1.0, 0.0)
            self.add("IFCMAPCONVERSION", f"#{context}", f"#{crs}", _f(east),
                     _f(up), _f(datum.alt), _f(c), _f(s), "1.")
        self.site = self.add(
            "IFCSITE", self.guid("site"), "$", _s(tr("Site")), "$", "$",
            f"#{self.zero}", "$", "$", ".ELEMENT.", lat, lon, high, "$", "$")
        self.join("IFCRELAGGREGATES", self.project, [self.site])

    @staticmethod
    def guid(*parts) -> str:
        return _s(compressed_guid(uuid.uuid5(
            uuid.NAMESPACE_URL, "ingetrazo-site:" + ":".join(map(
                str, parts)))))

    def join(self, kind: str, whole: int, parts) -> None:
        if parts:
            listed = ",".join(f"#{p}" for p in parts)
            self.add(kind, self.guid(kind, whole, *parts), "$", "$", "$",
                     f"#{whole}", f"({listed})")

    def held(self, place: int, parts) -> None:
        if parts:
            listed = ",".join(f"#{p}" for p in parts)
            self.add("IFCRELCONTAINEDINSPATIALSTRUCTURE", self.guid(
                "held", place), "$", "$", "$", f"({listed})", f"#{place}")

    def body_of(self, tris) -> int | None:
        """A representation of triangles, one for each colour:
        ``[(triangles, colour or None)]``."""
        items = []
        for these, tone in tris:
            these = np.asarray(these, float).reshape(-1, 3, 3)
            side = np.linalg.norm(np.cross(
                these[:, 1] - these[:, 0], these[:, 2] - these[:, 0]), axis=1)
            these = these[side > 1e-9]
            if not len(these):
                continue
            spots, index = np.unique(these.reshape(-1, 3).round(5), axis=0,
                                     return_inverse=True)
            points = self.add("IFCCARTESIANPOINTLIST3D", "(" + ",".join(
                "(%.5f,%.5f,%.5f)" % tuple(p) for p in spots) + ")", "$")
            faces = ",".join("(%d,%d,%d)" % tuple(t) for t in
                             index.reshape(-1, 3) + 1)
            item = self.add("IFCTRIANGULATEDFACESET", f"#{points}", "$",
                            "$", f"({faces})", "$")
            items.append(item)
            if tone is not None:
                r, g, b, seen = tone
                color = self.add("IFCCOLOURRGB", "$", _f(r), _f(g), _f(b))
                shade = self.add("IFCSURFACESTYLESHADING", f"#{color}",
                                 _f(1 - seen))
                style = self.add("IFCSURFACESTYLE", "$", ".BOTH.",
                                 f"(#{shade})")
                self.add("IFCSTYLEDITEM", f"#{item}", f"(#{style})", "$")
        if not items:
            return None
        listed = ",".join(f"#{i}" for i in items)
        shape = self.add("IFCSHAPEREPRESENTATION", f"#{self.body}", "'Body'",
                         "'Tessellation'", f"({listed})")
        return self.add("IFCPRODUCTDEFINITIONSHAPE", "$", "$", f"(#{shape})")

    def line_of(self, points, name="Axis", kind="Curve3D") -> int:
        ids = ",".join("#%d" % self.add("IFCCARTESIANPOINT", "(%s)" % ",".join(
            map(_f, p))) for p in points)
        line = self.add("IFCPOLYLINE", f"({ids})")
        shape = self.add("IFCSHAPEREPRESENTATION", f"#{self.axis}",
                         f"'{name}'", f"'{kind}'", f"(#{line})")
        return self.add("IFCPRODUCTDEFINITIONSHAPE", "$", "$", f"(#{shape})")

    def element(self, kind, key, name, what, shape, last) -> int:
        return self.add(kind, self.guid(key), "$", _s(name), "$", _s(what),
                        f"#{self.zero}", f"#{shape}" if shape else "$", "$",
                        *([last] if last is not None else []))

    def told(self, element: int, key: str, facts) -> None:
        """Its values, as a set of properties."""
        rows = []
        for name, value, kind in facts:
            if value in (None, ""):
                continue
            number = isinstance(value, (int, float)) and not isinstance(
                value, bool)
            measure = {"length": "IFCLENGTHMEASURE",
                       "angle": "IFCREAL"}.get(kind, "IFCREAL")
            rows.append(self.add(
                "IFCPROPERTYSINGLEVALUE", _s(str(name)), "$",
                f"{measure}({_f(value)})" if number
                else f"IFCLABEL({_s(str(value)[:250])})", "$"))
        if rows:
            listed = ",".join(f"#{r}" for r in rows)
            told = self.add("IFCPROPERTYSET", self.guid("set", key), "$",
                            "'IngeTrazo_Site'", "$", f"({listed})")
            self.add("IFCRELDEFINESBYPROPERTIES", self.guid("told", key),
                     "$", "$", "$", f"(#{element})", f"#{told}")

    # ---- Roads -------------------------------------------------------------------

    def alignment(self, terrain, road, place) -> int:
        d = roads.data(road)
        asked = roads.asked(road.uid, d)
        got = civil.call("roadCheck", road=asked, standard="", category="")
        line = civil.call("alignment", road=asked, seg=2)["line"]
        z = np.interp([p[2] for p in line] if line and len(line[0]) > 2 else
                      _along(line), *zip(*[p[:2] for p in roads.levels(d)]))
        shape = self.line_of([place(p[0], p[1], h) for p, h in zip(line, z)])
        flat = []
        for r in got["elements"]:
            way = math.pi / 2 - r["gisement"] * math.pi / 200 + self.turned
            x, y, _z = place(r["x"], r["y"], 0.0)
            radius = (r["R"] or 0.0) * r["turn"]
            ends = {"line": (0.0, 0.0), "arc": (radius, radius)}.get(
                r["kind"], (radius, 0.0) if r["into"] == "out"
                else (0.0, radius))
            flat.append((x, y, way, *ends, r["len"], {
                "line": ".LINE.", "arc": ".CIRCULARARC."}.get(
                    r["kind"], ".CLOTHOID.")))
        end = place(*line[-1][:2], 0.0)
        before = place(*line[-2][:2], 0.0)
        flat.append((*end[:2], math.atan2(end[1] - before[1], end[0]
                                          - before[0]), 0.0, 0.0, 0.0,
                     ".LINE."))
        steps = []
        for x, y, way, r0, r1, long, kind in flat:
            at = self.add("IFCCARTESIANPOINT", f"({_f(x)},{_f(y)})")
            steps.append(self.add(
                "IFCALIGNMENTHORIZONTALSEGMENT", "$", "$", f"#{at}", _f(way),
                _f(r0), _f(r1), _f(long), "$", kind))
        rise = []
        pvis = [(p[0], p[1], (p[2] if len(p) > 2 else 0) or 0.0)
                for p in roads.levels(d)]
        lift = place(0, 0, 0)[2]
        start = pvis[0][0]
        grades = [(b[1] - a[1]) / max(b[0] - a[0], 1e-9)
                  for a, b in zip(pvis, pvis[1:])]
        at, level = pvis[0][0], pvis[0][1]
        for k, g in enumerate(grades):
            last = k + 1 == len(grades)
            curve = 0.0 if last else pvis[k + 1][2]
            to = pvis[k + 1][0] - curve / 2
            rise.append((at, to - at, level, g, g, None,
                         ".CONSTANTGRADIENT."))
            level += g * (to - at)
            at = to
            if curve > 1e-6:
                g1 = grades[k + 1]
                rise.append((at, curve, level, g, g1, curve / (g1 - g)
                             if abs(g1 - g) > 1e-12 else None,
                             ".PARABOLICARC."))
                level += (g + g1) / 2 * curve
                at += curve
        rise.append((at, 0.0, level, grades[-1], grades[-1], None,
                     ".CONSTANTGRADIENT."))
        ups = [self.add(
            "IFCALIGNMENTVERTICALSEGMENT", "$", "$", _f(a - start), _f(long),
            _f(z0 + lift), _f(g0), _f(g1), _f(r) if r else "$", kind)
            for a, long, z0, g0, g1, r, kind in rise]
        whole = self.add("IFCALIGNMENT", self.guid("alignment", road.uid),
                         "$", _s(road.name), "$", "$", f"#{self.zero}",
                         f"#{shape}", "$")
        nested = []
        for kind, parts in (("HORIZONTAL", steps), ("VERTICAL", ups)):
            layout = self.add(f"IFCALIGNMENT{kind}", self.guid(
                kind, road.uid), "$", _s(road.name), "$", "$",
                f"#{self.zero}", "$")
            nested.append(layout)
            self.join("IFCRELNESTS", layout, [self.add(
                "IFCALIGNMENTSEGMENT", self.guid(kind, road.uid, n), "$",
                f"'{n + 1}'", "$", "$", f"#{self.zero}", "$", f"#{p}")
                for n, p in enumerate(parts)])
        self.join("IFCRELNESTS", whole, nested)
        return whole


def _along(line) -> list:
    p = np.array(line, float)[:, :2]
    return np.concatenate([[0], np.cumsum(np.hypot(*np.diff(
        p, axis=0).T))]).tolist()


def _vector(x, y, z):
    from PySide6.QtGui import QVector3D
    return QVector3D(x, y, z)


def _tris(mesh, place) -> list:
    """``[(triangles, colour)]`` of a mesh, in the world."""
    from core.site_lay import triangles_of
    tris, face = triangles_of(mesh)
    if not len(tris):
        return []
    tones: dict = {}
    faces = list(mesh.faces)
    for n, k in enumerate(face.tolist()):
        paint = faces[k].attrs
        color = paint.get("color")
        tone = (*(float(c) for c in color[:3]), float(paint.get(
            "opacity", 1.0) or 1.0)) if color else None
        tones.setdefault(tone, []).append(n)
    return [(place(tris[rows]), tone) for tone, rows in tones.items()]


def save(scene, path) -> int:
    """Write the file; how many things are in it."""
    from core import lots
    from core import terrain_platform as tp
    from core.terrain_mesh import is_terrain
    w = _Site(scene)
    alignments, on_site, count = [], [], 0
    for terrain in scene.groups:
        if not is_terrain(terrain):
            continue
        m = np.eye(4)
        if terrain.xform is not None:
            m = np.array(terrain.xform.data(), float).reshape(4, 4).T
        w.turned = math.atan2(m[1, 0], m[0, 0])

        def moved(points, m=m):
            points = np.asarray(points, float)
            return points @ m[:3, :3].T + m[:3, 3]

        def spot(x, y, z):
            return tuple(moved((x, y, z)))

        def inside(group):
            """The triangles of a work, with its groups'."""
            own = _tris(group.mesh, lambda t: moved(roads.placed(group, t)))
            for c in group.children or ():
                own += _tris(c.mesh, lambda t, c=c: moved(roads.placed(
                    group, roads.placed(c, t))))
            return own
        shape = w.body_of(_tris(terrain.mesh, moved))
        ground = w.element("IFCGEOGRAPHICELEMENT", terrain.uid, terrain.name,
                           tr("Terrain"), shape, ".TERRAIN.")
        on_site.append(ground)
        count += 1
        for road in roads.roads_of(terrain):
            count += 1
            d = roads.data(road)
            alignments.append(w.alignment(terrain, road, spot))
            facility = w.add(
                "IFCROAD", w.guid("road", road.uid), "$", _s(road.name), "$",
                "$", f"#{w.zero}", "$", "$", ".ELEMENT.", "$")
            w.join("IFCRELAGGREGATES", w.site, [facility])
            part = w.element("IFCPAVEMENT", road.uid, road.name, tr("Road"),
                             w.body_of(inside(road)), ".FLEXIBLE.")
            w.held(facility, [part])
            earth = roads.volumes(terrain).get(road.uid) or {}
            w.told(part, road.uid, [
                (tr("Length"), float(roads.length_of(d)), "length"),
                (tr("Width of the paving"), float(d["width"]), "length"),
                (tr("Earth cut"), earth.get("cut"), "number"),
                (tr("Earth fill"), earth.get("fill"), "number")])
        for block in lots.blocks_of(terrain):
            for lot in lots.data(block)["lots"]:
                count += 1
                key = f"{block.uid}:{lot['name']}"
                on = studies.Ground(terrain)
                ring = [*lot["pts"], lot["pts"][0]]
                shape = w.line_of([spot(p[0], p[1], z) for p, z in zip(
                    ring, on.heights(ring))], "Axis")
                mark = w.add("IFCANNOTATION", w.guid("lot", key), "$",
                             _s(f"{block.name} {lot['name']}"), "$",
                             _s(tr("Lot")), f"#{w.zero}", f"#{shape}",
                             ".SURVEY.")
                on_site.append(mark)
                w.told(mark, "lot" + key, [(tr("Area"), float(
                    lots.measures(lot)["area"]), "number")])
        for pad in tp.platforms_of(terrain):
            shape = w.body_of(inside(pad))
            if shape:
                count += 1
                on_site.append(w.element(
                    "IFCEARTHWORKSFILL", pad.uid, pad.name, tr("Platform"),
                    shape, ".SUBGRADEBED."))
        for group in studies.studies_of(terrain):
            shape = w.body_of(inside(group))
            if not shape:
                continue
            count += 1
            kind = studies.kind_of(group)
            cls, last = CLASSES.get(kind.key, ("IFCBUILDINGELEMENTPROXY",
                                               "$"))
            part = w.element(cls, group.uid, group.name, tr(kind.name),
                             shape, last)
            on_site.append(part)
            w.told(part, group.uid, studies.made(terrain, group).facts)
    w.join("IFCRELAGGREGATES", w.project, alignments)
    w.held(w.site, on_site)
    stamp = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    Path(path).write_text(_header(path, stamp, "IFC4X3_ADD2") + "\n".join(
        w.lines) + "\nENDSEC;\nEND-ISO-10303-21;\n", encoding="ascii")
    return count
