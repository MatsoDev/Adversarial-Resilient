"""Sprint 13 tests: stdlib PDF 1.4 export, SQLite migrations/pagination, /report, TorchScript, /v1/latency."""

from __future__ import annotations

import csv
import io
import json
import os
import re
import sqlite3
import stat

import numpy as np
import pytest
import torch
from api.main import create_app
from fastapi.testclient import TestClient
from src.data.preprocessing import sha256_file, write_json_atomic
from src.evaluation.artifacts import ArtifactStore
from src.evaluation.pdf_report import (
    build_prediction_report_pdf,
    escape_pdf_literal,
    history_report_rows,
    sanitize_pdf_text,
)
from src.evaluation.prediction_history import SCHEMA_VERSION, PredictionHistory
from src.models.export import (
    benchmark_cpu_latency,
    check_onnx_availability,
    export_torchscript,
)
from src.models.frozen import FrozenBaseline
from src.models.tabular import TabularMLP


def _sample_result(model_version: str = "baseline_v1", scores=(0.2, 0.85)):
    return {
        "model_version": model_version,
        "preprocessing_id": "a" * 64,
        "feature_schema_sha256": "b" * 64,
        "threshold": 0.5,
        "predictions": [{"label": int(s >= 0.5), "score": float(s)} for s in scores],
    }


def _assert_valid_pdf_xref(pdf_bytes: bytes) -> None:
    assert pdf_bytes.startswith(b"%PDF-1.4\n")
    assert pdf_bytes.rstrip().endswith(b"%%EOF")
    match = re.search(rb"startxref\n(\d+)\n%%EOF\s*$", pdf_bytes)
    assert match is not None
    xref_pos = int(match.group(1))
    assert pdf_bytes[xref_pos : xref_pos + 5] == b"xref\n"
    xref_section = pdf_bytes[xref_pos:].split(b"trailer\n", 1)[0].decode("ascii").splitlines()
    assert xref_section[0] == "xref"
    start_id, count = map(int, xref_section[1].split())
    assert start_id == 0
    assert count >= 6
    entries = xref_section[2:]
    assert len(entries) == count
    assert entries[0] == "0000000000 65535 f "
    for obj_num, entry in enumerate(entries[1:], start=1):
        offset_str, gen_str, flag = entry.split()
        assert gen_str == "00000" and flag == "n"
        offset = int(offset_str)
        expected_prefix = f"{obj_num} 0 obj\n".encode("ascii")
        assert pdf_bytes[offset : offset + len(expected_prefix)] == expected_prefix


def test_pdf_report_escapes_literals_and_strips_control_chars():
    assert sanitize_pdf_text("ok\r\n\t\x00\x1b\x7f✓") == "ok   ????"
    assert escape_pdf_literal(r"a(b)\c") == r"a\(b\)\\c"
    evil_batch = {
        "batch_id": 1,
        "recorded_at": "2027-01-01T00:00:00+00:00",
        "representation": "raw) BT /F1 9 Tf (INJECT",
        "model_version": "baseline_v1\r\n(evil)",
        "preprocessing_id": "a" * 64,
        "feature_schema_sha256": "b" * 64,
        "threshold": 0.5,
        "detector_status": None,
        "predictions": [{"label": 1, "score": 0.9}],
    }
    pdf = build_prediction_report_pdf([evil_batch], policy_sha256="c" * 64)
    _assert_valid_pdf_xref(pdf)
    assert b"INJECT" in pdf  # escaped inside literal, never unescaped operator
    assert rb"raw\) BT /F1 9 Tf \(INJECT" in pdf
    assert b"baseline_v1  \\(evil\\)" in pdf
    assert b"c" * 64 in pdf


def test_pdf_report_multipage_and_matches_csv_rows_verbatim():
    batches = [
        {
            "batch_id": i,
            "recorded_at": f"2027-01-01T00:{i:02d}:00+00:00",
            "representation": "raw" if i % 2 else "scaled",
            "model_version": "baseline_v1",
            "preprocessing_id": f"{i:064x}",
            "feature_schema_sha256": "f" * 64,
            "threshold": 0.5,
            "detector_status": "available" if i == 1 else None,
            "predictions": [
                {"label": 0, "score": 0.123456},
                {"label": 1, "score": 0.876543},
            ],
        }
        for i in range(1, 30)
    ]
    pdf = build_prediction_report_pdf(batches, release="v0.13.0", sprint="Sprint 13")
    _assert_valid_pdf_xref(pdf)
    assert b"Page 2 of " in pdf
    assert b"v0.13.0" in pdf
    assert b"Sprint 13" in pdf
    assert b"candidate_exploratory" in pdf
    text = pdf.decode("latin-1")
    rows = history_report_rows(batches)
    assert len(rows) == 58
    for row in rows:
        for value in row:
            assert str(value) in text


