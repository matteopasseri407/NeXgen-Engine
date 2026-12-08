# Chiavi e password

🇬🇧 [English](../secrets.md)

Alcuni server hanno bisogno di una chiave (un token API, una password). Il motore le tiene in un posto solo, cifrate,
e le dà agli assistenti e ai server che le usano. La scrivi una volta; nessun altro la vede mai.

## Cosa fa

- Il deposito è un file nel tuo Vault, `99-SECRETS/secrets.yaml.age`, cifrato con [age](https://age-encryption.org)
  per ogni macchina che hai registrato. Installa una volta il programma `age` (`winget install FiloSottile.age`,
  `brew install age`, `apt install age`).
- Ogni macchina ha la sua chiave, in `~/.config/nexgen/secrets/`, leggibile solo da te e mai in git.
- Dopo ogni modifica il motore scrive `~/.config/nexgen/secrets.env` (solo tuo). I server che il motore avvia, i timer
  e i file di chiavi di OpenCode lo leggono da lì; una chiave che nessun server dichiara non viene caricata.
- Per usare le stesse chiavi su un'altra macchina, pubblica con `nexgen vault push` e fai sync lì: il file viaggia
  cifrato, e `nexgen secret list` su una macchina che già lo legge aggiunge quella nuova.

## I quattro comandi

- `nexgen secret status`: quali chiavi servono ai server e a questa macchina mancano, per nome; le variabili di configurazione (non sono segreti) sono elencate a parte, ognuna col comando che la fornisce, oppure è detto che non esiste.
- `nexgen secret set <NOME>`: chiede il valore alla tastiera, nascosto. `--this-host` lo tiene solo su questa macchina.
- `nexgen secret remove <NOME>`: la toglie. `--revoked` dice che la chiave è morta, così non si potrà più salvare.
- `nexgen secret list`: i nomi salvati, mai un valore.

`--json` dà un solo oggetto JSON; `--dry-run` mostra cosa farebbero `set` e `remove` senza cambiare niente.

**Se avevi già un gestore nel tuo Vault** (`03-INFRA/scripts/nexgen-secrets.py`):
- Il vecchio nome `nexgen-secrets` continua a lanciare quello, intatto, così i tuoi script funzionano; `nexgen secret` è sempre quello del motore.
- Senza un gestore tuo, `nexgen-secrets` va a quello del motore, e `set-host`, `rename` e `doctor` rispondono ancora; `get` e `set-oauth` no (un valore salvato non si stampa mai) e dicono cosa usare.
- Il deposito è lo stesso file con la stessa chiave di macchina: il motore legge ciò che ha scritto il tuo gestore, senza conversione.

## Cosa può e non può fare un bot

Un bot può lanciare `status` e `list`, dirti quale chiave manca e quale comando la aggiunge, e lanciare `set` o
`remove` con `--dry-run`. Un bot non può dare un valore a `set`: il valore si legge solo da una tastiera, mai da un
argomento, da una variabile d'ambiente o da una pipe, quindi non compare nell'elenco dei processi né nella chat.
Senza tastiera `set` si ferma e dice di lanciare il comando alla macchina. Niente qui stampa un valore, una sua parte
o la sua lunghezza.
