import polib, pytest
from app.core.escape import po_escape
CASES = ['', 'plain', '"q"', 'a\\b', 'a\nb', 'a\tb', 'a\r\nb', 'a\x0bb\x0cc\x08d', 'end\\', '\\n', '\\"', '日本 é 🎮', 'x"y\\"z']
@pytest.mark.parametrize("s", CASES)
def test_polib_parses_what_we_write(s, tmp_path):   # polib is the oracle for unescape
    if s == "":  # polib reads msgid "" as the header, not an entry
        assert po_escape(s) == ""; return
    p = tmp_path/"a.po"; p.write_text(f'msgid "{po_escape(s)}"\nmsgstr ""\n', encoding="utf-8", newline="\n")
    assert polib.pofile(str(p))[0].msgid == s
def test_literal_shapes():
    assert po_escape('a"b') == 'a\\"b' and po_escape("a\nb") == "a\\nb" and po_escape("a\\b") == "a\\\\b"
