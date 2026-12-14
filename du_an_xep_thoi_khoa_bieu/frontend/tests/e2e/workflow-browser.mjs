// User-facing acceptance: task-gated navigation, sample repair, comparison,
// correct return path, preserved draft and a new session starting at Data.
import { COPY, openBrowser, runner } from './cdp.mjs';
import { mkdtempSync, readFileSync, readdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const BASE = process.argv[2] ?? 'http://127.0.0.1:8030';
const b = await openBrowser({ shots: process.argv[3] ?? null });
const r = runner('guided-workflow');
try {
  await b.send('Page.navigate', { url: `${BASE}/data` });
  await b.waitFor(b.bodyHas(COPY['data.sample.demo']), 'initial Data');
  const initial = await b.evaluate(`({ steps: document.querySelectorAll('nav a').length,
    blocked: document.querySelectorAll('nav a[aria-disabled=true]').length,
    titles: document.querySelectorAll('main h1').length })`);
  if (initial.steps !== 3 || initial.blocked !== 2 || initial.titles !== 1) throw new Error(`initial navigation: ${JSON.stringify(initial)}`);
  await b.evaluate(`document.querySelector('nav a[aria-disabled=true]').click()`);
  if ((await b.evaluate('location.pathname')) !== '/data') throw new Error('incomplete step navigated');
  await b.shot('workflow-data-empty.png');
  r.step('one page heading, three steps; incomplete steps explain prerequisites and do not navigate');

  await b.evaluate(`document.querySelectorAll('input[name=task]')[1].click()`);
  await b.waitFor(b.bodyHas(COPY['data.sample.repair']), 'repair source choice');
  const tasks = await b.evaluate(`[...document.querySelectorAll('nav a')].map((a) => a.getAttribute('aria-label'))`);
  if (tasks.includes(COPY['nav.setup']) || !tasks.includes(COPY['nav.repair'])) throw new Error(`wrong task steps: ${tasks}`);
  await b.clickText(COPY['data.sample.repair']);
  await b.waitFor(`!!document.querySelector('.data-readiness.is-ready')`, 'sample data admitted');
  await b.shot('workflow-data-repair.png');
  await b.clickText(COPY['nav.go.repair']);
  await b.waitFor(`location.pathname === '/repair' && !!document.querySelector('.run-card')`, 'repair preparation');
  const select = await b.evaluate(`[...document.querySelectorAll('button')].some((x) => x.textContent === ${JSON.stringify(COPY['web.repair.baseline.choose.dataset'])})`);
  if (select) await b.clickText(COPY['web.repair.baseline.choose.dataset']);
  await b.waitFor(`!!document.querySelector('button.primary') && !document.querySelector('button.primary').disabled`, 'repair ready');
  if (await b.evaluate(b.bodyHas('Chưa thể hiển thị nội dung này.'))) throw new Error('unexported or missing copy on repair page');
  const before = await b.evaluate(`document.querySelector('details.diagnosis-details')?.open`);
  if (before !== false) throw new Error('optional diagnosis is not collapsed initially');
  const runBottom = await b.evaluate(`document.querySelector('button.primary').getBoundingClientRect().bottom`);
  if (runBottom > 768) throw new Error(`repair action is below the desktop viewport: ${runBottom}px`);
  await b.shot('workflow-repair-ready.png');
  r.step('repair has its own three-step route; sample admitted, baseline explicit, optional diagnosis collapsed and run ready');

  await b.clickText(COPY['web.repair.run']);
  await b.waitFor(`location.pathname === '/results' && !!document.querySelector('table.timetable')`, 'repaired schedule', 90000);
  if (await b.evaluate(`!!document.querySelector('.job-succeeded')`)) throw new Error('generic completion banner obscures actual outcome');
  await b.evaluate(`document.querySelectorAll('input[name=result-pane]')[2].click()`);
  await b.waitFor(`[...document.querySelectorAll('h2')].some((h) => h.textContent === ${JSON.stringify(COPY['web.results.pane.compare'])})`, 'comparison');
  const rows = await b.evaluate(`document.querySelectorAll('.scroll tbody tr').length`);
  if (rows !== 2) throw new Error(`comparison should show two sessions, got ${rows}`);
  const canonicalBefore = await b.evaluate(`document.querySelector('details.export-more').open`);
  if (canonicalBefore) throw new Error('secondary downloads expanded by default');
  const downloads = mkdtempSync(join(tmpdir(), 'tt-workflow-download-'));
  await b.send('Browser.setDownloadBehavior', { behavior: 'allow', downloadPath: downloads });
  await b.clickText(COPY['screen.flow.other_exports'], 'summary');
  await b.clickText(COPY['export.canonical_button']);
  const deadline = Date.now() + 15000;
  let downloaded;
  while (!downloaded && Date.now() < deadline) {
    downloaded = readdirSync(downloads).find((name) => name.endsWith('.csv'));
    if (!downloaded) await new Promise((done) => setTimeout(done, 100));
  }
  if (!downloaded) throw new Error('canonical CSV was not downloaded');
  const csv = readFileSync(join(downloads, downloaded), 'utf8').trim().split(/\r?\n/);
  if (csv.length !== 3 || !csv[0].startsWith('session_id,day,start_period,room_id')) throw new Error('downloaded CSV does not contain the two repaired sessions');
  await b.shot('workflow-repair-compare.png');
  r.step('sample repair displays two before/after rows; secondary-format action downloads canonical CSV with both repaired sessions');

  await b.clickText(COPY['screen.flow.repair_again']);
  await b.waitFor(`location.pathname === '/repair' && !!document.querySelector('button.primary')`, 'return to repair');
  await b.setValue('section.card input[type=number]', '7');
  await b.waitFor(`document.querySelector('button.primary').disabled`, 'unsaved settings block run');
  await b.nav(COPY['nav.data']);
  await b.nav(COPY['nav.repair']);
  if ((await b.evaluate(`document.querySelector('section.card input[type=number]').value`)) !== '7') throw new Error('repair settings draft lost on navigation');
  await b.clickText(COPY['web.setup.save']);
  await b.waitFor(`!document.querySelector('button.primary').disabled`, 'saved repair settings');
  await b.send('Page.navigate', { url: `${BASE}/setup` });
  await b.waitFor(`location.pathname === '/repair' && !!document.querySelector('button.primary')`, 'repair deep-link redirect');
  r.step('repair result returns to repair, draft survives navigation, and /setup deep link redirects to repair');

  await b.evaluate('window.confirm = () => true');
  await b.clickText(COPY['web.workspace.new']);
  await b.waitFor(`location.pathname === '/data' && document.querySelectorAll('nav a[aria-disabled=true]').length === 2`, 'new session starts at Data');
  if (await b.evaluate(`!!document.querySelector('table.timetable')`)) throw new Error('new session retained schedule');
  r.step('new session returns to Data with later steps blocked and no old schedule');
  r.done(b);
} catch (error) {
  await b.shot('failure-workflow.png').catch(() => {});
  r.done(b, error);
} finally {
  b.close();
}
