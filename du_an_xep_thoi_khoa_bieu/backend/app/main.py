"""FastAPI application factory: routes, safe errors, request limits, origin checks,
security headers, the job manager lifecycle, the reaper and dist-only static serving."""
import json
import logging
import secrets
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .api.routes import router
from .config import DIST_DIR, Settings, load_settings
from .errors import ApiError, envelope, log_failure
from .jobs.manager import TERMINAL, JobManager
from .services.runs import publish
from .services.workspace import WorkspaceStore

VERSION = '2.0.0'
MUTATING = {'POST', 'PUT', 'PATCH', 'DELETE'}
STATIC_SUFFIXES = {'.js', '.css', '.svg', '.png', '.ico', '.woff2', '.woff', '.html', '.txt'}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")


class Runtime:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.version = VERSION
        self.epoch = secrets.token_hex(6)
        self.store = WorkspaceStore(settings.limits, self.epoch)
        self.manager = None
        self._stop = threading.Event()
        self._reaper = None

    def start(self):
        limits = self.settings.limits
        self.manager = JobManager(max_running=self.settings.max_running, max_waiting=limits.max_waiting,
                                  queue_wait_max=limits.queue_wait_max, grace=limits.grace,
                                  max_payload=limits.max_payload_bytes,
                                  on_settled=lambda job, data: publish(self.store, job, data))
        self._reaper = threading.Thread(target=self._reap_loop, name='workspace-reaper', daemon=True)
        self._reaper.start()

    def stop(self):
        self._stop.set()
        if self.manager is not None:
            self.manager.shutdown()
        for workspace in self.store.all():
            self.store.drop(workspace)

    def reap_once(self, now=None):
        now = now or time.time()
        limits = self.settings.limits
        for workspace in self.store.expired(now):
            self.store.drop_if_expired(workspace, now)
        for workspace in self.store.all():
            with workspace.lock:
                for job_id, job in list(workspace.jobs.items()):
                    if job.state in TERMINAL and job.finished and now - job.finished > limits.terminal_ttl:
                        del workspace.jobs[job_id]  # key tombstone stays: replay answers job_expired
                        self.manager.forget(job_id)
                        job.context = {'fingerprint': job.context.get('fingerprint')}  # drop snapshot references
                # Published results (with their problem snapshot, suggestions and diagnosis)
                # expire with the same terminal TTL; the view then reports NOT_RUN.
                for mode, entry in list(workspace.results.items()):
                    if now - entry.created > limits.terminal_ttl:
                        del workspace.results[mode]

    def _reap_loop(self):
        while not self._stop.wait(self.settings.limits.reaper_interval):
            try:
                self.reap_once()
            except Exception as exc:  # noqa: BLE001
                log_failure('reaper_failed', exc)


def _json_error(status, code, **kw):
    headers = kw.pop('headers', None)
    return JSONResponse(envelope(code, **kw), status_code=status, headers={'Cache-Control': 'no-store',
                                                                           **(headers or {})})


class GuardMiddleware:
    """Pure ASGI: request-size cap (before multipart buffering), Host/Origin checks for
    mutations, and security headers on every response."""

    def __init__(self, app, *, max_bytes, allowed_hosts, allowed_origins):
        self.app = app
        self.max_bytes = max_bytes
        self.allowed_hosts = set(allowed_hosts)
        self.allowed_origins = set(allowed_origins)

    def _host_ok(self, host):
        name = host.rsplit(':', 1)[0] if host and not host.startswith('[') else host
        return name in self.allowed_hosts

    def _origin_ok(self, origin, host):
        if origin in self.allowed_origins:
            return True
        parts = urlsplit(origin)
        return parts.scheme in ('http', 'https') and parts.netloc == host and self._host_ok(parts.netloc)

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        headers = {k.decode('latin-1').lower(): v.decode('latin-1') for k, v in scope['headers']}
        path = scope['path']
        is_api = path.startswith('/api/') or path == '/api'

        async def reply(response):
            await response(scope, receive, send_with_headers)

        async def send_with_headers(message):
            if message['type'] == 'http.response.start':
                extra = [(b'x-content-type-options', b'nosniff'), (b'referrer-policy', b'no-referrer'),
                         (b'x-frame-options', b'DENY')]
                if is_api:
                    existing = {k.lower() for k, _ in message.get('headers', [])}
                    if b'cache-control' not in existing:
                        extra.append((b'cache-control', b'no-store'))
                else:
                    extra.append((b'content-security-policy', CSP.encode()))
                message['headers'] = list(message.get('headers', [])) + extra
            await send(message)

        host = headers.get('host', '')
        if not self._host_ok(host):
            return await reply(_json_error(400, 'forbidden_origin'))
        if is_api and scope['method'] in MUTATING:
            origin = headers.get('origin')
            if origin is not None and not self._origin_ok(origin, host):
                return await reply(_json_error(403, 'forbidden_origin'))
        length = headers.get('content-length')
        if length is not None:
            try:
                too_big = int(length) > self.max_bytes
            except ValueError:
                too_big = True
            if too_big:
                return await reply(_json_error(413, 'too_large'))
        # Authoritative stream cap: read the whole body here (bounded by max_bytes) before the
        # application sees any of it. Inner parsers (JSON, multipart) would otherwise catch a
        # mid-stream overflow and misreport it, and nothing downstream runs for an oversized body.
        chunks, received, more = [], 0, True
        while more:
            message = await receive()
            if message['type'] == 'http.disconnect':
                return
            if message['type'] != 'http.request':
                continue
            body = message.get('body', b'')
            received += len(body)
            if received > self.max_bytes:
                return await _reply_plain(scope, send_with_headers, _json_error(413, 'too_large'))
            chunks.append(body)
            more = message.get('more_body', False)
        buffered = [{'type': 'http.request', 'body': b''.join(chunks), 'more_body': False}]

        async def replay_receive():
            if buffered:
                return buffered.pop()
            return await receive()

        await self.app(scope, replay_receive, send_with_headers)


