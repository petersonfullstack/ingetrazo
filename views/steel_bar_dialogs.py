# SPDX-License-Identifier: GPL-3.0-or-later
"""The window of a bar of steel — a line of beams, a stack of columns or a bar
of a frame —: how much of it is used all along, where it is held, its moments,
each check of it and of its joints, the lighter profile that would do, its
steel and the concrete that works with it."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QLabel, QSizePolicy, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from core import (bim_link, calc_criteria, calc_design, calc_joints, calc_lightest, presize,
                  rebar_code)
from core import nbr6118 as code
from core.calc_checks import FAIL, PASS, UNVERIFIED
from core.cold_formed import Cold
from core.i18n import tr
from views import theme
from views.calc_dialogs import COLORS, number_text
from views.design_dialogs import (WholeDialog, checks_table, fitted, narrow,
                                  percent)
from views.load_dialogs import AMBER, GREEN, RED

#: How a column of steel may work with concrete (NBR 8800, Annex M).
MIXED = {"": "steel alone", "cased": "within concrete",
         "between": "concrete between its flanges",
         "filled": "filled with concrete"}
#: The bars a composite column may have.
BARS = (.010, .0125, .016, .020, .025)


class SteelView(QWidget):
    """The bar laid down, each stretch in the colour of how much of it is
    used, what holds it, and its moments under all the combinations."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumSize(420, 230)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.member = None
        self.along: list = []
        self.most = self.least = np.zeros(0)

    def show_bar(self, verdict) -> None:
        m = self.member = verdict.member
        self.along = verdict.along
        rows = m.answer.combos("ultimate", True, m.of.column)[1]
        moments = np.tensordot(rows, m.of.v[:, :, 4], 1) * m.margin
        self.most, self.least = moments.max(0), moments.min(0)
        self.setAccessibleName(" · ".join(
            f"{number_text(a - m.of.x[0], 2)}–"
            f"{number_text(b - m.of.x[0], 2)} m: {percent(used)}"
            for a, b, used in self.along))
        self.update()

    @staticmethod
    def _ink(used: float) -> QColor:
        return QColor(RED if used > 1.0005 else AMBER if used > .90
                      else GREEN)

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        look = theme.tokens()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(look["canvas"]))
        m = self.member
        if m is None:
            return
        first, last = float(m.of.x[0]), float(m.of.x[-1])
        left, right = 26.0, self.width() - 26.0

        def at(x: float) -> float:
            return left + (x - first) / max(last - first, 1e-9) * (
                right - left)
        small = QFont(self.font())
        small.setPointSizeF(8)
        p.setFont(small)
        muted, text = QColor(look["muted"]), QColor(look["text"])
        top, high = 44.0, 26.0
        for a, b, used in self.along:
            r = QRectF(at(a), top, at(b) - at(a), high)
            ink = self._ink(used)
            fill = QColor(ink)
            fill.setAlpha(70)
            p.setPen(QPen(ink, 1.2))
            p.setBrush(fill)
            p.drawRect(r)
            p.setPen(text)
            if r.width() > 30:
                p.drawText(r, Qt.AlignCenter, percent(used))
        p.setBrush(Qt.NoBrush)
        for part in m.parts:
            name = part.profile.name if part.profile else "—"
            r = QRectF(at(part.a), 6, at(part.b) - at(part.a), 16)
            p.setPen(text)
            p.drawText(r, Qt.AlignCenter, p.fontMetrics().elidedText(
                name, Qt.ElideRight, int(r.width())))
            p.setPen(QPen(muted, 1, Qt.DotLine))
            p.drawLine(QPointF(at(part.a), 8), QPointF(at(part.a), top))
        # What holds it: about its strong axis under it, against going
        # sideways and turning over it.
        p.setPen(Qt.NoPen)
        p.setBrush(muted)
        for x in m.strong:
            u = at(x)
            p.drawPolygon(QPolygonF([QPointF(u, top + high + 1), QPointF(
                u - 6, top + high + 11), QPointF(u + 6, top + high + 11)]))
        for x in m.weak:
            u = at(x)
            p.drawPolygon(QPolygonF([QPointF(u, top - 1), QPointF(
                u - 4, top - 8), QPointF(u + 4, top - 8)]))
        # The moments, on the side they pull.
        zone = QRectF(left, top + high + 34, right - left, max(
            self.height() - top - high - 58, 30.0))
        lows = np.minimum(self.least, 0.0)
        highs = np.maximum(self.most, 0.0)
        whole = max(float(highs.max(initial=0.0) - lows.min(initial=0.0)),
                    1e-6)
        zero = zone.top() - float(lows.min(initial=0.0)) / whole \
            * zone.height()
        ink = QColor("#1f6feb")
        fill = QColor(ink)
        fill.setAlpha(34)
        for row in (highs, lows):
            line = [QPointF(at(float(x)), zero + float(v) / whole
                            * zone.height()) for x, v in zip(m.of.x, row)]
            p.setPen(QPen(ink, 1.4))
            p.setBrush(fill)
            p.drawPolygon(QPolygonF([QPointF(at(first), zero), *line,
                                     QPointF(at(last), zero)]))
        p.setPen(QPen(muted, 1))
        p.drawLine(QPointF(left, zero), QPointF(right, zero))
        p.setPen(muted)
        p.drawText(QRectF(left, self.height() - 18, right - left, 15),
                   Qt.AlignLeft, tr("Moment about its strong axis: {a} to "
                                    "{b} kNm", a=number_text(float(
                                        self.least.min(initial=0.0)), 1),
                                    b=number_text(float(self.most.max(
                                        initial=0.0)), 1)))
        p.drawText(QRectF(left, top + high + 14, right - left, 15),
                   Qt.AlignHCenter, tr("▼ held against turning   ▲ held as "
                                       "it bends"))


