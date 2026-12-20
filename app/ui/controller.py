"""Controller: owns the file model and talks to the registry (always through the module attribute `registry.run`)."""
import threading
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from PySide6.QtCore import QCoreApplication, QObject, QRunnable, Qt, QThread, QThreadPool, Signal

from app.agent import commands, registry
from app.agent.registry import CommandError
from app.agent.cli_text import render_command
from app.core.convert import output_path_for
from app.core.plan import plan_outputs
from app.ui import theme as themes
from app.ui import workers
from app.ui.dropzone import classify
from app.ui.file_model import FileEntry, FileFilterProxy, FileModel, counts, run_summary, summary_text
from app.ui.settings import push_recent


@dataclass
class Options:
    output_mode: str = "beside"     # "beside" | "folder"
    output_dir: str = ""
    skip_errors: bool = True
    overwrite: bool = False


def _bool(v, default):
    return default if v is None else (v if isinstance(v, bool) else str(v).lower() == "true")


def diff_lines(diff) -> list:
    """Header + `+ key` / `~ key (fields)` / `- key` lines for a diff.preview result (or {"error": msg})."""
    if not diff:
        return []
    if "error" in diff:
        return [f"Could not compare: {diff['error']}"]
    a, r, c = diff["added"], diff["removed"], diff["changed"]
    if not diff["exists"]:
        return [f"No existing file: all {a['count']:,} rows are new"] + [f"+ {k}" for k in a["keys"]]
    head = f"{a['count']} new · {c['count']} changed · {r['count']} removed · {diff['unchanged']:,} unchanged"
    return ([head] + [f"+ {k}" for k in a["keys"]] + [f"~ {i['key']} ({', '.join(i['fields'])})" for i in c["items"]]
            + [f"- {k}" for k in r["keys"]])


class _RunSignals(QObject):
    fileDone = Signal(object)
    failed = Signal(str)
    finished = Signal(bool)     # stopped


class _RunJob(QRunnable):
    def __init__(self, requests, stop, sig):
        super().__init__()
        self.requests, self.stop, self.sig = requests, stop, sig

    def run(self):
        stopped = False
        try:
            for cmd, args in self.requests:
                if self.stop.is_set():
                    stopped = True
                    break
                try:
                    if cmd == "convert.file":
                        try:
                            r = registry.run(cmd, args)
                            res = {"input": r["input"], "output": r["output"], "ok": True, "rows": r["rows"], "warnings": r["warnings"]}
                        except CommandError as exc:
                            res = {"input": args["input"], "output": "", "ok": False, "error": {"code": exc.code, "message": exc.message}}
                        self.sig.fileDone.emit(res)
                    else:
                        with commands.batch_progress(lambda i, n, res: (self.sig.fileDone.emit(res), not self.stop.is_set())[1]):
                            out = registry.run(cmd, args)
                        if out.get("stopped"):
                            stopped = True
                            break
                except CommandError as exc:
                    where = args.get("output_dir") or args.get("folder") or str(Path(args.get("input", "")).parent)
                    self.sig.failed.emit(f"Could not write to {where}: {exc.message}")
        finally:
            self.sig.finished.emit(stopped)