async def _reply_plain(scope, send, response):
    async def no_body():
        return {'type': 'http.disconnect'}
    await response(scope, no_body, send)


def create_app(settings: Settings | None = None, *, allowed_hosts=('127.0.0.1', 'localhost'),
               dist_dir: Path | None = DIST_DIR):
    settings = settings or load_settings()
    runtime = Runtime(settings)

    @asynccontextmanager
    async def lifespan(app):
        runtime.start()
        try:
            yield
        finally:
            runtime.stop()

    app = FastAPI(title='Timetable API', version=VERSION, lifespan=lifespan,
                  docs_url='/api/docs' if settings.docs else None, redoc_url=None,
                  openapi_url='/api/openapi.json' if settings.docs else None)
    app.state.runtime = runtime
    app.include_router(router)

    @app.exception_handler(ApiError)
    async def api_error(request, exc: ApiError):
        return _json_error(exc.status, exc.code, fields=exc.fields, reference=exc.reference,
                           extra=exc.extra, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc: RequestValidationError):
        fields = []
        for item in exc.errors()[:20]:
            location = [str(part) for part in item.get('loc', ()) if part not in ('body',)]
            fields.append({'field': '.'.join(location)[:120]})
        return _json_error(422, 'invalid_request', fields=fields)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request, exc: StarletteHTTPException):
        code = 'not_found' if exc.status_code == 404 else 'invalid_request'
        return _json_error(exc.status_code, code)

    @app.exception_handler(Exception)
    async def unexpected(request, exc: Exception):
        return _json_error(500, 'system_error', reference=log_failure('request_failed', exc))

    @app.api_route('/api/{rest:path}', methods=['GET', 'POST', 'PUT', 'PATCH', 'DELETE'], include_in_schema=False)
    async def api_unknown(rest: str):
        return _json_error(404, 'not_found')

    if dist_dir is not None and settings.serve_dist:
        root = Path(dist_dir).resolve()

        @app.get('/{path:path}', include_in_schema=False)
        async def spa(path: str):
            index = root / 'index.html'
            if path:
                candidate = (root / path).resolve()
                if (candidate.is_file() and candidate.is_relative_to(root)
                        and candidate.suffix.lower() in STATIC_SUFFIXES and not candidate.name.endswith('.map')):
                    return FileResponse(candidate)
                if '.' in Path(path).name:
                    return JSONResponse({'detail': 'not found'}, status_code=404)
            if not index.is_file():
                return JSONResponse({'detail': 'frontend not built'}, status_code=503)
            return FileResponse(index, headers={'Cache-Control': 'no-cache'})

    allowed_origins = tuple(settings.cors_origins)
    app.add_middleware(GuardMiddleware, max_bytes=settings.limits.max_request_bytes,
                       allowed_hosts=allowed_hosts, allowed_origins=allowed_origins)
    return app


def export_openapi(path):
    app = create_app(load_settings(docs=True), dist_dir=None)
    Path(path).write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=1, sort_keys=True) + '\n',
                          encoding='utf-8')


logging.getLogger('timetable_api').setLevel(logging.INFO)
