'use strict';
// Dependency-free pure-SVG chart builders for empirical ARSM data (theme.css tokens only).
(() => {
  const shared = (typeof window !== 'undefined' && window.ARSM_COMMON) ||
    (typeof require === 'function' ? require('./common.js') : null);
  const esc = shared?.esc || (value => String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[ch])));

  function prefersReducedMotion() {
    try {
      return Boolean(
        typeof window !== 'undefined' &&
        typeof window.matchMedia === 'function' &&
        window.matchMedia('(prefers-reduced-motion: reduce)').matches
      );
    } catch (_) {
      return false;
    }
  }

  function niceStep(range, targetTicks = 4) {
    const rough = Math.max(Math.abs(range), 1e-6) / Math.max(1, targetTicks);
    const pow = Math.pow(10, Math.floor(Math.log10(rough)));
    const frac = rough / pow;
    if (frac <= 1) return pow;
    if (frac <= 2) return 2 * pow;
    if (frac <= 5) return 5 * pow;
    return 10 * pow;
  }

  function shapeSvg(shape, cx, cy, r, cls) {
    if (shape === 'square') {
      return `<rect class="viz-mark-shape ${cls}" x="${(cx - r).toFixed(1)}" y="${(cy - r).toFixed(1)}" width="${(r * 2).toFixed(1)}" height="${(r * 2).toFixed(1)}" rx="1"/>`;
    }
    if (shape === 'diamond') {
      const d = r * 1.25;
      return `<polygon class="viz-mark-shape ${cls}" points="${cx.toFixed(1)},${(cy - d).toFixed(1)} ${(cx + d).toFixed(1)},${cy.toFixed(1)} ${cx.toFixed(1)},${(cy + d).toFixed(1)} ${(cx - d).toFixed(1)},${cy.toFixed(1)}"/>`;
    }
    if (shape === 'triangle') {
      const h = r * 1.25;
      return `<polygon class="viz-mark-shape ${cls}" points="${cx.toFixed(1)},${(cy - h).toFixed(1)} ${(cx + h).toFixed(1)},${(cy + h * 0.85).toFixed(1)} ${(cx - h).toFixed(1)},${(cy + h * 0.85).toFixed(1)}"/>`;
    }
    return `<circle class="viz-mark-shape ${cls}" cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${r.toFixed(1)}"/>`;
  }

  function buildParetoScatterSvg({
    points = [],
    xLabel = 'X',
    yLabel = 'Y',
    xMin = 0,
    xMax = 1,
    yMin = 0,
    yMax = 1,
    refLines = [],
    paretoIds = [],
    ariaLabel = 'Pareto trade-off scatter plot',
    formatX = v => String(v),
    formatY = v => String(v),
  } = {}) {
    const valid = points.filter(p => Number.isFinite(p?.x) && Number.isFinite(p?.y));
    if (!valid.length) return '';
    const w = 720, h = 320, padL = 68, padR = 28, padT = 26, padB = 54;
    const plotW = w - padL - padR, plotH = h - padT - padB;
    const spanX = Math.max(xMax - xMin, 1e-9), spanY = Math.max(yMax - yMin, 1e-9);
    const px = v => padL + ((v - xMin) / spanX) * plotW;
    const py = v => padT + plotH - ((v - yMin) / spanY) * plotH;

    let body = '';
    for (let i = 0; i <= 4; i += 1) {
      const yv = yMin + (spanY * i) / 4, yPos = py(yv);
      body += `<line class="${i === 0 ? 'viz-axis' : 'viz-gridline'}" x1="${padL}" y1="${yPos.toFixed(1)}" x2="${w - padR}" y2="${yPos.toFixed(1)}"/>`;
      body += `<text class="viz-tick" x="${padL - 8}" y="${(yPos + 3.5).toFixed(1)}" text-anchor="end">${esc(formatY(yv))}</text>`;
      const xv = xMin + (spanX * i) / 4, xPos = px(xv);
      body += `<line class="${i === 0 ? 'viz-axis' : 'viz-gridline'}" x1="${xPos.toFixed(1)}" y1="${padT}" x2="${xPos.toFixed(1)}" y2="${padT + plotH}"/>`;
      body += `<text class="viz-tick" x="${xPos.toFixed(1)}" y="${(padT + plotH + 18).toFixed(1)}" text-anchor="middle">${esc(formatX(xv))}</text>`;
    }

    for (const ref of refLines) {
      if (ref.axis === 'y' && Number.isFinite(ref.value) && ref.value >= yMin && ref.value <= yMax) {
        const yPos = py(ref.value);
        body += `<line class="${ref.muted ? 'viz-ref-line-muted' : 'viz-ref-line'}" x1="${padL}" y1="${yPos.toFixed(1)}" x2="${w - padR}" y2="${yPos.toFixed(1)}"/>`;
        if (ref.label) body += `<text class="${ref.muted ? 'viz-ref-label-muted' : 'viz-ref-label'}" x="${w - padR - 4}" y="${(yPos - 6).toFixed(1)}" text-anchor="end">${esc(ref.label)}</text>`;
      } else if (ref.axis === 'x' && Number.isFinite(ref.value) && ref.value >= xMin && ref.value <= xMax) {
        const xPos = px(ref.value);
        body += `<line class="${ref.muted ? 'viz-ref-line-muted' : 'viz-ref-line'}" x1="${xPos.toFixed(1)}" y1="${padT}" x2="${xPos.toFixed(1)}" y2="${padT + plotH}"/>`;
        if (ref.label) body += `<text class="${ref.muted ? 'viz-ref-label-muted' : 'viz-ref-label'}" x="${(xPos + 6).toFixed(1)}" y="${(padT + 14).toFixed(1)}" text-anchor="start">${esc(ref.label)}</text>`;
      }
    }

    if (paretoIds.length >= 2) {
      const frontier = paretoIds.map(id => valid.find(p => p.id === id)).filter(Boolean).sort((a, b) => a.x - b.x);
      if (frontier.length >= 2) {
        body += `<polyline class="viz-pareto-line" points="${frontier.map(p => `${px(p.x).toFixed(1)},${py(p.y).toFixed(1)}`).join(' ')}"/>`;
      }
    }

    valid.forEach((p, idx) => {
      const cx = px(p.x), cy = py(p.y);
      const colorCls = p.colorClass || `viz-fill-c${idx % 5}`;
      const detail = p.detail || `${p.label}: ${formatX(p.x)}, ${formatY(p.y)}`;
      const anchor = p.labelAnchor || (cx > w - padR - 110 ? 'end' : 'start');
      const labelDx = p.labelOffsetX != null ? p.labelOffsetX : (anchor === 'end' ? -10 : 10);
      const labelDy = p.labelOffsetY != null ? p.labelOffsetY : (idx % 2 === 0 ? -7 : 14);
      body += `<g class="viz-mark" tabindex="0" role="button" data-detail="${esc(detail)}" aria-label="${esc(detail)}"><title>${esc(detail)}</title>${shapeSvg(p.shape || 'circle', cx, cy, p.radius || 5.8, colorCls)}<text class="viz-tick" x="${(cx + labelDx).toFixed(1)}" y="${(cy + labelDy).toFixed(1)}" text-anchor="${anchor}">${esc(p.shortLabel || p.label)}</text></g>`;
    });

    body += `<text class="viz-label" x="${(padL + w - padR) / 2}" y="${h - 12}" text-anchor="middle">${esc(xLabel)}</text>`;
    body += `<text class="viz-label" x="18" y="${(padT + padT + plotH) / 2}" text-anchor="middle" transform="rotate(-90 18 ${(padT + padT + plotH) / 2})">${esc(yLabel)}</text>`;
    return `<div class="viz-svg-scroll" tabindex="0" role="region" aria-label="${esc(ariaLabel)}"><svg class="viz-svg" viewBox="0 0 ${w} ${h}" role="group" aria-label="${esc(ariaLabel)}">${body}</svg></div>`;
  }

  function buildDumbbellSvg({
    rows = [],
    xMin = 0,
    xMax = 1,
    xLabel = '',
    startLabel = 'Before',
    endLabel = 'After',
    formatVal = v => String(v),
    ariaLabel = 'Paired comparison dumbbell chart',
  } = {}) {
    const valid = rows.filter(r => Number.isFinite(r?.startVal) && Number.isFinite(r?.endVal));
    if (!valid.length) return '';
    const w = 720, rowH = 34, padL = 175, padR = 96, padT = 26, padB = 46;
    const plotW = w - padL - padR, h = padT + valid.length * rowH + padB;
    const spanX = Math.max(xMax - xMin, 1e-9);
    const px = v => padL + ((v - xMin) / spanX) * plotW;

    let body = '';
    for (let i = 0; i <= 4; i += 1) {
      const xv = xMin + (spanX * i) / 4, xPos = px(xv);
      body += `<line class="${i === 0 ? 'viz-axis' : 'viz-gridline'}" x1="${xPos.toFixed(1)}" y1="${padT}" x2="${xPos.toFixed(1)}" y2="${padT + valid.length * rowH}"/>`;
      body += `<text class="viz-tick" x="${xPos.toFixed(1)}" y="${(padT + valid.length * rowH + 18).toFixed(1)}" text-anchor="middle">${esc(formatVal(xv))}</text>`;
    }

    valid.forEach((r, i) => {
      const cy = padT + i * rowH + rowH / 2;
      const x1 = px(r.startVal), x2 = px(r.endVal);
      const delta = (r.endVal - r.startVal) * (r.deltaScale ?? 100);
      const deltaText = r.deltaText || `${delta > 0 ? '+' : ''}${delta.toFixed(2)} pp`;
      const stemCls = Math.abs(r.endVal - r.startVal) < 1e-6
        ? 'viz-dumbbell-stem'
        : (r.endVal > r.startVal ? 'viz-dumbbell-stem viz-dumbbell-stem-pos' : 'viz-dumbbell-stem viz-dumbbell-stem-neg');
      const d = 5.6;
      const detail = r.detail || `${r.label}: ${startLabel} ${formatVal(r.startVal)} → ${endLabel} ${formatVal(r.endVal)} (${deltaText})`;
      body += `<g class="viz-mark" tabindex="0" role="button" data-detail="${esc(detail)}" aria-label="${esc(detail)}"><title>${esc(detail)}</title>`;
      body += `<text class="viz-tick" x="${padL - 10}" y="${(cy + 3.5).toFixed(1)}" text-anchor="end">${esc(r.label)}</text>`;
      body += `<line class="${stemCls}" x1="${x1.toFixed(1)}" y1="${cy.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${cy.toFixed(1)}"/>`;
      body += `<circle class="viz-mark-shape viz-dumbbell-start" cx="${x1.toFixed(1)}" cy="${cy.toFixed(1)}" r="4.8"/>`;
      body += `<polygon class="viz-mark-shape viz-dumbbell-end" points="${x2.toFixed(1)},${(cy - d).toFixed(1)} ${(x2 + d).toFixed(1)},${cy.toFixed(1)} ${x2.toFixed(1)},${(cy + d).toFixed(1)} ${(x2 - d).toFixed(1)},${cy.toFixed(1)}"/>`;
      body += `<text class="viz-bar-val" x="${w - padR + 10}" y="${(cy + 3.5).toFixed(1)}" text-anchor="start">${esc(deltaText)}</text>`;
      body += `</g>`;
    });

    if (xLabel) body += `<text class="viz-label" x="${(padL + w - padR) / 2}" y="${h - 8}" text-anchor="middle">${esc(xLabel)}</text>`;
    const legend = `<div class="viz-legend"><span class="viz-legend-item"><span class="viz-swatch is-hollow" aria-hidden="true"></span>${esc(startLabel)}</span><span class="viz-legend-item"><span class="viz-swatch is-diamond" aria-hidden="true"></span>${esc(endLabel)}</span></div>`;
    return `<div class="viz-svg-scroll" tabindex="0" role="region" aria-label="${esc(ariaLabel)}"><svg class="viz-svg" viewBox="0 0 ${w} ${h}" role="group" aria-label="${esc(ariaLabel)}">${body}</svg></div>${legend}`;
  }

  function buildHorizontalBarSvg({
    items = [],
    maxVal,
    xLabel = '',
    refLine = null,
    formatVal = v => String(v),
    ariaLabel = 'Horizontal bar chart',
    uid = 'hbar',
  } = {}) {
    const valid = items.filter(it => Number.isFinite(it?.value) && it.value >= 0);
    if (!valid.length) return '';
    const safeUid = String(uid).replace(/[^a-zA-Z0-9_-]/g, '');
    const w = 720, rowH = 29, padL = 195, padR = 92, padT = 22, padB = 42;
    const plotW = w - padL - padR, h = padT + valid.length * rowH + padB;
    const computedMax = Number.isFinite(maxVal) && maxVal > 0
      ? maxVal
      : Math.max(...valid.map(it => it.value), 0.001) * 1.1;
    const px = v => padL + Math.min(1, Math.max(0, v / computedMax)) * plotW;

    let body = `<defs><pattern id="${safeUid}-hatch-1" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" class="viz-fill-c1"/><line x1="0" y1="0" x2="0" y2="6" stroke="currentColor" stroke-opacity="0.35" stroke-width="2"/></pattern><pattern id="${safeUid}-hatch-2" width="5" height="5" patternUnits="userSpaceOnUse"><rect width="5" height="5" class="viz-fill-c2"/><line x1="0" y1="0" x2="5" y2="0" stroke="currentColor" stroke-opacity="0.35" stroke-width="1.6"/></pattern></defs>`;
    const step = niceStep(computedMax, 4);
    for (let v = 0; v <= computedMax + step * 0.001; v += step) {
      if (v > computedMax * 1.001) break;
      const xPos = px(v);
      body += `<line class="${v === 0 ? 'viz-axis' : 'viz-gridline'}" x1="${xPos.toFixed(1)}" y1="${padT}" x2="${xPos.toFixed(1)}" y2="${padT + valid.length * rowH}"/>`;
      body += `<text class="viz-tick" x="${xPos.toFixed(1)}" y="${(padT + valid.length * rowH + 16).toFixed(1)}" text-anchor="middle">${esc(formatVal(v))}</text>`;
    }

    valid.forEach((it, i) => {
      const cy = padT + i * rowH, barH = 18, barY = cy + (rowH - barH) / 2;
      const barW = Math.max(it.value > 0 ? 2 : 0, px(it.value) - padL);
      const fillAttr = it.pattern === 'hatch-1' ? `url(#${safeUid}-hatch-1)` : it.pattern === 'hatch-2' ? `url(#${safeUid}-hatch-2)` : '';
      const barCls = it.colorClass || `viz-fill-c${i % 5}`;
      const detail = it.detail || `${it.label}: ${formatVal(it.value)}`;
      const labelText = it.label.length > 29 ? `${it.label.slice(0, 27)}…` : it.label;
      body += `<g class="viz-mark" tabindex="0" role="button" data-detail="${esc(detail)}" aria-label="${esc(detail)}"><title>${esc(detail)}</title>`;
      body += `<text class="viz-tick" x="${padL - 8}" y="${(barY + 12.5).toFixed(1)}" text-anchor="end">${esc(labelText)}</text>`;
      body += `<rect class="viz-bar-bg" x="${padL}" y="${barY.toFixed(1)}" width="${plotW}" height="${barH}" rx="2"/>`;
      body += fillAttr
        ? `<rect class="viz-mark-shape viz-bar-rect" fill="${fillAttr}" x="${padL}" y="${barY.toFixed(1)}" width="${barW.toFixed(1)}" height="${barH}" rx="2"/>`
        : `<rect class="viz-mark-shape viz-bar-rect ${barCls}" x="${padL}" y="${barY.toFixed(1)}" width="${barW.toFixed(1)}" height="${barH}" rx="2"/>`;
      body += `<text class="viz-bar-val" x="${(padL + barW + 6).toFixed(1)}" y="${(barY + 12.5).toFixed(1)}" text-anchor="start">${esc(it.valueLabel || formatVal(it.value))}</text></g>`;
    });

    if (refLine && Number.isFinite(refLine.value) && refLine.value >= 0 && refLine.value <= computedMax) {
      const rx = px(refLine.value);
      body += `<line class="${refLine.muted ? 'viz-ref-line-muted' : 'viz-ref-line'}" x1="${rx.toFixed(1)}" y1="${padT - 6}" x2="${rx.toFixed(1)}" y2="${padT + valid.length * rowH}"/>`;
      if (refLine.label) body += `<text class="${refLine.muted ? 'viz-ref-label-muted' : 'viz-ref-label'}" x="${rx.toFixed(1)}" y="${padT - 9}" text-anchor="middle">${esc(refLine.label)}</text>`;
    }
    if (xLabel) body += `<text class="viz-label" x="${(padL + w - padR) / 2}" y="${h - 6}" text-anchor="middle">${esc(xLabel)}</text>`;
    return `<div class="viz-svg-scroll" tabindex="0" role="region" aria-label="${esc(ariaLabel)}"><svg class="viz-svg" viewBox="0 0 ${w} ${h}" role="group" aria-label="${esc(ariaLabel)}">${body}</svg></div>`;
  }

  function buildTimelineSvg({
    labels = [],
    series = [],
    splitMarkers = [],
    yLabel = '',
    xLabel = '',
    yMin = 0,
    yMax,
    formatY = v => String(v),
    ariaLabel = 'Timeline line chart',
  } = {}) {
    if (!labels.length || !series.length) return '';
    const allVals = series.flatMap(s => s.values.filter(Number.isFinite));
    if (!allVals.length) return '';
    const computedMax = Number.isFinite(yMax) ? yMax : Math.max(...allVals, 1) * 1.1;
    const w = 720, h = 285, padL = 62, padR = 24, padT = 24, padB = 52;
    const plotW = w - padL - padR, plotH = h - padT - padB;
    const spanY = Math.max(computedMax - yMin, 1e-9);
    const px = i => labels.length === 1 ? padL + plotW / 2 : padL + (i / (labels.length - 1)) * plotW;
    const py = v => padT + plotH - ((v - yMin) / spanY) * plotH;

    let body = '';
    for (let i = 0; i <= 4; i += 1) {
      const yv = yMin + (spanY * i) / 4, yPos = py(yv);
      body += `<line class="${i === 0 ? 'viz-axis' : 'viz-gridline'}" x1="${padL}" y1="${yPos.toFixed(1)}" x2="${w - padR}" y2="${yPos.toFixed(1)}"/>`;
      body += `<text class="viz-tick" x="${padL - 8}" y="${(yPos + 3.5).toFixed(1)}" text-anchor="end">${esc(formatY(yv))}</text>`;
    }

    const tickCount = Math.min(labels.length, 6), shown = new Set();
    for (let t = 0; t < tickCount; t += 1) {
      const idx = tickCount === 1 ? 0 : Math.round((t / (tickCount - 1)) * (labels.length - 1));
      if (shown.has(idx)) continue;
      shown.add(idx);
      const xPos = px(idx);
      body += `<line class="viz-axis" x1="${xPos.toFixed(1)}" y1="${padT + plotH}" x2="${xPos.toFixed(1)}" y2="${padT + plotH + 4}"/>`;
      body += `<text class="viz-tick" x="${xPos.toFixed(1)}" y="${(padT + plotH + 18).toFixed(1)}" text-anchor="middle">${esc(labels[idx])}</text>`;
    }

    for (const marker of splitMarkers) {
      const idx = Number.isInteger(marker.index) ? marker.index : labels.indexOf(marker.label);
      if (idx < 0 || idx >= labels.length) continue;
      const xPos = px(idx);
      body += `<line class="viz-ref-line" x1="${xPos.toFixed(1)}" y1="${padT}" x2="${xPos.toFixed(1)}" y2="${padT + plotH}"/>`;
      if (marker.title) {
        const alignEnd = xPos > w - padR - 140;
        body += `<text class="viz-ref-label" x="${(alignEnd ? xPos - 5 : xPos + 4).toFixed(1)}" y="${(padT + 12).toFixed(1)}" text-anchor="${alignEnd ? 'end' : 'start'}">${esc(marker.title)}</text>`;
      }
    }

    const showDots = labels.length <= 24;
    let legendItems = '';
    series.forEach((s, sIdx) => {
      const cls = `viz-c${sIdx % 5}`, fillCls = `viz-fill-c${sIdx % 5}`;
      const pts = [];
      s.values.forEach((v, i) => { if (Number.isFinite(v)) pts.push(`${px(i).toFixed(1)},${py(v).toFixed(1)}`); });
      if (pts.length >= 2) body += `<polyline class="viz-series ${cls}" points="${pts.join(' ')}"/>`;
      const stepSample = showDots ? 1 : Math.max(1, Math.floor(labels.length / 10));
      for (let i = 0; i < labels.length; i += stepSample) {
        const v = s.values[i];
        if (!Number.isFinite(v)) continue;
        const detail = `${s.name} · ${labels[i]}: ${formatY(v)}`;
        body += `<g class="viz-mark" tabindex="0" role="button" data-detail="${esc(detail)}" aria-label="${esc(detail)}"><title>${esc(detail)}</title><circle class="viz-mark-shape ${fillCls}" cx="${px(i).toFixed(1)}" cy="${py(v).toFixed(1)}" r="${showDots ? 3.6 : 2.8}"/></g>`;
      }
      legendItems += `<span class="viz-legend-item"><span class="viz-swatch is-c${sIdx % 5}" aria-hidden="true"></span>${esc(s.name)}</span>`;
    });

    if (xLabel) body += `<text class="viz-label" x="${(padL + w - padR) / 2}" y="${h - 10}" text-anchor="middle">${esc(xLabel)}</text>`;
    if (yLabel) body += `<text class="viz-label" x="16" y="${(padT + padT + plotH) / 2}" text-anchor="middle" transform="rotate(-90 16 ${(padT + padT + plotH) / 2})">${esc(yLabel)}</text>`;
    return `<div class="viz-svg-scroll" tabindex="0" role="region" aria-label="${esc(ariaLabel)}"><svg class="viz-svg" viewBox="0 0 ${w} ${h}" role="group" aria-label="${esc(ariaLabel)}">${body}</svg></div><div class="viz-legend">${legendItems}</div>`;
  }

  function buildScoreShiftSvg({
    before,
    after,
    threshold = 0.5,
    truthLabel = '',
    ariaLabel = 'Malicious score shift across decision threshold',
  } = {}) {
    if (!Number.isFinite(Number(before)) || !Number.isFinite(Number(after))) return '';
    const b = Math.max(0, Math.min(1, Number(before)));
    const a = Math.max(0, Math.min(1, Number(after)));
    const t = Math.max(0, Math.min(1, Number(threshold)));
    const w = 640, h = 104, padL = 36, padR = 36, trackW = w - padL - padR, trackY = 42, trackH = 18;
    const px = v => padL + v * trackW;
    const bx = px(b), ax = px(a), tx = px(t);
    const flipped = (b >= t) !== (a >= t);
    const caption = flipped
      ? `Threshold crossed: ${(b * 100).toFixed(2)}% → ${(a * 100).toFixed(2)}% (cutoff ${(t * 100).toFixed(0)}%)`
      : `Same side of ${(t * 100).toFixed(0)}% cutoff: ${(b * 100).toFixed(2)}% → ${(a * 100).toFixed(2)}%`;
    const arrowPath = Math.abs(ax - bx) >= 6
      ? `<line class="viz-ruler-arrow" x1="${bx.toFixed(1)}" y1="${(trackY + trackH / 2).toFixed(1)}" x2="${ax.toFixed(1)}" y2="${(trackY + trackH / 2).toFixed(1)}"/>`
      : '';
    const labelStart = `${(b * 100).toFixed(2)}%`, labelEnd = `${(a * 100).toFixed(2)}%`;
    return `<div class="viz-score-ruler"><svg class="viz-svg viz-svg-compact" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(ariaLabel)}"><rect class="viz-ruler-benign" x="${padL}" y="${trackY}" width="${(tx - padL).toFixed(1)}" height="${trackH}"/><rect class="viz-ruler-malicious" x="${tx.toFixed(1)}" y="${trackY}" width="${(padL + trackW - tx).toFixed(1)}" height="${trackH}"/><rect class="viz-ruler-track" fill-opacity="0" x="${padL}" y="${trackY}" width="${trackW}" height="${trackH}" rx="2"/><line class="viz-ruler-threshold" x1="${tx.toFixed(1)}" y1="${trackY - 12}" x2="${tx.toFixed(1)}" y2="${trackY + trackH + 14}"/><text class="viz-tick" x="${padL}" y="${trackY + trackH + 18}" text-anchor="start">0% Benign</text><text class="viz-label" x="${tx.toFixed(1)}" y="${trackY - 16}" text-anchor="middle">${(t * 100).toFixed(0)}% threshold</text><text class="viz-tick" x="${padL + trackW}" y="${trackY + trackH + 18}" text-anchor="end">100% Malicious</text>${arrowPath}<circle class="viz-ruler-start" cx="${bx.toFixed(1)}" cy="${(trackY + trackH / 2).toFixed(1)}" r="6"><title>Before: ${esc(labelStart)}</title></circle><circle class="viz-ruler-end" cx="${ax.toFixed(1)}" cy="${(trackY + trackH / 2).toFixed(1)}" r="6"><title>After: ${esc(labelEnd)}</title></circle><text class="viz-bar-val" x="${bx.toFixed(1)}" y="${trackY + trackH + 34}" text-anchor="${b < 0.15 ? 'start' : b > 0.85 ? 'end' : 'middle'}">${esc(labelStart)}${truthLabel ? ` · ${esc(truthLabel)}` : ''}</text>${Math.abs(ax - bx) >= 54 ? `<text class="viz-bar-val" x="${ax.toFixed(1)}" y="${trackY - 4}" text-anchor="${a < 0.15 ? 'start' : a > 0.85 ? 'end' : 'middle'}">${esc(labelEnd)}</text>` : ''}</svg><p class="viz-ruler-caption">${esc(caption)}</p></div>`;
  }

  function wireDetailReadout(container) {
    if (!container?.querySelectorAll) return;
    const readout = container.querySelector?.('[data-viz-detail]');
    if (!readout) return;
    container.querySelectorAll('[data-detail]').forEach(el => {
      const show = () => {
        const text = el.dataset?.detail || el.getAttribute?.('data-detail') || '';
        if (text) readout.textContent = text;
      };
      el.addEventListener?.('mouseenter', show);
      el.addEventListener?.('focus', show);
      el.addEventListener?.('click', show);
      el.addEventListener?.('keydown', evt => {
        if (evt.key === 'Enter' || evt.key === ' ') {
          evt.preventDefault?.();
          show();
        }
      });
    });
  }

  const viz = Object.freeze({
    prefersReducedMotion,
    buildParetoScatterSvg,
    buildDumbbellSvg,
    buildHorizontalBarSvg,
    buildTimelineSvg,
    buildScoreShiftSvg,
    wireDetailReadout,
  });

  if (typeof module !== 'undefined') module.exports = viz;
  if (typeof window !== 'undefined') window.ARSM_VIZ = viz;
})();
