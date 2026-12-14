// Minimal Chrome DevTools Protocol harness for real-browser checks (no extra npm packages).
// Needs a Chromium binary: CHROME_PATH, or the Playwright cache under %LOCALAPPDATA%\ms-playwright.
import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

export const COPY = JSON.parse(readFileSync(new URL('../../src/copy/vi.json', import.meta.url), 'utf8'));
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function findChrome() {
  if (process.env.CHROME_PATH && existsSync(process.env.CHROME_PATH)) return process.env.CHROME_PATH;
  const root = join(process.env.LOCALAPPDATA ?? '', 'ms-playwright');
  if (existsSync(root)) {
    for (const dir of readdirSync(root).sort().reverse()) {
      for (const exe of ['chrome-headless-shell-win64/chrome-headless-shell.exe', 'chrome-win/chrome.exe', 'chrome-win64/chrome.exe']) {
        const candidate = join(root, dir, exe);
        if (existsSync(candidate)) return candidate;
      }
    }
  }
  throw new Error('No Chromium found; set CHROME_PATH');
}

export async function openBrowser({ width = 1366, height = 768, shots = null } = {}) {
  const profile = mkdtempSync(join(tmpdir(), 'tt-e2e-'));
  const port = 9300 + Math.floor(Math.random() * 500);
  const chrome = spawn(findChrome(), [
    '--headless', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--no-first-run',
    `--window-size=${width},${height}`, 'about:blank',
  ], { stdio: 'ignore' });
  let target;
  for (let i = 0; i < 50 && !target; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
      target = list.find((t) => t.type === 'page');
    } catch { await sleep(200); }
  }
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((r) => ws.addEventListener('open', r, { once: true }));
  let seq = 0;
  const pending = new Map();
  const consoleErrors = [];
  ws.addEventListener('message', (event) => {
    const msg = JSON.parse(event.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result);
    } else if (msg.method === 'Runtime.exceptionThrown') {
      consoleErrors.push(msg.params.exceptionDetails.text);
    } else if (msg.method === 'Runtime.consoleAPICalled' && msg.params.type === 'error') {
      consoleErrors.push(msg.params.args.map((a) => a.value ?? a.description).join(' '));
    }
  });
  const send = (method, params = {}) => {
    const id = ++seq;
    ws.send(JSON.stringify({ id, method, params }));
    return new Promise((resolve, reject) => pending.set(id, { resolve, reject }));
  };
  await send('Runtime.enable');
  await send('Page.enable');
  await send('DOM.enable');
  await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false });

  const evaluate = async (expression) => {
    const res = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    if (res.exceptionDetails) throw new Error(res.exceptionDetails.text + ' ' + (res.exceptionDetails.exception?.description ?? ''));
    return res.result.value;
  };
  const waitFor = async (expression, label, timeout = 60000) => {
    const end = Date.now() + timeout;
    while (Date.now() < end) {
      if (await evaluate(expression)) return;
      await sleep(150);
    }
    throw new Error(`timeout waiting for ${label}`);
  };
  const bodyHas = (text) => `!!document.body && document.body.innerText.includes(${JSON.stringify(text)})`;
  const clickText = async (text, selector = 'button, a') => {
    await waitFor(`[...document.querySelectorAll(${JSON.stringify(selector)})].some((b) => (b.getAttribute('aria-label') || b.textContent.trim()) === ${JSON.stringify(text)} && !b.disabled && b.getClientRects().length > 0)`, `enabled control "${text}"`);
    const ok = await evaluate(`(() => {
      const el = [...document.querySelectorAll(${JSON.stringify(selector)})].find((b) => (b.getAttribute('aria-label') || b.textContent.trim()) === ${JSON.stringify(text)} && !b.disabled);
      if (!el) return false; el.click(); return true; })()`);
    if (!ok) throw new Error(`no enabled control "${text}"`);
  };
  const nav = async (label) => {
    const control = `[...document.querySelectorAll('nav a')].find((a) => (a.getAttribute('aria-label') || a.textContent.trim()) === ${JSON.stringify(label)})`;
    await waitFor(`!!${control} && ${control}.getAttribute('aria-disabled') !== 'true'`, `available step "${label}"`);
    return evaluate(`${control}.click()`);
  };
  /** Set a form control the way a user would (native setter + input/change events). */
  const setValue = (selector, value) => evaluate(`(() => {
    const el = document.querySelector(${JSON.stringify(selector)});
    if (!el) throw new Error('missing ' + ${JSON.stringify(selector)});
    const proto = el.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, ${JSON.stringify(String(value))});
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  })()`);
  /** Type into the focused field with real key events (no Enter). */
  const typeInto = async (selector, text) => {
    await evaluate(`(() => { const el = document.querySelector(${JSON.stringify(selector)}); el.focus(); el.select?.(); })()`);
    await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Backspace', code: 'Backspace', windowsVirtualKeyCode: 8 });
    await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Backspace', code: 'Backspace', windowsVirtualKeyCode: 8 });
    await send('Input.insertText', { text });
  };
  const setFiles = async (selector, files) => {
    const { root } = await send('DOM.getDocument', { depth: 0 });
    const { nodeId } = await send('DOM.querySelector', { nodeId: root.nodeId, selector });
    if (!nodeId) throw new Error(`no file input ${selector}`);
    await send('DOM.setFileInputFiles', { nodeId, files });
  };
  const shot = async (name) => {
    if (!shots) return;
    const { data } = await send('Page.captureScreenshot', { format: 'png' });
    writeFileSync(join(shots, name), Buffer.from(data, 'base64'));
  };
  const close = () => { try { ws.close(); } catch { /* ignore */ } chrome.kill(); };
  return { send, evaluate, waitFor, bodyHas, clickText, nav, setValue, typeInto, setFiles, shot, close, consoleErrors };
}

export function runner(name) {
  const steps = [];
  return {
    steps,
    step(text) { steps.push(text); console.log(`✓ ${text}`); },
    done(browser, error) {
      if (!error && browser.consoleErrors.length) error = new Error(`console errors: ${browser.consoleErrors.join(' | ')}`);
      if (error) {
        console.error(`✗ ${error.message}`);
        console.log(JSON.stringify({ suite: name, ok: false, steps, error: error.message }));
        process.exitCode = 1;
      } else {
        console.log(`✓ no console errors`);
        console.log(JSON.stringify({ suite: name, ok: true, steps: steps.length }));
      }
    },
  };
}
