# ARES 3: guida al sistema per tutto il team

> **A chi serve.** A tutti e quattro: chi ha scritto il motore, chi ha scritto la fisiologia, chi ha scritto i sensori e chi ha scritto la dashboard.
> Ognuno conosce bene la propria parte e poco quella degli altri. Questa guida racconta **come funziona tutto il sistema dal punto di vista
> scientifico e di funzionamento**, non come è scritto il codice: cosa viene simulato, con quali equazioni e perché, cosa fanno i
> rilevatori, come ragiona il machine learning, cosa arriva alla dashboard e cosa vede chi la guarda.
>
> **Come si legge.** Si può leggere dall'inizio alla fine (consigliato la prima volta) oppure saltare al capitolo che serve. Ogni capitolo è
> scritto per essere capito da solo. Dove un numero è una **stima nostra** (non viene da una fonte) c'è scritto `STIMA`; dove viene da una
> fonte c'è il tag della fonte (`[P13]`, `[ICES-2025-126]`, ...). Alla fine (capitolo 13) c'è l'elenco onesto di cosa è validato e cosa no.
>
> **Cosa NON è.** Non è la documentazione del codice (per quella ci sono i docstring e `CLAUDE.md`) e non è un manuale clinico. Tutti i numeri sono
> **tempi di simulazione su dati sintetici**: descrivono il simulatore, non un volo reale né una prestazione clinica.
>
> Ultimo aggiornamento: 17/11/2026. Scritta leggendo il codice, i modelli addestrati (`models/`), le schede dei modelli e i documenti in `docs/`;
> la mappa dei moduli è stata riaggiornata con `graphify` (grafo in `graphify-out/`).

---

## Indice

