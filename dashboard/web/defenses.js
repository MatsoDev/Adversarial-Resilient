'use strict';
(() => {
  const shared = (typeof window !== 'undefined' && window.ARSM_COMMON) ||
    (typeof require === 'function' ? require('./common.js') : null);
  const esc = shared.esc;
  const pct = shared.pct;
  const num = shared.number;
  const emptyVisual = shared.emptyImage;

  const shortHash = value => {
    if (value == null || value === '') return 'Unavailable';
    const text = String(value);
    return text.length > 16 ? `${text.slice(0, 12)}…` : text;
  };

  const TYPE_LABELS = {
    replayed_phase1: ['Replayed (Phase 1)', 'defense-badge-replayed'],
    adaptive_policy: ['Adaptive (fresh)', 'defense-badge-adaptive'],
    held_out_cw_l2: ['Held-out CW-L2', 'defense-badge-heldout'],
    stress_check_unconstrained: ['Unconstrained L∞ stress', 'defense-badge-stress'],
  };

  function typeBadge(evalType) {
    const [label, cls] = TYPE_LABELS[evalType] || [String(evalType || '—'), ''];
    return `<span class="defense-badge ${esc(cls)}">${esc(label)}</span>`;
  }

  function formatParams(params) {
    if (!params || typeof params !== 'object') return '—';
    const parts = Object.entries(params)
      .filter(([key, value]) => !(key === 'random_start' && value === false) && value != null)
      .map(([key, value]) => `${key}=${value}`);
    return parts.length ? `<span dir="ltr">${esc(parts.join(', '))}</span>` : '—';
  }

  function formatConfusion(matrix) {
    if (!Array.isArray(matrix) || matrix.length !== 2) return 'Unavailable';
    const [[tn, fp], [fn, tp]] = matrix;
    return `<span dir="ltr">TN=${esc(tn)}, FP=${esc(fp)}, FN=${esc(fn)}, TP=${esc(tp)}</span>`;
  }

  function formatNorms(meanNorms) {
    if (!meanNorms || typeof meanNorms !== 'object') return 'Unavailable';
    return `<span dir="ltr">L0=${esc(num(meanNorms.L0, 2))} / L2=${esc(num(meanNorms.L2, 4))} / L∞=${esc(num(meanNorms.Linf, 4))}</span>`;
  }

  function renderDelta(baseAcc, hardAcc) {
    if (!Number.isFinite(baseAcc) || !Number.isFinite(hardAcc)) return 'Unavailable';
    const pp = (hardAcc - baseAcc) * 100;
    const sign = pp > 0 ? '+' : '';
    const cls = pp > 0.001 ? 'defense-delta-pos' : pp < -0.001 ? 'defense-delta-neg' : '';
    return `<span class="${cls}" dir="ltr">${sign}${pp.toFixed(2)} pp</span>`;
  }

  function renderAttackRows(rows) {
    if (!rows.length) {
      return '<tr><td colspan="7">No recorded evaluations in this section.</td></tr>';
    }
    return rows.map(row => {
      const m = row.metrics || {};
      const cls = row.classification || {};
      const asrText = m.attack_success_rate == null
        ? 'Unavailable'
        : `${esc(pct(m.attack_success_rate))} (${esc(m.successful_attacks)}/${esc(m.asr_denominator)})`;
      return `<tr>
        <td>${esc(row.model)}</td>
        <td><span class="attack-name">${esc(row.attack)}</span><br>${formatParams(row.parameters)}</td>
        <td>${typeBadge(row.evaluation_type)}</td>
        <td dir="ltr">${esc(pct(m.attacked_accuracy))} (${esc(m.attacked_correct)}/${esc(m.samples)})</td>
        <td dir="ltr">${asrText}</td>
        <td dir="ltr">${esc(pct(cls.false_positive_rate))}</td>
        <td>${formatNorms(m.mean_norms)}</td>
      </tr>`;
    }).join('');
  }

  function renderDefenseReport(report) {
    const protocol = report.protocol || {};
    const models = report.models || {};
    const modelEntries = Object.entries(models);
    const evals = Array.isArray(report.evaluations) ? report.evaluations : [];
    const stress = Array.isArray(report.stress_checks) ? report.stress_checks : [];
    const training = report.training || {};
    const runtime = report.runtime || {};

    const policyRows = evals.filter(row => row.evaluation_type !== 'clean');
    const baselineInfo = models.cpu_candidate_v1 || modelEntries[0]?.[1];
    const hardenedInfo = models.hardened_v1 || modelEntries[1]?.[1];

    const stageLabel = report.evidence_stage === 'candidate_exploratory'
      ? 'Candidate / exploratory (M1 blocked < 93% freeze gate)'
      : 'Frozen baseline';

    const banner = `<section class="panel defense-banner">
      <h2>Provenance and gate status</h2>
      <p><strong>${esc(stageLabel)}</strong> · Baseline frozen: <strong>${report.baseline_frozen ? 'Yes' : 'No'}</strong></p>
      ${report.candidate_reason ? `<p>${esc(report.candidate_reason)}</p>` : ''}
      <p class="kicker">Leakage guard: <span dir="ltr">${esc(protocol.leakage_guard || '—')}</span> · Phase 1 val .npz used in training: <strong>${protocol.phase1_val_npz_used_in_training ? 'Yes' : 'No'}</strong></p>
    </section>`;

    const kpis = baselineInfo && hardenedInfo ? `<div class="defense-kpi-grid">
      <div class="defense-kpi">
        <span class="defense-kpi-label">Baseline clean acc (n=${esc(protocol.cohort_size)})</span>
        <span class="defense-kpi-value" dir="ltr">${esc(pct(baselineInfo.clean_metrics?.accuracy))}</span>
        <p class="defense-kpi-note">Benign FPR: ${esc(pct(baselineInfo.clean_metrics?.false_positive_rate))}</p>
      </div>
      <div class="defense-kpi">
        <span class="defense-kpi-label">Hardened clean acc (n=${esc(protocol.cohort_size)})</span>
        <span class="defense-kpi-value" dir="ltr">${esc(pct(hardenedInfo.clean_metrics?.accuracy))}</span>
        <p class="defense-kpi-note">Δ vs baseline: ${renderDelta(baselineInfo.clean_metrics?.accuracy, hardenedInfo.clean_metrics?.accuracy)}</p>
      </div>
      <div class="defense-kpi">
        <span class="defense-kpi-label">Hardened benign FPR</span>
        <span class="defense-kpi-value" dir="ltr">${esc(pct(hardenedInfo.clean_metrics?.false_positive_rate))}</span>
        <p class="defense-kpi-note">Δ vs baseline: ${renderDelta(baselineInfo.clean_metrics?.false_positive_rate, hardenedInfo.clean_metrics?.false_positive_rate)}</p>
      </div>
      <div class="defense-kpi">
        <span class="defense-kpi-label">Training runtime (CPU)</span>
        <span class="defense-kpi-value" dir="ltr">${esc(num(training.training_seconds, 1))}s</span>
        <p class="defense-kpi-note">Total pipeline: ${esc(num(runtime.total_seconds, 1))}s</p>
      </div>
    </div>` : '';

    const protocolPanel = `<section class="panel">
      <h2>Locked protocol summary</h2>
      <dl class="defense-protocol-grid">
        <div class="defense-protocol-item"><dt>Protocol ID</dt><dd>${esc(protocol.id || report.protocol_id)}</dd></div>
        <div class="defense-protocol-item"><dt>Cohort</dt><dd>${esc(protocol.split)} / ${esc(protocol.cohort)} (n=${esc(protocol.cohort_size)}, seed=${esc(protocol.seed)})</dd></div>
        <div class="defense-protocol-item"><dt>Cohort SHA-256</dt><dd title="${esc(protocol.cohort_indices_sha256 || '')}">${esc(shortHash(protocol.cohort_indices_sha256))}</dd></div>
        <div class="defense-protocol-item"><dt>Epsilons (L∞)</dt><dd>${esc((protocol.epsilons || []).join(', '))}</dd></div>
        <div class="defense-protocol-item"><dt>Policy SHA-256</dt><dd title="${esc(protocol.policy_sha256 || '')}">${esc(shortHash(protocol.policy_sha256))} (${esc(protocol.policy_feature_count)} scalar features)</dd></div>
        <div class="defense-protocol-item"><dt>Problem-space validated</dt><dd>${protocol.policy_problem_space_validated ? 'Yes' : 'No (feature-space only)'}</dd></div>
      </dl>
    </section>`;

    const modelRows = modelEntries.map(([key, info]) => {
      const m = info.clean_metrics || {};
      return `<tr>
        <td><strong dir="ltr">${esc(key)}</strong><br><span class="meta">${esc(info.architecture)} · ${esc(info.role || info.model_version)}</span></td>
        <td dir="ltr">${esc(pct(m.accuracy))}</td>
        <td dir="ltr">${esc(pct(m.precision))}</td>
        <td dir="ltr">${esc(pct(m.recall))}</td>
        <td dir="ltr">${esc(pct(m.f1))}</td>
        <td dir="ltr">${esc(pct(m.false_positive_rate))}</td>
        <td>${formatConfusion(m.confusion_matrix)}</td>
      </tr>`;
    }).join('');

    const cleanPanel = `<section class="panel">
      <h2>Clean operating-validation metrics (n=${esc(protocol.cohort_size)})</h2>
      <div class="table-wrap" tabindex="0" role="region" aria-label="Clean metrics table">
        <table>
          <caption>Clean classification metrics on the locked cohort</caption>
          <thead>
            <tr>
              <th scope="col">Model</th>
              <th scope="col">Accuracy</th>
              <th scope="col">Precision</th>
              <th scope="col">Recall</th>
              <th scope="col">F1</th>
              <th scope="col">FPR</th>
              <th scope="col">Confusion matrix</th>
            </tr>
          </thead>
          <tbody>${modelRows}</tbody>
        </table>
      </div>
    </section>`;

    const attackPanel = `<section class="panel">
      <h2>Replayed vs adaptive policy-constrained attacks</h2>
      <p>Every row enforces the reviewed 18-feature scalar policy. <strong>Replayed (Phase 1)</strong> inputs were crafted on the baseline model; <strong>Adaptive (fresh)</strong> and <strong>Held-out CW-L2</strong> optimize directly against <code>hardened_v1</code>.</p>
      <div class="table-wrap" tabindex="0" role="region" aria-label="Policy-constrained defense evaluations">
        <table>
          <caption>Replayed and adaptive attack comparison</caption>
          <thead>
            <tr>
              <th scope="col">Model</th>
              <th scope="col">Attack / parameters</th>
              <th scope="col">Evaluation type</th>
              <th scope="col">Robust acc</th>
              <th scope="col">Conditional ASR</th>
              <th scope="col">FPR</th>
              <th scope="col">Mean norms</th>
            </tr>
          </thead>
          <tbody>${renderAttackRows(policyRows)}</tbody>
        </table>
      </div>
    </section>`;

    const stressPanel = stress.length ? `<section class="panel">
      <h2>Diagnostic unconstrained L∞ stress check</h2>
      <p>Probes all 2,381 standardized features with batched FGSM and PGD-10. This diagnostic check is <strong>not</strong> policy-constrained and <strong>not</strong> a problem-space PE attack; it is strictly separated from the primary protocol table above.</p>
      <div class="table-wrap" tabindex="0" role="region" aria-label="Diagnostic unconstrained stress check">
        <table>
          <caption>Unconstrained standardized L∞ stress check</caption>
          <thead>
            <tr>
              <th scope="col">Model</th>
              <th scope="col">Attack / parameters</th>
              <th scope="col">Scope</th>
              <th scope="col">Robust acc</th>
              <th scope="col">Conditional ASR</th>
              <th scope="col">FPR</th>
              <th scope="col">Mean norms</th>
            </tr>
          </thead>
          <tbody>${renderAttackRows(stress)}</tbody>
        </table>
      </div>
    </section>` : '';

    const historyRows = Array.isArray(training.history) ? training.history.map(ep => `<tr>
      <td dir="ltr">${esc(ep.epoch)}</td>
      <td dir="ltr">${esc(num(ep.epsilon, 4))}</td>
      <td dir="ltr">${esc(num(ep.train_loss, 4))}</td>
      <td dir="ltr">${ep.val_accuracy == null ? 'Unavailable' : esc(pct(ep.val_accuracy))}</td>
      <td dir="ltr">${ep.val_fpr == null ? 'Unavailable' : esc(pct(ep.val_fpr))}</td>
      <td dir="ltr">${esc(num(ep.epoch_seconds, 1))}s</td>
    </tr>`).join('') : '';

    const trainingPanel = `<section class="panel">
      <h2>Training metadata</h2>
      <dl class="defense-protocol-grid">
        <div class="defense-protocol-item"><dt>Method</dt><dd>${esc(training.method || '—')}</dd></div>
        <div class="defense-protocol-item"><dt>Constraint mode</dt><dd>${esc(training.constraint_mode || '—')}</dd></div>
        <div class="defense-protocol-item"><dt>Clean ratio</dt><dd>${esc(training.clean_ratio ?? '—')}</dd></div>
        <div class="defense-protocol-item"><dt>PGD steps</dt><dd>${esc(training.pgd_steps ?? '—')}</dd></div>
        <div class="defense-protocol-item"><dt>ε schedule</dt><dd>${esc((training.eps_schedule || []).join(' → '))}</dd></div>
        <div class="defense-protocol-item"><dt>Train rows</dt><dd>${esc(training.train_rows ?? '—')} (${esc(training.epochs ?? '—')} epochs)</dd></div>
      </dl>
      ${historyRows ? `<details class="defense-training-history"><summary>Per-epoch training history</summary>
        <div class="table-wrap" tabindex="0" role="region" aria-label="Per-epoch training history">
          <table>
            <caption>Training history (disjoint monitor subset)</caption>
            <thead><tr><th scope="col">Epoch</th><th scope="col">ε</th><th scope="col">Train loss</th><th scope="col">Monitor acc</th><th scope="col">Monitor FPR</th><th scope="col">Duration</th></tr></thead>
            <tbody>${historyRows}</tbody>
          </table>
        </div>
      </details>` : ''}
      ${Array.isArray(report.notes) && report.notes.length ? `<ul class="defense-note-list">${report.notes.map(n => `<li>${esc(n)}</li>`).join('')}</ul>` : ''}
    </section>`;

    const figurePanel = `<section class="panel" id="defense-figure-panel" hidden>
      <h2>Measured robustness figure</h2>
      <figure class="defense-figure">
        <img id="defense-figure-img" alt="Sprint 9 adversarial training comparison chart">
        <figcaption>Generated from the committed measured defense report on the locked 256-row operating-validation cohort.</figcaption>
      </figure>
    </section>`;

    return banner + kpis + protocolPanel + cleanPanel + attackPanel + stressPanel + figurePanel + trainingPanel;
  }

  if (typeof module !== 'undefined') module.exports = {renderDefenseReport, typeBadge};
  if (typeof document === 'undefined') return;

  const get = id => document.getElementById(id);
  let reports = [];
  let request = 0;

  async function loadFigure() {
    const panel = get('defense-figure-panel');
    const img = get('defense-figure-img');
    if (!panel || !img) return;
    try {
      const fig = await shared.fetchJson('/v1/figures/sprint9_adv_training', {timeoutMs: 8000});
      if (typeof fig.png_base64 === 'string' && fig.png_base64.length > 0) {
        img.src = `data:image/png;base64,${fig.png_base64}`;
        panel.hidden = false;
      }
    } catch (_) {
      panel.hidden = true;
    }
  }

  function render() {
    const select = get('defense-snapshot');
    const report = reports[Number(select?.value || 0)];
    const target = get('defense-content');
    if (!target) return;
    target.innerHTML = report
      ? renderDefenseReport(report)
      : `<section class="callout empty-state">${emptyVisual}<p>No completed defense evaluations recorded yet. Pending Sprint 9 pipeline run.</p></section>`;
    if (report && report.sprint === 9) {
      loadFigure();
    }
  }

  async function load() {
    const token = ++request;
    const refresh = get('defense-refresh');
    const select = get('defense-snapshot');
    if (refresh) refresh.disabled = true;
    if (select) select.disabled = true;
    shared.setBusy('defense-content', true);
    reports = [];
    render();
    get('defense-state').textContent = 'Loading defense evaluations…';
    try {
      const payload = await shared.fetchJson('/v1/defenses');
      if (token !== request) return;
      if (!Array.isArray(payload.defenses)) throw new Error('Malformed defense response');
      reports = payload.defenses;
      if (select) {
        const options = reports.map((r, i) => {
          const opt = document.createElement('option');
          opt.value = String(i);
          opt.textContent = `Sprint ${r.sprint} · ${r.defense} · ${r.evidence_stage} · ${r.generated_at}`;
          return opt;
        });
        select.replaceChildren(...options);
        select.disabled = !reports.length;
      }
      if (reports.length) {
        get('defense-state').textContent = `Completed defense snapshots: ${reports.length}. Invalid reports excluded: ${payload.unavailable_reports || 0}.${payload.truncated ? ' The list is bounded; not all reports are shown.' : ''}`;
      } else {
        get('defense-state').textContent = `Results pending. ${payload.pending_reason || ''}`.trim();
      }
      render();
    } catch (_) {
      if (token !== request) return;
      const state = get('defense-state');
      const retry = document.createElement('button');
      retry.id = 'defense-retry';
      retry.type = 'button';
      retry.textContent = 'Retry';
      retry.onclick = () => { retry.disabled = true; load(); };
      state.replaceChildren(
        document.createTextNode('Could not load defense results. Use refresh to retry. '),
        retry
      );
    } finally {
      if (token === request) {
        if (refresh) refresh.disabled = false;
        shared.setBusy('defense-content', false);
      }
    }
  }

  get('defense-refresh').onclick = load;
  get('defense-snapshot').onchange = render;
  load();
})();
