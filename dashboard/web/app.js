'use strict';
const shared = (typeof window !== 'undefined' && window.ARSM_COMMON) ||
  (typeof require === 'function' ? require('./common.js') : null);
const $ = selector => (typeof document !== 'undefined' ? document.querySelector(selector) : null);
const escape = shared.esc;
const num = value => shared.number(value, 3);
const pct = shared.pct;
const names = {logistic_regression:'Logistic Regression',random_forest:'Random Forest',linear_svm:'Linear SVM',mlp:'Neural Network · MLP'};
const VALID_PAGES = new Set(['overview', 'models', 'datasets', 'methodology', 'demo']);
let page = 'overview', generation = 0, runs = [], ember = null, chosenBatch = '', selectedModel = '', selectedDataset = 'ember2018', selectedDoc = 'feasibility', cicidsScale = 'linear', cache = null;
const datasetCache = new Map();
const getViz = () => (typeof window !== 'undefined' && window.ARSM_VIZ) || null;
function wireVizPanels(root) {
  const viz = getViz();
  if (!root || !viz?.wireDetailReadout) return;
  root.querySelectorAll?.('[data-viz-scope]').forEach(scope => viz.wireDetailReadout(scope));
}
const titles = {
  overview:['Models and data','Historical validation results, dataset records and research methods.'],
  models:['Model validation','Compare recorded performance on the same validation data.'],
  datasets:['Dataset records','Dataset composition, preparation and provenance.'],
  methodology:['Research methodology','Threat assumptions, feature constraints and research limitations.'],
  demo:['MNIST tooling demonstration','MNIST demonstrates the attack tooling; it is separate from malware results.']
};
const crumbNames = {overview:'Overview',models:'Model performance',datasets:'Datasets',methodology:'Methodology',demo:'Tooling demo'};
const emptyState = shared.emptyState;
const setBusy = shared.setBusy;

async function api(path) {
  return shared.fetchJson(`/v1/${path}`);
}

