# Testing and agent control

Every capability is a command in one registry (`app/agent/registry.py`, commands in `app/agent/commands.py`). The same
commands are reachable from the headless CLI, a loopback control channel and an MCP server. No display or Qt is needed.
Run `python -m app.cli list` for the table, or `list --json` for schemas.

| Layer | Command | What it covers |
|---|---|---|
| Unit (in-process) | `venv/bin/python -m pytest -q -m "not e2e"` | core (CSV/PO/escapes/batch/diff), registry, commands, CLI, control channel, MCP |
| End-to-end (real process) | `venv/bin/python -m pytest -q -m e2e` | JSON plans against a real `serve` process |
| GUI | `QT_QPA_PLATFORM=offscreen venv/bin/python -m pytest -q tests/ui` and `-m e2e` (GUI plans) | widgets, controller, window, `ui.*` commands, GUI/registry parity, screenshot; GUI plans against a real GUI process |

`QT_QPA_PLATFORM=offscreen venv/bin/python -m pytest -q` runs everything. Without PySide6 installed, `tests/ui` is ignored.

## Headless CLI (agents: start here)

Output is JSON on stdout. Errors are JSON on stderr. Exit code is nonzero on any error, and also when a result has `failed > 0`. A `validate.file` of an invalid file is a normal result (`ok: false`, exit 0); read `ok` and `errors`.

```bash
python -m app.cli list [--json]
python -m app.cli run convert.file --params '{"input":"samples/sample.csv","output_dir":"/tmp/out","overwrite":true}'   # --params - reads stdin
python -m app.cli batch --actions actions.json [--keep-going]     # [{"cmd": ..., "params": {...}}]; stops at first failure
python -m app.cli convert PATH [--out-dir D] [--project-name N] [--overwrite]   # file -> convert.file, folder -> convert.batch
python -m app.cli plan tests/e2e/plans/*.json
python -m app.cli mcp [--connect] [--control-file PATH] [--timeout S]
python -m app.cli serve [--control-file PATH]  /  send CMD [--params JSON] [--control-file PATH] [--timeout S]
```

Error shape: `{"ok": false, "error": {"code", "message"}}`. Codes: `unknown_command`, `invalid_params`, `not_found`, `bad_format`,
`duplicate_key`, `invalid_key`, `failed`; control channel also `unauthorized`, `bad_request`; `send`/MCP also `no_app` (cannot reach the app) and `timeout` (reached it, no reply in `--timeout` seconds, default 30; the command may still be running); per-file in
batch results `output_collision`. Warnings and errors inside results are issues: `{"code","message","count","keys":[<=10]}`.

## GUI process

`python -m app.main --control [--control-file P]` opens the window and the same control channel as `serve`. It prints JSON
with the discovery path on stdout (`{"control_file": ...}`); protocol and security are as below. `ui.*` commands and `app.quit` run on the Qt
main thread; pure commands (`convert.*`, `scan.folder`, ...) run on the connection's own thread so the window stays responsive. Other flags: `--open PATH` (open a folder or file at startup), `--screenshot PNG` (render the window and exit
0 on success), `--size WxH` (default `1100x720`). `python -m app.cli list` shows no `ui.*` commands: they need a running GUI
(reach them with `send` or a GUI plan).

`ULT_CONFIG_DIR` points the saved settings (layout, recent folders) at a throwaway directory; tests and `gui_session` set it.

## Commands

All paths expand `~`; an empty path string is `invalid_params`. `convert.*` do not replace existing output unless `overwrite` is true: they fail with `output_exists` (per file in a batch). With `overwrite`, results list `replaced`.

| id | mutates | params (* required) | result |
|---|---|---|---|
| `convert.file` | yes | `input`*, `output_dir`, `project_name`, `overwrite` | `{input, output, direction, rows, warnings, replaced?}` |
| `convert.batch` | yes | `folder`*, `output_dir`, `recursive`, `direction` auto/csv_to_po/po_to_csv, `targets`, `project_name`, `overwrite` | `{folder, converted, failed, replaced?, files:[{input, output, ok, rows?, warnings?, error?}]}` |
| `scan.folder` | no | `folder`*, `recursive` | `{folder, csv, po, files:[{path, rel, kind, language, size}]}` |
| `validate.file` | no | `path`* | `{path, kind, ok, rows, errors, warnings}` |
| `diff.preview` | no | `input`*, `output_dir`, `limit` | `{input, output, exists, added, removed, changed, unchanged}` |
| `file.rows` | no | `path`*, `offset`, `limit` | `{path, kind, total, offset, rows, warnings}` |
| `file.preview` | no | `path`*, `start_line` (default 1), `max_lines` (default 5000, cap 100000) | `{path, size, encoding utf-8/utf-8-sig, line_ending lf/crlf/mixed/none, total_lines, start_line, truncated, lines, replaced}` (raw text lines without terminators; streams the file) |
| `commands.list` | no | none | `{commands}` |
| `app.quit` | yes | none (needs a running `serve`) | `{quitting: true}` |

`convert.batch` does not raise on a bad file: read `failed` and each file's `error`. A file whose output would overwrite an
input (for example `X.csv` and `X.po` in one folder with no `output_dir`) fails with `output_collision` and nothing is written. An `output_dir` inside `folder` is excluded from the scan, so re-runs never convert their own outputs. CSV parsing is strict: extra or missing fields, bad quotes and duplicate headers fail with `bad_format` and a line number.

## Control channel

