"""Job manager: work runs in a child process; cancel kills it; wall deadline fails it."""
import time

from backend.app.jobs import worker
from backend.app.jobs.manager import Job, JobManager


def wait(job, timeout=30):
    end = time.time() + timeout
    while time.time() < end and not job.settled.is_set():
        time.sleep(0.05)
    return job.state


def test_cancel_kills_a_busy_child():
    manager = JobManager()
    try:
        job = Job('d', 'spin', 'x', {'seconds': 60}, 60, {}, target=worker.spin_job)
        assert manager.submit(job)
        end = time.time() + 20
        while job.process is None and time.time() < end:
            time.sleep(0.05)
        manager.cancel(job)
        assert job.state == 'cancelled'
        job.process.join(5)
        assert not job.process.is_alive()
    finally:
        manager.shutdown()


def test_wall_deadline_fails_the_job():
    manager = JobManager(grace=0.2)
    try:
        job = Job('d', 'sleep', 'x', {'seconds': 60}, 0.5, {}, target=worker.sleep_job)
        manager.submit(job)
        assert wait(job) == 'failed' and job.error['code'] == 'deadline'
    finally:
        manager.shutdown()


def test_queue_is_bounded():
    manager = JobManager(max_running=1, max_waiting=1)
    try:
        jobs = [Job('d', 'sleep', 'x', {'seconds': 30}, 30, {}, target=worker.sleep_job) for _ in range(3)]
        accepted = [manager.submit(job) for job in jobs]
        assert accepted.count(False) >= 1
    finally:
        manager.shutdown()
