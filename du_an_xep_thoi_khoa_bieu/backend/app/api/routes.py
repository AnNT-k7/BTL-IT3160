"""HTTP routes. Handlers are plain ``def`` (threadpool): no CPU solver work here,
only bounded validation/projection; solver work goes through the job manager."""
import re

from fastapi import APIRouter, File, Header, Query, Request, Response, UploadFile
from fastapi.responses import JSONResponse

from timetable_ai.core import InputError

from .. import schemas as S
from ..domain.state import stale_parts
from ..domain.uploads import DATA_FILES
from ..errors import ApiError
from ..services import dataset, results as R, runs, views
from ..services import workspace as W

router = APIRouter(prefix='/api')
TOKEN = 'X-Workspace-Token'
KEY_PATTERN = re.compile(r'^[A-Za-z0-9_\-]{1,64}$')
NO_STORE = {'Cache-Control': 'no-store'}


def _app(request: Request):
    return request.app.state.runtime


def _ws(request, token):
    return _app(request).store.find(token)


def _etag(workspace):
    return {'ETag': f'"{workspace.revision}"', **NO_STORE}


def _view(workspace, status=200):
    return JSONResponse(views.workspace_view(workspace), status_code=status, headers=_etag(workspace))


def _mutate(request, token, if_match, fn):
    workspace = _ws(request, token)
    with workspace.lock:
        W.check_revision(workspace, if_match)
        notice = fn(workspace)
        workspace.bump()
        if notice:
            workspace.reset_notice = True
        return _view(workspace)


# ---------------------------------------------------------------- service
@router.get('/health', response_model=S.Health)
def health(request: Request):
    runtime = _app(request)
    return {'status': 'ok', 'version': runtime.version, 'server_epoch': runtime.epoch}


@router.get('/samples', response_model=S.SamplesView)
def samples():
    return {'samples': [{'name': name, 'task': dataset.SAMPLE_TASK[name]} for name in dataset.SAMPLES]}


@router.get('/samples/templates.zip')
def templates():
    return Response(dataset.template_zip(), media_type='application/zip',
                    headers={'Content-Disposition': 'attachment; filename="mau_du_lieu.zip"', **NO_STORE})


# ---------------------------------------------------------------- workspace
@router.post('/workspaces', status_code=201, response_model=S.CreatedWorkspace)
def create_workspace(request: Request):
    workspace = _app(request).store.create()
    with workspace.lock:
        body = {'workspace_token': workspace.token, 'workspace': views.workspace_view(workspace)}
    return JSONResponse(body, status_code=201, headers=_etag(workspace))


@router.get('/workspace', response_model=S.WorkspaceView)
def get_workspace(request: Request, token: str | None = Header(None, alias=TOKEN)):
    workspace = _ws(request, token)
    with workspace.lock:
        return _view(workspace)


@router.delete('/workspace', status_code=204)
def delete_workspace(request: Request, token: str | None = Header(None, alias=TOKEN),
                     if_match: str | None = Header(None)):
    runtime = _app(request)
    workspace = _ws(request, token)
    with workspace.lock:
        W.check_revision(workspace, if_match)
        runtime.store.drop(workspace)
        active = workspace.active_job
    if active is not None:
        runtime.manager.cancel(active)
    return Response(status_code=204, headers=NO_STORE)


@router.put('/workspace/mode', response_model=S.WorkspaceView)
def put_mode(body: S.ModeRequest, request: Request, token: str | None = Header(None, alias=TOKEN),
             if_match: str | None = Header(None)):
    def change(workspace):
        if workspace.ready and workspace.base.formulation == 'ud2' and body.mode != 'fresh':
            raise ApiError(409, 'not_ready')
        workspace.mode = body.mode
    return _mutate(request, token, if_match, change)


# ---------------------------------------------------------------- data
@router.post('/workspace/data/sample', response_model=S.WorkspaceView)
def use_sample(body: S.SampleRequest, request: Request, token: str | None = Header(None, alias=TOKEN),
               if_match: str | None = Header(None)):
    return _mutate(request, token, if_match, lambda ws: W.select_sample(ws, body.name))


