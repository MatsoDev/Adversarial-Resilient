'use strict';
// Submit ordered feature rows as JSON. History stores only batch results.
(() => {
  const element = id => document.getElementById(id);
  const shared = (typeof window !== 'undefined' && window.ARSM_COMMON) ||
    (typeof require === 'function' ? require('./common.js') : null);
  const {esc, pct, num, number, setBusy} = shared;
  const fmtNum = num || number;
  let identity = null;
  let historyOffset = 0;
  let historyTotal = null;
  let historyLimit = null;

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
  function renderDetectSummary(data) {
    if (!data || typeof data !== 'object') return '';
    const detStatus = data.detector_status === 'available' ? 'available' : 'unavailable';
    const alertLabel = detStatus !== 'available' || data.detector_alert == null
      ? 'unavailable (null)'
      : data.detector_alert ? 'Alert' : 'No alert';
    const scoreText = data.detector_score == null ? 'Unavailable' : fmtNum(data.detector_score, 4);
    const threshText = data.detector_threshold == null ? 'Unavailable' : fmtNum(data.detector_threshold, 4);
    const advisory = data.advisory || 'An adversarial alert does not prove malware.';
    const detRows = Array.isArray(data.detections) && data.detections.length
      ? `<div class="table-wrap" tabindex="0" role="region" aria-label="Per-row detector results"><table><caption>Per-row detector scores</caption><thead><tr><th scope="col">ROW</th><th scope="col">SCORE</th><th scope="col">ALERT</th></tr></thead><tbody>${data.detections.map((d, i) => `<tr><td>${i + 1}</td><td dir="ltr">${esc(fmtNum(d.score, 4))}</td><td>${d.alert ? 'Alert' : 'No alert'}</td></tr>`).join('')}</tbody></table></div>`
      : '';
    return `<div class="stats"><article class="stat"><div class="stat-label">DETECTOR STATUS</div><strong>${esc(detStatus)}</strong><small>${esc(data.detector_version || 'unavailable')}</small></article><article class="stat"><div class="stat-label">ALERT</div><strong>${esc(alertLabel)}</strong><small>Score ${esc(scoreText)} / thr ${esc(threshText)}</small></article><article class="stat"><div class="stat-label">LATENCY</div><strong>${esc(fmtNum(data.latency_ms, 2))} ms</strong><small>Sanitizer: ${esc(data.sanitizer_version || 'unavailable')}</small></article></div><p class="field-help"><strong>${esc(advisory)}</strong></p>${detRows}<details><summary>Raw detector response (JSON)</summary><pre>${esc(JSON.stringify(data, null, 2))}</pre></details>`;
  }
  function renderHistorySummary(data) {
    const batches = Array.isArray(data.batches) ? data.batches : [];
    const totalNote = Number.isInteger(data.total)
      ? `<p class="kicker">Showing ${esc(batches.length)} of ${esc(data.total)} matching batches (offset ${esc(data.offset ?? 0)}).</p>`
      : '';
    if (!batches.length) return `${totalNote}<p class="kicker">No saved prediction batches yet.</p>`;
    const rows = batches.map(b => {
      const detStatus = b.detector_status || 'unavailable';
      return `<tr><td>${esc(b.batch_id)}</td><td dir="ltr">${esc(b.recorded_at)}</td><td>${esc(b.model_version || '—')}</td><td>${esc(b.representation)}</td><td>${esc(detStatus)}</td><td>${esc(b.predictions?.length ?? 0)}</td></tr>`;
    }).join('');
    return `${totalNote}<div class="table-wrap" tabindex="0" role="region" aria-label="Saved prediction batch history"><table><caption>Saved prediction batch history</caption><thead><tr><th scope="col">BATCH</th><th scope="col">RECORDED AT</th><th scope="col">MODEL</th><th scope="col">REPRESENTATION</th><th scope="col">DETECTOR</th><th scope="col">ROWS</th></tr></thead><tbody>${rows}</tbody></table></div><details><summary>Raw batch history (JSON)</summary><pre>${esc(JSON.stringify(data, null, 2))}</pre></details>`;
  }
  function buildHistoryUrl({limit = '', offset = 0, modelVersion = '', detectorFlag = ''} = {}) {
    const params = new URLSearchParams();
    const trimmedModel = String(modelVersion || '').trim();
    const trimmedFlag = String(detectorFlag || '').trim();
    const trimmedLimit = String(limit || '').trim();
    if (trimmedLimit) params.set('limit', trimmedLimit);
    if (Number.isInteger(offset) && offset > 0) params.set('offset', String(offset));
    if (trimmedModel) params.set('model_version', trimmedModel);
    if (trimmedFlag === 'true' || trimmedFlag === 'false') params.set('detector_flag', trimmedFlag);
    const qs = params.toString();
    return qs ? `/history?${qs}` : '/history';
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
      renderDetectSummary,
      renderHistorySummary,
      buildHistoryUrl,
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
  function updatePager(data) {
    const prev = element('history-prev');
    const next = element('history-next');
    const info = element('history-page-info');
    if (Number.isInteger(data?.total) && Number.isInteger(data?.limit)) {
      historyTotal = data.total;
      historyLimit = data.limit;
      historyOffset = data.offset ?? 0;
      if (prev) prev.disabled = historyOffset <= 0;
      if (next) next.disabled = historyOffset + historyLimit >= historyTotal;
      if (info) {
        const start = historyTotal === 0 ? 0 : historyOffset + 1;
        const end = Math.min(historyTotal, historyOffset + (data.batches?.length ?? 0));
        info.textContent = `Showing ${start}-${end} of ${historyTotal}`;
      }
    } else {
      historyTotal = null;
      historyLimit = null;
      historyOffset = 0;
      if (prev) prev.disabled = true;
      if (next) next.disabled = true;
      if (info) info.textContent = Array.isArray(data?.batches) ? `Showing ${data.batches.length}` : '';
    }
  }
  async function readRowsFromInput() {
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
    return {file, rows};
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
  function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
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
  const detectSubmit = element('detect-submit');
  const historyLoad = element('history-load');
  const historyExport = element('history-export');
  const historyExportPdf = element('history-export-pdf');
  const historyPrev = element('history-prev');
  const historyNext = element('history-next');

  function setHistoryBusy(busy) {
    for (const btn of [historyLoad, historyExport, historyExportPdf, historyPrev, historyNext]) {
      if (btn && busy) btn.disabled = true;
    }
    if (!busy) {
      if (historyLoad) historyLoad.disabled = false;
      if (historyExport) historyExport.disabled = false;
      if (historyExportPdf) historyExportPdf.disabled = false;
      if (historyPrev) historyPrev.disabled = historyTotal == null || historyOffset <= 0;
      if (historyNext) {
        historyNext.disabled = historyTotal == null || historyLimit == null ||
          historyOffset + historyLimit >= historyTotal;
      }
    }
  }

  async function loadHistoryAt(offset) {
    setHistoryBusy(true);
    setBusy('history-load', true);
    status('history-result', 'Loading batch history…');
    try {
      const url = buildHistoryUrl({
        limit: element('history-limit')?.value || '',
        offset,
        modelVersion: element('history-filter-model')?.value || '',
        detectorFlag: element('history-filter-detector')?.value || '',
      });
      const result = await request(url);
      status('history-result', JSON.stringify(result, null, 2), true);
      setSummary('history-summary', renderHistorySummary(result));
      updatePager(result);
    } catch (error) {
      setSummary('history-summary', '');
      status('history-result', failure(error));
    } finally {
      setHistoryBusy(false);
      setBusy('history-load', false);
    }
  }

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
        const prepInput = element('detect-preprocessing-id');
        const schemaInput = element('detect-schema-id');
        if (prepInput && !prepInput.value) prepInput.value = identity.preprocessing_sha256 || '';
        if (schemaInput && !schemaInput.value) schemaInput.value = identity.feature_schema_sha256 || '';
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
        const {file, rows} = await readRowsFromInput();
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
  if (detectSubmit) {
    detectSubmit.onclick = async () => {
      detectSubmit.disabled = true;
      setBusy('detect-submit', true);
      status('detect-result', 'Checking adversarial detector…');
      try {
        const prepId = (element('detect-preprocessing-id')?.value || identity?.preprocessing_sha256 || '').trim();
        const schemaId = (element('detect-schema-id')?.value || identity?.feature_schema_sha256 || '').trim();
        const hex64 = /^[0-9a-f]{64}$/;
        if (!hex64.test(prepId) || !hex64.test(schemaId)) {
          throw new Error('Enter valid 64-character lowercase SHA-256 preprocessing and schema IDs.');
        }
        const {rows} = await readRowsFromInput();
        const result = await request('/detect', {
          representation: element('prediction-representation').value,
          preprocessing_id: prepId,
          feature_schema_sha256: schemaId,
          rows,
        });
        status('detect-result', JSON.stringify(result, null, 2), true);
        setSummary('detect-summary', renderDetectSummary(result));
      } catch (error) {
        setSummary('detect-summary', '');
        status('detect-result', failure(error));
      } finally {
        detectSubmit.disabled = false;
        setBusy('detect-submit', false);
      }
    };
  }
  if (historyLoad) historyLoad.onclick = () => loadHistoryAt(0);
  if (historyPrev) {
    historyPrev.onclick = () => {
      const step = historyLimit || 100;
      return loadHistoryAt(Math.max(0, historyOffset - step));
    };
  }
  if (historyNext) {
    historyNext.onclick = () => {
      const step = historyLimit || 100;
      return loadHistoryAt(historyOffset + step);
    };
  }
  if (historyExport) {
    historyExport.onclick = async () => {
      setHistoryBusy(true);
      setBusy('history-export', true);
      status('history-result', 'Preparing CSV export…');
      try {
        const blob = await request('/report', null, response => response.blob());
        status('history-result', 'History CSV export is ready.', true);
        downloadBlob(blob, 'prediction-history.csv');
      } catch (error) { status('history-result', failure(error)); }
      finally {
        setHistoryBusy(false);
        setBusy('history-export', false);
      }
    };
  }
  if (historyExportPdf) {
    historyExportPdf.onclick = async () => {
      setHistoryBusy(true);
      setBusy('history-export-pdf', true);
      status('history-result', 'Preparing PDF export…');
      try {
        const blob = await request('/report?format=pdf', null, response => response.blob());
        status('history-result', 'History PDF export is ready.', true);
        downloadBlob(blob, 'prediction_report.pdf');
      } catch (error) { status('history-result', failure(error)); }
      finally {
        setHistoryBusy(false);
        setBusy('history-export-pdf', false);
      }
    };
  }
})();
