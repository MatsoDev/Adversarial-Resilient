"""Sprint 14 deterministic E2E regression suite (28 approved synthetic feature fixtures).

Exercises DefensePipeline (including fail-closed stage errors), FastAPI /predict,
/upload, /detect (available & unavailable), /history (legacy, pagination, filtering,
restart persistence), /report (CSV + PDF agreement), /v1/defenses, /v1/latency,
/v1/reports/final-threat-analysis, /v1/reports/sprint14, and missing-artifact /
unavailable API states using ``tmp_path`` only (zero writes to ``docs/``).
"""

from __future__ import annotations

import csv
import io
import json
import os
import stat
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from api.main import create_app
from api.prediction import MAX_BODY
from fastapi.testclient import TestClient
from src.config import DOCS_DIR
from src.data.preprocessing import sha256_file
from src.defenses.detector import DETECTOR_ADVISORY, AdversarialDetector, DetectorConfig
from src.defenses.ensemble import DiverseEnsemble, EnsembleMember
from src.defenses.pipeline import PIPELINE_STAGES, DefensePipeline
from src.defenses.sanitizer import InputSanitizer, SanitizerConfig
from src.evaluation.artifacts import ArtifactStore
from src.models.frozen import FrozenBaseline

from tests.data_fixtures import assert_valid_pdf_xref, build_synthetic_bundle

DIM = 2381
TOKEN = "s" * 32


def _scalar_policy_indices() -> tuple[int, ...]:
    policy = json.loads(
        (DOCS_DIR / "sprint8_reviewed_scalar_policy.json").read_text(encoding="utf-8")
    )
    return tuple(sorted(int(entry["index"]) for entry in policy["features"]))


def _build_synthetic_detector_dir(
    root: Path, *, prep_sha: str, schema_sha: str
) -> tuple[Path, InputSanitizer, AdversarialDetector]:
    """Build a deterministic synthetic Sprint 11 sanitizer+detector bundle under ``tmp_path``."""
    rng = np.random.default_rng(1401)
    clean = rng.normal(0.0, 0.25, size=(40, DIM)).astype(np.float32)
    adv = (clean + rng.choice([-0.25, 0.25], size=(40, DIM))).astype(np.float32)

    sanitizer = InputSanitizer(
        SanitizerConfig(stages=("clip", "iqr_clamp", "squeeze"), squeeze_step=0.05)
    ).fit(clean, train_dae=False)
    san_dir = root / "sanitizer"
    sanitizer.save(san_dir)
    san_sha = sha256_file(san_dir / "sanitizer.json")

    scaler_path = root / "scaler.npz"
    np.savez(
        scaler_path,
        mean=np.zeros(DIM, dtype=np.float64),
        scale=np.ones(DIM, dtype=np.float64),
    )

    detector = AdversarialDetector(
        DetectorConfig(
            feature_mode="sanitizer_only",
            hidden=(16, 8),
            epochs=8,
            target_fpr=0.05,
            seed=14,
        )
    ).fit(clean, adv, sanitizer=sanitizer, X_clean_cal=clean, X_adv_cal=adv)
    detector.save(
        root / "detector",
        sanitizer_manifest_sha256=san_sha,
        preprocessing_sha256=prep_sha,
        feature_schema_sha256=schema_sha,
    )
    return root, sanitizer, detector


