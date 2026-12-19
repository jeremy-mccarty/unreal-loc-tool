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
    assert ctl.focus is not None and ctl.focus.rel == "Content/Localization/Game/Game.csv"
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
    assert ctl.convert_requests() == [("convert.file", {"input": p})]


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
