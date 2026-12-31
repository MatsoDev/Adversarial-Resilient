'use strict';
// Submit ordered feature rows as JSON. History stores only batch results.
(() => {
  const element = id => document.getElementById(id);
  const shared = (typeof window !== 'undefined' && window.ARSM_COMMON) ||
    (typeof require === 'function' ? require('./common.js') : null);
  const {esc, pct, setBusy} = shared;
  let identity = null;
  function status(id, message, evidence=false) {
    const target = element(id);
    if (!target) return;
    target.toggleAttribute('data-ui-copy', !evidence);
    target.textContent = message;
  }
  function setSummary(id, html) {
    const target = element(id);
    if (!target) return;
    if (!html) {
      target.replaceChildren();
      target.hidden = true;
      return;
    }
    target.innerHTML = html;
    target.hidden = false;
  }
  function renderIdentitySummary(data) {
    return `<div class="stats"><article class="stat"><div class="stat-label">MODEL VERSION</div><strong>${esc(data.model_version)}</strong><small>${esc(data.status || 'frozen')}</small></article><article class="stat"><div class="stat-label">DATASET</div><strong>${esc(data.dataset || 'ember2018')}</strong><small>${esc(data.feature_count ?? 2381)} features</small></article><article class="stat"><div class="stat-label">TEST ACCURACY</div><strong>${pct(data.test_metrics?.accuracy)}</strong><small>Threshold ${esc(data.test_operating_point?.threshold ?? 0.5)}</small></article></div><details><summary>Model identity metadata (JSON)</summary><pre>${esc(JSON.stringify(data, null, 2))}</pre></details>`;
  }
  function renderPredictionSummary(data) {
    const preds = Array.isArray(data.predictions) ? data.predictions : [];
    if (!preds.length) return '';
    const rows = preds.map((p, i) => `<tr><td>${i + 1}</td><td>${p.label === 1 ? 'Malicious' : 'Benign'}</td><td dir="ltr">${pct(p.score)}</td></tr>`).join('');
    return `<div class="table-wrap" tabindex="0" role="region" aria-label="Prediction results"><table><caption>Prediction results</caption><thead><tr><th scope="col">ROW</th><th scope="col">LABEL</th><th scope="col">SCORE</th></tr></thead><tbody>${rows}</tbody></table></div><details><summary>Raw prediction response (JSON)</summary><pre>${esc(JSON.stringify(data, null, 2))}</pre></details>`;
  }
  function renderHistorySummary(data) {
    const batches = Array.isArray(data.batches) ? data.batches : [];
    if (!batches.length) return '<p class="kicker">No saved prediction batches yet.</p>';
    const rows = batches.map(b => `<tr><td>${esc(b.batch_id)}</td><td dir="ltr">${esc(b.recorded_at)}</td><td>${esc(b.representation)}</td><td>${esc(b.predictions?.length ?? 0)}</td></tr>`).join('');
    return `<div class="table-wrap" tabindex="0" role="region" aria-label="Saved prediction batch history"><table><caption>Saved prediction batch history</caption><thead><tr><th scope="col">BATCH</th><th scope="col">RECORDED AT</th><th scope="col">REPRESENTATION</th><th scope="col">ROWS</th></tr></thead><tbody>${rows}</tbody></table></div><details><summary>Raw batch history (JSON)</summary><pre>${esc(JSON.stringify(data, null, 2))}</pre></details>`;
  }
  const failure = error => error instanceof TypeError || error.name === 'AbortError'
    ? 'Connection failed or timed out. Please retry.' : error.message;
  const maxBytes = 2 * 1024 * 1024;
  const byteLength = text => typeof TextEncoder === 'function'
    ? new TextEncoder().encode(text).length : text.length;
  if (typeof module !== 'undefined') {
    module.exports = {
      renderIdentitySummary,
      renderPredictionSummary,
      renderHistorySummary,
      failure,
      byteLength,
    };
  }
  if (typeof document === 'undefined') return;
  function clearIdentity() {
    identity = null;
    const submit = element('prediction-submit');
    if (submit) submit.disabled = true;
  }
  function updateFileClear() {
    const clearButton = element('prediction-file-clear');
    const fileInput = element('prediction-file');
    if (clearButton) clearButton.disabled = !fileInput?.files?.length;
  }
  async function request(path, payload, read = response => response.json()) {
    const token = element('prediction-token')?.value;
    if (!token || !token.trim()) {
      clearIdentity();
      throw new Error('Enter a prediction access token first.');
    }
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15000);
    try {
      const headers = {'Authorization': `Bearer ${token}`};
      if (payload) headers['Content-Type'] = 'application/json';
      const response = await fetch(path, {method: payload ? 'POST' : 'GET', headers,
        body: payload ? JSON.stringify(payload) : undefined, signal: controller.signal,
        redirect: 'error', credentials: 'omit', cache: 'no-store'});
      if (!response.ok) {
        if (response.status === 401) clearIdentity();
        const messages = {401:'Access denied. Check the prediction token.',
          408:'Prediction request timed out. Please retry.',
          413:'Request too large.',
          415:'Expected application/json request.',
          422:'Invalid rows or schema/preprocessing identity.',
          429:'Query budget exceeded. Wait one minute.',
          503:'Prediction unavailable: token not configured or M1 baseline not frozen.'};
        throw new Error(messages[response.status] || 'Prediction request failed.');
      }
      return await read(response);
    } finally { clearTimeout(timer); }
  }
  const tokenInput = element('prediction-token');
  if (tokenInput) {
    tokenInput.oninput = () => {
      if (!identity) return;
      clearIdentity();
      status('baseline-info', 'No frozen model loaded.');
    };
  }
  const fileInput = element('prediction-file');
  if (fileInput) fileInput.onchange = updateFileClear;
  const clearFileButton = element('prediction-file-clear');
  if (clearFileButton) {
    clearFileButton.disabled = !fileInput?.files?.length;
    clearFileButton.onclick = () => {
      if (fileInput) fileInput.value = '';
      clearFileButton.disabled = true;
      status('prediction-result', 'File selection cleared. Paste feature rows or choose another file.');
    };
  }
  const baselineLoad = element('baseline-load');
  const predictionSubmit = element('prediction-submit');
  const historyLoad = element('history-load');
  const historyExport = element('history-export');
  if (baselineLoad) {
    baselineLoad.onclick = async () => {
      clearIdentity();
      setSummary('baseline-summary', '');
      baselineLoad.disabled = true;
      setBusy('baseline-load', true);
      status('baseline-info','Loading frozen model identity…');
      try {
        identity = await request('/v1/baseline');
        status('baseline-info',JSON.stringify(identity, null, 2),true);
        setSummary('baseline-summary', renderIdentitySummary(identity));
        if (predictionSubmit) predictionSubmit.disabled = false;
      } catch (error) { status('baseline-info',failure(error)); }
      finally {
        baselineLoad.disabled = false;
        setBusy('baseline-load', false);
      }
    };
  }
  if (predictionSubmit) {
    predictionSubmit.onclick = async () => {
      if (!identity) return;
      predictionSubmit.disabled = true;
      if (baselineLoad) baselineLoad.disabled = true;
      setBusy('prediction-submit', true);
      status('prediction-result','Classifying feature rows…');
      try {
        const file = element('prediction-file')?.files?.[0];
        if (file && file.size > maxBytes) throw new Error('Request too large.');
        const text = file ? await file.text() : element('prediction-rows').value;
        if (byteLength(text) > maxBytes) throw new Error('Request too large.');
        let rows;
        try { rows = JSON.parse(text); }
        catch (_) { throw new Error('Invalid JSON. Enter an array of numeric rows.'); }
        if (!Array.isArray(rows) || rows.length < 1 || rows.length > 32 ||
            rows.some(row => !Array.isArray(row) || row.length !== 2381 ||
              row.some(value => typeof value !== 'number' || !Number.isFinite(value)))) {
          throw new Error('Expected 1–32 finite numeric rows, each with exactly 2381 features.');
        }
        const result = await request(file ? '/upload' : '/predict', {model_version: identity.model_version,
          representation: element('prediction-representation').value,
          preprocessing_id: identity.preprocessing_sha256,
          feature_schema_sha256: identity.feature_schema_sha256, rows});
        status('prediction-result',JSON.stringify(result, null, 2),true);
        setSummary('prediction-summary', renderPredictionSummary(result));
      } catch (error) {
        setSummary('prediction-summary', '');
        status('prediction-result',failure(error));
      }
      finally {
        predictionSubmit.disabled = !identity;
        if (baselineLoad) baselineLoad.disabled = false;
        setBusy('prediction-submit', false);
      }
    };
  }
  if (historyLoad) {
    historyLoad.onclick = async () => {
      historyLoad.disabled = true;
      if (historyExport) historyExport.disabled = true;
      setBusy('history-load', true);
      status('history-result', 'Loading batch history…');
      try {
        const result = await request('/history');
        status('history-result', JSON.stringify(result, null, 2), true);
        setSummary('history-summary', renderHistorySummary(result));
      } catch (error) {
        setSummary('history-summary', '');
        status('history-result', failure(error));
      }
      finally {
        historyLoad.disabled = false;
        if (historyExport) historyExport.disabled = false;
        setBusy('history-load', false);
      }
    };
  }
  if (historyExport) {
    historyExport.onclick = async () => {
      if (historyLoad) historyLoad.disabled = true;
      historyExport.disabled = true;
      setBusy('history-export', true);
      status('history-result', 'Preparing CSV export…');
      try {
        const blob = await request('/report', null, response => response.blob());
        status('history-result', 'History CSV export is ready.', true);
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = 'prediction-history.csv';
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      } catch (error) { status('history-result', failure(error)); }
      finally {
        if (historyLoad) historyLoad.disabled = false;
        historyExport.disabled = false;
        setBusy('history-export', false);
      }
    };
  }
})();
