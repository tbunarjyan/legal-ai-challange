"""Long pipeline calls, made watchable over HTTP.

A learn run on a live backend is a minute of work and a generate run can be
several, which is longer than a browser should hold a request open. So a run
becomes a job: started in a worker thread, given an id immediately, and narrated
over Server-Sent Events from the stage listener the pipeline already publishes to.

Nothing here interprets a stage - `store.runs.observing()` hands them over as the
pipeline emits them, which is why adding a new pipeline stage needs no change in
this file or in the frontend.
"""

from __future__ import annotations

import queue
import threading
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

from lps.observability import StageEvent, log
from lps.storage import Store

Status = Literal["running", "done", "failed"]

# Sent when a job produces nothing for this long, so an idle proxy does not close
# a connection that is only waiting on a slow model.
HEARTBEAT_SECONDS = 15.0
# Kept so a browser that reconnects mid-run still sees what it missed. Bounded
# because a job's events are a progress narration, not the audit trail - that is
# in SQLite, under the run id.
MAX_EVENTS_PER_JOB = 500


@dataclass
class Event:
    """One thing worth telling the browser."""

    kind: Literal["stage", "done", "failed", "heartbeat"]
    payload: dict[str, Any]

    def sse(self) -> str:
        """This event as an SSE frame."""
        import json

        return f"event: {self.kind}\ndata: {json.dumps(self.payload)}\n\n"


@dataclass
class Job:
    """One pipeline call in flight, and what it has said so far."""

    job_id: str
    kind: str
    status: Status = "running"
    run_id: str = ""
    result: Any = None
    error: str = ""
    started_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    events: list[Event] = field(default_factory=list)
    # Each subscriber gets its own queue, so two browsers watching one job do not
    # steal each other's events.
    subscribers: list[queue.Queue[Event]] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def publish(self, event: Event) -> None:
        with self.lock:
            if event.kind != "heartbeat":
                self.events.append(event)
                del self.events[:-MAX_EVENTS_PER_JOB]
            for subscriber in list(self.subscribers):
                subscriber.put(event)

    def subscribe(self) -> queue.Queue[Event]:
        """A queue primed with what has already happened.

        Replaying the backlog is what makes a late subscriber correct: the browser
        opens its stream after the POST returns, by which time a cached run can
        already be finished.
        """
        channel: queue.Queue[Event] = queue.Queue()
        with self.lock:
            for event in self.events:
                channel.put(event)
            self.subscribers.append(channel)
        return channel

    def unsubscribe(self, channel: queue.Queue[Event]) -> None:
        with self.lock:
            if channel in self.subscribers:
                self.subscribers.remove(channel)

    @property
    def finished(self) -> bool:
        return self.status != "running"


class JobRegistry:
    """The jobs this process has run. In memory, and deliberately so.

    Jobs are progress narration for a browser that is watching now. Everything
    durable - the stage timeline, the call trace, the template, the document - is
    already written to SQLite by the pipeline, and is what the Runs page reads.
    A restart therefore loses nothing but the live view of an interrupted run.
    """

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def start(self, kind: str, work: Callable[[Store], Any], store: Store) -> Job:
        """Run `work` in a thread, publishing its stages as they happen.

        `work` is handed the store so that it can be the same call the CLI makes.
        Its return value is serialised into the `done` event by the caller's
        `serialise`, which happens on this thread rather than the request's.
        """
        job = Job(job_id=uuid.uuid4().hex[:12], kind=kind)
        with self._lock:
            self._jobs[job.job_id] = job

        def listen(event: StageEvent) -> None:
            job.run_id = job.run_id or event.run_id
            job.publish(
                Event(
                    "stage",
                    {
                        "run_id": event.run_id,
                        "position": event.position,
                        "stage": event.stage,
                        "status": event.status,
                        "detail": event.detail,
                    },
                )
            )

        def run() -> None:
            try:
                with store.runs.observing(listen):
                    job.result = work(store)
                job.status = "done"
                job.publish(Event("done", {"job_id": job.job_id, "run_id": job.run_id}))
            except Exception as error:  # a failed run is a result, not a crash
                job.status = "failed"
                job.error = f"{type(error).__name__}: {error}"
                log.exception("job %s (%s) failed", job.job_id, job.kind)
                job.publish(Event("failed", {"job_id": job.job_id, "error": job.error}))

        threading.Thread(target=run, name=f"lps-{kind}-{job.job_id}", daemon=True).start()
        return job

    def stream(self, job: Job) -> Iterator[str]:
        """SSE frames for `job` until it finishes.

        Ends the stream itself rather than leaving the browser to notice, because
        an EventSource reconnects on a silent close and would start the backlog
        over.
        """
        channel = job.subscribe()
        try:
            while True:
                try:
                    event = channel.get(timeout=HEARTBEAT_SECONDS)
                except queue.Empty:
                    if job.finished:
                        return
                    yield Event("heartbeat", {"job_id": job.job_id}).sse()
                    continue
                yield event.sse()
                if event.kind in ("done", "failed"):
                    return
        finally:
            job.unsubscribe(channel)


registry = JobRegistry()
