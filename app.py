"""FocusPick desktop entry point."""

import ctypes
import os
import sys

# These settings are per-process and keep CPU and memory headroom on laptops.
os.environ["OMP_NUM_THREADS"] = "3"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OPENCV_FOR_THREADS_NUM"] = "2"
os.environ["OPENCV_OPENCL_RUNTIME"] = "disabled"


def main():
    import cv2 as cv

    cv.setNumThreads(2)
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FocusPick.Desktop")
        except Exception:
            pass
    from PySide6.QtCore import QLibraryInfo, QTimer, QTranslator
    from PySide6.QtWidgets import QApplication

    from focuspick.style import setup
    from focuspick.window import MainWindow

    app = QApplication([sys.argv[0]])
    translator = QTranslator(app)
    if translator.load("qtbase_zh_CN", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(translator)
    setup(app)
    ui = MainWindow()
    args = sys.argv[1:]
    if args[:1] == ["--self-test"]:
        from focuspick.selfcheck import check

        return check(app, ui, args[1:])
    if sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
        try:
            dark = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(int(ui.winId()), 20, ctypes.byref(dark), 4)
        except Exception:
            pass
    ui.show()
    if args == ["--demo"]:
        QTimer.singleShot(0, ui.open_demo)
    elif args:
        QTimer.singleShot(
            0, lambda: ui.import_paths([os.path.abspath(f) for f in args if os.path.exists(f)])
        )
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
