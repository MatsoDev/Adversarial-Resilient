"""HTML delivery must work without weakening JSON API protections."""

import os
import re
import subprocess
import sys

from api.main import create_app
from fastapi.testclient import TestClient


def test_dashboard_can_start_and_serve_without_importing_torch():
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys

from api.main import app
from fastapi.testclient import TestClient

with TestClient(app) as client:
    assert client.get("/health").status_code == 200
    assert client.get("/dashboard/").status_code == 200
assert "torch" not in sys.modules
""",
        ],
        env={**os.environ, "API_ALLOWED_HOSTS": "testserver"},
        check=True,
    )


def test_dashboard_html_and_assets_keep_separate_csp():
    client = TestClient(create_app())
    page = client.get("/dashboard/")
    assert page.status_code == 200
    assert 'class="official-logo"' in page.text
    assert re.search(r'src="arsm-logo\.png\?v=[0-9a-f]{8}"', page.text)
    assert 'alt="ARSM — Adversarial-Resilient Security Models"' in page.text
    logo = client.get("/dashboard/arsm-logo.png")
    assert logo.status_code == 200
    assert logo.headers["content-type"].startswith("image/png")
    assert logo.content.startswith(b"\x89PNG\r\n\x1a\n")
    assert "script-src 'self'" in page.headers["content-security-policy"]
    assert "unsafe-inline" not in page.headers["content-security-policy"]
    assert "default-src 'none'" in client.get("/v1/runs").headers["content-security-policy"]
    assert 'lang="en" dir="ltr"' in page.text
    research = client.get("/dashboard/research.html")
    assert 'id="prediction-rows"' in research.text
    assert 'id="prediction-token" type="password"' in research.text
    for html in (
        page.text,
        research.text,
        client.get("/dashboard/attacks.html").text,
        client.get("/dashboard/defenses.html").text,
    ):
        assert re.search(r'src="release\.js\?v=[0-9a-f]{8}"', html)
        assert re.search(r'src="locale\.js\?v=[0-9a-f]{8}"', html)
        assert "data-release" in html
        assert 'href="defenses.html"' in html
    for name in [
        "styles.css",
        "theme.css",
        "viz.css",
        "viz-engine.js",
        "app.js",
        "prediction.js",
        "journey.js",
        "journey.css",
        "defenses.js",
        "defenses.css",
        "release.js",
    ]:
        assert client.get("/dashboard/" + name).status_code == 200
    assert client.get("/dashboard/missing.html").status_code == 404


DASHBOARD_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; "
    "connect-src 'self'; img-src 'self' data:; font-src 'self'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)


def test_dashboard_pages_serve_locally_with_strict_csp_and_no_illustrations():
    client = TestClient(create_app())
    for route in (
        "/dashboard/",
        "/dashboard/attacks.html",
        "/dashboard/transfer.html",
        "/dashboard/defenses.html",
        "/dashboard/research.html",
        "/dashboard/training-demo.html",
    ):
        page = client.get(route)
        assert page.status_code == 200
        assert page.headers["content-security-policy"] == DASHBOARD_CSP
        assert "unsafe-inline" not in page.headers["content-security-policy"]
        references = re.findall(r'(?:src|href)="([^"]+)"', page.text)
        assert not [
            ref for ref in references if ref.startswith(("http:", "https:", "//", "data:", "/"))
        ]
        bare_refs = [ref.split("?", 1)[0] for ref in references]
        assert "visuals.css" not in bare_refs
        assert "viz.css" in bare_refs
        assert "viz-engine.js" in bare_refs
        assert any(re.fullmatch(r"theme\.css\?v=[0-9a-f]{8}", ref) for ref in references)
        assert any(re.fullmatch(r"viz\.css\?v=[0-9a-f]{8}", ref) for ref in references)
        assert any(re.fullmatch(r"viz-engine\.js\?v=[0-9a-f]{8}", ref) for ref in references)
        assert not [ref for ref in bare_refs if ref.startswith("assets/")]
    assert client.get("/dashboard/visuals.css").status_code == 404
    assert client.get("/dashboard/assets/missing.webp").status_code == 404
