// Real-browser main flow at 1366×768: sample → setup layout → per-target incident drafts (R08)
// → solve → schedule/list/CSV/explain → one-click adopt to repair (C5-01) → repair run on the
// Repair page → one selected result pane (C5-02).
// Usage: node tests/e2e/s1-browser.mjs [http://127.0.0.1:8000] [screenshot-dir]
import { COPY, openBrowser, runner, sleep } from './cdp.mjs';

const BASE = process.argv[2] ?? 'http://127.0.0.1:8000';
const b = await openBrowser({ shots: process.argv[3] ?? null });
const r = runner('s1-main');
const primary = `document.querySelector('button.primary')`;
const sizeInput = `.editor fieldset input[type=number]`;
const sessionSelect = `.editor fieldset select`;
const value = (sel) => b.evaluate(`document.querySelector(${JSON.stringify(sel)})?.value ?? null`);

try {
  await b.send('Page.navigate', { url: `${BASE}/data` });
  await b.waitFor(b.bodyHas(COPY['data.sample.demo']), 'data page');
  const token = await b.evaluate(`sessionStorage.getItem('tt.workspace')`);
  if (!token || (await b.evaluate('location.href')).includes(token)) throw new Error('token missing or in URL');
  r.step('workspace created; token only in sessionStorage');

  await b.clickText(COPY['data.sample.demo']);
  await b.waitFor(b.bodyHas('24 buổi'), 'sample READY summary');
  if (await b.evaluate(b.bodyHas('Chưa thể hiển thị nội dung này'))) throw new Error('fallback copy rendered (R05)');
  r.step('demo sample READY with real copy');

  await b.evaluate('window.scrollTo(0, document.body.scrollHeight)');
  await b.clickText(COPY['nav.continue.setup']);
  await b.waitFor(b.bodyHas(COPY['web.setup.save']), 'setup page');
  await sleep(200);
  const landing = await b.evaluate(`({ y: window.scrollY, focused: document.activeElement?.className,
    h1: document.querySelectorAll('h1, h2').length, dup: [...document.querySelectorAll('h1, h2')].filter((h) => h.textContent === ${JSON.stringify(COPY['screen.setup.title'])}).length,
    run: (() => { const r = ${primary}.getBoundingClientRect(); return { top: Math.round(r.top), bottom: Math.round(r.bottom) }; })(),
    advancedOpen: document.querySelector('details.advanced').open, font: getComputedStyle(${primary}).fontSize })`);
  if (landing.y !== 0 || landing.focused !== 'page-title') throw new Error(`setup opened mid-page ${JSON.stringify(landing)}`);
  if (landing.dup !== 1) throw new Error(`duplicate setup heading ${JSON.stringify(landing)}`);
  if (landing.run.bottom > 768 || landing.advancedOpen) throw new Error(`run below the fold ${JSON.stringify(landing)}`);
  r.step(`setup at 1366×768: scrollY 0, heading focused, one "${COPY['screen.setup.title']}" heading, Run y${landing.run.top}–${landing.run.bottom} (font ${landing.font})`);
  await b.shot('setup-1366.png');

  // Settings draft: pending heading replaces "ready", Run blocked until saved.
  await b.setValue('section.card input[type=number]', '15');
  await b.waitFor(b.bodyHas(COPY['web.setup.pending_title']), 'pending heading');
  if (await b.evaluate(b.bodyHas(COPY['screen.setup.ready']))) throw new Error('dirty setup still says ready');
  await b.clickText(COPY['web.setup.save']);
  await b.waitFor(b.bodyHas(COPY['screen.setup.ready']), 'ready after save');
  r.step('settings draft shows pending heading, saved via revisioned PUT');

  // R08: typed size values are kept per session; selection alone is not pending.
  await b.evaluate(`document.querySelector('details.card').open = true`);
  await b.evaluate(`[...document.querySelectorAll('input[name=editor]')][1].click()`);
  await b.waitFor(`document.querySelectorAll('.editor fieldset').length === 1`, 'single editor');
  const sessions = await b.evaluate(`[...document.querySelector(${JSON.stringify(sessionSelect)}).options].map((o) => o.value).filter(Boolean)`);
  const [first, second] = sessions;
  await b.setValue(sessionSelect, first);
  await b.waitFor(`(() => { const i = document.querySelector(${JSON.stringify(sizeInput)}); return i && i.value !== ''; })()`, 'effective size prefilled');
  const firstBase = await value(sizeInput);
  if (await b.evaluate(`${primary}.disabled`)) throw new Error('selecting a session made Run pending');
  await b.typeInto(sizeInput, '99');
  await b.waitFor(`${primary}.disabled`, 'run blocked by typed draft');
  await b.setValue(sessionSelect, second);
  await b.waitFor(`(() => { const v = document.querySelector(${JSON.stringify(sizeInput)}).value; return v !== '' && v !== '99'; })()`, 'second session base');
  const secondBase = await value(sizeInput);
  await b.setValue(sessionSelect, first);
  if ((await value(sizeInput)) !== '99') throw new Error(`typed value lost on entity switch: ${await value(sizeInput)}`);
  r.step(`${first} base ${firstBase} typed 99 (no Enter) → ${second} shows ${secondBase} → ${first} shows 99 again`);
  await b.evaluate(`[...document.querySelectorAll('input[name=editor]')][2].click()`); // outage editor
  if (await b.evaluate(`!!document.querySelector(${JSON.stringify(sizeInput)})`)) throw new Error('two editor forms visible');
  await b.nav(COPY['nav.data']);
  await b.waitFor(b.bodyHas(COPY['data.sample.demo']), 'data page');
  await b.nav(COPY['nav.setup']);
  await b.waitFor(b.bodyHas(COPY['web.setup.save']), 'setup again');
  if (!(await b.evaluate(`${primary}.disabled`))) throw new Error('run not blocked after route return');
  await b.evaluate(`[...document.querySelectorAll('input[name=editor]')][1].click()`);
  await b.waitFor(`document.querySelector(${JSON.stringify(sizeInput)})?.value === '99'`, 'draft kept across editor + route switch');
  if ((await value(sessionSelect)) !== first) throw new Error('size editor target lost');
  await b.shot('setup-pending.png');
  await b.clickText(COPY['web.editor.discard']);
  await b.waitFor(`!${primary}.disabled`, 'run enabled after discard');
  if ((await value(sizeInput)) !== firstBase) throw new Error('discard did not restore base');
  r.step('draft survived editor switch and Data→Setup route; Run blocked; Discard restored base and unblocked');

  await b.clickText(COPY['run.fresh']);
  await b.waitFor(`location.pathname === '/results'`, 'results route');
  await b.waitFor(`!!document.querySelector('table.timetable')`, 'timetable rendered', 90000);
  const summary = await b.evaluate(`({ outcome: document.querySelector('.card h2')?.textContent, slots: document.querySelectorAll('.slot').length })`);
  if (!summary.slots) throw new Error('no schedule slots rendered');
  r.step(`solve: ${summary.outcome}; ${summary.slots} slot cells`);
  await b.shot('results-fresh.png');

  await b.setValue('.card select', 'list');
  await b.waitFor(`document.querySelectorAll('.scroll table tbody tr').length >= 24`, 'list view');
  r.step('list view shows 24 records');
  const csv = await b.evaluate(`(async () => {
    const res = await fetch('/api/workspace/results/fresh/export/schedule_safe.csv', { headers: { 'X-Workspace-Token': sessionStorage.getItem('tt.workspace') } });
    const text = await res.text(); return { status: res.status, lines: text.trim().split('\\n').length };
  })()`);
  if (csv.status !== 200 || csv.lines !== 25 || !(await b.evaluate(b.bodyHas(COPY['export.safe_button'])))) throw new Error(`csv ${JSON.stringify(csv)}`);
  r.step('spreadsheet CSV export 200 with 24 rows; export buttons shown');

  await b.evaluate(`document.querySelector('details.explain-details').open = true`);
  await b.clickText(COPY['web.results.explain.check']);
  await b.waitFor(`!!document.querySelector('.issues li') || ${b.bodyHas(COPY['explain.allowed'])}`, 'explain answer');
  const explain = await b.evaluate(`document.querySelector('.issues li')?.textContent ?? 'allowed'`);
  r.step(`explain answered: ${explain.slice(0, 80)}`);

  // C5-01: one click adopts the result as the old schedule, switches to repair and opens Repair.
  await b.clickText(COPY['screen.results.to_repair']);
  await b.waitFor(`location.pathname === '/repair'`, 'repair route after one click', 15000);
  await b.waitFor(`/Lịch cũ: .* buổi/.test(document.body.innerText)`, 'baseline summary');
  if (await b.evaluate(b.bodyHas(COPY['api.error.revision_conflict'] ?? '\u0000'))) throw new Error('revision conflict shown');
  const baselineText = await b.evaluate(`[...document.querySelectorAll('p strong')].map((s) => s.textContent).find((t) => t.startsWith('Lịch cũ'))`);
  r.step(`one-click adopt → /repair: ${baselineText}`);

  // Repair runs from the Repair page itself.
  await b.waitFor(`[...document.querySelectorAll('button.primary')].some((x) => x.textContent === ${JSON.stringify(COPY['web.repair.run'])} && !x.disabled)`, 'repair run on repair page');
  await b.shot('repair-page.png');
  await b.clickText(COPY['web.repair.run']);
  await b.waitFor(`location.pathname === '/results'`, 'results route (repair)');
  await b.waitFor(`!!document.querySelector('input[name=result-pane]')`, 'result pane selector', 90000);
  const panes = await b.evaluate(`({ selector: document.querySelectorAll('input[name=result-pane]').length,
    grid: !!document.querySelector('table.timetable'), headings: [...document.querySelectorAll('.card h2')].map((h) => h.textContent) })`);
  if (panes.selector !== 3 || !panes.grid || panes.headings.includes(COPY['web.results.pane.changes'])) throw new Error(`panes ${JSON.stringify(panes)}`);
  await b.evaluate(`document.querySelectorAll('input[name=result-pane]')[1].click()`);
  await b.waitFor(`!document.querySelector('table.timetable') && [...document.querySelectorAll('.card h2')].some((h) => h.textContent === ${JSON.stringify(COPY['web.results.pane.changes'])})`, 'changes pane only');
  await b.evaluate(`document.querySelectorAll('input[name=result-pane]')[2].click()`);
  await b.waitFor(`[...document.querySelectorAll('.card h2')].some((h) => h.textContent === ${JSON.stringify(COPY['web.results.pane.compare'])}) && document.querySelectorAll('.scroll table tbody tr').length >= 24`, 'compare pane');
  r.step('repair from Repair page; results show one selected pane (schedule | changes | compare 24 rows)');
  await b.shot('results-repair-compare.png');
  r.done(b);
} catch (error) {
  await b.shot('failure-s1.png').catch(() => {});
  r.done(b, error);
} finally {
  b.close();
}
