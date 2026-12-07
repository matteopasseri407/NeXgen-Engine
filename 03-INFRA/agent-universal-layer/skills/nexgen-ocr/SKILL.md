---
name: nexgen-ocr
description: Use only when the ocr module is on and an image or scanned page is really text that must be read, indexed or saved to the Vault.
---

# OCR (module `ocr`)

The `ocr_*` MCP tools are the default lane for images that are really text. Read the source file first; use vision for
diagrams, UI and handwriting, where OCR is the wrong tool. Never send a sensitive document to a cloud vision model.
Persist the extracted text only through `vault-library`.

Runbook and limits: `03-INFRA/vault-ocr.md`. This skill ships turned off; turn it on where the module is on:
`nexgen skill target nexgen-ocr <cli> on`.
