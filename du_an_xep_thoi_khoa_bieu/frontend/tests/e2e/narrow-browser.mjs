import { applicationData } from './shared-data.mjs';
// C5-04: admitted long IDs (here ~110 characters) must not widen the page on a 390×844 mobile
// viewport or on desktop. Every *_id cell of the demo dataset is lengthened consistently, the set
// is uploaded through the real chooser, solved, and Results (week + list) and the explain form are
// measured. Only schedule tables inside `.scroll` may scroll horizontally.
// Usage: node tests/e2e/narrow-browser.mjs [http://127.0.0.1:8000] [screenshot-dir]
import { mkdtempSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { COPY, openBrowser, runner } from './cdp.mjs';

const BASE = process.argv[2] ?? 'http://127.0.0.1:8000';
const DEMO = resolve(applicationData(), 'demo');
const SUFFIX = '-' + 'ABCDEFGHIJ'.repeat(10) + 'Z'; // keeps every ID under the 128-character cap

function longIdDataset() {
  const dir = mkdtempSync(join(tmpdir(), 'tt-longid-'));
  for (const name of readdirSync(DEMO)) {
    const text = readFileSync(join(DEMO, name), 'utf8');
    if (!name.endsWith('.csv')) { writeFileSync(join(dir, name), text); continue; }
    const lines = text.split(/\r?\n/);
    const header = lines[0].split(',');
    const idCols = header.map((h, i) => (h.endsWith('_id') ? i : -1)).filter((i) => i >= 0);
    const out = [lines[0], ...lines.slice(1).map((line) => {
      if (!line) return line;
      const cells = line.split(',');
      for (const i of idCols) if (cells[i]) cells[i] += SUFFIX;
      return cells.join(',');
    })];
    writeFileSync(join(dir, name), out.join('\n'));
  }
  return readdirSync(dir).map((name) => join(dir, name));
}

const overflow = `(() => {
  const vw = document.documentElement.clientWidth;
  const offenders = [...document.querySelectorAll('body *')].filter((el) => {
    if (el.closest('.scroll') || el.closest('.sr-only')) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.right > vw + 1;
  }).slice(0, 5).map((el) => el.tagName + '.' + el.className + ' ' + Math.round(el.getBoundingClientRect().right));
  return { vw, scroll: document.documentElement.scrollWidth, offenders };
})()`;

async function assertFits(b, r, label) {
  const m = await b.evaluate(overflow);
  if (m.scroll > m.vw + 1 || m.offenders.length) throw new Error(`${label}: page ${m.scroll}px > ${m.vw}px; ${m.offenders.join(' | ')}`);
  r.step(`${label}: page width ${m.scroll}px within ${m.vw}px viewport, nothing outside .scroll overflows`);
}

async function run(width, height, mobile) {
  const b = await openBrowser({ width, height, shots: process.argv[3] ?? null });
  if (mobile) await b.send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 2, mobile: true });
  const r = runner(`narrow-${width}`);
  let error = null;
  try {
    await b.send('Page.navigate', { url: `${BASE}/data` });
    await b.waitFor(b.bodyHas(COPY['web.data.upload.choose']), 'data page');
    await b.setFiles('input[type=file]', longIdDataset());
    await b.waitFor(b.bodyHas('24 buổi'), 'long-ID dataset READY');
    r.step(`${width}px: demo dataset with ~110-character IDs uploaded → READY`);
    await assertFits(b, r, `${width}px Data`);
    await b.nav(COPY['nav.setup']);
    await b.waitFor(`!!document.querySelector('button.primary') && !document.querySelector('button.primary').disabled`, 'Run enabled');
    await b.evaluate(`document.querySelector('button.primary').click()`);
    await b.waitFor(`location.pathname === '/results' && !!document.querySelector('table.timetable')`, 'results grid', 120000);
    await assertFits(b, r, `${width}px Results week`);
    await b.shot(`narrow-${width}-week.png`);
    const layout = await b.evaluate(`(() => { const s = document.querySelector('select'); return [...s.options].map((o) => o.value); })()`);
    if (layout.includes('list')) {
      await b.setValue('select', 'list');
      await b.waitFor(`!document.querySelector('table.timetable')`, 'list layout');
      await assertFits(b, r, `${width}px Results list`);
      // Readability, not just page width: no header or ordinary value may be split across lines,
      // rows stay short, and the table scrolls inside its own .scroll box.
      const t = await b.evaluate(`(() => {
        const box = [...document.querySelectorAll('.scroll')].find((s) => s.querySelector('table:not(.timetable)'));
        const table = box.querySelector('table');
        const lineH = parseFloat(getComputedStyle(table.querySelector('td')).lineHeight) || 20;
        // Text lines actually rendered (cells stretch to the row height, so measure the text itself).
        const lines = (el) => { const range = document.createRange(); range.selectNodeContents(el);
          return new Set([...range.getClientRects()].filter((q) => q.width > 0).map((q) => Math.round(q.top))).size; };
        const heads = [...table.querySelectorAll('th')].map((th) => ({ text: th.textContent, lines: lines(th), w: Math.round(th.getBoundingClientRect().width) }));
        const rows = [...table.querySelectorAll('tbody tr')];
        const multiLineCells = rows.flatMap((tr) => [...tr.children]).filter((td) => !td.classList.contains('id') && lines(td) > 1).map((td) => td.textContent.slice(0, 20));
        const idCols = [...rows[0].children].filter((td) => td.classList.contains('id')).map((td) => Math.round(td.getBoundingClientRect().width));
        const probe = document.createElement('span'); probe.textContent = '0'.repeat(16); table.querySelector('td').appendChild(probe);
        const ch16 = Math.round(probe.getBoundingClientRect().width); probe.remove();
        const before = box.scrollLeft; box.scrollLeft = 200; const moved = box.scrollLeft - before; box.scrollLeft = before;
        return { heads, rows: rows.length, idCols, ch16, maxRow: Math.max(...rows.map((tr) => Math.round(tr.getBoundingClientRect().height))), lineH,
          multiLineCells: multiLineCells.slice(0, 5), multiCount: multiLineCells.length,
          boxW: box.clientWidth, tableW: table.scrollWidth, moved };
      })()`);
      const brokenHead = t.heads.filter((h) => h.lines > 1);
      if (t.heads.length !== 9 || brokenHead.length) throw new Error(`list headers split: ${JSON.stringify(brokenHead)}`);
      if (t.multiCount) throw new Error(`${t.multiCount} ordinary list cells wrap onto several lines: ${t.multiLineCells.join(' | ')}`);
      if (t.idCols.length !== 5 || t.idCols.some((w) => w < t.ch16)) throw new Error(`ID columns narrower than 16ch (${t.ch16}px): ${t.idCols}`);
      if (t.maxRow > t.lineH * 10 + 14) throw new Error(`list rows too tall: ${t.maxRow}px (line ${t.lineH}px)`);
      if (t.tableW > t.boxW && t.moved <= 0) throw new Error(`table ${t.tableW}px wider than its ${t.boxW}px box but does not scroll`);
      r.step(`${width}px list readable: ${t.heads.length} one-line headers (${t.heads.map((h) => h.w).join('/')}px), ordinary values one line, ID columns ${t.idCols.join('/')}px ≥16ch (${t.ch16}px) with long IDs wrapped inside, ${t.rows} rows ≤${t.maxRow}px, table ${t.tableW}px scrolls inside ${t.boxW}px box (moved ${t.moved}px)`);
      await b.evaluate(`document.querySelector('.scroll table:not(.timetable)').scrollIntoView()`);
      await b.shot(`narrow-${width}-list.png`);
    }
    await b.evaluate(`document.querySelector('details.explain-details').open = true`);
    const explain = await b.evaluate(`(() => { const s = [...document.querySelectorAll('label.field')].find((l) => l.textContent.startsWith(${JSON.stringify(COPY['view.session'])}) && l.querySelector('select')); if (!s) return null; s.scrollIntoView(); const sel = s.querySelector('select'); return { right: Math.round(sel.getBoundingClientRect().right), longest: Math.max(...[...sel.options].map((o) => o.textContent.length)) }; })()`);
    if (!explain) throw new Error('explain session select not found');
    if (explain.longest < 100) throw new Error(`explain options not long-ID (${explain.longest})`);
    await assertFits(b, r, `${width}px explain form (longest option ${explain.longest} chars, select right edge ${explain.right}px)`);
    await b.shot(`narrow-${width}-explain.png`);
    const cell = await b.evaluate(`document.body.innerText.includes(${JSON.stringify(SUFFIX)})`);
    if (!cell) throw new Error('long IDs are not visible anywhere (content hidden)');
    r.step(`${width}px: full long IDs remain visible in page text (wrapped, not truncated away)`);
  } catch (e) { error = e; }
  r.done(b, error);
  b.close();
}

await run(390, 844, true);
await run(1366, 768, false);
