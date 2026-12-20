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


def test_short_row_rejected(tmp_path):
    p = tmp_path / "m.csv"
    p.write_text("Namespace,Key,Source,Translation,SourceLocation\nA,k\n", encoding="utf-8")
    with pytest.raises(LocError) as e:
        read_csv(p)
    assert e.value.code == "bad_format" and "line 2" in e.value.message


def test_not_found(tmp_path):
    with pytest.raises(LocError) as e:
        read_csv(tmp_path / "nope.csv")
    assert e.value.code == "not_found"


H = "Namespace,Key,Source,Translation,SourceLocation\n"


@pytest.mark.parametrize("body,line", [
    ("UI,greet,Hello, world,Bonjour monde,/Game/x\n", 2),            # unquoted comma -> extra fields
    ("UI,a,A,B,/x\nUI,b,A\n", 3),                                    # short row
    ('UI,a,A,"unterminated,/Game/x\nUI,b,B,C,\nUI,c,C,D,\n', None),  # unterminated quote
    ('UI,a,"Say "hi" now",Dis salut,/x\n', 2),                       # stray quote
])
def test_strict_rejects_malformed(tmp_path, body, line):
    p = tmp_path / "bad.csv"
    p.write_text(H + body, encoding="utf-8")
    with pytest.raises(LocError) as e:
        read_csv(p)
    assert e.value.code == "bad_format"
    assert "line" in e.value.message
    if line:
        assert f"line {line}" in e.value.message


def test_duplicate_headers_rejected(tmp_path):
    p = tmp_path / "dup.csv"
    p.write_text("Namespace,Key,Source,Translation,Key\nA,k,s,t,z\n", encoding="utf-8")
    with pytest.raises(LocError) as e:
        read_csv(p)
    assert e.value.code == "bad_format" and "duplicate" in e.value.message.lower()


def test_samples_still_read():
    from pathlib import Path
    for p in Path(__file__).resolve().parents[2].joinpath("samples").rglob("*.csv"):
        assert read_csv(p)


def test_huge_cell_is_read(tmp_path):
    from app.core.csv_io import read_csv, write_csv
    from app.core.model import Row
    p = tmp_path / "big.csv"
    write_csv(p, [Row("N", "k", "x" * 300_000, "y", "")])
    assert len(read_csv(p)[0].source) == 300_000
