"""Security regression checks for the primary HTML/CSS/JS dashboard."""

from __future__ import annotations

import re

import pytest
from api.main import create_app
from api.prediction import _csv_safe
from fastapi.testclient import TestClient
from src.config import ROOT

from tests.ui_fixtures import run_node

WEB = ROOT / "dashboard/web"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("=CMD()", "'=CMD()"),
        ("+1+1", "'+1+1"),
        ("@SUM(A1)", "'@SUM(A1)"),
        ("-10", "'-10"),
        ("\tcell", "'\tcell"),
        ("\ncell", "'\ncell"),
        ("safe_value", "safe_value"),
        ("0.92", "0.92"),
        (None, ""),
    ],
)
def test_prediction_report_csv_formula_neutralization(raw, expected):
    assert _csv_safe(raw) == expected


def test_common_escaping_and_csv_sanitization():
    run_node(
        r"""
const assert = require('node:assert/strict');
const common = require('./dashboard/web/common.js');
assert.equal(common.esc(`<img src=x onerror="alert('1')">`), '&lt;img src=x onerror=&quot;alert(&#39;1&#39;)&quot;&gt;');
assert.equal(common.csvCell('=1+1'), `"'=1+1"`);
assert.equal(common.csvCell('  +cmd'), `"'  +cmd"`);
assert.equal(common.csvCell('@SUM(A1)'), `"'@SUM(A1)"`);
assert.equal(common.csvCell('\rbad'), `"'\rbad"`);
assert.equal(common.csvCell('a"b'), '"a""b"');
assert.equal(common.pct(0.5), '50.00%');
assert.equal(common.pct(null), 'Unavailable');
"""
    )


def test_transfer_url_allowlist_rejects_untrusted_links():
    run_node(
        r"""
const assert = require('node:assert/strict');
const transfer = require('./dashboard/web/transfer.js');
const context = {
  mappings: [],
  references: [
    {name: 'Valid', version: '1', revision: 'abc', url: 'https://github.com/mitre-atlas/atlas-data'},
    {name: 'Http', version: '1', revision: 'abc', url: 'http://github.com/mitre-atlas/atlas-data'},
    {name: 'OtherHost', version: '1', revision: 'abc', url: 'https://evil.example/payload'},
    {name: 'Creds', version: '1', revision: 'abc', url: 'https://user:pass@github.com/org/repo'},
    {name: 'JsUri', version: '1', revision: 'abc', url: 'javascript:alert(1)'},
  ],
};
const html = transfer.renderMappings(context, 'en');
assert.ok(html.includes('https://github.com/mitre-atlas/atlas-data'));
assert.ok(!html.includes('http://github.com'));
assert.ok(!html.includes('evil.example'));
assert.ok(!html.includes('user:pass@'));
assert.ok(!html.includes('javascript:'));
"""
    )


def test_attacks_chart_modes_handle_heatmap_asr_and_grouped_norms():
    run_node(
        r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const ui = require('./dashboard/web/attacks.js');
const report = JSON.parse(fs.readFileSync('docs/results/attack_reference.json', 'utf8'));
const effect = ui.renderReport(report, 'Linf', 'all');
assert.ok(effect.includes('<details open>'));
assert.ok(effect.includes('aria-pressed="true">Accuracy change (pp)'));
assert.ok(effect.includes('0.78 pp'));
assert.ok(effect.includes('1/122 flipped'));
assert.ok(effect.includes('Clean baseline: <strong>95.31%</strong> (122/128)'));
assert.ok(effect.includes('All 5 attack series tied at ε ≥ 0.05'));
assert.ok(!effect.includes('accuracy-full'));
assert.ok(!effect.includes('accuracy-zoom'));
assert.ok(!effect.includes('Accuracy (zoomed)'));
assert.ok(!effect.includes('Accuracy (0–100%)'));
assert.ok(!/\bstyle="/.test(effect));
const legacyFull = ui.renderReport(report, 'Linf', 'all', 'accuracy-full');
assert.ok(legacyFull.includes('aria-pressed="true">Accuracy change (pp)'));
assert.ok(!legacyFull.includes('Accuracy (0–100%)'));
const legacyZoom = ui.renderReport(report, 'Linf', 'all', 'accuracy-zoom');
assert.ok(legacyZoom.includes('aria-pressed="true">Accuracy change (pp)'));
assert.ok(!legacyZoom.includes('Truncated Y-axis'));
const asr = ui.renderReport(report, 'Linf', 'all', 'asr');
assert.ok(asr.includes('0.82%'));
assert.ok(asr.includes('1/122 flipped'));
const l2 = ui.renderReport(report, 'Linf', 'all', 'L2');
assert.ok(l2.includes('attack-bar-chart'));
assert.ok(l2.includes('mean L2'));
assert.ok(!/\bstyle="/.test(l2));
const linf = ui.renderReport(report, 'Linf', 'all', 'Linf');
assert.ok(linf.includes('mean L∞'));
const cw = ui.renderReport(report, 'L2', 'all');
assert.ok(cw.includes('CW-L2 · L2 DISTORTION'));
"""
    )


def test_all_pages_load_common_js_with_strict_csp():
    with TestClient(create_app()) as client:
        for route in (
            "/dashboard/",
            "/dashboard/attacks.html",
            "/dashboard/transfer.html",
            "/dashboard/defenses.html",
            "/dashboard/research.html",
            "/dashboard/training-demo.html",
        ):
            response = client.get(route)
            assert response.status_code == 200
            assert re.search(r'src="common\.js\?v=[0-9a-f]{8}"', response.text)
            assert re.search(r'src="viz-engine\.js\?v=[0-9a-f]{8}"', response.text)
            assert "script-src 'self'" in response.headers["content-security-policy"]
            assert "unsafe-inline" not in response.headers["content-security-policy"]
            assert response.headers["cache-control"] == "no-store"
        common = client.get("/dashboard/common.js")
        assert common.status_code == 200
        assert common.headers["cache-control"] == "public, max-age=3600"
        viz_js = client.get("/dashboard/viz-engine.js")
        assert viz_js.status_code == 200
        assert viz_js.headers["cache-control"] == "public, max-age=3600"
        viz_css = client.get("/dashboard/viz.css")
        assert viz_css.status_code == 200
        assert viz_css.headers["cache-control"] == "public, max-age=3600"
        md = client.get("/dashboard/markdown.js")
        assert md.status_code == 200
        assert md.headers["cache-control"] == "public, max-age=3600"
        status = client.get("/v1/status")
        assert status.status_code == 200
        assert status.headers["cache-control"] == "no-store"
        body = status.json()
        assert body["defense_status"] in {"planned", "recorded"}
        assert "summary" in body and body["attack_experiments"] >= 0
