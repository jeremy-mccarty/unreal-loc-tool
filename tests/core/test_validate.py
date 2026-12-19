import pytest
from app.core.errors import LocError
from app.core.model import Row
from app.core.validate import row_issues, validate_file
from tests.fx import SAMPLES

ROOT = SAMPLES.parent
SAMPLE_FILES = sorted(SAMPLES.rglob("*.csv")) + sorted(SAMPLES.rglob("*.po"))


def codes(issues):
    return [i["code"] for i in issues]


def test_empty_key():
    errs, _ = row_issues([Row("A", "", "s", "t")])
    assert codes(errs) == ["invalid_key"]


@pytest.mark.parametrize("row", [Row("A\n", "k", "s", "t"), Row("A", "k\r", "s", "t"),
                                 Row("A", "k", "s", "t", "l\nx"), Row("A,B", "k", "s", "t")])
def test_invalid_key(row):
    errs, _ = row_issues([row])
    assert codes(errs) == ["invalid_key"]


def test_duplicates():
    errs, _ = row_issues([Row("A", "k", "s", "t"), Row("A", "k", "s2", "t2"), Row("A", "k", "s3", "t3")])
    assert codes(errs) == ["duplicate_key"] and errs[0]["keys"] == ["A,k"]
    errs, _ = row_issues([Row("A", "k", "s", "t"), Row("A", "k", "s", "t")])
    assert errs[0]["count"] == 1


def test_untranslated():
    errs, warns = row_issues([Row("A", "k", "s", "")])
    assert not errs and codes(warns) == ["untranslated"]


@pytest.mark.parametrize("p", SAMPLE_FILES, ids=lambda p: str(p.relative_to(SAMPLES)))
def test_samples_ok(p):
    r = validate_file(p)
    assert r["ok"] is True and r["kind"] in ("csv", "po")


def test_tricky():
    r = validate_file(ROOT / "tests/fixtures/tricky.csv")
    assert r["ok"] and "untranslated" in codes(r["warnings"]) and r["rows"] == 10


def test_bad_csv(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("Namespace,Key\nA,k\n", encoding="utf-8")
    r = validate_file(p)
    assert r["ok"] is False and r["errors"][0]["code"] == "bad_format"


def test_txt(tmp_path):
    p = tmp_path / "x.txt"
    p.write_text("x")
    with pytest.raises(LocError) as e:
        validate_file(p)
    assert e.value.code == "invalid_params"


def test_missing(tmp_path):
    with pytest.raises(LocError) as e:
        validate_file(tmp_path / "x.csv")
    assert e.value.code == "not_found"


@pytest.mark.parametrize("bad", ["\u2028", "\u2029", "\x0b", "\x0c", "\x1c", "\x85", "\x00", "\x1b"])
@pytest.mark.parametrize("field", ["namespace", "key", "location"])
def test_control_chars_in_ident_fields_invalid(bad, field):
    kw = {"namespace": "A", "key": "k", "location": "l"}
    kw[field] += bad
    errs, _ = row_issues([Row(kw["namespace"], kw["key"], "s", "t", kw["location"])])
    assert codes(errs) == ["invalid_key"]


def test_tab_in_key_allowed():
    errs, _ = row_issues([Row("A", "k\tx", "s", "t")])
    assert errs == []
