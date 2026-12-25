# NeXgen Engine

<p align="center">
  <picture>
    <source srcset="assets/nexgen-architecture-banner.webp" type="image/webp">
    <img src="assets/nexgen-architecture-banner.png" alt="NeXgen Engine, livello operativo per l'AI" width="100%" loading="eager">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/matteopasseri407/NeXgen-Engine/actions/workflows/ci.yml"><img src="https://github.com/matteopasseri407/NeXgen-Engine/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/matteopasseri407/NeXgen-Engine/releases/latest"><img src="https://img.shields.io/github/v/release/matteopasseri407/NeXgen-Engine?display_name=tag&label=latest%20version" alt="Ultima versione"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-blue" alt="Licenza"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-00E5B8?logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/platform-linux%20%7C%20windows-lightgrey" alt="Linux e Windows">
</p>

<p align="center">
  <a href="README.md">🇬🇧 English</a> · <a href="docs/it/README.md">Guide</a> · <a href="CHANGELOG.md">Changelog</a>
</p>

NeXgen Engine è il kit che sta sotto Orca. Orca è la porta d'ingresso: bot, chat, worker e un'app per il telefono.
NeXgen porta le stesse skill, gli stessi server MCP, le stesse istruzioni, gli stessi segreti e la stessa memoria (il
Vault) su ogni CLI e su ogni computer che usi.

È per chi paga più abbonamenti AI e per le piccole aziende che vogliono lo stesso assetto su ogni computer senza farlo a
mano. Questa parte Orca non la fa: tiene Claude Code, Codex, OpenCode, Antigravity, OpenClaw e DeepSeek Harness configurati allo stesso modo,
controlla che lo siano ancora, tiene i segreti in un posto solo e ricorda in file semplici che puoi leggere.

## Per cominciare

Linux, una riga dopo l'altra nella stessa finestra:

```bash
git clone https://github.com/matteopasseri407/NeXgen-Engine.git ~/KnowledgeVault
cd ~/KnowledgeVault
sh install.sh                          # lancia nexgen init, che chiede della memoria
export PATH="$HOME/.local/bin:$PATH"   # così questa finestra trova il comando nexgen
nexgen orca plan                       # i passi che preparano Orca qui
```

Windows PowerShell:

```powershell
git clone https://github.com/matteopasseri407/NeXgen-Engine.git "$HOME\KnowledgeVault"
cd "$HOME\KnowledgeVault"
.\install.ps1
$env:Path = "$HOME\.local\bin;$env:Path"
nexgen orca plan
```

Poi scrivi al tuo bot in Orca. Il bot esiste solo dopo che premi **Crea** sulla sua scheda in Orca. `nexgen init --yes` non chiede niente e tiene la memoria su questo computer.
La memoria può anche stare su un tuo server, o essere condivisa da un'azienda: le tre forme, e gli altri modi di installare, sono in [docs/it/first-start.md](docs/it/first-start.md).

Su Linux pulito servono Git e Python 3.11 o più recente. L'installer richiede anche il supporto Python `venv`; su Ubuntu installalo con `sudo apt install git python3 python3-venv`. `curl` non serve per i passaggi di clonazione e installazione qui sopra (si usa solo con il comando facoltativo per installare `uv` quando manca Python). Node.js/npm sono facoltativi: servono per i promemoria di salvataggio (senza Node non ne viene registrato nessuno e `nexgen doctor` lo dice) e per i connettori MCP o le skill installati tramite `npx`.

