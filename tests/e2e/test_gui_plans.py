"""Run every JSON plan in tests/e2e/gui_plans against a real GUI process (offscreen) over the control channel."""
import json
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from app.agent.plans import gui_session, run_plan  # noqa: E402

from tests.fx import SAMPLES  # noqa: E402

PLANS = sorted((Path(__file__).parent / "gui_plans").glob("*.json"))


@pytest.mark.e2e
@pytest.mark.parametrize("plan_file", PLANS, ids=lambda p: p.stem)
def test_gui_plan(plan_file):
    plan = json.loads(plan_file.read_text())
    with gui_session(f"pytest-gui-{plan_file.stem}") as s:
        fails = run_plan(s, plan, samples=SAMPLES)
    assert not fails, "\n".join(fails)
