# Testing and agent control

Every capability is a command in one registry (`app/agent/registry.py`, commands in `app/agent/commands.py`). The same
commands are reachable from the headless CLI, a loopback control channel and an MCP server. No display or Qt is needed.
Run `python -m app.cli list` for the table, or `list --json` for schemas.

| Layer | Command | What it covers |
|---|---|---|
| Unit (in-process) | `venv/bin/python -m pytest -q -m "not e2e"` | core (CSV/PO/escapes/batch/diff), registry, commands, CLI, control channel, MCP |
| End-to-end (real process) | `venv/bin/python -m pytest -q -m e2e` | JSON plans against a real `serve` process |

Phase 3 (GUI) adds widget tests. `venv/bin/python -m pytest -q` runs everything.

## Headless CLI (agents: start here)

Output is JSON on stdout. Errors are JSON on stderr. Exit code is nonzero on any error, and also when a result has `failed > 0`.

```bash
python -m app.cli list [--json]
python -m app.cli run convert.file --params '{"input":"samples/sample.csv","output_dir":"/tmp/out"}'   # --params - reads stdin
python -m app.cli batch --actions actions.json [--keep-going]     # [{"cmd": ..., "params": {...}}]; stops at first failure
python -m app.cli convert PATH [--out-dir D] [--project-name N]   # file -> convert.file, folder -> convert.batch
python -m app.cli plan tests/e2e/plans/*.json
python -m app.cli mcp [--connect] [--control-file PATH]
python -m app.cli serve [--control-file PATH]  /  send CMD [--params JSON] [--control-file PATH]
```

Error shape: `{"ok": false, "error": {"code", "message"}}`. Codes: `unknown_command`, `invalid_params`, `not_found`, `bad_format`,
`duplicate_key`, `invalid_key`, `failed`; control channel also `unauthorized`, `bad_request`; MCP also `no_app`; per-file in
batch results `output_collision`. Warnings and errors inside results are issues: `{"code","message","count","keys":[<=10]}`.

## Commands

All paths expand `~`. `convert.*` overwrite existing output.

| id | mutates | params (* required) | result |
|---|---|---|---|
| `convert.file` | yes | `input`*, `output_dir`, `project_name` | `{input, output, direction, rows, warnings}` |
| `convert.batch` | yes | `folder`*, `output_dir`, `recursive`, `direction` auto/csv_to_po/po_to_csv, `targets`, `project_name` | `{folder, converted, failed, files:[{input, output, ok, rows?, warnings?, error?}]}` |
| `scan.folder` | no | `folder`*, `recursive` | `{folder, csv, po, files:[{path, rel, kind, language, size}]}` |
| `validate.file` | no | `path`* | `{path, kind, ok, rows, errors, warnings}` |
| `diff.preview` | no | `input`*, `output_dir`, `limit` | `{input, output, exists, added, removed, changed, unchanged}` |
| `file.rows` | no | `path`*, `offset`, `limit` | `{path, kind, total, offset, rows, warnings}` |
| `commands.list` | no | none | `{commands}` |
| `app.quit` | yes | none (needs a running `serve`) | `{quitting: true}` |

`convert.batch` does not raise on a bad file: read `failed` and each file's `error`. A file whose output would overwrite an
input (for example `X.csv` and `X.po` in one folder with no `output_dir`) fails with `output_collision` and nothing is written.

## Control channel

`python -m app.cli serve` starts a process that holds the channel until `app.quit`; it prints `{"control_file", "port"}`.

- Discovery file: JSON `{"host", "port", "token", "pid"}`, mode 0600. Default `$XDG_RUNTIME_DIR/unreal-loc-tool/control.json`,
  else `<tmp>/unreal-loc-tool-<uid>/control.json`; `--control-file` overrides. Deleted on quit.
- Transport: TCP on 127.0.0.1, random port. Newline-delimited JSON, one request line up to 16 MiB.
- Request `{"id", "token", "cmd", "params"}`. Reply `{"id", "ok": true, "result"}` or `{"id", "ok": false, "error": {"code", "message"}}`.
- Security: loopback only, token compared with `hmac.compare_digest`, a wrong token closes the connection, discovery file 0600.
  Commands that take paths read and write any file as the user, so treat the token as a credential.

## MCP

`python -m app.cli mcp` is a stdio MCP server, one tool per command, id with `.` replaced by `_` (`convert.file` -> `convert_file`).
`app.quit` is not listed. Read-only commands carry `readOnlyHint`. Default: runs in-process. `--connect`: forwards to a running
`serve`. Config: `{"command": "python", "args": ["-m", "app.cli", "mcp"]}`.

## Plans

A plan is a JSON file in `tests/e2e/plans/`: `{"name", "description", "steps": [{"cmd", "params", "expect", "note"}]}`. `expect`
(default `{"ok": true}`) maps a dotted path into the flattened reply (`{"ok": true, **result}` or `{"ok": false, "error": {...}}`)
to a literal or one operator: `gte lte gt lt ne contains not_contains matches len`. `$ROOT` = repo root, `$TMP` = the session dir.
Each plan runs against a fresh `serve` process. Plans never write into `$ROOT/samples`; use `output_dir` under `$TMP`.

## Adding coverage

1. New behaviour: a core function in `app/core/` plus a unit test.
2. Expose it with `@command(...)` in `app/agent/commands.py` (thin wrapper, `_p()` on path params) and a case in `tests/test_commands.py`.
3. Add a plan `NN_name.json` for the end-to-end path.

## Fixtures

`samples/` are goldens: never convert in place (use the `samples_copy` fixture or an `output_dir`). `tests/fixtures/tricky.csv`
is generated from `tests/fx.py` (`rows_to_csv`), not hand-written.