class SteelBarDialog(WholeDialog):
    """A bar of steel, one after another."""

    def __init__(self, window) -> None:
        self._key: tuple | None = None
        #: The joint whose checks are shown; None: the bar itself.
        self._joint: int | None = None
        self._said: tuple = ("", "")
        #: Lighter profiles, proposed and not taken yet.
        self._new: list = []
        super().__init__(window, tr("Bars of Steel"), (1280, 820))

    def go(self, key) -> None:
        self._key, self._joint, self._said = key, None, ("", "")
        self._new = []
        self.refresh()

    def _groups(self) -> list:
        return [g for g in self.whole.groups if g.kind == "steel"]

    def fill(self, box) -> None:
        if not self.there(box):
            return
        rows = self._groups()
        g = next((g for g in rows if g.key == self._key), rows[0]
                 if rows else None)
        if g is None:
            self.hint(box, tr("There is no bar of steel in the structure."))
            box.addStretch(1)
            return
        self._key = g.key
        k = rows.index(g)
        names = self.whole.storeys
        box.addWidget(self.row(
            self.button("◀", lambda: self.go(rows[k - 1].key), tr(
                "The one before"), k > 0), self.choice(g.key, [
                    (o.key, o.name + (f" · {names[o.storey]}" if o.storey
                                      in names else "")) for o in rows],
                    self.go, tr("Piece")),
            self.button("▶", lambda: self.go(rows[k + 1].key), tr(
                "The one after"), k < len(rows) - 1),
            self.button(tr("Report…"), lambda: self.report(g)), None,
            self.button(tr("Say it in the drawings"), self._say, tr(
                "The details of the joints show the forces they were "
                "verified with, in the place of those written by hand, and "
                "that they take them"), any(
                    o.of.joints for o in rows)),
            self.button(tr("Look for a lighter one"), lambda: self._lighter(g),
                        tr("The lightest profile of its series that passes "
                           "with the forces there are"))))
        found = self.whole.look(g)
        self._stands(box, found)
        if self._new:
            box.addWidget(self.row(
                "<b>" + " · ".join(f"{z.names[0]} → {z.names[1]}"
                                   for z in self._new) + "</b>",
                self.button(tr("Use it"), self._take, tr(
                    "Every bar of that type in the line changes; calculate "
                    "again after, and make its joints anew")),
                self.button(tr("Leave it"), lambda: self.go(g.key)), None))
        old = calc_joints.untold(self.whole)
        if old:
            label = QLabel(tr("The drawings of {n} joints say other forces "
                              "than those there are: say it again.",
                              n=len(old)))
            label.setStyleSheet(f"color: {AMBER}")
            box.addWidget(label)
        stiff = calc_joints.stiff_ends(self.whole)
        if stiff:
            label = QLabel(tr("{n} joints let their end turn and the "
                              "analysis has moments there.", n=len(stiff)))
            label.setStyleSheet(f"color: {AMBER}")
            box.addWidget(self.row(label, self.button(
                tr("Free those ends"), lambda: self._free(
                    calc_joints.loose(self.whole)), tr(
                    "Says in Supports that they turn; calculate again "
                    "after")), None))
        if self._said[0]:
            label = QLabel(self._said[0])
            label.setWordWrap(True)
            label.setStyleSheet(f"color: {self._said[1]}")
            box.addWidget(label)
        self._own(box, g)
        view = SteelView()
        view.show_bar(found.verdict)
        left, right = QWidget(), QWidget()
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 0, 6, 0)
        side.addWidget(view, 3)
        self._parts(side, g, found)
        side = QVBoxLayout(right)
        side.setContentsMargins(6, 0, 0, 0)
        joints = found.verdict.joints
        if self._joint is not None and self._joint >= len(joints):
            self._joint = None
        side.addWidget(self.row(tr("Verified"), self.choice(
            self._joint, [(None, tr("The bar")), *(
                (i, f"{j.mark} · {j.title}") for i, (j, _c)
                in enumerate(joints))], self._to_joint, tr("Verified")),
            None))
        if self._joint is None:
            of_joints = {id(c) for _j, own in joints for c in own}
            checks = [c for _n, c in found.verdict.rows
                      if id(c) not in of_joints]
        else:
            checks = joints[self._joint][1]
        checks_table(self, side, checks)
        if not joints:
            self.hint(side, tr("No joint is drawn at its ends: put them in "
                               "with Steel Connections, and they are "
                               "verified here."))
        self.halves(box, left, right, (560, 700))

    def _stands(self, box, found) -> None:
        worst = found.worst
        bad = sum(c.result == FAIL for c in found.all)
        wait = sum(c.result == UNVERIFIED for c in found.all)
        text = tr("{n} checks do not pass", n=bad) if bad else tr(
            "It passes, {n} to verify", n=wait) if wait else tr("It passes")
        if worst is not None:
            text += f" · {worst.title()}: {percent(worst.used)}"
        label = QLabel(f"<b>{text}</b>")
        label.setStyleSheet(f"color: {COLORS[FAIL if bad else PASS]}")
        box.addWidget(label)

    def _free(self, joints) -> None:
        if self.apply(calc_joints.freed(self._scene, joints)):
            self._said = tr("{n} ends are free to turn: calculate again.",
                            n=len(joints)), AMBER
            self.later()

    def _say(self) -> None:
        said = calc_joints.found_of(self.whole)
        good = sum(j["passes"] for j in said)
        if self.apply(bim_link.BimCommand(lambda link, _s: link.run(
                "connections_checked", joints=said))):
            self._said = tr("{n} of {m} joints are verified in their "
                            "drawings.", n=good, m=len(said)), \
                GREEN if good == len(said) else AMBER
            self.later()

    def _to_joint(self, k) -> None:
        self._joint = k
        self.later()

    # ---- its profiles -------------------------------------------------------------------------
    def _parts(self, box, g, found) -> None:
        table = self.grid(box, [tr("Profile"), "L (m)", "kg/m", "kg", tr(
            "Used")], (0,))
        used: dict = {}
        for piece, c in found.verdict.rows:
            if c.used is not None:
                used[piece] = max(used.get(piece, 0.0), c.used)
        table.setRowCount(len(g.of.parts))
        for k, part in enumerate(g.of.parts):
            p = part.profile
            mass = p.mass if p else 0.0
            for col, text in enumerate((
                    p.name if p else part.why, number_text(part.b - part.a),
                    number_text(mass, 1), number_text(
                        mass * (part.b - part.a), 0),
                    percent(used[part.piece]) if part.piece in used
                    else "—")):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                table.setItem(k, col, item)
        fitted(table, (0,))

    def _lighter(self, g) -> None:
        """The lightest profile for each of its sizes, proposed."""
        members = [o.of for o in self._groups()]
        rows, new = self.link.project["elements"], []
        kinds: dict = {}
        for part in g.of.parts:
            if part.profile is not None and part.mixed is None:
                kinds.setdefault((rows[str(part.piece)]["type"],
                                  part.profile.name), []).append(part)
        locked = self.whole.locked
        for (_type, name), parts in kinds.items():
            if any(p.piece in locked for p in parts):
                self._said = tr("It is locked: its profile stays."), AMBER
                self.later()
                return
            pieces = tuple(dict.fromkeys(p.piece for p in parts))
            walk = calc_lightest.steadies(self.link, name, pieces, members)
            got = calc_lightest.lightest(self.link, name, pieces, members,
                                         walk=walk)
            if got is not None and got != name:
                table = calc_lightest.series_of(self.link, name)[1]
                new.append(presize.Size(
                    "steel", g.name, pieces, (round(parts[0].profile.mass,
                                                    3),),
                    (round(table[got].mass, 3) + 1e-3,), "", False,
                    (name, got)))
        if not kinds:
            self._said = tr("It has no profile of the catalogue that works "
                            "alone."), AMBER
        elif not new:
            self._said = tr("Its profile is the lightest of its series that "
                            "passes, or none of them does."), GREEN
        else:
            self._said = "", ""
        self._new = new
        self.later()

    def _take(self) -> None:
        new, self._new = self._new, []
        if self.apply(presize.apply(new)):
            self._said = tr("{sizes}: calculate again, for the forces "
                            "change, and make its joints anew.",
                            sizes=" · ".join(f"{z.names[0]} → {z.names[1]}"
                                             for z in new)), AMBER
        self.later()

    # ---- its steel and its concrete ----------------------------------------------------------
    def _put(self, g, **what) -> None:
        kind = "column" if g.of.kind == "column" else "beam"
        new = self.criteria
        try:
            for n in g.pieces:
                new = calc_criteria.with_piece(new, kind, n, **what)
        except calc_criteria.Refused as why:
            self.wrong.setText(str(why))
            self.later()
            return
        self.apply(rebar_code.change(self._scene, new))

    def _own(self, box, g) -> None:
        own = self.criteria.own(g.pieces[0])
        bent = any(isinstance(p.profile, Cold) for p in g.of.parts)
        usual, known = (self.criteria["metal"]["cold"],
                        calc_criteria.ALL_STEELS) if bent else (
            self.criteria["steel"], calc_criteria.STEELS)
        row = [tr("Steel"), self.choice(own.get("steel"), [
            (None, tr("of the project ({k})", k=usual)),
            *((k, f"{k} · fy {fy}, fu {fu} MPa")
              for k, (fy, fu) in known.items())],
            lambda k: self._put(g, steel=k), tr("Steel")),
            self.check(any(n in self.whole.locked for n in g.pieces),
                       lambda on: self.apply(calc_design.lock(
                           self._scene, g.pieces, on)), tr("locked"), tr(
                               "The adjustment leaves its profile as it "
                               "is"))]
        burns = [tr("In a fire"), self.choice(own.get("fire"), [
            (None, tr("of the project")), (0, tr("exempt")),
            *((t, f"{t} min") for t in (30, 60, 90, 120, 180))],
            lambda t: self._put(g, fire=t), tr("In a fire"))]
        if self.criteria["fire"]["steel"]["kind"]:
            text = tr("Its protection")
            burns += [text, self.number(
                1000 * (own.get("shield") or 0.0), lambda v: self._put(
                    g, shield=v / 1000 or None), 0, 100, " mm", 1, text, tr(
                        "what it needs"))]
        if g.of.kind != "column":
            box.addWidget(self.row(*row, *burns, None))
            return
        box.addWidget(self.row(*burns, None))
        mixed = own.get("mixed") or {}
        kind = mixed.get("kind", "")
        shape = next((p.profile.shape for p in g.of.parts if p.profile), "")
        fit = ("", "cased", "between") if shape == "i" else (
            "", "filled") if shape in ("rect_tube", "round_tube") else ("",)
        first = next((p.profile for p in g.of.parts if p.profile), None)

        def say(**change) -> None:
            self._put(g, mixed={**mixed, **change})

        def work(k: str) -> None:
            if not k:
                self._put(g, mixed=None)
                return
            new = {"kind": k, "fck": mixed.get("fck", 30)}
            if k == "cased":
                new |= {"box": [presize.up(first.b + .10), presize.up(
                    first.d + .10)], "bars": 4, "d": .0125}
            self._put(g, mixed=new)
        row += [tr("Works as"), self.choice(kind, [
            (k, tr(MIXED[k])) for k in dict.fromkeys((*fit, kind))], work,
            tr("Works as"))]
        if kind:
            row += [tr("Concrete"), self.choice(mixed.get("fck", 30), [
                (c, f"C{c}") for c in code.GRADES], lambda c: say(fck=c), tr(
                    "Concrete"))]
        if kind == "cased":
            wide, high = mixed["box"]
            row += [narrow(self.number(wide * 100, lambda v: say(box=[
                v / 100, high]), 10, 200, "", 0, tr("Width"))), "×",
                narrow(self.number(high * 100, lambda v: say(box=[
                    wide, v / 100]), 10, 200, " cm", 0, tr("Depth")))]
        if kind:
            many = [0, 4] if kind == "between" else [0, 4, 8]
            row += [self.choice(mixed.get("bars") or 0, [
                (n, tr("no bars") if not n else tr("{n} bars", n=n))
                for n in many], lambda n: say(bars=n), tr("Bars"))]
            if mixed.get("bars"):
                row.append(self.choice(mixed.get("d", .0125), [
                    (d, f"ø {number_text(d * 1000, 1)}") for d in BARS],
                    lambda d: say(d=d), tr("Diameter")))
                text = tr("From their axis to the face")
                row += [text, narrow(self.number(
                    1000 * mixed.get("off", .045), lambda v: say(
                        off=v / 1000), 20, 150, " mm", 0, text))]
        box.addWidget(self.row(*row, None))
