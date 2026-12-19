"""Controller: owns the file model and talks to the registry (always through the module attribute `registry.run`)."""
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from PySide6.QtCore import QCoreApplication, QObject, QThread, Signal

import app.agent.commands  # noqa: F401  (registers the commands)
from app.agent.cli_text import render_command
from app.core.convert import output_path_for
from app.ui import theme as themes
from app.ui import workers
from app.ui.dropzone import classify
from app.ui.file_model import FileEntry, FileFilterProxy, FileModel, counts, summary_text
from app.ui.settings import push_recent


@dataclass
class Options:
    output_mode: str = "beside"     # "beside" | "folder"
    output_dir: str = ""
    skip_errors: bool = True
    overwrite: bool = False


def _bool(v, default):
    return default if v is None else (v if isinstance(v, bool) else str(v).lower() == "true")


class Controller(QObject):
    changed = Signal()
    busyChanged = Signal(bool)
    message = Signal(str, int)
    runProgress = Signal(int, int)
    focusChanged = Signal(object)
    runFinished = Signal(dict)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.model = FileModel(themes.load_theme(), self)
        self.proxy = FileFilterProxy(self)
        self.proxy.setSourceModel(self.model)
        st = settings
        self.options = Options(str(st.value("output_mode", "beside") or "beside"), str(st.value("output_dir", "") or ""),
                               _bool(st.value("skip_errors"), True), _bool(st.value("overwrite"), False))
        self.model.overwrite = self.options.overwrite
        self.phase = "empty"        # empty | scanning | checking | loaded | converting | done
        self.pending = 0            # outstanding async jobs
        self.focus: FileEntry | None = None
        self.log: list = []
        self.last_summary = ""
        self.banner = ""
        self.sources: list = []     # paths last opened (for refresh)
        self._keep: dict = {}       # path -> checked, applied after a refresh
        self._run_active = False
        self._was_busy = False
        self.model.itemChanged.connect(lambda _i: self.changed.emit())

    # ---- state
    def is_busy(self) -> bool:
        return self.pending > 0 or self._run_active

    def _bump(self, delta):
        self.pending += delta
        busy = self.is_busy()
        if busy != self._was_busy:
            self._was_busy = busy
            self.busyChanged.emit(busy)

    def counts(self) -> dict:
        return counts(self.model.entries.values())

    def summary(self) -> str:
        return summary_text(self.model.entries.values(), self.options.skip_errors)

    def wait_idle(self, timeout_ms=10000) -> bool:
        import time
        end = time.monotonic() + timeout_ms / 1000
        while True:
            QCoreApplication.processEvents()
            if not self.is_busy():
                QCoreApplication.processEvents()
                return True
            if time.monotonic() > end:
                return False
            QThread.msleep(5)

    # ---- open / scan / validate
    def open_paths(self, paths, add=False):
        if self.phase == "converting":
            self.message.emit("Can't open files while converting", 4000)
            return False
        ok, bad = classify([str(p) for p in paths])
        if bad:
            self.message.emit(f"Ignored {bad} unsupported item{'s' * (bad != 1)}", 5000)
        if not ok:
            return False
        if not add:
            self.model.clear_all()
            self.sources, self.focus, self.log, self.last_summary = [], None, [], ""
        self.banner = ""
        for p in ok:
            if p not in self.sources:
                self.sources.append(p)
            if Path(p).is_dir():
                self.settings.setValue("last_folder", p)
                self._bump(1)
                self.phase = "scanning"
                workers.call_async("scan.folder", {"folder": p}, lambda r, e, p=p: self._scanned(p, r, e))
            else:
                self.settings.setValue("last_folder", str(Path(p).parent))
                self._add_pending([FileEntry(path=p, rel=Path(p).name, root=str(Path(p).parent),
                                             kind=Path(p).suffix.lower()[1:])])
            push_recent(self.settings, p)
        self.changed.emit()
        return True

    def refresh(self):
        if self.phase == "converting" or not self.sources:
            return False
        self._keep = {p: e.checked for p, e in self.model.entries.items()}
        return self.open_paths(list(self.sources), add=False)

    def _scanned(self, folder, result, error):
        if error is not None:
            self.banner = f"Something went wrong: {error.message}"
            self.message.emit(self.banner, 8000)
        elif not result["files"]:
            self.banner = f"No .csv or .po files found in {folder}."
        else:
            self._add_pending([FileEntry(path=f["path"], rel=f["rel"], root=folder, kind=f["kind"]) for f in result["files"]])
        self._bump(-1)
        self._maybe_loaded()

    def _add_pending(self, entries):
        entries = [e for e in entries if e.path not in self.model.entries]
        for e in entries:
            if e.path in self._keep:
                e.checked = self._keep[e.path]
        self.model.add_entries(entries)
        if entries:
            self.phase = "checking"
        for e in entries:
            self._bump(1)
            workers.call_async("validate.file", {"path": e.path}, lambda r, err, e=e: self._validated(e, r, err))
        self.changed.emit()

    def _validated(self, e, result, error):
        if error is not None:
            e.errors = [{"code": "bad_format", "message": error.message, "count": 0, "keys": []}]
            e.warnings, e.rows, e.state = [], 0, "error"
        else:
            e.rows, e.errors, e.warnings = result["rows"], result["errors"], result["warnings"]
            e.state = "error" if e.errors else "warn" if e.warnings else "ready"
        if e.state == "error" and e.path not in self._keep:
            e.checked = False
        self.refresh_outputs(e)
        self.model.refresh(e)
        self._bump(-1)
        self._maybe_loaded()
        self.changed.emit()

    def _maybe_loaded(self):
        if self.pending > 0:
            return
        self._keep = {}
        if self.phase in ("scanning", "checking"):
            self.phase = "loaded" if self.model.entries else "empty"
            if self.model.entries and self.focus is None:
                self.focus_path(min(self.model.entries.values(), key=lambda e: e.rel).path)
        self.changed.emit()

    # ---- options, requests, command text
    def set_options(self, opts):
        self.options = opts
        st = self.settings
        st.setValue("output_mode", opts.output_mode); st.setValue("output_dir", opts.output_dir)
        st.setValue("skip_errors", opts.skip_errors); st.setValue("overwrite", opts.overwrite)
        self.refresh_outputs()
        self.model.set_overwrite(opts.overwrite)
        self.changed.emit()

    def output_dir_for(self, entry):
        """None = beside the source; folder mode keeps the subfolder structure like convert.batch."""
        o = self.options
        if o.output_mode != "folder" or not o.output_dir:
            return None
        return str(Path(o.output_dir) / PurePosixPath(entry.rel).parent)

    def refresh_outputs(self, entry=None):
        for e in ([entry] if entry else list(self.model.entries.values())):
            out, _ = output_path_for(e.path, self.output_dir_for(e))
            e.output, e.output_exists = str(out), out.is_file()
            if entry is None:
                self.model.refresh(e)

    def convert_requests(self) -> list:
        o = self.options
        picked = [e for e in self.model.checked_entries()
                  if not (o.skip_errors and e.state == "error") and (o.overwrite or not e.output_exists)]
        picked.sort(key=lambda e: e.rel)
        roots: dict = {}
        for e in picked:
            roots.setdefault(e.root, []).append(e)
        folder_mode = o.output_mode == "folder" and bool(o.output_dir)
        reqs = []
        for root, es in roots.items():
            if len(es) == 1:
                d = self.output_dir_for(es[0])
                reqs.append(("convert.file", {"input": es[0].path, **({"output_dir": d} if d else {})}))
            else:
                reqs.append(("convert.batch", {"folder": root, "targets": [e.path for e in es],
                                               **({"output_dir": o.output_dir} if folder_mode else {})}))
        return reqs

    def command_text(self) -> str:
        return "\n".join(render_command(c, a) for c, a in self.convert_requests())

    # ---- selection / focus
    def select_all(self):
        self.model.set_checked(lambda e: True)
        self.changed.emit()

    def select_none(self):
        self.model.set_checked(lambda e: False)
        self.changed.emit()

    def select_ready(self):
        self.model.set_checked(lambda e: e.state in ("ready", "done"))
        self.changed.emit()

    def focus_path(self, path):
        self.focus = self.model.entries.get(path)
        self.focusChanged.emit(self.focus)
