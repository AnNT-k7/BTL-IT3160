"""Launcher text and loopback start (R10)."""
import ast
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[2]
LAUNCHER = APP_DIR / 'run_app.py'
MOJIBAKE = ('Ã', 'Æ', 'á»', 'Ä‘', 'áº', 'â€')


def _literals():
    tree = ast.parse(LAUNCHER.read_text(encoding='utf-8'))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            out.append(node.value)
    return out


def test_launcher_source_is_clean_utf8_vietnamese():
    raw = LAUNCHER.read_bytes()
    assert not raw.startswith(b'\xef\xbb\xbf')
    text = '\n'.join(_literals())
    assert not [marker for marker in MOJIBAKE if marker in text]
    for expected in ('Chưa có bản dựng giao diện', 'trong trình duyệt. Nhấn Ctrl+C để dừng.',
                     'Cần Node.js/npm để chạy chế độ phát triển.', 'Nhấn Ctrl+C để dừng cả hai.'):
        assert expected in text


def _free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def test_api_only_launch_prints_vietnamese_and_serves_loopback():
    port = _free_port()
    env = dict(os.environ, PYTHONIOENCODING='cp1252')  # legacy code page must not crash or garble
    process = subprocess.Popen([sys.executable, str(LAUNCHER), '--api-only', '--port', str(port)], cwd=APP_DIR,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    try:
        line = process.stdout.readline().decode('utf-8')
        assert line.startswith(f'Mở http://127.0.0.1:{port} trong trình duyệt'), line
        deadline = time.time() + 20
        while True:
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/health', timeout=2) as response:
                    assert response.status == 200
                    break
            except OSError:
                if time.time() > deadline:
                    raise
                time.sleep(0.2)
    finally:
        process.kill()
        process.wait(10)
