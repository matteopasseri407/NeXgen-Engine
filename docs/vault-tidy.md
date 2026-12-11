# Nightly Vault tidy

🇮🇹 [Italiano](it/vault-tidy.md)

`nexgen vault tidy` is one unattended pass that keeps the shared Vault tidy. Each bot keeps its own working memory
(`MEMORY.md` and `memory/*.md` in its home, usually `~/.orca/bots/<name>/`). The Vault is the common brain: decisions,
project state, procedures, facts useful to several bots or computers. The pass moves durable facts from the first to
the second and tidies the Vault itself.

## What one pass does

1. **Check (no model).** `nexgen vault tidy --check` exits `0` only when the bot memories of this computer or the
   Vault changed since the last pass, and `1` otherwise. Use it as the precheck of a scheduled job, so an empty night
   starts no model.
2. **Collect.** New or changed bot-memory rows and memory notes, and Vault notes changed since the last pass, are
   numbered (`m1`, `v1`, ...). Sensitive folders, path prefixes, tags and bots from the configuration are always
   left out, before the model sees anything.
3. **Ask one tool-less model** for a single JSON array of operations:
   - `promuovi` (promote): a bot row becomes a Vault note, with the bot and this computer as author.
   - `unisci` (merge): two notes say the same thing; the source text is appended to the target and the source is
     archived.
   - `archivia` (archive): a finished or superseded note moves under the archive root. Nothing is deleted.
   - `collega` (link): one broken wikilink is pointed at a note that exists.
4. **Validate every operation.** Unknown references, collisions, notes that do not exist, and unsafe paths are refused
   with a reason. Limits apply: at most `limits.operations` valid operations per pass, and at most one fifth of the
   bot-memory rows may leave memory per pass.
5. **Apply or propose.**
   - `applica` (default): each valid operation is one git commit in the Vault. A promoted row leaves bot memory only
     after its note is committed, and a backup of the bot file is kept under the state folder.
   - `proponi`: only a report is written, to the state folder. Nothing in the Vault or in bot memory changes.

The Vault must be a git repository and its working tree must be clean before `applica` runs; otherwise the pass stops
before asking the model.

## Configuration

The file is `03-INFRA/agent-universal-layer/vault-tidy.yaml` inside the Vault. Every key is optional; the defaults are
the safe contract. `NEXGEN_TIDY_CONFIG` or `--config PATH` read another file.

```yaml
mode: applica            # or proponi
model:
  # The command receives the prompt on stdin and prints the answer on stdout. Choose any tool-less model;
  # a free or cheap local model is enough, because sensitive material is excluded before the prompt.
  command: ["ollama", "run", "qwen2.5:3b"]
  timeout_seconds: 300
promote_folder: 01-NOTES
archive_root: 99-ARCHIVE
exclude:
  folders: [99-secrets]
  prefixes: ["03-INFRA/agent-universal-layer/"]
  tags: [secret, secrets, finance, finances, identity, identity-documents, mail]
  bots: []               # bot folder names that are never read
limits:
  operations: 20
  notes: 25
  rows: 40
  first_run_days: 7
```

The defaults exclude the `99-secrets` folder, the finance, identity-document and mail tags, and the engine's own
folders. Add your own sensitive folders or tags to `exclude` before the first `applica` run.

## Commands

| Command | Model | Writes |
| --- | --- | --- |
| `nexgen vault tidy --check` | no | nothing |
| `nexgen vault tidy --dry-run` | yes | one report in the state folder |
| `nexgen vault tidy` | yes | Vault commits and bot-memory edits, per `mode` |
| add `--json` | | machine-readable output |

The state (last snapshot, reports, backups) lives in the engine state folder under `vault-tidy/`. A `proponi` pass
does not advance the snapshot, so the same proposals come back until you apply them or the facts change.

## Tests

`03-INFRA/agent-universal-layer/tests/test_nexgen_vault_tidy.py` builds a throwaway Vault and bot home in a temporary
folder. No model is started, no real Vault is touched.
