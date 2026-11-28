"""Regression tests for the vault-ocr FastAPI service (../app.py).

Covers the NX-02 audit fix (2026-07-10):
  - requirements.txt pins python-multipart / Pillow above the versions that
    fix known OSV advisories.
  - POST /ocr rejects image formats outside an explicit allowlist.
  - POST /ocr enforces MAX_BYTES by reading the upload in bounded chunks
    and aborting as soon as the running total exceeds the limit, instead
    of buffering the whole body first (await file.read()) and checking
    the size afterwards.

Covers the auth hardening pass: POST /ocr fails closed (HTTP 503) when
VAULT_OCR_TOKEN is unset or empty unless VAULT_OCR_ALLOW_NO_TOKEN=1 is set
explicitly, and enforces bounded concurrency (429 + Retry-After) and per-
request timeout (504).

rapidocr/onnxruntime are intentionally NOT installed for these tests (too
heavy for a unit-test run): a stub module satisfies app.py's top-level
`from rapidocr import RapidOCR`, and get_engine() is monkeypatched with a
light fake per test.
"""
from __future__ import annotations

import asyncio
import importlib.util
import io
import re
import sys
import types
from pathlib import Path
from typing import Any

import pytest

# The API's own dependencies live in its image, not in the engine's test environment:
# where they are missing (the discipline proof, the engine suite) this file is skipped,
# and the OCR job that installs requirements.txt runs it.
pytest.importorskip("PIL")
pytest.importorskip("fastapi")
from PIL import Image  # noqa: E402

API_DIR = Path(__file__).resolve().parents[1]
APP_PATH = API_DIR / "app.py"
REQUIREMENTS_PATH = API_DIR / "requirements.txt"

# Minimum versions that actually fix the advisories the audit flagged
# (verified on osv.dev / pypi.org 2026-07-12):
#   python-multipart < 0.0.27 -> GHSA-pp6c-gr5w-3c5g (unbounded part headers, DoS)
#   python-multipart < 0.0.30 -> GHSA-5rvq-cxj2-64vf (quadratic separator scan, DoS)
#   Pillow < 12.2.0            -> GHSA-whj4-6x5x-4v2j (FITS gzip decompression bomb)
#                                  and GHSA-pwv6-vv43-88gr (PSD tile OOB write)
MIN_PYTHON_MULTIPART = (0, 0, 30)
MIN_PILLOW = (12, 2, 0)


def _pinned_version(requirements_text: str, package: str) -> tuple[int, ...]:
    match = re.search(rf"^{re.escape(package)}==([0-9][0-9.]*)\s*$", requirements_text, re.MULTILINE)
    assert match, f"{package} is not pinned with == in requirements.txt"
    return tuple(int(part) for part in match.group(1).split("."))


def test_python_multipart_pin_fixes_known_advisories():
    text = REQUIREMENTS_PATH.read_text(encoding="utf-8")
    assert _pinned_version(text, "python-multipart") >= MIN_PYTHON_MULTIPART


def test_pillow_pin_fixes_known_advisories():
    text = REQUIREMENTS_PATH.read_text(encoding="utf-8")
    assert _pinned_version(text, "Pillow") >= MIN_PILLOW


def _install_rapidocr_stub() -> None:
    """app.py does `from rapidocr import RapidOCR` at import time. The real
    package pulls in onnxruntime and is too heavy to install for unit
    tests; a stub satisfies the import so tests can monkeypatch
    get_engine() instead of ever constructing a real engine."""
    if "rapidocr" in sys.modules:
        return
    stub = types.ModuleType("rapidocr")

    class RapidOCR:  # pragma: no cover - never actually called in tests
        def __call__(self, *args, **kwargs):
            raise AssertionError("real RapidOCR engine must never run in tests")

    stub.RapidOCR = RapidOCR
    sys.modules["rapidocr"] = stub


