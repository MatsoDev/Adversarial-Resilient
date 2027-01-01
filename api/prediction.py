"""Bounded authenticated feature inference and local batch history."""

from __future__ import annotations

import asyncio
import csv
import hmac
import io
import json
import logging
import math
import os
import re
import sqlite3
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Security
from fastapi.responses import Response
from fastapi.security import HTTPBearer
from pydantic import BaseModel, ConfigDict, FailFast, Field, StrictFloat, StrictInt
from src.config import FROZEN_BASELINE_DIR, PREDICTION_HISTORY_PATH, SPRINT11_MODELS_DIR
from src.evaluation.pdf_report import (
    CSV_HEADERS,
    build_prediction_report_pdf,
    history_report_rows,
)
from src.evaluation.prediction_history import HISTORY_LIMIT, PredictionHistory
from starlette.concurrency import run_in_threadpool

logger = logging.getLogger(__name__)
MAX_BODY = 2 * 1024 * 1024
BODY_TIMEOUT_SECONDS = 15
FAILURE_BACKOFF_SECONDS = 1.0
DETECTOR_ADVISORY = "An adversarial alert does not prove malware."
_CSV_FORMULA_PREFIX = re.compile(r"^[\s\ufeff]*[=+@-]|^[\r\n\t]")
_bearer_scheme = HTTPBearer(auto_error=False)


def _csv_safe(value) -> str:
    text = "" if value is None else str(value)
    return "'" + text if _CSV_FORMULA_PREFIX.match(text) else text


FeatureRow = Annotated[
    list[StrictFloat | StrictInt], Field(min_length=2381, max_length=2381), FailFast()
]


class PredictionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    model_version: Literal["baseline_v1"]
    representation: Literal["raw", "scaled"]
    preprocessing_id: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    feature_schema_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    rows: Annotated[list[FeatureRow], Field(min_length=1, max_length=32), FailFast()]


class DetectInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    model_version: str | None = Field(default=None, min_length=1, max_length=64)
    representation: Literal["raw", "scaled"]
    preprocessing_id: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    feature_schema_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]{64}$")
    rows: Annotated[list[FeatureRow], Field(min_length=1, max_length=32), FailFast()]


class DetectionItem(BaseModel):
    score: float
    alert: bool


class DetectResponse(BaseModel):
    sanitizer_version: str | None
    sanitizer_summary: dict[str, Any] | None
    detector_version: str | None
    detector_status: Literal["available", "unavailable"]
    detector_score: float | None
    detector_threshold: float | None
    detector_alert: bool | None
    detections: list[DetectionItem]
    latency_ms: float
    advisory: str


class PredictionItem(BaseModel):
    label: int
    score: float


class PredictionResponse(BaseModel):
    model_version: str
    score_type: str
    threshold: float
    preprocessing_id: str
    feature_schema_sha256: str
    predictions: list[PredictionItem]
    latency_ms: float


class UploadBatchResponse(BaseModel):
    batch_id: int
    recorded_at: str
    representation: str
    model_version: str
    preprocessing_id: str
    feature_schema_sha256: str
    threshold: float
    detector_status: str | None = None
    detector_version: str | None = None
    detector_score: float | None = None
    detector_threshold: float | None = None
    detector_flag: bool | None = None
    sanitizer_version: str | None = None
    predictions: list[PredictionItem]


class BaselineMetadataResponse(BaseModel):
    model_version: str
    status: str
    dataset: str
    feature_count: int
    feature_schema_sha256: str
    preprocessing_sha256: str
    preprocessing: str
    test_metrics: dict[str, Any]
    test_operating_point: dict[str, Any]
    manifest_sha256: str
    generated_at: str


class HistoryListResponse(BaseModel):
    batches: list[UploadBatchResponse]


class HistoryPageResponse(HistoryListResponse):
    total: int
    limit: int
    offset: int


def _parse_prediction_body(raw: bytes) -> PredictionInput:
    return PredictionInput.model_validate(json.loads(raw))


def _parse_detect_body(raw: bytes) -> DetectInput:
    return DetectInput.model_validate(json.loads(raw))


_PREDICTION_OPENAPI_EXTRA = {
    "requestBody": {
        "required": True,
        "content": {"application/json": {"schema": PredictionInput.model_json_schema()}},
    }
}

_DETECT_OPENAPI_EXTRA = {
    "requestBody": {
        "required": True,
        "content": {"application/json": {"schema": DetectInput.model_json_schema()}},
    }
}


