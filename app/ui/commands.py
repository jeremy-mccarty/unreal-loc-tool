"""GUI-only registry commands (`ui.*`). All need_ctx: ctx is the MainWindow, so CLI/MCP never list or run them."""
import base64
import json
from dataclasses import asdict
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice

from app.agent.registry import CommandError, command
from app.ui.controller import Options

PATHS = {"type": "array", "items": {"type": "string"}, "description": "File or folder paths"}
WAIT = {"type": "boolean", "description": "Wait until background work finished (default true)"}
SHIFT = {"type": "boolean", "description": "Shift held (add instead of replace)"}
CHIPS = ["all", "csv_po", "po_csv", "attention"]
ALLOWED_ACTIONS = ("view_output", "view_details", "view_problems", "view_preview", "tab_details", "tab_changes", "zoom_in", "zoom_out",
                   "tab_preview", "wrap", "find_preview", "zoom_reset", "reset_layout", "select_all", "deselect_all", "select_ready", "refresh", "fullscreen")
WAIT_MS = 60000


def _wait(win, wait, ms=WAIT_MS):
    if wait and not win.controller.wait_idle(ms):
        raise CommandError("failed", f"timed out after {ms} ms waiting for the GUI to become idle")
    win.sync()


def _summary(win):
    win.sync()
    return {"counts": win.controller.counts(), "summary": win.output_panel.summary.text(), "phase": win.controller.phase}


def _entry(win, path):
    m = win.controller.model.entries
    if path in m:
        return m[path]
    for e in m.values():
        if e.rel == path or Path(e.path) == Path(path):
            return e
    raise CommandError("not_found", f"no such file in the list: {path}")


def _visible(win):
    p, n = win.controller.proxy, 0

    def walk(parent):
        nonlocal n
        for r in range(p.rowCount(parent)):
            i = p.index(r, 0, parent)
            if win.controller.model.entry_at(i) is not None:
                n += 1
            walk(i)
    walk(p.index(-1, -1))
    return n


def _details(win):
    d = win.details_panel
    return {"title": d.file_label.text() if win.controller.focus else "",
            "facts": {k: v.text() for k, v in d.facts.items()} if win.controller.focus else {},
            "issues": [d.issues.item(i).text() for i in range(d.issues.count())] if win.controller.focus else [],
            "changes": d.digest.text() if win.controller.focus else ""}


@command("ui.open", "GUI: open folders/files exactly like a drop or the Open dialog.", {"paths": PATHS, "add": {"type": "boolean"}, "wait": WAIT},
         ["paths"], needs_ctx=True)
def ui_open(win, paths, add=False, wait=True):
    if not win.controller.open_paths(paths, add):
        raise CommandError("invalid_params", "nothing opened: no .csv/.po files or folders in paths, or a run is in progress")
    _wait(win, wait)
    return _summary(win)


@command("ui.drop", "GUI: drop paths onto the drop zone (the real drop handler).", {"paths": PATHS, "shift": SHIFT, "wait": WAIT},
         ["paths"], needs_ctx=True)
def ui_drop(win, paths, shift=False, wait=True):
    win.active_zone().pathsDropped.emit(list(paths), bool(shift))
    _wait(win, wait)
    return _summary(win)


@command("ui.drag", "GUI: preview a drag over the drop zone (enter) or end it (leave); returns the zone's state and copy.",
         {"paths": PATHS, "action": {"type": "string", "enum": ["enter", "leave"]}, "shift": SHIFT}, ["paths"], needs_ctx=True)
def ui_drag(win, paths, action="enter", shift=False):
    z = win.active_zone()
    if action == "leave":
        z.reset()
    else:
        z.preview(list(paths), bool(shift))
    return {"state": z.property("state"), "title": z.title.text(), "sub": z.sub.text()}


@command("ui.select", "GUI: set which files are checked.", {"mode": {"type": "string", "enum": ["all", "none", "ready", "paths"]},
         "paths": PATHS}, ["mode"], needs_ctx=True)
