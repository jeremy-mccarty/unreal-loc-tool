"""Run every JSON plan in tests/e2e/plans against a real `serve` process via app.agent.plans."""
import json
from pathlib import Path

import pytest

from app.agent.plans import Session, run_plan

from tests.fx import SAMPLES  # noqa: E402

PLANS = sorted((Path(__file__).parent / "plans").glob("*.json"))


@pytest.mark.e2e
@pytest.mark.parametrize("plan_file", PLANS, ids=lambda p: p.stem)
def test_plan(plan_file):
    plan = json.loads(plan_file.read_text())
    with Session(f"pytest-{plan_file.stem}") as s:
        fails = run_plan(s, plan, samples=SAMPLES)
    assert not fails, "\n".join(fails)
