import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).parents[1]
collect_ignore = [] if all(importlib.util.find_spec(m) for m in ("PySide6", "pytestqt")) else ["ui"]
from tests.fx import SAMPLES  # noqa: E402  pristine per-session copy of tracked samples/


@pytest.fixture
def samples_copy(tmp_path):
    return shutil.copytree(SAMPLES, tmp_path / "samples")


def run_cli(*args, stdin=None):
    return subprocess.run([sys.executable, "-m", "app.cli", *args], cwd=ROOT, input=stdin,
                          capture_output=True, text=True, timeout=60)
