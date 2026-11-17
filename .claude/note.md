P1 — fatto nel codice, manca il commit

Causa. A portelli aperti nessuna lettura dice dov'è il buco: il modulo accusato è poco più che rumore. Ogni taglio della ricerca creava un nuovo gruppo connesso con la caduta ancora nelle finestre, e ogni gruppo apriva la sua emergenza e il suo playbook (core/monitor.py, _merge_leaks). Succedeva in quasi tutti i moduli, non solo in NOD2.

Correzioni (in core/leaksearch.py, core/monitor.py, core/responder.py, core/engine.py, plugins/monitor/detectors.py):
- Ricerca: non più bisezione. Chiude in un colpo tutti i portelli tra i candidati che la guardia consente; l'unità che perde resta sola e cade al ritmo pieno del buco. Se l'equipaggio è di mezzo serve un secondo giro.
- Arbitro: mentre la ricerca è attiva l'evento è una sola emergenza, che si sposta sul modulo giusto quando quello accusato viene scagionato (Monitor.follow_search, locate).
- Playbook: i passi reversibili su {module} (ventole) seguono lo spostamento dell'emergenza.
- Lifeboat: dopo il sigillo la sua storia di pressione viene scartata per 30 s (ESTIMATE). Prima il gradino di pressione apriva una depressurizzazione propria, con le ventole del lifeboat spente e l'equipaggio dentro.
- Perdita lenta: l'ingegnere ora ripara il buco ovunque sia nel gruppo connesso. Prima "riparava" il modulo accusato (COL) e la perdita in NOD2 non si chiudeva mai.
- Tempo minimo di osservazione: da 30 a 15 s, scelto con un Monte Carlo della regola di decisione (nessun errore con una perdita ≥ 0,2 kPa/min).

Numeri prima → dopo (tempo di localizzazione dall'iniezione):

┌────────────────────────┬─────────────────────┬─────────────────────┐
│          Caso          │        Prima        │        Dopo         │
├────────────────────────┼─────────────────────┼─────────────────────┤
│ NOD2 4 kPa/min, notte  │ +253 s, 6 emergenze │ +146 s, 1 emergenza │
├────────────────────────┼─────────────────────┼─────────────────────┤
│ NOD2 4 kPa/min, giorno │ +284 s, 7 emergenze │ +164 s, 1 emergenza │
├────────────────────────┼─────────────────────┼─────────────────────┤
│ NOD2 10 kPa/min, notte │ +149 s, 5 emergenze │ +42 s, 1 emergenza  │
├────────────────────────┼─────────────────────┼─────────────────────┤
│ JPM 10 kPa/min         │ +105 s, 6 emergenze │ +29 s, 1 emergenza  │
├────────────────────────┼─────────────────────┼─────────────────────┤
│ CO in NOD2             │ +194 s              │ +73 s               │
└────────────────────────┴─────────────────────┴─────────────────────┘

Su 60 casi di perdita (10 moduli × 1/4/10 kPa/min × giorno/notte) ogni perdita che fa partire la ricerca è localizzata nel modulo giusto con una sola emergenza. Le perdite da 1 kPa/min che restano warning (COL, SM) aprono ancora 2–3 emergenze come prima. I 7 casi CO sono localizzati correttamente e più in fretta; i 5 incendi sono invariati.

Verifiche fatte: i 16 test di stazione sul monitor passano, i 4 nuovi test in tests/test_leaksearch.py passano, ruff è pulito.

Cosa manca per chiudere P1:
- test unitari di Monitor._follow e Responder._move, e l'asserzione "una sola emergenza" nei test di stazione, più il caso NOD2 di notte e la perdita lenta nell
- verifica che i nuovi test falliscano sul codice di HEAD;
- batteria sensori, CDRA e medici sul codice nuovo;
- uv run pytest -q -n auto completo e build_station.py --check;
- aggiornare la descrizione della ricerca in CLAUDE.md (parla ancora di bisezione);
- commit.

P2, P3, P4 — non chiusi