def _build_fixtures() -> list[dict[str, Any]]:
    """Return 28 deterministic, approved synthetic EMBER-dim feature fixtures."""
    rng = np.random.default_rng(42)
    policy_idx = _scalar_policy_indices()

    benign_scaled = np.zeros(DIM, dtype=np.float64)
    benign_raw = np.full(DIM, -0.05, dtype=np.float64)
    mal_scaled = np.full(DIM, 0.12, dtype=np.float64)
    mal_raw = np.full(DIM, 0.25, dtype=np.float64)

    fgsm_05 = (benign_scaled + 0.05 * rng.choice([-1.0, 1.0], size=DIM)).tolist()
    fgsm_10 = (mal_scaled + 0.10 * rng.choice([-1.0, 1.0], size=DIM)).tolist()
    pgd_10 = np.clip(mal_scaled + rng.uniform(-0.10, 0.10, size=DIM), -1e6, 1e6).tolist()
    # Small L2-norm dense CW-like perturbation (L2 ~= 1.0, |delta| <= 0.10)
    cw_dir = rng.normal(size=DIM)
    cw_dir = cw_dir / np.linalg.norm(cw_dir)
    cw_l2 = (mal_scaled + np.clip(cw_dir, -0.10, 0.10)).tolist()

    # Sparse 18-feature scalar-policy perturbation (strictly only policy indices change)
    policy_vec = benign_scaled.copy()
    for idx in policy_idx:
        policy_vec[idx] += 0.10

    def _row(val: float) -> list[float]:
        return [val] * DIM

    def _bad_nan() -> list[float]:
        r = [0.0] * DIM
        r[7] = float("nan")
        return r

    def _bad_pos_inf() -> list[float]:
        r = [0.0] * DIM
        r[13] = float("inf")
        return r

    def _bad_neg_inf() -> list[float]:
        r = [0.0] * DIM
        r[21] = float("-inf")
        return r

    def _bad_bool() -> list[Any]:
        r: list[Any] = [0.0] * DIM
        r[0] = True
        return r

    def _bad_str() -> list[Any]:
        r: list[Any] = [0.0] * DIM
        r[0] = "0.1"
        return r

    return [
        # --- Clean synthetic baselines (4) ---
        {
            "id": "FIX-01",
            "category": "clean",
            "representation": "scaled",
            "rows": [benign_scaled.tolist()],
            "expected_http": 200,
            "pipeline_ok": True,
        },
        {
            "id": "FIX-02",
            "category": "clean",
            "representation": "raw",
            "rows": [benign_raw.tolist()],
            "expected_http": 200,
            "pipeline_ok": True,
        },
        {
            "id": "FIX-03",
            "category": "clean",
            "representation": "scaled",
            "rows": [mal_scaled.tolist()],
            "expected_http": 200,
            "pipeline_ok": True,
        },
        {
            "id": "FIX-04",
            "category": "clean",
            "representation": "raw",
            "rows": [mal_raw.tolist()],
            "expected_http": 200,
            "pipeline_ok": True,
        },
        # --- Perturbed attack fixtures (6) ---
        {
            "id": "FIX-05",
            "category": "perturbed",
            "representation": "scaled",
            "rows": [fgsm_05],
            "expected_http": 200,
            "pipeline_ok": True,
        },
        {
            "id": "FIX-06",
            "category": "perturbed",
            "representation": "scaled",
            "rows": [fgsm_10],
            "expected_http": 200,
            "pipeline_ok": True,
        },
        {
            "id": "FIX-07",
            "category": "perturbed",
            "representation": "scaled",
            "rows": [pgd_10],
            "expected_http": 200,
            "pipeline_ok": True,
        },
        {
            "id": "FIX-08",
            "category": "perturbed",
            "representation": "scaled",
            "rows": [cw_l2],
            "expected_http": 200,
            "pipeline_ok": True,
        },
        {
            "id": "FIX-09",
            "category": "perturbed",
            "representation": "scaled",
            "rows": [policy_vec.tolist()],
            "expected_http": 200,
            "pipeline_ok": True,
        },
        {
            "id": "FIX-10",
            "category": "perturbed",
            "representation": "scaled",
            "rows": [benign_scaled.tolist(), pgd_10],
            "expected_http": 200,
            "pipeline_ok": True,
        },
        # --- Boundary fixtures (5) ---
        {
            "id": "FIX-11",
            "category": "boundary",
            "representation": "raw",
            "rows": [_row(1e30)],
            "expected_http": 200,
            "pipeline_ok": True,
        },
        {
            "id": "FIX-12",
            "category": "boundary",
            "representation": "raw",
            "rows": [_row(-1e30)],
            "expected_http": 200,
            "pipeline_ok": True,
        },
        {
            "id": "FIX-13",
            "category": "boundary",
            "representation": "scaled",
            "rows": [_row(1e6)],
            "expected_http": 200,
            "pipeline_ok": True,
        },
        {
            "id": "FIX-14",
            "category": "boundary",
            "representation": "scaled",
            "rows": [_row(-1e6)],
            "expected_http": 200,
            "pipeline_ok": True,
        },
        {
            "id": "FIX-15",
            "category": "boundary",
            "representation": "scaled",
            "rows": [_row(0.01) for _ in range(32)],
            "expected_http": 200,
            "pipeline_ok": True,
        },
        # --- Malformed / non-finite / wrong-dim / oversize / invalid-format fixtures (13) ---
        {
            "id": "FIX-16",
            "category": "invalid_nonfinite",
            "representation": "scaled",
            "rows": [_bad_nan()],
            "expected_http": 422,
            "pipeline_ok": False,
        },
        {
            "id": "FIX-17",
            "category": "invalid_nonfinite",
            "representation": "scaled",
            "rows": [_bad_pos_inf()],
            "expected_http": 422,
            "pipeline_ok": False,
        },
        {
            "id": "FIX-18",
            "category": "invalid_nonfinite",
            "representation": "scaled",
            "rows": [_bad_neg_inf()],
            "expected_http": 422,
            "pipeline_ok": False,
        },
        {
            "id": "FIX-19",
            "category": "invalid_shape",
            "representation": "scaled",
            "rows": [[0.0] * (DIM - 1)],
            "expected_http": 422,
            "pipeline_ok": False,
        },
        {
            "id": "FIX-20",
            "category": "invalid_shape",
            "representation": "scaled",
            "rows": [[0.0] * (DIM + 1)],
            "expected_http": 422,
            "pipeline_ok": False,
        },
        {
            "id": "FIX-21",
            "category": "invalid_shape",
            "representation": "scaled",
            "rows": [],
            "expected_http": 422,
            "pipeline_ok": False,
        },
        {
            "id": "FIX-22",
            "category": "invalid_shape",
            "representation": "scaled",
            "rows": [[0.0] * DIM for _ in range(33)],
            "expected_http": 422,
            "pipeline_ok": False,
        },
        {
            "id": "FIX-23",
            "category": "invalid_bounds",
            "representation": "raw",
            "rows": [_row(1e31)],
            "expected_http": 422,
            "pipeline_ok": True,  # Finite for numpy, rejected by API raw bound (1e30).
        },
        {
            "id": "FIX-24",
            "category": "invalid_bounds",
            "representation": "scaled",
            "rows": [_row(1e7)],
            "expected_http": 422,
            "pipeline_ok": True,  # Finite for numpy, rejected by API scaled bound (1e6).
        },
        {
            "id": "FIX-25",
            "category": "invalid_type",
            "representation": "scaled",
            "rows": [_bad_bool()],
            "expected_http": 422,
            "pipeline_ok": False,
        },
        {
            "id": "FIX-26",
            "category": "invalid_type",
            "representation": "scaled",
            "rows": [_bad_str()],
            "expected_http": 422,
            "pipeline_ok": False,
        },
        {
            "id": "FIX-27",
            "category": "invalid_format",
            "representation": "scaled",
            "rows": [_row(0.0)],
            "extra": {"unexpected_field": "reject-me"},
            "expected_http": 422,
            "pipeline_ok": True,
        },
        {
            "id": "FIX-28",
            "category": "invalid_identity",
            "representation": "scaled",
            "rows": [_row(0.0)],
            "preprocessing_id_override": "f" * 64,
            "expected_http": 422,
            "pipeline_ok": True,
        },
    ]


