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

test('common helpers escape HTML and neutralize CSV formulas', () => {
  assert.equal(common.esc('<script>"\'&'), '&lt;script&gt;&quot;&#39;&amp;');
  assert.equal(common.pct(0.84744), '84.74%');
  assert.equal(common.pct(null), 'Unavailable');
  assert.equal(common.csvCell('=SUM(A1)'), `"'=SUM(A1)"`);
  assert.equal(common.csvCell('+cmd'), `"'+cmd"`);
  assert.equal(common.csvCell('@DDE'), `"'@DDE"`);
  assert.equal(common.csvCell('normal'), '"normal"');
  assert.match(common.formatCsv([['a', '=b']]), /^"a","'=b"\r\n$/);
});

test('markdown renderer builds safe DOM and blocks untrusted links/HTML', () => {
  const doc = fakeDocument();
  const sample = [
    '# Title',
    '',
    'Paragraph with **bold**, *italic*, `code`, <script>alert(1)</script>, [good](https://github.com/MatsoDev/Adversarial-Resilient), and [bad](javascript:alert(1)).',
    '',
    '| Col A | Col B |',
    '| --- | --- |',
    '| 1 | 2 |',
    '',
    '- item one',
    '- item two',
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
  assert.equal(collectTags(fragment, 'table').length, 1);
  assert.equal(collectTags(fragment, 'ul').length, 1);
  assert.equal(collectTags(fragment, 'pre').length, 1);
  assert.equal(markdown.safeUrl('http://github.com/org/repo'), null);
  assert.equal(markdown.safeUrl('https://evil.example/path'), null);
});

test('locale CLDR Arabic plurals and Western-numeral time formatting', () => {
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
  const arTime = locale.formatTime(new Date('2026-12-25T14:30:05Z'), 'ar');
  assert.match(arTime, /[0-9]/);
  assert.ok(!/[٠-٩]/.test(arTime), 'expected Western numerals');
});

test('attacks defense delta renders only when defense data exists', () => {
  const report = JSON.parse(fs.readFileSync('docs/results/attack_reference.json', 'utf8'));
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
      }],
    },
  };
  const html = attacks.renderDefenseComparison(withDefense);
  assert.match(html, /Before, attacked, and defended comparison/);
  assert.match(html, /\+9\.00 pp/);
  assert.match(html, /15\.00% → 6\.00%/);
});

test('journey phaseOneSnapshot honors explicit phase_id tag and transfer escapes', () => {
  const tagged = {phase_id: 'phase1', compatibility_id: 'x', generated_at: 'y'};
  assert.equal(journey.phaseOneSnapshot([tagged]), tagged);
  assert.equal(transfer.ratio(null), 'Pending / unavailable');
});