L'installer mette i comandi in `~/.local/bin` e non modifica i file della shell: la riga qui sopra vale per la finestra in cui sei. Per le finestre nuove, aggiungi la riga che l'installer stampa al file che nomina. Su un computer senza schermo, avvia Orca come server remoto con `orca-ide serve`; consulta la [guida ai server remoti di Orca](https://orca.dev/docs/remote-servers).

## Tre cose da sapere

1. **Scrivi al tuo bot.** Di' cosa vuoi con parole tue. Il bot lancia i comandi del motore e risponde in poche righe.
2. **Guarda le schede.** Quando il bot propone qualcosa, per esempio un bot nuovo o un aggiornamento, Orca lo mostra come scheda.
3. **Rispondi sì o no.** Niente che cambi il tuo assetto succede prima del tuo sì.

## I comandi, per quello che vuoi fare

Li lancia il tuo bot. Puoi lanciarli anche tu.

| Vuoi | Comando |
|---|---|
| Sapere se va tutto bene | `nexgen doctor` |
| Vedere cosa è fuori linea | `nexgen plan` |
| Sistemarlo | `nexgen sync` |
| Vedere cosa è installato e di chi è | `nexgen info` |
| Aggiornare il motore | `nexgen update` |
| Aggiornare skill o server di terzi | `nexgen skills update`, `nexgen mcp update` |
| Spegnere un server o una skill per una sola CLI | `nexgen mcp target`, `nexgen skill target` |
| Aggiungere o togliere un server | `nexgen mcp add`, `nexgen mcp remove` |
| Preparare Orca e la squadra di bot | `nexgen orca plan`, `nexgen team plan` |
| Usare un modello che gira su questo computer | `nexgen local status`, `nexgen local use` |
| Passare le tue note agli altri computer | `nexgen vault push` |

`--dry-run` mostra senza cambiare niente e `--json` serve a un bot. `--yes` dipende dal comando: usalo con `nexgen init`, `nexgen update`, `nexgen vault quarantine --delete` o `nexgen vault groom apply` solo se l'help del comando lo indica. Non è un'opzione generale. Aggiungi `--help` a ogni comando.

## Guide

[Primo avvio](docs/it/first-start.md) · [Ogni giorno, dal telefono](docs/it/daily-use.md) · [Aggiornare](docs/it/updating.md) ·
[Squadra e azienda](docs/it/team.md) · [Salvataggio](docs/it/auto-save.md) · [Browser](docs/it/browser.md) ·
[Modelli locali](docs/it/local-models.md) · [Il pannello in Orca](docs/it/panel.md) · [Tutte le pagine](docs/it/README.md) ·
[Sicurezza](SECURITY.it.md) · [Contribuire](CONTRIBUTING.it.md) · [Disinstallare](docs/it/uninstall.md)

## Dove gira

| Sistema | Stato | Su quale evidenza |
|---|---|---|
| Linux | **rilasciato** | la piattaforma su cui viene sviluppato e usato ogni giorno; il ciclo completo (install, allineamento, doctor, grooming, update) gira qui e in CI |
| Windows | **rilasciato** | verificato su hardware reale e in CI; esecuzione Python nativa completa, shim dei comandi nativi e allineamento completo delle CLI |
| macOS | **non testato** | condivide i percorsi POSIX con Linux e dovrebbe funzionare, ma nessuno l'ha provato da capo a fondo; considera un guasto qui come previsto, e segnalarlo come utile |

| Assistente | Stato | Cosa è coperto |
|---|---|---|
| Claude Code | **completo** | istruzioni, connettori MCP, skill, guardrail |
| Codex | **completo** | istruzioni, connettori MCP, skill |
| OpenCode | **completo** | istruzioni nei file di scope, connettori MCP, plugin e permessi nativi, skill |
| Antigravity | **completo** | istruzioni, connettori MCP, skill |
| OpenClaw | **completo** | istruzioni, connettori MCP, skill; nessun promemoria di salvataggio e nessun guardrail, il suo plugin è stato tolto |
| DeepSeek Harness | **completo** | istruzioni, connettori MCP, skill; promemoria di salvataggio dove il profilo ha il ponte opzionale dei ganci |

## Licenza

PolyForm Noncommercial License 1.0.0: uso, modifica e self-hosting liberi per scopi non commerciali. Usarlo in azienda o
dentro un lavoro pagato richiede un accordo scritto con l'autore; [COMMERCIAL.md](COMMERCIAL.md) dice come chiederlo. I termini sono in [LICENSE](LICENSE).
