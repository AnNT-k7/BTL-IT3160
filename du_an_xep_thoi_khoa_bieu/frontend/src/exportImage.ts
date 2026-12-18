// Draw a week grid straight onto a canvas (no DOM capture, no external library) and save it as PNG.
import type { Placement } from './api';
import { courseLine, layoutWeek, periodLabel, sessionLabel } from './logic';

export function drawWeek(canvas: HTMLCanvasElement, title: string, records: Placement[], days: string[], periods: number,
  colors: Record<string, { fill: string; border: string }>) {
  const layout = layoutWeek(records, days);
  const laneW = 150, headW = 50, rowH = 70, headH = 34, titleH = 40, scale = 2;
  const lanes = layout.reduce((n, d) => n + d.lanes, 0);
  const width = headW + lanes * laneW + 2, height = titleH + headH + periods * rowH + 2;
  canvas.width = width * scale;
  canvas.height = height * scale;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  ctx.scale(scale, scale);
  ctx.fillStyle = '#fff';
  ctx.fillRect(0, 0, width, height);
  ctx.fillStyle = '#111';
  ctx.font = 'bold 16px system-ui, sans-serif';
  ctx.fillText(title, 8, 26);
  ctx.font = 'bold 13px system-ui, sans-serif';
  ctx.strokeStyle = '#cfd5dd';
  let x = headW;
  const dayX: number[] = [];
  for (const day of layout) {
    dayX.push(x);
    ctx.fillStyle = '#eef1f5';
    ctx.fillRect(x, titleH, day.lanes * laneW, headH);
    ctx.strokeRect(x, titleH, day.lanes * laneW, headH + periods * rowH);
    ctx.fillStyle = '#111';
    ctx.fillText(day.day, x + 8, titleH + 22);
    x += day.lanes * laneW;
  }
  ctx.font = '12px system-ui, sans-serif';
  for (let p = 0; p < periods; p++) {
    const y = titleH + headH + p * rowH;
    ctx.strokeRect(0, y, width - 2, rowH);
    ctx.fillStyle = '#555';
    ctx.fillText(String(p + 1), 18, y + 20);
  }
  layout.forEach((day, i) => {
    for (const b of day.blocks) {
      const bx = dayX[i] + b.lane * laneW + 3, by = titleH + headH + (b.start_period - 1) * rowH + 3;
      const bw = laneW - 6, bh = b.duration * rowH - 6;
      const color = colors[b.course_code] ?? { fill: '#eee', border: '#888' };
      ctx.fillStyle = color.fill;
      ctx.fillRect(bx, by, bw, bh);
      ctx.fillStyle = color.border;
      ctx.fillRect(bx, by, 4, bh);
      ctx.fillStyle = '#111';
      const label = sessionLabel(b);
      const lines = [courseLine(b), ...(b.course_name ? [b.course_name] : []),
        label ? `${label} · ${periodLabel(b)}` : periodLabel(b), `Phòng ${b.room}`, `GV ${b.teacher}`];
      if (b.weeks) lines.push(`Tuần ${b.weeks}`);
      lines.forEach((line, k) => {
        if (16 * (k + 1) < bh) {
          ctx.font = k === 0 ? 'bold 12px system-ui, sans-serif' : '11px system-ui, sans-serif';
          ctx.fillText(line, bx + 9, by + 15 + 15 * k, bw - 12);
        }
      });
    }
  });
}

export function savePng(filename: string, title: string, records: Placement[], days: string[], periods: number,
  colors: Record<string, { fill: string; border: string }>) {
  const canvas = document.createElement('canvas');
  drawWeek(canvas, title, records, days, periods, colors);
  canvas.toBlob((blob) => {
    if (!blob) return;
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }, 'image/png');
}
