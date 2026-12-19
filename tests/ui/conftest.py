import pytest

import app.ui.commands  # noqa: F401  (registers ui.*; needed by tests that reference them)


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("ULT_CONFIG_DIR", str(tmp_path / "cfg"))


@pytest.fixture
def samples_gui(samples_copy):
    return samples_copy


def settle(win, ms=10000):
    return win.controller.wait_idle(ms)  # Controller arrives in B4
