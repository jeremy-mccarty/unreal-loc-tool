import pytest
from app.core.convert import convert_file
from app.core.csv_io import read_csv, write_csv
from app.core.diff import diff_preview
from app.core.errors import LocError
from app.core.files import read_rows
from tests.fx import TRICKY_ROWS, rows_to_csv


@pytest.fixture
def csv_in(tmp_path):
    d = tmp_path / "in"; d.mkdir()
    rows_to_csv(d / "x.csv", TRICKY_ROWS)
    return d / "x.csv"


def test_missing_output(csv_in):
    r = diff_preview(csv_in)
    assert r["exists"] is False and r["added"]["count"] == 10 and r["unchanged"] == 0


def test_unchanged(csv_in):
    convert_file(csv_in)
    r = diff_preview(csv_in)
    assert r["exists"] and r["unchanged"] == 10
    assert r["added"]["count"] == r["removed"]["count"] == r["changed"]["count"] == 0


def test_changed(csv_in):
    convert_file(csv_in)
    rows = read_csv(csv_in)
    rows[2].translation = "changed"
    write_csv(csv_in, rows)
    r = diff_preview(csv_in)
    assert r["changed"]["items"] == [{"key": "UI,quote", "fields": ["translation"]}]
    assert r["unchanged"] == 9


def test_removed_and_added(csv_in):
    convert_file(csv_in)
    rows = read_csv(csv_in)
    removed = rows.pop()
    write_csv(csv_in, rows)
    r = diff_preview(csv_in)
    assert r["removed"]["count"] == 1 and r["removed"]["keys"] == [removed.ident()]
    rows.append(removed)
    write_csv(csv_in, rows + [type(removed)("N", "new", "s", "t")])
    r = diff_preview(csv_in)
    assert r["added"]["keys"] == ["N,new"]


def test_limit(csv_in):
    r = diff_preview(csv_in, limit=1)
    assert r["added"]["count"] == 10 and len(r["added"]["keys"]) == 1


def test_po_to_csv(csv_in, tmp_path):
    convert_file(csv_in)
    po = csv_in.with_suffix(".po")
    out = tmp_path / "o"
    r = diff_preview(po, out)
    assert r["exists"] is False and r["added"]["count"] == 10
    convert_file(po, out)
    assert diff_preview(po, out)["unchanged"] == 10


def test_read_rows(csv_in):
    r = read_rows(csv_in, offset=2, limit=3)
    assert r["total"] == 10 and [x["key"] for x in r["rows"]] == [t.key for t in TRICKY_ROWS[2:5]]
    assert r["kind"] == "csv" and r["offset"] == 2
    for kw in ({"limit": 0}, {"offset": -1}):
        with pytest.raises(LocError) as e:
            read_rows(csv_in, **kw)
        assert e.value.code == "invalid_params"
