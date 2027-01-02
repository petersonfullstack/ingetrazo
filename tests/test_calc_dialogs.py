# SPDX-License-Identifier: GPL-3.0-or-later
"""The windows of the Calculation tab (views/calc_dialogs.py), against the
real engine."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QCheckBox, QComboBox, QLabel, QLineEdit,
                               QPushButton)

from core import bim_link, calc_criteria, rebar_code
from core.bim_bars import bar_sets
from core.calc_checks import FAIL
from core.calc_criteria import Criteria
from tests.test_bim_phases import (_do, _named, _press, _Window, model,
                                   pytestmark)  # noqa: F401
from views import calc_dialogs, criteria_dialog, settings_pages


class _Views(_Window):
    def __init__(self, scene, history) -> None:
        super().__init__(scene, history)
        self.viewport.notify_scene_changed = lambda: None

    def shown_viewports(self):
        return []

    def _on_zoom_selection(self):
        self.zoomed = True

    def _apply_display_style(self, style):
        self.style = style


def _choose(dialog, name: str, key_text: str) -> None:
    box = _named(dialog, QComboBox, name)[0]
    k = next(k for k in range(box.count()) if key_text in box.itemText(k))
    box.activated.emit(k)
    dialog.refresh()


def _page(dialog, fill: str) -> None:
    """That page to the front: each is made when it is looked at."""
    dialog.tabs.setCurrentIndex([f for _t, f in dialog._pages].index(fill))


def _says(dialog) -> str:
    return " ".join(w.text() for w in dialog.findChildren(QLabel))


def test_the_criteria_are_used_only_once_confirmed(model) -> None:  # noqa: F811
    scene, history = model
    window = _Views(scene, history)
    dialog = criteria_dialog.CriteriaDialog(window)
    _choose(dialog, "Aggressiveness of the environment", "III")
    assert not calc_criteria.confirmed(scene), "a draft until confirmed"
    assert dialog.criteria.grade("beam") == 30
    assert "raised to C30" in dialog.wrong.text()
    _press(dialog, "Use these criteria")
    assert calc_criteria.of(scene)["exposure"] == 3
    dialog = criteria_dialog.CriteriaDialog(window)
    # From then on each change is a step; what the code refuses is told.
    _choose(dialog, "Beams · Concrete", "C20")
    assert calc_criteria.of(scene).grade("beam") == 30
    assert "Table 7.1" in dialog.wrong.text()
    _choose(dialog, "Beams · Concrete", "C40")
    assert calc_criteria.of(scene).grade("beam") == 40
    history.undo()
    assert calc_criteria.of(scene).grade("beam") == 30


def test_cancel_leaves_the_criteria_as_they_were(model) -> None:  # noqa: F811
    scene, history = model
    history.execute(calc_criteria.keep(scene, Criteria()))
    was = calc_criteria.of(scene).data
    window = _Views(scene, history)
    window.viewport.flash_status = lambda text, _ms: told.append(text)
    told: list = []
    dialog = criteria_dialog.CriteriaDialog(window)
    _choose(dialog, "Beams · Concrete", "C40")
    dialog.change(beam={"bend": False})
    dialog.reject()
    assert calc_criteria.of(scene).data == was and not told
    # What was done after it is not undone with it.
    dialog = criteria_dialog.CriteriaDialog(window)
    _choose(dialog, "Beams · Concrete", "C40")
    history.execute(calc_criteria.keep_values(scene, "prices", steel=9.0))
    dialog.reject()
    assert calc_criteria.of(scene).grade("beam") == 40
    assert calc_criteria.prices(scene) == {"steel": 9.0} and told


def test_every_option_is_found_by_its_name_and_by_that_of_cypecad(
        model) -> None:  # noqa: F811
    scene, history = model
    history.execute(calc_criteria.keep(scene, Criteria()))
    dialog = criteria_dialog.CriteriaDialog(_Views(scene, history))
    options = set(dialog._read_options())
    lost = [name for name, (page, option) in dialog.KNOWN_AS.items()
            if (page, option) not in options and option not in (
                # Said once the page has what it is about.
                "Basic speed, V0", "Beside those over the supports")]
    assert not lost
    dialog.tabs.search.setText("longest bar sold")
    hit, = dialog.tabs._hits.findChildren(settings_pages.Row)
    assert hit.name == "Longest bar sold"
    QTest.keyClick(hit, Qt.Key_Return)
    assert dialog._pages[dialog.tabs.currentIndex()][1] == "bars"
    dialog.tabs.search.clear()
    assert dialog.tabs._hits is None


def test_bars_soil_and_prices_are_kept(model) -> None:  # noqa: F811
    scene, history = model
    history.execute(calc_criteria.keep(scene, Criteria()))
    dialog = criteria_dialog.CriteriaDialog(_Views(scene, history))
    assert not _named(dialog, QLineEdit, "Admissible pressure")
    _page(dialog, "sizes")
    box = _named(dialog, QCheckBox, "Beams: main bars · ø 20 mm CA-50")[0]
    assert box.isChecked()
    box.click()
    assert ("CA-50", .020) not in calc_criteria.of(scene).bars("beam_main")
    for name, text, page in (("Admissible pressure", "250", "soil"), (
            "Friction under the footings", "0,45", "soil"), (
                "Steel, cut and bent", "9,50", "prices")):
        _page(dialog, page)
        edit = _named(dialog, QLineEdit, name)[0]
        edit.setText(text)
        edit.editingFinished.emit()
    assert calc_criteria.soil(scene) == {"pressure": 250.0,
                                         "friction": .45}
    assert calc_criteria.prices(scene) == {"steel": 9.5}


def test_the_check_shows_marks_and_repairs(model) -> None:  # noqa: F811
    scene, history = model
    window = _Views(scene, history)
    dialog = calc_dialogs.CheckDialog(window)
    assert "criteria first" in _says(dialog)
    history.execute(calc_criteria.keep(scene, Criteria()))
    made = bim_link.BimCommand(lambda link, _s: [link.run(
        "beam_create", start=[x, 30], end=[x + 5, 30],
        level=link.levels()[0]["id"])["id"] for x in (0, 20)])
    _do(model, made)
    one, other = made.result
    _do(model, rebar_code.typical(scene, [one, other], ("beam",)))
    link = scene.bim

    def spoil(link, _scene):
        for s in bar_sets(link, [one]):
            link.run("element_set", id=int(s.id), params={"cover": .015})
    _do(model, bim_link.BimCommand(spoil))
    dialog.refresh()
    assert scene.calc_failed == {one}, "drawn in red"
    assert dialog._reports[0].piece == one == dialog._picked
    assert dialog._reports[0].result == FAIL
    # The one selected in the model is the one shown, and the other way.
    scene.selection.clear()
    scene.selection.add(link.shown[link.id_of(other)].group)
    dialog.refresh()
    assert dialog._picked == other
    dialog._pick(one)
    assert scene.selection == {link.shown[link.id_of(one)].group}
    assert window.zoomed
    dialog.refresh()
    _press(dialog, "Cover of the code")
    dialog.refresh()
    assert scene.calc_failed == frozenset()
    history.undo()
    dialog.refresh()
    assert scene.calc_failed == {one}
    next(b for b in dialog.findChildren(QPushButton)
         if b.text().startswith("Put right all")).click()
    dialog.refresh()
    assert not scene.calc_failed
    history.undo()
    dialog.refresh()
    dialog.show()
    dialog.close()
    assert scene.calc_failed == frozenset(), "gone with the window"


def test_a_piece_has_a_concrete_and_a_cover_of_its_own(model) -> None:  # noqa: F811
    scene, history = model
    history.execute(calc_criteria.keep(scene, Criteria()))
    made = bim_link.BimCommand(lambda link, _s: [link.run(
        "beam_create", start=[x, 30], end=[x + 5, 30],
        level=link.levels()[0]["id"])["id"] for x in (0, 20)])
    _do(model, made)
    one, other = made.result
    _do(model, rebar_code.typical(scene, [one, other], ("beam",)))
    dialog = calc_dialogs.BarsDialog(_Views(scene, history), one)
    _choose(dialog, "Concrete", "C40")
    _choose(dialog, "Aggressiveness", "III")
    c = calc_criteria.of(scene)
    assert (c.grade("beam", one), c.grade("beam", other)) == (40, 25)
    covers = [{s.set["cover"] for s in bar_sets(scene.bim, [n])}
              for n in (one, other)]
    assert covers == [{.040}, {.030}], "its bars alone follow"
    _choose(dialog, "Concrete", "C25")          # not in class III
    assert calc_criteria.of(scene).grade("beam", one) == 40
    assert "Table 7.1" in dialog.wrong.text()


def test_the_bars_of_a_piece_are_changed_by_hand(model) -> None:  # noqa: F811
    scene, history = model
    history.execute(calc_criteria.keep(scene, Criteria()))
    made = bim_link.BimCommand(lambda link, _s: link.run(
        "beam_create", start=[0, 30], end=[5, 30],
        level=link.levels()[0]["id"])["id"])
    _do(model, made)
    dialog = calc_dialogs.BarsDialog(_Views(scene, history), made.result)
    assert "no bars yet" in _says(dialog)
    _do(model, rebar_code.typical(scene, [made.result], ("beam",)))
    dialog.refresh()

    def first():
        return bar_sets(scene.bim, [made.result])[0]
    _choose(dialog, "Bar", "16 mm")
    assert first().diameter == .016
    many = _named(dialog, QLineEdit, "How many")[0]
    many.setText("3")
    many.editingFinished.emit()
    assert first().set["layout"]["Longitudinal"]["count"] == 3
    n = len(bar_sets(scene.bim, [made.result]))
    dialog.refresh()
    next(b for b in dialog.findChildren(calc_dialogs.QWidget)
         if b.accessibleName() == "Remove").click()
    assert len(bar_sets(scene.bim, [made.result])) == n - 1
