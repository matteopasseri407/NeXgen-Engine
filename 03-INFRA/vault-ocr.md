---
tags:
  - infra
  - agents
  - ocr
  - mcp
---

# Vault OCR

An optional OCR service (RapidOCR in a container) that turns text inside an image into Markdown without spending model
vision on it again. It is the `ocr` module: absent unless this machine declares it (`nexgen modules list`). Source:
`03-INFRA/deploy/ocr/` (API and MCP bridge); deployment, tokens and limits: `03-INFRA/deploy/README.md`.

## Agent rule

- Source text first. A log, config, CSV, PDF text layer or command output beats OCR and vision.
- OCR for images that are really text: terminal or error screenshots, config screenshots, simple tables, printed or
  scanned documents. The MCP tools are `ocr_healthcheck`, `ocr_extract_image` and `ocr_extract_batch`.
- Vision for what is visual or spatial: diagrams, UI, layout, handwriting, messy photos, charts.
- An image already pasted in the chat has paid its vision cost: OCR it only when the text should become durable,
  searchable Vault knowledge, and then persist it only through `vault-library`. The service never writes notes.
- Run images one at a time: the service answers `429` past its concurrency limit and `504` past its time limit.
- If OCR is down, use vision for non-sensitive content and report the outage. Never send a sensitive document to a
  cloud vision model automatically.
- Without the module (Local-Only), model vision is the default.

## Checking it

`ocr_healthcheck` through the MCP, or `GET /health` on the tunnel port, which needs no token. `POST /ocr` needs
`VAULT_OCR_TOKEN` (the same value on the server and on this machine; without it every call answers `401`, and a server
with no token answers `503`). Name the missing key with `nexgen secret status`; never paste its value.