class Controller(QObject):
    changed = Signal()
    busyChanged = Signal(bool)
    message = Signal(str, int)
    runProgress = Signal(int, int)
    focusChanged = Signal(object)
    runFinished = Signal(dict)
    fileDone = Signal(object)
    needConfirm = Signal(int)
    previewLoaded = Signal(object, bool)   # file.preview result, append
    previewFailed = Signal(str)
    previewCleared = Signal()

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
        self._stop = threading.Event()
        self._run_sig = None
        self._results: list = []
        self._run_total = 0
        self._diffs: dict = {}
        self._gen = 0               # bumped on every non-additive open: late results of an older open are dropped
        self._was_busy = False
        self.preview_active = False  # the Preview dock is visible
        self._pgen = 0               # bumped per preview request: late results are dropped
        self.preview_path = ""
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
        self._diffs.clear()     # files may have changed on disk since the last look
        if not add:
            self._gen += 1
            self.model.clear_all()
            self.sources, self.focus, self.log, self.last_summary = [], None, [], ""
            self._clear_preview()
        self.banner = ""
        self.proxy.set_bulk(True)
        for p in ok:
            if p not in self.sources:
                self.sources.append(p)
            if Path(p).is_dir():
                self.settings.setValue("last_folder", p)
                self._bump(1)
                self.phase = "scanning"
                workers.call_async("scan.folder", {"folder": p}, lambda r, e, p=p, g=self._gen: self._scanned(p, r, e, g))
            else:
                self.settings.setValue("last_folder", str(Path(p).parent))
                self._add_pending([FileEntry(path=p, rel=Path(p).name, root=str(Path(p).parent),
                                             kind=Path(p).suffix.lower()[1:])])
            push_recent(self.settings, p)
        if self.pending == 0 and not self._run_active:
            self.proxy.set_bulk(False)
        self.changed.emit()
        return True

    def refresh(self):
        if self.phase == "converting" or not self.sources:
            return False
        self._keep = {p: e.checked for p, e in self.model.entries.items()}
        return self.open_paths(list(self.sources), add=False)

    def _stale(self, gen):
        if gen == self._gen:
            return False
        self._bump(-1)
        self._maybe_loaded()
        return True

    def _scanned(self, folder, result, error, gen=None):
        if gen is not None and self._stale(gen):
            return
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
            workers.call_async("validate.file", {"path": e.path}, lambda r, err, e=e, g=self._gen: self._validated(e, r, err, g))
        self.changed.emit()

    def recheck(self, entry):
        """Row menu Re-check: validate this file again."""
        if self.phase == "converting" or entry.path not in self.model.entries:
            return
        entry.state, entry.diff = "pending", None
        self._diffs = {k: v for k, v in self._diffs.items() if k[0] != entry.path}
        self.model.refresh(entry)
        self._bump(1)
        workers.call_async("validate.file", {"path": entry.path}, lambda r, err, g=self._gen: self._validated(entry, r, err, g))
        self.changed.emit()

    def _validated(self, e, result, error, gen=None):
        if gen is not None and self._stale(gen):
            return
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
        if self.focus is e:
            self.request_diff(e)
            self.focusChanged.emit(e)
        self._maybe_loaded()
        self.changed.emit()

    def _maybe_loaded(self):
        if self.pending > 0:
            return
        self._keep = {}
        self._flag_collisions()
        if not self._run_active:
            self.proxy.set_bulk(False)
        if self.phase in ("scanning", "checking"):
            self.phase = "loaded" if self.model.entries else "empty"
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
        return str(Path(o.output_dir).expanduser() / PurePosixPath(entry.rel).parent)

    def refresh_outputs(self, entry=None):
        for e in ([entry] if entry else list(self.model.entries.values())):
            out, _ = output_path_for(e.path, self.output_dir_for(e))
            e.output, e.output_exists = str(out), out.is_file()
            if entry is None:
                self.model.refresh(e)
        if entry is None:
            self._flag_collisions()

    def _flag_collisions(self):
        """Mark every entry whose output path is also the output of another entry (core plan_outputs paths)."""
        es = list(self.model.entries.values())
        o = self.options
        folder_mode = o.output_mode == "folder" and bool(o.output_dir)
        plan = plan_outputs([{"path": e.path, "rel": e.rel} for e in es], o.output_dir if folder_mode else None)
        groups: dict = {}
        for e, p in zip(es, plan):
            groups.setdefault(str(Path(p["output"]).resolve()), []).append(e)
        for members in groups.values():
            for e in members:
                other = next((m.rel for m in members if m is not e), "") if len(members) > 1 else ""
                if other != e.collision:
                    e.collision = other
                    self.model.refresh(e)

    def convert_requests(self, entries=None) -> list:
        o = self.options
        picked = [e for e in (self.model.checked_entries() if entries is None else entries)
                  if not (o.skip_errors and e.state == "error") and not e.collision and (o.overwrite or not e.output_exists)]
        picked.sort(key=lambda e: e.rel)
        roots: dict = {}
        for e in picked:
            roots.setdefault(e.root, []).append(e)
        folder_mode = o.output_mode == "folder" and bool(o.output_dir)
        ow = {"overwrite": True} if o.overwrite else {}
        reqs = []
        for root, es in roots.items():
            if len(es) == 1:
                d = self.output_dir_for(es[0])
                reqs.append(("convert.file", {"input": es[0].path, **({"output_dir": d} if d else {}), **ow}))
            else:
                reqs.append(("convert.batch", {"folder": root, "targets": [e.path for e in es],
                                               **({"output_dir": o.output_dir} if folder_mode else {}), **ow}))
        return reqs

    def command_text(self) -> str:
        return "\n".join(render_command(c, a) for c, a in self.convert_requests())

    def file_command(self, entry) -> str:
        """Command text for converting just this file (options ignored except output location)."""
        d = self.output_dir_for(entry)
        return render_command("convert.file", {"input": entry.path, **({"output_dir": d} if d else {})})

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
        if self.focus is not None:
            self.request_diff(self.focus)
        self.focusChanged.emit(self.focus)
        self.refresh_preview()

    # ---- run / stop
    def convert(self, confirmed=False, only=None) -> bool:
        """only: convert just this entry (row menu); otherwise every checked entry."""
        if self.phase == "converting":
            return False
        reqs = self.convert_requests([only] if only is not None else None)
        if not reqs:
            if any(e.collision for e in (self.model.checked_entries() if only is None else [only])):
                self.message.emit("Some files would write to the same output. Rename them or pick another output folder.", 6000)
            elif self.model.checked_entries() or only is not None:
                self.message.emit("Outputs already exist. Turn on Overwrite existing files to replace them.", 5000)
            else:
                self.message.emit("Nothing selected.", 4000)
            return False
        o = self.options
        if o.output_mode == "folder" and not o.output_dir:
            self.message.emit("Choose an output folder first.", 4000)
            return False
        if o.overwrite and not confirmed:
            pool = [only] if only is not None else self.model.checked_entries()
            n = sum(e.output_exists for e in pool if not (o.skip_errors and e.state == "error"))
            if n:
                self.needConfirm.emit(n)
                return False
        self.phase, self._run_active = "converting", True
        self.proxy.set_bulk(True)
        self.model.locked = True
        self.banner, self.log, self._results, self.last_summary = "", [], [], ""
        self._run_total = sum(len(a.get("targets", [None])) for _, a in reqs)
        self._stop.clear()
        sig = self._run_sig = _RunSignals()
        sig.fileDone.connect(self._file_done, Qt.QueuedConnection)
        sig.failed.connect(self._run_failed, Qt.QueuedConnection)
        sig.finished.connect(self._run_finished, Qt.QueuedConnection)
        self._bump(0)   # emits busyChanged(True)
        QThreadPool.globalInstance().start(_RunJob(reqs, self._stop, sig))
        self.changed.emit()
        return True

    def stop(self):
        self._stop.set()

    def _entry_for(self, path):
        e = self.model.entries.get(path)
        if e is None:
            real = str(Path(path).resolve())
            e = next((x for x in self.model.entries.values() if str(Path(x.path).resolve()) == real), None)
        return e

    def _file_done(self, res):
        self._results.append(res)
        e = self._entry_for(res["input"])
        msg = "Done"
        if e is not None:
            if res["ok"]:
                e.state, e.failure = "done", ""
                e.rows = res.get("rows", e.rows)
            else:
                msg = res["error"]["message"]
                e.state, e.failure = "failed", msg
            self.model.refresh(e)
        elif not res["ok"]:
            msg = res["error"]["message"]
        self.log.append({"file": e.rel if e else res["input"], "ok": res["ok"], "message": msg if not res["ok"] else "Done"})
        self.runProgress.emit(len(self._results), self._run_total)
        self.fileDone.emit(res)
        self.changed.emit()

    def _run_failed(self, text):
        self.banner = text
        self.message.emit(text, 8000)

    def _run_finished(self, stopped):
        self.phase, self._run_active = "done", False
        self.proxy.set_bulk(False)
        self.model.locked = False
        self.last_summary = run_summary(self._results) + (" Stopped." if stopped else "")
        self._diffs.clear()
        self.refresh_outputs()
        failed = sum(not r["ok"] for r in self._results)
        self.runFinished.emit({"converted": len(self._results) - failed, "failed": failed, "stopped": bool(stopped)})
        self._bump(0)
        if self.focus is not None:
            self.request_diff(self.focus)
        self.changed.emit()

    # ---- diff
    def request_diff(self, entry):
        if entry.state in ("pending",):
            return
        d = self.output_dir_for(entry)
        key = (entry.path, d)
        if key in self._diffs:
            entry.diff = self._diffs[key]
            return
        params = {"input": entry.path, "limit": 200, **({"output_dir": d} if d else {})}
        self._bump(1)

        gen = self._gen

        def done(result, error):
            if gen != self._gen:
                self._bump(-1)
                return
            entry.diff = {"error": error.message} if error is not None else result
            self._diffs[key] = entry.diff
            self._bump(-1)
            if self.focus is entry:
                self.focusChanged.emit(entry)
            self.changed.emit()
        workers.call_async("diff.preview", params, done)

    # ---- preview (read-only source text of the focused file, only while the Preview dock is visible)
    def set_preview_active(self, on):
        if bool(on) == self.preview_active:
            return
        self.preview_active = bool(on)
        if on:
            self.refresh_preview()
        else:
            self._pgen += 1     # nothing visible to update: drop in-flight results

    def _clear_preview(self):
        self._pgen += 1
        self.preview_path = ""
        self.previewCleared.emit()

    def refresh_preview(self):
        """Re-read the focused file (or show the empty state)."""
        if not self.preview_active:
            return
        if self.focus is None:
            self._clear_preview()
        else:
            self.request_preview(self.focus.path)

    def request_preview(self, path, start_line=1):
        append = start_line > 1
        self._pgen += 1
        gen = self._pgen
        if not append:
            self.preview_path = path
        self._bump(1)

        def done(result, error):
            self._bump(-1)
            if gen != self._pgen:
                return
            if error is not None:
                self.previewFailed.emit(error.message)
            else:
                self.previewLoaded.emit(result, append)
        workers.call_async("file.preview", {"path": path, **({"start_line": start_line} if append else {})}, done)

    def load_more_preview(self, start_line):
        if self.preview_path:
            self.request_preview(self.preview_path, start_line)
