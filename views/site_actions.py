# SPDX-License-Identifier: GPL-3.0-or-later
"""What the Topography tab does at once with what is built in a terrain: one
:class:`QAction` for each, by its key."""
from __future__ import annotations

from PySide6.QtGui import QAction

from core.i18n import tr

#: Its key → its words, what it does and whether it stays on.
ACTIONS = {
    "road_line": ("Road from Line", "A road along the selected edges, with "
                  "their bends.", False),
    "road_profile": ("Profile of the Road", "The ground along the road and "
                     "its levels, to drag against it.", False),
    "road_sections": ("Cross Sections", "The road cut across at every "
                      "stake, with its cut and its fill.", False),
    "lots_table": ("Table of Lots", "The number, the area and the sides of "
                   "each lot.", False),
    "earthwork": ("Cut and Fill", "How much earth each road and platform "
                  "takes away and brings.", False),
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

    def _road_line(self, _on=False) -> None:
        from tools.road import from_selection
        from_selection(self._window.viewport)

    def _road_profile(self, _on=False) -> None:
        self._window.show_road(None, 0)

    def _road_sections(self, _on=False) -> None:
        self._window.show_road(None, 1)

    def _lots_table(self, _on=False) -> None:
        self._window.show_road(None, 3)

    def _earthwork(self, _on=False) -> None:
        self._window.show_road(None, 2)

    def _earth_colours(self, on: bool) -> None:
        self._window.set_earth_colours(on)
