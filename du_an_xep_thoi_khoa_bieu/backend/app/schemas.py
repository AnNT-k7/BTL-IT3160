"""Closed Pydantic DTOs for every request and response (extra fields forbidden).

Numbers are finite and bounded; booleans are never accepted as integers (StrictInt /
StrictBool); slots use ``day, start_period, room_id``; tuple maps are explicit arrays.
"""
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, StringConstraints

ID = Annotated[str, StringConstraints(min_length=1, max_length=128)]
Mode = Literal['fresh', 'repair']
Weight = Annotated[Union[StrictInt, StrictFloat], Field(ge=0, le=100, allow_inf_nan=False)]
Period = Annotated[StrictInt, Field(ge=1, le=24)]


class Closed(BaseModel):
    model_config = ConfigDict(extra='forbid')


# ---------------------------------------------------------------- shared shapes
class SlotDTO(Closed):
    day: str
    start_period: int
    room_id: str


class IssueDTO(Closed):
    code: str
    message_vi: str
    file: str | None = None
    row: int | None = None
    field: str | None = None


class ErrorBody(Closed):
    code: str
    message_vi: str
    reference: str | None = None
    fields: list[dict] | None = None


class ErrorEnvelope(Closed):
    error: ErrorBody
    revision: int | None = None
    job_id: str | None = None


# ---------------------------------------------------------------- requests
class ModeRequest(Closed):
    mode: Mode


class SampleRequest(Closed):
    name: Literal['demo', 'repair_demo']


class WeightsDTO(Closed):
    late_periods: Weight
    student_gaps: Weight
    preference_penalty: Weight


class CostsDTO(Closed):
    day: Weight
    period: Weight
    room: Weight


class FreshSettings(Closed):
    limit: Annotated[Union[StrictInt, StrictFloat], Field(ge=0, le=60, allow_inf_nan=False)]
    optimize: StrictBool
    improve_limit: Annotated[Union[StrictInt, StrictFloat], Field(ge=0, le=10, allow_inf_nan=False)]


class RepairSettings(Closed):
    limit: Annotated[Union[StrictInt, StrictFloat], Field(ge=0, le=60, allow_inf_nan=False)]
    costs: CostsDTO


class SettingsDTO(Closed):
    weights: WeightsDTO
    fresh: FreshSettings
    repair: RepairSettings


class CellDTO(Closed):
    room_id: ID
    day: ID
    period: Period


class OpAvailability(Closed):
    op: Literal['availability_set']
    teacher_id: ID
    day: ID
    period: Period
    available: StrictBool


class OpSize(Closed):
    op: Literal['size_set']
    session_id: ID
    size: Annotated[StrictInt, Field(ge=0, le=2 ** 31 - 1)]


class OpOutageAdd(Closed):
    op: Literal['outage_add']
    room_id: ID
    day: ID
    periods: Annotated[list[Period], Field(min_length=1, max_length=24)]


class OpOutageReopen(Closed):
    op: Literal['outage_reopen']
    cells: Annotated[list[CellDTO], Field(min_length=1, max_length=2400)]


class OpLock(Closed):
    op: Literal['lock']
    session_id: ID


class OpUnlock(Closed):
    op: Literal['unlock']
    session_ids: Annotated[list[ID], Field(min_length=1, max_length=500)]


class OpReset(Closed):
    op: Literal['reset']


EditOp = Annotated[Union[OpAvailability, OpSize, OpOutageAdd, OpOutageReopen, OpLock, OpUnlock, OpReset],
                   Field(discriminator='op')]


class EditsRequest(Closed):
    ops: Annotated[list[EditOp], Field(min_length=1, max_length=200)]


class BaselineRequest(Closed):
    source: Literal['dataset', 'fresh_result', 'repair_result']


Fingerprint = Annotated[str, StringConstraints(pattern=r'^[0-9a-f]{64}$')]


class SolveJob(Closed):
    kind: Literal['solve']
    expected_fingerprint: Fingerprint


