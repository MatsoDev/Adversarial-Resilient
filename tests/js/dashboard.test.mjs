import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createRequire} from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);
const common = require('../../dashboard/web/common.js');
const markdown = require('../../dashboard/web/markdown.js');
const locale = require('../../dashboard/web/locale.js');
const attacks = require('../../dashboard/web/attacks.js');
const journey = require('../../dashboard/web/journey.js');
const transfer = require('../../dashboard/web/transfer.js');
const prediction = require('../../dashboard/web/prediction.js');
const trainingDemo = require('../../dashboard/web/training-demo.js');
const defenses = require('../../dashboard/web/defenses.js');
const viz = require('../../dashboard/web/viz-engine.js');
const appJs = require('../../dashboard/web/app.js');

function fakeDocument() {
  function node(tag) {
    return {
      tag,
      className: '',
      textContent: '',
      attrs: {},
      children: [],
      setAttribute(name, value) { this.attrs[name] = value; },
      appendChild(child) { this.children.push(child); return child; },
    };
  }
  return {
    createElement: tag => node(tag),
    createTextNode: text => ({tag: '#text', textContent: text}),
    createDocumentFragment: () => node('#fragment'),
  };
}

function collectText(node) {
  if (!node) return '';
  if (node.tag === '#text') return node.textContent;
  return (node.textContent || '') + (node.children || []).map(collectText).join('');
}

function collectTags(node, target, out = []) {
  if (!node) return out;
  if (node.tag === target) out.push(node);
  for (const child of node.children || []) collectTags(child, target, out);
  return out;
}

test('common helpers escape HTML, format values, build empty state, and sanitize CSV', async () => {
  assert.equal(common.esc('<script>"\'&'), '&lt;script&gt;&quot;&#39;&amp;');
  assert.equal(common.esc(null), '');
  assert.equal(common.pct(0.84744), '84.74%');
  assert.equal(common.pct(null), 'Unavailable');
  assert.equal(common.pct(Number.NaN), 'Unavailable');
  assert.equal(common.pct(Number.POSITIVE_INFINITY), 'Unavailable');
  assert.equal(common.pct(''), 'Unavailable');
  assert.equal(common.number(1234.567891, 2), '1,234.57');
  assert.equal(common.number(Number.NaN), 'Unavailable');
  assert.equal(common.number(Number.POSITIVE_INFINITY), 'Unavailable');
  assert.equal(common.number(Number.NEGATIVE_INFINITY), 'Unavailable');
  assert.equal(common.number(null), 'Unavailable');
  const origWinLoc = globalThis.window;
  globalThis.window = {ARSM: {translate: text => text === 'Unavailable' ? 'غير متاح' : text}};
  try {
    assert.equal(common.pct(Number.NaN), 'غير متاح');
    assert.equal(common.number(Number.POSITIVE_INFINITY), 'غير متاح');
  } finally {
    globalThis.window = origWinLoc;
  }
  assert.equal(common.csvCell('=SUM(A1)'), `"'=SUM(A1)"`);
  assert.equal(common.csvCell('+cmd'), `"'+cmd"`);
  assert.equal(common.csvCell('@DDE'), `"'@DDE"`);
  assert.equal(common.csvCell('\tbad'), `"'\tbad"`);
  assert.equal(common.csvCell('normal'), '"normal"');
  assert.equal(common.csvCell('a"b'), '"a""b"');
  assert.match(common.formatCsv([['a', '=b']]), /^"a","'=b"\r\n$/);

  const emptyHtml = common.emptyState('Nothing here');
  assert.ok(emptyHtml.includes('Nothing here'));
  assert.ok(!emptyHtml.includes('<img'));

  const attrs = {};
  const fakeEl = {setAttribute(name, value) { attrs[name] = value; }};
  common.setBusy(fakeEl, true);
  assert.equal(attrs['aria-busy'], 'true');
  common.setBusy(fakeEl, false);
  assert.equal(attrs['aria-busy'], 'false');

  // Test downloadCsv with stubbed DOM/URL globals
  const origDoc = globalThis.document;
  const origCreateObj = URL.createObjectURL;
  const origRevokeObj = URL.revokeObjectURL;
  let clicked = null;
  let revoked = null;
  globalThis.document = {
    getElementById: () => fakeEl,
    createElement: () => ({click() { clicked = {href: this.href, download: this.download}; }}),
  };
  common.setBusy('any-id', true);
  assert.equal(attrs['aria-busy'], 'true');
  URL.createObjectURL = () => 'blob:mock-url';
  URL.revokeObjectURL = url => { revoked = url; };
  try {
    common.downloadCsv([['col'], ['val']], 'out.csv');
    assert.deepEqual(clicked, {href: 'blob:mock-url', download: 'out.csv'});
    await new Promise(resolve => setTimeout(resolve, 1050));
    assert.equal(revoked, 'blob:mock-url');
  } finally {
    globalThis.document = origDoc;
    URL.createObjectURL = origCreateObj;
    URL.revokeObjectURL = origRevokeObj;
  }
});

test('common.fetchJson handles success, HTTP errors, malformed JSON, and syncResearchStatus', async () => {
  const origFetch = globalThis.fetch;
  const origDoc = globalThis.document;
  const origWindow = globalThis.window;
  try {
    globalThis.fetch = async (url, options) => {
      assert.equal(options.credentials, 'omit');
      assert.equal(options.redirect, 'error');
      if (url === '/ok') return {ok: true, json: async () => ({hello: 'world'})};
      if (url === '/bad-json') return {ok: true, json: async () => 'primitive'};
      if (url === '/v1/status') return {ok: true, json: async () => ({summary: 'Live status'})};
      return {ok: false, status: 503, json: async () => ({})};
    };
    assert.deepEqual(await common.fetchJson('/ok', {headers: {'X-Test': '1'}, method: 'POST', body: '{}', cache: 'no-store'}), {hello: 'world'});
    await assert.rejects(() => common.fetchJson('/err'), /503/);
    await assert.rejects(() => common.fetchJson('/bad-json'), /Malformed/);

    const statusTarget = {textContent: 'Initial'};
    let localized = false;
    globalThis.document = {querySelector: () => statusTarget};
    globalThis.window = {ARSM: {localize() { localized = true; }}};
    await common.syncResearchStatus();
    assert.equal(statusTarget.textContent, 'Live status');
    assert.equal(localized, true);

    globalThis.fetch = async () => { throw new Error('offline'); };
    statusTarget.textContent = 'Keep me';
    await common.syncResearchStatus();
    assert.equal(statusTarget.textContent, 'Keep me');
  } finally {
    globalThis.fetch = origFetch;
    globalThis.document = origDoc;
    globalThis.window = origWindow;
  }
});

test('markdown renderer handles all block types and blocks unsafe links/HTML', () => {
  const doc = fakeDocument();
  const sample = [
    '# Title',
    '',
    'Paragraph with **bold**, *italic*, `code`, <script>alert(1)</script>, [good](https://github.com/MatsoDev/Adversarial-Resilient), and [bad](javascript:alert(1)).',
    '',
    '> Quote line 1',
    '> Quote line 2',
    '',
    '---',
    '',
    '| Col A | Col B |',
    '| --- | --- |',
    '| 1 | 2 |',
    '',
    '- item one',
    '- item two',
    '',
    '1. first',
    '2. second',
    '',
    '```js',
    'const x = 1;',
    '```',
  ].join('\n');
  const fragment = markdown.renderMarkdownToFragment(sample, doc);
  const text = collectText(fragment);
  assert.ok(text.includes('<script>alert(1)</script>'));
  assert.equal(collectTags(fragment, 'script').length, 0);
  const anchors = collectTags(fragment, 'a');
  assert.equal(anchors.length, 1);
  assert.equal(anchors[0].attrs.href, 'https://github.com/MatsoDev/Adversarial-Resilient');
  assert.equal(anchors[0].attrs.rel, 'noopener noreferrer');
  assert.equal(collectTags(fragment, 'blockquote').length, 1);
  assert.equal(collectTags(fragment, 'hr').length, 1);
  assert.equal(collectTags(fragment, 'table').length, 1);
  assert.equal(collectTags(fragment, 'ul').length, 1);
  assert.equal(collectTags(fragment, 'ol').length, 1);
  assert.equal(collectTags(fragment, 'pre').length, 1);
  assert.equal(markdown.safeUrl('http://github.com/org/repo'), null);
  assert.equal(markdown.safeUrl('https://evil.example/path'), null);
  assert.equal(markdown.safeUrl('https://user:pass@github.com/org/repo'), null);
  assert.equal(markdown.safeUrl('not-a-url'), null);
  const figSample = [
    '![Local chart](figures/sprint12_ablation_accuracy.png)',
    '![Card chart](../figures/data_cicids_class_counts.png)',
    '![Blocked remote](https://evil.example/a.png)',
    '![Blocked traversal](../../etc/passwd.png)',
  ].join('\n');
  const figFrag = markdown.renderMarkdownToFragment(figSample, doc);
  const figures = collectTags(figFrag, 'figure');
  assert.equal(figures.length, 2);
  assert.equal(figures[0].attrs['data-figure-id'], 'sprint12_ablation_accuracy');
  assert.equal(figures[1].attrs['data-figure-id'], 'data_cicids_class_counts');
  assert.equal(collectTags(figFrag, 'img').length, 0);
});

