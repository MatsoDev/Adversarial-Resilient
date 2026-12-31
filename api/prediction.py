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

from fastapi import APIRouter, HTTPException, Request, Security
from fastapi.responses import Response
from fastapi.security import HTTPBearer
from pydantic import BaseModel, ConfigDict, FailFast, Field, StrictFloat, StrictInt
from src.config import FROZEN_BASELINE_DIR, PREDICTION_HISTORY_PATH
from src.evaluation.prediction_history import PredictionHistory
from starlette.concurrency import run_in_threadpool

logger = logging.getLogger(__name__)
MAX_BODY = 2 * 1024 * 1024
BODY_TIMEOUT_SECONDS = 15
FAILURE_BACKOFF_SECONDS = 1.0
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


def _parse_prediction_body(raw: bytes) -> PredictionInput:
    return PredictionInput.model_validate(json.loads(raw))


_PREDICTION_OPENAPI_EXTRA = {
    "requestBody": {
        "required": True,
        "content": {"application/json": {"schema": PredictionInput.model_json_schema()}},
    }
}


def prediction_router(
    bundle_dir: Path = FROZEN_BASELINE_DIR, *, history_path=PREDICTION_HISTORY_PATH
):
    router = APIRouter()
    model = None
    last_failure: float | None = None
    model_lock = threading.Lock()
    clients_lock = threading.Lock()
    clients = OrderedDict()
    history = PredictionHistory(history_path)

    def authorize(request):
        token = os.getenv("PREDICTION_API_TOKEN", "")
        if len(token) < 32 or token != token.strip() or not token.strip():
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

    async def _run_prediction(request: Request):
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
        try:
            payload = await run_in_threadpool(_parse_prediction_body, bytes(body))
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
        response_model=HistoryListResponse,
        dependencies=[Security(_bearer_scheme)],
    )
    def list_history(request: Request):
        authorize(request)
        return {"batches": history_call(history.list)}

    @router.get("/report", dependencies=[Security(_bearer_scheme)])
    def report(request: Request):
        authorize(request)
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        fields = (
            "batch_id",
            "recorded_at",
            "representation",
            "model_version",
            "preprocessing_id",
            "feature_schema_sha256",
            "threshold",
        )
        writer.writerow(
            tuple(
                _csv_safe(value) for value in (*fields, "row", "label", "score", "detector_status")
            )
        )
        for batch in history_call(history.list):
            for index, prediction in enumerate(batch["predictions"], 1):
                writer.writerow(
                    tuple(
                        _csv_safe(value)
                        for value in (
                            *(batch[field] for field in fields),
                            index,
                            prediction["label"],
                            prediction["score"],
                            "unavailable",
                        )
                    )
                )
        return Response(
            output.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="prediction-history.csv"'},
        )

    return router