def ui_select(win, mode, paths=None):
    c = win.controller
    if mode == "paths":
        keep = {_entry(win, p).path for p in (paths or [])}
        c.model.set_checked(lambda e: e.path in keep)
        c.changed.emit()
    else:
        {"all": c.select_all, "none": c.select_none, "ready": c.select_ready}[mode]()
    win.sync()
    return c.counts()


@command("ui.check", "GUI: check or uncheck one file.", {"path": {"type": "string"}, "checked": {"type": "boolean"}},
         ["path", "checked"], needs_ctx=True)
def ui_check(win, path, checked):
    e = _entry(win, path)
    win.controller.model.set_checked_paths([e.path], checked)
    win.controller.changed.emit()
    win.sync()
    return win.controller.counts()


@command("ui.filter", "GUI: set the segmented filter chip and/or the filter text.",
         {"chip": {"type": "string", "enum": CHIPS}, "text": {"type": "string"}}, needs_ctx=True)
def ui_filter(win, chip=None, text=None):
    if chip is not None:
        win.filter_bar.set_chip(chip)
    if text is not None:
        win.filter_edit.setText(text)
    win.sync()
    return {"visible": _visible(win), "chips": [b.text() for b in win.filter_bar.buttons]}


@command("ui.focus", "GUI: select a file row (shows Details and the diff).", {"path": {"type": "string"}, "wait": WAIT},
         ["path"], needs_ctx=True)
def ui_focus(win, path, wait=True):
    win.select_path(_entry(win, path).path)
    _wait(win, wait)
    return _details(win)


@command("ui.output", "GUI: set the Output & Run options.",
         {"mode": {"type": "string", "enum": ["beside", "folder"]}, "dir": {"type": "string"},
          "skip_errors": {"type": "boolean"}, "overwrite": {"type": "boolean"}}, needs_ctx=True)
def ui_output(win, mode=None, dir=None, skip_errors=None, overwrite=None):
    o = Options(**asdict(win.controller.options))
    if mode is not None:
        o.output_mode = mode
    if dir is not None:
        o.output_dir = dir
    if skip_errors is not None:
        o.skip_errors = skip_errors
    if overwrite is not None:
        o.overwrite = overwrite
    win.controller.set_options(o)
    win._apply_options_to_panel()
    win.sync()
    return asdict(win.controller.options)


@command("ui.convert", "GUI: press Convert (nothing checked is not an error).",
         {"confirm": {"type": "boolean", "description": "Accept the replace-files confirmation (default true)"}, "wait": WAIT},
         needs_ctx=True)
def ui_convert(win, confirm=True, wait=True):
    c = win.controller
    asked, msgs, done = [], [], []
    hooks = [(c.needConfirm, lambda n: asked.append(n)), (c.message, lambda t, _ms: msgs.append(t)),
             (c.runFinished, lambda r: done.append(r))]
    for sig, fn in hooks:
        sig.connect(fn)
    win._confirm_override = bool(confirm)    # the window's confirm dialog would block the control channel
    try:
        started = c.convert()
        if asked and not confirm:
            return {"summary": f"Needs confirmation: {asked[0]} existing files would be replaced", "converted": 0, "failed": 0,
                    "stopped": False}
        started = started or c.phase == "converting"   # the window handler re-called convert(True)
        if not started:
            text = msgs[-1] if msgs else "Nothing selected."
            if text == "Nothing selected.":
                return {"summary": text, "converted": 0, "failed": 0, "stopped": False}
            raise CommandError("failed", text)
        _wait(win, wait)
        if not wait:
            return {"summary": "Converting…", "converted": 0, "failed": 0, "stopped": False}
        r = done[-1] if done else {"converted": 0, "failed": 0, "stopped": False}
        return {"summary": c.last_summary, **r}
    finally:
        win._confirm_override = None
        for sig, fn in hooks:
            sig.disconnect(fn)


@command("ui.stop", "GUI: press Stop during a run.", needs_ctx=True)
def ui_stop(win):
    win.controller.stop()
    return {"phase": win.controller.phase}


@command("ui.wait", "GUI: wait until scans, checks, diffs and runs are finished.", {"timeout_ms": {"type": "integer"}}, needs_ctx=True)
def ui_wait(win, timeout_ms=10000):
    idle = win.controller.wait_idle(timeout_ms)
    win.sync()
    return {"idle": idle}