@router.post('/workspace/data/files', response_model=S.WorkspaceView)
def upload(request: Request, files: list[UploadFile] = File(...), token: str | None = Header(None, alias=TOKEN),
           if_match: str | None = Header(None)):
    batch = []
    for item in files[:9]:
        batch.append((item.filename or '', item.file.read(2 * 1024 * 1024 + 1)))
    if len(files) > 9:
        batch.extend(('', b'') for _ in files[9:])  # counted by merge_batch as too many
    store = _app(request).store
    return _mutate(request, token, if_match, lambda ws: W.upload_files(ws, batch, store))


@router.delete('/workspace/data/files/{name}', response_model=S.WorkspaceView)
def remove_file(name: str, request: Request, token: str | None = Header(None, alias=TOKEN),
                if_match: str | None = Header(None)):
    if name not in DATA_FILES:
        raise ApiError(404, 'not_found')
    return _mutate(request, token, if_match, lambda ws: W.remove_upload(ws, name, _app(request).store))


@router.delete('/workspace/data/files', response_model=S.WorkspaceView)
def clear_files(request: Request, token: str | None = Header(None, alias=TOKEN), if_match: str | None = Header(None)):
    return _mutate(request, token, if_match, lambda ws: W.clear_uploads(ws, _app(request).store))


@router.get('/workspace/data/tables/{kind}', response_model=S.TableView)
def data_table(kind: str, request: Request, token: str | None = Header(None, alias=TOKEN),
               q: str = Query('', max_length=128), offset: int = Query(0, ge=0, le=10_000_000),
               limit: int = Query(50, ge=1, le=500), effective: bool = False):
    workspace = _ws(request, token)
    with workspace.lock:
        body = views.table(workspace, kind, q.strip(), offset, limit, effective)
        return JSONResponse(body, headers=_etag(workspace))


# ---------------------------------------------------------------- settings and edits
@router.put('/workspace/settings', response_model=S.WorkspaceView)
def put_settings(body: S.SettingsDTO, request: Request, token: str | None = Header(None, alias=TOKEN),
                 if_match: str | None = Header(None)):
    def change(workspace):
        if not workspace.ready:
            raise ApiError(409, 'not_ready')
        W.put_settings(workspace, body.model_dump())
    return _mutate(request, token, if_match, change)


@router.patch('/workspace/edits', response_model=S.WorkspaceView)
def patch_edits(body: S.EditsRequest, request: Request, token: str | None = Header(None, alias=TOKEN),
                if_match: str | None = Header(None)):
    def change(workspace):
        if not workspace.ready:
            raise ApiError(409, 'not_ready')
        W.apply_ops(workspace, [op.model_dump() for op in body.ops])
    return _mutate(request, token, if_match, change)


# ---------------------------------------------------------------- baseline
@router.get('/workspace/baseline', response_model=S.BaselineView)
def get_baseline(request: Request, token: str | None = Header(None, alias=TOKEN)):
    workspace = _ws(request, token)
    with workspace.lock:
        return JSONResponse(W.baseline_view(workspace), headers=_etag(workspace))


@router.put('/workspace/baseline', response_model=S.WorkspaceView)
def put_baseline(body: S.BaselineRequest, request: Request, token: str | None = Header(None, alias=TOKEN),
                 if_match: str | None = Header(None)):
    def change(workspace):
        if not workspace.ready:
            raise ApiError(409, 'not_ready')
        W.select_baseline(workspace, body.source)
    return _mutate(request, token, if_match, change)


@router.post('/workspace/baseline/upload', response_model=S.WorkspaceView)
def upload_baseline(request: Request, file: UploadFile = File(...), token: str | None = Header(None, alias=TOKEN),
                    if_match: str | None = Header(None)):
    content = file.file.read(2 * 1024 * 1024 + 1)
    limits = _app(request).settings.limits

    def change(workspace):
        if not workspace.ready:
            raise ApiError(409, 'not_ready')
        try:
            W.set_baseline(workspace, dataset.parse_baseline(content, limits), 'upload')
        except (InputError, UnicodeError):
            W.reject_baseline(workspace)  # never fall back silently to the earlier baseline
    return _mutate(request, token, if_match, change)


@router.delete('/workspace/baseline', response_model=S.WorkspaceView)
def delete_baseline(request: Request, token: str | None = Header(None, alias=TOKEN),
                    if_match: str | None = Header(None)):
    return _mutate(request, token, if_match, W.clear_baseline)


