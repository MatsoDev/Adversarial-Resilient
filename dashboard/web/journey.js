'use strict';
(() => {
  const shared = (typeof window !== 'undefined' && window.ARSM_COMMON) ||
    (typeof require === 'function' ? require('./common.js') : null);
  const {esc, pct, number, emptyState, downloadCsv, fetchJson, setBusy} = shared;
  const getViz = () => (typeof window !== 'undefined' && window.ARSM_VIZ) || null;
  const label = value => value === 1 ? 'Malicious' : 'Benign';
  const outcomes = {successful_attack:'Successful attack', remained_correct:'Remained correct', preexisting_error:'Preexisting error'};
  function configLabel(row) {
    const parameters = row.parameters;
    if (row.attack === 'CW-L2') return `CW-L2 · ${parameters.iterations} iterations · ${parameters.binary_search_steps} searches`;
    return `${row.attack} · ε ${parameters.epsilon}${row.attack === 'PGD' ? ` · step ${parameters.step_size} · ${parameters.iterations} iterations` : ''}`;
  }
  function cases(report) {
    return journeyRows(report).flatMap((row, rowIndex) => (row.examples || []).map((example, exampleIndex) => ({row, rowIndex, example, exampleIndex})));
  }
  function journeyRows(report) {
    return (report?.results || []).flatMap(row => {
      if (!row) return [];
      const rows = [row];
      const transfer = row.transfer;
      if (transfer && Array.isArray(transfer.examples)) {
        rows.push({...row, evidence_mode:'transfer', metrics:transfer.target_metrics, examples:transfer.examples});
      }
      return rows;
    });
  }
  function caseReference(report, row, example) {
    const parameters = Object.entries(row.parameters).sort(([a], [b]) => a.localeCompare(b, 'en'));
    return JSON.stringify([
      report.compatibility_id, report.generated_at, row.attack,
      row.evidence_mode ?? 'white-box', parameters, example.split_row_index
    ]);
  }
  function phaseOneSnapshot(experiments) {
    return experiments.find(report =>
      report.phase_id === 'phase1' ||
      (report.compatibility_id === 'a1fb1499fc5b3f2f8a75763436c6320ddec725b811924ef1390c340ca36627a1' &&
       report.generated_at === '2026-11-14T16:52:51.359715+00:00'));
  }
  function phaseOneRows(report) {
    const rows = [['run', 'snapshot', 'dataset', 'split', 'seed', 'cohort_sha256',
      'model_sha256', 'policy_sha256', 'method', 'norm', 'parameters', 'samples',
      'clean_correct', 'clean_accuracy', 'attacked_correct', 'attacked_accuracy',
      'successful_attacks', 'asr_denominator', 'attack_success_rate', 'cross_check']];
    const id = report.identity;
    for (const row of report.results) {
      const m = row.metrics;
      rows.push([report.compatibility_id, report.generated_at, id.dataset, id.split,
        id.seed, id.indices_sha256, id.model_sha256, id.constraint_sha256,
        row.attack, row.norm, JSON.stringify(row.parameters), m.samples, m.clean_correct,
        m.clean_accuracy, m.attacked_correct, m.attacked_accuracy, m.successful_attacks,
        m.asr_denominator, m.attack_success_rate ?? '', row.cross_check.status]);
    }
    return rows;
  }
  function catalogueEntries(report, query) {
    const translateTitle = title => {
      try {
        const api = typeof window !== 'undefined' ? window.ARSM : undefined;
        if (!api?.translate) return [title];
        return [title, api.translate(title), api.translate(title, 'ar')];
      } catch (_) { return [title]; }
    };
    return cases(report).map(({row, example}) => {
      const mode = row.evidence_mode === 'transfer' ? 'Black-box transfer' : 'White-box';
      const title = `${mode} · ${configLabel(row)} · ${row.norm} · seed ${report.identity.seed} · ${outcomes[example.outcome]} · row ${example.split_row_index}`;
      return {row, example, mode, title};
    }).filter(({title}) => translateTitle(title).some(text => String(text).toLowerCase().includes(query)));
  }
  function explain(example) {
    if (example.outcome === 'preexisting_error') return 'The model was already wrong; this case is not evidence of a successful attack and is excluded from the ASR denominator.';
    if (example.outcome === 'remained_correct') return 'The model stayed correct under this attempt; one resisted case does not bound other attacks.';
    return example.true_label === 1
      ? 'The model initially detected this malicious sample, then classified it as benign in feature space.'
      : 'Benign sample misclassified as malicious after perturbation: a false alarm, not malware evasion.';
  }
  function decision(title, prediction, score, truth) {
    return `<article class="decision ${prediction === truth ? 'correct' : 'incorrect'}"><span>${esc(title)}</span><strong>${esc(label(prediction))}</strong><p>${prediction === truth ? 'Correct decision' : 'Incorrect decision'} against the known label</p><details class="decision-score"><summary>Model score</summary><meter min="0" max="1" value="${esc(score)}" aria-label="Malicious-class score"></meter><small>Model score for malicious: <b dir="ltr">${pct(score)}</b></small></details></article>`;
  }
  function renderCase(report, row, example) {
    const metrics = row.metrics;
    const qualification = report.baseline_qualification;
    const candidate = report.experiment_stage === 'development_candidate_not_frozen';
    const changes = example.changes.map(c => `<tr><td>${c.index === 616 ? 'Recorded file-size value' : esc(c.operation)}<small class="technical-coordinate">Feature ${esc(c.index)}</small></td><td dir="ltr">${number(c.raw_before)}</td><td dir="ltr">${number(c.raw_after_approx)}</td></tr>`).join('');
    const sample = `<div class="truth">Known dataset label: <strong>${label(example.true_label)}</strong></div>`;
    const comparison = `<div class="decision-grid">${decision('Before attack', example.clean_prediction, example.clean_malicious_score, example.true_label)}<div class="attack-bridge"><span aria-hidden="true">←</span><strong>${esc(row.attack)}</strong></div>${decision('After attack', example.attacked_prediction, example.attacked_malicious_score, example.true_label)}</div>`;
    const viz = getViz();
    const scoreShift = viz?.buildScoreShiftSvg
      ? `<p class="viz-replay-note"><span class="evidence-status measured">Replay of recorded artifact</span></p>${viz.buildScoreShiftSvg({before: example.clean_malicious_score, after: example.attacked_malicious_score, threshold: 0.5, truthLabel: label(example.true_label)})}`
      : '<p class="viz-replay-note"><span class="evidence-status measured">Replay of recorded artifact</span></p>';
    const transfer = row.evidence_mode === 'transfer';
    const context = `<section class="panel"><p class="evidence-status ${candidate ? 'exploratory' : ''}">${candidate ? 'Exploratory · feature space' : 'Frozen evaluation model'}</p><h2>${transfer ? 'Black-box transfer' : 'White-box'} · Feature-space only</h2><p>Scalar constraints only; executable realizability and preserved behavior are unverified.</p><p>Constraint review: ${esc(report.constraint.security_review || 'Not recorded / unverified')}</p>${transfer ? `<p>Source gradients only; no target feedback, unfiltered rows.</p><details><summary>Source and target decisions</summary><p dir="ltr">Source ${esc(report.identity.transfer_source.model_sha256)} · ${esc(example.source_clean_prediction)} → ${esc(example.source_attacked_prediction)}</p><p dir="ltr">Target ${esc(report.identity.model_sha256)} · ${esc(example.clean_prediction)} → ${esc(example.attacked_prediction)}</p><p>Known label: ${esc(example.true_label)}.</p></details>` : '<p>White-box target gradients; transfer not measured for this case.</p>'}<a href="transfer.html">Threat context and transfer</a></section>`;
    return `${context}<section class="readiness"><strong>${candidate ? 'Experimental detector — research only' : 'Frozen evaluation model'}</strong><p>Research prototype; not a file-safety guarantee.</p><details><summary>Model readiness details</summary><p>${candidate ? `Operating-validation accuracy: ${pct(qualification?.validation_metrics?.accuracy)} (below 93% freeze gate).` : 'Freezing does not verify executable realizability.'}</p></details></section>
    <section class="panel guided-story" aria-label="Recorded example walkthrough"><div class="story-heading"><div><span class="eyebrow">ONE MEASURED CASE</span><h2>Recorded classification case</h2></div><span class="sample-id" dir="ltr">EMBER · ${esc(report.identity.split)} row ${esc(example.split_row_index)}</span></div>
    <div class="walkthrough-tabs" role="tablist" aria-label="Walkthrough steps"><button type="button" id="journey-tab-0" role="tab" aria-controls="journey-stage-0" aria-selected="true" tabindex="0" data-step="0">1 · Original sample</button><button type="button" id="journey-tab-1" role="tab" aria-controls="journey-stage-1" aria-selected="false" tabindex="-1" data-step="1">2 · The change</button><button type="button" id="journey-tab-2" role="tab" aria-controls="journey-stage-2" aria-selected="false" tabindex="-1" data-step="2">3 · The result</button></div>
    <section id="journey-stage-0" role="tabpanel" aria-labelledby="journey-tab-0" data-stage="0"><span class="step-counter">STEP 1 OF 3</span><h3>Original classification</h3><p>Baseline prediction compared with the known reference label.</p>${sample}<div class="single-decision">${decision('Before attack',example.clean_prediction,example.clean_malicious_score,example.true_label)}</div><p class="step-caption">${example.clean_prediction === example.true_label ? 'The initial decision matched the reference label.' : 'The initial decision was incorrect; this is not an attack-induced error.'}</p></section>
    <section id="journey-stage-1" role="tabpanel" aria-labelledby="journey-tab-1" data-stage="1" hidden><span class="step-counter">STEP 2 OF 3</span><h3>Feature-space modification</h3><p>Recorded coordinate changes under policy constraints; no execution occurs in the browser.</p>${changes ? `<div class="table-wrap" tabindex="0" role="region" aria-label="Recorded feature changes"><table><caption>Recorded feature changes</caption><thead><tr><th scope="col">Feature</th><th scope="col">Before</th><th scope="col">After ≈</th></tr></thead><tbody>${changes}</tbody></table></div>` : '<p>No coordinates changed above the 10⁻⁶ measurement tolerance.</p>'}<div class="feature-context"><strong>Interpretation of the recorded change</strong><p>${example.changes.length ? (report.constraint.policy?.features?.length === 1 && report.constraint.policy.features[0].index === 616 ? 'Size-only probe: all other 2,380 coordinates remained fixed. Raw bytes are approximate inverse transforms.' : 'Only listed features changed above 10⁻⁶ tolerance; raw values are approximate inverse transforms.') : 'No feature change exceeded the 10⁻⁶ tolerance.'}</p></div><details><summary>Technical attack settings</summary><p dir="ltr">${esc(configLabel(row))}</p><pre dir="ltr">${esc(JSON.stringify(row.parameters,null,2))}</pre><p dir="ltr">L0: ${number(example.norms.L0)} · L2: ${number(example.norms.L2)} · L∞: ${number(example.norms.Linf)}</p><p>Norms use standardized model coordinates; ε is not a percentage.</p></details></section>
    <section id="journey-stage-2" role="tabpanel" aria-labelledby="journey-tab-2" data-stage="2" hidden><span class="step-counter">STEP 3 OF 3</span><h3>${esc(outcomes[example.outcome])}</h3>${sample}${comparison}${scoreShift}<details class="score-explanation"><summary>Interpretation of model scores</summary><p class="score-note">Classification threshold is 50%; score is neither file safety nor ASR.</p></details><section class="takeaway"><h2>Case interpretation</h2><p>${explain(example)}</p></section><details class="cohort-summary"><summary>Results for the evaluated cohort</summary><p>First available case per outcome, selected for inspection rather than uniform sampling.</p><div class="summary-numbers"><div><strong>${esc(metrics.samples)}</strong><span>evaluated samples</span></div><div><strong dir="ltr">${esc(metrics.clean_correct)} → ${esc(metrics.attacked_correct)}</strong><span>correct decisions: before → after</span></div><div><strong dir="ltr">${esc(metrics.successful_attacks)}/${esc(metrics.asr_denominator)}</strong><span>induced errors / initially correct · <bdi>${pct(metrics.attack_success_rate)}</bdi></span></div></div><p>ASR counts induced errors across both classes.</p></details><section class="next-defense"><span class="evidence-status exploratory">Measured · exploratory (Phase 2)</span><h3>Defense evaluation</h3><p>Sprint 9–12 defenses and 8-config ablation on the locked 256-row protocol (M4 below target). <a href="defenses.html">Open Defense evaluation</a>.</p></section></section>
    <div class="walkthrough-actions"><button type="button" id="journey-previous" disabled>Previous step</button><span id="journey-progress" role="status">1 / 3</span><button type="button" id="journey-next" class="primary-action">Next: see the change →</button></div></section>
    <section class="panel"><details><summary>Case provenance and comparison limits</summary><p dir="ltr">${esc(report.generated_at)} · ART ${esc(row.library_version)} · CleverHans: ${esc(row.cross_check.status)}</p><p>Constraint review: ${esc(report.constraint.security_review || 'Not recorded / unverified')}. Problem-space validity: not established.</p><dl class="provenance" dir="ltr"><dt>Model SHA-256</dt><dd data-evidence>${esc(report.identity.model_sha256)}</dd><dt>Cohort SHA-256</dt><dd data-evidence>${esc(report.identity.indices_sha256)}</dd><dt>Policy SHA-256</dt><dd data-evidence>${esc(report.identity.constraint_sha256)}</dd></dl></details></section>`;

  }
  if (typeof module !== 'undefined') module.exports = {cases, explain, renderCase, journeyRows, caseReference, phaseOneSnapshot, phaseOneRows};
  if (typeof document === 'undefined') return;
  const get = id => document.getElementById(id);
  let reports = [], request = 0;
  const phaseState = get('phase1-state');
  function showPhaseOne(experiments) {
    if (!phaseState) return;
    get('phase1-cases').replaceChildren();
    get('phase1-export').disabled = true;
    const report = phaseOneSnapshot(experiments);
    if (!report) {
      phaseState.textContent = 'The recorded Phase 1 snapshot is unavailable.';
      return;
    }
    phaseState.textContent = 'Fixed demonstration cohort: 128 operating-validation rows (seed 42).';
    const configuration = report.results.find(row => row.attack === 'FGSM' && row.parameters.epsilon === 0.05);
    for (const [index, title] of [[50020, 'Replay: decision changed'], [1614, 'Replay: decision stayed correct']]) {
      const example = configuration?.examples?.find(record => record.split_row_index === index);
      if (!example) continue;
      const item = document.createElement('li');
      const link = document.createElement('a');
      link.textContent = title;
      const reference = caseReference(report, configuration, example);
      const params = new URLSearchParams({case: reference});
      link.href = `?${params}#journey-content`;
      link.onclick = event => {
        if (event?.metaKey || event?.ctrlKey || event?.shiftKey || event?.altKey) return;
        if (typeof history === 'undefined' || !history.pushState) return;
        event?.preventDefault?.();
        openCaseReference(reference);
      };
      item.append(link);
      get('phase1-cases').append(item);
    }
    get('phase1-export').disabled = false;
    get('phase1-export').onclick = () => downloadCsv(phaseOneRows(report), 'phase1-cohort.csv');
  }
  const requestedCase = new URLSearchParams(location.search).get('case');
  function catalogueSelection() {
    const report = reports[Number(get('journey-experiment').value)];
    const query = get('catalogue-filter').value.trim().toLowerCase();
    return {report, entries: catalogueEntries(report, query)};
  }
  function renderCatalogue() {
    const {report, entries} = catalogueSelection();
    const items = document.createDocumentFragment();
    for (const {row, example, title} of entries) {
      const item = document.createElement('li');
      const link = document.createElement('a');
      const reference = caseReference(report, row, example);
      const params = new URLSearchParams({case: reference});
      link.href = `?${params}#journey-content`;
      link.textContent = title;
      if (reference === requestedCase) link.setAttribute?.('aria-current', 'true');
      link.onclick = event => {
        if (event?.metaKey || event?.ctrlKey || event?.shiftKey || event?.altKey) return;
        if (typeof history === 'undefined' || !history.pushState) return;
        event?.preventDefault?.();
        openCaseReference(reference);
      };
      item.append(link);
      items.append(item);
    }
    const total = items.childElementCount;
    const arsm = typeof window !== 'undefined' ? window.ARSM : null;
    if (arsm?.formatCount && arsm?.getLanguage?.() === 'ar') {
      get('catalogue-count').textContent = arsm.formatCount(total, {
        zero: 'لا توجد حالات مسجّلة مطابقة',
        one: 'حالة مسجّلة مطابقة واحدة',
        two: 'حالتان مسجّلتان مطابقتان',
        few: '{n} حالات مسجّلة مطابقة',
        many: '{n} حالة مسجّلة مطابقة',
        other: '{n} حالة مسجّلة مطابقة',
      }, 'ar');
    } else {
      get('catalogue-count').textContent = `${total} matching recorded cases`;
    }
    const {dataset, split, seed, samples} = report.identity;
    get('catalogue-provenance').textContent = `${dataset} · ${split} · seed ${seed} · ${samples} evaluated rows`;
    get('catalogue-cases').replaceChildren(items);
    get('catalogue-export').disabled = entries.length === 0;
    const clearButton = get('catalogue-clear');
    if (clearButton) {
      const hasQuery = get('catalogue-filter').value.trim().length > 0;
      clearButton.hidden = !(entries.length === 0 && hasQuery);
    }
  }
  function exportCatalogue() {
    const {report, entries} = catalogueSelection();
    const {dataset, split, seed, manifest_sha256, model_sha256, constraint_sha256} = report.identity;
    const rows = [['case_reference', 'dataset', 'split', 'seed', 'manifest_sha256', 'model_sha256',
      'policy_sha256', 'row', 'method', 'norm', 'mode', 'outcome',
      'reference_label', 'original_prediction', 'changed_prediction']];
    for (const {row, example, mode} of entries) {
      rows.push([caseReference(report, row, example), dataset, split, seed, manifest_sha256,
        model_sha256, constraint_sha256, example.split_row_index,
        row.attack, row.norm, mode, outcomes[example.outcome], example.true_label,
        example.clean_prediction, example.attacked_prediction]);
    }
    downloadCsv(rows, 'recorded-cases.csv');
  }
  function selectedReport() {
    const report = reports[Number(get('journey-experiment').value)];
    return report ? {...report,results:journeyRows(report)} : undefined;
  }
  let step = 0;
  function openCaseReference(reference) {
    let match;
    const index = reports.findIndex(report => {
      match = cases(report).find(({row, example}) =>
        caseReference(report, row, example) === reference);
      return Boolean(match);
    });
    if (index < 0) return;
    get('journey-experiment').value = String(index);
    const params = new URLSearchParams({case: reference});
    if (typeof history !== 'undefined' && history.pushState) {
      history.pushState(null, '', `?${params}#journey-content`);
    }
    updateAttacks(match);
    document.querySelector?.('.guided-story')?.scrollIntoView?.({block: 'start'});
  }
  function showStep(value, moveToStory=false) {
    step = Math.max(0,Math.min(2,value));
    document.querySelectorAll('[data-stage]').forEach(el => el.hidden = Number(el.dataset.stage) !== step);
    document.querySelectorAll('[data-step]').forEach(el => {
      const selected = Number(el.dataset.step) === step;
      el.setAttribute('aria-selected', String(selected));
      el.setAttribute('tabindex', selected ? '0' : '-1');
    });
    get('journey-previous').disabled = step === 0;
    get('journey-next').textContent = ['Next: feature change →','Next: classification result →','Restart case replay ↻'][step];
    get('journey-progress').textContent = `${step+1} / 3`;
    if (moveToStory) {
      const heading = document.querySelector(`[data-stage="${step}"] h3`);
      heading.setAttribute('tabindex','-1');
      heading.focus({preventScroll:true});
      document.querySelector('.guided-story').scrollIntoView({block:'start'});
    }
  }
  function render() {
    const report = selectedReport(), row = report?.results[Number(get('journey-attack').value)];
    const example = row?.examples?.[Number(get('journey-case').value)];
    get('journey-content').innerHTML = example ? renderCase(report,row,example) : emptyState('No individual case is recorded for this configuration. Open Attack comparison for aggregate results.', 'panel empty-state');
    if (example) {
      const tabs = [...document.querySelectorAll('[data-step]')];
      tabs.forEach(button => {
        button.onclick = () => showStep(Number(button.dataset.step),true);
        button.onkeydown = event => {
          const isRtl = document.documentElement?.dir === 'rtl';
          const delta = event.key === 'ArrowRight' ? (isRtl ? -1 : 1)
            : event.key === 'ArrowLeft' ? (isRtl ? 1 : -1) : 0;
          if (!delta) return;
          event.preventDefault();
          const next = (Number(button.dataset.step) + delta + 3) % 3;
          showStep(next, false);
          tabs[next]?.focus?.();
        };
      });
      get('journey-previous').onclick = () => showStep(step-1,true);
      get('journey-next').onclick = () => showStep(step === 2 ? 0 : step+1,true);
      showStep(0);
    }
  }
  function makeOption(value, text) {
    const option = document.createElement('option');
    option.value = String(value);
    option.textContent = text;
    return option;
  }
  function updateCases(exampleIndex = 0) {
    const row = selectedReport()?.results[Number(get('journey-attack').value)];
    const options = (row?.examples || []).map((e, i) => makeOption(i, `${outcomes[e.outcome]} · row ${e.split_row_index}`));
    get('journey-case').replaceChildren(...options);
    get('journey-case').disabled = !row?.examples?.length;
    get('journey-case').value = String(exampleIndex);
    render();
  }
  function updateAttacks(match) {
    const report = selectedReport();
    const options = report.results.map((r, i) => ({r, i})).filter(({r}) => r.examples?.length).map(({r, i}) =>
      makeOption(i, `${r.evidence_mode === 'transfer' ? 'Black-box transfer' : 'White-box'} · ${configLabel(r)}`)
    );
    get('journey-attack').replaceChildren(...options);
    const success = report.results.findIndex(r => r.examples?.some(e => e.outcome === 'successful_attack'));
    if (match || success >= 0) get('journey-attack').value = String(match?.rowIndex ?? success);
    get('journey-attack').disabled = false;
    updateCases(match?.exampleIndex);
    renderCatalogue();
  }
  async function load() {
    const token = ++request;
    setBusy('journey-content', true);
    setBusy('phase1-state', true);
    try {
      const attackResults = await fetchJson('/v1/attacks', {timeoutMs: 10000});
      if (token !== request) return;
      if (!Array.isArray(attackResults.experiments)) throw Error('Malformed response');
      showPhaseOne(attackResults.experiments);
      reports = attackResults.experiments.filter(r => cases(r).length);
      if (!reports.length) {
        const message = 'No recorded individual cases are available. Aggregate results may be available in Attack comparison.';
        get('journey-state').textContent = message;
        get('journey-content').innerHTML = emptyState(message, 'panel empty-state');
        return;
      }
      const expOptions = reports.map((r, i) =>
        makeOption(i, `${r.identity.dataset} · ${r.identity.samples} rows · ${r.generated_at} · ${r.compatibility_id.slice(0, 8)}`)
      );
      get('journey-experiment').replaceChildren(...expOptions);
      get('journey-experiment').disabled = false;
      get('journey-state').textContent = `Experiments with measured individual cases: ${reports.length}.${attackResults.unavailable_reports ? ` Invalid reports excluded: ${attackResults.unavailable_reports}.` : ''}${attackResults.truncated ? ' The list is bounded; not all reports are shown.' : ''}`;
      let match;
      if (requestedCase) {
        const index = reports.findIndex(report => {
          match = cases(report).find(({row, example}) =>
            caseReference(report, row, example) === requestedCase);
          return Boolean(match);
        });
        if (index >= 0) get('journey-experiment').value = String(index);
        else {
          get('journey-state').textContent = 'The linked case is unavailable. Choose another recorded case from the catalogue.';
        }
      }
      get('case-catalogue').hidden = false;
      updateAttacks(match);
      if (requestedCase && !match) get('journey-content').replaceChildren();
    } catch (_) {
      if (token !== request) return;
      showPhaseOne([]);
      get('journey-content').replaceChildren();
      const retry = document.createElement('button');
      retry.id = 'journey-retry';
      retry.type = 'button';
      retry.textContent = 'Retry';
      retry.onclick = () => { retry.disabled = true; load(); };
      const prefix = document.createTextNode ? document.createTextNode('Could not load results. Check that the API is running, then ') : 'Could not load results. Check that the API is running, then ';
      const suffix = document.createTextNode ? document.createTextNode('.') : '.';
      get('journey-state').replaceChildren(prefix, retry, suffix);
    } finally {
      if (token === request) {
        setBusy('journey-content', false);
        setBusy('phase1-state', false);
      }
    }
  }
  async function loadHighlights() {
    const container = typeof document.querySelector === 'function' ? document.querySelector('#evidence-highlights') : null;
    if (container?.dataset?.hydrateHighlights !== 'true') return;
    try {
      const data = await fetchJson('/v1/defenses', {timeoutMs: 8000});
      const reports = Array.isArray(data?.defenses) ? data.defenses : [];
      const s12 = reports.find(r => r?.sprint === 12) || reports[0];
      const ablation = Array.isArray(s12?.ablation) ? s12.ablation : [];
      const nodae = ablation.find(row => row?.id === 'full_stacked_nodae');
      const m4 = s12?.checkpoint_m4;
      const target = get('highlight-defenses');
      if (target && nodae && m4) {
        const bpda = pct(nodae.adaptive_bpda_pgd10_acc);
        const fpr = pct(nodae.benign_fpr);
        const tpr = pct(nodae.detector_tpr_pgd10);
        const detFpr = pct(nodae.detector_fpr_clean);
        const targetPct = pct(m4.target_robust_accuracy);
        const statusText = m4.status === 'below_target' ? 'below target' : String(m4.status || 'recorded');
        target.textContent = `full_stacked_nodae: ${bpda} BPDA-PGD-10, ${fpr} clean FPR, ${tpr} dense detector TPR (${detFpr} FPR). M4 checkpoint: ${statusText} (${targetPct}).`;
      }
    } catch (_) {
      // Keep SSR verified evidence summary intact when endpoint is unavailable.
    }
  }

  get('journey-experiment').onchange = () => updateAttacks();
  get('journey-attack').onchange = () => updateCases();
  get('journey-case').onchange = render;
  get('catalogue-filter').oninput = renderCatalogue;
  const clearFilterButton = get('catalogue-clear');
  if (clearFilterButton) {
    clearFilterButton.onclick = () => {
      const filterInput = get('catalogue-filter');
      filterInput.value = '';
      renderCatalogue();
      filterInput.focus?.();
    };
  }
  get('catalogue-export').onclick = exportCatalogue;
  document.addEventListener?.('arsm-language', () => {
    if (reports.length) renderCatalogue();
  });
  loadHighlights();
  load();
})();
