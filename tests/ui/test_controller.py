from pathlib import Path

import pytest

from app.agent import registry
from app.ui.controller import Controller
from app.ui.settings import make_settings


@pytest.fixture
def calls(monkeypatch):
    rec, real = [], registry.run

    def run(cmd, params=None, ctx=None):
        rec.append((cmd, dict(params or {})))
        return real(cmd, params, ctx)
    monkeypatch.setattr(registry, "run", run)
    return rec


@pytest.fixture
def ctl(qtbot):
    return Controller(make_settings())


def states(c):
    return {e.rel: e.state for e in c.model.entries.values()}


def test_open_folder(ctl, samples_copy, calls):
    assert ctl.open_paths([str(samples_copy)])
    assert ctl.phase in ("scanning", "checking") or ctl.pending
    assert ctl.wait_idle()
    assert len(ctl.model.entries) == 8 and set(states(ctl).values()) == {"ready"} and ctl.phase == "loaded"
    assert [c for c, _ in calls].count("scan.folder") == 1 and [c for c, _ in calls].count("validate.file") == 8
    assert all(c in ("scan.folder", "validate.file") for c, _ in calls)
    assert ctl.settings.value("last_folder") == str(samples_copy)
    c = ctl.counts()
    assert (c["files"], c["selected"], c["csv"], c["po"], c["errors"]) == (8, 8, 5, 3, 0)


def test_bad_csv_is_error_and_unchecked(ctl, samples_copy):
    bad = samples_copy / "bad.csv"
    bad.write_text("Namespace,Source,Translation,SourceLocation\nA,b,c,d\n", encoding="utf-8")
    ctl.open_paths([str(samples_copy)])
    assert ctl.wait_idle()
    from app.ui.file_model import status_text
    e = ctl.model.entries[str(bad)]
    assert e.state == "error" and not e.checked and status_text(e) == "Missing column: Key"
    assert ctl.counts()["errors"] == 1 and ctl.summary() == "8 files ready / 1 skipped: 1 error"


def test_open_single_file(ctl, samples_copy, calls):
    f = samples_copy / "sample.csv"
    ctl.open_paths([str(f)])
    assert ctl.wait_idle()
    (e,) = ctl.model.entries.values()
    assert (e.rel, e.root, e.state, e.rows) == ("sample.csv", str(samples_copy), "ready", 3)
    assert [c for c, _ in calls] == ["validate.file"]


def test_add_vs_replace(ctl, samples_copy):
    ctl.open_paths([str(samples_copy / "sample.csv")]); assert ctl.wait_idle()
    ctl.open_paths([str(samples_copy / "sample.po")], add=True); assert ctl.wait_idle()
    assert sorted(states(ctl)) == ["sample.csv", "sample.po"]
    ctl.open_paths([str(samples_copy / "sample.po")], add=True); assert ctl.wait_idle()
    assert len(ctl.model.entries) == 2
    ctl.open_paths([str(samples_copy / "sample.po")]); assert ctl.wait_idle()
    assert sorted(states(ctl)) == ["sample.po"]


def test_unsupported_ignored(ctl, samples_copy):
    msgs = []
    ctl.message.connect(lambda t, ms: msgs.append((t, ms)))
    assert not ctl.open_paths([str(samples_copy / "nope.txt")])
    assert msgs == [("Ignored 1 unsupported item", 5000)] and ctl.phase == "empty"
    ctl.open_paths([str(samples_copy / "sample.csv"), str(samples_copy / "x.txt"), str(samples_copy / "y.md")])
    assert msgs[-1] == ("Ignored 2 unsupported items", 5000)
    assert ctl.wait_idle() and len(ctl.model.entries) == 1


def test_empty_folder_banner(ctl, tmp_path):
    (tmp_path / "e").mkdir()
    ctl.open_paths([str(tmp_path / "e")])
    assert ctl.wait_idle()
    assert ctl.banner == f"No .csv or .po files found in {tmp_path / 'e'}." and ctl.phase == "empty"


def test_scan_error(ctl, tmp_path):
    ctl.open_paths([str(tmp_path / "gone.csv")])    # file vanished: validate fails -> error row, no crash
    assert ctl.wait_idle()
    (e,) = ctl.model.entries.values()
    assert e.state == "error" and not e.checked