test('locale CLDR Arabic plurals, isolate, translate, and Western-numeral time', () => {
  const forms = {
    zero: 'لا توجد حالات',
    one: 'حالة واحدة',
    two: 'حالتان',
    few: '{n} حالات',
    many: '{n} حالة',
    other: '{n} حالة',
  };
  assert.equal(locale.formatCount(0, forms, 'ar'), 'لا توجد حالات');
  assert.equal(locale.formatCount(1, forms, 'ar'), 'حالة واحدة');
  assert.equal(locale.formatCount(2, forms, 'ar'), 'حالتان');
  assert.equal(locale.formatCount(5, forms, 'ar'), '5 حالات');
  assert.equal(locale.formatCount(57, forms, 'ar'), '57 حالة');
  assert.equal(locale.formatCount(1, {one: '{n} case', other: '{n} cases'}, 'en'), '1 case');
  assert.equal(locale.formatCount(3, {one: '{n} case', other: '{n} cases'}, 'en'), '3 cases');
  const arTime = locale.formatTime(new Date('2026-12-25T14:30:05Z'), 'ar');
  const enTime = locale.formatTime('2026-12-25T14:30:05Z', 'en');
  assert.match(arTime, /[0-9]/);
  assert.match(enTime, /[0-9]/);
  assert.ok(!/[٠-٩]/.test(arTime), 'expected Western numerals');
  assert.equal(locale.isolate('feature space'), '\u2066feature space\u2069');
  assert.equal(locale.translate('phase1', 'ar'), 'المرحلة الأولى');
  assert.equal(locale.translate('Next: see the change →', 'ar'), 'التالي: عرض التعديل ←');
  assert.equal(locale.translate('ASR DENOMINATOR', 'en'), 'ASR DENOMINATOR');
  assert.equal(locale.translate('Attack success rate (ASR)', 'ar'), 'معدّل نجاح الهجوم (ASR)');
  assert.equal(
    locale.translate('reviewed_scalar_feature_space', 'ar'),
    'مراجَع تقنيًا في scalar feature space'
  );
  assert.equal(
    locale.translate('مراجَع تقنيًا في scalar feature space', 'en'),
    'reviewed_scalar_feature_space'
  );
  const collisions = locale.copy.filter(([en]) =>
    locale.translate(locale.translate(en, 'ar'), 'en') !== en
  );
  assert.deepEqual(collisions, [], `Expected exact EN->AR->EN round-trips, got: ${JSON.stringify(collisions)}`);
});

