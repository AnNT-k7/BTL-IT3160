"""Bounded process job manager (one per server process).

- Each job runs in its own spawn ``Process`` connected by a one-way Pipe.
- Global cap on running children (default 1, configurable 1-2) and waiting jobs (8).
- A per-job reader thread blocks on the pipe, so a slow or partial frame never stalls
  the monitor; killing the child closes the pipe and ends the reader.
- The monitor thread (never the event loop) starts queued jobs, enforces the wall
  deadline (measured from child start) and the queue-wait ceiling, detects crashed
  children and malformed frames.
- Completion is two-phase: the job enters ``finalizing`` (still non-terminal to
  pollers), the publication callback runs outside the manager lock, and only then
  does the job become ``succeeded`` (or ``failed`` if publication raised). A client
  therefore never observes ``succeeded`` before its result is stored.
- Every terminal transition happens once; cancel during finalizing waits for the
  real outcome; repeated cancel returns the actual terminal state.
"""
import collections
import itertools
import multiprocessing
import pickle
import secrets
import threading
import time
from datetime import datetime, timezone

from ..errors import log, new_reference
from . import worker

TERMINAL = ('succeeded', 'failed', 'cancelled')


def now_iso(ts=None):
    return datetime.fromtimestamp(ts or time.time(), timezone.utc).isoformat(timespec='seconds')


class Job:
    _seq = itertools.count(1)

    def __init__(self, workspace_id, kind, mode, payload, wall_budget, context, target=None):
        self.id = secrets.token_urlsafe(16)
        self.seq = next(Job._seq)
        self.workspace_id = workspace_id
        self.kind = kind
        self.mode = mode
        self.payload = payload
        self.wall_budget = wall_budget
        self.context = context  # parent-side snapshot identity (never sent to the client raw)
        self.target = target or worker.child_main
        self.state = 'queued'
        self.finalizing = False
        self.submitted = time.time()
        self.started = None
        self.finished = None
        self.error = None  # {'code', 'reference'?}
        self.result_id = None
        self.outcome = None
        self.process = None
        self.conn = None
        self.reader = None
        self.message = None  # ('ok', data) | ('error', type_name) set by the reader thread
        self.deadline = None
        self.queued_at = time.monotonic()
        self.settled = threading.Event()


def _read_frame(job, max_payload):
    try:
        blob = job.conn.recv_bytes(max_payload)
        message = pickle.loads(blob)
        if not (isinstance(message, tuple) and len(message) == 2 and message[0] in ('ok', 'error')):
            message = ('error', 'MalformedFrame')
        elif message[0] == 'ok' and not isinstance(message[1], dict):
            message = ('error', 'MalformedFrame')
    except Exception as exc:  # noqa: BLE001 - EOF, oversize, unpickling, anything: a failed job
        message = ('error', type(exc).__name__)
    job.message = message


