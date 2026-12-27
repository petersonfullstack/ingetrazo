# SPDX-License-Identifier: GPL-3.0-or-later
"""Maps with their tables, GeoPackage, OpenStreetMap around the site, grids of
heights, the ground of a point cloud, ground to keep and the site as IFC."""
from __future__ import annotations

import json
import math
import re

import numpy as np
import pytest
import shapely
from PySide6.QtWidgets import QApplication

from core import cloud_ground, roads
from core import site_studies as studies
from formats import geopackage, ifc_site, site_gis
from georef import elevation, maplayer
from georef.datum import SceneDatum, utm_forward
from tests.test_roads import _add, _model
from tests.test_site_other import _more, _n


@pytest.fixture(scope="module", autouse=True)
def app():
    yield QApplication.instance() or QApplication([])


def _site(ground=lambda x, y: 0.0):
    scene, history, terrain = _model(ground, 120, 90, 6.0)
    scene.georef = SceneDatum(-23.6, -46.6, 750.0)
    return scene, history, terrain


def test_a_geopackage_comes_back_as_it_went(tmp_path):
    path = tmp_path / "a.gpkg"
    geopackage.write(path, [
        ("lots", "POLYGON", [(shapely.box(0, 0, 10, 20), {
            "NAME": "A 1", "AREA": 200.0})]),
        ("poles", "POINT", [(shapely.Point(3, 4, 5), {"NAME": "P"})])],
        (32723, "UTM 23S", "x"))
    lots, poles = geopackage.read(path)
    assert lots[:2] == ("lots", ("utm", 23, False))
    ((shape, row),) = lots[2]
    assert shape.area == 200 and row["NAME"] == "A 1" and row["AREA"] == 200
    assert poles[2][0][0].z == 5


def test_systems_are_known_by_their_number():
    assert geopackage.system(4326) == geopackage.system(4674) == "degrees"
    assert geopackage.system(31983) == ("utm", 23, False)      # SIRGAS 23S
    assert geopackage.system(32633) == ("utm", 33, True)
    assert geopackage.system(3857) is None


def test_what_is_built_goes_to_a_geopackage_and_comes_back(tmp_path):
    scene, history, terrain = _site()
    _add(history, terrain, [[10, 45, 0], [110, 45, 0]])
    path = tmp_path / "site.gpkg"
    assert site_gis.save(scene, path) == 1
    ((_name, found),) = maplayer.load(path)
    (back,) = maplayer.in_terrain(scene, terrain, found)
    assert back["kind"] == "lines"
    assert back["pts"][0] == pytest.approx([10, 45], abs=0.01)
    assert back["row"]["LENGTH"] == pytest.approx(100, abs=0.01)


def _osm(scene, terrain) -> bytes:
    def spots(*xy):
        out = []
        for x, y in xy:
            from tools.road import world
            lat, lon, _a = scene.georef.local_to_geodetic(
                world(terrain, x, y, 0))
            out.append({"lat": lat, "lon": lon})
        return out
    return json.dumps({"elements": [
        {"type": "way", "tags": {"building": "house", "building:levels":
                                 "2"}, "geometry": spots(
            (20, 60), (30, 60), (30, 70), (20, 70), (20, 60))},
        {"type": "way", "tags": {"building": "yes", "height": "12 m"},
         "geometry": spots((50, 60), (60, 60), (60, 70), (50, 70),
                           (50, 60))},
        {"type": "way", "tags": {"highway": "residential", "name": "Rua A"},
         "geometry": spots((-20, 30), (140, 30))},
        {"type": "way", "tags": {"highway": "footway"},
         "geometry": spots((5, 10), (100, 10))},
        {"type": "way", "tags": {"building": "yes"},
         "geometry": spots((500, 500), (510, 500), (510, 510), (500, 500))},
    ]}).encode()


