# I sei assistenti, e cosa il motore porta a ciascuno

🇬🇧 [English](../clis.md)

Il motore mette le stesse regole, gli stessi server e le stesse skill su sei assistenti. Questa pagina dice, per
ciascuno, cosa riceve e cosa no. Uno spazio vuoto è una cosa che il motore non fa per quell'assistente, non una
dimenticanza.

| Assistente | Istruzioni | Server MCP | Skill | Promemoria di salvataggio | Non portato |
|---|---|---|---|---|---|
| Claude Code | `~/.claude/CLAUDE.md` punta alle regole canoniche | `~/.claude.json` | `~/.claude/skills` | all'avvio, prima della compattazione, a fine sessione | |
| Codex | `~/.codex/AGENTS.md` | `~/.codex/config.toml` | `~/.codex/skills` e la cartella condivisa | prima della compattazione, a fine sessione | |
| Antigravity | `~/.gemini/config/AGENTS.md` | `~/.gemini/config/mcp_config.json` | le tre cartelle che legge | a fine sessione | nessun evento di compattazione a cui agganciarsi |
| OpenCode | `~/.config/opencode/AGENTS.md` | `mcp.servers` della sua configurazione | `~/.agents/skills` condivisa | prima della compattazione | nessun gancio di fine turno |
| OpenClaw | un blocco marcato in cima all'`AGENTS.md` di ogni workspace degli agenti | `mcp.servers` in `~/.openclaw/openclaw.json` | `~/.agents/skills` condivisa | nessuno | il suo plugin di guardia e tutto il resto che il motore faceva girare per lui |
| DeepSeek Harness | `$DSH_HOME/AGENTS.md`, un collegamento alle regole canoniche | una patch per profilo, vedi sotto | `~/.agents/skills` condivisa | nessuno | il suo ponte per i ganci di Claude Code è un pacchetto opzionale che l'app non installa |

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

## DeepSeek Harness e OpenCode, viste dal motore

Questo è ciò che il motore porta e ciò che i prodotti documentano. Non misura quale risponda meglio o costi meno:
nessuno ha fatto girare un modello per scriverlo.

| | OpenCode | DeepSeek Harness |
|---|---|---|
| Server MCP dal manifest | sì | sì, in ogni profilo servito |
| Istruzioni canoniche | sì | sì |
| Skill condivise | sì | sì |
| Il guardrail del motore | sì, un plugin nativo | no |
| Promemoria di salvataggio | prima della compattazione | nessuno |
| Un compito, senza schermo, per un worker | `opencode run` | `dsh --profile headless "task"`: flusso di eventi `--json`, `--session-id` per riprendere, codice di uscita 0 o 1 |
| Offerta da Orca come agente | sì (`opencode`, `opencode2`) | sì (`dsh`), avviata come `dsh --profile acp` |
| Segreti di un server | i riferimenti della sua configurazione | `${credential:NAME}`, o l'ambiente di avvio in `headless` |

Cosa questo non decide: qualità del modello, velocità e quanto costa un compito sul saldo prepagato.
