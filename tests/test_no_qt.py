import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]


@pytest.mark.skip(reason="agent modules land in tasks 9-13")
def test_agent_path_has_no_gui_imports():
    code = ("import sys, app.core, app.agent.registry, app.agent.commands, app.agent.control, app.agent.mcp, app.agent.plans, app.cli\n"
            "bad = [m for m in sys.modules if m.split('.')[0] in ('PySide6','PyQt5','PyQt6','tkinter','sv_ttk')]\n"
            "sys.exit(1 if bad else 0)")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
