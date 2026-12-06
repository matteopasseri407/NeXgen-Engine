# Onboarding aziendale: dalla macchina nuova alla squadra pronta

🇬🇧 [English](../company-onboarding.md)

Leggi prima [team.md](team.md) per capire i ruoli, e la sua ultima sezione per i limiti di oggi (un profilo, un token del Vault, nessun segreto per persona, licenza non commerciale).
Fai i passi in ordine. Ognuno dice come capire che ha funzionato.

## 1. La macchina

1. Clona il repository in `~/KnowledgeVault` e lancia `sh install.sh` (`.\install.ps1` su Windows).
2. Segui i passi di [INIT.md](../../INIT.md). I segreti restano locali in `99-SECRETS`, mai in git.
3. Verifica: `nexgen doctor --json --summary` non riporta fallimenti.

## 2. Il suo ruolo

1. La macchina sempre accesa: `nexgen role set server`. Ogni altro PC: `nexgen role set workstation`.
2. Verifica: `nexgen role` stampa il ruolo che hai impostato.

## 3. Orca

1. Installa Orca sulla macchina e aprilo una volta. Su un computer con schermo, collega il telefono: `orca pair`.
2. Verifica: `nexgen orca plan --json` mostra il passo `orca` come `done`.
3. Su Linux, il server Orca ha bisogno dei segreti che usano i bot. Inserisci ogni valore alla tastiera di quella macchina, mai in chat.

## 4. La squadra

1. Leggi la proposta: `nexgen team plan` (aggiungi `--pack mail`, `--pack automations` o `--pack council` per i pacchetti facoltativi).
2. Apri la chat di un bot qualsiasi e chiedi di lanciare `nexgen team offer --run`. Compare una scheda per ogni bot mancante.
3. Premi **Crea** su ogni scheda. Finché non lo fai, non esiste niente.
4. Verifica: `nexgen team plan` mostra ogni ruolo come già su Orca. Rilancialo: niente viene proposto due volte.

## 5. Il bot Machine e il resto della preparazione

1. Chiedi lo stato al bot Machine. Lancia `nexgen doctor --json --summary` e risponde in una riga.
2. Chiedigli di preparare Orca: percorre `nexgen orca plan --json`, chiedendo prima di ogni passo.
3. Il plugin del pannello, se la macchina ha uno schermo, lo approvi tu: Orca chiede, tu decidi.
4. Verifica: ogni passo di `nexgen orca plan` è `done` o `not-applicable`.

## Per ogni altro computer

Ripeti i passi 1, 2, 3 e 5. Il Coordinator vive sul server, quindi `nexgen team offer` su una postazione propone il Developer e un bot Machine col nome di quel computer, e lascia stare il Coordinator.

## Prima di darlo a più persone

Il Vault ha un solo token e un solo profilo per tutti. Decidi chi può leggere cosa prima di condividerlo.
