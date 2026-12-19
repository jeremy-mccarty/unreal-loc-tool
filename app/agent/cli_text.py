"""Render a registry call as shell text (Qt-free). One form only: it round-trips through `python -m app.cli run`."""
import json
import shlex


def render_command(cmd_id, params) -> str:
    return f"python -m app.cli run {cmd_id} --params {shlex.quote(json.dumps(params, ensure_ascii=False, sort_keys=True))}"
