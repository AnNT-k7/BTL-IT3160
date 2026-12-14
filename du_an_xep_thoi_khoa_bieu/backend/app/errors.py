"""Uniform safe error envelope: {error:{code,message_vi,reference?,fields?}}.

No exception text, input value, Pydantic ctx, path or stack trace ever reaches a
response body. Unexpected failures carry an opaque reference that is also logged
with the exception type only.
"""
import logging
import secrets

from .domain.copytext import t

log = logging.getLogger('timetable_api')

MESSAGE_KEYS = {
    'workspace_expired': 'api.error.workspace_expired',
    'revision_conflict': 'api.error.revision_conflict',
    'revision_required': 'api.error.revision_required',
    'invalid_request': 'api.error.invalid_request',
    'not_found': 'api.error.not_found',
    'too_large': 'api.error.too_large',
    'busy': 'api.error.busy',
    'capacity': 'api.error.capacity',
    'job_active': 'api.error.job_active',
    'stale_input': 'api.error.stale_input',
    'idempotency_mismatch': 'api.error.idempotency_mismatch',
    'key_capacity': 'api.error.key_capacity',
    'job_expired': 'api.error.job_expired',
    'not_ready': 'api.error.not_ready',
    'no_baseline': 'api.error.no_baseline',
    'result_not_current': 'api.error.result_not_current',
    'formula_confirm': 'api.error.formula_confirm',
    'forbidden_origin': 'api.error.forbidden_origin',
    'edit_reference': 'api.error.edit_reference',
    'edit_limit': 'api.error.edit_limit',
    'lock_unavailable': 'api.error.lock_unavailable',
}


def new_reference():
    return 'E-' + secrets.token_hex(4).upper()


class ApiError(Exception):
    def __init__(self, status, code, *, fields=None, headers=None, extra=None, reference=None):
        super().__init__(code)
        self.status = status
        self.code = code
        self.fields = fields
        self.headers = headers or {}
        self.extra = extra
        self.reference = reference


def envelope(code, *, fields=None, reference=None, extra=None):
    if code == 'system_error':
        message = t('api.error.system', reference=reference or '—')
    else:
        message = t(MESSAGE_KEYS.get(code, 'api.error.invalid_request'))
    body = {'code': code, 'message_vi': message}
    if reference:
        body['reference'] = reference
    if fields:
        body['fields'] = fields
    out = {'error': body}
    if extra:
        out.update(extra)
    return out


def log_failure(event, exc):
    reference = new_reference()
    log.error('event=%s ref=%s type=%s', event, reference, type(exc).__name__)
    return reference
