# SPDX-License-Identifier: GPL-3.0-or-later
"""The **project navigator**: every view, table and sheet of the project by
its kind, with how many there are — the tree ConstructCraft and Revit show.
A click opens one, the cross at the right of a kind makes another and
the right button renames, duplicates or deletes."""
from __future__ import annotations

from PySide6.QtCore import (QPointF, QRect, QRectF, QSettings, Qt, QTimer,
                            Signal)
from PySide6.QtGui import QAction, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout,
                               QInputDialog, QLineEdit, QMenu,
                               QStyledItemDelegate, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from core import project_views as V
from core import calc_sheets, sheet_views
from core.i18n import tr
from core.sheet_props import sheet_sections
from views import ribbon_icons, theme
from views.sheet_page import shelf_of

ROW = 22
#: The kinds that start closed.
CLOSED = ("Legend",)


class _Rows(QStyledItemDelegate):
    def sizeHint(self, option, _index):  # noqa: N802 — Qt override
        from PySide6.QtCore import QSize
        return QSize(option.rect.width(), ROW)


class NavigatorTree(QTreeWidget):
    KEY, ICON, COUNT, CAN_ADD = (Qt.UserRole + n for n in range(4))
    addAsked = Signal(object)
    #: Of these a sheet may be made.
    DRAGGED = ("view", "piece", "table", "three")

    def __init__(self) -> None:
        super().__init__()
        self._over = None
        self._on_add = False
        self.shown_key = None
        self.setFrameShape(QFrame.NoFrame)
        self.setHeaderHidden(True)
        self.setRootIsDecorated(False)
        self.setIndentation(0)
        self.setExpandsOnDoubleClick(False)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setItemDelegate(_Rows(self))
        self.setMouseTracking(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragOnly)

    def mimeData(self, items):  # noqa: N802 — Qt override
        """A view or a table goes to a sheet by its key."""
        from views.sheet_page import mime_of
        key = items[0].data(0, self.KEY) if items else None
        return mime_of(key) if key and key[0] in self.DRAGGED \
            else super().mimeData([])

    def _add_spot(self, item) -> QRect:
        row = self.visualItemRect(item)
        return QRect(self.viewport().width() - 28, row.y(), 24, row.height())

    def _hover(self, pos) -> None:
        item = self.itemAt(pos) if pos is not None else None
        on = (item is not None and bool(item.data(0, self.CAN_ADD))
              and self._add_spot(item).contains(pos))
        if item is not self._over or on != self._on_add:
            self._over, self._on_add = item, on
            self.viewport().setCursor(Qt.PointingHandCursor if on
                                      else Qt.ArrowCursor)
            self.viewport().update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 — Qt override
        self._hover(event.position().toPoint())
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 — Qt override
        self._hover(None)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802 — Qt override
        self._hover(event.position().toPoint())
        item = self._over
        if event.button() == Qt.LeftButton and item is not None:
            if self._on_add:
                self.addAsked.emit(item)
                return
            if item.parent() is None:
                item.setExpanded(not item.isExpanded())
        super().mousePressEvent(event)

    def drawRow(self, p, option, index) -> None:  # noqa: N802 — Qt override
        item = self.itemFromIndex(index)
        look = {k: QColor(v) for k, v in theme.tokens().items()
                if v.startswith("#")}
        row = QRectF(0, option.rect.y(), self.viewport().width(),
                     option.rect.height())
        head = item.parent() is None
        shown = not head and item.data(0, self.KEY) == self.shown_key
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        if shown or item is self._over:
            p.setPen(Qt.NoPen)
            p.setBrush(look["accent_soft" if shown else "hover"])
            p.drawRoundedRect(row.adjusted(4, 1, -4, -1), 5, 5)
        middle = row.center().y()
        ratio = self.devicePixelRatioF()

        def icon(name, x, side, color) -> None:
            p.drawPixmap(QRectF(x, middle - side / 2, side, side),
                         ribbon_icons.plain(name, side, color, ratio),
                         QRectF(0, 0, side * ratio, side * ratio))
        x = 25.0
        if head:
            icon("chevron-down" if item.isExpanded() else "chevron-right",
                 10, 10, look["faint"])
        else:
            p.setRenderHint(QPainter.Antialiasing, False)
            p.setPen(QPen(look["line_strong"], 1))
            last = item is item.parent().child(item.parent().childCount() - 1)
            p.drawLine(QPointF(32, row.top()),
                       QPointF(32, middle if last else row.bottom()))
            p.drawLine(QPointF(32, middle), QPointF(42, middle))
            p.setRenderHint(QPainter.Antialiasing, True)
            x = 45.0
        icon(item.data(0, self.ICON), x, 14,
             look["accent_ink" if shown else "muted"])
        x += 21
        font = QFont(self.font())
        font.setPixelSize(12)
        if head:
            font.setWeight(QFont.DemiBold)
        p.setFont(font)
        p.setPen(look["accent_ink" if shown else "text"])
        text = p.fontMetrics().elidedText(item.text(0), Qt.ElideRight,
                                          int(row.right() - 32 - x))
        p.drawText(QRectF(x, row.top(), row.right() - x, row.height()),
                   Qt.AlignLeft | Qt.AlignVCenter, text)
        if head:
            x += p.fontMetrics().horizontalAdvance(text) + 7
            font.setPixelSize(11)
            font.setWeight(QFont.Normal)
            p.setFont(font)
            p.setPen(look["faint"])
            p.drawText(QRectF(x, row.top(), 60, row.height()),
                       Qt.AlignLeft | Qt.AlignVCenter,
                       str(item.data(0, self.COUNT)))
            if item is self._over and item.data(0, self.CAN_ADD):
                spot = QRectF(self._add_spot(item))
                if self._on_add:
                    p.setPen(Qt.NoPen)
                    p.setBrush(look["pressed"])
                    p.drawRoundedRect(QRectF(spot.center().x() - 10,
                                             middle - 10, 20, 20), 5, 5)
                icon("plus", spot.center().x() - 6, 12, look["muted"])
        p.restore()


