# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Marco Sumari Tellez and IngeTrazo contributors.
"""The 2D QPainter overlay: snap indicator, guides, labels, dimensions and text."""
from __future__ import annotations

import math
from typing import Optional
from core.units import fmt_len as _fmt_len
from core.units import localized
from core.units import typed_value_text as _typed_value_text
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF, QVector3D
from core.i18n import tr
from core.snap import SnapResult
from views.viewport._support import (label_clear_of, EDIT_BOX_PAD_MIN_PX,
                                     EDIT_BOX_PAD_MAX_PX, EDIT_BOX_PAD_RATIO,
                                     shown_guides, _point_in_screen_hull)


class OverlayMixin:
    """The 2D QPainter overlay: snap indicator, guides, labels, dimensions and text."""

    def _draw_rubber_band_overlay(self, painter: QPainter) -> None:
        if self._overlay_rubber is None:
            return
        segments, color, width = self._overlay_rubber
        r, g, b = color[0], color[1], color[2]
        a = color[3] if len(color) > 3 else 1.0
        pen = QPen(QColor.fromRgbF(r, g, b, a), width)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        for p0, p1 in segments:
            q = self._segment_to_pixels(p0, p1)
            if q is not None:
                painter.drawLine(QPointF(*q[0]), QPointF(*q[1]))

    def _draw_guide_preview(self, painter: QPainter) -> None:
        """The guide the Tape or the Protractor is about to leave, dashed
        like the guides themselves, following the cursor (#89, @pacaeiro)."""
        tool = self.active_tool
        lines = (tool.guide_preview_lines()
                 if tool is not None
                 and hasattr(tool, "guide_preview_lines") else [])
        if not lines:
            return
        pen = QPen(QColor(70, 90, 120), 1.5, Qt.DashLine)
        pen.setDashPattern([10.0, 7.0])
        painter.setPen(pen)
        for p0, p1 in lines:
            q = self._segment_to_pixels(p0, p1)
            if q is not None:
                painter.drawLine(QPointF(*q[0]), QPointF(*q[1]))

    def _draw_camera_frame(self, painter: QPainter) -> None:
        """Camera Settings ▸ Frame: the picture's shape (16:9, 4:3…) as the
        largest such rectangle in the view, the bands outside it shaded and
        a thin line around it, so what a render or a sheet will take is
        seen while you frame it."""
        from core.camera import frame_rect
        rect = frame_rect(self.width(), self.height(),
                          getattr(self.camera, "frame_aspect", None))
        if rect is None:
            return
        x, y, w, h = rect
        W, H = float(self.width()), float(self.height())
        painter.save()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 110))
        if x > 0.5:
            painter.drawRect(QRectF(0.0, 0.0, x, H))
            painter.drawRect(QRectF(x + w, 0.0, W - x - w, H))
        if y > 0.5:
            painter.drawRect(QRectF(0.0, 0.0, W, y))
            painter.drawRect(QRectF(0.0, y + h, W, H - y - h))
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 200), 1.0))
        painter.drawRect(QRectF(x + 0.5, y + 0.5, w - 1.0, h - 1.0))
        painter.restore()

    def composition_rect(self) -> QRectF:
        """Where the composition guides go: inside the camera's frame when
        it has one, over the whole view otherwise."""
        from core.camera import frame_rect
        rect = frame_rect(self.width(), self.height(),
                          getattr(self.camera, "frame_aspect", None))
        if rect is None:
            return QRectF(0.0, 0.0, float(self.width()), float(self.height()))
        return QRectF(*rect)

    def _draw_composition_guide(self, painter: QPainter) -> None:
        """The camera's composition guide (rule of thirds, golden ratio…)
        over the picture. Only on screen: a render or an export never draws
        this overlay."""
        key = getattr(self.camera, "composition_guide", None)
        if key:
            from views.composition_guides import draw_guides
            draw_guides(painter, self.composition_rect(), key,
                        getattr(self.camera, "composition_turn", 0))

    def set_composition_guide(self, key) -> None:
        """Show the composition guide ``key`` over this view, or none
        (``None``). The last one shown is what :meth:`toggle_composition_guide`
        turns back on."""
        from views.composition_guides import read_guide
        key = read_guide(key)
        if key:
            self.last_composition_guide = key
        if key != self.camera.composition_guide:
            self.camera.composition_guide = key
            self.update()

    def set_composition_turn(self, turn) -> None:
        """Orient the golden triangle and spiral of this view: ``turn`` is
        0–7, its flips and 90° turn (see views/composition_guides.py)."""
        from views.composition_guides import read_turn
        turn = read_turn(turn)
        if turn != self.camera.composition_turn:
            self.camera.composition_turn = turn
            self.update()

    def flip_composition_guide(self, part: int, key=None) -> None:
        """«Flip horizontally», «Flip vertically» or «Rotate 90°» (``part``,
        one of FLIP_H, FLIP_V, TURN_90): the golden triangle or spiral
        ``key`` (the one shown when ``None``) on, with that part of its
        orientation changed. A part the guide does not have does nothing."""
        from views.composition_guides import turn_parts
        key = key or self.camera.composition_guide
        if part not in turn_parts(key):
            return
        self.set_composition_guide(key)
        self.set_composition_turn(self.camera.composition_turn ^ part)

    def toggle_composition_guide(self, on: bool | None = None) -> None:
        """The composition guide on (the last one chosen; the rule of thirds
        the first time) or off; ``None`` turns it the other way."""
        if on is None:
            on = not self.camera.composition_guide
        if on:
            from views.composition_guides import DEFAULT_GUIDES
            self.set_composition_guide(
                getattr(self, "last_composition_guide", None)
                or DEFAULT_GUIDES)
        else:
            self.set_composition_guide(None)

    # ---- 2D overlay (QPainter on top of OpenGL) -----------------------------
    def _draw_overlay(self) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)

        # Camera from Photo: the photo over the model, when it is set in
        # front (or the model is hidden); the frame and the tool's lines
        # still draw over it.
        draw_photo = getattr(self, "_draw_photo_in_front", None)
        if draw_photo is not None:
            draw_photo(painter)

        self._draw_drawing(painter)
        self._draw_failed(painter)

        # The camera's picture frame first: what lies outside it is
        # shaded, and everything below still draws over it.
        self._draw_camera_frame(painter)
        self._draw_composition_guide(painter)
        self._draw_levels(painter)

        # Rubber band for the "always on top" tools (Line/Rectangle/Move),
        # drawn here with a thick, reliable pen.
        self._draw_rubber_band_overlay(painter)
        self._draw_guide_preview(painter)
        self._draw_move_axes(painter)

        # The acquired circle centre (Center inference): a small
        # green dot at the centre of the last circle or arc the cursor
        # visited — shown only once the cursor comes NEAR it, not the whole
        # time you are on the face («solo debería aparecer cuando me ponga
        # cerca del medio del círculo», Marco, 2026-09-11).
        ref = self._valid_center_ref()
        snapped_on_it = (self.last_snap is not None
                         and self.last_snap.kind == "center")
        if ref is not None and self.active_tool is not None \
                and self.active_tool.uses_snap \
                and not snapped_on_it and self._last_mouse_pos is not None:
            pc = self._world_to_pixel(ref[0])
            near = pc is not None and self._center_hint_px(ref, pc) > 0.0 \
                and math.hypot(pc[0] - self._last_mouse_pos.x(),
                               pc[1] - self._last_mouse_pos.y()) \
                <= self._center_hint_px(ref, pc)
            if near:
                from core.snap import COLOR_ENDPOINT as _CE
                painter.setPen(QPen(QColor(255, 255, 255, 230), 3.0))
                painter.setBrush(QColor.fromRgbF(*_CE, 1.0))
                painter.drawEllipse(QPointF(*pc), 4.0, 4.0)
                painter.setPen(QPen(QColor.fromRgbF(*_CE, 1.0), 1.5))
                painter.drawEllipse(QPointF(*pc), 4.0, 4.0)
        # The centres of the selected faces, under the snap marker.
        self._draw_selected_face_centers(painter)
        # Snap indicator
        if (
            self.active_tool is not None
            and self.last_snap is not None
            and self.last_snap.kind != "none"
        ):
            self._draw_snap_indicator(painter, self.last_snap)

        # Push/Pull distance-inference marker (a green square on the corner/face
        # the extrusion is snapping level with).
        self._draw_inference_marker(painter)

        # Construction guides (Tape Measure) — fine dashed scaffolding lines.
        self._draw_guides(painter)

        # Borders of the reference images, so one lying flat is still findable.
        self._draw_image_outlines(painter)
        # The box of a selected point cloud, turned with it (#1920).
        cloud_outlines = getattr(self, "_draw_cloud_outlines", None)
        if cloud_outlines is not None:
            cloud_outlines(painter)

        # The Scale tool's grip box (yellow box with green grips).
        self._draw_scale_box(painter)
        self._draw_section_planes(painter)
        self._draw_section_box(painter)
        self._draw_section_box_chip(painter)
        self._draw_scale_bar(painter)
        self._draw_contour_heights(painter)
        self._draw_lots(painter)
        self._draw_study_names(painter)
        self._draw_height_legend(painter)
        self._draw_cut_arrows(painter)
        # Tool-owned overlay (the Flip planes; the future Axes gizmo): a tool
        # exposing ``draw_overlay(viewport, painter)`` paints after the
        # document annotations, before the edit-group frame.
        hook = getattr(self.active_tool, "draw_overlay", None)
        if callable(hook):
            hook(self, painter)
        # Extensions' overlays (``ExtensionApp.add_overlay``).
        self._draw_extension_overlays(painter)

        # Terrain-surface fills (draped / flat) under the georef paths — Track G.
        self._draw_geo_surfaces(painter)

        # Traced georef paths (roads / boundaries) — Track G.
        self._draw_geo_paths(painter)

        # Imported survey points (GPS / total station) — Track G.
        self._draw_geo_points(painter)

        # Profile→plan marker: the route point at the station hovered in the
        # profile panel (Track G).
        if self._route_marker is not None:
            q = self._world_to_pixel(self.drape(self._route_marker))
            if q is not None:
                painter.setBrush(QColor(243, 115, 41))
                painter.setPen(QPen(QColor(255, 255, 255), 1.5))
                painter.drawEllipse(QPointF(*q), 6, 6)
                painter.setBrush(Qt.NoBrush)

        curve_lines = getattr(self.active_tool, "curve_highlight_lines", None)
        if curve_lines is not None:
            painter.setPen(QPen(QColor("#2676df"), 2.5))
            for a, b in curve_lines():
                self._draw_occluded_segment(painter, a, b, samples=2)

        # Persistent dimension annotations
        self._draw_dimensions(painter)

        # Leader-text annotations
        self._draw_text_labels(painter)

        # Length measurement near rubber band
        self._draw_length_label(painter)

        # Labels in the top-left. Reference > explicit axis lock > soft inference.
        if self.reference_mode is not None:
            self._draw_reference_label(painter)
        elif self.axis_lock is not None:
            self._draw_axis_lock_label(painter)
        elif getattr(self.active_tool, "plane_lock", None) is not None:
            self._draw_plane_lock_label(painter)
        else:
            self._draw_inference_label(painter)

        # Linear-inference toggle state (Alt), shown while not on the default.
        if self.linear_inference_mode != "all":
            self._draw_linear_mode_label(painter)

        # Rubber-band selection box.
        self._draw_locked_group_selection(painter)
        self._draw_selection_box(painter)
        self._draw_zoom_box(painter)

        painter.end()

    def _draw_locked_group_selection(self, painter: QPainter) -> None:
        group = self.locked_group_selection
        if group is None or self._export_size is not None:
            return
        if group.billboard:
            quad = self._billboard_quad(group)
            if quad is None:
                return
            corners = quad[0]
            segments = ((0, 1), (1, 2), (2, 3), (3, 0))
        else:
            from core.group import oriented_box_corners
            corners = oriented_box_corners(*self._group_obb(group))
            segments = ((i, i | bit) for i in range(8) for bit in (1, 2, 4)
                        if i & bit == 0)
        points = [self._world_to_pixel(point) for point in corners]
        painter.save()
        painter.setPen(QPen(QColor("#e03030"), 2))
        for i, j in segments:
            if points[i] is not None and points[j] is not None:
                painter.drawLine(QPointF(*points[i]), QPointF(*points[j]))
        painter.restore()

    def _scale_bar(self):
        """``(metres, pixels, words)`` of the scale bar: a round length and
        its width on the screen — both None where the view has no one
        scale — and what a square of the grid measures. None: nothing."""
        from core import scale_bar as sb
        from core.grid import grid_of
        from core.units import model_unit
        if self._export_size is not None or self.width() < 260 \
                or getattr(self, "photo_view", None) is not None:
            return None
        unit, words = model_unit(), ""
        # Seen from the side the grid is a line: no squares to measure.
        if self._grid_showing() and abs(self.camera.forward().z()) > 0.02:
            grid = grid_of(self.scene)
            step, plan = self._grid_step(grid)
            small = sb.short_length(step, unit)
            words = tr("Square {size}", size=small)
            if plan and grid["major"] > 1:
                words = tr("Small square {small} · large {large}", small=small,
                           large=sb.short_length(step * grid["major"], unit))
        scale = self._flat_px_per_metre()
        if scale is None:
            return (None, None, words) if words else None
        length = sb.round_length(scale, unit)
        return length, length * scale, words

    def _draw_contour_heights(self, painter: QPainter) -> None:
        """The height of every stronger contour line, written on it."""
        if self._export_size is not None or self.plano_style is not None:
            return
        from core.scale_bar import short_length
        from core.units import model_unit
        runs = getattr(self, "contour_runs", list)()
        live = getattr(self, "_live_contours", None)
        # The tops first: where two would overlap, theirs is the one kept.
        spots = sorted((t for run in (*runs, *([live] if live else ()))
                        for t in run[2]), key=len, reverse=True)
        if not spots:
            return
        painter.save()
        font = QFont()
        font.setPointSize(8)
        painter.setFont(font)
        strong, taken = QFont(font), []
        strong.setPointSize(9)
        strong.setBold(True)
        for height, at, *top in spots:
            pixel = self._world_to_pixel(QVector3D(*at))
            if pixel is None:
                continue
            text = short_length(abs(height), model_unit()) if height else "0"
            text = ("−" if height < 0 else "") + text
            if top:
                text = ("▲ " if top[0] == "top" else "▼ ") + text
            painter.setFont(strong if top else font)
            box = QRectF(painter.fontMetrics().boundingRect(text))
            box.moveCenter(QPointF(*pixel))
            if any(box.intersects(other) for other in taken):
                continue
            taken.append(box.adjusted(-6, -3, 6, 3))
            painter.setPen(QColor(255, 255, 255, 215))
            for dx, dy in ((-1.4, 0), (1.4, 0), (0, -1.4), (0, 1.4)):
                painter.drawText(box.translated(dx, dy),
                                 Qt.AlignCenter | Qt.TextDontClip, text)
            painter.setPen(QColor(38, 30, 24) if top else QColor(92, 60, 38))
            painter.drawText(box, Qt.AlignCenter | Qt.TextDontClip, text)
        painter.restore()

    def _draw_height_legend(self, painter: QPainter) -> None:
        """While a terrain is coloured by height: what each colour stands
        for and how far apart the contour lines are, bottom right."""
        if self._export_size is not None or self.plano_style is not None:
            return
        # It is for working on the ground: with the ribbon, on its tab.
        ribbon = getattr(self.window(), "ribbon_mode", None)
        if ribbon is not None and ribbon.on and (
                ribbon.ribbon.current() != "topography"):
            return
        shown = [r[3] for r in (getattr(self, "_live_contours", None) or (),
                                *getattr(self, "contour_runs", list)())
                 if len(r) > 3 and r[3][0]]
        if not shown:
            return
        from core.scale_bar import short_length
        from core.terrain_contours import MAJOR
        from core.units import model_unit
        rows, there, step, *earth = shown[0]
        unit = model_unit()

        def said(metres):
            text = short_length(abs(metres), unit) if metres else "0"
            return ("−" if metres < 0 else "") + text
        lines = [(QColor.fromRgbF(*colour), f"{said(low)} – {said(high)}")
                 for low, high, colour in reversed(rows)]
        lines += [(QColor.fromRgbF(*colour), name)
                  for colour, name in there]
        curves = [] if earth else [(2.2, tr("Main contour every {size}",
                           size=short_length(step * MAJOR, unit))),
                  (1.0, tr("Contour every {size}",
                           size=short_length(step, unit)))]
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        font, head = QFont(), QFont()
        font.setPointSize(9)
        head.setPointSize(9)
        head.setWeight(QFont.DemiBold)
        painter.setFont(font)
        fm = painter.fontMetrics()
        tall = max(fm.height() + 5, 20)
        wide = 46 + max(fm.horizontalAdvance(t) for _c, t in lines + curves)
        title = (tr("Fill (+) and cut (−)") if earth
                 else tr("Heights of the terrain"))
        painter.setFont(head)
        wide = max(wide, 28 + painter.fontMetrics().horizontalAdvance(title))
        high = 40 + tall * (len(lines) + len(curves)) + 10
        if high > self.height() - 40 or wide > self.width() / 2:
            painter.restore()
            return
        card = QRectF(self.width() - wide - 26, self.height() - high - 14,
                      wide + 12, high)
        painter.setPen(QPen(QColor(20, 30, 45, 28), 1.0))
        painter.setBrush(QColor(255, 255, 255, 238))
        painter.drawRoundedRect(card, 10, 10)
        x, y = card.left() + 14, card.top() + 12
        painter.setPen(QColor(28, 36, 48))
        painter.drawText(QRectF(x, y, wide, tall),
                         Qt.AlignLeft | Qt.AlignVCenter, title)
        painter.setFont(font)
        y += tall + 4
        for colour, text in lines:
            painter.setPen(Qt.NoPen)
            painter.setBrush(colour)
            # One runs into the next, as on the ground.
            painter.drawRect(QRectF(x, y, 22, tall))
            painter.setPen(QColor(62, 72, 86))
            painter.drawText(QRectF(x + 32, y, wide, tall),
                             Qt.AlignLeft | Qt.AlignVCenter, text)
            y += tall
        y += 6
        for thick, text in curves:
            painter.setPen(QPen(QColor.fromRgbF(*self.CONTOUR_INK), thick))
            painter.drawLine(QPointF(x, y + tall / 2),
                             QPointF(x + 22, y + tall / 2))
            painter.setPen(QColor(62, 72, 86))
            painter.drawText(QRectF(x + 32, y, wide, tall),
                             Qt.AlignLeft | Qt.AlignVCenter, text)
            y += tall
        painter.restore()

    def _draw_lots(self, painter: QPainter) -> None:
        """The number and the area of each lot (core.lots) in its middle,
        while there is room for them, and those lit from their table."""
        blocks = [(g, c) for g in self.scene.groups
                  if g.children and self.scene.entity_visible(g)
                  for c in g.children if c.ext and c.ext.get("lots")
                  and not c.hidden]
        if not blocks:
            return
        from core import civil, lots, roads
        lit, names = getattr(self, "_lots_lit", None) or (None, ())
        kept = self.__dict__.setdefault("_lot_names", {})
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        strong, small = QFont(), QFont()
        strong.setPointSize(10)
        strong.setWeight(QFont.DemiBold)
        small.setPointSize(8)
        for terrain, block in blocks:
            key = id(block.ext), block.mesh._mut_serial
            if (kept.get(block.uid) or (None,))[0] != key:
                rows = [(lot, lots.measures(lot)) for lot in
                        lots.data(block)["lots"]]
                ground = roads.ground_key(terrain, works=True)
                high = civil.call("heights", key=ground,
                                  at=[m["middle"] for _l, m in rows])
                kept[block.uid] = key, [
                    (lot, m, z or 0.0) for (lot, m), z in zip(rows, high)]
            place = terrain.xform

            def pixel(x, y, z):
                p = QVector3D(x, y, z)
                return self._world_to_pixel(
                    place.map(p) if place is not None else p)
            for lot, m, z in kept[block.uid][1]:
                spot = pixel(*m["middle"], z)
                corners = [pixel(x, y, z) for x, y in lot["pts"]]
                if spot is None or None in corners:
                    continue
                if block is lit and lot["name"] in names:
                    painter.setPen(QPen(QColor(24, 95, 165), 2))
                    painter.setBrush(QColor(55, 138, 221, 70))
                    painter.drawPolygon(QPolygonF(
                        [QPointF(*c) for c in corners]))
                xs, ys = zip(*corners)
                if min(max(xs) - min(xs), max(ys) - min(ys)) < 22:
                    continue
                painter.setPen(QColor(28, 36, 48))
                painter.setFont(strong)
                painter.drawText(QRectF(spot[0] - 60, spot[1] - 16, 120, 16),
                                 Qt.AlignCenter, lot["name"])
                if max(xs) - min(xs) > 52:
                    painter.setFont(small)
                    painter.drawText(
                        QRectF(spot[0] - 60, spot[1], 120, 14),
                        Qt.AlignCenter, localized(f"{m['area']:.0f} m²"))
        painter.restore()

    def _draw_study_names(self, painter: QPainter) -> None:
        """What each point of the studies of a terrain is called
        (core.site_studies), where two do not fall on each other."""
        from core import site_studies as studies
        found = [(g, c) for g in self.scene.groups
                 if g.children and self.scene.entity_visible(g)
                 for c in g.children if c.ext and c.ext.get(studies.KEY)
                 and not c.hidden and studies.is_study(c)]
        if not found:
            return
        painter.save()
        font = QFont()
        font.setPointSize(8)
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        taken: list = []
        for terrain, group in found:
            for text, spot in studies.made(terrain, group).labels:
                p = QVector3D(*map(float, spot))
                at = self._world_to_pixel(
                    terrain.xform.map(p) if terrain.xform is not None else p)
                if at is None:
                    continue
                wide = painter.fontMetrics().horizontalAdvance(text) + 6
                box = QRectF(at[0] - wide / 2, at[1] - 20, wide, 14)
                if any(box.intersects(other) for other in taken):
                    continue
                taken.append(box)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(255, 255, 255, 200))
                painter.drawRoundedRect(box, 3, 3)
                painter.setPen(QColor(28, 36, 48))
                painter.drawText(box, Qt.AlignCenter, text)
        painter.restore()

    def _draw_scale_bar(self, painter: QPainter) -> None:
        """Bottom left, as on a map: the bar with its length, and the
        grid's squares under it."""
        got = self._scale_bar()
        if got is None:
            return
        from core.scale_bar import short_length
        from core.units import model_unit
        length, wide, words = got
        style = self._effective_style()
        dark = sum(style.background[:3]) < 1.5
        ink, halo = ((QColor(235, 238, 242), QColor(20, 24, 30, 170)) if dark
                     else (QColor(45, 52, 62), QColor(255, 255, 255, 210)))
        x = 16.0
        # Above the line that says the inferences are off (Alt).
        y = self.height() - (34.0 if self.linear_inference_mode in (
            "off", "parallel_perp") else 14.0)
        painter.save()
        font = QFont()
        font.setPointSize(9)
        painter.setFont(font)

        def write(at, text):
            painter.setPen(halo)
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                painter.drawText(QPointF(at.x() + dx, at.y() + dy), text)
            painter.setPen(ink)
            painter.drawText(at, text)

        if words:
            write(QPointF(x, y), words)
            y -= painter.fontMetrics().height() + 5.0
        if length is not None:
            painter.setBrush(Qt.NoBrush)
            bar = QPolygonF([QPointF(x, y - 6), QPointF(x, y),
                             QPointF(x + wide, y), QPointF(x + wide, y - 6)])
            for color, width in ((halo, 4.0), (ink, 1.8)):
                painter.setPen(QPen(color, width, Qt.SolidLine, Qt.FlatCap,
                                    Qt.MiterJoin))
                painter.drawPolyline(bar)
            write(QPointF(x + wide + 8.0, y + 1.0),
                  short_length(length, model_unit()))
        painter.restore()

    def _draw_linear_mode_label(self, painter: QPainter) -> None:
        # The mirror image of the bug above: these had the Spanish written
        # into the source, so an English UI showed Spanish.
        text = {
            "off": tr("Linear inferences: OFF (Alt)"),
            "parallel_perp": tr("Inferences: parallel / perpendicular only (Alt)"),
        }.get(self.linear_inference_mode)
        if not text:
            return
        font = QFont()
        font.setPointSize(9)
        painter.setFont(font)
        painter.setPen(QPen(QColor(210, 150, 40)))
        painter.drawText(QPointF(14, self.height() - 16), text)

    def _draw_selection_box(self, painter: QPainter) -> None:
        if not self._box_active or self._box_start is None or self._box_cur is None:
            return
        s, c = self._box_start, self._box_cur
        if math.hypot(c.x() - s.x(), c.y() - s.y()) < self.BOX_DRAG_THRESHOLD_PX:
            return
        rect = QRectF(
            min(s.x(), c.x()), min(s.y(), c.y()),
            abs(c.x() - s.x()), abs(c.y() - s.y()),
        )
        crossing = (c.x() - s.x()) < 0
        if crossing:
            # Crossing: dashed green, selects anything it touches.
            pen = QPen(QColor(40, 158, 92), 1.5, Qt.DashLine)
            fill = QColor(40, 158, 92, 28)
        else:
            # Window: solid blue, selects only fully enclosed.
            pen = QPen(QColor(51, 102, 199), 1.5, Qt.SolidLine)
            fill = QColor(51, 102, 199, 28)
        painter.setPen(pen)
        painter.setBrush(fill)
        painter.drawRect(rect)

    def _draw_zoom_box(self, painter: QPainter) -> None:
        if (not self._zoom_box_active or self._zoom_box_start is None
                or self._zoom_box_cur is None):
            return
        s, c = self._zoom_box_start, self._zoom_box_cur
        rect = QRectF(
            min(s.x(), c.x()), min(s.y(), c.y()),
            abs(c.x() - s.x()), abs(c.y() - s.y()),
        )
        painter.setPen(QPen(QColor(243, 115, 41), 1.5, Qt.DashLine))
        painter.setBrush(QColor(243, 115, 41, 26))
        painter.drawRect(rect)

    def _snap_context_suffix(self, context) -> str:
        """What the ScreenTip adds after the snap's own name: the geometry
        is inside a group / component, or — while one is open — outside the
        one being edited. Empty when there is nothing to say (the open
        context's own geometry, or the root)."""
        if context == "component":
            return " " + tr("in component")
        if context == "group":
            return " " + tr("in group")
        if context == "outside":
            # ``edit_group`` is already on its world copy (xform None) while
            # it is open: ask the shared definition, not is_instance().
            is_comp = (self.scene.edit_definition() is not None
                       if self.scene.edit_group is not None else None)
            word = ("outside the component" if is_comp
                    else "outside the group")
            return " " + tr(word)
        return ""

    def _draw_snap_indicator(self, painter: QPainter, snap: SnapResult) -> None:
        # Axis-lock and inference state is conveyed by the coloured rubber
        # band; no badge follows the cursor along the lock line. Only the
        # discrete point snaps get a marker.
        if snap.kind in ("axis_inference", "axis"):
            return
        pixel = self._world_to_pixel(snap.point)
        if pixel is None:
            return
        r, g, b = snap.color
        color = QColor.fromRgbF(r, g, b, 1.0)
        square_snap = snap.kind in (
            "endpoint", "origin", "component_origin", "on_edge", "on_axis",
            "on_line", "on_circle", "extension", "from_point", "aligned",
            "tangent", "intersection_edge", "intersection_face")
        # Dashed guide line (the extension inference shows the edge's dashed
        # continuation to the cursor).
        if snap.guide is not None:
            gp0 = self._world_to_pixel(snap.guide[0])
            gp1 = self._world_to_pixel(snap.guide[1])
            if gp0 is not None and gp1 is not None:
                # A snap can colour its guide differently from the marker (the
                # 'from point' guide is axis-coloured while the point is green).
                gc = snap.guide_color if snap.guide_color is not None else (r, g, b)
                dash = QPen(QColor.fromRgbF(gc[0], gc[1], gc[2], 0.9), 2.0, Qt.DashLine)
                painter.setPen(dash)
                vis = self._clip_pixel_line(gp0, gp1)
                if vis is not None:
                    painter.drawLine(QPointF(*vis[0]), QPointF(*vis[1]))
        for ga, gb_, gc in (snap.guides or []):
            gp0 = self._world_to_pixel(ga)
            gp1 = self._world_to_pixel(gb_)
            if gp0 is not None and gp1 is not None:
                painter.setPen(QPen(QColor.fromRgbF(gc[0], gc[1], gc[2], 0.9), 2.0, Qt.DashLine))
                vis = self._clip_pixel_line(gp0, gp1)
                if vis is not None:
                    painter.drawLine(QPointF(*vis[0]), QPointF(*vis[1]))
        # A white halo under the marker lifts it off busy geometry, then
        # the coloured marker on top — bigger and bolder than before so the
        # snap point reads at a glance (a common request: the dots were too
        # small to aim with).
        halo = QPen(QColor(255, 255, 255, 230), 4.5)
        mark = QPen(color, 2.6)
        painter.setBrush(QColor.fromRgbF(r, g, b, 0.30))
        px, py = pixel
        if snap.kind == "intersection":
            # X marker at the crossing (drawn line × projected guide).
            for pen in (halo, mark):
                painter.setPen(pen)
                painter.drawLine(QPointF(px - 8, py - 8), QPointF(px + 8, py + 8))
                painter.drawLine(QPointF(px - 8, py + 8), QPointF(px + 8, py - 8))
        elif snap.kind == "center":
            # The centre of a circle: a filled dot.
            painter.setPen(halo)
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(px, py), 6.5, 6.5)
            painter.setPen(mark)
            painter.setBrush(QColor.fromRgbF(r, g, b, 0.85))
            painter.drawEllipse(QPointF(px, py), 6.5, 6.5)
        elif square_snap:
            rect = QRectF(px - 7, py - 7, 14, 14)
            painter.setPen(halo)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(rect)
            painter.setPen(mark)
            painter.setBrush(QColor.fromRgbF(r, g, b, 0.30))
            painter.drawRect(rect)
        elif snap.kind in ("midpoint", "arc_midpoint", "quadrant"):
            # Cyan diamond.
            diamond = QPolygonF([
                QPointF(px, py - 9), QPointF(px + 9, py),
                QPointF(px, py + 9), QPointF(px - 9, py),
            ])
            painter.setPen(halo)
            painter.setBrush(Qt.NoBrush)
            painter.drawPolygon(diamond)
            painter.setPen(mark)
            painter.setBrush(QColor.fromRgbF(r, g, b, 0.30))
            painter.drawPolygon(diamond)
        elif snap.kind == "grid":
            # A crossing of the drawing grid (#780): a plus, the shape of
            # the two grid lines that meet there.
            for pen in (halo, mark):
                painter.setPen(pen)
                painter.drawLine(QPointF(px - 7, py), QPointF(px + 7, py))
                painter.drawLine(QPointF(px, py - 7), QPointF(px, py + 7))
        elif snap.kind == "on_face":
            painter.setPen(halo)
            painter.drawEllipse(QPointF(px, py), 5.5, 5.5)
            painter.setPen(mark)
            painter.drawEllipse(QPointF(px, py), 5.5, 5.5)
        elif snap.kind == "face_center":
            # A filled ring with a cross inside: the one point of the face,
            # not just somewhere on it. The size of the endpoint's square
            # (14 px), so every point marker reads the same.
            for pen in (halo, mark):
                painter.setPen(pen)
                painter.setBrush(Qt.NoBrush if pen is halo
                                 else QColor.fromRgbF(r, g, b, 0.30))
                painter.drawEllipse(QPointF(px, py), 7.0, 7.0)
                painter.drawLine(QPointF(px - 7, py), QPointF(px + 7, py))
                painter.drawLine(QPointF(px, py - 7), QPointF(px, py + 7))
        elif snap.kind == "close":
            painter.setPen(halo)
            painter.drawEllipse(QPointF(px, py), 9.0, 9.0)
            painter.setPen(mark)
            painter.drawEllipse(QPointF(px, py), 9.0, 9.0)
        elif snap.kind in ("reference", "through_point", "perp_face"):
            painter.setPen(halo)
            painter.drawEllipse(QPointF(px, py), 6.5, 6.5)
            painter.setPen(mark)
            painter.drawEllipse(QPointF(px, py), 6.5, 6.5)

        # Tooltip text next to the marker ("On Edge", etc.).
        label = self._SNAP_LABELS.get(snap.kind)
        if snap.kind == "aligned" and snap.axis == "z":
            label = "Level with point"
        if label:
            label = tr(label)
        if getattr(snap, "label", None):
            label = snap.label               # an extension's own words
        if label:
            label += self._snap_context_suffix(getattr(snap, "context", None))
            font = QFont()
            font.setPointSize(9)
            painter.setFont(font)
            painter.setPen(QPen(QColor(255, 255, 255, 220)))
            painter.drawText(QPointF(px + 11, py + 17), label)
            painter.setPen(QPen(color))
            painter.drawText(QPointF(px + 10, py + 16), label)

    def _edit_group_box_corners(self):
        """The eight corners of the dashed box around the group being edited
        — the visual cue that you are INSIDE it (the classic dashed
        box) — or None. Drawn in the GL pass, depth-tested."""
        group = self.scene.edit_group
        if group is None:
            return None
        if (not group.mesh.vertices and not getattr(group, "children", None)
                and not getattr(group, "images", None)):
            return None     # nothing to wrap
        # A CONTAINER's own mesh is usually empty — its geometry is in its
        # children — so testing that mesh alone left you inside a group with
        # no box at all, the one cue that tells you where you are.
        # In the group's OWN axes, like the selection cue: on a rotated
        # object a world-aligned box reads as skewed and wraps mostly air.
        from core.group import oriented_box_corners
        frame, lo, hi = self._group_obb(group)
        tight = oriented_box_corners(frame, lo, hi)

        # Size the gutter in screen pixels. This keeps the dotted cue clearly
        # separate from a cuboid's solid edges at every useful zoom level,
        # without making the box of a long object needlessly large.
        projected = [p for p in (self._world_to_pixel(c) for c in tight)
                     if p is not None]
        extent_px = 0.0
        if projected:
            xs, ys = zip(*projected)
            extent_px = max(max(xs) - min(xs), max(ys) - min(ys))
        pad_px = min(EDIT_BOX_PAD_MAX_PX,
                     max(EDIT_BOX_PAD_MIN_PX,
                         extent_px * EDIT_BOX_PAD_RATIO))

        centre = sum(tight[1:], QVector3D(tight[0])) / len(tight)
        span = float(self.camera.distance)
        if self.camera.perspective:
            depth = QVector3D.dotProduct(
                centre - self.camera.eye(), self.camera.forward())
            if math.isfinite(depth) and depth > 1e-9:
                span = depth
        world_per_px = (2.0 * max(span, 1e-9)
                        * math.tan(math.radians(self.camera.fov_deg) / 2.0)
                        / max(self.height(), 1))
        pad = pad_px * world_per_px
        padded_lo = tuple(float(v) - pad for v in lo)
        padded_hi = tuple(float(v) + pad for v in hi)
        return oriented_box_corners(frame, padded_lo, padded_hi)

    def edit_group_box_contains_pixel(self, x: float, y: float) -> bool:
        """Whether ``(x, y)`` lies inside the visible dotted edit box.

        This is the click boundary for stepping out of a group/component.
        Geometry need not fill its box: clicking the deliberate empty margin,
        or a hole in an irregular object, keeps the current edit context.
        """
        corners = self._edit_group_box_corners()
        if corners is None:
            return False
        projected = [p for p in (self._world_to_pixel(c) for c in corners)
                     if p is not None]
        return _point_in_screen_hull(x, y, projected)

    def _draw_scale_box(self, painter: QPainter) -> None:
        """The scaling box: yellow edges, green grips, the grabbed grip
        and its anchor in red. Drawn from whatever the active tool reports via
        ``scale_box_state()`` (duck-typed, so this file needs no tool import);
        while an operation is live the box rides the same matrix the geometry
        is being scaled by."""
        tool = self.active_tool
        state_fn = getattr(tool, "scale_box_state", None)
        if state_fn is None:
            return
        state = state_fn()
        if state is None:
            return
        box_pen = QPen(QColor(214, 174, 0), 1)          # grip-box yellow
        painter.setPen(box_pen)
        for a, b in state["segments"]:
            seg = self._clip_segment_front(a, b)
            if seg is None:
                continue
            pa = self._world_to_pixel(seg[0])
            pb = self._world_to_pixel(seg[1])
            if pa is not None and pb is not None:
                painter.drawLine(QPointF(*pa), QPointF(*pb))
        green = QColor(60, 160, 60)
        red = QColor(220, 40, 40)
        # Far grips first, so a grip at the front of the box is drawn over
        # the one behind it rather than under it (#833).
        eye = self.camera.eye()
        fwd = self.camera.target - eye
        grips = sorted(state["grips"], key=lambda g: -QVector3D.dotProduct(
            g[0] - eye, fwd))
        for pos, role in grips:
            px = self._world_to_pixel(pos)
            if px is None:
                continue
            half = 5.0 if role in ("hover", "active", "anchor") else 4.0
            color = green if role == "idle" else red
            painter.fillRect(QRectF(px[0] - half, px[1] - half,
                                    half * 2, half * 2), color)
            painter.setPen(QPen(QColor(30, 30, 30), 1))
            painter.drawRect(QRectF(px[0] - half, px[1] - half,
                                    half * 2, half * 2))
        painter.setPen(box_pen)

    def _clip_pixel_line(
        self, p0: tuple[float, float], p1: tuple[float, float],
        margin: float = 64.0,
    ) -> Optional[tuple[tuple[float, float], tuple[float, float]]]:
        """Liang-Barsky clip of a 2D pixel segment to the widget rect (plus a
        margin). Overlay guides are only clipped in 3D to the part in front of
        the camera (``_clip_segment_front``), so their on-screen endpoints land
        MILLIONS of pixels from origin. Qt's dash stroker runs in fixed point
        and collapses a dashed pen into a solid line at that scale (measured:
        a guide of 400 k px still dashes, 4 M px comes out solid). Trimming to
        the visible area first keeps the dashes — and spares the rasteriser
        hundreds of thousands of dash repeats. Returns the clipped endpoints,
        or ``None`` when the segment misses the widget entirely."""
        x0, y0 = p0
        x1, y1 = p1
        dx, dy = x1 - x0, y1 - y0
        xmin, ymin = -margin, -margin
        xmax, ymax = self.width() + margin, self.height() + margin
        t0, t1 = 0.0, 1.0
        for p, q in ((-dx, x0 - xmin), (dx, xmax - x0),
                     (-dy, y0 - ymin), (dy, ymax - y0)):
            if p == 0.0:
                if q < 0.0:
                    return None
                continue
            r = q / p
            if p < 0.0:
                if r > t1:
                    return None
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return None
                if r < t1:
                    t1 = r
        return ((x0 + t0 * dx, y0 + t0 * dy),
                (x0 + t1 * dx, y0 + t1 * dy))

    def _draw_guides(self, painter: QPainter) -> None:
        """The small crosses of guide POINTS, the usual scaffolding.

        Guide LINES are not here any more: they are drawn in the GL pass so
        the depth buffer hides them behind geometry (issue #23). A cross is
        a screen-space mark a few pixels wide, not a line through the
        model, so it stays in the overlay where its size is in pixels."""
        guides = shown_guides(self.scene)
        if not guides:
            return
        pen = QPen(QColor.fromRgbF(*self._modeling_color("guides")), 1, Qt.DashLine)
        pen.setDashPattern([14.0, 10.0])
        sel_pen = QPen(QColor.fromRgbF(*self._modeling_color("selected")), 2, Qt.DashLine)
        sel_pen.setDashPattern([14.0, 10.0])
        selection = self.scene.selection
        for g in guides:
            if g.is_line or getattr(g, "is_circle", False):
                continue
            painter.setPen(sel_pen if g in selection else pen)
            q = self._world_to_pixel(g.point)
            if q is not None:
                painter.drawLine(QPointF(q[0] - 5, q[1]), QPointF(q[0] + 5, q[1]))
                painter.drawLine(QPointF(q[0], q[1] - 5), QPointF(q[0], q[1] + 5))

    @staticmethod
    def _text_block_x(p_pos, p_anchor, block_w: float) -> float:
        """Left edge of a leader-text block whose leader ends at ``p_pos``.

        The block sits on the side of the leader end AWAY from the anchor
        (the usual convention): to the right when the anchor is left of the label, to the
        LEFT when the leader arrives from the right — otherwise the leader
        runs straight through the words (Marco's "Pileta de piedra basalto"
        label, 2026-09-02). Shared by the paint pass and the text pick so
        the hit box is the drawn box."""
        if p_anchor is not None and p_pos[0] < p_anchor[0]:
            return p_pos[0] - 6 - block_w
        return p_pos[0] + 6

    def _draw_text_labels(self, painter: QPainter) -> None:
        """Draw every leader-text annotation: a leader line from the anchor
        (hidden where geometry occludes it, like dimensions) up to the label,
        an anchor dot, and the multi-line text with a white halo."""
        labels = getattr(self.scene, "text_labels", None)
        if not labels:
            return
        style = getattr(self.scene, "dimension_style", {})
        col = style.get("color", [45, 55, 75])
        default_ink = QColor(col[0], col[1], col[2])
        sel_ink = QColor(243, 115, 41)
        selection = self.scene.selection
        font = QFont()
        font.setPointSize(int(style.get("font_size", 9)))
        font.setBold(True)
        painter.setFont(font)
        fm = painter.fontMetrics()
        for lab in labels:
            if not self.scene.entity_visible(lab):      # hidden layer
                continue
            ink = (sel_ink if (lab in selection or lab is self._hover_entity)
                   else default_ink)
            pos = lab.position()
            p_anchor = self._world_to_pixel(lab.anchor)
            p_pos = self._world_to_pixel(pos)
            if p_pos is None:
                continue
            painter.setPen(QPen(ink, 1.2))
            self._draw_occluded_segment(painter, lab.anchor, pos)   # leader
            if p_anchor is not None and not self._occluded_on_screen(lab.anchor):
                painter.setBrush(ink)
                painter.drawEllipse(QPointF(*p_anchor), 2.5, 2.5)
                painter.setBrush(Qt.NoBrush)
            lines = lab.text.splitlines() or [""]
            x = self._text_block_x(
                p_pos, p_anchor, max(fm.horizontalAdvance(ln) for ln in lines))
            for i, line in enumerate(lines):
                y = p_pos[1] - 4 + i * fm.height()
                painter.setPen(QPen(QColor(255, 255, 255, 230)))
                painter.drawText(QPointF(x + 1, y + 1), line)
                painter.setPen(QPen(ink))
                painter.drawText(QPointF(x, y), line)

    def _draw_dimensions(self, painter: QPainter) -> None:
        """Draw every committed static dimension: extension lines from the
        measured endpoints out to the dimension line, the dimension line with
        end ticks, and the value label at its midpoint."""
        dims = getattr(self.scene, "dimensions", None)
        if not dims:
            return
        style = getattr(self.scene, "dimension_style", {})
        col = style.get("color", [45, 55, 75])
        default_ink = QColor(col[0], col[1], col[2])
        sel_ink = QColor(243, 115, 41)  # selection orange
        selection = self.scene.selection
        font = QFont()
        font.setPointSize(int(style.get("font_size", 9)))
        font.setBold(True)
        # A groups preview (Move/Rotate) moves no geometry until the commit:
        # the dimensions held by the movers' vertices are drawn where the
        # commit will put them, or they lagged behind the whole drag (#621).
        riders = getattr(self, "_preview_groups", None)
        carry = self._groups_preview_transform() if riders else None
        for dim in dims:
            if not self.scene.entity_visible(dim):      # hidden layer
                continue
            ink = (sel_ink if (dim in selection or dim is self._hover_entity)
                   else default_ink)
            if riders:
                ends = dim.ends_riding(riders)
                if ends:
                    dim = dim.carried(carry, ends)
            if getattr(dim, "arc_points", None) is not None:
                self._draw_angle_dimension(painter, dim, ink, style, font)
                continue
            ap, bp = dim.line_points()
            pap = self._world_to_pixel(ap)
            pbp = self._world_to_pixel(bp)
            if pap is None or pbp is None:
                continue
            # Lines are hidden where solid geometry sits in front of them, so a
            # dimension reads as part of the model instead of floating over it.
            # Each 3D segment is sampled and only its visible runs are drawn.
            painter.setPen(QPen(ink, 1.0))
            for start, end in dim.extension_segments(ap, bp):
                self._draw_occluded_segment(painter, start, end)
            painter.setPen(QPen(ink, 1.5))
            self._draw_occluded_segment(painter, ap, bp)         # dimension line
            # The ends, in screen space, drawn only where the end point
            # itself is visible: filled arrows pointing outward (the
            # document's default), oblique ticks, or nothing.
            dx, dy = pbp[0] - pap[0], pbp[1] - pap[1]
            ln = math.hypot(dx, dy)
            ends = style.get("ends", "arrow") or "arrow"
            if ln > 1e-6 and ends != "none":
                ux, uy = dx / ln, dy / ln
                tips = ((pap, ap, 1.0), (pbp, bp, -1.0))
                if getattr(dim, "kind", None) == "radius":
                    tips = tips[1:]
                for (cx, cy), w, sign in tips:
                    if self._occluded_on_screen(w):
                        continue
                    if ends == "tick":
                        # 45° to the line, «/» on a horizontal one, as on
                        # the sheet (composer.oblique_tick_angle); it was
                        # square to the line, not oblique (#741)
                        k = 4.0 * math.sqrt(0.5)
                        ox, oy = (ux + uy) * k, (uy - ux) * k
                        painter.drawLine(QPointF(cx - ox, cy - oy),
                                         QPointF(cx + ox, cy + oy))
                    else:
                        # tip at the end, wings trailing INTO the line
                        # (inside arrows: they point at the extension lines)
                        L, half = 10.0, 2.2
                        bx, by = cx + sign * ux * L, cy + sign * uy * L
                        painter.save()
                        painter.setBrush(ink)
                        painter.setPen(Qt.NoPen)
                        painter.drawPolygon(QPolygonF([
                            QPointF(cx, cy),
                            QPointF(bx - uy * half, by + ux * half),
                            QPointF(bx + uy * half, by - ux * half)]))
                        painter.restore()
            # The label follows the dimension unless its anchor is occluded.
            mid_world = dim.label_point()
            mid = self._world_to_pixel(mid_world)
            if mid is not None and not self._occluded_on_screen(mid_world):
                text = dim.display_text(
                    self._format_dim_value(dim.value(), style))
                painter.setFont(font)
                x = mid[0] + 4
                if dim.kind is not None:
                    width = painter.fontMetrics().horizontalAdvance(text)
                    if dim.label_outside:
                        side = -1 if dx < 0 else 1
                        landing = mid[0] + 12 * side
                        painter.setPen(QPen(ink, 1.0))
                        painter.drawLine(QPointF(*mid), QPointF(landing, mid[1]))
                        x = landing + 4 if side > 0 else landing - width - 4
                    else:
                        x = mid[0] - width / 2
                painter.setPen(QPen(QColor(255, 255, 255, 230)))
                painter.drawText(QPointF(x + 1, mid[1] - 4), text)
                painter.setPen(QPen(ink))
                painter.drawText(QPointF(x, mid[1] - 5), text)

    def _draw_angle_dimension(self, painter: QPainter, dim, ink: QColor,
                              style: dict, font: QFont) -> None:
        """An angular dimension: the extension lines out to the arc, the
        arc, its ends (the style's arrows along the arc, ticks or none)
        and the value at the arc's middle — hidden behind the model like
        a linear one's."""
        pts = dim.arc_points()
        if len(pts) < 2:
            return
        painter.setPen(QPen(ink, 1.0))
        for p, q in dim.extension_lines():
            self._draw_occluded_segment(painter, p, q)
        painter.setPen(QPen(ink, 1.5))
        for p, q in zip(pts, pts[1:]):
            self._draw_occluded_segment(painter, p, q, samples=2)
        ends = style.get("ends", "arrow") or "arrow"
        if ends != "none":
            # Each end points along the arc's tangent there, away from the
            # middle: the arrow's tip ON the arm, its wings inside the arc.
            for tip, inner in ((pts[0], pts[1]), (pts[-1], pts[-2])):
                if self._occluded_on_screen(tip):
                    continue
                pt, pi = self._world_to_pixel(tip), self._world_to_pixel(inner)
                if pt is None or pi is None:
                    continue
                dx, dy = pt[0] - pi[0], pt[1] - pi[1]
                ln = math.hypot(dx, dy)
                if ln < 1e-6:
                    continue
                ux, uy = dx / ln, dy / ln
                cx, cy = pt
                if ends == "tick":
                    k = 4.0 * math.sqrt(0.5)
                    ox, oy = (ux + uy) * k, (uy - ux) * k
                    painter.drawLine(QPointF(cx - ox, cy - oy),
                                     QPointF(cx + ox, cy + oy))
                    continue
                L, half = 10.0, 2.2
                bx, by = cx - ux * L, cy - uy * L
                painter.save()
                painter.setBrush(ink)
                painter.setPen(Qt.NoPen)
                painter.drawPolygon(QPolygonF([
                    QPointF(cx, cy),
                    QPointF(bx - uy * half, by + ux * half),
                    QPointF(bx + uy * half, by - ux * half)]))
                painter.restore()
        mid_world = dim.label_point()
        mid = self._world_to_pixel(mid_world)
        if mid is not None and not self._occluded_on_screen(mid_world):
            text = dim.display_text(dim.formatted_value(style))
            painter.setFont(font)
            painter.setPen(QPen(QColor(255, 255, 255, 230)))
            painter.drawText(QPointF(mid[0] + 5, mid[1] - 4), text)
            painter.setPen(QPen(ink))
            painter.drawText(QPointF(mid[0] + 4, mid[1] - 5), text)

    @staticmethod
    def _format_dim_value(metres: float, style: dict) -> str:
        """Format a length (metres) per the dimension style: unit + precision
        (see :mod:`core.units` — metric, decimal or fractional imperial),
        with or without the unit symbol (#374)."""
        from core.units import format_length
        return format_length(metres, style.get("units", "m"),
                             int(style.get("decimals", 2)),
                             bool(style.get("show_unit", True)))

    #: Screen pixels between the occlusion samples of a long annotation
    #: line (``_draw_occluded_segment``), and the most samples it takes.
    _OCCLUSION_STEP_PX = 12.0
    _OCCLUSION_MAX_SAMPLES = 128
    #: Where a line goes behind something, its sample step is cut in this
    #: many parts this many times: 1/64 of a step, under a pixel.
    _OCCLUSION_SPLIT = 8
    _OCCLUSION_ROUNDS = 2

    def _draw_occluded_segment(self, painter: QPainter, p3a: QVector3D,
                               p3b: QVector3D, samples: int = 16) -> None:
        """Draw the 3D segment ``p3a``–``p3b`` in screen space, skipping the
        parts hidden behind solid geometry (CPU occlusion sample).

        The line is sampled about every ``_OCCLUSION_STEP_PX`` on screen (at
        least ``samples`` steps), and where one sample is seen and the next
        is not, the point where it goes behind is pinned by halving the
        step — the line stops AT the silhouette. Drawing only the steps
        whose both ends were seen cut it back a whole sixteenth at a time,
        and the cut jumped from step to step as the view turned: the
        dimensions clipped in and out behind other surfaces (issue #918).

        The samples are projected and tested as one batch
        (``_project_samples``): doing it point by point rebuilt the camera's
        projection*view matrix for every sample — 432 rebuilds a frame for
        eight dimensions — and ran a NumPy 3x3 reduction per sample (#439)."""
        d = p3b - p3a

        def at(ts):
            return [p3a + d * t for t in ts]

        mvp = self.camera.projection_matrix() * self.camera.view_matrix()
        ea = self._world_to_pixel(p3a, mvp)
        eb = self._world_to_pixel(p3b, mvp)
        n = samples
        if ea is not None and eb is not None:
            span = math.hypot(eb[0] - ea[0], eb[1] - ea[1])
            n = max(samples, min(self._OCCLUSION_MAX_SAMPLES,
                                 int(span / self._OCCLUSION_STEP_PX)))
        ts = [i / n for i in range(n + 1)]
        res = self._project_samples(at(ts))
        pxs = [px for px, _v in res]
        vis = [px is not None and v for px, v in res]
        # The steps that change from seen to hidden (or back): each is cut
        # in ``_OCCLUSION_SPLIT`` and narrowed to the part where it flips,
        # every cut step in one batch per round.
        cuts = [i for i in range(n)
                if pxs[i] is not None and pxs[i + 1] is not None
                and vis[i] != vis[i + 1]]
        edge: dict = {}
        if cuts:
            k = self._OCCLUSION_SPLIT
            lo = {i: ts[i] for i in cuts}          # t on sample i's side
            hi = {i: ts[i + 1] for i in cuts}
            edge = {i: pxs[i] if vis[i] else pxs[i + 1] for i in cuts}
            for _ in range(self._OCCLUSION_ROUNDS):
                probe = [(i, lo[i] + (hi[i] - lo[i]) * j / k)
                         for i in cuts for j in range(1, k)]
                got = self._project_samples(at([t for _i, t in probe]))
                for c, i in enumerate(cuts):
                    row = got[c * (k - 1):(c + 1) * (k - 1)]
                    tt = [t for _i, t in probe[c * (k - 1):(c + 1) * (k - 1)]]
                    new_lo, new_hi = lo[i], hi[i]
                    for (px, v), t in zip(row, tt):
                        if (px is not None and v) == vis[i]:
                            new_lo = t
                            if vis[i]:
                                edge[i] = px      # the last seen, so far
                        else:
                            new_hi = t
                            if not vis[i]:
                                edge[i] = px      # the first seen, so far
                            break
                    lo[i], hi[i] = new_lo, new_hi
        for i in range(n):
            a, b = pxs[i], pxs[i + 1]
            if a is None or b is None:
                continue
            if vis[i] and vis[i + 1]:
                painter.drawLine(QPointF(*a), QPointF(*b))
            elif edge.get(i) is not None:
                start = a if vis[i] else b
                painter.drawLine(QPointF(*start), QPointF(*edge[i]))

    def _project_samples(self, pts: list[QVector3D]):
        """Project ``pts`` to screen pixels and test each one against the
        frame's depth snapshot, as a single batch: the camera's MVP is built
        once for the whole run, and the snapshot's 3x3 depth test runs as one
        NumPy gather instead of a slice-and-max per point (#439).

        The answers are the ones ``_world_to_pixel`` and
        ``_occluded_on_screen`` give point by point — the live camera's
        matrix for the pixel, the snapshot's own for the test, the same
        tolerances — and without a snapshot (or NumPy) this defers to those
        per-point paths. Returns a list of ``(pixel, visible)`` pairs, with
        ``pixel`` None for a point behind the camera."""
        mvp = self.camera.projection_matrix() * self.camera.view_matrix()
        snap = getattr(self, "_depth_snap", None)
        if snap is None:
            return [(self._world_to_pixel(p, mvp),
                     not self._occluded_on_screen(p)) for p in pts]
        try:
            import numpy as np
        except Exception:  # noqa: BLE001 — never break the paint
            return [(self._world_to_pixel(p, mvp),
                     not self._occluded_on_screen(p)) for p in pts]
        buf, smvp, inv, sw, sh, eye, fwd = snap

        def rows(m):
            return np.array([[m.row(r).x(), m.row(r).y(),
                              m.row(r).z(), m.row(r).w()]
                             for r in range(4)], dtype=np.float64)

        p4 = np.array([(p.x(), p.y(), p.z(), 1.0) for p in pts],
                      dtype=np.float64)
        with np.errstate(all="ignore"):
            # The pixel, with the live camera (as _world_to_pixel).
            clip = p4 @ rows(mvp).T
            cw = clip[:, 3]
            ndc = clip[:, :2] / cw[:, None]
            pxs = (ndc[:, 0] * 0.5 + 0.5) * self.width()
            pys = (1.0 - (ndc[:, 1] * 0.5 + 0.5)) * self.height()
            pixels = [None if c <= 0 else (float(x), float(y))
                      for c, x, y in zip(cw, pxs, pys)]
            # The occlusion test, with the snapshot's matrices (as
            # _occluded_on_screen): untested points stay visible.
            occluded = np.zeros(len(pts), dtype=bool)
            c = p4 @ rows(smvp).T
            w = c[:, 3]
            nx = c[:, 0] / w
            ny = c[:, 1] / w
            ix = ((nx + 1.0) * 0.5 * sw).astype(np.int64)
            iy = ((ny + 1.0) * 0.5 * sh).astype(np.int64)
            live = (w > 1e-9) & (ix >= 0) & (ix < sw) & (iy >= 0) & (iy < sh)
            if live.any():
                # The FARTHEST depth of the 3x3 around each pixel: gathering
                # with the indices clamped to the frame reads the edge
                # pixels twice, which a max does not see — the same values
                # the per-point clamped slice takes, without copying the
                # frame to pad it.
                gx, gy = ix[live], iy[live]
                d = np.maximum.reduce(
                    [buf[np.clip(gy + dy, 0, sh - 1),
                         np.clip(gx + dx, 0, sw - 1)]
                     for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
                ).astype(np.float64)
                near = d < 1.0                       # else background
                if near.any():
                    idx = np.flatnonzero(live)[near]
                    q = np.column_stack(
                        [nx[idx], ny[idx], d[near] * 2.0 - 1.0,
                         np.ones(len(idx))]) @ rows(inv).T
                    qw = q[:, 3]
                    ok = np.abs(qw) >= 1e-12
                    surf = q[:, :3] / np.where(ok, qw, 1.0)[:, None]
                    eye_a = np.array([eye.x(), eye.y(), eye.z()])
                    fwd_a = np.array([fwd.x(), fwd.y(), fwd.z()])
                    along_pt = (p4[idx, :3] - eye_a) @ fwd_a
                    along_surf = (surf - eye_a) @ fwd_a
                    tol = np.maximum(0.02, 0.003 * np.abs(along_pt))
                    occluded[idx] = ok & (along_surf < along_pt - tol)
        return [(px, not occ) for px, occ in zip(pixels, occluded)]

    def _draw_inference_marker(self, painter: QPainter) -> None:
        """Snap cue where the active tool's distance inference is engaged."""
        tool = self.active_tool
        provider = getattr(tool, "inference_marker", None) if tool is not None else None
        if not callable(provider):
            return
        result = provider()
        if result is None:
            return
        world, kind = result
        # The same colours and words as the snap markers: a corner is the
        # endpoint green, an edge the on-edge red, a face the on-face blue
        # — the classic cue says "On edge" while you push level with one.
        from core.snap import (COLOR_ENDPOINT, COLOR_MIDPOINT, COLOR_ON_EDGE,
                               COLOR_ON_FACE, COLOR_ORIGIN)
        palette = {
            "midpoint": (COLOR_MIDPOINT, "midpoint"),
            "origin": (COLOR_ORIGIN, "origin"),
            "edge": (COLOR_ON_EDGE, "on_edge"),
            "face": (COLOR_ON_FACE, "on_face"),
            "guide_line": (COLOR_ON_EDGE, "on_line"),
            "guide_point": (COLOR_ENDPOINT, "guide_point"),
        }
        rgb, label = palette.get(kind, (COLOR_ENDPOINT, "endpoint"))
        color = QColor.fromRgbF(*rgb, 1.0)
        # The dotted «level with» reference line from the geometry the
        # inference locked onto to the moving cap, dashed in that snap-kind
        # colour. Drawn before the marker's own point is projected: a point
        # behind the eye is dropped whole, a segment crossing it is merely
        # clipped, and the reference must survive (Fix 3).
        guide_provider = getattr(tool, "inference_guide_lines", None)
        if callable(guide_provider):
            pen = QPen(color, 1.5, Qt.DashLine)
            pen.setDashPattern([10.0, 7.0])
            for a, b, g_kind in guide_provider():
                g_rgb = palette.get(g_kind, (COLOR_ENDPOINT, "endpoint"))[0]
                pen.setColor(QColor.fromRgbF(*g_rgb, 1.0))
                painter.setPen(pen)
                seg = self._segment_to_pixels(a, b)
                if seg is not None:
                    painter.drawLine(QPointF(*seg[0]), QPointF(*seg[1]))
        pixel = self._world_to_pixel(world)
        if pixel is None:
            return
        px, py = pixel
        diamond = QPolygonF([
            QPointF(px, py - 9), QPointF(px + 9, py),
            QPointF(px, py + 9), QPointF(px - 9, py),
        ]) if kind == "midpoint" else None
        painter.setPen(QPen(QColor(255, 255, 255, 230), 4.0))
        painter.setBrush(Qt.NoBrush)
        if diamond is not None:
            painter.drawPolygon(diamond)
        else:
            painter.drawRect(QRectF(px - 6, py - 6, 12, 12))
        painter.setPen(QPen(color, 2.4))
        painter.setBrush(QColor.fromRgbF(*rgb, 0.30))
        if diamond is not None:
            painter.drawPolygon(diamond)
        else:
            painter.drawRect(QRectF(px - 6, py - 6, 12, 12))
        text = tr(self._SNAP_LABELS.get(label, ""))
        if text:
            font = QFont()
            font.setPointSize(9)
            painter.setFont(font)
            painter.setPen(QPen(QColor(255, 255, 255, 220)))
            painter.drawText(QPointF(px + 11, py + 17), text)
            painter.setPen(QPen(color))
            painter.drawText(QPointF(px + 10, py + 16), text)

    def _draw_length_label(self, painter: QPainter) -> None:
        tool = self.active_tool
        if tool is None:
            return

        # Tool-provided label takes priority (e.g. PushPullTool's signed
        # extrusion distance). Otherwise fall back to the single-segment
        # length used by LineTool.
        label_provider = getattr(tool, "value_label", None)
        if callable(label_provider):
            result = label_provider()
            if result is None:
                return
            # Extension tools are outside the viewport's control. A malformed
            # value_label() must not break the OpenGL paint loop repeatedly.
            if not isinstance(result, (tuple, list)) or len(result) != 2:
                return
            text, mid_world = result
            if mid_world is None:        # VCB-only value (Walkthrough eye height)
                return
        else:
            segments = tool.rubber_band_lines()
            if len(segments) != 1:
                return
            start, hover = segments[0]
            text = _fmt_len((hover - start).length())
            mid_world = QVector3D(
                (start.x() + hover.x()) * 0.5,
                (start.y() + hover.y()) * 0.5,
                (start.z() + hover.z()) * 0.5,
            )
        pixel = self._world_to_pixel(mid_world)
        if pixel is None:
            return
        if self._value_buffer:
            unitless = getattr(tool, "value_is_unitless", None)
            if callable(unitless) and unitless():
                text = self._value_buffer   # an angle or a count: no unit mark
            else:
                text = _typed_value_text(self._value_buffer)
            fg = QColor("#0F141B")
            shadow = QColor(255, 220, 130, 235)  # warm tint while typing
        else:
            fg = QColor("#0F141B")
            shadow = QColor(255, 255, 255, 220)
        font = QFont()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        base = QPointF(pixel[0] + 11, pixel[1] - 8)
        # On a short measurement the middle sits by the pointer, and the
        # tool's icon covered the number (#1262): moved clear of it.
        cursor_box = self._pointer_rect()
        if cursor_box is not None:
            box = QRectF(painter.fontMetrics().boundingRect(text))
            box.translate(base)
            box.adjust(-1, -1, 2, 2)                # the shadow's pixel
            clear = label_clear_of(box, cursor_box,
                                   QRectF(0, 0, self.width(), self.height()))
            base += clear.topLeft() - box.topLeft()
        painter.setPen(QPen(shadow))
        painter.drawText(base + QPointF(1, 1), text)
        painter.setPen(QPen(fg))
        painter.drawText(base, text)
        self._length_label_rect = QRectF(
            painter.fontMetrics().boundingRect(text)).translated(base)

    def _pointer_rect(self) -> QRectF | None:
        """The pointer's picture, in widget pixels, at the last mouse
        position: the tool icon the view shows as its cursor (or a stock
        arrow's size). ``None`` before the mouse has been over the view."""
        pos = getattr(self, "_last_mouse_pos", None)
        if pos is None:
            return None
        cur = self.cursor()
        pm = cur.pixmap()
        if pm.isNull():
            # A stock pointer (arrow, cross): about this big, hanging down
            # and right from its tip.
            return QRectF(pos.x() - 2.0, pos.y() - 2.0, 20.0, 24.0)
        size = pm.deviceIndependentSize()
        hot = QPointF(cur.hotSpot())
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is not None and app.platformName() == "xcb":
            # X11 reads the hotspot in the image's own pixels
            # (views.icons.cursor_hotspot).
            hot /= max(pm.devicePixelRatio(), 1.0)
        return QRectF(pos.x() - hot.x(), pos.y() - hot.y(),
                      size.width(), size.height())

    def _measurement_text(self) -> str:
        """Live measurement string for the VCB box: the active tool's
        ``value_label`` text (rectangle dimensions, push distance, …) or the
        single-segment length a line is drawing. Empty when nothing applies."""
        tool = self.active_tool
        if tool is None:
            return ""
        provider = getattr(tool, "value_label", None)
        if callable(provider):
            result = provider()
            if result is not None:
                return result[0]
        segments = tool.rubber_band_lines()
        if len(segments) == 1:
            start, hover = segments[0]
            return _fmt_len((hover - start).length())
        return ""

    def _draw_move_axes(self, painter: QPainter) -> None:
        """The axes at the point a move was grabbed by, each in its colour
        with the arrow key that locks it; the locked one runs right across
        the view. One seen end-on is left out."""
        from core.snap import _AXIS_VECTORS, AXIS_COLORS
        tool = self.active_tool
        if not getattr(tool, "shows_axes", False) or tool.start_point is None:
            return
        origin = QVector3D(tool.start_point)
        at = self._world_to_pixel(origin)
        if at is None:
            return
        reach = max((self.camera.eye() - origin).length() * 0.02, 1e-3)
        keys: dict = {}
        for key, axis in self.arrow_axes().items():
            keys[axis] = keys.get(axis, "") + {
                "right": "→", "left": "←", "up": "↑"}[key]
        painter.save()
        font = QFont()
        font.setPointSize(10)
        font.setBold(True)
        painter.setFont(font)
        for axis, way in _AXIS_VECTORS.items():
            tip = self._world_to_pixel(origin + way * reach)
            if tip is None:
                continue
            dx, dy = tip[0] - at[0], tip[1] - at[1]
            size = math.hypot(dx, dy)
            if size < 1.0:
                continue
            dx, dy = dx / size, dy / size
            locked = self.axis_lock == axis
            color = QColor.fromRgbF(*AXIS_COLORS[axis][:3])
            if self.axis_lock is not None and not locked:
                color.setAlpha(90)
            if locked:
                far = float(self.width() + self.height())
                painter.setPen(QPen(color, 1.4, Qt.DashLine))
                painter.drawLine(
                    QPointF(at[0] - dx * far, at[1] - dy * far),
                    QPointF(at[0] + dx * far, at[1] + dy * far))
            end = QPointF(at[0] + dx * 58.0, at[1] + dy * 58.0)
            painter.setPen(QPen(color, 3.0 if locked else 2.0, Qt.SolidLine,
                                Qt.RoundCap, Qt.RoundJoin))
            painter.setBrush(color)
            painter.drawLine(QPointF(*at), end)
            painter.drawPolygon(QPolygonF([
                end + QPointF(dx * 7.0, dy * 7.0),
                end + QPointF(-dy * 4.0, dx * 4.0),
                end + QPointF(dy * 4.0, -dx * 4.0)]))
            words = f"{axis.upper()}  {keys.get(axis, '')}".rstrip()
            fm = painter.fontMetrics()
            wide = fm.horizontalAdvance(words)
            spot = QPointF(
                end.x() + dx * 14.0 - (wide if dx < -0.3 else
                                       wide / 2 if abs(dx) <= 0.3 else 0.0),
                end.y() + dy * 14.0 + (fm.ascent() * (1.0 if dy > 0.3 else
                                                      0.4 if dy > -0.3
                                                      else 0.0)))
            # On a white edge: read over a face, its dots or the grid.
            painter.setPen(QColor(255, 255, 255, 210))
            for ox, oy in ((-1.5, 0), (1.5, 0), (0, -1.5), (0, 1.5)):
                painter.drawText(spot + QPointF(ox, oy), words)
            painter.setPen(color)
            painter.drawText(spot, words)
        painter.restore()

    def _draw_axis_lock_label(self, painter: QPainter) -> None:
        label = {
            "x": ("X", QColor(220, 56, 69)),
            "y": ("Y", QColor(40, 158, 92)),
            "z": ("Z", QColor(51, 102, 199)),
        }[self.axis_lock]
        font = QFont()
        font.setPointSize(11)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QPen(label[1]))
        # Through tr(): this read "X axis locked" in English even with the
        # Spanish UI, because an f-string never reaches the catalogue.
        painter.drawText(QPointF(14, 24),
                         tr("{axis} axis locked", axis=label[0]) + " — "
                         + tr("the same arrow frees it"))

    def _draw_plane_lock_label(self, painter: QPainter) -> None:
        """The arrow-key plane lock of a planar tool, in the colour of the
        axis the plane is normal to."""
        from tools.base import PLANE_LOCK_NAMES
        axis = self.active_tool.plane_lock
        color = {"x": QColor(220, 56, 69), "y": QColor(40, 158, 92),
                 "z": QColor(51, 102, 199)}[axis]
        font = QFont()
        font.setPointSize(11)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QPen(color))
        painter.drawText(QPointF(14, 24), tr(
            "Drawing plane locked: {plane}", plane=PLANE_LOCK_NAMES[axis]))

    def _draw_inference_label(self, painter: QPainter) -> None:
        """Show 'On Red Axis' style label when an axis inference is active.

        The soft cue offers Shift; the magnetic lock (``kind == "axis"``,
        reached here only when no explicit arrow lock is held) is already
        committed, so it reads without the Shift offer (#962)."""
        snap = self.last_snap
        if snap is None:
            return
        if snap.kind == "axis_inference":
            suffix = f' ({tr("hold Shift to lock")})'
        elif snap.kind == "axis":
            suffix = ""
        else:
            return
        names = {"x": tr("On Red Axis"), "y": tr("On Green Axis"),
                 "z": tr("On Blue Axis")}
        name = names.get(snap.axis or "", "?")
        r, g, b = snap.color
        font = QFont()
        font.setPointSize(10)
        font.setItalic(True)
        painter.setFont(font)
        painter.setPen(QPen(QColor.fromRgbF(r, g, b, 0.95)))
        painter.drawText(QPointF(14, 44), f"{name}{suffix}")

    def _draw_reference_label(self, painter: QPainter) -> None:
        if self.reference_mode is None or self.reference_edge is None:
            return
        r, g, b = (0.85, 0.30, 0.80)
        font = QFont()
        font.setPointSize(11)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QPen(QColor.fromRgbF(r, g, b, 1.0)))
        word = "Parallel" if self.reference_mode == "parallel" else "Perpendicular"
        painter.drawText(QPointF(14, 24), f"{word} to reference edge")

    def _draw_selected_face_centers(self, painter: QPainter) -> None:
        """A small dot at the centre of each selected face (the ones the
        view can see), so the point is in sight before the cursor gets
        there — on a ring it sits in the hole, where hovering finds no face."""
        pts = self._selected_face_centers()
        if not pts:
            return
        cam = self.camera
        key = (self.scene.version, tuple((p.x(), p.y(), p.z()) for p in pts), cam.yaw,
               cam.pitch, cam.distance, cam.perspective, cam.target.x(),
               cam.target.y(), cam.target.z(), self.width(), self.height())
        cached = getattr(self, "_sel_face_center_dots", None)
        if cached is None or cached[0] != key:
            hidden = self._occluded_many(pts)
            dots = []
            for p, h in zip(pts, hidden):
                pc = None if h else self._world_to_pixel(p)
                if pc is not None:
                    dots.append(pc)
            cached = self._sel_face_center_dots = (key, dots)
        if not cached[1]:
            return
        # As big as a snap marker (14 px, like the endpoint's square), so
        # the dot reads at a glance; solid and without the cross, so the
        # one the cursor has snapped to still stands out.
        from core.snap import COLOR_ON_FACE
        painter.setPen(QPen(QColor(255, 255, 255, 230), 2.5))
        painter.setBrush(QColor.fromRgbF(*COLOR_ON_FACE, 0.85))
        for x, y in cached[1]:
            painter.drawEllipse(QPointF(x, y), 7.0, 7.0)
        painter.setBrush(Qt.NoBrush)

    def _draw_cut_arrows(self, painter: QPainter) -> None:
        """Over each selected window or door marked «Cut Opening»: an arrow
        from the middle of its opening into the wall — the way the hole is
        cut — so the side it cuts from can be told, and flipped."""
        from core.openings import ARROW_LENGTH, direction, wants_opening
        from core.group import Group
        for g in list(self.scene.selection):
            if not isinstance(g, Group) or not wants_opening(g):
                continue
            hit = direction(g)
            if hit is None:
                continue
            c, n = hit
            a = self._world_to_pixel(c)
            b = self._world_to_pixel(c + n * ARROW_LENGTH)
            if a is None or b is None:
                continue
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = math.hypot(dx, dy)
            color = QColor(232, 116, 42)
            painter.save()
            painter.setPen(QPen(color, 2.4, Qt.SolidLine, Qt.RoundCap,
                                Qt.RoundJoin))
            painter.setBrush(color)
            painter.drawEllipse(QPointF(*a), 3.5, 3.5)
            if length >= 6:
                painter.drawLine(QPointF(*a), QPointF(*b))
                ux, uy = dx / length, dy / length
                head = 11.0
                painter.drawPolygon(QPolygonF([
                    QPointF(*b),
                    QPointF(b[0] - head * (ux * 0.87 - uy * 0.5),
                            b[1] - head * (uy * 0.87 + ux * 0.5)),
                    QPointF(b[0] - head * (ux * 0.87 + uy * 0.5),
                            b[1] - head * (uy * 0.87 - ux * 0.5))]))
            painter.restore()

    def _draw_levels(self, painter: QPainter) -> None:
        """The project's levels (core.levels) in the views the user shows
        them in: seen level, a line across the view with its name and
        height; in 3D, the name right of its outline, clear of the model. In
        perspective the lines are those of the model's near side, or of the
        section."""
        from core import levels as L
        cam = self.camera
        if L.view_key(self.scene, cam) not in L.shown_in(self.scene):
            return
        levels = L.levels_of(self.scene)
        if not levels:
            return
        from views.project_panel import height_text
        from views.theme import accent_color
        if abs(cam.pitch) > 1e-6:
            painter.save()
            painter.setPen(QColor(accent_color()))
            for lv, corners in L.outlines(self.scene):
                seen = [q for q in map(self._world_to_pixel, corners) if q]
                if seen:
                    at = max(seen)             # the one furthest right
                    painter.drawText(QPointF(at[0] + 6, at[1] + 4),
                                     f"{lv['name']}   {height_text(lv['z'])}")
            painter.restore()
            return
        near = QVector3D(cam.target)
        cut = self.scene.active_section()
        lo, hi = self.scene.bounds()
        if cut is not None:
            near = QVector3D(cut.point)
        elif lo is not None:
            towards = cam.eye() - cam.target
            for axis in ("X", "Y"):
                side = getattr(towards, axis.lower())()
                if abs(side) > abs(towards.length()) / 2:
                    end = hi if side > 0 else lo
                    getattr(near, "set" + axis)(getattr(end, axis.lower())())
        painter.save()
        color = QColor(accent_color())
        line = QPen(color, 1.2, Qt.DashDotLine)
        metrics = painter.fontMetrics()
        for lv in levels:
            at = self._world_to_pixel(QVector3D(near.x(), near.y(), lv["z"]))
            if at is None or not 0 <= at[1] <= self.height():
                continue
            # On the middle of a pixel: between two, the line went grey.
            y, right = math.floor(at[1]) + 0.5, self.width() - 14.0
            painter.setRenderHint(QPainter.Antialiasing, False)
            painter.setPen(line)
            painter.drawLine(QPointF(14.0, y), QPointF(right, y))
            painter.setRenderHint(QPainter.Antialiasing, True)
            text = f"{lv['name']}   {height_text(lv['z'])}"
            painter.setPen(color)
            painter.drawText(
                QPointF(right - metrics.horizontalAdvance(text), y - 5), text)
        painter.restore()

    def _draw_extension_overlays(self, painter: QPainter) -> None:
        """Extensions' overlays (``ExtensionApp.add_overlay``): whatever the
        active tool, and never able to break the frame. Each call is fenced
        by save/restore, and one that raises is logged ONCE and dropped: a
        paint handler failing on every frame would flood the log and leave
        the view half drawn for good."""
        for fn in list(getattr(self, "_ext_overlays", ())):
            painter.save()
            try:
                fn(self, painter)
            except Exception:  # noqa: BLE001 — a plugin never breaks paint
                import logging
                logging.getLogger("ingetrazo.plugins").exception(
                    "extension overlay %r failed; removed", fn)
                try:
                    self._ext_overlays.remove(fn)
                except ValueError:
                    pass
            finally:
                painter.restore()
