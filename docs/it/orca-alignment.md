# Orca su più computer

🇬🇧 [English](../orca-alignment.md)

L'account di Orca non copia niente fra computer: bot, memoria, server MCP, plugin e progetti restano su ognuno.
NeXgen tiene allineati plugin e bot da un solo file nel Vault, `orca.yaml`, accanto al manifest MCP
(`03-INFRA/agent-universal-layer/mcp/`). Si parte da
[`orca.yaml.example`](../../03-INFRA/agent-universal-layer/mcp/orca.yaml.example).

## I comandi

- `nexgen orca plan [--json]`: cosa manca, è in più o è diverso su questo computer.
- `nexgen orca apply [--dry-run] [--json]`: esegue ciò che non richiede una persona e stampa il comando per il resto.
- `nexgen sync` aggiunge una riga quando questo computer è diverso, e anche `nexgen doctor` ne ha una.

Senza `orca.yaml`, o senza Orca, non succede niente. Funziona anche su un server senza schermo.

## Cosa resta a una persona

- **Approvare un plugin che esegue codice**, su ogni computer. Il motore non passa mai un'approvazione a Orca.
- **Creare un bot.** Il motore propone solo la scheda, e Orca accetta una proposta solo dalla chat di un bot. Due
  `apply` prima di rispondere a una scheda la propongono due volte. Il modello lo imposti tu: Orca non ha l'opzione.
- **Togliere** ciò che è in più, e cambiare l'agente di un bot che esiste già.

Un aggiornamento che non chiede nuovi accessi conserva l'approvazione data, quindi `apply` può portarlo. È la regola di Orca.

## Un server il cui Orca ha una sua cartella di configurazione

Se il servizio che esegue Orca imposta `XDG_CONFIG_HOME`, i suoi bot leggono quella cartella invece di `~/.config`:
non vedono il tuo accesso a GitHub (`gh`), la tua configurazione di git e di OpenCode e i file in `environment.d`.
`nexgen doctor` dice cosa manca e stampa i collegamenti che glielo danno. Non ne crea: quella cartella l'hai scelta tu.

La memoria di un bot non si copia fra computer: ciò che va condiviso sta nel Vault. Il file non contiene segreti.
