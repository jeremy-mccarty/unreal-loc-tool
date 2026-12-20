import json
import shlex
import subprocess
import sys
from tests.fx import SAMPLES

from app.agent import registry
from app.agent.cli_text import render_command
from tests.conftest import ROOT


def test_round_trip_quoting():
    params = {"folder": "/tmp/it's a \"dir\"/日本語 x", "recursive": True}
    parts = shlex.split(render_command("scan.folder", params))
    assert parts[:5] == ["python", "-m", "app.cli", "run", "scan.folder"] and parts[5] == "--params"
    assert json.loads(parts[6]) == params and len(parts) == 7


def test_runs_same_as_registry():
    params = {"folder": str(SAMPLES)}
    parts = shlex.split(render_command("scan.folder", params))
    parts[0] = sys.executable
    p = subprocess.run(parts, cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout)
    out = out.get("result", out)
    assert out == registry.run("scan.folder", params)
