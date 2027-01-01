"""FastAPI research artifacts and gated feature prediction.

Establishes the HTTP security baseline all endpoints inherit: validated Host
headers, no-store JSON responses, and standard browser security headers.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from src.config import ROOT
from src.evaluation.artifacts import ArtifactStore
from starlette.middleware.trustedhost import TrustedHostMiddleware

from api.artifacts import artifact_router
from api.prediction import prediction_router

if not logging.getLogger().handlers:
    logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DEFAULT_ALLOWED_HOSTS = ("localhost", "127.0.0.1", "api", "testserver")
DOC_PATHS = ("/docs", "/redoc")
_TRUTHY = {"1", "true", "yes", "on"}
_DASHBOARD_DIR = ROOT / "dashboard" / "web"
_LOCAL_ASSET_RE = re.compile(
    r'(?P<attr>\b(?:href|src))="(?P<name>(?:assets/)?[a-zA-Z0-9._-]+\.(?:css|js|png|webp|svg))"'
)
_ASSET_HASH_CACHE: dict[str, tuple[int, int, str]] = {}


def _asset_version(name: str) -> str | None:
    """Return an 8-char SHA-256 tag for a local dashboard asset."""
    root = _DASHBOARD_DIR.resolve()
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        return None
    try:
        stat = path.stat()
    except OSError:
        return None
    cached = _ASSET_HASH_CACHE.get(name)
    if cached and cached[0] == stat.st_mtime_ns and cached[1] == stat.st_size:
        return cached[2]
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:8]
    _ASSET_HASH_CACHE[name] = (stat.st_mtime_ns, stat.st_size, digest)
    return digest


def _version_dashboard_html(body: bytes) -> bytes:
    """Append ``?v=<hash>`` to local CSS/JS links so cached assets never go stale."""

    def _replace(match: re.Match[str]) -> str:
        name = match.group("name")
        version = _asset_version(name)
        if not version:
            return match.group(0)
        return f'{match.group("attr")}="{name}?v={version}"'

    return _LOCAL_ASSET_RE.sub(_replace, body.decode("utf-8")).encode("utf-8")


_FALSEY = {"0", "false", "no", "off"}


def _env_flag(name: str, *, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in _TRUTHY:
        return True
    if value in _FALSEY:
        return False
    logger.warning("ignoring invalid boolean value for %s", name)
    return default


def _allowed_hosts() -> list[str]:
    raw = os.getenv("API_ALLOWED_HOSTS", "")
    hosts = [host.strip() for host in raw.split(",") if host.strip()]
    if not hosts:
        return list(DEFAULT_ALLOWED_HOSTS)
    if "*" in hosts:
        logger.warning("API_ALLOWED_HOSTS contains '*'; Host header validation is disabled")
    return hosts


def health() -> dict[str, str]:
    """Liveness probe used by CI and local smoke checks."""
    return {"status": "ok"}


def root() -> dict[str, str]:
    """Return a short service message; use /health for the liveness probe."""
    return {"message": "Adversarial-Resilient Security Models API. See /health and /dashboard/."}


def _is_docs_request(path: str) -> bool:
    return path in DOC_PATHS or path.startswith("/docs/")


def _add_security_headers(response: Response, *, docs_request: bool, https: bool) -> None:
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    if not docs_request:
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
    if https:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=63072000; includeSubDomains"
        )


async def _unhandled_exception(request: Request, exc: Exception) -> Response:
    """Return a generic 500 response that still carries the security headers.

    Exception handlers run outside the normal HTTP middleware stack, so the
    headers have to be applied here as well. Exception details are logged, not
    returned to the client.
    """
    safe_path = re.sub(r"[\x00-\x1f\x7f]+", " ", request.url.path)
    logger.exception("unhandled error while serving %s", safe_path)
    response = JSONResponse({"detail": "Internal server error"}, status_code=500)
    _add_security_headers(response, docs_request=False, https=request.url.scheme == "https")
    return response


def create_app(
    store: ArtifactStore | None = None,
    *,
    baseline_dir=None,
    history_path=None,
    detector_dir=None,
) -> FastAPI:
    """Build the API app from environment settings (factory is test-friendly)."""
    docs_enabled = _env_flag("API_DOCS_ENABLED", default=True)
    app = FastAPI(
        title="Adversarial-Resilient API",
        version="1.0.0",
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=_allowed_hosts())
    app.add_api_route("/health", health, methods=["GET"], summary="Liveness probe")
    app.add_api_route("/", root, methods=["GET"], summary="Service message")
    app.include_router(artifact_router(store or ArtifactStore()))
    prediction_options = {}
    if baseline_dir is not None:
        prediction_options["bundle_dir"] = baseline_dir
    if history_path is not None:
        prediction_options["history_path"] = history_path
    if detector_dir is not None:
        prediction_options["detector_dir"] = detector_dir
    app.include_router(prediction_router(**prediction_options))
    app.mount("/dashboard", StaticFiles(directory=_DASHBOARD_DIR, html=True), name="dashboard")

    @app.middleware("http")
    async def security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        if (
            request.method == "GET"
            and request.url.path.startswith("/dashboard/")
            and request.url.path.endswith(("/", ".html"))
            and response.status_code == 200
            and response.headers.get("content-type", "").startswith("text/html")
        ):
            chunks = [chunk async for chunk in response.body_iterator]
            body = _version_dashboard_html(b"".join(chunks))
            new_response = Response(
                content=body,
                status_code=response.status_code,
                media_type=response.media_type,
            )
            new_response.raw_headers = [
                (k, v)
                for k, v in response.raw_headers
                if k.lower() not in {b"content-length", b"etag"}
            ] + [(b"content-length", str(len(body)).encode("latin-1"))]
            response = new_response
        _add_security_headers(
            response,
            docs_request=(
                docs_enabled
                and response.status_code == 200
                and _is_docs_request(request.scope.get("path", ""))
            ),
            https=request.url.scheme == "https",
        )
        if request.url.path.startswith("/dashboard/"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; script-src 'self'; style-src 'self'; "
                "connect-src 'self'; img-src 'self' data:; font-src 'self'; "
                "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
            )
            if response.status_code == 200 and not request.url.path.endswith(("/", ".html")):
                response.headers["Cache-Control"] = "public, max-age=3600"
        return response

    app.add_exception_handler(Exception, _unhandled_exception)
    return app


app = create_app()