def test_sqlite_legacy_migration_preserves_rows_and_permissions(tmp_path):
    db_path = tmp_path / "legacy_history.sqlite3"
    legacy_payload = {
        "recorded_at": "2026-12-01T00:00:00+00:00",
        "representation": "raw",
        "model_version": "baseline_v1",
        "preprocessing_id": "a" * 64,
        "feature_schema_sha256": "b" * 64,
        "threshold": 0.5,
        "detector_status": None,
        "predictions": [{"label": 0, "score": 0.11}],
    }
    con = sqlite3.connect(db_path)
    try:
        con.execute(
            "CREATE TABLE batches (id INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL)"
        )
        con.execute("INSERT INTO batches(payload) VALUES (?)", (json.dumps(legacy_payload),))
        con.commit()
    finally:
        con.close()
    if os.name == "posix":
        db_path.chmod(0o644)

    hist = PredictionHistory(db_path)
    assert hist.schema_version() == 0
    assert hist.migrate() == SCHEMA_VERSION
    assert hist.schema_version() == SCHEMA_VERSION
    # Idempotent repeat migration
    assert hist.migrate() == SCHEMA_VERSION
    listed = hist.list()
    assert len(listed) == 1
    assert listed[0]["predictions"] == [{"label": 0, "score": 0.11}]
    if os.name == "posix":
        assert stat.S_IMODE(db_path.stat().st_mode) == 0o600


def test_history_query_filters_and_never_treats_unavailable_as_clean(tmp_path):
    hist = PredictionHistory(tmp_path / "history.sqlite3")
    b1 = hist.append(_sample_result("baseline_v1", (0.1,)), "raw", detector_status=None)
    b2 = hist.append(
        _sample_result("baseline_v1", (0.9,)),
        "scaled",
        detector_status="available",
        detector_flag=True,
    )
    b3 = hist.append(
        _sample_result("alt_v2", (0.3,)),
        "raw",
        detector_status="available",
        detector_flag=False,
    )

    page, total = hist.query(limit=2, offset=0)
    assert total == 3
    assert [b["batch_id"] for b in page] == [b3["batch_id"], b2["batch_id"]]

    page2, total2 = hist.query(limit=2, offset=2)
    assert total2 == 3
    assert [b["batch_id"] for b in page2] == [b1["batch_id"]]

    flagged, flagged_total = hist.query(detector_flag=True)
    assert flagged_total == 1 and flagged[0]["batch_id"] == b2["batch_id"]

    # Crucial invariant: absent/None detector_flag on b1 must NOT match False!
    not_flagged, nf_total = hist.query(detector_flag=False)
    assert nf_total == 1 and not_flagged[0]["batch_id"] == b3["batch_id"]

    mv, mv_total = hist.query(model_version="alt_v2")
    assert mv_total == 1 and mv[0]["batch_id"] == b3["batch_id"]


def test_api_history_pagination_and_report_csv_pdf_endpoints(tmp_path, monkeypatch):
    history_path = tmp_path / "history.sqlite3"
    hist = PredictionHistory(history_path)
    b1 = hist.append(_sample_result("baseline_v1", (0.22,)), "raw")
    b2 = hist.append(
        _sample_result("baseline_v1", (0.88,)),
        "scaled",
        detector_status="available",
        detector_flag=True,
    )

    token = "t" * 32
    monkeypatch.setenv("PREDICTION_API_TOKEN", token)
    headers = {"Authorization": f"Bearer {token}"}

    with TestClient(create_app(history_path=history_path)) as client:
        # Backward compat: no query params -> exact {"batches": [...]} shape
        plain = client.get("/history", headers=headers)
        assert plain.status_code == 200
        assert set(plain.json().keys()) == {"batches"}
        assert [b["batch_id"] for b in plain.json()["batches"]] == [b2["batch_id"], b1["batch_id"]]

        # Paginated/filtered query
        paged = client.get("/history?limit=1&offset=1", headers=headers)
        assert paged.status_code == 200
        body = paged.json()
        assert body["total"] == 2 and body["limit"] == 1 and body["offset"] == 1
        assert [b["batch_id"] for b in body["batches"]] == [b1["batch_id"]]

        flagged = client.get("/history?detector_flag=true", headers=headers)
        assert flagged.status_code == 200
        assert [b["batch_id"] for b in flagged.json()["batches"]] == [b2["batch_id"]]

        # Validation & auth
        assert client.get("/history?limit=0", headers=headers).status_code == 422
        assert client.get("/history?limit=101", headers=headers).status_code == 422
        assert client.get("/history?offset=-1", headers=headers).status_code == 422
        assert client.get("/history").status_code == 401
        assert client.get("/report?format=pdf").status_code == 401
        assert client.get("/report?format=xml", headers=headers).status_code == 422

        # Default /report == CSV
        csv_resp = client.get("/report", headers=headers)
        assert csv_resp.status_code == 200
        assert csv_resp.headers["content-type"].startswith("text/csv")
        assert 'filename="prediction-history.csv"' in csv_resp.headers["content-disposition"]
        csv_rows = list(csv.DictReader(io.StringIO(csv_resp.text)))
        assert len(csv_rows) == 2

        # /report?format=pdf matches CSV verbatim
        pdf_resp = client.get("/report?format=pdf", headers=headers)
        assert pdf_resp.status_code == 200
        assert pdf_resp.headers["content-type"] == "application/pdf"
        assert 'filename="prediction_report.pdf"' in pdf_resp.headers["content-disposition"]
        _assert_valid_pdf_xref(pdf_resp.content)
        pdf_text = pdf_resp.content.decode("latin-1")
        for row in csv_rows:
            for val in row.values():
                assert str(val) in pdf_text