`python -m app.cli serve` starts a process that holds the channel until `app.quit`; it prints `{"control_file", "port"}`.

- Discovery file: JSON `{"host", "port", "token", "pid"}`, mode 0600. Default `$XDG_RUNTIME_DIR/unreal-loc-tool/control.json`,
  else `<tmp>/unreal-loc-tool-<uid>/control.json`; `--control-file` overrides. The default directory must be a real directory you own with mode 0700, otherwise startup fails. The file is written to a temp name with `O_NOFOLLOW` and renamed into place, so a planted symlink is never followed. A second instance on the same path refuses to start while the first still answers (`already running`). Deleted on quit, on SIGTERM/SIGHUP (`serve`), and only if it still holds this instance's token.
- Transport: TCP on 127.0.0.1, random port. Newline-delimited JSON, one request line up to 16 MiB once authenticated. Before authentication a line is capped at 64 KiB (a larger first request is accepted only if its `token` field is correct and appears in the first 512 bytes, which `client.call` guarantees), idle connections are dropped after 10 s, at most 64 connections are served at once, and unparseable (even deeply nested) input gets `bad_request`.
- Request `{"id", "token", "cmd", "params"}`. Reply `{"id", "ok": true, "result"}` or `{"id", "ok": false, "error": {"code", "message"}}`.
- Security: loopback only, token compared with `hmac.compare_digest`, a wrong token closes the connection, discovery file 0600. Plan names (`plan` verb, `Session`) may only contain letters, digits, `_`, `-`, `.`: anything else is `bad_request`.
  Commands that take paths read and write any file as the user, so treat the token as a credential.

## MCP

`python -m app.cli mcp` is a stdio MCP server, one tool per command, id with `.` replaced by `_` (`convert.file` -> `convert_file`).
`app.quit` is not listed. Read-only commands carry `readOnlyHint`. Default: runs in-process. `--connect`: forwards to a running
`serve`. Config: `{"command": "python", "args": ["-m", "app.cli", "mcp"]}`.

## Plans

A plan is a JSON file in `tests/e2e/plans/`: `{"name", "description", "steps": [{"cmd", "params", "expect", "note"}]}`. `expect`
(default `{"ok": true}`) maps a dotted path into the flattened reply (`{"ok": true, **result}` or `{"ok": false, "error": {...}}`)
to a literal or one operator: `gte lte gt lt ne contains not_contains matches len`. `$ROOT` = repo root, `$TMP` = the session dir, `$SAMPLES` = per-session pristine copy of git-tracked `samples/` (tests/fx.py `SAMPLES`; never the live dir).
Each plan runs against a fresh `serve` process. Plans never write into `$ROOT/samples`; use `output_dir` under `$TMP`.

## GUI commands (`ui.*`)

Only available over the control channel of a running GUI. `wait` (where listed) waits for scans, checks, diffs and runs to finish.

| id | what it does |
|---|---|
| `ui.open` | open folders/files like a drop or the Open dialog (`paths`, `add`, `wait`) |
| `ui.drop` | drop paths on the drop zone with the real handler (`paths`, `shift`, `wait`) |
| `ui.drag` | preview a drag over the drop zone (enter) or end it (leave) |
| `ui.select` | set which files are checked (`all`, `none`, `ready`, `paths`) |
| `ui.check` | check or uncheck one file |
| `ui.filter` | set the filter chip and/or filter text |
| `ui.focus` | select a file row (Details and diff) |
| `ui.output` | set the Output & Run options |
| `ui.convert` | press Convert (nothing checked is not an error) |
| `ui.stop` | press Stop during a run |
| `ui.wait` | wait until the GUI is idle (`timeout_ms`) |
| `ui.action` | trigger a menu action |
| `ui.state` | everything visible in the window as JSON (read-only) |
| `ui.preview` | the Preview panel (dock): `{path, total_lines, truncated, wrap, visible (dock shown), height, find: {query, count}}` (`ui.state` has it as `preview`) |
| `ui.screenshot` | render the window or a part to PNG (`path`, or base64) |

## GUI plans

Same plan format as above, in `tests/e2e/gui_plans/`, run against a real GUI process by `gui_session` (`app/agent/plans.py`,
offscreen, throwaway `ULT_CONFIG_DIR`); `tests/e2e/test_gui_plans.py` runs them. GUI fixtures live in `tests/fixtures/gui`.

Parity rule: `tests/ui/test_parity.py` fails if a registry command has neither a GUI path nor an entry in its `CLI_ONLY` list,
and checks that the "Show as command" text equals what was sent. Add a GUI path (or a `CLI_ONLY` entry) with each new command.

Regenerate the README screenshot:

```bash
QT_QPA_PLATFORM=offscreen venv/bin/python -m app.main --open samples --screenshot assets/screenshot.png --size 1100x720
```

## Adding coverage

1. New behaviour: a core function in `app/core/` plus a unit test.
2. Expose it with `@command(...)` in `app/agent/commands.py` (thin wrapper, `_p()` on path params) and a case in `tests/test_commands.py`.
3. Add a plan `NN_name.json` for the end-to-end path.

## Fixtures

`samples/` are goldens: never convert in place (use the `samples_copy` fixture or an `output_dir`). `tests/fixtures/tricky.csv`
is generated from `tests/fx.py` (`rows_to_csv`), not hand-written.

PO read warnings (`warnings` in results): `no_msgctxt`, `plural`, `fuzzy`, `msgctxt_no_namespace` (msgctxt without a comma), `obsolete_dropped` (`#~` entries are not converted).
