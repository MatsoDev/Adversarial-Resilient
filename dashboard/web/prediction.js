'use strict';
// Submit ordered feature rows as JSON. History stores only batch results.
(() => {
  const element = id => document.getElementById(id);
  let identity = null;
  function status(id, message, evidence=false) {
    const target = element(id);
    target.toggleAttribute('data-ui-copy', !evidence);
    target.textContent = message;
  }
  const failure = error => error instanceof TypeError || error.name === 'AbortError'
    ? 'Connection failed or timed out. Please retry.' : error.message;
  const setBusy = (id, busy) => element(id)?.setAttribute?.('aria-busy', String(busy));
  const maxBytes = 2 * 1024 * 1024;
  const byteLength = text => typeof TextEncoder === 'function'
    ? new TextEncoder().encode(text).length : text.length;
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
    const token = element('prediction-token').value;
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
  element('baseline-load').onclick = async () => {
    clearIdentity();
    element('baseline-load').disabled = true;
    setBusy('baseline-load', true);
    status('baseline-info','Loading frozen model identity…');
    try {
      identity = await request('/v1/baseline');
      status('baseline-info',JSON.stringify(identity, null, 2),true);
      element('prediction-submit').disabled = false;
    } catch (error) { status('baseline-info',failure(error)); }
    finally {
      element('baseline-load').disabled = false;
      setBusy('baseline-load', false);
    }
  };
  element('prediction-submit').onclick = async () => {
    if (!identity) return;
    element('prediction-submit').disabled = true;
    element('baseline-load').disabled = true;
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
    } catch (error) { status('prediction-result',failure(error)); }
    finally {
      element('prediction-submit').disabled = !identity;
      element('baseline-load').disabled = false;
      setBusy('prediction-submit', false);
    }
  };
  element('history-load').onclick = async () => {
    const load = element('history-load'), exportButton = element('history-export');
    load.disabled = true; exportButton.disabled = true;
    setBusy('history-load', true);
    status('history-result', 'Loading batch history…');
    try {
      const result = await request('/history');
      status('history-result', JSON.stringify(result, null, 2), true);
    } catch (error) { status('history-result', failure(error)); }
    finally { load.disabled = false; exportButton.disabled = false; setBusy('history-load', false); }
  };
  element('history-export').onclick = async () => {
    const load = element('history-load'), exportButton = element('history-export');
    load.disabled = true; exportButton.disabled = true;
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
    finally { load.disabled = false; exportButton.disabled = false; setBusy('history-export', false); }
  };
})();
