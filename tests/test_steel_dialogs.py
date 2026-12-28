# SPDX-License-Identifier: GPL-3.0-or-later
"""The windows of the steel structure (views/steel_dialogs.py), against the
real engine."""
from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QComboBox, QLabel, QLineEdit,
                               QTableWidget)

from core import bim_link
from tests.test_bim_phases import _named, _press, _Window
from tests.test_steel_code import _Frame, real
from views import steel_dialogs

pytestmark = real


class _Views(_Window):
    def __init__(self, scene, history) -> None:
        super().__init__(scene, history)
        self.viewport.notify_scene_changed = lambda: None

    def shown_viewports(self):
        return []


def _select(frame, *names) -> None:
    frame.scene.selection.clear()
    frame.scene.selection.update(
        frame.link.shown[frame.link.id_of(frame.ids[n])].group for n in names)


def _choose(dialog, name: str, text: str) -> None:
    box = _named(dialog, QComboBox, name)[0]
    k = next(k for k in range(box.count()) if text in box.itemText(k))
    box.activated.emit(k)
    dialog.refresh()


def _type(dialog, name: str, text: str) -> None:
    edit = _named(dialog, QLineEdit, name)[0]
    edit.setText(text)
    edit.editingFinished.emit()
    dialog.refresh()


def _says(dialog) -> str:
    return " ".join(w.text() for w in dialog.findChildren(QLabel))


def test_a_joint_is_chosen_changed_and_made() -> None:
    f = _Frame()
    dialog = steel_dialogs.JointsDialog(_Views(f.scene, f.history))
    assert "Select the steel beams first" in _says(dialog)
    _select(f, "v1")
    dialog.refresh()
    assert "W360x51" in _says(dialog)
    _choose(dialog, "Kind of joint", "Flexible End Plate")
    assert _named(dialog, QLineEdit, "Plate thickness")[0].text() in (
        "6.3 mm", "6,3 mm")
    # By hand it is no more the standard's, and too near an edge is told.
    _type(dialog, "Row to row", "45")
    assert "6.3.9" in _says(dialog)
    _type(dialog, "Row to row", "75")
    _type(dialog, "Plate thickness", "8")
    _type(dialog, "Vd", "120")
    _press(dialog, "Make the connections")
    dialog.refresh()
    made = f.link.query("steel_list")["joints"]
    assert len(made) == 2 and "Made: 2" in _says(dialog)
    got = f.link.query("element_get", id=made[0]["id"])["params"]
    assert abs(got["params"]["thickness"] - .008) < 1e-9
    assert (got["spec"]["forces"]["v"], got["spec"].get("standard")) == (
        120.0, None)
    # Again: they are there; and in their place.
    _press(dialog, "Make the connections")
    dialog.refresh()
    assert "has a connection already" in _says(dialog)
    _named(dialog, QCheckBox, "In the place of the ones there are")[0].click()
    _choose(dialog, "Kind of joint", "Shear Tab")
    _press(dialog, "Make the connections")
    dialog.refresh()
    kinds = {j["kind"] for j in f.link.query("steel_list")["joints"]}
    assert kinds == {"fin_plate"}


def test_joints_made_are_changed_together() -> None:
    f = _Frame()
    made, _ = f.connect("clip", "v1")
    f.scene.selection.clear()
    f.scene.selection.update(f.link.shown[i].group for i in made)
    dialog = steel_dialogs.JointsDialog(_Views(f.scene, f.history))
    assert "LCPP 30-B" in _says(dialog)
    _type(dialog, "Rows of bolts", "2")
    for i in made:
        got = f.joint(i)
        assert got["params"]["params"]["rows"] == 2
        assert "standard" not in got["params"]["spec"]
    assert "changed by hand" in _says(dialog)
    f.history.undo()
    assert f.joint(made[0])["params"]["params"]["rows"] == 3
    # One that finds nothing to go on says why.
    f.run(bim_link.BimCommand(lambda link, _s: link.run(
        "elements_delete", ids=[f.ids["c1"]])))
    dialog.refresh()
    lost = [i for i in made if f.joint(i)["derived"]["warning"]]
    assert len(lost) == 1


