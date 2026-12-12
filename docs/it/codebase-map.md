# Mappa del codice

🇬🇧 [English](../codebase-map.md)

Questa pagina tiene la parte scritta a mano: le sezioni e di che cosa si occupa ciascuna. L'elenco file per file non
viene committato: `python 03-INFRA/scripts/codebase_map.py --lang it` stampa la mappa intera dall'AST attuale del sorgente.
I conteggi del grafo delle dipendenze e la classifica dei chiamanti in "Punti caldi" descrivono ancora
l'istantanea di code-intel del 2026-10-15.

La mappa stampata ha una riga per file: il percorso più le sue definizioni di primo livello come `name (kind, line)`.


## 03-INFRA/scripts/nexgen_core

Cuore del motore: un solo pacchetto Python, nativo su Linux e Windows.

## 03-INFRA/scripts/nexgen_local

La parte della corsia locale rimasta al motore: il server MCP Drive con i suoi connettori e le proposte
di caricamento, e `nexgen local`, che tiene un modello locale alla volta. Il ciclo sui modelli, il registro
dei tool, i livelli e le suite di valutazione sono stati eliminati il 5 dicembre 2026, e le loro righe sono
andate con loro.

## 03-INFRA/agent-universal-layer/mcp

Proxy e bridge MCP (attesa pigra, bridge HTTP, Playwright).

## 03-INFRA/agent-universal-layer/hooks

Adapter guardrail dei runtime.

## 03-INFRA/agent-universal-layer/leak-scan

Scansione dei segreti prima del commit: i modi e la policy del motore sopra lo scanner gitleaks.

## 03-INFRA/deploy

Servizi self-hosted (n8n, vault-mcp).

## 03-INFRA/scripts

Shim di script di primo livello.

## Punti caldi (definizioni più chiamate)

| chiamanti | simbolo | file:riga |
|---|---|---|
| 229 | `t` | `03-INFRA/scripts/nexgen_core/i18n.py:118` |
| 174 | `run` | `03-INFRA/agent-universal-layer/mcp/lazy-mcp.py:683` |
| 83 | `replace` | `03-INFRA/agent-universal-layer/tests/test_nexgen_update_command.py:126` |
| 64 | `CheckOutcome` | `03-INFRA/scripts/nexgen_core/report.py:33` |
| 59 | `resolve_home` | `03-INFRA/scripts/nexgen_core/paths.py:48` |
| 54 | `atomic_write_text` | `03-INFRA/scripts/nexgen_core/files.py:52` |
| 52 | `McpRenderer` | `03-INFRA/scripts/nexgen_core/renderer.py:40` |
| 50 | `LaneConfig` | `03-INFRA/scripts/nexgen_local/config.py:92` |
| 41 | `add` | `03-INFRA/scripts/nexgen_core/report.py:68` |
| 40 | `_load_updater` | `03-INFRA/agent-universal-layer/tests/test_nexgen_update_command.py:16` |
| 40 | `load_mcp_manifest` | `03-INFRA/scripts/nexgen_core/config.py:187` |
| 39 | `resolve_vault_data` | `03-INFRA/scripts/nexgen_core/paths.py:76` |
| 37 | `load_catalog` | `03-INFRA/scripts/nexgen_core/modules.py:386` |

## Stampare l'elenco

Esegui `python 03-INFRA/scripts/codebase_map.py --lang it`. `--check` fallisce se le righe dell'elenco sono state
committate qui. La tabella dei punti caldi viene dall'istantanea `repo_map` di code-intel e questo script non la genera.
