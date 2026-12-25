# Squadra e azienda

🇬🇧 [English](../team.md)

La squadra è l'insieme base di bot che NeXgen propone, così puoi governare ogni computer da una chat. Niente nasce senza
di te: il motore propone una scheda per ogni bot, e il bot esiste quando premi **Crea** in Orca.

## I ruoli

| Pacchetto | Ruolo | Cosa fa |
|---|---|---|
| core | Coordinator | Il capo, sempre acceso sul server: tiene le priorità e le decisioni tecniche finali, supervisiona lo sviluppo e cura la parte Linux e le prove da zero. |
| core | Developer | Il secondo sul computer di sviluppo: dirige i worker lì, prova su quel sistema e firma e pubblica i rilasci, mai senza un sì. |
| core | Machine | Uno per computer: governa NeXgen su quel computer dal telefono. |
| automations | Automations | Costruisce e mantiene flussi e automazioni programmate. |
| mail | Mail | Legge solo ciò che le regole non hanno risolto; non risponde né cancella senza un sì. |
| council | Council | Tre worker usa e getta, uno per fornitore, in sola lettura, solo su richiesta, con il costo detto prima. |
| local | Local | Dati delicati e lavori leggeri sul modello di questo computer. |

## Un prodotto che porta la sua squadra

Un prodotto installato puo' dichiarare una sua cartella di squadra, e NeXgen propone quei ruoli con lo stesso flusso (`nexgen team plan/offer/adopt`). Le istruzioni vere stanno nelle skill del prodotto (gia' sincronizzate da NeXgen); il campo `soul` del ruolo resta breve e rimanda a quelle skill.

Si dichiara la cartella nel file di stato di questa macchina, `03-INFRA/agent-universal-layer/modules.state.yaml` (lo stesso dove stanno i moduli attivi), sotto questo host:

```yaml
hosts:
  questo-computer:
    team_packs:
      - ~/percorso/del/prodotto/team
```

Ogni percorso e' una cartella con lo stesso schema di `03-INFRA/agent-universal-layer/team/`:

```text
team/
  team.yaml
  roles/
    <id>.yaml
```

`team.yaml` elenca gli id dei ruoli. Ogni file ruolo usa lo schema normale. Regole per un ruolo esterno:
- `pack` e' il nome del prodotto (per esempio `gestionale`), mai `core`.
- `id` inizia con il prefisso del pacchetto `<pack>-` (per esempio `gestionale-coordinator`) e non deve collidere con un ruolo di NeXgen ne' con un altro ruolo esterno.
- `soul` e' breve e rimanda alle skill del prodotto.
- `common.yaml` e' facoltativo nella cartella esterna.

Una cartella mancante e' un avviso, non un crash. Una collisione di id e' un errore leggibile. `nexgen team plan` segnala le skill o i server MCP mancanti su un bot esistente; non riscrive le istruzioni del bot.

Il comando `nexgen council` non esiste più. Il pacchetto `council` propone tre worker usa e getta, uno per fornitore, in sola lettura, solo su richiesta e con il costo detto prima, non una chat di gruppo.

I ruoli sono file in `03-INFRA/agent-universal-layer/team/roles/`. Ogni ruolo lavora allo stesso modo: non cambia niente
fuori dalla chat finché non lo dici, salva nel Vault i fatti durevoli senza che glielo si chieda, e non mette mai un
segreto in chat.

Tre regole valgono per ogni ruolo:

- **Un solo responsabile per lavoro.** Un lavoro ha un solo bot che lo porta e risponde; gli altri chiedono a lui.
- **Chi legge contenuti di estranei non ha poteri da amministratore.** I bot esposti a posta, segnalazioni o pagine di terzi girano sotto un utente di sistema senza amministrazione. Il capo ha un utente suo, separato.
- **Un server meno fidato non si collega mai a uno più fidato.** Collegare un Orca a un altro permette di aprire terminali su quello, quindi il collegamento va solo dal più fidato verso il meno fidato.

## Mettere su un'azienda, in ordine

