"""Hidden smoke test for the actual frozen GUI. No external fixtures are required."""

from __future__ import annotations

import csv
import sys
import tempfile
import time
import traceback
from pathlib import Path

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from .align import Box
from .coordinates import Coordinates
from .export import copy_photo, write_csv
from .help import Help
from .photos import DEMO, discover


def check(app, ui, paths=()):
    """Exercise the native widgets, ranking, decoder imports and non-destructive export.

    Return zero for success. Other exit codes identify the last stage attempted.
    Extra command line paths are decoded read-only and are never written back.
    """
    errors = []
    original_hook = sys.excepthook

    def on_error(*args):
        errors.append(args)
        if sys.stderr is not None:
            traceback.print_exception(*args)

    def wait(test, seconds=20):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            app.processEvents()
            if errors:
                raise RuntimeError("Qt callback failed")
            if test():
                return
            time.sleep(0.006)
        raise TimeoutError("GUI did not settle")

    def expect(ok):
        if not ok:
            raise RuntimeError("Smoke check failed")

    def ranked():
        return ui.rank and ui.photo.surface and not ui.running

    stage = 10
    try:
        sys.excepthook = on_error
        ui.setAttribute(Qt.WA_DontShowOnScreen, True)
        ui.resize(1150, 740)
        ui.show()
        app.processEvents()
        expect(not ui.grab().isNull())
        stage = 11
        import pi_heif
        import rawpy

        expect(pi_heif.libheif_info()["decoders"] and rawpy.libraw_version)
        stage = 12
        QTest.mouseClick(ui.welcome.sample, Qt.LeftButton)
        wait(ranked)
        expect(ui.rank.best.key == DEMO[3] and len(ui.rank.valid) == 6)
        stage = 13
        view = ui.photo
        area = view.display(Box(735, 246, 166, 158))
        start, end = area.topLeft().toPoint(), area.bottomRight().toPoint()
        QTest.mousePress(view, Qt.LeftButton, pos=start)
        QTest.mouseMove(view, end)
        QTest.mouseRelease(view, Qt.LeftButton, pos=end)
        wait(ranked)
        expect(ui.rank.best.key == DEMO[1])
        stage = 14
        QTest.mouseClick(ui.comp_btn, Qt.LeftButton)
        wait(lambda: ui.comparing and ui.compare.right.view.surface)
        ui.actual_btn.click()
        expect(ui.compare.left.view.z == ui.compare.right.view.z == 1)
        other = ui.compare.right.view.surface
        for widget in (ui, ui.list, ui.compare.right.view):
            QTest.keyPress(widget, Qt.Key_B)
            expect(ui.compare.right.view.surface is ui.compare.left.view.surface)
            QTest.keyRelease(widget, Qt.Key_B)
            expect(ui.compare.right.view.surface is other)
        QTest.mousePress(ui.peek_btn, Qt.LeftButton)
        expect(ui.compare.right.view.surface is ui.compare.left.view.surface)
        QTest.mouseRelease(ui.peek_btn, Qt.LeftButton)
        expect(ui.compare.right.view.surface is other)
        ui.full_btn.click()
        wait(ranked)
        stage = 15
        if getattr(sys, "frozen", False):
            notice = (Path(__file__).resolve().parents[1] / "NOTICE.txt").read_text(
                encoding="utf-8"
            )
            expect("Morffew" in notice and "GNU LESSER GENERAL PUBLIC LICENSE" in notice)
            expect("GPL-3.0-only" in notice and "GNU GENERAL PUBLIC LICENSE" in notice)
            expect("https://github.com/yttt50/FocusPick" in notice)
        coord = Coordinates(ui, ui.photo.surface.size, ui.photo.box, 16)
        expect(coord.ok.isEnabled() and coord.box() == ui.photo.box)
        coord.fields[0].setValue(coord.fields[0].maximum())
        expect(not coord.ok.isEnabled())
        coord.close()
        help_page = Help(ui)
        expect("MTF50" in help_page.body.toPlainText())
        expect("GPL-3.0-only" in help_page.body.toPlainText())
        help_page.close()
        stage = 16
        with tempfile.TemporaryDirectory(prefix="FocusPick-") as folder:
            tmp = Path(folder)
            for i in [0, 1, 3]:
                p = tmp / f"测试 {i}.png"
                Image.fromarray(ui.cache.load(DEMO[i]).rgb).save(p)
            ui._home()
            ui.import_paths([folder])
            wait(lambda: ui.photo.surface and len(ui.keys) == 3)
            ui.choose_box(Box(421, 190, 170, 150))
            wait(ranked)
            win = ui.rank.best
            expect(Path(win.key).name == "测试 3.png")
            stage = 17
            dest = copy_photo(win, folder)
            expect(str(dest) != win.key and dest.read_bytes() == Path(win.key).read_bytes())
            saved = write_csv(ui.rank, tmp / "结果.csv")
            with saved.open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))
            expect(len(rows) == 4 and rows[1][1] == Path(win.key).name)
            ui._home()
            stage = 20
            sample = str(tmp / "竖拍 90.jpg")
            exif = Image.Exif()
            exif[274] = 6
            Image.fromarray(ui.cache.load(DEMO[0]).rgb).save(sample, quality=92, exif=exif)
            area = Box(315, 215, 179, 217)
            crop = ui.cache.sample(sample, lambda size: area)
            normal = ui.cache.load(sample)
            expect(crop.source_size == normal.size == (1024, 1280))
            expect((crop.rgb == area.crop(normal.rgb)).all())
            ui.cache.clear()
        if paths:
            stage = 18
            files, skipped = discover(paths)
            expect(files and not skipped)
            for key in files:
                f = ui.cache.load(key)
                expect(f.rgb.ndim == 3 and f.rgb.shape[-1] == 3 and min(f.size) > 0)
                ui.cache.clear()
                app.processEvents()
        stage = 19
        expect(not errors)
        return 0
    except Exception:
        if sys.stderr is not None:
            traceback.print_exc()
            print("Failed stage", stage, file=sys.stderr)
        return stage
    finally:
        ui.close()
        app.processEvents()
        sys.excepthook = original_hook
