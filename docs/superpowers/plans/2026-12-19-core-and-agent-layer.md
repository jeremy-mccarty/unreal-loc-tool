# Core + agent layer: implementation plan (phases 1-2)

Spec: `docs/superpowers/specs/2026-12-19-modernization-design.md`. Reference (read-only): `/media/jeremy/local/repos/blueprint-viewer` ("BV").
Python 3.10+ code only (no `datetime.UTC`, no `tomllib`). Run everything with `venv/bin/python`. GUI (tkinter) is untouched until phase 3.

## Ground rules
- `app/core/`, `app/agent/`, `app/cli.py`: stdlib + `polib` only. No Qt, no tkinter, **no `print()` in core** (CLI stdout is JSON only).
- TDD per task: write test file, run it, see it fail, write code, see it pass, run the full suite (`venv/bin/python -m pytest -q`), commit.
- Commit message ends with the `Co-Authored-By` line the harness gives you. Push to main after tasks 8, 15 (and any time).
- `app/unreal_loc_tool.py` becomes a **thin legacy shim** (Task 8): same function names/return strings the tkinter `home_view.py` and the three old tests use. Old tests stay as-is (they are the shim contract).

## Defects verified in the current code (all fixed by this plan)
| # | Defect | Reproduced with |
|---|---|---|
| D1 | `po_to_csv` uses `line.split('"')[1]`: `He said \"hi\"` becomes `He said \`; multi-line `msgid ""` + continuation lines lost; `\\ \n \t` never unescaped | CSV `He said "hi"` round trip |
| D2 | `csv_to_po` escapes only `"`: a newline in a cell writes a raw line break into the PO; backslashes unescaped | cell `a\nb` |
| D3 | header skip waits for `#. Key:`; a PO without it yields 0 rows | PO with only msgctxt/msgid/msgstr |
| D4 | `datetime.utcnow()` deprecated | |
| D5 | `polib` pinned but unused | |
| D6 | `csv_to_po(path)` with no output dir writes to **cwd** (GUI does this) | |
| D7 | batch with `Game.csv` + `Game.po` in one folder: the csv->po step overwrites the very `.po` the next step reads | samples/ |
| D8 | GUI ignores the output dir on single convert (phase 3 fix; core already honours it; the shim keeps old signatures) | |

