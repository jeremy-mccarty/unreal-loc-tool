from app.core.batch import convert_batch
from app.core.plan import plan_outputs
from app.core.scan import scan_folder

CSV = "Namespace,Key,Source,Translation\nA,k,s,t\n"


def entry(path, rel):
    return {"path": str(path), "rel": rel}


def test_plan_paths_and_mirroring(tmp_path):
    a = tmp_path / "in" / "sub" / "a.csv"
    plan = plan_outputs([entry(a, "sub/a.csv")], tmp_path / "out")
    assert plan[0]["output"] == str(tmp_path / "out" / "sub" / "a.po") and plan[0]["error"] is None
    plan = plan_outputs([entry(a, "sub/a.csv")], None)
    assert plan[0]["output"] == str(a.with_suffix(".po"))


def test_plan_two_inputs_one_output(tmp_path):
    es = [entry(tmp_path / "fr" / "Game.csv", "Game.csv"), entry(tmp_path / "de" / "Game.csv", "Game.csv")]
    plan = plan_outputs(es, tmp_path / "out")
    assert plan[0]["error"] is None
    assert plan[1]["error"]["code"] == "output_collision"


def test_plan_output_equals_input(tmp_path):
    es = [entry(tmp_path / "x.csv", "x.csv"), entry(tmp_path / "x.po", "x.po")]
    plan = plan_outputs(es, None)
    assert [p["error"]["code"] for p in plan] == ["output_collision"] * 2


def test_batch_output_dir_inside_input_not_reconverted(tmp_path):
    src = tmp_path / "in"
    src.mkdir()
    (src / "a.csv").write_text(CSV)
    (src / "b.csv").write_text(CSV)
    out = src / "out"
    r1 = convert_batch(src, out)
    assert (r1["converted"], r1["failed"]) == (2, 0)
    r2 = convert_batch(src, out, overwrite=True)
    assert (r2["converted"], r2["failed"]) == (2, 0)
    assert sorted(f["input"] for f in r2["files"]) == [str(src / "a.csv"), str(src / "b.csv")]
    assert sorted(p.name for p in out.rglob("*") if p.is_file()) == ["a.po", "b.po"]


def test_scan_exclude(tmp_path):
    (tmp_path / "a.csv").write_text(CSV)
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "a.po").write_text("")
    assert [f["rel"] for f in scan_folder(tmp_path, exclude=tmp_path / "out")["files"]] == ["a.csv"]
