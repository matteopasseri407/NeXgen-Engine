# Disinstallazione

🇬🇧 [English](../uninstall.md)

```bash
nexgen uninstall        # mostra cosa toglierebbe e cosa resta
nexgen uninstall --yes  # lo fa
```

Toglie ciò che il motore ha scritto su questo computer, per ogni assistente: comandi, stato e il suo ambiente Python,
collegamenti e copie delle skill, ganci, i suoi connettori e le sue righe nei file di configurazione, unit di systemd,
attività pianificate di Windows e script di avvio. Un file a cui aveva solo aggiunto qualcosa torna al tuo testo,
con i permessi che aveva. Se si interrompe, basta rilanciare `nexgen uninstall --yes`. Dopo una disinstallazione
riuscita il comando risponde `command not found`: è giusto così, perché anche il comando è tra le cose tolte.

**Resta di proposito, e il comando lo dice:**

- il tuo Vault: note, segreti, profilo e tutto ciò che non hai ancora salvato con un commit. Se vuoi, cancella tu la cartella;
- uno script o una cartella del motore che hai modificato, o il motore installato se contiene commit o uno stash che
  non esistono altrove: ormai è tuo;
- una copia di sicurezza che può contenere qualcosa che il tuo file non ha più;
- il profilo del browser degli agenti, perché contiene i tuoi accessi, e i tuoi file che un aggiornamento ha messo da parte;
- un'attività pianificata che Windows rifiuta di eliminare, con il comando da amministratore.

**Non ancora coperto.** Su Windows togli a mano, se li hai, l'indirizzo del server impostato da un'installazione su più
macchine e l'identità usata per le notifiche.

```powershell
reg delete HKCU\Environment /v VAULT_LIBRARY_URL /f
reg delete HKCU\Software\Classes\AppUserModelId\NeXgen.Engine /f
Remove-Item "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\NeXgen Engine.lnk"
```

I connettori avviati con Docker qui o su un server restano accesi: `nexgen stack down` ferma quelli locali (lancialo
prima), su un server usa `docker compose down` in ogni cartella sotto `03-INFRA/deploy/`.