Real Unreal shape (from samples/*.po, keep byte-for-byte): header (`Project-Id-Version`, `Content-Type`, `Content-Transfer-Encoding`, `Language`, `POT-Creation-Date`), then per entry `#. Key: K`, optional `#. SourceLocation: L` + `#: L`, `msgctxt "Namespace,Key"`, single-line `msgid`/`msgstr` with `\n \t \" \\` escaped, blank line. Real Unreal may write `#. Key:<TAB>K` and may have an **empty namespace** (`msgctxt ",Key"`): the reader must accept both; the writer emits `,Key`. Decisions: split `msgctxt` on the **first** comma (keys may contain commas); namespace with a comma is rejected (`invalid_key`, ambiguous on re-read); `msgctxt` is the source of truth, the `#. Key:` comment is ignored on read; location = `#. SourceLocation:` comment, else `#:` occurrences joined; plural/fuzzy/obsolete: obsolete skipped, plural uses `msgstr[0]` + warning, fuzzy kept + warning.

**Why own writer, polib reader:** polib's writer emits a stray `#` header comment, wraps/splits multi-line msgids and splits `#:` paths on spaces, so output would not match Unreal's shape. polib's *parser* is solid (multi-line, `\v\b\f`, obsolete, plural). Pass polib a **path only after checking it exists** (a missing path is silently parsed as PO text).

## Layout
```
app/core/{__init__,errors,model,escape,csv_io,po_io,files,validate,convert,scan,batch,diff}.py
app/agent/{__init__,registry,commands,headless,client,control,mcp,plans}.py
app/cli.py            app/unreal_loc_tool.py (shim)
tests/{conftest,fx}.py  tests/core/test_*.py  tests/test_{no_qt,shim_old,registry,commands,cli,control,mcp}.py  tests/e2e/{test_plans.py,plans/*.json}  tests/fixtures/tricky.csv
pytest.ini requirements.txt requirements-dev.txt TESTING.md .github/workflows/{build,test}.yml
```

## Command schemas (registry ids; all params also JSON-schema `properties`; `~` expanded in every path)
Error codes (shared everywhere): `unknown_command`, `invalid_params`, `not_found`, `bad_format`, `duplicate_key`, `invalid_key`, `failed` (unexpected exception), control channel only: `unauthorized`, `bad_request`, MCP only: `no_app`. Per-file batch only: `output_collision`.
Issue object (errors/warnings everywhere): `{"code","message","count","keys":[<=10 "ns,key" strings]}`.

| id | mutates | params (* required) | result | raises |
|---|---|---|---|---|
| `convert.file` | yes | `input`* str (.csv/.po, case-insens.); `output_dir` str (default: beside input); `project_name` str (csv->po, default "Unreal Project") | `{input, output, direction:"csv_to_po"\|"po_to_csv", rows:int, warnings:[issue]}` | invalid_params (ext), not_found, bad_format, duplicate_key, invalid_key |
| `convert.batch` | yes | `folder`* str; `output_dir` str (mirrors subfolders; default beside inputs); `recursive` bool (true); `direction` enum auto\|csv_to_po\|po_to_csv (auto); `targets` array[str] (absolute/relative file paths from `scan.folder`; subset); `project_name` str | `{folder, converted:int, failed:int, files:[{input, output, ok, rows?, warnings?, error?:{code,message}}]}` (per-file failures do NOT raise; CLI exits 1 when `failed>0`) | not_found, invalid_params (unknown target) |
| `scan.folder` | no | `folder`*; `recursive` bool (true) | `{folder, csv:int, po:int, files:[{path, rel, kind:"csv"\|"po", language, size}]}` sorted by `rel`, dot-dirs skipped | not_found |
| `validate.file` | no | `path`* | `{path, kind, ok, rows, errors:[issue], warnings:[issue]}` (unparseable file => `ok:false` + `bad_format` error, no raise) | not_found, invalid_params |
| `diff.preview` | no | `input`*; `output_dir`; `limit` int (50) | `{input, output, exists, added:{count,keys}, removed:{count,keys}, changed:{count,items:[{key,fields:[source\|translation\|location]}]}, unchanged:int}`; compares rows the conversion would write against the existing target file | as convert.file |
| `file.rows` | no | `path`*; `offset` int (0); `limit` int (100) | `{path, kind, total, offset, rows:[{namespace,key,source,translation,location}], warnings}` | not_found, bad_format, invalid_params |
| `commands.list` | no | none | `{commands:[describe() entries]}` | |
| `app.quit` | yes, `needs_ctx` | none | `{quitting:true}`; with no running app => `failed` (only the `serve` process supplies a ctx) | |

Registry is GUI-ready: `run(id, params=None, ctx=None)`; core commands are `fn(**params)`, GUI/state commands (phase 3) set `needs_ctx=True` and get `fn(ctx, **params)` (`ctx` = the main window). MCP lists only `not needs_ctx` commands.

---
## Task 1: Scaffolding
Files: `requirements.txt`, `requirements-dev.txt`, `pytest.ini`, `.gitignore` (+`.pytest_cache/`), `tests/conftest.py`, `tests/fx.py`, `tests/core/__init__.py`, `tests/e2e/__init__.py`.
- `requirements.txt`: `polib==1.2.0` and `sv_ttk==2.6.1` (tkinter GUI until phase 3; drop pyinstaller/altgraph/packaging/setuptools pins, CI installs pyinstaller itself).
- `requirements-dev.txt`: `-r requirements.txt`, `pytest>=8`, `pyinstaller==6.19.0`, and a comment `# pytest-qt  # phase 3 (needs PySide6; pytest-qt errors at startup without a Qt binding, so do not add yet)`.
- `pytest.ini`: `[pytest]` `testpaths = tests`, `pythonpath = .`, `markers = e2e: launches a real app process (python -m app.cli serve) and drives it over the control channel (deselect with -m 'not e2e')`.
- `tests/fx.py`: `SAMPLES = Path(__file__).parents[1]/"samples"`, `TRICKY_ROWS` (below), `def rows_to_csv(path, rows)` using stdlib csv (header `Namespace,Key,Source,Translation,SourceLocation`, `newline=""`, utf-8).
```python
from app.core.model import Row   # created in Task 2; fx.py is only imported by tests after that
TRICKY_ROWS = [
 Row("", "no_namespace", "Plain", "Simple", ""),
 Row("UI", "comma,key", "Line1\nLine2", "Ligne1\nLigne2", "/Game/UI/ST_UI.ST_UI"),
 Row("UI", "quote", 'He said "hi"', 'Il a dit "salut"', ""),
 Row("UI", "backslash", "C:\\temp\\new", "C:\\temp\\new", ""),
 Row("UI", "literal_backslash_n", "a\\nb", "a\\nb", ""),   # backslash + n, NOT a newline
 Row("UI", "tab_crlf", "a\tb\r\nc", "d\te", ""),
 Row("UI", "unicode", "日本語 é ü 🎮", "Привет", "/Game/My Folder/ST.ST"),
 Row("UI", "empty_translation", "Untranslated", "", ""),
 Row("UI", "trailing_backslash", "end\\", "end\\", ""),
 Row("UI", "braces", "{0} of {1} %s", "{0} / {1}", ""),
]
```
- `tests/conftest.py`: fixture `samples_copy(tmp_path)` -> `shutil.copytree(SAMPLES, tmp_path/"samples")` (batch tests write next to inputs; never convert in-place under the real `samples/`); helper `run_cli(*args, stdin=None)` -> `subprocess.run([sys.executable,"-m","app.cli",*args], cwd=ROOT, capture_output=True, text=True, timeout=60)`.
Steps: `venv/bin/pip install -r requirements-dev.txt`; `venv/bin/python -m pytest -q` => the 5 old unittest tests pass (they are collected via `*_test.py`). Commit `chore: pytest scaffolding, split requirements`.

## Task 2: core errors, model, escape
Test `tests/core/test_escape.py` (write first):
```python
import polib, pytest
from app.core.escape import po_escape
CASES = ['', 'plain', '"q"', 'a\\b', 'a\nb', 'a\tb', 'a\r\nb', 'a\x0bb\x0cc\x08d', 'end\\', '\\n', '\\"', '日本 é 🎮', 'x"y\\"z']
@pytest.mark.parametrize("s", CASES)
def test_polib_parses_what_we_write(s, tmp_path):   # polib is the oracle for unescape
    p = tmp_path/"a.po"; p.write_text(f'msgid "{po_escape(s)}"\nmsgstr ""\n', encoding="utf-8", newline="\n")
    assert polib.pofile(str(p))[0].msgid == s
def test_literal_shapes():
    assert po_escape('a"b') == 'a\\"b' and po_escape("a\nb") == "a\\nb" and po_escape("a\\b") == "a\\\\b"
```
Code:
```python
# app/core/errors.py
class LocError(Exception):
    def __init__(self, code, message):
        super().__init__(message); self.code, self.message = code, message
# app/core/escape.py  (same set polib unescapes: \\ \t \r \n \v \b \f ")
_ESC = {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t", "\v": "\\v", "\b": "\\b", "\f": "\\f"}
def po_escape(text: str) -> str:
    return "".join(_ESC.get(c, c) for c in text)
# app/core/model.py
from dataclasses import dataclass
COLUMNS = ("Namespace", "Key", "Source", "Translation", "SourceLocation")
@dataclass
class Row:
    namespace: str; key: str; source: str; translation: str; location: str = ""
    def ident(self): return f"{self.namespace},{self.key}"
    def to_dict(self): return {"namespace": self.namespace, "key": self.key, "source": self.source,
                               "translation": self.translation, "location": self.location}
def issue(code, message, keys=()):
    keys = list(keys); return {"code": code, "message": message, "count": len(keys), "keys": keys[:10]}
```
`app/core/__init__.py`: empty for now. Commit `feat(core): errors, Row model, PO escape`.

## Task 3: csv_io
Tests `tests/core/test_csv_io.py`: write_csv->read_csv round trip of `TRICKY_ROWS` equals input; BOM file (`utf-8-sig`) reads; missing `Translation` column -> `LocError.code == "bad_format"` naming the column; missing `SourceLocation` column ok (location ""); short row (fewer cells) ok; nonexistent path -> `not_found`.
Code `app/core/csv_io.py`:
```python
REQUIRED = ("Namespace", "Key", "Source", "Translation")
def read_csv(path) -> list[Row]:   # Path(path).is_file() else LocError("not_found", f"file not found: {path}")
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            r = csv.DictReader(f)
            missing = [c for c in REQUIRED if c not in (r.fieldnames or [])]
            if missing: raise LocError("bad_format", f"{path}: missing CSV column(s) {missing}")
            return [Row(d["Namespace"] or "", d["Key"] or "", d["Source"] or "", d["Translation"] or "",
                        d.get("SourceLocation") or "") for d in r]
    except (UnicodeDecodeError, csv.Error) as exc: raise LocError("bad_format", f"{path}: {exc}") from exc
def write_csv(path, rows): # mkdir parents; open(path,"w",newline="",encoding="utf-8"); DictWriter(COLUMNS); one dict per row
```
Commit `feat(core): csv reader/writer`.

## Task 4: po_io (fixes D1 D2 D3 D4 D5)
Tests `tests/core/test_po_io.py`:
- `write_po(p, TRICKY_ROWS, "fr")` then `read_po(p)` rows == TRICKY_ROWS (D1/D2: quotes, backslashes, newlines, tabs, CRLF, unicode, empty ns, comma key, trailing backslash).
- Output text: starts with `msgid ""\nmsgstr ""\n`; contains `#. Key: no_namespace`; `msgctxt ",no_namespace"`; entry with location has `#. SourceLocation: L` then `#: L` then msgctxt; one-line msgid for multi-line source (`msgid "Line1\nLine2"`); no `#. SourceLocation` line when location empty; file ends `"\n\n"`; no CR bytes (`p.read_bytes()`); header has `Language: fr`; with `now=datetime(2026,1,2,3,4,tzinfo=timezone.utc)` header line is `"POT-Creation-Date: 2026-01-02 03:04+0000\n"`.
- D3: PO text without header and without `#. Key:` -> 1 row. Hand-written multi-line PO (`msgid ""` + `"a\n"` + `"b"` continuation) -> source `a\nb`. Tab form `#. Key:\tk` and `#. SourceLocation:\t/Game/x` accepted. Location with spaces `/Game/My Folder/ST.ST` round-trips (read from comment, not polib occurrences). `msgctxt "A,b,c"` -> ns `A`, key `b,c`. No msgctxt -> ns "", key=msgid + warning `no_msgctxt`. Obsolete (`#~`) entries skipped. Plural -> warning `plural`. `#, fuzzy` -> warning `fuzzy`. Garbage file (`msgid "x` unterminated) -> `bad_format`. Missing file -> `not_found`.
Code `app/core/po_io.py`:
```python
_LOC = re.compile(r"^SourceLocation:\s*(.*)$")
def read_po(path):  # -> (rows, warnings)
    if not Path(path).is_file(): raise LocError("not_found", f"file not found: {path}")
    try: po = polib.pofile(str(path), encoding="utf-8-sig")
    except (OSError, ValueError) as exc: raise LocError("bad_format", f"{path}: {exc}") from exc
    rows, noctx, plural, fuzzy = [], [], [], []
    for e in po:
        if e.obsolete: continue
        if e.msgctxt is None: ns, key = "", e.msgid; noctx.append(key)
        elif "," in e.msgctxt: ns, key = e.msgctxt.split(",", 1)
        else: ns, key = "", e.msgctxt
        loc = ""
        for line in (e.comment or "").splitlines():
            m = _LOC.match(line.strip())
            if m: loc = m.group(1).strip()
        if not loc and e.occurrences:
            loc = " ".join(p if not n else f"{p}:{n}" for p, n in e.occurrences)
        tr = e.msgstr
        if e.msgid_plural: plural.append(f"{ns},{key}"); tr = e.msgstr_plural.get(0, "")
        if "fuzzy" in e.flags: fuzzy.append(f"{ns},{key}")
        rows.append(Row(ns, key, e.msgid, tr, loc))
    warns = [issue(c, m, k) for c, m, k in (("no_msgctxt", "entries without msgctxt: key taken from msgid", noctx),
             ("plural", "plural entries: only msgstr[0] kept", plural), ("fuzzy", "fuzzy entries kept as translated", fuzzy)) if k]
    return rows, warns
def render_po(rows, language, project_name="Unreal Project", now=None) -> str:
    now = now or datetime.now(timezone.utc)
    out = ['msgid ""', 'msgstr ""', f'"Project-Id-Version: {po_escape(project_name)}\\n"',
           '"Content-Type: text/plain; charset=UTF-8\\n"', '"Content-Transfer-Encoding: 8bit\\n"',
           f'"Language: {po_escape(language)}\\n"', f'"POT-Creation-Date: {now.strftime("%Y-%m-%d %H:%M+0000")}\\n"', ""]
    for r in rows:
        out.append(f"#. Key: {r.key}")
        if r.location: out += [f"#. SourceLocation: {r.location}", f"#: {r.location}"]
        out += [f'msgctxt "{po_escape(r.ident())}"', f'msgid "{po_escape(r.source)}"', f'msgstr "{po_escape(r.translation)}"', ""]
    return "\n".join(out) + "\n"
def write_po(path, rows, language, project_name="Unreal Project", now=None):  # mkdir parents; open(path,"w",encoding="utf-8",newline="\n")
```
(`now` is converted to UTC if tz-aware.) Check `render_po` header ends with a blank line and the file ends `\n\n` (header block: last header line + `""` element gives the blank separator; entries likewise). Commit `feat(core): PO reader (polib) and Unreal-shaped writer; fixes D1-D5`.

## Task 5: validate row rules + files + convert (D6, D7 groundwork)
Tests:
- `tests/core/test_validate.py`: `row_issues` -> errors: empty key (`invalid_key`), newline in key/namespace/location (`invalid_key`), comma in namespace (`invalid_key`), duplicate `(ns,key)` (`duplicate_key`, count=2 for one duplicate pair, keys lists `ns,key`); warnings: `untranslated` (empty translation). `validate_file` on each sample csv/po -> `ok True`; on tricky csv -> ok True with `untranslated` warning; csv missing column -> `ok False`, errors[0].code `bad_format` (no raise); `.txt` -> raises `LocError("invalid_params")`; missing -> `not_found`.
- `tests/core/test_convert.py` (golden + round trip + paths):
  - `convert_file(SAMPLES/"sample.csv", tmp)` output `tmp/sample.po`; text equals `SAMPLES/"sample.po"` read via `read_text(encoding="utf-8")` after dropping the `POT-Creation-Date` line from both.
  - For `Content/Localization/{Game,VO}`: `read_po(generated)[0] == read_po(sample .po)[0]` (their headers say `Language: sample`, stale, so compare rows only).
  - `convert_file(sample.po, tmp)` -> `tmp/sample.csv`; `read_csv` rows == `read_csv(SAMPLES/"sample.csv")`.
  - TRICKY round trip both directions and a 300-case deterministic fuzz: `rng = random.Random(1234)`, alphabet `'ab ,"\\\n\r\t{}é日'`, random 0-12 char strings for source/translation, keys `k{i}`; csv->po->csv rows equal. Also fuzz-check `po_escape` vs polib as in Task 2.
  - D6: `convert_file(csv_in_tmp)` with no `output_dir` writes `<tmp>/x.po` beside input (and **not** in cwd: `monkeypatch.chdir(other_dir)`, assert other_dir empty).
  - duplicate keys csv -> `duplicate_key`, no output file written (check before writing); `.txt` -> `invalid_params`; result has no `print` side effect (`capsys` empty).
Code:
```python
# validate.py
def row_issues(rows):  # -> (errors, warnings); pure
    # invalid_key: key=="" | any of ns/key/location contains "\n" or "\r" | "," in ns   -> keys = idents
    # duplicate_key: ident seen twice (report each duplicated ident once); keys = those idents
    # warning untranslated: translation == ""
def validate_file(path) -> dict
# files.py
def kind_of(path) -> "csv"|"po"     # lower suffix, else LocError("invalid_params", "unsupported file type ...; use .csv or .po")
def read_any(path) -> (kind, rows, warnings)
# convert.py
def output_path_for(input_path, output_dir=None) -> (Path, direction)   # <dir or input.parent>/<stem>.po|.csv
def convert_file(input_path, output_dir=None, project_name="Unreal Project", now=None) -> dict
    # read_any -> row_issues; if errors: raise LocError(errors[0]["code"], errors[0]["message"]) BEFORE writing
    # language = input stem; return {input, output, direction, rows, warnings: read warnings + row warnings}
```
`validate_file` returns `{"path","kind","ok","rows","errors","warnings"}` (read warnings + row warnings). Commit `feat(core): validate rules and convert_file; fixes D6`.

## Task 6: scan + batch (D7)
Tests `tests/core/test_batch.py` (always on `samples_copy`):
- `scan_folder(samples_copy)` -> `csv==5, po==3`, sorted, `rel` uses `/`; `recursive=False` -> `csv==1, po==1`; a `.git` dir inside is skipped; non-dir -> `not_found`.
- `convert_batch(samples_copy, output_dir=out)`: `converted==8, failed==0`; `out/Content/Localization/Game/Game.po` exists (structure mirrored); inputs untouched.
- `convert_batch(samples_copy)` with no output_dir: the three same-dir pairs (`sample`, `Localization/Game`, `Localization/VO`) -> 6 file results with `error.code=="output_collision"`, **nothing overwritten** (compare bytes before/after), the two StringTables csvs convert (`converted==2`, `failed==6`).
- `direction="csv_to_po", output_dir=None` on `samples_copy`: pairs now overwrite POs deliberately (inputs are only CSVs, no collision) -> `converted==5`.
- `targets=[one csv path]` -> only that file; unknown target -> `invalid_params`; one bad csv among good -> `failed==1`, others converted, bad item has `error.code=="bad_format"`; `recursive=False` + `output_dir` -> flat.
Code: `scan.py::scan_folder(folder, recursive=True)`; `batch.py::convert_batch(folder, output_dir=None, recursive=True, direction="auto", targets=None, project_name="Unreal Project", now=None)`:
1. scan; apply `targets` (resolve both sides, unknown -> `invalid_params`); apply `direction` filter (`csv_to_po` keeps `.csv`, `po_to_csv` keeps `.po`).
2. For each item compute `out = output_path_for(src, Path(output_dir)/rel_parent if output_dir else src.parent)`.
3. Collision rule: `out` equals (resolved) the path of any *planned input*, or equals an earlier planned output -> item fails `output_collision` ("would overwrite <path>; use output_dir or direction"), nothing written.
4. Else `convert_file`; catch `LocError` -> `{"ok":False,"error":{code,message}}`, any other `Exception` -> code `failed`.
Commit `feat(core): scan and batch with collision protection; fixes D7`.

## Task 7: diff + file rows
Tests `tests/core/test_diff.py`: output missing -> `exists False`, all rows in `added`; after `convert_file` -> `unchanged==n`, others 0; edit one translation in the csv -> `changed.items == [{"key":"UI,quote","fields":["translation"]}]`; delete a row -> `removed` count 1; add row -> `added`; `limit=1` caps `keys`/`items` but `count` stays exact; po->csv direction works; `read_rows` pagination (`offset=2, limit=3` of TRICKY returns rows 2-4, `total==10`; `limit<1` or `offset<0` -> `invalid_params`).
Code `diff.py::diff_preview(input_path, output_dir=None, limit=50)` (reuse `convert.output_path_for`, `read_any`, `row_issues`; compare dicts keyed by `ident()`; fields compared: source, translation, location) and `files.py::read_rows(path, offset=0, limit=100)`. Commit `feat(core): diff preview and paginated rows`.

## Task 8: legacy shim + core exports + Qt-free guard
- `app/core/__init__.py`: re-export `LocError, Row, read_csv, write_csv, read_po, write_po, render_po, po_escape, convert_file, convert_batch, scan_folder, validate_file, diff_preview, read_rows`.
- Rewrite `app/unreal_loc_tool.py` as a shim (keep names; these print + return strings like before so `home_view.py` and the old tests keep working):
  `SUPPORTED_BATCH_EXTENSIONS`, `detect_language_from_filename`, `escape_po = po_escape`, `build_batch_output_path` (unchanged body: csv -> returns `output_dir`, po -> `<dir>/<stem>.csv`, other -> `ValueError`), `csv_to_po(csv_path, output_dir=None, project_name="Unreal Project")` / `po_to_csv(po_path, output_path=None)` (call `core.convert_file`; for `po_to_csv` with `output_path` write via `write_csv(output_path, read_po(po_path)[0])`; return and print `f"Generated {output}"`; convert `LocError` to `ValueError(message)`), `batch_convert(folder, output_dir=None)` (`convert_batch(recursive=False)`, direction auto), `batch_convert_recursive(folder, targets=None, output_dir=None)`, `summarize_batch_results` (same strings as before). If a batch has `failed>0`, raise `ValueError` with the first error message. Delete the old `__main__` CLI block (README points to `python -m app.cli`). Add module docstring: "Legacy API for the tkinter GUI; removed in phase 3."
- `tests/test_no_qt.py`:
```python
def test_agent_path_has_no_gui_imports():
    code = ("import sys, app.core, app.agent.registry, app.agent.commands, app.agent.control, app.agent.mcp, app.agent.plans, app.cli\n"
            "bad = [m for m in sys.modules if m.split('.')[0] in ('PySide6','PyQt5','PyQt6','tkinter','sv_ttk')]\n"
            "sys.exit(1 if bad else 0)")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
```
(Write this test now but mark it `pytest.mark.skip(reason="agent modules land in tasks 9-13")` and unskip in Task 13.)
- Verify: `venv/bin/python -m pytest -q` (old unittest files + new core tests all green). Manual: `venv/bin/python -c "import app.views.home_view"` still imports (tkinter present). Commit `refactor: legacy shim over app.core` and `git push origin main`.

## Task 9: registry
Tests `tests/test_registry.py` (register throwaway commands via `monkeypatch.setitem(REGISTRY, ...)` or decorate in a fixture that cleans up):
unknown id -> `unknown_command`; non-dict params -> `invalid_params`; unknown param name -> `invalid_params` (message lists allowed); missing required; wrong type (`"2"` for integer, `True` for integer, string for array, non-string array items); enum violation; `LocError("not_found",..)` from fn surfaces as `CommandError.code=="not_found"`; arbitrary exception -> `failed` with `TypeName: msg`; `needs_ctx` command with `ctx=None` -> `failed`, with ctx passes it first; `None` result -> `{}`; duplicate id registration -> `ValueError`; `describe()` JSON-serializable and sorted by id; after Task 10: every command has doc, id `^[a-z]+\.[a-z]+$`, `required ⊆ params`, mutating commands documented.
Code `app/agent/registry.py`: **copy BV `app/agent/registry.py`** and change: drop `win`; `run(id, params=None, ctx=None)`; `Command` gets `needs_ctx: bool = False`; `command(...)` takes `needs_ctx`; call `cmd.fn(ctx, **params) if cmd.needs_ctx else cmd.fn(**params)`; add `except LocError as exc: raise CommandError(exc.code, exc.message) from exc` before the generic handler; `describe()` includes `needs_ctx`; keep `_check`, `schema`, `load_all`. Also `app/agent/__init__.py` empty. Commit `feat(agent): command registry`.

## Task 10: commands
Tests `tests/test_commands.py`: for each command run via `registry.run(...)` on `samples_copy`/tmp: success shape matches the schema table (key sets, types), `json.dumps(result)` works, error codes per table (`convert.file` with `.txt` -> `invalid_params`; `scan.folder` bad dir -> `not_found`; `convert.batch` params wrong types -> `invalid_params`; `app.quit` w/o ctx -> `failed`; `commands.list` contains all ids). `~` expansion (`monkeypatch.setenv("HOME", tmp)` and `"~/x.csv"`).
Code `app/agent/commands.py`: one thin function per schema row, each `@command(id, doc, params, required, mutates=...)` calling the matching `app.core` function with `_p(path)` (`str(Path(p).expanduser())`) applied to every path param. `PATH = {"type":"string","description":"File or folder path (~ is expanded)"}`. `commands.list` returns `{"commands": registry.describe()}`. `app.quit` is `needs_ctx=True`: `ctx.quit(); return {"quitting": True}`. Docs are one sentence each, agent-facing (mention direction/overwrite behaviour: "Overwrites existing output"). Commit `feat(agent): convert/scan/validate/diff/rows commands`.

## Task 11: headless + CLI (list, run, batch, convert)
Tests `tests/test_cli.py` via `run_cli` (subprocess; stdout must parse as JSON, nothing else on stdout):
`list` -> array of `{id,title,doc}`; `list --json` has `params.type=="object"`; `run scan.folder --params '{"folder":"<samples>"}'` -> stdout JSON `csv==5`, exit 0; `run convert.file --params '{"input":"<csv>","output_dir":"<tmp>"}'` creates file; `--params -` reads JSON from stdin; bad JSON -> exit 1, stderr JSON `{"ok":false,"error":{"code":"bad_request",...}}`; unknown cmd -> exit 1 code `unknown_command`; `run convert.file` on missing file -> exit 1, stderr code `not_found`, stdout empty; `run convert.batch` with a failing file -> stdout has the result AND exit 1 (`failed>0` rule); `batch --actions a.json` (list of `{cmd,params}`) -> stdout `[{"cmd","ok","result"|"error"}]`, stops at first failure (exit 1) unless `--keep-going`; `convert PATH --out-dir D` on a file and on a folder; argparse errors exit 2.
Code:
- `app/agent/headless.py`: `def run(cmd, params=None): return registry.run(cmd, params, ctx=None)` (phase 3 extends with an offscreen window).
- `app/cli.py` (adapt BV `app/cli.py`; keep `fail()`, `build_parser`, `main`): verbs `list`, `run CMD [--params JSON|-]`, `batch --actions FILE [--keep-going]`, `convert PATH [--out-dir D] [--project-name N]` (dir -> `convert.batch`, file -> `convert.file`), `plan FILES... `, `mcp [--connect] [--control-file]`, `send CMD [--params] [--control-file]`, `serve [--control-file]`. Output: `print(json.dumps(result, indent=2, ensure_ascii=False))`. `def exit_code(result): return 1 if isinstance(result, dict) and result.get("failed", 0) else 0`. `main(argv=None)` returns int; `if __name__ == "__main__": sys.exit(main())`. Errors: `fail(code, message)` -> stderr JSON, return 1. Reconfigure stdout/stderr to UTF-8 (`sys.stdout.reconfigure(encoding="utf-8")`) for Windows. Stub `plan/mcp/send/serve` until Tasks 12-14 (`fail("failed","not implemented")` — remove the stubs as each lands).
Commit `feat(cli): list/run/batch/convert`.

## Task 12: client, control channel, serve, send
Tests `tests/test_control.py`:
- Unit (no sockets): `Control(path=tmp/"c.json")` then `c.handle(json.dumps({...}).encode())`: wrong token -> `(unauthorized reply, close=True)`; missing token same; malformed JSON -> `bad_request`, close False; non-object -> `bad_request`; `cmd` not string -> `bad_request`; valid `scan.folder` -> `ok True` and echoes `id`; unknown cmd -> `unknown_command`; error replies never include the token. Discovery file mode `0o600` (skip assert on Windows); `close()` removes it.
- Socket: `c.start()`, `client.call("commands.list", conn=client.discover(path))` ok; second call with tampered token -> `unauthorized`; server bound to `127.0.0.1` (`conn["host"]`); 2 MiB request line works; `>16 MiB` line -> `bad_request` + connection closed.
- `serve` process: `python -m app.cli serve --control-file F` (Popen) -> discovery appears; `send commands.list --control-file F` exit 0; `send app.quit` then process exits within 5 s and file is gone; `send` with no file -> exit 1 code `no_app`.
Code:
- `app/agent/client.py`: **copy BV**, rename strings to "Unreal Localization Tool"/`unreal-loc-tool`, and fix Windows: `uid = os.getuid() if hasattr(os, "getuid") else getpass.getuser()`.
- `app/agent/control.py` (new, stdlib; BV's is Qt):
```python
"""Authenticated loopback control channel (stdlib). Protocol identical to blueprint-viewer: newline-delimited JSON over TCP on 127.0.0.1.
request {"id","token","cmd","params"} -> {"id","ok":true,"result"} | {"id","ok":false,"error":{"code","message"}}. Everything is a registry command."""
import hmac, json, os, secrets, socketserver, threading
from pathlib import Path
from app.agent import registry
from app.agent.client import default_path
MAX_LINE = 16 * 1024 * 1024
def _error(rid, code, message): return {"id": rid, "ok": False, "error": {"code": code, "message": message}}
class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address, daemon_threads = True, True
class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        ctl = self.server.control
        while True:
            line = self.rfile.readline(MAX_LINE + 1)
            if not line: return
            if len(line) > MAX_LINE:
                self._send(_error(None, "bad_request", "request line exceeds 16 MiB")); return
            if not line.strip(): continue
            reply, close = ctl.handle(line)
            self._send(reply)
            if close: return
    def _send(self, reply):
        self.wfile.write(json.dumps(reply, default=str).encode() + b"\n"); self.wfile.flush()
class Control:
    def __init__(self, ctx=None, path=None, dispatch=None):
        """dispatch(fn) runs fn on the right thread (phase 3 GUI passes a Qt main-thread marshaller); default: call directly."""
        self.ctx, self.dispatch, self.token = ctx, dispatch or (lambda fn: fn()), secrets.token_urlsafe(24)
        self.server = _Server(("127.0.0.1", 0), _Handler); self.server.control = self
        self.path = self._write_discovery(path)
    def _write_discovery(self, path):
        path = os.path.abspath(path) if path else str(default_path())
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        info = {"host": "127.0.0.1", "port": self.server.server_address[1], "token": self.token, "pid": os.getpid()}
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f: json.dump(info, f)
        os.chmod(path, 0o600)
        return path
    def start(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start(); return self
    def close(self):
        self.server.shutdown(); self.server.server_close()
        try: os.unlink(self.path)
        except FileNotFoundError: pass
    def handle(self, raw):   # -> (reply, close_connection); body = BV control.handle, with:
        #   result = self.dispatch(lambda: registry.run(cmd, req.get("params"), self.ctx))
        ...
```
  (`handle`: copy BV's logic verbatim: parse -> dict check -> `hmac.compare_digest` token check closing the connection -> `cmd` str check -> run, mapping `registry.CommandError` to error reply.)
- `serve` CLI verb: `ctx = Quitter()` with `quit()` = `threading.Timer(0.2, self.event.set).start()` (so the reply is sent first); `ctl = Control(ctx, path).start()`; print one JSON line `{"control_file": ctl.path, "port": ...}` and flush; `ctx.event.wait()`; `ctl.close()`; return 0. `send` verb: copy BV `cmd_send` (`no_app` / `bad_request`). Commit `feat(agent): stdlib control channel, serve and send`.

## Task 13: MCP
Tests `tests/test_mcp.py` (subprocess `python -m app.cli mcp`, write JSON-RPC lines to stdin, read stdout lines):
`initialize` echoes protocolVersion + `serverInfo.name == "unreal-loc-tool"`; `notifications/initialized` yields no reply (send it then `ping`; the next stdout line must be the `ping` reply); `tools/list` names == registry ids with `.`->`_`, excludes `app_quit`, each `inputSchema.additionalProperties is False`, read-only commands have `annotations.readOnlyHint True`, `convert_file` False; `tools/call convert_file` on a tmp copy -> `isError False`, content[0].text JSON has `rows`; call with bad params -> `isError True`, text JSON `code=="invalid_params"`; unknown tool -> isError `unknown_command`; unknown method -> JSON-RPC `-32601`; garbage line -> `-32700` and server stays alive; stdout contains only JSON lines. In-process `mcp.handle(req, Backend())` unit test for the same. Also `--connect`: start `serve`, `Backend(connect=True, control_file=F).call("scan.folder", ...)` ok; no file -> `(False, {"code":"no_app",...})`.
Code `app/agent/mcp.py`: **copy BV `mcp.py`**; edits: serverInfo name `unreal-loc-tool`; `tools()` iterates `registry.describe()` skipping `needs_ctx`, adds `"annotations": {"readOnlyHint": not c["mutates"], "title": c["title"] or c["id"]}`; remove png/image handling and `Menu:/Shortcut:` text; `Backend.call` non-connect path: `headless.run(cmd_id, params)` (no window). Wire `mcp` verb (`mcp.serve(mcp.Backend(connect=a.connect, control_file=a.control_file))`). Unskip `test_no_qt.py`. Commit `feat(agent): stdio MCP server`.

## Task 14: plans + e2e
- Create fixture: `venv/bin/python -c "from tests.fx import TRICKY_ROWS, rows_to_csv; rows_to_csv('tests/fixtures/tricky.csv', TRICKY_ROWS)"` and commit `tests/fixtures/tricky.csv` (do not hand-type it).
- Tests: `tests/e2e/test_plans.py` (copy BV's; `Session(f"pytest-{stem}")`; `@pytest.mark.e2e`), `tests/test_plans_unit.py`: `check()` operators (`gte lte gt lt ne contains not_contains matches len`, literal), `_subst`, `run_plan` against a fake session object returning canned replies (pass + fail messages), `_get` list indexing.
- `app/agent/plans.py`: **copy BV `plans.py`**, edits: session dir `tempfile.gettempdir()/unreal-loc-tool-session-{name}`; `start()` launches `[sys.executable, "-m", "app.cli", "serve", "--control-file", str(self.control_file)]` (no Qt env, no `display` arg), waits until `commands.list` replies; keep `check`, `_get`, `_subst` (`$ROOT`, `$TMP`), `run_plan`, `__enter__/__exit__`. `stop()` -> `call("app.quit")`, wait 5 s, else terminate/kill. Wire `plan` verb (BV `cmd_plan` minus `--display`).
- Plans in `tests/e2e/plans/` (BV format; each starts fresh):
  `01_convert_roundtrip.json` (convert `$ROOT/samples/sample.csv` -> `$TMP/out`, `validate.file` the output ok, `convert.file` it back to `$TMP/back`, `file.rows` equals 3 rows `rows.0.key == "start_button"`), `02_tricky_strings.json` (tricky.csv -> po -> csv; `file.rows` of the result: `rows.1.source` contains `Line1`, `rows.2.source == "He said \"hi\""`, `rows.0.namespace == ""`, `total == 10`), `03_scan_batch.json` (scan `$ROOT/samples` csv 5 po 3; batch with `output_dir:"$TMP/b"` converted 8 failed 0; batch with `direction` omitted and no output_dir on a `$TMP` copy is covered by unit tests), `04_validate_diff.json` (validate sample ok; diff before convert: `exists false`, `added.count 3`; convert; diff again `unchanged 3`), `05_errors.json` (unknown cmd, bad param type, unknown param, missing file `not_found`, `.txt` `invalid_params`, `commands.list` still alive afterwards; `Session.stop` quits the server).
  Plans may not write into `$ROOT/samples` (use `output_dir` under `$TMP`).
- Run `venv/bin/python -m pytest -q -m e2e` and `venv/bin/python -m app.cli plan tests/e2e/plans/*.json` (one JSON line per plan, exit 0). Commit `feat(agent): plan runner and e2e plans`.

## Task 15: CI + docs, then push
- `.github/workflows/build.yml`: add job before `build` (copy BV's `test` job, minus the Qt apt-get step): `test` on `ubuntu-latest` + `windows-latest`, python 3.12, `pip install -r requirements-dev.txt`, `python -m pytest -q`; add `needs: test` to `build`. Add `.github/workflows/test.yml`: same test job on `push` to `main` and `pull_request` (build.yml only fires on tags). Keep tag-only release flow. Note: the Linux AppImage step copies `assets/UnrealLocTool.png`, but `assets/` is not in the repo: pre-existing break, flag for phase 4, do not fix here.
- `TESTING.md` (write in BV's shape, ~80 lines): intro (every capability is a registry command reachable from CLI, control channel, MCP); layer table (`pytest -q` = unit/core/registry/CLI/MCP; `pytest -m e2e` = real `serve` process plans; phase 3 adds widget tests); **Headless CLI (agents: start here)** with the 7 verbs and examples (`python -m app.cli run convert.file --params '{"input":"samples/sample.csv","output_dir":"/tmp/out"}'`); exit-code rule (nonzero on error or `failed>0`; errors as JSON on stderr); command table (copy the schema table above); **Control channel** (`serve`, discovery file, protocol, error codes, security: loopback, token, 0600; `path` params read/write any file as the user); **MCP** config `{"command":"python","args":["-m","app.cli","mcp"]}`, tool naming, `--connect`; **Plans** (format, operators, `$ROOT/$TMP`, flattened reply, `pytest -m e2e`); **Adding coverage** (new behaviour -> core function + unit test -> `@command` -> plan); **Fixtures** (`samples/` are goldens; never convert in place; `tricky.csv` is generated from `tests/fx.py`).
- `README.md` (already in the shared template: keep section order; BV order is Download, Features, Usage, Run from source, **Test**, **Built for agents**, Build, **A note**, License): badge -> `python-3.10%2B`; Features: replace "Skips the `.po` header and flags duplicate keys" with correct escapes/multi-line strings, works with PO files lacking `#. Key:`, validate and diff-preview, JSON CLI + MCP; keep the Tkinter line until phase 3; Usage: add a short "From the command line" block; Run from source: "Requires Python 3.10+ (CI uses 3.12)"; add `## Test` (`pip install -r requirements-dev.txt` / `python -m pytest -q`; link TESTING.md) and `## Built for agents` (same style as BV: `python -m app.cli list`, a `run convert.file` example, `convert` sugar, `serve`/`send`, MCP JSON snippet, link TESTING.md; mention "no display or Qt needed") after "Run from source"; add `## A note` ("Built with help from Claude (Anthropic).") before License. Build section unchanged until phase 4.
- Final check: `venv/bin/python -m pytest -q` all green, `venv/bin/python -m app.cli list | head`, `git status` clean of stray files (`tests/test_output`, `samples/**/*.po` changed? must be none: `git diff --stat samples/` empty). Commit `docs: README, TESTING.md; ci: test job` and `git push origin main`. Report usage checkpoint to the user (phase 2 ends).

## Risks / decisions I made
1. **Own PO writer instead of polib's** (design said polib-based): polib's writer would break Unreal shape (stray `#`, wrapped msgids, space-split `#:`); reader uses polib. If Unreal later needs wrapped/multi-line output, revisit.
2. **Batch `output_collision` rule + `convert.batch` returns ok with `failed>0`** (CLI exits 1, MCP `isError:false`): changes old silent-overwrite behaviour in folders with both `X.csv` and `X.po`; agents must read `failed`. Alternative (raise on any failure) loses per-file detail.
3. **Control channel is stdlib and ships in phase 2 via a headless `serve` process** (so e2e/auth are testable before the GUI exists); phase 3 reuses `Control` with a Qt-thread `dispatch` and a window ctx. Risk: threaded server vs Qt main-thread marshalling needs care (`dispatch` hook exists for it).
4. Namespaces containing commas are rejected (`invalid_key`) and plurals collapse to `msgstr[0]` with a warning; real Unreal exports never needed either in the samples, but unverified against a large real project export.
5. `app/unreal_loc_tool.py` shim changes defaults (no output dir now writes beside the input, not cwd) and the shim's `batch_convert*` raise `ValueError` on any per-file failure; tkinter GUI gets this for free.
6. Pre-existing: `assets/` missing breaks the Linux AppImage CI step (phase 4).
