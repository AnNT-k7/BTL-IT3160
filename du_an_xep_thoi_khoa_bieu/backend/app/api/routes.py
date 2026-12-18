"""HTTP routes. Handlers only validate and project; solver work runs in a child process
through the job manager, so a request never blocks on the search."""
import math
from dataclasses import replace

from fastapi import APIRouter, File, Query, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from timetable_ai.pipeline import prepare

from ..domain.uploads import read_batch
from ..errors import ApiError, envelope
from ..jobs.manager import Job
from ..services import dataset as D
from ..services import views as V
from ..services.store import JobRecord

router = APIRouter(prefix='/api')
NO_STORE = {'Cache-Control': 'no-store'}


class SampleRequest(BaseModel):
    name: str = Field(max_length=32)


class RunOptions(BaseModel):
    time_limit: float = Field(5.0, gt=0)
    pool_size: int = Field(10, ge=1)
    seed: int = Field(0, ge=0, le=2 ** 31 - 1)
    runs: int = Field(1, ge=1)
    min_distance: int | None = Field(None, ge=1)


class JobRequest(BaseModel):
    # scope filters, None = all: keep sessions of these courses / with one of these groups / taught by these teachers
    courses: list[str] | None = Field(None, max_length=2000)
    groups: list[str] | None = Field(None, max_length=2000)
    teachers: list[str] | None = Field(None, max_length=2000)
    constraints: dict = Field(default_factory=dict)
    options: RunOptions = Field(default_factory=RunOptions)
    weights: dict | None = None


def _runtime(request: Request):
    return request.app.state.runtime


# ---------------------------------------------------------------- service
@router.get('/health')
def health(request: Request):
    runtime = _runtime(request)
    return {'status': 'ok', 'version': runtime.version, 'solver': 'lns'}


@router.get('/samples')
def samples():
    return {'samples': [{'name': name, 'label': label, 'description': text}
                        for name, (label, text, _path) in D.SAMPLES.items()]}


@router.get('/samples/templates.zip')
def templates():
    return Response(D.template_zip(), media_type='application/zip',
                    headers={'Content-Disposition': 'attachment; filename="mau_du_lieu.zip"', **NO_STORE})


