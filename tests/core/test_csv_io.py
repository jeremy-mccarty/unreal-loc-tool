import pytest
from app.core.csv_io import read_csv, write_csv
from app.core.errors import LocError
from tests.fx import TRICKY_ROWS


def test_round_trip(tmp_path):
    p = tmp_path / "t.csv"
    write_csv(p, TRICKY_ROWS)
    assert read_csv(p) == TRICKY_ROWS


def test_bom(tmp_path):
    p = tmp_path / "b.csv"
    p.write_text("Namespace,Key,Source,Translation\nA,k,s,t\n", encoding="utf-8-sig")
    assert read_csv(p)[0].key == "k"


def test_missing_translation_column(tmp_path):
    p = tmp_path / "m.csv"
    p.write_text("Namespace,Key,Source\nA,k,s\n", encoding="utf-8")
    with pytest.raises(LocError) as e:
        read_csv(p)
    assert e.value.code == "bad_format" and "Translation" in e.value.message


def test_missing_location_ok(tmp_path):
    p = tmp_path / "m.csv"
    p.write_text("Namespace,Key,Source,Translation\nA,k,s,t\n", encoding="utf-8")
    assert read_csv(p)[0].location == ""


def test_short_row(tmp_path):
    p = tmp_path / "m.csv"
    p.write_text("Namespace,Key,Source,Translation,SourceLocation\nA,k\n", encoding="utf-8")
    r = read_csv(p)[0]
    assert (r.namespace, r.key, r.source, r.translation, r.location) == ("A", "k", "", "", "")


def test_not_found(tmp_path):
    with pytest.raises(LocError) as e:
        read_csv(tmp_path / "nope.csv")
    assert e.value.code == "not_found"
