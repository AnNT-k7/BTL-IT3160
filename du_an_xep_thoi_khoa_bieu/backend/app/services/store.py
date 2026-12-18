"""In-memory datasets and solver jobs.

Identifiers are 128-bit random tokens: knowing a dataset or job id is the capability to
read it (the app only listens on loopback). Idle datasets expire after ``dataset_ttl``;
finished jobs after ``job_ttl``. Every schedule a job publishes is re-validated here,
against the dataset snapshot and the job's constraints, before it can be shown or exported.
"""
import secrets
import threading
import time
from dataclasses import dataclass, field

from timetable_ai.core import Slot
from timetable_ai.lns import Constraints, violations

from ..errors import ApiError, log, new_reference
from ..jobs.manager import TERMINAL


@dataclass
class Dataset:
    id: str
    problem: object
    label: str
    source: str            # 'sample' | 'upload'
    kind: str              # 'csv' | 'xlsx' | 'ectt' | 'sample'
    signature: str
    created: float = field(default_factory=time.time)
    touched: float = field(default_factory=time.time)
    jobs: list = field(default_factory=list)


@dataclass
class JobRecord:
    job: object
    dataset_id: str
    problem: object          # snapshot actually solved (weights overrides applied)
    constraints: Constraints
    request: dict
    result: dict | None = None
    error: str | None = None
    created: float = field(default_factory=time.time)


class Store:
    def __init__(self, limits):
        self.limits = limits
        self.lock = threading.Lock()
        self.datasets = {}
        self.jobs = {}

    # ------------------------------------------------------------ datasets
    def add_dataset(self, problem, label, source, kind, signature):
        with self.lock:
            if len(self.datasets) >= self.limits.max_datasets:
                idle = [d for d in self.datasets.values() if not self._busy(d)]
                if not idle:
                    raise ApiError(503, 'capacity')
                self._drop(min(idle, key=lambda d: d.touched))
            dataset = Dataset(secrets.token_urlsafe(16), problem, label, source, kind, signature)
            self.datasets[dataset.id] = dataset
            return dataset

    def dataset(self, dataset_id):
        with self.lock:
            dataset = self.datasets.get(dataset_id)
            if dataset is None:
                raise ApiError(404, 'not_found')
            dataset.touched = time.time()
            return dataset

    def _busy(self, dataset):
        return any(self.jobs[j].job.state not in TERMINAL for j in dataset.jobs if j in self.jobs)

    def _drop(self, dataset):
        self.datasets.pop(dataset.id, None)
        for job_id in dataset.jobs:
            self.jobs.pop(job_id, None)

    # ------------------------------------------------------------ jobs
    def add_job(self, dataset, record):
        with self.lock:
            finished = [j for j in dataset.jobs if j in self.jobs and self.jobs[j].job.state in TERMINAL]
            while len(dataset.jobs) >= self.limits.max_jobs_per_dataset and finished:
                old = finished.pop(0)
                dataset.jobs.remove(old)
                self.jobs.pop(old, None)
            self.jobs[record.job.id] = record
            dataset.jobs.append(record.job.id)

    def remove_job(self, record):
        with self.lock:
            self.jobs.pop(record.job.id, None)
            dataset = self.datasets.get(record.dataset_id)
            if dataset is not None and record.job.id in dataset.jobs:
                dataset.jobs.remove(record.job.id)

    def job(self, job_id):
        with self.lock:
            record = self.jobs.get(job_id)
        if record is None:
            raise ApiError(404, 'not_found')
        return record

    def publish(self, job, data):
        """Job-manager callback (monitor thread). Stores a re-validated result."""
        with self.lock:
            record = self.jobs.get(job.id)
        if record is None or data is None:
            return
        schedules = []
        for item in data.get('schedules', []):
            assignment = {sid: Slot(day, period, room) for sid, (day, period, room) in item['assignment'].items()}
            if violations(record.problem, record.constraints, assignment):
                reference = new_reference()
                log.error('event=invalid_schedule ref=%s', reference)
                record.error = reference
                continue
            schedules.append({**item, 'assignment': assignment})
        record.result = {**data, 'schedules': schedules}

    # ------------------------------------------------------------ expiry
    def reap(self, now=None):
        now = now or time.time()
        with self.lock:
            for dataset in list(self.datasets.values()):
                if not self._busy(dataset) and now - dataset.touched > self.limits.dataset_ttl:
                    self._drop(dataset)
            for job_id, record in list(self.jobs.items()):
                job = record.job
                if job.state in TERMINAL and job.finished and now - job.finished > self.limits.job_ttl:
                    self.jobs.pop(job_id, None)
                    dataset = self.datasets.get(record.dataset_id)
                    if dataset is not None and job_id in dataset.jobs:
                        dataset.jobs.remove(job_id)
