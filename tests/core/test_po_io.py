from datetime import datetime, timezone

import pytest
from app.core.errors import LocError
from app.core.po_io import read_po, render_po, write_po
from tests.fx import TRICKY_ROWS


def test_round_trip(tmp_path):
    p = tmp_path / "a.po"
    write_po(p, TRICKY_ROWS, "fr")
    rows, warns = read_po(p)
    assert rows == TRICKY_ROWS


def test_output_shape(tmp_path):
    p = tmp_path / "a.po"
    now = datetime(2026, 1, 2, 3, 4, tzinfo=timezone.utc)
    write_po(p, TRICKY_ROWS, "fr", now=now)
    text = p.read_text(encoding="utf-8")
    assert text.startswith('msgid ""\nmsgstr ""\n')
    assert "#. Key: no_namespace" in text
    assert 'msgctxt ",no_namespace"' in text
    assert '#. SourceLocation: /Game/UI/ST_UI.ST_UI\n#: /Game/UI/ST_UI.ST_UI\nmsgctxt "UI,comma,key"' in text
    assert 'msgid "Line1\\nLine2"' in text
    assert text.count("#. SourceLocation") == 2
    assert text.endswith('"\n\n')
    assert b"\r" not in p.read_bytes()
    assert '"Language: fr\\n"' in text
    assert '"POT-Creation-Date: 2026-01-02 03:04+0000\\n"\n\n' in text


def test_no_key_comment(tmp_path):
    p = tmp_path / "a.po"
    p.write_text('msgctxt "N,k"\nmsgid "s"\nmsgstr "t"\n', encoding="utf-8")
    rows, _ = read_po(p)
    assert rows == [rows[0]] and (rows[0].namespace, rows[0].key, rows[0].source, rows[0].translation) == ("N", "k", "s", "t")


def test_multiline_continuation(tmp_path):
    p = tmp_path / "a.po"
    p.write_text('msgctxt "N,k"\nmsgid ""\n"a\\n"\n"b"\nmsgstr ""\n"x"\n', encoding="utf-8")
    rows, _ = read_po(p)
    assert rows[0].source == "a\nb" and rows[0].translation == "x"


def test_tab_forms(tmp_path):
    p = tmp_path / "a.po"
    p.write_text('#. Key:\tk\n#. SourceLocation:\t/Game/x\nmsgctxt ",k"\nmsgid "s"\nmsgstr "t"\n', encoding="utf-8")
    r = read_po(p)[0][0]
    assert (r.namespace, r.key, r.location) == ("", "k", "/Game/x")


def test_comma_in_key(tmp_path):
    p = tmp_path / "a.po"
    p.write_text('msgctxt "A,b,c"\nmsgid "s"\nmsgstr "t"\n', encoding="utf-8")
    r = read_po(p)[0][0]
    assert (r.namespace, r.key) == ("A", "b,c")


def test_no_msgctxt(tmp_path):
    p = tmp_path / "a.po"
    p.write_text('msgid "hello"\nmsgstr "t"\n', encoding="utf-8")
    rows, warns = read_po(p)
    assert (rows[0].namespace, rows[0].key) == ("", "hello")
    assert [w["code"] for w in warns] == ["no_msgctxt"]


def test_obsolete_skipped(tmp_path):
    p = tmp_path / "a.po"
    p.write_text('msgctxt "N,k"\nmsgid "s"\nmsgstr "t"\n\n#~ msgctxt "N,old"\n#~ msgid "o"\n#~ msgstr "p"\n', encoding="utf-8")
    assert [r.key for r in read_po(p)[0]] == ["k"]


def test_plural_warning(tmp_path):
    p = tmp_path / "a.po"
    p.write_text('msgctxt "N,k"\nmsgid "one"\nmsgid_plural "many"\nmsgstr[0] "un"\nmsgstr[1] "des"\n', encoding="utf-8")
    rows, warns = read_po(p)
    assert rows[0].translation == "un" and [w["code"] for w in warns] == ["plural"]


def test_fuzzy_warning(tmp_path):
    p = tmp_path / "a.po"
    p.write_text('#, fuzzy\nmsgctxt "N,k"\nmsgid "s"\nmsgstr "t"\n', encoding="utf-8")
    assert [w["code"] for w in read_po(p)[1]] == ["fuzzy"]


def test_garbage(tmp_path):
    p = tmp_path / "a.po"
    p.write_text('hello world\nmsgid "x"\n', encoding="utf-8")
    with pytest.raises(LocError) as e:
        read_po(p)
    assert e.value.code == "bad_format"


def test_missing(tmp_path):
    with pytest.raises(LocError) as e:
        read_po(tmp_path / "nope.po")
    assert e.value.code == "not_found"


def test_unterminated_msgid_is_rejected_not_silently_blanked(tmp_path):
    p = tmp_path / "bad.po"
    p.write_text('msgid ""\nmsgstr ""\n\n#. Key: a\nmsgctxt "N,a"\nmsgid "x\nmsgstr "y"\n', encoding="utf-8")
    with pytest.raises(LocError) as e:
        read_po(p)
    assert e.value.code == "bad_format" and ":6:" in e.value.message


def test_po_with_unicode_line_separator_in_string_reads(tmp_path):
    from app.core.po_io import read_po
    p = tmp_path / "u.po"
    p.write_text('msgctxt "A,k"\nmsgid "a\u2028b\x0bc"\nmsgstr "x\x85y"\n', encoding="utf-8")
    rows, _ = read_po(p)
    assert rows[0].source == "a\u2028b\x0bc"


def test_writer_rejects_unreadable_ident(tmp_path):
    import pytest
    from app.core.errors import LocError
    from app.core.model import Row
    from app.core.po_io import write_po
    p = tmp_path / "w.po"
    for r in (Row("A", "k\u2028", "s", "t"), Row("A\x0b", "k", "s", "t"), Row("A", "k", "s", "t", "l\x1c")):
        with pytest.raises(LocError) as e:
            write_po(p, [r], "fr")
        assert e.value.code == "invalid_key"
    assert not p.exists()


# ---- review F17
def test_obsolete_and_bare_msgctxt_warn_and_location_kept(tmp_path):
    p = tmp_path / "a.po"
    p.write_text('#. SourceLocation:  keep me\n'
                 'msgctxt "foo"\nmsgid "s"\nmsgstr "t"\n\n'
                 '#~ msgctxt "N,gone"\n#~ msgid "x"\n#~ msgstr "y"\n', encoding="utf-8")
    rows, warns = read_po(p)
    codes = {w["code"]: w for w in warns}
    assert "obsolete_dropped" in codes and codes["obsolete_dropped"]["count"] == 1
    assert "msgctxt_no_namespace" in codes and codes["msgctxt_no_namespace"]["keys"] == ["foo"]
    assert rows[0].location == " keep me"