def test_a_beam_that_changed_gets_its_joints_again() -> None:
    f = _Frame()
    made, _ = f.connect("clip", "v1")

    def grow(link, _scene):
        link.run("profile_import", series="W", designations=["W530x92"])
        kind = link.run("profile_type_create", category="beam",
                        profile="W530x92")["id"]
        link.run("elements_set_type", ids=[f.ids["v1"]], type=kind)
    f.run(bim_link.BimCommand(grow))
    f.scene.selection.clear()
    f.scene.selection.update(f.link.shown[i].group for i in made)
    dialog = steel_dialogs.JointsDialog(_Views(f.scene, f.history))
    assert "2 with the sizes of another profile: W360x51" in _says(dialog)
    _press(dialog, "Make again for the profile there is")
    dialog = steel_dialogs.JointsDialog(dialog._window)
    assert "another profile" not in _says(dialog)
    assert "LCPP 40-C" in _says(dialog)


def test_why_a_joint_does_not_go_is_told_before() -> None:
    f = _Frame()
    f.run(bim_link.BimCommand(lambda link, _s: link.run(
        "elements_delete", ids=[f.ids["c0"], f.ids["c1"], f.ids["up"]])))
    _select(f, "v1", "concrete")
    dialog = steel_dialogs.JointsDialog(_Views(f.scene, f.history))
    says = _says(dialog)
    assert "Of the selected, not of steel: 1" in says
    assert "It does not go on W360x51 there: nothing there takes it" in says
    # The flexible end plate of the manual is out of 6.3.12, and it is told.
    f = _Frame()
    _select(f, "v1")
    dialog = steel_dialogs.JointsDialog(_Views(f.scene, f.history))
    _choose(dialog, "Kind of joint", "Flexible End Plate")
    assert "6.3.12" in _says(dialog) and "LCHE 30-B is so" in _says(dialog)


def test_joints_without_a_drawing_are_in_the_window_of_the_list() -> None:
    f = _Frame()
    f.connect("shear_tab", "v1")
    f.run(bim_link.BimCommand(lambda link, _s: link.run(
        "elements_delete", ids=[f.ids["c1"]])))
    dialog = steel_dialogs.SteelListDialog(_Views(f.scene, f.history))
    assert "nothing is drawn of them: nothing there takes it (1)" in _says(
        dialog)
    _press(dialog, "Select them")
    assert len(f.scene.selection) == 1


def test_a_column_gets_anchors_and_not_bolts() -> None:
    f = _Frame()
    _select(f, "c0")
    dialog = steel_dialogs.JointsDialog(_Views(f.scene, f.history))
    _press(dialog, "Make the connections")
    made = f.link.query("steel_list")["joints"]
    spec = f.link.query("element_get", id=made[0]["id"])["params"]["spec"]
    assert (spec["bolts"], spec["standard"]) == (
        "ASTM A36", steel_dialogs.steel_code.SPACED)


def test_the_list_is_shown_and_saved(tmp_path) -> None:
    f = _Frame()
    f.connect("base_fixed", "c0", "c1")
    f.connect("shear_tab", "v1")
    dialog = steel_dialogs.SteelListDialog(_Views(f.scene, f.history))
    assert "Total:" in _says(dialog)
    tables = dialog.findChildren(QTableWidget)
    assert len(tables) == 4, "profiles, plates, bolts and the summary"
    path = tmp_path / "list.csv"
    dialog.write(str(path))
    text = path.read_text(encoding="utf-8-sig")
    assert "W360x51" in text and "HP310x93 (H)" in text and ";" in text


def test_drawings_open_on_their_sheet() -> None:
    f = _Frame()
    f.connect("base_fixed", "c0", "c1")
    f.connect("shear_tab", "v1")
    made = f.run(bim_link.BimCommand(lambda link, _s: link.run(
        "steel_drawings_create")))
    assert len(made["views"]) == 4 and made["sheets"]
    kinds = {v["category"] for v in f.link.query("views_list")
             if v["id"] in made["views"]}
    assert kinds == {"drafting"}