def test_refresh_keeps_checks(ctl, samples_copy):
    ctl.open_paths([str(samples_copy)]); assert ctl.wait_idle()
    p = str(samples_copy / "sample.csv")
    ctl.model.set_checked(lambda e: e.path != p)
    assert ctl.refresh() and ctl.wait_idle()
    assert not ctl.model.entries[p].checked and ctl.counts()["selected"] == 7


def test_select_helpers_and_recent(ctl, samples_copy):
    ctl.open_paths([str(samples_copy)]); assert ctl.wait_idle()
    ctl.select_none(); assert ctl.counts()["selected"] == 0
    ctl.select_ready(); assert ctl.counts()["selected"] == 8
    ctl.select_all(); assert ctl.counts()["selected"] == 8
    from app.ui.settings import get_recent
    assert get_recent(ctl.settings) == [str(samples_copy)]


def opts(**kw):
    from app.ui.controller import Options
    return Options(**kw)


def test_requests_single_vs_batch(ctl, samples_copy):
    assert ctl.convert_requests() == [] and ctl.command_text() == ""
    ctl.open_paths([str(samples_copy)]); assert ctl.wait_idle()
    ctl.set_options(opts(overwrite=True))      # beside mode: the samples already hold their counterparts
    ((cmd, args),) = ctl.convert_requests()
    assert cmd == "convert.batch"
    assert args["folder"] == str(samples_copy) and "output_dir" not in args
    assert args["targets"] == [e.path for e in sorted(ctl.model.entries.values(), key=lambda e: e.rel)]
    ctl.select_none()
    p = str(samples_copy / "sample.csv")
    ctl.model.set_checked(lambda e: e.path == p)
    assert ctl.convert_requests() == [("convert.file", {"input": p, "overwrite": True})]


def test_requests_one_folder_mode(ctl, samples_copy, tmp_path):
    out = str(tmp_path / "out")
    ctl.open_paths([str(samples_copy)]); assert ctl.wait_idle()
    ctl.set_options(opts(output_mode="folder", output_dir=out))
    ((cmd, args),) = ctl.convert_requests()
    assert cmd == "convert.batch" and args["output_dir"] == out
    deep = str(samples_copy / "Content/Localization/Game/Game.csv")
    ctl.model.set_checked(lambda e: e.path == deep)
    assert ctl.convert_requests() == [("convert.file", {"input": deep, "output_dir": str(Path(out) / "Content/Localization/Game")})]
    ctl.model.set_checked(lambda e: e.path == str(samples_copy / "sample.csv"))
    assert ctl.convert_requests() == [("convert.file", {"input": str(samples_copy / "sample.csv"), "output_dir": out})]


def test_requests_skip_errors_and_overwrite(ctl, samples_copy):
    bad = samples_copy / "bad.csv"
    bad.write_text("Namespace,Source,Translation,SourceLocation\nA,b,c,d\n", encoding="utf-8")
    ctl.open_paths([str(samples_copy)]); assert ctl.wait_idle()
    ctl.model.set_checked(lambda e: True)
    # outputs: beside sources -> sample.po / sample.csv exist already for the pairs; overwrite off drops them
    ((_, a),) = ctl.convert_requests()
    assert str(bad) not in a["targets"]
    existing = {e.path for e in ctl.model.entries.values() if e.output_exists}
    assert existing and not existing & set(a["targets"])
    ctl.set_options(opts(skip_errors=False, overwrite=True))
    ((_, b),) = ctl.convert_requests()
    assert str(bad) in b["targets"] and existing <= set(b["targets"]) and len(b["targets"]) == 9


def test_command_text_matches_render(ctl, samples_copy):
    from app.agent.cli_text import render_command
    ctl.open_paths([str(samples_copy / "sample.csv"), str(samples_copy / "sample.po")]); assert ctl.wait_idle()
    ctl.set_options(opts(overwrite=True))
    assert ctl.command_text() == "\n".join(render_command(c, a) for c, a in ctl.convert_requests())
    assert ctl.command_text().startswith("python -m app.cli run convert.batch")