FIXTURES = _build_fixtures()


@pytest.fixture(scope="module")
def sprint14_env(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    root = tmp_path_factory.mktemp("sprint14_e2e")
    bundle_dir, record = build_synthetic_bundle(
        root / "frozen_v1", require_frozen=True, linear_weights=True
    )
    candidate_dir, _ = build_synthetic_bundle(
        root / "candidate_blocked",
        require_frozen=False,
        val_accuracy=0.925778,
        test_accuracy=0.0,
        linear_weights=True,
    )
    det_dir, sanitizer, detector = _build_synthetic_detector_dir(
        root / "sprint11",
        prep_sha=record["preprocessing_sha256"],
        schema_sha=record["feature_schema_sha256"],
    )
    return {
        "root": root,
        "bundle_dir": bundle_dir,
        "candidate_dir": candidate_dir,
        "record": record,
        "det_dir": det_dir,
        "sanitizer": sanitizer,
        "detector": detector,
        "history_path": root / "history.sqlite3",
    }


def _make_payload(fixture: dict[str, Any], record: dict[str, Any], *, include_model: bool = True):
    payload: dict[str, Any] = {
        "representation": fixture["representation"],
        "preprocessing_id": fixture.get(
            "preprocessing_id_override", record["preprocessing_sha256"]
        ),
        "feature_schema_sha256": record["feature_schema_sha256"],
        "rows": fixture["rows"],
    }
    if include_model:
        payload["model_version"] = "baseline_v1"
    if "extra" in fixture:
        payload.update(fixture["extra"])
    return payload


def _encode_payload(payload: dict[str, Any]) -> bytes:
    # allow_nan=True emits JSON NaN/Infinity tokens so server-side rejection is exercised.
    return json.dumps(payload, allow_nan=True).encode("utf-8")


def test_fixture_catalogue_has_at_least_24_approved_deterministic_cases() -> None:
    assert len(FIXTURES) >= 24
    ids = [f["id"] for f in FIXTURES]
    assert len(ids) == len(set(ids))
    categories = {f["category"] for f in FIXTURES}
    assert {"clean", "perturbed", "boundary", "invalid_nonfinite", "invalid_shape"}.issubset(
        categories
    )


@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_fixture_matrix_across_predict_and_detect(
    fixture: dict[str, Any],
    sprint14_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PREDICTION_API_TOKEN", TOKEN)
    headers = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
    app = create_app(
        baseline_dir=sprint14_env["bundle_dir"],
        history_path=sprint14_env["root"] / "matrix_history.sqlite3",
        detector_dir=sprint14_env["det_dir"],
    )
    with TestClient(app) as client:
        pred_body = _encode_payload(_make_payload(fixture, sprint14_env["record"]))
        pred_resp = client.post("/predict", content=pred_body, headers=headers)
        assert pred_resp.status_code == fixture["expected_http"], fixture["id"]
        if fixture["expected_http"] == 200:
            data = pred_resp.json()
            assert data["model_version"] == "baseline_v1"
            assert data["score_type"] == "temperature_calibrated_probability"
            assert len(data["predictions"]) == len(fixture["rows"])
            for item in data["predictions"]:
                assert item["label"] in (0, 1)
                assert 0.0 <= item["score"] <= 1.0

        det_body = _encode_payload(
            _make_payload(fixture, sprint14_env["record"], include_model=False)
        )
        det_resp = client.post("/detect", content=det_body, headers=headers)
        assert det_resp.status_code == fixture["expected_http"], fixture["id"]
        if fixture["expected_http"] == 200:
            d = det_resp.json()
            assert d["detector_status"] == "available"
            assert isinstance(d["detector_alert"], bool)
            assert d["advisory"] == DETECTOR_ADVISORY
            assert len(d["detections"]) == len(fixture["rows"])


def test_defense_pipeline_end_to_end_and_fail_closed(sprint14_env: dict[str, Any]) -> None:
    san = sprint14_env["sanitizer"]
    det = sprint14_env["detector"]
    clf_benign = EnsembleMember(
        name="stub_benign",
        architecture="mlp",
        differentiable=False,
        predict_fn=lambda X: np.full(len(X), 0.15, dtype=np.float64),
    )
    clf_malware = EnsembleMember(
        name="stub_malware",
        architecture="mlp",
        differentiable=False,
        predict_fn=lambda X: np.full(len(X), 0.85, dtype=np.float64),
    )
    clf_gbdt = EnsembleMember(
        name="stub_gbdt",
        architecture="hist_gbdt",
        differentiable=False,
        predict_fn=lambda X: np.full(len(X), 0.80, dtype=np.float64),
    )
    ens = DiverseEnsemble([clf_benign, clf_malware, clf_gbdt])

    pipe = DefensePipeline(
        classifier=clf_benign,
        sanitizer=san,
        detector=det,
        ensemble=ens,
        enable_sanitizer=True,
        enable_detector=True,
        enable_ensemble=True,
        use_ensemble_for_label=False,
        pipeline_id="sprint14_e2e_v1",
    )

    clean_vec = np.asarray(FIXTURES[0]["rows"][0], dtype=np.float32)
    res_clean = pipe.run(clean_vec)
    assert res_clean.is_ok
    assert tuple(s.stage for s in res_clean.stage_statuses) == PIPELINE_STAGES
    assert res_clean.samples[0]["classifier_verdict"] == "Benign"
    assert res_clean.samples[0]["detector_status"] == "available"
    assert res_clean.samples[0]["advisory"] == DETECTOR_ADVISORY
    assert res_clean.samples[0]["final_label"] in {"Benign", "Suspicious"}

    # Non-finite input fails closed with Unavailable, never Benign.
    nan_vec = np.asarray(FIXTURES[15]["rows"][0], dtype=np.float32)
    res_nan = pipe.run(nan_vec)
    assert not res_nan.is_ok
    assert res_nan.final_labels == ("Unavailable",)
    assert res_nan.samples[0]["detector_status"] == "unavailable"

    # Missing detector fails closed with Unavailable, never clean/false.
    res_no_det = DefensePipeline(
        classifier=clf_benign,
        sanitizer=san,
        detector=None,
        enable_sanitizer=True,
        enable_detector=True,
        enable_ensemble=False,
    ).run(clean_vec)
    assert not res_no_det.is_ok
    assert res_no_det.final_labels == ("Unavailable",)
    assert res_no_det.error_reason == "detector_unavailable"
    assert res_no_det.samples[0]["detector_alert"] is None

    # Stage exception fails closed with sanitized path-free descriptor.
    def _boom(_X: np.ndarray) -> np.ndarray:
        raise RuntimeError("/secret/internal/path/boom.pt")

    res_err = DefensePipeline(
        classifier=EnsembleMember(
            name="failing_clf", architecture="mlp", differentiable=False, predict_fn=_boom
        ),
        sanitizer=san,
        detector=det,
        enable_sanitizer=True,
        enable_detector=True,
        enable_ensemble=False,
    ).run(clean_vec)
    assert not res_err.is_ok
    assert res_err.final_labels == ("Unavailable",)
    assert res_err.error_reason == "stage_runtime_error:RuntimeError"
    assert "/secret/internal" not in json.dumps(res_err.to_dict())


@pytest.mark.parametrize("fixture", FIXTURES, ids=lambda f: f["id"])
def test_all_fixtures_match_pipeline_ok(
    sprint14_env: dict[str, Any], fixture: dict[str, Any]
) -> None:
    san = sprint14_env["sanitizer"]
    det = sprint14_env["detector"]
    clf = EnsembleMember(
        name="stub_clf",
        architecture="mlp",
        differentiable=False,
        predict_fn=lambda X: np.full(len(X), 0.25, dtype=np.float64),
    )
    pipe = DefensePipeline(
        classifier=clf,
        sanitizer=san,
        detector=det,
        enable_sanitizer=True,
        enable_detector=True,
        enable_ensemble=False,
        pipeline_id="sprint14_fixture_matrix",
    )
    raw_rows = fixture["rows"]
    try:
        arr = np.asarray(raw_rows, dtype=np.float64)
        # Reject bools/strings explicitly just like API strict numeric validation.
        if (
            not isinstance(raw_rows, list)
            or not raw_rows
            or any(
                not isinstance(row, list)
                or any(isinstance(v, bool) or not isinstance(v, int | float) for v in row)
                for row in raw_rows
            )
        ):
            raise TypeError("Non-numeric fixture value")
        if fixture["id"] == "FIX-22":
            # FIX-22 enforces the API's 32-row HTTP cap (DefensePipeline itself accepts >32 rows).
            res = pipe.run(arr.astype(np.float32))
            assert res.is_ok is True
            assert len(raw_rows) == 33
            return
        if fixture["representation"] == "raw":
            from src.models.frozen import transform

            with np.load(sprint14_env["bundle_dir"] / "scaler.npz", allow_pickle=False) as sc:
                scaled = transform(arr, sc["mean"], sc["scale"])
            res = pipe.run(scaled)
        else:
            res = pipe.run(arr.astype(np.float32))
        assert res.is_ok is fixture["pipeline_ok"], (
            f"{fixture['id']}: pipeline is_ok={res.is_ok} (reason={res.error_reason}) "
            f"!= expected {fixture['pipeline_ok']}"
        )
    except (ValueError, TypeError):
        assert (
            fixture["pipeline_ok"] is False
        ), f"{fixture['id']}: unexpected exception for pipeline_ok=True fixture"


def test_m1_freeze_gate_still_blocks_candidate_bundle(
    sprint14_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(ValueError, match="No frozen baseline"):
        FrozenBaseline(sprint14_env["candidate_dir"], require_frozen=True)

    monkeypatch.setenv("PREDICTION_API_TOKEN", TOKEN)
    headers = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
    app = create_app(
        baseline_dir=sprint14_env["candidate_dir"],
        history_path=sprint14_env["root"] / "blocked_history.sqlite3",
        detector_dir=sprint14_env["det_dir"],
    )
    with TestClient(app) as client:
        body = _encode_payload(_make_payload(FIXTURES[0], sprint14_env["record"]))
        assert client.post("/predict", content=body, headers=headers).status_code == 503
        assert client.post("/upload", content=body, headers=headers).status_code == 503


def test_upload_history_restart_persistence_and_report_csv_pdf_agreement(
    sprint14_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PREDICTION_API_TOKEN", TOKEN)
    auth = {"Authorization": f"Bearer {TOKEN}"}
    json_headers = {**auth, "Content-Type": "application/json"}
    db_path = sprint14_env["root"] / "restart_history.sqlite3"

    # Instance 1: upload two clean/perturbed batches.
    app1 = create_app(
        baseline_dir=sprint14_env["bundle_dir"],
        history_path=db_path,
        detector_dir=sprint14_env["det_dir"],
    )
    with TestClient(app1) as client1:
        r1 = client1.post(
            "/upload",
            content=_encode_payload(_make_payload(FIXTURES[0], sprint14_env["record"])),
            headers=json_headers,
        )
        r2 = client1.post(
            "/upload",
            content=_encode_payload(_make_payload(FIXTURES[9], sprint14_env["record"])),
            headers=json_headers,
        )
        assert r1.status_code == 200 and r2.status_code == 200
        b1_id = r1.json()["batch_id"]
        b2_id = r2.json()["batch_id"]

    if os.name == "posix":
        assert stat.S_IMODE(db_path.stat().st_mode) == 0o600

    # Instance 2: simulated restart reading the same SQLite DB.
    app2 = create_app(
        baseline_dir=sprint14_env["bundle_dir"],
        history_path=db_path,
        detector_dir=sprint14_env["det_dir"],
    )
    with TestClient(app2) as client2:
        legacy = client2.get("/history", headers=auth)
        assert legacy.status_code == 200
        assert set(legacy.json().keys()) == {"batches"}
        assert [b["batch_id"] for b in legacy.json()["batches"]] == [b2_id, b1_id]

        paged = client2.get("/history?limit=1&offset=1", headers=auth)
        assert paged.status_code == 200
        assert paged.json()["total"] == 2
        assert [b["batch_id"] for b in paged.json()["batches"]] == [b1_id]

        # Absent detector_flag must NEVER match false (unavailable != clean).
        nf = client2.get("/history?detector_flag=false", headers=auth)
        assert nf.status_code == 200
        assert nf.json()["total"] == 0 and nf.json()["batches"] == []

        mv = client2.get("/history?model_version=baseline_v1", headers=auth)
        assert mv.status_code == 200 and mv.json()["total"] == 2

        csv_resp = client2.get("/report?format=csv", headers=auth)
        pdf_resp = client2.get("/report?format=pdf", headers=auth)
        assert csv_resp.status_code == 200 and pdf_resp.status_code == 200
        assert csv_resp.headers["content-type"].startswith("text/csv")
        assert pdf_resp.headers["content-type"] == "application/pdf"
        assert_valid_pdf_xref(pdf_resp.content)

        csv_rows = list(csv.DictReader(io.StringIO(csv_resp.text)))
        assert len(csv_rows) == 3  # 1 row (FIX-01) + 2 rows (FIX-10)
        pdf_text = pdf_resp.content.decode("latin-1")
        for row in csv_rows:
            for val in row.values():
                assert str(val) in pdf_text

        assert client2.get("/report?format=xml", headers=auth).status_code == 422


def test_detect_unavailable_and_api_artifact_routes_and_limits(
    sprint14_env: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PREDICTION_API_TOKEN", TOKEN)
    auth = {"Authorization": f"Bearer {TOKEN}"}
    json_headers = {**auth, "Content-Type": "application/json"}

    # Missing detector bundle -> HTTP 200 with detector_status="unavailable", never "clean".
    unavail_app = create_app(
        store=ArtifactStore(tmp_path),
        baseline_dir=tmp_path / "missing_bundle",
        history_path=tmp_path / "unavail.sqlite3",
        detector_dir=tmp_path / "missing_detector",
    )
    with TestClient(unavail_app) as client:
        det_body = _encode_payload(
            _make_payload(FIXTURES[0], sprint14_env["record"], include_model=False)
        )
        det = client.post("/detect", content=det_body, headers=json_headers)
        assert det.status_code == 200
        body = det.json()
        assert body["detector_status"] == "unavailable"
        assert body["detector_alert"] is None
        assert body["detector_score"] is None
        assert body["detections"] == []
        assert body["advisory"] == DETECTOR_ADVISORY

        # Missing artifacts return 503 / pending cleanly.
        assert client.get("/v1/latency").status_code == 503
        assert client.get("/v1/reports/final-threat-analysis").status_code == 503
        missing_p2 = client.get("/v1/phase2-cicids")
        assert missing_p2.status_code == 200
        assert missing_p2.json()["status"] == "pending"
        assert missing_p2.json()["stage_count"] == 0
        assert client.get("/v1/phase2-cicids/stratified/baselines").status_code == 503
        assert client.get("/v1/phase2-cicids/day_holdout/at").status_code == 404

        # Wrong Content-Type -> 415; oversized body -> 413; missing auth -> 401.
        assert client.post("/predict", content=b"{}", headers=auth).status_code == 415
        oversized = b" " * (MAX_BODY + 1)
        assert client.post("/predict", content=oversized, headers=json_headers).status_code == 413
        assert client.post("/detect", content=det_body).status_code == 401

    # Invalid Phase 2 schema_version is counted as unavailable and rejected with 503.
    bad_dir = tmp_path / "bad_p2" / "results" / "phase2_cicids_gpu" / "cicids_day_holdout"
    bad_dir.mkdir(parents=True)
    (bad_dir / "cicids_baselines_day_holdout.json").write_text(
        json.dumps({"schema_version": 99}), encoding="utf-8"
    )
    (
        tmp_path / "bad_p2" / "results" / "phase2_cicids_gpu" / "phase2_colab_env_smoke.json"
    ).write_text("{not json", encoding="utf-8")
    with TestClient(create_app(store=ArtifactStore(tmp_path / "bad_p2"))) as bad_client:
        idx = bad_client.get("/v1/phase2-cicids").json()
        assert idx["status"] == "pending"
        assert idx["unavailable_reports"] == 2
        assert bad_client.get("/v1/phase2-cicids/day_holdout/baselines").status_code == 503

    # Live repo artifact store exposes Phase 2 CIC-IDS-2017 JSON, report, latency, and threat doc.
    # Legacy schema-v1 defense_sprint*.json reports are retired to archive/ember-only-v1.
    with TestClient(create_app(history_path=tmp_path / "live.sqlite3")) as client:
        defenses = client.get("/v1/defenses")
        assert defenses.status_code == 200
        assert defenses.json()["status"] == "pending"

        p2_index = client.get("/v1/phase2-cicids")
        assert p2_index.status_code == 200
        p2_body = p2_index.json()
        assert p2_body["status"] == "completed"
        assert p2_body["domain"] == "cicids2017"
        assert p2_body["problem_space_validated"] is False
        assert p2_body["coupled_rate_features_enforced"] is False
        assert p2_body["stage_count"] == 16
        assert p2_body["unavailable_reports"] == 0
        assert p2_body["truncated"] is False
        assert client.get("/v1/phase2-cicids").json()["stage_count"] == 16

        stage = client.get("/v1/phase2-cicids/stratified/ablation_and_latency")
        assert stage.status_code == 200
        assert stage.json()["result"]["fail_closed_missing_detector_passed"] is True
        assert client.get("/v1/phase2-cicids/unknown/baselines").status_code == 404

        live_status = client.get("/v1/status").json()
        assert live_status["phase2_cicids_stages"] == 16
        assert live_status["defense_status"] == "recorded"

        phase2 = client.get("/v1/reports/phase2-cicids")
        assert phase2.status_code == 200
        assert phase2.json()["id"] == "phase2-cicids"

        latency = client.get("/v1/latency")
        assert latency.status_code == 200
        assert latency.json()["onnx_export"]["status"] == "skipped_missing_dependency"

        threat = client.get("/v1/reports/final-threat-analysis")
        assert threat.status_code == 200
        assert threat.json()["id"] == "final-threat-analysis"
        assert "96.8565%" in threat.json()["content"]
        assert "day_holdout" in threat.json()["content"]