def test_torchscript_export_parity_and_cpu_latency_benchmark(tmp_path):
    # Create minimal synthetic bundle compatible with FrozenBaseline(..., require_frozen=False)
    bundle = tmp_path / "cand_bundle"
    bundle.mkdir()
    torch.manual_seed(42)
    model = TabularMLP(2381, (16,), 0.0)
    torch.save(model.state_dict(), bundle / "weights.pt")
    np.savez(
        bundle / "scaler.npz",
        mean=np.zeros(2381, dtype=np.float64),
        scale=np.ones(2381, dtype=np.float64),
    )
    features = [f"f{i}" for i in range(2381)]
    write_json_atomic(bundle / "features.json", features)
    scaler_sha = sha256_file(bundle / "scaler.npz")
    import hashlib

    record = {
        "schema_version": 1,
        "model_version": "sprint4_candidate",
        "status": "blocked_validation_accuracy",
        "dataset": "ember2018",
        "feature_count": 2381,
        "preprocessing": "signed-log1p-standardize-v1",
        "preprocessing_sha256": hashlib.sha256(
            ("signed-log1p-standardize-v1" + scaler_sha).encode()
        ).hexdigest(),
        "feature_schema_sha256": sha256_file(bundle / "features.json"),
        "manifest_sha256": "0" * 64,
        "generated_at": "2027-01-01T00:00:00+00:00",
        "selected_config": {"architecture": "mlp", "hidden": [16], "dropout": 0.0},
        "temperature": 1.25,
        "operating_threshold": 0.5,
        "artifacts": {
            "weights": {"file": "weights.pt", "sha256": sha256_file(bundle / "weights.pt")},
            "scaler": {"file": "scaler.npz", "sha256": scaler_sha},
            "features": {
                "file": "features.json",
                "sha256": sha256_file(bundle / "features.json"),
            },
        },
    }
    write_json_atomic(bundle / "bundle.json", record)

    # Confirm 93% freeze gate still blocks candidate bundle
    with pytest.raises(ValueError, match="No frozen baseline"):
        FrozenBaseline(bundle, require_frozen=True)

    meta, scripted, eager = export_torchscript(bundle, tmp_path / "exported", mode="trace")
    assert meta["parity_passed"] is True
    assert meta["evidence_stage"] == "candidate_exploratory"
    assert meta["baseline_frozen"] is False
    assert meta["max_abs_logit_diff"] <= 1e-5
    assert meta["max_abs_prob_diff"] <= 1e-5
    assert (tmp_path / "exported" / "cand_bundle.torchscript.pt").is_file()
    assert (tmp_path / "exported" / "cand_bundle.torchscript.json").is_file()

    lat = benchmark_cpu_latency(scripted, batch_sizes=(1, 8), warmup=2, iterations=5)
    for key in ("1", "8"):
        entry = lat[key]
        assert entry["p50_ms"] <= entry["p95_ms"] <= entry["p99_ms"]
        assert entry["throughput_rows_per_sec"] > 0

    onnx_status = check_onnx_availability()
    assert onnx_status["package"] == "onnx"
    assert onnx_status["status"] in {"skipped_missing_dependency", "available"}


def test_latency_endpoint_and_invalid_store_503(tmp_path):
    with TestClient(create_app()) as client:
        resp = client.get("/v1/latency")
        assert resp.status_code == 200
        data = resp.json()
        assert data["schema_version"] == 1
        assert data["baseline_frozen"] is False
        assert data["evidence_stage"] == "candidate_exploratory"
        assert data["onnx_export"]["status"] == "skipped_missing_dependency"
        assert "cpu_candidate_v1" in data["models"]
        assert "hardened_v1" in data["models"]
        assert data["models"]["cpu_candidate_v1"]["parity_passed"] is True

    # Missing latency artifact -> 503
    bad_store = ArtifactStore(tmp_path)
    with TestClient(create_app(store=bad_store)) as client:
        assert client.get("/v1/latency").status_code == 503

    # Verify report allowlist includes sprint13
    from src.evaluation.artifacts import REPORTS

    assert REPORTS["sprint13"] == "sprint13_report.md"
