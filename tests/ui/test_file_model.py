from PySide6.QtCore import Qt

from app.ui.file_model import (FileEntry, FileFilterProxy, FileModel, chip_match, counts, lang_tag, run_summary, status_right,
                               status_text, summary_text)


def E(rel, kind=None, **kw):
    kind = kind or ("po" if rel.endswith(".po") else "csv")
    return FileEntry(path="/r/" + rel, rel=rel, root="/r", kind=kind, **kw)


def issue(code, count=1, message=""):
    return {"code": code, "message": message, "count": count, "keys": []}


def test_lang_tag():
    assert [lang_tag(s) for s in ("Game_de", "Game_es-419", "Game_pt-BR", "Game", "sample")] == ["de", "es-419", "pt-BR", "-", "-"]


def test_status_text():
    assert status_text(E("a.csv")) == "Checking…"
    assert status_text(E("a.csv", state="done")) == "Done"
    assert status_text(E("a.csv", state="failed", failure="boom")) == "Failed: boom"
    assert status_text(E("a.csv", state="skipped")) == "Skipped"
    assert status_text(E("a.csv", state="ready")) == "Ready"
    assert status_text(E("a.csv", state="error", errors=[issue("duplicate_key", 1)])) == "1 duplicate key"
    assert status_text(E("a.csv", state="error", errors=[issue("duplicate_key", 2)])) == "2 duplicate keys"
    assert status_text(E("a.csv", state="error", errors=[issue("invalid_key", 3)])) == "3 invalid keys"
    msg = "missing CSV column(s) ['Key']"
    assert status_text(E("a.csv", state="error", errors=[issue("bad_format", 0, msg)])) == "Missing column: Key"
    assert status_text(E("a.po", state="error", errors=[issue("bad_format", 0, "nope")])) == "Not a PO file"
    assert status_text(E("a.csv", state="error", errors=[issue("bad_format", 0, "nope")])) == "Unreadable CSV"
    out = E("a.csv", state="warn", output_exists=True, warnings=[issue("untranslated", 2)])
    assert status_text(out) == "Output exists" and status_text(out, overwrite=True) == "2 untranslated"
    assert status_text(E("a.csv", state="ready", output_exists=True), True) == "Ready"


def test_summaries():
    a, b, c = E("a.csv", state="ready"), E("b.csv", state="error", checked=False), E("c.csv", state="ready", checked=False)
    assert summary_text([a, b, c]) == "1 file ready / 2 skipped: 1 error, 1 unchecked"
    assert summary_text([E(f"{i}.csv", state="ready") for i in range(12)]) == "12 files ready"
    assert summary_text([]) == "Nothing to convert"
    assert summary_text([b, c]) == "Nothing selected."
    assert run_summary([{"ok": True}] * 12) == "Converted 12 files. 0 problems."
    assert run_summary([{"ok": True}] * 11 + [{"ok": False}]) == "Converted 11 of 12 files. 1 failed."
    c1 = {"files": 14, "selected": 12, "warnings": 3, "errors": 1}
    assert status_right(c1) == "14 files | 12 selected | 3 warnings | 1 error"
    assert status_right({"files": 1, "selected": 1, "warnings": 1, "errors": 2}) == "1 file | 1 selected | 1 warning | 2 errors"


def test_counts_and_chips():
    es = [E("a.csv", state="ready"), E("b.po", state="warn"), E("c.csv", state="error", checked=False), E("d.po", state="failed")]
    c = counts(es)
    assert c == {"files": 4, "selected": 3, "warnings": 1, "errors": 2, "csv": 2, "po": 2, "attention": 3}
    assert [chip_match(es[1], k) for k in ("all", "csv_po", "po_csv", "attention")] == [True, False, True, True]


def test_grouping_and_tristate(qtbot):
    m = FileModel()
    es = [E("a/b.csv", state="ready"), E("a/c.po", state="ready"), E("top.csv", state="ready")]
    m.add_entries(es)
    m.add_entries([es[0]])  # known path skipped
    assert m.rowCount() == 2 and len(m.entries) == 3
    folder = m.item(0, 0)
    assert folder.text() == "a" and folder.rowCount() == 2
    folder.setCheckState(Qt.Unchecked)
    assert [e.rel for e in m.checked_entries()] == ["top.csv"]
    m.items["/r/a/b.csv"].setCheckState(Qt.Checked)
    assert folder.checkState() == Qt.PartiallyChecked
    assert [e.rel for e in m.checked_entries()] == ["a/b.csv", "top.csv"]
    folder.setCheckState(Qt.Checked)
    assert len(m.checked_entries()) == 3


def test_row_text_and_accessible(qtbot):
    m = FileModel()
    e = E("Game_de.csv", state="warn", rows=1198, warnings=[issue("duplicate_key", 2)], errors=[])
    e.errors = [issue("duplicate_key", 2)]
    e.state = "warn"
    m.add_entries([e])
    first = m.item(0, 0)
    assert first.text() == "Game_de.csv" and m.item(0, 1).text() == "CSV → PO" and m.item(0, 2).text() == "de"
    assert m.item(0, 3).text() == "1,198" and m.item(0, 4).text().startswith("▲ ")
    assert first.data(Qt.AccessibleTextRole) == "Game_de.csv, CSV to PO, de, 1198 rows, warning: 2 duplicate keys, checked"
    e.state = "done"; e.rows = 5
    m.refresh(e)
    assert m.item(0, 4).text() == "● Done"


def test_proxy_filters_and_keeps_checks(qtbot):
    m = FileModel()
    es = [E("a/b.csv", state="ready"), E("a/c.po", state="warn"), E("top.csv", state="ready"), E("z/x.po", state="error", checked=False)]
    m.add_entries(es)
    p = FileFilterProxy(); p.setSourceModel(m)

    def visible():
        out = []
        def walk(parent):
            for r in range(p.rowCount(parent)):
                i = p.index(r, 0, parent)
                e = m.entry_at(i)
                if e:
                    out.append(e.rel)
                walk(i)
        walk(p.index(-1, -1))
        return out
    assert len(visible()) == 4
    p.set_chip("csv_po"); assert visible() == ["a/b.csv", "top.csv"]
    p.set_chip("attention"); assert visible() == ["a/c.po", "z/x.po"]
    p.set_chip("all"); p.set_text("TOP"); assert visible() == ["top.csv"]
    p.set_text("")
    m.items["/r/a/b.csv"].setCheckState(Qt.Unchecked)
    p.set_chip("po_csv")
    assert not m.entries["/r/a/b.csv"].checked
    assert [e.rel for e in m.checked_entries()] == ["a/c.po", "top.csv"]
