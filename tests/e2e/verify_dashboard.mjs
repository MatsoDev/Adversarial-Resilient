// Zero-dependency headless Chromium verifier over Chrome DevTools Protocol (Node 22+).
// Usage: node tests/e2e/verify_dashboard.mjs [baseUrl] [chromiumPath] [--screenshots=<dir>]
import assert from 'node:assert/strict';
import {execFileSync, spawn} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const rawArgs = process.argv.slice(2);
const shotArg = rawArgs.find(arg => arg.startsWith('--screenshots='));
const SHOT_DIR = shotArg ? shotArg.slice('--screenshots='.length) : null;
const posArgs = rawArgs.filter(arg => !arg.startsWith('--'));
const BASE = (posArgs[0] || 'http://127.0.0.1:8000').replace(/\/$/, '');
const CHROME = posArgs[1] || process.env.CHROME_PATH || findChromium();

if (SHOT_DIR) fs.mkdirSync(SHOT_DIR, {recursive: true});

function findChromium() {
  for (const bin of ['google-chrome', 'chromium', 'chromium-browser']) {
    try {
      const found = execFileSync('which', [bin], {encoding: 'utf8'}).trim();
      if (found) return found;
    } catch (_) { /* Try next candidate. */ }
  }
  const root = path.join(os.homedir(), '.cache', 'ms-playwright');
  if (fs.existsSync(root)) {
    for (const entry of fs.readdirSync(root).sort().reverse()) {
      const candidate = path.join(root, entry, 'chrome-headless-shell-linux64', 'chrome-headless-shell');
      if (fs.existsSync(candidate)) return candidate;
      const alt = path.join(root, entry, 'chrome-linux', 'chrome');
      if (fs.existsSync(alt)) return alt;
    }
  }
  throw new Error('No Chromium/Chrome binary found (set CHROME_PATH or install chromium)');
}

async function waitForJson(url, timeoutMs = 10000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const res = await fetch(url);
      if (res.ok) return await res.json();
    } catch (_) { /* Retry until ready. */ }
    await new Promise(r => setTimeout(r, 150));
  }
  throw new Error(`Timed out waiting for ${url}`);
}

class CdpClient {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.seq = 0;
    this.pending = new Map();
    this.events = [];
    this.ready = new Promise((resolve, reject) => {
      this.ws.onopen = resolve;
      this.ws.onerror = reject;
    });
    this.ws.onmessage = event => {
      const msg = JSON.parse(event.data);
      if (msg.id && this.pending.has(msg.id)) {
        const {resolve, reject} = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(msg.error.message));
        else resolve(msg.result);
      } else {
        this.events.push(msg);
      }
    };
  }
  async send(method, params = {}) {
    await this.ready;
    const id = ++this.seq;
    return new Promise((resolve, reject) => {
      this.pending.set(id, {resolve, reject});
      this.ws.send(JSON.stringify({id, method, params}));
    });
  }
  async eval(expression) {
    const result = await this.send('Runtime.evaluate', {
      expression,
      awaitPromise: true,
      returnByValue: true,
    });
    if (result.exceptionDetails) {
      throw new Error(`Eval failed: ${result.exceptionDetails.text}`);
    }
    return result.result?.value;
  }
  close() { this.ws.close(); }
}

const chrome = spawn(CHROME, [
  '--headless',
  '--disable-gpu',
  '--no-sandbox',
  '--remote-debugging-port=0',
  '--remote-allow-origins=*',
  'about:blank',
], {stdio: ['ignore', 'ignore', 'pipe']});

let stderr = '';
chrome.stderr.on('data', chunk => { stderr += chunk.toString(); });

