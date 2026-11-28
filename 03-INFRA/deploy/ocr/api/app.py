from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import os
import secrets
import threading
import time
from typing import Any

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from PIL import Image
from rapidocr import RapidOCR

MAX_BYTES = int(os.getenv("VAULT_OCR_MAX_BYTES", "15728640"))
MAX_CONCURRENT = max(1, int(os.getenv("VAULT_OCR_MAX_CONCURRENT", "2")))
REQUEST_TIMEOUT_S = float(os.getenv("VAULT_OCR_REQUEST_TIMEOUT_S", "120"))
RETRY_AFTER_SECONDS = "5"
READ_CHUNK_BYTES = 65536
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
ENGINE: RapidOCR | None = None

# Bearer-token gate, extending the pattern already used by n8n-mcp/
# vault-library to this service. Fail-closed by default: if VAULT_OCR_TOKEN
# is unset or empty, POST /ocr returns HTTP 503 unless
# VAULT_OCR_ALLOW_NO_TOKEN=1 is set explicitly for backward-compatible
# local/tunnel-only deploys (in which case a warning is logged once).
VAULT_OCR_TOKEN = os.getenv("VAULT_OCR_TOKEN", "").strip()
ALLOW_NO_TOKEN = os.getenv("VAULT_OCR_ALLOW_NO_TOKEN", "").strip() == "1"
_logger = logging.getLogger("vault_ocr_api")
_warned_no_token = False


async def require_ocr_token(authorization: str | None = Header(default=None)) -> None:
    global _warned_no_token
    if not VAULT_OCR_TOKEN:
        if ALLOW_NO_TOKEN:
            if not _warned_no_token:
                _logger.warning(
                    "VAULT_OCR_TOKEN is not set (VAULT_OCR_ALLOW_NO_TOKEN=1): the OCR API "
                    "is accepting requests without authentication. Set VAULT_OCR_TOKEN in "
                    ".env to require a bearer token (see .env.example)."
                )
                _warned_no_token = True
            return
        raise HTTPException(status_code=503, detail="VAULT_OCR_TOKEN not configured")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="missing bearer token")
    presented = authorization.removeprefix("Bearer ").strip()
    # Bytes: compare_digest raises TypeError on a str with non-ASCII characters, which the client controls.
    if not secrets.compare_digest(presented.encode("utf-8"), VAULT_OCR_TOKEN.encode("utf-8")):
        raise HTTPException(status_code=401, detail="invalid bearer token")


app = FastAPI(
    title="Vault OCR API",
    version="1.0.0",
    description="RapidOCR extraction service for the user's agent layer. It never writes to the vault.",
)


#: One recognition at a time: the engine is CPU-bound and sized for a small VPS, and two at once
#: only make both slower and risk the memory limit.
_ENGINE_LOCK = threading.Lock()
#: Bounds queued/active OCR requests so excess traffic fails fast with 429 instead of
#: piling up unbounded tasks on the threadpool executor.
_OCR_SEMAPHORE = asyncio.Semaphore(MAX_CONCURRENT)


def get_engine() -> RapidOCR:
    global ENGINE
    if ENGINE is None:
        ENGINE = RapidOCR()
    return ENGINE


async def read_upload_within_limit(file: UploadFile, max_bytes: int) -> bytes:
    """Reads an UploadFile in bounded chunks, aborting as soon as the
    running total exceeds max_bytes instead of buffering the whole body
    first. Keeps a hostile client from forcing a full read (and full
    memory allocation) of an oversized upload before it gets rejected."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(READ_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"image too large: exceeds {max_bytes} bytes",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def validate_image(data: bytes) -> dict[str, Any]:
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = img.format or "unknown"
            width, height = img.size
            img.verify()
    except Exception as exc:
        raise HTTPException(status_code=415, detail=f"unsupported or invalid image: {exc}") from exc
    if fmt not in ALLOWED_IMAGE_FORMATS:
        raise HTTPException(
            status_code=415,
            detail=f"unsupported image format: {fmt}. allowed: {sorted(ALLOWED_IMAGE_FORMATS)}",
        )
    return {"format": fmt, "width": width, "height": height}


def box_to_list(box: Any) -> list[list[float]]:
    if hasattr(box, "tolist"):
        box = box.tolist()
    return [[float(x), float(y)] for x, y in box]


def markdown_from_lines(lines: list[dict[str, Any]]) -> str:
    if not lines:
        return ""
    return "\n".join(line["text"] for line in lines)


def _recognize(data: bytes, min_confidence: float) -> Any:
    with _ENGINE_LOCK:
        return get_engine()(data, text_score=min_confidence or None)


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "engine": "rapidocr",
        "engine_loaded": ENGINE is not None,
        "max_bytes": MAX_BYTES,
    }


async def _process_ocr_request(file: UploadFile, min_confidence: float) -> dict[str, Any]:
    data = await read_upload_within_limit(file, MAX_BYTES)
    if not data:
        raise HTTPException(status_code=400, detail="empty upload")
    if min_confidence < 0 or min_confidence > 1:
        raise HTTPException(status_code=400, detail="min_confidence must be between 0 and 1")

    # Off the event loop: decoding and recognition take seconds on a small VPS, and run inline they
    # froze /health (the container's own healthcheck) and every other request for that long.
    image_meta = await asyncio.to_thread(validate_image, data)
    digest = hashlib.sha256(data).hexdigest()
    started = time.perf_counter()
    result = await asyncio.to_thread(_recognize, data, min_confidence)
    elapsed = time.perf_counter() - started

    txts_raw = getattr(result, "txts", None)
    scores_raw = getattr(result, "scores", None)
    boxes_raw = getattr(result, "boxes", None)
    txts = list(txts_raw) if txts_raw is not None else []
    scores = list(scores_raw) if scores_raw is not None else []
    boxes = list(boxes_raw) if boxes_raw is not None else []
    lines: list[dict[str, Any]] = []
    for idx, text in enumerate(txts):
        score = float(scores[idx]) if idx < len(scores) else None
        box = box_to_list(boxes[idx]) if idx < len(boxes) else None
        lines.append(
            {
                "index": idx,
                "text": str(text),
                "confidence": score,
                "box": box,
            }
        )

    avg_confidence = None
    if scores:
        avg_confidence = round(sum(float(s) for s in scores) / len(scores), 5)

    return {
        "status": "ok",
        "filename": file.filename,
        "sha256": digest,
        "bytes": len(data),
        "image": image_meta,
        "engine": "rapidocr",
        "elapsed_sec": round(elapsed, 4),
        "engine_elapsed_sec": round(float(getattr(result, "elapse", elapsed) or elapsed), 4),
        "line_count": len(lines),
        "avg_confidence": avg_confidence,
        "markdown": markdown_from_lines(lines),
        "lines": lines,
    }


@app.post("/ocr")
async def ocr(
    file: UploadFile = File(...),
    min_confidence: float = Form(0.0),
    _auth: None = Depends(require_ocr_token),
) -> dict[str, Any]:
    if _OCR_SEMAPHORE.locked():
        raise HTTPException(
            status_code=429,
            detail="too many concurrent OCR requests",
            headers={"Retry-After": RETRY_AFTER_SECONDS},
        )
    await _OCR_SEMAPHORE.acquire()
    try:
        return await asyncio.wait_for(
            _process_ocr_request(file, min_confidence),
            timeout=REQUEST_TIMEOUT_S,
        )
    except TimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail=f"OCR request timed out after {REQUEST_TIMEOUT_S}s",
        ) from exc
    finally:
        _OCR_SEMAPHORE.release()