test('attacks heatmap, grouped bars, filters, qualification, CW-L2, and defense delta', () => {
  const report = JSON.parse(fs.readFileSync('docs/results/attack_reference.json', 'utf8'));
  assert.equal(attacks.selectRows(report, 'Linf', 'FGSM').length, 4);
  assert.equal(attacks.selectRows(report, 'L2', 'all').length, 1);
  assert.ok(attacks.seriesKey(report.results[0]).includes('FGSM'));

  const effect = attacks.renderReport(report, 'Linf', 'all');
  const legacyFull = attacks.renderReport(report, 'Linf', 'all', 'accuracy-full');
  const legacyZoom = attacks.renderReport(report, 'Linf', 'all', 'accuracy-zoom');
  const asr = attacks.renderReport(report, 'Linf', 'all', 'asr');
  const l2 = attacks.renderReport(report, 'Linf', 'all', 'L2');
  const l0 = attacks.renderReport(report, 'Linf', 'all', 'L0');
  const linf = attacks.renderReport(report, 'Linf', 'all', 'Linf');
  const cw = attacks.renderReport(report, 'L2', 'all');
  const empty = attacks.renderReport(report, 'Linf', 'CW-L2');

  // Exactly 5 tabs; redundant zoomed-accuracy tab removed.
  assert.equal((effect.match(/data-chart-mode="/g) || []).length, 5);
  assert.ok(!effect.includes('accuracy-zoom'));
  assert.ok(!effect.includes('Accuracy (zoomed)'));
  assert.ok(!effect.includes('accuracy-full'));
  assert.ok(!effect.includes('Accuracy (0–100%)'));
  assert.match(legacyFull, /aria-pressed="true">Accuracy change \(pp\)/);
  assert.match(legacyZoom, /aria-pressed="true">Accuracy change \(pp\)/);

  // Outcome heatmap: accuracy change
  assert.match(effect, /Accuracy change versus epsilon/);
  assert.match(effect, /aria-pressed="true">Accuracy change \(pp\)/);
  assert.match(effect, /<table class="attack-heatmap">/);
  assert.match(effect, /Clean baseline: <strong>95\.31%<\/strong> \(122\/128\)/);
  assert.match(effect, /All 5 attack series tied at ε ≥ 0\.05/);
  assert.match(effect, /0\.78 pp/);
  assert.match(effect, /1\/122 flipped/);
  assert.match(effect, /data-heat="0"/);
  assert.match(effect, /data-heat="4"/);
  // Roving tabindex: exactly one cell starts at tabindex="0", remaining 19 at "-1".
  assert.equal((effect.match(/class="heatmap-cell" tabindex="0"/g) || []).length, 1);
  assert.equal((effect.match(/class="heatmap-cell" tabindex="-1"/g) || []).length, 19);
  assert.match(effect, /data-row="0" data-col="0"/);
  assert.match(effect, /data-row="4" data-col="3"/);
  for (const label of [
    'FGSM',
    'PGD · step 0.01 · 10it',
    'PGD · step 0.01 · 20it',
    'PGD · step 0.025 · 10it',
    'PGD · step 0.025 · 20it',
  ]) {
    assert.ok(effect.includes(label), `missing row label ${label}`);
  }
  for (const eps of ['ε = 0', 'ε = 0.05', 'ε = 0.1', 'ε = 0.2']) {
    assert.ok(effect.includes(eps), `missing epsilon header ${eps}`);
  }
  assert.ok(!/\bstyle="/.test(effect), 'heatmap must not emit inline style attributes');

  // Outcome heatmap: ASR
  assert.match(asr, /<table class="attack-heatmap">/);
  assert.match(asr, /0\.82%/);
  assert.match(asr, /1\/122 flipped/);
  assert.match(asr, /All 5 attack series tied at ε ≥ 0\.05/);
  assert.ok(!asr.includes('Clean baseline:'));

  // Grouped bar charts: L2, L0, Linf
  for (const [html, normLabel] of [[l2, 'mean L2'], [l0, 'mean L0'], [linf, 'mean L∞']]) {
    assert.match(html, /attack-bar-chart/);
    assert.match(html, new RegExp(normLabel));
    assert.equal((html.match(/class="bar-rect /g) || []).length, 20);
    assert.equal((html.match(/class="attack-legend-btn"/g) || []).length, 5);
    assert.match(html, /data-chart-tooltip/);
    assert.ok(!/\bstyle="/.test(html), 'grouped bar chart must not emit inline style attributes');
  }
  assert.match(linf, /Mean L∞ norm/);
  // Real 1-sparse reference data has L2 === Linf bit-for-bit; chart notes why.
  assert.equal(attacks.normsMatchExactly(report.results.filter(r => r.norm === 'Linf')), true);
  assert.match(l2, /1-sparse perturbation implies L2 = L∞/);
  assert.match(l2, /class="axis-info-link" data-chart-mode="Linf">Compare Mean L∞ norm/);
  assert.match(linf, /1-sparse perturbation implies L2 = L∞/);
  assert.match(linf, /class="axis-info-link" data-chart-mode="L2">Compare Mean L2 norm/);
  assert.ok(!l0.includes('1-sparse perturbation implies'));
  assert.ok(!l0.includes('axis-info-link'));

  // Explicit binding sanity check: distinct L2 vs Linf must plot their own series.
  const distinctRows = [
    {
      ...report.results[0],
      parameters: {epsilon: 0.1, random_start: false},
      metrics: {...report.results[0].metrics, mean_norms: {L0: 12, L2: 0.91234, Linf: 0.08765}},
    },
    {
      ...report.results[8],
      parameters: {epsilon: 0.1, step_size: 0.01, iterations: 10, random_start: false},
      metrics: {...report.results[8].metrics, mean_norms: {L0: 25, L2: 1.54321, Linf: 0.09876}},
    },
  ];
  assert.equal(attacks.normsMatchExactly(distinctRows), false);
  const distinctL2 = attacks.groupedBarChart(distinctRows, {metric: 'L2', yLabel: 'mean L2'});
  const distinctLinf = attacks.groupedBarChart(distinctRows, {metric: 'Linf', yLabel: 'mean L∞'});
  assert.ok(distinctL2.includes('0.91234') && !distinctL2.includes('0.08765'));
  assert.ok(distinctLinf.includes('0.08765') && !distinctLinf.includes('0.91234'));
  assert.ok(!distinctLinf.includes('1-sparse perturbation implies'));

  // Non-contiguous ties list explicit epsilons instead of >=.
  const nonContig = [0.05, 0.1, 0.2].flatMap((eps, idx) => [
    {
      ...report.results[0],
      parameters: {epsilon: eps, random_start: false},
      metrics: {...report.results[0].metrics, clean_accuracy: 0.9, attacked_accuracy: 0.8},
    },
    {
      ...report.results[8],
      parameters: {epsilon: eps, step_size: 0.01, iterations: 10, random_start: false},
      metrics: {...report.results[8].metrics, clean_accuracy: 0.9, attacked_accuracy: idx === 1 ? 0.7 : 0.8},
    },
  ]);
  const nonContigHtml = attacks.outcomeHeatmap(nonContig, {metric: 'accuracy-change'});
  assert.match(nonContigHtml, /All 2 attack series tied at ε = 0\.05, 0\.2/);

  // CW-L2 still uses legacy line-chart guard; empty state intact; defense delta intact.
  assert.match(cw, /CW-L2 · L2 DISTORTION/);
  assert.match(cw, /No epsilon curve applies/);
  assert.match(empty, /No completed results match these filters/);
  assert.match(attacks.svgLineChart(report.results.slice(0, 1), {metric: 'accuracy', zoomed: true}), /Truncated Y-axis/);
  assert.equal(attacks.renderDefenseComparison(report), '');

  const withDefense = {
    ...report,
    defense: {
      method: 'Adversarial training (synthetic test)',
      results: [{
        name: 'FGSM ε 0.05',
        clean_accuracy: 0.94,
        attacked_accuracy: 0.80,
        defended_accuracy: 0.89,
        attacked_asr: 0.15,
        defended_asr: 0.06,
      }, {
        name: 'Incomplete row',
        clean_accuracy: null,
        attacked_accuracy: null,
        defended_accuracy: null,
      }],
    },
  };
  const html = attacks.renderDefenseComparison(withDefense);
  assert.match(html, /Before, attacked, and defended comparison/);
  assert.match(html, /\+9\.00 pp/);
  assert.match(html, /15\.00% → 6\.00%/);
});

test('journey and transfer helpers cover white-box, transfer, empty, and phase1 tags', () => {
  const report = JSON.parse(fs.readFileSync('docs/results/attack_reference.json', 'utf8'));
  const tagged = {phase_id: 'phase1', compatibility_id: 'x', generated_at: 'y'};
  assert.equal(journey.phaseOneSnapshot([tagged]), tagged);
  assert.equal(journey.phaseOneSnapshot([report]), report);
  const [header, ...csvRows] = journey.phaseOneRows(report);
  assert.ok(header.includes('cohort_sha256'));
  assert.equal(csvRows.length, 21);

  const allCases = journey.cases(report);
  assert.equal(allCases.length, 57);
  const first = allCases[0];
  assert.ok(journey.caseReference(report, first.row, first.example).includes('a1fb1499'));
  const success = allCases.find(c => c.example.outcome === 'successful_attack');
  assert.match(journey.explain(success.example), /initially detected/);
  assert.match(journey.explain({...success.example, true_label: 0}), /false alarm/);
  assert.match(journey.explain({outcome: 'remained_correct'}), /stayed correct/);
  assert.match(journey.explain({outcome: 'preexisting_error'}), /already wrong/);
  const rendered = journey.renderCase(report, success.row, success.example);
  assert.match(rendered, /role="tablist"/);
  assert.match(rendered, /role="tabpanel"/);

  // Transfer rendering: white-box fallback + partial transfer row guard
  assert.equal(transfer.ratio(null), 'Pending / unavailable');
  assert.equal(transfer.ratio({numerator: 1, denominator: 2, rate: 0.5}), '1/2 · 50.00%');
  assert.equal(transfer.ratio({numerator: 0, denominator: 0, rate: null}), '0/0 · Pending / unavailable');
  const wbHtml = transfer.renderReport(report);
  assert.match(wbHtml, /Transfer results pending/);
  const partialTransfer = structuredClone(report);
  partialTransfer.identity.transfer_source = {model_sha256: 'f'.repeat(64)};
  partialTransfer.results = [partialTransfer.results[0]];
  const ptHtml = transfer.renderReport(partialTransfer);
  assert.match(ptHtml, /White-box and black-box results/);
  assert.match(ptHtml, /Pending \/ unavailable/);
  const mappedHtml = transfer.renderMappings({
    mappings: [{attacks: ['FGSM'], mode: 'transfer', atlas: ['AML.T0043.002'], owasp: ['ML01:2023'], rationale_en: 'en', rationale_ar: 'ar'}],
    references: [
      {name: 'Ref', version: '1', revision: 'abc', url: 'https://github.com/mitre-atlas/atlas-data'},
      {name: 'Bad', version: '1', revision: 'abc', url: 'https://evil.test/x'},
    ],
  }, 'ar');
  assert.match(mappedHtml, /ar/);
  assert.ok(mappedHtml.includes('rel="noopener noreferrer"'));
  assert.ok(!mappedHtml.includes('evil.test'));
});

test('browser boot wiring for attacks.js, transfer.js, and journey.js covers offline/retry/filter paths', async () => {
  const report = JSON.parse(fs.readFileSync('docs/results/attack_reference.json', 'utf8'));
  const origDoc = globalThis.document;
  const origWin = globalThis.window;
  const origFetch = globalThis.fetch;
  const origLocation = globalThis.location;

  const makeEl = (id, init = {}) => ({
    id,
    value: '0',
    innerHTML: '',
    textContent: '',
    disabled: false,
    hidden: false,
    children: [],
    dataset: {},
    attrs: {},
    get childElementCount() { return this.children.length; },
    setAttribute(name, val) { this.attrs[name] = val; },
    append(child) { this.children.push(child); },
    replaceChildren(...nodes) {
      this.children = nodes.length === 1 && Array.isArray(nodes[0]?.children) && nodes[0].id === 'frag'
        ? nodes[0].children
        : nodes;
      this.innerHTML = '';
    },
    querySelectorAll() { return []; },
    querySelector() { return null; },
    scrollIntoView() {},
    focus() {},
    click() {},
    ...init,
  });

  const loadFresh = relPath => {
    const resolved = require.resolve(relPath);
    delete require.cache[resolved];
    return require(relPath);
  };

  try {
    // --- attacks.js ---
    const aEls = new Map();
    const aGet = id => { if (!aEls.has(id)) aEls.set(id, makeEl(id)); return aEls.get(id); };
    aGet('attack-norm').value = 'Linf';
    aGet('attack-method').value = 'all';
    let aMode = 'ok';
    const createNode = tag => makeEl(tag);
    const createText = text => ({tag: '#text', textContent: text});
    globalThis.document = {getElementById: aGet, createElement: createNode, createTextNode: createText};
    globalThis.window = {ARSM_COMMON: {
      ...common,
      fetchJson: async () => {
        if (aMode === 'offline') throw new Error('down');
        return {experiments: aMode === 'empty' ? [] : [report], pending_reason: 'Need M1', unavailable_reports: 0};
      },
    }};
    loadFresh('../../dashboard/web/attacks.js');
    await new Promise(setImmediate);
    assert.equal(aGet('attack-state').hidden, true);
    aGet('attack-reset').onclick();
    aMode = 'empty';
    await aGet('attack-refresh').onclick();
    assert.match(aGet('attack-state').textContent, /Results pending/);
    aMode = 'offline';
    await aGet('attack-refresh').onclick();
    const aRetry = aGet('attack-state').children.find(n => n?.id === 'attack-retry');
    assert.ok(aRetry, 'expected attack-retry button node');
    aMode = 'ok';
    aRetry.onclick();
    await new Promise(setImmediate);

    // --- transfer.js ---
    const tEls = new Map();
    const tGet = id => { if (!tEls.has(id)) tEls.set(id, makeEl(id)); return tEls.get(id); };
    let tMode = 'ok';
    globalThis.document = {
      getElementById: tGet,
      createElement: createNode,
      createTextNode: createText,
      documentElement: {lang: 'en'},
      addEventListener() {},
    };
    globalThis.window = {ARSM_COMMON: common};
    globalThis.fetch = async url => {
      if (tMode === 'offline') throw new Error('down');
      if (tMode === 'malformed') return {ok: true, json: async () => ({experiments: 'bad'})};
      return {
        ok: true,
        json: async () => url.includes('threat-context')
          ? {mappings: [], references: []}
          : {experiments: [report], unavailable_reports: 0, truncated: false},
      };
    };
    loadFresh('../../dashboard/web/transfer.js');
    await new Promise(setImmediate);
    assert.equal(tGet('transfer-state').hidden, true);
    tMode = 'malformed';
    await tGet('transfer-refresh').onclick();
    const tRetry = tGet('transfer-state').children.find(n => n?.id === 'transfer-retry');
    assert.ok(tRetry, 'expected transfer-retry button node');
    tMode = 'ok';
    tRetry.onclick();
    await new Promise(setImmediate);
    assert.equal(tGet('transfer-state').hidden, true);

    // --- journey.js ---
    const jEls = new Map();
    const jGet = id => { if (!jEls.has(id)) jEls.set(id, makeEl(id)); return jEls.get(id); };
    jGet('catalogue-filter').value = '';
    const stages = [0, 1, 2].map(i => ({dataset: {stage: String(i)}, hidden: i !== 0}));
    const tabs = [0, 1, 2].map(i => ({
      dataset: {step: String(i)},
      attrs: {},
      setAttribute(n, v) { this.attrs[n] = v; },
      focus() {},
    }));
    let jMode = 'ok';
    globalThis.document = {
      getElementById: jGet,
      createElement: () => makeEl('dyn'),
      createTextNode: createText,
      createDocumentFragment: () => makeEl('frag'),
      documentElement: {dir: 'ltr'},
      querySelectorAll: sel => sel === '[data-stage]' ? stages : sel === '[data-step]' ? tabs : [],
      querySelector: () => ({setAttribute() {}, focus() {}, scrollIntoView() {}}),
      addEventListener() {},
    };
    globalThis.location = {search: ''};
    globalThis.window = {ARSM: {translate: s => s, formatCount: locale.formatCount, getLanguage: () => 'en'}};
    globalThis.fetch = async () => {
      if (jMode === 'offline') throw new Error('down');
      return {ok: true, json: async () => ({experiments: jMode === 'empty' ? [] : [report]})};
    };
    loadFresh('../../dashboard/web/journey.js');
    await new Promise(setImmediate);
    assert.equal(jGet('case-catalogue').hidden, false);
    assert.ok(jGet('catalogue-cases').childElementCount > 0);
    assert.equal(typeof jGet('phase1-cases').children[0].children[0].onclick, 'function');
    jGet('journey-next').onclick();
    assert.equal(jGet('journey-progress').textContent, '2 / 3');
    jGet('journey-previous').onclick();
    assert.equal(jGet('journey-progress').textContent, '1 / 3');
    tabs[0].onkeydown({key: 'ArrowRight', preventDefault() {}});
    assert.equal(jGet('journey-progress').textContent, '2 / 3');
    jGet('catalogue-filter').value = 'PGD';
    jGet('catalogue-filter').oninput();
    assert.ok(jGet('catalogue-cases').childElementCount > 0);
    assert.equal(jGet('catalogue-clear').hidden, true);
    jGet('catalogue-filter').value = 'no-match-xyz';
    jGet('catalogue-filter').oninput();
    assert.equal(jGet('catalogue-cases').childElementCount, 0);
    assert.equal(jGet('catalogue-clear').hidden, false);
    jGet('catalogue-clear').onclick();
    assert.equal(jGet('catalogue-filter').value, '');
    assert.equal(jGet('catalogue-clear').hidden, true);
    assert.ok(jGet('catalogue-cases').childElementCount > 0);
    jGet('journey-experiment').onchange();
    jGet('journey-attack').onchange();
    jGet('journey-case').onchange();
    const origCreateObj = URL.createObjectURL;
    const origRevokeObj = URL.revokeObjectURL;
    URL.createObjectURL = () => 'blob:mock-journey';
    URL.revokeObjectURL = () => {};
    try {
      jGet('catalogue-export').onclick();
    } finally {
      URL.createObjectURL = origCreateObj;
      URL.revokeObjectURL = origRevokeObj;
    }
  } finally {
    globalThis.document = origDoc;
    globalThis.window = origWin;
    globalThis.fetch = origFetch;
    globalThis.location = origLocation;
  }
});

test('prediction.js pure helpers and browser DOM wiring cover baseline, predict/upload, 401, history, and partial DOM', async () => {
  // Pure helpers
  const idHtml = prediction.renderIdentitySummary({
    model_version: 'v1<xss>',
    status: 'frozen',
    dataset: 'ember2018',
    feature_count: 2381,
    test_metrics: {accuracy: 0.9512},
    test_operating_point: {threshold: 0.42},
  });
  assert.ok(idHtml.includes('v1&lt;xss&gt;'));
  assert.ok(idHtml.includes('95.12%'));
  assert.ok(idHtml.includes('0.42'));

  assert.equal(prediction.renderPredictionSummary({predictions: []}), '');
  const predHtml = prediction.renderPredictionSummary({
    predictions: [
      {label: 1, score: 0.91},
      {label: 0, score: Number.NaN},
    ],
  });
  assert.ok(predHtml.includes('Malicious'));
  assert.ok(predHtml.includes('91.00%'));
  assert.ok(predHtml.includes('Benign'));
  assert.ok(predHtml.includes('Unavailable'));

  assert.match(prediction.renderHistorySummary({batches: []}), /No saved prediction batches yet/);
  const histHtml = prediction.renderHistorySummary({
    batches: [{batch_id: 'b-1', recorded_at: '2026-12-31T00:00:00Z', representation: 'raw', predictions: [{}]}],
  });
  assert.ok(histHtml.includes('b-1'));
  assert.ok(histHtml.includes('raw'));

  assert.match(prediction.failure(new TypeError('network')), /Connection failed/);
  assert.match(prediction.failure({name: 'AbortError', message: 'aborted'}), /timed out/);
  assert.equal(prediction.failure(new Error('boom')), 'boom');
  assert.equal(prediction.byteLength('é'), 2);

  const origDoc = globalThis.document;
  const origWin = globalThis.window;
  const origFetch = globalThis.fetch;
  const origCreateObj = URL.createObjectURL;
  const origRevokeObj = URL.revokeObjectURL;

  const makeEl = id => ({
    id,
    value: '',
    innerHTML: '',
    textContent: '',
    disabled: false,
    hidden: false,
    files: [],
    attrs: {},
    setAttribute(n, v) { this.attrs[n] = v; },
    toggleAttribute(n, force) { this.attrs[n] = Boolean(force); },
    replaceChildren() { this.innerHTML = ''; },
    click() {},
  });

  const loadFresh = relPath => {
    const resolved = require.resolve(relPath);
    delete require.cache[resolved];
    return require(relPath);
  };

  try {
    // Partial DOM (missing buttons) must not throw
    globalThis.document = {getElementById: () => null, createElement: () => makeEl('a')};
    globalThis.window = {ARSM_COMMON: common};
    assert.doesNotThrow(() => loadFresh('../../dashboard/web/prediction.js'));

    // Full DOM wiring
    const els = new Map();
    const get = id => { if (!els.has(id)) els.set(id, makeEl(id)); return els.get(id); };
    const seen = [];
    let mode = 'ok';
    const sampleIdentity = {
      model_version: 'baseline-v1',
      preprocessing_sha256: 'a'.repeat(64),
      feature_schema_sha256: 'b'.repeat(64),
      test_metrics: {accuracy: 0.9},
      test_operating_point: {threshold: 0.5},
    };
    get('prediction-token').value = 'x'.repeat(32);
    get('prediction-representation').value = 'raw';
    const row = Array(2381).fill(0);
    get('prediction-rows').value = JSON.stringify([row]);

    let clickedDownload = null;
    globalThis.document = {
      getElementById: get,
      createElement: () => ({click() { clickedDownload = this.download; }}),
    };
    globalThis.window = {ARSM_COMMON: common};
    globalThis.fetch = async (url, options) => {
      seen.push({url, method: options.method});
      if (mode === '401') return {ok: false, status: 401};
      if (url === '/v1/baseline') return {ok: true, json: async () => sampleIdentity};
      if (url === '/predict' || url === '/upload') {
        return {ok: true, json: async () => ({predictions: [{label: 1, score: 0.88}]})};
      }
      if (url === '/history') return {ok: true, json: async () => ({batches: []})};
      if (url === '/report') return {ok: true, blob: async () => new Blob(['a,b'])};
      return {ok: false, status: 404};
    };
    URL.createObjectURL = () => 'blob:mock-report';
    URL.revokeObjectURL = () => {};

    loadFresh('../../dashboard/web/prediction.js');
    // Load baseline
    await get('baseline-load').onclick();
    assert.equal(get('prediction-submit').disabled, false);
    assert.ok(get('baseline-summary').innerHTML.includes('baseline-v1'));

    // Submit pasted rows -> /predict
    await get('prediction-submit').onclick();
    assert.equal(seen.at(-1).url, '/predict');
    assert.ok(get('prediction-summary').innerHTML.includes('88.00%'));

    // Submit selected file -> /upload
    get('prediction-file').files = [{size: 10, text: async () => JSON.stringify([row])}];
    await get('prediction-submit').onclick();
    assert.equal(seen.at(-1).url, '/upload');

    // 401 clears identity and disables submit
    mode = '401';
    await get('prediction-submit').onclick();
    assert.equal(get('prediction-submit').disabled, true);
    assert.match(get('prediction-result').textContent, /Access denied/);

    // History load and CSV export
    mode = 'ok';
    await get('history-load').onclick();
    assert.equal(seen.at(-1).url, '/history');
    assert.match(get('history-summary').innerHTML, /No saved prediction batches yet/);
    await get('history-export').onclick();
    assert.equal(seen.at(-1).url, '/report');
    assert.equal(clickedDownload, 'prediction-history.csv');
  } finally {
    globalThis.document = origDoc;
    globalThis.window = origWin;
    globalThis.fetch = origFetch;
    URL.createObjectURL = origCreateObj;
    URL.revokeObjectURL = origRevokeObj;
  }
});

test('training-demo.js pure helpers and DOM boot cover valid trace and error fallback', async () => {
  const trace = JSON.parse(fs.readFileSync('docs/results/training_demo_trace.json', 'utf8'));
  const svg = trainingDemo.flowDiagramSvg({
    mode: 'before',
    inputLabel: 'Input',
    modelLabel: 'Model <x>',
    outputLabel: 'Out',
    outputSub: 'Sub',
    layerDims: [2381, 64, 1],
  });
  assert.ok(svg.includes('2381 → 64 → 1'));
  assert.ok(svg.includes('Model &lt;x&gt;'));

  const chart = trainingDemo.buildLineChart({
    title: 'Loss <chart>',
    legend: [{label: 'Train', swatchClass: 'td-swatch-1'}],
    yMin: 0,
    yMax: 1,
    activeEpoch: 2,
    totalEpochs: 3,
    series: [{values: [0.9, 0.5, 0.2], lineClass: 'td-series-1', dotClass: 'td-dot-1'}],
  });
  assert.ok(chart.includes('Loss &lt;chart&gt;'));
  assert.ok(chart.includes('td-epoch-cursor'));

  const widthEl = {
    attrs: {'data-bar-pct': '150'},
    style: {},
    hasAttribute: name => name === 'data-bar-pct',
    getAttribute: name => name === 'data-bar-pct' ? '150' : null,
  };
  trainingDemo.setBarWidths({querySelectorAll: () => [widthEl]});
  assert.equal(widthEl.style.width, '100.00%');

  const origDoc = globalThis.document;
  const origWin = globalThis.window;
  const origFetch = globalThis.fetch;

  const makeEl = id => ({
    id,
    innerHTML: '',
    textContent: '',
    disabled: false,
    hidden: false,
    style: {},
    attrs: {},
    setAttribute(n, v) { this.attrs[n] = v; },
    addEventListener(type, fn) { this[`on_${type}`] = fn; },
    querySelectorAll() { return []; },
  });

  const loadFresh = relPath => {
    const resolved = require.resolve(relPath);
    delete require.cache[resolved];
    return require(relPath);
  };

  try {
    const els = new Map();
    const get = id => { if (!els.has(id)) els.set(id, makeEl(id)); return els.get(id); };
    let onReady = null;
    let mode = 'ok';
    globalThis.document = {
      getElementById: get,
      addEventListener(type, fn) { if (type === 'DOMContentLoaded') onReady = fn; },
    };
    globalThis.window = {ARSM_COMMON: common};
    globalThis.fetch = async () => {
      if (mode === 'error') return {ok: false, status: 503, json: async () => ({})};
      return {ok: true, json: async () => trace};
    };

    loadFresh('../../dashboard/web/training-demo.js');
    assert.equal(typeof onReady, 'function');
    onReady();
    await new Promise(resolve => setImmediate(resolve));
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(get('td-state').hidden, true);
    assert.equal(get('td-content').hidden, false);
    assert.ok(get('td-before-diagram').innerHTML.includes('td-flow-svg'));
    assert.match(get('td-step-label').textContent, /^Step 1 \/ /);

    // Advance step -> stage 2
    get('td-next').on_click();
    assert.match(get('td-step-label').textContent, /^Step 2 \/ /);

    // Error fallback via refresh
    mode = 'error';
    await get('td-refresh').on_click();
    assert.equal(get('td-state').hidden, false);
    assert.equal(get('td-content').hidden, true);
    assert.equal(get('td-banners').hidden, true);
    assert.match(get('td-state').textContent, /unavailable/);
  } finally {
    globalThis.document = origDoc;
    globalThis.window = origWin;
    globalThis.fetch = origFetch;
  }
});

test('defenses.js renders candidate banner, clean/FPR table, replayed vs adaptive badges, and escapes HTML', () => {
  const sampleReport = {
    schema_version: 1,
    sprint: 9,
    defense: 'adversarial_training',
    evidence_stage: 'candidate_exploratory',
    baseline_frozen: false,
    candidate_reason: 'M1 <blocked> below 93%',
    protocol_id: 'phase2-ember2018-val256-v1',
    protocol: {
      id: 'phase2-ember2018-val256-v1',
      split: 'val',
      cohort: 'operating_validation',
      cohort_size: 256,
      seed: 42,
      cohort_indices_sha256: '4'.repeat(64),
      epsilons: [0.01, 0.05, 0.1],
      policy_sha256: '8'.repeat(64),
      policy_feature_count: 18,
      policy_problem_space_validated: false,
      leakage_guard: 'excluded_locked_val_cohort_from_training',
      phase1_val_npz_used_in_training: false,
    },
    models: {
      cpu_candidate_v1: {
        model_version: 'sprint4_candidate',
        architecture: 'mlp',
        role: 'baseline_candidate',
        clean_metrics: {accuracy: 0.9140625, precision: 0.96, recall: 0.90, f1: 0.93, false_positive_rate: 0.065, confusion_matrix: [[86, 6], [16, 148]]},
      },
      hardened_v1: {
        model_version: 'hardened_v1',
        architecture: 'mlp',
        role: 'adversarial_training',
        clean_metrics: {accuracy: 0.8984375, precision: 0.95, recall: 0.88, f1: 0.91, false_positive_rate: 0.076, confusion_matrix: [[85, 7], [19, 145]]},
      },
    },
    evaluations: [
      {
        id: 'rep_pgd',
        model: 'hardened_v1',
        attack: 'PGD',
        evaluation_type: 'replayed_phase1',
        parameters: {epsilon: 0.1, iterations: 10},
        metrics: {samples: 256, attacked_correct: 230, successful_attacks: 0, asr_denominator: 230, attack_success_rate: 0.0, attacked_accuracy: 230/256, mean_norms: {L0: 4.5, L2: 0.18, Linf: 0.1}},
        classification: {false_positive_rate: 0.076},
      },
      {
        id: 'adp_cw',
        model: 'hardened_v1',
        attack: 'CW-L2',
        evaluation_type: 'held_out_cw_l2',
        parameters: {iterations: 15},
        metrics: {samples: 256, attacked_correct: 229, successful_attacks: 1, asr_denominator: 230, attack_success_rate: 1/230, attacked_accuracy: 229/256, mean_norms: {L0: 1.0, L2: 0.02, Linf: 0.01}},
        classification: {false_positive_rate: 0.087},
      },
    ],
    stress_checks: [
      {
        id: 'stress_pgd',
        model: 'cpu_candidate_v1',
        attack: 'PGD',
        evaluation_type: 'stress_check_unconstrained',
        parameters: {epsilon: 0.1, iterations: 10},
        metrics: {samples: 256, attacked_correct: 14, successful_attacks: 220, asr_denominator: 234, attack_success_rate: 220/234, attacked_accuracy: 14/256, mean_norms: {L0: 2381, L2: 4.88, Linf: 0.1}},
        classification: {false_positive_rate: 0.9},
      },
    ],
    training: {method: 'madry_pgd_adversarial_training', constraint_mode: 'linf_box', clean_ratio: 0.5, pgd_steps: 5, eps_schedule: [0.01, 0.1], train_rows: 25000, epochs: 5, training_seconds: 60.0, history: []},
    runtime: {total_seconds: 120.0},
    notes: ['Note <script>'],
  };
  const html = defenses.renderDefenseReport(sampleReport);
  assert.ok(!html.includes('Locked protocol summary'));
  assert.ok(html.includes('Note &lt;script&gt;'));
  assert.ok(html.includes('Replayed (Phase 1)'));
  assert.ok(html.includes('Held-out CW-L2'));
  assert.ok(html.includes('Diagnostic unconstrained L∞ stress check'));
  assert.ok(!/\bstyle="/.test(html), 'defenses view must not emit inline style attributes');
  assert.ok(defenses.typeBadge('adaptive_policy').includes('Adaptive (fresh)'));
});

test('defenses.js renders Sprint 10 ensemble votes vs probabilities, 3x3 matrix, distillation, and escapes HTML', () => {
  const m3 = {
    schema_version: 1,
    sprint: 10,
    defense: 'ensemble_and_distillation',
    evidence_stage: 'candidate_exploratory',
    baseline_frozen: false,
    candidate_reason: 'M1 blocked < 93%',
    protocol_id: 'phase2-ember2018-val256-v1',
    protocol: {
      id: 'phase2-ember2018-val256-v1',
      split: 'val',
      cohort: 'operating_validation',
      cohort_size: 256,
      seed: 42,
      cohort_indices_sha256: '4'.repeat(64),
      epsilons: [0.01, 0.05, 0.1],
      policy_sha256: '8'.repeat(64),
      policy_feature_count: 18,
      policy_problem_space_validated: false,
    },
    models: {
      cpu_candidate_v1: {
        model_version: 'cand',
        architecture: 'mlp',
        operating_val_accuracy_full: 0.909467,
        clean_metrics: {accuracy: 0.914, precision: 0.96, recall: 0.90, f1: 0.93, false_positive_rate: 0.065, confusion_matrix: [[86, 6], [16, 148]]},
      },
      ensemble_3_hard: {
        model_version: 'ensemble_3_hard_v1',
        architecture: 'ensemble_3_majority_vote',
        clean_metrics: {accuracy: 0.89, precision: 0.94, recall: 0.88, f1: 0.91, false_positive_rate: 0.08, confusion_matrix: [[84, 8], [20, 144]]},
      },
    },
    evaluations: [],
    stress_checks: [],
    ensemble: {
      members: [
        {name: 'hardened_mlp', architecture: 'mlp_madry_at', differentiable: true, source_bundle: 'models/sprint9/hardened_v1'},
        {name: 'tabular_cnn', architecture: 'cnn_1d', differentiable: true, source_bundle: 'models/sprint10/tabular_cnn'},
        {name: 'hist_gbdt', architecture: 'hist_gbdt', differentiable: false, source_bundle: 'models/sprint10/hist_gbdt'},
      ],
      hard_vote_rule: 'majority_2_of_3 <x>',
      soft_average_rule: 'mean_probs',
      clean_agreement: {unanimous_0: 80, split_1_of_3: 10, split_2_of_3: 12, unanimous_3: 154, disagreement_rate: 22/256},
    },
    transfer_matrices: {
      unconstrained_pgd_eps0p1: {
        attack: 'PGD',
        scope: 'unconstrained_linf_box',
        epsilon: 0.1,
        iterations: 10,
        sources: ['hardened_mlp', 'tabular_cnn', 'hist_gbdt'],
        targets: ['hardened_mlp', 'tabular_cnn', 'hist_gbdt'],
        matrix: [
          [
            {status: 'measured', is_white_box: true, attacked_accuracy: 0.63, attack_success_rate: 0.22},
            {status: 'measured', is_white_box: false, attacked_accuracy: 0.80, attack_success_rate: 0.05},
            {status: 'measured', is_white_box: false, attacked_accuracy: 0.88, attack_success_rate: 0.02},
          ],
          [
            {status: 'measured', is_white_box: false, attacked_accuracy: 0.78, attack_success_rate: 0.08},
            {status: 'measured', is_white_box: true, attacked_accuracy: 0.10, attack_success_rate: 0.90},
            {status: 'measured', is_white_box: false, attacked_accuracy: 0.86, attack_success_rate: 0.04},
          ],
          [
            {status: 'n/a_non_differentiable', is_white_box: false, attacked_accuracy: null, attack_success_rate: null},
            {status: 'n/a_non_differentiable', is_white_box: false, attacked_accuracy: null, attack_success_rate: null},
            {status: 'n/a_non_differentiable', is_white_box: true, attacked_accuracy: null, attack_success_rate: null},
          ],
        ],
      },
    },
    distillation: {
      train_temperature: 20,
      inference_temperature: 1,
      soft_target_stats: {mean: 0.52, std: 0.04, min: 0.41, max: 0.63},
      gradient_stats: {
        distilled_student_T1: {temperature: 1, mean_grad_l2: 0.0012, median_grad_l2: 0.0005, frac_below_1e6: 0.1, frac_below_1e10: 0.0},
      },
      logit_cw_l2_probes: {
        distilled_student: {
          metrics: {samples: 256, attacked_correct: 50, successful_attacks: 170, asr_denominator: 220, attack_success_rate: 170/220, attacked_accuracy: 50/256, mean_norms: {L0: 2381, L2: 1.5, Linf: 0.1}},
          classification: {false_positive_rate: 0.6},
        },
      },
      student_rescaled_T20_pgd_stress: [],
    },
    training: {training_seconds: 120, history: []},
    runtime: {total_seconds: 180},
    notes: [],
  };
  const html = defenses.renderDefenseReport(m3);
  assert.ok(html.includes('Diverse 3-model ensemble: votes vs probabilities'));
  assert.ok(html.includes('majority_2_of_3 &lt;x&gt;'));
  assert.ok(html.includes('not</strong> a calibrated probability'));
  assert.ok(html.includes('3×3 intra-ensemble transferability matrix'));
  assert.ok(html.includes('n/a (non-differentiable)'));
  assert.ok(html.includes('Defensive distillation: temperature and CW-L2 diagnostic'));
  assert.ok(html.includes('T=20'));
  assert.ok(html.includes('full op-val:'));
  assert.ok(!/\bstyle="/.test(html), 'M3 defenses view must not emit inline style attributes');
});

test('defenses.js renders Sprint 11 sanitizer, unseen detector table, BPDA adaptive table, and advisory badge', () => {
  const s11 = {
    schema_version: 1,
    sprint: 11,
    defense: 'sanitization_and_detector',
    evidence_stage: 'candidate_exploratory',
    baseline_frozen: false,
    candidate_reason: 'M1 blocked < 93%',
    protocol_id: 'phase2-ember2018-val256-v1',
    protocol: {
      id: 'phase2-ember2018-val256-v1',
      split: 'val',
      cohort: 'operating_validation',
      cohort_size: 256,
      seed: 42,
      cohort_indices_sha256: '4'.repeat(64),
      epsilons: [0.01, 0.05, 0.1],
      policy_sha256: '8'.repeat(64),
      policy_feature_count: 18,
      policy_problem_space_validated: false,
    },
    models: {
      cpu_candidate_v1: {
        model_version: 'cand',
        architecture: 'mlp',
        clean_metrics: {accuracy: 0.914, precision: 0.96, recall: 0.90, f1: 0.93, false_positive_rate: 0.065, confusion_matrix: [[86, 6], [16, 148]]},
      },
    },
    evaluations: [],
    stress_checks: [],
    sanitizer: {
      version: 'sanitizer_v1',
      stages: ['clip', 'iqr_clamp', 'squeeze', 'dae'],
      fit_rows: 12000,
      fit_seconds: 6.7,
      clean_shift_summary_nodae: {changed_feature_count_mean: 2341, changed_feature_count_max: 2341, l2_shift_mean: 14.47, l2_shift_max: 221.3, linf_shift_mean: 9.56, linf_shift_max: 164.3},
      clean_shift_summary_full: {changed_feature_count_mean: 2381, changed_feature_count_max: 2381, l2_shift_mean: 35.35, l2_shift_max: 229.1, linf_shift_mean: 13.1, linf_shift_max: 164.4},
    },
    detector: {
      version: 'detector_v1',
      feature_mode: 'sanitizer_only',
      feature_count: 52,
      threshold: 0.0013,
      target_fpr: 0.05,
      calibration_fpr: 0.0511,
      calibration_tpr: 1.0,
      advisory: 'An adversarial alert does not prove malware.',
      evaluations: [
        {
          id: 'unseen_cw',
          attack: 'CW-L2-logit <probe>',
          category: 'unseen_attack_family',
          roc_auc: 0.955,
          tpr: 0.914,
          fpr: 0.0156,
          ablations: {
            nodae_sanitizer_only: {roc_auc: 0.957, tpr: 0.914},
            dae_plus_classifier: {roc_auc: 0.946, tpr: 0.914},
          },
        },
      ],
    },
    adaptive_bpda: [
      {
        id: 'bpda_base',
        model: 'cpu_candidate_v1_san_full',
        attack: 'BPDA-PGD-10 (+DAE)',
        non_adaptive_attacked_accuracy: 0.512,
        metrics: {samples: 256, attacked_correct: 128, attacked_accuracy: 0.5, attack_success_rate: 0.319},
        detector_roc_auc: 1.0,
        detector_tpr: 1.0,
      },
    ],
    training: {training_seconds: 10, history: []},
    runtime: {total_seconds: 43},
    notes: [],
  };
  const html = defenses.renderDefenseReport(s11);
  assert.ok(html.includes('Input sanitizer summary'));
  assert.ok(html.includes('Standalone adversarial detector: seen vs unseen attacks'));
  assert.ok(html.includes('An adversarial alert does not prove malware.'));
  assert.ok(html.includes('Alert ≠ Malware'));
  assert.ok(html.includes('CW-L2-logit &lt;probe&gt;'));
  assert.ok(html.includes('Sanitizer-aware adaptive attack (BPDA-PGD-10, ε=0.10)'));
  assert.ok(html.includes('detector_status: &quot;unavailable&quot;') || html.includes('detector_status: "unavailable"'));
  assert.ok(!/\bstyle="/.test(html), 'Sprint 11 defenses view must not emit inline style attributes');
});

test('defenses.js renders Sprint 12 pipeline flow, 8-config ablation matrix, adaptive toggle, and M4 checkpoint', () => {
  const s12 = {
    schema_version: 1,
    sprint: 12,
    defense: 'full_pipeline_ablation',
    evidence_stage: 'candidate_exploratory',
    baseline_frozen: false,
    candidate_reason: 'M1 blocked < 93%',
    protocol_id: 'phase2-ember2018-val256-v1',
    protocol: {
      id: 'phase2-ember2018-val256-v1',
      split: 'val',
      cohort: 'operating_validation',
      cohort_size: 256,
      seed: 42,
      cohort_indices_sha256: '4'.repeat(64),
      epsilons: [0.01, 0.05, 0.1],
      policy_sha256: '7'.repeat(64),
      policy_feature_count: 18,
      policy_problem_space_validated: false,
    },
    models: {
      undefended_baseline: {
        model_version: 'base_v1',
        architecture: 'mlp',
        clean_metrics: {accuracy: 0.9141, precision: 0.96, recall: 0.90, f1: 0.93, false_positive_rate: 0.0652, confusion_matrix: [[86, 6], [16, 148]]},
      },
    },
    evaluations: [],
    stress_checks: [],
    pipeline: {
      stages: ['sanitizer', 'detector', 'classifier', 'ensemble', 'result_engine'],
      final_labels: ['Benign', 'Malware', 'Suspicious', 'Unavailable'],
      advisory: 'An adversarial alert does not prove malware.',
      failure_mode: 'fail_closed_unavailable',
    },
    checkpoint_m4: {
      target_robust_accuracy: 0.91,
      primary_policy_best_id: 'undefended_baseline',
      primary_policy_best_acc: 0.9102,
      primary_policy_met: true,
      diagnostic_linf_best_id: 'full_stacked_dae',
      diagnostic_linf_best_acc: 0.6914,
      diagnostic_linf_met: false,
      stacked_nodae_linf_acc: 0.6133,
      stacked_dae_linf_acc: 0.6914,
      recommendation: 'Keep <hardened_v1> and drop distillation.',
    },
    ablation: [
      {
        id: 'undefended_baseline',
        label: 'Undefended baseline',
        clean_accuracy: 0.9141,
        benign_fpr: 0.0652,
        non_adaptive_policy_pgd10_acc: 0.9102,
        non_adaptive_linf_pgd10_acc: 0.0547,
        adaptive_policy_pgd10_acc: 0.9102,
        adaptive_linf_pgd10_acc: 0.0547,
        adaptive_cw_l2_logit_acc: 0.0117,
        adaptive_bpda_pgd10_acc: null,
        detector_tpr_pgd10: null,
        detector_fpr_clean: null,
        deltas: {clean_acc_pp: 0.0},
      },
      {
        id: 'full_stacked_dae',
        label: 'Full stacked (+DAE)',
        clean_accuracy: 0.7227,
        benign_fpr: 0.3913,
        non_adaptive_policy_pgd10_acc: 0.7227,
        non_adaptive_linf_pgd10_acc: 0.7109,
        adaptive_policy_pgd10_acc: 0.7188,
        adaptive_linf_pgd10_acc: 0.6914,
        adaptive_cw_l2_logit_acc: 0.5500,
        adaptive_bpda_pgd10_acc: 0.6914,
        detector_tpr_pgd10: 1.0,
        detector_fpr_clean: 0.0156,
        deltas: {clean_acc_pp: -19.14},
      },
    ],
    training: {training_seconds: 0, history: []},
    runtime: {total_seconds: 25},
    notes: [],
  };
  const htmlAdapt = defenses.renderDefenseReport(s12, {ablationMode: 'adaptive'});
  assert.ok(htmlAdapt.includes('Integrated defense pipeline'));
  assert.ok(htmlAdapt.includes('Stage 1'));
  assert.ok(htmlAdapt.includes('Stage 5'));
  assert.ok(htmlAdapt.includes('Milestone M4 checkpoint'));
  assert.ok(htmlAdapt.includes('Keep &lt;hardened_v1&gt; and drop distillation.'));
  assert.ok(htmlAdapt.includes('research.html?report=comparison-v1'));
  assert.ok(htmlAdapt.includes('data-ablation-mode="adaptive" aria-pressed="true"'));
  assert.ok(htmlAdapt.includes('69.14%'));
  assert.ok(!/\bstyle="/.test(htmlAdapt), 'Sprint 12 adaptive view must not emit inline style attributes');

  const htmlReplay = defenses.renderDefenseReport(s12, {ablationMode: 'non_adaptive'});
  assert.ok(htmlReplay.includes('data-ablation-mode="non_adaptive" aria-pressed="true"'));
  assert.ok(htmlReplay.includes('71.09%'));
  assert.ok(!/\bstyle="/.test(htmlReplay), 'Sprint 12 replay view must not emit inline style attributes');
});

test('Sprint 13 prediction.js helpers cover buildHistoryUrl, renderDetectSummary, PDF export, pagination, and /detect', async () => {
  assert.equal(prediction.buildHistoryUrl({}), '/history');
  assert.equal(
    prediction.buildHistoryUrl({limit: '10', offset: 20, modelVersion: 'baseline_v1', detectorFlag: 'true'}),
    '/history?limit=10&offset=20&model_version=baseline_v1&detector_flag=true'
  );

  // Unavailable detector MUST display unavailable (null), never clean
  const unavailHtml = prediction.renderDetectSummary({
    detector_status: 'unavailable',
    detector_alert: null,
    detector_score: null,
    detector_threshold: null,
    sanitizer_version: null,
    latency_ms: 1.25,
    advisory: 'An adversarial alert does not prove malware.',
    detections: [],
  });
  assert.ok(unavailHtml.includes('unavailable (null)'));
  assert.ok(unavailHtml.includes('An adversarial alert does not prove malware.'));
  assert.ok(!unavailHtml.toLowerCase().includes('clean'));

  // Available alert renders rows and escapes advisory
  const availHtml = prediction.renderDetectSummary({
    detector_status: 'available',
    detector_version: 'det_v1',
    detector_alert: true,
    detector_score: 0.9123,
    detector_threshold: 0.5,
    sanitizer_version: 'san_v1',
    latency_ms: 2.5,
    advisory: 'Alert <x>',
    detections: [{score: 0.9123, alert: true}],
  });
  assert.ok(availHtml.includes('Alert &lt;x&gt;'));
  assert.ok(availHtml.includes('0.9123'));

  const pagedHtml = prediction.renderHistorySummary({
    batches: [{batch_id: 2, recorded_at: '2027-01-01T00:00:00Z', model_version: 'baseline_v1', representation: 'raw', detector_status: null, predictions: [{}]}],
    total: 5,
    offset: 1,
    limit: 1,
  });
  assert.ok(pagedHtml.includes('Showing 1 of 5 matching batches (offset 1)'));
  assert.ok(pagedHtml.includes('unavailable'));

  // Browser DOM wiring for PDF export, pagination, and /detect
  const origDoc = globalThis.document;
  const origWin = globalThis.window;
  const origFetch = globalThis.fetch;
  const origCreateObj = URL.createObjectURL;
  const origRevokeObj = URL.revokeObjectURL;

  const makeEl = id => ({
    id,
    value: '',
    innerHTML: '',
    textContent: '',
    disabled: false,
    hidden: false,
    files: [],
    attrs: {},
    setAttribute(n, v) { this.attrs[n] = v; },
    toggleAttribute(n, force) { this.attrs[n] = Boolean(force); },
    replaceChildren() { this.innerHTML = ''; },
    click() {},
  });
  const els = new Map();
  const get = id => { if (!els.has(id)) els.set(id, makeEl(id)); return els.get(id); };
  const seen = [];
  let clickedDownload = null;

  try {
    get('prediction-token').value = 't'.repeat(32);
    get('prediction-representation').value = 'raw';
    get('prediction-rows').value = JSON.stringify([Array(2381).fill(0)]);
    get('detect-preprocessing-id').value = 'a'.repeat(64);
    get('detect-schema-id').value = 'b'.repeat(64);
    get('history-limit').value = '1';

    globalThis.document = {
      getElementById: get,
      createElement: () => ({click() { clickedDownload = this.download; }}),
    };
    globalThis.window = {ARSM_COMMON: common};
    globalThis.fetch = async (url, options) => {
      seen.push({url, method: options.method});
      if (url === '/report?format=pdf') return {ok: true, blob: async () => new Blob(['%PDF-1.4'])};
      if (url.startsWith('/history')) {
        return {ok: true, json: async () => ({batches: [{batch_id: 1, recorded_at: 't', representation: 'raw', predictions: []}], total: 2, limit: 1, offset: url.includes('offset=1') ? 1 : 0})};
      }
      if (url === '/detect') {
        return {ok: true, json: async () => ({detector_status: 'unavailable', detector_alert: null, detections: [], latency_ms: 0.5, advisory: 'An adversarial alert does not prove malware.'})};
      }
      return {ok: false, status: 404};
    };
    URL.createObjectURL = () => 'blob:mock-pdf';
    URL.revokeObjectURL = () => {};

    const resolved = require.resolve('../../dashboard/web/prediction.js');
    delete require.cache[resolved];
    require('../../dashboard/web/prediction.js');

    await get('history-export-pdf').onclick();
    assert.equal(seen.at(-1).url, '/report?format=pdf');
    assert.equal(clickedDownload, 'prediction_report.pdf');

    await get('history-load').onclick();
    assert.equal(seen.at(-1).url, '/history?limit=1');
    assert.equal(get('history-next').disabled, false);
    assert.equal(get('history-prev').disabled, true);

    await get('history-next').onclick();
    assert.equal(seen.at(-1).url, '/history?limit=1&offset=1');
    assert.equal(get('history-prev').disabled, false);

    await get('detect-submit').onclick();
    assert.equal(seen.at(-1).url, '/detect');
    assert.ok(get('detect-summary').innerHTML.includes('unavailable (null)'));
  } finally {
    globalThis.document = origDoc;
    globalThis.window = origWin;
    globalThis.fetch = origFetch;
    URL.createObjectURL = origCreateObj;
    URL.revokeObjectURL = origRevokeObj;
  }
});

test('Sprint 13 defenses.js renders real CPU latency benchmark table and escapes HTML', () => {
  const latency = JSON.parse(fs.readFileSync('docs/results/sprint13_inference_latency.json', 'utf8'));
  const html = defenses.renderLatencyReport(latency);
  assert.ok(html.includes('Measured CPU inference latency and TorchScript export'));
  assert.ok(html.includes('cpu_candidate_v1'));
  assert.ok(html.includes('hardened_v1'));
  assert.ok(html.includes('Skipped (onnx not installed)'));
  assert.ok(html.includes('Passed'));
  assert.ok(!/\bstyle="/.test(html), 'latency view must not emit inline style attributes');

  const escaped = defenses.renderLatencyReport({
    ...latency,
    m1_status: '<script>bad</script>',
    models: {bad_model: {status: 'unavailable', reason: '<b>missing</b>'}},
  });
  assert.ok(escaped.includes('&lt;script&gt;bad&lt;/script&gt;'));
  assert.ok(escaped.includes('&lt;b&gt;missing&lt;/b&gt;'));
});

test('viz-engine.js pure SVG builders, XSS escaping, and zero inline styles', () => {
  assert.equal(viz.project3D, undefined);
  assert.equal(viz.createAnimationController, undefined);

  const pareto = viz.buildParetoScatterSvg({
    points: [
      {id: 'a', label: 'A<xss>', shortLabel: 'A', x: 0.9, y: 0.6, shape: 'circle', colorClass: 'viz-fill-c0'},
      {id: 'b', label: 'B', shortLabel: 'B', x: 0.8, y: 0.7, shape: 'diamond', colorClass: 'viz-fill-c1'},
    ],
    xLabel: 'Clean',
    yLabel: 'Robust',
    refLines: [{axis: 'y', value: 0.91, label: 'M4 91%'}],
    paretoIds: ['a', 'b'],
    ariaLabel: 'Pareto test',
    formatX: v => `${(v * 100).toFixed(0)}%`,
    formatY: v => `${(v * 100).toFixed(0)}%`,
  });
  assert.ok(pareto.includes('A&lt;xss&gt;'));
  assert.ok(!pareto.includes('<xss>'));
  assert.ok(pareto.includes('M4 91%'));
  assert.ok(pareto.includes('viz-pareto-line'));
  assert.ok(!/\bstyle="/.test(pareto));

  const dumbbell = viz.buildDumbbellSvg({
    rows: [{label: 'distilled_only', startVal: 0.1406, endVal: 0.0430}],
    xMin: 0,
    xMax: 1,
    startLabel: 'Replay',
    endLabel: 'Adaptive',
    formatVal: v => `${(v * 100).toFixed(1)}%`,
  });
  assert.ok(dumbbell.includes('distilled_only'));
  assert.ok(dumbbell.includes('-9.76 pp'));
  assert.ok(!/\bstyle="/.test(dumbbell));

  const hbar = viz.buildHorizontalBarSvg({
    items: [
      {label: 'policy_pgd', value: 0.515, pattern: 'hatch-1', valueLabel: '0.515'},
      {label: 'dense_pgd', value: 1.0, valueLabel: '1.000'},
    ],
    maxVal: 1,
    refLine: {value: 0.5, label: 'Chance', muted: true},
    uid: 'test-det',
  });
  assert.ok(hbar.includes('url(#test-det-hatch-1)'));
  assert.ok(hbar.includes('Chance'));
  assert.ok(!/\bstyle="/.test(hbar));

  const timeline = viz.buildTimelineSvg({
    labels: ['2018-01', '2018-06', '2018-11'],
    series: [{name: 'Benign', values: [10, 20, 30]}],
    splitMarkers: [{label: '2018-11', title: 'Test'}],
    formatY: v => String(Math.round(v)),
  });
  assert.ok(timeline.includes('viz-series'));
  assert.ok(timeline.includes('Test'));
  assert.ok(!/\bstyle="/.test(timeline));

  const ruler = viz.buildScoreShiftSvg({before: 0.5021, after: 0.4996, threshold: 0.5, truthLabel: 'Malicious'});
  assert.ok(ruler.includes('Threshold crossed'));
  assert.ok(ruler.includes('50.21%'));
  assert.ok(ruler.includes('49.96%'));
  assert.ok(!/\bstyle="/.test(ruler));
});

test('upgraded UI: transfer flow, static defense inspector, and Arabic status', () => {
  const prevViz = globalThis.window?.ARSM_VIZ;
  globalThis.window = {...(globalThis.window || {}), ARSM_VIZ: viz};
  try {
    assert.equal(attacks.renderEpsScrubber, undefined);

    const transferRef = JSON.parse(fs.readFileSync('docs/results/transfer_reference.json', 'utf8'));
    const tHtml = transfer.renderReport(transferRef);
    assert.ok(tHtml.includes('KNOWLEDGE BOUNDARY'));
    assert.ok(tHtml.includes('0/119'));
    assert.ok(!/\bstyle="/.test(tHtml));

    const d12 = JSON.parse(fs.readFileSync('docs/results/defense_sprint12_comparison_v1.json', 'utf8'));
    const d12Html = defenses.renderDefenseReport(d12, {ablationMode: 'adaptive'});
    assert.ok(d12Html.includes('id="defense-sim-config"'));
    assert.ok(!d12Html.includes('id="defense-sim-play"'));
    assert.ok(d12Html.includes('Pareto trade-off explorer'));
    assert.ok(d12Html.includes('Gradient-masking &amp; adaptive gap'));
    assert.ok(d12Html.includes('Detector sensitivity gap'));
    assert.ok(!d12Html.includes('<img'));
    assert.ok(!/\bstyle="/.test(d12Html));

    const arStatus = locale.translate(
      'Exploratory, feature-space only · Transfer recorded · Frozen benchmark not yet accepted · Defense evaluations recorded',
      'ar'
    );
    assert.ok(arStatus.includes('تقييمات الدفاعات مسجّلة'));
    assert.ok(arStatus.includes('transfer: مسجّل'));
  } finally {
    if (prevViz === undefined) delete globalThis.window.ARSM_VIZ;
    else globalThis.window.ARSM_VIZ = prevViz;
  }
});

test('Sprint 12 KPIs map undefended_baseline vs full_stacked_nodae (no swap) and style FPR regressions negative', () => {
  const d12 = JSON.parse(fs.readFileSync('docs/results/defense_sprint12_comparison_v1.json', 'utf8'));
  const html = defenses.renderDefenseReport(d12, {ablationMode: 'adaptive'});
  assert.ok(html.includes('Baseline clean acc (n=256)'));
  assert.ok(html.includes('91.41%'));
  assert.ok(html.includes('Stacked no-DAE clean acc (n=256)'));
  assert.ok(html.includes('80.86%'));
  assert.ok(html.includes('defense-delta-neg" dir="ltr">-10.55 pp'));
  assert.ok(html.includes('defense-delta-neg" dir="ltr">+10.87 pp'));
  assert.ok(!html.includes('>+9.77 pp'));
  assert.ok(!html.includes('>-10.87 pp'));
});

test('app.js learningCurveSvg uses viz.css classes instead of attacks.css-only classes', () => {
  const svg = appJs.learningCurveSvg([
    {epoch: 1, train_loss: 0.52, val_loss: 0.48},
    {epoch: 2, train_loss: 0.31, val_loss: 0.33},
  ]);
  assert.ok(svg.includes('class="viz-svg"'));
  assert.ok(svg.includes('class="viz-gridline"'));
  assert.ok(svg.includes('class="viz-series viz-c0"'));
  assert.ok(svg.includes('class="viz-series viz-c1"'));
  assert.ok(!svg.includes('class="series '));
  assert.ok(!svg.includes('class="gridline"'));
  assert.ok(!svg.includes('attack-chart'));
  assert.ok(!/\bstyle="/.test(svg));
  assert.equal(appJs.learningCurveSvg([]), '');
  assert.ok(appJs.chartMarkup().includes('id="performance"'));
  assert.ok(appJs.panel('Title', '<p>Body</p>', 'TAG').includes('TAG'));
  assert.ok(appJs.stat('Metric', '91.4%', 'note', true).includes('class="accent"'));
});