def test_the_map_around_the_site_becomes_buildings_and_roads():
    scene, history, terrain = _site()
    got = maplayer.answer(_osm(scene, terrain))
    assert set(got) == {"buildings", "streets"}
    houses = maplayer.in_terrain(scene, terrain, got["buildings"])
    assert [f["row"]["height"] for f in houses] == [6.0, 12.0]
    group, out = _more(history, terrain, "maplayer", features=houses,
                       what="buildings", tall="height", tone="use")
    top = max(v.position.z() for v in group.mesh.vertices)
    assert top == pytest.approx(12.0, abs=0.01)
    assert out.facts[0][1] == "2"
    assert [r[0] for r in out.tables[0].rows] == ["house", "yes"]
    text = studies.kind_of(group).write_table(terrain, group)
    assert text.splitlines()[0] == "name,use,height,floors"
    streets = maplayer.in_terrain(scene, terrain, got["streets"])
    group, _out = _more(history, terrain, "maplayer", features=streets,
                        what="streets")
    assert history.execute(studies.kind_of(group)._roads(scene, terrain,
                                                         group))
    (road,) = roads.roads_of(terrain)          # the footway is none
    assert roads.data(road)["width"] == 7.0
    box = maplayer.box_of(scene, terrain)
    assert box[0] < box[2] and box[1] < box[3]
    assert "building" in maplayer.question(*box)


def test_only_what_is_asked_of_a_map_is_shown():
    _s, history, terrain = _site()
    features = [{"kind": "areas", "pts": [[x, 10], [x + 10, 10], [
        x + 10, 20], [x, 20]], "row": {"ZONE": z, "ID": x}}
        for x, z in ((10, "R1"), (30, "R1"), (50, "C"))]
    _g, out = _more(history, terrain, "maplayer", features=features,
                    only="zone = r1", tone="zone")
    assert out.facts[0][1] == "2"
    assert _n(out.tables[0].rows[0][2]) == pytest.approx(200)
    _g, out = _more(history, terrain, "maplayer", features=features,
                    tone="wrong")
    assert out.notes


@pytest.mark.parametrize("ext", ["tif", "asc"])
def test_a_grid_of_heights_makes_the_same_terrain(tmp_path, ext):
    scene, history, terrain = _site(lambda x, y: x / 10 + y / 20)
    path = tmp_path / f"ground.{ext}"
    elevation.write(path, elevation.of_terrain(scene, terrain, 3.0))
    grid = elevation.read(path)
    assert grid.where == ("utm", 23, False)
    assert np.nanmin(grid.z) == pytest.approx(750.2, abs=0.2)
    assert history.execute(elevation.terrain_command(scene, grid, "Back"))
    made = scene.groups[-1]
    from tools.road import world
    a = world(terrain, 60, 45, 60 / 10 + 45 / 20)
    inverse = made.xform.inverted()[0] if made.xform is not None else None
    p = inverse.map(a) if inverse is not None else a
    on = studies.Ground(made)
    assert on.heights([(p.x(), p.y())])[0] == pytest.approx(p.z(), abs=0.02)


def test_an_old_dem_is_read(tmp_path):
    head = [" "] * 1024

    def put(at, text):
        head[at:at + len(text)] = list(text)
    put(0, "OLD QUAD")
    for at, v in ((144, 1), (150, 1), (156, 1), (162, 23), (528, 2),
                  (534, 2), (540, 4)):
        put(at, f"{v:6d}")
    for k in range(8):
        put(546 + 24 * k, f"{0.5:.15f}D+06".rjust(24))
    for k, v in enumerate((30.0, 30.0, 1.0)):
        put(816 + 12 * k, f"{v:12.5E}")
    body = "".join(
        f"{1:6d}{c + 1:6d}{4:6d}{1:6d} {500000 + 30 * c:.1f} 7000000.0 0.0 "
        f"1.0 9.0 " + " ".join(str(100 + c + r) for r in range(4)) + " "
        for c in range(5))
    path = tmp_path / "old.dem"
    path.write_text("".join(head) + body)
    grid = elevation.read(path)
    assert grid.z.shape == (4, 5) and grid.dx == 30
    assert grid.z[3, 0] == 100 and grid.z[0, 4] == 107
    assert grid.where == ("utm", 23, True) and grid.y0 == 7000090


