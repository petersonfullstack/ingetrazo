# SPDX-License-Identifier: GPL-3.0-or-later
"""What the Topography tab does at once with what is built in a terrain: one
:class:`QAction` for each, by its key."""
from __future__ import annotations

from PySide6.QtGui import QAction

from core import site_studies as studies
from core.i18n import tr

#: Its key → its words, what it does and whether it stays on.
ACTIONS = {
    "road_line": ("Road from Line", "A road along the selected edges, with "
                  "their bends.", False),
    "road_profile": ("Profile of the Road", "The ground along the road and "
                     "its levels, to drag against it.", False),
    "road_sections": ("Cross Sections", "The road cut across at every "
                      "stake, with its cut and its fill.", False),
    "road_sheets": ("Sheets of the Road…", "Its plan over its profile and "
                    "its cross sections, as a PDF to print.", False),
    "breakline": ("Breakline", "The terrain through the selected lines, at "
                  "their heights: the top and the foot of a bank, a ditch.",
                  False),
    "landxml_in": ("Import LandXML…", "The grounds and the roads of a file "
                   "of a surveyor or a road designer.", False),
    "points_in": ("Import Points from a List…", "Points measured, from a "
                  "text file: name, east, north, level and what they are.",
                  False),
    "book_in": ("Import a Field Book…", "The file of a total station: RW5, "
                "GSI, JobXML or a list of readings.", False),
    "levels_in": ("Import Levels from a DXF…", "The levels a survey drawing "
                  "has as texts, as points.", False),
    "cogo": ("Points by Calculation…", "A new point from others by angles, "
             "distances, a station of a road or parts of a line.", False),
    "gridded": ("Terrain by a Method…", "A terrain through the points of a "
                "survey by kriging, natural neighbours or another method.",
                False),
    "deeds": ("Descriptions of the Lots…", "The sides, bearings and area of "
              "each lot in words, as a deed asks.", False),
    "epanet_in": ("Import from EPANET…", "The water mains of a file of "
                  "EPANET, over the terrain.", False),
    "shape_in": ("Import Shapefile…", "The lines and the areas of a "
                 "shapefile, in their true place.", False),
    "map_out": ("Export to a Map…", "Roads, lots, platforms, networks, points "
                "and contour lines as KML, GeoJSON or shapefiles.", False),
    "settle": ("Rest on the Terrain", "The selected objects brought down, or "
               "up, until they touch the ground.", False),
    "landxml_out": ("Export LandXML…", "The terrains, as they are and as "
                    "built, and the roads, for other programs.", False),
    "lots_table": ("Table of Lots", "The number, the area and the sides of "
                   "each lot.", False),
    "earthwork": ("Cut and Fill", "How much earth each road and platform "
                  "takes away and brings.", False),
    "drive": ("Drive along the Road", "The view goes down the lane at the "
              "speed you say: Space stops, up and down change the speed, "
              "Esc leaves.", False),
    "weather_in": ("Weather File…", "A typical year of the town, hour by "
                   "hour (EPW), for the wind, the comfort and the energy of "
                   "the sun.", False),
    "map_in": ("Map with its Table…", "A shapefile, GeoPackage, GeoJSON or "
               "KML on the terrain, with its columns.", False),
    "around": ("Bring the Surroundings…", "The buildings, streets, water and "
               "green areas OpenStreetMap has over the terrain.", False),
    "grid_in": ("Import Elevation Grid…", "A terrain from a GeoTIFF, an ESRI "
                "ASCII grid or a USGS DEM.", False),
    "grid_out": ("Export Elevation Grid…", "The terrain with its works as a "
                 "GeoTIFF or an ESRI ASCII grid.", False),
    "cloud_ground": ("Ground of the Point Cloud…", "A terrain of the bare "
                     "ground of a scan, without its trees and houses.",
                     False),
    "ifc_out": ("Export the Site as IFC 4.3…", "The terrain, the roads with "
                "their alignments, the lots and the works, in their place on "
                "the Earth.", False),
    "earth_colours": ("Colours of Cut and Fill", "The terrain red where it "
                      "is cut and blue where it is filled.", True),
}


