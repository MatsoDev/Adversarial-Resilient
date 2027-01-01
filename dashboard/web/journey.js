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
    return `<article class="decision ${prediction === truth ? 'correct' : 'incorrect'}"><span>${esc(title)}</span><strong>${esc(label(prediction))}</strong><p>${prediction === truth ? 'Correct decision' : 'Incorrect decision'} against the known label</p><div class="decision-score"><meter min="0" max="1" value="${esc(score)}" aria-label="Malicious-class score"></meter><small>P(malicious): <b dir="ltr">${pct(score)}</b></small></div></article>`;
  }
  function renderCase(report, row, example) {
    const changes = example.changes.map(c => `<tr><td>${c.index === 616 ? 'Recorded file-size value' : esc(c.operation)}<small class="technical-coordinate">Feature ${esc(c.index)}</small></td><td dir="ltr">${number(c.raw_before)}</td><td dir="ltr">${number(c.raw_after_approx)}</td></tr>`).join('');
    const sample = `<div class="truth">Known dataset label: <strong>${label(example.true_label)}</strong></div>`;
    const comparison = `<div class="decision-grid">${decision('Before attack', example.clean_prediction, example.clean_malicious_score, example.true_label)}<div class="attack-bridge"><span aria-hidden="true">←</span><strong>${esc(row.attack)}</strong></div>${decision('After attack', example.attacked_prediction, example.attacked_malicious_score, example.true_label)}</div>`;
    const viz = getViz();
    const scoreShift = viz?.buildScoreShiftSvg
      ? viz.buildScoreShiftSvg({before: example.clean_malicious_score, after: example.attacked_malicious_score, threshold: 0.5, truthLabel: label(example.true_label)})
      : '';
    const transfer = row.evidence_mode === 'transfer';
    const context = transfer
      ? `<p class="scope-note">Black-box transfer · Feature-space only · Source gradients only, no target feedback.</p>`
      : '';
    return `${context}
    <section class="panel guided-story" aria-label="Recorded example walkthrough"><div class="story-heading"><div><h3>Recorded classification case</h3></div><span class="sample-id" dir="ltr">EMBER · ${esc(report.identity.split)} row ${esc(example.split_row_index)}</span></div>
    <div class="walkthrough-tabs" role="tablist" aria-label="Walkthrough steps"><button type="button" id="journey-tab-0" role="tab" aria-controls="journey-stage-0" aria-selected="true" tabindex="0" data-step="0">1 · Original sample</button><button type="button" id="journey-tab-1" role="tab" aria-controls="journey-stage-1" aria-selected="false" tabindex="-1" data-step="1">2 · The change</button><button type="button" id="journey-tab-2" role="tab" aria-controls="journey-stage-2" aria-selected="false" tabindex="-1" data-step="2">3 · The result</button></div>
    <section id="journey-stage-0" role="tabpanel" aria-labelledby="journey-tab-0" data-stage="0"><h3>Original classification</h3>${sample}<div class="single-decision">${decision('Before attack',example.clean_prediction,example.clean_malicious_score,example.true_label)}</div><p class="step-caption">${example.clean_prediction === example.true_label ? 'The initial decision matched the reference label.' : 'The initial decision was incorrect; this is not an attack-induced error.'}</p></section>
    <section id="journey-stage-1" role="tabpanel" aria-labelledby="journey-tab-1" data-stage="1" hidden><h3>Feature-space modification</h3>${changes ? `<div class="table-wrap" tabindex="0" role="region" aria-label="Recorded feature changes"><table><caption>Recorded feature changes</caption><thead><tr><th scope="col">Feature</th><th scope="col">Before</th><th scope="col">After ≈</th></tr></thead><tbody>${changes}</tbody></table></div>` : '<p>No coordinates changed above the 10⁻⁶ measurement tolerance.</p>'}<div class="feature-context"><strong>Interpretation of the recorded change</strong><p>${example.changes.length ? (report.constraint.policy?.features?.length === 1 && report.constraint.policy.features[0].index === 616 ? 'Size-only probe: all other 2,380 coordinates remained fixed. Raw bytes are approximate inverse transforms.' : 'Only listed features changed above 10⁻⁶ tolerance; raw values are approximate inverse transforms.') : 'No feature change exceeded the 10⁻⁶ tolerance.'}</p></div><details><summary>Technical attack settings</summary><p dir="ltr">${esc(configLabel(row))}</p><pre dir="ltr">${esc(JSON.stringify(row.parameters,null,2))}</pre><p dir="ltr">L0: ${number(example.norms.L0)} · L2: ${number(example.norms.L2)} · L∞: ${number(example.norms.Linf)}</p></details></section>
    <section id="journey-stage-2" role="tabpanel" aria-labelledby="journey-tab-2" data-stage="2" hidden><h3>${esc(outcomes[example.outcome])}</h3>${sample}${comparison}${scoreShift}<section class="takeaway"><h2>Case interpretation</h2><p>${explain(example)}</p></section></section>
    <div class="walkthrough-actions"><button type="button" id="journey-previous" disabled>Previous step</button><span id="journey-progress" role="status">1 / 3</span><button type="button" id="journey-next" class="primary-action">Next: feature change →</button></div></section>`;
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
    if (get('catalogue-cases')) renderCatalogue();
  }
  async function load() {
    const token = ++request;
    setBusy('journey-content', true);
    if (phaseState) setBusy('phase1-state', true);
    try {
      const attackResults = await fetchJson('/v1/attacks', {timeoutMs: 10000});
      if (token !== request) return;
      if (!Array.isArray(attackResults.experiments)) throw Error('Malformed response');
      showPhaseOne(attackResults.experiments);
      reports = attackResults.experiments.filter(r => cases(r).length);
      const state = get('journey-state');
      if (!reports.length) {
        const message = 'No recorded individual cases are available. Aggregate results may be available in Attack comparison.';
        if (state) {
          state.hidden = false;
          state.textContent = message;
        }
        get('journey-content').innerHTML = emptyState(message, 'panel empty-state');
        return;
      }
      const expOptions = reports.map((r, i) =>
        makeOption(i, `${r.identity.dataset} · ${r.identity.samples} rows · ${r.generated_at}`)
      );
      get('journey-experiment').replaceChildren(...expOptions);
      get('journey-experiment').disabled = false;
      if (state) {
        state.textContent = '';
        state.hidden = true;
      }
      let match;
      if (requestedCase) {
        const index = reports.findIndex(report => {
          match = cases(report).find(({row, example}) =>
            caseReference(report, row, example) === requestedCase);
          return Boolean(match);
        });
        if (index >= 0) get('journey-experiment').value = String(index);
        else if (state) {
          state.hidden = false;
          state.textContent = 'The linked case is unavailable. Choose another recorded case from the catalogue.';
        }
      }
      const catalogue = get('case-catalogue');
      if (catalogue) catalogue.hidden = false;
      updateAttacks(match);
      if (requestedCase && !match) get('journey-content').replaceChildren();
    } catch (_) {
      if (token !== request) return;
      showPhaseOne([]);
      get('journey-content').replaceChildren();
      const state = get('journey-state');
      const retry = document.createElement('button');
      retry.id = 'journey-retry';
      retry.type = 'button';
      retry.textContent = 'Retry';
      retry.onclick = () => { retry.disabled = true; load(); };
      const prefix = document.createTextNode ? document.createTextNode('Could not load results. Check that the API is running, then ') : 'Could not load results. Check that the API is running, then ';
      const suffix = document.createTextNode ? document.createTextNode('.') : '.';
      if (state) {
        state.hidden = false;
        state.replaceChildren(prefix, retry, suffix);
      }
    } finally {
      if (token === request) {
        setBusy('journey-content', false);
        if (phaseState) setBusy('phase1-state', false);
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
      const target = get('highlight-defenses');
      if (target && nodae) {
        const bpda = pct(nodae.adaptive_bpda_pgd10_acc);
        const fpr = pct(nodae.benign_fpr);
        const tpr = pct(nodae.detector_tpr_pgd10);
        target.textContent = `Stacked defense (no-DAE) achieves ${bpda} adaptive BPDA-PGD-10 accuracy (${fpr} clean FPR); dense detector reaches ${tpr} TPR.`;
      }
    } catch (_) {
      // Keep static summary intact when endpoint is unavailable.
    }
  }

  get('journey-experiment').onchange = () => updateAttacks();
  get('journey-attack').onchange = () => updateCases();
  get('journey-case').onchange = render;
  const catalogueFilter = get('catalogue-filter');
  if (catalogueFilter) catalogueFilter.oninput = renderCatalogue;
  const clearFilterButton = get('catalogue-clear');
  if (clearFilterButton && catalogueFilter) {
    clearFilterButton.onclick = () => {
      catalogueFilter.value = '';
      renderCatalogue();
      catalogueFilter.focus?.();
    };
  }
  const catalogueExport = get('catalogue-export');
  if (catalogueExport) catalogueExport.onclick = exportCatalogue;
  document.addEventListener?.('arsm-language', () => {
    if (reports.length && get('catalogue-cases')) renderCatalogue();
  });
  loadHighlights();
  load();
})();