def test_the_ground_is_found_under_trees_and_houses():
    rng = np.random.default_rng(2)
    xy = rng.uniform(0, 100, (60000, 2))
    ground = xy[:, 0] * 0.1
    z = ground + rng.normal(0, 0.02, len(xy))
    house = (abs(xy[:, 0] - 50) < 8) & (abs(xy[:, 1] - 50) < 6)
    z[house] += 6
    tree = np.hypot(xy[:, 0] - 20, xy[:, 1] - 70) < 5
    z[tree] += rng.uniform(0, 9, tree.sum())
    found, count = cloud_ground.bare(np.column_stack([xy, z]), 1.0, 25.0)
    off = found[:, 2] - found[:, 0] * 0.1
    assert np.abs(off).max() < 2.0 and np.mean(np.abs(off) < 0.2) > 0.99
    assert count["objects"] > 120                    # the roof of the house
    assert len(found) > 9000


def test_the_ground_to_keep_is_not_touched_by_a_road():
    _s, history, terrain = _site(lambda x, y: x / 20)
    road = _add(history, terrain, [[10, 45, 0], [110, 45, 0]],
                pvis=[[0, 8, 0], [100, 8, 0]], given=True)
    on = studies.Ground(terrain)
    before = on.heights([(60, 45)])[0]
    assert abs(before - 3.0) > 1
    _more(history, terrain, "keep", pts=[[55, 40], [65, 40], [65, 50],
                                         [55, 50]])
    on = studies.Ground(terrain)
    assert on.heights([(60, 45)])[0] == pytest.approx(3.0, abs=0.01)
    assert abs(on.heights([(80, 45)])[0] - 4.0) > 1
    assert roads.is_road(road)


def test_the_site_goes_to_ifc_with_its_alignments(tmp_path):
    scene, history, terrain = _site()
    _add(history, terrain, [[10, 45, 0], [60, 45, 20], [100, 80, 0]])
    _more(history, terrain, "fence", pts=[[10, 10], [60, 10]])
    path = tmp_path / "site.ifc"
    assert ifc_site.save(scene, path) == 3
    text = path.read_text()
    assert "FILE_SCHEMA(('IFC4X3_ADD2'))" in text
    parts = re.findall(r"IFCALIGNMENTHORIZONTALSEGMENT\((.*?)\);", text)
    assert [p.rsplit(",", 1)[1] for p in parts] == [
        ".LINE.", ".CIRCULARARC.", ".LINE.", ".LINE."]
    long = sum(float(p.split(",")[6]) for p in parts)
    (road,) = roads.roads_of(terrain)
    assert long == pytest.approx(roads.length_of(roads.data(road)),
                                 abs=0.001)
    # each part starts where the last one ended
    x, y, way, _r0, _r1, size = _segment(text, parts[0])
    end = x + size * math.cos(way), y + size * math.sin(way)
    assert _segment(text, parts[1])[:2] == pytest.approx(end, abs=1e-4)
    assert "IFCPROJECTEDCRS('EPSG:32723'" in text
    east, _north = utm_forward(-23.6, -46.6, 23)
    placed = re.search(r"IFCMAPCONVERSION\((.*?)\)", text)[1].split(",")
    assert float(placed[2]) == pytest.approx(east, abs=0.001)
    assert float(placed[4]) == 750.0
    known = set(re.findall(r"^#(\d+)=", text, re.M))
    assert set(re.findall(r"#(\d+)", text)) <= known


def _segment(text, part):
    """``x, y, way, r0, r1, length`` of a horizontal segment."""
    cells = part.split(",")
    spot = re.search(rf"^{cells[2]}=IFCCARTESIANPOINT\(\((.*?)\)\);", text,
                     re.M)[1]
    return [*map(float, spot.split(",")), *map(float, cells[3:7])]