1. **Il computer.** Installalo come in [first-start.md](first-start.md). Controllo: `nexgen doctor` non mostra errori.
2. **Il suo ruolo.** Il computer sempre acceso è il server: `nexgen role set server`. Ogni altro è `nexgen role set workstation`.
   Un server legge soltanto il Vault e pubblica passando dal Vault MCP; una workstation fa commit e pubblica le sue note.
3. **Orca.** Installalo, aprilo una volta, abbina il telefono. Controllo: `nexgen orca plan` mostra il passo `orca` come fatto.
4. **La squadra.** `nexgen team plan` mostra cosa verrebbe proposto (aggiungi `--pack mail`, `--pack automations` o
   `--pack council` per i pacchetti facoltativi). Chiedi a un bot di lanciare `nexgen team offer --run`, poi premi **Crea**
   su ogni scheda. Un secondo giro non propone niente di ciò che esiste già.

   **I bot che hai già.** Se un tuo bot fa già un ruolo, non accettare una seconda scheda: lancia
   `nexgen team adopt --bot <nome o id> --role <ruolo>`. Scrive su questo computer che quel bot copre il ruolo, e
   `nexgen team plan` e `nexgen orca plan` lo contano come presente. Il bot non viene toccato, e a Orca si chiede solo
   `orca bot list --json`. Aggiungi `--dry-run` per guardare prima, `--list` per vedere cosa è adottato,
   `--remove --role <ruolo>` per annullare, `--json` per un bot. Ripetilo su ogni computer: il dato non viaggia.
5. **Il bot Machine.** Chiedigli lo stato: una riga, poi al massimo cinque righe di numeri. Chiedigli di preparare Orca e
   percorre `nexgen orca plan`, chiedendo prima di ogni passo.

### A lavoro finito

Gli spazi finiti li toglie Orca da sé (Impostazioni → Workspace Cleanup, ogni ora). `nexgen orca plan` mostra ogni regola
spenta e, dopo il tuo sì, la accende: spazi dei bot, uniti, senza modifiche, dei worker di orchestrazione, delle
automazioni; `inactive` resta a te. `nexgen doctor` dice quali sono spente. `orca workspace cleanup preview` dice che cosa
andrebbe via e perché il resto resta. Per tenerne uno, fissalo in Orca. Negli spazi di un bot Orca non si ferma per i file
ignorati: vanno via con la cartella, mentre il ramo resta. Tieni al massimo 4 worker insieme su un computer.

Chiedi al bot Machine di ripulire a fine lavoro. `nexgen orca clean` elenca, e `--apply` chiude, quello che una sessione
finita lascia acceso, e che Orca non cerca, su Windows, Linux e macOS:

- **Programmi rimasti accesi**: demo, server di prova, browser senza finestra. Se ne chiude uno solo se vale tutto questo:
  è nato in un workspace di Orca (programma, cartella di lavoro o script lì dentro), o è un browser di prova senza testa
  con il profilo nella cartella temporanea; chi l'ha avviato è finito; è acceso da un'ora; in cinque secondi ha usato
  quasi nulla di processore; non ha connessioni TCP aperte; nel suo workspace non c'è un worker né un agente; e nel suo
  albero non c'è una CLI agente, Orca, un bot, un server MCP, un server di modelli, un browser con finestra o qualcosa
  della lista da lasciare stare. Quello che non si riesce a leggere lo tiene acceso, e la riga dice perché. macOS si
  legge con `ps`, `lsof` e `launchctl` e non è stato provato dal vivo.

- **Aiutanti orfani**: ponti e server MCP, e browser senza testa che qualcosa stava pilotando, da un elenco chiuso di
  righe di comando, vivi da più di 10 minuti e senza sopra una CLI agente, Orca o un altro programma vivo. Su Linux il
  systemd dell'utente, `orca-provider-exec` e `orca-agents` li adottano soltanto, quindi non contano come sessione.
  `--apply` chiede loro di chiudersi e forza dopo pochi secondi quello che resta. Mai in elenco: Orca, un browser con
  finestra, i server dei modelli locali, i servizi di systemd.
