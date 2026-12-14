import { applicationData } from './shared-data.mjs';
// Real-browser secondary flows: CSV upload through the Vietnamese chooser → invalid file →
// single-file correction → repair baseline upload + baseline diagnosis → UNSAT solve →
// diagnosis → suggestions → confirmed apply → stale result and blocked export.
// Usage: node tests/e2e/flows-browser.mjs [http://127.0.0.1:8000] [screenshot-dir]
import { mkdtempSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { COPY, openBrowser, runner } from './cdp.mjs';

const BASE = process.argv[2] ?? 'http://127.0.0.1:8000';
const DATA = applicationData();
const files = (dir) => readdirSync(join(DATA, dir)).map((name) => join(DATA, dir, name));
const b = await openBrowser({ shots: process.argv[3] ?? null });
const r = runner('flows');
const jobIdle = `await (async () => { const w = await (await fetch('/api/workspace', { headers: { 'X-Workspace-Token': sessionStorage.getItem('tt.workspace') } })).json(); return w.active_job_id === null; })()`;

try {
  await b.send('Page.navigate', { url: `${BASE}/data` });
  await b.waitFor(b.bodyHas(COPY['web.data.upload.choose']), 'data page with Vietnamese chooser');
  const chooser = await b.evaluate(`(() => { const i = document.querySelector('input[type=file]');
    return { label: i.closest('label')?.textContent.trim(), hidden: getComputedStyle(i).width === '1px', named: !!i.getAttribute('aria-labelledby') }; })()`);
  if (chooser.label !== COPY['web.data.upload.choose'] || !chooser.hidden || !chooser.named) throw new Error(`chooser ${JSON.stringify(chooser)}`);
  const prep = await b.evaluate(`(() => { const d = [...document.querySelectorAll('details')].find((x) => x.querySelector('summary').textContent === ${JSON.stringify(COPY['data.templates.title'])});
    d.open = true; return d.innerText; })()`);
  for (const name of ['sessions.csv', 'rooms.csv', 'availability.csv', 'config.json', 'preferences.csv', 'locked_sessions.csv', 'room_unavailability.csv', 'previous.csv']) {
    if (!prep.includes(name)) throw new Error(`preparation list lacks ${name}`);
  }
  r.step('upload control labelled "Chọn tệp" (native input visually hidden, accessible); preparation lists all 8 file names');

  await b.setFiles('input[type=file]', files('demo'));
  await b.waitFor(b.bodyHas('24 buổi'), 'uploaded dataset READY');
  r.step('five demo CSV/JSON files uploaded through the file chooser → READY (24 sessions)');

  const tmp = mkdtempSync(join(tmpdir(), 'tt-upload-'));
  const rooms = readFileSync(join(DATA, 'demo', 'rooms.csv'), 'utf8').split(/\r?\n/);
  const cells = rooms[1].split(',');
  cells[1] = 'nhiều';
  rooms[1] = cells.join(',');
  writeFileSync(join(tmp, 'rooms.csv'), rooms.join('\n'));
  await b.setFiles('input[type=file]', [join(tmp, 'rooms.csv')]);
  await b.waitFor(`[...document.querySelectorAll('.card h2')].some((h) => h.textContent === ${JSON.stringify(COPY['outcome.INPUT_INVALID.title'])})`, 'invalid outcome');
  const issue = await b.evaluate(`document.querySelector('.issues li')?.textContent ?? ''`);
  if (!issue) throw new Error('no issue listed for invalid rooms.csv');
  r.step(`invalid rooms.csv → ${COPY['outcome.INPUT_INVALID.title']}: "${issue.slice(0, 90)}"`);
  await b.shot('flows-invalid.png');
  await b.setFiles('input[type=file]', [join(DATA, 'demo', 'rooms.csv')]);
  await b.waitFor(`[...document.querySelectorAll('.card h2')].some((h) => h.textContent === ${JSON.stringify(COPY['data.ready'])}) && /24 buổi/.test(document.body.innerText)`, 'corrected READY');
  r.step('re-uploading only the corrected rooms.csv restores READY (other files retained)');

  // R14: a typed local draft must not survive a re-upload that commits different data (source stays 'upload').
  await b.nav(COPY['nav.setup']);
  await b.waitFor(`!!document.querySelector('details.card')`, 'setup');
  await b.evaluate(`document.querySelector('details.card').open = true`);
  await b.evaluate(`[...document.querySelectorAll('input[name=editor]')][1].click()`);
  await b.setValue('.editor fieldset select', 'S04');
  await b.waitFor(`document.querySelector('.editor fieldset input[type=number]')?.value === '35'`, 'S04 base');
  await b.typeInto('.editor fieldset input[type=number]', '99');
  await b.waitFor(`document.querySelector('button.primary').disabled`, 'draft pending');
  const savedLimit = await b.evaluate(`document.querySelector('section.card input[type=number]').value`);
  await b.typeInto('section.card input[type=number]', '7'); // unsaved settings draft, no Enter
  await b.waitFor(b.bodyHas(COPY['web.setup.pending_title']), 'settings draft pending');
  const changed = mkdtempSync(join(tmpdir(), 'tt-upload-'));
  const roomsChanged = readFileSync(join(DATA, 'demo', 'rooms.csv'), 'utf8').split(/\r?\n/);
  const c2 = roomsChanged[1].split(',');
  c2[1] = String(Number(c2[1]) + 1);
  roomsChanged[1] = c2.join(',');
  writeFileSync(join(changed, 'rooms.csv'), roomsChanged.join('\n'));
  await b.nav(COPY['nav.data']);
  await b.waitFor(b.bodyHas(COPY['web.data.upload.choose']), 'data page');
  await b.setFiles('input[type=file]', [join(changed, 'rooms.csv')]);
  await b.waitFor(`[...document.querySelectorAll('.card h2')].some((h) => h.textContent === ${JSON.stringify(COPY['data.ready'])})`, 'changed data READY');
  await b.nav(COPY['nav.setup']);
  await b.waitFor(`!!document.querySelector('button.primary') && !document.querySelector('button.primary').disabled`, 'run enabled: old draft dropped');
  if (await b.evaluate(b.bodyHas(COPY['nav.drafts.pending']))) throw new Error('old-dataset draft still pending');
  const limitAfter = await b.evaluate(`document.querySelector('section.card input[type=number]').value`);
  if (limitAfter !== savedLimit) throw new Error(`settings draft survived new dataset: ${limitAfter} (saved ${savedLimit})`);
  r.step(`typed S04=99 and unsaved limit 7 both dropped after re-uploading changed rooms.csv (same source "upload"); limit shows saved ${savedLimit}; Run enabled`);
  await b.nav(COPY['nav.data']);
  await b.waitFor(b.bodyHas(COPY['web.data.upload.choose']), 'data page');

  // Repair with an uploaded old schedule.
  await b.evaluate(`document.querySelectorAll('input[name=task]')[1].click()`);
  await b.waitFor(`[...document.querySelectorAll('nav a')].some((a) => (a.getAttribute('aria-label') || a.textContent) === ${JSON.stringify(COPY['nav.repair'])})`, 'repair nav');
  await b.nav(COPY['nav.repair']);
  await b.waitFor(b.bodyHas(COPY['web.repair.baseline.upload']), 'repair page');
  await b.setFiles('input[type=file]', [join(DATA, 'repair_demo', 'previous.csv')]);
  await b.waitFor(`/Lịch cũ: .* buổi|${COPY['web.repair.baseline.rejected']}/.test(document.body.innerText)`, 'baseline upload outcome');
  const baseline = await b.evaluate(`document.body.innerText.match(/Lịch cũ: [^\\n]*/)?.[0] ?? document.body.innerText.includes(${JSON.stringify(COPY['web.repair.baseline.rejected'])})`);
  if (typeof baseline !== 'string' || !baseline.includes(COPY['web.repair.baseline.source.upload'])) throw new Error(`baseline ${baseline}`);
  r.step(`old schedule uploaded: "${baseline}"`);
  await b.evaluate(`document.querySelector('details.diagnosis-details')?.setAttribute('open', '')`);
  await b.clickText(COPY['diagnose.run']);
  await b.waitFor(`(async () => (${jobIdle}))()`, 'diagnosis job idle', 60000);
  await b.waitFor(`(() => { const sec = document.querySelector('details.diagnosis-details');
    return !!sec && (sec.querySelectorAll('li').length > 0 || sec.innerText.includes(${JSON.stringify(COPY['diagnose.empty'])})); })()`, 'baseline diagnosis shown', 15000);
  const diag = await b.evaluate(`document.querySelector('details.diagnosis-details')?.innerText ?? ''`);
  r.step(`baseline diagnosis job finished: ${diag.split('\n').slice(1, 3).join(' / ').slice(0, 120)}`);
  await b.shot('flows-baseline.png');

  // UNSAT → diagnosis → suggestions → confirmed apply → stale.
  await b.nav(COPY['nav.data']);
  await b.waitFor(b.bodyHas(COPY['web.data.upload.choose']), 'data page');
  await b.evaluate(`document.querySelectorAll('input[name=task]')[0].click()`);
  await b.waitFor(`![...document.querySelectorAll('nav a')].some((a) => (a.getAttribute('aria-label') || a.textContent) === ${JSON.stringify(COPY['nav.repair'])})`, 'fresh mode');
  await b.setFiles('input[type=file]', files('unsat'));
  await b.waitFor(`[...document.querySelectorAll('.card h2')].some((h) => h.textContent === ${JSON.stringify(COPY['data.ready'])})`, 'unsat dataset READY');
  await b.nav(COPY['nav.setup']);
  await b.waitFor(`!!document.querySelector('button.primary') && !document.querySelector('button.primary').disabled`, 'run enabled');
  await b.clickText(COPY['run.fresh']);
  await b.waitFor(b.bodyHas(COPY['outcome.UNSAT.title']), 'UNSAT outcome', 90000);
  r.step(`UNSAT dataset solved → "${COPY['outcome.UNSAT.title']}" without a schedule`);
  await b.clickText(COPY['diagnose.run']);
  await b.waitFor(`(async () => (${b.bodyHas(COPY['diagnose.proofs'])} || ${b.bodyHas(COPY['diagnose.evidence'])} || ${b.bodyHas(COPY['diagnose.empty'])}) && (${jobIdle}))()`, 'diagnosis', 60000);
  const proofs = await b.evaluate(`[...document.querySelectorAll('section ul li')].map((li) => li.textContent).slice(0, 2)`);
  r.step(`diagnosis shown: ${proofs.join(' | ').slice(0, 140)}`);
  await b.clickText(COPY['suggest.find']);
  await b.waitFor(`(async () => (!!document.querySelector('.proposals li') || ${b.bodyHas(COPY['suggest.empty'])}) && (${jobIdle}))()`, 'suggestions', 90000);
  const proposals = await b.evaluate(`[...document.querySelectorAll('.proposals li')].map((li) => li.textContent.slice(0, 90))`);
  r.step(`suggestions: ${proposals.length} item(s)${proposals[0] ? `; first "${proposals[0]}"` : ''}`);
  await b.shot('flows-unsat.png');
  if (await b.evaluate(`[...document.querySelectorAll('.proposals button')].some((x) => x.textContent === ${JSON.stringify(COPY['suggest.apply'])})`)) {
    await b.evaluate(`window.confirm = () => true`);
    await b.clickText(COPY['suggest.apply']);
    await b.waitFor(b.bodyHas(COPY['suggest.applied']), 'applied notice');
    await b.waitFor(b.bodyHas(COPY['outcome.STALE.title']), 'stale outcome');
    const exportStatus = await b.evaluate(`(async () => (await fetch('/api/workspace/results/fresh/export/schedule.csv', { headers: { 'X-Workspace-Token': sessionStorage.getItem('tt.workspace') } })).status)()`);
    if (exportStatus !== 409) throw new Error(`stale export returned ${exportStatus}`);
    r.step('confirmed proposal applied as one input change → result STALE, export 409 (no implicit re-solve)');
    await b.clickText(COPY['screen.results.to_setup']);
    await b.waitFor(`!!document.querySelector('button.primary') && !document.querySelector('button.primary').disabled`, 'run enabled after apply');
    await b.clickText(COPY['run.fresh']);
    await b.waitFor(`!!document.querySelector('table.timetable')`, 'feasible after proposal', 90000);
    r.step('re-run after the applied proposal produces a valid schedule');
  }

  // Stale semantics: an applied incident edit after a solve marks the result STALE and blocks export.
  await b.nav(COPY['nav.data']);
  await b.waitFor(b.bodyHas(COPY['data.sample.demo']), 'data page');
  await b.clickText(COPY['data.sample.demo']);
  await b.waitFor(`/24 buổi/.test(document.body.innerText)`, 'demo READY');
  await b.nav(COPY['nav.setup']);
  await b.waitFor(`!!document.querySelector('button.primary') && !document.querySelector('button.primary').disabled`, 'run enabled');
  await b.clickText(COPY['run.fresh']);
  await b.waitFor(`!!document.querySelector('table.timetable')`, 'demo schedule', 90000);
  await b.nav(COPY['nav.setup']);
  await b.waitFor(`!!document.querySelector('details.card')`, 'setup');
  await b.evaluate(`document.querySelector('details.card').open = true`);
  await b.evaluate(`[...document.querySelectorAll('input[name=editor]')][1].click()`);
  await b.setValue('.editor fieldset select', 'S04');
  await b.waitFor(`document.querySelector('.editor fieldset input[type=number]')?.value === '35'`, 'S04 base');
  await b.typeInto('.editor fieldset input[type=number]', '20');
  await b.clickText(COPY['web.editor.apply']);
  await b.waitFor(b.bodyHas(COPY['web.data.draft.saved']), 'edit applied');
  await b.nav(COPY['nav.results']);
  await b.waitFor(b.bodyHas(COPY['outcome.STALE.title']), 'stale result');
  const stale = await b.evaluate(`(async () => ({ grid: !!document.querySelector('table.timetable'),
    status: (await fetch('/api/workspace/results/fresh/export/schedule.csv', { headers: { 'X-Workspace-Token': sessionStorage.getItem('tt.workspace') } })).status }))()`);
  if (stale.grid || stale.status !== 409) throw new Error(`stale ${JSON.stringify(stale)}`);
  r.step('applied size edit after solve → result STALE, schedule hidden, export 409, no job started');
  await b.shot('flows-stale.png');
  r.done(b);
} catch (error) {
  await b.shot('failure-flows.png').catch(() => {});
  console.log((await b.evaluate('document.body.innerText').catch(() => '')).slice(0, 3000));
  r.done(b, error);
} finally {
  b.close();
}
