# Ruoli della macchina

🇬🇧 [English](../roles.md)

Una macchina è il **server** sempre acceso oppure una **workstation**. Il motore si installa allo stesso modo su
entrambe (`sh install.sh`, o `.\install.ps1` su Windows); il ruolo gli dice solo due cose.

| Ruolo | Cosa significa |
|---|---|
| `server` | La macchina che resta accesa. Il suo checkout del Vault è un lettore: `nexgen pull` lo porta solo avanti in fast-forward, ciò che c'è di locale finisce su un branch `quarantine/diverged-*`, e `vault-push` si rifiuta di pubblicare da lì. Le note si scrivono tramite `vault-library`, che possiede il worktree che pubblica. `nexgen deploy` ricostruisce lo stack del Vault solo qui. |
| `workstation` | Un PC qualsiasi su cui lavori. Committa e pubblica da sé le modifiche al Vault. |

## Registrare il ruolo

```bash
nexgen role                    # cosa ha registrato questa macchina, e dove
nexgen role set server         # la macchina sempre accesa
nexgen role set workstation    # ogni altro PC
```

Il ruolo si scrive nello stato proprio della macchina (`<state dir>/nexgen/role.json`), mai dentro il Vault: un pull che
rende il clone di sola lettura lo ripristinerebbe. Una macchina senza nulla registrato lo dice e resta com'era.
Le macchine configurate prima del file di ruolo si riconoscono ancora dalla riga `machines` del profilo utente.
