"""Exercise the real QWidget flow in the offscreen test platform."""

import sys
import time
from pathlib import Path

import pytest
from PIL import Image
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QTimer, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from focuspick.align import Box
from focuspick.coordinates import Coordinates
from focuspick.photos import DEMO, decode
from focuspick.selfcheck import check
from focuspick.style import setup
from focuspick.window import MainWindow


@pytest.fixture(scope="module")
def app():
    app = QApplication.instance() or QApplication([])
    setup(app)
    yield app


@pytest.fixture
def ui(app, monkeypatch):
    exceptions = []

    def handler(kind, error, tb):
        exceptions.append(error)

    monkeypatch.setattr(sys, "excepthook", handler)
    win = MainWindow()
    win.resize(1180, 715)
    win.setAttribute(Qt.WA_DontShowOnScreen, True)
    win.show()
    app.processEvents()
    yield win
    win.close()
    app.processEvents()
    assert not exceptions, exceptions


def settle(condition):
    until = time.monotonic() + 20.0
    while time.monotonic() < until:
        QApplication.processEvents()
        if condition():
            return
        time.sleep(0.008)
    raise AssertionError("Timed out waiting for UI")


def wait_ranking(win):
    settle(lambda: win.rank and win.photo.surface and not win.running)


def drop(ui, *paths):
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(p)) for p in paths])
    drag = QDragEnterEvent(QPoint(120, 180), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
    QApplication.sendEvent(ui, drag)
    assert drag.isAccepted()
    e = QDropEvent(QPointF(120, 180), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
    QApplication.sendEvent(ui, e)
    assert e.isAccepted()


def test_packaged_smoke_sequence(app):
    assert check(app, MainWindow()) == 0


def test_drop_analyze_and_save(ui, tmp_path, monkeypatch):
    folder = tmp_path / "连拍 202"
    folder.mkdir()
    (folder / "00.jpg").write_bytes(b"bad data")
    for i in [1, 2, 3]:
        Image.fromarray(decode(DEMO[i])).save(folder / f"0{i}.jpg", quality=94)
    drop(ui, folder, folder / "01.jpg")
    settle(lambda: ui.photo.surface)
    assert ui.last_dir == str(folder) and len(ui.keys) == 4
    assert Path(ui.focus).name == "01.jpg"
    wanted = Box(420, 190, 170, 150)
    rect = ui.photo.display(wanted)
    hi, lo = rect.bottomRight().toPoint(), rect.topLeft().toPoint()
    QTest.mousePress(ui.photo, Qt.LeftButton, pos=hi)
    QTest.mouseMove(ui.photo, lo)
    QTest.mouseRelease(ui.photo, Qt.LeftButton, pos=lo)
    wait_ranking(ui)
    assert Path(ui.focus).name == "03.jpg" and ui.rank.skipped == 1
    assert abs(ui.request.area.x - wanted.x) <= 2
    ui.show_key(ui.rank.valid[1].key)
    wait_ranking(ui)
    assert ui.focus != ui.rank.best.key
    picked = folder / "03.jpg"
    original = picked.read_bytes()
    out = tmp_path / "selected"
    out.mkdir()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *args: str(out))
    for i in [1, 2]:
        QTest.mouseClick(ui.copy, Qt.LeftButton)
        settle(lambda: not ui.copying)
    assert ui.last_destination == str(out)
    assert (out / picked.name).read_bytes() == (out / "03 (2).jpg").read_bytes() == original
    assert original == picked.read_bytes()
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *a, **k: (str(out / "result.csv"), "CSV")
    )
    ui.csv.click()
    settle(lambda: "csv" not in ui.jobs.current)
    assert "03.jpg" in (out / "result.csv").read_text(encoding="utf-8-sig").splitlines()[1]
    ui.remove(ui.rank.best.key)
    wait_ranking(ui)
    assert len(ui.keys) == 3 and picked.read_bytes() == original
    ui.remove(ui.request.reference)
    settle(lambda: ui.photo.surface or ui.model.fail.get(ui.focus))
    assert ui.request is None and ui.rank is None


def test_coordinates_from_compare_and_manual_position(app, ui):
    ui.open_demo()
    wait_ranking(ui)
    ui.top_two()
    settle(lambda: ui.compare.right.view.surface)
    expected = Box(732, 249, 170, 150)
    outcome = []

    def edit():
        dlg = next(
            (w for w in app.topLevelWidgets() if isinstance(w, Coordinates) and w.isVisible()), None
        )
        if dlg is None:
            QTimer.singleShot(25, edit)
            return
        try:
            dlg.fields[0].setValue(1234)
            outcome.append(not dlg.ok.isEnabled())
            for control, value in zip(dlg.fields, expected):
                control.setValue(value)
            outcome.append(dlg.ok.isEnabled())
            dlg.ok.click()
        finally:
            if dlg.isVisible():
                dlg.reject()

    QTimer.singleShot(30, edit)
    ui.exact_box()
    settle(lambda: len(outcome) == 2)
    wait_ranking(ui)
    assert all(outcome) and ui.request.area == expected
    assert ui.focus == DEMO[1]
    key = next(k for k in ui.keys if k != ui.request.reference and k != ui.focus)
    ui.show_key(key)
    wait_ranking(ui)
    ui.manual_position()
    assert ui.manual
    target = ui.photo.display(ui.photo.box).center().toPoint() + QPoint(6, 5)
    QTest.mouseClick(ui.photo, Qt.LeftButton, pos=target)
    wait_ranking(ui)
    assert ui.rank.by_key[key].box == ui.request.manual[key]
    assert ui.focus == DEMO[1]
    ui.location.setCurrentIndex(1)
    wait_ranking(ui)
    assert not ui.request.manual and all(r.box == expected for r in ui.rank.valid)


def test_cancellation_reframe_and_close(ui):
    ui.open_demo()
    wait_ranking(ui)
    ui.choose_box(Box(721, 229, 163, 161))
    ui.stop_analysis()
    assert not ui.running and not ui.rank
    ui.redo()
    wait_ranking(ui)
    assert ui.focus == DEMO[1]
    ui.choose_box(Box(421, 190, 170, 150))
    ui.choose_box(Box(740, 259, 180, 154))
    wait_ranking(ui)
    assert ui.focus == DEMO[1]
    ui.choose_box(Box(421, 190, 170, 150))
    ui.restart.click()
    assert not ui.request and not ui.running and not ui.keys
    assert ui.welcome.isVisible() and not ui.photo.surface
