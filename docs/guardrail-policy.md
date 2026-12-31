# Guardrail base policy / Politica di base del guardrail

## English

The engine ships a public base guardrail policy (data file: `03-INFRA/agent-universal-layer/hooks/nexgen-guardrail-base-policy.json`, body: `nexgen-guardrail-base.mjs`). It is applied by the existing guardrail adapters when no private policy is configured.

Risk levels:
- **free**: read, search, status commands. Allowed.
- **trace**: local drafts/edits in the workspace, calendar writes. Allowed and recorded in the guardrail audit log.
- **owner_yes**: sending mail or messages to people, public posts (`orca slack post`, `gh issue comment`, `gh pr comment`, `gh pr merge`, `gh release`), `git push` to `main`/`developer` or with `--force`, Gmail sends, payments, deletions outside the workspace, secret changes. Denied with a clear message telling the bot to ask the owner for explicit confirmation in the Orca chat (or `orca bot post --message ...` to reach the phone) and retry only after a clear yes.

Rules match shell commands and MCP tools (server + tool name). Every rule has an example in tests.

Private policy:
- A private manifest hook (`permissions/manifest.yaml` -> `hooks:`) keeps the existing behavior unchanged.
- A private manifest can declare `policy_overlay: <file>` (inside `permissions/`) to widen or restrict the base policy; overlay rules are evaluated first.

Orca chat note: in non-interactive/headless runs a PreToolUse `ask` is not a reliable phone confirmation channel (tested with Claude Code print mode; the command was blocked, no interactive approval appeared, including with bypass mode). The base policy therefore denies `owner_yes` actions with an explicit instruction to obtain owner confirmation through Orca chat/DM.

## Italiano

Il motore include una politica di base pubblica del guardrail (file dati: `03-INFRA/agent-universal-layer/hooks/nexgen-guardrail-base-policy.json`, corpo: `nexgen-guardrail-base.mjs`). Viene applicata dagli adattatori del guardrail esistenti quando non è configurata una politica privata.

Livelli di rischio:
- **libero**: letture, ricerche, comandi di stato. Consentito.
- **traccia**: bozze e modifiche locali nel workspace, calendario. Consentito e registrato nel registro del guardrail.
- **sì del proprietario**: invio di mail, messaggi a persone, post pubblici (`orca slack post`, `gh issue comment`, `gh pr comment`, `gh pr merge`, `gh release`), `git push` su `main` o `developer` o con `--force`, invii Gmail, pagamenti, cancellazioni fuori dal workspace, modifiche a segreti. Negato con un messaggio chiaro che dice al bot di chiedere conferma esplicita al proprietario nella chat di Orca (oppure `orca bot post --message ...` per raggiungere il telefono) e di riprovare solo dopo un sì chiaro.

Le regole riconoscono comandi di shell e strumenti MCP (nome server e strumento). Ogni regola ha un esempio nei test.

Politica privata:
- Un hook privato nel manifest (`permissions/manifest.yaml` -> `hooks:`) mantiene invariato il comportamento esistente.
- Un manifest privato può dichiarare `policy_overlay: <file>` (dentro `permissions/`) per allargare o restringere la base; le regole dell'overlay vengono valutate per prime.

Nota chat Orca: in esecuzioni non interattive/headless un `ask` PreToolUse non è un canale affidabile di conferma sul telefono (provato con Claude Code in modalità print; il comando è stato bloccato, nessuna approvazione interattiva è comparsa, anche in modalità bypass). La politica di base quindi nega le azioni `owner_yes` con l'istruzione esplicita di ottenere la conferma del proprietario via chat/DM Orca.
