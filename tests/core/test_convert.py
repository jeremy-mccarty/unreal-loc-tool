import random

import polib
import pytest
from app.core.convert import convert_file, output_path_for
from app.core.csv_io import read_csv, write_csv
from app.core.errors import LocError
from app.core.escape import po_escape
from app.core.model import Row
from app.core.po_io import read_po
from tests.fx import SAMPLES, TRICKY_ROWS, rows_to_csv


def _no_date(text):
    return "\n".join(l for l in text.splitlines() if "POT-Creation-Date" not in l)


def test_golden_sample(tmp_path):
    r = convert_file(SAMPLES / "sample.csv", tmp_path)
    out = tmp_path / "sample.po"
    assert r["output"] == str(out) and r["direction"] == "csv_to_po"
    assert _no_date(out.read_text(encoding="utf-8")) == _no_date((SAMPLES / "sample.po").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", ["Game", "VO"])
def test_localization_rows(tmp_path, name):
    d = SAMPLES / "Content/Localization" / name
    convert_file(d / f"{name}.csv", tmp_path)
    assert read_po(tmp_path / f"{name}.po")[0] == read_po(d / f"{name}.po")[0]


def test_po_to_csv_sample(tmp_path):
    r = convert_file(SAMPLES / "sample.po", tmp_path)
    assert r["direction"] == "po_to_csv"
    assert read_csv(tmp_path / "sample.csv") == read_csv(SAMPLES / "sample.csv")


def _roundtrip(tmp_path, rows):
    a = tmp_path / "a"; a.mkdir()
    write_csv(a / "x.csv", rows)
    convert_file(a / "x.csv", tmp_path / "p")
    convert_file(tmp_path / "p" / "x.po", tmp_path / "c")
    return read_csv(tmp_path / "c" / "x.csv")


def test_tricky_round_trip(tmp_path):
    assert _roundtrip(tmp_path, TRICKY_ROWS) == TRICKY_ROWS


def test_fuzz(tmp_path):
    rng = random.Random(1234)
    alpha = 'ab ,"\\\n\r\t{}é日'
    rnd = lambda: "".join(rng.choice(alpha) for _ in range(rng.randint(0, 12)))
    rows = [Row("N", f"k{i}", rnd(), rnd()) for i in range(300)]
    assert _roundtrip(tmp_path, rows) == rows


def test_fuzz_escape_vs_polib(tmp_path):
    rng = random.Random(99)
    alpha = 'ab ,"\\\n\r\t{}é日'
    p = tmp_path / "a.po"
    for _ in range(300):
        s = "".join(rng.choice(alpha) for _ in range(rng.randint(1, 12)))
        p.write_text(f'msgid "{po_escape(s)}"\nmsgstr ""\n', encoding="utf-8", newline="\n")
        assert polib.pofile(str(p))[0].msgid == s


def test_no_output_dir_beside_input(tmp_path, monkeypatch):
    src = tmp_path / "in"; src.mkdir()
    other = tmp_path / "other"; other.mkdir()
    rows_to_csv(src / "x.csv", TRICKY_ROWS[:2])
    monkeypatch.chdir(other)
    convert_file(src / "x.csv")
    assert (src / "x.po").exists() and list(other.iterdir()) == []


def test_duplicate_keys_no_output(tmp_path):
    rows_to_csv(tmp_path / "d.csv", [Row("A", "k", "s", "t"), Row("A", "k", "s", "t")])
    with pytest.raises(LocError) as e:
        convert_file(tmp_path / "d.csv", tmp_path / "out")
    assert e.value.code == "duplicate_key" and not (tmp_path / "out").exists()


def test_txt_invalid(tmp_path):
    (tmp_path / "x.txt").write_text("x")
    with pytest.raises(LocError) as e:
        convert_file(tmp_path / "x.txt")
    assert e.value.code == "invalid_params"


def test_no_print(tmp_path, capsys):
    convert_file(SAMPLES / "sample.csv", tmp_path)
    out = capsys.readouterr()
    assert out.out == "" and out.err == ""


def test_output_path_for(tmp_path):
    assert output_path_for(tmp_path / "a.CSV")[1] == "csv_to_po"


# ---- review F16
def _lang_of(path):
    import re
    return re.search(r'"Language: (.*?)\\n"', path.read_text(encoding="utf-8")).group(1)


@pytest.mark.parametrize("rel,want", [("Game_fr.csv", "fr"), ("Game_pt-BR.csv", "pt-BR"), ("Game/fr/Game.csv", "fr"),
                                      ("Localization/Game/de/Game.csv", "de"), ("fr/Game.csv", "Game"), ("zh-Hans/Game.csv", "zh-Hans"),
                                      ("Game.csv", "Game"), ("Content/Game.csv", "Game"), ("data/ui/Game.csv", "Game")])
def test_language_header(tmp_path, rel, want):
    src = tmp_path / "in" / rel
    src.parent.mkdir(parents=True)
    write_csv(src, TRICKY_ROWS[:1])
    out = tmp_path / "out"
    convert_file(src, out)
    assert _lang_of(out / f"{src.stem}.po") == want


def test_language_param_overrides(tmp_path):
    src = tmp_path / "Game.csv"
    write_csv(src, TRICKY_ROWS[:1])
    convert_file(src, tmp_path / "o", language="ja")
    assert _lang_of(tmp_path / "o" / "Game.po") == "ja"
