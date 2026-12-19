import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SAMPLES = ROOT / "samples"


@pytest.fixture
def samples_copy(tmp_path):
    return shutil.copytree(SAMPLES, tmp_path / "samples")


def run_cli(*args, stdin=None):
    return subprocess.run([sys.executable, "-m", "app.cli", *args], cwd=ROOT, input=stdin,
                          capture_output=True, text=True, timeout=60)