def test_a_walk_with_a_gps_is_read(tmp_path):
    path = tmp_path / "walk.gpx"
    path.write_text(
        '<gpx xmlns="x"><wpt lat="-23.6" lon="-46.6"><name>Tree</name>'
        '<ele>751</ele></wpt><trk><name>Fence</name><trkseg>'
        '<trkpt lat="-23.6" lon="-46.6"/><trkpt lat="-23.601" lon="-46.6"/>'
        "</trkseg></trk></gpx>")
    ((_n, (tree, fence)),) = maplayer.load(path)
    assert tree["kind"] == "points" and tree["row"]["name"] == "Tree"
    assert fence["kind"] == "lines" and len(fence["spots"]) == 2


def _squares(*those):
    return [{"kind": "areas", "row": row, "pts": [
        [x, y], [x + w, y], [x + w, y + w], [x, y + w]]}
        for x, y, w, row in those]


def test_two_maps_are_crossed_piece_by_piece():
    _s, history, terrain = _site()
    _more(history, terrain, "maplayer", features=_squares(
        (10, 10, 20, {"ZONE": "R"}), (30, 10, 20, {"ZONE": "C"})))
    _more(history, terrain, "maplayer", features=_squares(
        (20, 15, 20, {"OWNER": "Ana"})))
    _g, out = _more(history, terrain, "crossmaps", tone="zone")
    assert out.facts[0][1] == "2"
    assert [r[:2] for r in out.tables[1].rows] == [["R", "Ana"],
                                                   ["C", "Ana"]]
    assert [_n(r[1]) for r in out.tables[0].rows] == [150, 150]
    _g, out = _more(history, terrain, "crossmaps", how="only")
    assert _n(out.facts[1][1]) == pytest.approx(800 - 300)


def test_a_column_of_numbers_is_coloured_by_steps():
    _s, history, terrain = _site()
    _g, out = _more(history, terrain, "maplayer", tone="value",
                    features=_squares(*(
                        (4 + 9 * k, 10, 8, {"value": k * 1.5})
                        for k in range(12))))
    rows = out.tables[0].rows
    assert len(rows) == 5 and sum(int(r[1]) for r in rows) == 12
    assert rows[0][0].startswith("0 –")


def test_the_points_of_a_code_make_their_lines():
    _s, history, terrain = _site()
    rows = [["1", 10, 10, 1.0, "MF1 B"], ["2", 20, 10, 1.0, "MF1"],
            ["3", 30, 12, 1.0, "ARV"], ["4", 30, 10, 1.0, "MF1 E"],
            ["5", 50, 50, 2.0, "CASA B"], ["6", 60, 50, 2.0, "CASA"],
            ["7", 60, 60, 2.0, "CASA C"]]
    group, out = _more(history, terrain, "points", rows=rows,
                       pts=[r[1:3] for r in rows])
    lines = {r[0]: r[1:] for r in out.tables[1].rows}
    assert lines["MF1"][:2] == ["3", "20.00"]
    assert lines["CASA"][0] == "3" and lines["CASA"][2] == "Yes"
    assert "ARV" not in lines
    assert history.execute(studies.kind_of(group)._edges(None, terrain,
                                                         group))
    assert studies.Ground(terrain).heights([(20, 10)])[0] == pytest.approx(
        1.0, abs=0.01)


def test_the_last_work_is_the_one_on_top():
    from core.site_studies.commands import LastCommand
    _s, history, terrain = _site()
    ring = [[40, 30], [70, 30], [70, 60], [40, 60]]
    line = [[30, 45], [90, 45]]
    first, _o = _more(history, terrain, "lineslope", pts=line, z0=2.0,
                      z1=2.0, berm=3.0)
    _more(history, terrain, "pit", pts=ring, benches=1, high=3.0)

    def level():
        return studies.Ground(terrain).heights([(55, 45)])[0]
    assert level() < -2
    assert history.execute(LastCommand(terrain, first))
    assert level() == pytest.approx(2.0, abs=0.1)
    history.undo()
    assert level() < -2


# ---- What the review found ----------------------------------------------------------

RING = [[10, 10], [50, 10], [50, 50], [10, 50]]
HOLE = [[20, 20], [20, 40], [40, 40], [40, 20]]


