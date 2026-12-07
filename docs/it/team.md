# La squadra di bot

🇬🇧 [English](../team.md)

NeXgen porta le stesse skill, gli stessi server MCP, le stesse istruzioni, gli stessi segreti e la stessa memoria (il Vault) su ogni CLI e su ogni macchina.
Orca sta davanti: bot, chat, worker e un'app per il telefono. La squadra è l'insieme di base di bot che NeXgen propone, per governare una macchina da una chat.

Niente nasce senza di te. Il motore propone una scheda per ogni bot, e il bot esiste quando premi **Crea**.

## I ruoli

Un file YAML per ruolo in `03-INFRA/agent-universal-layer/team/roles/`, elencati in `team.yaml`.
Un ruolo ha un `id`, un `name` neutro, uno scopo di una frase (`purpose`), dove vive (`lives`: `server`, `every-machine`, `any`), una fascia (`tier`: `frontier`, `standard`, `light`, `local`, mai un fornitore o un modello), le regole del bot (`soul`), le `skill` e i server `mcp` che si aspetta, gli `spaces` del Vault che legge e scrive, e le `automations` facoltative.

Ogni `soul` dice le stesse tre cose: non cambiare niente fuori dalla chat finché la persona non lo dice, salvare nel Vault i fatti durevoli senza che venga chiesto, mai un segreto in chat.

| Pacchetto | Ruolo | Cosa fa |
|---|---|---|
| core | Coordinator | La porta d'ingresso, sul server: smista le richieste e riferisce. |
| core | Developer | Il codice: dirige i worker, non pubblica senza un sì. |
| core | Machine | Uno per computer: governa NeXgen su quella macchina dal telefono. |
| automations | Automations | Costruisce e mantiene flussi e automazioni. |
| mail | Mail | Legge solo ciò che le regole non sistemano; non risponde e non cancella senza un sì. |
| council | Council | Tre consiglieri di fornitori diversi, solo su richiesta, costo detto prima. |
| local | Local | Dati delicati e lavori leggeri con il modello di questo computer, un solo modello locale alla volta. |

## Tre comandi

```bash
nexgen team plan [--pack <nome>]... [--json]     # sola lettura: per ruolo, dove va, se Orca ce l'ha, cosa manca qui
nexgen team offer [--pack <nome>]... [--role <id>]... [--run] [--json]
nexgen orca plan [--json]                        # sola lettura: i passi che preparano Orca, con stato e chi li lancia
```

`team plan` valida i file dei ruoli, poi dice per ogni ruolo dove va (da `nexgen role` e da `lives`), se Orca ha già un bot per quello scopo, e quali skill, server MCP e spazi del Vault mancano su questa macchina.
Un bot si riconosce da un marcatore all'inizio del suo scopo, `[nexgen-role:<id>]` (`@<computer>` per il ruolo Machine).
`team offer` stampa il comando esatto `orca bot create --offer ...` per ogni ruolo che Orca non ha; con `--run` lo passa a Orca.
Orca accetta una proposta solo dalla chat di un bot: fuori da lì il motore lo dice in una riga.
Una seconda esecuzione non ripropone ciò che esiste. Senza Orca installato, ogni comando lo dice e si ferma senza errore.
Su una macchina che dichiara modelli locali (`~/.config/nexgen/local-models.yaml`), `orca plan` aggiunge un passo `local-models`, `done` quando la dichiarazione è usabile.

## Dal telefono, in cinque passi

1. Sulla macchina: installa il motore e Orca, poi `nexgen role set server` se è quella sempre accesa.
2. Nella chat di un bot qualsiasi scrivi: "prepara Orca". Il bot legge `nexgen orca plan --json` e procede passo per passo, chiedendo prima di ognuno.
3. Lancia `nexgen team offer --run`. Premi **Crea** su ogni scheda dal telefono.
4. Chiedi lo stato al bot Machine. Risponde in una riga, poi al massimo cinque righe di numeri.
5. Chiedi una modifica ("spegni quel server MCP per Codex"). Mostra cosa cambierebbe, aspetta il tuo sì, esegue e controlla con il doctor.

## Cosa la squadra non fa oggi

Il modello di sicurezza e di identità resta mono-utente: un profilo e un token del Vault per tutti, nessun segreto per persona, nessun audit per persona.
Leggi [org-deployment.md](org-deployment.md) e [SECURITY.it.md](../../SECURITY.it.md) prima di condividere un Vault fra più persone.
La licenza è PolyForm Noncommercial 1.0.0 e non esiste una licenza commerciale ([COMMERCIAL.md](../../COMMERCIAL.md)): valutarlo internamente va bene, usarlo in un lavoro pagato non è coperto.