class JobManager:
    def __init__(self, *, max_running=1, max_waiting=8, queue_wait_max=120.0, grace=5.0,
                 max_payload=8 * 1024 * 1024, on_settled=None, poll_interval=0.05):
        self.max_running = max_running
        self.max_waiting = max_waiting
        self.queue_wait_max = queue_wait_max
        self.grace = grace
        self.max_payload = max_payload
        self.on_settled = on_settled
        self.poll_interval = poll_interval
        self.lock = threading.Lock()
        self.queue = collections.deque()
        self.running = {}
        self.jobs = {}
        self.accepting = True
        self._ctx = multiprocessing.get_context('spawn')
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name='job-monitor', daemon=True)
        self._thread.start()

    # ------------------------------------------------------------ admission
    def submit(self, job):
        """Atomic admission; returns False when the waiting queue is full or shutting down."""
        with self.lock:
            if not self.accepting or len(self.queue) >= self.max_waiting:
                return False
            self.jobs[job.id] = job
            self.queue.append(job)
            return True

    def queued_position(self, job):
        with self.lock:
            for index, item in enumerate(self.queue, 1):
                if item is job:
                    return index
        return None

    def get(self, job_id):
        with self.lock:
            return self.jobs.get(job_id)

    def forget(self, job_id):
        with self.lock:
            job = self.jobs.get(job_id)
            if job is not None and job.state in TERMINAL:
                del self.jobs[job_id]

    # ------------------------------------------------------------ settle helpers
    def _terminal_locked(self, job, state, error=None):
        if job.state in TERMINAL:
            return False
        job.state = state
        job.error = error
        job.finished = time.time()
        self.running.pop(job.id, None)
        job.settled.set()
        return True

    @staticmethod
    def _reap(process, conn):
        if process is not None:
            try:
                if process.is_alive():
                    process.terminate()
                    process.join(2)
                    if process.is_alive():
                        process.kill()
                        process.join(2)
                else:
                    process.join(0.1)
            except (OSError, ValueError, AssertionError):
                pass
        if conn is not None:
            try:
                conn.close()
            except OSError:
                pass

    def _publish(self, job, data):
        """Run the publication callback; return an error dict if it failed."""
        if self.on_settled is None:
            return None
        try:
            self.on_settled(job, data)
        except Exception as exc:  # noqa: BLE001
            reference = new_reference()
            log.error('event=publish_failed ref=%s type=%s', reference, type(exc).__name__)
            return {'code': 'crash', 'reference': reference}
        return None

    def _finish(self, job, state, error, data):
        """Two-phase completion for a job already removed from the queue/running set."""
        if state == 'succeeded':
            failure = self._publish(job, data)
            with self.lock:
                self._terminal_locked(job, 'failed' if failure else 'succeeded', failure)
            if failure:
                self._publish(job, None)  # let the store record the failure (active-job cleanup)
        else:
            with self.lock:
                changed = self._terminal_locked(job, state, error)
            if changed:
                self._publish(job, None)

    # ------------------------------------------------------------ cancellation
    def cancel(self, job):
        with self.lock:
            if job.state in TERMINAL:
                return job.state
            if job.finalizing:
                waiting = True
            else:
                waiting = False
                if job.state == 'queued':
                    try:
                        self.queue.remove(job)
                    except ValueError:
                        pass
                process, conn = job.process, job.conn
                self.running.pop(job.id, None)
                job.finalizing = True
        if waiting:
            job.settled.wait(10)
            return job.state
        self._reap(process, conn)
        self._finish(job, 'cancelled', None, None)
        return job.state

    # ------------------------------------------------------------ monitor
    def _start(self, job):
        reader = writer = process = None
        try:
            reader, writer = self._ctx.Pipe(duplex=False)
            process = self._ctx.Process(target=job.target, args=(writer, job.kind, job.payload), daemon=True)
            process.start()
        except Exception as exc:  # noqa: BLE001 - release whatever was created
            self._reap(process, reader)
            if writer is not None:
                try:
                    writer.close()
                except OSError:
                    pass
            raise exc
        writer.close()
        job.process, job.conn = process, reader
        job.reader = threading.Thread(target=_read_frame, args=(job, self.max_payload),
                                      name='job-reader', daemon=True)
        job.reader.start()

    def _loop(self):
        while not self._stop.is_set():
            to_finish = []
            to_start = []
            with self.lock:
                now = time.monotonic()
                for job in list(self.queue):
                    if now - job.queued_at > self.queue_wait_max:
                        self.queue.remove(job)
                        job.finalizing = True
                        to_finish.append((job, 'failed', {'code': 'queue_timeout'}, None, None))
                while self.queue and len(self.running) + len(to_start) < self.max_running and self.accepting:
                    job = self.queue.popleft()
                    job.state = 'running'
                    job.started = time.time()
                    self.running[job.id] = job
                    to_start.append(job)
                for job in list(self.running.values()):
                    if job in to_start or job.finalizing:
                        continue
                    if job.message is not None:
                        kind, value = job.message
                        job.finalizing = True
                        self.running.pop(job.id, None)
                        if kind == 'ok':
                            to_finish.append((job, 'succeeded', None, value, job.process))
                        else:
                            reference = new_reference()
                            log.error('event=job_failed ref=%s type=%s', reference, value)
                            to_finish.append((job, 'failed', {'code': 'crash', 'reference': reference}, None,
                                              job.process))
                    elif job.deadline is not None and now > job.deadline:
                        job.finalizing = True
                        self.running.pop(job.id, None)
                        to_finish.append((job, 'failed', {'code': 'deadline'}, None, job.process))
                    elif job.process is not None and not job.process.is_alive() and not job.reader.is_alive():
                        job.finalizing = True
                        self.running.pop(job.id, None)
                        reference = new_reference()
                        log.error('event=job_exit ref=%s code=%s', reference, job.process.exitcode)
                        to_finish.append((job, 'failed', {'code': 'crash', 'reference': reference}, None,
                                          job.process))
            for job in to_start:
                try:
                    self._start(job)
                    with self.lock:
                        job.deadline = time.monotonic() + job.wall_budget + self.grace
                        job.payload = None  # the child owns its snapshot now
                        cancelled = job.state in TERMINAL
                    if cancelled:
                        self._reap(job.process, job.conn)
                except Exception as exc:  # noqa: BLE001
                    reference = new_reference()
                    log.error('event=job_start_failed ref=%s type=%s', reference, type(exc).__name__)
                    with self.lock:
                        self.running.pop(job.id, None)
                        job.finalizing = True
                    to_finish.append((job, 'failed', {'code': 'crash', 'reference': reference}, None, None))
            for job, state, error, data, process in to_finish:
                if process is not None:
                    self._reap(process, job.conn)
                self._finish(job, state, error, data)
            self._stop.wait(self.poll_interval)

    # ------------------------------------------------------------ shutdown
    def shutdown(self):
        with self.lock:
            self.accepting = False
            pending = list(self.queue) + list(self.running.values())
            self.queue.clear()
            for job in pending:
                job.finalizing = True
                self.running.pop(job.id, None)
        for job in pending:
            self._reap(job.process, job.conn)
            self._finish(job, 'cancelled', {'code': 'shutdown'}, None)
        self._stop.set()
        self._thread.join(2)

    def running_count(self):
        with self.lock:
            return len(self.running)