def test_options_persist(qtbot):
    c1 = Controller(make_settings())
    c1.set_options(opts(output_mode="folder", output_dir="/x", skip_errors=False, overwrite=True))
    c1.settings.sync()
    c2 = Controller(make_settings())
    assert c2.options == opts(output_mode="folder", output_dir="/x", skip_errors=False, overwrite=True)


# ---- B6: run / stop / diff
import filecmp
import shlex
import subprocess
import sys
import threading

from app.agent import commands
from app.ui.controller import diff_lines


def tree(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in Path(root).rglob("*") if p.is_file()}


def loaded(ctl, folder, **kw):
    ctl.open_paths([str(folder)]); assert ctl.wait_idle()
    ctl.set_options(opts(**kw))


def test_convert_all(ctl, samples_copy, tmp_path):
    out = tmp_path / "out"
    loaded(ctl, samples_copy, output_mode="folder", output_dir=str(out))
    done, finished = [], []
    ctl.fileDone.connect(done.append); ctl.runFinished.connect(finished.append)
    assert ctl.convert() and ctl.phase == "converting" and ctl.is_busy()
    assert not ctl.open_paths([str(samples_copy)]) and ctl.wait_idle()
    assert {e.state for e in ctl.model.entries.values()} == {"done"} and len(done) == 8
    assert ctl.last_summary == "Converted 8 files. 0 problems." and ctl.phase == "done"
    assert finished == [{"converted": 8, "failed": 0, "stopped": False}] and len(ctl.log) == 8
    assert len(tree(out)) == 8


def test_failed_file_when_not_skipped(ctl, samples_copy, tmp_path):
    (samples_copy / "bad.csv").write_text("Namespace,Source,Translation,SourceLocation\nA,b,c,d\n", encoding="utf-8")
    loaded(ctl, samples_copy, output_mode="folder", output_dir=str(tmp_path / "out"), skip_errors=False)
    ctl.model.set_checked(lambda e: True)
    assert ctl.convert() and ctl.wait_idle()
    bad = ctl.model.entries[str(samples_copy / "bad.csv")]
    assert bad.state == "failed" and ctl.last_summary == "Converted 8 of 9 files. 1 failed."
    assert [r["ok"] for r in ctl.log].count(False) == 1


def test_nothing_and_missing_folder(ctl, samples_copy):
    msgs = []
    ctl.message.connect(lambda t, ms: msgs.append(t))
    assert not ctl.convert() and msgs[-1] == "Nothing selected."
    loaded(ctl, samples_copy, output_mode="folder", output_dir="")
    assert not ctl.convert() and msgs[-1] == "Choose an output folder first."


def test_stop_after_first_file(ctl, samples_copy, tmp_path, monkeypatch):
    out = tmp_path / "out"
    loaded(ctl, samples_copy, output_mode="folder", output_dir=str(out))
    gate, real = threading.Event(), registry.run

    def gated(cmd, params=None, ctx=None):
        if cmd == "convert.batch":
            orig = commands._hooks.progress

            def cb(i, n, res):
                ok = orig(i, n, res)
                if i == 1:
                    gate.wait(5)
                    ok = not ctl._stop.is_set()
                return ok
            commands._hooks.progress = cb
        return real(cmd, params, ctx)
    monkeypatch.setattr(registry, "run", gated)
    first = []

    def on_file(res):
        if not first:
            first.append(res); ctl.stop(); gate.set()
    ctl.fileDone.connect(on_file)
    finished = []; ctl.runFinished.connect(finished.append)
    assert ctl.convert() and ctl.wait_idle()
    assert finished[0]["stopped"] and finished[0]["converted"] == 1
    assert sum(e.state == "done" for e in ctl.model.entries.values()) == 1
    assert len(tree(out)) == 1 and ctl.phase == "done"