class SiteActions:
    def __init__(self, window) -> None:
        self._window = window
        self.actions = {}
        for key, (text, about, stays) in ACTIONS.items():
            action = QAction(tr(text), window)
            action.setStatusTip(tr(about))
            action.setCheckable(stays)
            action.triggered.connect(getattr(self, "_" + key))
            self.actions[key] = action
        for key, kind in studies.kinds().items():
            action = QAction(tr(kind.name) + "…", window)
            action.setStatusTip(tr(kind.about))
            action.triggered.connect(
                lambda _on=False, kind=kind: self._study(kind))
            self.actions["study_" + key] = action

    def _study(self, kind) -> None:
        """From what is selected, where it serves; else it is drawn."""
        from tools.study import at_once
        window = self._window
        if kind.key == "maplayer":
            self._map_in()
            return
        if kind.pick == "none":
            from views.survey_dialogs import terrain_for
            if terrain_for(window) is not None:
                at_once(window.viewport, kind)
            return
        if at_once(window.viewport, kind):
            return
        window._tools["study"].kind = kind
        window._activate_tool("study")

    def _road_line(self, _on=False) -> None:
        from tools.road import from_selection
        from_selection(self._window.viewport)

    def _road_profile(self, _on=False) -> None:
        self._window.show_road(None, 0)

    def _road_sections(self, _on=False) -> None:
        self._window.show_road(None, 1)

    def _breakline(self, _on=False) -> None:
        from core.breaklines import BreaklineCommand, chains
        from core.mesh import Edge
        from tools.road import the_terrain
        viewport = self._window.viewport
        scene = viewport.scene
        terrain = the_terrain(scene)
        edges = [e for e in scene.selection if isinstance(e, Edge)]
        if terrain is None or not edges:
            viewport.flash_status(tr(
                "Select the terrain too: there are several") if edges else tr(
                "Select first the lines the ground must pass through"), 6000)
            return
        into = (terrain.xform.inverted()[0] if terrain.xform is not None
                else None)

        def at(p):
            return (into.map(p) if into is not None else p).toTuple()
        command = BreaklineCommand(terrain, chains(
            [(at(e.a), at(e.b)) for e in edges]))
        if self._window.run_bim(command) and not command.result:
            viewport.flash_status(tr(
                "The selected edges are not over this ground."), 6000)

    def _landxml_in(self, _on=False) -> None:
        from PySide6.QtWidgets import QMessageBox

        from formats import landxml
        from views.filedialogs import file_dialogs
        window = self._window
        path, _kind = file_dialogs.getOpenFileName(
            window, tr("Import LandXML…"), "", "LandXML (*.xml *.landxml)")
        if not path:
            return
        try:
            got = landxml.bring(window.viewport.scene,
                                window.viewport.history, path)
        except landxml.LandXmlError as exc:
            QMessageBox.warning(window, "LandXML", str(exc))
            return
        window.viewport.notify_scene_changed()
        window._on_zoom_extents()
        window.viewport.flash_status("  ·  ".join([
            tr("{n} terrains and {m} roads", n=len(got["terrains"]),
               m=got["roads"]), *got["notes"][:3]]), 9000)

    def _shape_in(self, _on=False) -> None:
        self._window._on_import_georef(shapes=True)

    def _drive(self, _on=False) -> None:
        from tools.drive import drive
        drive(self._window)

    def _weather_in(self, _on=False) -> None:
        from views.site_dialogs import import_weather
        import_weather(self._window)

    def _map_in(self, _on=False) -> None:
        from views.site_dialogs import import_map
        import_map(self._window)

    def _around(self, _on=False) -> None:
        from views.site_dialogs import surroundings
        surroundings(self._window)

    def _grid_in(self, _on=False) -> None:
        from views.site_dialogs import import_grid
        import_grid(self._window)

    def _grid_out(self, _on=False) -> None:
        from views.site_dialogs import export_grid
        export_grid(self._window)

    def _cloud_ground(self, _on=False) -> None:
        from views.site_dialogs import cloud_terrain
        cloud_terrain(self._window)

    def _ifc_out(self, _on=False) -> None:
        from formats import ifc_site
        self._window._export("IFC", "ifc", "IFC 4.3 (*.ifc)",
                             lambda scene, path: ifc_site.save(scene, path))

    def _map_out(self, _on=False) -> None:
        from PySide6.QtWidgets import QMessageBox

        from formats import site_gis
        from views.filedialogs import file_dialogs
        window = self._window
        path, _kind = file_dialogs.getSaveFileName(
            window, tr("Export to a Map…"), "", "KML (*.kml);;GeoJSON "
            "(*.geojson);;GeoPackage (*.gpkg);;Shapefile (*.shp)")
        if not path:
            return
        try:
            count = site_gis.save(window.viewport.scene, path)
        except (site_gis.NoPlaceError, OSError) as exc:
            QMessageBox.warning(window, tr("Export to a Map…"), str(exc))
            return
        window.viewport.flash_status(tr("{n} things written", n=count), 6000)

    def _settle(self, _on=False) -> None:
        from core.site_settle import settling
        viewport = self._window.viewport
        command = settling(viewport.scene)
        if command is None:
            viewport.flash_status(tr("Select first the objects over a "
                                     "terrain"), 6000)
        else:
            viewport.history.execute(command)
            viewport.update()

    def _points_in(self, _on=False) -> None:
        from views.survey_dialogs import import_points
        import_points(self._window)

    def _book_in(self, _on=False) -> None:
        from views.survey_dialogs import import_book
        import_book(self._window)

    def _levels_in(self, _on=False) -> None:
        from views.survey_dialogs import import_levels
        import_levels(self._window)

    def _cogo(self, _on=False) -> None:
        from views.survey_dialogs import CogoDialog
        CogoDialog.ask(self._window)

    def _gridded(self, _on=False) -> None:
        from views.survey_dialogs import MethodDialog
        MethodDialog.ask(self._window)

    def _deeds(self, _on=False) -> None:
        from views.survey_dialogs import write_deeds
        write_deeds(self._window)

    def _epanet_in(self, _on=False) -> None:
        from core.site_studies.water import from_epanet
        from tools.road import the_terrain
        from tools.study import put
        from views.filedialogs import file_dialogs
        viewport = self._window.viewport
        terrain = the_terrain(viewport.scene)
        if terrain is None:
            viewport.flash_status(tr("There is no terrain yet"), 6000)
            return
        path, _kind = file_dialogs.getOpenFileName(
            self._window, tr("Import from EPANET…"), "", "EPANET (*.inp)")
        if not path:
            return
        with open(path, encoding="utf-8", errors="replace") as source:
            values, notes = from_epanet(source.read())
        if len(values["pts"]) < 2 or not values["links"]:
            viewport.flash_status(tr("There is no network in that file"),
                                  6000)
        elif put(viewport, terrain, "mains", **values) and notes:
            viewport.flash_status("  ·  ".join(map(str, notes[:3])), 9000)

    def _landxml_out(self, _on=False) -> None:
        from formats import landxml
        self._window._export("LandXML", "xml", "LandXML (*.xml)",
                             lambda scene, path: landxml.save(scene, path))

    def _lots_table(self, _on=False) -> None:
        self._window.show_road(None, 3)

    def _road_sheets(self, _on=False) -> None:
        from views.road_sheets_dialog import RoadSheetsDialog
        dock = self._window.road_dock
        dock.show_road(None, 0)
        if dock.road is None:
            self._window.viewport.flash_status(tr("There is no road yet"),
                                               5000)
            return
        RoadSheetsDialog(self._window, dock.terrain, dock.road).exec()

    def _earthwork(self, _on=False) -> None:
        self._window.show_road(None, 2)

    def _earth_colours(self, on: bool) -> None:
        self._window.set_earth_colours(on)
