import argparse
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m app.main", description="Unreal Localization Tool (GUI)")
    ap.add_argument("--control", action="store_true", help="open the authenticated loopback control channel (127.0.0.1)")
    ap.add_argument("--control-file", help="discovery file path (default: per-user runtime dir)")
    ap.add_argument("--open", metavar="PATH", help="open a folder or file at startup")
    ap.add_argument("--screenshot", metavar="PNG", help="render the window to PNG and exit (smoke test / docs)")
    ap.add_argument("--size", default="1100x720")
    args, qt_args = ap.parse_known_args(sys.argv[1:] if argv is None else argv)
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print("The GUI needs PySide6: pip install -r requirements-gui.txt\nCLI only: python -m app.cli list", file=sys.stderr)
        return 2
    from app.ui.main_window import MainWindow
    app = QApplication.instance() or QApplication([sys.argv[0], *qt_args])
    win = MainWindow(); w, h = (int(x) for x in args.size.split("x")); win.resize(w, h); win.show()
    # B-tasks add: --open handling, --control (Control + dispatcher), --screenshot after open + wait_idle
    if args.screenshot:
        app.processEvents()
        ok = win.grab().save(args.screenshot)
        return 0 if ok else 1
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
