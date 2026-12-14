"""Supported way to start the web app on this computer.

    python run_app.py [--port 8000]      React build + API on http://127.0.0.1:8000
    python run_app.py --dev              Vite (5173) + API (8000) as children of this console

The server binds to loopback only; there is no option to listen on a public address.
Build the frontend once with ``npm ci --prefix frontend`` then ``npm run build --prefix frontend``.
"""
import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
HOST = '127.0.0.1'
DEV_ORIGINS = 'http://127.0.0.1:5173,http://localhost:5173'


def _port(parser, value, default):
    port = default if value is None else value
    if not 1024 <= port <= 65535:
        parser.error('port must be between 1024 and 65535')
    return port


def serve(port, *, require_dist=True):
    sys.path.insert(0, str(APP_DIR))
    import uvicorn
    from backend.app.config import DIST_DIR
    from backend.app.main import create_app
    if require_dist and not (DIST_DIR / 'index.html').is_file():
        sys.exit('Chưa có bản dựng giao diện. Chạy: npm ci --prefix frontend && npm run build --prefix frontend')
    app = create_app(dist_dir=DIST_DIR if require_dist else None)
    print(f'Mở http://{HOST}:{port} trong trình duyệt. Nhấn Ctrl+C để dừng.', flush=True)
    uvicorn.run(app, host=HOST, port=port, proxy_headers=False, server_header=False, date_header=False,
                access_log=False, log_level='warning')


def _stop(processes):
    for process in processes:
        if process.poll() is None:
            if os.name == 'nt':
                subprocess.run(['taskkill', '/T', '/F', '/PID', str(process.pid)], capture_output=True, check=False)
            else:
                process.send_signal(signal.SIGTERM)
    for process in processes:
        try:
            process.wait(10)
        except subprocess.TimeoutExpired:
            process.kill()


def dev(port):
    npm = shutil.which('npm')
    if npm is None:
        sys.exit('Cần Node.js/npm để chạy chế độ phát triển.')
    if hasattr(signal, 'SIGBREAK'):  # Ctrl+Break / console break: stop both children too
        signal.signal(signal.SIGBREAK, signal.default_int_handler)
    env = dict(os.environ, TIMETABLE_DEV_CORS=DEV_ORIGINS, TIMETABLE_PORT=str(port))
    api = subprocess.Popen([sys.executable, str(APP_DIR / 'run_app.py'), '--api-only', '--port', str(port)],
                           cwd=APP_DIR, env=env)
    web = subprocess.Popen([npm, 'run', 'dev', '--prefix', str(APP_DIR / 'frontend')], cwd=APP_DIR, env=env)
    print(f'Giao diện phát triển: http://{HOST}:5173 (API {HOST}:{port}). Nhấn Ctrl+C để dừng cả hai.', flush=True)
    interrupted = False
    try:
        while api.poll() is None and web.poll() is None:
            time.sleep(0.5)
    except KeyboardInterrupt:
        interrupted = True
    finally:
        _stop([web, api])
    return 0 if interrupted else (api.returncode or web.returncode or 0)


def _safe_console():
    # A real Windows console prints Unicode natively; a redirected stream may use a legacy code
    # page, where Vietnamese messages must not crash the launcher.
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, 'reconfigure') and not stream.isatty():
            stream.reconfigure(encoding='utf-8', errors='replace')


def main(argv=None):
    _safe_console()
    parser = argparse.ArgumentParser(description='Start the timetable web app on this computer.')
    parser.add_argument('--port', type=int, default=None, help='local API/app port (default 8000)')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--dev', action='store_true', help='run Vite dev server and API together')
    group.add_argument('--api-only', action='store_true', help=argparse.SUPPRESS)
    options = parser.parse_args(argv)
    sys.path.insert(0, str(APP_DIR))
    from backend.app.config import load_settings  # TIMETABLE_PORT (see config.example.txt), clamped
    port = _port(parser, options.port, load_settings().port)
    if options.dev:
        return dev(port)
    serve(port, require_dist=not options.api_only)
    return 0


if __name__ == '__main__':
    sys.exit(main())
