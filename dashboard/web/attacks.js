'use strict';
(() => {
  const shared = (typeof window !== 'undefined' && window.ARSM_COMMON) ||
    (typeof require === 'function' ? require('./common.js') : null);
  const esc = shared.esc;
  const pct = shared.pct;
  const number = value => shared.number(value, 5);
  const setBusy = shared.setBusy;
  function selectRows(experiment, norm, attack) {
    return experiment.results.filter(r => r.norm === norm && (attack === 'all' || r.attack === attack));
  }
  function seriesKey(row) {
    const parameters = {...row.parameters};
    delete parameters.epsilon;
    return `${row.attack} ${JSON.stringify(parameters)}`;
  }
  function seriesLabel(row) {
    return row.attack === 'PGD'
      ? `PGD · step ${row.parameters.step_size} · ${row.parameters.iterations} iterations`
      : row.attack;
  }
  function groupSeries(rows) {
    const groups = new Map();
    rows.forEach(row => {
      const key = seriesKey(row);
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(row);
    });
    return [...groups.values()].map(values => values.sort((a, b) => a.parameters.epsilon - b.parameters.epsilon));
  }
  function stackedSummary(eligible, metricValue, formatValue) {
    const byEps = new Map();
    eligible.forEach(row => {
      const eps = row.parameters.epsilon;
      if (!byEps.has(eps)) byEps.set(eps, []);
      byEps.get(eps).push(row);
    });
    return (eps, value) => {
      const matches = (byEps.get(eps) || []).filter(row => Math.abs(metricValue(row) - value) < 1e-12);
      return matches.map(row => `${seriesLabel(row)}: ${formatValue(row)}`).join(' | ');
    };
  }
  function svgLineChart(rows, {
    metric = 'accuracy',
    zoomed = false,
    yLabel = '',
    ariaLabel = 'Accuracy versus epsilon; exact values in the results table',
  } = {}) {
    const eligible = rows.filter(r => r.norm === 'Linf' && r.attack !== 'CW-L2');
    if (!eligible.length) {
      return '<p>CW-L2 uses optimization parameters and L2 distortion. No epsilon curve applies.</p>';
    }
    const isDelta = metric === 'accuracy-change';
    const valueOf = row => {
      if (isDelta) {
        const clean = row.metrics.clean_accuracy;
        const attacked = row.metrics.attacked_accuracy;
        return clean == null || attacked == null ? null : (clean - attacked) * 100;
      }
      if (metric === 'asr') return row.metrics.attack_success_rate;
      if (metric === 'L0' || metric === 'L2' || metric === 'Linf') return row.metrics.mean_norms[metric];
      return row.metrics.attacked_accuracy;
    };
    const isPct = metric === 'accuracy' || metric === 'asr';
    const formatVal = row => {
      const value = valueOf(row);
      if (isDelta) {
        const asr = row.metrics.attack_success_rate == null
          ? ''
          : ` · ASR ${pct(row.metrics.attack_success_rate)} (${row.metrics.successful_attacks}/${row.metrics.asr_denominator})`;
        return `${value.toFixed(2)} pp${asr}`;
      }
      if (metric === 'asr') return `${pct(value)} (${row.metrics.successful_attacks}/${row.metrics.asr_denominator})`;
      return isPct ? pct(value) : number(value);
    };
    const rawValues = eligible.map(valueOf).filter(v => v != null);
    if (!rawValues.length) {
      return '<p>No measured values are available for this metric.</p>';
    }
    const cleanAcc = eligible[0].metrics.clean_accuracy;
    const isNorm = metric === 'L0' || metric === 'L2' || metric === 'Linf';
    const niceStep = (range, targetTicks = 4) => {
      const rough = Math.max(range, 1e-6) / targetTicks;
      const pow = Math.pow(10, Math.floor(Math.log10(rough)));
      const frac = rough / pow;
      if (frac <= 1) return pow;
      if (frac <= 1.5) return 1.5 * pow;
      if (frac <= 2) return 2 * pow;
      if (frac <= 2.5) return 2.5 * pow;
      if (frac <= 5) return 5 * pow;
      return 10 * pow;
    };
    const fmtCleanNum = v => {
      if (Math.abs(v) < 1e-12) return '0';
      if (Math.abs(v) >= 1) return Number(v.toFixed(2)).toString();
      if (Math.abs(v) >= 0.01) return Number(v.toFixed(3)).toString();
      return Number(v.toFixed(4)).toString();
    };
    let yMin = 0;
    let yMax = isPct ? 1 : Math.max(...rawValues, 0.001) * 1.15;
    let tickValues = null;
    if (isDelta) {
      const step = niceStep(Math.max(...rawValues, 0.1) * 1.2, 4);
      yMax = Math.max(step * 4, 0.1);
      tickValues = [0, 1, 2, 3, 4].map(i => Number((i * step).toFixed(6)));
    } else if (isNorm) {
      const step = niceStep(Math.max(...rawValues, 0.001) * 1.08, 4);
      yMax = step * 4;
      tickValues = [0, 1, 2, 3, 4].map(i => Number((i * step).toFixed(6)));
    } else if (metric === 'accuracy' && zoomed) {
      const allAcc = [...rawValues, cleanAcc];
      const lo = Math.min(...allAcc);
      const hi = Math.max(...allAcc);
      const pad = Math.max((hi - lo) * 0.25, 0.005);
      yMin = Math.max(0, lo - pad);
      yMax = Math.min(1, hi + pad);
      if (yMax - yMin < 0.01) {
        yMin = Math.max(0, lo - 0.01);
        yMax = Math.min(1, hi + 0.01);
      }
    } else if (metric === 'asr' && zoomed) {
      const hi = Math.max(...rawValues, 0.005);
      yMin = 0;
      yMax = Math.min(1, hi * 1.25);
    }
    const maxE = Math.max(...eligible.map(r => r.parameters.epsilon), 0.001);
    const plotLeft = 78;
    const plotRight = 762;
    const plotTop = 26;
    const plotBottom = 248;
    const plotW = plotRight - plotLeft;
    const plotH = plotBottom - plotTop;
    const x = e => plotLeft + plotW * e / maxE;
    const span = Math.max(yMax - yMin, 1e-9);
    const y = v => plotBottom - plotH * ((v - yMin) / span);
    const fmtTick = v => isDelta
      ? `${fmtCleanNum(v)} pp`
      : isPct ? `${(v * 100).toFixed(zoomed ? 2 : 0)}%` : fmtCleanNum(v);
    const groups = groupSeries(eligible);
    const describePoint = stackedSummary(eligible, valueOf, formatVal);

    let body = '';
    const ticks = tickValues || [0, 1, 2, 3, 4].map(i => yMin + (span * i) / 4);
    ticks.forEach((tv, idx) => {
      const cls = idx === 0 ? 'axis-baseline' : 'gridline';
      body += `<line class="${cls}" x1="${plotLeft}" x2="${plotRight}" y1="${y(tv)}" y2="${y(tv)}"/><text class="y-tick" x="${plotLeft - 10}" y="${y(tv) + 4}" text-anchor="end">${esc(fmtTick(tv))}</text>`;
    });
    if (metric === 'accuracy' && cleanAcc >= yMin && cleanAcc <= yMax) {
      body += `<line class="cleanline" x1="${plotLeft}" x2="${plotRight}" y1="${y(cleanAcc)}" y2="${y(cleanAcc)}"/>`;
    }
    const legendNote = metric === 'accuracy'
      ? '<p class="attack-chart-note">Dashed black line: accuracy before attack. Series use distinct line patterns; exact values and counts are in the results table.</p>'
      : isDelta
        ? '<p class="attack-chart-note">Positive values are accuracy lost from clean (clean − attacked), in percentage points (pp). Series use distinct line patterns; exact values and counts are in the results table.</p>'
        : isNorm
          ? `<p class="attack-chart-note">Average ${esc(metric === 'Linf' ? 'L∞' : metric)} perturbation magnitude across evaluated rows. Series use distinct line patterns; exact values and counts are in the results table.</p>`
          : '<p class="attack-chart-note">Series use distinct line patterns; exact values and counts are in the results table.</p>';
    let legendItems = '';
    groups.forEach((values, i) => {
      const valid = values.filter(r => valueOf(r) != null);
      if (!valid.length) return;
      const color = `c${i % 5}`;
      body += `<polyline class="series ${color}" points="${valid.map(r => `${x(r.parameters.epsilon)},${y(valueOf(r))}`).join(' ')}"/>`;
      valid.forEach(r => {
        const val = valueOf(r);
        const detail = `ε ${r.parameters.epsilon} · ${describePoint(r.parameters.epsilon, val)}`;
        body += `<circle class="attack-point ${color}" tabindex="0" data-detail="${esc(detail)}" cx="${x(r.parameters.epsilon)}" cy="${y(val)}" r="3.8"><title>${esc(detail)}</title></circle>`;
      });
      legendItems += `<div class="attack-series-label"><svg class="series-swatch" viewBox="0 0 40 8" aria-hidden="true"><line class="series ${color}" x1="0" x2="40" y1="4" y2="4"/></svg><span>${esc(seriesLabel(valid[0]))}</span></div>`;
    });
    const legend = `${legendNote}<div class="attack-legend" aria-label="Chart series legend">${legendItems}</div>`;
    const epsilons = [...new Set(eligible.map(r => r.parameters.epsilon))].sort((a, b) => a - b);
    epsilons.forEach(e => {
      body += `<line class="axis-tick" x1="${x(e)}" x2="${x(e)}" y1="${plotBottom}" y2="${plotBottom + 5}"/><text class="x-tick" x="${x(e)}" y="${plotBottom + 22}" text-anchor="middle">${e}</text>`;
    });
    const xLabel = yLabel ? `ε · standardized model coordinates (${yLabel})` : 'ε · standardized model coordinates';
    body += `<text class="axis-label" x="${(plotLeft + plotRight) / 2}" y="${plotBottom + 48}" text-anchor="middle">${esc(xLabel)}</text>`;
    const truncNote = zoomed && isPct
      ? `<p class="axis-warning">Truncated Y-axis (${esc(fmtTick(yMin))}–${esc(fmtTick(yMax))}) to reveal small differences; exact values are in the results table.</p>`
      : '';
    const note = isDelta
      ? 'Accuracy change is computed on the same selected rows before and after attack (clean − attacked, in percentage points); ε is in standardized model coordinates.'
      : isNorm
        ? `Perturbation magnitude is measured in standardized model coordinates across identical rows; exact values are in the results table.`
        : metric === 'asr'
          ? 'Attack success rate (ASR) counts induced errors among initially correct rows; ε is in standardized model coordinates.'
          : 'Accuracy is measured on the same selected rows before and after attack; ε is in standardized model coordinates.';
    return `${truncNote}<p class="attack-chart-note">${note}</p>${legend}<div class="attack-chart-scroll" tabindex="0" role="region" aria-label="Scrollable chart"><svg class="attack-chart" viewBox="0 0 800 316" role="img" aria-label="${esc(ariaLabel)}">${body}</svg></div><p class="point-detail" data-point-detail role="status" dir="auto">Hover or focus a plotted point to inspect all series at that ε.</p><p class="chart-scroll-hint">Scroll the chart horizontally for all epsilon values. Exact values are in the table below.</p>`;
  }
  function curve(rows, options = {}) {
    return svgLineChart(rows, {...options, metric: options.metric || 'accuracy'});
  }
  function qualificationPanel(experiment) {
    const qualification = experiment.baseline_qualification;
    const id = experiment.identity;
    const metrics = qualification?.validation_metrics;
    const cm = metrics?.confusion_matrix;
    const matrixHtml = Array.isArray(cm) && cm.length === 2
      ? `<div class="matrix"><div class="good"><strong>${number(cm[0][0])}</strong><small>Benign → benign</small></div><div class="bad"><strong>${number(cm[0][1])}</strong><small>Benign → malicious (false alarm)</small></div><div class="bad"><strong>${number(cm[1][0])}</strong><small>Malicious → benign (missed)</small></div><div class="good"><strong>${number(cm[1][1])}</strong><small>Malicious → malicious</small></div></div>`
      : '';
    const extraMetrics = metrics
      ? `<div class="norm-grid">
          <div class="split-row"><span>Precision</span><strong>${pct(metrics.precision)}</strong></div>
          <div class="split-row"><span>Recall</span><strong>${pct(metrics.recall)}</strong></div>
          <div class="split-row"><span>F1 score</span><strong>${pct(metrics.f1)}</strong></div>
          <div class="split-row"><span>False-positive rate</span><strong>${pct(metrics.false_positive_rate)}</strong></div>
          <div class="split-row"><span>ROC-AUC</span><strong>${pct(metrics.roc_auc)}</strong></div>
          <div class="split-row"><span>Brier / log loss</span><strong>${metrics.brier_score != null ? number(metrics.brier_score) : '—'} / ${metrics.log_loss != null ? number(metrics.log_loss) : '—'}</strong></div>
        </div>${matrixHtml}`
      : '';
    return `<section class="panel"><p class="evidence-status exploratory">Exploratory · feature space</p><h2>Development model — not frozen</h2>
      <p>Full operating-validation accuracy: <strong>${pct(metrics?.accuracy)}</strong> on ${number(metrics?.n_samples || 0)} rows. Charts use ${esc(id.samples)} selected validation rows and cannot satisfy the 93% freeze gate.</p>
      <details><summary>Experiment scope and readiness</summary><p>This exploratory experiment does not complete M1 or enable prediction. ${esc(experiment.candidate_reason)}</p><p>Official test evaluated for this model: ${qualification?.test_evaluated ? 'yes' : 'no'}. Attack cohort: ${esc(id.cohort)}.</p>${extraMetrics}</details></section>`;
  }
  function renderDefenseComparison(experiment) {
    const defense = experiment?.defense;
    if (!defense || typeof defense !== 'object') return '';
    const rows = Array.isArray(defense.results) ? defense.results : [];
    if (!rows.length) return '';
    const deltaText = (after, before) => {
      if (after == null || before == null) return '—';
      const diff = (after - before) * 100;
      const sign = diff > 0 ? '+' : '';
      return `${sign}${diff.toFixed(2)} pp`;
    };
    const body = rows.map(item => `<tr><td><strong>${esc(item.name || item.attack || 'Configuration')}</strong></td><td>${pct(item.clean_accuracy)}</td><td>${pct(item.attacked_accuracy)}</td><td>${pct(item.defended_accuracy)}</td><td dir="ltr">${deltaText(item.defended_accuracy, item.attacked_accuracy)}</td><td>${pct(item.attacked_asr)} → ${pct(item.defended_asr)}</td></tr>`).join('');
    return `<section class="panel"><p class="evidence-status">Defense evaluation</p><h2>Before, attacked, and defended comparison</h2><p>${esc(defense.method || 'Recorded defense run')} · ${esc(defense.note || 'Same cohort and constraint policy.')}</p><div class="table-wrap attack-summary-table" tabindex="0" role="region" aria-label="Defense comparison table"><table><caption>Before, attacked, and defended metrics</caption><thead><tr><th scope="col">CONFIGURATION</th><th scope="col">CLEAN</th><th scope="col">ATTACKED</th><th scope="col">DEFENDED</th><th scope="col">Δ ACC</th><th scope="col">ASR (ATK → DEF)</th></tr></thead><tbody>${body}</tbody></table></div></section>`;
  }
  function cwSummary(rows) {
    return `<div class="stats">${rows.map(r => {
      const m = r.metrics;
      return `<article class="stat"><div class="stat-label">${esc(r.attack)} · L2 DISTORTION</div><strong>${number(m.mean_norms.L2)}</strong><small>L0: ${number(m.mean_norms.L0)} · L∞: ${number(m.mean_norms.Linf)} · ASR: ${pct(m.attack_success_rate)} (${esc(m.successful_attacks)}/${esc(m.asr_denominator)})</small></article>`;
    }).join('')}</div>`;
  }
  function renderReport(experiment, norm, attack, viewMode = 'accuracy-change') {
    const rows = selectRows(experiment, norm, attack), id = experiment.identity;
    const candidate = experiment.experiment_stage === 'development_candidate_not_frozen';
    const provenance = `<section class="panel"><h2>Comparison identity</h2>
      <p><bdi data-evidence>${esc(id.dataset)}</bdi> · <bdi data-evidence>${esc(id.model_version)}</bdi> · ${esc(id.split)}<br>${number(id.samples)} rows · seed ${esc(id.seed)} · threshold ${esc(id.threshold)}</p>
      <details><summary>Model, cohort and policy provenance</summary><div class="identity-grid">
      <p>Model bundle SHA-256<br><code>${esc(id.model_sha256)}</code></p>
      <p>Exact row indices SHA-256<br><code>${esc(id.indices_sha256)}</code></p>
      <p>Constraint policy SHA-256<br><code>${esc(id.constraint_sha256)}</code></p></div>
      <p>Constraint status: ${esc(experiment.constraint.status)} · reviewer: ${esc(experiment.constraint.reviewer)} · problem-space validation: unavailable.</p></details></section>`;
    let html = candidate ? qualificationPanel(experiment) : '';
    html += `<p class="scope-note">Feature-space experiment · Technical Security review: ${esc(experiment.constraint.security_review || 'Not recorded / unverified')} · Problem-space validation: unavailable. A feature change does not establish a valid executable modification.</p>`;
    if (!rows.length) {
      return html + shared.emptyState('No completed results match these filters. Choose another attack or norm.', 'panel attack-empty empty-state') + provenance;
    }
    const clean = rows[0].metrics;
    const maxRow = rows.reduce((best, row) => {
      const rate = row.metrics.attack_success_rate;
      return rate != null && (!best || rate > best.metrics.attack_success_rate) ? row : best;
    }, null);
    const maximumAsr = maxRow ? maxRow.metrics.attack_success_rate : null;
    html += `<div class="stats"><article class="stat"><div class="stat-label">CLEAN ACCURACY</div><strong>${pct(clean.clean_accuracy)}</strong><small>${esc(clean.clean_correct)} / ${esc(clean.samples)} correct</small></article><article class="stat"><div class="stat-label">EVALUATED ROWS</div><strong>${esc(clean.samples)}</strong><small>Identical rows for every displayed result</small></article><article class="stat"><div class="stat-label">ASR DENOMINATOR</div><strong>${esc(clean.asr_denominator)}</strong><small>Originally correct · both classes</small></article><article class="stat"><div class="stat-label">MAXIMUM MEASURED ASR</div><strong>${pct(maximumAsr)}</strong><small>${maxRow ? `${esc(maxRow.metrics.successful_attacks)}/${esc(maxRow.metrics.asr_denominator)} · ` : ''}Configurations shown: ${esc(rows.length)} · ${esc(norm)}</small></article></div>`;
    if (norm === 'L2') {
      html += `<section class="panel"><h2>CW-L2 optimization</h2>${cwSummary(rows)}${curve(rows)}</section>`;
    } else {
      const modeButtons = [
        ['accuracy-change', 'Accuracy change (pp)'],
        ['accuracy-zoom', 'Accuracy (zoomed)'],
        ['asr', 'ASR vs. ε'],
        ['L2', 'Mean L2 norm'],
        ['L0', 'Mean L0 norm'],
        ['Linf', 'Mean L∞ norm'],
      ];
      const mode = modeButtons.some(([key]) => key === viewMode) ? viewMode : 'accuracy-change';
      const buttonsHtml = modeButtons
        .map(([key, title]) => `<button type="button" data-chart-mode="${key}" aria-pressed="${String(mode === key)}">${title}</button>`)
        .join('');
      const chartHtml = mode === 'accuracy-change'
        ? svgLineChart(rows, {metric: 'accuracy-change', ariaLabel: 'Accuracy change from clean versus epsilon; exact values and counts in the results table'})
        : mode === 'accuracy-zoom'
          ? curve(rows, {zoomed: true})
          : mode === 'asr'
            ? svgLineChart(rows, {metric: 'asr', zoomed: true, yLabel: 'ASR', ariaLabel: 'ASR versus epsilon; exact counts in the results table'})
            : svgLineChart(rows, {metric: mode, yLabel: `mean ${mode === 'Linf' ? 'L∞' : mode}`, ariaLabel: `Mean ${mode === 'Linf' ? 'L∞' : mode} perturbation versus epsilon; exact values in the results table`});
      const chartTitles = {
        'accuracy-change': 'Accuracy change versus epsilon',
        'accuracy-zoom': 'Attacked accuracy versus epsilon (zoomed)',
        'asr': 'ASR versus epsilon',
        'L2': 'Mean L2 perturbation versus epsilon',
        'L0': 'Mean L0 perturbation versus epsilon',
        'Linf': 'Mean L∞ perturbation versus epsilon',
      };
      html += `<section class="panel"><h2>${esc(chartTitles[mode] || 'Accuracy change versus epsilon')}</h2><div class="chart-controls" role="group" aria-label="Chart metric and scale">${buttonsHtml}</div>${chartHtml}</section>`;
    }
    html += '<section class="panel"><details open><summary>Measured results table and provenance</summary><p class="scroll-hint">Scroll the table horizontally to view all columns.</p><div class="table-wrap attack-summary-table" tabindex="0" role="region" aria-label="Clean versus attacked · measured results"><table><caption>Clean versus attacked · measured results</caption><thead><tr><th scope="col">ATTACK / PARAMETERS</th><th scope="col">CLEAN</th><th scope="col">ATTACKED</th><th scope="col">ASR / COUNTS</th><th scope="col">MEAN L0 / L2 / L∞</th><th scope="col">PROVENANCE / CROSS-CHECK</th></tr></thead><tbody>';
    rows.forEach(r => {
      const m = r.metrics, c = r.cross_check;
      const paramText = r.attack === 'CW-L2'
        ? `iter ${esc(r.parameters.iterations)} · search ${esc(r.parameters.binary_search_steps)}`
        : r.attack === 'PGD'
          ? `ε ${esc(r.parameters.epsilon)} · step ${esc(r.parameters.step_size)} · ${esc(r.parameters.iterations)} iters`
          : `ε ${esc(r.parameters.epsilon)}`;
      const cross = c.status === 'completed'
        ? `CleverHans ${esc(c.version)} · agreement ${pct(c.prediction_agreement)} · ASR ${pct(c.metrics.attack_success_rate)} (${esc(c.metrics.successful_attacks)}/${esc(c.metrics.asr_denominator)})`
        : `CleverHans: Not run · ${esc(c.reason)}`;
      html += `<tr><td><strong>${esc(r.attack)}</strong><br><code>${paramText}</code><br>${esc(r.projection)}</td><td>${pct(m.clean_accuracy)}<br>${esc(m.clean_correct)}/${esc(m.samples)}</td><td>${pct(m.attacked_accuracy)}<br>${esc(m.attacked_correct)}/${esc(m.samples)}</td><td>${pct(m.attack_success_rate)}<br>${esc(m.successful_attacks)}/${esc(m.asr_denominator)}</td><td>${['L0', 'L2', 'Linf'].map(k => number(m.mean_norms[k])).join(' / ')}</td><td>ART ${esc(r.library_version)}<br>${cross}</td></tr>`;
    });
    return html + `</tbody></table></div><details><summary>Full stored experiment and reproducibility data</summary><pre class="attack-detail">${esc(JSON.stringify(experiment, null, 2))}</pre></details></details></section>` + renderDefenseComparison(experiment) + provenance;
  }
  // Pure rendering helpers are also exercised by the optional Node test.
  if (typeof module !== 'undefined') module.exports = {selectRows, seriesKey, curve, svgLineChart, renderDefenseComparison, renderReport};
  if (typeof document === 'undefined') return;
  const get = id => document.getElementById(id);
  let reports = [], request = 0, viewMode = 'accuracy-change';
  function updateReset() {
    const reset = get('attack-reset');
    if (!reset) return;
    reset.disabled = !reports.length ||
      (get('attack-experiment').value === '0' && get('attack-norm').value === 'Linf' && get('attack-method').value === 'all' && viewMode === 'accuracy-change');
  }
  function wireChartControls() {
    const container = get('attack-content');
    if (!container?.querySelectorAll) return;
    container.querySelectorAll('[data-chart-mode]').forEach(button => {
      button.onclick = () => {
        viewMode = button.dataset.chartMode;
        render();
      };
    });
    const detail = container.querySelector('[data-point-detail]');
    if (!detail) return;
    container.querySelectorAll('.attack-point').forEach(point => {
      const show = () => { detail.textContent = point.dataset.detail || ''; };
      point.onmouseenter = show;
      point.onfocus = show;
      point.onclick = show;
    });
  }
  function render() {
    const report = reports[Number(get('attack-experiment').value)];
    get('attack-content').innerHTML = report ? renderReport(report, get('attack-norm').value, get('attack-method').value, viewMode) : '';
    wireChartControls();
    updateReset();
  }
  async function load() {
    const token = ++request;
    get('attack-refresh').disabled = true;
    setBusy('attack-refresh', true);
    setBusy('attack-content', true);
    get('attack-state').textContent = 'Loading completed experiments…';
    try {
      const payload = await shared.fetchJson('/v1/attacks');
      if (token !== request) return;
      if (!Array.isArray(payload.experiments)) throw Error('Malformed response');
      reports = payload.experiments;
      ['attack-experiment', 'attack-norm', 'attack-method'].forEach(id => get(id).disabled = !reports.length);
      const expSelect = get('attack-experiment');
      const expOptions = reports.map((r, i) => {
        const option = document.createElement('option');
        option.value = String(i);
        option.textContent = `${r.generated_at} · ${r.identity.split} · ${r.identity.samples} rows · ${r.compatibility_id.slice(0, 12)}`;
        return option;
      });
      expSelect.replaceChildren(...expOptions);
      if (reports.length) {
        get('attack-state').textContent = `Completed experiment snapshots: ${reports.length}. Invalid reports excluded: ${payload.unavailable_reports || 0}.${payload.truncated ? ' Result listing limited; some reports are omitted.' : ''}`;
      } else {
        const reason = String(payload.pending_reason || 'Required evidence is not available').replace(/[.\s]+$/, '');
        get('attack-state').textContent = `Results pending: ${reason}. No measured EMBER attack scores are available.${payload.unavailable_reports ? ` Invalid reports excluded: ${payload.unavailable_reports}.` : ''}`;
      }
      render();
    } catch (_) {
      if (token !== request) return;
      reports = [];
      ['attack-experiment', 'attack-norm', 'attack-method', 'attack-reset'].forEach(id => get(id).disabled = true);
      get('attack-content').replaceChildren();
      const state = get('attack-state');
      const retry = document.createElement('button');
      retry.id = 'attack-retry';
      retry.type = 'button';
      retry.textContent = 'Retry';
      retry.onclick = () => { retry.disabled = true; load(); };
      state.replaceChildren(
        document.createTextNode('Results unavailable. Check the API and refresh. No cached scores are being shown. '),
        retry
      );
    } finally {
      if (token === request) {
        get('attack-refresh').disabled = false;
        setBusy('attack-refresh', false);
        setBusy('attack-content', false);
      }
    }
  }
  ['attack-experiment', 'attack-norm', 'attack-method'].forEach(id => get(id).onchange = () => render());
  get('attack-reset').onclick = () => {
    if (!reports.length) return;
    get('attack-experiment').value = '0';
    get('attack-norm').value = 'Linf';
    get('attack-method').value = 'all';
    viewMode = 'accuracy-change';
    render();
  };
  get('attack-refresh').onclick = load;
  load();
})();
