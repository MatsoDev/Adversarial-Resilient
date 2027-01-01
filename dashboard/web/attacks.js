'use strict';
(() => {
  const shared = (typeof window !== 'undefined' && window.ARSM_COMMON) ||
    (typeof require === 'function' ? require('./common.js') : null);
  const esc = shared.esc;
  const pct = shared.pct;
  const number = value => shared.number(value, 5);
  const setBusy = shared.setBusy;
  function selectRows(experiment, norm, attack) {
    return experiment.results.filter(r => r.norm === norm && (attack === 'all' || r.attack === attack));
  }
  function seriesKey(row) {
    const parameters = {...row.parameters};
    delete parameters.epsilon;
    return `${row.attack} ${JSON.stringify(parameters)}`;
  }
  function seriesLabel(row) {
    return row.attack === 'PGD'
      ? `PGD · step ${row.parameters.step_size} · ${row.parameters.iterations}it`
      : row.attack;
  }
  function compareSeries(a, b) {
    const rank = row => row.attack === 'FGSM' ? 0 : row.attack === 'PGD' ? 1 : 2;
    const diff = rank(a) - rank(b);
    if (diff !== 0) return diff;
    const stepDiff = (a.parameters.step_size ?? 0) - (b.parameters.step_size ?? 0);
    if (stepDiff !== 0) return stepDiff;
    const iterDiff = (a.parameters.iterations ?? 0) - (b.parameters.iterations ?? 0);
    if (iterDiff !== 0) return iterDiff;
    return seriesKey(a).localeCompare(seriesKey(b));
  }
  function groupSeries(rows) {
    const groups = new Map();
    rows.forEach(row => {
      const key = seriesKey(row);
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(row);
    });
    return [...groups.values()]
      .map(values => values.sort((a, b) => a.parameters.epsilon - b.parameters.epsilon))
      .sort((a, b) => compareSeries(a[0], b[0]));
  }
  function niceStep(range, targetTicks = 4) {
    const rough = Math.max(range, 1e-6) / targetTicks;
    const pow = Math.pow(10, Math.floor(Math.log10(rough)));
    const frac = rough / pow;
    if (frac <= 1) return pow;
    if (frac <= 1.5) return 1.5 * pow;
    if (frac <= 2) return 2 * pow;
    if (frac <= 2.5) return 2.5 * pow;
    if (frac <= 5) return 5 * pow;
    return 10 * pow;
  }
  function fmtCleanNum(v) {
    if (Math.abs(v) < 1e-12) return '0';
    if (Math.abs(v) >= 1) return Number(v.toFixed(2)).toString();
    if (Math.abs(v) >= 0.01) return Number(v.toFixed(3)).toString();
    return Number(v.toFixed(4)).toString();
  }
  function fmtBarCompact(v, metric) {
    if (Math.abs(v) < 1e-12) return '0';
    if (metric === 'L0') return v >= 10 ? Number(v.toFixed(1)).toString() : v.toFixed(2);
    if (Math.abs(v) >= 1) return v.toFixed(2);
    if (Math.abs(v) >= 0.01) return v.toFixed(3);
    return v.toFixed(4);
  }
  function fmtBarSolo(v, metric) {
    if (Math.abs(v) < 1e-12) return '0';
    if (metric === 'L0') return v >= 10 ? v.toFixed(2) : v.toFixed(3);
    if (Math.abs(v) >= 1) return v.toFixed(3);
    return v.toFixed(4);
  }
  function detectTiedEpsilons(groups, epsilons, valueForRow) {
    const tied = new Set();
    if (groups.length < 2) return tied;
    epsilons.forEach(eps => {
      const vals = [];
      for (const group of groups) {
        const match = group.find(r => r.parameters.epsilon === eps);
        const val = match ? valueForRow(match) : null;
        if (val == null) return;
        vals.push(val);
      }
      if (Math.max(...vals) - Math.min(...vals) < 1e-9) tied.add(eps);
    });
    return tied;
  }
  function tieBadgeLabel(seriesCount, epsilons, tied) {
    const nonZeroEps = epsilons.filter(e => e > 0);
    const nonZeroTied = nonZeroEps.filter(e => tied.has(e));
    if (!nonZeroTied.length) return '';
    // Check if the tied non-zero epsilons form a contiguous upper suffix (e.g. ε ≥ 0.05).
    const firstTiedIdx = nonZeroEps.indexOf(nonZeroTied[0]);
    const isSuffix = nonZeroTied.length === nonZeroEps.length - firstTiedIdx;
    if (isSuffix && nonZeroTied.length >= 2) {
      return `All ${seriesCount} attack series tied at ε ≥ ${nonZeroTied[0]}`;
    }
    return `All ${seriesCount} attack series tied at ε = ${nonZeroTied.join(', ')}`;
  }
  function outcomeHeatmap(rows, {
    metric = 'accuracy-change',
    ariaLabel = 'Outcome heatmap matrix across attack configurations and epsilon values',
  } = {}) {
    const eligible = rows.filter(r => r.norm === 'Linf' && r.attack !== 'CW-L2');
    if (!eligible.length) {
      return '<p>CW-L2 uses optimization parameters and L2 distortion. No epsilon curve applies.</p>';
    }
    const isDelta = metric === 'accuracy-change';
    const valueOf = row => {
      if (isDelta) {
        const clean = row.metrics.clean_accuracy;
        const attacked = row.metrics.attacked_accuracy;
        return clean == null || attacked == null ? null : (clean - attacked) * 100;
      }
      return row.metrics.attack_success_rate;
    };
    const rawValues = eligible.map(valueOf).filter(v => v != null);
    if (!rawValues.length) {
      return '<p>No measured values are available for this metric.</p>';
    }
    const groups = groupSeries(eligible);
    const epsilons = [...new Set(eligible.map(r => r.parameters.epsilon))].sort((a, b) => a - b);
    const maxVal = Math.max(...rawValues, 0);
    const heatLevel = value => {
      if (value == null || value <= 1e-12 || maxVal <= 1e-12) return 0;
      const ratio = value / maxVal;
      if (ratio <= 0.25) return 1;
      if (ratio <= 0.5) return 2;
      if (ratio <= 0.75) return 3;
      return 4;
    };
    const clean = eligible[0].metrics;
    const tied = detectTiedEpsilons(groups, epsilons, valueOf);
    const tieText = tieBadgeLabel(groups.length, epsilons, tied);
    const baselineChip = isDelta && clean.clean_accuracy != null
      ? `<span class="heatmap-chip" dir="ltr">Clean baseline: <strong>${pct(clean.clean_accuracy)}</strong> (${esc(clean.clean_correct)}/${esc(clean.samples)})</span>`
      : '';
    const tieBadge = tieText
      ? `<span class="heatmap-tie-badge">${esc(tieText)}</span>`
      : '';
    const metaBar = (baselineChip || tieBadge)
      ? `<div class="heatmap-meta">${baselineChip}${tieBadge}</div>`
      : '';
    const formatMax = isDelta ? `${maxVal.toFixed(2)} pp` : pct(maxVal);
    const formatZero = isDelta ? '0.00 pp' : '0.00%';
    const note = isDelta
      ? 'Accuracy change is clean minus attacked accuracy (percentage points, pp) on identical selected rows. Positive values show accuracy lost; shading scales relative to the maximum value in this view.'
      : 'Attack success rate (ASR) counts initially correct rows flipped by the attack (both benign and malicious). Shading scales relative to the maximum value in this view.';
    const colHeaders = epsilons.map(eps => {
      const colTie = eps > 0 && tied.has(eps) ? '<span class="heatmap-col-tie">tied</span>' : '';
      return `<th scope="col"><span class="heatmap-col-eps" dir="ltr">ε = ${esc(eps)}</span>${colTie}</th>`;
    }).join('');
    let firstFocusable = true;
    const bodyRows = groups.map((values, rowIdx) => {
      const label = seriesLabel(values[0]);
      const colorIdx = rowIdx % 5;
      const byEps = new Map(values.map(r => [r.parameters.epsilon, r]));
      const cells = epsilons.map((eps, colIdx) => {
        const row = byEps.get(eps);
        if (!row) {
          return `<td class="heatmap-td heatmap-missing"><span class="heatmap-empty">—</span></td>`;
        }
        const val = valueOf(row);
        if (val == null) {
          return `<td class="heatmap-td heatmap-missing"><span class="heatmap-empty">Unavailable</span></td>`;
        }
        const m = row.metrics;
        const level = heatLevel(val);
        const primaryText = isDelta ? `${val.toFixed(2)} pp` : pct(val);
        const flipText = m.asr_denominator > 0
          ? `${m.successful_attacks}/${m.asr_denominator} flipped`
          : '0 eligible';
        const deltaText = m.clean_accuracy == null || m.attacked_accuracy == null
          ? 'Unavailable'
          : `${((m.clean_accuracy - m.attacked_accuracy) * 100).toFixed(2)} pp`;
        const asrText = m.attack_success_rate == null
          ? 'Unavailable'
          : `${pct(m.attack_success_rate)} (${m.successful_attacks}/${m.asr_denominator} flipped)`;
        const detail = isDelta
          ? `${label} · ε ${eps} · ${primaryText} (${pct(m.clean_accuracy)} → ${pct(m.attacked_accuracy)}) · ASR ${asrText} · L0 ${number(m.mean_norms.L0)} · L2 ${number(m.mean_norms.L2)} · L∞ ${number(m.mean_norms.Linf)}`
          : `${label} · ε ${eps} · ASR ${asrText} · Δ accuracy ${deltaText} · L0 ${number(m.mean_norms.L0)} · L2 ${number(m.mean_norms.L2)} · L∞ ${number(m.mean_norms.Linf)}`;
        const tabindex = firstFocusable ? '0' : '-1';
        firstFocusable = false;
        return `<td class="heatmap-td" data-heat="${level}"><button type="button" class="heatmap-cell" tabindex="${tabindex}" data-row="${rowIdx}" data-col="${colIdx}" data-detail="${esc(detail)}" title="${esc(detail)}" aria-label="${esc(`${label}, epsilon ${eps}: ${primaryText}, ${flipText}`)}"><span class="heatmap-value" dir="ltr">${esc(primaryText)}</span><span class="heatmap-sub" dir="ltr">${esc(flipText)}</span></button></td>`;
      }).join('');
      return `<tr><th scope="row"><span class="heatmap-row-label"><span class="bar-swatch b${colorIdx}" aria-hidden="true"></span><span>${esc(label)}</span></span></th>${cells}</tr>`;
    }).join('');
    const scaleSwatches = [0, 1, 2, 3, 4].map(lvl => `<span class="heatmap-scale-step" data-heat="${lvl}" aria-hidden="true"></span>`).join('');
    const scaleLegend = `<div class="heatmap-scale"><span class="heatmap-scale-label">Relative magnitude</span><span dir="ltr">${esc(formatZero)}</span><span class="heatmap-scale-bar">${scaleSwatches}</span><span dir="ltr">${esc(formatMax)}</span></div>`;
    return `<p class="attack-chart-note">${note}</p>${metaBar}<div class="attack-heatmap-scroll" tabindex="0" role="region" aria-label="${esc(ariaLabel)}"><table class="attack-heatmap"><caption class="sr-only">${esc(ariaLabel)}</caption><thead><tr><th scope="col" class="heatmap-corner">Configuration</th>${colHeaders}</tr></thead><tbody>${bodyRows}</tbody></table></div>${scaleLegend}<p class="point-detail" data-point-detail role="status" dir="auto">Hover or focus a matrix cell to inspect exact scores, flip counts, and perturbation norms.</p><p class="chart-scroll-hint">Scroll horizontally to view all epsilon columns. Exact values are in the table below.</p>`;
  }
  function normsMatchExactly(eligible) {
    if (!eligible.length) return false;
    return eligible.every(row => {
      const norms = row.metrics?.mean_norms;
      if (!norms || norms.L2 == null || norms.Linf == null) return false;
      return Math.abs(norms.L2 - norms.Linf) < 1e-12 && (norms.L0 == null || norms.L0 <= 1 + 1e-9);
    });
  }
  function groupedBarChart(rows, {
    metric = 'L2',
    yLabel = '',
    ariaLabel = 'Grouped bar chart comparing mean perturbation norms across epsilon values',
  } = {}) {
    const eligible = rows.filter(r => r.norm === 'Linf' && r.attack !== 'CW-L2');
    if (!eligible.length) {
      return '<p>CW-L2 uses optimization parameters and L2 distortion. No epsilon curve applies.</p>';
    }
    const valueOf = row => row.metrics?.mean_norms?.[metric] ?? null;
    const rawValues = eligible.map(valueOf).filter(v => v != null);
    if (!rawValues.length) {
      return '<p>No measured values are available for this metric.</p>';
    }
    const groups = groupSeries(eligible);
    const epsilons = [...new Set(eligible.map(r => r.parameters.epsilon))].sort((a, b) => a - b);
    const normName = metric === 'Linf' ? 'L∞' : metric;
    const maxRaw = Math.max(...rawValues, 0.001);
    const step = niceStep(maxRaw * 1.15, 4);
    const yMax = step * 4;
    const ticks = [0, 1, 2, 3, 4].map(i => Number((i * step).toFixed(6)));
    const plotLeft = 66;
    const plotRight = 774;
    const plotTop = 34;
    const plotBottom = 258;
    const plotW = plotRight - plotLeft;
    const plotH = plotBottom - plotTop;
    const y = v => plotBottom - plotH * (v / Math.max(yMax, 1e-9));
    const slotW = plotW / Math.max(epsilons.length, 1);
    const seriesCount = groups.length;
    const barGap = seriesCount > 3 ? 4 : 6;
    const clusterW = Math.min(slotW * 0.78, seriesCount * 26 + Math.max(0, seriesCount - 1) * barGap);
    const barW = Math.min(34, (clusterW - barGap * Math.max(0, seriesCount - 1)) / Math.max(seriesCount, 1));
    const usedClusterW = seriesCount * barW + Math.max(0, seriesCount - 1) * barGap;
    const bySeriesEps = groups.map(values => new Map(values.map(r => [r.parameters.epsilon, r])));

    let body = '';
    ticks.forEach((tv, idx) => {
      const cls = idx === 0 ? 'axis-baseline' : 'gridline';
      body += `<line class="${cls}" x1="${plotLeft}" x2="${plotRight}" y1="${y(tv)}" y2="${y(tv)}"/><text class="y-tick" x="${plotLeft - 10}" y="${y(tv) + 4}" text-anchor="end">${esc(fmtCleanNum(tv))}</text>`;
    });

    const clusterData = epsilons.map((eps, cIdx) => {
      const slotLeft = plotLeft + cIdx * slotW;
      const slotCenter = slotLeft + slotW / 2;
      const clusterLeft = slotCenter - usedClusterW / 2;
      const items = groups.map((values, sIdx) => {
        const row = bySeriesEps[sIdx].get(eps);
        const value = row ? valueOf(row) : null;
        return {
          sIdx,
          colorIdx: sIdx % 5,
          label: seriesLabel(values[0]),
          value,
          formatted: value == null ? '—' : number(value),
          exact: value == null ? '—' : value.toFixed(6),
        };
      });
      const summary = `ε ${eps} · Mean ${normName} — ${items.filter(item => item.value != null).map(item => `${item.label}: ${item.formatted}`).join(' | ')}`;
      return {eps, slotLeft, slotCenter, clusterLeft, items, summary};
    });

    // Transparent cluster hit zones sit behind bars for easy epsilon-wide hover/focus.
    clusterData.forEach(cluster => {
      body += `<rect class="bar-cluster-hit" x="${(cluster.slotLeft + 4).toFixed(2)}" y="${plotTop}" width="${Math.max(slotW - 8, 12).toFixed(2)}" height="${plotH}" data-cluster-eps="${esc(cluster.eps)}" data-tooltip="${esc(JSON.stringify({title: `ε = ${cluster.eps} · Mean ${normName}`, items: cluster.items}))}" data-detail="${esc(cluster.summary)}" tabindex="0" role="button" aria-label="${esc(cluster.summary)}"/>`;
    });

    // Track placed default labels per cluster so labels only appear where they fit cleanly.
    clusterData.forEach(cluster => {
      const allZero = cluster.items.every(item => item.value == null || Math.abs(item.value) < 1e-12);
      const placed = [];
      cluster.items.forEach((item, idx) => {
        if (item.value == null) return;
        const bx = cluster.clusterLeft + idx * (barW + barGap);
        const barCenter = bx + barW / 2;
        const rawH = plotH * (item.value / Math.max(yMax, 1e-9));
        const by = plotBottom - rawH;
        const payload = JSON.stringify({
          title: `ε = ${cluster.eps} · Mean ${normName}`,
          activeSeries: item.sIdx,
          items: cluster.items,
        });
        const barDetail = `${item.label} · ε ${cluster.eps} · Mean ${normName}: ${item.formatted}`;
        const visualH = rawH > 0 ? Math.max(rawH, 1.5) : 1.5;
        const visualY = rawH > 0 ? plotBottom - visualH : plotBottom - 1.5;
        const barCls = rawH > 0 ? `bar-rect b${item.colorIdx}` : `bar-rect bar-zero b${item.colorIdx}`;
        let labelsSvg = '';
        if (!allZero && rawH > 0) {
          const compact = fmtBarCompact(item.value, metric);
          const halfW = (compact.length * 5.4) / 2 + 1.5;
          const labelY = Math.max(plotTop - 6, by - 5);
          const collides = placed.some(prev =>
            Math.abs(barCenter - prev.x) < halfW + prev.halfW + 2 &&
            Math.abs(labelY - prev.y) < 11
          );
          if (!collides) {
            placed.push({x: barCenter, y: labelY, halfW});
            labelsSvg += `<text class="bar-value bar-value-default" x="${barCenter.toFixed(2)}" y="${labelY.toFixed(2)}" text-anchor="middle">${esc(compact)}</text>`;
          }
          labelsSvg += `<text class="bar-value bar-value-solo" x="${barCenter.toFixed(2)}" y="${labelY.toFixed(2)}" text-anchor="middle">${esc(fmtBarSolo(item.value, metric))}</text>`;
        } else if (allZero) {
          labelsSvg += `<text class="bar-value bar-value-solo" x="${barCenter.toFixed(2)}" y="${(plotBottom - 7).toFixed(2)}" text-anchor="middle">0</text>`;
        }
        body += `<g class="bar-series-group" data-series-index="${item.sIdx}"><rect class="${barCls}" x="${bx.toFixed(2)}" y="${visualY.toFixed(2)}" width="${barW.toFixed(2)}" height="${visualH.toFixed(2)}" rx="2" data-series-index="${item.sIdx}" data-cluster-eps="${esc(cluster.eps)}" data-tooltip="${esc(payload)}" data-detail="${esc(cluster.summary)}" aria-label="${esc(barDetail)}"><title>${esc(barDetail)}</title></rect>${labelsSvg}</g>`;
      });
      if (allZero) {
        body += `<text class="bar-value bar-value-default bar-zero-label" x="${cluster.slotCenter.toFixed(2)}" y="${(plotBottom - 7).toFixed(2)}" text-anchor="middle">0</text>`;
      }
      body += `<line class="axis-tick" x1="${cluster.slotCenter.toFixed(2)}" x2="${cluster.slotCenter.toFixed(2)}" y1="${plotBottom}" y2="${plotBottom + 5}"/><text class="x-tick" x="${cluster.slotCenter.toFixed(2)}" y="${plotBottom + 22}" text-anchor="middle">${esc(cluster.eps)}</text>`;
    });

    const xLabel = yLabel ? `ε · standardized model coordinates (${yLabel})` : 'ε · standardized model coordinates';
    body += `<text class="axis-label" x="${(plotLeft + plotRight) / 2}" y="${plotBottom + 48}" text-anchor="middle">${esc(xLabel)}</text>`;

    const legendItems = groups.map((values, i) => {
      const label = seriesLabel(values[0]);
      const colorIdx = i % 5;
      return `<button type="button" class="attack-legend-btn" data-series-index="${i}" aria-pressed="false"><span class="bar-swatch b${colorIdx}" aria-hidden="true"></span><span>${esc(label)}</span></button>`;
    }).join('');
    const legend = `<div class="attack-legend attack-legend-interactive" role="group" aria-label="Chart series legend (click to solo)">${legendItems}</div>`;
    const otherNorm = metric === 'L2' ? 'Linf' : 'L2';
    const otherNormText = otherNorm === 'Linf' ? 'Mean L∞ norm' : 'Mean L2 norm';
    const matchNote = (metric === 'L2' || metric === 'Linf') && normsMatchExactly(eligible)
      ? `<p class="axis-info"><span>Data check: mean L2 and mean L∞ are identical on these rows because at most 1 feature coordinate changes per sample (1-sparse perturbation implies L2 = L∞).</span> <button type="button" class="axis-info-link" data-chart-mode="${otherNorm}">Compare ${otherNormText}</button></p>`
      : '';
    const note = `Average ${normName} perturbation magnitude across evaluated rows in signed-log1p standardized model coordinates. Click a legend item to solo that series; click again to show all.`;
    return `<p class="attack-chart-note">${esc(note)}</p>${matchNote}${legend}<div class="attack-chart-scroll attack-bar-scroll" tabindex="0" role="region" aria-label="Scrollable grouped bar chart"><svg class="attack-chart attack-bar-chart" viewBox="0 0 800 326" role="img" aria-label="${esc(ariaLabel)}">${body}</svg><div class="attack-tooltip" data-chart-tooltip hidden role="tooltip"></div></div><p class="point-detail" data-point-detail role="status" dir="auto">Hover or focus an epsilon cluster to compare exact ${esc(normName)} values across all attack configurations.</p><p class="chart-scroll-hint">Scroll the chart horizontally for all epsilon values. Exact values are in the table below.</p>`;
  }
  function stackedSummary(eligible, metricValue, formatValue) {
    const byEps = new Map();
    eligible.forEach(row => {
      const eps = row.parameters.epsilon;
      if (!byEps.has(eps)) byEps.set(eps, []);
      byEps.get(eps).push(row);
    });
    return (eps, value) => {
      const matches = (byEps.get(eps) || []).filter(row => Math.abs(metricValue(row) - value) < 1e-12);
      return matches.map(row => `${seriesLabel(row)}: ${formatValue(row)}`).join(' | ');
    };
  }
  function svgLineChart(rows, {
    metric = 'accuracy',
    zoomed = false,
    yLabel = '',
    ariaLabel = 'Accuracy versus epsilon; exact values in the results table',
  } = {}) {
    const eligible = rows.filter(r => r.norm === 'Linf' && r.attack !== 'CW-L2');
    if (!eligible.length) {
      return '<p>CW-L2 uses optimization parameters and L2 distortion. No epsilon curve applies.</p>';
    }
    const isDelta = metric === 'accuracy-change';
    const valueOf = row => {
      if (isDelta) {
        const clean = row.metrics.clean_accuracy;
        const attacked = row.metrics.attacked_accuracy;
        return clean == null || attacked == null ? null : (clean - attacked) * 100;
      }
      if (metric === 'asr') return row.metrics.attack_success_rate;
      if (metric === 'L0' || metric === 'L2' || metric === 'Linf') return row.metrics.mean_norms[metric];
      return row.metrics.attacked_accuracy;
    };
    const isPct = metric === 'accuracy' || metric === 'asr';
    const formatVal = row => {
      const value = valueOf(row);
      if (isDelta) {
        const asr = row.metrics.attack_success_rate == null
          ? ''
          : ` · ASR ${pct(row.metrics.attack_success_rate)} (${row.metrics.successful_attacks}/${row.metrics.asr_denominator})`;
        return `${value.toFixed(2)} pp${asr}`;
      }
      if (metric === 'asr') return `${pct(value)} (${row.metrics.successful_attacks}/${row.metrics.asr_denominator})`;
      return isPct ? pct(value) : number(value);
    };
    const rawValues = eligible.map(valueOf).filter(v => v != null);
    if (!rawValues.length) {
      return '<p>No measured values are available for this metric.</p>';
    }
    const cleanAcc = eligible[0].metrics.clean_accuracy;
    const isNorm = metric === 'L0' || metric === 'L2' || metric === 'Linf';
    let yMin = 0;
    let yMax = isPct ? 1 : Math.max(...rawValues, 0.001) * 1.15;
    let tickValues = null;
    if (isDelta) {
      const step = niceStep(Math.max(...rawValues, 0.1) * 1.2, 4);
      yMax = Math.max(step * 4, 0.1);
      tickValues = [0, 1, 2, 3, 4].map(i => Number((i * step).toFixed(6)));
    } else if (isNorm) {
      const step = niceStep(Math.max(...rawValues, 0.001) * 1.08, 4);
      yMax = step * 4;
      tickValues = [0, 1, 2, 3, 4].map(i => Number((i * step).toFixed(6)));
    } else if (metric === 'accuracy' && zoomed) {
      const allAcc = [...rawValues, cleanAcc];
      const lo = Math.min(...allAcc);
      const hi = Math.max(...allAcc);
      const pad = Math.max((hi - lo) * 0.25, 0.005);
      yMin = Math.max(0, lo - pad);
      yMax = Math.min(1, hi + pad);
      if (yMax - yMin < 0.01) {
        yMin = Math.max(0, lo - 0.01);
        yMax = Math.min(1, hi + 0.01);
      }
    } else if (metric === 'asr' && zoomed) {
      const hi = Math.max(...rawValues, 0.005);
      yMin = 0;
      yMax = Math.min(1, hi * 1.25);
    }
    const maxE = Math.max(...eligible.map(r => r.parameters.epsilon), 0.001);
    const plotLeft = 78;
    const plotRight = 762;
    const plotTop = 26;
    const plotBottom = 248;
    const plotW = plotRight - plotLeft;
    const plotH = plotBottom - plotTop;
    const x = e => plotLeft + plotW * e / maxE;
    const span = Math.max(yMax - yMin, 1e-9);
    const y = v => plotBottom - plotH * ((v - yMin) / span);
    const fmtTick = v => isDelta
      ? `${fmtCleanNum(v)} pp`
      : isPct ? `${(v * 100).toFixed(zoomed ? 2 : 0)}%` : fmtCleanNum(v);
    const groups = groupSeries(eligible);
    const describePoint = stackedSummary(eligible, valueOf, formatVal);

    let body = '';
    const ticks = tickValues || [0, 1, 2, 3, 4].map(i => yMin + (span * i) / 4);
    ticks.forEach((tv, idx) => {
      const cls = idx === 0 ? 'axis-baseline' : 'gridline';
      body += `<line class="${cls}" x1="${plotLeft}" x2="${plotRight}" y1="${y(tv)}" y2="${y(tv)}"/><text class="y-tick" x="${plotLeft - 10}" y="${y(tv) + 4}" text-anchor="end">${esc(fmtTick(tv))}</text>`;
    });
    if (metric === 'accuracy' && cleanAcc >= yMin && cleanAcc <= yMax) {
      body += `<line class="cleanline" x1="${plotLeft}" x2="${plotRight}" y1="${y(cleanAcc)}" y2="${y(cleanAcc)}"/>`;
    }
    const legendNote = metric === 'accuracy'
      ? '<p class="attack-chart-note">Dashed black line: accuracy before attack. Series use distinct line patterns; exact values and counts are in the results table.</p>'
      : isDelta
        ? '<p class="attack-chart-note">Positive values are accuracy lost from clean (clean − attacked), in percentage points (pp). Series use distinct line patterns; exact values and counts are in the results table.</p>'
        : isNorm
          ? `<p class="attack-chart-note">Average ${esc(metric === 'Linf' ? 'L∞' : metric)} perturbation magnitude across evaluated rows. Series use distinct line patterns; exact values and counts are in the results table.</p>`
          : '<p class="attack-chart-note">Series use distinct line patterns; exact values and counts are in the results table.</p>';
    let legendItems = '';
    groups.forEach((values, i) => {
      const valid = values.filter(r => valueOf(r) != null);
      if (!valid.length) return;
      const color = `c${i % 5}`;
      body += `<polyline class="series ${color}" points="${valid.map(r => `${x(r.parameters.epsilon)},${y(valueOf(r))}`).join(' ')}"/>`;
      valid.forEach(r => {
        const val = valueOf(r);
        const detail = `ε ${r.parameters.epsilon} · ${describePoint(r.parameters.epsilon, val)}`;
        body += `<circle class="attack-point ${color}" tabindex="0" data-detail="${esc(detail)}" cx="${x(r.parameters.epsilon)}" cy="${y(val)}" r="3.8"><title>${esc(detail)}</title></circle>`;
      });
      legendItems += `<div class="attack-series-label"><svg class="series-swatch" viewBox="0 0 40 8" aria-hidden="true"><line class="series ${color}" x1="0" x2="40" y1="4" y2="4"/></svg><span>${esc(seriesLabel(valid[0]))}</span></div>`;
    });
    const legend = `${legendNote}<div class="attack-legend" aria-label="Chart series legend">${legendItems}</div>`;
    const epsilons = [...new Set(eligible.map(r => r.parameters.epsilon))].sort((a, b) => a - b);
    epsilons.forEach(e => {
      body += `<line class="axis-tick" x1="${x(e)}" x2="${x(e)}" y1="${plotBottom}" y2="${plotBottom + 5}"/><text class="x-tick" x="${x(e)}" y="${plotBottom + 22}" text-anchor="middle">${e}</text>`;
    });
    const xLabel = yLabel ? `ε · standardized model coordinates (${yLabel})` : 'ε · standardized model coordinates';
    body += `<text class="axis-label" x="${(plotLeft + plotRight) / 2}" y="${plotBottom + 48}" text-anchor="middle">${esc(xLabel)}</text>`;
    const truncNote = zoomed && isPct
      ? `<p class="axis-warning">Truncated Y-axis (${esc(fmtTick(yMin))}–${esc(fmtTick(yMax))}) to reveal small differences; exact values are in the results table.</p>`
      : '';
    const note = isDelta
      ? 'Accuracy change is computed on the same selected rows before and after attack (clean − attacked, in percentage points); ε is in standardized model coordinates.'
      : isNorm
        ? `Perturbation magnitude is measured in standardized model coordinates across identical rows; exact values are in the results table.`
        : metric === 'asr'
          ? 'Attack success rate (ASR) counts induced errors among initially correct rows; ε is in standardized model coordinates.'
          : 'Accuracy is measured on the same selected rows before and after attack; ε is in standardized model coordinates.';
    return `${truncNote}<p class="attack-chart-note">${note}</p>${legend}<div class="attack-chart-scroll" tabindex="0" role="region" aria-label="Scrollable chart"><svg class="attack-chart" viewBox="0 0 800 316" role="img" aria-label="${esc(ariaLabel)}">${body}</svg></div><p class="point-detail" data-point-detail role="status" dir="auto">Hover or focus a plotted point to inspect all series at that ε.</p><p class="chart-scroll-hint">Scroll the chart horizontally for all epsilon values. Exact values are in the table below.</p>`;
  }
  function curve(rows, options = {}) {
    return svgLineChart(rows, {...options, metric: options.metric || 'accuracy'});
  }
  function qualificationPanel(experiment) {
    const qualification = experiment.baseline_qualification;
    const id = experiment.identity;
    const metrics = qualification?.validation_metrics;
    const cm = metrics?.confusion_matrix;
    const matrixHtml = Array.isArray(cm) && cm.length === 2
      ? `<div class="matrix"><div class="good"><strong>${number(cm[0][0])}</strong><small>Benign → benign</small></div><div class="bad"><strong>${number(cm[0][1])}</strong><small>Benign → malicious (false alarm)</small></div><div class="bad"><strong>${number(cm[1][0])}</strong><small>Malicious → benign (missed)</small></div><div class="good"><strong>${number(cm[1][1])}</strong><small>Malicious → malicious</small></div></div>`
      : '';
    const extraMetrics = metrics
      ? `<div class="norm-grid">
          <div class="split-row"><span>Precision</span><strong>${pct(metrics.precision)}</strong></div>
          <div class="split-row"><span>Recall</span><strong>${pct(metrics.recall)}</strong></div>
          <div class="split-row"><span>F1 score</span><strong>${pct(metrics.f1)}</strong></div>
          <div class="split-row"><span>False-positive rate</span><strong>${pct(metrics.false_positive_rate)}</strong></div>
          <div class="split-row"><span>ROC-AUC</span><strong>${pct(metrics.roc_auc)}</strong></div>
          <div class="split-row"><span>Brier / log loss</span><strong>${metrics.brier_score != null ? number(metrics.brier_score) : '—'} / ${metrics.log_loss != null ? number(metrics.log_loss) : '—'}</strong></div>
        </div>${matrixHtml}`
      : '';
    return `<section class="panel"><p class="evidence-status exploratory">Exploratory · feature space</p><h2>Development model — not frozen</h2>
      <p>Full operating-validation accuracy: <strong>${pct(metrics?.accuracy)}</strong> on ${number(metrics?.n_samples || 0)} rows. Charts use ${esc(id.samples)} selected validation rows and cannot satisfy the 93% freeze gate.</p>
      <details><summary>Experiment scope and readiness</summary><p>This exploratory experiment does not complete M1 or enable prediction. ${esc(experiment.candidate_reason)}</p><p>Official test evaluated for this model: ${qualification?.test_evaluated ? 'yes' : 'no'}. Attack cohort: ${esc(id.cohort)}.</p>${extraMetrics}</details></section>`;
  }
  function renderDefenseComparison(experiment) {
    const defense = experiment?.defense;
    if (!defense || typeof defense !== 'object') return '';
    const rows = Array.isArray(defense.results) ? defense.results : [];
    if (!rows.length) return '';
    const deltaText = (after, before) => {
      if (after == null || before == null) return '—';
      const diff = (after - before) * 100;
      const sign = diff > 0 ? '+' : '';
      return `${sign}${diff.toFixed(2)} pp`;
    };
    const body = rows.map(item => `<tr><td><strong>${esc(item.name || item.attack || 'Configuration')}</strong></td><td>${pct(item.clean_accuracy)}</td><td>${pct(item.attacked_accuracy)}</td><td>${pct(item.defended_accuracy)}</td><td dir="ltr">${deltaText(item.defended_accuracy, item.attacked_accuracy)}</td><td>${pct(item.attacked_asr)} → ${pct(item.defended_asr)}</td></tr>`).join('');
    return `<section class="panel"><p class="evidence-status">Defense evaluation</p><h2>Before, attacked, and defended comparison</h2><p>${esc(defense.method || 'Recorded defense run')} · ${esc(defense.note || 'Same cohort and constraint policy.')}</p><div class="table-wrap attack-summary-table" tabindex="0" role="region" aria-label="Defense comparison table"><table><caption>Before, attacked, and defended metrics</caption><thead><tr><th scope="col">CONFIGURATION</th><th scope="col">CLEAN</th><th scope="col">ATTACKED</th><th scope="col">DEFENDED</th><th scope="col">Δ ACC</th><th scope="col">ASR (ATK → DEF)</th></tr></thead><tbody>${body}</tbody></table></div></section>`;
  }
  function cwSummary(rows) {
    const maxL0 = Math.max(...rows.map(r => Number(r.metrics?.mean_norms?.L0) || 0), 1);
    const maxDist = Math.max(
      ...rows.flatMap(r => [Number(r.metrics?.mean_norms?.L2) || 0, Number(r.metrics?.mean_norms?.Linf) || 0]),
      0.001
    );
    const pctInt = (val, max) => Math.max(0, Math.min(100, Math.round((Math.max(0, Number(val) || 0) / Math.max(max, 1e-9)) * 100)));
    return `<div class="cw-grid">${rows.map(r => {
      const m = r.metrics;
      const c = r.cross_check || {};
      const l0 = Number(m.mean_norms?.L0) || 0;
      const l2 = Number(m.mean_norms?.L2) || 0;
      const linf = Number(m.mean_norms?.Linf) || 0;
      const asrVal = m.attack_success_rate == null ? 0 : Math.max(0, Math.min(1, Number(m.attack_success_rate) || 0));
      const deltaAcc = m.clean_accuracy == null || m.attacked_accuracy == null
        ? 'Unavailable'
        : `${((m.clean_accuracy - m.attacked_accuracy) * 100).toFixed(2)} pp`;
      const checkLabel = c.status === 'completed'
        ? `CleverHans ${esc(c.version || '')} · agreement ${pct(c.prediction_agreement)}`
        : 'CleverHans: Not run';
      const params = `iter ${esc(r.parameters?.iterations ?? '—')} · search ${esc(r.parameters?.binary_search_steps ?? '—')} · ${esc(r.projection || 'after_generation')}`;
      return `<article class="cw-card"><div class="cw-card-head"><div class="stat-label">${esc(r.attack)} · L2 DISTORTION</div><span class="evidence-status exploratory">Feature space</span></div><strong class="cw-primary-val" dir="ltr">${number(m.mean_norms.L2)}</strong><div class="cw-kpis"><div class="cw-kpi"><span class="cw-kpi-label">CLEAN → ATTACKED</span><strong dir="ltr">${pct(m.clean_accuracy)} → ${pct(m.attacked_accuracy)}</strong></div><div class="cw-kpi"><span class="cw-kpi-label">Δ ACC · ASR</span><strong dir="ltr">${esc(deltaAcc)} · ${pct(m.attack_success_rate)} (${esc(m.successful_attacks)}/${esc(m.asr_denominator)})</strong></div></div><div class="cw-meter-list"><div class="cw-meter-row"><span class="cw-meter-label">L0</span><progress class="cw-meter" max="100" value="${pctInt(l0, maxL0)}" aria-label="${esc(`${r.attack} mean L0 distortion ${number(l0)}`)}"></progress><span class="cw-meter-val" dir="ltr">${number(m.mean_norms.L0)}</span></div><div class="cw-meter-row"><span class="cw-meter-label">L2</span><progress class="cw-meter" max="100" value="${pctInt(l2, maxDist)}" aria-label="${esc(`${r.attack} mean L2 distortion ${number(l2)}`)}"></progress><span class="cw-meter-val" dir="ltr">${number(m.mean_norms.L2)}</span></div><div class="cw-meter-row"><span class="cw-meter-label">L∞</span><progress class="cw-meter" max="100" value="${pctInt(linf, maxDist)}" aria-label="${esc(`${r.attack} mean L-infinity distortion ${number(linf)}`)}"></progress><span class="cw-meter-val" dir="ltr">${number(m.mean_norms.Linf)}</span></div><div class="cw-meter-row"><span class="cw-meter-label">ASR</span><progress class="cw-meter is-asr" max="100" value="${Math.round(asrVal * 100)}" aria-label="${esc(`${r.attack} attack success rate ${pct(m.attack_success_rate)}`)}"></progress><span class="cw-meter-val" dir="ltr">${pct(m.attack_success_rate)}</span></div></div><div class="cw-meta-row"><span>${params}</span><span>${checkLabel}</span></div></article>`;
    }).join('')}</div>`;
  }
  function renderReport(experiment, norm, attack, viewMode = 'accuracy-change') {
    const rows = selectRows(experiment, norm, attack), id = experiment.identity;
    const candidate = experiment.experiment_stage === 'development_candidate_not_frozen';
    const provenance = `<section class="panel"><h2>Comparison identity</h2>
      <p><bdi data-evidence>${esc(id.dataset)}</bdi> · <bdi data-evidence>${esc(id.model_version)}</bdi> · ${esc(id.split)}<br>${number(id.samples)} rows · seed ${esc(id.seed)} · threshold ${esc(id.threshold)}</p>
      <details><summary>Model, cohort and policy provenance</summary><div class="identity-grid">
      <p>Model bundle SHA-256<br><code>${esc(id.model_sha256)}</code></p>
      <p>Exact row indices SHA-256<br><code>${esc(id.indices_sha256)}</code></p>
      <p>Constraint policy SHA-256<br><code>${esc(id.constraint_sha256)}</code></p></div>
      <p>Constraint status: ${esc(experiment.constraint.status)} · reviewer: ${esc(experiment.constraint.reviewer)} · problem-space validation: unavailable.</p></details></section>`;
    let html = candidate ? qualificationPanel(experiment) : '';
    html += `<p class="scope-note">Feature-space experiment · Technical Security review: ${esc(experiment.constraint.security_review || 'Not recorded / unverified')} · Problem-space validation: unavailable. A feature change does not establish a valid executable modification.</p>`;
    if (!rows.length) {
      return html + shared.emptyState('No completed results match these filters. Choose another attack or norm.', 'panel attack-empty empty-state') + provenance;
    }
    const clean = rows[0].metrics;
    const maxRow = rows.reduce((best, row) => {
      const rate = row.metrics.attack_success_rate;
      return rate != null && (!best || rate > best.metrics.attack_success_rate) ? row : best;
    }, null);
    const maximumAsr = maxRow ? maxRow.metrics.attack_success_rate : null;
    html += `<div class="stats"><article class="stat"><div class="stat-label">CLEAN ACCURACY</div><strong>${pct(clean.clean_accuracy)}</strong><small>${esc(clean.clean_correct)} / ${esc(clean.samples)} correct</small></article><article class="stat"><div class="stat-label">EVALUATED ROWS</div><strong>${esc(clean.samples)}</strong><small>Identical rows for every displayed result</small></article><article class="stat"><div class="stat-label">ASR DENOMINATOR</div><strong>${esc(clean.asr_denominator)}</strong><small>Originally correct · both classes</small></article><article class="stat"><div class="stat-label">MAXIMUM MEASURED ASR</div><strong>${pct(maximumAsr)}</strong><small>${maxRow ? `${esc(maxRow.metrics.successful_attacks)}/${esc(maxRow.metrics.asr_denominator)} · ` : ''}Configurations shown: ${esc(rows.length)} · ${esc(norm)}</small></article></div>`;
    if (norm === 'L2') {
      html += `<section class="panel"><h2>CW-L2 optimization</h2>${cwSummary(rows)}${curve(rows)}</section>`;
    } else {
      const modeButtons = [
        ['accuracy-change', 'Accuracy change (pp)'],
        ['asr', 'ASR vs. ε'],
        ['L2', 'Mean L2 norm'],
        ['L0', 'Mean L0 norm'],
        ['Linf', 'Mean L∞ norm'],
      ];
      const mode = modeButtons.some(([key]) => key === viewMode) ? viewMode : 'accuracy-change';
      const buttonsHtml = modeButtons
        .map(([key, title]) => `<button type="button" data-chart-mode="${key}" aria-pressed="${String(mode === key)}">${title}</button>`)
        .join('');
      const chartHtml = mode === 'accuracy-change'
        ? outcomeHeatmap(rows, {
            metric: 'accuracy-change',
            ariaLabel: 'Accuracy change heatmap matrix across attack configurations and epsilon values',
          })
        : mode === 'asr'
          ? outcomeHeatmap(rows, {
              metric: 'asr',
              ariaLabel: 'ASR heatmap matrix across attack configurations and epsilon values',
            })
          : groupedBarChart(rows, {
              metric: mode,
              yLabel: `mean ${mode === 'Linf' ? 'L∞' : mode}`,
              ariaLabel: `Grouped bar chart of mean ${mode === 'Linf' ? 'L∞' : mode} perturbation versus epsilon; exact values in the results table`,
            });
      const chartTitles = {
        'accuracy-change': 'Accuracy change versus epsilon',
        'asr': 'ASR versus epsilon',
        'L2': 'Mean L2 perturbation versus epsilon',
        'L0': 'Mean L0 perturbation versus epsilon',
        'Linf': 'Mean L∞ perturbation versus epsilon',
      };
      html += `<section class="panel"><h2>${esc(chartTitles[mode] || 'Accuracy change versus epsilon')}</h2><div class="chart-controls" role="group" aria-label="Chart metric and scale">${buttonsHtml}</div>${chartHtml}</section>`;
    }
    html += '<section class="panel"><details open><summary>Measured results table and provenance</summary><p class="scroll-hint">Scroll the table horizontally to view all columns.</p><div class="table-wrap attack-summary-table" tabindex="0" role="region" aria-label="Clean versus attacked · measured results"><table><caption>Clean versus attacked · measured results</caption><thead><tr><th scope="col">ATTACK / PARAMETERS</th><th scope="col">CLEAN</th><th scope="col">ATTACKED</th><th scope="col">ASR / COUNTS</th><th scope="col">MEAN L0 / L2 / L∞</th><th scope="col">PROVENANCE / CROSS-CHECK</th></tr></thead><tbody>';
    rows.forEach(r => {
      const m = r.metrics, c = r.cross_check;
      const paramText = r.attack === 'CW-L2'
        ? `iter ${esc(r.parameters.iterations)} · search ${esc(r.parameters.binary_search_steps)}`
        : r.attack === 'PGD'
          ? `ε ${esc(r.parameters.epsilon)} · step ${esc(r.parameters.step_size)} · ${esc(r.parameters.iterations)} iters`
          : `ε ${esc(r.parameters.epsilon)}`;
      const cross = c.status === 'completed'
        ? `CleverHans ${esc(c.version)} · agreement ${pct(c.prediction_agreement)} · ASR ${pct(c.metrics.attack_success_rate)} (${esc(c.metrics.successful_attacks)}/${esc(c.metrics.asr_denominator)})`
        : `CleverHans: Not run · ${esc(c.reason)}`;
      html += `<tr><td><strong>${esc(r.attack)}</strong><br><code>${paramText}</code><br>${esc(r.projection)}</td><td>${pct(m.clean_accuracy)}<br>${esc(m.clean_correct)}/${esc(m.samples)}</td><td>${pct(m.attacked_accuracy)}<br>${esc(m.attacked_correct)}/${esc(m.samples)}</td><td>${pct(m.attack_success_rate)}<br>${esc(m.successful_attacks)}/${esc(m.asr_denominator)}</td><td>${['L0', 'L2', 'Linf'].map(k => number(m.mean_norms[k])).join(' / ')}</td><td>ART ${esc(r.library_version)}<br>${cross}</td></tr>`;
    });
    return html + `</tbody></table></div><details><summary>Full stored experiment and reproducibility data</summary><pre class="attack-detail">${esc(JSON.stringify(experiment, null, 2))}</pre></details></details></section>` + renderDefenseComparison(experiment) + provenance;
  }
  // Pure rendering helpers are also exercised by the optional Node test.
  if (typeof module !== 'undefined') {
    module.exports = {
      selectRows,
      seriesKey,
      seriesLabel,
      curve,
      svgLineChart,
      outcomeHeatmap,
      groupedBarChart,
      detectTiedEpsilons,
      normsMatchExactly,
      renderDefenseComparison,
      renderReport,
    };
  }
  if (typeof document === 'undefined') return;
  const get = id => document.getElementById(id);
  const VALID_TABS = new Set(['accuracy-change', 'asr', 'L2', 'L0', 'Linf']);
  function readTabFromUrl() {
    if (typeof location === 'undefined' || !location.search) return 'accuracy-change';
    const requested = new URLSearchParams(location.search).get('tab');
    return requested && VALID_TABS.has(requested) ? requested : 'accuracy-change';
  }
  function syncTabUrl() {
    if (typeof history === 'undefined' || !history.replaceState || typeof location === 'undefined') return;
    const params = new URLSearchParams(location.search || '');
    if (viewMode === 'accuracy-change') params.delete('tab');
    else params.set('tab', viewMode);
    const query = params.toString();
    const next = `${location.pathname || ''}${query ? `?${query}` : ''}`;
    if (next === `${location.pathname || ''}${location.search || ''}`) return;
    history.replaceState(null, '', next);
  }
  let reports = [], request = 0, viewMode = readTabFromUrl(), soloSeries = null;
  function updateReset() {
    const reset = get('attack-reset');
    if (!reset) return;
    reset.disabled = !reports.length ||
      (get('attack-experiment').value === '0' && get('attack-norm').value === 'Linf' && get('attack-method').value === 'all' && viewMode === 'accuracy-change' && soloSeries == null);
  }
  function applySoloState(container) {
    const legendBtns = Array.from(container.querySelectorAll('.attack-legend-btn'));
    const validIndices = new Set(legendBtns.map(btn => btn.dataset.seriesIndex));
    if (soloSeries != null && !validIndices.has(String(soloSeries))) soloSeries = null;
    const active = soloSeries == null ? null : String(soloSeries);
    const barChart = container.querySelector('.attack-bar-chart');
    if (barChart) barChart.dataset.solo = active == null ? '' : active;
    legendBtns.forEach(btn => {
      const idx = btn.dataset.seriesIndex;
      const isSelected = active != null && idx === active;
      btn.setAttribute('aria-pressed', String(isSelected));
      btn.dataset.dimmed = active != null && !isSelected ? 'true' : 'false';
    });
    container.querySelectorAll('.bar-series-group').forEach(group => {
      const idx = group.dataset.seriesIndex;
      group.dataset.dimmed = active != null && idx !== active ? 'true' : 'false';
      group.dataset.solo = active != null && idx === active ? 'true' : 'false';
    });
  }
  function renderTooltip(tooltip, scrollWrap, target, data) {
    if (!tooltip || !scrollWrap || !data || !Array.isArray(data.items)) return;
    const heading = document.createElement('div');
    heading.className = 'attack-tooltip-title';
    heading.setAttribute('dir', 'ltr');
    heading.textContent = data.title || '';
    const list = document.createElement('ul');
    list.className = 'attack-tooltip-list';
    const activeIdx = data.activeSeries != null ? Number(data.activeSeries) : null;
    data.items.forEach(item => {
      const li = document.createElement('li');
      li.className = 'attack-tooltip-row';
      if (activeIdx != null && item.sIdx === activeIdx) li.dataset.active = 'true';
      if (soloSeries != null && item.sIdx !== soloSeries) li.dataset.dimmed = 'true';
      const swatch = document.createElement('span');
      swatch.className = `bar-swatch b${item.colorIdx}`;
      swatch.setAttribute('aria-hidden', 'true');
      const label = document.createElement('span');
      label.className = 'attack-tooltip-label';
      label.textContent = item.label;
      const val = document.createElement('strong');
      val.className = 'attack-tooltip-val';
      val.setAttribute('dir', 'ltr');
      val.textContent = item.formatted;
      li.append(swatch, label, val);
      list.append(li);
    });
    tooltip.replaceChildren(heading, list);
    tooltip.hidden = false;
    // Place tooltip in upper open whitespace opposite the hovered cluster so neighbor bars stay readable.
    const wrapRect = scrollWrap.getBoundingClientRect();
    const targetRect = target.getBoundingClientRect();
    const tipWidth = tooltip.offsetWidth || 230;
    const tipHeight = tooltip.offsetHeight || 130;
    const maxLeft = Math.max(8, scrollWrap.scrollLeft + wrapRect.width - tipWidth - 8);
    const maxTop = Math.max(8, wrapRect.height - tipHeight - 8);
    let left;
    let top;
    if (wrapRect.width < 520) {
      left = scrollWrap.scrollLeft + 8;
      top = 8;
    } else {
      const targetCenter = targetRect.left - wrapRect.left + targetRect.width / 2;
      const onRightHalf = targetCenter > wrapRect.width * 0.52;
      left = onRightHalf
        ? Math.min(maxLeft, Math.max(scrollWrap.scrollLeft + 8, scrollWrap.scrollLeft + 68))
        : Math.min(maxLeft, Math.max(scrollWrap.scrollLeft + 8, scrollWrap.scrollLeft + wrapRect.width - tipWidth - 18));
      top = Math.min(maxTop, 8);
    }
    tooltip.style.left = `${Math.round(left)}px`;
    tooltip.style.top = `${Math.round(top)}px`;
  }
  function wireChartControls() {
    const container = get('attack-content');
    if (!container?.querySelectorAll) return;
    container.querySelectorAll('[data-chart-mode]').forEach(button => {
      button.onclick = () => {
        const nextMode = button.dataset.chartMode;
        if (!VALID_TABS.has(nextMode)) return;
        viewMode = nextMode;
        syncTabUrl();
        render();
      };
    });
    const detail = container.querySelector('[data-point-detail]');
    const showDetail = text => { if (detail && text) detail.textContent = text; };
    container.querySelectorAll('.attack-point').forEach(el => {
      const show = () => showDetail(el.dataset.detail || '');
      el.onmouseenter = show;
      el.onfocus = show;
      el.onclick = show;
    });
    const heatCells = Array.from(container.querySelectorAll('.heatmap-cell'));
    if (heatCells.length) {
      const cellMap = new Map();
      const rowKeys = new Map();
      heatCells.forEach(cell => {
        const r = Number(cell.dataset.row);
        const c = Number(cell.dataset.col);
        cellMap.set(`${r}:${c}`, cell);
        if (!rowKeys.has(r)) rowKeys.set(r, []);
        rowKeys.get(r).push(c);
      });
      const sortedRows = [...rowKeys.keys()].sort((a, b) => a - b);
      rowKeys.forEach(cols => cols.sort((a, b) => a - b));
      const focusHeatCell = target => {
        heatCells.forEach(cell => { cell.tabIndex = cell === target ? 0 : -1; });
        target.focus?.();
        showDetail(target.dataset.detail || '');
      };
      heatCells.forEach(cell => {
        const show = () => showDetail(cell.dataset.detail || '');
        cell.onmouseenter = show;
        cell.onfocus = () => {
          heatCells.forEach(other => { other.tabIndex = other === cell ? 0 : -1; });
          show();
        };
        cell.onclick = show;
        cell.onkeydown = event => {
          const r = Number(cell.dataset.row);
          const c = Number(cell.dataset.col);
          const rIdx = sortedRows.indexOf(r);
          const cols = rowKeys.get(r) || [];
          const cIdx = cols.indexOf(c);
          const isRtl = document.documentElement?.dir === 'rtl';
          const moveHoriz = step => {
            const nextC = cols[cIdx + step];
            return nextC != null ? cellMap.get(`${r}:${nextC}`) : null;
          };
          const moveVert = step => {
            const nextR = sortedRows[rIdx + step];
            if (nextR == null) return null;
            return cellMap.get(`${nextR}:${c}`) || null;
          };
          let target = null;
          if (event.key === 'ArrowRight') target = moveHoriz(isRtl ? -1 : 1);
          else if (event.key === 'ArrowLeft') target = moveHoriz(isRtl ? 1 : -1);
          else if (event.key === 'ArrowDown') target = moveVert(1);
          else if (event.key === 'ArrowUp') target = moveVert(-1);
          else if (event.key === 'Home') target = event.ctrlKey ? heatCells[0] : cellMap.get(`${r}:${cols[0]}`);
          else if (event.key === 'End') target = event.ctrlKey ? heatCells[heatCells.length - 1] : cellMap.get(`${r}:${cols[cols.length - 1]}`);
          else return;
          event.preventDefault?.();
          if (target) focusHeatCell(target);
        };
      });
    }
    const scrollWrap = container.querySelector('.attack-bar-scroll');
    const tooltip = container.querySelector('[data-chart-tooltip]');
    if (scrollWrap && tooltip) {
      const hideTooltip = () => { tooltip.hidden = true; };
      const bindTooltip = el => {
        const show = () => {
          showDetail(el.dataset.detail || '');
          try {
            const parsed = JSON.parse(el.dataset.tooltip || 'null');
            if (parsed) renderTooltip(tooltip, scrollWrap, el, parsed);
          } catch (_) { /* Keep fallback live-region text. */ }
        };
        el.onmouseenter = show;
        el.onfocus = show;
        el.onclick = show;
        el.onmouseleave = hideTooltip;
        el.onblur = hideTooltip;
      };
      container.querySelectorAll('.bar-rect, .bar-cluster-hit').forEach(bindTooltip);
      scrollWrap.onmouseleave = hideTooltip;
      scrollWrap.onkeydown = event => {
        if (event.key === 'Escape') {
          hideTooltip();
          if (soloSeries != null) {
            soloSeries = null;
            applySoloState(container);
            updateReset();
          }
        }
      };
    }
    const legendBtns = container.querySelectorAll('.attack-legend-btn');
    if (legendBtns.length) {
      applySoloState(container);
      legendBtns.forEach(btn => {
        btn.onclick = () => {
          const idx = Number(btn.dataset.seriesIndex);
          soloSeries = soloSeries === idx ? null : idx;
          applySoloState(container);
          updateReset();
          if (soloSeries != null) {
            const label = btn.textContent?.trim() || `series ${idx + 1}`;
            showDetail(`Solo view: ${label}. Click again or press Escape to show all attack series.`);
          } else {
            showDetail('All attack series shown. Hover or focus an epsilon cluster to compare exact values.');
          }
        };
        btn.onkeydown = event => {
          if (event.key === 'Escape' && soloSeries != null) {
            soloSeries = null;
            applySoloState(container);
            updateReset();
            showDetail('All attack series shown.');
          }
        };
      });
    }
  }
  function render() {
    const report = reports[Number(get('attack-experiment').value)];
    get('attack-content').innerHTML = report ? renderReport(report, get('attack-norm').value, get('attack-method').value, viewMode) : '';
    wireChartControls();
    updateReset();
  }
  async function load() {
    const token = ++request;
    get('attack-refresh').disabled = true;
    setBusy('attack-refresh', true);
    setBusy('attack-content', true);
    get('attack-state').textContent = 'Loading completed experiments…';
    try {
      const payload = await shared.fetchJson('/v1/attacks');
      if (token !== request) return;
      if (!Array.isArray(payload.experiments)) throw Error('Malformed response');
      reports = payload.experiments;
      ['attack-experiment', 'attack-norm', 'attack-method'].forEach(id => get(id).disabled = !reports.length);
      const expSelect = get('attack-experiment');
      const expOptions = reports.map((r, i) => {
        const option = document.createElement('option');
        option.value = String(i);
        option.textContent = `${r.generated_at} · ${r.identity.split} · ${r.identity.samples} rows · ${r.compatibility_id.slice(0, 12)}`;
        return option;
      });
      expSelect.replaceChildren(...expOptions);
      if (reports.length) {
        get('attack-state').textContent = `Completed experiment snapshots: ${reports.length}. Invalid reports excluded: ${payload.unavailable_reports || 0}.${payload.truncated ? ' Result listing limited; some reports are omitted.' : ''}`;
      } else {
        const reason = String(payload.pending_reason || 'Required evidence is not available').replace(/[.\s]+$/, '');
        get('attack-state').textContent = `Results pending: ${reason}. No measured EMBER attack scores are available.${payload.unavailable_reports ? ` Invalid reports excluded: ${payload.unavailable_reports}.` : ''}`;
      }
      render();
    } catch (_) {
      if (token !== request) return;
      reports = [];
      ['attack-experiment', 'attack-norm', 'attack-method', 'attack-reset'].forEach(id => get(id).disabled = true);
      get('attack-content').replaceChildren();
      const state = get('attack-state');
      const retry = document.createElement('button');
      retry.id = 'attack-retry';
      retry.type = 'button';
      retry.textContent = 'Retry';
      retry.onclick = () => { retry.disabled = true; load(); };
      state.replaceChildren(
        document.createTextNode('Results unavailable. Check the API and refresh. No cached scores are being shown. '),
        retry
      );
    } finally {
      if (token === request) {
        get('attack-refresh').disabled = false;
        setBusy('attack-refresh', false);
        setBusy('attack-content', false);
      }
    }
  }
  ['attack-experiment', 'attack-norm', 'attack-method'].forEach(id => get(id).onchange = () => {
    soloSeries = null;
    render();
  });
  get('attack-reset').onclick = () => {
    if (!reports.length) return;
    get('attack-experiment').value = '0';
    get('attack-norm').value = 'Linf';
    get('attack-method').value = 'all';
    viewMode = 'accuracy-change';
    soloSeries = null;
    syncTabUrl();
    render();
  };
  get('attack-refresh').onclick = load;
  load();
})();