class RepairJob(Closed):
    kind: Literal['repair']
    expected_fingerprint: Fingerprint


class SuggestOptions(Closed):
    allowed: Annotated[list[Literal['unlock', 'open_room', 'open_availability']], Field(min_length=1, max_length=3)]
    max_trials: Annotated[StrictInt, Field(ge=1, le=50)]
    time_limit: Annotated[Union[StrictInt, StrictFloat], Field(ge=0, le=30, allow_inf_nan=False)]


class SuggestJob(Closed):
    kind: Literal['suggest']
    mode: Mode
    expected_fingerprint: Fingerprint
    result_id: ID
    suggest: SuggestOptions


class DiagnoseJob(Closed):
    kind: Literal['diagnose']
    mode: Mode
    expected_fingerprint: Fingerprint
    target: Literal['result', 'baseline']
    result_id: ID | None = None


JobRequest = Annotated[Union[SolveJob, RepairJob, SuggestJob, DiagnoseJob], Field(discriminator='kind')]


class ExplainRequest(Closed):
    session_id: ID
    day: ID
    start_period: Period
    room_id: ID


class ApplyRequest(Closed):
    confirm: Literal[True]
    result_id: ID


# ---------------------------------------------------------------- responses
class Summary(Closed):
    sessions: int
    rooms: int
    teachers: int
    groups: int
    days: int
    periods: int


class Dims(Closed):
    days: list[str]
    periods_per_day: int
    room_ids: list[str]
    teacher_ids: list[str]
    session_ids: list[str]


class DataView(Closed):
    formulation: Literal['legacy', 'ud2'] = 'legacy'
    status: Literal['NO_DATA', 'INPUT_INVALID', 'READY']
    reason: str | None = None
    issues: list[IssueDTO]
    files: list[str]
    required: list[str]
    optional: list[str]
    summary: Summary | None = None
    dims: Dims | None = None
    clamped: dict | None = None
    generation: int = 0


class AvailabilityEdit(Closed):
    teacher_id: str
    day: str
    period: int
    available: bool


class SizeEdit(Closed):
    session_id: str
    before: int
    after: int
    fits: bool


class OutageView(Closed):
    room_id: str
    day: str
    period: int
    source: Literal['file', 'user']


class LockView(Closed):
    session_id: str
    slot: SlotDTO
    source: Literal['file', 'user']


class LockCandidate(Closed):
    session_id: str
    slot: SlotDTO


class EditsView(Closed):
    count: int
    availability: list[AvailabilityEdit]
    sizes: list[SizeEdit]
    outages: list[OutageView]
    locks: list[LockView]
    lock_candidates: list[LockCandidate]
    lock_origin: Literal['previous', 'fresh']
    lock_stale: bool


class DiagnosisView(Closed):
    status: Literal['not_requested', 'running', 'done', 'incomplete', 'cancelled', 'failed']
    job_id: str | None
    proofs: list[str]
    evidence: list[str]


class BaselineView(Closed):
    status: Literal['none', 'selected', 'rejected']
    source: Literal['dataset', 'fresh_result', 'repair_result', 'upload'] | None
    stale: bool
    count: int
    removed: list[str]
    added: list[str]
    valid: bool | None
    dataset_available: bool
    diagnosis: DiagnosisView | None


class ResultRef(Closed):
    result_id: str | None
    state: str


class WorkspaceView(Closed):
    id: str
    server_epoch: str
    revision: int
    mode: Mode
    source: Literal['demo', 'repair_demo', 'upload'] | None
    status: str
    data: DataView
    settings: SettingsDTO | None
    edits: EditsView | None
    baseline: BaselineView
    fingerprints: dict[str, str | None]
    active_job_id: str | None
    results: dict[str, ResultRef]
    reset_notice: bool
    expires_at: str


class CreatedWorkspace(Closed):
    workspace_token: str
    workspace: WorkspaceView