try {
  const port = await new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`No DevTools port: ${stderr}`)), 10000);
    chrome.stderr.on('data', () => {
      const match = /ws:\/\/127\.0\.0\.1:(\d+)\//.exec(stderr);
      if (match) { clearTimeout(timer); resolve(match[1]); }
    });
  });
  const targets = await waitForJson(`http://127.0.0.1:${port}/json/list`);
  const pageTarget = targets.find(t => t.type === 'page') || targets[0];
  const cdp = new CdpClient(pageTarget.webSocketDebuggerUrl);
  await cdp.send('Page.enable');
  await cdp.send('Runtime.enable');
  await cdp.send('Log.enable');

  const viewports = [
    {name: 'desktop', width: 1440, height: 900},
    {name: 'tablet', width: 768, height: 1024},
    {name: 'mobile', width: 390, height: 844},
  ];
  const pages = [
    '/dashboard/',
    '/dashboard/attacks.html',
    '/dashboard/transfer.html',
    '/dashboard/research.html',
    '/dashboard/training-demo.html',
  ];

  async function goto(url) {
    cdp.events.length = 0;
    await cdp.send('Page.navigate', {url});
    await new Promise(r => setTimeout(r, 900));
  }

  async function saveShot(name) {
    if (!SHOT_DIR) return;
    const {data} = await cdp.send('Page.captureScreenshot', {format: 'png'});
    fs.writeFileSync(path.join(SHOT_DIR, `${name}.png`), Buffer.from(data, 'base64'));
  }

  for (const vp of viewports) {
    await cdp.send('Emulation.setDeviceMetricsOverride', {
      width: vp.width, height: vp.height, deviceScaleFactor: 1, mobile: vp.width <= 480,
    });
    for (const p of pages) {
      await goto(`${BASE}${p}`);
      const metrics = await cdp.eval(`({
        overflow: document.documentElement.scrollWidth > window.innerWidth + 1,
        scrollWidth: document.documentElement.scrollWidth,
        innerWidth: window.innerWidth,
        primerCols: [...document.querySelectorAll('.project-primer article')].map(el => Math.round(el.getBoundingClientRect().width)),
        lang: document.documentElement.lang,
        dir: document.documentElement.dir,
      })`);
      assert.equal(metrics.overflow, false, `${vp.name} ${p} overflow: ${metrics.scrollWidth} > ${metrics.innerWidth}`);
      if (vp.name === 'tablet' && p === '/dashboard/') {
        assert.ok(metrics.primerCols.every(w => w >= 180), `tablet primer squeeze: ${metrics.primerCols}`);
      }
      if (p === '/dashboard/') await saveShot(`${vp.name}-index-en`);
      console.log(`OK ${vp.name} ${p}`, vp.name === 'tablet' && p === '/dashboard/' ? `primer=${metrics.primerCols}` : '');
    }
  }

  // Verify active language-switch hover contrast (fixes the 1.24:1 bug!)
  await cdp.send('Emulation.setDeviceMetricsOverride', {width: 1440, height: 900, deviceScaleFactor: 1, mobile: false});
  await goto(`${BASE}/dashboard/`);
  await cdp.send('DOM.enable');
  await cdp.send('CSS.enable');
  const {root: docRoot} = await cdp.send('DOM.getDocument');
  const {nodeId: activeBtnId} = await cdp.send('DOM.querySelector', {
    nodeId: docRoot.nodeId,
    selector: '.language-switch button[aria-pressed="true"]',
  });
  await cdp.send('CSS.forcePseudoState', {nodeId: activeBtnId, forcedPseudoClasses: ['hover']});
  const hoverCheck = await cdp.eval(`(() => {
    const resolveToken = name => {
      const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
      const probe = document.createElement('span');
      probe.style.color = value;
      document.body.appendChild(probe);
      const rgb = getComputedStyle(probe).color;
      probe.remove();
      return rgb;
    };
    const btn = document.querySelector('.language-switch button[aria-pressed="true"]');
    const cs = getComputedStyle(btn);
    return {
      bg: cs.backgroundColor,
      color: cs.color,
      expectedBg: resolveToken('--text-primary'),
      expectedColor: resolveToken('--bg-surface'),
    };
  })()`);
  assert.ok(hoverCheck.expectedBg, 'missing --text-primary token');
  assert.ok(hoverCheck.expectedColor, 'missing --bg-surface token');
  assert.notEqual(hoverCheck.bg, hoverCheck.color, 'hover bg and fg must differ');
  assert.equal(hoverCheck.bg, hoverCheck.expectedBg, `unexpected hover bg: ${hoverCheck.bg} (expected ${hoverCheck.expectedBg})`);
  assert.equal(hoverCheck.color, hoverCheck.expectedColor, `unexpected hover color: ${hoverCheck.color} (expected ${hoverCheck.expectedColor})`);
  console.log(`OK active language-switch :hover computed colors bg=${hoverCheck.bg} fg=${hoverCheck.color}`);

  // Verify Arabic mode + catalogue search + CLDR plural count
  await cdp.eval(`document.querySelector('.language-switch button[data-language="ar"]').click()`);
  await new Promise(r => setTimeout(r, 400));
  const arCheck = await cdp.eval(`(() => {
    const details = document.querySelector('#case-catalogue details');
    if (details) details.open = true;
    const input = document.getElementById('catalogue-filter');
    input.value = 'ناجح';
    input.dispatchEvent(new Event('input', {bubbles: true}));
    return {
      lang: document.documentElement.lang,
      dir: document.documentElement.dir,
      countText: document.getElementById('catalogue-count')?.textContent || '',
      itemCount: document.querySelectorAll('#catalogue-cases li').length,
      statusText: document.querySelector('.research-status span')?.textContent || '',
    };
  })()`);
  assert.equal(arCheck.lang, 'ar');
  assert.equal(arCheck.dir, 'rtl');
  assert.ok(arCheck.itemCount > 0, `Arabic search 'ناجح' returned 0 items`);
  assert.match(arCheck.countText, /حالة|حالات|حالتان/);
  await saveShot('desktop-index-ar');
  console.log(`OK Arabic catalogue search 'ناجح' => ${arCheck.itemCount} items (${arCheck.countText})`);

  // Verify attacks.html defaults to effect size, keeps zoom + print behavior
  await goto(`${BASE}/dashboard/attacks.html`);
  const attacksCheck = await cdp.eval(`(() => {
    const defaultMode = document.querySelector('[data-chart-mode][aria-pressed="true"]')?.dataset.chartMode;
    const legacyFull = Boolean(document.querySelector('[data-chart-mode="accuracy-full"]'));
    const asrButton = document.querySelector('[data-chart-mode="asr"]')?.textContent || '';
    const effectText = document.querySelector('.attack-chart')?.textContent || '';
    document.querySelector('[data-chart-mode="accuracy-zoom"]')?.click();
    const hasTrunc = Boolean(document.querySelector('.axis-warning'));
    const allDetails = [...document.querySelectorAll('main details')];
    allDetails.forEach(d => d.open = false);
    window.dispatchEvent(new Event('beforeprint'));
    const openedCount = allDetails.filter(d => d.open).length;
    window.dispatchEvent(new Event('afterprint'));
    const closedCount = allDetails.filter(d => !d.open).length;
    return {defaultMode, legacyFull, asrButton, effectText, hasTrunc, total: allDetails.length, openedCount, closedCount};
  })()`);
  assert.equal(attacksCheck.defaultMode, 'accuracy-change', 'effect-size chart should be default');
  assert.equal(attacksCheck.legacyFull, false, 'full-scale accuracy mode should be removed');
  assert.ok(!/Attack success rate/.test(attacksCheck.asrButton), 'English ASR label should not be expanded in place');
  assert.match(attacksCheck.effectText, /pp/, 'default chart should use percentage-point effect values');
  assert.equal(attacksCheck.hasTrunc, true, 'zoom toggle should show truncated axis warning');
  assert.equal(attacksCheck.openedCount, attacksCheck.total, 'beforeprint must open all details');
  assert.equal(attacksCheck.closedCount, attacksCheck.total, 'afterprint must restore closed details');
  await saveShot('desktop-attacks-zoom-ar');
  console.log(`OK attacks.html effect default + zoom + beforeprint/afterprint (${attacksCheck.openedCount}/${attacksCheck.total} details)`);

  // Verify training-demo full-run chart context and diverging attribution bars
  await goto(`${BASE}/dashboard/training-demo.html`);
  const trainingCheck = await cdp.eval(`(() => {
    document.getElementById('td-tab-2')?.click();
    const ghostLines = document.querySelectorAll('#td-loss-chart .td-series-ghost, #td-prob-chart .td-series-ghost').length;
    const activeDots = document.querySelectorAll('#td-loss-chart .td-dot-active, #td-prob-chart .td-dot-active').length;
    document.getElementById('td-tab-3')?.click();
    const attrBars = document.querySelectorAll('#td-feature-attrib .td-attr-track').length;
    const widths = [...document.querySelectorAll('#td-feature-attrib [data-attr-width]')].map(el => parseFloat(el.style.width));
    return {ghostLines, activeDots, attrBars, hasWidth: widths.some(w => w > 0)};
  })()`);
  assert.equal(trainingCheck.ghostLines, 4, 'both stage 2 charts should show faint full-run curves');
  assert.equal(trainingCheck.activeDots, 4, 'both stage 2 charts should highlight the active epoch');
  assert.ok(trainingCheck.attrBars >= 10, 'stage 3 should render diverging attribution bars');
  assert.equal(trainingCheck.hasWidth, true, 'attribution bars should have non-zero widths');
  console.log(`OK training-demo full curves + diverging attribution bars (${trainingCheck.attrBars} rows)`);

  // Verify research.html Methodology rendered Markdown view + Raw toggle + URL sync
  await cdp.eval(`localStorage.removeItem('arsm-language')`);
  await goto(`${BASE}/dashboard/research.html?view=methodology&report=phase1`);
  const mdCheck = await cdp.eval(`(() => {
    const rendered = document.getElementById('doc-rendered');
    const source = document.getElementById('doc-source');
    const tables = rendered?.querySelectorAll('table').length || 0;
    const initialHidden = source?.hidden;
    document.querySelector('[data-doc-mode="source"]')?.click();
    const toggledHidden = source?.hidden;
    document.querySelector('[data-doc-mode="rendered"]')?.click();
    return {tables, initialHidden, toggledHidden, url: location.search};
  })()`);
  assert.ok(mdCheck.tables >= 1, 'phase1 report should render Markdown table');
  assert.equal(mdCheck.initialHidden, true, 'raw source should start hidden');
  assert.equal(mdCheck.toggledHidden, false, 'raw source should show after toggle');
  await saveShot('desktop-methodology-rendered-en');
  console.log(`OK research.html rendered Markdown (${mdCheck.tables} table(s), toggle works)`);

  // Reset language back to EN and check console exceptions
  await cdp.eval(`localStorage.removeItem('arsm-language')`);
  const runtimeErrors = cdp.events.filter(e => e.method === 'Runtime.exceptionThrown');
  assert.equal(runtimeErrors.length, 0, `Runtime exceptions: ${JSON.stringify(runtimeErrors)}`);
  console.log('ALL HEADLESS CHROMIUM E2E CHECKS PASSED');
  cdp.close();
} finally {
  chrome.kill();
}
