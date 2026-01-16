from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot


class WorkerSignals(QObject):
    finished = Signal()
    error = Signal(str)
    result = Signal(object)


class Worker(QRunnable):
    def __init__(self, fn: Callable[[], Any], signals: WorkerSignals) -> None:
        super().__init__()
        self.fn = fn
        self.signals = signals

    @Slot()
    def run(self) -> None:
        try:
            res = self.fn()
            self.signals.result.emit(res)
        except Exception as e:
            self.signals.error.emit(str(e))
        finally:
            self.signals.finished.emit()


class AsyncRunner:
    def __init__(self) -> None:
        self.pool = QThreadPool.globalInstance()

    def run(self, fn: Callable[[], Any], *, on_result: Callable[[Any], None], on_error: Callable[[str], None], on_finished: Callable[[], None]) -> None:
        signals = WorkerSignals()
        signals.result.connect(on_result)
        signals.error.connect(on_error)
        signals.finished.connect(on_finished)

        worker = Worker(fn=fn, signals=signals)
        self.pool.start(worker)
