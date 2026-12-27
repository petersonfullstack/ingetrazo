# SPDX-License-Identifier: GPL-3.0-or-later
"""What the Topography tab brings from files and from the net: the weather,
maps with their tables, what is round the site, grids of heights and the
ground of a point cloud."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox,
                               QFormLayout, QLabel, QLineEdit, QMessageBox)

from core.i18n import tr
from views.filedialogs import file_dialogs
from views.road_plot import typed_number
from views.survey_dialogs import read_text, terrain_for


def asked(window, title: str, about: str, rows):
    """A small window of numbers and switches: ``rows`` is ``[(key, words,
    value)]``. ``{key: value}``, or None when it is dismissed."""
    ask = QDialog(window)
    ask.setWindowTitle(title)
    form, boxes = QFormLayout(ask), {}
    if about:
        said = QLabel(about)
        said.setWordWrap(True)
        said.setMinimumWidth(360)
        form.addRow(said)
    for key, words, value in rows:
        if isinstance(value, bool):
            boxes[key] = QCheckBox(words)
            boxes[key].setChecked(value)
            form.addRow(boxes[key])
        else:
            boxes[key] = QLineEdit(f"{value:g}")
            form.addRow(words, boxes[key])
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.accepted.connect(ask.accept)
    buttons.rejected.connect(ask.reject)
    form.addRow(buttons)
    while ask.exec() == QDialog.Accepted:
        got = {key: boxes[key].isChecked() if isinstance(value, bool)
               else typed_number(boxes[key].text())
               for key, _words, value in rows}
        wrong = [words for key, words, _v in rows if got[key] is None]
        if not wrong:
            return got
        QMessageBox.warning(window, title, tr("Type a number in “{field}”",
                                              field=wrong[0]))
    return None


def import_weather(window) -> None:
    from core import site_weather
    terrain = terrain_for(window)
    if terrain is None:
        return
    path, _kind = file_dialogs.getOpenFileName(
        window, tr("Weather File…"), "", "EPW (*.epw)")
    if not path:
        return
    try:
        weather = site_weather.read(read_text(path))
    except site_weather.WeatherError:
        QMessageBox.warning(window, tr("Weather File…").rstrip("…"), tr(
            "That file is not a year of weather (EPW)"))
        return
    window.viewport.history.execute(site_weather.WeatherCommand(terrain,
                                                                weather))
    window.viewport.flash_status(tr(
        "The weather of {town} is in the terrain", town=weather["name"]),
        6000)


# ---- Maps ------------------------------------------------------------------------

def _placed(window):
    """The terrain, with its place on the Earth known; or None, said why."""
    terrain = terrain_for(window)
    if terrain is not None and getattr(window.viewport.scene, "georef",
                                       None) is None:
        window.viewport.flash_status(tr(
            "Say first where the site is: Search a place…, in the "
            "Topography tab"), 7000)
        return None
    return terrain


def import_map(window) -> None:
    from georef import maplayer
    from tools.study import put
    terrain = _placed(window)
    if terrain is None:
        return
    path, _kind = file_dialogs.getOpenFileName(
        window, tr("Map with its Table…"), "",
        tr("Maps") + " (*.shp *.gpkg *.geojson *.json *.kml *.kmz *.gpx)")
    if not path:
        return
    try:
        layers = [(name, maplayer.in_terrain(window.viewport.scene, terrain,
                                             found))
                  for name, found in maplayer.load(path)]
    except maplayer.MapError:
        QMessageBox.warning(window, tr("Import failed"), tr(
            "The file does not say its coordinates, or they are neither "
            "degrees nor UTM"))
        return
    except Exception as exc:  # noqa: BLE001 — a file from anywhere
        QMessageBox.warning(window, tr("Import failed"), str(exc))
        return
    done = 0
    for name, mine in layers:
        if mine:
            done += put(window.viewport, terrain, "maplayer", features=mine,
                        what=name)
    if not done:
        window.viewport.flash_status(tr(
            "Nothing of that map is over the terrain"), 7000)


def surroundings(window) -> None:
    """What OpenStreetMap has over the terrain."""
    from georef import maplayer
    terrain = _placed(window)
    if terrain is None:
        return
    names = (("buildings", tr("Buildings")), ("streets", tr("Streets")),
             ("water", tr("Water")), ("green", tr("Green areas")),
             ("rails", tr("Railway lines")))
    wanted = asked(window, tr("Bring the Surroundings…").rstrip("…"), tr(
        "From OpenStreetMap, free and by volunteers. Only the corners of the "
        "terrain on the Earth are sent."), [(k, n, True) for k, n in names])
    if wanted is None:
        return
    viewport = window.viewport
    viewport.flash_status(tr("Asking OpenStreetMap…"), 60000)
    viewport.setCursor(Qt.BusyCursor)

    def done(got) -> None:
        viewport.unsetCursor()
        put_surroundings(window, terrain, {k: v for k, v in got.items()
                                           if wanted[k]})

    def failed(why) -> None:
        viewport.unsetCursor()
        viewport.flash_status(tr("OpenStreetMap did not answer: {why}",
                                 why=why), 9000)
    maplayer.ask(window, maplayer.box_of(viewport.scene, terrain), done,
                 failed)


def put_surroundings(window, terrain, got) -> int:
    from core.history import CompoundCommand
    from core.site_studies.commands import AddStudyCommand
    from georef import maplayer
    viewport, commands = window.viewport, []
    if terrain not in viewport.scene.groups:
        return 0
    looks = {"buildings": {"tall": "height"},
             "streets": {"broad": "width", "said": "name"},
             "water": {"wide": 2.0}, "green": {}, "rails": {"wide": 1.6}}
    for what, features in got.items():
        mine = maplayer.in_terrain(viewport.scene, terrain, features)
        if mine:
            commands.append(AddStudyCommand(
                terrain, "maplayer", features=mine, what=what,
                credit=maplayer.CREDIT, **looks[what]))
    if not commands or not viewport.history.execute(CompoundCommand(
            commands)):
        viewport.flash_status(tr("Nothing of that map is over the terrain"),
                              7000)
        return 0
    viewport.notify_scene_changed()
    viewport.flash_status(tr("{n} layers of the map are on the terrain",
                             n=len(commands)), 7000)
    return len(commands)


# ---- Heights ----------------------------------------------------------------------------

def import_grid(window) -> None:
    from georef import elevation
    path, _kind = file_dialogs.getOpenFileName(
        window, tr("Import Elevation Grid…"), "", tr("Elevation grids")
        + " (*.tif *.tiff *.asc *.dem)")
    if not path:
        return
    try:
        grid = elevation.read(path)
        command = elevation.terrain_command(
            window.viewport.scene, grid, Path(path).stem)
    except (ValueError, OSError) as exc:
        QMessageBox.warning(window, tr("Import failed"), tr(
            "The file is in degrees and does not say it: put its .prj beside "
            "it") if str(exc) == "degrees" else tr(
            "The file is in {system}: only degrees and UTM are read",
            system=str(exc)) if str(exc).startswith("EPSG") else tr(
            "That file is not a grid of heights: {why}", why=str(exc)))
        return
    window.viewport.history.execute(command)
    window.viewport.notify_scene_changed()
    window._on_zoom_extents()
    if grid.where is None:
        window.viewport.flash_status(tr(
            "The file does not say its coordinates: taken as metres, with no "
            "place on the Earth"), 9000)


def export_grid(window) -> None:
    from core.site_studies import Ground
    from georef import elevation
    terrain = terrain_for(window)
    if terrain is None:
        return
    x0, y0, x1, y1 = Ground(terrain).outline.bounds
    got = asked(window, tr("Export Elevation Grid…").rstrip("…"), "", [
        ("cell", tr("Size of the squares (m)"),
         max(round(max(x1 - x0, y1 - y0) / 400, 1), 0.1))])
    if got is None:
        return
    path, _kind = file_dialogs.getSaveFileName(
        window, tr("Export Elevation Grid…"), "",
        "GeoTIFF (*.tif);;ESRI ASCII (*.asc)")
    if not path:
        return
    try:
        grid = elevation.of_terrain(window.viewport.scene, terrain,
                                    max(got["cell"], 0.01))
        elevation.write(path, grid)
    except elevation.GridError:
        window.viewport.flash_status(tr("Too many squares: make them "
                                        "larger"), 6000)
        return
    window.viewport.flash_status(tr("{n} things written", n=grid.z.size),
                                 6000)


def cloud_terrain(window) -> None:
    """A terrain of the bare ground of the point clouds in sight."""
    from core import cloud_ground
    points = cloud_ground.points_of(window.viewport.scene)
    if len(points) < 10:
        window.viewport.flash_status(tr(
            "There is no point cloud held in the model: import one first"),
            7000)
        return
    size = float((points[:, :2].max(0) - points[:, :2].min(0)).max())
    got = asked(window, tr("Ground of the Point Cloud…").rstrip("…"), tr(
        "The lowest points, without trees, cars or houses."), [
        ("cell", tr("Size of the squares (m)"),
         max(round(size / 200, 1), 0.2)),
        ("building", tr("Widest building (m)"), 25.0),
        ("slope", tr("Steepest ground (%)"), 30.0)])
    if got is None:
        return
    cell = max(got["cell"], size / 300, 0.01)
    ground, count = cloud_ground.bare(points, cell, max(
        got["building"], 0.0), max(got["slope"], 0.0) / 100)
    command = cloud_ground.terrain_command(ground, tr("Terrain"))
    if command is None or not window.viewport.history.execute(command):
        window.viewport.flash_status(tr(
            "There are too few points for that method"), 6000)
        return
    window.viewport.notify_scene_changed()
    window.viewport.flash_status(tr(
        "{n} points of ground; {m} places had something over it",
        n=len(ground), m=count["objects"]), 8000)