- **Terminali** senza output da più di 24 ore: solo segnalati. `--apply --terminals` li chiude.
- **Progetti** la cui cartella non esiste più: segnalati con il comando di Orca `orca project setup-delete`, che lanci tu.

Senza Orca si elencano e chiudono solo gli aiutanti e i browser di prova temporanei. Quello che va lasciato stare si scrive in `~/.config/nexgen/clean-keep.txt`,
una voce per riga: una cartella, o un pezzo di riga di comando. `--check` stampa una riga ed esce 0 se `--apply`
chiuderebbe qualcosa, 1 se no; con `--terminals` contano anche i terminali fermi. `--json` vale ovunque.

Per fare la pulizia senza modello, usa `--apply --unattended` come controllo di un'automazione: non stampa niente ed
esce 1 quando va tutto bene, così non parte nessuna esecuzione; se qualcosa non si chiude  lo stampa ed
esce 0.

`nexgen orca plan` propone per il bot Machine la **pulizia di fine lavoro quotidiana**: Orca lancia come controllo
`nexgen orca clean --apply --unattended`, che fa già la pulizia, così un modello parte solo quando qualcosa non si
chiude; su Claude e Codex indica il loro modello più economico (gli altri agenti restano su quello del bot).
Un'automazione che hai già con il vecchio `--check` continua a funzionare.

### Le automazioni di base e il modello di riserva

`nexgen orca plan` propone due automazioni per il bot Machine, ognuna dietro un controllo senza modello: la salute
settimanale (`nexgen doctor --check`: esce 0 se qualcosa è rotto o dà un avviso) e la pulizia quotidiana di cui sopra.

Su quale modello gira ogni gradino si scrive una volta sola, in `team-models.yaml` accanto al manifest MCP: copia
`03-INFRA/agent-universal-layer/mcp/team-models.yaml.example`. Senza il file i bot restano sui loro modelli, e le due
automazioni prendono quello più economico di Claude e Codex quando il bot esiste.

Un gradino può indicare una `reserve` su un altro agente. Un'automazione ricorrente che la ammette viene allora
proposta due volte, con lo stesso orario e lo stesso testo: la principale gira solo finché il suo agente ha quota, la
gemella sul modello di riserva solo quando non ne ha. Un controllo che l'automazione aveva già vale per entrambe.
La quota si chiede per prima, così solo una delle due esegue il controllo dell'automazione.
Un'automazione marcata come dati delicati (il riepilogo della posta) non ha mai una gemella e non cambia modello: se il
suo piano è finito, quel giro salta.

Il controllo è `nexgen orca quota <agente>`. Legge solo `orca account list --json` (sessione, settimana e mese, quando
Orca li ha) ed esce 0 finché ogni finestra nota è sotto il 95% (`--below` la sposta), 1 altrimenti; `--missing` è il
contrario e `--json` dà i numeri. Se Orca non sa rispondere, parte la principale, non la gemella, e una riga su stderr
lo dice. Il nome si confronta senza badare a maiuscole, trattini e sottolineature (`opencode-go` e
`opencodeGo` sono lo stesso piano); un nome che Orca non elenca esce 2 e stampa quelli validi. Per un agente che in quell'elenco non ha un piano,
`nexgen orca plan` non mette né il controllo né la gemella, e lo scrive nel passo. Un'automazione creata prima del file non ha il controllo di quota: `nexgen orca plan` indica quale aggiungere.

`nexgen orca quota` mostra a che passo va ogni piano e ricorda la risposta della persona. Senza nome stampa, per
piano: stato (`da chiedere`, `diviso` o `libero`), usato, giorno di rinnovo, giorni al rinnovo, e se al passo medio
dall'inizio di una finestra la quota finisce prima del rinnovo (`troppo presto per dirlo` nel primo mezzo giorno).
Si controlla ogni finestra più lunga di un giorno: la prima che si svuota viene nominata con i suoi giorni. Quando
lo stato è `da chiedere` e un piano non arriva al rinnovo, sotto la riga compaiono la domanda da fare alla persona e
i due comandi; il JSON porta lo stesso testo in `question`. Un piano che Orca elenca senza nessuna lettura non
compare nel testo e nel JSON resta `known: false`.

