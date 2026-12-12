# Orca su più computer

🇬🇧 [English](../orca-alignment.md)

L'account di Orca non copia niente fra computer: bot, memoria, server MCP, plugin e progetti restano su ognuno.
NeXgen confronta plugin e bot con un solo file nel Vault, `orca.yaml`, accanto al manifest MCP
(`03-INFRA/agent-universal-layer/mcp/`). Copia
[`orca.yaml.example`](../../03-INFRA/agent-universal-layer/mcp/orca.yaml.example) in `orca.yaml` nella stessa
cartella, poi modifica le voci per le tue macchine.

```yaml
schema_version: 1
plugins:
  acme.notes-panel:
    source: acme/notes-panel
    version: "1.4.0"
bots:
  Reviewer:
    purpose: Legge le pull request e ne segnala i rischi.
    agent: claude
```

## I comandi

- `nexgen orca plan [--json]`: cosa manca, è in più o è diverso su questo computer.
- `nexgen orca apply [--dry-run] [--json]`: propone i bot mancanti e stampa il comando per il resto.
- `nexgen sync` aggiunge una riga quando questo computer è diverso, e anche `nexgen doctor` ne ha una.

Senza `orca.yaml`, `nexgen orca plan` dice che plugin e bot non sono stati confrontati e indica di copiare l'esempio.
Senza Orca non c'è niente da confrontare. Il controllo dei bot funziona anche su un server senza schermo.

## Cosa resta a una persona

- **Installare, aggiornare o abilitare un plugin**, su ogni computer: è la tua approvazione. Il motore non esegue
  nessuno di quei comandi, li stampa.
- **Creare un bot.** Il motore propone solo la scheda, e Orca accetta una proposta solo dalla chat di un bot. Due
  `apply` prima di rispondere a una scheda la propongono due volte. Il modello lo imposti tu: Orca non ha l'opzione.
- **Togliere** ciò che è in più, e cambiare l'agente di un bot che esiste già.

Il pannello del motore non va in `orca.yaml`: `nexgen orca plan` e `nexgen doctor` dicono già quando Orca ne esegue
uno più vecchio. I workspace finiti sono un altro comando, `nexgen orca clean`.

## Un server il cui Orca ha una sua cartella di configurazione

Se il servizio che esegue Orca imposta `XDG_CONFIG_HOME`, i suoi bot leggono quella cartella invece di `~/.config`:
non vedono il tuo accesso a GitHub (`gh`), la tua configurazione di git e di OpenCode e i file in `environment.d`.
`nexgen doctor` dice cosa manca e stampa i collegamenti che glielo danno. Non ne crea: quella cartella l'hai scelta tu.

La memoria di un bot non si copia fra computer: ciò che va condiviso sta nel Vault. Il file non contiene segreti.
