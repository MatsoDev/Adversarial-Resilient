'use strict';
// Shared, dependency-free browser utilities for ARSM dashboard pages.
(() => {
  const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[char]));
  const unavailable = () => {
    const translate = typeof window !== 'undefined' ? window.ARSM?.translate : null;
    return typeof translate === 'function' ? translate('Unavailable') : 'Unavailable';
  };
  const pct = value => {
    if (value == null || value === '') return unavailable();
    const numeric = Number(value);
    return Number.isFinite(numeric) ? `${(numeric * 100).toFixed(2)}%` : unavailable();
  };
  const number = (value, maxFractionDigits = 5) => {
    if (value == null || value === '') return unavailable();
    const numeric = Number(value);
    return Number.isFinite(numeric)
      ? numeric.toLocaleString('en-US', {maximumFractionDigits: maxFractionDigits})
      : unavailable();
  };
  const setBusy = (target, busy) => {
    const element = typeof target === 'string' && typeof document !== 'undefined'
      ? document.getElementById(target)
      : target;
    element?.setAttribute?.('aria-busy', String(busy));
  };
  const emptyImage = '<figure class="illustration empty-visual"><img src="assets/illustration-empty-pending-evidence-tray.webp" alt="" aria-hidden="true" width="864" height="607" loading="lazy" decoding="async"></figure>';
  const emptyState = (message, className = 'empty-state') =>
    `<div class="${esc(className)}">${emptyImage}<p>${esc(message)}</p></div>`;
  const csvCell = value => {
    const text = String(value ?? '');
    const safe = /^[\s\uFEFF]*[=+@-]|^[\r\n\t]/.test(text) ? "'" + text : text;
    return '"' + safe.replaceAll('"', '""') + '"';
  };
  function formatCsv(rows) {
    return rows.map(row => row.map(csvCell).join(',')).join('\r\n') + '\r\n';
  }
  function downloadCsv(rows, filename) {
    const csv = formatCsv(rows);
    const url = URL.createObjectURL(new Blob([csv], {type: 'text/csv;charset=utf-8'}));
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  async function fetchJson(path, {timeoutMs = 10000, headers, method = 'GET', body, cache} = {}) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const options = {
        method,
        signal: controller.signal,
        credentials: 'omit',
        redirect: 'error',
      };
      if (headers) options.headers = headers;
      if (body !== undefined) options.body = body;
      if (cache) options.cache = cache;
      const response = await fetch(path, options);
      if (!response.ok) {
        const error = new Error(`Research API returned ${response.status}`);
        error.status = response.status;
        throw error;
      }
      const payload = await response.json();
      if (payload == null || typeof payload !== 'object') {
        throw new Error('Malformed research response');
      }
      return payload;
    } finally {
      clearTimeout(timer);
    }
  }
  async function syncResearchStatus() {
    if (typeof document === 'undefined' || typeof fetch !== 'function') return;
    const target = document.querySelector?.('.research-status span');
    if (!target) return;
    try {
      const payload = await fetchJson('/v1/status', {timeoutMs: 5000});
      if (typeof payload.summary === 'string' && payload.summary.trim()) {
        target.textContent = payload.summary;
        window.ARSM?.localize?.();
      }
    } catch (_) {
      // Retain the static SSR qualification strip if /v1/status is unavailable.
    }
  }
  const common = Object.freeze({
    esc,
    pct,
    number,
    setBusy,
    emptyImage,
    emptyState,
    csvCell,
    formatCsv,
    downloadCsv,
    fetchJson,
    syncResearchStatus,
  });
  if (typeof module !== 'undefined') module.exports = common;
  if (typeof window !== 'undefined') {
    window.ARSM_COMMON = common;
    if (typeof document !== 'undefined' && document.readyState === 'loading') {
      document.addEventListener?.('DOMContentLoaded', () => { syncResearchStatus(); }, {once: true});
    } else if (typeof document !== 'undefined') {
      syncResearchStatus();
    }
  }
})();
