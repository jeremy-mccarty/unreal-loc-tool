"""Run registry commands with no window. (Phase 3 extends this with an offscreen GUI window.)"""
from app.agent import registry


def run(cmd, params=None):
    return registry.run(cmd, params, ctx=None)