class Navigator(QWidget):
    """The tree, and over it a field that finds a view by its name."""

    def __init__(self, window) -> None:
        super().__init__()
        self._window = window
        self._rows = None
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Find a view"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _t: self._fill())
        row = QHBoxLayout()
        row.setContentsMargins(8, 6, 8, 4)
        row.addWidget(self.search)
        box.addLayout(row)
        self.tree = NavigatorTree()
        self.tree.itemClicked.connect(self._open)
        self.tree.itemActivated.connect(self._open)
        self.tree.currentItemChanged.connect(self._picked)
        self.tree.addAsked.connect(self._add)
        self.tree.itemExpanded.connect(lambda i: self._keep(i, True))
        self.tree.itemCollapsed.connect(lambda i: self._keep(i, False))
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        box.addWidget(self.tree, 1)
        self._busy = False
        # The engine lists the project's views: it comes up behind the
        # window, once there is one to see.
        self._wake = QTimer(self)
        self._wake.setInterval(100)
        self._wake.timeout.connect(self._engine_up)
        theme.style(self, """
QTreeWidget {{ background: {panel}; border: none; }}
QLineEdit {{ background: {canvas}; border: 1px solid {line_strong};
    border-radius: 5px; padding: 4px 8px; color: {text}; }}
QLineEdit:focus {{ border-color: {accent}; }}""")

    def showEvent(self, event) -> None:  # noqa: N802 — Qt override
        super().showEvent(event)
        self.on_scene_changed()

    def on_scene_changed(self) -> None:
        if not self.isVisible():
            return
        from core import bim_link
        link = bim_link.of(self._scene())
        if not link.awake:
            link.warm()
            self._wake.start()
        link.settle_levels(self._scene())
        self.refresh()

    def _engine_up(self) -> None:
        link = self._scene().bim
        if link is None:
            self._wake.stop()
        elif link.warmed():
            self._wake.stop()
            if link.asleep() is None:
                self.refresh()
                self._window.levels_dock.on_scene_changed()
                self._window.tray.properties_changed()

    # ---- showing --------------------------------------------------------------
    def _scene(self):
        return self._window.viewport.scene

    def refresh(self) -> None:
        """The views as the project has them now."""
        rows = self.branches()
        if rows:
            there = {v["key"] for kind in rows for v in kind["views"]}
            for vp in self._window.shown_viewports():
                if vp.drawing_view is not None and (
                        "view", vp.drawing_view) not in there:
                    vp.open_drawing(None)     # it is gone
        path = getattr(self._window, "_current_path", None)
        self._window.navigator_dock.head.about.setText(
            path.stem if path else tr("New project"))
        if rows != self._rows:
            self._rows = rows
            self._fill()
        self.sync_view()

    def branches(self) -> list[dict]:
        """What the project has, with its sheets, the drawings of its
        structure and its tables."""
        return V.with_sheets(V.tree(self._scene()), self._scene(),
                             shelf_of(self._scene()))

    def _fill(self) -> None:
        wanted = self.search.text().strip().casefold()
        settings = QSettings()
        current = self.tree.currentItem()
        kept = current.data(0, NavigatorTree.KEY) if current else None
        self._busy = True
        try:
            self.tree.clear()
            for kind in self._rows or ():
                views = [v for v in kind["views"]
                         if wanted in v["name"].casefold()]
                if wanted and not views:
                    continue
                top = QTreeWidgetItem(self.tree, [kind["name"]])
                top.setData(0, NavigatorTree.KEY, ("kind", kind["kind"]))
                top.setData(0, NavigatorTree.ICON, kind["icon"])
                top.setData(0, NavigatorTree.COUNT, len(views))
                top.setData(0, NavigatorTree.CAN_ADD, kind["add"])
                for view in views:
                    item = QTreeWidgetItem(top, [view["name"]])
                    item.setData(0, NavigatorTree.KEY, view["key"])
                    item.setData(0, NavigatorTree.ICON, kind["icon"])
                    item.setToolTip(0, tr("Click to open; the right button does more"))
                    if view["key"] == kept:
                        self.tree.setCurrentItem(item)
                open_now = str(settings.value(
                    f"ui/navigator/{kind['kind']}",
                    "0" if kind["kind"] in CLOSED else "1")) == "1"
                top.setExpanded(bool(wanted) or open_now)
        finally:
            self._busy = False

    def _keep(self, item, opened: bool) -> None:
        if not self._busy and not self.search.text():
            QSettings().setValue(
                f"ui/navigator/{item.data(0, NavigatorTree.KEY)[1]}",
                "1" if opened else "0")

    def sync_view(self) -> None:
        page = self._window.tray.page
        now = (("sheet", sheet_views.uid_of(page.sheet))
               if page.sheet is not None else page.piece if page.piece
               is not None else ("view", page.view)
               if page.view is not None else
               V.current(self._scene(), self._window._active_view()))
        if now != self.tree.shown_key:
            self.tree.shown_key = now
            if now is not None and now[0] == "sheet":
                self._bring(now)
            self.tree.viewport().update()

    def _bring(self, key) -> None:
        """The branch of a view opened, and the view in sight."""
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            for k in range(top.childCount()):
                if top.child(k).data(0, NavigatorTree.KEY) == key:
                    top.setExpanded(True)
                    self.tree.scrollToItem(top.child(k))
                    return

    def picked(self):
        """The view the user stands on in the tree, or None."""
        item = self.tree.currentItem()
        key = item.data(0, NavigatorTree.KEY) if item is not None else None
        return key if key and key[0] != "kind" else None

    # ---- doing ----------------------------------------------------------------
    def _picked(self, *_args) -> None:
        if not self._busy:
            self._window.tray.properties_changed()

    def _open(self, item, _column=0) -> None:
        key = item.data(0, NavigatorTree.KEY)
        if key[0] != "kind":
            self._window.open_project_view(key)

    def _add(self, item) -> None:
        kind = item.data(0, NavigatorTree.KEY)[1]
        if kind == "Sheet":
            self._window.new_sheet()
            return
        entries = V.new_entries(self._scene(), kind)
        if len(entries) == 1:
            self._make(entries[0][1])
            return
        menu = QMenu(self)
        for name, command in entries:
            menu.addAction(name).triggered.connect(
                lambda _on=False, c=command: self._make(c))
        spot = self.tree._add_spot(item)
        menu.exec(self.tree.viewport().mapToGlobal(spot.bottomLeft()))

    def _make(self, command) -> None:
        if isinstance(command, str):
            self._window._activate_tool(command)
        elif self._window.run_bim(command):
            item = command.result.get("view") if isinstance(
                command.result, dict) else None
            if item is not None:
                QTimer.singleShot(0, self, lambda: self._window
                                  .open_project_view(("view", item)))

    def _menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        key = item.data(0, NavigatorTree.KEY) if item is not None else None
        if not key or key[0] == "kind":
            return
        if key[0] == "sheet":
            self._sheet_menu(key[1], item, pos)
            return
        menu = QMenu(self)
        act = QAction(tr("Open"), menu)
        act.triggered.connect(lambda: self._open(item))
        menu.addAction(act)
        sheet = self._window.tray.page.sheet
        if sheet is not None and key[0] in NavigatorTree.DRAGGED:
            menu.addAction(tr("Put on the sheet")).triggered.connect(
                lambda: self._window.tray.page.desk.put(key))
        if key[0] == "view":
            menu.addSeparator()
            menu.addAction(tr("Rename…")).triggered.connect(
                lambda: self._rename(key[1], item.text(0)))
            menu.addAction(tr("Duplicate")).triggered.connect(
                lambda: self._make(V.duplicate(key[1])))
            menu.addAction(tr("Delete")).triggered.connect(
                lambda: self._window.run_bim(V.delete(key[1])))
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _sheet_menu(self, uid: str, item, pos) -> None:
        """A sheet opened, copied, renamed and taken away."""
        comps = self._scene().compositions
        comp = sheet_views.sheet_of(self._scene(), uid)
        composer = self._window._ensure_composer()
        k = next(i for i, c in enumerate(comps) if c is comp)

        def rename() -> None:
            text, ok = QInputDialog.getText(
                self, tr("Rename sheet"), tr("Name"), text=comp.name)
            row = next(r for s in sheet_sections(comp) for r in s.rows
                       if r.name == tr("Name"))
            if ok and text.strip() and text.strip() != comp.name:
                composer.history.execute(row.change(text.strip()))
                self.refresh()

        def duplicate() -> None:
            new, = composer.duplicate_sheets([comp]) or (None,)
            if new is not None:
                calc_sheets.as_another(self._scene(), new)
                self._window.open_project_view(("sheet", sheet_views.uid_of(
                    new)))
        menu = QMenu(self)
        for words, act in ((tr("Open"), lambda: self._open(item)),
                           (tr("Rename…"), rename),
                           (tr("Duplicate"), duplicate),
                           (tr("Delete"), lambda: (composer.delete_sheet(
                               k, self._window), self.refresh()))):
            menu.addAction(words).triggered.connect(act)
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _rename(self, view: int, name: str) -> None:
        text, ok = QInputDialog.getText(self, tr("Rename view"), tr("Name"),
                                        text=name)
        if ok and text.strip() and text.strip() != name:
            self._window.run_bim(V.rename(view, text.strip()))