@command("ui.action", "GUI: trigger a menu action (view_*, tab_*, zoom_*, reset_layout, select_*, refresh, fullscreen).",
         {"name": {"type": "string"}}, ["name"], needs_ctx=True)
def ui_action(win, name):
    from app.ui.actions import ACTIONS
    if name not in ACTIONS:
        raise CommandError("invalid_params", f"unknown action {name!r}")
    if name not in ALLOWED_ACTIONS:
        raise CommandError("invalid_params", f"action {name!r} opens a dialog or needs the OS; allowed: {list(ALLOWED_ACTIONS)}")
    act = win.actions[name]
    act.trigger()
    win.sync()
    return {"enabled": act.isEnabled(), "checked": act.isChecked() if act.isCheckable() else False}


def _preview(win):
    p = win.preview
    return {"path": p.path, "total_lines": p.total, "truncated": p.truncated, "wrap": p.wrap(),
            "visible": win.preview_dock.isVisible(), "height": win.preview_dock.height() if win.preview_dock.isVisible() else 0,
            "find": p.find_state()}


@command("ui.preview", "GUI: the Preview panel's state (path, total_lines, truncated, wrap, visible, height, find) as JSON (read-only).",
         {"wait": WAIT}, mutates=False, needs_ctx=True)
def ui_preview(win, wait=True):
    _wait(win, wait)
    return _preview(win)


@command("ui.state", "GUI: everything visible in the window as JSON (read-only).", mutates=False, needs_ctx=True)
def ui_state(win):
    win.sync()
    c, op, pp = win.controller, win.output_panel, win.problems_panel
    z = win.active_zone()
    return json.loads(json.dumps({
        "phase": c.phase, "counts": c.counts(), "summary": op.summary.text(), "status_left": win.status_left,
        "status_right": win.status_right.text(),
        "convert": {"label": op.btn_convert.text(), "enabled": op.btn_convert.isEnabled()},
        "filter": {"chip": c.proxy.chip, "text": c.proxy.text, "visible": _visible(win)},
        "files": [{"rel": e.rel, "kind": e.kind, "lang": e.lang, "rows": e.rows, "state": e.state,
                   "status": win_status(win, e), "checked": e.checked} for e in sorted(c.model.entries.values(), key=lambda x: x.rel)],
        "focus": c.focus.rel if c.focus else None, "details": _details(win),
        "problems": [{"file": pp.tree.topLevelItem(i).text(1), "message": pp.tree.topLevelItem(i).text(2)}
                     for i in range(pp.tree.topLevelItemCount())],
        "run_log": list(c.log), "command": c.command_text(), "options": asdict(c.options),
        "dropzone": {"state": z.property("state"), "compact": bool(z.property("compact")), "title": z.title.text(), "sub": z.sub.text()},
        "docks": {"output": not win.output_panel.isHidden(), "details": not win.details_panel.isHidden(),
                  "problems": not win.problems_panel.isHidden()},
        "zoom": win.zoom, "preview": _preview(win), "banner": win.banner.text() if win.banner.isVisibleTo(win) else "", "window": [win.width(), win.height()],
    }, default=str))


def win_status(win, e):
    from app.ui.file_model import status_text
    return status_text(e, win.controller.options.overwrite)


@command("ui.screenshot", "GUI: render the window (or a part) to PNG; writes to `path` or returns base64.",
         {"target": {"type": "string", "enum": ["window", "dropzone", "tree", "details"]}, "path": {"type": "string"}}, needs_ctx=True)
def ui_screenshot(win, target="window", path=None):
    win.sync()
    w = {"window": win, "dropzone": win.active_zone(), "tree": win.tree, "details": win.details_panel}[target]
    img = w.grab().toImage()
    out = {"target": target, "width": img.width(), "height": img.height()}
    if path:
        p = Path(path).expanduser()
        p.parent.mkdir(parents=True, exist_ok=True)
        if not img.save(str(p), "PNG"):
            raise CommandError("failed", f"could not write {p}")
        out["path"] = str(p)
    else:
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        img.save(buf, "PNG")
        out["png_base64"] = base64.b64encode(bytes(buf.data())).decode()
    return out