@pytest.mark.parametrize("ext", ["shp", "gpkg", "geojson", "kml"])
def test_the_hole_of_an_area_is_kept(tmp_path, ext):
    from formats import shapefile
    from tools.road import world
    scene, history, terrain = _site()
    datum, path = scene.georef, tmp_path / f"zone.{ext}"

    def geo(ring):
        return [datum.local_to_geodetic(world(terrain, *p, 0))[1::-1]
                for p in ring]
    if ext in ("shp", "gpkg"):
        rings = [[datum.local_to_utm(world(terrain, *p, 0))[:2] for p in r]
                 for r in (RING[::-1], HOLE[::-1])]
        if ext == "shp":
            shapefile.write(path, [shapefile.Shape(shapefile.AREA, rings, {
                "NAME": "Z"})], shapefile.utm_prj(23, False))
        else:
            geopackage.write(path, [("z", "POLYGON", [(shapely.Polygon(
                rings[0], [rings[1]]), {"NAME": "Z"})])], (32723, "u", "x"))
    elif ext == "geojson":
        path.write_text(json.dumps({"type": "Feature", "properties": {
            "NAME": "Z"}, "geometry": {"type": "Polygon", "coordinates": [
                [*geo(r), geo(r)[0]] for r in (RING, HOLE)]}}))
    else:
        def ring(tag, r):
            return (f"<{tag}><LinearRing><coordinates>" + " ".join(
                f"{x},{y},0" for x, y in [*geo(r), geo(r)[0]])
                + f"</coordinates></LinearRing></{tag}>")
        path.write_text("<kml><Placemark><name>Z</name><Polygon>" + ring(
            "outerBoundaryIs", RING) + ring("innerBoundaryIs", HOLE)
            + "</Polygon></Placemark></kml>")
    ((_name, found),) = maplayer.load(path)
    assert len(found) == 1
    mine = maplayer.in_terrain(scene, terrain, found)
    _g, out = _more(history, terrain, "maplayer", features=mine, tone="name")
    assert _n(out.tables[0].rows[0][2]) == pytest.approx(1200, abs=2)


def test_one_column_gives_the_colour_and_the_height():
    _s, history, terrain = _site()
    group, out = _more(history, terrain, "maplayer", tone="high",
                       tall="high", features=_squares(*(
                           (4 + 9 * k, 10, 8, {"high": 3 + k})
                           for k in range(12))))
    assert max(v.position.z() for v in group.mesh.vertices) \
        == pytest.approx(14, abs=0.01)
    assert out.tables[1].rows[0] == ["3"]