class JobError(Closed):
    code: str
    reference: str | None = None


class JobView(Closed):
    id: str
    kind: Literal['solve', 'repair', 'suggest', 'diagnose']
    mode: Mode
    state: Literal['queued', 'running', 'succeeded', 'failed', 'cancelled']
    workspace_id: str
    server_epoch: str
    input_fingerprint: str
    submitted_at: str
    started_at: str | None
    finished_at: str | None
    queued_position: int | None
    result_id: str | None
    solver_status: Literal['FEASIBLE', 'UNSAT', 'TIMEOUT'] | None
    published: bool | None
    error: JobError | None
    elapsed: float | None


class Proof(Closed):
    feasibility: Literal['validated', 'proven_unsat', 'undetermined']
    optimality: Literal['not_applicable', 'proven_exact', 'unconfirmed']
    search_complete: bool
    numeric_exact: bool | None
    timed_out: bool


class Record(Closed):
    session_id: str
    course_id: str
    teacher_id: str
    group_id: str
    curriculum_ids: list[str] = Field(default_factory=list)
    day: str
    start_period: int
    duration: int
    room_id: str
    locked: bool
    changed: bool


class ScheduleView(Closed):
    days: list[str]
    periods_per_day: int
    records: list[Record]
    previous_records: list[Record] | None


class Quality(Closed):
    late: float
    gaps: float
    preference: float
    total: float
    formulation: Literal['legacy', 'ud2'] = 'legacy'
    room_capacity: float | None = None
    room_stability: float | None = None
    min_working_days: float | None = None
    isolated_lectures: float | None = None


class ChangeRow(Closed):
    session_id: str
    kind: Literal['added', 'removed', 'changed', 'unchanged']
    before: SlotDTO | None
    after: SlotDTO | None
    day: bool
    period: bool
    room: bool
    cost: float


class ChangeCounts(Closed):
    kept: int
    moved: int
    cost: float
    added: int
    removed: int


class ChangesView(Closed):
    counts: ChangeCounts
    rows: list[ChangeRow]


class RoomCellDTO(Closed):
    room_id: str
    day: str
    period: int


class TeacherCellDTO(Closed):
    teacher_id: str
    day: str
    period: int


class ProposalDiff(Closed):
    unlock: list[str]
    open_room: list[RoomCellDTO]
    open_availability: list[TeacherCellDTO]


class Impact(Closed):
    changed: int
    cost: float
    optimal: bool


class Proposal(Closed):
    proposal_id: str
    status: Literal['FEASIBLE', 'UNSAT', 'TIMEOUT']
    verified: bool
    diff: ProposalDiff
    description: str
    impact: Impact | None


class SuggestionsView(Closed):
    status: Literal['not_requested', 'running', 'done', 'failed', 'cancelled']
    job_id: str | None
    items: list[Proposal]


class Improvement(Closed):
    before: float
    after: float


class ResultView(Closed):
    mode: Mode
    state: str
    result_id: str | None
    reference: str | None
    stale_parts: list[str]
    solver_status: Literal['FEASIBLE', 'UNSAT', 'TIMEOUT'] | None
    proof: Proof | None
    elapsed: float | None
    schedule: ScheduleView | None
    quality: Quality | None
    improvement: Improvement | None
    previous_utility: float | None
    changes: ChangesView | None
    costs: CostsDTO | None
    formula_risk: bool
    diagnosis: DiagnosisView | None
    suggestions: SuggestionsView | None


class ExplainView(Closed):
    allowed: bool
    reasons: list[str]


class TableView(Closed):
    kind: str
    columns: list[str]
    rows: list[list[Union[str, int, bool, None]]]
    total: int
    offset: int
    limit: int


class Health(Closed):
    status: Literal['ok']
    version: str
    server_epoch: str


class SampleInfo(Closed):
    name: Literal['demo', 'repair_demo']
    task: Mode


class SamplesView(Closed):
    samples: list[SampleInfo]
