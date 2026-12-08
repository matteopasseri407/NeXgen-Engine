# I sei assistenti, e cosa il motore porta a ciascuno

🇬🇧 [English](../clis.md)

Il motore mette le stesse regole, gli stessi server e le stesse skill su sei assistenti. Questa pagina dice, per
ciascuno, cosa riceve e cosa no. Uno spazio vuoto è una cosa che il motore non fa per quell'assistente, non una
dimenticanza.

| Assistente | Istruzioni | Server MCP | Skill | Promemoria di salvataggio | Non portato |
|---|---|---|---|---|---|
| Claude Code | `~/.claude/CLAUDE.md` punta alle regole canoniche | `~/.claude.json` | `~/.claude/skills` | all'avvio, prima della compattazione, a fine sessione | |
| Codex | `~/.codex/AGENTS.md` | `~/.codex/config.toml` | `~/.codex/skills` e la cartella condivisa | prima della compattazione, a fine sessione | |
| Antigravity | `~/.gemini/config/AGENTS.md` | `~/.gemini/config/mcp_config.json` | le tre cartelle che legge | all'avvio (sessione nuova) e a fine sessione | nessun evento di compattazione a cui agganciarsi |
| OpenCode | `~/.config/opencode/AGENTS.md` | `mcp.servers` della sua configurazione | `~/.agents/skills` condivisa | prima della compattazione, a fine turno | nessun gancio all'avvio |
| OpenClaw | un blocco marcato in cima all'`AGENTS.md` di ogni workspace degli agenti | `mcp.servers` in `~/.openclaw/openclaw.json` | `~/.agents/skills` condivisa | nessuno | il suo plugin di guardia e tutto il resto che il motore faceva girare per lui |
| DeepSeek Harness | `$DSH_HOME/AGENTS.md`, un collegamento alle regole canoniche | una patch per profilo, vedi sotto | `~/.agents/skills` condivisa | all'avvio (sessione ripresa) e a fine sessione, solo dove il profilo ha il ponte opzionale dei ganci | nessun guardrail; nessuna riga prima della compattazione (il ponte non ha quell'evento) |

Per un assistente non installato non si scrive nulla, e `nexgen plan` dice in una riga perché uno installato non porta
il promemoria di salvataggio.

## DeepSeek Harness ha dei profili

Un profilo è una pila ordinata di bundle sotto il `cordis.patch.yml` della persona. Il motore legge e scrive quel file
in ogni profilo che la harness ha creato su questo computer:

| Profilo | Chi lo usa | Come si montano i server | Credenziali |
|---|---|---|---|
| `desktop` | l'app | la voce `mcp-manager` (la tabella dell'app) | `${credential:NAME}` |
| `web` | `dsh web` | la stessa voce `mcp-manager` | `${credential:NAME}` |
| `acp` | quello che Orca avvia per una chat | una riga `dsh-mcp-client` per server | `${credential:NAME}` |
| `sdk` | gli SDK TypeScript e Python | una riga `dsh-mcp-client` per server | `${credential:NAME}` |
| `headless` | `dsh --profile headless "task"`, un compito e poi esce | una riga `dsh-mcp-client` per server | lette per nome dall'ambiente di avvio, il profilo non ha un archivio di credenziali |

Istruzioni e skill arrivano con la base che ogni profilo impila, quindi un solo collegamento in `$DSH_HOME/AGENTS.md` e
la cartella condivisa delle skill li servono tutti. I tre interruttori di riservatezza sono scritti in ogni profilo.
`sdk-minimal` ha un albero tutto suo e non viene servito; un profilo che la harness non ha ancora creato viene servito
alla prima sync dopo che l'ha fatto.

## DeepSeek Harness: i promemoria di salvataggio chiedono due pacchetti