def test_overwrite_confirm_and_parity(ctl, samples_copy, tmp_path):
    out = tmp_path / "out"
    loaded(ctl, samples_copy, output_mode="folder", output_dir=str(out))
    assert ctl.convert() and ctl.wait_idle()
    ctl.set_options(opts(output_mode="folder", output_dir=str(out), overwrite=True))
    asked = []; ctl.needConfirm.connect(asked.append)
    assert not ctl.convert() and asked == [8] and ctl.phase == "done"
    ((cmd, args),) = ctl.convert_requests()
    # result parity: straight registry call, and the copied command text run as a subprocess
    direct = tmp_path / "direct"
    registry.run(cmd, {**args, "output_dir": str(direct)})
    assert tree(direct) == tree(out)
    via_cli = tmp_path / "cli"
    ctl.set_options(opts(output_mode="folder", output_dir=str(via_cli), overwrite=True))
    parts = shlex.split(ctl.command_text()); parts[0] = sys.executable
    subprocess.run(parts, cwd=Path(__file__).parents[2], check=True, capture_output=True, timeout=60)
    assert tree(via_cli) == tree(out)
    assert ctl.convert(confirmed=True) and ctl.wait_idle() and ctl.last_summary == "Converted 8 files. 0 problems."
    assert tree(via_cli) == tree(out)


def test_single_file_run(ctl, samples_copy, tmp_path):
    ctl.open_paths([str(samples_copy / "sample.csv")]); assert ctl.wait_idle()
    ctl.set_options(opts(output_mode="folder", output_dir=str(tmp_path / "o")))
    assert ctl.convert_requests()[0][0] == "convert.file"
    assert ctl.convert() and ctl.wait_idle()
    assert ctl.last_summary == "Converted 1 file. 0 problems." and (tmp_path / "o" / "sample.po").is_file()


def test_diff_after_convert(ctl, samples_copy, tmp_path):
    out = tmp_path / "out"
    loaded(ctl, samples_copy, output_mode="folder", output_dir=str(out))
    e = ctl.model.entries[str(samples_copy / "sample.csv")]
    ctl.focus_path(e.path); assert ctl.wait_idle()
    assert e.diff["exists"] is False and diff_lines(e.diff)[0] == "No existing file: all 3 rows are new"
    assert ctl.convert() and ctl.wait_idle()
    ctl.focus_path(e.path); assert ctl.wait_idle()
    assert e.diff["exists"] is True and diff_lines(e.diff) == ["0 new · 0 changed · 0 removed · 3 unchanged"]


def test_diff_lines_format():
    d = {"exists": True, "added": {"count": 1, "keys": ["A,x"]}, "removed": {"count": 1, "keys": ["A,z"]},
         "changed": {"count": 1, "items": [{"key": "A,y", "fields": ["source", "translation"]}]}, "unchanged": 1185}
    assert diff_lines(d) == ["1 new · 1 changed · 1 removed · 1,185 unchanged", "+ A,x", "~ A,y (source, translation)", "- A,z"]
    assert diff_lines({"error": "boom"}) == ["Could not compare: boom"]


# ---- review F2 / F4
def _two_langs(tmp_path):
    root = tmp_path / "Game"
    for lang, tr in (("fr", "Bonjour"), ("de", "Hallo")):
        (root / lang).mkdir(parents=True)
        (root / lang / "Game.csv").write_text(f"Namespace,Key,Source,Translation,SourceLocation\nUI,g,Hello,{tr},\n", encoding="utf-8")
    return root


def test_gui_cross_root_collision_flagged_and_not_run(ctl, tmp_path):
    root = _two_langs(tmp_path)
    other = tmp_path / "other"; other.mkdir()
    (other / "Game.csv").write_text("Namespace,Key,Source,Translation,SourceLocation\nUI,g,Hello,Hi,\n", encoding="utf-8")
    ok = tmp_path / "ok"; ok.mkdir()
    (ok / "Solo.csv").write_text("Namespace,Key,Source,Translation,SourceLocation\nUI,g,Hello,Hi,\n", encoding="utf-8")
    out = tmp_path / "out"
    ctl.open_paths([str(root / "fr"), str(root / "de"), str(ok)]); assert ctl.wait_idle()
    ctl.set_options(opts(output_mode="folder", output_dir=str(out)))
    from app.ui.file_model import status_text
    fr, de = (ctl.model.entries[str(root / l / "Game.csv")] for l in ("fr", "de"))
    assert status_text(fr).startswith("Output collides with") and status_text(de).startswith("Output collides with")
    assert "Game.csv" in status_text(fr)
    assert ctl.convert() and ctl.wait_idle()
    assert fr.state != "done" and de.state != "done"
    assert not (out / "Game.po").exists() and (out / "Solo.po").is_file()
    assert ctl.last_summary == "Converted 1 file. 0 problems."


