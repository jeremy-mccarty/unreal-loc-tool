"""Run registry commands on QThreadPool; results come back on the creating thread by signal."""
from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal

from app.agent import registry
from app.agent.registry import CommandError

_alive: set = set()   # keep signal objects referenced until they fired


class _Signals(QObject):
    done = Signal(object, object)   # result, error (CommandError | None)


class _Job(QRunnable):
    def __init__(self, cmd, params, sig):
        super().__init__()
        self.cmd, self.params, self.sig = cmd, params, sig

    def run(self):
        try:
            result, error = registry.run(self.cmd, self.params), None
        except CommandError as exc:
            result, error = None, exc
        except Exception as exc:  # noqa: BLE001
            result, error = None, CommandError("failed", f"{type(exc).__name__}: {exc}")
        self.sig.done.emit(result, error)


def call_async(cmd, params, on_done, pool=None):
    """Run registry.run(cmd, params) (no ctx) on a worker; on_done(result, error) runs on the calling (Qt) thread."""
    sig = _Signals()
    _alive.add(sig)

    def finish(result, error):
        _alive.discard(sig)
        on_done(result, error)
    sig.done.connect(finish, Qt.QueuedConnection)
    (pool or QThreadPool.globalInstance()).start(_Job(cmd, params, sig))
