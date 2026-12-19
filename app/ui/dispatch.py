import threading
from concurrent.futures import Future, TimeoutError as FutureTimeout
from PySide6.QtCore import QObject, Qt, Signal
from app.agent.registry import CommandError

class MainThreadDispatcher(QObject):
    """dispatch(fn) for app.agent.control.Control: run fn on the Qt main thread, return its result or re-raise its exception."""
    _call = Signal(object, object)

    def __init__(self, timeout=120):
        super().__init__()                      # must be created on the main thread
        self._main, self.timeout = threading.get_ident(), timeout
        self._call.connect(self._run, Qt.QueuedConnection)

    def _run(self, fn, fut):
        if not fut.set_running_or_notify_cancel():
            return
        try:
            fut.set_result(fn())
        except BaseException as exc:            # CommandError included: Control.handle formats it
            fut.set_exception(exc)

    def __call__(self, fn):
        if threading.get_ident() == self._main:
            return fn()
        fut = Future()
        self._call.emit(fn, fut)
        try:
            return fut.result(timeout=self.timeout)
        except FutureTimeout:
            raise CommandError("failed", f"GUI did not answer within {self.timeout}s") from None