# ---------------------------------------------------------------- jobs
@router.post('/workspace/jobs', response_model=S.JobView, status_code=202)
def create_job(body: S.JobRequest, request: Request, token: str | None = Header(None, alias=TOKEN),
               if_match: str | None = Header(None), idempotency_key: str | None = Header(None)):
    if idempotency_key is None or not KEY_PATTERN.match(idempotency_key):
        raise ApiError(422, 'invalid_request', fields=[{'field': 'Idempotency-Key'}])
    runtime = _app(request)
    workspace = _ws(request, token)
    job, replayed = runs.submit(runtime.manager, workspace, if_match, idempotency_key, body.model_dump())
    return JSONResponse(runs.job_view(runtime.manager, workspace, job), status_code=200 if replayed else 202,
                        headers=NO_STORE)


@router.get('/jobs/{job_id}', response_model=S.JobView)
def get_job(job_id: str, request: Request, token: str | None = Header(None, alias=TOKEN)):
    runtime = _app(request)
    workspace = _ws(request, token)
    job = runs.find_job(workspace, job_id)
    return JSONResponse(runs.job_view(runtime.manager, workspace, job), headers=NO_STORE)


@router.post('/jobs/{job_id}/cancel', response_model=S.JobView)
def cancel_job(job_id: str, request: Request, token: str | None = Header(None, alias=TOKEN),
               if_match: str | None = Header(None)):
    runtime = _app(request)
    workspace = _ws(request, token)
    with workspace.lock:
        W.check_revision(workspace, if_match)
    job = runs.find_job(workspace, job_id)
    runtime.manager.cancel(job)
    return JSONResponse(runs.job_view(runtime.manager, workspace, job), headers=NO_STORE)


# ---------------------------------------------------------------- results
def _mode(mode):
    if mode not in ('fresh', 'repair'):
        raise ApiError(404, 'not_found')
    return mode


@router.get('/workspace/results/{mode}', response_model=S.ResultView)
def get_result(mode: str, request: Request, token: str | None = Header(None, alias=TOKEN)):
    workspace = _ws(request, token)
    with workspace.lock:
        return JSONResponse(R.result_view(workspace, _mode(mode)), headers=_etag(workspace))


@router.post('/workspace/results/{mode}/explain', response_model=S.ExplainView)
def explain(mode: str, body: S.ExplainRequest, request: Request, token: str | None = Header(None, alias=TOKEN)):
    workspace = _ws(request, token)
    with workspace.lock:
        return JSONResponse(R.explain(workspace, _mode(mode), body.model_dump()), headers=NO_STORE)


@router.post('/workspace/results/{mode}/suggestions/{proposal_id}/apply', response_model=S.WorkspaceView)
def apply_suggestion(mode: str, proposal_id: str, body: S.ApplyRequest, request: Request,
                     token: str | None = Header(None, alias=TOKEN), if_match: str | None = Header(None)):
    def change(workspace):
        entry = workspace.results.get(_mode(mode))
        if (entry is None or entry.result_id != body.result_id or not workspace.ready
                or stale_parts({'fingerprint': entry.parts}, workspace.parts(mode)) or not entry.suggestions
                or entry.suggestions.get('status') != 'done'):
            raise ApiError(409, 'result_not_current')
        item = next((i for i in entry.suggestions['items'] if i['proposal_id'] == proposal_id), None)
        if item is None or item['status'] != 'FEASIBLE':
            raise ApiError(404, 'not_found')
        W.apply_proposal(workspace, entry, item['diff'])
    return _mutate(request, token, if_match, change)


@router.post('/workspace/results/{mode}/adopt-baseline', response_model=S.WorkspaceView)
def adopt(mode: str, request: Request, token: str | None = Header(None, alias=TOKEN),
          if_match: str | None = Header(None)):
    def change(workspace):
        entry = W.current_entry(workspace, _mode(mode))
        if R.entry_state(entry) not in ('FEASIBLE_LOCAL', 'FEASIBLE_OPTIMAL', 'FEASIBLE_INCUMBENT'):
            raise ApiError(409, 'result_not_current')
        W.adopt_result(workspace, mode)
    return _mutate(request, token, if_match, change)


@router.get('/workspace/results/{mode}/export/{name}')
def export(mode: str, name: str, request: Request, token: str | None = Header(None, alias=TOKEN),
           confirm_formula: bool = False):
    workspace = _ws(request, token)
    with workspace.lock:
        content, filename, media = R.export(workspace, _mode(mode), name, confirm_formula)
    return Response(content.encode('utf-8'), media_type=media,
                    headers={'Content-Disposition': f'attachment; filename="{filename}"', **NO_STORE})