def test_collision_clears_when_mode_changes(ctl, tmp_path):
    root = _two_langs(tmp_path)
    ctl.open_paths([str(root / "fr"), str(root / "de")]); assert ctl.wait_idle()
    ctl.set_options(opts(output_mode="folder", output_dir=str(tmp_path / "o")))
    assert all(e.collision for e in ctl.model.entries.values())
    ctl.set_options(opts())
    assert not any(e.collision for e in ctl.model.entries.values())


def test_tilde_output_dir_hits_overwrite_guard(ctl, samples_copy, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "o").mkdir()
    (tmp_path / "o" / "sample.po").write_text("KEEP", encoding="utf-8")
    ctl.open_paths([str(samples_copy / "sample.csv")]); assert ctl.wait_idle()
    ctl.set_options(opts(output_mode="folder", output_dir="~/o"))
    e = next(iter(ctl.model.entries.values()))
    assert e.output_exists and e.output == str(tmp_path / "o" / "sample.po")
    assert not ctl.convert()
    assert (tmp_path / "o" / "sample.po").read_text() == "KEEP"


# ---- review F9 / F11
CSV_HDR = "Namespace,Key,Source,Translation,SourceLocation\n"


def test_stale_scan_results_dropped_after_reopen(ctl, tmp_path):
    for d, n in (("A", "a.csv"), ("B", "b.csv")):
        (tmp_path / d).mkdir()
        (tmp_path / d / n).write_text(CSV_HDR + "N,k,s,t,\n", encoding="utf-8")
    ctl.open_paths([str(tmp_path / "A")])
    ctl.open_paths([str(tmp_path / "B")])
    assert ctl.wait_idle()
    assert [(e.rel, e.state) for e in ctl.model.entries.values()] == [("b.csv", "ready")]
    assert ctl.phase == "loaded" and ctl.pending == 0


def test_refresh_reruns_diff_after_external_edit(ctl, tmp_path):
    f = tmp_path / "a.csv"
    f.write_text(CSV_HDR + "N,k,s,t,\nN,j,s2,t2,\nN,i,s3,t3,\n", encoding="utf-8")
    ctl.open_paths([str(f)]); assert ctl.wait_idle()
    assert ctl.convert() and ctl.wait_idle()
    ctl.focus_path(str(f)); assert ctl.wait_idle()
    assert next(iter(ctl.model.entries.values())).diff["unchanged"] == 3
    f.write_text(CSV_HDR + "N,k,s,CHANGED,\nN,j,s2,t2,\nN,i,s3,t3,\n", encoding="utf-8")
    assert ctl.refresh() and ctl.wait_idle()
    ctl.focus_path(str(f)); assert ctl.wait_idle()
    e = next(iter(ctl.model.entries.values()))
    assert e.diff["changed"]["count"] == 1


# ---- review F12
def _many(tmp_path, n, per_dir=50):
    for i in range(n):
        d = tmp_path / "big" / f"d{i // per_dir:03d}"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"f{i:05d}.csv").write_text(CSV_HDR + "N,k,s,t,\n", encoding="utf-8")
    return tmp_path / "big"


def test_open_2000_files_is_not_quadratic(ctl, tmp_path, qtbot):
    import time
    from PySide6.QtWidgets import QTreeView
    root = _many(tmp_path, 2000)
    view = QTreeView(); view.setModel(ctl.proxy); qtbot.addWidget(view); view.show()
    t = time.monotonic()
    ctl.open_paths([str(root)])
    assert ctl.wait_idle(120000)
    took = time.monotonic() - t
    print(f"open 2000 files: {took:.2f}s")
    assert len(ctl.model.entries) == 2000 and ctl.phase == "loaded"
    assert took < 5, f"opening 2000 files took {took:.1f}s"