La risposta si registra con `nexgen orca quota <agente> --pace daily [--keep 26] [--days-off 2026-12-28]` oppure
`--pace free`. È una per piano, condivisa da tutti gli agenti del computer, e dura finché non si rinnova la finestra
che era più stretta quando è stata data (una data che si sposta di meno di un'ora è lo stesso rinnovo); le risposte degli altri piani restano. `daily` divide la quota sui giorni di
calendario che restano: la parte di oggi è `inizio + (100 - keep - inizio) / giorni`, dove `inizio` è la prima
lettura del giorno e `keep` è ciò che resta a te. `--days-off` esclude le date future. La finestra di sessione non si
divide, il tetto non supera mai `--below` e, finita la parte di oggi, il controllo esce 1 (0 con `--missing`), così
parte la riserva. Con `da chiedere` o `libero` testo e codice di uscita del controllo sono quelli di sempre. Le
risposte stanno in `orca-quota.json` nella cartella di stato del motore; se è rovinato il controllo lo dice e
riparte.

Per un agente: prima di un worker o di un lavoro lungo si legge il quadro. Se stampa una domanda, la si fa alla
persona una volta sola e si registra la risposta; se la persona l'ha già detto, si registra senza domandare.
Automazioni e worker senza nessuno in chat non domandano mai. Si nomina il modello del worker, si lascia
stare una corsia al limite, un solo worker pesante alla volta e al massimo 4 leggeri per computer. Un worker già
partito non si ferma.

La riserva vale solo per le automazioni. La chat di un bot non si può spostare su un altro modello da fuori: serve Orca.

Per ogni altro computer ripeti i passi da 1 a 3 e il 5. Il Coordinator sta sul server, quindi a una workstation vengono
offerti il Developer e un bot Machine col nome di quel computer.

## Chi può leggere cosa

Le note che solo alcuni computer devono leggere vanno in **spazi di memoria**: un server delle note per ogni spazio, con
il suo repository e un token per computer. Vedi [spaces.md](spaces.md). Uno strumento più leggero tiene alcune cartelle
di un solo Vault ad alcuni computer:

Di norma il Vault ha una sola chiave e chiunque la abbia legge e scrive tutto. Per dare a ogni computer la sua chiave,
registrare chi ha scritto ogni nota e tenere alcune cartelle solo ad alcuni computer, si impostano le regole di accesso
sul server del Vault: vedi [vault-company-access.md](vault-company-access.md). Controlla solo la porta MCP del Vault.
Chi può leggere il repository del Vault o il server legge tutto quello che c'è dentro.

## I limiti di oggi

- Non c'è ancora un'installazione aziendale guidata: `nexgen init` non chiede per chi è la memoria. Gli spazi si
  preparano a mano, seguendo [spaces.md](spaces.md), e ogni token lo crea e lo salva una persona alla tastiera.
- Le cartelle che un ruolo della squadra nomina sono solo testo nella scheda del bot e non bloccano niente. A limitare
  la lettura sono il token di uno spazio o le regole di accesso di una stanza.
- Senza spazi, il modello è un profilo e un Vault per persona, o per una piccola squadra che si fida del tutto: niente segreti per
  persona, niente registro per persona. Più persone su un solo server condiviso vuol dire fiducia reciproca totale. Vedi [SECURITY.it.md](../../SECURITY.it.md).
- La licenza è PolyForm Noncommercial 1.0.0: l'uso non commerciale è libero. L'uso in azienda o per un lavoro pagato richiede un accordo scritto con l'autore; per chiederlo vedi [COMMERCIAL.md](../../COMMERCIAL.md).
- Il vecchio elenco "Team members" in `99-INDEX/USER-PROFILE.md` (di chi sono le skill, con `AGENT_TEAM_MEMBER`)
  funziona ancora ed è descritto in [lazy-skills.md](lazy-skills.md). Smista le skill; non è un confine di sicurezza.
