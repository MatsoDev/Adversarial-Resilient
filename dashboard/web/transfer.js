'use strict';
(() => {
  const shared = (typeof window !== 'undefined' && window.ARSM_COMMON) ||
    (typeof require === 'function' ? require('./common.js') : null);
  const viz = (typeof window !== 'undefined' && window.ARSM_VIZ) || null;
  const esc = shared.esc;
  const ratio = value => value == null ? 'Pending / unavailable' : `${value.numerator}/${value.denominator} · ${value.rate == null ? 'Pending / unavailable' : (100*value.rate).toFixed(2)+'%'}`;
  const asr = m => ratio({numerator:m.successful_attacks,denominator:m.asr_denominator,rate:m.attack_success_rate});
  const shortHash = value => {
    if (value == null || value === '') return 'Pending / unavailable';
    const text = String(value);
    return text.length > 16 ? `${text.slice(0, 12)}…` : text;
  };
  const hashSpan = value => {
    if (value == null || value === '') return '<span class="cell-pending">Pending / unavailable</span>';
    const text = String(value);
    return `<span class="hash-cell" title="${esc(text)}" dir="ltr">${esc(shortHash(text))}</span>`;
  };
  const PARAM_LABELS = {
    epsilon: 'ε',
    iterations: 'iter',
    step_size: 'step',
    random_start: 'rand',
    binary_search_steps: 'bs',
    initial_const: 'c₀',
    learning_rate: 'lr',
    confidence: 'κ',
  };
  function formatParams(params) {
    if (!params || typeof params !== 'object') return '';
    const chips = Object.entries(params)
      .filter(([key, value]) => !(key === 'random_start' && value === false) && value != null)
      .map(([key, value]) => `<span class="param-chip" dir="ltr">${esc(PARAM_LABELS[key] || key)}=${esc(String(value))}</span>`);
    return chips.length ? `<div class="param-list">${chips.join('')}</div>` : '';
  }
  const pendingCell = value => `<td${value === 'Pending / unavailable' ? ' class="cell-pending"' : ''}>${value}</td>`;
  function compactAttackLabel(row) {
    const eps = row?.parameters?.epsilon;
    if (eps != null) return `${row.attack} ε=${eps}`;
    if (row?.parameters?.iterations != null) return `${row.attack} ${row.parameters.iterations}it`;
    return String(row?.attack || 'Attack');
  }
  function renderTransferFlowSvg(report) {
    const identity = report?.identity || {};
    const source = identity.transfer_source;
    const samples = identity.samples != null ? `${identity.samples} rows` : 'Sample count pending';
    const seed = identity.seed != null ? `seed ${identity.seed}` : 'seed n/a';
    const targetHash = `Target SHA: ${shortHash(identity.model_sha256)}`;
    const policyHash = `Policy SHA: ${shortHash(identity.constraint_sha256)}`;
    if (source) {
      const sourceHash = `Source SHA: ${shortHash(source.model_sha256)}`;
      const sourceModel = source.model_version || 'Source surrogate';
      const targetModel = identity.model_version || 'Target model';
      const queries = source.target_queries_during_crafting != null
        ? `${source.target_queries_during_crafting} target queries`
        : 'No target feedback';
      return `<section class="viz-panel"><div class="viz-head"><div><span class="viz-eyebrow">Threat flow &amp; knowledge boundary</span><h2>Surrogate-to-target transfer path</h2><p>Exact provenance prefixes and the zero-feedback boundary during adversarial crafting.</p></div><span class="evidence-status measured">Replay of recorded artifact</span></div><div class="transfer-flow-wrap" tabindex="0" role="region" aria-label="Knowledge boundary and transfer flow diagram"><svg class="transfer-flow-svg" viewBox="0 0 760 190" role="img" aria-label="Source surrogate generates feature-space perturbations across a dashed knowledge boundary with no target feedback to the target model"><rect class="transfer-flow-node transfer-flow-node-source" x="16" y="42" width="204" height="106" rx="6"/><text class="transfer-flow-title" x="118" y="72" text-anchor="middle">Source Surrogate</text><text class="transfer-flow-sub" x="118" y="92" text-anchor="middle">White-box gradients</text><text class="transfer-flow-sub" x="118" y="110" text-anchor="middle">${esc(sourceModel)}</text><text class="transfer-flow-hash" x="118" y="132" text-anchor="middle">${esc(sourceHash)}</text><line class="transfer-flow-arrow" x1="220" y1="95" x2="270" y2="95"/><polygon class="transfer-flow-arrowhead" points="278,95 268,89 268,101"/><rect class="transfer-flow-node transfer-flow-node-policy" x="278" y="42" width="204" height="106" rx="6"/><text class="transfer-flow-title" x="380" y="72" text-anchor="middle">Perturbed features</text><text class="transfer-flow-sub" x="380" y="92" text-anchor="middle">Scalar policy projection</text><text class="transfer-flow-sub" x="380" y="110" text-anchor="middle">${esc(samples)} · ${esc(seed)}</text><text class="transfer-flow-hash" x="380" y="132" text-anchor="middle">${esc(policyHash)}</text><line class="transfer-flow-boundary" x1="510" y1="16" x2="510" y2="174"/><text class="transfer-flow-boundary-label" x="510" y="12" text-anchor="middle">KNOWLEDGE BOUNDARY</text><text class="transfer-flow-boundary-label" x="510" y="186" text-anchor="middle">${esc(queries)}</text><line class="transfer-flow-arrow" x1="482" y1="95" x2="532" y2="95"/><polygon class="transfer-flow-arrowhead" points="540,95 530,89 530,101"/><rect class="transfer-flow-node transfer-flow-node-target" x="540" y="42" width="204" height="106" rx="6"/><text class="transfer-flow-title" x="642" y="72" text-anchor="middle">Target Model</text><text class="transfer-flow-sub" x="642" y="92" text-anchor="middle">No target feedback in crafting</text><text class="transfer-flow-sub" x="642" y="110" text-anchor="middle">${esc(targetModel)}</text><text class="transfer-flow-hash" x="642" y="132" text-anchor="middle">${esc(targetHash)}</text></svg></div></section>`;
    }
    const targetModel = identity.model_version || 'Target model';
    return `<section class="viz-panel"><div class="viz-head"><div><span class="viz-eyebrow">Threat flow &amp; knowledge boundary</span><h2>White-box snapshot only</h2><p>This snapshot records direct target gradients only; no surrogate transfer run is attached.</p></div><span class="evidence-status pending">Transfer results pending</span></div><div class="transfer-flow-wrap" tabindex="0" role="region" aria-label="White-box only flow diagram with pending black-box transfer"><svg class="transfer-flow-svg" viewBox="0 0 760 176" role="img" aria-label="Target model white-box evaluation only; black-box transfer is pending"><rect class="transfer-flow-node transfer-flow-node-target" x="64" y="38" width="248" height="100" rx="6"/><text class="transfer-flow-title" x="188" y="68" text-anchor="middle">Target Model</text><text class="transfer-flow-sub" x="188" y="88" text-anchor="middle">White-box gradients only</text><text class="transfer-flow-sub" x="188" y="106" text-anchor="middle">${esc(targetModel)} · ${esc(samples)}</text><text class="transfer-flow-hash" x="188" y="126" text-anchor="middle">${esc(targetHash)}</text><line class="transfer-flow-boundary" x1="380" y1="16" x2="380" y2="160"/><text class="transfer-flow-boundary-label" x="380" y="12" text-anchor="middle">KNOWLEDGE BOUNDARY</text><line class="transfer-flow-arrow-pending" x1="312" y1="88" x2="438" y2="88"/><polygon class="transfer-flow-arrowhead-pending" points="448,88 438,82 438,94"/><rect class="transfer-flow-node transfer-flow-node-pending" x="448" y="38" width="248" height="100" rx="6"/><text class="transfer-flow-title" x="572" y="72" text-anchor="middle">Black-box transfer: pending</text><text class="transfer-flow-sub" x="572" y="94" text-anchor="middle">No surrogate source recorded</text><text class="transfer-flow-hash" x="572" y="116" text-anchor="middle">${esc(policyHash)}</text></svg></div></section>`;
  }
  function renderTransferComparisonChart(report) {
    const source = report?.identity?.transfer_source;
    const rows = Array.isArray(report?.results) ? report.results : [];
    if (!source || !rows.length) return '';
    const items = [];
    const tableRows = [];
    let anyTransferFlip = false;
    rows.forEach((row, idx) => {
      const cfg = compactAttackLabel(row);
      const wb = row.metrics;
      const src = row.transfer?.source_metrics;
      const tgt = row.transfer?.target_metrics;
      const pushMetric = (suffix, m, colorClass, pattern) => {
        if (!m || m.attack_success_rate == null || !Number.isFinite(Number(m.attack_success_rate))) return;
        const rate = Number(m.attack_success_rate);
        if (suffix === 'Transfer' && Number(m.successful_attacks) > 0) anyTransferFlip = true;
        const label = `${cfg} · ${suffix}`;
        const valueLabel = `${(rate * 100).toFixed(2)}% (${m.successful_attacks}/${m.asr_denominator})`;
        items.push({
          label,
          value: rate,
          valueLabel,
          colorClass,
          pattern,
          detail: `${label}: ${valueLabel} · attacked correct ${m.attacked_correct}/${m.samples}`,
        });
      };
      pushMetric('White-box', wb, 'viz-fill-c0', null);
      pushMetric('Surrogate', src, 'viz-fill-c1', 'hatch-1');
      pushMetric('Transfer', tgt, 'viz-fill-c2', 'hatch-2');
      const fmtCell = m => m ? esc(`${m.successful_attacks}/${m.asr_denominator} (${m.attack_success_rate == null ? 'n/a' : `${(m.attack_success_rate * 100).toFixed(2)}%`})`) : 'Pending / unavailable';
      tableRows.push(`<tr data-row-idx="${idx}"><td>${esc(cfg)}</td><td dir="ltr">${fmtCell(wb)}</td><td dir="ltr">${fmtCell(src)}</td><td dir="ltr">${fmtCell(tgt)}</td></tr>`);
    });
    const maxRate = items.length ? Math.max(...items.map(it => it.value), 0.02) : 0.05;
    const svgHtml = typeof viz?.buildHorizontalBarSvg === 'function' && items.length
      ? viz.buildHorizontalBarSvg({
          items,
          maxVal: Math.max(0.05, Math.min(1, maxRate * 1.25)),
          xLabel: 'Attack success rate (ASR · lower scale zoomed to preserve small counts)',
          formatVal: v => `${(v * 100).toFixed(1)}%`,
          ariaLabel: 'Comparison of white-box target, surrogate white-box, and black-box transfer attack success rates',
          uid: 'transfer-asr',
        })
      : '';
    const legend = `<div class="viz-legend"><span class="viz-legend-item"><span class="viz-swatch is-c0" aria-hidden="true"></span>White-box target</span><span class="viz-legend-item"><span class="viz-swatch is-c1" aria-hidden="true"></span>Surrogate white-box</span><span class="viz-legend-item"><span class="viz-swatch is-c2" aria-hidden="true"></span>Black-box transfer</span></div>`;
    const honestNote = !anyTransferFlip
      ? '<p class="transfer-chart-note">Note: Recorded 0/119 black-box transfer flips reflect the 1-epoch TabularCNN surrogate evaluated under the 18-feature scalar policy. This is not proof of general robustness against stronger surrogates, query-based attacks, or problem-space modifications.</p>'
      : '<p class="transfer-chart-note">ASR counts originally correct rows flipped across both classes. Preexisting errors are never counted as attack successes.</p>';
    const readout = svgHtml ? '<p class="transfer-detail-readout" data-viz-detail role="status" dir="auto">Focus or hover a bar to inspect exact flip counts and attacked accuracy.</p>' : '';
    const fallback = `<details class="viz-fallback-details"><summary>Exact ASR comparison table</summary><div class="table-wrap" tabindex="0" role="region" aria-label="Exact white-box, surrogate, and transfer ASR counts"><table><caption>Exact ASR comparison counts</caption><thead><tr><th scope="col">Configuration</th><th scope="col">White-box target</th><th scope="col">Surrogate white-box</th><th scope="col">Black-box transfer</th></tr></thead><tbody>${tableRows.join('')}</tbody></table></div></details>`;
    return `<section class="viz-panel"><div class="viz-head"><div><span class="viz-eyebrow">Cross-model comparison</span><h2>White-box vs. surrogate vs. transfer ASR</h2><p>Measured flip rates with exact numerator/denominator counts on identical evaluation rows.</p></div><span class="evidence-status measured">Replay of recorded artifact</span></div>${svgHtml}${svgHtml ? legend : ''}${readout}${honestNote}${fallback}</section>`;
  }
  function renderSourceHashes(sourceHashes) {
    if (sourceHashes == null) return '';
    if (typeof sourceHashes === 'string') {
      return `<div class="meta-card"><h3>Source code hash</h3><p>${hashSpan(sourceHashes)}</p></div>`;
    }
    if (typeof sourceHashes !== 'object') return '';
    const entries = Object.entries(sourceHashes);
    if (!entries.length) return '';
    const rows = entries.map(([name, hash]) => `<tr><td dir="ltr">${esc(name)}</td><td>${hashSpan(hash)}</td></tr>`).join('');
    return `<div class="table-wrap" tabindex="0" role="region" aria-label="Source code hashes"><table><caption>Source code hashes</caption><thead><tr><th scope="col">File</th><th scope="col">SHA-256</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }
  function renderReport(report) {
    const identity = report.identity, source = identity.transfer_source;
    const rows = report.results.map(row => {
      const t = row.transfer;
      const result = (mode, subject, m, outcomes) => {
        const attacked = m ? `${esc(m.attacked_correct)}/${esc(m.samples)}` : 'Pending / unavailable';
        const asrText = m ? esc(asr(m)) : 'Pending / unavailable';
        const evasion = outcomes ? esc(ratio(outcomes.malware_evasion)) : 'Pending / unavailable';
        const fpi = outcomes ? esc(ratio(outcomes.false_positive_induction)) : 'Pending / unavailable';
        const pre = outcomes ? esc(outcomes.preexisting_errors) : (m ? esc(m.samples - m.clean_correct) : 'Pending / unavailable');
        return `<tr><td><span class="attack-name">${esc(row.attack)}</span>${formatParams(row.parameters)}</td><td>${mode}</td><td>${subject}</td>${pendingCell(attacked)}${pendingCell(asrText)}${pendingCell(evasion)}${pendingCell(fpi)}${pendingCell(pre)}</tr>`;
      };
      return result('White-box','Target',row.metrics,row.outcomes) + (t ? result('Surrogate white-box','Source',t.source_metrics,t.source_outcomes) : '') + result('Black-box transfer','Target',t?.target_metrics,t?.target_outcomes);
    }).join('');
    const constraint = report.constraint || {};
    const rawProvenance = JSON.stringify({identity,constraint:report.constraint,generated_at:report.generated_at,source_sha256:report.source_sha256},null,2);
    const sourceHashCard = typeof report.source_sha256 === 'string' ? renderSourceHashes(report.source_sha256) : '';
    const sourceHashTable = report.source_sha256 && typeof report.source_sha256 === 'object' ? renderSourceHashes(report.source_sha256) : '';
    const metaGrid = `<div class="meta-grid"><div class="meta-card"><h3>Snapshot identity</h3><p>${esc(report.experiment_stage || 'frozen_baseline')} · ${esc(identity.dataset || '—')}</p><p class="meta">Model: ${esc(identity.model_version || '—')} · ${esc(identity.split || '—')} · ${esc(identity.cohort || '—')}</p>${report.generated_at ? `<p class="meta" dir="ltr">${esc(report.generated_at)}</p>` : ''}</div><div class="meta-card"><h3>Constraint policy</h3><p>${esc(constraint.status || 'Not recorded')}</p><p class="meta">Problem-space validated: ${esc(constraint.problem_space_validated === true ? 'Yes' : 'No')}</p></div><div class="meta-card"><h3>Security review</h3><p>${esc(constraint.security_review || 'Not recorded / unverified')}</p>${constraint.reviewer ? `<p class="meta">${esc(constraint.reviewer)}</p>` : ''}</div>${sourceHashCard}</div>${sourceHashTable}`;
    const flowHtml = renderTransferFlowSvg(report);
    const compareHtml = source ? renderTransferComparisonChart(report) : '';
    return `${flowHtml}${compareHtml}<section class="panel"><h2>Attacker knowledge and provenance</h2><p>${source ? 'Source gradients only; no target feedback during crafting. Public true labels. All rows retained, with no target-based filtering.' : 'White-box target gradients. Transfer has not been measured in this snapshot.'}</p><p>${esc(report.experiment_stage || 'frozen_baseline')} · ${esc(identity.split)} · ${esc(identity.cohort)} · ${identity.samples} samples · seed ${esc(identity.seed)} · threshold ${identity.threshold}</p><p>Constraint review: ${esc(constraint.security_review || 'Not recorded / unverified')}</p><details><summary>Model, cohort and policy provenance</summary><dl class="provenance" dir="ltr"><dt>Target SHA-256</dt><dd>${esc(identity.model_sha256)}</dd><dt>Source SHA-256</dt><dd>${source ? esc(source.model_sha256) : 'Pending / unavailable'}</dd><dt>Dataset manifest SHA-256</dt><dd>${esc(identity.manifest_sha256)}</dd><dt>Cohort SHA-256</dt><dd>${esc(identity.indices_sha256)}</dd><dt>Policy SHA-256</dt><dd>${esc(identity.constraint_sha256)}</dd><dt>Preprocessing SHA-256</dt><dd>${esc(identity.preprocessing_sha256)}</dd></dl>${metaGrid}<details class="json-disclosure"><summary>View raw JSON</summary><pre tabindex="0" lang="en">${esc(rawProvenance)}</pre></details></details></section>
    <section class="panel"><h2>White-box and black-box results</h2>${source ? '' : '<p class="evidence-status pending">Transfer results pending</p>'}<p>Feature changes do not establish a valid executable modification or preserved behavior.</p><p>Correct / all rows; ASR numerator / clean-correct denominator. Class-specific rates use class-specific clean-correct denominators.</p><p class="scroll-hint">Scroll the table horizontally to view all columns.</p><div class="table-wrap" tabindex="0" role="region" aria-label="White-box and black-box results"><table><caption>White-box and black-box results</caption><thead><tr><th scope="col">Attack and parameters</th><th scope="col">Knowledge</th><th scope="col">Model</th><th scope="col">Attacked correct</th><th scope="col">ASR</th><th scope="col">Malware evasion</th><th scope="col">False-positive induction</th><th scope="col">Preexisting errors</th></tr></thead><tbody>${rows}</tbody></table></div></section>
    ${source ? `<section class="panel"><h2>Conditional transfer</h2>${report.results.map(row => `<p><span class="attack-name">${esc(row.attack)}</span> ${formatParams(row.parameters)} · <bdi>${esc(ratio(row.transfer?.conditional_transfer))}</bdi></p><details><summary>Transferred sample digest</summary><code>${esc(row.transfer?.candidate_sha256 ?? 'Pending / unavailable')}</code></details>`).join('')}<p>Selected case studies are available in the research overview when recorded.</p></section>` : `<section class="callout empty-state"><p class="evidence-status pending">Transfer results pending</p><p>Recorded white-box results are not black-box evidence.</p></section>`}`;
  }
  function renderMappings(context, language='en') {
    return context.mappings.map(mapping => `<article><h3>${esc(mapping.attacks.join(' / '))} · ${mapping.mode === 'transfer' ? 'Black-box transfer' : 'White-box'}</h3><p dir="ltr">${esc(mapping.atlas.join(', '))} · ${esc(mapping.owasp.join(', '))}</p><p>${esc(language === 'ar' ? mapping.rationale_ar : mapping.rationale_en)}</p></article>`).join('') + context.references.map(ref => {
      // Only same known authoritative HTTPS hosts; never insert artifact-selected URLs.
      let url; try { url = new URL(ref.url); } catch (_) { return ''; }
      if (url.protocol !== 'https:' || url.hostname !== 'github.com' || url.username || url.password) return '';
      return `<p><a href="${esc(url.href)}" rel="noopener noreferrer">${esc(ref.name)} · ${esc(ref.version)}</a> · <code>${esc(ref.revision)}</code></p>`;
    }).join('') + '<p>OWASP ML07 transfer learning is not adversarial-example transfer. ATLAS evasion intent does not establish executable evasion.</p>';
  }
  if (typeof module !== 'undefined') module.exports = {renderReport,renderMappings,ratio,renderTransferFlowSvg,renderTransferComparisonChart};
  if (typeof document === 'undefined') return;
  const get = id => document.getElementById(id);
  let reports = [], context = null, request = 0;
  function render() {
    const report = reports[Number(get('transfer-experiment').value)];
    const container = get('transfer-content');
    container.innerHTML = report ? renderReport(report) : shared.emptyState('No measured results available. Missing evidence is not a zero success rate.', 'callout empty-state');
    if (typeof viz?.wireDetailReadout === 'function') viz.wireDetailReadout(container);
    get('transfer-mappings').innerHTML = context ? renderMappings(context,document.documentElement.lang) : 'Threat mappings unavailable.';
  }
  async function load() {
    const token = ++request;
    const refresh = get('transfer-refresh'), select = get('transfer-experiment');
    refresh.disabled = true;
    select.disabled = true;
    shared.setBusy('transfer-refresh', true);
    shared.setBusy('transfer-content', true);
    reports = []; context = null; render();
    get('transfer-state').textContent = 'Loading measured results…';
    try {
      const results = await Promise.allSettled([
        shared.fetchJson('/v1/attacks'),
        shared.fetchJson('/v1/threat-context'),
      ]);
      if (token !== request) return;
      const attacks = results[0].status === 'fulfilled' ? results[0].value : null;
      if (attacks && !Array.isArray(attacks.experiments)) throw Error('Malformed response');
      reports = attacks?.experiments || [];
      context = results[1].status === 'fulfilled' ? results[1].value : null;
      if (context && (!Array.isArray(context.mappings) || !Array.isArray(context.references))) throw Error('Malformed context');
      const expOptions = reports.map((r, i) => {
        const option = document.createElement('option');
        option.value = String(i);
        option.textContent = `${r.identity.dataset} · ${r.compatibility_id.slice(0, 12)} · ${r.generated_at}`;
        return option;
      });
      select.replaceChildren(...expOptions);
      const transferIdx = reports.findIndex(r => Boolean(r.identity?.transfer_source));
      select.value = transferIdx >= 0 ? String(transferIdx) : '0';
      select.disabled = !reports.length;
      get('transfer-state').textContent = !attacks ? 'Could not load results. Use refresh to retry.' : `Completed snapshots: ${reports.length}. Invalid reports excluded: ${attacks.unavailable_reports || 0}.${attacks.truncated ? ' The list is bounded; not all reports are shown.' : ''}`;
      render();
    } catch (_) {
      if (token !== request) return;
      reports = []; context = null; render();
      const state = get('transfer-state');
      const retry = document.createElement('button');
      retry.id = 'transfer-retry';
      retry.type = 'button';
      retry.textContent = 'Retry';
      retry.onclick = () => { retry.disabled = true; load(); };
      state.replaceChildren(
        document.createTextNode('Could not load results. Use refresh to retry. '),
        retry
      );
    } finally {
      if (token === request) {
        refresh.disabled = false;
        shared.setBusy('transfer-refresh', false);
        shared.setBusy('transfer-content', false);
      }
    }
  }
  get('transfer-refresh').onclick = load;
  get('transfer-experiment').onchange = render;
  document.addEventListener('arsm-language',render);
  load();
})();