def prediction_router(
    bundle_dir: Path = FROZEN_BASELINE_DIR,
    *,
    history_path=PREDICTION_HISTORY_PATH,
    detector_dir: Path = SPRINT11_MODELS_DIR,
):
    router = APIRouter()
    model = None
    last_failure: float | None = None
    model_lock = threading.Lock()
    detector_bundle = None
    detector_last_failure: float | None = None
    detector_lock = threading.Lock()
    clients_lock = threading.Lock()
    clients = OrderedDict()
    history = PredictionHistory(history_path)

    def authorize(request: Request):
        token = os.getenv("PREDICTION_API_TOKEN", "")
        if len(token) < 32 or any(ch.isspace() for ch in token):
            raise HTTPException(503, "Prediction is disabled")
        if not hmac.compare_digest(
            request.headers.get("authorization", "").encode(), ("Bearer " + token).encode()
        ):
            raise HTTPException(
                401, "Prediction authorization required", headers={"WWW-Authenticate": "Bearer"}
            )
        # Trust the actual socket peer, never spoofable forwarding headers.
        peer = request.client.host if request.client else "unknown"
        now = time.monotonic()
        with clients_lock:
            start, count = clients.pop(peer, (now, 0))
            if now - start >= 60:
                start, count = now, 0
            clients[peer] = (start, count + 1)
            if len(clients) > 1024:
                clients.popitem(last=False)
        if count >= 30:
            retry_after = str(max(1, math.ceil(60 - (now - start))))
            raise HTTPException(
                429,
                "Prediction query budget exceeded",
                headers={"Retry-After": retry_after},
            )

    def get_model():
        nonlocal model, last_failure
        with model_lock:
            if model is None:
                now = time.monotonic()
                if last_failure is not None and now - last_failure < FAILURE_BACKOFF_SECONDS:
                    raise HTTPException(503, "Frozen baseline unavailable")
                try:
                    from src.models.frozen import FrozenBaseline

                    model = FrozenBaseline(bundle_dir)
                    last_failure = None
                except Exception:
                    last_failure = now
                    logger.exception("Frozen baseline unavailable")
                    raise HTTPException(503, "Frozen baseline unavailable") from None
        return model

    @router.get(
        "/v1/baseline",
        response_model=BaselineMetadataResponse,
        dependencies=[Security(_bearer_scheme)],
    )
    def metadata(request: Request):
        authorize(request)
        record = get_model().record
        try:
            return {
                key: record[key]
                for key in (
                    "model_version",
                    "status",
                    "dataset",
                    "feature_count",
                    "feature_schema_sha256",
                    "preprocessing_sha256",
                    "preprocessing",
                    "test_metrics",
                    "test_operating_point",
                    "manifest_sha256",
                    "generated_at",
                )
            }
        except KeyError:
            logger.exception("Frozen baseline metadata missing required key")
            raise HTTPException(503, "Frozen baseline unavailable") from None

    def get_detector():
        nonlocal detector_bundle, detector_last_failure
        with detector_lock:
            if detector_bundle is None:
                now = time.monotonic()
                if (
                    detector_last_failure is not None
                    and now - detector_last_failure < FAILURE_BACKOFF_SECONDS
                ):
                    return None
                try:
                    import hashlib

                    import numpy as np
                    from src.data.preprocessing import sha256_file
                    from src.defenses.detector import AdversarialDetector
                    from src.defenses.sanitizer import InputSanitizer
                    from src.models.frozen import BUNDLE_FILES, PREPROCESSING

                    root = Path(detector_dir).resolve()
                    sanitizer, san_rec = InputSanitizer.load(root / "sanitizer")
                    detector, det_rec = AdversarialDetector.load(root / "detector")
                    if detector.config.feature_mode != "sanitizer_only":
                        raise ValueError("API detector must use sanitizer_only feature_mode")
                    expected_san_sha = det_rec.get("sanitizer_manifest_sha256")
                    if expected_san_sha is not None:
                        actual_san_sha = sha256_file(root / "sanitizer" / "sanitizer.json")
                        if actual_san_sha != expected_san_sha:
                            raise ValueError("Sanitizer manifest hash mismatch")
                    mean, scale = None, None
                    scaler_path = (root / BUNDLE_FILES["scaler"]).resolve()
                    if (
                        scaler_path.is_relative_to(root)
                        and scaler_path.is_file()
                        and scaler_path.stat().st_size <= 16 * 1024 * 1024
                    ):
                        scaler_sha = sha256_file(scaler_path)
                        expected_prep = det_rec.get("preprocessing_sha256")
                        computed_prep = hashlib.sha256(
                            (PREPROCESSING + scaler_sha).encode()
                        ).hexdigest()
                        if expected_prep is not None and computed_prep != expected_prep:
                            raise ValueError("Detector scaler preprocessing hash mismatch")
                        with np.load(scaler_path, allow_pickle=False) as sc:
                            m = np.asarray(sc["mean"], dtype=np.float64)
                            s = np.asarray(sc["scale"], dtype=np.float64)
                            if (
                                m.shape != (sanitizer.feature_count,)
                                or s.shape != (sanitizer.feature_count,)
                                or not np.isfinite(m).all()
                                or not np.isfinite(s).all()
                                or np.any(s <= 0)
                            ):
                                raise ValueError("Invalid detector scaler arrays")
                            mean, scale = m.copy(), s.copy()
                    detector_bundle = (sanitizer, san_rec, detector, det_rec, mean, scale)
                    detector_last_failure = None
                except Exception:
                    detector_last_failure = now
                    logger.warning("Adversarial detector bundle unavailable")
                    return None
        return detector_bundle

    async def _read_authorized_json(request: Request) -> bytes:
        authorize(request)
        if (
            request.headers.get("content-type", "").split(";")[0].strip().lower()
            != "application/json"
        ):
            raise HTTPException(415, "Expected application/json")
        content_length = request.headers.get("content-length")
        if content_length is not None:
            raw_length = content_length.strip()
            if raw_length.isascii() and raw_length.isdigit() and int(raw_length) > MAX_BODY:
                raise HTTPException(413, "Prediction request too large")
        body = bytearray()
        try:
            async with asyncio.timeout(BODY_TIMEOUT_SECONDS):
                async for chunk in request.stream():
                    if len(body) + len(chunk) > MAX_BODY:
                        raise HTTPException(413, "Prediction request too large")
                    body.extend(chunk)
        except TimeoutError:
            raise HTTPException(408, "Prediction request body timed out") from None
        return bytes(body)

    async def _run_prediction(request: Request):
        body = await _read_authorized_json(request)
        try:
            payload = await run_in_threadpool(_parse_prediction_body, body)
        except (ValueError, RecursionError):
            raise HTTPException(422, "Invalid feature prediction request") from None
        baseline = await run_in_threadpool(get_model)
        try:
            result = await run_in_threadpool(
                baseline.predict,
                payload.rows,
                representation=payload.representation,
                preprocessing_id=payload.preprocessing_id,
                schema_id=payload.feature_schema_sha256,
            )
        except (ValueError, OverflowError):
            raise HTTPException(422, "Invalid features or schema/preprocessing identity") from None
        return payload, result

    def _run_detect_sync(payload: DetectInput, bundle) -> dict[str, Any]:
        import numpy as np
        from src.defenses.sanitizer import InputSanitizer
        from src.models.frozen import transform

        started = time.perf_counter()
        arr = np.asarray(payload.rows, dtype=np.float64)
        bound = 1e30 if payload.representation == "raw" else 1e6
        if not np.isfinite(arr).all() or np.max(np.abs(arr)) > bound:
            raise ValueError("Features outside finite numerical bounds")

        if bundle is None:
            return {
                "sanitizer_version": None,
                "sanitizer_summary": None,
                "detector_version": None,
                "detector_status": "unavailable",
                "detector_score": None,
                "detector_threshold": None,
                "detector_alert": None,
                "detections": [],
                "latency_ms": round((time.perf_counter() - started) * 1000.0, 3),
                "advisory": DETECTOR_ADVISORY,
            }

        sanitizer, _san_rec, detector, det_rec, mean, scale = bundle
        expected_prep = det_rec.get("preprocessing_sha256")
        if expected_prep is not None and not hmac.compare_digest(
            payload.preprocessing_id, str(expected_prep)
        ):
            raise ValueError("Preprocessing identity mismatch")
        expected_schema = det_rec.get("feature_schema_sha256")
        if expected_schema is not None and not hmac.compare_digest(
            payload.feature_schema_sha256, str(expected_schema)
        ):
            raise ValueError("Feature schema mismatch")

        if payload.representation == "raw":
            if mean is None or scale is None:
                return {
                    "sanitizer_version": None,
                    "sanitizer_summary": None,
                    "detector_version": None,
                    "detector_status": "unavailable",
                    "detector_score": None,
                    "detector_threshold": None,
                    "detector_alert": None,
                    "detections": [],
                    "latency_ms": round((time.perf_counter() - started) * 1000.0, 3),
                    "advisory": DETECTOR_ADVISORY,
                }
            X_scaled = transform(arr, mean, scale)
        else:
            X_scaled = arr.astype(np.float32)

        X_san = sanitizer.transform(X_scaled)
        summary = InputSanitizer.summary(X_scaled, X_san)
        det_out = detector.detect(X_scaled, sanitizer=sanitizer)
        return {
            "sanitizer_version": sanitizer.version,
            "sanitizer_summary": summary,
            "detector_version": det_out["detector_version"],
            "detector_status": det_out["detector_status"],
            "detector_score": det_out["detector_score"],
            "detector_threshold": det_out["detector_threshold"],
            "detector_alert": det_out["detector_alert"],
            "detections": det_out["detections"],
            "latency_ms": round((time.perf_counter() - started) * 1000.0, 3),
            "advisory": det_out["advisory"],
        }

    @router.post(
        "/detect",
        response_model=DetectResponse,
        openapi_extra=_DETECT_OPENAPI_EXTRA,
        dependencies=[Security(_bearer_scheme)],
    )
    async def detect(request: Request):
        body = await _read_authorized_json(request)
        try:
            payload = await run_in_threadpool(_parse_detect_body, body)
        except (ValueError, RecursionError):
            raise HTTPException(422, "Invalid adversarial detection request") from None
        bundle = await run_in_threadpool(get_detector)
        try:
            return await run_in_threadpool(_run_detect_sync, payload, bundle)
        except (ValueError, OverflowError):
            raise HTTPException(422, "Invalid features or schema/preprocessing identity") from None

    @router.post(
        "/predict",
        response_model=PredictionResponse,
        openapi_extra=_PREDICTION_OPENAPI_EXTRA,
        dependencies=[Security(_bearer_scheme)],
    )
    async def predict(request: Request):
        _, result = await _run_prediction(request)
        return result

    @router.post(
        "/upload",
        response_model=UploadBatchResponse,
        openapi_extra=_PREDICTION_OPENAPI_EXTRA,
        dependencies=[Security(_bearer_scheme)],
    )
    async def upload(request: Request):
        payload, result = await _run_prediction(request)
        return await run_in_threadpool(history_call, history.append, result, payload.representation)

    def history_call(operation, *args):
        try:
            return operation(*args)
        except (OSError, sqlite3.Error, ValueError, KeyError):
            logger.exception("Prediction history unavailable")
            raise HTTPException(503, "Prediction history unavailable") from None

    @router.get(
        "/history",
        response_model=HistoryListResponse | HistoryPageResponse,
        dependencies=[Security(_bearer_scheme), Depends(authorize)],
    )
    def list_history(
        limit: Annotated[int | None, Query(ge=1, le=HISTORY_LIMIT)] = None,
        offset: Annotated[int | None, Query(ge=0)] = None,
        model_version: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
        detector_flag: Annotated[bool | None, Query()] = None,
    ):
        if limit is None and offset is None and model_version is None and detector_flag is None:
            return HistoryListResponse(batches=history_call(history.list))
        eff_limit = HISTORY_LIMIT if limit is None else limit
        eff_offset = 0 if offset is None else offset
        batches, total = history_call(
            lambda: history.query(
                limit=eff_limit,
                offset=eff_offset,
                model_version=model_version,
                detector_flag=detector_flag,
            )
        )
        return HistoryPageResponse(batches=batches, total=total, limit=eff_limit, offset=eff_offset)

    @router.get("/report", dependencies=[Security(_bearer_scheme), Depends(authorize)])
    def report(
        report_format: Annotated[Literal["csv", "pdf"], Query(alias="format")] = "csv",
    ):
        batches = history_call(history.list)
        if report_format == "pdf":
            pdf_bytes = build_prediction_report_pdf(batches)
            return Response(
                pdf_bytes,
                media_type="application/pdf",
                headers={"Content-Disposition": 'attachment; filename="prediction_report.pdf"'},
            )
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(tuple(_csv_safe(value) for value in CSV_HEADERS))
        for row in history_report_rows(batches):
            writer.writerow(tuple(_csv_safe(value) for value in row))
        return Response(
            output.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="prediction-history.csv"'},
        )

    return router
