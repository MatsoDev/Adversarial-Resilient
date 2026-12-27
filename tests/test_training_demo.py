"""Focused tests for the offline training demo trace, API endpoint, and UI page."""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from api.main import create_app
from fastapi.testclient import TestClient
from scripts.generate_training_demo import ember_feature_label, generate_training_trace
from src.config import ROOT
from src.evaluation.artifacts import ArtifactStore

WEB = ROOT / "dashboard" / "web"


def test_ember_feature_label_covers_all_groups():
    samples = [
        (0, "histogram", "histogram[byte 0x00]"),
        (256, "byteentropy", "byteentropy[entropy_bin=0, byte_bin=0]"),
        (512, "strings", "strings.numstrings"),
        (515, "strings", "strings.printabledist[0] (ASCII 32)"),
        (611, "strings", "strings.entropy"),
        (615, "strings", "strings.MZ"),
        (616, "general", "general.size"),
        (623, "general", "general.has_signature"),
        (626, "header", "header.coff.timestamp"),
        (688, "section", "section_count"),
        (943, "imports", "imports.library_hash[0]"),
        (2223, "exports", "exports.name_hash[0]"),
        (2351, "datadirectories", "datadirectories[0].size"),
        (2380, "datadirectories", "datadirectories[14].virtual_address"),
    ]
    for index, group, expected_label in samples:
        meta = ember_feature_label(index)
        assert meta["index"] == index
        assert meta["group"] == group
        assert meta["label"] == expected_label

    with pytest.raises(ValueError):
        ember_feature_label(-1)
    with pytest.raises(ValueError):
        ember_feature_label(2381)


def test_generate_training_trace_synthetic_is_deterministic_and_valid():
    first = generate_training_trace(
        synthetic=True, seed=42, train_per_class=16, eval_per_class=8, epochs=3, batch_size=8
    )
    second = generate_training_trace(
        synthetic=True, seed=42, train_per_class=16, eval_per_class=8, epochs=3, batch_size=8
    )
    assert first["schema_version"] == 1
    assert first["provenance"]["is_synthetic"] is True
    assert first["provenance"]["data_source"] == "synthetic_demo"
    assert first["model"]["class"] == "TabularMLP"
    assert len(first["training"]["history"]) == 3
    assert len(first["attribution"]["top_features"]) == 10
    assert len(first["attribution"]["group_attributions"]) == 9
    assert first["before"]["prob_malicious"] == second["before"]["prob_malicious"]
    assert first["after"]["prob_malicious"] == second["after"]["prob_malicious"]
    assert first["training"]["history"] == second["training"]["history"]
    assert first["attribution"] == second["attribution"]
    # Delta matches exact after - before math (within rounding).
    assert first["after"]["prob_malicious_delta"] == pytest.approx(
        first["after"]["prob_malicious"] - first["before"]["prob_malicious"], abs=1e-5
    )


def test_api_training_demo_serves_valid_trace_and_rejects_missing(tmp_path: Path):
    trace = generate_training_trace(
        synthetic=True, seed=7, train_per_class=16, eval_per_class=8, epochs=2, batch_size=8
    )
    results_dir = tmp_path / "results"
    results_dir.mkdir()
    (results_dir / "training_demo_trace.json").write_text(json.dumps(trace), encoding="utf-8")

    client = TestClient(create_app(store=ArtifactStore(root=tmp_path)))
    resp = client.get("/v1/training-demo")
    assert resp.status_code == 200
    assert resp.headers["cache-control"] == "no-store"
    payload = resp.json()
    assert payload["provenance"]["is_synthetic"] is True
    assert payload["before"]["prob_malicious"] == trace["before"]["prob_malicious"]

    empty_client = TestClient(create_app(store=ArtifactStore(root=tmp_path / "empty")))
    assert empty_client.get("/v1/training-demo").status_code == 503


def test_api_training_demo_rejects_non_finite_json(tmp_path: Path):
    results_dir = tmp_path / "results"
    results_dir.mkdir()
    (results_dir / "training_demo_trace.json").write_text(
        '{"schema_version": 1, "bad": NaN}', encoding="utf-8"
    )
    client = TestClient(create_app(store=ArtifactStore(root=tmp_path)))
    assert client.get("/v1/training-demo").status_code == 503


class _ControlParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.buttons: list[dict[str, str]] = []
        self.inline_attrs: list[str] = []
        self.ids: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {k: v or "" for k, v in attrs}
        if "id" in values:
            self.ids.append(values["id"])
        if tag == "button":
            self.buttons.append(values)
        for name in values:
            if name == "style" or name.startswith("on"):
                self.inline_attrs.append(f"{tag}.{name}")


def test_training_demo_page_and_assets_served_with_csp_and_theme_tokens():
    html_path = WEB / "training-demo.html"
    css_path = WEB / "training-demo.css"
    js_path = WEB / "training-demo.js"
    assert html_path.is_file() and css_path.is_file() and js_path.is_file()

    html = html_path.read_text(encoding="utf-8")
    parser = _ControlParser()
    parser.feed(html)
    assert len(parser.ids) == len(set(parser.ids))
    assert parser.buttons and all(b.get("type") == "button" for b in parser.buttons)
    assert not parser.inline_attrs
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html)
    assert not re.search(r"<style\b", html)

    # All colours in training-demo.css must come from theme.css tokens.
    css = css_path.read_text(encoding="utf-8")
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", css)
    js = js_path.read_text(encoding="utf-8")
    # Stage 2 keeps the full recorded curve visible and highlights the playback epoch.
    assert "td-series-ghost" in js and "td-epoch-cursor" in js and "td-dot-active" in js
    assert ".td-series-ghost" in css and ".td-epoch-cursor" in css
    # Stage 3 attribution rows pair signed values with diverging bars.
    assert "data-attr-width" in js and "td-attr-track" in js and "td-attr-half-neg" in js
    assert ".td-attr-track" in css and ".td-attr-half-neg" in css

    # Linked from index.html overview page.
    assert 'href="training-demo.html"' in (WEB / "index.html").read_text(encoding="utf-8")

    # Served cleanly over FastAPI with self-only CSP and proper cache rules.
    client = TestClient(create_app())
    page_resp = client.get("/dashboard/training-demo.html")
    assert page_resp.status_code == 200
    assert "script-src 'self'" in page_resp.headers["content-security-policy"]
    assert page_resp.headers["cache-control"] == "no-store"

    js_resp = client.get("/dashboard/training-demo.js")
    assert js_resp.status_code == 200
    assert js_resp.headers["cache-control"] == "public, max-age=3600"

    css_resp = client.get("/dashboard/training-demo.css")
    assert css_resp.status_code == 200
    assert css_resp.headers["cache-control"] == "public, max-age=3600"

    # Real committed trace is served by the default app.
    trace_resp = client.get("/v1/training-demo")
    assert trace_resp.status_code == 200
    data = trace_resp.json()
    assert data["provenance"]["is_synthetic"] is False
    assert data["provenance"]["data_source"] == "ember2018_raw_local"
