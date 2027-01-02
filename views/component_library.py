# SPDX-License-Identifier: GPL-3.0-or-later
"""Components from files: one asked for, or those of the user's folders."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QLineEdit

from core.bim_link import BimCommand
from core.i18n import tr
from views.filedialogs import file_dialogs as filedialogs
from views.graphics_dialog import ListDialog

_FOLDERS = "bim/library"
#: What reads each kind of file.
READERS = {".ccomp": "component_load", ".skp": "skp_component_load",
           ".glb": "gltf_component_load", ".gltf": "gltf_component_load",
           ".step": "step_component_load", ".stp": "step_component_load"}


def folders() -> list[str]:
    known = QSettings().value(_FOLDERS, []) or []
    return [known] if isinstance(known, str) else list(known)


def load(path: str) -> BimCommand:
    """The component in the file at ``path``, loaded into the project."""
    command = READERS[Path(path).suffix.lower()]
    return BimCommand(lambda link, _scene: link.run(command, path=path))


def ask_file(window) -> None:
    """Load a component from a file and take the tool that places it."""
    path, _kind = filedialogs.getOpenFileName(
        window, tr("Load Component…"), "", "%s (%s)" % (
            tr("Components"), " ".join("*" + e for e in READERS)))
    if path and window.run_bim(load(path)):
        window._activate_tool("bim_component")


class LibraryDialog(ListDialog):
    empty = "lib-none"

    def __init__(self, window) -> None:
        self._search = ""
        super().__init__(window, window.viewport.scene.bim.word(
            "dlg-library"), (860, 560))

    def rows(self) -> list[dict]:
        places = [f for f in folders() if Path(f).is_dir()]
        if not places:
            return []
        found = self.link.write("component_library_list", folders=places,
                                search=self._search or None)
        return [{**c, "id": k, "name": c["component"]}
                for k, c in enumerate(found["components"])]

    def fill(self, box) -> None:
        def look(text) -> None:
            self._search = text
            self.refresh()
        find = QLineEdit(self._search)
        find.setPlaceholderText(self.word("lib-search"))
        find.setAccessibleName(self.word("lib-search"))
        find.returnPressed.connect(lambda: look(find.text().strip()))
        box.addWidget(self.row(find, self.button(
            self.word("lib-add-folder"), self._add)))
        if not folders():
            self.hint(box, self.word("lib-empty"))
        for folder in folders():
            box.addWidget(self.row(folder, None, self.small(
                "close", tr("Remove"), lambda f=folder: self._keep(
                    [x for x in folders() if x != f]))))
        super().fill(box)

    def _keep(self, places) -> None:
        QSettings().setValue(_FOLDERS, places)
        self.refresh()

    def _add(self) -> None:
        from PySide6.QtWidgets import QFileDialog
        place = QFileDialog.getExistingDirectory(
            self, self.word("lib-add-folder"))
        if place and place not in folders():
            self._keep([*folders(), place])

    def show_one(self, box, one: dict) -> None:
        self.field(box, "prop-name", self.row(one["name"], None))
        self.field(box, "lib-category", self.row(
            str(one.get("category") or one.get("kind") or "—"), None))
        self.field(box, "lib-types", self.row(", ".join(
            t if isinstance(t, str) else t["name"]
            for t in one["types"]) or "—", None))
        if one.get("description"):
            self.hint(box, one["description"])

        def bring() -> None:
            if self.do(load(one["path"])) is not None:
                self._window._activate_tool("bim_component")
        box.addWidget(self.row(self.button(self.word("lib-load"), bring),
                               None))
        box.addStretch(1)
