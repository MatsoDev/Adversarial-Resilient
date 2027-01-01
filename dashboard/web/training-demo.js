'use strict';
// Animated before/during/after training walkthrough powered by /v1/training-demo.
(() => {
  const shared = (typeof window !== 'undefined' && window.ARSM_COMMON) ||
    (typeof require === 'function' ? require('./common.js') : null);
  const {esc, pct, number, fetchJson, setBusy} = shared;
  const t = text => (typeof window !== 'undefined' && window.ARSM?.translate) ? window.ARSM.translate(text) : text;
  const localize = () => { if (typeof window !== 'undefined') window.ARSM?.localize?.(); };

  let trace = null;
  let currentStage = 1;
  let currentEpoch = 1;
  let timerId = null;

  const byId = id => document.getElementById(id);

  const announce = message => {
    const live = byId('td-live');
    if (live) live.textContent = message;
  };

  const stopPlayback = () => {
    if (timerId !== null) {
      clearInterval(timerId);
      timerId = null;
    }
    const playBtn = byId('td-play');
    if (playBtn) {
      playBtn.setAttribute('aria-pressed', 'false');
      playBtn.textContent = t('Play');
    }
  };

  const totalSteps = () => (trace ? 1 + trace.training.history.length + 1 : 0);

  const currentStepIndex = () => {
    if (!trace) return 0;
    if (currentStage === 1) return 1;
    if (currentStage === 2) return 1 + currentEpoch;
    return totalSteps();
  };

  const setBarWidths = root => {
    root?.querySelectorAll('[data-bar-pct],[data-attr-width]').forEach(el => {
      const attr = el.hasAttribute('data-attr-width') ? 'data-attr-width' : 'data-bar-pct';
      const value = Number(el.getAttribute(attr));
      const clamped = Number.isFinite(value) ? Math.max(0, Math.min(100, value)) : 0;
      el.style.width = `${clamped.toFixed(2)}%`;
    });
  };

  const flowDiagramSvg = ({mode, inputLabel, modelLabel, outputLabel, outputSub, layerDims}) => {
    const dims = Array.isArray(layerDims) ? layerDims : (trace?.model?.layer_dims || []);
    const nodeClass = mode === 'after' ? 'td-node-trained' : mode === 'before' ? 'td-node-untrained' : 'td-node-accent';
    const edgeClass = 'td-edge td-edge-active';
    return `<svg class="td-flow-svg" viewBox="0 0 820 120" role="img" aria-label="${esc(t('Model data flow diagram'))}">
      <rect class="td-node" x="12" y="20" width="210" height="80" rx="4"/>
      <text class="td-node-title" x="117" y="54" text-anchor="middle">${esc(inputLabel)}</text>
      <text class="td-node-sub" x="117" y="76" text-anchor="middle" dir="ltr">2381 float32 features</text>

      <line class="${edgeClass}" x1="222" y1="60" x2="305" y2="60"/>
      <circle class="td-pulse" cx="222" cy="60" r="5"/>

      <rect class="${nodeClass}" x="305" y="16" width="210" height="88" rx="4"/>
      <text class="td-node-title" x="410" y="52" text-anchor="middle">${esc(modelLabel)}</text>
      <text class="td-node-sub" x="410" y="74" text-anchor="middle" dir="ltr">${esc(dims.join(' → '))}</text>

      <line class="${edgeClass}" x1="515" y1="60" x2="598" y2="60"/>
      <circle class="td-pulse td-pulse-delay" cx="515" cy="60" r="5"/>

      <rect class="td-node" x="598" y="20" width="210" height="80" rx="4"/>
      <text class="td-node-title" x="703" y="54" text-anchor="middle">${esc(outputLabel)}</text>
      <text class="td-node-sub" x="703" y="76" text-anchor="middle" dir="ltr">${esc(outputSub)}</text>
    </svg>`;
  };

  const renderBanners = () => {
    const container = byId('td-banners');
    const isSynthetic = Boolean(trace.provenance.is_synthetic);
    const dataBanner = isSynthetic
      ? `<div class="td-banner is-synthetic" role="alert"><strong>${esc(t('Synthetic demo data'))}</strong>${esc(t('This trace uses generated synthetic vectors, NOT real EMBER2018 malware features.'))}</div>`
      : `<div class="td-banner is-real"><strong>${esc(t('Real EMBER2018 v2 data'))}</strong>${esc(trace.provenance.source_file)} · ${esc(trace.training.train_rows)} ${esc(t('training rows'))} · ${esc(trace.training.eval_rows)} ${esc(t('held-out rows'))}</div>`;
    const scopeBanner = `<div class="td-banner is-scope"><strong>${esc(t('Offline educational trace'))}</strong>${esc(t('Recorded CPU run for walkthrough purposes only — NOT the frozen baseline (models/sprint4/baseline_v1).'))}</div>`;
    container.innerHTML = dataBanner + scopeBanner;
    container.hidden = false;
  };

  const renderStage1 = () => {
    const before = trace.before;
    const probe = trace.probe;
    byId('td-before-diagram').innerHTML = flowDiagramSvg({
      mode: 'before',
      inputLabel: t('Held-out PE vector'),
      modelLabel: t('Untrained TabularMLP'),
      outputLabel: t(before.predicted_class === 'malicious' ? 'Malicious' : 'Benign'),
      outputSub: `P(mal) ${pct(before.prob_malicious)}`,
    });

    const verdictClass = before.correct ? 'is-correct' : 'is-wrong';
    byId('td-before-metrics').innerHTML = [
      `<div class="td-kpi ${verdictClass}"><span class="td-kpi-label">${esc(t('Predicted class'))}</span><span class="td-kpi-value">${esc(t(before.predicted_class === 'malicious' ? 'Malicious' : 'Benign'))}</span><span class="td-kpi-sub">${esc(t(before.correct ? 'Matches reference label' : 'Does not match reference'))}</span></div>`,
      `<div class="td-kpi"><span class="td-kpi-label">${esc(t('P(malicious)'))}</span><span class="td-kpi-value" dir="ltr">${esc(pct(before.prob_malicious))}</span></div>`,
      `<div class="td-kpi"><span class="td-kpi-label">${esc(t('Raw logit'))}</span><span class="td-kpi-value" dir="ltr">${esc(number(before.logit, 4))}</span></div>`,
      `<div class="td-kpi"><span class="td-kpi-label">${esc(t('Sample BCE loss'))}</span><span class="td-kpi-value" dir="ltr">${esc(number(before.loss, 4))}</span></div>`,
      `<div class="td-kpi"><span class="td-kpi-label">${esc(t('Reference label'))}</span><span class="td-kpi-value">${esc(t(probe.true_class === 'malicious' ? 'Malicious' : 'Benign'))}</span><span class="td-kpi-sub" dir="ltr">${esc(probe.appeared)}</span></div>`,
    ].join('');

    const maxNonzero = Math.max(1, ...probe.group_summary.map(g => g.nonzero_count));
    const bars = probe.group_summary.map(g => {
      const width = (g.nonzero_count / maxNonzero) * 100;
      return `<div class="td-bar-row">
        <span class="td-bar-label" dir="ltr">${esc(g.group)} (${esc(g.dim)})</span>
        <div class="td-bar-track"><div class="td-bar-fill" data-bar-pct="${width.toFixed(2)}"></div></div>
        <span class="td-bar-num" dir="ltr">${esc(g.nonzero_count)} / ${esc(g.dim)}</span>
      </div>`;
    }).join('');
    byId('td-probe-groups').innerHTML = `<h3>${esc(t('Nonzero features by EMBER group for this sample'))}</h3><div class="td-bar-list">${bars}</div>`;
    setBarWidths(byId('td-probe-groups'));
  };

  const buildLineChart = ({title, legend, yMin, yMax, series, activeEpoch, totalEpochs}) => {
    const w = 440;
    const h = 210;
    const padL = 44;
    const padR = 14;
    const padT = 16;
    const padB = 30;
    const innerW = w - padL - padR;
    const innerH = h - padT - padB;
    const maxEpochs = totalEpochs ?? trace?.training?.history?.length ?? Math.max(1, ...series.map(s => s.values.length));
    const cursorEpoch = Math.max(1, Math.min(activeEpoch ?? maxEpochs, maxEpochs));
    const xPos = ep => padL + ((ep - 1) / Math.max(1, maxEpochs - 1)) * innerW;
    const yPos = val => padT + innerH - ((val - yMin) / Math.max(1e-6, yMax - yMin)) * innerH;

    const grid = [0, 0.25, 0.5, 0.75, 1].map(frac => {
      const val = yMin + (yMax - yMin) * frac;
      const y = yPos(val);
      return `<line class="td-gridline" x1="${padL}" y1="${y.toFixed(1)}" x2="${w - padR}" y2="${y.toFixed(1)}"/>
        <text class="td-tick" x="${padL - 6}" y="${(y + 3).toFixed(1)}" text-anchor="end">${val.toFixed(2)}</text>`;
    }).join('');

    const xTicks = [1, Math.ceil(maxEpochs / 2), maxEpochs].filter((v, i, a) => a.indexOf(v) === i).map(ep => {
      const x = xPos(ep);
      return `<text class="td-tick" x="${x.toFixed(1)}" y="${h - 8}" text-anchor="middle">${ep}</text>`;
    }).join('');

    const fullPaths = series.map(s => {
      const pts = s.values.map((val, idx) => `${xPos(idx + 1).toFixed(1)},${yPos(val).toFixed(1)}`).join(' ');
      return `<polyline class="${s.lineClass} td-series-ghost" points="${pts}"/>`;
    }).join('');
    const paths = series.map(s => {
      const visible = s.values.slice(0, cursorEpoch);
      const pts = visible.map((val, idx) => `${xPos(idx + 1).toFixed(1)},${yPos(val).toFixed(1)}`).join(' ');
      const lastVal = visible[visible.length - 1];
      const cx = xPos(visible.length).toFixed(1);
      const cy = yPos(lastVal).toFixed(1);
      return `<polyline class="${s.lineClass}" points="${pts}"/>
        <circle class="${s.dotClass} td-dot-active" cx="${cx}" cy="${cy}" r="4"/>`;
    }).join('');
    const cursorX = xPos(cursorEpoch).toFixed(1);
    const primaryVals = series[0]?.values || [];
    const hitMarkers = Array.from({length: maxEpochs}, (_, idx) => {
      const epNum = idx + 1;
      const val = primaryVals[idx];
      if (!Number.isFinite(val)) return '';
      const hx = xPos(epNum).toFixed(1);
      const hy = yPos(val).toFixed(1);
      return `<g class="td-epoch-hit" data-epoch-jump="${epNum}" tabindex="0" role="button" aria-label="Jump to epoch ${epNum}"><title>Jump to epoch ${epNum}</title><circle class="td-epoch-hit-ring" cx="${hx}" cy="${hy}" r="9"/></g>`;
    }).join('');

    const legendHtml = legend.map(item =>
      `<span class="td-legend-item"><span class="td-swatch ${item.swatchClass}"></span>${esc(item.label)}</span>`
    ).join('');

    return `<h3>${esc(title)}</h3>
      <div class="td-legend">${legendHtml}</div>
      <svg class="td-line-svg" viewBox="0 0 ${w} ${h}" role="group" aria-label="${esc(title)}">
        ${grid}
        <line class="td-axis" x1="${padL}" y1="${padT}" x2="${padL}" y2="${h - padB}"/>
        <line class="td-axis" x1="${padL}" y1="${h - padB}" x2="${w - padR}" y2="${h - padB}"/>
        ${xTicks}
        <line class="td-epoch-cursor" x1="${cursorX}" y1="${padT}" x2="${cursorX}" y2="${h - padB}"/>
        ${fullPaths}
        ${paths}
        ${hitMarkers}
      </svg>
      <p class="td-chart-note">${esc(t('Faint lines show the full recorded run; the highlighted points mark the playback epoch.'))}</p>`;
  };

  const renderStage2 = () => {
    const history = trace.training.history;
    const ep = history[currentEpoch - 1];
    byId('td-train-diagram').innerHTML = flowDiagramSvg({
      mode: 'training',
      inputLabel: `${t('Mini-batches')} (${trace.training.batch_size})`,
      modelLabel: `${t('Training epoch')} ${ep.epoch}/${history.length}`,
      outputLabel: t('Loss & Adam step'),
      outputSub: `train loss ${number(ep.train_loss, 4)}`,
    });

    byId('td-train-kpis').innerHTML = [
      `<div class="td-kpi"><span class="td-kpi-label">${esc(t('Epoch'))}</span><span class="td-kpi-value" dir="ltr">${esc(ep.epoch)} / ${esc(history.length)}</span></div>`,
      `<div class="td-kpi"><span class="td-kpi-label">${esc(t('Train loss'))}</span><span class="td-kpi-value" dir="ltr">${esc(number(ep.train_loss, 4))}</span></div>`,
      `<div class="td-kpi"><span class="td-kpi-label">${esc(t('Train accuracy'))}</span><span class="td-kpi-value" dir="ltr">${esc(pct(ep.train_accuracy))}</span></div>`,
      `<div class="td-kpi"><span class="td-kpi-label">${esc(t('Eval loss'))}</span><span class="td-kpi-value" dir="ltr">${esc(number(ep.eval_loss, 4))}</span></div>`,
      `<div class="td-kpi"><span class="td-kpi-label">${esc(t('Eval accuracy'))}</span><span class="td-kpi-value" dir="ltr">${esc(pct(ep.eval_accuracy))}</span></div>`,
      `<div class="td-kpi"><span class="td-kpi-label">${esc(t('Probe P(malicious)'))}</span><span class="td-kpi-value" dir="ltr">${esc(pct(ep.probe_prob_malicious))}</span></div>`,
    ].join('');

    const allLosses = history.flatMap(item => [item.train_loss, item.eval_loss]);
    const lossMax = Math.max(0.8, Math.ceil(Math.max(...allLosses) * 10) / 10);
    byId('td-loss-chart').innerHTML = buildLineChart({
      title: t('Loss over training epochs'),
      legend: [
        {label: t('Train loss'), swatchClass: 'td-swatch-1'},
        {label: t('Eval loss'), swatchClass: 'td-swatch-2'},
      ],
      yMin: 0,
      yMax: lossMax,
      activeEpoch: currentEpoch,
      series: [
        {values: history.map(item => item.train_loss), lineClass: 'td-series-1', dotClass: 'td-dot-1'},
        {values: history.map(item => item.eval_loss), lineClass: 'td-series-2', dotClass: 'td-dot-2'},
      ],
    });

    byId('td-prob-chart').innerHTML = buildLineChart({
      title: t('Accuracy & probe P(malicious)'),
      legend: [
        {label: t('Eval accuracy'), swatchClass: 'td-swatch-3'},
        {label: t('Probe P(malicious)'), swatchClass: 'td-swatch-2'},
      ],
      yMin: 0,
      yMax: 1,
      activeEpoch: currentEpoch,
      series: [
        {values: history.map(item => item.eval_accuracy), lineClass: 'td-series-3', dotClass: 'td-dot-3'},
        {values: history.map(item => item.probe_prob_malicious), lineClass: 'td-series-2', dotClass: 'td-dot-2'},
      ],
    });

    const rows = history.map(item => `<tr>
      <td>${esc(item.epoch)}</td>
      <td>${number(item.train_loss, 5)}</td>
      <td>${pct(item.train_accuracy)}</td>
      <td>${number(item.eval_loss, 5)}</td>
      <td>${pct(item.eval_accuracy)}</td>
      <td>${pct(item.probe_prob_malicious)}</td>
    </tr>`).join('');
    byId('td-epoch-table').innerHTML = `<table class="td-table">
      <thead><tr>
        <th>${esc(t('Epoch'))}</th>
        <th>${esc(t('Train loss'))}</th>
        <th>${esc(t('Train accuracy'))}</th>
        <th>${esc(t('Eval loss'))}</th>
        <th>${esc(t('Eval accuracy'))}</th>
        <th>${esc(t('Probe P(malicious)'))}</th>
      </tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
  };

  const renderStage3 = () => {
    const before = trace.before;
    const after = trace.after;
    const probe = trace.probe;
    byId('td-after-diagram').innerHTML = flowDiagramSvg({
      mode: 'after',
      inputLabel: t('Same held-out PE vector'),
      modelLabel: t('Trained TabularMLP'),
      outputLabel: t(after.predicted_class === 'malicious' ? 'Malicious' : 'Benign'),
      outputSub: `P(mal) ${pct(after.prob_malicious)}`,
    });

    const card = (heading, cls, state, deltaNote) => {
      const meterCls = state.predicted_class === 'malicious' ? 'is-malicious' : 'is-benign';
      return `<article class="td-compare-card ${cls}">
        <h3>${esc(heading)}</h3>
        <div class="td-compare-verdict">${esc(t(state.predicted_class === 'malicious' ? 'Malicious' : 'Benign'))} · ${esc(t(state.correct ? 'Correct decision' : 'Incorrect decision'))}</div>
        <div class="td-prob-meter" aria-hidden="true"><div class="td-prob-fill ${meterCls}" data-bar-pct="${(state.prob_malicious * 100).toFixed(2)}"></div></div>
        <dl class="td-dl">
          <dt>${esc(t('P(malicious)'))}</dt><dd dir="ltr">${esc(pct(state.prob_malicious))}</dd>
          <dt>${esc(t('P(benign)'))}</dt><dd dir="ltr">${esc(pct(state.prob_benign))}</dd>
          <dt>${esc(t('Raw logit'))}</dt><dd dir="ltr">${esc(number(state.logit, 4))}</dd>
          <dt>${esc(t('Sample BCE loss'))}</dt><dd dir="ltr">${esc(number(state.loss, 4))}</dd>
          <dt>${esc(t('Reference label'))}</dt><dd>${esc(t(probe.true_class === 'malicious' ? 'Malicious' : 'Benign'))}</dd>
          ${deltaNote ? `<dt>${esc(t('Shift (After − Before)'))}</dt><dd dir="ltr">${esc(deltaNote)}</dd>` : ''}
        </dl>
      </article>`;
    };

    const deltaStr = `ΔP(mal) ${(after.prob_malicious_delta * 100).toFixed(2)} pp`;
    byId('td-compare-grid').innerHTML =
      card(t('Before training'), 'is-before', before, '') +
      card(t('After training'), 'is-after', after, deltaStr);
    setBarWidths(byId('td-compare-grid'));

    const groups = trace.attribution.group_attributions;
    const maxShare = Math.max(0.01, ...groups.map(g => g.share));
    const groupBars = groups.map(g => {
      const isMal = g.direction === 'malicious';
      const cls = isMal ? 'is-malicious' : 'is-benign';
      const dirGlyph = isMal ? '▲' : '▼';
      const dirLabel = isMal ? t('Toward malicious') : t('Toward benign');
      const w = (g.share / maxShare) * 100;
      return `<div class="td-bar-row">
        <span class="td-bar-label" dir="ltr">${esc(g.group)}</span>
        <div class="td-bar-track"><div class="td-bar-fill ${cls}" data-bar-pct="${w.toFixed(2)}"></div></div>
        <span class="td-bar-num" dir="ltr"><span aria-hidden="true">${dirGlyph}</span> ${(g.share * 100).toFixed(1)}% <span class="sr-only">${esc(dirLabel)}</span></span>
      </div>`;
    }).join('');
    byId('td-group-attrib').innerHTML = `<h3>${esc(t('Group attribution share (input × gradient)'))}</h3><div class="td-bar-list">${groupBars}</div>`;
    setBarWidths(byId('td-group-attrib'));

    const maxAbsAttr = Math.max(1e-9, ...trace.attribution.top_features.map(f => Math.abs(f.attribution)));
    const featRows = trace.attribution.top_features.map(f => {
      const dirClass = f.direction === 'malicious' ? 'td-dir-malicious' : 'td-dir-benign';
      const width = (Math.abs(f.attribution) / maxAbsAttr) * 100;
      const negWidth = f.attribution < 0 ? width.toFixed(2) : '0';
      const posWidth = f.attribution >= 0 ? width.toFixed(2) : '0';
      return `<tr>
        <td>${esc(f.index)}</td>
        <td dir="ltr">${esc(f.label)}</td>
        <td>${number(f.raw_value, 4)}</td>
        <td>${number(f.standardized_value, 3)}</td>
        <td>
          <div class="td-attr-wrap">
            <span class="td-attr-value ${dirClass}" dir="ltr">${f.attribution >= 0 ? '+' : ''}${number(f.attribution, 4)}</span>
            <span class="td-attr-track" dir="ltr" aria-hidden="true">
              <span class="td-attr-half td-attr-half-neg"><span class="td-attr-fill is-benign" data-attr-width="${negWidth}"></span></span>
              <span class="td-attr-half td-attr-half-pos"><span class="td-attr-fill is-malicious" data-attr-width="${posWidth}"></span></span>
            </span>
          </div>
        </td>
      </tr>`;
    }).join('');
    byId('td-feature-attrib').innerHTML = `<h3>${esc(t('Top 10 features by |input × gradient|'))}</h3>
      <div class="td-table-wrap" tabindex="0" role="region" aria-label="${esc(t('Scrollable feature attribution table'))}">
      <table class="td-table">
        <thead><tr>
          <th>${esc(t('Index'))}</th>
          <th>${esc(t('Feature name'))}</th>
          <th>${esc(t('Raw'))}</th>
          <th>${esc(t('Std'))}</th>
          <th>${esc(t('Attribution'))}</th>
        </tr></thead>
        <tbody>${featRows}</tbody>
      </table></div>
      <p class="td-chart-note">${esc(t('Bars diverge from zero: negative values push toward benign, positive values toward malicious; scale is relative to the largest |attribution| shown.'))}</p>`;
    setBarWidths(byId('td-feature-attrib'));
  };

  const renderProvenance = () => {
    const prov = trace.provenance;
    const model = trace.model;
    const train = trace.training;
    const probe = trace.probe;
    byId('td-provenance').innerHTML = `<div class="td-provenance-grid">
      <dl class="td-dl">
        <dt>${esc(t('Data source'))}</dt><dd dir="ltr">${esc(prov.data_source)}</dd>
        <dt>${esc(t('Source file'))}</dt><dd dir="ltr">${esc(prov.source_file ?? 'synthetic')}</dd>
        <dt>${esc(t('Records scanned'))}</dt><dd dir="ltr">${esc(prov.records_scanned)}</dd>
      </dl>
      <dl class="td-dl">
        <dt>${esc(t('Model class'))}</dt><dd dir="ltr">${esc(model.class)}</dd>
        <dt>${esc(t('Architecture'))}</dt><dd dir="ltr">${esc(model.layer_dims.join(' → '))}</dd>
        <dt>${esc(t('Parameters'))}</dt><dd dir="ltr">${esc(model.parameter_count.toLocaleString('en-US'))}</dd>
      </dl>
      <dl class="td-dl">
        <dt>${esc(t('Seed / Optimizer'))}</dt><dd dir="ltr">${esc(train.seed)} / ${esc(train.optimizer)} (lr=${esc(train.learning_rate)})</dd>
        <dt>${esc(t('Probe SHA-256'))}</dt><dd dir="ltr">${esc(probe.sha256.slice(0, 16))}…</dd>
        <dt>${esc(t('Generated at'))}</dt><dd dir="ltr">${esc(trace.generated_at)}</dd>
      </dl>
    </div>`;
  };

  const syncView = () => {
    if (!trace) return;
    [1, 2, 3].forEach(stage => {
      const tab = byId(`td-tab-${stage}`);
      const panel = byId(`td-stage-${stage}`);
      const active = stage === currentStage;
      tab.setAttribute('aria-selected', String(active));
      tab.setAttribute('tabindex', active ? '0' : '-1');
      panel.hidden = !active;
    });

    if (currentStage === 1) {
      renderStage1();
      announce(`${t('Stage 1 of 3')}: ${t('Before training (random initialization)')}`);
    } else if (currentStage === 2) {
      renderStage2();
      ['td-loss-chart', 'td-prob-chart'].forEach(chartId => {
        byId(chartId)?.querySelectorAll?.('[data-epoch-jump]').forEach(marker => {
          const jump = () => {
            const ep = Number(marker.getAttribute?.('data-epoch-jump') ?? marker.dataset?.epochJump);
            if (!Number.isFinite(ep) || !trace) return;
            stopPlayback();
            currentEpoch = Math.max(1, Math.min(ep, trace.training.history.length));
            syncView();
          };
          marker.addEventListener?.('click', jump);
          marker.addEventListener?.('keydown', event => {
            if (event.key === 'Enter' || event.key === ' ') {
              event.preventDefault?.();
              jump();
            }
          });
        });
      });
      announce(`${t('Stage 2 of 3')}: ${t('Epoch')} ${currentEpoch} / ${trace.training.history.length}`);
    } else {
      renderStage3();
      announce(`${t('Stage 3 of 3')}: ${t('After training (same input & attribution)')}`);
    }

    const step = currentStepIndex();
    const total = totalSteps();
    byId('td-step-label').textContent = `Step ${step} / ${total}`;
    const fill = byId('td-progress-fill');
    fill.style.width = `${total ? ((step / total) * 100).toFixed(1) : 0}%`;

    byId('td-prev').disabled = step <= 1;
    byId('td-next').disabled = step >= total;
    byId('td-play').disabled = false;
    byId('td-replay').disabled = false;
    localize();
  };

  const advanceStep = () => {
    if (!trace) return false;
    if (currentStage === 1) {
      currentStage = 2;
      currentEpoch = 1;
    } else if (currentStage === 2 && currentEpoch < trace.training.history.length) {
      currentEpoch += 1;
    } else if (currentStage === 2) {
      currentStage = 3;
    } else {
      stopPlayback();
      return false;
    }
    syncView();
    return true;
  };

  const previousStep = () => {
    if (!trace) return;
    stopPlayback();
    if (currentStage === 3) {
      currentStage = 2;
      currentEpoch = trace.training.history.length;
    } else if (currentStage === 2 && currentEpoch > 1) {
      currentEpoch -= 1;
    } else if (currentStage === 2) {
      currentStage = 1;
    }
    syncView();
  };

  const togglePlay = () => {
    if (!trace) return;
    if (timerId !== null) {
      stopPlayback();
      return;
    }
    if (currentStage === 3) {
      currentStage = 1;
      currentEpoch = 1;
      syncView();
    }
    const playBtn = byId('td-play');
    playBtn.setAttribute('aria-pressed', 'true');
    playBtn.textContent = t('Pause');
    const delayMs = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 900 : 650;
    timerId = setInterval(() => {
      if (!advanceStep()) stopPlayback();
    }, delayMs);
  };

  const replay = () => {
    stopPlayback();
    currentStage = 1;
    currentEpoch = 1;
    syncView();
    togglePlay();
  };

  const load = async () => {
    const state = byId('td-state');
    const content = byId('td-content');
    const refreshBtn = byId('td-refresh');
    stopPlayback();
    refreshBtn.disabled = true;
    setBusy(state, true);
    state.textContent = t('Loading recorded training trace…');
    try {
      trace = await fetchJson('/v1/training-demo', {timeoutMs: 10000});
      state.hidden = true;
      content.hidden = false;
      renderBanners();
      renderStage1();
      renderStage2();
      renderStage3();
      renderProvenance();
      currentStage = 1;
      currentEpoch = 1;
      syncView();
    } catch (_) {
      state.hidden = false;
      content.hidden = true;
      byId('td-banners').hidden = true;
      state.textContent = t('Recorded training demo trace is unavailable. Run python -m scripts.generate_training_demo to create it.');
    } finally {
      setBusy(state, false);
      refreshBtn.disabled = false;
      localize();
    }
  };

  if (typeof module !== 'undefined') {
    module.exports = {flowDiagramSvg, buildLineChart, setBarWidths};
  }
  if (typeof document !== 'undefined') {
    document.addEventListener('DOMContentLoaded', () => {
      [1, 2, 3].forEach(stage => {
        const tab = byId(`td-tab-${stage}`);
        tab?.addEventListener('click', () => {
          if (!trace) return;
          stopPlayback();
          currentStage = stage;
          if (stage === 2) currentEpoch = Math.min(currentEpoch, trace.training.history.length);
          syncView();
        });
        tab?.addEventListener('keydown', event => {
          const isRtl = document.documentElement?.dir === 'rtl';
          const nextKey = isRtl ? 'ArrowLeft' : 'ArrowRight';
          const prevKey = isRtl ? 'ArrowRight' : 'ArrowLeft';
          let targetStage = null;
          if (event.key === nextKey) targetStage = stage === 3 ? 1 : stage + 1;
          else if (event.key === prevKey) targetStage = stage === 1 ? 3 : stage - 1;
          else if (event.key === 'Home') targetStage = 1;
          else if (event.key === 'End') targetStage = 3;
          if (targetStage === null || !trace) return;
          event.preventDefault?.();
          stopPlayback();
          currentStage = targetStage;
          if (targetStage === 2) currentEpoch = Math.min(currentEpoch, trace.training.history.length);
          syncView();
          byId(`td-tab-${targetStage}`)?.focus?.();
        });
      });
      byId('td-prev')?.addEventListener('click', previousStep);
      byId('td-next')?.addEventListener('click', () => { stopPlayback(); advanceStep(); });
      byId('td-play')?.addEventListener('click', togglePlay);
      byId('td-replay')?.addEventListener('click', replay);
      byId('td-refresh')?.addEventListener('click', load);
      window.addEventListener?.('pagehide', () => {
        stopPlayback();
      });
      load();
    });
  }
})();