L'app non ha un gancio suo. Aggiungi il ponte a ogni profilo in cui vuoi il promemoria, con la versione esatta che
stampa `dsh --version` (l'etichetta `latest` di npm è un rilascio vecchio):

```sh
dsh plugin --profile headless add @deepseek-ai/dsh-hooks-claude-code@<v> @deepseek-ai/dsh-hook-protocol@<v>
nexgen sync
```

Il secondo pacchetto non è facoltativo: il ponte lo importa e non lo porta con sé. Il motore non installa nessuno dei
due. Aggiunge una riga alla patch del profilo che punta il ponte a `$DSH_HOME/nexgen-hooks/hooks.json`, e la toglie con
`save_reminders: false` o quando i pacchetti non ci sono più. `nexgen plan` dice quali profili sono collegati. Tre
limiti, tutti misurati sulla 0.2.2-rc.5 su Windows:

- Un gancio gira dentro il recinto dell'agente e non può scrivere fuori dalla cartella di lavoro, quindi il promemoria
  non tiene stato: legge il registro della sessione. Serve un `node` nel `PATH` con zstd (22.15 o successivo); con uno
  più vecchio tace.
- Il gancio di fine sessione ha impiegato da 3 a 7 secondi a rispondere.
- In `headless` il promemoria è un turno in più del modello, quindi la risposta finale stampata è la replica al
  promemoria. Chi vuole la risposta del compito legge l'evento `text` precedente di `--json`.

## DeepSeek Harness con un abbonamento OpenCode Go

La harness ha un fornitore `opencode-go`. Questa patch lo usa e spegne ogni strada che spenderebbe il saldo prepagato
DeepSeek; passala con `--patch`, oppure metti le stesse voci nel `cordis.patch.yml` di un profilo:

```yaml
- id: llm-pi-ai
  config:
    providers:
      opencode-go:
        apiKeyEnv: OPENCODE_GO_API_KEY
- id: agent-default-model
  config: {provider: opencode-go, model: deepseek-v4.1-flash}
- {id: llm-deepseek, disabled: true}
- {id: llm-deepseek-account, disabled: true}
- {id: web-search-deepseek, disabled: true}
- {id: web-deepseek-api, disabled: true}
- {id: session-title-llm, disabled: true}
```

La chiave è letta per nome dall'ambiente (`headless`) o dall'archivio delle credenziali (gli altri profili). Togli
anche `DEEPSEEK_API_KEY`: senza la patch il modello predefinito è quello prepagato. Su Windows, passa il compito a
headless dall'ingresso standard (`dsh --profile headless - < task.txt`): il lanciatore è un `.cmd` e un argomento tra
virgolette lo ha rotto.

Orca avvia la harness come `dsh --profile acp`, quindi un worker ha bisogno di quelle voci nella patch del profilo
`acp`; il modello si sceglie con `--model opencode-go/deepseek-v4.1-flash`, che Orca documenta solo per il modo Chat.
Questo è letto dall'aiuto e dal pacchetto di Orca, non provato: nessun worker è stato avviato.

## DeepSeek Harness e OpenCode, misurate

Un giro ciascuna il 07/12/2026, Windows, `deepseek-v4.1-flash` via OpenCode Go in entrambe, casa e progetto finti, la
resa del motore, un server MCP finto e innocuo. Dice cosa funziona, non quale risponda meglio.

| | OpenCode 2.4.5 | DeepSeek Harness 0.2.2-rc.5 |
|---|---|---|
| Le istruzioni canoniche arrivano al modello | sì | sì |
| Una skill condivisa è visibile | sì | sì |
| Uno strumento MCP è chiamato davvero | sì, in due passi (prima cerca lo strumento) | sì, direttamente |
| Un compito senza schermo | sì, `opencode run --standalone` | sì, `dsh --profile headless` |
| Tempo e richieste al modello per le tre prove sopra | 40 s, 3 richieste (il tempo include l'avvio di un server privato) | 14 s, 2 richieste |
| Il promemoria di salvataggio scatta | sì, a una compattazione chiesta con la sua API (11 s, 1 richiesta); un worker breve non compatta mai | sì, a fine sessione (26 s, 3 richieste), dopo i due pacchetti sopra |
| Cosa ha richiesto | `-m opencode-go/deepseek-v4.1-flash`, chiave già salvata | la patch sopra, compito dall'ingresso standard |
| Senza l'impostazione giusta | un modello `deepseek/...` spende il saldo prepagato | il modello predefinito spende il saldo prepagato |
| Il guardrail del motore | sì, un plugin nativo | no |
| Offerta da Orca come agente | sì (`opencode`, `opencode2`) | sì (`dsh`) |

**Per i worker economici usa OpenCode**, nominando sempre un modello `opencode-go/`.
L'abbonamento è già dentro, vale il guardrail del motore e Orca passa il modello senza file in più.
La harness qui è stata più rapida, ma una voce di patch mancante la manda sul saldo prepagato.