function stat(label, value, note, accent = false) {
  return `<article class="stat"><div class="stat-label">${escape(label)}</div><strong class="${accent ? 'accent' : ''}">${escape(value)}</strong><small>${escape(note)}</small></article>`;
}
function panel(title, body, tag = '') {
  return `<section class="panel"><div class="panel-title"><h2>${escape(title)}</h2>${tag ? `<span class="tag">${escape(tag)}</span>` : ''}</div>${body}</section>`;
}
function currentRuns() {
  const batch = chosenBatch || runs[0]?.batch_id;
  return runs.filter(run => run.batch_id === batch);
}
function table(list) {
  if (!list.length) {
    return emptyState('No completed baseline runs. Process EMBER and run the training command, then refresh.');
  }
  const best = Math.max(...list.map(run => run.metrics.accuracy));
  return `<p class="scroll-hint">Scroll the table horizontally to view all columns.</p><div class="table-wrap" tabindex="0" role="region" aria-label="Historical model validation metrics"><table><caption>Historical model validation metrics</caption><thead><tr><th scope="col">MODEL</th><th scope="col">ACCURACY</th><th scope="col">PRECISION</th><th scope="col">RECALL</th><th scope="col">F1 SCORE</th><th scope="col">ROC-AUC</th><th scope="col">FALSE POSITIVES</th></tr></thead><tbody>${list.map((run, index) => `<tr><td><div class="model-name"><span class="model-icon">0${index + 1}</span>${escape(names[run.model] || run.model)}${run.metrics.accuracy === best ? '<span class="best">BEST ACCURACY</span>' : ''}</div></td>${['accuracy','precision','recall','f1','roc_auc','false_positive_rate'].map(key => `<td>${pct(run.metrics[key])}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}

function compareChart(list) {
  const canvas = $('#performance');
  if (!canvas || !canvas.getContext) return;
  const bounds = canvas.getBoundingClientRect();
  if (!bounds.width || !bounds.height) return;
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.round(bounds.width * dpr);
  canvas.height = Math.round(bounds.height * dpr);
  const context = canvas.getContext('2d');
  context.setTransform(dpr, 0, 0, dpr, 0, 0);
  const width = bounds.width, height = bounds.height, pad = 50, bottom = height - 40, top = 16;
  const style = getComputedStyle(document.documentElement);
  const color = key => style.getPropertyValue(key).trim();
  const sans = style.getPropertyValue(document.documentElement.lang === 'ar' ? '--font-arabic-sans' : '--font-sans').trim() || 'sans-serif';
  context.font = `12px ${sans}`;
  context.textAlign = 'right';
  context.lineWidth = 1;
  for (let step = 0; step <= 4; step += 1) {
    const y = bottom - (bottom - top) * step / 4;
    context.strokeStyle = color('--border-subtle');
    context.beginPath();
    context.moveTo(pad, y);
    context.lineTo(width - 8, y);
    context.stroke();
    context.fillStyle = color('--text-secondary');
    context.fillText(`${step * 25}%`, pad - 8, y + 4);
  }
  const step = (width - pad - 10) / Math.max(list.length, 1);
  const barWidth = Math.min(25, step / 5);
  const barGroups = [];
  list.forEach((run, index) => {
    const center = pad + step * (index + .5);
    barGroups.push({
      run,
      x0: pad + step * index,
      x1: pad + step * (index + 1),
    });
    ['accuracy','f1','roc_auc'].forEach((key, series) => {
      const value = run.metrics[key];
      if (value == null) return;
      const barHeight = Math.max(0, value * (bottom - top));
      const x = center + (series - 1.5) * barWidth;
      const y = bottom - barHeight;
      context.fillStyle = color(`--chart-${series + 1}`);
      context.fillRect(x, y, barWidth - 3, barHeight);
      if (series) {
        context.save();
        context.beginPath();
        context.rect(x, y, barWidth - 3, barHeight);
        context.clip();
        context.strokeStyle = color('--chart-mark');
        context.lineWidth = 1.5;
        for (let offset = -barHeight; offset < barWidth + barHeight; offset += series === 1 ? 7 : 4) {
          context.beginPath();
          if (series === 1) {
            context.moveTo(x + offset, bottom);
            context.lineTo(x + offset + barHeight, y);
          } else {
            context.moveTo(x + offset, y);
            context.lineTo(x + offset, bottom);
          }
          context.stroke();
        }
        context.restore();
      }
    });
    context.fillStyle = color('--text-secondary');
    context.textAlign = 'center';
    const label = ({logistic_regression:'Logistic',random_forest:'Forest',linear_svm:'SVM',mlp:'MLP'})[run.model] || run.model;
    context.fillText(window.ARSM?.translate(label) || label, center, height - 10);
  });
  const gateY = bottom - (bottom - top) * 0.93;
  context.save();
  context.strokeStyle = color('--link');
  context.lineWidth = 1.5;
  context.setLineDash([6, 4]);
  context.beginPath();
  context.moveTo(pad, gateY);
  context.lineTo(width - 8, gateY);
  context.stroke();
  context.setLineDash([]);
  context.fillStyle = color('--link');
  context.font = `bold 11px ${sans}`;
  context.textAlign = document.documentElement.lang === 'ar' ? 'left' : 'right';
  const gateText = window.ARSM?.translate?.('93% M1 gate') || '93% M1 gate';
  context.fillText(gateText, document.documentElement.lang === 'ar' ? pad + 6 : width - 10, gateY - 5);
  context.restore();
  const detail = $('#performance-detail');
  if (detail) {
    const defaultHint = 'Hover or tap a model group to inspect exact accuracy, F1 and ROC-AUC.';
    const showGroup = event => {
      const rect = canvas.getBoundingClientRect();
      const pointerX = event.clientX - rect.left;
      const match = barGroups.find(group => pointerX >= group.x0 && pointerX <= group.x1);
      if (!match) {
        detail.textContent = defaultHint;
        return;
      }
      const m = match.run.metrics;
      const title = names[match.run.model] || match.run.model;
      detail.textContent = `${title} · Accuracy: ${pct(m.accuracy)} · F1: ${pct(m.f1)} · ROC-AUC: ${pct(m.roc_auc)}`;
    };
    canvas.onpointermove = showGroup;
    canvas.onclick = showGroup;
    canvas.onpointerleave = () => { detail.textContent = defaultHint; };
  }
}

function chartMarkup() {
  return '<p>Historical validation accuracy, F1 and ROC-AUC are shown for each model. Exact values appear in the model table.</p><p class="scroll-hint">Scroll the chart horizontally to view all models.</p><div class="chart-scroll" tabindex="0" role="region" aria-label="Scrollable model comparison chart"><div class="chart-wrap"><canvas id="performance" role="img" aria-label="Grouped comparison of accuracy, F1 and AUC; exact values in the model table."></canvas></div></div><p class="chart-readout" id="performance-detail" role="status">Hover or tap a model group to inspect exact accuracy, F1 and ROC-AUC.</p><div class="legend"><span><i class="solid"></i>Accuracy</span><span><i class="hatched"></i>F1 score</span><span><i class="dotted"></i>ROC-AUC</span></div>';
}

function learningCurveSvg(history) {
  if (!Array.isArray(history) || !history.length) return '';
  const points = history.filter(item => item.train_loss != null || item.val_loss != null);
  if (!points.length) return '';
  const losses = points.flatMap(item => [item.train_loss, item.val_loss]).filter(v => typeof v === 'number' && Number.isFinite(v));
  if (!losses.length) return '';
  const minLoss = Math.min(...losses);
  const maxLoss = Math.max(...losses);
  const span = Math.max(maxLoss - minLoss, 1e-6);
  const padLo = Math.max(0, minLoss - span * 0.1);
  const padHi = maxLoss + span * 0.1;
  const ySpan = Math.max(padHi - padLo, 1e-6);
  const maxEpoch = Math.max(...points.map(item => Number(item.epoch) || 0), 1);
  const minEpoch = Math.min(...points.map(item => Number(item.epoch) || 0), 0);
  const xSpan = Math.max(maxEpoch - minEpoch, 1);
  const x = epoch => 65 + 660 * ((epoch - minEpoch) / xSpan);
  const y = loss => 210 - 170 * ((loss - padLo) / ySpan);
  let body = '';
  for (let i = 0; i <= 4; i++) {
    const tv = padLo + (ySpan * i) / 4;
    body += `<line class="viz-gridline" x1="65" x2="725" y1="${y(tv)}" y2="${y(tv)}"/><text class="viz-tick" x="8" y="${y(tv) + 4}">${tv.toFixed(3)}</text>`;
  }
  const trainPts = points.filter(p => typeof p.train_loss === 'number').map(p => `${x(Number(p.epoch))},${y(p.train_loss)}`).join(' ');
  const valPts = points.filter(p => typeof p.val_loss === 'number').map(p => `${x(Number(p.epoch))},${y(p.val_loss)}`).join(' ');
  if (trainPts) body += `<polyline class="viz-series viz-c0" points="${trainPts}"/>`;
  if (valPts) body += `<polyline class="viz-series viz-c1" points="${valPts}"/>`;
  points.forEach(p => {
    const px = x(Number(p.epoch));
    if (typeof p.train_loss === 'number' && Number.isFinite(p.train_loss)) {
      const detail = `Epoch ${p.epoch} · Train loss: ${p.train_loss.toFixed(4)}`;
      body += `<g class="viz-mark" tabindex="0" role="button" data-detail="${escape(detail)}" aria-label="${escape(detail)}"><title>${escape(detail)}</title><circle class="viz-mark-shape viz-fill-c0" cx="${px}" cy="${y(p.train_loss)}" r="3.8"/></g>`;
    }
    if (typeof p.val_loss === 'number' && Number.isFinite(p.val_loss)) {
      const detail = `Epoch ${p.epoch} · Validation loss: ${p.val_loss.toFixed(4)}`;
      body += `<g class="viz-mark" tabindex="0" role="button" data-detail="${escape(detail)}" aria-label="${escape(detail)}"><title>${escape(detail)}</title><circle class="viz-mark-shape viz-fill-c1" cx="${px}" cy="${y(p.val_loss)}" r="3.8"/></g>`;
    }
    body += `<text class="viz-tick" x="${px}" y="232" text-anchor="middle">${escape(p.epoch)}</text>`;
  });
  body += '<text class="viz-label" x="395" y="256" text-anchor="middle">Epoch</text>';
  const tableRows = points.map(p => `<tr><td>${escape(p.epoch)}</td><td>${p.train_loss != null ? Number(p.train_loss).toFixed(4) : '—'}</td><td>${p.val_loss != null ? Number(p.val_loss).toFixed(4) : '—'}</td></tr>`).join('');
  return `<div data-viz-scope><div class="viz-svg-scroll" tabindex="0" role="region" aria-label="MLP learning curve"><svg class="viz-svg" viewBox="0 0 760 270" role="group" aria-label="Training and validation loss by epoch">${body}</svg></div><p class="viz-legend"><span class="viz-legend-item"><span class="viz-swatch is-c0" aria-hidden="true"></span>Solid line: training loss</span><span class="viz-legend-item"><span class="viz-swatch is-c1" aria-hidden="true"></span>Dashed line: validation loss</span></p><p class="point-detail" data-viz-detail role="status" aria-live="polite">Focus or hover an epoch marker to inspect exact training and validation loss.</p><details><summary>Epoch loss table</summary><div class="table-wrap" tabindex="0" role="region" aria-label="Epoch loss table"><table><caption>MLP training and validation loss</caption><thead><tr><th scope="col">EPOCH</th><th scope="col">TRAIN LOSS</th><th scope="col">VAL LOSS</th></tr></thead><tbody>${tableRows}</tbody></table></div></details></div>`;
}

function overview() {
  const list = currentRuns();
  const best = list.length ? list.reduce((bestRun, run) => run.metrics.accuracy > bestRun.metrics.accuracy ? run : bestRun) : null;
  const subset = list.some(run => run.subset);
  const stats = `<div class="stats">${stat('SOURCE SAMPLES', ember ? num(ember.eda.source.rows) : 'Unavailable', 'EMBER2018 · feature version 2')}${stat('BASELINE MODELS', num(list.length), subset ? 'Measured development runs · Subset training' : 'Measured development runs')}${stat('BEST VALIDATION ACCURACY', best ? pct(best.metrics.accuracy) : 'Pending', best ? names[best.model] : 'No completed results', true)}${stat('VALIDATION SAMPLES', list[0] ? num(list[0].val_rows) : 'Pending', 'Held-out test remains untouched')}</div>`;
  return '<p class="evidence-status">Historical validation</p>' + stats + `<div class="grid">${panel('Baseline performance', list.length ? chartMarkup() : '<p>No completed runs available.</p>', 'VALIDATION ONLY')}${panel('Dataset splits', `<div class="split-row"><div>Training split<small>Available labeled records</small></div><strong>${ember ? num(ember.manifest.splits.train.rows) : '—'}</strong></div><div class="split-row"><div>Validation split<small>Time-based split</small></div><strong>${ember ? num(ember.manifest.splits.val.rows) : '—'}</strong></div><div class="split-row"><div>Official test split<small>Reserved for gated evaluation</small></div><strong>${ember ? num(ember.manifest.splits.test.rows) : '—'}</strong></div><div class="callout">${list[0] ? `${num(list[0].train_rows)} training rows used in this comparison.` : 'No comparison run selected.'} Results are developmental.</div>` , 'EMBER2018')}</div>` + panel('Model comparison', table(list), 'LIVE ARTIFACTS') + panel('Research boundaries', '<p>Historical development baseline comparison; uncalibrated scores do not describe later tuned candidates. Open Attack comparison for Phase 1 attack sweeps. Executable scanning and production deployment remain out of scope.</p>');
}

function modelPage() {
  const list = currentRuns();
  const batches = [...new Set(runs.map(run => run.batch_id))];
  let html = `<div class="tabs"><label for="batch">Experiment batch</label><select id="batch">${batches.map(batch => `<option value="${escape(batch)}" ${batch === list[0]?.batch_id ? 'selected' : ''}>${escape(batch)}</option>`).join('')}</select><span class="kicker">Same dataset · same rows · same split</span></div>` + panel('Validation metrics by model', table(list));
  if (!list.length) return html;
  const run = list.find(item => item.model === selectedModel) || list[0];
  selectedModel = run.model;
  html += `<div class="grid">${panel('Performance comparison', chartMarkup(), 'INDIVIDUAL METRICS')}${panel('Run details', `<div class="split-row"><span>Training rows</span><strong>${num(run.train_rows)}</strong></div><div class="split-row"><span>Validation rows</span><strong>${num(run.val_rows)}</strong></div><div class="split-row"><span>Seed</span><strong>${escape(run.config.seed)}</strong></div><div class="callout">${run.subset ? 'Training subset' : 'Full training split'} · validation only · ${run.test_evaluated ? 'test evaluated' : 'test not evaluated'}</div>`)}</div>`;
  html += `<div class="tabs"><label for="model">Inspect model</label><select id="model">${list.map(item => `<option value="${escape(item.model)}" ${item.model === run.model ? 'selected' : ''}>${escape(names[item.model] || item.model)}</option>`).join('')}</select></div>`;
  const matrix = run.metrics.confusion_matrix;
  const benignTotal = (Number(matrix[0][0]) || 0) + (Number(matrix[0][1]) || 0);
  const malTotal = (Number(matrix[1][0]) || 0) + (Number(matrix[1][1]) || 0);
  const rateText = (label, count, denom) => denom > 0 ? `${label}: ${pct(count / denom)}` : `${label}: —`;
  html += `<div class="grid">${panel('Confusion matrix', `<p class="kicker">Actual class → predicted class · exact counts and row-normalized rates</p><div class="matrix"><div class="good"><strong>${num(matrix[0][0])}</strong><small>Benign → benign · ${escape(rateText('TNR', matrix[0][0], benignTotal))}</small></div><div class="bad"><strong>${num(matrix[0][1])}</strong><small>Benign → malicious (false alarm) · ${escape(rateText('FPR', matrix[0][1], benignTotal))}</small></div><div class="bad"><strong>${num(matrix[1][0])}</strong><small>Malicious → benign (missed) · ${escape(rateText('FNR', matrix[1][0], malTotal))}</small></div><div class="good"><strong>${num(matrix[1][1])}</strong><small>Malicious → malicious · ${escape(rateText('TPR', matrix[1][1], malTotal))}</small></div></div>`)}${panel('Interpretation', `<p>${escape(names[run.model])} · ${pct(run.metrics.accuracy)} accuracy.</p><p>Scores are model estimates, not guarantees that a file is safe. A decision margin is used for Linear SVM.</p>${run.convergence_warnings.map(warning => `<p class="warn">${escape(warning)}</p>`).join('')}<details><summary>Reproducibility & training history</summary><pre>${escape(JSON.stringify(run, null, 2))}</pre></details>`)}</div>`;
  const curveSvg = learningCurveSvg(run.history);
  if (curveSvg) html += panel('Learning curve', curveSvg, 'TRAINING HISTORY');
  return html;
}

function formatBytes(bytes) {
  if (typeof bytes !== 'number' || !Number.isFinite(bytes) || bytes < 0) return '—';
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} GB`;
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${bytes} B`;
}
function hashSpan(value) {
  if (value == null || value === '') return '<span class="cell-pending">—</span>';
  const text = String(value);
  const label = text.length > 16 ? `${text.slice(0, 12)}…` : text;
  return `<span class="hash-cell" title="${escape(text)}" dir="ltr">${escape(label)}</span>`;
}
function renderManifestDetails(manifest) {
  if (!manifest || typeof manifest !== 'object') {
    return '<p class="cell-pending">Manifest unavailable.</p>';
  }
  const prep = manifest.preprocessing || {};
  const dups = manifest.duplicates || manifest.cleaning?.duplicate_rows || {};
  const splitStrat = manifest.split_strategy || {};
  const splits = manifest.splits || {};

  const cards = [];
  cards.push(`<div class="meta-card"><h3>Snapshot identity</h3><p>${escape(manifest.dataset_version || manifest.dataset || '—')}</p><p class="meta">Seed: ${escape(manifest.seed ?? '—')}</p></div>`);

  const dupParts = [];
  if (dups.cross_split_sha256 != null) dupParts.push(`cross-split: ${num(dups.cross_split_sha256)}`);
  if (dups.duplicate_sha256_groups_in_supervised_train != null) dupParts.push(`train groups: ${num(dups.duplicate_sha256_groups_in_supervised_train)}`);
  if (dups.duplicate_sha256_rows_in_supervised_train != null) dupParts.push(`train rows: ${num(dups.duplicate_sha256_rows_in_supervised_train)}`);
  if (dups.total_dropped != null) dupParts.push(`total dropped: ${num(dups.total_dropped)}`);
  if (dups.cross_file != null) dupParts.push(`cross-file: ${num(dups.cross_file)}`);
  if (dups.within_file != null) dupParts.push(`within-file: ${num(dups.within_file)}`);
  cards.push(`<div class="meta-card"><h3>Duplicate checks</h3><p>${dupParts.length ? escape(dupParts.join(' · ')) : 'Not recorded'}</p></div>`);

  const dateRanges = ['train', 'val', 'test']
    .map(key => {
      const split = splits[key];
      if (!split || (split.min_appeared == null && split.max_appeared == null)) return null;
      return `${escape(key)}: ${escape(split.min_appeared || '?')}–${escape(split.max_appeared || '?')}`;
    })
    .filter(Boolean);
  const strategyLabel = splitStrat.strategy || splitStrat.type || 'Not recorded';
  cards.push(`<div class="meta-card"><h3>Split strategy</h3><p>${escape(strategyLabel)}</p>${dateRanges.length ? `<p class="meta" dir="ltr">${dateRanges.join(' · ')}</p>` : ''}</div>`);

  const prepParts = [];
  if (prep.scaler_fit_split) prepParts.push(`scaler fit: ${prep.scaler_fit_split}`);
  if (prep.histogram_normalization) prepParts.push(`histogram norm: ${prep.histogram_normalization}`);
  if (prep.byteentropy_normalization) prepParts.push(`byte-entropy norm: ${prep.byteentropy_normalization}`);
  if (prep.scaler) prepParts.push(`scaler: ${prep.scaler}`);
  if (prep.vectorizer) prepParts.push(`vectorizer: ${prep.vectorizer}`);
  cards.push(`<div class="meta-card"><h3>Preprocessing</h3><p>${prepParts.length ? escape(prepParts.join(' · ')) : 'Not recorded'}</p></div>`);

  let sections = `<div class="meta-grid">${cards.join('')}</div>`;

  const groups = prep.feature_groups && typeof prep.feature_groups === 'object' ? Object.entries(prep.feature_groups) : [];
  if (groups.length) {
    const groupRows = groups
      .sort((a, b) => (a[1]?.start ?? 0) - (b[1]?.start ?? 0))
      .map(([groupName, info]) => {
        const range = info?.start != null && info?.stop != null ? `${info.start}–${info.stop}` : '—';
        return `<tr><td>${escape(groupName)}</td><td dir="ltr">${escape(range)}</td><td>${escape(info?.dim ?? '—')}</td></tr>`;
      })
      .join('');
    sections += `<div class="table-wrap" tabindex="0" role="region" aria-label="Feature groups"><table><caption>Feature groups</caption><thead><tr><th scope="col">Group</th><th scope="col">Range</th><th scope="col">Dimensions</th></tr></thead><tbody>${groupRows}</tbody></table></div>`;
  }

  const sourceFiles = Array.isArray(manifest.source?.files) ? manifest.source.files : [];
  if (sourceFiles.length) {
    const fileRows = sourceFiles
      .map(file => `<tr><td dir="ltr">${escape(file?.name || '—')}</td><td>${escape(file?.partition || '—')}</td><td>${file?.rows != null ? num(file.rows) : '—'}</td><td>${escape(formatBytes(file?.size_bytes))}</td></tr>`)
      .join('');
    sections += `<div class="table-wrap" tabindex="0" role="region" aria-label="Source files"><table><caption>Source files</caption><thead><tr><th scope="col">File</th><th scope="col">Partition</th><th scope="col">Rows</th><th scope="col">Size</th></tr></thead><tbody>${fileRows}</tbody></table></div>`;
  }

  const artifacts = manifest.artifacts && typeof manifest.artifacts === 'object' ? Object.entries(manifest.artifacts) : [];
  if (artifacts.length) {
    const artifactRows = artifacts
      .map(([key, info]) => {
        const shapeDtype = [
          Array.isArray(info?.shape) ? `[${info.shape.join('×')}]` : null,
          info?.dtype || null,
        ].filter(Boolean).join(' ');
        return `<tr><td>${escape(key)}</td><td dir="ltr">${escape(info?.file || '—')}</td><td dir="ltr">${shapeDtype ? escape(shapeDtype) : '—'}</td><td>${escape(formatBytes(info?.size_bytes))}</td></tr>`;
      })
      .join('');
    sections += `<div class="table-wrap" tabindex="0" role="region" aria-label="Artifacts"><table><caption>Artifacts</caption><thead><tr><th scope="col">Artifact</th><th scope="col">File</th><th scope="col">Shape / dtype</th><th scope="col">Size</th></tr></thead><tbody>${artifactRows}</tbody></table></div>`;
  }

  return sections;
}

function buildEmberTimelinePanel(eda) {
  const viz = getViz();
  const byLabel = eda?.appeared_by_label;
  if (!viz?.buildTimelineSvg || !byLabel || typeof byLabel !== 'object') return '';
  const entries = Object.entries(byLabel).sort((a, b) => a[0].localeCompare(b[0]));
  if (!entries.length) return '';

  const pre2018 = {'0': 0, '1': 0, '-1': 0};
  const recent = [];
  for (const [month, counts] of entries) {
    if (month < '2018-01') {
      pre2018['0'] += Number(counts?.['0']) || 0;
      pre2018['1'] += Number(counts?.['1']) || 0;
      pre2018['-1'] += Number(counts?.['-1']) || 0;
    } else {
      recent.push([month, {
        '0': Number(counts?.['0']) || 0,
        '1': Number(counts?.['1']) || 0,
        '-1': Number(counts?.['-1']) || 0,
      }]);
    }
  }
  const buckets = [['<2018', pre2018], ...recent];
  const labels = buckets.map(([m]) => m);
  const splitIdx = labels.indexOf('2018-11');
  const splitMarkers = splitIdx >= 0 ? [{index: splitIdx, title: 'Test split (200k unopened)'}] : [];
  const svg = viz.buildTimelineSvg({
    labels,
    series: [
      {name: 'Benign (0)', values: buckets.map(([, c]) => c['0'])},
      {name: 'Malicious (1)', values: buckets.map(([, c]) => c['1'])},
      {name: 'Unlabeled (-1)', values: buckets.map(([, c]) => c['-1'])},
    ],
    splitMarkers,
    yMin: 0,
    yLabel: 'Samples',
    xLabel: 'Appearance month (pre-2018 aggregated)',
    formatY: v => v >= 1000 ? `${(v / 1000).toFixed(0)}k` : String(Math.round(v)),
    ariaLabel: 'EMBER2018 monthly temporal label timeline',
  });
  const fallbackRows = entries.map(([m, c]) => `<tr><td dir="ltr">${escape(m)}</td><td>${num(Number(c?.['0']) || 0)}</td><td>${num(Number(c?.['1']) || 0)}</td><td>${num(Number(c?.['-1']) || 0)}</td></tr>`).join('');
  return `<div class="viz-panel" data-viz-scope>
    <div class="viz-head">
      <div>
        <span class="viz-eyebrow">Temporal distribution</span>
        <h3>EMBER2018 monthly label timeline</h3>
      </div>
      <span class="evidence-status measured">Recorded EDA</span>
    </div>
    ${svg}
    <p class="point-detail" data-viz-detail role="status" aria-live="polite">Focus or hover a month marker to inspect Benign, Malicious, and Unlabeled counts. Official Nov–Dec 2018 test split (200k) remains unopened.</p>
    <details class="viz-fallback-details">
      <summary>Exact monthly counts table (${entries.length} months)</summary>
      <div class="table-wrap" tabindex="0" role="region" aria-label="EMBER monthly label counts">
        <table>
          <caption>All recorded EMBER2018 appearance months</caption>
          <thead><tr><th scope="col">Month</th><th scope="col">Benign (0)</th><th scope="col">Malicious (1)</th><th scope="col">Unlabeled (-1)</th></tr></thead>
          <tbody>${fallbackRows}</tbody>
        </table>
      </div>
    </details>
  </div>`;
}

function buildEmberGroupStatsPanel(eda) {
  const viz = getViz();
  const groupStats = eda?.feature_sample?.group_stats;
  if (!viz?.buildHorizontalBarSvg || !groupStats || typeof groupStats !== 'object') return '';
  const entries = Object.entries(groupStats)
    .map(([group, st]) => ({
      group,
      dim: Number(st?.dim) || 0,
      nonzero: Number(st?.nonzero_fraction),
      meanAbs: Number(st?.mean_abs),
    }))
    .filter(item => Number.isFinite(item.nonzero))
    .sort((a, b) => b.nonzero - a.nonzero);
  if (!entries.length) return '';

  const items = entries.map((item, idx) => ({
    label: `${item.group} (${item.dim}d)`,
    value: item.nonzero * 100,
    colorClass: `viz-fill-c${idx % 5}`,
    valueLabel: `${(item.nonzero * 100).toFixed(1)}% · ${item.dim}d`,
    detail: `${item.group}: ${(item.nonzero * 100).toFixed(2)}% non-zero across ${item.dim} dimensions (mean |x| = ${Number.isFinite(item.meanAbs) ? num(item.meanAbs) : '—'})`,
  }));

  const rowsHtml = entries.map(item => `<tr><td dir="ltr">${escape(item.group)}</td><td>${num(item.dim)}</td><td dir="ltr">${pct(item.nonzero)}</td><td dir="ltr">${Number.isFinite(item.meanAbs) ? num(item.meanAbs) : '—'}</td></tr>`).join('');
  return `<div class="viz-panel" data-viz-scope>
    <div class="viz-head">
      <div>
        <span class="viz-eyebrow">Feature-group density</span>
        <h3>EMBER2018 9 feature-group sparsity and dimensions</h3>
      </div>
      <span class="evidence-status measured">Recorded EDA</span>
    </div>
    ${viz.buildHorizontalBarSvg({
      items,
      maxVal: 100,
      xLabel: 'Non-zero feature fraction (%)',
      formatVal: v => `${v.toFixed(0)}%`,
      ariaLabel: 'EMBER2018 9 feature-group sparsity and dimension chart',
      uid: 'ember-groups',
    })}
    <p class="point-detail" data-viz-detail role="status" aria-live="polite">Focus or hover a bar to inspect non-zero density, dimensionality, and mean absolute value.</p>
    <details class="viz-fallback-details">
      <summary>Exact feature-group table</summary>
      <div class="table-wrap" tabindex="0" role="region" aria-label="EMBER feature-group sparsity table">
        <table>
          <caption>Sampled EMBER2018 feature-group statistics</caption>
          <thead><tr><th scope="col">Group</th><th scope="col">Dimensions</th><th scope="col">Non-zero fraction</th><th scope="col">Mean |x|</th></tr></thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
    </details>
  </div>`;
}

function buildCicidsImbalancePanel(eda, scaleMode) {
  const viz = getViz();
  const classCounts = eda?.source?.class_counts;
  if (!viz?.buildHorizontalBarSvg || !classCounts || typeof classCounts !== 'object') return '';
  const isLog = scaleMode === 'log';
  const entries = Object.entries(classCounts)
    .map(([label, count]) => ({label, count: Number(count) || 0}))
    .sort((a, b) => b.count - a.count);
  if (!entries.length) return '';

  const items = entries.map(item => {
    const isRare = item.count < 100;
    const val = isLog ? Math.log10(Math.max(1, item.count)) : item.count;
    return {
      label: `${item.label}${isRare ? ' *' : ''}`,
      value: val,
      colorClass: isRare ? 'viz-fill-error' : item.label === 'BENIGN' ? 'viz-fill-c0' : 'viz-fill-c2',
      pattern: isRare ? 'hatch-1' : '',
      valueLabel: `${num(item.count)}${isRare ? ' (rare)' : ''}`,
      detail: `${item.label}: ${num(item.count)} rows${isRare ? ' — rare class (<100 rows)' : ''}`,
    };
  });

  const maxLog = Math.ceil(Math.max(...entries.map(e => Math.log10(Math.max(1, e.count))), 1));
  return `<div class="viz-panel" data-viz-scope>
    <div class="viz-head">
      <div>
        <span class="viz-eyebrow">Class imbalance · inactive secondary domain</span>
        <h3>CIC-IDS-2017 15-class row counts (${isLog ? 'Log₁₀ scale' : 'Linear scale'})</h3>
      </div>
      <span class="evidence-status pending">Inactive secondary domain</span>
    </div>
    <p class="kicker">CIC-IDS-2017 is inactive secondary domain. Starred hatched bars highlight rare classes with &lt;100 rows (Heartbleed, Web Attack - SQL Injection, Infiltration).</p>
    <div class="viz-toolbar" role="group" aria-label="CIC-IDS-2017 count scale">
      <button type="button" data-cicids-scale="linear" aria-pressed="${isLog ? 'false' : 'true'}">Linear scale</button>
      <button type="button" data-cicids-scale="log" aria-pressed="${isLog ? 'true' : 'false'}">Log₁₀ scale</button>
    </div>
    ${viz.buildHorizontalBarSvg({
      items,
      maxVal: isLog ? maxLog : undefined,
      xLabel: isLog ? 'log₁₀(row count)' : 'Row count',
      formatVal: v => isLog ? `10^${v.toFixed(1)}` : (v >= 1000000 ? `${(v / 1000000).toFixed(1)}M` : v >= 1000 ? `${(v / 1000).toFixed(0)}k` : String(Math.round(v))),
      ariaLabel: `CIC-IDS-2017 15-class imbalance chart (${isLog ? 'logarithmic' : 'linear'} scale)`,
      uid: `cicids-${isLog ? 'log' : 'lin'}`,
    })}
    <p class="point-detail" data-viz-detail role="status" aria-live="polite">Switch to Log₁₀ scale to compare rare classes (&lt;100 rows) against BENIGN (2.27M rows).</p>
  </div>`;
}

async function datasetsPage(name = 'ember2018', force = false) {
  selectedDataset = name;
  let data = !force ? datasetCache.get(name) : null;
  if (!data) {
    data = await api(`datasets/${name}`);
    datasetCache.set(name, data);
  }
  const manifest = data.manifest;
  const source = data.eda.source, counts = source.label_counts || source.class_counts || {};
  const interactiveCharts = name === 'ember2018'
    ? buildEmberTimelinePanel(data.eda) + buildEmberGroupStatsPanel(data.eda)
    : buildCicidsImbalancePanel(data.eda, cicidsScale);
  const figureSlot = name === 'cicids2017'
    ? `<div class="figure-grid">
        <figure class="figure-card is-wide" data-figure-id="data_cicids_class_counts" data-figure-alt="CIC-IDS-2017 class distribution"><div class="figure-slot loading">Loading figure…</div><figcaption>CIC-IDS-2017 class distribution (15 classes, sorted log scale)</figcaption></figure>
        <figure class="figure-card is-wide" data-figure-id="data_cicids_per_file" data-figure-alt="CIC-IDS-2017 records per capture file"><div class="figure-slot loading">Loading figure…</div><figcaption>CIC-IDS-2017 records per capture file</figcaption></figure>
        <figure class="figure-card" data-figure-id="data_cicids_hist_flow_duration" data-figure-alt="Flow duration by traffic class"><div class="figure-slot loading">Loading figure…</div><figcaption>Flow duration by traffic class</figcaption></figure>
        <figure class="figure-card" data-figure-id="data_cicids_hist_flow_bytes" data-figure-alt="Flow bytes per second by traffic class"><div class="figure-slot loading">Loading figure…</div><figcaption>Flow bytes per second by traffic class</figcaption></figure>
        <figure class="figure-card" data-figure-id="data_cicids_hist_flow_packets" data-figure-alt="Flow packets per second by traffic class"><div class="figure-slot loading">Loading figure…</div><figcaption>Flow packets per second by traffic class</figcaption></figure>
      </div>`
    : '';
  const domainNote = name === 'cicids2017'
    ? '<div class="callout">CIC-IDS-2017 is inactive secondary domain. Current adversarial evaluations target EMBER2018 only.</div>'
    : '';
  return `<div class="tabs"><label for="dataset">Dataset</label><select id="dataset"><option value="ember2018" ${name === 'ember2018' ? 'selected' : ''}>EMBER2018</option><option value="cicids2017" ${name === 'cicids2017' ? 'selected' : ''}>CIC-IDS-2017</option></select></div>${domainNote}<div class="stats">${stat('SOURCE RECORDS', num(source.rows), 'Recorded EDA report')}${stat('FEATURE DIMENSIONS', manifest.preprocessing?.feature_dim || manifest.cleaning?.feature_dim || 'Unavailable', 'Numeric feature representation')}${stat('PROCESSING SCOPE', manifest.subset ? 'Subset' : 'Full', 'Recorded manifest')}${stat('LOCAL VERIFICATION', 'Not checked', 'Use the preprocessing CLI')}</div><div class="grid">${panel('Source class composition', `<div class="table-wrap" tabindex="0" role="region" aria-label="Source class composition"><table><caption>Source class composition</caption><thead><tr><th scope="col">CLASS</th><th scope="col">RECORDS</th></tr></thead><tbody>${Object.entries(counts).map(([key, value]) => `<tr><td>${escape(name === 'ember2018' ? ({'-1':'Unlabeled','0':'Benign','1':'Malicious'}[key] || key) : key)}</td><td>${num(value)}</td></tr>`).join('')}</tbody></table></div>`)}${panel('Recorded data splits', Object.entries(manifest.splits || {}).filter(([key]) => ['train','val','test'].includes(key)).map(([key, value]) => `<div class="split-row"><span>${escape(key)}</span><strong>${num(value.rows)}</strong></div>`).join('') + `<div class="callout">${name === 'ember2018' ? 'Time-based validation. Official test set preserved.' : 'Binary-stratified random split; rare classes may be absent.'}</div>`)}</div>` + panel('Recorded EDA figures', interactiveCharts + figureSlot, 'EDA') + panel('Provenance and limitations', `<p>These are recorded dataset reports, not a fresh verification of local arrays.</p><p class="meta">Generated ${escape(data.eda_generated_at)} · seed ${escape(manifest.seed)}</p><details><summary>Manifest, cleaning and feature metadata</summary>${renderManifestDetails(manifest)}</details>`);
}

let docMode = 'rendered', lastDocContent = '';
async function methodologyPage(doc = 'feasibility') {
  selectedDoc = doc;
  const report = await api(`reports/${doc}`);
  lastDocContent = String(report.content || '');
  const documents = ['ember2018','cicids2017','adversarial-ember','eda','threat-model','feasibility','phase1','phase2-protocol','sprint9','sprint10','sprint11','comparison-v1','sprint13','final-threat-analysis','ember-literature','cicids-literature'];
  const hasMarkdown = Boolean(typeof window !== 'undefined' && window.ARSM_MARKDOWN?.renderMarkdownToFragment);
  const toggleHtml = hasMarkdown
    ? `<div class="doc-toolbar" role="group" aria-label="Document display mode"><button type="button" data-doc-mode="rendered" aria-pressed="${String(docMode === 'rendered')}">Formatted view</button><button type="button" data-doc-mode="source" aria-pressed="${String(docMode === 'source')}">Raw Markdown</button></div>`
    : '';
  return panel('Research notes', `<div class="tabs"><label for="document">Document</label><select id="document">${documents.map(item => `<option value="${item}" ${item === doc ? 'selected' : ''}>${escape(window.ARSM?.translate?.(item) || item)}</option>`).join('')}</select></div><p>Source documents are retained in their recorded language for technical reference.</p>${toggleHtml}<div id="doc-rendered" class="markdown-body" lang="en" dir="ltr" data-evidence ${docMode === 'rendered' && hasMarkdown ? '' : 'hidden'}></div><pre id="doc-source" data-evidence ${docMode === 'rendered' && hasMarkdown ? 'hidden' : ''}>${escape(lastDocContent)}</pre>`, 'EVIDENCE & LIMITATIONS');
}

function hydrateMethodologyDocument(token = generation) {
  const target = document.getElementById('doc-rendered');
  const source = document.getElementById('doc-source');
  const md = typeof window !== 'undefined' ? window.ARSM_MARKDOWN : null;
  if (!target || !md?.renderMarkdownToFragment) return;
  target.replaceChildren(md.renderMarkdownToFragment(lastDocContent, document));
  hydrateFiguresIn(target, token);
  const buttons = [...document.querySelectorAll('[data-doc-mode]')];
  const syncMode = () => {
    target.hidden = docMode !== 'rendered';
    if (source) source.hidden = docMode === 'rendered';
    buttons.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.docMode === docMode)));
  };
  buttons.forEach(button => {
    button.onclick = () => {
      docMode = button.dataset.docMode;
      syncMode();
    };
  });
  syncMode();
}

function renderDemoAttacks(attacks) {
  if (!attacks || typeof attacks !== 'object') return '<p>No recorded attack tooling results.</p>';
  const entries = Array.isArray(attacks)
    ? attacks.map((item, idx) => [item?.method || `Attack ${idx + 1}`, item])
    : Object.entries(attacks);
  if (!entries.length) return '<p>No recorded attack tooling results.</p>';
  const fmtFloat = v => (v == null || !Number.isFinite(Number(v)) ? '—' : Number(v).toFixed(3));
  const rows = entries.map(([key, item]) => {
    const info = item && typeof item === 'object' ? item : {};
    const method = info.method || key.toUpperCase();
    const eps = info.eps ?? info.params?.eps;
    const cleanSub = info.clean_accuracy_subset;
    const advAcc = info['adv accuracy'] ?? info.adv_accuracy;
    const errRate = info.attack_success_rate;
    const params = info.params && typeof info.params === 'object'
      ? Object.entries(info.params)
          .map(([k, v]) => `<span class="param-chip" dir="ltr">${escape(k)}=${escape(v)}</span>`)
          .join('')
      : '';
    return `<tr><td><span class="attack-name">${escape(method)}</span>${params ? `<div class="param-list">${params}</div>` : ''}</td><td dir="ltr">${eps != null ? escape(eps) : '—'}</td><td>${cleanSub != null ? pct(cleanSub) : '—'}</td><td>${advAcc != null ? pct(advAcc) : '—'}</td><td>${errRate != null ? pct(errRate) : '—'}</td><td dir="ltr">${fmtFloat(info.mean_l2)}</td><td dir="ltr">${fmtFloat(info.mean_linf)}</td><td>${info.n_samples != null ? num(info.n_samples) : '—'}</td></tr>`;
  }).join('');
  return `<p class="scroll-hint">Scroll the table horizontally to view all columns.</p><div class="table-wrap" tabindex="0" role="region" aria-label="Attack tooling results"><table><caption>MNIST attack tooling results</caption><thead><tr><th scope="col">Method</th><th scope="col">Epsilon</th><th scope="col">Clean (subset)</th><th scope="col">Adv accuracy</th><th scope="col">Error rate</th><th scope="col">Mean L2</th><th scope="col">Mean L∞</th><th scope="col">Samples</th></tr></thead><tbody>${rows}</tbody></table></div><details class="json-disclosure"><summary>View raw JSON</summary><pre tabindex="0" lang="en">${escape(JSON.stringify(attacks, null, 2))}</pre></details>`;
}

async function demoPage() {
  const data = (await api('demo')).result;
  const viz = getViz();
  const curve = Array.isArray(data.accuracy_vs_eps) ? data.accuracy_vs_eps : [];
  const rows = curve.map(row => `<tr><td dir="ltr">${escape(row.eps)}</td><td>${pct(row.fgsm_acc)}</td><td>${pct(row.pgd_acc)}</td></tr>`).join('');
  const curveChart = viz?.buildTimelineSvg && curve.length
    ? `<div class="viz-panel" data-viz-scope>
        <div class="viz-head">
          <div>
            <span class="viz-eyebrow">Tooling sanity check · MNIST only</span>
            <h3>MNIST FGSM vs PGD accuracy across epsilon</h3>
          </div>
          <span class="evidence-status measured">Recorded demo</span>
        </div>
        ${viz.buildTimelineSvg({
          labels: curve.map(row => `ε=${row.eps}`),
          series: [
            {name: 'FGSM accuracy', values: curve.map(row => Number(row.fgsm_acc))},
            {name: 'PGD accuracy', values: curve.map(row => Number(row.pgd_acc))},
          ],
          yMin: 0,
          yMax: 1,
          yLabel: 'Accuracy',
          xLabel: 'Perturbation budget (ε)',
          formatY: v => `${(v * 100).toFixed(0)}%`,
          ariaLabel: 'MNIST FGSM versus PGD accuracy across epsilon',
        })}
        <p class="point-detail" data-viz-detail role="status" aria-live="polite">Focus or hover an epsilon marker to inspect exact FGSM and PGD accuracy on MNIST.</p>
      </div>`
    : '';
  return `<div class="callout">MNIST environment check only. These results do not measure EMBER malware robustness.</div><div class="stats">${stat('CLEAN MNIST ACCURACY', pct(data.clean_accuracy), 'Recorded MNIST tooling run')}${stat('SEED', data.seed, 'Reproducible run configuration')}${stat('TRAINING EPOCHS', data.epochs, 'MNIST demonstration')}${stat('DOMAIN', 'MNIST', 'Separate from malware detection')}</div>` + panel('Attack tooling results', `<p>Recorded MNIST attack_success_rate values are overall error rates, not conditional ASR.</p>${renderDemoAttacks(data.attacks)}`) + panel('Recorded accuracy under attack', `<p>MNIST accuracy across listed attack strengths; exact values follow.</p>${curveChart}<figure class="figure-card" data-figure-id="art_accuracy_vs_eps" data-figure-alt="MNIST accuracy under FGSM and PGD"><div class="figure-slot loading">Loading figure…</div><figcaption>MNIST accuracy under FGSM and PGD</figcaption></figure>${rows ? `<p class="scroll-hint">Scroll the table horizontally to view all columns.</p><div class="table-wrap" tabindex="0" role="region" aria-label="MNIST accuracy by attack strength"><table><caption>MNIST accuracy by attack strength</caption><thead><tr><th scope="col">Epsilon</th><th scope="col">FGSM accuracy</th><th scope="col">PGD accuracy</th></tr></thead><tbody>${rows}</tbody></table></div>` : '<p>No recorded MNIST curve data is available.</p>'}`);
}

const figureCache = new Map();
function hydrateFiguresIn(root, token) {
  const cards = root?.querySelectorAll?.('[data-figure-id]');
  if (!cards || !cards.length) return;
  cards.forEach(card => {
    const id = card.getAttribute('data-figure-id');
    const alt = card.getAttribute('data-figure-alt') || id;
    const slot = card.querySelector('.figure-slot');
    if (!id || !slot) return;
    if (figureCache.has(id)) {
      applyLoadedFigure(slot, figureCache.get(id), alt);
      return;
    }
    api(`figures/${encodeURIComponent(id)}`)
      .then(figure => {
        if (token !== generation) return;
        if (!figure?.png_base64) throw new Error('Missing figure bytes');
        figureCache.set(id, figure.png_base64);
        if (card.isConnected !== false) applyLoadedFigure(slot, figure.png_base64, alt);
      })
      .catch(() => {
        if (token !== generation) return;
        slot.className = 'figure-slot error';
        slot.setAttribute?.('role', 'status');
        slot.textContent = 'Recorded figure unavailable.';
      });
  });
}

function applyLoadedFigure(slot, pngBase64, altText) {
  const image = document.createElement('img');
  image.src = `data:image/png;base64,${pngBase64}`;
  image.alt = altText;
  image.className = 'figure';
  image.setAttribute('lang', 'en');
  image.setAttribute('dir', 'ltr');
  slot.className = 'figure-slot figure-loaded';
  slot.replaceChildren(image);
}

async function loadFigure(containerId, figureId, altText, token) {
  const container = document.getElementById(containerId);
  if (!container) return;
  try {
    const base64 = figureCache.has(figureId)
      ? figureCache.get(figureId)
      : (await api(`figures/${encodeURIComponent(figureId)}`)).png_base64;
    if (token !== generation) return;
    figureCache.set(figureId, base64);
    applyLoadedFigure(container, base64, altText);
    window.ARSM?.localize?.();
  } catch (_) {
    if (token !== generation) return;
    container.className = 'error';
    container.setAttribute?.('role', 'status');
    container.textContent = 'Recorded figure unavailable.';
  }
}

function syncUrl(replace = false) {
  if (typeof history === 'undefined' || !history.replaceState) return;
  const params = new URLSearchParams();
  if (page !== 'overview') params.set('view', page);
  if (page === 'models' && chosenBatch) params.set('batch', chosenBatch);
  if (page === 'models' && selectedModel) params.set('model', selectedModel);
  if (page === 'datasets' && selectedDataset !== 'ember2018') params.set('dataset', selectedDataset);
  if (page === 'methodology' && selectedDoc) params.set('report', selectedDoc);
  const query = params.toString();
  const next = `${location.pathname}${query ? `?${query}` : ''}`;
  if (next === `${location.pathname}${location.search}`) return;
  if (replace) history.replaceState(null, '', next);
  else history.pushState(null, '', next);
}

function readUrlState() {
  const params = new URLSearchParams(location.search);
  const reportLink = params.get('report');
  const viewParam = params.get('view');
  if (reportLink && !viewParam) {
    page = 'methodology';
    selectedDoc = reportLink;
  } else if (viewParam && VALID_PAGES.has(viewParam)) {
    page = viewParam;
  } else {
    page = 'overview';
  }
  chosenBatch = params.get('batch') || '';
  selectedModel = params.get('model') || '';
  selectedDataset = params.get('dataset') || 'ember2018';
  if (reportLink) selectedDoc = reportLink;
}

function setNotice(payload) {
  const notice = $('#notice');
  if (payload.unavailable_batches || payload.truncated) {
    notice.textContent = `Invalid batches excluded: ${payload.unavailable_batches || 0}. ${payload.truncated ? 'Only the latest 100 batches are shown.' : ''}`;
    notice.hidden = false;
  } else {
    notice.textContent = '';
    notice.hidden = true;
  }
}
function wireViewControls() {
  const batch = $('#batch');
  if (batch) batch.onchange = event => { chosenBatch = event.target.value; syncUrl(false); rerenderModel('batch'); };
  const model = $('#model');
  if (model) model.onchange = event => { selectedModel = event.target.value; syncUrl(false); rerenderModel('model'); };
  const dataset = $('#dataset');
  if (dataset) dataset.onchange = event => { selectedDataset = event.target.value; syncUrl(false); render({dataset:event.target.value}); };
  const documentSelect = $('#document');
  if (documentSelect) documentSelect.onchange = event => { selectedDoc = event.target.value; syncUrl(false); render({doc:event.target.value}); };
  document.querySelectorAll('[data-cicids-scale]').forEach(btn => {
    btn.onclick = () => {
      const nextScale = btn.getAttribute('data-cicids-scale');
      if (nextScale === 'linear' || nextScale === 'log') {
        cicidsScale = nextScale;
        render({dataset: 'cicids2017'});
      }
    };
  });
}
function rerenderModel(focusId) {
  const view = $('#view');
  view.innerHTML = page === 'overview' ? overview() : modelPage();
  compareChart(currentRuns());
  observeCanvas();
  wireViewControls();
  wireVizPanels(view);
  window.ARSM?.localize?.();
  const focusTarget = document.getElementById(focusId);
  if (focusTarget) focusTarget.focus();
}
function touchOnline() {
  const connection = $('#connection');
  if (connection) { connection.textContent = 'Research API online'; connection.className = 'status online'; }
  const updated = $('#updated');
  if (updated) {
    const timeText = window.ARSM?.formatTime
      ? window.ARSM.formatTime(new Date())
      : new Date().toLocaleTimeString();
    updated.textContent = `Updated ${timeText}`;
  }
}

let canvasObserver = null;
function observeCanvas() {
  canvasObserver?.disconnect?.();
  const canvas = $('#performance');
  if (!canvas || typeof ResizeObserver !== 'function') return;
  canvasObserver = new ResizeObserver(() => compareChart(currentRuns()));
  canvasObserver.observe(canvas.parentElement || canvas);
}

async function loadCore(force = false) {
  if (cache && !force) return cache;
  const results = await Promise.allSettled([api('runs'), api('datasets/ember2018')]);
  if (results[0].status === 'rejected') throw results[0].reason;
  const payload = results[0].value;
  if (!Array.isArray(payload.runs)) throw Error('Malformed research response');
  cache = {
    runs: payload.runs,
    ember: results[1].status === 'fulfilled' ? results[1].value : null,
    unavailable_batches: payload.unavailable_batches || 0,
    truncated: Boolean(payload.truncated)
  };
  return cache;
}

async function render(options = {}) {
  const token = ++generation;
  const view = $('#view'), refresh = $('#refresh');
  $('#page-title').textContent = titles[page][0];
  $('#subtitle').textContent = titles[page][1];
  $('#crumb').textContent = crumbNames[page];
  document.querySelectorAll('aside nav button[data-page]').forEach(button => button.classList.toggle('active', button.dataset.page === page));
  $('#notice').hidden = true;
  if (refresh) { refresh.disabled = true; setBusy(refresh, true); }
  setBusy(view, true);

  if ((page === 'overview' || page === 'models') && cache && !options.force) {
    runs = cache.runs; ember = cache.ember;
    setNotice(cache);
    view.innerHTML = page === 'overview' ? overview() : modelPage();
    setBusy(view, false);
    if (refresh) { refresh.disabled = false; setBusy(refresh, false); }
    compareChart(currentRuns());
    observeCanvas();
    wireViewControls();
    wireVizPanels(view);
    window.ARSM?.localize?.();
    return;
  }

  const loading = document.createElement('div');
  loading.className = 'loading';
  loading.textContent = 'Loading research results…';
  view.replaceChildren(loading);
  try {
    let html;
    if (page === 'overview' || page === 'models') {
      const payload = await loadCore(options.force);
      runs = payload.runs; ember = payload.ember;
      setNotice(payload);
      html = page === 'overview' ? overview() : modelPage();
    } else if (page === 'datasets') {
      html = await datasetsPage(options.dataset || selectedDataset, options.force);
    } else if (page === 'methodology') {
      html = await methodologyPage(options.doc || selectedDoc);
    } else {
      html = await demoPage();
    }
    if (token !== generation) return;
    view.innerHTML = html;
    wireViewControls();
    wireVizPanels(view);
    if (page === 'methodology') {
      hydrateMethodologyDocument(token);
    } else if (page === 'datasets' || page === 'demo') {
      hydrateFiguresIn(view, token);
    }
    if (token !== generation) return;
    touchOnline();
    compareChart(currentRuns());
    observeCanvas();
    window.ARSM?.localize?.();
  } catch (_) {
    if (token !== generation) return;
    const connection = $('#connection');
    if (connection) { connection.textContent = 'API unavailable'; connection.className = 'status offline'; }
    const errorBox = document.createElement('div');
    errorBox.className = 'error';
    errorBox.setAttribute('role', 'alert');
    errorBox.textContent = 'Unable to load this page. Check the research API and use Refresh data to retry. Your files have not been changed.';
    $('#view').replaceChildren(errorBox);
    window.ARSM?.localize?.();
  } finally {
    if (token === generation) {
      setBusy(view, false);
      if (refresh) { refresh.disabled = false; setBusy(refresh, false); }
    }
  }
}

if (typeof module !== 'undefined') {
  module.exports = {learningCurveSvg, chartMarkup, panel, stat, VALID_PAGES};
}
if (typeof document !== 'undefined' && typeof window !== 'undefined') {
  document.querySelectorAll('aside nav button[data-page]').forEach(button => {
    button.onclick = () => {
      page = button.dataset.page;
      syncUrl(false);
      render();
      try {
        const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
        window.scrollTo({top: 0, behavior: reduce ? 'auto' : 'smooth'});
      } catch (_) { /* Scrolling is progressive enhancement. */ }
    };
  });
  const refreshButton = $('#refresh');
  if (refreshButton) refreshButton.onclick = () => render({force:true});
  window.addEventListener('resize', () => compareChart(currentRuns()));
  window.addEventListener('beforeprint', () => compareChart(currentRuns()));
  window.addEventListener('popstate', () => {
    readUrlState();
    render();
  });
  document.addEventListener('arsm-language', () => compareChart(currentRuns()));
  readUrlState();
  render();
}
