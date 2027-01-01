'use strict';
(() => {
  const shared = (typeof window !== 'undefined' && window.ARSM_COMMON) ||
    (typeof require === 'function' ? require('./common.js') : null);
  const esc = shared.esc;
  const pct = shared.pct;
  const num = shared.number;

  const getViz = () => (typeof window !== 'undefined' && window.ARSM_VIZ) || null;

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

  const SIM_CONFIG_ORDER = [
    'undefended_baseline',
    'adv_trained_only',
    'distilled_only',
    'ensemble_only',
    'sanitizer_only_nodae',
    'detector_only',
    'full_stacked_nodae',
    'full_stacked_dae',
  ];

  const SIM_CONFIG_LABELS = {
    undefended_baseline: '1. Undefended baseline (cpu_candidate_v1)',
    adv_trained_only: '2. Adversarial training only (hardened_v1)',
    distilled_only: '3. Defensive distillation only (T=20)',
    ensemble_only: '4. 3-model ensemble only (majority vote)',
    sanitizer_only_nodae: '5. Sanitizer only (no DAE)',
    detector_only: '6. Detector only (alerting)',
    full_stacked_nodae: '7. Full stacked (no DAE)',
    full_stacked_dae: '8. Full stacked (+DAE)',
    fail_closed_fault: 'Illustrative fault: detector unavailable',
  };

  const STAGE_LABELS = {
    sanitizer: 'Sanitizer',
    detector: 'Detector',
    classifier: 'Classifier',
    ensemble: 'Ensemble vote',
    result_engine: 'Result engine',
  };

  const TM_META = [
    ['policy_pgd_eps0p1', 'Policy-constrained PGD-10 (ε=0.10)', 'Policy PGD-10'],
    ['unconstrained_pgd_eps0p1', 'Diagnostic unconstrained PGD-10 (ε=0.10)', 'Unconstrained PGD-10'],
    ['unconstrained_fgsm_eps0p1', 'Diagnostic unconstrained FGSM (ε=0.10)', 'Unconstrained FGSM'],
  ];

  const SPRINT_FIGURES = {
    9: [
      {id: 'sprint9_policy_protocol', caption: 'Baseline vs. adversarially trained detector (18-feature policy protocol)'},
      {id: 'sprint9_linf_stress', caption: 'Accuracy under unconstrained L∞ attacks (diagnostic stress test)'},
    ],
    10: [
      {id: 'sprint10_model_families', caption: 'Clean performance and robustness by model family', wide: true},
      {id: 'sprint10_transfer_heatmap', caption: 'Attack transfer within the ensemble (PGD-10, ε = 0.10)'},
      {id: 'sprint10_distillation', caption: 'Attack success against distilled models (T = 20 → 1)'},
    ],
    11: [
      {id: 'sprint11_sanitizer_clean_accuracy', caption: 'Clean accuracy with input sanitization'},
      {id: 'sprint11_bpda_robustness', caption: 'Robust accuracy under sanitizer-aware BPDA'},
    ],
    12: [
      {id: 'sprint12_ablation_accuracy', caption: 'Accuracy across the eight defense configurations', wide: true},
      {id: 'sprint12_ablation_fpr', caption: 'False alarms on benign files'},
      {id: 'sprint12_replay_vs_adaptive', caption: 'Replayed vs. adaptive attacks'},
      {id: 'sprint12_adaptive_gap', caption: 'Robustness overstated by non-adaptive evaluation'},
      {id: 'sprint12_cnn_transfer', caption: 'Accuracy under cross-family transfer attack'},
    ],
  };

  function renderFiguresPanel(sprint) {
    const items = SPRINT_FIGURES[Number(sprint)];
    if (!Array.isArray(items) || !items.length) return '';
    const cards = items.map(item =>
      `<figure class="figure-card${item.wide ? ' is-wide' : ''}" data-figure-id="${esc(item.id)}" data-figure-alt="${esc(item.caption)}"><div class="figure-slot loading">Loading figure…</div><figcaption>${esc(item.caption)}</figcaption></figure>`
    ).join('');
    return `<section class="panel defense-figures-panel"><h2>Published figures</h2><div class="figure-grid">${cards}</div></section>`;
  }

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

  function renderDelta(baseAcc, hardAcc, {lowerIsBetter = false} = {}) {
    if (!Number.isFinite(baseAcc) || !Number.isFinite(hardAcc)) return 'Unavailable';
    const pp = (hardAcc - baseAcc) * 100;
    const sign = pp > 0 ? '+' : '';
    const effective = lowerIsBetter ? -pp : pp;
    const cls = effective > 0.001 ? 'defense-delta-pos' : effective < -0.001 ? 'defense-delta-neg' : '';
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

  function tmHeatLevel(asr) {
    if (!Number.isFinite(asr)) return 0;
    if (asr < 0.1) return 0;
    if (asr < 0.3) return 1;
    if (asr < 0.55) return 2;
    if (asr < 0.8) return 3;
    return 4;
  }

  function renderTransferMatrixBlock(title, tm, options = {}) {
    if (!tm || !Array.isArray(tm.sources) || !Array.isArray(tm.targets) || !Array.isArray(tm.matrix)) {
      return '';
    }
    const interactive = Boolean(options.interactive);
    const headerCells = tm.targets.map(t => `<th scope="col" dir="ltr">${esc(t)}</th>`).join('');
    const bodyRows = tm.sources.map((src, rIdx) => {
      const rowCells = (tm.matrix[rIdx] || []).map((cell, cIdx) => {
        if (!cell || cell.status !== 'measured') {
          return '<td class="defense-tm-cell-na">n/a (non-differentiable)</td>';
        }
        const target = tm.targets[cIdx] || '—';
        const cls = cell.is_white_box ? 'defense-tm-cell-wb' : 'defense-tm-cell-tr';
        const tag = cell.is_white_box ? 'WB' : 'TR';
        const asr = cell.attack_success_rate == null ? '—' : pct(cell.attack_success_rate);
        const acc = cell.attacked_accuracy == null ? '—' : pct(cell.attacked_accuracy);
        const heat = tmHeatLevel(Number(cell.attack_success_rate));
        const detail = `${src} → ${target} (${tag === 'WB' ? 'white-box' : 'transfer'}): ${asr} conditional ASR, ${acc} robust accuracy`;
        const inner = `${esc(asr)} ASR<span class="defense-tm-tag">${tag}</span><br><span class="meta">acc ${esc(acc)}</span>`;
        if (interactive) {
          return `<td class="${cls}" data-tm-heat="${heat}" dir="ltr"><button type="button" class="defense-tm-btn" data-detail="${esc(detail)}" aria-label="${esc(detail)}">${inner}</button></td>`;
        }
        return `<td class="${cls}" data-tm-heat="${heat}" dir="ltr">${inner}</td>`;
      }).join('');
      return `<tr><th scope="row" dir="ltr">${esc(src)}</th>${rowCells}</tr>`;
    }).join('');
    const scopeLabel = tm.scope === 'policy_scalar'
      ? '18-feature scalar policy'
      : 'Diagnostic unconstrained L∞';
    return `<div class="defense-tm-block">
      <h3>${esc(title)}</h3>
      <p class="kicker">${esc(scopeLabel)} · ${esc(tm.attack)} ε=${esc(tm.epsilon)}${tm.iterations > 1 ? `, i=${esc(tm.iterations)}` : ''}</p>
      <div class="table-wrap" tabindex="0" role="region" aria-label="${esc(title)}">
        <table class="defense-transfer-table">
          <caption>Rows are attack sources; columns are targets (WB = white-box, TR = transferred)</caption>
          <thead><tr><th scope="col">Source \\ Target</th>${headerCells}</tr></thead>
          <tbody>${bodyRows}</tbody>
        </table>
      </div>
    </div>`;
  }

  function renderEnsembleSection(ensemble, transferMatrices, activeMatrixKey) {
    if (!ensemble && !transferMatrices) return '';
    const viz = getViz();
    let html = '';
    if (ensemble) {
      const members = Array.isArray(ensemble.members) ? ensemble.members : [];
      const ag = ensemble.clean_agreement || {};
      const memberRows = members.map(m => `<tr>
        <td><strong dir="ltr">${esc(m.name)}</strong></td>
        <td dir="ltr">${esc(m.architecture)}</td>
        <td>${m.differentiable ? 'Yes (gradients available)' : 'No (tree-based; target only)'}</td>
        <td dir="ltr">${esc(m.source_bundle || '—')}</td>
      </tr>`).join('');

      const voteItems = [
        {key: 'unanimous_0', label: '0/3 votes (unanimous benign)', colorClass: 'viz-fill-success'},
        {key: 'split_1_of_3', label: '1/3 votes (split, benign maj.)', colorClass: 'viz-fill-c1'},
        {key: 'split_2_of_3', label: '2/3 votes (split, malware maj.)', colorClass: 'viz-fill-warning'},
        {key: 'unanimous_3', label: '3/3 votes (unanimous malware)', colorClass: 'viz-fill-error'},
      ].map(item => ({
        label: item.label,
        value: Number(ag[item.key]),
        colorClass: item.colorClass,
        valueLabel: Number.isFinite(Number(ag[item.key])) ? `${ag[item.key]} rows` : '—',
        detail: `${item.label}: ${ag[item.key]} of 256 clean samples (discrete vote fraction, not a calibrated probability)`,
      })).filter(item => Number.isFinite(item.value));

      const agreementChart = viz?.buildHorizontalBarSvg && voteItems.length
        ? `<div class="viz-panel" data-viz-scope>
            <div class="viz-head">
              <div>
                <span class="viz-eyebrow">Clean agreement breakdown (n=256)</span>
                <h3>Hard vote distribution across 3 ensemble members</h3>
              </div>
              <span class="evidence-status measured">Measured artifact</span>
            </div>
            ${viz.buildHorizontalBarSvg({
              items: voteItems,
              xLabel: 'Clean operating-validation samples (count)',
              formatVal: v => String(Math.round(v)),
              ariaLabel: 'Ensemble clean vote agreement breakdown (not a calibrated probability)',
              uid: 'ens-agree',
            })}
            <p class="point-detail" data-viz-detail role="status" aria-live="polite">Focus or hover a bar to inspect exact vote counts. Hard vote fraction is not a calibrated probability.</p>
          </div>`
        : '';

      html += `<section class="panel">
        <h2>Diverse 3-model ensemble: votes vs probabilities</h2>
        <div class="defense-semantics-note">
          <strong>Important distinction:</strong> Hard majority voting produces discrete class votes (<code>0</code> or <code>1</code>) and a discrete <code>vote_fraction</code> (<code>0</code>, <code>1/3</code>, <code>2/3</code>, <code>1</code>). It is <strong>not</strong> a calibrated probability. Soft averaging computes the unweighted mean of heterogeneous member probabilities (also uncalibrated across model families).
        </div>
        <dl class="defense-protocol-grid">
          <div class="defense-protocol-item"><dt>Hard vote rule</dt><dd>${esc(ensemble.hard_vote_rule || 'majority')}</dd></div>
          <div class="defense-protocol-item"><dt>Soft average rule</dt><dd>${esc(ensemble.soft_average_rule || 'mean')}</dd></div>
          <div class="defense-protocol-item"><dt>Clean disagreement (n=256)</dt><dd>${ag.disagreement_rate == null ? '—' : esc(pct(ag.disagreement_rate))} (split 1/3: ${esc(ag.split_1_of_3 ?? '—')}, split 2/3: ${esc(ag.split_2_of_3 ?? '—')})</dd></div>
          <div class="defense-protocol-item"><dt>Unanimous predictions</dt><dd>0/3: ${esc(ag.unanimous_0 ?? '—')} · 3/3: ${esc(ag.unanimous_3 ?? '—')}</dd></div>
        </dl>
        ${agreementChart}
        ${memberRows ? `<div class="table-wrap" tabindex="0" role="region" aria-label="Ensemble member composition">
          <table>
            <caption>Ensemble members trained on distinct EMBER train subsets</caption>
            <thead><tr><th scope="col">Member</th><th scope="col">Architecture</th><th scope="col">Differentiable</th><th scope="col">Local bundle</th></tr></thead>
            <tbody>${memberRows}</tbody>
          </table>
        </div>` : ''}
      </section>`;
    }
    if (transferMatrices && typeof transferMatrices === 'object') {
      const available = TM_META.filter(([key]) => transferMatrices[key] && typeof transferMatrices[key] === 'object');
      if (available.length) {
        const defaultKey = available.some(([key]) => key === 'unconstrained_pgd_eps0p1')
          ? 'unconstrained_pgd_eps0p1'
          : available[0][0];
        const chosenKey = available.some(([key]) => key === activeMatrixKey) ? activeMatrixKey : defaultKey;
        const activeEntry = available.find(([key]) => key === chosenKey) || available[0];
        const otherEntries = available.filter(([key]) => key !== activeEntry[0]);

        const switcherHtml = available.length > 1
          ? `<div class="defense-toggle-bar" role="group" aria-label="Select transfer matrix">
              ${available.map(([key, , shortLabel]) => `<button type="button" class="defense-toggle-btn" data-tm-key="${esc(key)}" aria-pressed="${key === activeEntry[0] ? 'true' : 'false'}">${esc(shortLabel)}</button>`).join('')}
            </div>`
          : '';

        const legendHtml = `<div class="defense-tm-legend" aria-label="ASR intensity scale">
          <span>Conditional ASR intensity:</span>
          <span><span class="defense-tm-swatch is-0" aria-hidden="true"></span> &lt;10%</span>
          <span><span class="defense-tm-swatch is-1" aria-hidden="true"></span> 10–30%</span>
          <span><span class="defense-tm-swatch is-2" aria-hidden="true"></span> 30–55%</span>
          <span><span class="defense-tm-swatch is-3" aria-hidden="true"></span> 55–80%</span>
          <span><span class="defense-tm-swatch is-4" aria-hidden="true"></span> ≥80%</span>
        </div>`;

        const activeBlock = renderTransferMatrixBlock(activeEntry[1], transferMatrices[activeEntry[0]], {interactive: true});
        const otherBlocks = otherEntries
          .map(([key, title]) => renderTransferMatrixBlock(title, transferMatrices[key], {interactive: false}))
          .filter(Boolean)
          .join('');

        html += `<section class="panel" data-viz-scope>
          <h2>3×3 intra-ensemble transferability matrix</h2>
          <p>White-box attacks are crafted on each differentiable member (<code>hardened_mlp</code>, <code>tabular_cnn</code>) and replayed against all three members including non-differentiable <code>hist_gbdt</code>. Because gradient trees do not expose white-box input gradients, the <code>hist_gbdt</code> source row is explicitly marked <strong>n/a (non-differentiable)</strong> rather than zero.</p>
          ${switcherHtml}
          ${activeBlock}
          ${legendHtml}
          <p class="point-detail" data-viz-detail role="status" aria-live="polite">Focus or click any measured matrix cell to inspect white-box vs transfer ASR and robust accuracy.</p>
          ${otherBlocks ? `<details class="viz-fallback-details"><summary>Other recorded 3×3 matrices (${otherEntries.length})</summary><div class="defense-tm-grid">${otherBlocks}</div></details>` : ''}
        </section>`;
      }
    }
    return html;
  }

  function renderDistillationSection(dist) {
    if (!dist || typeof dist !== 'object') return '';
    const viz = getViz();
    const gradStats = dist.gradient_stats && typeof dist.gradient_stats === 'object'
      ? Object.entries(dist.gradient_stats)
      : [];
    const probes = dist.logit_cw_l2_probes && typeof dist.logit_cw_l2_probes === 'object'
      ? Object.entries(dist.logit_cw_l2_probes)
      : [];
    const rescaled = Array.isArray(dist.student_rescaled_T20_pgd_stress)
      ? dist.student_rescaled_T20_pgd_stress
      : [];
    const soft = dist.soft_target_stats || {};

    const gradItems = gradStats.map(([label, st], idx) => ({
      label,
      value: Number(st.mean_grad_l2),
      colorClass: label.includes('T20') ? 'viz-fill-warning' : `viz-fill-c${idx % 4}`,
      valueLabel: num(st.mean_grad_l2, 4),
      detail: `${label} (T=${st.temperature}): mean ||∇x||₂ = ${num(st.mean_grad_l2, 6)}, median = ${num(st.median_grad_l2, 6)}`,
    })).filter(it => Number.isFinite(it.value));

    const gradChart = viz?.buildHorizontalBarSvg && gradItems.length
      ? `<div class="viz-panel" data-viz-scope>
          <div class="viz-head">
            <div>
              <span class="viz-eyebrow">Vanishing-gradient diagnostic</span>
              <h3>Mean input-gradient L2 norm (teacher vs distilled student)</h3>
            </div>
            <span class="evidence-status measured">Measured artifact</span>
          </div>
          ${viz.buildHorizontalBarSvg({
            items: gradItems,
            xLabel: 'Mean ||∇x||₂ (clean locked cohort)',
            formatVal: v => v.toFixed(2),
            ariaLabel: 'Distillation mean input gradient L2 norm comparison',
            uid: 'dist-grad',
          })}
          <p class="point-detail" data-viz-detail role="status" aria-live="polite">Compare distilled student gradient magnitudes at T=20 vs T=1 to see softmax-induced masking.</p>
        </div>`
      : '';

    const gradRows = gradStats.map(([label, st]) => `<tr>
      <td dir="ltr">${esc(label)}</td>
      <td dir="ltr">${esc(num(st.temperature, 1))}</td>
      <td dir="ltr">${esc(num(st.mean_grad_l2, 6))}</td>
      <td dir="ltr">${esc(num(st.median_grad_l2, 6))}</td>
      <td dir="ltr">${esc(pct(st.frac_below_1e6))}</td>
      <td dir="ltr">${esc(pct(st.frac_below_1e10))}</td>
    </tr>`).join('');

    const probeRows = probes.map(([label, pr]) => {
      const m = pr.metrics || {};
      const cls = pr.classification || {};
      return `<tr>
        <td dir="ltr">${esc(label)}</td>
        <td dir="ltr">${esc(pct(m.attacked_accuracy))} (${esc(m.attacked_correct)}/${esc(m.samples)})</td>
        <td dir="ltr">${m.attack_success_rate == null ? 'Unavailable' : `${esc(pct(m.attack_success_rate))} (${esc(m.successful_attacks)}/${esc(m.asr_denominator)})`}</td>
        <td dir="ltr">${esc(pct(cls.false_positive_rate))}</td>
        <td>${formatNorms(m.mean_norms)}</td>
      </tr>`;
    }).join('');

    const rescaledRows = rescaled.length ? renderAttackRows(rescaled) : '';

    return `<section class="panel">
      <h2>Defensive distillation: temperature and CW-L2 diagnostic</h2>
      <p>Teacher <code>TabularMLP</code> trained on hard labels and distilled into an identical student at temperature <strong>T=${esc(dist.train_temperature)}</strong>, then evaluated at inference temperature <strong>T=${esc(dist.inference_temperature)}</strong>. Diagnostic checks below test whether high-temperature distillation masks <code>T=1</code> cross-entropy gradients while remaining vulnerable to raw logit-space CW-L2.</p>
      <dl class="defense-protocol-grid">
        <div class="defense-protocol-item"><dt>Train temperature</dt><dd>T=${esc(dist.train_temperature)}</dd></div>
        <div class="defense-protocol-item"><dt>Inference temperature</dt><dd>T=${esc(dist.inference_temperature)}</dd></div>
        <div class="defense-protocol-item"><dt>Soft target mean ± std</dt><dd>${esc(num(soft.mean, 4))} ± ${esc(num(soft.std, 4))}</dd></div>
        <div class="defense-protocol-item"><dt>Soft target range</dt><dd>${esc(num(soft.min, 4))} – ${esc(num(soft.max, 4))}</dd></div>
      </dl>
      ${gradChart}
      ${gradRows ? `<h3 class="defense-subtable-title">Input-gradient L2 norm statistics (vanishing-gradient check)</h3>
        <div class="table-wrap" tabindex="0" role="region" aria-label="Gradient norm diagnostics">
          <table>
            <caption>Cross-entropy input gradient magnitudes on clean locked cohort</caption>
            <thead><tr><th scope="col">Model / eval T</th><th scope="col">T</th><th scope="col">Mean ||∇x||₂</th><th scope="col">Median ||∇x||₂</th><th scope="col">&lt; 1e-6</th><th scope="col">&lt; 1e-10</th></tr></thead>
            <tbody>${gradRows}</tbody>
          </table>
        </div>` : ''}
      ${probeRows ? `<h3 class="defense-subtable-title">Diagnostic unconstrained logit-margin CW-L2 probe</h3>
        <div class="table-wrap" tabindex="0" role="region" aria-label="Unconstrained logit CW-L2 probe">
          <table>
            <caption>Raw logit-space CW-L2 probe (bypasses softmax saturation; diagnostic only)</caption>
            <thead><tr><th scope="col">Model</th><th scope="col">Robust acc</th><th scope="col">Conditional ASR</th><th scope="col">FPR</th><th scope="col">Mean norms</th></tr></thead>
            <tbody>${probeRows}</tbody>
          </table>
        </div>` : ''}
      ${rescaledRows ? `<h3 class="defense-subtable-title">Temperature-rescaled student stress check (T=${esc(dist.train_temperature)})</h3>
        <div class="table-wrap" tabindex="0" role="region" aria-label="Temperature-rescaled student stress check">
          <table>
            <caption>PGD/FGSM run at training temperature T to bypass inference-time gradient scaling</caption>
            <thead><tr><th scope="col">Model</th><th scope="col">Attack / parameters</th><th scope="col">Scope</th><th scope="col">Robust acc</th><th scope="col">Conditional ASR</th><th scope="col">FPR</th><th scope="col">Mean norms</th></tr></thead>
            <tbody>${rescaledRows}</tbody>
          </table>
        </div>` : ''}
    </section>`;
  }

  function renderSanitizerDetectorSection(sanitizer, detector, adaptiveBpda) {
    if (!sanitizer && !detector && !Array.isArray(adaptiveBpda)) return '';
    const viz = getViz();
    let html = '';

    const catBadge = category => {
      const map = {
        seen_linf_box: ['Seen L∞', 'defense-cat-seen'],
        policy_scalar_18feat: ['18-feat policy', 'defense-cat-policy'],
        unseen_attack_family: ['Unseen CW-L2', 'defense-cat-unseen'],
        unseen_transfer_source: ['Unseen transfer', 'defense-cat-unseen'],
        adaptive_sanitizer_aware: ['Adaptive BPDA', 'defense-cat-adaptive'],
      };
      const [label, cls] = map[category] || [String(category || '—'), ''];
      return `<span class="defense-badge ${esc(cls)}">${esc(label)}</span>`;
    };

    if (sanitizer && typeof sanitizer === 'object') {
      const nodae = sanitizer.clean_shift_summary_nodae || {};
      const full = sanitizer.clean_shift_summary_full || {};
      html += `<section class="panel">
        <h2>Input sanitizer summary</h2>
        <p>Version <code dir="ltr">${esc(sanitizer.version)}</code> · stages: <code dir="ltr">${esc((sanitizer.stages || []).join(' → '))}</code> · fitted strictly on <strong>${esc(sanitizer.fit_rows)}</strong> clean train rows (${esc(num(sanitizer.fit_seconds, 1))}s).</p>
        <div class="table-wrap" tabindex="0" role="region" aria-label="Sanitizer clean input shift summary">
          <table>
            <caption>Perturbation introduced by sanitization on the clean 256-row operating-validation cohort</caption>
            <thead>
              <tr>
                <th scope="col">Configuration</th>
                <th scope="col">Changed features (mean / max)</th>
                <th scope="col">L2 shift (mean / max)</th>
                <th scope="col">L∞ shift (mean / max)</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>Clip + IQR clamp + Squeeze (no DAE)</td>
                <td dir="ltr">${esc(num(nodae.changed_feature_count_mean, 1))} / ${esc(nodae.changed_feature_count_max ?? '—')}</td>
                <td dir="ltr">${esc(num(nodae.l2_shift_mean, 3))} / ${esc(num(nodae.l2_shift_max, 3))}</td>
                <td dir="ltr">${esc(num(nodae.linf_shift_mean, 3))} / ${esc(num(nodae.linf_shift_max, 3))}</td>
              </tr>
              <tr>
                <td>Clip + IQR clamp + Squeeze + DAE</td>
                <td dir="ltr">${esc(num(full.changed_feature_count_mean, 1))} / ${esc(full.changed_feature_count_max ?? '—')}</td>
                <td dir="ltr">${esc(num(full.l2_shift_mean, 3))} / ${esc(num(full.l2_shift_max, 3))}</td>
                <td dir="ltr">${esc(num(full.linf_shift_mean, 3))} / ${esc(num(full.linf_shift_max, 3))}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>`;
    }

    if (detector && typeof detector === 'object') {
      const advisory = detector.advisory || 'An adversarial alert does not prove malware.';
      const rows = Array.isArray(detector.evaluations) ? detector.evaluations : [];
      const rowHtml = rows.map(r => {
        const ab = r.ablations || {};
        const nodae = ab.nodae_sanitizer_only || {};
        const clf = ab.dae_plus_classifier || {};
        return `<tr>
          <td><span class="attack-name">${esc(r.attack)}</span></td>
          <td>${catBadge(r.category)}</td>
          <td dir="ltr">${esc(num(r.roc_auc, 3))}</td>
          <td dir="ltr">${esc(pct(r.tpr))}</td>
          <td dir="ltr">${esc(pct(r.fpr))}</td>
          <td dir="ltr">${nodae.roc_auc == null ? '—' : `${esc(num(nodae.roc_auc, 3))} / ${esc(pct(nodae.tpr))}`}</td>
          <td dir="ltr">${clf.roc_auc == null ? '—' : `${esc(num(clf.roc_auc, 3))} / ${esc(pct(clf.tpr))}`}</td>
        </tr>`;
      }).join('');

      const rocItems = rows.map((r, idx) => {
        const isPolicy = r.category === 'policy_scalar_18feat';
        const isUnseen = r.category === 'unseen_attack_family' || r.category === 'unseen_transfer_source';
        const isBpda = r.category === 'adaptive_sanitizer_aware';
        const suffix = r.parameters?.epsilon != null ? ` ε=${r.parameters.epsilon}` : '';
        const baseName = `${r.attack}${suffix}${isPolicy ? ' (policy)' : ''}`;
        const label = rows.filter(x => x.attack === r.attack && x.category === r.category).length > 1 && !suffix
          ? `${baseName} #${idx + 1}`
          : baseName;
        return {
          label,
          value: Number(r.roc_auc),
          pattern: isPolicy ? 'hatch-1' : '',
          colorClass: isPolicy ? 'viz-fill-c1' : isBpda ? 'viz-fill-c4' : isUnseen ? 'viz-fill-c3' : 'viz-fill-c0',
          valueLabel: num(r.roc_auc, 3),
          detail: `${label} [${r.category}]: ROC-AUC ${num(r.roc_auc, 3)}, TPR ${pct(r.tpr)}, Clean FPR ${pct(r.fpr)}`,
        };
      }).filter(it => Number.isFinite(it.value));

      const rocChart = viz?.buildHorizontalBarSvg && rocItems.length
        ? `<div class="viz-panel" data-viz-scope>
            <div class="viz-head">
              <div>
                <span class="viz-eyebrow">Detector sensitivity gap</span>
                <h3>Standalone detector ROC-AUC across seen, unseen, BPDA, and 18-feature policy attacks</h3>
              </div>
              <span class="evidence-status measured">Measured artifact</span>
            </div>
            ${viz.buildHorizontalBarSvg({
              items: rocItems,
              maxVal: 1.05,
              xLabel: 'ROC-AUC (0.50 = random chance, 1.00 = perfect separation)',
              refLine: {value: 0.5, label: 'Random chance (0.50)', muted: true},
              formatVal: v => v.toFixed(2),
              ariaLabel: 'Standalone detector ROC-AUC across attack categories',
              uid: 'det-roc',
            })}
            <p class="point-detail" data-viz-detail role="status" aria-live="polite">Notice the hatched 18-feature scalar policy bars clustering near 0.50 (blind spot) versus dense perturbations near 1.000.</p>
          </div>`
        : '';

      html += `<section class="panel">
        <h2>Standalone adversarial detector: seen vs unseen attacks</h2>
        <div class="defense-semantics-note">
          <span class="defense-advisory-badge">Alert ≠ Malware</span>
          <strong> ${esc(advisory)}</strong> Unavailable detectors always report <code>detector_status: "unavailable"</code> and <code>detector_alert: null</code> (never <code>"clean"</code> or <code>false</code>).
        </div>
        <dl class="defense-protocol-grid">
          <div class="defense-protocol-item"><dt>Version / mode</dt><dd>${esc(detector.version)} · ${esc(detector.feature_mode)}</dd></div>
          <div class="defense-protocol-item"><dt>Threshold (cal FPR)</dt><dd>${esc(num(detector.threshold, 4))} (${esc(pct(detector.calibration_fpr))} vs target ${esc(pct(detector.target_fpr))})</dd></div>
          <div class="defense-protocol-item"><dt>Features</dt><dd>${esc(detector.feature_count)} residual / bound stats</dd></div>
          <div class="defense-protocol-item"><dt>Calibration TPR</dt><dd>${esc(pct(detector.calibration_tpr))}</dd></div>
        </dl>
        ${rocChart}
        ${rowHtml ? `<div class="table-wrap" tabindex="0" role="region" aria-label="Standalone detector evaluation across seen and unseen attacks">
          <table>
            <caption>Primary standalone detector (sanitizer_only + DAE) compared against non-DAE and classifier-assisted ablations</caption>
            <thead>
              <tr>
                <th scope="col">Attack</th>
                <th scope="col">Category</th>
                <th scope="col">ROC-AUC</th>
                <th scope="col">TPR</th>
                <th scope="col">Clean FPR</th>
                <th scope="col">No-DAE (AUC / TPR)</th>
                <th scope="col">+Classifier (AUC / TPR)</th>
              </tr>
            </thead>
            <tbody>${rowHtml}</tbody>
          </table>
        </div>` : ''}
      </section>`;
    }

    if (Array.isArray(adaptiveBpda) && adaptiveBpda.length) {
      const bpdaHtml = adaptiveBpda.map(row => {
        const m = row.metrics || {};
        return `<tr>
          <td dir="ltr">${esc(row.model)}</td>
          <td><span class="attack-name">${esc(row.attack)}</span></td>
          <td dir="ltr">${esc(pct(row.non_adaptive_attacked_accuracy))}</td>
          <td dir="ltr">${esc(pct(m.attacked_accuracy))} (${esc(m.attacked_correct)}/${esc(m.samples)})</td>
          <td dir="ltr">${m.attack_success_rate == null ? 'Unavailable' : esc(pct(m.attack_success_rate))}</td>
          <td dir="ltr">${esc(num(row.detector_roc_auc, 3))} / ${esc(pct(row.detector_tpr))}</td>
        </tr>`;
      }).join('');
      html += `<section class="panel">
        <h2>Sanitizer-aware adaptive attack (BPDA-PGD-10, ε=0.10)</h2>
        <p>Evaluates straight-through Backward Pass Differentiable Approximation (forward uses exact <code>S(x)</code>; backward treats <code>∂S/∂x ≈ I</code>) directly against <code>sanitizer → classifier</code>. Diagnostic unconstrained L∞ check.</p>
        <div class="table-wrap" tabindex="0" role="region" aria-label="BPDA adaptive attack results">
          <table>
            <caption>Non-adaptive vs adaptive BPDA-PGD-10 robust accuracy and detector bypass rate</caption>
            <thead>
              <tr>
                <th scope="col">Pipeline</th>
                <th scope="col">Attack</th>
                <th scope="col">Non-adaptive acc</th>
                <th scope="col">Adaptive BPDA acc</th>
                <th scope="col">Adaptive ASR</th>
                <th scope="col">Detector (AUC / TPR)</th>
              </tr>
            </thead>
            <tbody>${bpdaHtml}</tbody>
          </table>
        </div>
      </section>`;
    }
    return html;
  }

  function orderedBenchmarkKeys(benchmarks) {
    if (!benchmarks || typeof benchmarks !== 'object') return [];
    const present = Object.keys(benchmarks);
    const ordered = SIM_CONFIG_ORDER.filter(k => present.includes(k));
    const extras = present.filter(k => !ordered.includes(k));
    return [...ordered, ...extras];
  }

  function buildFaultScenario(stages) {
    const stageList = Array.isArray(stages) && stages.length
      ? stages
      : ['sanitizer', 'detector', 'classifier', 'ensemble', 'result_engine'];
    const statuses = stageList.map((stage, idx) => {
      if (stage === 'detector') {
        return {stage, status: 'fault', version: 'detector_v1 (missing)', duration_ms: null, error: 'detector_unavailable'};
      }
      if (idx < stageList.indexOf('detector')) {
        return {stage, status: 'ok', version: stage === 'sanitizer' ? 'sanitizer_v1' : null, duration_ms: null, error: null};
      }
      return {stage, status: 'disabled', version: null, duration_ms: null, error: 'halted_fail_closed'};
    });
    return {
      isFault: true,
      labelCounts: {Benign: 0, Malware: 0, Suspicious: 0, Unavailable: 256},
      durationMs: null,
      stageStatuses: statuses,
    };
  }

  function renderVerdictBars(counts) {
    const items = [
      ['Benign', 'is-benign'],
      ['Malware', 'is-malware'],
      ['Suspicious', 'is-suspicious'],
      ['Unavailable', 'is-unavailable'],
    ];
    const total = items.reduce((sum, [key]) => sum + Math.max(0, Number(counts?.[key]) || 0), 0) || 256;
    const rows = items.map(([key, cls]) => {
      const value = Math.max(0, Number(counts?.[key]) || 0);
      const widthPct = Math.min(100, Math.max(0, (value / total) * 100));
      return `<div class="viz-verdict-row">
        <span>${esc(key)}</span>
        <div class="viz-verdict-track" aria-hidden="true">
          <svg class="defense-verdict-svg" viewBox="0 0 100 12" preserveAspectRatio="none">
            <rect class="defense-verdict-rect ${cls}" x="0" y="0" width="${widthPct.toFixed(2)}" height="12"/>
          </svg>
        </div>
        <span class="defense-verdict-count" dir="ltr">${esc(value)} / ${esc(total)}</span>
      </div>`;
    }).join('');
    return `<div class="viz-verdict-bars" role="group" aria-label="Pipeline verdict distribution">${rows}</div>`;
  }

  function renderPipelineSimulator(pipeline, options = {}) {
    const benchmarks = pipeline.benchmarks && typeof pipeline.benchmarks === 'object' ? pipeline.benchmarks : null;
    const keys = orderedBenchmarkKeys(benchmarks);
    if (!keys.length) return '';

    const defaultConfig = keys.includes('full_stacked_dae') ? 'full_stacked_dae' : keys[0];
    const selectedConfig = options.simConfig === 'fail_closed_fault' || keys.includes(options.simConfig)
      ? options.simConfig
      : defaultConfig;
    const simInput = options.simInput === 'clean' ? 'clean' : 'adv';
    const stages = Array.isArray(pipeline.stages) && pipeline.stages.length
      ? pipeline.stages
      : ['sanitizer', 'detector', 'classifier', 'ensemble', 'result_engine'];

    const isFault = selectedConfig === 'fail_closed_fault';
    const bench = isFault ? null : benchmarks[selectedConfig];
    const scenario = isFault
      ? buildFaultScenario(stages)
      : {
          isFault: false,
          labelCounts: (simInput === 'clean' ? bench?.clean_label_counts : bench?.adv_label_counts) || {},
          durationMs: simInput === 'clean' ? bench?.clean_duration_ms : bench?.adv_duration_ms,
          stageStatuses: Array.isArray(bench?.stage_statuses) ? bench.stage_statuses : [],
        };

    const statusByStage = new Map(scenario.stageStatuses.map(st => [st.stage, st]));
    const trackHtml = stages.map((st, idx) => {
      const info = statusByStage.get(st) || {stage: st, status: 'disabled', version: null, duration_ms: null};
      const state = info.status === 'fault' ? 'fault' : info.status === 'ok' ? 'ok' : 'disabled';
      const durText = Number.isFinite(Number(info.duration_ms))
        ? `${Number(info.duration_ms).toFixed(2)} ms`
        : (state === 'fault' ? 'error' : '—');
      const metaText = info.error
        ? `${info.error}`
        : `${info.version || state} · ${durText}`;
      const card = `<div class="viz-stage-card" role="listitem" data-stage-state="${esc(state)}">
        <span class="viz-stage-index">Stage ${idx + 1}</span>
        <span class="viz-stage-name">${esc(STAGE_LABELS[st] || st)}</span>
        <span class="viz-stage-meta" dir="ltr">${esc(metaText)}</span>
      </div>`;
      return idx < stages.length - 1
        ? `${card}<span class="viz-stage-connector" aria-hidden="true">→</span>`
        : card;
    }).join('');

    const optionHtml = [
      ...keys.map(key => `<option value="${esc(key)}"${key === selectedConfig ? ' selected' : ''}>${esc(SIM_CONFIG_LABELS[key] || key)}</option>`),
      `<option value="fail_closed_fault"${isFault ? ' selected' : ''}>${esc(SIM_CONFIG_LABELS.fail_closed_fault)}</option>`,
    ].join('');

    const statusBadge = isFault
      ? '<span class="evidence-status illustrative">Illustrative fault scenario (fail-closed behavior)</span>'
      : '<span class="evidence-status measured">Replay of recorded artifact</span>';

    const faultNote = isFault
      ? '<p class="defense-sim-fault-note" role="status">Fail-closed behavior: unavailable != clean. When a required stage is unavailable, all 256 rows emit Unavailable (never Benign or clean).</p>'
      : '';

    const fallbackRows = scenario.stageStatuses.map((info, idx) => `<tr>
      <td>Stage ${idx + 1}: ${esc(STAGE_LABELS[info.stage] || info.stage)}</td>
      <td dir="ltr">${esc(info.status)}</td>
      <td dir="ltr">${esc(info.version || '—')}</td>
      <td dir="ltr">${Number.isFinite(Number(info.duration_ms)) ? `${Number(info.duration_ms).toFixed(3)} ms` : '—'}</td>
      <td dir="ltr">${esc(info.error || '—')}</td>
    </tr>`).join('');

    return `<div class="viz-panel viz-pipeline-sim" aria-label="5-stage defense pipeline inspector">
      <div class="viz-head">
        <div>
          <span class="viz-eyebrow">5-stage pipeline inspector</span>
          <h3>Measured stage execution and fail-closed verdicts</h3>
        </div>
        ${statusBadge}
      </div>
      <div class="defense-sim-controls">
        <div class="defense-sim-select-wrap">
          <label for="defense-sim-config">Pipeline configuration</label>
          <select id="defense-sim-config">${optionHtml}</select>
        </div>
        <div class="viz-toolbar-group" role="group" aria-label="Input cohort">
          <button type="button" class="defense-toggle-btn" data-sim-input="clean" aria-pressed="${simInput === 'clean' ? 'true' : 'false'}"${isFault ? ' disabled' : ''}>Clean (n=256)</button>
          <button type="button" class="defense-toggle-btn" data-sim-input="adv" aria-pressed="${simInput === 'adv' ? 'true' : 'false'}"${isFault ? ' disabled' : ''}>Adversarial PGD-10 (ε=0.10)</button>
        </div>
        <span class="defense-sim-meta" dir="ltr">${scenario.durationMs != null ? `Total batch: ${Number(scenario.durationMs).toFixed(2)} ms (${(Number(scenario.durationMs) / 256).toFixed(3)} ms/row)` : 'Simulated fault path (fail-closed)'}</span>
      </div>
      <div class="viz-pipeline-track" role="list" aria-label="Integrated defense pipeline stages">${trackHtml}</div>
      ${faultNote}
      ${renderVerdictBars(scenario.labelCounts)}
      <details class="viz-fallback-details">
        <summary>Exact stage statuses &amp; durations table</summary>
        <div class="table-wrap" tabindex="0" role="region" aria-label="Stage execution statuses">
          <table>
            <caption>Recorded stage execution details (${esc(selectedConfig)})</caption>
            <thead><tr><th scope="col">Stage</th><th scope="col">Status</th><th scope="col">Version</th><th scope="col">Duration</th><th scope="col">Error</th></tr></thead>
            <tbody>${fallbackRows}</tbody>
          </table>
        </div>
      </details>
    </div>`;
  }

  function renderPipelineSection(pipeline, checkpoint, options = {}) {
    if (!pipeline && !checkpoint) return '';
    let html = '';
    if (pipeline && typeof pipeline === 'object') {
      const stages = Array.isArray(pipeline.stages) ? pipeline.stages : [];
      const labels = Array.isArray(pipeline.final_labels) ? pipeline.final_labels : ['Malware', 'Benign', 'Suspicious', 'Unavailable'];
      const simulatorHtml = renderPipelineSimulator(pipeline, options);
      const staticFlowHtml = stages.map((st, idx) => {
        const card = `<div class="defense-stage-card"><span class="defense-stage-index">Stage ${idx + 1}</span><span class="defense-stage-name">${esc(STAGE_LABELS[st] || st)}</span></div>`;
        return idx < stages.length - 1
          ? `${card}<span class="defense-stage-arrow" aria-hidden="true">→</span>`
          : card;
      }).join('');
      const advisory = pipeline.advisory || 'An adversarial alert does not prove malware.';
      html += `<section class="panel">
        <h2>Integrated defense pipeline</h2>
        <p>Ordered execution with fail-closed stage integrity (<code>${esc(pipeline.failure_mode || 'fail_closed_unavailable')}</code>). If any enabled stage fails or is unavailable, the pipeline emits <strong>Unavailable</strong> — never a clean prediction.</p>
        ${simulatorHtml || `<div class="defense-pipeline-flow" role="list" aria-label="Integrated defense pipeline stages">${staticFlowHtml}</div>`}
        <div class="defense-semantics-note">
          <span class="defense-advisory-badge">Alert ≠ Malware</span>
          <strong> ${esc(advisory)}</strong> Output verdicts: <code>${esc(labels.join(' / '))}</code>. <code>Suspicious</code> marks a benign-classified sample with an active adversarial detector alert without flipping <code>classifier_verdict</code>.
        </div>
        <p class="kicker">Milestone M4 report: <a href="research.html?report=comparison-v1">Comparison Report v1</a></p>
      </section>`;
    }
    if (checkpoint && typeof checkpoint === 'object') {
      const targetPct = checkpoint.target_robust_accuracy == null ? '91.00%' : pct(checkpoint.target_robust_accuracy);
      const polMet = checkpoint.primary_policy_met ? 'Met' : 'Below target';
      const linfMet = checkpoint.diagnostic_linf_met ? 'Met' : 'Below target';
      html += `<section class="panel">
        <h2>Milestone M4 checkpoint (${esc(targetPct)} target)</h2>
        <div class="defense-checkpoint-grid">
          <div class="defense-checkpoint-box">
            <strong>Primary 18-feature scalar policy</strong>
            <span>${esc(polMet)} · best: <code dir="ltr">${esc(checkpoint.primary_policy_best_id || '—')}</code> (${esc(pct(checkpoint.primary_policy_best_acc))})</span>
          </div>
          <div class="defense-checkpoint-box">
            <strong>Diagnostic unconstrained L∞ PGD-10 (ε=0.10)</strong>
            <span>${esc(linfMet)} · best: <code dir="ltr">${esc(checkpoint.diagnostic_linf_best_id || '—')}</code> (${esc(pct(checkpoint.diagnostic_linf_best_acc))})</span>
          </div>
          <div class="defense-checkpoint-box">
            <strong>Full stacked pipelines (L∞ / BPDA)</strong>
            <span>no-DAE: <strong dir="ltr">${esc(pct(checkpoint.stacked_nodae_linf_acc))}</strong> · +DAE: <strong dir="ltr">${esc(pct(checkpoint.stacked_dae_linf_acc))}</strong></span>
          </div>
        </div>
        ${checkpoint.recommendation ? `<p>${esc(checkpoint.recommendation)}</p>` : ''}
      </section>`;
    }
    return html;
  }

  function computeParetoIds(points, minimizeX) {
    const valid = points.filter(p => Number.isFinite(p.x) && Number.isFinite(p.y));
    const frontier = [];
    for (const candidate of valid) {
      const dominated = valid.some(other => {
        if (other.id === candidate.id) return false;
        const betterOrEqualX = minimizeX ? other.x <= candidate.x : other.x >= candidate.x;
        const betterOrEqualY = other.y >= candidate.y;
        const strictlyBetter = (minimizeX ? other.x < candidate.x : other.x > candidate.x) || other.y > candidate.y;
        return betterOrEqualX && betterOrEqualY && strictlyBetter;
      });
      if (!dominated) frontier.push(candidate.id);
    }
    return frontier;
  }

  function renderAblationSection(ablation, mode, paretoAxis) {
    if (!Array.isArray(ablation) || !ablation.length) return '';
    const viz = getViz();
    const viewMode = mode === 'non_adaptive' ? 'non_adaptive' : 'adaptive';
    const isAdapt = viewMode === 'adaptive';
    const axis = paretoAxis === 'fpr' || paretoAxis === 'latency' ? paretoAxis : 'clean';

    let chartsHtml = '';
    if (viz?.buildParetoScatterSvg) {
      const axisMeta = {
        clean: {
          label: 'Clean accuracy (higher is better)',
          field: 'clean_accuracy',
          minimizeX: false,
          xMin: Math.min(0.70, ...ablation.map(r => Number(r.clean_accuracy) || 0.70)),
          xMax: Math.max(0.95, ...ablation.map(r => Number(r.clean_accuracy) || 0.95)),
          formatX: v => `${(v * 100).toFixed(0)}%`,
        },
        fpr: {
          label: 'Benign FPR (lower is better)',
          field: 'benign_fpr',
          minimizeX: true,
          xMin: 0,
          xMax: Math.max(0.60, ...ablation.map(r => Number(r.benign_fpr) || 0)) * 1.05,
          formatX: v => `${(v * 100).toFixed(0)}%`,
        },
        latency: {
          label: 'Pipeline latency ms/sample (lower is better)',
          field: 'pipeline_latency_ms_per_sample',
          minimizeX: true,
          xMin: 0,
          xMax: Math.max(1.25, ...ablation.map(r => Number(r.pipeline_latency_ms_per_sample) || 0)) * 1.1,
          formatX: v => `${v.toFixed(2)}ms`,
        },
      }[axis];

      const roleShapes = {
        baseline: 'square',
        single_defense: 'circle',
        stacked_pipeline: 'diamond',
      };
      const roleColors = {
        baseline: 'viz-fill-c0',
        single_defense: 'viz-fill-c1',
        stacked_pipeline: 'viz-fill-c2',
      };

      const cleanLabelLayout = {
        full_stacked_dae: {labelAnchor: 'start', labelOffsetX: 12, labelOffsetY: -12},
        full_stacked_nodae: {labelAnchor: 'end', labelOffsetX: -12, labelOffsetY: 16},
        ensemble_only: {labelAnchor: 'start', labelOffsetX: 12, labelOffsetY: -10},
        adv_trained_only: {labelAnchor: 'start', labelOffsetX: 12, labelOffsetY: 15},
        distilled_only: {labelAnchor: 'end', labelOffsetX: -12, labelOffsetY: 4},
        sanitizer_only_nodae: {labelAnchor: 'end', labelOffsetX: -12, labelOffsetY: 5},
        undefended_baseline: {labelAnchor: 'end', labelOffsetX: -10, labelOffsetY: -46},
        detector_only: {labelAnchor: 'end', labelOffsetX: -10, labelOffsetY: -30},
      };
      const scatterPts = ablation.map((row, idx) => {
        const xVal = Number(row[axisMeta.field]);
        const yVal = Number(row.adaptive_linf_pgd10_acc);
        const shortRaw = String(row.short_label || row.id).replace(/\s+/g, ' ').trim();
        const layout = axis === 'clean' ? (cleanLabelLayout[row.id] || {}) : {};
        return {
          id: row.id,
          label: row.label || row.id,
          shortLabel: shortRaw.length > 24 ? `${shortRaw.slice(0, 22)}…` : shortRaw,
          x: xVal,
          y: yVal,
          shape: roleShapes[row.role] || (idx === 0 ? 'square' : 'circle'),
          colorClass: roleColors[row.role] || `viz-fill-c${idx % 5}`,
          detail: `${row.id}: Clean ${pct(row.clean_accuracy)}, FPR ${pct(row.benign_fpr)}, Adaptive L∞ ${pct(row.adaptive_linf_pgd10_acc)}, Latency ${num(row.pipeline_latency_ms_per_sample, 3)} ms/row`,
          ...layout,
        };
      }).filter(p => Number.isFinite(p.x) && Number.isFinite(p.y));

      const hasAxisData = scatterPts.length > 0;
      const paretoIds = hasAxisData ? computeParetoIds(scatterPts, axisMeta.minimizeX) : [];
      const paretoSvg = hasAxisData ? viz.buildParetoScatterSvg({
        points: scatterPts,
        xLabel: axisMeta.label,
        yLabel: 'Adaptive L∞ PGD-10 acc',
        xMin: axisMeta.xMin,
        xMax: axisMeta.xMax,
        yMin: 0,
        yMax: 1.0,
        refLines: [{axis: 'y', value: 0.91, label: 'M4 target 91%'}],
        paretoIds,
        ariaLabel: `Pareto trade-off: ${axisMeta.label} versus adaptive L-infinity PGD-10 accuracy`,
        formatX: axisMeta.formatX,
        formatY: v => `${(v * 100).toFixed(0)}%`,
      }) : '<p class="kicker">Latency axis data unavailable for this snapshot.</p>';

      chartsHtml += `<div class="viz-panel" data-viz-scope>
        <div class="viz-head">
          <div>
            <span class="viz-eyebrow">Pareto trade-off explorer</span>
            <h3>Robustness vs utility, false positives, and CPU latency</h3>
          </div>
          <span class="evidence-status measured">Measured artifact</span>
        </div>
        <div class="defense-toggle-bar" role="group" aria-label="Pareto X-axis metric">
          <button type="button" class="defense-toggle-btn" data-pareto-axis="clean" aria-pressed="${axis === 'clean' ? 'true' : 'false'}">Clean vs. Adaptive L∞</button>
          <button type="button" class="defense-toggle-btn" data-pareto-axis="fpr" aria-pressed="${axis === 'fpr' ? 'true' : 'false'}">Benign FPR vs. Adaptive L∞</button>
          <button type="button" class="defense-toggle-btn" data-pareto-axis="latency" aria-pressed="${axis === 'latency' ? 'true' : 'false'}">Latency vs. Adaptive L∞</button>
        </div>
        ${paretoSvg}
        <p class="point-detail" data-viz-detail role="status" aria-live="polite">Focus or hover a configuration marker to inspect exact clean, FPR, adaptive L∞, and latency values. Dashed green polyline joins non-dominated Pareto points.</p>
      </div>`;
    }

    if (viz?.buildDumbbellSvg) {
      const dumbbellRows = ablation.map(row => {
        const startVal = Number(row.non_adaptive_linf_pgd10_acc);
        const endVal = Number(row.adaptive_linf_pgd10_acc);
        const diffPp = Number.isFinite(startVal) && Number.isFinite(endVal) ? (endVal - startVal) * 100 : null;
        return {
          label: row.id,
          startVal,
          endVal,
          deltaText: diffPp == null ? '—' : `${diffPp > 0 ? '+' : ''}${diffPp.toFixed(2)} pp`,
          detail: `${row.id}: Non-adaptive replay ${pct(startVal)} → Adaptive fresh ${pct(endVal)} (${diffPp == null ? '—' : `${diffPp > 0 ? '+' : ''}${diffPp.toFixed(2)} pp`})`,
        };
      }).filter(r => Number.isFinite(r.startVal) && Number.isFinite(r.endVal));

      if (dumbbellRows.length) {
        chartsHtml += `<div class="viz-panel" data-viz-scope>
          <div class="viz-head">
            <div>
              <span class="viz-eyebrow">Gradient-masking &amp; adaptive gap</span>
              <h3>Non-adaptive replay vs fresh adaptive L∞ PGD-10 accuracy</h3>
            </div>
            <span class="evidence-status measured">Measured artifact</span>
          </div>
          ${viz.buildDumbbellSvg({
            rows: dumbbellRows,
            xMin: 0,
            xMax: 1,
            xLabel: 'L∞ PGD-10 accuracy (ε=0.10)',
            startLabel: 'Non-adaptive replay',
            endLabel: 'Adaptive (fresh)',
            formatVal: v => `${(v * 100).toFixed(0)}%`,
            ariaLabel: 'Dumbbell chart comparing non-adaptive replay vs adaptive L-infinity PGD-10 accuracy',
          })}
          <p class="point-detail" data-viz-detail role="status" aria-live="polite">Focus or hover any row to inspect the adaptive accuracy drop (e.g., distillation collapse and hardened_v1 gap).</p>
        </div>`;
      }
    }

    const rowsHtml = ablation.map(row => {
      const d = row.deltas || {};
      const polVal = isAdapt ? row.adaptive_policy_pgd10_acc : row.non_adaptive_policy_pgd10_acc;
      const linfVal = isAdapt ? row.adaptive_linf_pgd10_acc : row.non_adaptive_linf_pgd10_acc;
      const detText = row.detector_tpr_pgd10 == null
        ? '—'
        : `TPR ${esc(pct(row.detector_tpr_pgd10))} / FPR ${esc(pct(row.detector_fpr_clean))}`;
      const bpdaText = row.adaptive_bpda_pgd10_acc == null ? '—' : esc(pct(row.adaptive_bpda_pgd10_acc));
      const cleanDelta = d.clean_acc_pp == null ? '' : ` <span class="meta">(${d.clean_acc_pp >= 0 ? '+' : ''}${esc(num(d.clean_acc_pp, 2))} pp)</span>`;
      return `<tr>
        <td><strong dir="ltr">${esc(row.id)}</strong><br><span class="meta">${esc(row.label)}</span></td>
        <td dir="ltr">${esc(pct(row.clean_accuracy))}${cleanDelta}</td>
        <td dir="ltr">${esc(pct(row.benign_fpr))}</td>
        <td dir="ltr">${esc(pct(polVal))}</td>
        <td dir="ltr">${esc(pct(linfVal))}</td>
        <td dir="ltr">${isAdapt ? esc(pct(row.adaptive_cw_l2_logit_acc)) : 'n/a'}</td>
        <td dir="ltr">${isAdapt ? bpdaText : 'n/a'}</td>
        <td dir="ltr">${detText}</td>
      </tr>`;
    }).join('');
    return `<section class="panel" id="defense-ablation-panel">
      <h2>Complete ablation matrix (${esc(ablation.length)} configurations)</h2>
      ${chartsHtml}
      <div class="defense-toggle-bar" role="group" aria-label="Ablation attack mode">
        <button type="button" class="defense-toggle-btn" data-ablation-mode="adaptive" aria-pressed="${isAdapt ? 'true' : 'false'}">Adaptive attacks (fresh + BPDA + CW-L2)</button>
        <button type="button" class="defense-toggle-btn" data-ablation-mode="non_adaptive" aria-pressed="${isAdapt ? 'false' : 'true'}">Non-adaptive replay (baseline crafted)</button>
      </div>
      <p class="kicker">${isAdapt
        ? 'Showing fresh adaptive attacks run directly against each defended configuration (proxy hardened_v1 surrogate for ensembles; straight-through BPDA where sanitized).'
        : 'Showing non-adaptive attacks crafted once on cpu_candidate_v1 and replayed unchanged. Compare against Adaptive mode to expose gradient masking and sanitizer BPDA gaps.'}</p>
      <div class="table-wrap" tabindex="0" role="region" aria-label="Defense ablation matrix">
        <table>
          <caption>Each defense alone and stacked on the locked 256-row operating-validation cohort</caption>
          <thead>
            <tr>
              <th scope="col">Configuration</th>
              <th scope="col">Clean acc (Δ)</th>
              <th scope="col">Benign FPR</th>
              <th scope="col">18-feat policy PGD-10</th>
              <th scope="col">Diag. L∞ PGD-10</th>
              <th scope="col">CW-L2 logit</th>
              <th scope="col">BPDA PGD-10</th>
              <th scope="col">Detector (PGD-10)</th>
            </tr>
          </thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
    </section>`;
  }

  function renderDefenseReport(report, options) {
    const opts = options || {};
    const ablationMode = opts.ablationMode === 'non_adaptive' ? 'non_adaptive' : 'adaptive';
    const paretoAxis = opts.paretoAxis || 'clean';
    const tmKey = opts.tmKey || '';
    const viz = getViz();

    const protocol = report.protocol || {};
    const models = report.models || {};
    const modelEntries = Object.entries(models);
    const evals = Array.isArray(report.evaluations) ? report.evaluations : [];
    const stress = Array.isArray(report.stress_checks) ? report.stress_checks : [];
    const training = report.training || {};
    const runtime = report.runtime || {};

    const policyRows = evals.filter(row => row.evaluation_type !== 'clean');
    const baselineInfo = models.cpu_candidate_v1 || models.undefended_baseline || null;
    const hardenedInfo = models.hardened_v1 || models.full_stacked_nodae || models.adv_trained_only || null;
    const hardenedLabel = models.hardened_v1
      ? `Hardened clean acc (n=${esc(protocol.cohort_size)})`
      : models.full_stacked_nodae
        ? `Stacked no-DAE clean acc (n=${esc(protocol.cohort_size)})`
        : `Hardened clean acc (n=${esc(protocol.cohort_size)})`;
    const hardenedFprLabel = models.hardened_v1
      ? 'Hardened benign FPR'
      : models.full_stacked_nodae
        ? 'Stacked no-DAE benign FPR'
        : 'Hardened benign FPR';

    const stageLabel = report.evidence_stage === 'candidate_exploratory'
      ? 'Candidate / exploratory (M1 blocked < 93% freeze gate)'
      : 'Frozen baseline';

    const banner = '';

    const kpis = baselineInfo && hardenedInfo ? `<div class="defense-kpi-grid">
      <div class="defense-kpi">
        <span class="defense-kpi-label">Baseline clean acc (n=${esc(protocol.cohort_size)})</span>
        <span class="defense-kpi-value" dir="ltr">${esc(pct(baselineInfo.clean_metrics?.accuracy))}</span>
        <p class="defense-kpi-note">Benign FPR: ${esc(pct(baselineInfo.clean_metrics?.false_positive_rate))}</p>
      </div>
      <div class="defense-kpi">
        <span class="defense-kpi-label">${hardenedLabel}</span>
        <span class="defense-kpi-value" dir="ltr">${esc(pct(hardenedInfo.clean_metrics?.accuracy))}</span>
        <p class="defense-kpi-note">Δ vs baseline: ${renderDelta(baselineInfo.clean_metrics?.accuracy, hardenedInfo.clean_metrics?.accuracy)}</p>
      </div>
      <div class="defense-kpi">
        <span class="defense-kpi-label">${hardenedFprLabel}</span>
        <span class="defense-kpi-value" dir="ltr">${esc(pct(hardenedInfo.clean_metrics?.false_positive_rate))}</span>
        <p class="defense-kpi-note">Δ vs baseline: ${renderDelta(baselineInfo.clean_metrics?.false_positive_rate, hardenedInfo.clean_metrics?.false_positive_rate, {lowerIsBetter: true})}</p>
      </div>
      <div class="defense-kpi">
        <span class="defense-kpi-label">Training runtime (CPU)</span>
        <span class="defense-kpi-value" dir="ltr">${training.training_seconds == null ? 'Unavailable' : `${esc(num(training.training_seconds, 1))}s`}</span>
        <p class="defense-kpi-note">Total pipeline: ${runtime.total_seconds == null ? 'Unavailable' : `${esc(num(runtime.total_seconds, 1))}s`}</p>
      </div>
    </div>` : '';

    const protocolPanel = '';

    const modelRows = modelEntries.map(([key, info]) => {
      const m = info.clean_metrics || {};
      const fullOpVal = info.operating_val_accuracy_full == null
        ? ''
        : `<br><span class="meta">full op-val: ${esc(pct(info.operating_val_accuracy_full))}</span>`;
      return `<tr>
        <td><strong dir="ltr">${esc(key)}</strong><br><span class="meta">${esc(info.architecture)} · ${esc(info.role || info.model_version)}</span>${fullOpVal}</td>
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

    const attackTargetText = report.sprint === 10
      ? 'each differentiable model'
      : '<code>hardened_v1</code>';
    const attackPanel = `<section class="panel">
      <h2>Replayed vs adaptive policy-constrained attacks</h2>
      <p>Every row enforces the reviewed 18-feature scalar policy. <strong>Replayed (Phase 1)</strong> inputs were crafted on the baseline model; <strong>Adaptive (fresh)</strong> and <strong>Held-out CW-L2</strong> optimize directly against ${attackTargetText}.</p>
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

    const history = Array.isArray(training.history) ? training.history : [];
    const historyRows = history.map(ep => `<tr>
      <td dir="ltr">${esc(ep.epoch)}</td>
      <td dir="ltr">${esc(num(ep.epsilon, 4))}</td>
      <td dir="ltr">${esc(num(ep.train_loss, 4))}</td>
      <td dir="ltr">${ep.val_accuracy == null ? 'Unavailable' : esc(pct(ep.val_accuracy))}</td>
      <td dir="ltr">${ep.val_fpr == null ? 'Unavailable' : esc(pct(ep.val_fpr))}</td>
      <td dir="ltr">${esc(num(ep.epoch_seconds, 1))}s</td>
    </tr>`).join('');

    const epochChart = viz?.buildTimelineSvg && history.length > 0
      ? `<div class="viz-panel" data-viz-scope>
          <div class="viz-head">
            <div>
              <span class="viz-eyebrow">Madry AT training trajectory</span>
              <h3>Monitor accuracy and benign FPR across epochs</h3>
            </div>
            <span class="evidence-status measured">Measured artifact</span>
          </div>
          ${viz.buildTimelineSvg({
            labels: history.map(ep => `Ep ${ep.epoch} (ε=${ep.epsilon})`),
            series: [
              {name: 'Monitor accuracy', values: history.map(ep => Number(ep.val_accuracy))},
              {name: 'Monitor benign FPR', values: history.map(ep => Number(ep.val_fpr))},
            ],
            yMin: 0,
            yMax: 1,
            yLabel: 'Rate',
            xLabel: 'Epoch / L∞ schedule',
            formatY: v => `${(v * 100).toFixed(0)}%`,
            ariaLabel: 'Madry adversarial training validation accuracy and FPR across epochs',
          })}
          <p class="point-detail" data-viz-detail role="status" aria-live="polite">Focus or hover an epoch marker to inspect exact monitor accuracy and benign FPR.</p>
        </div>`
      : '';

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
      ${epochChart}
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

    const pipelinePanel = renderPipelineSection(report.pipeline, report.checkpoint_m4, opts);
    const ablationPanel = renderAblationSection(report.ablation, ablationMode, paretoAxis);
    const ensemblePanel = renderEnsembleSection(report.ensemble, report.transfer_matrices, tmKey);
    const distillationPanel = renderDistillationSection(report.distillation);
    const sanitizerDetectorPanel = renderSanitizerDetectorSection(
      report.sanitizer,
      report.detector,
      report.adaptive_bpda
    );

    const figuresPanel = renderFiguresPanel(report.sprint);
    return banner + kpis + protocolPanel + pipelinePanel + ablationPanel + cleanPanel + sanitizerDetectorPanel + ensemblePanel + distillationPanel + attackPanel + stressPanel + figuresPanel + trainingPanel;
  }

  function renderLatencyReport(data, activeBatch) {
    if (!data || typeof data !== 'object' || !data.models || typeof data.models !== 'object') {
      return '';
    }
    const viz = getViz();
    const env = data.environment || {};
    const onnx = data.onnx_export || {};
    const proto = data.protocol || {};
    const batchSizes = Array.isArray(proto.batch_sizes) && proto.batch_sizes.length ? proto.batch_sizes : [1, 8, 32];
    const selectedBatch = batchSizes.includes(Number(activeBatch)) ? Number(activeBatch) : batchSizes[0];

    const chartItems = [];
    const rows = [];
    for (const [name, info] of Object.entries(data.models)) {
      if (!info || info.status !== 'benchmarked') {
        rows.push(`<tr><td dir="ltr">${esc(name)}</td><td colspan="6">Unavailable (${esc(info?.reason || 'missing bundle')})</td></tr>`);
        continue;
      }
      const eager = info.latency_ms?.eager_pytorch || {};
      const ts = info.latency_ms?.torchscript || {};
      const selE = eager[String(selectedBatch)] || {};
      const selT = ts[String(selectedBatch)] || {};
      if (Number.isFinite(Number(selE.p50_ms))) {
        chartItems.push({
          label: `${name} · Eager p50`,
          value: Number(selE.p50_ms),
          colorClass: 'viz-fill-c0',
          valueLabel: `${num(selE.p50_ms, 3)} ms`,
          detail: `${name} Eager PyTorch (batch ${selectedBatch}): p50 ${num(selE.p50_ms, 3)} ms, p95 ${num(selE.p95_ms, 3)} ms, p99 ${num(selE.p99_ms, 3)} ms`,
        });
      }
      if (Number.isFinite(Number(selE.p95_ms))) {
        chartItems.push({
          label: `${name} · Eager p95`,
          value: Number(selE.p95_ms),
          colorClass: 'viz-fill-c1',
          pattern: 'hatch-1',
          valueLabel: `${num(selE.p95_ms, 3)} ms`,
          detail: `${name} Eager PyTorch (batch ${selectedBatch}): p95 ${num(selE.p95_ms, 3)} ms, max |Δ logit| = ${info.max_abs_logit_diff ?? '—'}`,
        });
      }
      if (Number.isFinite(Number(selT.p50_ms))) {
        chartItems.push({
          label: `${name} · TorchScript p50`,
          value: Number(selT.p50_ms),
          colorClass: 'viz-fill-c2',
          valueLabel: `${num(selT.p50_ms, 3)} ms`,
          detail: `${name} TorchScript (batch ${selectedBatch}): p50 ${num(selT.p50_ms, 3)} ms, p95 ${num(selT.p95_ms, 3)} ms, throughput ${num(selT.throughput_rows_per_sec, 1)} rows/s`,
        });
      }
      if (Number.isFinite(Number(selT.p95_ms))) {
        chartItems.push({
          label: `${name} · TorchScript p95`,
          value: Number(selT.p95_ms),
          colorClass: 'viz-fill-c3',
          pattern: 'hatch-2',
          valueLabel: `${num(selT.p95_ms, 3)} ms`,
          detail: `${name} TorchScript (batch ${selectedBatch}): p95 ${num(selT.p95_ms, 3)} ms, max |Δ logit| = ${info.max_abs_logit_diff ?? '—'}`,
        });
      }
      for (const bs of batchSizes) {
        const key = String(bs);
        const e = eager[key] || {};
        const t = ts[key] || {};
        rows.push(`<tr>
          <td><strong dir="ltr">${esc(name)}</strong><br><span class="meta">${esc(info.model_version)} · ${esc(info.evidence_stage)}</span></td>
          <td dir="ltr">${esc(bs)}</td>
          <td dir="ltr">${esc(num(e.p50_ms, 3))} / ${esc(num(e.p95_ms, 3))} / ${esc(num(e.p99_ms, 3))}</td>
          <td dir="ltr">${esc(num(t.p50_ms, 3))} / ${esc(num(t.p95_ms, 3))} / ${esc(num(t.p99_ms, 3))}</td>
          <td dir="ltr">${esc(num(t.throughput_rows_per_sec, 1))}</td>
          <td dir="ltr">${esc(info.max_abs_logit_diff ?? '—')} / ${esc(info.max_abs_prob_diff ?? '—')}</td>
          <td>${info.parity_passed ? 'Passed' : 'Failed'}</td>
        </tr>`);
      }
    }
    const onnxLabel = onnx.status === 'skipped_missing_dependency'
      ? 'Skipped (onnx not installed)'
      : esc(onnx.status || 'unavailable');

    const batchToggleHtml = `<div class="defense-toggle-bar" role="group" aria-label="Latency batch size">
      ${batchSizes.map(bs => `<button type="button" class="defense-toggle-btn" data-latency-batch="${esc(bs)}" aria-pressed="${Number(bs) === selectedBatch ? 'true' : 'false'}">Batch ${esc(bs)}</button>`).join('')}
    </div>`;

    const latencyChart = viz?.buildHorizontalBarSvg && chartItems.length
      ? `<div class="viz-panel" data-viz-scope>
          <div class="viz-head">
            <div>
              <span class="viz-eyebrow">Eager PyTorch vs TorchScript</span>
              <h3>CPU forward-pass latency (batch size ${esc(selectedBatch)})</h3>
            </div>
            <span class="evidence-status measured">Measured artifact</span>
          </div>
          ${batchToggleHtml}
          ${viz.buildHorizontalBarSvg({
            items: chartItems,
            xLabel: 'Latency (ms, lower is faster)',
            formatVal: v => `${v.toFixed(2)}`,
            ariaLabel: `CPU latency comparison at batch size ${selectedBatch}`,
            uid: `lat-b${selectedBatch}`,
          })}
          <p class="point-detail" data-viz-detail role="status" aria-live="polite">Focus or hover a bar to inspect exact p50/p95/p99 latency, throughput, and numerical parity (max |Δ logit|).</p>
        </div>`
      : '';

    return `<section class="panel" id="defense-latency-section">
      <h2>Measured CPU inference latency and TorchScript export</h2>
      <p class="kicker">${esc(data.m1_status || 'Candidate / exploratory benchmarks only.')} Environment: <span dir="ltr">${esc(env.device || 'cpu')} · PyTorch ${esc(env.torch_version || '—')} · ${esc(env.torch_num_threads ?? '—')} threads · warmup=${esc(proto.warmup ?? '—')} · iterations=${esc(proto.iterations ?? '—')}</span>. ONNX export: <strong>${onnxLabel}</strong>.</p>
      ${latencyChart}
      <div class="table-wrap" tabindex="0" role="region" aria-label="CPU inference latency benchmark table">
        <table>
          <caption>Eager PyTorch vs TorchScript forward-pass latency (p50 / p95 / p99 ms) and numerical parity</caption>
          <thead>
            <tr>
              <th scope="col">Model bundle</th>
              <th scope="col">Batch</th>
              <th scope="col">Eager p50/p95/p99 (ms)</th>
              <th scope="col">TorchScript p50/p95/p99 (ms)</th>
              <th scope="col">TS throughput (rows/s)</th>
              <th scope="col">Max |Δ logit| / |Δ prob|</th>
              <th scope="col">Parity</th>
            </tr>
          </thead>
          <tbody>${rows.join('') || '<tr><td colspan="7">No latency measurements available.</td></tr>'}</tbody>
        </table>
      </div>
    </section>`;
  }

  if (typeof module !== 'undefined') {
    module.exports = {
      renderDefenseReport,
      renderLatencyReport,
      renderPipelineSection,
      renderAblationSection,
      renderEnsembleSection,
      renderDistillationSection,
      renderSanitizerDetectorSection,
      typeBadge,
    };
  }
  if (typeof document === 'undefined') return;

  const get = id => document.getElementById(id);
  let reports = [];
  let request = 0;
  let ablationMode = 'adaptive';
  let paretoAxis = 'clean';
  let tmKey = '';
  let simConfig = 'full_stacked_dae';
  let simInput = 'adv';
  let lastLatencyPayload = null;
  let latencyBatch = 1;

  function wireVizScopes(root) {
    const viz = getViz();
    if (!root || !viz?.wireDetailReadout) return;
    root.querySelectorAll?.('[data-viz-scope]').forEach(scope => viz.wireDetailReadout(scope));
  }

  function renderLatencyView() {
    const target = get('defense-latency-panel');
    if (!target || !lastLatencyPayload) return;
    target.innerHTML = renderLatencyReport(lastLatencyPayload, latencyBatch);
    target.querySelectorAll('[data-latency-batch]').forEach(btn => {
      btn.addEventListener('click', () => {
        const nextBatch = Number(btn.getAttribute('data-latency-batch'));
        if (Number.isFinite(nextBatch)) {
          latencyBatch = nextBatch;
          renderLatencyView();
        }
      });
    });
    wireVizScopes(target);
  }

  function render() {
    const select = get('defense-snapshot');
    const report = reports[Number(select?.value || 0)];
    const target = get('defense-content');
    if (!target) return;

    target.innerHTML = report
      ? renderDefenseReport(report, {
          ablationMode,
          paretoAxis,
          tmKey,
          simConfig,
          simInput,
        })
      : shared.emptyState('No completed defense evaluations recorded yet.', 'callout empty-state');

    target.querySelectorAll('[data-ablation-mode]').forEach(btn => {
      btn.addEventListener('click', () => {
        const nextMode = btn.getAttribute('data-ablation-mode');
        if (nextMode === 'adaptive' || nextMode === 'non_adaptive') {
          ablationMode = nextMode;
          render();
        }
      });
    });
    target.querySelectorAll('[data-pareto-axis]').forEach(btn => {
      btn.addEventListener('click', () => {
        const nextAxis = btn.getAttribute('data-pareto-axis');
        if (nextAxis === 'clean' || nextAxis === 'fpr' || nextAxis === 'latency') {
          paretoAxis = nextAxis;
          render();
        }
      });
    });
    target.querySelectorAll('[data-tm-key]').forEach(btn => {
      btn.addEventListener('click', () => {
        const nextKey = btn.getAttribute('data-tm-key') || '';
        if (nextKey) {
          tmKey = nextKey;
          render();
        }
      });
    });

    const simSelect = get('defense-sim-config');
    if (simSelect) {
      simSelect.addEventListener('change', event => {
        simConfig = event.target.value;
        render();
      });
    }
    target.querySelectorAll('[data-sim-input]').forEach(btn => {
      btn.addEventListener('click', () => {
        const nextInput = btn.getAttribute('data-sim-input');
        if (nextInput === 'clean' || nextInput === 'adv') {
          simInput = nextInput;
          render();
        }
      });
    });

    wireVizScopes(target);
    hydrateFigures(target, request);
  }

  const figureCache = new Map();
  function applyFigureImage(slot, base64, altText) {
    const img = document.createElement('img');
    img.src = `data:image/png;base64,${base64}`;
    img.alt = altText;
    img.className = 'figure';
    img.setAttribute('lang', 'en');
    img.setAttribute('dir', 'ltr');
    slot.className = 'figure-slot figure-loaded';
    slot.replaceChildren(img);
  }

  function hydrateFigures(root, token) {
    const cards = root?.querySelectorAll?.('[data-figure-id]');
    if (!cards || !cards.length) return;
    cards.forEach(card => {
      const id = card.getAttribute('data-figure-id');
      const alt = card.getAttribute('data-figure-alt') || id;
      const slot = card.querySelector('.figure-slot');
      if (!id || !slot) return;
      if (figureCache.has(id)) {
        applyFigureImage(slot, figureCache.get(id), alt);
        return;
      }
      shared.fetchJson(`/v1/figures/${encodeURIComponent(id)}`, {timeoutMs: 8000})
        .then(payload => {
          if (token !== request) return;
          if (!payload?.png_base64) throw new Error('Missing figure bytes');
          figureCache.set(id, payload.png_base64);
          if (card.isConnected !== false) applyFigureImage(slot, payload.png_base64, alt);
        })
        .catch(() => {
          if (token !== request) return;
          slot.className = 'figure-slot error';
          slot.setAttribute?.('role', 'status');
          slot.textContent = 'Recorded figure unavailable.';
        });
    });
  }

  async function load() {
    const token = ++request;
    const refresh = get('defense-refresh');
    const select = get('defense-snapshot');
    const state = get('defense-state');
    if (refresh) refresh.disabled = true;
    if (select) select.disabled = true;
    shared.setBusy('defense-content', true);
    reports = [];
    render();
    state.hidden = false;
    state.className = 'callout';
    state.textContent = 'Loading defense evaluations…';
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
        state.textContent = '';
        state.hidden = true;
      } else {
        state.hidden = false;
        state.textContent = `Results pending. ${payload.pending_reason || ''}`.trim();
      }
      render();
    } catch (_) {
      if (token !== request) return;
      state.hidden = false;
      state.className = 'error';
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

  async function loadLatency() {
    const target = get('defense-latency-panel');
    if (!target) return;
    try {
      const payload = await shared.fetchJson('/v1/latency', {timeoutMs: 8000});
      lastLatencyPayload = payload;
      renderLatencyView();
    } catch (_) {
      lastLatencyPayload = null;
      target.innerHTML = '<section class="panel"><h2>Measured CPU inference latency and TorchScript export</h2><p class="kicker">Latency benchmark artifact is unavailable.</p></section>';
    }
  }

  const refreshBtn = get('defense-refresh');
  if (refreshBtn) refreshBtn.onclick = () => { load(); loadLatency(); };
  get('defense-snapshot').onchange = () => { render(); };
  load();
  loadLatency();
})();
