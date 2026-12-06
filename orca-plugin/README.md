# NeXgen

Due pannelli nella barra laterale destra di Orca, e un worker che parla con il motore NeXgen installato su questa macchina.

- `NeXgen: stato` mostra versione del motore, ultimo giro di allineamento, verdetto del doctor e quante voci vede ogni CLI.
- `NeXgen: strumenti` mostra un solo elenco di server MCP e di skill, con dentro cosa vede ognuna delle quattro CLI: acceso, a richiesta, oppure non previsto.

L'idea: Orca oggi mostra lo stesso connettore una volta per CLI. Qui compare una volta sola, con le CLI in colonna.

## Come è fatto

- `orca-plugin.json`: manifest, due pannelli e una impostazione (`nexgenPath`).
- `src/worker.ts`: `export default function activate(orca)`; risponde alle richieste dei pannelli.
- `src/nexgen.ts`: trova l'eseguibile `nexgen`, lancia i comandi del motore con un timeout e legge la loro risposta JSON.
- `src/panels/*.tsx`: i due pannelli, con i componenti di Orca.
- `src/protocol.ts`: le forme delle richieste, condivise da pannelli e worker.
- `src/*.test.ts(x)`, `src/panels/*.check.ts`: test e scenari di resa.

Orca traspila i file quando li carica: nessun passo di build.

## Sviluppo

```sh
orca plugin validate .
orca plugin test .
orca plugin check .     # rende i pannelli una volta, senza caricarli nell'Orca del proprietario
npx -p typescript tsc -p .
```

Il percorso del motore si trova da solo. Se il pannello dice che non lo trova, compila **Percorso di nexgen** nelle impostazioni del plugin: serve `nexgen` installato su questa macchina.
