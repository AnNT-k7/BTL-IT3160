"""Importable child targets for job-manager fault tests (spawn pickles them by name)."""
import pickle
import time


def bad_tuple(conn, kind, payload):
    conn.send_bytes(pickle.dumps(('ok', 'not-a-dict', 'extra')))
    conn.close()


def bad_pickle(conn, kind, payload):
    conn.send_bytes(b'\x80\x05not a pickle')
    conn.close()


def silent_exit(conn, kind, payload):
    conn.close()


def quick_ok(conn, kind, payload):
    conn.send_bytes(pickle.dumps(('ok', {'value': payload.get('value', 1)})))
    conn.close()


def slow_ok(conn, kind, payload):
    time.sleep(payload.get('seconds', 1))
    conn.send_bytes(pickle.dumps(('ok', {'value': 1})))
    conn.close()
