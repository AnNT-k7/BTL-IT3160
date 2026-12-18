"""Uniform safe error envelope: {error:{code,message_vi,reference?,fields?}}.

No exception text, input value, Pydantic ctx, path or stack trace ever reaches a
response body. Unexpected failures carry an opaque reference that is also logged
with the exception type only.
"""
import logging
import secrets


log = logging.getLogger('timetable_api')

MESSAGES = {
    'invalid_request': 'Yêu cầu không hợp lệ.',
    'not_found': 'Không tìm thấy (dữ liệu hoặc lượt chạy có thể đã hết hạn sau 2 giờ không dùng).',
    'too_large': 'Tệp hoặc yêu cầu quá lớn.',
    'busy': 'Máy chủ đang bận chạy lượt khác, hãy thử lại sau ít giây.',
    'capacity': 'Máy chủ đã đầy bộ nhớ dữ liệu tạm, hãy thử lại sau.',
    'input_invalid': 'Dữ liệu chưa hợp lệ, xem danh sách lỗi.',
    'constraints_invalid': 'Ràng buộc tùy chọn không hợp lệ.',
    'job_not_done': 'Lượt chạy chưa có kết quả.',
    'forbidden_origin': 'Nguồn yêu cầu không được phép.',
    'formula_confirm': 'Lịch có ô bắt đầu bằng ký tự công thức; hãy dùng bản CSV an toàn cho bảng tính.',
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
        message = f'Lỗi hệ thống, mã tham chiếu {reference or "—"}.'
    else:
        message = MESSAGES.get(code, MESSAGES['invalid_request'])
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
