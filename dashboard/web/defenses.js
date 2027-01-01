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

  function renderTransferMatrixBlock(title, tm) {
    if (!tm || !Array.isArray(tm.sources) || !Array.isArray(tm.targets) || !Array.isArray(tm.matrix)) {
      return '';
    }
    const headerCells = tm.targets.map(t => `<th scope="col" dir="ltr">${esc(t)}</th>`).join('');
    const bodyRows = tm.sources.map((src, rIdx) => {
      const rowCells = (tm.matrix[rIdx] || []).map(cell => {
        if (!cell || cell.status !== 'measured') {
          return '<td class="defense-tm-cell-na">n/a (non-differentiable)</td>';
        }
        const cls = cell.is_white_box ? 'defense-tm-cell-wb' : 'defense-tm-cell-tr';
        const tag = cell.is_white_box ? 'WB' : 'TR';
        const asr = cell.attack_success_rate == null ? '—' : pct(cell.attack_success_rate);
        const acc = cell.attacked_accuracy == null ? '—' : pct(cell.attacked_accuracy);
        return `<td class="${cls}" dir="ltr">${esc(asr)} ASR<span class="defense-tm-tag">${tag}</span><br><span class="meta">acc ${esc(acc)}</span></td>`;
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

  function renderEnsembleSection(ensemble, transferMatrices) {
    if (!ensemble && !transferMatrices) return '';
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
      const blocks = [
        renderTransferMatrixBlock('Policy-constrained PGD-10 (ε=0.10)', transferMatrices.policy_pgd_eps0p1),
        renderTransferMatrixBlock('Diagnostic unconstrained PGD-10 (ε=0.10)', transferMatrices.unconstrained_pgd_eps0p1),
        renderTransferMatrixBlock('Diagnostic unconstrained FGSM (ε=0.10)', transferMatrices.unconstrained_fgsm_eps0p1),
      ].filter(Boolean).join('');
      if (blocks) {
        html += `<section class="panel">
          <h2>3×3 intra-ensemble transferability matrix</h2>
          <p>White-box attacks are crafted on each differentiable member (<code>hardened_mlp</code>, <code>tabular_cnn</code>) and replayed against all three members including non-differentiable <code>hist_gbdt</code>. Because gradient trees do not expose white-box input gradients, the <code>hist_gbdt</code> source row is explicitly marked <strong>n/a (non-differentiable)</strong> rather than zero.</p>
          <div class="defense-tm-grid">${blocks}</div>
        </section>`;
      }
    }
    return html;
  }

  function renderDistillationSection(dist) {
    if (!dist || typeof dist !== 'object') return '';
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

    const ensemblePanel = renderEnsembleSection(report.ensemble, report.transfer_matrices);
    const distillationPanel = renderDistillationSection(report.distillation);
    const sanitizerDetectorPanel = renderSanitizerDetectorSection(
      report.sanitizer,
      report.detector,
      report.adaptive_bpda
    );

    const figAlt = report.sprint === 11
      ? 'Sprint 11 standalone adversarial detector ROC curves, clean accuracy before and after sanitization, and BPDA adaptive attack comparison'
      : report.sprint === 10
        ? 'Sprint 10 Milestone M3 model comparison, 3x3 transfer heatmap, and distillation diagnostic chart'
        : 'Sprint 9 adversarial training comparison chart';
    const figurePanel = `<section class="panel" id="defense-figure-panel" hidden>
      <h2>Measured robustness figure</h2>
      <figure class="defense-figure">
        <img id="defense-figure-img" alt="${esc(figAlt)}">
        <figcaption>Generated from the committed measured defense report on the locked 256-row operating-validation cohort.</figcaption>
      </figure>
    </section>`;

    return banner + kpis + protocolPanel + cleanPanel + sanitizerDetectorPanel + ensemblePanel + distillationPanel + attackPanel + stressPanel + figurePanel + trainingPanel;
  }

  if (typeof module !== 'undefined') {
    module.exports = {
      renderDefenseReport,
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

  async function loadFigure(figureId) {
    const panel = get('defense-figure-panel');
    const img = get('defense-figure-img');
    if (!panel || !img || !figureId) return;
    try {
      const fig = await shared.fetchJson(`/v1/figures/${encodeURIComponent(figureId)}`, {timeoutMs: 8000});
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
    if (report && report.sprint === 11) {
      loadFigure('sprint11_detector_roc');
    } else if (report && report.sprint === 10) {
      loadFigure('sprint10_m3_comparison');
    } else if (report && report.sprint === 9) {
      loadFigure('sprint9_adv_training');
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
