"""Sequential batch scheduler for repair jobs.

Design (PLAN CP-1 / BACKLOG E-3):

- **Sequential** — one job at a time; results come back in input order.
- **Wall-clock timeout per attempt** — the repair call runs in a daemon
  thread the scheduler joins with ``timeout_s``. On expiry the attempt's
  cancel event is set (adapters abort their poll loops) and the attempt
  counts as a transient timeout; a straggler thread cannot block or corrupt
  the batch (results are only read after a clean join).
- **Cancellation** — ``cancel()`` is terminal for the batch: the in-flight
  attempt is told to stop, and every job that has not produced a result
  returns ``cancelled=True`` without starting.
- **Retry, transient only** — ``EndpointUnavailable``/``EndpointTimeout``
  (and join-timeouts) are retried up to ``retries`` extra times; rejections,
  protocol errors, cancellations, and preservation failures are deterministic
  and never retried.
- **Continue on error** — one bad job must not abort the batch (mirror of the
  batch-translator rule); each result carries its own classified error.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, replace
from typing import Any, Sequence

from PIL import Image

from .endpoints import InpaintEndpoint
from .errors import RETRYABLE_ENDPOINT_ERRORS, EndpointCancelled
from .pipeline import RepairReport, repair_image

__all__ = ["Job", "JobResult", "SequentialScheduler"]


@dataclass(frozen=True)
class Job:
    """One repair unit: the images plus the pipeline knobs for it."""

    original: Image.Image
    mask: Image.Image
    label: str = ""
    context_px: int = 64
    margin_px: int = 0
    feather_px: float = 0.0


@dataclass(frozen=True)
class JobResult:
    """Outcome of a single job — success carries the verification report,
    failure carries the taxonomy-classified error."""

    index: int
    label: str
    ok: bool
    attempts: int
    elapsed_s: float
    report: RepairReport | None = None
    error: str | None = None
    error_type: str | None = None
    cancelled: bool = False

    @property
    def verified(self) -> bool:
        return self.ok and self.report is not None and self.report.ok


class SequentialScheduler:
    """Runs jobs one at a time against one endpoint, with timeout + cancel."""

    def __init__(
        self,
        endpoint: InpaintEndpoint,
        *,
        timeout_s: float = 120.0,
        retries: int = 1,
    ):
        if timeout_s <= 0:
            raise ValueError("timeout_s must be positive")
        if retries < 0:
            raise ValueError("retries must be >= 0")
        self.endpoint = endpoint
        self.timeout_s = float(timeout_s)
        self.retries = int(retries)
        self._cancel = threading.Event()
        self._inflight: threading.Event | None = None

    # -- public controls ----------------------------------------------------

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def cancel(self) -> None:
        """Terminal for this batch: abort the in-flight attempt (if any) and
        skip every job that has not produced a result."""
        self._cancel.set()
        inflight = self._inflight
        if inflight is not None:
            inflight.set()

    # -- execution ----------------------------------------------------------

    def run(self, jobs: Sequence[Job]) -> list[JobResult]:
        """Run ``jobs`` sequentially; never raises for job-level failures."""
        return [self._run_one(index, job) for index, job in enumerate(jobs)]

    def _run_one(self, index: int, job: Job) -> JobResult:
        label = job.label or f"job-{index}"
        started = time.monotonic()
        max_attempts = 1 + self.retries
        attempts = 0
        last_transient: BaseException | None = None

        while attempts < max_attempts:
            if self._cancel.is_set():
                return self._result(
                    index, label, attempts, started,
                    error="cancelled before completion",
                    error_type="cancelled", cancelled=True,
                )
            attempts += 1
            outcome = self._attempt(index, label, job)
            if isinstance(outcome, JobResult):
                return replace(
                    outcome,
                    attempts=attempts,
                    elapsed_s=time.monotonic() - started,
                )
            last_transient = outcome  # retryable failure, budget decides below

        return self._result(
            index, label, attempts, started,
            error=str(last_transient) or "retries exhausted",
            error_type=type(last_transient).__name__ if last_transient else "unknown",
            cancelled=self._cancel.is_set(),
        )

    def _attempt(self, index: int, label: str, job: Job) -> JobResult | BaseException:
        """One attempt. Returns a :class:`JobResult` when the outcome is
        definitive (success / deterministic failure / cancel), or the
        transient :class:`BaseException` when it may be retried."""
        cancel_event = threading.Event()
        previous = getattr(self.endpoint, "cancel_event", None)
        had_cancel_attr = hasattr(self.endpoint, "cancel_event")
        self._inflight = cancel_event
        if had_cancel_attr:
            self.endpoint.cancel_event = cancel_event
        box: dict[str, Any] = {}

        def target() -> None:
            try:
                box["report"] = repair_image(
                    job.original,
                    job.mask,
                    self.endpoint,
                    context_px=job.context_px,
                    margin_px=job.margin_px,
                    feather_px=job.feather_px,
                )
            except BaseException as exc:  # noqa: BLE001 — classified below, never raised here
                box["exc"] = exc

        worker = threading.Thread(
            target=target, name=f"repair-{label}", daemon=True
        )
        worker.start()
        worker.join(self.timeout_s)
        timed_out = worker.is_alive()
        if timed_out:
            cancel_event.set()  # tell the adapter to stop polling
        self._inflight = None
        if had_cancel_attr:
            self.endpoint.cancel_event = previous

        batch_cancelled = self._cancel.is_set()
        if timed_out:
            exc: BaseException = TimeoutError(
                f"attempt exceeded {self.timeout_s}s"
            )
            if batch_cancelled:
                return self._result(
                    index, label, 0, time.monotonic(),
                    error="cancelled during attempt",
                    error_type="cancelled", cancelled=True,
                )
            return exc  # transient — retryable
        exc = box.get("exc")
        if exc is None:
            _final, report = box["report"]  # repair_image → (image, report)
            return JobResult(
                index, label, ok=True, attempts=0, elapsed_s=0.0, report=report
            )
        if isinstance(exc, EndpointCancelled) or batch_cancelled:
            return self._result(
                index, label, 0, time.monotonic(),
                error=str(exc) or "cancelled",
                error_type=type(exc).__name__, cancelled=True,
            )
        if isinstance(exc, RETRYABLE_ENDPOINT_ERRORS):
            return exc  # transient — retryable
        return self._result(
            index, label, 0, time.monotonic(),
            error=str(exc) or type(exc).__name__,
            error_type=type(exc).__name__, cancelled=False,
        )

    # -- helpers ------------------------------------------------------------

    @staticmethod
    def _result(
        index: int,
        label: str,
        attempts: int,
        started: float,
        *,
        error: str,
        error_type: str,
        cancelled: bool,
    ) -> JobResult:
        return JobResult(
            index, label, ok=False, attempts=attempts,
            elapsed_s=time.monotonic() - started,
            error=error, error_type=error_type, cancelled=cancelled,
        )
