# Riordino notturno del Vault

🇬🇧 [English](../vault-tidy.md)

`nexgen vault tidy` è un giro senza sorveglianza che tiene in ordine il Vault condiviso. Ogni bot tiene la propria
memoria di lavoro (`MEMORY.md` e `memory/*.md` nella sua casa, di solito `~/.orca/bots/<nome>/`). Il Vault è il
cervello comune: decisioni, stato dei progetti, procedure, fatti utili a più bot o computer. Il giro porta i fatti
durevoli dal primo al secondo e riordina il Vault stesso.

## Cosa fa un giro

1. **Controllo (senza modello).** `nexgen vault tidy --check` esce con `0` solo se dall'ultimo giro sono cambiate le
   memorie dei bot di questo computer o il Vault, altrimenti con `1`. Usalo come precontrollo di un'automazione
   pianificata: una notte senza novità non avvia nessun modello.
2. **Raccolta.** Le righe e le note di memoria dei bot nuove o cambiate, e le note del Vault toccate dall'ultimo giro,
   vengono numerate (`m1`, `v1`, ...). Le cartelle, i prefissi, le etichette e i bot sensibili della configurazione
   sono sempre esclusi, prima che il modello veda qualcosa.
3. **Si chiede un solo modello senza strumenti** un array JSON di operazioni:
   - `promuovi`: una riga di memoria di un bot diventa una nota del Vault, con autore il bot e questo computer.
   - `unisci`: due note dicono la stessa cosa; il testo della sorgente viene aggiunto alla destinazione e la sorgente
     viene archiviata.
   - `archivia`: una nota finita o superata si sposta sotto la cartella di archivio. Non si cancella niente.
   - `collega`: un collegamento rotto viene puntato a una nota che esiste.
4. **Ogni operazione viene controllata.** Riferimenti sconosciuti, collisioni, note inesistenti e percorsi non sicuri
   vengono rifiutati con un motivo. Valgono i limiti: al massimo `limits.operations` operazioni valide per giro e al
   massimo un quinto delle righe di memoria dei bot può uscire per giro.
5. **Applica o proponi.**
   - `proponi`: si scrive solo un rapporto nella cartella di stato. Nel Vault e nella memoria dei bot non cambia nulla.
   - `applica` (predefinito) ricade per ora su `proponi` su tutti i profili. Il rapporto indica il seguito necessario:
     un client riusabile e autenticato per `vault-library`, che scriva con il token del computer e registri il bot o il
     computer d'origine come autore. Finché il client non esiste, le note e le memorie dei bot restano intatte.

La modalità richiesta `applica` non aggira l'API di scrittura del Vault e non crea commit in una copia locale. La
proposta si può rivedere mentre il client di scrittura MCP è ancora da realizzare.

## Configurazione

Il file è `03-INFRA/agent-universal-layer/vault-tidy.yaml` dentro il Vault. Ogni chiave è facoltativa; i valori
predefiniti sono il contratto sicuro. `NEXGEN_TIDY_CONFIG` oppure `--config PERCORSO` leggono un altro file.

```yaml
mode: applica            # oppure proponi
model:
  # Il comando riceve il prompt sullo standard input e stampa la risposta sullo standard output. Scegli un modello
  # senza strumenti: va bene un modello locale gratuito o economico, perché il materiale sensibile è escluso prima.
  command: ["ollama", "run", "qwen2.5:3b"]
  timeout_seconds: 300
promote_folder: 01-NOTES
archive_root: 99-ARCHIVE
exclude:
  folders: [99-secrets, secrets, finance, finances, identity, identity-documents, mail, email]
  prefixes: ["03-INFRA/agent-universal-layer/"]
  tags: [secret, secrets, finance, finances, identity, identity-documents, mail]
  bots: []               # nomi delle cartelle dei bot da non leggere mai
limits:
  operations: 20
  notes: 25
  rows: 40
  first_run_days: 7
```

I predefiniti escludono cartelle ed etichette per segreti, finanze, documenti d'identità e posta, oltre alle cartelle
interne del motore. Le cartelle dei bot vengono lette solo se contengono `bot.json` e `SOUL.md`. Aggiungi le tue
cartelle o etichette sensibili in `exclude` prima del primo giro in `applica`.

## Comandi

| Comando | Modello | Scrive |
| --- | --- | --- |
| `nexgen vault tidy --check` | no | niente |
| `nexgen vault tidy --dry-run` | sì | un rapporto nella cartella di stato |
| `nexgen vault tidy` | sì | rapporto; `applica` ricade per ora su `proponi` |
| aggiungi `--json` | | output leggibile dalle macchine |

Lo stato e i rapporti stanno nella cartella del motore sotto `vault-tidy/`. Un giro di proposta non fa avanzare lo
snapshot: le stesse proposte tornano finché un passaggio successivo non le elabora.

## Test

`03-INFRA/agent-universal-layer/tests/test_nexgen_vault_tidy.py` costruisce un Vault e una casa di bot usa e getta in
una cartella temporanea. Nessun modello viene avviato e il Vault vero non viene toccato.
