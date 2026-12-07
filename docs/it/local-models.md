# Modelli locali

🇬🇧 [English](../local-models.md)

I modelli locali servono per i dati delicati che non devono uscire dall'azienda e per i lavori leggeri che non devono
consumare un piano. Una scheda video ne tiene pochi, di solito uno, e Orca non lo sa. `nexgen local` dichiara i
modelli di un computer, li accende e li spegne, e li porta nelle CLI come fornitori locali.

## Dichiarare un modello

Un file per computer, fuori dal repository e dal Vault: `~/.config/nexgen/local-models.yaml`
(`NEXGEN_LOCAL_MODELS` indica un altro file). L'esempio commentato è
`03-INFRA/agent-universal-layer/templates/local-models.yaml.example`. Tre tipi di voce:

- llama.cpp: `nexgen local add piccolo --model ~/models/piccolo.gguf --ctx 32768 --vram-gb 6 --preset qwen4`
- Strata: `nexgen local add grande --engine strata --profile app-1 --port 18500`
  (`strata profile list` elenca i profili; la porta la decide il profilo)
- comandi tuoi: scrivi a mano nel file `start`, `stop`, `health` e `opencode_model`.

`--program` indica il percorso completo di `llama-server` o `strata` quando non è nel PATH. `--preset` copia nel tuo
file i valori di campionamento, che poi cambi; ognuno viene da una pagina della documentazione Unsloth, elencata in
`03-INFRA/scripts/nexgen_local/presets.py`. Un client può sostituirli a ogni richiesta. Se un server Strata chiede una
chiave, dai solo il NOME della variabile: `--api-key-env`. `nexgen local list` e `remove <nome>` completano l'insieme.

## Accendere e spegnere

Tutti i comandi accettano `--json` (in errore: `ok: false`, `error`, `remedy`, codice diverso da zero); quelli che
scrivono accettano `--dry-run`. Nessuno fa domande o mette in coda.

- `nexgen local use <nome> [--minutes N] [--force]`: ferma ciò che non ci sta insieme, avvia questo senza nessuna
  finestra, aspetta il controllo di salute e lo segna in uso (15 minuti se non dici altro). Se non può, dice perché:
  programma mancante, file del modello mancante, porta occupata, memoria insufficiente, nessuna risposta in tempo
  (con le ultime righe del log).
- `nexgen local stop`: ferma ciò che risponde e libera l'uso. `nexgen local status`: sola lettura; `safe` è falso
  quando un modello gira fuori dal blocco o quelli accesi non stanno sulla scheda (`problems` dice cosa fare).

## Poca memoria video

I modelli girano uno alla volta, a meno che ognuno dichiari `vram_gb` e la somma stia in `gpu_vram_gb` (o, se non lo
dichiari, in ciò che riporta `nvidia-smi`). Anche il desktop usa memoria: dichiara quella davvero libera. Chiedere un
altro modello mentre uno è in uso viene rifiutato (codice 3, chi lo tiene e fino a quando). Un modello più grande
della scheda non viene avviato. Con poca memoria riduci `ctx` o `gpu_layers`.

## Nelle CLI

Dopo `nexgen sync`, ogni modello llama.cpp o Strata è un fornitore `nexgen-local-<nome>` su 127.0.0.1. Non diventa mai
il predefinito. `nexgen plan` dice quali CLI lo ricevono: OpenCode e Codex sì (a Codex serve un contesto di almeno
25000 token: `codex -c model_provider=nexgen-local-<nome> -m <modello>`); Claude, Antigravity, OpenClaw e dsh no.
Non eseguire mai `strata connect ... --write`: rende il modello locale il predefinito di una CLI. Le voci con comandi
tuoi tengono il fornitore che hai configurato tu.

## Dal telefono: un bot per modello

`nexgen orca plan` propone un bot per ogni modello dichiarato, come scheda che approvi; sulla scheda scegli il modello.
Il bot controlla `nexgen local status`, accende il suo modello con `nexgen local use <nome>`, salva nel Vault i fatti
duraturi e non chiede mai segreti in chat. Un bot la cui chat gira SU un modello spento non può rispondere: prima chiedi
al bot Macchina (che gira su un piano) di "accendere <nome>", poi parla con il bot del modello.

Il doctor controlla il file quando esiste: programmi, file dei modelli, porte occupate da altri, memoria.
Log: `~/.local/state/nexgen/local-lane/models/<nome>.log`.