@router.get('/samples/template.xlsx')
def template_xlsx():
    from ..domain.xlsx import files_to_workbook
    return Response(files_to_workbook(D.TEMPLATE_FILES),
                    media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': 'attachment; filename="mau_du_lieu.xlsx"', **NO_STORE})


# ---------------------------------------------------------------- datasets
def _admit(request, files, label, source, kind):
    runtime = _runtime(request)
    evaluation = D.evaluate(files, runtime.settings.limits)
    if evaluation['status'] != 'READY':
        return JSONResponse({**envelope('input_invalid'), 'issues': evaluation['issues']}, status_code=422,
                            headers=NO_STORE)
    dataset = runtime.store.add_dataset(evaluation['problem'], label, source, kind, evaluation['signature'])
    return JSONResponse(V.dataset_view(dataset, runtime.settings.limits), status_code=201, headers=NO_STORE)


@router.post('/datasets/sample')
def use_sample(body: SampleRequest, request: Request):
    if body.name not in D.SAMPLES:
        raise ApiError(404, 'not_found')
    return _admit(request, D.read_sample(body.name), D.SAMPLES[body.name][0], 'sample', 'sample')


@router.post('/datasets')
def upload(request: Request, files: list[UploadFile] = File(...)):
    batch = [(item.filename or '', item.file.read(2 * 1024 * 1024 + 1)) for item in files[:16]]
    if len(files) > 16:
        batch += [('', b'')] * (len(files) - 16)
    loaded, problems = read_batch(batch)
    if problems:
        return JSONResponse({**envelope('input_invalid'), 'issues': problems}, status_code=422, headers=NO_STORE)
    names = [b[0].lower() for b in batch]
    kind = 'xlsx' if names[0].endswith('.xlsx') else 'ectt' if 'instance.ectt' in loaded else 'csv'
    label = batch[0][0][:80] if kind != 'csv' else 'Dữ liệu tải lên (CSV)'
    return _admit(request, loaded, label, 'upload', kind)


@router.get('/datasets/{dataset_id}')
def get_dataset(dataset_id: str, request: Request):
    runtime = _runtime(request)
    return JSONResponse(V.dataset_view(runtime.store.dataset(dataset_id), runtime.settings.limits), headers=NO_STORE)


@router.get('/datasets/{dataset_id}/tables/{kind}')
def data_table(dataset_id: str, kind: str, request: Request, q: str = Query('', max_length=128),
               offset: int = Query(0, ge=0, le=10_000_000), limit: int = Query(50, ge=1, le=500)):
    dataset = _runtime(request).store.dataset(dataset_id)
    return JSONResponse(V.table(dataset, kind, q.strip(), offset, limit), headers=NO_STORE)


# ---------------------------------------------------------------- jobs
@router.post('/datasets/{dataset_id}/jobs', status_code=202)
def create_job(dataset_id: str, body: JobRequest, request: Request):
    runtime = _runtime(request)
    limits = runtime.settings.limits
    dataset = runtime.store.dataset(dataset_id)
    problem = dataset.problem
    options = body.options.model_dump()

    def invalid(message):
        return JSONResponse({**envelope('constraints_invalid'), 'detail_vi': message}, status_code=422,
                            headers=NO_STORE)

    if not math.isfinite(options['time_limit']) or options['time_limit'] > limits.solve_max:
        return invalid(f'Thời gian chạy tối đa {limits.solve_max:g} giây')
    if options['pool_size'] > limits.max_schedules:
        return invalid(f'Số lịch tối đa {limits.max_schedules}')
    if options['runs'] > limits.max_runs:
        return invalid(f'Số seed tối đa {limits.max_runs}')
    scope = {}
    for field, label, key in (('courses', 'học phần', lambda x: {x.course_id}),
                              ('groups', 'nhóm/lớp', lambda x: set(V.session_groups(problem, x))),
                              ('teachers', 'giảng viên', lambda x: {x.teacher_id})):
        chosen = getattr(body, field)
        if chosen is None:
            continue
        known = set().union(*(key(x) for x in problem.sessions))
        unknown = sorted(set(chosen) - known)
        if unknown:
            return invalid(f'Không có {label}: ' + ', '.join(unknown[:10]))
        if set(chosen) != known:
            scope[field] = sorted(set(chosen))
            kept = [x for x in problem.sessions if key(x) & set(chosen)]
            ids = {x.session_id for x in kept}
            problem = replace(problem, sessions=kept,
                              locked_sessions={k: v for k, v in problem.locked_sessions.items() if k in ids})
    if not problem.sessions:
        return invalid('Phạm vi đã chọn (học phần / nhóm / giảng viên) không còn buổi nào để xếp')
    if body.weights:
        if problem.formulation == 'ud2':
            return invalid('Bộ CB-CTT dùng trọng số chuẩn của bài toán, không chỉnh được')
        try:
            weights = {k: float(body.weights[k]) for k in ('late_periods', 'student_gaps', 'preference_penalty')}
        except (KeyError, TypeError, ValueError):
            return invalid('Trọng số cần late_periods, student_gaps, preference_penalty')
        if any(not math.isfinite(v) or not 0 <= v <= 1000 for v in weights.values()):
            return invalid('Trọng số phải trong khoảng 0-1000')
        problem = replace(problem, weights=weights)
    try:
        # names typed by the user are resolved through the Catalog (case/space-insensitive);
        # an unknown name is reported exactly as typed
        _catalog, constraints = prepare(problem, body.constraints)
    except (TypeError, ValueError) as exc:
        return invalid(str(exc)[:300])
    payload = {'problem': problem, 'constraints': constraints,
               'options': {**options, 'explain': True}}
    wall = options['time_limit'] + limits.explain_wall
    job = Job(dataset.id, 'solve', 'lns', payload, wall, {})
    record = JobRecord(job, dataset.id, problem, constraints,
                       {'constraints': constraints.to_dict(), 'options': options, 'weights': body.weights,
                        'courses': scope.get('courses'), 'groups': scope.get('groups'),
                        'teachers': scope.get('teachers')})
    runtime.store.add_job(dataset, record)  # before submit: publication must find the record
    if not runtime.manager.submit(job):
        runtime.store.remove_job(record)
        raise ApiError(429, 'busy', headers={'Retry-After': '10'})
    return JSONResponse(V.job_view(record, runtime.manager), status_code=202, headers=NO_STORE)


@router.get('/jobs/{job_id}')
def get_job(job_id: str, request: Request):
    runtime = _runtime(request)
    return JSONResponse(V.job_view(runtime.store.job(job_id), runtime.manager), headers=NO_STORE)


@router.post('/jobs/{job_id}/cancel')
def cancel_job(job_id: str, request: Request):
    runtime = _runtime(request)
    record = runtime.store.job(job_id)
    runtime.manager.cancel(record.job)
    return JSONResponse(V.job_view(record, runtime.manager), headers=NO_STORE)


@router.get('/jobs/{job_id}/schedules')
def schedules(job_id: str, request: Request, offset: int = Query(0, ge=0, le=10_000),
              limit: int = Query(5, ge=1, le=20)):
    record = _runtime(request).store.job(job_id)
    return JSONResponse(V.schedules_page(record, offset, limit), headers=NO_STORE)


@router.get('/jobs/{job_id}/export/{name}')
def export(job_id: str, name: str, request: Request, view: str = Query('all', pattern='^(group|teacher|room|all)$'),
           key: str = Query('', max_length=128)):
    record = _runtime(request).store.job(job_id)
    if name.startswith('schedule-') and name.endswith('.pdf'):
        try:
            rank = int(name[len('schedule-'):-4])
        except ValueError:
            raise ApiError(404, 'not_found') from None
        content, filename = V.export_pdf(record, rank, view, key)
        return Response(content, media_type='application/pdf',
                        headers={'Content-Disposition': f'attachment; filename="{filename}"', **NO_STORE})
    content, filename = V.export(record, name)
    return Response(content.encode('utf-8'), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{filename}"', **NO_STORE})