def load_app_module():
    """Fresh copy of app.py per test, so one test's monkeypatches (ENGINE
    cache, get_engine, MAX_BYTES) never leak into another."""
    _install_rapidocr_stub()
    spec = importlib.util.spec_from_file_location(f"vault_ocr_app_under_test_{id(object())}", APP_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def app_module(monkeypatch):
    for var in (
        "VAULT_OCR_TOKEN",
        "VAULT_OCR_ALLOW_NO_TOKEN",
        "VAULT_OCR_MAX_CONCURRENT",
        "VAULT_OCR_REQUEST_TIMEOUT_S",
    ):
        monkeypatch.delenv(var, raising=False)
    return load_app_module()


class FakeOCRResult:
    def __init__(self):
        self.txts = ["hola vault"]
        self.scores = [0.987]
        self.boxes = [[[0.0, 0.0], [10.0, 0.0], [10.0, 5.0], [0.0, 5.0]]]
        self.elapse = 0.01


class FakeEngine:
    def __call__(self, data: bytes, text_score=None):
        return FakeOCRResult()


@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient

    mod = load_app_module_with_token(monkeypatch, None, allow_no_token="1")
    monkeypatch.setattr(mod, "get_engine", lambda: FakeEngine())
    return TestClient(mod.app)


def _image_bytes(fmt: str, size=(10, 10), color=(200, 50, 50)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color=color).save(buf, format=fmt)
    return buf.getvalue()


def test_valid_allowlisted_format_is_accepted(client):
    response = client.post(
        "/ocr",
        files={"file": ("page.png", _image_bytes("PNG"), "image/png")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["image"]["format"] == "PNG"
    assert body["markdown"] == "hola vault"


def test_format_outside_allowlist_is_rejected(client):
    response = client.post(
        "/ocr",
        files={"file": ("page.gif", _image_bytes("GIF"), "image/gif")},
    )
    assert response.status_code == 415
    assert "GIF" in response.json()["detail"]


def test_oversized_upload_is_rejected_end_to_end(monkeypatch):
    from fastapi.testclient import TestClient

    mod = load_app_module_with_token(monkeypatch, None, allow_no_token="1")
    monkeypatch.setattr(mod, "get_engine", lambda: FakeEngine())
    monkeypatch.setattr(mod, "MAX_BYTES", 100)
    client = TestClient(mod.app)

    payload = _image_bytes("PNG", size=(200, 200))  # comfortably over 100 bytes once encoded
    assert len(payload) > 100
    response = client.post("/ocr", files={"file": ("big.png", payload, "image/png")})
    assert response.status_code == 413


class HugeFakeUpload:
    """Minimal double for fastapi.UploadFile: serves an effectively
    unbounded stream in fixed windows and records how many bytes were ever
    handed out. Regression guard for the ordering bug: the old handler did
    `data = await file.read()` (no size argument) BEFORE ever comparing
    against MAX_BYTES, forcing a full read (and full buffering) of an
    oversized upload before rejecting it. This proves the replacement
    stops pulling from the stream shortly after crossing the limit,
    instead of draining it to the end."""

    def __init__(self, total_size: int):
        self._remaining = total_size
        self.bytes_served = 0
        self.read_calls = 0

    async def read(self, size: int = -1) -> bytes:
        self.read_calls += 1
        n = self._remaining if size in (-1, None) else min(size, self._remaining)
        if n <= 0:
            return b""
        self._remaining -= n
        self.bytes_served += n
        return b"\xff" * n


def test_read_upload_within_limit_stops_reading_early(app_module):
    max_bytes = 1000
    total_size = 10_000_000  # ~10,000x max_bytes: a full drain would never finish this test quickly
    fake = HugeFakeUpload(total_size)

    async def run():
        with pytest.raises(app_module.HTTPException) as excinfo:
            await app_module.read_upload_within_limit(fake, max_bytes)
        return excinfo.value

    exc = asyncio.run(run())

    assert exc.status_code == 413
    # Proves early interruption, not just the final response: only a
    # handful of chunk-sized reads happened, not enough to drain the
    # "huge" stream.
    assert fake.bytes_served <= max_bytes + app_module.READ_CHUNK_BYTES
    assert fake.bytes_served < total_size
    assert fake.read_calls < 50


def test_read_upload_within_limit_returns_full_body_when_within_limit(app_module):
    fake = HugeFakeUpload(500)

    async def run():
        return await app_module.read_upload_within_limit(fake, 1000)

    data = asyncio.run(run())
    assert data == b"\xff" * 500
    assert fake.bytes_served == 500


# --- Auth: POST /ocr fails closed unless VAULT_OCR_TOKEN or explicit opt-out is set. ---


def load_app_module_with_token(
    monkeypatch,
    token: str | None,
    *,
    allow_no_token: str | None = None,
    max_concurrent: str | None = None,
    request_timeout_s: str | None = None,
) -> Any:
    """Loads a fresh app.py with env vars set (or explicitly unset) BEFORE
    import, since app.py reads them into module-level constants at import time."""
    env_map = {
        "VAULT_OCR_TOKEN": token,
        "VAULT_OCR_ALLOW_NO_TOKEN": allow_no_token,
        "VAULT_OCR_MAX_CONCURRENT": max_concurrent,
        "VAULT_OCR_REQUEST_TIMEOUT_S": request_timeout_s,
    }
    for name, value in env_map.items():
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    return load_app_module()


@pytest.fixture
def client_no_token(monkeypatch):
    """Default fail-closed posture: VAULT_OCR_TOKEN unset and no opt-out."""
    from fastapi.testclient import TestClient

    mod = load_app_module_with_token(monkeypatch, None)
    monkeypatch.setattr(mod, "get_engine", lambda: FakeEngine())
    return TestClient(mod.app)


@pytest.fixture
def client_allow_no_token(monkeypatch):
    """Explicit opt-out: VAULT_OCR_TOKEN unset with VAULT_OCR_ALLOW_NO_TOKEN=1."""
    from fastapi.testclient import TestClient

    mod = load_app_module_with_token(monkeypatch, None, allow_no_token="1")
    monkeypatch.setattr(mod, "get_engine", lambda: FakeEngine())
    return TestClient(mod.app)


@pytest.fixture
def client_with_token(monkeypatch):
    """VAULT_OCR_TOKEN set: the API requires a matching bearer token."""
    from fastapi.testclient import TestClient

    mod = load_app_module_with_token(monkeypatch, "s3cr3t-test-token")
    monkeypatch.setattr(mod, "get_engine", lambda: FakeEngine())
    return TestClient(mod.app)


def test_ocr_without_token_configured_fails_closed_with_503(client_no_token):
    response = client_no_token.post(
        "/ocr",
        files={"file": ("page.png", _image_bytes("PNG"), "image/png")},
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "VAULT_OCR_TOKEN not configured"


def test_ocr_with_empty_token_and_non_one_opt_out_fails_closed_with_503(monkeypatch):
    from fastapi.testclient import TestClient

    mod = load_app_module_with_token(monkeypatch, "   ", allow_no_token="0")
    monkeypatch.setattr(mod, "get_engine", lambda: FakeEngine())
    client = TestClient(mod.app)

    response = client.post(
        "/ocr",
        files={"file": ("page.png", _image_bytes("PNG"), "image/png")},
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "VAULT_OCR_TOKEN not configured"


def test_health_endpoint_stays_open_when_token_is_not_configured(client_no_token):
    response = client_no_token.get("/health")
    assert response.status_code == 200


def test_ocr_with_allow_no_token_accepts_unauthenticated_requests(client_allow_no_token):
    response = client_allow_no_token.post(
        "/ocr",
        files={"file": ("page.png", _image_bytes("PNG"), "image/png")},
    )
    assert response.status_code == 200


def test_ocr_with_allow_no_token_logs_warning_once(client_allow_no_token, caplog):
    import logging

    with caplog.at_level(logging.WARNING, logger="vault_ocr_api"):
        for _ in range(3):
            client_allow_no_token.post(
                "/ocr",
                files={"file": ("page.png", _image_bytes("PNG"), "image/png")},
            )
    warnings = [r for r in caplog.records if "VAULT_OCR_TOKEN is not set" in r.message]
    assert len(warnings) == 1, "expected exactly one warning, not one per request"


def test_ocr_with_token_configured_rejects_missing_header(client_with_token):
    response = client_with_token.post(
        "/ocr",
        files={"file": ("page.png", _image_bytes("PNG"), "image/png")},
    )
    assert response.status_code == 401


def test_ocr_with_token_configured_rejects_wrong_token(client_with_token):
    response = client_with_token.post(
        "/ocr",
        files={"file": ("page.png", _image_bytes("PNG"), "image/png")},
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert response.status_code == 401


def test_ocr_with_token_configured_accepts_correct_bearer_token(client_with_token):
    response = client_with_token.post(
        "/ocr",
        files={"file": ("page.png", _image_bytes("PNG"), "image/png")},
        headers={"Authorization": "Bearer s3cr3t-test-token"},
    )
    assert response.status_code == 200


def test_health_endpoint_never_requires_a_token(client_with_token):
    """/health stays open even with VAULT_OCR_TOKEN set: it backs the
    container's own Docker healthcheck (see ../../docker-compose.yml),
    which does not send an Authorization header."""
    response = client_with_token.get("/health")
    assert response.status_code == 200


def test_a_non_ascii_bearer_is_a_401_not_a_crash(client_with_token):
    response = client_with_token.post(
        "/ocr",
        files={"file": ("page.png", _image_bytes("PNG"), "image/png")},
        headers={"Authorization": "Bearer té".encode("latin-1")},
    )
    assert response.status_code == 401


def test_recognition_does_not_freeze_the_event_loop(app_module, monkeypatch):
    """The engine takes seconds on a small VPS; run inline it froze /health and every other request."""
    import time as _time

    class SlowEngine:
        def __call__(self, data, text_score=None):
            _time.sleep(0.4)
            return FakeOCRResult()

    monkeypatch.setattr(app_module, "get_engine", lambda: SlowEngine())
    upload = types.SimpleNamespace(filename="p.png", read=None)
    payload = _image_bytes("PNG")
    served = [payload]

    async def read(_size):
        return served.pop() if served else b""

    upload.read = read

    async def scenario():
        ticks = 0
        done = asyncio.Event()

        async def ticker():
            nonlocal ticks
            while not done.is_set():
                ticks += 1
                await asyncio.sleep(0.01)

        task = asyncio.create_task(ticker())
        body = await app_module.ocr(file=upload, min_confidence=0.0, _auth=None)
        done.set()
        await task
        return body, ticks

    body, ticks = asyncio.run(scenario())
    assert body["status"] == "ok"
    assert ticks >= 10, f"the loop only ran {ticks} times while the engine worked"


def test_dockerfile_sets_uvicorn_limit_concurrency():
    dockerfile = (API_DIR / "Dockerfile").read_text(encoding="utf-8")
    assert '"--limit-concurrency", "4"' in dockerfile


def test_concurrency_limit_defaults_to_two_and_returns_429_when_busy(monkeypatch):
    import threading

    import httpx

    mod = load_app_module_with_token(monkeypatch, None, allow_no_token="1")
    assert mod.MAX_CONCURRENT == 2
    assert mod.REQUEST_TIMEOUT_S == 120.0

    release = threading.Event()
    entered = threading.Event()

    class BlockingEngine:
        def __call__(self, data, text_score=None):
            entered.set()
            release.wait(timeout=2.0)
            return FakeOCRResult()

    monkeypatch.setattr(mod, "get_engine", lambda: BlockingEngine())
    payload = _image_bytes("PNG")

    async def scenario():
        transport = httpx.ASGITransport(app=mod.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as async_client:
            req1 = asyncio.create_task(
                async_client.post("/ocr", files={"file": ("1.png", payload, "image/png")})
            )
            req2 = asyncio.create_task(
                async_client.post("/ocr", files={"file": ("2.png", payload, "image/png")})
            )
            for _ in range(200):
                if entered.is_set() and mod._OCR_SEMAPHORE.locked():
                    break
                await asyncio.sleep(0.01)
            assert mod._OCR_SEMAPHORE.locked()

            req3 = await async_client.post("/ocr", files={"file": ("3.png", payload, "image/png")})
            release.set()
            res1, res2 = await asyncio.gather(req1, req2)
            return res1, res2, req3

    res1, res2, res3 = asyncio.run(scenario())
    assert res1.status_code == 200
    assert res2.status_code == 200
    assert res3.status_code == 429
    assert int(res3.headers["Retry-After"]) >= 1
    assert not mod._OCR_SEMAPHORE.locked()


def test_max_concurrent_is_configurable_via_env(monkeypatch):
    import threading

    import httpx

    mod = load_app_module_with_token(monkeypatch, None, allow_no_token="1", max_concurrent="1")
    assert mod.MAX_CONCURRENT == 1

    release = threading.Event()
    entered = threading.Event()

    class BlockingEngine:
        def __call__(self, data, text_score=None):
            entered.set()
            release.wait(timeout=2.0)
            return FakeOCRResult()

    monkeypatch.setattr(mod, "get_engine", lambda: BlockingEngine())
    payload = _image_bytes("PNG")

    async def scenario():
        transport = httpx.ASGITransport(app=mod.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as async_client:
            req1 = asyncio.create_task(
                async_client.post("/ocr", files={"file": ("1.png", payload, "image/png")})
            )
            for _ in range(200):
                if entered.is_set() and mod._OCR_SEMAPHORE.locked():
                    break
                await asyncio.sleep(0.01)
            assert mod._OCR_SEMAPHORE.locked()

            req2 = await async_client.post("/ocr", files={"file": ("2.png", payload, "image/png")})
            release.set()
            res1 = await req1
            return res1, req2

    res1, res2 = asyncio.run(scenario())
    assert res1.status_code == 200
    assert res2.status_code == 429
    assert "Retry-After" in res2.headers


def test_request_timeout_returns_504_and_releases_semaphore(monkeypatch):
    import threading

    from fastapi.testclient import TestClient

    mod = load_app_module_with_token(
        monkeypatch,
        None,
        allow_no_token="1",
        max_concurrent="1",
        request_timeout_s="0.05",
    )
    release = threading.Event()
    finished = threading.Event()

    class SlowEngine:
        def __call__(self, data, text_score=None):
            try:
                release.wait(timeout=2.0)
                return FakeOCRResult()
            finally:
                finished.set()

    monkeypatch.setattr(mod, "get_engine", lambda: SlowEngine())
    client = TestClient(mod.app)

    response = client.post(
        "/ocr",
        files={"file": ("slow.png", _image_bytes("PNG"), "image/png")},
    )
    assert response.status_code == 504
    assert not mod._OCR_SEMAPHORE.locked()

    release.set()
    assert finished.wait(timeout=2.0)
    monkeypatch.setattr(mod, "get_engine", lambda: FakeEngine())
    monkeypatch.setattr(mod, "REQUEST_TIMEOUT_S", 5.0)
    followup = client.post(
        "/ocr",
        files={"file": ("ok.png", _image_bytes("PNG"), "image/png")},
    )
    assert followup.status_code == 200


def test_semaphore_is_released_after_error(monkeypatch):
    from fastapi.testclient import TestClient

    mod = load_app_module_with_token(monkeypatch, None, allow_no_token="1", max_concurrent="1")

    class FailingEngine:
        def __call__(self, data, text_score=None):
            raise RuntimeError("boom")

    monkeypatch.setattr(mod, "get_engine", lambda: FailingEngine())
    client = TestClient(mod.app, raise_server_exceptions=False)

    first = client.post(
        "/ocr",
        files={"file": ("err.png", _image_bytes("PNG"), "image/png")},
    )
    assert first.status_code == 500
    assert not mod._OCR_SEMAPHORE.locked()

    monkeypatch.setattr(mod, "get_engine", lambda: FakeEngine())
    second = client.post(
        "/ocr",
        files={"file": ("ok.png", _image_bytes("PNG"), "image/png")},
    )
    assert second.status_code == 200