1. [Il progetto in cinque minuti](#1-il-progetto-in-cinque-minuti)
2. [Come gira la simulazione: il tick](#2-come-gira-la-simulazione-il-tick)
3. [La stazione: l'aria, il calore, i portelli, l'orbita](#3-la-stazione-laria-il-calore-i-portelli-lorbita)
4. [L'equipaggio: gli NPC](#4-lequipaggio-gli-npc)
5. [I sensori: come si trasforma la verità in misura](#5-i-sensori-come-si-trasforma-la-verità-in-misura)
6. [Gli attuatori: le macchine che tengono in vita la stazione](#6-gli-attuatori-le-macchine-che-tengono-in-vita-la-stazione)
7. [I guasti e la verità a terra](#7-i-guasti-e-la-verità-a-terra)
8. [Il sistema di monitoraggio basato su regole](#8-il-sistema-di-monitoraggio-basato-su-regole)
9. [Il machine learning](#9-il-machine-learning)
10. [Dal simulatore alla dashboard](#10-dal-simulatore-alla-dashboard)
11. [I dati: export, dataset, addestramento](#11-i-dati-export-dataset-addestramento)
12. [Lavorare sul progetto: comandi, test, deploy](#12-lavorare-sul-progetto-comandi-test-deploy)
13. [Cosa è validato e cosa no](#13-cosa-è-validato-e-cosa-no)
14. [Chi ha fatto cosa](#14-chi-ha-fatto-cosa)
15. [Appendici: guasti, glossario, fonti](#15-appendici)

---

## 1. Il progetto in cinque minuti

### 1.1 Il problema

Su una missione lontana dalla Terra (Luna, Gateway, Marte) il segnale impiega troppo tempo ad andare e tornare perché un medico o un
ingegnere a terra possa intervenire durante un'emergenza acuta. L'equipaggio deve poter contare su un sistema **a bordo** che:

1. **guarda insieme** l'aria che si respira (ossigeno, CO₂, pressione, temperatura, umidità, fumo, monossido di carbonio) e il corpo degli
   astronauti (battito, saturazione, respirazione, temperatura), perché un battito alto vale cose diverse se l'aria è povera di ossigeno o se
   l'astronauta sta correndo sul tapis roulant;
2. **capisce che cosa non va, dove e perché**, e lo dice in parole;
3. **propone o esegue** le prime contromisure (mettere in sicurezza la macchina) e **guida l'equipaggio** passo passo (la checklist per le persone).

Dati etichettati di volo reale non ce ne sono quasi. Quindi ARES 3 costruisce da sé il proprio banco di prova: un **simulatore** deterministico di una
stazione tipo ISS con quattro astronauti, che produce serie temporali etichettate (con la verità sul guasto) con cui si addestra e si valuta il
monitor.

### 1.2 I tre pezzi

```
┌──────────────────────────┐   ┌───────────────────────────────┐   ┌────────────────────────┐
│ 1. SIMULATORE            │   │ 2. MONITOR                    │   │ 3. DASHBOARD           │
│ (la "realtà")            │   │ (il "cervello" di bordo)      │   │ (gli "occhi" e le mani)│
│                          │   │                               │   │                        │
│ stazione: 16 volumi d'aria│  │ rilevatori a regole           │   │ pagina Stato           │
│ 4 astronauti (fisiologia)│──▶│ ML stadio A (anomalia)        │──▶│ pagina Equipaggio      │
│ sensori (rumore, guasti) │   │ ML stadio B (diagnosi)        │   │ ologramma del corpo    │
│ macchine di bordo        │   │ ML equipaggio (baseline)      │   │ checklist, richieste   │
│ guasti iniettati         │◀──│ emergenze → playbook/procedure│◀──│ pulsanti di comando    │
└──────────────────────────┘   └───────────────────────────────┘   └────────────────────────┘
        ▲  (comandi: un tick dopo)              │ (tutto in un unico messaggio JSON per tick)
        └───────────────────────────────────────┘
```

* **Il simulatore** (`src/ares3/core`, `plugins/sensors`, `plugins/actuators`, `plugins/physiology`) è la "realtà": sa sempre la verità fisica
  (quanta CO₂ c'è davvero in un modulo, qual è il battito vero di un astronauta).
* **Il monitor** (`core/monitor.py`, `core/responder.py`, `core/procedures.py`, `plugins/monitor`) **non vede mai la verità**: vede solo
  le misure dei sensori, con il loro rumore, i loro ritardi e i loro guasti. È la regola più importante del progetto (capitolo 2.3).
* **La dashboard** (`dashboard/`, React) è solo uno schermo: non ha nessuna logica di soglia. Riceve dal server (`ares3 serve`) un messaggio per
  tick con tutto già calcolato e rimanda indietro i comandi dell'utente (approva un'azione, spunta un passo della checklist, inietta un guasto).

### 1.3 I numeri del sistema (a colpo d'occhio)

| Cosa | Valore |
|---|---|
| Equipaggio | 4 astronauti (`cmd`, `eng`, `med`, `bot`), ognuno con la propria fisiologia |
| Stazione | 14 volumi ISS + `lifeboat` (una Crew Dragon attraccata, il mezzo di ritorno) + `eva` (la tuta) = **16 volumi** |
| Sensori | 62 ambientali + 8 canali dello spettrometro MCA + 26 canali di telemetria degli attuatori + sensori di posizione portello, fumo, CO e indossabili |
| Attuatori | 23 della stazione (CDRA, OGA, CCAA, PCA, ventole IMV, TCS) + quelli del lifeboat e della tuta |
| Guasti catalogati | 26 (fisici, attuatori, sensori) dal foglio di Mario, più 9 classi di eventi medici (5 di Luca, 4 aggiunte da noi nella fase 2: da confermare con lui) |
| Passo di simulazione | 1 secondo (1 Hz) |
| Velocità | ~300× il tempo reale sulla stazione completa (3-4 ms per tick); due giorni simulati in circa 10 minuti |
| Orbita | 92,8 minuti, con eclissi e batteria |
| Uscita | Parquet/CSV con valore **misurato** e valore **vero** a fianco |

### 1.4 Come si muove un'informazione dall'inizio alla fine (un esempio)

Un guasto: il depuratore di CO₂ (CDRA) comincia a funzionare al 60 %.

1. Il **simulatore** applica il guasto: il CDRA toglie meno CO₂ dalla cabina (capitolo 6.1). La CO₂ vera sale lentamente.
2. I **sensori** della CO₂ la leggono con il loro rumore, il loro ritardo e il loro errore fisso. La **telemetria del CDRA** (temperature dei letti,
   corrente del soffiante) mostra il guasto *prima* dell'aria (capitolo 5.3).
3. Il **monitor a regole** guarda la media oraria della CO₂ (soglia 3 mmHg) e dopo un po' apre un'emergenza `equipment`.
4. Il **ML stadio A** (PCA) vede che la CO₂ e la telemetria del CDRA si muovono in modo non nominale e apre una `anomaly` ("qualcosa non va nel
   sottosistema CO₂"), con la spiegazione.
5. Il **ML stadio B** riconosce la *firma* "degrado del CDRA" e dà la causa; il monitor la scrive nell'emergenza.
6. Il **playbook** sveglia il CDRA di riserva (CDRA-B); l'ingegnere (un NPC) va nel modulo e dopo un po' ripara.
7. La **dashboard** mostra l'emergenza gialla ("caution") con la spiegazione in parole, la checklist e i pulsanti.

Questo percorso è tutto il progetto in piccolo. I capitoli seguenti lo spiegano pezzo per pezzo.

---

## 2. Come gira la simulazione: il tick

### 2.1 Un mondo a fotogrammi

Il motore (`core/engine.py`, classe `Engine`) avanza **un secondo per volta**. Ogni fotogramma si chiama *tick*. In un tick succede sempre la stessa
sequenza di fasi, **nello stesso ordine**: l'ordine fa parte del progetto, perché evita dipendenze circolari ("il sensore legge la macchina che
legge il sensore...").

| Fase | Cosa succede | Capitolo |
|---|---|---|
| 1 | Si decide quali guasti sono attivi in questo secondo | 7 |
| 2 | Gli NPC leggono il loro programma: in che modulo sono, che attività fanno, quanti MET | 4.1 |
| 3 | Effetti fisici "dall'esterno": respirazione dell'equipaggio (O₂ via, CO₂ e vapore dentro, calore), perdita strutturale di ogni modulo, guasti fisici (perdita, sorgente di CO₂/CO, fonte di calore, incendio) | 3, 4 |
| 4 | Gli attuatori leggono i **sensori del tick precedente** e i comandi del tick precedente e restituiscono i loro flussi (moli/s e watt) | 6 |
| 5 | Fisica del mondo: flusso di gas tra moduli per differenza di pressione, diffusione, conduzione del calore, bilancio termico, condensazione | 3 |
| 6 | Si fotografa lo stato fisico ("snapshot") | |
| 7 | Fisiologia: da ciò che c'è nel modulo escono i parametri vitali veri di ogni astronauta | 4.3 |
| 8 | I sensori misurano lo snapshot; poi il motore applica sopra i **guasti di sensore** | 5 |
| 9 | Allarmi di legge (sullo stato vero); il monitor (sulle sole misure) apre/aggiorna le emergenze; playbook, procedure, risposta dell'equipaggio | 8 |

**I comandi hanno effetto al tick dopo.** Quando il monitor decide "chiudi quel portello" o un astronauta "va nel lifeboat", il mondo lo vede
soltanto al secondo successivo. Come in un sistema reale, c'è sempre un piccolo ritardo tra decisione ed effetto, e non esiste nessun
circolo "decido-e-subito-vedo".

### 2.2 Le quattro specie di gas e il registro dei moli

Il mondo tiene, per ogni modulo, le moli di quattro specie: ossigeno (`o2`), anidride carbonica (`co2`), azoto (`n2`, che sta anche per i gas
inerti) e vapore acqueo (`h2o`). Tutto il resto (pressione, pressioni parziali, umidità relativa, ppCO₂ in mmHg) si **calcola** da lì
con la legge dei gas perfetti (capitolo 3.1).

Regola d'oro: **nessun plugin tocca il mondo.** I sensori restituiscono una misura, gli attuatori restituiscono *flussi* (mol/s e W, quindi
indipendenti dal passo di tempo), la fisiologia restituisce *parametri vitali*. Il motore applica tutto e **registra ogni mole che entra o esce
in un registro** (`World.ledger`, con la sorgente: `crew:cmd`, `actuator:OGA`, `fault:...`, `condensed`...). I test verificano che in un
sistema chiuso O₂, CO₂, N₂ e H₂O si conservino. In pratica: se qualcuno scrive un attuatore sbagliato, non può far sparire aria senza che il test lo veda.

### 2.3 Verità e misura non si mescolano mai

È la regola più importante, ripetuta in tutto il codice.

* **Verità** (`ModuleState`, i parametri vitali dell'`NPCState`): quello che c'è davvero.
* **Misura** (`Observation`): un `value` (con rumore, ritardo, errore fisso, saturazione, eventuale guasto) e un `value_true` (la verità,
  scritta solo per l'etichetta e per i grafici di confronto).
* I **controllori** delle macchine, i **rilevatori**, il **ML**, le **procedure** leggono **solo** `value`. Nessuno legge la verità.
* Gli **allarmi di legge** (NASA-STD-3001) sono l'unica eccezione, e per scelta: valutano lo stato vero, così il rumore di un sensore non può far
  lampeggiare un allarme.

Perché è così importante: un monitor che legge la verità sembra perfetto e non dimostra niente. Costringere tutti a passare dai sensori rumorosi
e guasti rende il guasto di sensore *un problema di diagnosi fin dal primo giorno* (capitolo 8.2, 9.4) e fa sì che un sensore difettoso
**degradi davvero** il ciclo di controllo, come in volo: il depuratore di CO₂ regola sulla misura, non sulla verità.

### 2.4 Il tempo

* Il passo è `dt_s = 1.0` (configurabile). Il tempo del giorno viene dal profilo ambientale: 24 h su ISS, 88.775,244 s per un sol di Marte
  (`SimClock`). Gli orari del programma degli astronauti sono "ore locali" 0-24.
* La stazione parte alle 6:00 (`start_time_of_day_h: 6.0`), non a mezzanotte: chi guarda i dati deve ricordarlo quando converte i secondi in ore.
* **Compressione dei guasti lenti.** Una deriva che nel mondo reale dura un mese qui dura un giorno (`TIME_COMPRESSION = 30` in
  `tools/build_station.py`). Così una corsa di 2-3 giorni basta a vederla. Conseguenza da ricordare: "24 ore simulate" di deriva valgono circa "un
  mese reale" di quel guasto.

### 2.5 Determinismo e semi casuali

C'è **un solo seme** (`seed`) per scenario. Ogni componente (ogni sensore, ogni attuatore, ogni astronauta, ogni guasto, ogni rilevatore) riceve
il proprio generatore casuale derivato da `(seed, tipo, id)` tramite un hash SHA-256 (`core/rng.py`). Vantaggi pratici:

* due corse con lo stesso seme sono **identiche al bit**, sulla stessa macchina;
* **aggiungere un sensore non cambia il rumore degli altri**: ogni sensore ha un flusso suo;
* si può fare la **corsa gemella**: la stessa corsa con lo stesso seme *senza* il guasto è identica fino all'istante in cui il guasto agisce. Il
  confronto dice con precisione *da quando* il guasto è visibile (capitolo 11.3). È la base dell'etichetta "effetto visibile" per il ML.

Il motore è un ciclo sequenziale: non si parallelizza mai una singola corsa. Si lanciano in parallelo corse *indipendenti* (una per processo) e
ogni corsa dà gli stessi numeri con 1 o con 16 processi.

### 2.6 Tutto è configurazione

Uno scenario è un file YAML (validato con Pydantic) che mette insieme: **profilo ambientale** (gravità, atmosfera, orbita, limiti di allarme),
**layout** (moduli, portelli, sensori, attuatori), **equipaggio**, **guasti**, **monitor** e **seme**. I plugin si indicano con il loro percorso
(`ares3.plugins.sensors.instruments:Instrument`) e non serve registrarli. I sensori si scrivono come *regole* ("la metrica X su tutti i
moduli"), quindi definire 30 o 120 sensori costa lo stesso. Chi scrive sensori, attuatori o fisiologia lavora contro il solo pacchetto `sdk`
e non modifica mai `core/`: lo impone un test (`tests/test_architecture.py`).

**La stazione ufficiale è generata, non scritta a mano.** I file in `scenarios/station/` nascono da `tools/build_station.py` a partire dal foglio
Excel di Mario (`notebooks/mario/ARES3_Stazione_Sensori.xlsx`). Non si modificano mai a mano: si cambia lo strumento e si rigenera
(`--check` dice se i file sono vecchi).

---
## 3. La stazione: l'aria, il calore, i portelli, l'orbita

> Proprietà di questa parte: **Mario** (fisica). Il codice è `core/world.py`, `core/orbit.py`, `core/constants.py`, `Engine._fire` e `_leak_fraction`.

### 3.1 Un modulo è un volume d'aria ben mescolata

Non c'è geometria: ogni modulo è **un solo volume** con una temperatura e quattro quantità di gas. È una scelta di progetto consapevole: una
simulazione fluidodinamica (CFD) sarebbe troppo lenta, e quella lumped (a parametri concentrati) permette ~300× il tempo reale sulla stazione
intera. Con un modulo ben mescolato la fisica diventa analitica.

**Dalle moli alle grandezze che si leggono** (gas perfetti, `R = 8,314 J/(mol·K)`):

* pressione parziale di una specie: `p_i = n_i · R · T / V`
* pressione totale: la somma delle parziali
* ppCO₂ (in **mmHg**, l'unità della NASA): `ppCO₂ = p_CO₂[kPa] × 7,50062`
* umidità relativa: `RH = 100 · p_H₂O / p_sat(T)`, con la pressione di saturazione del vapore di Magnus
  (`p_sat = 610,94 · exp(17,625·T/(T+243,04))` Pa sopra 0 °C; la forma sul ghiaccio sotto zero)
* **PIO₂**, la pressione dell'ossigeno *inspirato* (quella che conta per il corpo): `PIO₂ = (P_totale − 47 mmHg) · FO₂`, dove 47 mmHg è il
  vapore acqueo nei polmoni a 37 °C `[S20]` e `FO₂` è la frazione secca di O₂. Ecco perché i limiti della NASA sono scritti sul PIO₂ e non sulla pO₂ della cabina.
* punto di rugiada, frazione di azoto: derivati dal vapore e dall'azoto.

**Stato iniziale** di ogni modulo: dal profilo ambientale della ISS: 101,3 kPa, 20,9 % di O₂, CO₂ a 2900 ppm (≈ 2,2 mmHg: dove si assesta un solo
CDRA con quattro persone), 22 °C, umidità 40 %. I moduli possono avere un microclima proprio (un override *parziale*, mai assoluto): per
esempio la tuta EVA vive a 46,66 kPa con il 42 % di O₂ (ipotesi nostra: Luca ne proponeva il 28 %, che dà un PIO₂ di soli 85 mmHg).

**Condensazione.** Se dopo la fisica il vapore supera la saturazione, l'eccesso condensa e **esce dall'aria**; viene registrato nel libro mastro come
`condensed`. Così l'umidità non può superare il 100 % e l'acqua non sparisce nel nulla.

### 3.2 La stazione ufficiale: 14 volumi, un lifeboat, una tuta

I 14 volumi ISS vengono dal foglio `01_MODULI` di Mario. Il volume è l'aria *libera* (i rack sono esclusi).

| Gruppo | Moduli | Note |
|---|---|---|
| Nodi | `NOD1` (Unity, 59,5 m³), `NOD2` (Harmony, 43,4), `NOD3` (Tranquility, 49,0) | NOD1 è il nodo centrale |
| Laboratori | `USL` (Destiny, 68,9), `COL` (Columbus, 50,0), `JPM` (Kibo, 100,0) | USL e NOD3 sono i moduli *vitali* (CDRA, PCA, OGA, TCS) |
| Servizio | `SM` (modulo di servizio russo, 46,5), `PRK` (tunnel di trasferimento, 7,0), `AL` (airlock Quest, 28,9), `CUP` (Cupola, 6,0) | `PRK` è dove avviene il guasto "perdita lenta" |
| Cabine | `CQ1`..`CQ4` (2,1 m³ ognuna) | una per astronauta; ventilate, non chiudibili |
| Aggiunte nostre | `lifeboat` (6,2 m³ liberi: una Crew Dragon da 9,3 m³ pressurizzati, 4 posti, attraccata a NOD2) e `eva` (12 m³) | il foglio di Mario non ha un mezzo di ritorno: l'abbiamo aggiunto |

I moduli sono collegati da **portelli** (13 connessioni): 9 portelli veri (`H-NOD1-USL`, `H-USL-NOD2`, `H-NOD2-COL`, `H-NOD2-JPM`, `H-NOD1-NOD3`,
`H-NOD3-CUP`, `H-NOD1-AL`, `H-NOD1-SM`, `H-SM-PRK`) più 4 **bocche di ventilazione** verso le cabine (`V-NOD2-CQn`), che *non* si chiudono mai. Più il
portello del lifeboat (`H-NOD2-DRAGON`), normalmente chiuso. Il grafo dei portelli è un **albero**: chiudere un portello divide l'aria in due. Questo fatto
è la base dell'algoritmo di ricerca perdita (capitolo 8.6).

Ogni modulo ha anche: una **massa termica** e una dispersione termica verso l'esterno (`UA`), il **calore dei rack** (`base_heat_w`, sempre acceso:
STIMA, da Mario), una **perdita strutturale** (`leak_kg_day`) e una **superficie** vista dal ciclo orbitale.

### 3.3 I portelli: come passa l'aria da un modulo all'altro

Sono due meccanismi diversi, entrambi presenti.

**(a) Flusso di massa guidato dalla differenza di pressione** (richiesta RC-4 di Mario). Tra due moduli collegati da un portello con conduttanza `G`
(mol/(s·kPa)), l'aria va dalla pressione alta alla bassa. Per ogni modulo la "capacità" è `C = n/P = V/(R·T)` (moli per kPa). La differenza di pressione
decade in modo esponenziale con velocità `k = G·(1/C_a + 1/C_b)`; il motore applica la **soluzione esatta**:

```
Δn = ΔP · [1/(1/C_a + 1/C_b)] · (1 − e^(−k·dt))      (moli che passano da a a b)
```

Perché esatta: con un passo di un secondo, un modulo piccolo (2 m³) con una conduttanza grande farebbe oscillare un metodo semplice. Con la
soluzione esatta è stabile qualunque sia il volume. La miscela che passa ha la composizione del modulo da cui parte, e non viene registrata nel libro
mastro (resta dentro la stazione).
Aperto: `gp_open = 10 mol/(s·kPa)`. Chiuso: `gp_closed = 10⁻⁷` (la tenuta lascia passare quasi niente). **Questo è ciò che rende possibile la perdita di PRK e il suo isolamento.**

**(b) Diffusione e ventilazione** (guidata dalla *concentrazione*, non dalla pressione). Con il portello aperto l'aria si scambia con una portata
`diffusion_coeff + portata della ventola IMV` (m³/s). Ogni specie diffonde con il gradiente della propria concentrazione. Dettagli utili:

* **ventole spente → diffusione ridotta a 0,1**: in microgravità senza ventole non c'è convezione, solo diffusione lenta (STIMA). È per questo che
  il playbook dell'incendio spegne le ventole del modulo.
* **sotto-passi**: se il coefficiente fosse grande rispetto al volume, il passo di un secondo si spezza in più sotto-passi, per tenere `D·dt/V < 0,2`.
* **efficienza di mescolamento** (`mixing_efficiency`): solo per la CO₂, la frazione dello scambio che lava davvero la zona del respiro. Sulle bocche
  delle cabine vale **0,07**. È la "tasca di CO₂" che in microgravità si forma attorno al viso di chi dorme: senza convezione la CO₂ non scende e
  non si disperde, e i sensori a parete leggono valori normali mentre l'astronauta ha il mal di testa. Invece di una CFD, ogni cabina è un piccolo volume
  (2,1 m³) collegato al resto solo dalla sua ventola con efficienza 0,07: stesso risultato fisico, costo quasi zero. Un guasto alla ventola della
  cabina (`F-ATT-CQFAN-FOD`) fa salire la CO₂ solo lì; le cabine hanno `alarm_mode: never` (la scheda non prevede un allarme di stazione per
  questo guasto) e solo il sensore `cqN_ppCO2_a` lo vede.
* il **calore** viaggia con l'aria scambiata e anche per **conduzione** attraverso la struttura del portello (`conduction_w_k`, aperto o chiuso).

### 3.4 Il bilancio del calore

Per ogni modulo, a ogni tick: `ΔT = (Q_dentro − UA·(T − T_esterno)) · dt / C_termica`, dove la capacità è `massa termica + moli totali × 29,1 J/(mol·K)`.
`Q_dentro` somma: il calore sensibile dell'equipaggio presente, i rack del modulo (se alimentato), il calore rilasciato dagli attuatori
(CDRA 500 W, OGA 300 W, ventole...), lo scambio con i vicini (aria e conduzione), l'eventuale incendio, e l'oscillazione orbitale. La temperatura
esterna efficace è −20 °C (STIMA: il pozzo radiativo dietro l'isolamento).

**Importante, verificato:** la cabina **non** oscilla con l'orbita: i CCAA (i condizionatori) assorbono l'oscillazione. L'orbita si vede sul bus
elettrico, sui radiatori e sul circuito termico (TCS), non sull'aria.

### 3.5 I contaminanti: CO e fumo

Fumo e monossido di carbonio (CO) **non sono specie del gas**: vivono per modulo (`co_mol`, `smoke_mg`). Diffondono come il resto e vengono
**ripuliti dai filtri** con una costante di tempo di primo ordine: 900 s per il CO, 300 s per il fumo (STIME di Mario). In unità: CO in ppm
(`1e6 · co_mol / moli totali`), fumo in mg/m³.

### 3.6 Le perdite

* **Perdita strutturale** (ogni modulo): `leak_kg_day` (circa 0,1 kg/giorno per tutta la stazione, STIMA di Mario), che cala con la pressione
  `∝ P/101,3`. È il "pavimento" che la valvola PCA compensa e sopra cui una perdita vera deve emergere.
* **Guasto "perdita"** (`type: leak`): la portata è **proporzionale alla pressione** (come un foro piccolo: il flusso si smorza man mano che il
  modulo si svuota), e si può esprimere in tre modi: `rate_per_s` (frazione del gas persa al secondo), `kpa_min` (kPa al minuto alla pressione
  corrente) oppure `kg_day` (massa d'aria al giorno, con rampa lineare `kg_day_to`/`ramp_s` o a gradini `steps`). Il gas perso ha la composizione
  del modulo: la perdita non cambia le percentuali, cambia la pressione totale.
* Il guasto `F-FIS-PERDITA-PRK` è per esempio una crepa nel tunnel PRK con 0,45 → 0,9 → 1,7 → 1,13 kg d'aria al giorno a gradini.

### 3.7 L'incendio

È un guasto *fisico* (`type: fire`), calcolato in `Engine._fire`. Segue il **triangolo del fuoco** della ISS:

* **ossigeno**: l'intensità `k` scende linearmente con la pO₂ tra 21,2 kPa (pieno) e 12 kPa (limite di infiammabilità, zero);
* **aria**: con le ventole spente `k × 0,15` (senza convezione la fiamma si soffoca);
* **alimentazione**: se il modulo è senza corrente `k × 0,2` (la fonte elettrica sparisce);
* **combustibile**: parte con `fuel_kj` (default 500 kJ) e si esaurisce.

Rilascia: calore `heat_w × k` (default 1000 W), consuma O₂ con l'equivalente energetico di **~419 kJ per mole di O₂** (13,1 MJ/kg, Huggett 1980), produce CO₂
(0,8 × l'O₂ consumato), CO (5 % di quella) e fumo (2 mg/s). Quasi tutti i valori predefiniti sono STIME (di Mario). L'estintore lo spegne
(a meno di `extinguishable: false`).

### 3.8 L'orbita

`core/orbit.py`, formule di Mario (foglio `08_CICLO_ORBITALE`, richieste RC-2 e RC-3):

* periodo `T = 2π √((R+h)³/μ)`: 92,8 min a 420 km (la ISS vola a 92,9).
* **eclissi**: `f_ecl(β) = arccos(√(h² + 2Rh) / ((R+h) cos β)) / π`, zero oltre il β critico (69,7°): 36 minuti di ombra a β = 0. Il β varia nel
  tempo (`β(t) = β_max · sin(2πt/63 giorni)`).
* **batteria**: `dSOC/dt = (P_gen − P_carico) / E_batteria`, saturata in [0, 1]; in eclissi la generazione è zero. Il carico è il carico di base (70,8 kW, STIMA)
  più la potenza elettrica degli attuatori **del tick precedente**.
* **calore sulla pelle**: flusso assorbito (solare diretto + albedo + IR terrestre) meno la sua media sull'orbita, moltiplicato per l'attenuazione
  dell'isolamento multistrato (`mli_attenuation = 0,01`, STIMA, il parametro decisivo) e per la superficie del modulo.

**Due STIME nostre da confermare con Mario** (in `docs/station.md`): generazione **140 kW** invece dei 100 del foglio (con il 61 % dell'orbita
in luce, 100 kW danno 61 kW medi e un carico da 80 kW scaricherebbe la batteria per sempre), ed efficienza del CDRA **0,85** invece di 0,80 (con 0,80 la
giornata nominale, esercizio compreso, supererebbe il limite orario di 3 mmHg).

### 3.9 I limiti di legge (gli "allarmi di sistema")

Il profilo `iss_station.yaml` contiene la tabella dei limiti del foglio `07_LIMITI_ALLARMI` (NASA-STD-3001). Si valutano sullo **stato vero** (non sulle misure) e
quelli con finestra usano la *media* mobile:

| Grandezza | Avviso (warning) | Allarme | Fonte |
|---|---|---|---|
| Pressione | 95-104 kPa | 70-110 kPa | banda ISS 97,9-102,7 `[F2]` |
| pO₂ | 18,5-23,5 kPa | 14-25 kPa | banda ISS 19,5-23,1 |
| PIO₂ (media 1 h) | 139-168 mmHg | 122-356 mmHg | NASA-STD-3001 `[F47]` |
| ppCO₂ | media 7 giorni > 2,5 mmHg | media 1 h > 3 mmHg; > 5,3; > 15; > 20 | `[F45]`, `[F48]`, `[F49]` |
| Temperatura | 15-29 °C | 5-35 °C | banda ISS 17,8-26,7 |
| Umidità relativa | 20-75 % | 15-85 % | banda ISS 25-70 |
| Punto di rugiada | 0-17 °C | −5-20 °C | STIMA (anello freddo a 4,4 °C) |
| Frazione di azoto | 25-82 % | > 85 % | `[F24]` |

La finestra di 7 giorni è "decimata" (circa 3600 campioni) per non occupare memoria. Le cabine non sono allarmate, il lifeboat e la tuta solo mentre c'è qualcuno
dentro (la tuta ha limiti propri: 34,5-103 kPa).

---
## 4. L'equipaggio: gli NPC

> Proprietà di questa parte: **Luca** (fisiologia, parametri vitali) per `plugins/physiology/`; il team software per metabolismo, programma, risposta
> alle emergenze e tossicologia del CO (aggiunta nostra, da far rivedere a Luca). Codice: `core/npc.py`, `core/metabolism.py`,
> `core/response.py`, `plugins/physiology/{baseline,profile,human,toxicity}.py`.

Un NPC (Non-Player Character) è un **astronauta simulato**. È fatto di tre cose che lavorano insieme:

1. un **programma giornaliero** (dove si trova, cosa fa, quanto si sforza);
2. un **metabolismo** (da quello che fa derivano O₂ consumato, CO₂, vapore e calore prodotti: l'astronauta *modifica l'aria*);
3. una **fisiologia** (da come è l'aria intorno e da quanto si sforza derivano battito, saturazione, respirazione, temperatura... l'aria *modifica l'astronauta*).

Il circolo è chiuso: l'astronauta respira l'aria del modulo e la cambia; se l'aria peggiora il suo corpo reagisce; se il corpo si
sente male la sua attività cala e così il suo contributo all'aria.

### 4.1 L'equipaggio e il programma della giornata

Quattro persone, che sono le ASTRO_01..04 dei notebook di Luca (l'abbinamento con gli identificativi `cmd/eng/med/bot` è una proposta nostra da confermare):

| Id | Alias | Profilo | Sesso | Massa | Età | Altezza | Ruolo in emergenza |
|---|---|---|---|---|---|---|---|
| `cmd` | ASTRO_01 | comandante | M | 75 kg | 42 | 178 cm | `incident_commander` |
| `eng` | ASTRO_03 | ingegnere | F | 61 kg | 36 | 168 cm | `systems` (ripara) |
| `med` | ASTRO_04 | medico | F | 65 kg | 38 | 171 cm | `medical` (assiste) |
| `bot` | ASTRO_02 | botanico | M | 74 kg | 35 | 180 cm | `sensing` |

Il programma è una lista di **blocchi** `(da, a, attività, modulo, MET)` che copre esattamente le 24 ore (un test lo verifica: niente buchi né sovrapposizioni).
Per esempio il comandante: sonno 0-6 in `CQ1`; pasto 6-7 in `NOD1`; lavoro 7-12 in `USL`; pasto; lavoro; **17:00-17:30 esercizio aerobico a 7 MET in `NOD3`**;
17:30-18:30 esercizio di resistenza; 18:30-19:30 recupero; pasto; riposo in `NOD2`; sonno. Chi lavora in quale modulo è una **nostra proposta**.
Gli spostamenti sono istantanei (il layout non ha geometria): il "ritardo di reazione" di 2-6 secondi del capitolo 4.6 rappresenta il tempo di percorrenza.

Il programma conta molto per il ML: l'esercizio fisico alza battito e respirazione *in modo perfettamente sano*, e il rilevatore dev'essere in grado di non
spaventarsi (capitolo 9.5).

### 4.2 Il metabolismo: da quanto ti sforzi a cosa respiri

Il **MET** è l'unità di intensità dell'attività (1 MET ≈ riposo da seduti). Dal MET e dalla massa si ricava il consumo di ossigeno:

```
VO₂ [L/min] = MET × 3,5 mL/kg/min × massa[kg] / 1000          (definizione di MET)
VCO₂ [L/min] = VO₂ × RQ                                        (RQ = quoziente respiratorio, 0,845 a riposo, ~0,95 sotto sforzo)
moli/s = L/min / 22,414 / 60                                    (volume molare a STP)
```

Esempio: il comandante (75 kg) in lavoro leggero (1,45 MET) consuma `1,45 × 3,5 × 75 / 1000 = 0,38 L/min` di O₂, circa `2,8·10⁻⁴ mol/s`. Per quattro persone la CO₂ prodotta
è dell'ordine di `10⁻³ mol/s`: è la taglia che il depuratore deve compensare.

La tabella delle attività viene dal **BVAD Rev 2, tabelle 3-23/3-24 `[S2]`** (uomo di 82 kg, 101,3 kPa, 297,2 K); il MET è *derivato* dall'O₂ del BVAD, così le formule riproducono
la tabella alla massa di riferimento (test dedicato):

| Attività | MET | Calore sensibile | Vapore | Sudore che gocciola | RQ |
|---|---|---|---|---|---|
| `sleep` (sonno) | 0,9 | 44 W | 1,08 g/min | 0 | 0,86 |
| `nominal` (lavoro, pasto, riposo) | 1,45 | 85 W | 1,33 | 0 | 0,845 |
| `exercise_aerobic` | 9,7 | 131 W | 10 | 6,0 g/min | 0,945 |
| `exercise_resistive` | 3,5 | 200 W (STIMA) | 3 (STIMA) | 0 | 0,955 |
| `recovery` | 1,45 | 90 W | 4,2 | 0,67 g/min | 0,845 |

Dettagli: il **calore sensibile** è solo la parte secca (il calore latente è già nel vapore: non va sommato due volte). Il **sudore che gocciola** non
evapora, va solo nel libro mastro. Se un blocco dichiara un MET diverso (per esempio 7 invece di 9,7) tutte le portate si riscalano. Calore e vapore
scalano anche con la massa rispetto agli 82 kg di riferimento. A pressione ridotta la quota latente cresce (limite noto, non modellato).

Per ogni tick l'NPC fa dunque: `O₂ − , CO₂ + , H₂O +, calore +` nel modulo dove si trova; tutto moltiplicato per il `gas_scale` della fisiologia
(1 normale; se incosciente scende al ritmo del riposo; 0 se morto).

### 4.3 La fisiologia: tre strati, uno sopra l'altro

I parametri vitali veri di ogni astronauta vengono da tre modelli impilati (`BaselineModel` → `ProfileModel` → `HumanModel`). Lo stato di partenza di ognuno è
calcolato dallo stato dell'aria del modulo in cui si trova.

#### Strato 1: il modello di base (`BaselineModel`)

Ogni parametro è un **valore bersaglio** verso cui il corpo si muove con un ritardo del primo ordine.

```
sforzo = (MET − 1) / (MET_max − 1)                    (tra 0 e 1)
FC_bersaglio = FC_riposo(×0,80 se dorme) + (FC_max − FC_riposo)·sforzo
               + min(40, 0,5 × (127 − PIO₂)) se PIO₂ < 127 mmHg        (tachicardia da ipossia)
               + 1,0 × (ppCO₂ − 2) se ppCO₂ > 2 mmHg                    (CO₂ alta)
FR_bersaglio = 14/min (12 se dorme) + 1,5×(MET − 1) + 1,5×(ppCO₂ − 2)
SpO₂_bersaglio = curva(PIO₂), limitata a 98 %
```

La **curva SpO₂–PIO₂** è tabellata (`[P1]`, Tabella 2 di "Hypoxic Hypoxia and Brain Function in Military Aviation"): 149 mmHg → 98 %; 127 → 96; 99 → 90; 80 → 77,5; 70 → 65;
sotto i 70 mmHg solo stime. I **ritardi** (costanti di tempo): FC in salita 40 s, in discesa 65 s (`[P7]`: 65,5 ± 12 s dopo sforzo massimo); SpO₂ 15 s;
FR 20 s. La **HRV** (RMSSD, in ms) è derivata dalla FC (`45 · (FC_riposo/FC)^1,5 · ritmo circadiano`) e la temperatura cutanea dal MET e dalla temperatura del modulo.
(La SpO₂ bersaglio non supera mai il valore di riposo del modello, 98 %.)

**Non modellato qui:** perdita di coscienza, aritmia battito-a-battito, desaturazione da sforzo (le aggiunge lo strato 3).

#### Strato 2: gli episodi medici (`ProfileModel`)

Un guasto di tipo `medical` (per esempio "febbre") non è un'altra legge fisica, è una **deviazione guidata**: ha parametri `hr_delta`, `spo2_delta`, `resp_delta`,
`skin_temp_delta` (additivi), `hrv_factor` (moltiplicativo), `hr_to`/`spo2_to` (valori assoluti verso cui tirare il parametro), `ramp_s` (rampa d'ingresso) e passa
da un ritardo (`tau_fault_s = 30 s`) *anche in uscita*: l'episodio finisce in modo morbido. La HRV viene ricalcolata dalla FC finale, quindi segue l'episodio senza gradini.
Si può anche "fissare" un parametro (`hr`, `spo2` pinnati) disattivando il suo accoppiamento con l'ambiente.

#### Strato 3: l'organismo (`HumanModel`)

Aggiunge tutto ciò che rende un astronauta una persona e non una curva. Tutto è deterministico e guidato dal seme.

**(a) Stato di salute: 0 sano · 1 sintomatico · 2 compromesso · 3 incosciente · 4 morto.** Segue una **dose** che si accumula ogni secondo come `1/TUC` (tempo di coscienza utile):

```
dose'/dt = 1/TUC_ipossia(PIO₂_efficace) + 1/T_LOC_CO₂(ppCO₂) + (calore se T_centrale > 39,5 °C)
```

* **Ipossia**: il TUC si ricava dalla tabella FAA `[P21]` (18.000 ft: 25 min; 25.000 ft: 4 min; 35.000 ft: 45 s; 50.000 ft: 9 s...) convertita sull'asse del PIO₂ e interpolata in scala
  logaritmica. Dimezzato dopo una decompressione rapida (caduta di più di 20 mmHg: `[P21]`).
* **CO₂**: tabella ppCO₂ → tempo alla perdita di coscienza (7-10 % di CO₂, cioè 53-76 mmHg a 1 atm, perdita di coscienza in pochi minuti `[P22]`; sotto 50 mmHg solo sintomi). Valori interni: STIMA.
* **Calore**: oltre 39,5 °C la dose cresce (STIMA).
* Soglie di dose: 0,25 sintomatico · 1,0 compromesso · 1,5 incosciente · 30 morte (STIMA). Se l'esposizione finisce la dose decade (`τ = 600 s`): chi è svenuto si riprende.
* **La morte è opzionale** (`death_enabled`, per scenario): senza, lo stato si ferma a "incosciente".
* **Retroazione**: un incosciente smette di lavorare (ritmo di riposo, FC che scende nell'ipossia grave con bradicardia e respiro agonico); un morto non scambia più gas e i suoi
  parametri vitali vanno a zero (la serie "dopo la morte è 0", richiesta di Luca), con le temperature che si rilassano a quella ambiente.

**(b) Parametri individuali** da sesso, età e massa: FC massima di Tanaka `FC_max = 208 − 0,7·età` `[P13]`; FC a riposo per sesso (60 M, 64 F, `[P14]`: le donne ~4 bpm in più); VO₂max (44 mL/kg/min uomo, 37 donna a 30 anni, calo
0,3/anno: STIMA) da cui il MET massimo; HRV a riposo (+5 ms per le donne `[P14]`, −0,4 ms per anno sopra i 30). Un valore scritto esplicitamente in `crew.yaml` vince sempre.

**(c) Ritmi circadiani e sonno.** FC con ampiezza ±3 bpm e massimo alle 15:00 `[P15]`; temperatura centrale 36,8 °C con ampiezza 0,4 °C e minimo alle 04:30 `[P15]`.
Il sonno segue un **ipnogramma deterministico** a cicli di 90 minuti: N1-N2-N3-N2-REM, con più N3 nei primi cicli (30 %, 22 %, ...) e più REM negli ultimi (8 % → 32 %) `[P16]`. Il battito
si modula per fase (N3: ×0,93; REM: ×1,07).

**(d) Temperatura centrale e idratazione come stati.** Lo sforzo accumula calore (`0,15 °C per MET sopra 1`, τ = 600 s, STIMA); il sudore sale con il MET oltre 2 (5 g/min per MET: 7 MET → 1,5 L/h, "giusto sul bersaglio" per Luca);
si beve "ad libitum" (il deficit si chiude con τ = 2 h). **Disidratazione**: +3 bpm di FC per ogni 1 % di massa persa `[P17]`, +0,2 °C di temperatura centrale (0,12-0,25 °C), più respirazione e HRV ridotta (STIME).
La **febbre** si accoppia alla FC (`+8,5 bpm/°C`, `[P8]`).

**(e) Microgravità.** Piccolo aumento cronico della FC (+3,4 bpm, meta-analisi `[P18]`) e HRV ridotta (×0,90), che si "adattano" in 10 giorni (richiesta di Luca). **Mal di spazio (SMS)**: severità per persona estratta dalla
distribuzione dello Shuttle (nessuno 33 %, lieve 30 %, moderato 24 %, grave 13 %, `[P19]`) con profilo temporale: parte entro ore, plateau fino al giorno 2, finito entro 3,5 giorni. Alza FC, FR e riduce HRV e temperatura cutanea (STIME).

**(f) Monossido di carbonio** (aggiunta nostra, da rivedere con Luca; `toxicity.py`). Vedi 4.4.

**(g) Serie battito-a-battito (RR) e fibrillazione.** Il modello genera la sequenza degli intervalli RR (ms) attorno a `60000/FC`, con la dispersione che riproduce la HRV (RMSSD).
Con un guasto `arrhythmia: af` il ritmo diventa irregolare (SD degli RR = 15 % della media, RMSSD tipico di una fibrillazione 80-250 ms `[P20]`), la SpO₂ oscilla (±1,5 %) e `rhythm = 1`.

**(h) Variabilità a breve termine (opzionale).** Un vero adulto non ha una linea di FC "tirata col righello". Con `variability > 0` si aggiunge un rumore di Ornstein-Uhlenbeck (τ = 25 s) a FC (±2,5 bpm), SpO₂ (±0,4 %) e FR (±1/min),
**solo sull'uscita** (non retroagisce sullo stato). Il default del motore è 0 (i dataset e il ML restano identici); `ares3 serve --vital-variability` usa 0,3 di default per rendere i grafici credibili.
**Attenzione**: con valori ≥ 0,5 il ML dell'equipaggio (addestrato su vitali lisci) segnala tutti: per usarne di più va riaddestrato con dati generati con la stessa variabilità.

**Parametri vitali che escono** (tutti arrivano al monitor attraverso i sensori "indossabili"): `hr`, `spo2`, `resp_rate`, `hrv_rmssd`, `skin_temp_c`, `core_temp_c`, `rr_interval_ms`, `cohb_pct` (SpCO), più
`health_state`, `rhythm`, `nausea`, `dehydration_pct`, `sleep_stage`, `gas_scale` (non misurabili ma usati dal motore e dal monitor).

### 4.4 Il monossido di carbonio (modello di Coburn-Forster-Kane)

Il CO si lega all'emoglobina molto più dell'ossigeno e forma la **carbossiemoglobina (COHb)**. Il modello CFK `[T1][T2]` ne calcola la concentrazione nel sangue a partire dal CO nell'aria:

```
V_b · d[COHb]/dt = V_CO + P_ICO / B − [COHb] · P_cO₂ / (M · [O₂Hb] · B)        B = 1/D_LCO + P_L/V_A
```

con `M = 218` (costante di Haldane), volume di sangue 5,5 L (70 mL/kg uomo, 65 donna: STIMA), emoglobina 15 g/dL (13,5 donna), D_LCO 30 mL/min/mmHg (24 donna), produzione endogena 0,007 mL/min, ventilazione alveolare
ricavata dalla CO₂ prodotta (`V_A = 0,863·VCO₂/0,056`). A riposo la COHb è ~0,4 % (la si calcola in equilibrio all'inizio).

Come entra nel resto del modello: la COHb sottrae emoglobina al trasporto di ossigeno, quindi abbassa la **saturazione funzionale**, che viene tradotta in un PIO₂ efficace (`effective_pio2`): questo alimenta la dose di ipossia (quindi lo stato di salute) e la tachicardia.
**Ma il pulsossimetro non se ne accorge:** legge la COHb come ossigenata. Quindi il parametro vitale `spo2` resta normale e il canale che vede l'avvelenamento è `cohb_pct` (SpCO, co-ossimetria). È un dettaglio clinico reale, e il motivo per cui il monitor ha rilevatori separati su SpCO e SpO₂.
Non modellati: la tossicità da HCN/NH₃ e il FED (ISO 13571).

### 4.5 L'elettrocardiogramma sintetico (solo visualizzazione)

L'ECG che si vede nella dashboard non viene dal simulatore: lo genera il browser (`dashboard/src/domain/ecg.ts`), ispirato al modello dinamico di McSharry (ECGSYN, IEEE TBME 2003): il cuore è un punto che gira su un ciclo di fase θ e il segnale è una somma di gaussiane
centrate sugli angoli P, Q, R, S, T. Ad ogni battito durate e posizioni si ricalcolano dagli intervalli (PR, QRS, QT corretto con Fridericia), quindi si allungano con la frequenza come in un ECG vero. FC, HRV, ritmo (sinusale o fibrillazione) e respirazione vengono dai vitali simulati; ampiezze e QT dipendono da sesso, età e BMI.
Tutte le misure di morfologia sono **STIME** da intervalli di libro di testo. **Non retroagisce mai sulla fisiologia.**

### 4.6 Come reagiscono gli NPC alle emergenze (`core/response.py`)

Gli NPC seguono la logica della ISS: **avvisa → raduna → lavora**, con ruoli e una linea di successione. Il modulo legge le emergenze *confermate* del monitor e lo stato *vero* dell'equipaggio (i compagni si vedono tra loro). Restituisce ordini per NPC (un blocco di programma che sostituisce
temporaneamente quello della giornata), che il motore applica al tick dopo.

* **Avvisa (Warn).** Ogni astronauta si accorge dell'allarme dopo un ritardo casuale (2-6 s, +30 s se dorme).
* **Raduna (Gather).** Tutti si ritirano nel **rifugio sicuro**: il modulo più vicino al mezzo di ritorno che non sia pericoloso e resti raggiungibile (o il mezzo stesso se il pericolo è il modulo accanto).
* **Lavora (Work).** Il **comandante in carica** (il primo capace nella successione `comandante → ingegnere → botanico → medico`) conta le teste e, se abilitato, approva le azioni in attesa. Il **medico** va dal ferito, a meno che questo
  voglia dire entrare in un modulo pericoloso.
* **Evacua.** Quando il **tempo di riserva alla pressione minima** (TRes, capitolo 8.2) scende sotto 600 s, oppure l'estintore è stato scaricato `fire_evacuate_s` fa e il fuoco brucia ancora, **tutti entrano nel lifeboat** (stato "a scatto", resta finché non c'è il via libera). Se il modulo in perdita è già isolato e vuoto non si evacua (non costa aria all'equipaggio).
* **Sigilla.** Quando tutti i presenti capaci sono a bordo, l'equipaggio **chiude i portelli del veicolo** (`seal_vehicle`) così il veicolo tiene la sua aria mentre la stazione perde la propria. Il portello resta chiuso dopo il via libera.
* **Solo i casi CRITICI** di tipo `depressurization`, `fire`, `toxic` fanno scattare l'allarme di gruppo (`gather_on`): un avviso viene gestito dove l'equipaggio si trova.
* **Medico, senza allarme di gruppo.** Un'emergenza `medical` confermata manda il medico dalla persona segnalata, anche senza allarme di gruppo.
* **Riparazione.** Un'emergenza `equipment` confermata manda l'ingegnere nel modulo; dopo `repair_s` il motore riporta online gli attuatori fermi del modulo. Una perdita *solo avviso* (veloce o lenta) manda comunque l'ingegnere:
  dopo `repair_leak_s` (1800 s, STIMA) il motore ferma la perdita (`repairable: false` la rende non riparabile). Dopo un rilascio tossico sigillato, l'ingegnere in protezione "mette in sicurezza" la sorgente dopo `secure_source_s`.
* **Stand-down.** `stand_down_delay_s` (120 s) dopo l'ultima emergenza chiusa, riprendono i programmi.

Chi è incapacitato (stato 3 o 4) resta dov'è e **non ha ruolo**. Gli spostamenti sono istantanei; il ritardo di reazione rappresenta il tempo di percorrenza. Il comportamento reattivo "fine" (psicologia, panico) è fuori scopo: il progetto monitora la salute.

---
## 5. I sensori: come si trasforma la verità in misura

> Proprietà di questa parte: **Mario** (fisica dei sensori), **Luca** (wearable). Codice: `plugins/sensors/instruments.py` (strumenti della ISS), `plugins/sensors/standard.py` (sonde semplici e indossabili), `sdk/metrics.py`.

Un sensore modella **solo lo strumento sano**. I guasti (bias, deriva, blocco, perdita di campioni, rumore) li applica il **motore** sopra l'uscita del sensore, così un plugin non deve sapere nulla dei guasti
e lo stesso guasto si può mettere su qualunque sensore.

### 5.1 La catena di uno strumento sano

Per i sensori della stazione (`Instrument`, `ActuatorTelemetry`, `StationTelemetry`) la catena è, nell'ordine (guida di Mario, §3.1):

1. **Ritardo del primo ordine**: `v += (verità − v)·(1 − e^(−dt/τ))`. Le schede tecniche danno T90 = 2,303·τ. (Il τ di ogni strumento viene dal foglio di Mario; i valori delle sonde semplici sono nella tabella 5.2.)
2. **Sensibilità incrociate** della tecnologia: per esempio un sensore NDIR di CO₂ legge `+0,15 % per hPa` di pressione e `−0,08 % per % di O₂` di fondo.
3. **Errore fisso di questa unità** (`bias_sigma`), estratto una volta sola con il generatore del sensore. **Non si media via** (a differenza del rumore) e ogni unità ha il suo. È il motivo per cui nel ML i **livelli non sono caratteristiche** (capitolo 9.2).
4. **Deriva lenta sana** della tecnologia (assoluta e/o relativa per anno), che torna a zero a ogni **calibrazione** (`calibration_interval_d`). La fase della calibrazione è sparsa tra le unità, così due sensori ridondanti non si azzerano insieme.
5. **Rumore gaussiano** `σ`, **quantizzazione** alla risoluzione e **saturazione** agli estremi del campo. Gli NDIR di CO₂ oltre il campo degradano la lettura (`extend_factor`: validi fino a 3× il campo; saturazione morbida fino a 22,8 mmHg).

Le **ridondanze** sono costruite apposta con **tecnologie diverse** (per esempio, per l'O₂, una cella soggetta a invecchiamento e un sensore paramagnetico) perché le loro derive sono indipendenti: due sensori identici derivano insieme e guastano insieme, rendendo
la ridondanza inutile. Se due letture divergono è un guasto di strumento; se si muovono insieme è un evento vero. Con tre sensori nello stesso punto il voto dice anche *quale* è sbagliato.
Esempio verificato: la cella O₂ elettrochimica invecchia (`usl_ppO2_a` da 20,6 a 19,8 kPa) mentre la paramagnetica `_b` legge 21,1 → 21,8, e la pO₂ vera sale a 22,1 perché il controllore si fida della cella invecchiata.

### 5.2 I tipi di sensore

| Tipo (`kind`) | Cosa misura | Note |
|---|---|---|
| `Instrument` | una sonda ambientale in un modulo: T, RH, ppCO₂, ppO₂, P, ppH₂O, ... | è la catena 5.1 |
| `ActuatorTelemetry` | un canale di telemetria di un attuatore (`target: actuator:<id>`) | per esempio corrente del soffiante, temperatura del letto del CDRA, tensione dello stack dell'OGA |
| `StationTelemetry` | stato della stazione: sole, β, batteria (SOC %), generazione e carico | |
| `McaSensor` | spettrometro di massa condiviso (MCA) | vedi sotto |
| `HatchPosition` | finecorsa di un portello: 1 aperto, 0 chiuso | un portello bloccato (`hatch_stuck`) si vede confrontando il comando con la posizione misurata |
| `ModuleSensor` | sonda semplice (lifeboat, tuta): lag + rumore gaussiano | default: T σ 0,1 °C τ 30 s; RH σ 1 % τ 20; ppCO₂ σ 0,02 mmHg τ 20; pO₂ σ 0,05 kPa τ 10; P σ 0,05 kPa τ 5; CO σ 0,3 ppm τ 20 (cella elettrochimica, STIMA); fumo σ 0,02 mg/m³ τ 5 (fotoelettrico, STIMA) |
| `WearableSensor` | l'indossabile di un astronauta: verità + rumore bianco | rumore (STIME, da validare con Luca): FC 1 bpm, HRV 2 ms, SpO₂ 0,5 %, FR 0,5/min, temp. cutanea 0,1 °C, temp. centrale 0,05 °C, SpCO 0,3 % |

**MCA (Major Constituents Analyzer).** È **un solo strumento lento condiviso da 8 moduli**, uno per canale di gas. Ogni `cycle_s / n_moduli` secondi (cicli di 1200 s, cioè un modulo ogni ~20 minuti)
emette **un solo campione**, del modulo successivo nella rotazione, **com'era `delay_s` (45 s) prima** (il ritardo delle tubazioni). L'`entity_id` dell'osservazione dice quale modulo ha letto. I quattro canali dello stesso strumento campionano lo stesso modulo nello stesso istante, come lo strumento vero.
Perché conta: l'MCA ha pochi campioni per finestra e non dev'essere giudicato come gli altri sensori (capitolo 8.2).

**Gli indossabili sono misura pura.** Il wearable è *verità più rumore bianco*, senza errore fisso per unità. Per questo, a differenza dei sensori ambientali, per l'equipaggio **i livelli sono caratteristiche lecite** nel ML (capitolo 9.5).

### 5.3 La telemetria degli attuatori: vedere il guasto prima dell'aria

Ogni attuatore pubblica **canali di telemetria** (`BaseActuator.telemetry`): per esempio il CDRA `T_bed_1`, `T_bed_2`, `I_blower`, `pos_ASV`, `P_W`; l'OGA `V_stack`, `I_stack`, `H2_in_O2`, `Q_O2`; un CCAA `rpm`, `I`, `T_out`, `cond_kg_h`, `liq`, `q_removed_w`; la PCA `pos_N2`, `P_tank_N2`; una ventola `rpm`, `I`, `Q_cfm`; il TCS `T_loop`, `Q_tot`, `T_rad_out`. I sensori con `target: actuator:<id>` li leggono come qualunque altra grandezza.
Perché è prezioso: **un guasto si vede nella macchina prima che l'aria cambi**. Un riscaldatore del CDRA in corto si vede dalla temperatura del letto che non sale, ore prima che la CO₂ salga. Il ML stadio A usa proprio questi canali (gruppi di sensori, capitolo 9.3).

### 5.4 Le misure che arrivano a tutti: `Observation`

Ogni tick, per ogni sensore "dovuto" a `rate_hz`, nasce un'osservazione con `tick`, `t_s`, `sensor_id`, `entity_id` (cosa misura: modulo, astronauta, attuatore), `metric`, `value` (misura), `value_true` (verità). Il guasto sensore viene applicato **dopo** (`FaultInjector.corrupt`) e può anche
**scartare** il campione (dropout). La riga esportata nel dataset porta insieme `value`, `value_true` e l'etichetta (capitolo 11.1).

---

## 6. Gli attuatori: le macchine che tengono in vita la stazione

> Proprietà di questa parte: **Mario**. Codice: `plugins/actuators/eclss.py` (la ISS), `plugins/actuators/life_support.py` (lifeboat e tuta).

Gli attuatori **leggono le misure** (mai la verità) per decidere cosa fare, ma applicano la **fisica sullo stato vero del proprio modulo** (un depuratore respira l'aria vera). Restituiscono flussi (mol/s, W) e **non toccano il mondo**.
Per questo un sensore difettoso degrada davvero il controllo. I degradi arrivano come guasti `actuator_degrade` (`fraction`, `ramp_s`, `component`) attraverso il "fattore di capacità"; `actuator_offline` li ferma (il motore chiede allora la telemetria "da spento");
`actuator_stuck` forza un comando.

### 6.1 CDRA: il depuratore di CO₂ (Carbon Dioxide Removal Assembly)

Due unità, `CDRA-A` (USL, attiva) e `CDRA-B` (NOD3, **in standby**: nominale realistico, un CDRA attivo). Funziona a **mezzi-cicli di 144 minuti** `[F22]`: un letto adsorbe, l'altro si rigenera scaldandosi (200 °C `[F29]`) e a ogni scambio c'è una **pausa di 60 s** senza rimozione.
La portata di CO₂ rimossa dipende dalla CO₂ stessa:

```
R(pp) = R₀ · η · min(1,8 ; (pp / 2,0 mmHg)^0,8)            R₀ = 1,094·10⁻³ mol/s (4,16 kg/giorno a 2 mmHg, 4 persone) [F5]
```

con `η = 0,85` (STIMA nostra: solo ~22 dei ~276 CFM d'aria passano dal depuratore `[F28]`), esponente 0,8 (ricavato da 2→4,6, 3→6,8, 4→7,9 kg/giorno `[F31]`), saturazione a 1,8. L'effetto sul sensore è un **dente di sega** sulla ppCO₂ con il periodo del mezzo-ciclo.
Potenza 1000 W, calore in cabina 500 W (620 W vanno al TCS). Comandi: `on` sveglia lo standby, `off` ferma, `auto` ripristina.
Telemetria: temperatura dei due letti (uno si scalda nel 60 % del mezzo-ciclo e tiene, l'altro si raffredda), corrente del soffiante, posizione della valvola di selezione (0,5 durante lo scambio).
Verificato: con il 60 % di capacità la ppCO₂ passa da 2,4 a 3,7 mmHg in 4 giorni e converge a ~4,4 (costante di tempo ~30 h).

### 6.2 OGA: il generatore di ossigeno (elettrolisi dell'acqua)

Isteresi sulla ppO₂ **misurata**: si accende sotto **20,7 kPa**, si spegne sopra **21,7 kPa**, dopo un avvio di **900 s** (in avvio consuma solo la potenza di standby). Produce `1,953·10⁻³ mol/s` di O₂ (5,4 kg/giorno, il nominale per 4 persone `[F6]`), 3573 W, 300 W di calore.
La **tensione dello stack** sale quando la capacità cala (`V = V_nom/√f`): uno stack invecchiato richiede più tensione per meno ossigeno (verificato: da 45 a 51 V, da 2,6 a 1,75 slpm in 4 giorni). Il guasto "H₂ nell'O₂" lo spegne (`H2_in_O2` sale a 3 %).

### 6.3 CCAA: temperatura e umidità (Common Cabin Air Assembly)

Raffreddamento proporzionale più scambiatore **condensante**. La condensa si forma sulla parete fredda alla temperatura dell'anello freddo (4,4 °C `[F9]`):

```
m_condensa = max(0, w_in − w_sat(parete)) · m_aria          (w = rapporto di umidità, kg di vapore per kg d'aria secca)
```

Parametri: 2500 W sensibili max, ventola 200-400 CFM, condensa max 1,2 kg/h `[F8]`. Due guasti diversi: **ventola sporca** (`component: fan`) sposta meno aria; **rivestimento idrofobico** (`component: chx`) condensa meno e infine porta acqua *liquida* a valle (canale `liq`,
che richiede un'aria umida: RH > 55 %). La temperatura dell'anello freddo la legge dal TCS. Il guasto `F-ATT-CCAA-IDROFOBO` colpisce **tutti e sei** i CCAA (una sola unità sarebbe compensata dalle altre e non si vedrebbe): in due giorni l'RH sale da 31 a 61 % con la bandiera "acqua liquida".

### 6.4 PCA: pressione e azoto (Pressure Control Assembly)

Reintegra azoto sotto **97,9 kPa** (chiude a 99,5), e ha una **valvola di sfogo** sopra **102,7 kPa** `[F2]`. Reintegro 1·10⁻² mol/s (STIMA) da un serbatoio da 12.000 mol (~340 kg: STIMA). La grandezza da guardare è **quante volte si apre la valvola**, che non dipende da bias o deriva dei sensori di pressione.
Comandi: `off` (smette di immettere gas: è la contromisura della decompressione, perché permette di misurare la perdita), `on` (valvola forzata aperta: il guasto "aperta"), `auto`.

### 6.5 IMV e ventole delle cabine

Ventola a velocità fissa (140 CFM, 8511 giri `[F25]`) che **determina lo scambio d'aria di un portello**: la sua portata si somma a `diffusion_coeff` mentre il portello è aperto. Degradata (detriti) mantiene la velocità e sposta meno aria; corrente e portata calano. Spegnerla (`off`) è parte dei playbook di incendio e di rilascio tossico.
La portata dell'IMV non è telemetrata in continuo sulla ISS (il foglio avverte): `imv_usl_fwd_Q` è campionata una volta al giorno.

### 6.6 TCS: il circuito termico (Thermal Control System)

Anello freddo lumped: assorbe il calore tolto dai CCAA più un carico base (32 kW, STIMA) e respinge al massimo 70 kW (due anelli da 35 kW `[F9]`; più caldo = i radiatori respingono di più). Finché regge, l'anello sta a **4,4 °C**; oltre la capacità (un anello d'ammoniaca perso: `fraction 0,5`) si scalda, i CCAA perdono la differenza di
temperatura che li guida e la stazione si scalda lentamente. La temperatura dell'uscita dei radiatori dipende dal carico e scende in eclissi.

### 6.7 Lifeboat e tuta: la vita di scorta

Per il lifeboat e la tuta EVA, attuatori semplici a isteresi (`life_support.py`): depuratore di CO₂ (acceso sopra 2 mmHg, spento sotto 1), generatore di O₂ (banda ±0,2 kPa), deumidificatore (acceso al 58 %, spento al 48 %: comfort 30-60 % `[S6]`), termostato proporzionale, regolatore di pressione
(la tuta tiene 46,66 kPa ± 0,3). Hanno la **propria alimentazione**: il monitor non potrà mai spegnerli (capitolo 8.8). Sono placeholder da rivedere con Mario.

### 6.8 La guardia di sicurezza (valida per tutte le azioni)

Prima di eseguire qualunque azione il motore applica le regole di sicurezza della ISS (SpaceOps 2023, "Safe Haven and Safe Return"):

* **non si chiude mai un portello che taglia fuori qualcuno dal mezzo di ritorno** (si controlla la raggiungibilità sul grafo, contando come passabile il portello del veicolo);
* **non si chiude mai il portello del veicolo**;
* **non si toglie mai la corrente** al mezzo di ritorno né al volume della tuta.

---

## 7. I guasti e la verità a terra

### 7.1 Che cos'è un guasto

Un **guasto** (`FaultSpec`) è un evento dichiarato nello scenario con: `id`, `type`, `targets` (id di moduli, sensori, attuatori, portelli o astronauti), `start_s`, `duration_s` (nessuna = fino alla fine), `params`, `anomaly_type` (l'etichetta nel dataset) e `priority`.
Può anche essere **iniettato durante la corsa** (`Engine.inject`: pulsanti della dashboard, ricerca interattiva) con gli stessi effetti e le stesse etichette di uno scritto nello scenario.

| Categoria | Tipi | Cosa fa |
|---|---|---|
| Sensore | `bias`, `drift`, `stuck`, `dropout`, `noise` | corrompe la **lettura**; `value_true` non si tocca mai |
| Fisico | `leak`, `co2_source`, `co_source`, `heat_source`, `fire`, `hatch_stuck` | cambia lo stato del modulo (o inchioda un portello) |
| Attuatore | `actuator_offline`, `actuator_degrade`, `actuator_stuck` | ferma, riduce o forza una macchina |
| Medico | `medical` | passato alla fisiologia dell'astronauta (parametri del modello) |

Dettagli dei guasti sensore: `bias` (offset costante; con `decay_tau_s` si smorza, come la condensa su un sensore di umidità); `drift` (rampa assoluta e/o relativa); `stuck` (congela l'ultimo valore); `dropout` (probabilità di perdere il campione, anche solo per alcuni moduli: la linea di campionamento MCA);
`noise` (deviazione fissa o multiplo del proprio σ).

### 7.2 Il catalogo di 26 guasti (foglio `06_GUASTI` di Mario)

Raggruppati per famiglia (la famiglia è anche quella del classificatore di stadio B, capitolo 9.4). Tabella completa con le etichette all'appendice 15.1.

* **Fisici (4)**: perdita lenta del tunnel PRK, depressurizzazione rapida, portello bloccato (con perdita in PRK), incendio.
* **Attuatori (13)**: CDRA (degrado, arresto, riscaldatore guasto), OGA (stack invecchiato, H₂ alto), CCAA (ventola, rivestimento idrofobico), IMV (degrado, arresto), ventola cabina (CQFAN), PCA (chiusa, aperta), TCS (circuito).
* **Sensori (9)**: bias del sensore di pressione, deriva CO₂, invecchiamento cella O₂, blocco, dropout, rumore, offset RH (condensa), linea MCA, filamento MCA (deriva dell'MCA).

I parametri hanno **intervalli** (foglio 06, minimo/massimo) in `scenarios/station/fault_ranges.yaml` (generato), con cui il generatore di dataset estrae valori diversi a ogni corsa (`--randomize`).

### 7.3 Etichette: "guasto attivo" non vuol dire "effetto visibile"

Ogni riga esportata ha `is_anomaly`, `anomaly_type`, `anomaly_ids`. **Regola** (`core/faults.py::label_row`): una riga è anomala quando un guasto ha come bersaglio **il sensore, la cosa misurata, il suo modulo o un attuatore di quel modulo, o un portello del modulo**.
Con più guasti vince la `priority` più alta (a parità l'id) e tutti gli id vanno in `anomaly_ids`. Le righe non anomale sono `nominal`. Un astronauta morto (`health_state ≥ 4`) è sempre `dead`.

Attenzione: l'etichetta significa **"guasto attivo"**. Una deriva lenta è "attiva" da subito ma si vede solo dopo ore. Per sapere *da quando è visibile* si usa la **corsa gemella** (capitolo 11.3).

### 7.4 Eventi medici

Gli eventi medici di `scenarios/events/*_faults.yaml` (febbre, disidratazione, fibrillazione, stress, mal di spazio, tachicardia sopraventricolare, bradicardia, infezione respiratoria, sforzo anomalo) sono guasti di tipo `medical` con i parametri del capitolo 4.3.
Nel generatore di dataset si iniettano sulla stazione con **ampiezza ±30 %** del valore di Luca (STIMA) e partono dentro un blocco di attività scelto (sonno, lavoro o esercizio). Esempio: `eng_fibrillation` → FC verso 150, SpO₂ verso 92,5, ritmo `af`, +3 di FR, rampa 60 s, durata 15 minuti.

---
## 8. Il sistema di monitoraggio basato su regole

> Proprietà di questa parte: il team software, con le soglie come **STIMA** da confermare con Mario e Luca. Codice: `core/monitor.py`, `core/responder.py`, `core/procedures.py`, `core/leaksearch.py`, `plugins/monitor/detectors.py`,
> configurazione in `scenarios/station/monitor.yaml` (generata da `tools/build_station.py`). Fonti: `docs/reference/monitoring-ml-sources.md`, `docs/reference/depressurization-sources.md`.
> Il riferimento è la **ISS** (le emergenze, i livelli di allarme, i playbook), mai Marte.

### 8.1 Il percorso di un'informazione nel monitor

```
misure dei sensori (Observation.value)
   │
   ▼
RILEVATORI  ──────────────▶  SEGNALI  (Signal: "ho prove di un'emergenza di tipo X nel modulo Y")
(regole e ML)                  │
                               ▼
                    CLASSIFICATORE / DEBOUNCE  ──▶  EMERGENZA  (sospetta → confermata → chiusa)
                               │
        ┌──────────────────────┼──────────────────────────────┐
        ▼                      ▼                              ▼
   PLAYBOOK             PROCEDURA (checklist           RISPOSTA DELL'EQUIPAGGIO
 (mette in sicurezza     per le persone)               (gli NPC: raduna, ripara, assiste)
  la macchina)
```

Un **rilevatore** (plugin, sottoclasse di `BaseDetector`) legge le **misure** di una *metrica* sui *moduli* (mai un id di sensore: se cambia l'insieme dei sensori il file del monitor non si tocca) e restituisce `Signal` finché l'evidenza regge.
**Non** fa debounce e **non** apre emergenze: lo fa il classificatore. Il tipo e la gravità dell'emergenza li decide lo YAML del rilevatore, il rilevatore fornisce solo la prova.

### 8.2 I rilevatori a regole, uno per uno

**`Threshold`: una soglia sul valore misurato.** Scatta quando il valore (o la sua media su `window_s`) è fuori da `[min, max]`. Con la finestra giudica solo quando è piena almeno al 50 %, come gli allarmi di legge che replica.
Usi: pressione minima (490 mmHg = 65,3 kPa, il `P_minimum` della ISS `[ICES-2025-126]`), ppCO₂ media oraria > 3 mmHg (stesso limite e stesso significato dell'allarme NASA-STD-3001: è un problema di *apparecchiatura*, non un rilascio tossico), fumo > 0,5 mg/m³ (incendio), CO > 25 ppm (rilascio tossico).
`NpcThreshold` è lo stesso ma su un wearable: l'emergenza è `medical`, con `subject` (la persona) e il modulo dove si trova.

**`PressureDrop`: la pressione che scende troppo in fretta (perdita d'aria).** Pendenza ai minimi quadrati su una finestra, in mmHg/min. La ISS gradua la perdita d'aria **per velocità** `[ICES-2025-126]`:

| Rilevatore | Finestra | Soglia | Cosa significa | Gravità |
|---|---|---|---|---|
| `leak_breach` | 30 s | ≥ 8 mmHg/min | rottura | critica |
| `leak_rapid` | 300 s | ≥ 0,87 mmHg/min | **depressurizzazione rapida** (soglia ISS) | critica |
| `leak_fast` | 30 min | ≥ 0,4 | perdita veloce (soglia ISS) | avviso |
| `leak_slow` | 2 h | ≥ 0,1 | perdita lenta (≈ 6 mmHg/h: come la perdita del 2020 nella camera intermedia ISS, 7-9 mmHg/h) | avviso |
| `leak_trend` | 6 h | ≥ 0,03 | tendenza su ore (la ISS vede 2 mmHg/giorno) | avviso |
| `pressure_minimum` | istantaneo | < 65,3 kPa | pavimento assoluto di 490 mmHg | critica |

La **finestra decide quanto piccola può essere una velocità per emergere dal rumore** della sonda di pressione (0,05 kPa): per questo c'è un rilevatore per scala temporale. Ogni rilevatore ha anche il suo `confirm_s` (30 s per il rapido, 5 min il veloce, 10 min il lento, 30 min la tendenza).
Riporta il **TRes** (tempo di riserva alla pressione minima), formula ISS `[ICES-2025-126]`:

```
TRes = P · ln(P / P_min) / |dP/dt|        (esatta per una perdita proporzionale alla pressione, l'orifizio che il motore modella)
```

`recent_s` impedisce un falso allarme sui moduli vicini: quando si isola un modulo, i vicini smettono di scendere ma la loro finestra lunga "ricorda" l'avvallamento per minuti; il rilevatore chiede che la discesa si veda anche *negli ultimi 90 s* alla metà della soglia.
`drop_kpa` (variazione netta della pressione sulla finestra) serve a capire *quale* modulo perde (capitolo 8.6).

**`Variance`: un sensore il cui RUMORE è cambiato (bloccato o rumoroso).** Confronta ogni sensore con il **proprio** rumore abituale (una media lenta della sua variabilità, costante di tempo 6 h): niente soglie nell'unità della metrica, la regola vale uguale per un termometro e per una sonda di CO₂.
Il rumore si stima dalle **differenze tra campioni consecutivi**, così un cambiamento *vero* della grandezza (la CO₂ che sale in un volume piccolo) non sembra rumore. Scatta con rumore < 5 % del solito (**bloccato**) o > 3× (**rumoroso**). Dopo un'ora di storia. Segue per modulo anche un sensore che ruota (l'MCA).
Il segnale riguarda **un sensore** (`subject` = id del sensore) e apre un'emergenza `sensor_fault` per sensore. È "varianza ~0 = sensore bloccato, deviazione alta con media ferma = rumore" del catalogo.

**`RedundancyResidual`: sensori ridondanti che non vanno più d'accordo.** Per ogni modulo con ≥ 2 sensori della stessa grandezza calcola, per ciascuno, la media di finestra meno la media degli altri (il *residuo*). Poiché ogni unità ha un suo errore fisso, conta **di quanto il residuo si sposta dalla propria linea di base**
(imparata nella prima ora). Cattura bias, deriva e offset di *un* sensore, che una soglia sul valore non distingue da un cambiamento reale. Con 3 o più sensori il colpevole è quello che si è spostato di più; con 2 si nomina la *coppia* (`usl_P_a~usl_P_b`), tranne che per la **pressione**:
i moduli uniti da portelli aperti hanno la stessa pressione, quindi la **mediana degli altri moduli del gruppo** (servono almeno tre) arbitra quale dei due si è mosso. Si lasciano fuori i moduli i cui sensori non vedono la stessa aria (per esempio quello all'uscita di un depuratore: `nod3_ppCO2_b`).
I sensori radi (MCA) non partecipano: con pochi campioni per finestra "non sarebbero d'accordo con nessuno" per puro caso.

**`EarlyWarningScore`: il punteggio di allerta precoce (NEWS2) sugli indossabili.** Adattamento del *National Early Warning Score 2* del Royal College of Physicians `[R8]` ai wearable: quattro parametri (frequenza respiratoria, SpO₂ scala 1, frequenza cardiaca, temperatura centrale),
più la coscienza (`health_state ≥ 2` vale 3 punti). La pressione arteriosa manca (il wearable non la misura). Fasce NEWS2 vere, ad esempio FR: ≤ 8 → 3 punti, 9-11 → 1, 12-20 → 0, 21-24 → 2, ≥ 25 → 3.
Due scelte fondamentali:

* si usa la **media di 5 minuti** di ogni vitale, non il campione: con i wearable in continuo il NEWS2 sul singolo campione dà moltissimi falsi positivi `[R18]`;
* **FC e FR non si valutano durante l'esercizio** (MET ≥ 4) **né nei 30 minuti dopo** (cuore e respiro impiegano tempo a normalizzarsi): un ospedale non sa nulla di tapis roulant, il nostro punteggio sì.

Due istanze: `news_warning` (punteggio ≥ 5 *o* un parametro a 3 punti → avviso, conferma 300 s) e `news_critical` (≥ 7 → critica, conferma 60 s). **STIMA**: uno score NEWS2 senza pressione arteriosa non è validato, da confermare con Luca.

**I rilevatori sull'equipaggio con causa nota** (regole su wearable, in ordine dal più specifico al meno): `cohb_critical` (SpCO ≥ 15 %), `cohb_raised` (≥ 5 %), `low_spo2` (< 90 %, causa `hypoxia`), `high_core_temp` (> 38,5 °C, causa `fever_or_heat`), `impaired` (`health_state ≥ 2`, causa sconosciuta).
L'ordine nello YAML **conta**: il monitor tiene la causa del *primo* rilevatore elencato che la dà (specificità). SpCO prima di SpO₂ perché il pulsossimetro non vede il CO.

### 8.3 Il classificatore: da segnali a emergenze

Per ogni coppia `(tipo di emergenza, modulo, soggetto)` il classificatore tiene una **traccia** con tre stati:

* **sospetta** (`suspected`): al primo segnale;
* **confermata** (`confirmed`): dopo `confirm_s` di segnale **continuo** (default 5 s; ogni rilevatore può avere il proprio, per esempio 30 s per la perdita rapida, 600 s per un sensore);
* **chiusa** (`cleared`): dopo `clear_s` senza segnale (60 s di default). Un'emergenza chiusa si riporta ancora una volta nel tick e poi sparisce.

Una **emergenza** (`Emergency`) porta: `kind` (`depressurization`, `fire`, `toxic`, `equipment`, `sensor_fault`, `medical`, `anomaly`), `module_id`, `severity` (`warning`/`critical`), `state`, `alert_class`, `tres_s`, `subject`, `cause`, `evidence`, `detail`, i rilevatori che l'hanno sostenuta.

Dettagli che fanno la differenza:

* **Classi di allerta** (come le vede l'equipaggio, livelli ISS `[R1]`): `emergency` (rosso), `warning` (arancio), `caution` (giallo), `advisory` (blu). Si ricavano dalla tabella `classifier.classes` dello YAML con chiave `tipo:gravità:causa`, `tipo:gravità` o `tipo`.
  Senza voce: critica → emergency, avviso → warning. Esempi: un guasto del CDRA da degrado è *caution*, da arresto è *warning*; un sospetto di fibrillazione atriale è *emergency*; il mal di spazio è *advisory*.
* **I tre stati del sistema** (`monitor_mode`), il massimo sulle emergenze aperte:

  | Stato | Quando | Banner |
  |---|---|---|
  | `passive` | nessuna emergenza aperta | verde |
  | `alert` | almeno una emergenza *sospetta*, o una confermata di classe `caution`/`advisory` senza playbook | giallo |
  | `reaction` | almeno una *confermata* di classe `emergency`/`warning`, o con un playbook in corso | rosso o arancio |

  Sale subito e **scende solo dopo 60 s** (`mode_hold_s`) senza il livello più alto, così non lampeggia.
* **Una perdita = una emergenza.** Con `group_by: connected`, i segnali di perdita dei moduli uniti da portelli aperti si **fondono** in un'unica emergenza, nel modulo la cui pressione è calata di più (`drop_kpa`): attraverso i portelli aperti tutti i moduli scendono quasi insieme, e senza fusione partirebbero
  un playbook per ogni modulo coinvolto, per lo stesso foro. Un modulo che ha già un'emergenza del gruppo la tiene (altrimenti il "più veloce" cambierebbe di tick in tick e ogni cambio ricomincerebbe la conferma).
* **Una persona che si muove** ha **una sola traccia** (il suo modulo la segue): una traccia per modulo ricomincerebbe la conferma a ogni spostamento.
* **Un sensore che "muore nel vuoto" non è un guasto di sensore.** In un modulo che si sta depressurizzando, le sonde di pressione vanno a zero: lo spiega la perdita, il segnale `sensor_fault` si scarta.
* **Allarme manuale.** Un membro dell'equipaggio può dichiarare un'emergenza (`declare_emergency`, come sulla ISS): confermata subito, chiusa dopo `clear_s` a meno che i rilevatori la sostengano.
* **Cambiamento fatto dal sistema stesso.** Quando una contromisura (un playbook, una riparazione) cambia un attuatore, lo scalino che ne deriva nella telemetria **non è un guasto**: per 6 ore (`explain_change`) una *nuova* diagnosi ML di apparecchiatura in quel modulo non è creduta e i sottosistemi di stadio A anomali sono "tenuti" (capitolo 9.3).
  Un'emergenza già aperta continua.

### 8.4 I playbook: mettere in sicurezza la macchina

Un **playbook** è la lista di azioni che il sistema compie (o propone) quando un'emergenza di un certo tipo e gravità è confermata. Ogni passo ha un **livello**:

* `auto`: parte subito (salvataggio reversibile);
* `confirm`: diventa una **richiesta** (`PendingAction`) che *qualunque* membro dell'equipaggio o la UI può approvare o rifiutare entro una scadenza; allo scadere decide `on_timeout`: `execute` (le azioni che salvano la vita) o `discard`.

**Perché chiunque può approvare:** è una scelta di progetto (il monitor è aperto a tutti): in un'emergenza non si può aspettare che sia il comandante a rispondere.

I playbook della stazione (`scenarios/station/monitor.yaml`):

| Emergenza | Azioni |
|---|---|
| **Depressurizzazione critica** | spegne la PCA e l'OGA (non si immette gas, così si può misurare la perdita), spegne le ventole del modulo (per sentire e percepire la perdita), annuncia, e fa partire la **ricerca della perdita** (`search:<modulo>`) che chiude i portelli per trovare e sigillare il modulo che perde. Il portello del lifeboat *non* si apre: resta chiuso finché l'equipaggio non vi si ritira. |
| **Depressurizzazione avviso** (veloce/lenta) | nessun allarme di gruppo, gas di reintegro acceso (compensa mentre si cerca); annuncio "verifica perdita"; propone `isolate:<modulo>` come `confirm` (300 s, poi scartato) |
| **Incendio** | ventole del modulo spente (senza convezione la fiamma si soffoca), OGA e PCA spenti, **corrente tolta al modulo** (`power off`: come la risposta automatica della ISS `[R3]`); i moduli *vitali* USL e NOD3 solo con conferma di 60 s e `on_timeout: execute` (con un solo depuratore la ppCO₂ sale ~1 mmHg ogni 6-8 h, un incendio si misura in minuti); annuncio; **estintore** (`confirm`, 60 s, esegue) |
| **Rilascio tossico** (CO senza fumo) | annuncio, ventole del modulo spente (il contaminante non deve diffondersi: ISS SpaceOps 2023 §3.3.2), **ricerca della sorgente** con la stessa tecnica (il modulo dove il CO continua a salire) e isolamento |
| **Apparecchiatura** | annuncio; sveglia il **CDRA-B** di riserva |
| **Guasto sensore** | propone la **sostituzione** del sensore con uno ridondante (`confirm` 600 s, poi scartato): da quel momento i cicli di controllo leggono quello |
| **Medica** | annuncio; il medico va dalla persona (risposta dell'equipaggio) |

**Un rilascio di CO senza fumo NON è un incendio.** Per anni il codice trattava un picco di CO come fuoco: tagliava la corrente a sette moduli e scaricava gli estintori per una perdita di gas. Oggi `combustion_co` apre un'emergenza `toxic` (una per gruppo connesso, nel modulo con più CO). Un fuoco vero mostra *prima* il fumo (18 s) mentre il CO è ancora 0,3 ppm, e parte il playbook dell'incendio.

**Cosa succede quando un'emergenza finisce** (`Responder._finish`): le richieste in sospeso si scartano; gli attuatori che erano stati forzati `on`/`off` tornano ad `auto`; la sostituzione di un sensore si annulla; per la corrente, il ripristino viene solo **proposto** (`confirm` 600 s, `on_timeout: execute`: un modulo lasciato al buio non tornerebbe mai).
**I portelli restano come sono**: riaprire un modulo sigillato è una decisione dell'equipaggio.

### 8.5 Le azioni disponibili

`actuator` (comanda un attuatore: `on`, `off`, `auto`, `set`), `ventilation` (ventole di un modulo), `hatch` (`close`/`open` un portello, `isolate:<modulo>` chiude tutti i portelli chiudibili del modulo, `search:<modulo>` avvia la ricerca), `power` (toglie/ridà la corrente a un modulo),
`extinguish` (scarica l'estintore), `sensor` (`substitute`), `announce` (messaggio all'equipaggio). Ogni azione passa dalla **guardia di sicurezza** (capitolo 6.8) e il suo esito è `executed`, `blocked`, `dropped` o `pending`. Gli obiettivi sconosciuti (un modulo o attuatore inesistente) si bloccano con un messaggio.

### 8.6 Perché la perdita si trova chiudendo i portelli (ricerca della perdita)

Il problema: attraverso i portelli aperti **tutti i moduli cadono quasi alla stessa velocità**, quindi nessuna lettura di pressione dice quale modulo ha il foro. Il modulo che il monitor ha nominato per primo è poco più di un'ipotesi. Ma c'è un modo fisico per scoprirlo: **tagliare**. L'idea (`core/leaksearch.py`, caratteristica di ARES 3):

1. I portelli della stazione formano un **albero**: chiuderne uno divide l'aria in due parti.
2. Si chiudono **subito tutti** i portelli tra i candidati che la guardia consente. Ogni parte ora ha la sua aria: **quella che perde cade alla piena velocità del suo foro** (non più diluita dal volume di tutta la stazione), le altre si fermano.
3. Si osserva la **pressione misurata** di ogni parte finché una si stacca dalla successiva di `Z = 4` errori standard (o per al massimo 150 s, minimo 15 s di attesa): la parte che scende di più tiene la perdita.
   (Soglie ricavate da una simulazione Monte Carlo della regola con la sonda della stazione: una parte che scende 0,2 kPa/min più delle altre non è mai stata scambiata con un'altra con ≥ 10 s di osservazione; una perdita critica da sola nella sua unità cade ≥ ~1 kPa/min e si distingue in 15-20 s.)
4. Se non si può chiudere tutto (la guardia protegge la strada verso il veicolo) si fa un **secondo giro** quando l'equipaggio si è radunato. Alla fine si **sigilla** l'unità e si **riaprono** i portelli chiusi altrove.
5. Mentre la ricerca va avanti, **essa è l'arbitro di DOVE sia l'evento** (`Monitor.follow_search`): c'è *una* sola emergenza che tiene il proprio id e si sposta al modulo che la ricerca trova; i moduli "puliti" che hanno solo condiviso la caduta non aprono nulla; i passi reversibili `{modulo}` del playbook si spostano di conseguenza.
6. **Anche i rilasci tossici** si trovano così: si guarda il CO misurato e la parte dove *continua a salire* tiene la sorgente (ISS: si isola il modulo che contiene la fuoriuscita).

Tempi: `MAX_SEARCH_S = 900` (una ricerca più lunga sigilla l'ipotesi migliore), `SETTLE_S = 180` (dopo la ricerca i moduli sani si riuniscono e le loro pressioni si livellano: quella caduta non è una nuova perdita).
I moduli uniti da un portello non chiudibile (le cabine su NOD2) sono *un'unica unità*: non c'è modo di distinguerli.

### 8.7 Le procedure: la checklist per le persone

Il playbook mette in sicurezza la macchina; la **procedura** (`core/procedures.py`, YAML `procedures:`) è la checklist per gli esseri umani. Parte da sola quando un'emergenza è **confermata**. Si sceglie per `(tipo, causa, gravità)`: **vince quella che nomina la causa** rispetto a quella generica.
Passi possibili:

| `kind` | Cosa significa | Chi lo chiude |
|---|---|---|
| `instruction` | testo per l'equipaggio ("Raggiungi `{subject}`; controlla coscienza...") | il pulsante "fatto" della UI (`ack_step`) o un NPC del ruolo dopo `duration_s` |
| `action` | un passo come quelli del playbook (automatico o proposta) | il sistema, quando l'azione è eseguita o scartata |
| `check` | verifica **automatica** sui valori *misurati* (es. SpO₂ ≥ 94 % entro 5 minuti) | il sistema |
| `question` | sì/no per l'equipaggio ("Vedete fumo?"), con ramificazione `on_pass`/`on_fail` | la UI (`answer: yes/no`) o un NPC (`auto_answer`) |
| `escalate` | la procedura finisce come `escalated`: evacuare o chiamare a terra spetta alle persone | |

Una `check` che non passa entro `within_s` fallisce e salta al ramo di fallimento (quasi sempre un `escalate`). Gli stati dei passi: `pending → active → done | failed`; i non raggiunti `skipped`. La procedura è `running → done | escalated | closed` (se l'emergenza finisce prima).
Resta nel tick 300 s dopo la fine con l'esito.

**Procedure presenti** per la stazione: 
* **mediche** (una per causa che i rilevatori sanno nominare): ipossia, avvelenamento da CO, calore/febbre alta, generica, "base personale" (`crew_baseline`), febbre, infezione respiratoria, disidratazione, fibrillazione atriale sospetta, tachicardia sopraventricolare sospetta, bradicardia, stress acuto, mal di spazio, sforzo anomalo; e tre per **cause congiunte** persona+ambiente (ipossia, CO, ipercapnia) ancora senza un rilevatore che le emetta;
* **sensore** (`sensor_check`), **anomalia** (`anomaly_check`), **tossico** (`toxic_response`).

Regole fisse del contenuto medico (`docs/procedure-mediche.md`, `piano.md` D3): si nominano **solo dotazioni del kit medico ISS** `[R12]`, **mai dosi** ("secondo checklist medica / chirurgo di volo"), mai una diagnosi (i testi dicono "sospetto", "valuta", "riferisci"), e l'esito si verifica su ciò che il simulatore *può* produrre
(portare qualcuno in aria sana, rimuovere la sorgente: **un trattamento non cambia la fisiologia simulata**). Il simulatore non ha un modello di terapia. Tutte le procedure sono **ricostruite da fonti pubbliche e mai riviste da un medico di volo**: nella UI c'è sempre un avviso fisso, non chiudibile:
*«Simulation checklist, NOT medical advice»*.

Qualche esempio di logica clinica (da `piano.md`, D3):

* **Ipossia (SpO₂ < 90 %)**: controlla il PIO₂ del modulo; se è basso sposta la persona nel modulo sano più vicino (`confirm`, esegue alla scadenza); ossigeno con il sistema VOS, bersaglio SpO₂ 94-98 % `[R13]`; verifica automatica: SpO₂ ≥ 94 % entro 5 minuti, altrimenti si va verso l'evacuazione/terra.
* **Avvelenamento da CO**: fuori dal modulo con CO; **ossigeno al 100 %** subito `[R14]` (emivita della COHb: ~4-5 ore in aria, 74 ± 25 min con O₂ al 100 %); verifica: COHb in **calo** su 15 minuti (il simulatore produce il primo effetto); COHb ≥ 15 % o stato ≥ 2 → critico.
* **Fibrillazione atriale sospetta**: stabile? cosciente? SpO₂ ≥ 90 %? Se instabile → critico (kit ALS/AED, terra); se stabile → riposo, ECG, chiamare il chirurgo di volo. Nei casi NASA quasi tutte parossistiche `[R16]`.
* **Colpo di calore vs febbre**: modulo caldo o esercizio recente → colpo di calore (stop esercizio, raffreddamento attivo, liquidi, *niente* antipiretici `[R15]`); altrimenti febbre (riposo, liquidi).

### 8.8 L'energia per modulo e il sensore sostitutivo

* **`power`**: toglie/ridà la corrente a un modulo (`tick.powered_off` lo elenca). Il "bus del modulo" = tutti gli attuatori di quel modulo + il calore dei rack (il foglio non ha la mappa rack/canale: STIMA nostra). Sulla ISS l'ultimo stadio sono gli RPCM `[R19]`. Il ripristino non è mai automatico.
  Vitali: **USL** (CDRA-A, PCA, CCAA, IMV) e **NOD3** (CDRA-B, OGA, TCS...). Il lifeboat e la tuta non si spengono mai.
* **`sensor substitute`**: da quel momento (`ctx.reading(a)` restituisce la lettura di `b`) i cicli di controllo (CDRA, OGA, CCAA) leggono il sensore ridondante invece di quello guasto. I candidati li genera `tools/build_station.py` dalla colonna "gruppo di ridondanza" del foglio 03, **escludendo** i sensori montati all'ingresso o all'uscita di un apparato,
  che misurano un'altra aria. Per esempio: `usl_ppCO2_a → usl_ppCO2_b`; **nessun sostituto** per `nod3_ppCO2_a` (il `_b` è sull'uscita del CDRA-B: la differenza è il *segnale di degrado*, non una ridondanza): lì si usa l'MCA.

---
## 9. Il machine learning

> Proprietà di questa parte: il team software. Codice: `plugins/monitor/ml/` (`features.py`, `anomaly.py`, `diagnoser.py`, `crew.py`, `crew_baseline.py`), addestramento in `tools/ml/`. Modelli: `models/station_v1/` e `models/station_v2/` (con le schede dei modelli accanto).
> Piano e decisioni: `piano.md`, `docs/modelli-equipaggio-fase2.md`. Fonti: `docs/reference/monitoring-ml-sources.md`.
> **Tutti i numeri sono tempi di simulazione su dati sintetici, mai prestazioni di volo.**

### 9.1 Perché le regole non bastano, e perché il ML non le sostituisce

Le regole sono **verificabili** e portano la sicurezza (un ispettore sa cosa fa "ppCO₂ > 3 mmHg per 1 ora"). Ma hanno due limiti: scattano solo su ciò che qualcuno ha pensato di scrivere, e giudicano un valore contro una **banda fissa**
(una FC di 126 bpm a 7 MET è un guasto per una banda e normale per un fisiologo).

Il machine learning copre due buchi:

* **"Qualcosa non va, anche se nessuno l'ha previsto"** → lo **stadio A** (non supervisionato) impara come sono i giorni *nominali* e segnala ciò che se ne discosta, anche un guasto mai catalogato.
* **"Che guasto è, dove, quanto sono sicuro, perché"** → lo **stadio B** (supervisionato) impara le *firme* dei guasti catalogati e le spiega a parole.

**Regola di sistema:** il ML sta **accanto** alle regole, mai al loro posto, e *una regola che nomina una causa vince*. I rilevatori ML sono elencati **per ultimi** nello YAML (capitolo 8.2: la causa è quella del primo rilevatore elencato).
Il modello è ispirato al sistema **IMS (Inductive Monitoring System)** della NASA Ames, certificato nel controllo missione ISS `[R4]`: distanza dal comportamento imparato su telemetria nominale archiviata.

### 9.2 Le caratteristiche (features): lo stesso codice online e offline

Un solo estrattore (`FeatureExtractor`, `features.py`) è usato **sia online** (dentro il rilevatore nella simulazione) **sia offline** (`tools/ml/make_dataset.py --features` scrive le stesse righe). Quindi **non c'è scarto fra addestramento e uso** (*training/serving skew*): i numeri sono letteralmente gli stessi.

**Cosa guarda:** i soli campioni **misurati** (mai la verità). Mette i campioni in **bin da 10 s** (media) in un buffer circolare di 6 ore; ogni 60 s calcola, per ogni sensore, sulle finestre **10 min / 1 h / 6 h**:

| Statistica | Significato | A cosa serve |
|---|---|---|
| `d10` | media degli ultimi 10 min − media dell'ultima ora | un cambiamento recente |
| `d1h` | media dell'ultima ora − media delle ultime 6 h | un cambiamento che si è assestato |
| `sd10` | rumore: deviazione standard "pooled" dei campioni grezzi negli ultimi 10 min | sensore bloccato o rumoroso |
| `n10` | campioni ricevuti negli ultimi 10 min | un sensore silenzioso, l'MCA che ruota |
| `sl1h`, `sl6h` | pendenza ai minimi quadrati dei bin su 1 h e 6 h, per ora | una deriva |

Più un **orologio**: seno e coseno del giorno e dell'orbita (periodo 92,8 min), perché il ciclo orbitale e i turni dell'equipaggio muovono molti segnali e **non sono guasti** (guida di Mario, §8).

**I livelli NON sono caratteristiche.** Ogni sensore ha un proprio errore fisso (`bias_sigma`) diverso per unità e per seme: un livello farebbe sembrare anomala ogni unità in una corsa mai vista. Un guasto cambia come il segnale **si muove** (e come i sensori ridondanti si muovono insieme).
**Eccezione consapevole:** per i *wearable* i livelli sono caratteristiche lecite (capitolo 9.5), perché il wearable è verità più rumore bianco, senza errore fisso.

Il rilevatore è **pronto dopo 3 ore simulate** di storia (metà della finestra più lunga). Per questo `ares3 serve` ha il `--warmup-h` (capitolo 10.3).

### 9.3 Stadio A: "c'è qualcosa di anomalo?" (PCA per sottosistema)

**Un modello per sottosistema**, così la spiegazione è "il sottosistema CO₂" e un guasto in un gruppo non diluisce gli altri. Cinque gruppi (`tools/ml/groups.yaml`; un sensore appartiene a un gruppo per metrica o per id):

| Gruppo | Cosa contiene | Sensori | Caratteristiche | Varianza spiegata (15 componenti) |
|---|---|---|---|---|
| `atmosphere_pressure` | pressione di tutti i moduli, valvola e serbatoio N₂ della PCA | 15 | 94 | 88 % |
| `atmosphere_co2` | ppCO₂ (sonde e MCA), telemetria dei due CDRA | 28 | 172 | 70 % |
| `atmosphere_o2` | ppO₂, telemetria OGA (tensione, corrente, flusso, H₂) | 17 | 106 | 81 % |
| `thermal_humidity` | T, RH, ppH₂O, circuito TCS, condensa e uscita dei CCAA | 35 | 214 | 78 % |
| `ventilation` | ventole IMV e CCAA: velocità e corrente | 5 | 34 | 76 % |

(I portelli sono lasciati fuori dai gruppi: li muove la risposta stessa, non sono segnale.)

**Come funziona (PCA con due punteggi classici).**
1. Le caratteristiche si **standardizzano** (z-score con media e scala dei giorni nominali), troncate a ±10 σ: una caratteristica che non si è mai mossa nei giorni di addestramento (una posizione di portello) ha scala minuscola e un cambio darebbe punteggi di milioni che non dicono di più di "10 σ".
2. Si proietta sulle **componenti principali** (al massimo 15), quelle lungo le quali i dati nominali variano di più.
3. Due punteggi:
   * **T² di Hotelling**: il punto è **lontano lungo le direzioni usuali** (somma dei quadrati delle componenti divisi per la loro varianza);
   * **SPE / Q**: il punto **rompe le correlazioni usuali** (la parte che la PCA non riesce a ricostruire): due sensori ridondanti che hanno smesso di concordare, per esempio.
4. Ciascuno si **divide per il proprio limite**, imparato su giorni nominali separati: `limite = margine × il massimo visto` con **margine 2,0** (il piano diceva 1,25: su 10 giorni nominali mai visti dava 5 falsi allarmi; 2,0 con al massimo 15 componenti ne dà zero). Quindi **un punteggio ≥ 1 è un'anomalia**.

**Spiegazione.** Il contributo di ogni caratteristica al punteggio (parte T² più residuo², ciascuna sul proprio limite) dice **dove**: le tre maggiori diventano frasi per l'equipaggio ("usl_ppCO2_a: pendenza su 6 h (+4,1 σ)") e il sensore con più contributo dà il modulo (o "stazione" se è una telemetria di attuatore).

**Come entra nel monitor.** Ogni 60 s il rilevatore calcola il punteggio; sopra 1 emette `Signal(emergency="anomaly")` (classe *caution*, **nessun playbook** → stato ALERT, mai REACTION) e il classificatore lo conferma dopo 900 s (`confirm_s`): i guasti veloci sono delle regole, questo è per ciò che si muove piano.
**Cosa lo fa tacere.** Dopo un cambio fatto dal sistema stesso (una riparazione, un comando a un attuatore) i sottosistemi **già anomali in quell'istante** sono "tenuti" per 6 ore (`AnomalyDetector.forget`, `hold_s`): le loro finestre contengono lo scalino della contromisura, e prima che questo uscisse dalla finestra di 6 h l'anomalia
rimaneva aperta per 7 ore dopo una riparazione del CDRA. Il costo: un guasto *nuovo* di quel sottosistema nelle 6 ore successive è lasciato alle regole e allo stadio B. Un sottosistema quieto al momento del cambio continua a giudicare.

**Addestramento** (`tools/ml/train_anomaly.py`): solo righe **nominali**; split **per corsa** (seme), mai per riga, perché righe vicine sono quasi identiche: semi 1-3 addestrano, il 4 fissa i limiti, 6-15 (10 giorni nominali) misurano i falsi allarmi.
**Risultato misurato** (scheda `model_card_anomaly.json`): **0 falsi allarmi in 10 giorni nominali di test, per tutti e cinque i gruppi**. (La scheda misura con una conferma di 600 s; il monitor dal vivo usa 900.)

### 9.4 Stadio B: "quale guasto, dove, perché" (classificatori per famiglia)

**Quattro famiglie, un classificatore ciascuna**: `physical` (fisici), `actuator`, `sensor`, `medical`. Ognuna ha la propria classe `nominal`. Perché separate: **due guasti di famiglie diverse nello stesso momento si riconoscono entrambi** (un sensore che deriva su un depuratore che degrada); due della *stessa* famiglia danno solo il più forte.
Il modello è un **gradient boosting** (`HistGradientBoosting`). In totale **35 classi**: 4 fisiche, 13 di attuatore, 9 di sensore, 9 mediche (tabella all'appendice 15.1).

**Cosa gli si dà in ingresso:** lo stesso vettore di caratteristiche dello stadio A (solo misure). **Cosa restituisce:** per ciascuna famiglia la classe non-nominale più probabile e la sua probabilità. **Tace** se la probabilità è sotto una soglia: 0,6 di default, **0,9 nel monitor dal vivo** (`min_proba`), e soglie proprie per le classi mediche (0,3-0,5, tarate sulla validazione per ≤ 0,05 falsi allarmi/giorno/classe). Una classe con troppo pochi esempi di addestramento (< 300 righe) è "addestrata ma non attiva": il rilevatore la ignora.

**Spiegazione integrata nella decisione.** Per ogni classe il modello tiene la sua **firma** (il vettore medio standardizzato delle sue righe). Le caratteristiche che sono *sia* lontane dal nominale *ora* *sia* parte della firma sono l'**evidenza**, scritta a parole ("pendenza su 6 h"), e il sensore della più forte indica il modulo
(o l'astronauta, o il sensore) del guasto. Questa spiegazione arriva nell'`Emergency.evidence`.

**Cosa apre.** La tabella `diagnosis:` del monitor (generata da `tools/ml/classes.yaml`, l'**unico punto di mappatura** etichetta → emergenza) dice per ogni classe: tipo di emergenza, gravità, classe di allerta, `confirm_s`, frase per l'equipaggio. Per esempio `arresto_cdra` → `equipment`/warning/classe *warning*/900 s; `perdita_prk` → `depressurization`/warning/1800 s;
`atrial_fibrillation_suspected` → `medical`/critical/classe *emergency*/120 s. Una classe diagnosticata ha il **proprio timing** di conferma (piano D7: sensore 900 s, attuatore e perdite lente 1800 s, medico 300 s).

**Come si ricava l'etichetta "visibile"** (il punto delicato): una riga di una corsa con guasto è positiva per quel guasto **solo dal momento in cui una caratteristica si discosta dalla corsa gemella** (stesso seme, senza guasto: identica finché il guasto non agisce) di più di `k = 3` deviazioni standard nominali. Tra l'inizio e quel momento la riga si **scarta** (insegnerebbe rumore);
prima dell'inizio è nominale. Per la **disidratazione** non si supera mai 3 σ rispetto al gemello (picco 1,4-2,7 σ): si usa un *ripiego dichiarato* (inizio + rampa + 1 h). Le combinazioni di due guasti non si usano mai per addestrare, solo per valutare.

**Allarmi.** Il primo modello (`station_v1`) ha dato **17 falsi allarmi in ~10 giorni nominali di test con soglia 0,6**; nel monitor dal vivo la soglia è 0,9 (e gli allarmi mediche sono ulteriormente filtrati dalla baseline dell'equipaggio, capitolo 9.6). *Non ho trovato nella scheda il numero di falsi allarmi misurato con 0,9 sulle corse intere: `tools/ml/check_monitor.py` lo produce e conviene rieseguirlo prima di citarlo.*

### 9.5 L'equipaggio: la baseline personale ("stadio A dell'equipaggio")

**Il problema.** Un rilevatore a banda non distingue "126 bpm perché fa 7 MET sul tapis roulant" da "126 bpm a riposo". Serve confrontare ogni parametro vitale con **ciò che il corpo di *quella persona* dovrebbe fare *in quel contesto***.

**L'idea** (`crew_baseline.py`, addestrato in `tools/ml/train_crew.py`): per ogni (persona, grandezza) un **regressore** prevede il valore atteso dal **solo contesto** (mai dalla misura stessa):

* il MET e l'attività del programma (`met10`: MET medio 10 min; `met_max30`: massimo 30 min; classe di attività one-hot), i minuti dall'ultimo esercizio e dall'inizio del sonno, l'orologio;
* più una **memoria del programma**: medie esponenziali del MET con costanti di 30, 120 e 360 minuti, perché il cuore resta sopra il riposo per ore dopo l'esercizio (e `min_since_ex` si ferma a 2 h).

Le grandezze: le **medie a 10 min** dei sei vitali (FC, FR, SpO₂, temperatura centrale, temperatura cutanea, HRV) più il **rumore della FC** (`hr|sd10`: l'irregolarità della fibrillazione si vede lì). Il regressore è un `HistGradientBoostingRegressor` (errore assoluto, profondità 3, 200 iterazioni). Si confronta con una **tabella di riserva**
(mediana per classe di attività e fascia di MET): il regressore è tenuto perché ha meno falsi allarmi (a parità, la tabella).

**Dal residuo allo stato di allerta.**

* `z = residuo / σ`, con σ **robusto** (1,4826 × MAD dei residui di validazione) per persona, grandezza e classe di attività; un secondo piccolo regressore lo alza dove il contesto dice che il corpo è *in transizione* (primi minuti di un cambio di attività).
* Ogni grandezza ha una **direzione clinica**: SpO₂ conta solo verso il basso, temperatura centrale e irregolarità della FC solo verso l'alto, le altre in entrambe le direzioni.
* Due statistiche per persona: **D²** (distanza di Mahalanobis robusta del vettore z direzionale, con la matrice di precisione di quella persona) e **max z** (il z direzionale più grande).
* `stat = max(D² / L_D, max_q z_q / L_z[q])`. **I limiti** sono **margine 2,0 × il livello più alto *sostenuto* per il tempo di conferma** sui giorni di validazione (11 minuti per il lento, 3 campioni per il veloce): una transizione di pochi minuti è ciò che il debounce lascia passare e non deve fissare il limite.
* Due rilevatori: **lento** (`ml_crew_slow`: `stat` smussato con media esponenziale a 5 min, segnala ≥ 1, conferma 600 s) e **veloce** (`ml_crew_fast`: solo FC non smussata, a 1,5× il suo limite, conferma 120 s: un'aritmia acuta).

**Non nomina nessuna causa** (`crew_baseline`): dice *chi* e che è fuori dalla *propria* normalità, non cosa ha. Per la causa serve lo stadio B medico.

### 9.6 Come stadio A, stadio B e regole lavorano insieme

L'ordine nel monitor (YAML) conta. In sintesi, per i casi **medici**:

1. le **regole su wearable** (SpCO, SpO₂, temperatura, NEWS2) dicono una causa e hanno la precedenza;
2. lo **stadio B** (medical) dice la *classe* (febbre, fibrillazione, stress...) con probabilità e spiegazione, **ma parla solo mentre la baseline dell'equipaggio sta segnalando qualcuno**, e il soggetto che nomina è quello segnalato dalla baseline (`gate_board: crew`): **la baseline sa *chi*, la diagnosi sa *cosa***;
3. se la baseline segnala senza diagnosi, l'emergenza si apre con causa `crew_baseline`, classe *caution* e procedura generica (stato ALERT).

Perché il gating: senza di esso il soggetto indicato dalla spiegazione della classe era giusto solo nel **53 %** dei casi (la firma è la media sulle persone e la caratteristica più vicina non è sempre quella del paziente). Con il gating la persona giusta è quasi sempre quella.

Per la **stazione**: le regole portano la sicurezza; lo stadio A apre un'`anomaly` (caution) per cose non catalogate; lo stadio B nomina la causa. Il **fuoco visto solo dalla diagnosi** apre una *caution*, non il playbook di incendio (che parte solo dal fumo, una prova fisica). Il **CDRA diagnosticato subito dopo che il sistema ha toccato l'attuatore è trattenuto** (6 h).

### 9.7 I dati e l'addestramento: la catena

```
 scenari (stazione + guasto + seme)
        │  tools/ml/make_dataset.py     (un processo per corsa, parallelo; --features scrive le caratteristiche)
        ▼
 features.parquet  (+ crew.parquet per l'equipaggio; + meta.json)
        │
        ├── tools/ml/train_anomaly.py    → models/station_v1/detector_<gruppo>.joblib   (stadio A)
        ├── tools/ml/train_diagnoser.py  → models/station_v1/diagnoser.joblib            (stadio B)
        ├── tools/ml/train_crew.py       → models/station_v2/crew_baseline.joblib        (baseline equipaggio)
        └── train_diagnoser.py --families medical → models/station_v2/diagnoser.joblib  (famiglia medica nuova)
        │
        ▼
 tools/ml/check_monitor.py : il monitor VERO su corse intere → falsi allarmi e ritardi
```

* **Generatore.** Ogni corsa = un file scenario + un seme + giorni + (opzionale) parametri di guasto estratti dagli **intervalli del foglio 06** (`--randomize`), guasti medici (`--medical`, ampiezza ±30 %) e combinazioni di due guasti (`--combos`). Per l'equipaggio c'è un **piano** (`tools/ml/crew_plan.yaml`, `--plan --wave N`): la stessa lista di lavori su ogni macchina,
  con **jitter** del programma (si spostano i confini dei blocchi di ±N minuti e si scalano i MET) per non addestrare sul solo programma esatto. Ogni lavoro scrive anche `crew.parquet`.
* **Split per corsa, mai per riga.** I semi di addestramento, validazione e **test sono disgiunti**. Il **test dell'equipaggio è stato aperto una volta sola** (15/11/2026 alle 18:38) con i modelli congelati: nessuna scelta (margini, soglie) è stata fatta sul test.
* **Metriche per eventi** (`tools/ml/metrics.py`, come ESA-ADB, Kotowski 2024 `[R6]`): conta l'**evento** (un tratto con guasto, un tratto di allarme), non la riga. Un allarme è *vero* se si sovrappone a un evento reale (con una tolleranza). *Recall* = eventi con almeno un allarme vero / eventi;
  *F0,5* pesa la precisione doppia (un falso allarme costa l'attenzione dell'equipaggio); **ritardo** = conferma del primo allarme vero − inizio dell'evento (o − "visibile da", se c'è il gemello).
* **Controlli di identità del gemello.** Prima di usare un gemello si confrontano le due corse riga per riga prima dell'inizio del guasto: qualunque differenza ferma l'addestramento (il determinismo non reggerebbe). Sulla stessa piattaforma: 114 coppie, 0 differenze; tra piattaforme diverse le differenze sono ≤ 1·10⁻⁷ relative (arrotondamenti).
* **Le schede dei modelli** (JSON accanto a ogni modello): semi, righe, metriche, versioni di librerie, date. **Modelli in `joblib`: eseguono codice al caricamento, si caricano solo quelli prodotti da noi.**

### 9.8 Risultati misurati (e come leggerli)

**Baseline dell'equipaggio** (`docs/modelli-equipaggio-fase2.md`, test mai usato per tarare):

| | Risultato |
|---|---|
| Recall degli eventi (stadio A), 72 eventi di 9 tipi (8 per tipo) | **72/72 = 1,00** (intervallo di Wilson 0,95-1,00) |
| Ritardo mediano dalla comparsa visibile | FA 4 min; SVT 3; bradicardia 12,5; febbre 17,5; infezione respiratoria 14; sforzo anomalo 18; mal di spazio 16,5; stress 20,5; disidratazione 68,5 |
| Falsi allarmi su 45 giorni nominali | **6 = 0,133/giorno** (limite superiore al 95 % 0,263) |
| Segnali durante esercizio nominale | 3 |

*Come leggerlo:* i 6 falsi allarmi sono **due situazioni ripetute per tre giorni** (il jitter è fisso per corsa), non sei eventi indipendenti; il limite di Poisson assume eventi indipendenti e quindi *sottostima*. Probabile causa: nel test ci sono combinazioni di jitter fuori dall'intervallo di addestramento (MET più alto, sonno più profondo) e gli alberi non
estrapolano. Non è stato corretto nulla.

**Stadio B medico** (test): la classe giusta *e* la persona giusta in **32/72 = 0,44**; la sola persona giusta 38/72 = 0,53; la classe giusta (senza chiedere la persona) in 56/72 = 0,78 (*stadio B da solo*). Le confusioni tipiche: stress/febbre, mal di spazio, bradicardia, FA/infezione respiratoria si scambiano tra loro. **La rilevazione A+B (72/72) è tutta merito dello stadio A.**
Falsi allarmi di B: 10 in 43 giorni (8 senza persona: il rilevatore dal vivo li scarta), 0,046/giorno nella lettura a posteriori.

**A+B con gating** (misurato **solo sulla validazione**: il test era già speso): classe giusta *e* persona giusta **56/72 = 0,78** [0,67-0,86], persona giusta con qualunque classe 63/72, **0 falsi allarmi in 50 giorni nominali di validazione**. **Non certificato sul test.**
Controlli sul monitor completo: giornata nominale **0 emergenze**, 4,8 ms/tick; fibrillazione atriale sul comandante: 1 emergenza, persona giusta, classe *emergency*, aperta a +2 min e confermata a +4 min dall'inizio.

**Stadio A della stazione:** vedi 9.3 (0 falsi allarmi in 10 giorni nominali di test per tutti i gruppi).

### 9.9 L'autoencoder dell'ECG: stato reale

Il README descrive un **autoencoder ECG** (rete densa simmetrica addestrata su battiti sani da 140 campioni, errore di ricostruzione come punteggio, filtro del contesto che ignora la tachicardia dell'esercizio). Nel repository esiste **solo come notebook di Luca**
(`notebooks/luca/ECG IMPROVEMENT*.ipynb`, TensorFlow/Keras) e come idea nel `piano.md` (§4, un piccolo MLP di scikit-learn sui vitali): **non è collegato al motore né al monitor** e nessun modello ECG è in `models/`. L'ECG che si vede nella dashboard è sintetico e solo visivo (capitolo 4.5).
**Da allineare tra README e codice**, prima della presentazione: o si porta il modello nel monitor, o il README lo dichiara come "prototipo nei notebook".

### 9.10 Limiti del ML da non dimenticare

* I modelli imparano **questo simulatore**: i suoi guasti, il suo rumore, le sue forme d'onda. Con telemetria reale vanno riaddestrati e validati da qualcuno di indipendente.
* **I guasti lenti sono compressi 30×**: un'ora di deriva simulata vale ~30 ore reali.
* Il rumore di molti strumenti e dei wearable è una **STIMA**.
* Gli alberi **non estrapolano**: programmi molto fuori dall'intervallo di addestramento (più sforzo, sonno più profondo) possono dare falsi allarmi.
* Le prime **6 ore** di una corsa (o `serve --warmup-h` sotto le 6) non bastano alle caratteristiche a 6 h: la famiglia medica, addestrata su episodi con ≥ 6 h di storia, perde ciò che nominerebbe dopo.
* Con `--vital-variability ≥ 0,5` la baseline dell'equipaggio segnala tutti (capitolo 4.3(h)).

---
## 10. Dal simulatore alla dashboard

> Proprietà di questa parte: backend `serve` del team software; dashboard `dashboard/` dell'altro sviluppatore. Il **contratto** tra le due è `src/ares3/sdk/types.py` (fonte di verità, Python) specchiato **a mano** in `dashboard/src/telemetry/types.ts`.
> Dettaglio del contratto per la UI: `docs/monitor-ui.md`.

### 10.1 Cosa riceve la dashboard: il `SimulationTick`

Ogni tick contiene **tutto già calcolato**: la dashboard non ha nessuna logica di soglia. I campi principali:

| Campo | Contenuto |
|---|---|
| `tick`, `t_sim_s`, `day`, `time_of_day_h` | tempo di simulazione e ora a bordo |
| `modules` | per ogni modulo: T, P, pressioni parziali (O₂, CO₂, N₂, H₂O), calore, **CO ppm, fumo mg/m³**, ventole, occupanti (verità) |
| `npcs` | per ogni astronauta: modulo, attività, MET, VO₂/VCO₂, calore, sesso/età/massa, **parametri vitali veri**, `role` e `response_phase` in emergenza |
| `hatches`, `station`, `actuators` | stato dei portelli, sole/β/batteria (`StationState`), telemetria degli attuatori |
| `active_faults`, `alarms` | guasti attivi, allarmi di legge sullo stato vero |
| `emergencies` | le emergenze del monitor con `alert_class`, `cause`, `evidence`, `subject`, `tres_s` |
| `pending_actions` | richieste in attesa di conferma (con scadenza e `on_timeout`) |
| `monitor_events` | il giornale: apertura/conferma/chiusura, azioni, risposta dell'equipaggio, ricerca perdita, procedure |
| `monitor_mode` | `passive` / `alert` / `reaction` |
| `procedures` | le checklist in corso (stato di ogni passo) |
| `ml` | il punteggio di ogni rilevatore ML sopra il proprio pavimento (≥ 1 è anomalia): utile per un indicatore per sottosistema |
| `powered_off` | moduli senza corrente |
| `wearables` (nel messaggio) | l'ultima **misura** di ogni persona e grandezza |

**Misura contro verità nella UI.** I grafici dei parametri vitali mostrano le letture degli **indossabili** (misurate, con rumore ed eventuali guasti), come le vede il monitor, non il modello fisiologico. Moduli e ologramma usano lo stato fisico/vitale vero del tick.
Quindi un avviso "fuori range" su un astronauta che fa esercizio **non** viene dal backend: il monitor lo giudica con il punteggio `EarlyWarningScore`, che non valuta FC e FR durante e 30 minuti dopo lo sforzo. La UI deve basarsi su `tick.emergencies` e `tick.monitor_mode`.

### 10.2 Il server: `ares3 serve`

`src/ares3/serve/session.py` + `server.py`. È **un loop asyncio unico** (così il motore non è mai toccato da due posti): la `Session` tiene il motore, passo dopo passo, **a passo con l'orologio** (`speed` secondi simulati per secondo reale) e trasmette ai client a un massimo di `max_fps` (10) fotogrammi al secondo.
È indipendente dal trasporto (`Session.handle(messaggio)` restituisce la risposta, `Session.run` produce i frame), quindi il protocollo si testa senza socket; `server.py` sposta solo il testo su WebSocket.

**Messaggi server → client** (JSON):

| Messaggio | Quando |
|---|---|
| `hello` | alla connessione: scenario, `dt_s`, `speed`, `paused`, `role` (operatore/spettatore), `state` (`warming`/`live`), e il **catalogo delle procedure** (statico) |
| `warming` | durante il riscaldamento (circa 4 volte al secondo): `progress` 0..1, `sim_s`, `total_s` |
| `history` | una volta a un client nuovo: ultime **6 ore** simulate, un campione per minuto (moduli e verità) + i **vitali** a un campione ogni 10 s (2160 punti) delle letture dei wearable; i grafici partono pieni |
| `ready` | fine del riscaldamento (poi i tick) |
| `tick` | il tick, con i wearable e lo stato di pausa/velocità; `monitor_events` raccoglie gli eventi di tutti i tick dall'ultimo frame, **nessuno si perde** anche se i frame sono diradati |
| `result` | risposta a un comando (`ok`, `error`, `data`) |

**Comandi client → server** (`{"type":"command","id":..,"cmd":..,"args":{..}}`):

| Comando | Effetto |
|---|---|
| `inject_event {fault}` | inietta un guasto ora (stessi effetti ed etichette di uno scritto nello scenario) |
| `stop_event {fault_id}` | termina un guasto |
| `approve_action` / `reject_action {action_id, by?}` | approva o rifiuta una richiesta (chiunque) |
| `ack_step {procedure_id, step_id, by?, answer?}` | chiude il passo attivo di una procedura (`answer` yes/no per una domanda) |
| `declare_emergency {kind, module_id, by?}` | allarme manuale |
| `pause`, `resume`, `set_speed {speed}`, `reset` | ritmo della simulazione |

`sdk/control.py::ControlAPI` è l'**unica superficie in ingresso** per la UI (`Engine.inject`, `stop_event`, `approve_action`, `reject_action`, `ack_step`, `declare_emergency`). Un passo di procedura su cui si agisce senza che sia attivo risponde `ok: false`.

**Robustezza** (pensata per un server pubblico): una corsa che si rompe viene **riavviata da zero** (`resets_after_crash`); un guasto iniettato da un client è validato (numeri finiti e limitati, testo solo dove un parametro è testo, al più 200 guasti: `MAX_FAULTS`); i messaggi dei client sono limitati a 64 KB; `/health` (HTTP semplice) risponde 200 se la simulazione è viva, 503 se sta
riscaldando o è bloccata; quando un client si connette e la simulazione non gira, viene riavviata sul posto.

### 10.3 Il riscaldamento (`--warmup-h`) e la sua cache

I rilevatori ML hanno bisogno di **3 ore simulate** di storia prima di giudicare (capitolo 9.2) e i grafici non devono partire vuoti. `ares3 serve ... --warmup-h 6` fa avanzare la simulazione di 6 ore simulate (circa 2 minuti sul server) **prima** di andare in diretta: le classi mediche della diagnosi sono state addestrate con almeno 6 ore di storia. La porta è aperta **subito**: nel frattempo il server è in stato `warming`,
i client ricevono i frame `warming` con l'avanzamento, **non** arrivano né tick né `history`, e ogni comando è rifiutato (`ok: false`, "warming up"). Alla fine: `history` a tutti, poi `ready`, poi i tick.

La dashboard mostra una schermata di caricamento (`WarmupScreen`) con percentuale e stima del tempo, che si dissolve con `ready`; l'app sotto è `inert` nel frattempo.

**Cache** (`--warmup-cache DIR`, `serve/cache.py`): il riscaldamento è deterministico (un solo seme), quindi lo stato dopo N ore è sempre lo stesso. Lo si salva con `pickle` e un riavvio lo carica invece di ripetere la simulazione. Il nome del file contiene una **chiave** (hash dello scenario risolto, della durata del riscaldamento, dei sorgenti del pacchetto e dei file dei modelli):
qualunque cambio di codice, scenario o modello cambia nome e quindi non si carica mai uno stato vecchio. Una cache illeggibile non è mai fatale (si riscalda normalmente). **Sicurezza**: `pickle` esegue codice al caricamento, la cartella dev'essere scrivibile solo da noi.

### 10.4 Ruoli e sicurezza

* **Operatore** (connesso con `?token=<ARES3_TOKEN>`): può inviare i comandi. **Spettatore** (visitatore): riceve tutto, i suoi comandi sono rifiutati (`read-only connection`).
* Per i **giudici** senza login: gli spettatori possono comunque `approve_action`, `reject_action`, `ack_step` (partecipare alla risposta) e `inject_event`/`stop_event` (il menu degli scenari) e `reset`, non velocità, pausa o `declare_emergency`.
* **Origine**: dal browser il socket si apre solo dalla pagina `https://ares.daado.dev` (`--allow-origin`).
* **Limiti**: velocità massima 60× (`--max-speed`), al più 8 connessioni (`ARES3_MAX_CLIENTS`) e 3 per indirizzo (`ARES3_MAX_PER_IP`, letto da `CF-Connecting-IP`).
* Il **token** nel browser sta nel **frammento** dell'indirizzo (`https://ares.daado.dev/#token=...`): un frammento non arriva mai al server né ai log (`createBackend.ts` lo legge e lo aggiunge a `wss://...?token=`).
* Container non-root, filesystem in sola lettura, nessuna capability, 1 GB di RAM e 1,5 CPU; rete Docker `internal` senza rotta verso LAN o Internet; nessuna porta pubblicata (solo il tunnel Cloudflare, che esce dal backend).

### 10.5 La dashboard (React)

**Cos'è.** Un'app autonoma Vite + React 19 + TypeScript + Tailwind 4 (componenti Radix/shadcn), in `dashboard/`. `VitalsSource`/`VitalsAdapter` sono interfacce; `WebSocketBackend` è l'implementazione che parla con `ares3 serve`.
`createBackend.ts` costruisce **una sola istanza** che è insieme sorgente di tick e client di comandi; l'indirizzo viene da `VITE_ARES_WS_URL` o `ws://<host della pagina>:8765`.

**Connessione resiliente** (`websocket.ts`): riconnessione con **backoff esponenziale con jitter** (un tunnel riavviato non viene colpito da tutti insieme), un *watchdog* che dichiara morto un socket "aperto ma silenzioso" (un tunnel che muore in silenzio) dopo 8 s senza frame mentre la simulazione corre, e risveglio immediato quando la scheda torna visibile o la rete ritorna.

**Lo stato** (`store.ts`): una piccola store esterna con i dati dell'ultimo tick, la storia dei grafici (moduli: un punto per minuto simulato, 6 h; equipaggio: un punto ogni 10 s simulati, 2160 punti), il giornale degli eventi (al più 200, senza doppioni), lo stato del riscaldamento, il ruolo, e l'offset che converte il tempo simulato in **ora di bordo** (per l'asse dei grafici).
Se il tempo torna indietro (un `reset`) la storia si azzera. Durante il trascinamento di un pannello la UI si "congela" e si aggiorna al rilascio.

**Le schermate** (due pagine scorribili, più finestre di dettaglio):

* **Pagina Stato** (`StatusPage`): *banner d'allerta* (`AlertBanner`: stato del sistema e azioni in attesa di un sì: per esempio la corrente di un modulo da togliere), *pannello ambiente* (`EnvironmentPanel`: il modulo scelto, per default quello in emergenza o il più occupato, con T, RH, PIO₂, ppCO₂, P, CO e sotto ogni valore il suo
  intervallo nominale da `limits.ts`, specchio dei limiti NASA-STD-3001), *grafico dei vitali* (`VitalsChart`, con le etichette del tempo allineate all'orologio di bordo), *lista delle allerte* (`AlertList`) e *attività dell'equipaggio* (`CrewActivity`: cosa fa e dove; in emergenza, fase di risposta e ruolo).
  Quando tutto l'equipaggio è a bordo del lifeboat compare la **schermata di evacuazione** (`EvacuationScreen`): lo scenario è finito.
* **Pagina Equipaggio** (`CrewPage`): i quattro astronauti affiancati (`CrewColumn`); un tocco apre il **dettaglio** (`CrewDetailDialog`): la scheda completa del wearable (vitali, temperature, sforzo con linee di tendenza), la striscia **ECG** (25 mm/s; sintetica, capitolo 4.5), l'**ologramma del corpo**,
  e la **risposta** all'emergenza (`ResponsePanel`: richieste in attesa, procedura, che cosa è stato fatto).
* **Ologramma del corpo** (`BodyHologram`): organi colorati da una **gravità 0-1** (0 blu normale, 0,5 arancio al limite, 1 rosso critico). Mappatura: cuore ← FC, polmoni ← FR, cervello ← SpO₂; fegato, reni, stomaco restano a 0 (*non si inventa nulla*). Mappatura STIMA da confermare con Luca. I dati anatomici (`anatomy.json`) derivano da *gganatogram* (GPL-2): la licenza va tenuta (`dashboard/LICENSE`, `THIRD_PARTY_NOTICES.md`).
* **Procedure** (`ProcedureView`): la checklist viva con i pulsanti "fatto"/sì-no, il conto alla rovescia dei `check`, il riquadro rosso di escalation e l'**avviso fisso non chiudibile** dei protocolli medici. `ProtocolsDialog` propone la procedura giusta **per un'emergenza ancora solo sospetta**, usando il catalogo statico del `hello` e `domain/procedures.ts`,
  che replica `ProcedureRunner._choose` (la scelta per tipo, poi causa, poi gravità). Appena confermata subentra la procedura viva del backend.
* **Richieste** (`PendingActionCard`, `PendingPopover`): le azioni `confirm` con scadenza; un clic le approva o le rifiuta.
* **Mappa dei moduli** (`ModulesDialog`) con stato, valori chiave e chi c'è dentro; **giornale degli eventi** (`EventLogSheet`).
* **Pulsante "Contatta la Terra"** (`ContactEarthButton`): un *mayday* automatico per incidente; il collegamento non è simulato.
* **Pannello di debug** (`DebugPanel`): scegli la velocità (1×, 10×, 30×, 60×: oltre il motore non regge), metti in pausa, dichiara un allarme manuale (fuoco, perdita d'aria, aria tossica, apparecchiatura, medico), **inietta scenari** predefiniti (`injectPresets.ts`: guasti della stazione ed eventi medici dell'equipaggio) e li ferma.
  Lifeboat ed EVA non sono posti dove le cose si rompono da sole.
* **Traduzione in parole** (`domain/*Text.ts`): `causeText.ts` è **generato da `tools/ml/classes.yaml`** (la frase di ogni etichetta), `anomalyText.ts` dà nomi comprensibili ai sensori e ai sottosistemi ("imv_usl_fwd..." diventa un nome leggibile), `emergencyText.ts` i testi delle emergenze.
* **Stato dei colori** (`domain/status.ts`): ok/warn/crit con soglie **STIMA da confermare con Luca**; `moduleStatus.ts` prende il peggio tra limiti nominali, allarmi di legge ed emergenze aperte.

### 10.6 Dal tick al colore: un esempio

L'emergenza `medical` del comandante, causa `atrial_fibrillation_suspected`, gravità *critical*: → `alert_class: emergency` (dalla tabella dello YAML) → la UI la dipinge **rossa** → `monitor_mode: reaction` → il banner è rosso → il medico (NPC) corre dal comandante → compare la checklist `med_afib` con i
passi ("Stabilità: cosciente? SpO₂ ≥ 90 %?") → ognuno può spuntarli o la UI li chiude → se un `check` fallisce la procedura diventa `escalated` e la UI mostra il riquadro rosso "chiama il chirurgo di volo" con i passi già fatti, per riferirli a terra. **Evacuare o chiamare a terra lo decidono le persone, mai il sistema.**

---

## 11. I dati: export, dataset, addestramento

### 11.1 Cosa esporta `ares3 run`

```
output/<corsa>/
  manifest.json            scenario, seme, dt, schema, colonne
  scenario.json            lo scenario completamente risolto (riproducibilità)
  long/part-000000.parquet una riga per (timestamp, sensore): il dataset con la verità
  wide/part-000000.parquet una riga per timestamp, una colonna per sensore
```

Un **file di parte ogni `chunk_hours` simulate** (1 ora di default): giorni di simulazione non si accumulano in memoria e una corsa interrotta tiene tutto ciò che ha già scritto. `--forever` corre senza fine (Ctrl+C ferma e conserva).

Le colonne del formato lungo: `tick`, `timestamp`, `sensor_id`, `entity_id`, `metric`, **`value`** (misurato), **`value_true`** (verità), `is_anomaly`, `anomaly_type`, `anomaly_ids`. Un sensore con `rate_hz` < 1 produce righe solo quando "dovuto".
Si legge con `pandas.read_parquet("output/run1/long")`; per il CSV: `export: {format: csv}` nello scenario.

### 11.2 Il dataset per il ML

`tools/ml/make_dataset.py` lancia **una corsa per processo** (mai si spezza una corsa) e scrive, a scelta, i dati grezzi o direttamente le **righe di caratteristiche** (`--features`) con i guasti attivi. Le opzioni: `--nominal` (giorni sani), `--randomize` (parametri dei guasti dagli intervalli del foglio 06), `--medical` (eventi dell'equipaggio), `--combos` (due guasti insieme),
`--seeds`, `--days`, `--only`, `--resume` (salta ciò che è già scritto), `--shard K/N` (più macchine), `--pick REGEX` (solo certi lavori), `--plan FILE --wave N --list` (il piano dell'equipaggio). Il piano genera lo **stesso** elenco di lavori su ogni macchina grazie a generatori derivati da `(seme, crc32(gruppo))`: aggiungere un gruppo non cambia gli altri.

### 11.3 L'etichetta "effetto visibile" e la corsa gemella

L'etichetta del dataset dice **"guasto attivo"**. Ma una deriva lenta è attiva da subito e visibile solo dopo ore: addestrare con "attivo = guasto" insegnerebbe al modello a vedere ciò che non c'è. Quindi per l'addestramento si usa la **corsa gemella** (stesso seme, stessa durata, **senza** guasto): essendo il motore deterministico e avendo
ogni componente il proprio generatore, le due corse sono **identiche fino all'istante in cui il guasto agisce**. Il primo istante in cui una caratteristica si discosta di più di `k = 3` σ nominali è `visible_since_s`. Lo stesso confronto dà al **ritardo di rilevazione** un riferimento reale ("quanto dopo che era visibile l'ha visto il monitor?").
Si cerca il gemello per (seme, giorni, niente jitter, niente guasto), mai per solo seme.

---

## 12. Lavorare sul progetto: comandi, test, deploy

### 12.1 Comandi

```bash
uv sync --extra dev                                         # installazione (Python >= 3.11)
uv run ares3 validate scenarios/station/nominal.yaml        # carica lo scenario e costruisce ogni plugin, senza simulare
uv run ares3 run scenarios/station/nominal.yaml --days 2 -o output/run1        # una corsa; --ticks N, --forever
uv sync --extra serve && uv run ares3 serve scenarios/station/nominal.yaml --speed 5 --warmup-h 6   # il ponte WebSocket per la dashboard (ws://127.0.0.1:8765)
pnpm install && pnpm dev                                    # dalla radice: backend + dashboard insieme (Turborepo)
uv run python tools/demo_client.py --fault fire --module COL --seconds 60 --approve --ack      # un "finto frontend": inietta e stampa ciò che vedrebbe la UI
uv run --with openpyxl python tools/build_station.py        # rigenera scenarios/station/* dal foglio di Mario (--check: sono vecchi?)
uv run python tools/ml/check_monitor.py --nominal --seeds 5 --days 1                    # il monitor vero su corse intere
uv run python tools/npc_report.py [--reuse]                 # report per la bioingegneria (HTML+PDF): giorno normale per NPC e 11 eventi (~10 min)
```

**Regole di lavoro.** Non si modificano mai i file generati in `scenarios/station/`: si cambia `tools/build_station.py` e si rigenera. Ogni costante fisica ha un tag di fonte o la parola `ESTIMATE`. Un nuovo pacchetto va aggiunto a `LAYERS` in `tests/test_architecture.py`.
Il layering è imposto: `schemas` non importa nulla; `sdk` → `schemas`; `core` e `plugins` → `schemas`, `sdk`; `export` → `core`.

### 12.2 I test

`uv run pytest -q -n auto` (parallelo, circa 90 s su 16 core, ~450 s in serie: il limite è il test più lungo, una giornata simulata di 14 ore). Controllano tra l'altro: la **conservazione** di O₂/CO₂/N₂/H₂O in un sistema chiuso, il layering dei pacchetti, che i file della stazione non siano vecchi rispetto al foglio, il metabolismo contro la tabella BVAD, il protocollo del server, i rilevatori e le emergenze, le procedure mediche
(ogni causa che il monitor può nominare ha la sua), il ML dell'equipaggio (per esempio che la versione veloce della foresta di alberi dia la stessa risposta di scikit-learn). Lint: `uv run ruff check src tests`.

### 12.3 Docker e deploy

* **Docker batch** (`docker compose run --rm ares3 ...`): stesso CLI senza installare Python; `scenarios/`, `src/`, `tests/` e `output/` sono montati, quindi **modificare YAML o codice non richiede ricostruire l'immagine**. Guida completa in italiano: `docs/USO-DOCKER.md`.
* **Backend live** (`deploy/Dockerfile`, immagine `ares3-serve`): include modelli e il pacchetto `serve`. Per la produzione: `deploy/docker-compose.yml` con token, controllo di origine, filesystem di sola lettura e tunnel Cloudflare (`docs/deploy.md`).
* **Architettura di produzione**: browser → `ares.daado.dev` (dashboard, file statici su Cloudflare Workers, gratis) e → `wss://ares-api.daado.dev` (Cloudflare → tunnel → container `ares3 serve` sul docker host Proxmox). Il backend non apre porte sul router: `cloudflared` esce verso Cloudflare e il traffico rientra dal tunnel.
  `.dev` richiede HTTPS (HSTS), per questo il socket dev'essere `wss://`.
* Il carico del server si misura con `/health` (Uptime Kuma) e i limiti sono descritti in `docs/deploy.md` ("Load on the server (measured)").

---
## 13. Cosa è validato e cosa no

Leggere prima di citare un numero in pubblico.

### 13.1 Regola generale

**Tutto ciò che il sistema produce è tempo di simulazione su dati sintetici.** Detection rate, ritardi e falsi allarmi descrivono *questo simulatore*, non hardware di volo né prestazioni cliniche. I modelli ML imparano il rumore, i guasti e le forme d'onda di questo simulatore: con telemetria vera andrebbero riaddestrati e validati da terzi.

### 13.2 Chi deve confermare cosa

| Area | Stato | Da confermare con |
|---|---|---|
| Layout, sensori, attuatori, catalogo dei 26 guasti | **dal foglio di Mario** (fonte di verità) | — |
| Generazione solare **140 kW** (il foglio dice 100) | stima nostra, motivata (100 kW non reggono un carico da 80 kW) | **Mario** |
| Efficienza CDRA **0,85** (il foglio 0,80) | stima nostra: con 0,80 la giornata nominale supera il limite orario | **Mario** |
| Calore dei rack, dispersione dell'isolante (0,04 W/m²K), errore e calibrazione di ogni tecnologia di sensore, carico base e capacità del TCS | stime tracciate in `tools/build_station.py` | **Mario** |
| Tasca di CO₂ nelle cabine (`mixing_efficiency 0,07`) | stima nostra: misurata una cabina sana ~3,2 mmHg di notte, con ventola degradata ~4 (la scheda dice 5-7: **non raggiunto**) | **Mario** |
| Il lifeboat (Crew Dragon) e il volume EVA (42 % di O₂) | aggiunte nostre | **Mario**, **Luca** |
| Parametri della fisiologia di base | **PLACEHOLDER** con fonti `[P…]` dove esistono, altrimenti `ESTIMATE` | **Luca** |
| Rumore dei wearable | stime | **Luca** |
| Modello del CO (CFK) | aggiunta nostra; fonti `[T1][T2]` | **Luca** |
| Assegnazione degli alias `cmd/eng/med/bot` ↔ ASTRO_01..04 e dei moduli di lavoro | proposta nostra | **Luca** |
| Punteggio NEWS2 sugli indossabili | adattamento nostro; NEWS2 senza pressione arteriosa non è validato | **Luca** |
| Procedure mediche | ricostruite da fonti pubbliche, **mai riviste da un medico di volo** | **Luca** |
| 4 classi mediche aggiunte in fase 2 (SVT, bradicardia, infezione respiratoria, sforzo anomalo) | nostre | **Luca** |
| Mappatura organi → gravità dell'ologramma, soglie dei colori della UI | stima | **Luca** |
| Soglie dei rilevatori a regole | stime (alcune verificate su giorni nominali con `check_monitor.py`) | **Mario** e **Luca** |
| Modelli ML e loro numeri | sintetici; test dell'equipaggio aperto una volta | — |

### 13.3 Cosa il simulatore NON modella (e perché)

* **Fase di lancio dalla Terra** (i notebook di Luca la considerano: non è simulata).
* **Radiazione e rumore acustico** (fuori dal nucleo, priorità C).
* **Velocità dell'aria** nella cabina (non è una grandezza di un volume ben mescolato); **gradienti spaziali** di temperatura (per esempio la differenza tra i due T sotto una ventola CCAA sporca: il guasto si vede nella telemetria e nell'umidità).
* **Portata continua dell'IMV** (non telemetrata sulla ISS).
* **Tossicità** da HCN/NH₃ e il **FED** (ISO 13571): è modellato solo il CO.
* **Trattamenti**: una terapia non cambia la fisiologia simulata; perdita di massa ossea e muscolare, farmacologia, svenimento riflesso senza ipossia, ferite.
* **Passo fisso**: fenomeni più veloci di un secondo non sono risolti.
* **Fisica lumped**: nessuna CFD. Gli effetti spaziali si approssimano (efficienza di mescolamento, piccoli volumi separati).
* **Localizzazione delle perdite lente con i portelli aperti**: la sola pressione non la dà (la stazione si comporta come un unico volume); lo stadio B ordina i candidati e la ricerca con i portelli (capitolo 8.6) conferma.

### 13.4 Cose trovate scrivendo questa guida (da sistemare)

1. **L'autoencoder dell'ECG** descritto nel README è solo nei notebook di Luca: non è nel monitor (capitolo 9.9).
2. **Le cifre "risultati finora"** del README (16 giorni simulati, 1,38 M di campioni, specificità 99,997 %, meno di 2 falsi allarmi in 24 h con le sessioni di esercizio) **non le ho ritrovate** nelle schede dei modelli né in `docs/`: servono il comando e la scheda che le producono, o vanno tolte.
   Quelle documentate sono nel capitolo 9.8.
3. **Falsi allarmi dello stadio B con soglia 0,9** (quella dal vivo): nella scheda c'è la misura a 0,6 (17 in ~10 giorni); la misura a 0,9 su corse intere va rieseguita con `tools/ml/check_monitor.py` (capitolo 9.4).
4. **Soglie di tempo** (la scheda dello stadio A conferma a 600 s, il monitor dal vivo a 900 s): non è un errore, ma chi cita "0 falsi allarmi" deve sapere con quale conferma è stato misurato.
5. **Sigla ambigua `PCA`**: nel progetto significa due cose diverse: *Pressure Control Assembly* (l'attuatore dell'azoto) e *Principal Component Analysis* (lo stadio A). In questa guida il contesto la chiarisce; nei nomi dei file il PCA ML è `anomaly.py`.

---

## 14. Chi ha fatto cosa

La squadra è composta da quattro persone: due ingegneri software, Luca per la bioingegneria e Mario per la fisica. L'obiettivo di questa mappa è che **chiunque sappia dove mettere le mani e chi è il riferimento scientifico di ogni parte.** (I nomi dei quattro sono nel README.)

| Area | Chi la conosce a fondo | Dove vive |
|---|---|---|
| **Fisica della stazione**: moduli, portelli, flussi, calore, orbita, incendio, contaminanti | **Mario** (le formule), team software (il codice) | `core/world.py`, `core/orbit.py`, `Engine`, foglio Excel |
| **Sensori** (catena strumentale, MCA, telemetria), **attuatori** (CDRA, OGA, CCAA, PCA, IMV, TCS), **catalogo dei guasti**, **limiti di allarme** | **Mario** | `plugins/sensors`, `plugins/actuators`, `tools/build_station.py`, foglio Excel |
| **Fisiologia degli astronauti** (FC, SpO₂, FR, temperature, HRV, stato di salute, sonno, idratazione, microgravità, aritmie), eventi medici, **note ECG** | **Luca** | `plugins/physiology`, `scenarios/events`, `notebooks/luca` |
| **Motore, SDK, schemi, determinismo, esportazione dei dataset** | team software | `core/engine.py`, `sdk`, `schemas`, `export`, `tools/ml/make_dataset.py` |
| **Monitoraggio**: rilevatori, classificatore, playbook, ricerca perdita, procedure, risposta dell'equipaggio | team software | `core/monitor.py`, `responder.py`, `leaksearch.py`, `procedures.py`, `response.py`, `plugins/monitor/detectors.py` |
| **ML** (caratteristiche, stadio A, stadio B, baseline equipaggio, addestramento, metriche) | team software | `plugins/monitor/ml`, `tools/ml` |
| **Server live e cache di riscaldamento, deploy** | team software | `serve/`, `deploy/` |
| **Dashboard** | l'altro sviluppatore software | `dashboard/` |
| **Modello del CO (CFK)** | team software (da rivedere con Luca) | `plugins/physiology/toxicity.py` |

**Regola di collaborazione.** Mario e Luca scrivono plugin contro il solo `sdk` e non modificano mai `core/`. Un file marcato `PLACEHOLDER - awaiting review by Mario/Luca` è lì per far girare la pipeline e **non va presentato come validato**.

---

## 15. Appendici

### 15.1 Tutte le etichette: dal guasto all'emergenza

Le **26 del foglio di Mario** (id del file · tipo di guasto · bersaglio tipico · etichetta · famiglia ML · emergenza · classe di allerta):

| Guasto | Tipo | Bersaglio | Etichetta (`anomaly_type`) | Famiglia | Emergenza | Classe |
|---|---|---|---|---|---|---|
| `F-FIS-PERDITA-PRK` | leak | PRK | `perdita_prk` | physical | depressurization (avviso) | warning |
| `F-FIS-PERDITA-RAPIDA` | leak | COL | `depress_rapida` | physical | depressurization (critica) | emergency |
| `F-FIS-PORTELLO` | hatch_stuck | portello SM-PRK | `portello_bloccato` | physical | equipment | warning |
| `F-FIS-INCENDIO` | fire | USL | `incendio` | physical | fire | emergency (caution se solo ML) |
| `F-ATT-CDRA-DEGRADO` | actuator_degrade | CDRA-A | `degrado_cdra` | actuator | equipment | caution |
| `F-ATT-CDRA-ARRESTO` | actuator_offline | CDRA-A | `arresto_cdra` | actuator | equipment | warning |
| `F-ATT-CDRA-RISCALD` | actuator_degrade | CDRA-A | `guasto_riscaldatore_cdra` | actuator | equipment | caution |
| `F-ATT-OGA-STACK` | actuator_degrade | OGA | `degrado_oga` | actuator | equipment | caution |
| `F-ATT-OGA-H2` | actuator_offline | OGA | `arresto_oga` | actuator | equipment | warning |
| `F-ATT-CCAA-IDROFOBO` | actuator_degrade | tutti i CCAA | `guasto_chx` | actuator | equipment | caution |
| `F-ATT-CCAA-VENTOLA` | actuator_degrade | CCAA-USL | `degrado_ventola_ccaa` | actuator | equipment | caution |
| `F-ATT-IMV-FOD` | actuator_degrade | IMV-USL-FWD | `degrado_imv` | actuator | equipment | caution |
| `F-ATT-IMV-ARRESTO` | actuator_offline | IMV-CUP | `arresto_imv` | actuator | equipment | warning |
| `F-ATT-CQFAN-FOD` | actuator_degrade | ventola CQ4 | `degrado_ventola_cabina` | actuator | equipment | caution |
| `F-ATT-PCA-CHIUSA` | actuator_offline | PCA | `guasto_pca_chiusa` | actuator | equipment | warning |
| `F-ATT-PCA-APERTA` | actuator_stuck | PCA | `guasto_pca_aperta` | actuator | equipment | warning |
| `F-ATT-TCS-CIRCUITO` | actuator_degrade | TCS | `guasto_tcs` | actuator | equipment | caution |
| `F-SEN-BIAS-P` | bias | `usl_P_a` | `bias_sensore_P` | sensor | sensor_fault | caution |
| `F-SEN-DERIVA-CO2` | drift | `usl_ppCO2_a` | `deriva_sensore_CO2` | sensor | sensor_fault | caution |
| `F-SEN-INVECCHIA-O2` | drift | `usl_ppO2_a`, `nod3_ppO2_a` | `deriva_sensore_O2` | sensor | sensor_fault | caution |
| `F-SEN-BLOCCO` | stuck | `nod2_ppCO2_a` | `sensore_bloccato` | sensor | sensor_fault | caution |
| `F-SEN-DROPOUT` | dropout | `usl_T_a` | `dropout_sensore` | sensor | sensor_fault | caution |
| `F-SEN-RUMORE` | noise | `nod3_T_a` | `rumore_sensore` | sensor | sensor_fault | caution |
| `F-SEN-CONDENSA-RH` | bias (che si smorza) | `nod3_RH_a` | `offset_sensore_RH` | sensor | sensor_fault | caution |
| `F-SEN-MCA-LINEA` | dropout | canali MCA | `guasto_mca_linea` | sensor | sensor_fault | caution |
| `F-SEN-MCA-FILAMENTO` | drift | canali MCA | `deriva_mca` | sensor | sensor_fault | caution |

I **9 medici** (famiglia `medical`): `fever` (warning), `dehydration` (warning), `atrial_fibrillation_suspected` (critica → *emergency*), `acute_stress` (*caution*), `space_motion_sickness` (*advisory*), `svt_suspected` (critica → *emergency*), `bradycardia` (*warning*), `respiratory_infection` (*warning*), `abnormal_exertion` (*caution*).
Due cause mediche **ambientali** derivano da regole sui wearable e non dal catalogo (restano alle regole): `hypoxia` (SpO₂ < 90 %), `co_poisoning` (SpCO ≥ 5 % o 15 %).

Tutta la corrispondenza è nell'unico file `tools/ml/classes.yaml` (cambiare un nome = cambiare una riga).

### 15.2 Glossario

| Termine | Significato |
|---|---|
| **Tick** | un passo di simulazione (1 s) |
| **MET** | unità di intensità dell'attività; 1 MET ≈ riposo; VO₂ = 3,5 mL/kg/min × MET |
| **RQ** | quoziente respiratorio, VCO₂/VO₂ |
| **ppCO₂** | pressione parziale di CO₂, in mmHg (unità NASA) |
| **PIO₂** | pressione dell'ossigeno inspirato = (P − 47 mmHg)·FO₂ |
| **SpO₂** | saturazione di ossigeno misurata dal pulsossimetro |
| **COHb / SpCO** | carbossiemoglobina (CO legato all'emoglobina) / sua misura con co-ossimetria |
| **TUC** | tempo di coscienza utile in ipossia |
| **HRV, RMSSD** | variabilità della frequenza cardiaca; radice della media dei quadrati delle differenze tra RR successivi (ms) |
| **NEWS2** | National Early Warning Score 2 (Royal College of Physicians) |
| **ECLSS** | sistema di controllo ambientale e supporto vitale |
| **CDRA** | Carbon Dioxide Removal Assembly: depuratore di CO₂ |
| **OGA** | Oxygen Generation Assembly: elettrolisi dell'acqua |
| **CCAA** | Common Cabin Air Assembly: temperatura e umidità |
| **PCA** | Pressure Control Assembly: azoto e valvola di sfogo (in ML: *Principal Component Analysis*, vedi 13.4) |
| **IMV** | Inter-Module Ventilation: ventole tra i moduli |
| **TCS** | Thermal Control System: circuito termico (ammoniaca e radiatori) |
| **MCA** | Major Constituents Analyzer: spettrometro di massa condiviso |
| **TRes** | tempo di riserva alla pressione minima |
| **Playbook** | le azioni automatiche o proposte per mettere in sicurezza la macchina |
| **Procedura** | la checklist per le persone |
| **Debounce** | confermare un'emergenza solo se il segnale dura abbastanza (`confirm_s`) e chiuderla solo dopo `clear_s` |
| **Corsa gemella** | la stessa corsa con lo stesso seme senza il guasto; dice da quando il guasto è visibile |
| **Stadio A / B** | rilevazione di anomalie non supervisionata / diagnosi supervisionata |
| **T² e SPE** | punteggi della PCA: distanza lungo le direzioni usuali / quanto si rompono le correlazioni usuali |
| **Baseline dell'equipaggio** | confronto di ogni vitale con quello che il programma della giornata prevede per *quella* persona |
| **Gating** | la famiglia medica dello stadio B parla solo mentre la baseline segnala qualcuno |
| **Lumped** | a parametri concentrati: un modulo = un volume ben mescolato |
| **Placeholder** | file che fa girare la pipeline ma non è stato rivisto dall'esperto |

### 15.3 Sigle delle fonti

Ogni costante fisica ha un tag di fonte o la parola `ESTIMATE`. I tag e i loro riferimenti completi sono in:

* `[S1]..[S20]` → `docs/reference/ambientmonitor/verifica-dati.md` (il simulatore JavaScript precedente dell'autore, da cui derivano tabella metabolica, limiti di allarme, rumore dei sensori); ad esempio `[S2]` BVAD Rev 2, `[S6]` limiti NASA, `[S20]` PIO₂.
* `[P1]..[P22]` → `docs/reference/physiology-sources.md` (fisiologia). Ad esempio `[P1]` ipossia, `[P7]` recupero della FC, `[P8]` febbre e FC, `[P13]` FC massima di Tanaka, `[P14]` FC e HRV a riposo per sesso, `[P15]` ritmi circadiani, `[P16]` sonno, `[P17]` disidratazione, `[P18]` microgravità, `[P19]` mal di spazio, `[P20]` fibrillazione atriale, `[P21]` tabella FAA del TUC, `[P22]` CO₂.
* `[T1]`, `[T2]` → `docs/reference/toxicology-sources.md` (WHO EHC 213; Coburn-Forster-Kane 1965).
* `[R1]..[R26]` → `docs/reference/monitoring-ml-sources.md` (allarmi NASA, emergenze ISS, IMS, NEWS2, kit medico ISS, procedure).
* `[ICES-2025-126]` → `docs/reference/depressurization-sources.md` (NASA, classificazione e TRes della perdita d'aria).
* `[F…]` → le fonti del foglio Excel di Mario (`notebooks/mario/ARES3_Stazione_Sensori.xlsx`) e `ARES3_Guida_implementazione.pdf`.

### 15.4 Mappa dei file (dove guardare)

| Per capire... | Aprire |
|---|---|
| L'ordine dei passi del tick | `core/engine.py` (docstring) |
| La fisica dell'aria e dei portelli | `core/world.py` |
| Il metabolismo | `core/metabolism.py` |
| La fisiologia | `plugins/physiology/human.py` (e `baseline.py`, `profile.py`, `toxicity.py`) |
| Una catena di sensore | `plugins/sensors/instruments.py` |
| Una macchina di bordo | `plugins/actuators/eclss.py` |
| Il giornale dei guasti | `core/faults.py`, `schemas/faults.py` |
| I rilevatori | `plugins/monitor/detectors.py` |
| Come nasce un'emergenza | `core/monitor.py` |
| Cosa fa il sistema | `core/responder.py`, `core/leaksearch.py`, `core/procedures.py` |
| Cosa fanno le persone | `core/response.py` |
| Il ML | `plugins/monitor/ml/*`, `tools/ml/*`, `models/*/model_card*.json` |
| Il protocollo con la UI | `serve/session.py`, `sdk/types.py`, `dashboard/src/telemetry/*`, `docs/monitor-ui.md` |
| La stazione ufficiale | `scenarios/station/*`, `docs/station.md`, `tools/build_station.py` |
| La mappa strutturale del codice (grafo) | `graphify-out/graph.html` (aprire nel browser) e `graphify-out/graph.json`; per le domande: `graphify query "..."` |

---

*Fine della guida. Se un capitolo è cambiato rispetto al codice, il codice ha ragione: aggiornare questo file nello stesso commit.*
