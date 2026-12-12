"""Background QThread worker for non-blocking analysis, generation, validation, and export."""

from __future__ import annotations

import traceback
from typing import Any, Callable

from PySide6.QtCore import QThread, Signal


class PipelineWorker(QThread):
    """Runs any callable pipeline step off the main GUI thread with progress reporting."""

    progress = Signal(int, str)
    succeeded = Signal(object)
    failed = Signal(str, str)  # (short_error, full_traceback)

    def __init__(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        super().__init__()
        self.fn = fn
        self.args = args
        self.kwargs = kwargs

    def run(self) -> None:
        try:
            if "progress" in self.kwargs and self.kwargs["progress"] is True:
                self.kwargs["progress"] = self._emit_progress
            result = self.fn(*self.args, **self.kwargs)
            self.succeeded.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc), traceback.format_exc())

    def _emit_progress(self, pct: int, msg: str) -> None:
        self.progress.emit(pct, msg)
