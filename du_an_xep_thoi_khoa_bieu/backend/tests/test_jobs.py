"""JobManager lifecycle and fault tests with real spawn children."""
import subprocess
import sys
import textwrap
import time

import pytest

from backend.app.jobs import worker
from backend.app.jobs.manager import TERMINAL, Job, JobManager

from . import helpers


def wait_terminal(job, timeout=30):
    assert job.settled.wait(timeout), f'job stuck in {job.state}'
    return job.state


@pytest.fixture
def manager():
    settled = []
    mgr = JobManager(max_running=1, max_waiting=2, queue_wait_max=30, grace=0.5,
                     on_settled=lambda job, data: settled.append((job.id, job.state, data)))
    mgr.settled_log = settled
    yield mgr
    mgr.shutdown()


def make(target, payload=None, budget=10):
    return Job('ws', 'solve', 'fresh', payload or {}, budget, {'fingerprint': 'f'}, target=target)


def test_success_publishes_before_terminal(manager):
    job = make(helpers.quick_ok, {'value': 7})
    assert manager.submit(job)
    assert wait_terminal(job) == 'succeeded'
    # the publication callback ran while pollers still saw a non-terminal state
    assert manager.settled_log == [(job.id, 'running', {'value': 7})]


def test_publish_exception_becomes_failed_once():
    calls = []

    def boom(job, data):
        calls.append((job.state, data))
        if data is not None:
            raise RuntimeError('synthetic')

    mgr = JobManager(on_settled=boom, grace=0.5)
    try:
        job = make(helpers.quick_ok)
        mgr.submit(job)
        assert wait_terminal(job) == 'failed'
        assert job.error['code'] == 'crash' and job.error['reference'].startswith('E-')
        assert [c for c in calls if c[1] is None] == [('failed', None)]  # cleanup callback exactly once
    finally:
        mgr.shutdown()


@pytest.mark.parametrize('target', [helpers.bad_tuple, helpers.bad_pickle, helpers.silent_exit])
def test_malformed_frames_fail_and_monitor_survives(manager, target):
    job = make(target)
    manager.submit(job)
    assert wait_terminal(job) == 'failed' and job.error['code'] == 'crash'
    follow = make(helpers.quick_ok)
    manager.submit(follow)
    assert wait_terminal(follow) == 'succeeded'


def test_deadline_kills_child(manager):
    job = make(worker.sleep_job, {'seconds': 30}, budget=0.5)
    manager.submit(job)
    assert wait_terminal(job, 15) == 'failed' and job.error == {'code': 'deadline'}
    assert not job.process.is_alive()


def test_cancel_running_and_repeat(manager):
    job = make(worker.spin_job, {'seconds': 30})
    manager.submit(job)
    deadline = time.time() + 15
    while job.process is None and time.time() < deadline:
        time.sleep(0.05)
    assert manager.cancel(job) == 'cancelled'
    assert not job.process.is_alive()
    assert manager.cancel(job) == 'cancelled'


def test_queue_cap_and_cancel_queued(manager):
    running = make(worker.sleep_job, {'seconds': 30})
    a, b, c = make(helpers.quick_ok), make(helpers.quick_ok), make(helpers.quick_ok)
    assert manager.submit(running)
    deadline = time.time() + 10
    while running.state != 'running' and time.time() < deadline:
        time.sleep(0.02)
    assert manager.submit(a) and manager.submit(b)
    assert not manager.submit(c)  # max_waiting=2
    assert manager.cancel(a) == 'cancelled'
    assert manager.cancel(running) == 'cancelled'
    assert wait_terminal(b) == 'succeeded'
    assert all(j.state in TERMINAL for j in (running, a, b))


def test_queue_wait_ceiling():
    mgr = JobManager(max_running=1, max_waiting=2, queue_wait_max=0.5, grace=0.5)
    try:
        blocker = make(worker.sleep_job, {'seconds': 30})
        waiting = make(helpers.quick_ok)
        mgr.submit(blocker)
        mgr.submit(waiting)
        assert wait_terminal(waiting, 10) == 'failed' and waiting.error == {'code': 'queue_timeout'}
    finally:
        mgr.shutdown()


ORPHAN_SCRIPT = textwrap.dedent('''
    import sys, time
    sys.path.insert(0, {root!r})
    from backend.app.jobs import worker
    from backend.app.jobs.manager import Job, JobManager
    if __name__ == '__main__':
        mgr = JobManager()
        job = Job('ws', 'solve', 'fresh', {{'seconds': 120}}, 300, {{}}, target=worker.sleep_job)
        mgr.submit(job)
        while job.process is None or job.process.pid is None:
            time.sleep(0.05)
        print(job.process.pid, flush=True)
        time.sleep(120)
''')


def _alive(pid):
    if sys.platform == 'win32':
        out = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True).stdout
        return str(pid) in out
    import os
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def test_child_exits_when_parent_is_killed(tmp_path):
    from .conftest import APP_DIR
    script = tmp_path / 'parent.py'
    script.write_text(ORPHAN_SCRIPT.format(root=str(APP_DIR)), encoding='utf-8')
    parent = subprocess.Popen([sys.executable, str(script)], stdout=subprocess.PIPE, text=True)
    try:
        child_pid = int(parent.stdout.readline().strip())
        assert _alive(child_pid)
        parent.kill()  # abrupt: no shutdown hooks run
        parent.wait(10)
        deadline = time.time() + 15
        while _alive(child_pid) and time.time() < deadline:
            time.sleep(0.2)
        assert not _alive(child_pid), 'orphaned solver child survived its parent'
    finally:
        if parent.poll() is None:
            parent.kill()
