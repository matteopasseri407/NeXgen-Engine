---
name: nexgen-n8n
description: Use only when the n8n module is on and the task touches automations, workflows, webhooks, scheduled jobs or runtime state that may live in n8n, including any workflow change, debug, publication or check.
---

# n8n automations (module `n8n`)

The n8n backend, when this machine declares it, is the automation engine. Use it only for work that touches
automations. Describe what a workflow will do and when, and wait for a yes before you create, change or remove one.

- Operations, read-only checks and the connection: `03-INFRA/remote-automation.md`.
- Any workflow change, debug, publication or verification: `03-INFRA/n8n-workflow-regression-runbook.md`.
- Deployment of the stack on a server: `03-INFRA/deploy/README.md`.
- When the backend is unreachable: `03-INFRA/offline-emergency-mode.md`.

This skill ships turned off. Turn it on where the module is on: `nexgen skill target nexgen-n8n <cli> on`.