def test_a_number_is_a_number_in_the_filter_and_every_row_is_written():
    _s, history, terrain = _site()
    many = [{"kind": "points", "pts": [[5 + k % 100, 5 + k // 100]],
             "row": {"ZONE": float(k % 2), "ID": k}} for k in range(5200)]
    group, out = _more(history, terrain, "maplayer", features=many,
                       only="zone=1")
    assert out.facts[0][1] == "2600"
    from core.site_studies.commands import EditStudyCommand
    assert history.execute(EditStudyCommand(terrain, group, only=""))
    kind = studies.kind_of(group)
    assert len(kind.write_table(terrain, group).splitlines()) == 5201
    assert history.execute(EditStudyCommand(terrain, group, only="zone=9"))
    assert kind.write_table(terrain, group).strip() == ""


def test_the_lots_are_seen_as_they_are_now():
    from core import lots
    _s, history, terrain = _site()
    command = lots.AddBlockCommand(terrain, [[10, 10], [90, 10], [90, 40],
                                             [10, 40]])
    assert history.execute(command)
    group, out = _more(history, terrain, "strip", pts=[[5, 25], [100, 25]])
    before = len(out.tables[0].rows)
    (block,) = lots.blocks_of(terrain)
    key = lots.KEY
    block.ext = {**block.ext, key: {**block.ext[key], "lots": block.ext[key][
        "lots"][:1]}}
    now = studies.made(terrain, group).tables[0].rows
    assert before > 1 and len(now) == 1


def test_a_grid_with_no_system_is_not_taken_for_metres(tmp_path):
    scene, _h, _t = _site()
    path = tmp_path / "a.asc"
    rows = "\n".join(" ".join(str(100 + r + c) for c in range(4))
                     for r in range(4))
    path.write_text("ncols 4\nnrows 4\nxllcorner -46.6\nyllcorner -23.6\n"
                    "cellsize 0.0005\n" + rows)
    with pytest.raises(elevation.GridError, match="degrees"):
        elevation.terrain_command(scene, elevation.read(path), "a")


def test_importing_a_grid_is_undone_with_its_place(tmp_path):
    scene, history, terrain = _site()
    path = tmp_path / "g.tif"
    elevation.write(path, elevation.of_terrain(scene, terrain, 5.0))
    whole = path.read_bytes()
    scene.georef, before = None, len(scene.groups)
    assert history.execute(elevation.terrain_command(
        scene, elevation.read(path), "g"))
    assert scene.georef is not None and len(scene.groups) == before + 1
    history.undo()
    assert scene.georef is None and len(scene.groups) == before
    path.write_bytes(whole[:200])
    with pytest.raises((elevation.GridError, ValueError)):
        elevation.read(path)


def test_the_bands_of_a_grid_are_told_apart(tmp_path):
    import struct
    import zlib
    first, second = [100, 101, 102, 103], [7, 7, 9, 9]
    pixels = np.array([first, second], "<i2").T
    steps = np.diff(pixels, axis=0, prepend=np.zeros((1, 2), "<i2"))
    data = zlib.compress(steps.astype("<i2").tobytes() * 2)
    tags = [(256, 4, 4), (257, 4, 2), (258, 3, 16 | 16 << 16), (259, 3, 8),
            (262, 3, 1), (273, 4, 8), (277, 3, 2), (278, 4, 2),
            (279, 4, len(data)), (317, 3, 2), (339, 3, 2 | 2 << 16)]
    path = tmp_path / "two.tif"
    at = 8 + len(data) + len(data) % 2
    path.write_bytes(
        b"II*\0" + struct.pack("<I", at) + data + b"\0" * (len(data) % 2)
        + struct.pack("<H", len(tags)) + b"".join(struct.pack(
            "<HHII", tag, kind, 2 if tag in (258, 339) else 1, v)
            for tag, kind, v in tags) + b"\0" * 4)
    assert elevation.read(path).z[0].tolist() == first


def test_what_the_service_says_went_wrong_is_told():
    with pytest.raises(ValueError, match="timed out"):
        maplayer.answer('{"elements": [], "remark": "runtime error: Query '
                        'timed out"}')


def test_a_line_of_one_point_is_left_out(tmp_path):
    path = tmp_path / "bad.kml"
    path.write_text("<kml><Placemark><LineString><coordinates>-46.6,-23.6,0"
                    "</coordinates></LineString></Placemark></kml>")
    assert maplayer.load(path) == [("bad", [])]


def test_a_large_object_rests_on_its_first_touch():
    from PySide6.QtGui import QVector3D

    from core.group import Group
    from core.mesh import Mesh
    from core.site_settle import settling
    scene, history, terrain = _model(lambda x, y: x / 2, 120, 90, 6.0)
    mesh, n = Mesh(), 65
    for i in range(n - 1):
        for j in range(n - 1):
            z = 50 + i * 1e-3
            mesh.add_face([QVector3D(20 + i, 10 + j, z), QVector3D(
                21 + i, 10 + j, z), QVector3D(21 + i, 11 + j, z),
                QVector3D(20 + i, 11 + j, z)])
    slab = Group(mesh, "slab")
    scene.groups.append(slab)
    scene.select([slab])
    assert history.execute(settling(scene))
    from core.group import world_mesh
    on = studies.Ground(terrain)
    pts = [v.position.toTuple() for v in world_mesh(slab).vertices]
    gaps = [p[2] - z for p, z in zip(pts, on.heights(pts))]
    assert min(gaps) == pytest.approx(0, abs=1e-3)
