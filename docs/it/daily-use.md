# Ogni giorno, dal telefono

🇬🇧 [English](../daily-use.md)

Scrivi a un bot in Orca, dal telefono o dal computer. Il bot è il bot Machine di quel computer. Lancia i comandi del
motore, che non fanno mai domande e rispondono in una forma che un bot legge, e ti dice il risultato in poche righe.

Questi comandi gestiscono i server del manifest privato; aggiungi prima un server di terzi con `nexgen mcp add`.

## Cosa chiedere, e cosa lancia il bot

| Tu scrivi | Il bot lancia |
|---|---|
| "Come sta questo computer?" | `nexgen doctor --json --summary` |
| "C'è qualcosa fuori linea?" | `nexgen plan --json` |
| "Sistemalo." | `nexgen sync` |
| "C'è una versione nuova?" | `nexgen update --check --json` |
| "Le skill di terzi sono aggiornate?" | `nexgen skills update --check --json` |
| "I server di terzi sono aggiornati?" | `nexgen mcp update --check --json` |
| "Che server ha Codex?" | `nexgen mcp plan --json` |
| "Cosa c'è dentro lazy-mcp?" / "Cosa non uso mai?" | `nexgen mcp plan --inside --json` |
| "Monta quel server direttamente." | `nexgen mcp exposure <nome> eager --dry-run --json`, poi senza; `lazy` lo rimette indietro |
| "Spegni il server filesystem per Codex." | `nexgen mcp target filesystem --cli codex off --json` |
| "Che skill ci sono?" | `nexgen skill list --json` |
| "Spegni quella skill per OpenCode." | `nexgen skill target <nome> --cli opencode off --json` |
| "Aggiungi questa skill." | `nexgen skill add <nome> --source vault` oppure `--source <proprietario/repo>`, prima con `--dry-run`; una tenuta ferma solo dopo il tuo sì: `--approve` |
| "Togli quella skill." | `nexgen skill remove <nome> --json` |
| "Aggiungi questo server." | `nexgen mcp add ...`, prima con `--dry-run` |
| "Togli quel server." | `nexgen mcp remove <nome> --json` |
| "Prova prima questo server." | `nexgen mcp try <nome> --command <programma> --dry-run --json`, poi senza |
| "Tieni il server in prova." | `nexgen mcp promote <nome> --json` |
| "Chiudi la prova." | `nexgen mcp drop <nome> --json` |
| "I server rispondono davvero?" | `nexgen mcp check --json` |
| "Rimetti a posto le skill." | `nexgen skills sync --json` |
| "Rigenera l'indice delle skill." | `nexgen skills index --json` |
| "Segui il motore per le sue skill." | `nexgen skills adopt --all --dry-run --json`, poi senza |
| "Ferma i servizi dei connettori." | `nexgen stack down --json` |
| "Prendi in carico i server di Codex." | `nexgen import --from codex --json`, poi con `--apply` |
| "Cosa ha messo da parte il sync?" | `nexgen vault quarantine --json`; per cancellarne uno, `--delete <ramo> --yes` |
| "Usa quel remoto per il Vault." | `nexgen config authoritative_remote <nome> --dry-run --json`, poi senza |
| "Prepara Orca." | `nexgen orca plan --json`, poi ogni passo |
| "Fai la pulizia di fine lavoro." | `nexgen orca clean --json`, poi `nexgen orca clean --apply --json` (aiutanti e programmi rimasti accesi; `--terminals` chiude anche i terminali fermi; gli spazi finiti li toglie la Workspace Cleanup di Orca) |
| "Proponi la squadra." | `nexgen team plan --json`, poi `nexgen team offer --run` dalla chat di un bot; premi tu **Crea** |
| "Usa il modello locale." | `nexgen local use <nome> --json` |

## Come va una modifica

Tutto ciò che scrive procede in quattro mosse, e tu fai solo la seconda:

1. Il bot mostra cosa cambierebbe, con `--dry-run` o `nexgen plan`.
2. Tu dici sì, oppure no.
3. Il bot lo esegue.
4. Il bot controlla con il doctor e ti dice com'è andata.

Questi vogliono un sì ogni volta: aggiornare il motore, togliere un server, creare un bot. Un bot nasce solo quando
premi **Crea** sulla sua scheda in Orca.

## Uno scambio vero

> **Tu:** spegni il server filesystem per Codex
> **Bot:** Spengo `filesystem` solo per Codex. Claude, OpenCode e Antigravity lo tengono. Lo faccio?
> **Tu:** sì
> **Bot:** Fatto. Doctor: tutto a posto. Codex vede il cambiamento al prossimo avvio.

Dietro, il bot ha lanciato `nexgen mcp target filesystem --cli codex off --dry-run`, poi lo stesso senza `--dry-run`, poi il doctor.

## I segreti

Se manca una chiave, il bot dice quale, per nome. Non ti chiede mai il valore in chat: lo scrivi alla tastiera di quel
computer. Il Vault non tiene i segreti in chiaro, vedi [SECURITY.it.md](../../SECURITY.it.md).

## Senza il bot

Ogni riga qui sopra funziona anche in un terminale. Aggiungi `--help` per vedere le opzioni di un comando.
