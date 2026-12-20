import pytest
from app.core.batch import convert_batch
from app.core.errors import LocError
from app.core.scan import scan_folder


def snapshot(root):
    return {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_scan(samples_copy):
    r = scan_folder(samples_copy)
    assert (r["csv"], r["po"]) == (5, 3)
    rels = [f["rel"] for f in r["files"]]
    assert rels == sorted(rels) and all("\\" not in x for x in rels)
    assert {"path", "rel", "kind", "language", "size"} <= set(r["files"][0])
    flat = scan_folder(samples_copy, recursive=False)
    assert (flat["csv"], flat["po"]) == (1, 1)


def test_scan_skips_dot_dirs(samples_copy):
    (samples_copy / ".git").mkdir()
    (samples_copy / ".git" / "x.csv").write_text("a")
    assert scan_folder(samples_copy)["csv"] == 5


def test_scan_not_found(tmp_path):
    with pytest.raises(LocError) as e:
        scan_folder(tmp_path / "nope")
    assert e.value.code == "not_found"


def test_batch_output_dir(samples_copy, tmp_path):
    before = snapshot(samples_copy)
    out = tmp_path / "out"
    r = convert_batch(samples_copy, output_dir=out)
    assert (r["converted"], r["failed"]) == (8, 0)
    assert (out / "Content/Localization/Game/Game.po").exists()
    assert snapshot(samples_copy) == before


def test_batch_collisions(samples_copy):
    before = snapshot(samples_copy)
    r = convert_batch(samples_copy)
    assert (r["converted"], r["failed"]) == (2, 6)
    bad = [f for f in r["files"] if not f["ok"]]
    assert len(bad) == 6 and all(f["error"]["code"] == "output_collision" for f in bad)
    for p, data in before.items():
        assert p.read_bytes() == data


def test_batch_direction_csv_to_po(samples_copy):
    r = convert_batch(samples_copy, direction="csv_to_po", overwrite=True)  # samples hold the PO counterparts
    assert r["replaced"]
    assert (r["converted"], r["failed"]) == (5, 0)


def test_targets(samples_copy, tmp_path):
    one = samples_copy / "Content/StringTables/Game/Game.csv"
    r = convert_batch(samples_copy, output_dir=tmp_path / "o", targets=[str(one)])
    assert r["converted"] == 1 and len(r["files"]) == 1
    with pytest.raises(LocError) as e:
        convert_batch(samples_copy, targets=[str(samples_copy / "nope.csv")])
    assert e.value.code == "invalid_params"


def test_one_bad_file(samples_copy, tmp_path):
    (samples_copy / "Content/StringTables/Game/Game.csv").write_text("Namespace,Key\nA,k\n", encoding="utf-8")
    r = convert_batch(samples_copy, output_dir=tmp_path / "o")
    assert (r["converted"], r["failed"]) == (7, 1)
    bad = [f for f in r["files"] if not f["ok"]][0]
    assert bad["error"]["code"] == "bad_format"


def test_non_recursive_flat(samples_copy, tmp_path):
    r = convert_batch(samples_copy, output_dir=tmp_path / "o", recursive=False)
    assert r["converted"] == 2
    assert sorted(p.name for p in (tmp_path / "o").iterdir()) == ["sample.csv", "sample.po"]


def test_progress_called_per_file(samples_copy, tmp_path):
    calls = []
    convert_batch(samples_copy, output_dir=tmp_path / "o", progress=lambda i, n, r: calls.append((i, n, r["ok"])))
    assert [(i, n) for i, n, _ in calls] == [(i, 8) for i in range(1, 9)]


def test_progress_stop(samples_copy, tmp_path):
    out = tmp_path / "o"
    r = convert_batch(samples_copy, output_dir=out, progress=lambda i, n, res: i < 2)
    assert r["converted"] == 2 and r["stopped"] and r["skipped"] == 6
    assert len([p for p in out.rglob("*") if p.is_file()]) == 2


def test_progress_absent_no_extra_keys(samples_copy, tmp_path):
    r = convert_batch(samples_copy, output_dir=tmp_path / "o")
    assert "stopped" not in r and "skipped" not in r
