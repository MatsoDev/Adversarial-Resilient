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
    '/dashboard/defenses.html',
    '/dashboard/research.html',
    '/dashboard/training-demo.html',
  ];

  const allRuntimeErrors = [];
  const allConsoleErrors = [];
  let eventCursor = 0;

  function drainNewErrors(label) {
    const fresh = cdp.events.slice(eventCursor);
    eventCursor = cdp.events.length;
    for (const evt of fresh) {
      if (evt.method === 'Runtime.exceptionThrown') {
        const msg = evt.params?.exceptionDetails?.text || JSON.stringify(evt.params);
        allRuntimeErrors.push({page: label, message: msg});
      } else if (evt.method === 'Log.entryAdded' && evt.params?.entry?.level === 'error') {
        const entry = evt.params.entry;
        allConsoleErrors.push({
          page: label,
          source: entry.source,
          text: entry.text,
          url: entry.url || '',
        });
      }
    }
    const pageRuntime = allRuntimeErrors.filter(e => e.page === label);
    const pageConsole = allConsoleErrors.filter(e => e.page === label);
    assert.equal(pageRuntime.length, 0, `Runtime exception on ${label}: ${JSON.stringify(pageRuntime)}`);
    assert.equal(pageConsole.length, 0, `Error log on ${label}: ${JSON.stringify(pageConsole)}`);
  }

  async function goto(url) {
    await cdp.send('Page.navigate', {url});
    await new Promise(r => setTimeout(r, 900));
    drainNewErrors(url);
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

  // Verify Arabic mode + RTL overview rendering
  await cdp.eval(`document.querySelector('.language-switch button[data-language="ar"]').click()`);
  await new Promise(r => setTimeout(r, 400));
  const arCheck = await cdp.eval(`(() => ({
    lang: document.documentElement.lang,
    dir: document.documentElement.dir,
    highlights: document.querySelectorAll('#evidence-highlights article').length,
    flowSteps: document.querySelectorAll('#research-flow .research-flow-step').length,
    heroTitle: document.getElementById('overview-title')?.textContent || '',
  }))()`);
  assert.equal(arCheck.lang, 'ar');
  assert.equal(arCheck.dir, 'rtl');
  assert.equal(arCheck.highlights, 3);
  assert.equal(arCheck.flowSteps, 5);
  assert.match(arCheck.heroTitle, /[\u0600-\u06FF]/);
  await saveShot('desktop-index-ar');
  console.log(`OK Arabic RTL overview (${arCheck.highlights} highlights, ${arCheck.flowSteps} flow steps)`);

  // Verify index.html clean editorial hero + evidence highlights (EN, no 3D toy)
  await cdp.eval(`localStorage.removeItem('arsm-language')`);
  await goto(`${BASE}/dashboard/`);
  const heroCheck = await cdp.eval(`(() => ({
    hasHero3d: Boolean(document.getElementById('hero-3d-workbench')),
    highlights: document.querySelectorAll('#evidence-highlights article').length,
    flowSteps: document.querySelectorAll('#research-flow .research-flow-step').length,
    hasScoreSvg: Boolean(document.querySelector('#journey-content .viz-score-ruler svg')),
  }))()`);
  assert.equal(heroCheck.hasHero3d, false, 'hero 3D schematic should be removed');
  assert.equal(heroCheck.highlights, 3, 'index.html should show 3 evidence highlight cards');
  assert.equal(heroCheck.flowSteps, 5, 'index.html should show 5 research flow steps');
  assert.equal(heroCheck.hasScoreSvg, true, 'index.html should render score ruler SVG');
  await saveShot('desktop-index-en');
  console.log(`OK index.html editorial hero + ${heroCheck.highlights} highlights + ${heroCheck.flowSteps} flow steps`);

  // Switch back to AR for attacks.html Arabic heatmap checks
  await cdp.eval(`localStorage.setItem('arsm-language', 'ar')`);

  // Verify attacks.html 5-tab heatmap matrix + grouped bar chart + legend solo + print behavior
  await goto(`${BASE}/dashboard/attacks.html`);
  const attacksCheck = await cdp.eval(`(() => {
    const modeButtons = [...document.querySelectorAll('[data-chart-mode]')].map(b => b.dataset.chartMode);
    const defaultMode = document.querySelector('[data-chart-mode][aria-pressed="true"]')?.dataset.chartMode;
    const legacyFull = Boolean(document.querySelector('[data-chart-mode="accuracy-full"]'));
    const legacyZoom = Boolean(document.querySelector('[data-chart-mode="accuracy-zoom"]'));
    const asrButton = document.querySelector('[data-chart-mode="asr"]')?.textContent || '';
    const heatRows = document.querySelectorAll('.attack-heatmap tbody tr').length;
    const heatCols = document.querySelectorAll('.attack-heatmap thead th:not(.heatmap-corner)').length;
    const baselineChip = document.querySelector('.heatmap-chip')?.textContent || '';
    const tieBadge = document.querySelector('.heatmap-tie-badge')?.textContent || '';
    const heatText = document.querySelector('.attack-heatmap')?.textContent || '';
    document.querySelector('[data-chart-mode="asr"]')?.click();
    const asrText = document.querySelector('.attack-heatmap')?.textContent || '';
    const allDetails = [...document.querySelectorAll('main details')];
    allDetails.forEach(d => d.open = false);
    window.dispatchEvent(new Event('beforeprint'));
    const openedCount = allDetails.filter(d => d.open).length;
    window.dispatchEvent(new Event('afterprint'));
    const closedCount = allDetails.filter(d => !d.open).length;
    document.querySelector('[data-chart-mode="accuracy-change"]')?.click();
    return {
      modeButtons, defaultMode, legacyFull, legacyZoom, asrButton,
      heatRows, heatCols, baselineChip, tieBadge, heatText, asrText,
      total: allDetails.length, openedCount, closedCount,
    };
  })()`);
  assert.deepEqual(attacksCheck.modeButtons, ['accuracy-change', 'asr', 'L2', 'L0', 'Linf'], 'expected 5 chart tabs');
  assert.equal(attacksCheck.defaultMode, 'accuracy-change', 'effect-size heatmap should be default');
  assert.equal(attacksCheck.legacyFull, false, 'full-scale accuracy mode should be removed');
  assert.equal(attacksCheck.legacyZoom, false, 'zoomed accuracy mode should be removed');
  assert.ok(!/Attack success rate/.test(attacksCheck.asrButton), 'English ASR label should not be expanded in place');
  assert.equal(attacksCheck.heatRows, 5, 'expected 5 attack config rows');
  assert.equal(attacksCheck.heatCols, 4, 'expected 4 epsilon columns');
  assert.match(attacksCheck.baselineChip, /95\.31%/, 'baseline chip should show clean accuracy');
  assert.match(attacksCheck.baselineChip, /122\/128/, 'baseline chip should show fraction');
  assert.match(attacksCheck.tieBadge, /5/, 'tie badge should report all 5 tied configs');
  assert.match(attacksCheck.tieBadge, /0\.05/, 'tie badge should report epsilon threshold');
  assert.match(attacksCheck.heatText, /0\.78 pp/, 'default heatmap should show percentage-point effect');
  assert.match(attacksCheck.heatText, /1\/122/, 'default heatmap should show flip count');
  assert.match(attacksCheck.asrText, /0\.82%/, 'ASR heatmap should show ASR percentage');
  assert.equal(attacksCheck.openedCount, attacksCheck.total, 'beforeprint must open all details');
  assert.equal(attacksCheck.closedCount, attacksCheck.total, 'afterprint must restore closed details');

  // Verify roving tabindex + Arrow-key grid navigation on the heatmap (respects RTL/LTR)
  const gridNavCheck = await cdp.eval(`(() => {
    const isRtl = document.documentElement.dir === 'rtl';
    const nextKey = isRtl ? 'ArrowLeft' : 'ArrowRight';
    const first = document.querySelector('.heatmap-cell[data-row="0"][data-col="0"]');
    const initialZero = document.querySelectorAll('.heatmap-cell[tabindex="0"]').length;
    first.focus();
    first.dispatchEvent(new KeyboardEvent('keydown', {key: nextKey, bubbles: true}));
    const afterNext = document.activeElement;
    afterNext.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowDown', bubbles: true}));
    const afterDown = document.activeElement;
    afterDown.dispatchEvent(new KeyboardEvent('keydown', {key: 'End', bubbles: true}));
    const afterEnd = document.activeElement;
    afterEnd.dispatchEvent(new KeyboardEvent('keydown', {key: 'Home', bubbles: true}));
    const afterHome = document.activeElement;
    return {
      isRtl,
      initialZero,
      afterNext: afterNext.dataset.row + ':' + afterNext.dataset.col,
      afterDown: afterDown.dataset.row + ':' + afterDown.dataset.col,
      afterEnd: afterEnd.dataset.row + ':' + afterEnd.dataset.col,
      afterHome: afterHome.dataset.row + ':' + afterHome.dataset.col,
      finalZero: document.querySelectorAll('.heatmap-cell[tabindex="0"]').length,
    };
  })()`);
  assert.equal(gridNavCheck.initialZero, 1, 'heatmap should use roving tabindex (1 tab stop)');
  assert.equal(gridNavCheck.afterNext, '0:1');
  assert.equal(gridNavCheck.afterDown, '1:1');
  assert.equal(gridNavCheck.afterEnd, '1:3');
  assert.equal(gridNavCheck.afterHome, '1:0');
  assert.equal(gridNavCheck.finalZero, 1, 'roving tabindex must keep exactly 1 cell at 0');
  await saveShot('desktop-attacks-heatmap-ar');

  const barsCheck = await cdp.eval(`(() => {
    const out = {};
    for (const mode of ['L2', 'L0', 'Linf']) {
      document.querySelector(\`[data-chart-mode="\${mode}"]\`)?.click();
      const bars = document.querySelectorAll('.bar-rect').length;
      const legendBtns = document.querySelectorAll('.attack-legend-btn').length;
      const hasInfo = Boolean(document.querySelector('.axis-info'));
      const firstBar = document.querySelector('.bar-rect[data-cluster-eps="0.2"]');
      firstBar?.dispatchEvent(new MouseEvent('mouseenter', {bubbles: false}));
      const tooltip = document.querySelector('[data-chart-tooltip]');
      const tooltipVisible = Boolean(tooltip && !tooltip.hidden);
      const tooltipRows = tooltip?.querySelectorAll('.attack-tooltip-row').length || 0;
      out[mode] = {bars, legendBtns, hasInfo, tooltipVisible, tooltipRows, search: location.search};
    }
    const compareBtn = document.querySelector('.axis-info-link[data-chart-mode="L2"]');
    const hadCompareBtn = Boolean(compareBtn);
    compareBtn?.click();
    const afterCompareSearch = location.search;
    const secondLegend = document.querySelectorAll('.attack-legend-btn')[1];
    secondLegend?.click();
    const soloPressed = secondLegend?.getAttribute('aria-pressed');
    const dimmedAfterSolo = document.querySelectorAll('.bar-series-group[data-dimmed="true"]').length;
    secondLegend?.click();
    const dimmedAfterReset = document.querySelectorAll('.bar-series-group[data-dimmed="true"]').length;
    return {out, hadCompareBtn, afterCompareSearch, soloPressed, dimmedAfterSolo, dimmedAfterReset};
  })()`);
  for (const mode of ['L2', 'L0', 'Linf']) {
    assert.equal(barsCheck.out[mode].bars, 20, `${mode} should render 20 grouped bars`);
    assert.equal(barsCheck.out[mode].legendBtns, 5, `${mode} should render 5 legend buttons`);
    assert.equal(barsCheck.out[mode].tooltipVisible, true, `${mode} hover should display tooltip`);
    assert.equal(barsCheck.out[mode].tooltipRows, 5, `${mode} tooltip should list all 5 configs`);
    assert.equal(barsCheck.out[mode].search, `?tab=${mode}`, `${mode} tab should sync URL ?tab=`);
  }
  assert.equal(barsCheck.hadCompareBtn, true, 'Linf Data check banner should link to L2');
  assert.equal(barsCheck.afterCompareSearch, '?tab=L2', 'Compare button should switch tab and URL');
  assert.equal(barsCheck.out.L2.hasInfo, true, 'L2 should explain 1-sparse L2 = Linf match');
  assert.equal(barsCheck.out.Linf.hasInfo, true, 'Linf should explain 1-sparse L2 = Linf match');
  assert.equal(barsCheck.out.L0.hasInfo, false, 'L0 should not show L2 = Linf note');
  assert.equal(barsCheck.soloPressed, 'true', 'clicking legend should mark button pressed');
  assert.equal(barsCheck.dimmedAfterSolo, 16, 'soloing 1 of 5 series across 4 epsilons should dim 16 bar groups');
  assert.equal(barsCheck.dimmedAfterReset, 0, 'clicking soloed legend again should un-dim all bars');
  // Direct deep-link loads requested tab from URL
  await goto(`${BASE}/dashboard/attacks.html?tab=asr`);
  const deepLinkMode = await cdp.eval(`document.querySelector('[data-chart-mode][aria-pressed="true"]')?.dataset.chartMode`);
  assert.equal(deepLinkMode, 'asr', 'direct ?tab=asr link should activate ASR tab');
  await saveShot('desktop-attacks-bars-ar');
  console.log(`OK attacks.html 5-tab heatmap + arrow nav + URL ?tab= + grouped bars + tooltip + legend solo + beforeprint/afterprint (${attacksCheck.openedCount}/${attacksCheck.total} details)`);

  // Capture attacks EN (epsilon scrubber removed)
  await cdp.eval(`localStorage.removeItem('arsm-language')`);
  await goto(`${BASE}/dashboard/attacks.html`);
  const scrubberRemoved = await cdp.eval(`!document.getElementById('attack-eps-range')`);
  assert.equal(scrubberRemoved, true, 'attacks.html should not render removed epsilon scrubber');
  await saveShot('desktop-attacks-en');
  console.log('OK attacks.html EN clean layout (scrubber removed)');

  // Verify transfer.html defaults to transfer_reference.json + SVG flow + 4-layer realism ladder
  await goto(`${BASE}/dashboard/transfer.html`);
  const transferCheck = await cdp.eval(`(() => ({
    hasFlow: Boolean(document.querySelector('#transfer-content svg')),
    realismItems: document.querySelectorAll('.viz-realism-ladder .viz-realism-item').length,
    hasBoundary: document.body.textContent.includes('KNOWLEDGE BOUNDARY'),
  }))()`);
  assert.equal(transferCheck.hasFlow, true, 'transfer.html should render SVG flow diagram');
  assert.equal(transferCheck.realismItems, 4, 'transfer.html should render 4-layer realism ladder');
  assert.equal(transferCheck.hasBoundary, true, 'transfer.html should default to transfer_reference.json');
  await saveShot('desktop-transfer-en');
  console.log(`OK transfer.html SVG flow + ASR comparison + 4-layer realism ladder`);

  // Verify defenses.html interactive pipeline simulator + Pareto + dumbbell + latency + Sprint 10/11 + AR
  await goto(`${BASE}/dashboard/defenses.html`);
  const defensesCheck = await cdp.eval(`(() => {
    const sim = document.getElementById('defense-sim-config');
    const initialSvgs = document.querySelectorAll('#defense-content svg, #defense-latency-panel svg').length;
    sim.value = 'fail_closed_fault';
    sim.dispatchEvent(new Event('change', {bubbles: true}));
    const faultText = document.getElementById('defense-content')?.textContent || '';
    const faultShown = faultText.includes('unavailable != clean') || faultText.includes('Unavailable');
    const snap = document.getElementById('defense-snapshot');
    const opts = [...snap.options].map((o, i) => ({i, text: o.textContent}));
    const s10 = opts.find(o => o.text.includes('Sprint 10'));
    let hasMatrix = false;
    if (s10) {
      snap.value = String(s10.i);
      snap.dispatchEvent(new Event('change', {bubbles: true}));
      hasMatrix = document.querySelectorAll('.defense-transfer-table').length >= 1;
    }
    const s11 = opts.find(o => o.text.includes('Sprint 11'));
    let hasDetectorSvg = false;
    if (s11) {
      snap.value = String(s11.i);
      snap.dispatchEvent(new Event('change', {bubbles: true}));
      hasDetectorSvg = Boolean(document.querySelector('#defense-content svg'));
    }
    snap.value = '0';
    snap.dispatchEvent(new Event('change', {bubbles: true}));
    return {initialSvgs, faultShown, hasMatrix, hasDetectorSvg};
  })()`);
  assert.ok(defensesCheck.initialSvgs >= 3, `defenses.html should render >=3 interactive SVGs, got ${defensesCheck.initialSvgs}`);
  assert.equal(defensesCheck.faultShown, true, 'fail_closed_fault scenario must show Unavailable warning');
  assert.equal(defensesCheck.hasMatrix, true, 'Sprint 10 should render 3x3 transfer matrix');
  assert.equal(defensesCheck.hasDetectorSvg, true, 'Sprint 11 should render detector ROC-AUC SVG');
  await saveShot('desktop-defenses-en');
  await new Promise(r => setTimeout(r, 700));
  const defFigs = await cdp.eval(`(() => {
    const imgs = [...document.querySelectorAll('.defense-figures-panel img.figure')];
    return {count: imgs.length, loaded: imgs.filter(i => i.complete && i.naturalWidth > 0).length};
  })()`);
  assert.equal(defFigs.count, 5, `Sprint 12 should render 5 published figures, got ${defFigs.count}`);
  assert.equal(defFigs.loaded, 5, `All 5 Sprint 12 figures should decode, got ${defFigs.loaded}`);
  await cdp.eval(`document.querySelector('.defense-figures-panel')?.scrollIntoView({block:'start'})`);
  await new Promise(r => setTimeout(r, 200));
  await saveShot('desktop-defenses-figures-en');
  await cdp.eval(`document.getElementById('defense-ablation-panel')?.scrollIntoView({block:'start'})`);
  await new Promise(r => setTimeout(r, 200));
  await saveShot('desktop-defenses-ablation-en');
  await cdp.eval(`window.scrollTo(0, 0)`);
  await cdp.eval(`document.querySelector('.language-switch button[data-language="ar"]').click()`);
  await new Promise(r => setTimeout(r, 400));
  await saveShot('desktop-defenses-ar');
  await cdp.eval(`localStorage.removeItem('arsm-language')`);
  console.log(`OK defenses.html simulator + Pareto + dumbbell + latency + Sprint 10/11 + 5 figures + AR (${defensesCheck.initialSvgs} SVGs)`);

  // Verify training-demo full-run chart context and diverging attribution bars (3D toy removed)
  await goto(`${BASE}/dashboard/training-demo.html`);
  const trainingCheck = await cdp.eval(`(() => {
    document.getElementById('td-tab-2')?.click();
    const ghostLines = document.querySelectorAll('#td-loss-chart .td-series-ghost, #td-prob-chart .td-series-ghost').length;
    const activeDots = document.querySelectorAll('#td-loss-chart .td-dot-active, #td-prob-chart .td-dot-active').length;
    const has3d = Boolean(document.getElementById('td-3d-landscape'));
    document.getElementById('td-tab-3')?.click();
    const attrBars = document.querySelectorAll('#td-feature-attrib .td-attr-track').length;
    const widths = [...document.querySelectorAll('#td-feature-attrib [data-attr-width]')].map(el => parseFloat(el.style.width));
    return {ghostLines, activeDots, attrBars, hasWidth: widths.some(w => w > 0), has3d};
  })()`);
  assert.equal(trainingCheck.ghostLines, 4, 'both stage 2 charts should show faint full-run curves');
  assert.equal(trainingCheck.activeDots, 4, 'both stage 2 charts should highlight the active epoch');
  assert.equal(trainingCheck.has3d, false, 'stage 2 3D toy landscape should be removed');
  assert.ok(trainingCheck.attrBars >= 10, 'stage 3 should render diverging attribution bars');
  assert.equal(trainingCheck.hasWidth, true, 'attribution bars should have non-zero widths');
  await cdp.eval(`document.getElementById('td-tab-2')?.click()`);
  await new Promise(r => setTimeout(r, 250));
  await saveShot('desktop-training-demo-en');
  console.log(`OK training-demo full curves + diverging attribution bars (${trainingCheck.attrBars} rows, 3D toy removed)`);

  // Verify research.html models view + MLP learning-curve SVG styling (non-black fill: none)
  await goto(`${BASE}/dashboard/research.html?view=models`);
  await new Promise(r => setTimeout(r, 400));
  const modelsCheck = await cdp.eval(`(() => {
    const series = [...document.querySelectorAll('#view .viz-series')].map(el => ({
      fill: getComputedStyle(el).fill,
      stroke: getComputedStyle(el).stroke,
      strokeWidth: parseFloat(getComputedStyle(el).strokeWidth),
    }));
    const grids = [...document.querySelectorAll('#view .viz-gridline')].map(el => getComputedStyle(el).stroke);
    const badClasses = document.querySelectorAll('#view .series, #view .gridline, #view .attack-chart').length;
    return {series, grids, badClasses, hasTable: Boolean(document.querySelector('#view table'))};
  })()`);
  assert.equal(modelsCheck.hasTable, true, 'research.html?view=models should render model table');
  assert.equal(modelsCheck.badClasses, 0, 'research.html?view=models must not emit attacks.css-only classes');
  for (const s of modelsCheck.series) {
    assert.equal(s.fill, 'none', `learning-curve SVG series must have fill: none, got ${s.fill}`);
    assert.notEqual(s.stroke, 'none', 'learning-curve SVG series must have visible stroke');
    assert.ok(s.strokeWidth > 0, 'learning-curve SVG series must have positive strokeWidth');
  }
  for (const g of modelsCheck.grids) {
    assert.notEqual(g, 'none', 'learning-curve SVG gridlines must have visible stroke');
  }
  console.log(`OK research.html?view=models (${modelsCheck.series.length} curve series, ${modelsCheck.grids.length} gridlines)`);

  // Verify research.html datasets interactive EDA charts
  await goto(`${BASE}/dashboard/research.html?view=datasets`);
  await new Promise(r => setTimeout(r, 500));
  const datasetsCheck = await cdp.eval(`(() => ({
    svgs: document.querySelectorAll('#view svg').length,
  }))()`);
  assert.ok(datasetsCheck.svgs >= 2, `datasets view should render >=2 interactive EDA SVGs, got ${datasetsCheck.svgs}`);
  await saveShot('desktop-research-datasets-en');
  console.log(`OK research.html datasets interactive EDA (${datasetsCheck.svgs} SVGs)`);

  // Verify CIC-IDS-2017 curated PNG figures + ART demo figure + Markdown embedded figures
  await goto(`${BASE}/dashboard/research.html?view=datasets&dataset=cicids2017`);
  await new Promise(r => setTimeout(r, 900));
  const cicidsFigs = await cdp.eval(`(() => {
    const imgs = [...document.querySelectorAll('#view .figure-card img.figure')];
    return {count: imgs.length, loaded: imgs.filter(i => i.complete && i.naturalWidth > 0).length};
  })()`);
  assert.equal(cicidsFigs.count, 5, `CIC-IDS-2017 should render 5 figures, got ${cicidsFigs.count}`);
  assert.equal(cicidsFigs.loaded, 5, `All 5 CIC-IDS-2017 figures should decode, got ${cicidsFigs.loaded}`);
  await cdp.eval(`document.querySelector('#view .figure-grid')?.scrollIntoView({block:'start'})`);
  await new Promise(r => setTimeout(r, 200));
  await saveShot('desktop-cicids-figures-en');
  console.log(`OK CIC-IDS-2017 curated figures (${cicidsFigs.loaded}/5 loaded)`);

  await goto(`${BASE}/dashboard/research.html?view=demo`);
  await new Promise(r => setTimeout(r, 600));
  const demoFigs = await cdp.eval(`(() => {
    const imgs = [...document.querySelectorAll('#view .figure-card img.figure')];
    return {count: imgs.length, loaded: imgs.filter(i => i.complete && i.naturalWidth > 0).length};
  })()`);
  assert.equal(demoFigs.count, 1, `Demo view should render 1 MNIST figure, got ${demoFigs.count}`);
  assert.equal(demoFigs.loaded, 1, `MNIST figure should decode`);
  console.log(`OK demo view figure (${demoFigs.loaded}/1 loaded)`);

  await goto(`${BASE}/dashboard/research.html?view=methodology&report=comparison-v1`);
  await new Promise(r => setTimeout(r, 900));
  const reportFigs = await cdp.eval(`(() => {
    const imgs = [...document.querySelectorAll('#doc-rendered .markdown-figure img.figure')];
    return {count: imgs.length, loaded: imgs.filter(i => i.complete && i.naturalWidth > 0).length};
  })()`);
  assert.equal(reportFigs.count, 5, `comparison-v1 report should render 5 embedded figures, got ${reportFigs.count}`);
  assert.equal(reportFigs.loaded, 5, `All 5 comparison-v1 figures should decode, got ${reportFigs.loaded}`);
  await cdp.eval(`document.querySelector('#doc-rendered .markdown-figure')?.scrollIntoView({block:'start'})`);
  await new Promise(r => setTimeout(r, 200));
  await saveShot('desktop-report-figures-en');
  console.log(`OK comparison-v1 Markdown embedded figures (${reportFigs.loaded}/5 loaded)`);

  // Verify research.html Methodology dropdown (16 living reports) + rendered Markdown view + Raw toggle
  await cdp.eval(`localStorage.removeItem('arsm-language')`);
  await goto(`${BASE}/dashboard/research.html?view=methodology&report=phase1`);
  const mdCheck = await cdp.eval(`(() => {
    const rendered = document.getElementById('doc-rendered');
    const source = document.getElementById('doc-source');
    const opts = [...(document.getElementById('document')?.options || [])].map(o => o.value);
    const tables = rendered?.querySelectorAll('table').length || 0;
    const initialHidden = source?.hidden;
    document.querySelector('[data-doc-mode="source"]')?.click();
    const toggledHidden = source?.hidden;
    document.querySelector('[data-doc-mode="rendered"]')?.click();
    return {tables, initialHidden, toggledHidden, url: location.search, docOptions: opts.length, hasComparison: opts.includes('comparison-v1'), hasSprint12: opts.includes('sprint12')};
  })()`);
  assert.equal(mdCheck.docOptions, 16, `expected 16 methodology reports, got ${mdCheck.docOptions}`);
  assert.equal(mdCheck.hasComparison, true, 'methodology dropdown must include comparison-v1');
  assert.equal(mdCheck.hasSprint12, false, 'methodology dropdown must not include deleted sprint12');
  assert.ok(mdCheck.tables >= 1, 'phase1 report should render Markdown table');
  assert.equal(mdCheck.initialHidden, true, 'raw source should start hidden');
  assert.equal(mdCheck.toggledHidden, false, 'raw source should show after toggle');
  await saveShot('desktop-methodology-rendered-en');
  console.log(`OK research.html rendered Markdown (${mdCheck.tables} table(s), ${mdCheck.docOptions} reports, toggle works)`);

  // Verify prefers-reduced-motion keeps pages clean with zero runtime exceptions
  await cdp.send('Emulation.setEmulatedMedia', {features: [{name: 'prefers-reduced-motion', value: 'reduce'}]});
  await goto(`${BASE}/dashboard/`);
  const rmCheck = await cdp.eval(`matchMedia('(prefers-reduced-motion: reduce)').matches`);
  assert.equal(rmCheck, true, 'reduced-motion media query should match');
  console.log('OK prefers-reduced-motion verified');

  // Reset language back to EN and verify zero accumulated runtime/console errors
  await cdp.eval(`localStorage.removeItem('arsm-language')`);
  drainNewErrors('final');
  assert.equal(allRuntimeErrors.length, 0, `Runtime exceptions: ${JSON.stringify(allRuntimeErrors)}`);
  assert.equal(allConsoleErrors.length, 0, `Console/log errors: ${JSON.stringify(allConsoleErrors)}`);
  console.log('ALL HEADLESS CHROMIUM E2E CHECKS PASSED');
  cdp.close();
} finally {
  chrome.kill();
}
