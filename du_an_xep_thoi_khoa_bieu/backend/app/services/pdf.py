"""Week-grid PDF of one schedule (A4 landscape) drawn with ReportLab.

Uses a Unicode TrueType font for Vietnamese (Arial on Windows, DejaVu/Liberation/Noto on
Linux/macOS, or ``TIMETABLE_PDF_FONT_DIR``); falls back to Helvetica, which cannot draw
Vietnamese diacritics, only when no such font exists.
"""
import io
import os
from pathlib import Path

from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

FONT_DIRS = ('C:/Windows/Fonts', '/usr/share/fonts/truetype/dejavu', '/usr/share/fonts/dejavu',
             '/usr/share/fonts/truetype/liberation', '/usr/share/fonts/truetype/noto', '/Library/Fonts',
             '/System/Library/Fonts/Supplemental')
FONT_SETS = (('arial.ttf', 'arialbd.ttf'), ('Arial.ttf', 'Arial Bold.ttf'), ('DejaVuSans.ttf', 'DejaVuSans-Bold.ttf'),
             ('LiberationSans-Regular.ttf', 'LiberationSans-Bold.ttf'), ('NotoSans-Regular.ttf', 'NotoSans-Bold.ttf'))
PALETTE = ['#cfe3ff', '#ffd9c2', '#d4f0d0', '#f3d1f4', '#fff0b3', '#c9f1ee', '#ffd1d6', '#e2dcff',
           '#e8f3c4', '#ffe0f0', '#d6e9f8', '#f5e1c8']
BORDER = ['#3f73c4', '#c4621f', '#3f8f37', '#9a45a0', '#a3861a', '#23877f', '#c23a4e', '#5b4bc4',
          '#6f8a1f', '#b8457f', '#3c7fae', '#9a6a2c']
_FONTS = None


def fonts():
    global _FONTS
    if _FONTS is None:
        _FONTS = ('Helvetica', 'Helvetica-Bold')
        dirs = [os.environ['TIMETABLE_PDF_FONT_DIR']] if os.environ.get('TIMETABLE_PDF_FONT_DIR') else []
        for directory in dirs + list(FONT_DIRS):
            for regular, bold in FONT_SETS:
                paths = [Path(directory) / regular, Path(directory) / bold]
                if all(p.is_file() for p in paths):
                    pdfmetrics.registerFont(TTFont('TT-VN', str(paths[0])))
                    pdfmetrics.registerFont(TTFont('TT-VN-Bold', str(paths[1])))
                    _FONTS = ('TT-VN', 'TT-VN-Bold')
                    return _FONTS
    return _FONTS


def lanes(records, days):
    """Same greedy lane assignment as the React grid: overlapping sessions side by side."""
    out = []
    for day in days:
        items = sorted((r for r in records if r['day'] == day),
                       key=lambda r: (r['start_period'], -r['duration'], r['course_code'], r['class_code'],
                                      r['session_code'], r['lecture']))
        ends, blocks = [], []
        for item in items:
            lane = next((k for k, end in enumerate(ends) if end < item['start_period']), None)
            if lane is None:
                lane = len(ends)
                ends.append(0)
            ends[lane] = item['start_period'] + item['duration'] - 1
            blocks.append((lane, item))
        out.append((day, max(1, len(ends)), blocks))
    return out


def _fit(c, text, font, size, width):
    while text and pdfmetrics.stringWidth(text, font, size) > width:
        text = text[:-2] + '…' if len(text) > 2 else ''
    return text


def render(title, subtitle, records, days, periods, morning, courses):
    regular, bold = fonts()
    colors = {course: i for i, course in enumerate(sorted(set(courses)))}
    out = io.BytesIO()
    page_w, page_h = landscape(A4)
    c = canvas.Canvas(out, pagesize=(page_w, page_h))
    c.setTitle(title)
    margin, head_w, head_h = 24, 28, 20
    layout = lanes(records, days)
    total_lanes = sum(n for _, n, _ in layout)
    grid_w = page_w - 2 * margin - head_w
    lane_w = grid_w / total_lanes
    top = page_h - margin - 34
    row_h = (top - head_h - margin) / periods
    c.setFont(bold, 14)
    c.drawString(margin, page_h - margin - 12, title)
    c.setFont(regular, 9)
    c.drawString(margin, page_h - margin - 26, subtitle)
    x = margin + head_w
    c.setStrokeColor('#c9d1db')
    for day, n, blocks in layout:
        c.setFillColor('#eef1f5')
        c.rect(x, top - head_h, n * lane_w, head_h, fill=1, stroke=1)
        c.setFillColor('#111111')
        c.setFont(bold, 10)
        c.drawCentredString(x + n * lane_w / 2, top - head_h + 6, day)
        c.rect(x, top - head_h - periods * row_h, n * lane_w, periods * row_h, fill=0, stroke=1)
        for lane, r in blocks:
            bx = x + lane * lane_w + 2
            by = top - head_h - (r['start_period'] - 1 + r['duration']) * row_h + 2
            bw, bh = lane_w - 4, r['duration'] * row_h - 4
            k = colors.get(r['course_code'], 0) % len(PALETTE)
            c.setFillColor(PALETTE[k])
            c.rect(bx, by, bw, bh, fill=1, stroke=0)
            c.setFillColor(BORDER[k])
            c.rect(bx, by, 3, bh, fill=1, stroke=0)
            c.setFillColor('#111111')
            end = r['start_period'] + r['duration'] - 1
            head = r['course_code'] + (f" · lớp {r['class_code']}" if r['class_code'] else '')
            when = f"tiết {r['start_period']}" + (f'-{end}' if end > r['start_period'] else '')
            label = r['session_code'] or r['lecture']
            lines = [(bold, head)]
            if r['course_name']:
                lines.append((regular, r['course_name']))
            lines += [(regular, f'{label} · {when}' if label else when),
                      (regular, f"Phòng {r['room']}"), (regular, f"GV {r['teacher']}"),
                      (regular, 'Nhóm ' + ', '.join(r['groups']))]
            if r['weeks']:
                lines.append((regular, f"Tuần {r['weeks']}"))
            size = 7.5 if lane_w > 70 else 6.5
            for i, (font, text) in enumerate(lines):
                y = by + bh - 10 - i * (size + 2)
                if y < by + 2:
                    break
                c.setFont(font, size)
                c.drawString(bx + 6, y, _fit(c, text, font, size, bw - 9))
        x += n * lane_w
    c.setFont(regular, 8)
    for p in range(periods):
        y = top - head_h - (p + 1) * row_h
        c.setStrokeColor('#8a96a6' if p + 1 == morning else '#e3e7ec')
        c.line(margin, y, margin + head_w + grid_w, y)
        c.setFillColor('#555555')
        c.drawCentredString(margin + head_w / 2, y + row_h - 10, str(p + 1))
    c.showPage()
    c.save()
    return out.getvalue()
