# Graph Report - .  (2026-11-17)

## Corpus Check
- 349 files · ~228,649 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 2515 nodes · 6044 edges · 115 communities (106 shown, 9 thin omitted)
- Extraction: 79% EXTRACTED · 21% INFERRED · 0% AMBIGUOUS · INFERRED: 1272 edges (avg confidence: 0.56)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- [[_COMMUNITY_Community 0|Community 0]]
- [[_COMMUNITY_Community 1|Community 1]]
- [[_COMMUNITY_Community 2|Community 2]]
- [[_COMMUNITY_Community 3|Community 3]]
- [[_COMMUNITY_Community 4|Community 4]]
- [[_COMMUNITY_Community 5|Community 5]]
- [[_COMMUNITY_Community 6|Community 6]]
- [[_COMMUNITY_Community 7|Community 7]]
- [[_COMMUNITY_Community 8|Community 8]]
- [[_COMMUNITY_Community 9|Community 9]]
- [[_COMMUNITY_Community 10|Community 10]]
- [[_COMMUNITY_Community 11|Community 11]]
- [[_COMMUNITY_Community 12|Community 12]]
- [[_COMMUNITY_Community 13|Community 13]]
- [[_COMMUNITY_Community 14|Community 14]]
- [[_COMMUNITY_Community 15|Community 15]]
- [[_COMMUNITY_Community 16|Community 16]]
- [[_COMMUNITY_Community 17|Community 17]]
- [[_COMMUNITY_Community 18|Community 18]]
- [[_COMMUNITY_Community 19|Community 19]]
- [[_COMMUNITY_Community 20|Community 20]]
- [[_COMMUNITY_Community 21|Community 21]]
- [[_COMMUNITY_Community 22|Community 22]]
- [[_COMMUNITY_Community 23|Community 23]]
- [[_COMMUNITY_Community 24|Community 24]]
- [[_COMMUNITY_Community 25|Community 25]]
- [[_COMMUNITY_Community 26|Community 26]]
- [[_COMMUNITY_Community 27|Community 27]]
- [[_COMMUNITY_Community 28|Community 28]]
- [[_COMMUNITY_Community 29|Community 29]]
- [[_COMMUNITY_Community 30|Community 30]]
- [[_COMMUNITY_Community 31|Community 31]]
- [[_COMMUNITY_Community 32|Community 32]]
- [[_COMMUNITY_Community 33|Community 33]]
- [[_COMMUNITY_Community 34|Community 34]]
- [[_COMMUNITY_Community 35|Community 35]]
- [[_COMMUNITY_Community 36|Community 36]]
- [[_COMMUNITY_Community 37|Community 37]]
- [[_COMMUNITY_Community 38|Community 38]]
- [[_COMMUNITY_Community 39|Community 39]]
- [[_COMMUNITY_Community 40|Community 40]]
- [[_COMMUNITY_Community 41|Community 41]]
- [[_COMMUNITY_Community 42|Community 42]]
- [[_COMMUNITY_Community 43|Community 43]]
- [[_COMMUNITY_Community 44|Community 44]]
- [[_COMMUNITY_Community 45|Community 45]]
- [[_COMMUNITY_Community 46|Community 46]]
- [[_COMMUNITY_Community 47|Community 47]]
- [[_COMMUNITY_Community 48|Community 48]]
- [[_COMMUNITY_Community 49|Community 49]]
- [[_COMMUNITY_Community 50|Community 50]]
- [[_COMMUNITY_Community 51|Community 51]]
- [[_COMMUNITY_Community 52|Community 52]]
- [[_COMMUNITY_Community 53|Community 53]]
- [[_COMMUNITY_Community 54|Community 54]]
- [[_COMMUNITY_Community 55|Community 55]]
- [[_COMMUNITY_Community 56|Community 56]]
- [[_COMMUNITY_Community 57|Community 57]]
- [[_COMMUNITY_Community 58|Community 58]]
- [[_COMMUNITY_Community 59|Community 59]]
- [[_COMMUNITY_Community 60|Community 60]]
- [[_COMMUNITY_Community 61|Community 61]]
- [[_COMMUNITY_Community 62|Community 62]]
- [[_COMMUNITY_Community 63|Community 63]]
- [[_COMMUNITY_Community 64|Community 64]]
- [[_COMMUNITY_Community 65|Community 65]]
- [[_COMMUNITY_Community 66|Community 66]]
- [[_COMMUNITY_Community 67|Community 67]]
- [[_COMMUNITY_Community 68|Community 68]]
- [[_COMMUNITY_Community 69|Community 69]]
- [[_COMMUNITY_Community 70|Community 70]]
- [[_COMMUNITY_Community 71|Community 71]]
- [[_COMMUNITY_Community 72|Community 72]]
- [[_COMMUNITY_Community 73|Community 73]]
- [[_COMMUNITY_Community 74|Community 74]]
- [[_COMMUNITY_Community 75|Community 75]]
- [[_COMMUNITY_Community 76|Community 76]]
- [[_COMMUNITY_Community 77|Community 77]]
- [[_COMMUNITY_Community 78|Community 78]]
- [[_COMMUNITY_Community 79|Community 79]]
- [[_COMMUNITY_Community 80|Community 80]]
- [[_COMMUNITY_Community 81|Community 81]]
- [[_COMMUNITY_Community 82|Community 82]]
- [[_COMMUNITY_Community 83|Community 83]]
- [[_COMMUNITY_Community 84|Community 84]]
- [[_COMMUNITY_Community 85|Community 85]]
- [[_COMMUNITY_Community 86|Community 86]]
- [[_COMMUNITY_Community 87|Community 87]]
- [[_COMMUNITY_Community 88|Community 88]]
- [[_COMMUNITY_Community 89|Community 89]]
- [[_COMMUNITY_Community 90|Community 90]]
- [[_COMMUNITY_Community 91|Community 91]]
- [[_COMMUNITY_Community 92|Community 92]]
- [[_COMMUNITY_Community 93|Community 93]]
- [[_COMMUNITY_Community 94|Community 94]]
- [[_COMMUNITY_Community 95|Community 95]]
- [[_COMMUNITY_Community 96|Community 96]]
- [[_COMMUNITY_Community 97|Community 97]]
- [[_COMMUNITY_Community 98|Community 98]]
- [[_COMMUNITY_Community 99|Community 99]]
- [[_COMMUNITY_Community 100|Community 100]]
- [[_COMMUNITY_Community 101|Community 101]]
- [[_COMMUNITY_Community 102|Community 102]]
- [[_COMMUNITY_Community 103|Community 103]]
- [[_COMMUNITY_Community 104|Community 104]]
- [[_COMMUNITY_Community 105|Community 105]]
- [[_COMMUNITY_Community 106|Community 106]]
- [[_COMMUNITY_Community 107|Community 107]]
- [[_COMMUNITY_Community 108|Community 108]]

## God Nodes (most connected - your core abstractions)
1. `Engine` - 119 edges
2. `Observation` - 65 edges
3. `MonitorEvent` - 63 edges
4. `StepContext` - 49 edges
5. `NPCState` - 49 edges
6. `Responder` - 45 edges
7. `load_scenario()` - 44 edges
8. `Monitor` - 44 edges
9. `SimulationTick` - 42 edges
10. `Emergency` - 42 edges

## Surprising Connections (you probably didn't know these)
- `test_closed_system_conserves_every_species()` --calls--> `Engine`  [INFERRED]
  tests/test_engine.py → src/ares3/core/engine.py
- `test_emergency_labels_follow_the_fault_window()` --calls--> `Engine`  [INFERRED]
  tests/test_engine.py → src/ares3/core/engine.py
- `test_nominal_hour_has_no_alarm_or_label()` --calls--> `Engine`  [INFERRED]
  tests/test_engine.py → src/ares3/core/engine.py
- `test_tick_carries_monitor_state_with_empty_defaults()` --calls--> `Engine`  [INFERRED]
  tests/test_monitor_config.py → src/ares3/core/engine.py
- `test_mode_falls_back_to_passive_only_after_the_hold()` --calls--> `Engine`  [INFERRED]
  tests/test_monitor.py → src/ares3/core/engine.py

## Import Cycles
- None detected.

## Communities (115 total, 9 thin omitted)

### Community 0 - "Community 0"
Cohesion: 0.05
Nodes (56): AlarmMonitor, Limit monitor driven by the environment profile's ``alarm_rules`` (NASA-STD-3001, Discrete simulation clock. Time of day follows the environment profile's day len, Hours of the local day in [0, 24); a day is always 24 'local hours' long., SimClock, Engine, The tick loop. One ``Engine.step()`` runs these phases in a fixed, documented or, Cause an event during the run. With ``now`` the fault starts at the current simu (+48 more)

### Community 1 - "Community 1"
Cohesion: 0.11
Nodes (51): ABC, BaseActuator, BaseAgent, BaseSensor, Component, EmptyParams, PhysiologyModel, Base classes for the things Mario (sensors, actuators) and Luca (physiology) imp (+43 more)

### Community 2 - "Community 2"
Cohesion: 0.06
Nodes (51): ErrorBoundary, BodyHologram(), BaseGlowGeometry, BodyHologramProps, BodyHologramViewModel, OrganPartRenderData, OrganRenderData, clampSeverity() (+43 more)

### Community 3 - "Community 3"
Cohesion: 0.06
Nodes (34): _DropParams, EarlyWarningScore, _EwsParams, news_points(), NpcThreshold, PressureDrop, PLACEHOLDER - awaiting the team. Reference detectors for the monitor (YAML: ``mo, Fires while the (mean over ``window_s`` of the) sensed value is outside ``[min, (+26 more)

### Community 4 - "Community 4"
Cohesion: 0.10
Nodes (45): App, RotateNotice(), Toast(), Vignette, PAGES, Shell(), Ctx, UiProvider (+37 more)

### Community 5 - "Community 5"
Cohesion: 0.08
Nodes (39): CornerBrackets, Sparkline, BG, StatusDot, CrewColumn(), CrewDetail(), ReadingsCard(), series() (+31 more)

### Community 6 - "Community 6"
Cohesion: 0.06
Nodes (26): Ccaa, _CcaaParams, Cdra, _CdraParams, Fan, _FanParams, _humidity_ratio(), Oga (+18 more)

### Community 7 - "Community 7"
Cohesion: 0.06
Nodes (25): Atmosphere, inspired_po2_mmhg(), psat_kpa(), Physical constants and moist-air thermodynamics (SI unless noted). Ported from a, Saturation vapour pressure of water in kPa (Magnus formula, over ice below 0 deg, PIO2 = (PB - 47 mmHg) * FO2 [S20], FO2 the dry O2 fraction ``pO2 / (P - pv)``., HatchRT, initial_inventory() (+17 more)

### Community 8 - "Community 8"
Cohesion: 0.06
Nodes (32): Future, cache_key(), load(), _path(), Cache of the warm-up (``ares3 serve --warmup-cache DIR``).  The warm-up is det, Restore the warmed-up state into ``session``; False (and the session untouched), Write the state atomically and drop older caches of this directory; None when it, save() (+24 more)

### Community 9 - "Community 9"
Cohesion: 0.09
Nodes (32): Monitor, The monitoring system: detectors -> classifier -> emergencies (+ a log of what h, The system itself (a playbook step, a repair) changed an actuator in ``module_id, A repair was done in ``module_id``: the detectors drop their history there, so t, A leak search runs for ``emergency_id`` (None: no search): the search, not the d, The search ended: the event of ``emergency_id`` is in ``unit``. The emergency is, The emergency under ``key`` is about ``module_id`` from now on (same id, same hi, While a leak search runs, the event it looks for is ONE emergency, wherever the (+24 more)

### Community 10 - "Community 10"
Cohesion: 0.06
Nodes (31): BaseSensor, actuator_metric(), A telemetry channel an actuator publishes (``BaseActuator.telemetry``)., ActuatorTelemetry, _Analog, _AnalogParams, _Cross, HatchPosition (+23 more)

### Community 11 - "Community 11"
Cohesion: 0.10
Nodes (37): CrewChip, ModuleChip, sortCrewIds(), ALARM_METRIC, ENV_METRICS, EnvMetric, limitStatus, MetricSpec (+29 more)

### Community 12 - "Community 12"
Cohesion: 0.07
Nodes (47): check_one(), main(), Run scenarios WITH the monitoring system and report what it opened: false alarms, Run one job with the station monitor; return plain data: the emergencies and mod, summarise(), clock_periods(), orbit_period_s(), Period of the orbit of an environment profile (None on a planet surface): the sa (+39 more)

### Community 13 - "Community 13"
Cohesion: 0.08
Nodes (33): BaseModel, AlarmRule, Atmosphere, AtmosphereOverride, OrbitConfig, Environment profile: every global variable and rule that defines *where* the cre, Partial microclimate of one module (e.g. a greenhouse); unset fields keep the en, A limit on a true (not sensed) module quantity. ``window_s > 0`` evaluates the m (+25 more)

### Community 14 - "Community 14"
Cohesion: 0.09
Nodes (42): Alarm, default_dirs(), find_runs(), _output_dir(), Reading the crew datasets (``crew.parquet`` + ``meta.json`` of every run) from o, Every ``crew*`` folder of ``output/ml`` of the main checkout (the data is not in, ``output/ml`` that holds the ``crew*`` run folders: this checkout's, or the main, Every complete run directly inside ``dirs`` (names starting with ``prefix``, hol (+34 more)

### Community 15 - "Community 15"
Cohesion: 0.08
Nodes (37): keyNumbers, fmtHms, pio2Mmhg, ppco2Mmhg(), psatKpa(), rhPercent(), CLASS_COLOR, clock() (+29 more)

### Community 16 - "Community 16"
Cohesion: 0.05
Nodes (40): dependencies, class-variance-authority, clsx, @fontsource-variable/geist, @fontsource-variable/lora, lucide-react, radix-ui, react (+32 more)

### Community 17 - "Community 17"
Cohesion: 0.16
Nodes (24): _fill(), ProcedureRunner, Crew procedures: the checklist for the PEOPLE of an emergency, next to the playb, Close the active step as done / failed and move on (the branch of a check or a q, Close the active step ``step_id`` of a running procedure (``answer`` yes / no fo, _Run, Playbook, Procedure (+16 more)

### Community 18 - "Community 18"
Cohesion: 0.08
Nodes (38): _block_at(), build_plan_jobs(), _catalog_ids(), _default_event(), describe(), _draw(), draw_start(), _fault() (+30 more)

### Community 19 - "Community 19"
Cohesion: 0.12
Nodes (34): activity_strip(), atmosphere_monitor_summary(), barotrauma(), blocks_html(), Doc, esc(), event_notes(), event_table() (+26 more)

### Community 20 - "Community 20"
Cohesion: 0.08
Nodes (21): activity_class(), CrewBaselineDetector, _CrewBaselineParams, _it(), load_model(), Stage A of the crew: "is this person's body doing what it should do, given what, Stage A of the crew. Reads the SENSED wearable observations and, from the tick,, CrewFeatureExtractor (+13 more)

### Community 21 - "Community 21"
Cohesion: 0.13
Nodes (29): VitalsAdapter, VitalsSource, TelemetryState, Action, AlarmEvent, Emergency, EmergencyKind, EmergencyState (+21 more)

### Community 22 - "Community 22"
Cohesion: 0.07
Nodes (32): main(), The LIVE station monitor (scenarios/station/monitor.yaml: rules + crew baseline, load_scenario(), emergency(), nominal(), Scenario, The station (orbital_station profile, 101 kPa) with the monitoring system and no, station() (+24 more)

### Community 23 - "Community 23"
Cohesion: 0.11
Nodes (30): detector(), _FeverClf, first_signal(), _gated_detector(), hr_expected(), ndarray, Crew stage A: the baseline model and its detector, on a SYNTHETIC model built he, The expected value at 7 MET is 132: 140 is 2.7 sigmas, under every limit. A fixe (+22 more)

### Community 24 - "Community 24"
Cohesion: 0.12
Nodes (34): build_actuators(), build_crew(), build_modules(), build_monitor(), build_sensors(), _classes(), diagnosis_classes(), diagnosis_table() (+26 more)

### Community 25 - "Community 25"
Cohesion: 0.09
Nodes (33): BVAD metabolism data, Mars exterior temperature profiles, Habitat atmosphere 70.3 kPa / 26.5% O2, Mars sol 88775.244 s, NASA-STD-3001, O2 emergency mode, PIO2 oxygen alarms, Life-support power bus priority (+25 more)

### Community 26 - "Community 26"
Cohesion: 0.11
Nodes (14): ``metric``: ``P`` (the part that keeps falling leaks) or ``CO`` (the part where, Modules that may still hold the event., Every module the search is about: the ones that shared the event when it started, -> (hatch actions, events, modules that turned out healthy: the monitor forgets, Units joined by an open hatch (vehicles left out)., Every unit the search touched (all of the original candidates and the units cut, The candidate units as the open hatches join them now., Close every hatch between two candidate units that the guard allows: each part i (+6 more)

### Community 27 - "Community 27"
Cohesion: 0.13
Nodes (16): CrewBaselineModel, Several fitted ``HistGradientBoostingRegressor`` (numerical features, identity l, One value per model for the row ``x`` (``x`` as the models were fitted: the same, A fitted model (plain numpy and sklearn objects, picklable)., The memory of the programme after one more row: exponential means of ``met10`` (, (rows, 3): the memory down the rows of ONE person, consecutive and ``every_s`` a, The part of each z that counts in its clinical direction (>= 0)., The input of the regressors: the context columns of ``X`` and the memory of the (+8 more)

### Community 28 - "Community 28"
Cohesion: 0.14
Nodes (17): State, ContactEarthButton, listeners, PendingActionCard(), PENDING_KIND, ActionView(), StepControls(), fmtClock (+9 more)

### Community 29 - "Community 29"
Cohesion: 0.15
Nodes (18): _block(), CrewOrders, CrewResponse, How the NPCs react to emergencies: ISS Warn -> Gather -> Work, with roles and a, First in the succession who is not incapacitated. A commander who has not notice, Crew in trouble: those the monitor flagged (confirmed ``medical`` emergencies) a, No group alarm: the crew keeps its schedule, only the medic reacts to a crew mem, No group alarm: the engineer goes to the module with a confirmed equipment emerg (+10 more)

### Community 30 - "Community 30"
Cohesion: 0.11
Nodes (23): _engine(), _obs(), The official ISS station (Mario's workbook): layout, engine additions (pressure-, R(pp) = R0 eta (pp/2)^0.8 against 4 people producing 1.052e-3 mol/s: 2.52 mmHg h, test_actuator_telemetry_is_observed(), test_cdra_bed_swap_cuts_removal_for_a_minute(), test_cdra_law_reproduces_the_workbook_equilibria(), test_closed_hatch_only_leaks_through_the_seal() (+15 more)

### Community 31 - "Community 31"
Cohesion: 0.10
Nodes (17): flagged(), flagged_evidence(), What the baseline says about ``person`` (the values against the expected ones),, The people the crew detectors of ``board`` flag at this moment, with their large, DiagnosisDetector, _DiagnosisParams, Stage B of the ML monitor: WHICH fault, WHERE, how sure, and WHY. Supervised, tr, Stage B. Every ``eval_every_s`` each family gives its most likely fault; above ` (+9 more)

### Community 32 - "Community 32"
Cohesion: 0.13
Nodes (28): best_live(), confusion(), episodes(), event_table(), identity_summary(), keep_rows(), load_all(), nominal_slices() (+20 more)

### Community 33 - "Community 33"
Cohesion: 0.13
Nodes (21): ActivityClass, build_catalog(), MetabolicRates, rates_for(), MET -> O2 consumption, CO2 / vapour / heat production.  Activity table from BVAD, Rates for a schedule block. A block-level ``met`` rescales the class's latent/se, resolve_activity(), NPC as a metabolic state machine: no pathfinding, a daily schedule of (module, a (+13 more)

### Community 34 - "Community 34"
Cohesion: 0.13
Nodes (18): CO2Scrubber, Dehumidifier, _DehumParams, _Hysteresis, O2Generator, _O2GenParams, _PressureParams, PressureRegulator (+10 more)

### Community 35 - "Community 35"
Cohesion: 0.18
Nodes (24): DataFrame, CrewConfig, EnvironmentProfile, FaultsConfig, Fault / emergency injection, declarative.  Categories (``FaultSpec.category``):, LayoutConfig, Return a copy where every ``SensorSet`` has become plain ``SensorSpec`` entries., MonitorConfig (+16 more)

### Community 36 - "Community 36"
Cohesion: 0.19
Nodes (13): ActionSpec, Playbook executor: turns confirmed emergencies into actions, ISS style.  * ``aut, The emergency is about another module than the one its playbook ran for (the lea, Run one step for ``em`` (a playbook step, or an ``action`` step of a procedure):, ``pending`` (waiting for a human), ``executed``, ``blocked`` (the guard or an un, Close every closable hatch of a module, each one through the guard (the ones alr, Responder, PendingAction (+5 more)

### Community 37 - "Community 37"
Cohesion: 0.12
Nodes (17): ALERT_TONE, EmergencyProtocol(), Header(), LiveProcedure(), PreviewProcedure(), KIND_LABEL, ProtocolsDialog, seenLines() (+9 more)

### Community 38 - "Community 38"
Cohesion: 0.10
Nodes (23): ResponsePanel(), anomalyTitle, causeText(), CDRA, FAN, GROUP_TITLE, humanEvidence, IT (+15 more)

### Community 39 - "Community 39"
Cohesion: 0.17
Nodes (25): calibrate(), class_index(), combine(), count_alarms(), event_counts(), feature_names(), fit_model(), fit_regressor() (+17 more)

### Community 40 - "Community 40"
Cohesion: 0.11
Nodes (10): _cmd(), test_a_visitor_cannot_inject_poisoned_fault_params(), test_a_warm_up_that_is_served_reports_progress_and_refuses_commands(), test_ack_step_closes_a_procedure_step_from_the_ui(), test_bad_messages_are_replies_not_crashes(), test_commands_drive_the_engine(), test_frame_carries_the_events_of_every_skipped_tick(), test_pause_speed_and_reset() (+2 more)

### Community 41 - "Community 41"
Cohesion: 0.09
Nodes (21): compilerOptions, allowArbitraryExtensions, allowImportingTsExtensions, erasableSyntaxOnly, jsx, lib, module, moduleDetection (+13 more)

### Community 42 - "Community 42"
Cohesion: 0.13
Nodes (14): ALARMS, clock(), NOT_A_PLACE, SPEED_OPTIONS, SPEEDS, ALL, CREW_SCENARIOS, eventName (+6 more)

### Community 43 - "Community 43"
Cohesion: 0.09
Nodes (20): devDependencies, turbo, name, packageManager, private, scripts, build, dev (+12 more)

### Community 44 - "Community 44"
Cohesion: 0.10
Nodes (11): crew_sensor_map(), ``{sensor id: (npc id, metric)}`` of the wearable sensors of a layout (``SensorS, The crew dataset: the job list of ``tools/ml/crew_plan.yaml`` (the same on every, Online = offline: ``crew.parquet`` of a short run on the test habitat holds what, The trap: one unknown module drops the whole process, so every name is checked a, Checked with the ``SimClock`` of the engine, not with the arithmetic of the plan, test_every_module_npc_and_file_of_every_job_exists(), test_the_crew_extractor_reads_the_context_on_synthetic_ticks() (+3 more)

### Community 45 - "Community 45"
Cohesion: 0.11
Nodes (17): aliases, components, hooks, lib, ui, utils, iconLibrary, rsc (+9 more)

### Community 46 - "Community 46"
Cohesion: 0.12
Nodes (16): compilerOptions, allowImportingTsExtensions, erasableSyntaxOnly, lib, module, moduleDetection, noEmit, noFallthroughCasesInSwitch (+8 more)

### Community 47 - "Community 47"
Cohesion: 0.15
Nodes (13): AnomalyDetector, _AnomalyParams, load_model(), Stage A of the ML monitor: "is something abnormal here?", learned from NOMINAL d, Stage A: a ``PcaModel`` over the SENSED samples of one subsystem, evaluated ever, The system itself changed something (a repair, a command to an actuator: ``Monit, describe(), Feature extraction for the ML monitor: ONE implementation used online (the detec (+5 more)

### Community 48 - "Community 48"
Cohesion: 0.18
Nodes (15): alarms(), main(), Sweep the decision threshold (and the confirmation time) of a trained stage-B mo, label -> time of the first confirmed alarm of the run (every family, the best no, The table threshold -> false alarms per day / recall of every live class of the, sweep_medical(), feature_columns(), labelled() (+7 more)

### Community 49 - "Community 49"
Cohesion: 0.19
Nodes (15): spo2_from_pio2(), _capacity(), CFKPerson, cohb_equilibrium(), cohb_step(), effective_pio2(), pio2_from_spo2(), Carbon monoxide uptake: the Coburn-Forster-Kane (CFK) model of carboxyhaemoglobi (+7 more)

### Community 50 - "Community 50"
Cohesion: 0.28
Nodes (7): HumanModel, Alveolar ventilation (STPD) from the CO2 output; an unconscious / dead subject b, Ornstein-Uhlenbeck noise on hr / spo2 / resp_rate (state in ``mine`` as ``var_*`, Vitals are zero (hr, resp, spo2, hrv); skin and core temperature relax to the ro, ModuleState, NPCState, VitalsUpdate

### Community 51 - "Community 51"
Cohesion: 0.12
Nodes (10): Protocol, ControlAPI, What a UI (or any outside caller) can ask of a running simulation.  This is th, Cause an event (same ``FaultSpec`` as in a scenario). Returns it as scheduled., Approve a pending ``confirm`` action; it executes on the next tick., Reject a pending action (it is discarded, whatever its ``on_timeout``)., Manual alarm, as a crew member can on the ISS. Returns the emergency id., Close the active step of a crew procedure (``tick.procedures``): "done" for an i (+2 more)

### Community 52 - "Community 52"
Cohesion: 0.36
Nodes (15): _engine(), _gathered(), _hurt(), _leak(), test_command_passes_down_the_succession_when_the_commander_is_incapacitated(), test_crew_leaves_the_leaking_module_and_gathers_at_the_safe_haven(), test_leak_in_the_hub_sends_the_crew_into_the_escape_vehicle_which_is_then_sealed(), test_low_tres_triggers_evacuation() (+7 more)

### Community 53 - "Community 53"
Cohesion: 0.18
Nodes (8): Command line: ``ares3 run scenarios/nominal.yaml -o output/run1 --days 2``., _run(), _serve(), _validate(), DatasetWriter, Chunked dataset writer: bounded memory for unbounded runs.  Output layout::, Namespace, Namespace

### Community 54 - "Community 54"
Cohesion: 0.22
Nodes (10): EcgStrip, Beat, clamp(), EcgInput, EcgPerson, EcgSynth, ecgTraits, gauss() (+2 more)

### Community 55 - "Community 55"
Cohesion: 0.21
Nodes (10): PcaModel, A fitted subsystem model (plain numpy, picklable). ``columns`` are the feature n, z-scores, limited to +-``Z_CLIP``: a feature that never moved in the training da, (T2, SPE) divided by their limits, for one row or a matrix of rows., Per-feature share of the anomaly: the squared residual (what breaks the correlat, (the ``top`` contributions as phrases, sensor of the largest): ["usl_ppCO2_a: sl, ndarray, Observation (+2 more)

### Community 56 - "Community 56"
Cohesion: 0.13
Nodes (6): CrewRun, ``features.parquet``: the station features (the stage B input), one row per minu, _cols(), slice, DataFrame, DataFrame

### Community 57 - "Community 57"
Cohesion: 0.20
Nodes (15): fit_group(), group_keys(), load_runs(), main(), parse_seeds(), provenance(), Train the stage-A anomaly detectors (one PCA per subsystem of ``groups.yaml``) o, max(T2, SPE) / limit for every row of a feature dataset. (+7 more)

### Community 58 - "Community 58"
Cohesion: 0.16
Nodes (13): _leak(), _obs(), Loss of cabin air, graded like the ISS does it (rapid / fast / slow leak, reserv, The leak flow is proportional to the pressure, so near vacuum the rate falls und, The window still holds the dip (a neighbour of an isolated module): with ``recen, Two modules fall at almost the same rate (shared air); the one that lost more pr, Sensed pressure with the probe's noise (0.05 kPa): a flat 2.5 h, then a fall at, test_a_fall_that_has_stopped_is_not_a_leak_when_recent_s_is_set() (+5 more)

### Community 59 - "Community 59"
Cohesion: 0.28
Nodes (15): _crew(), _ctx(), _fires(), _make(), _obs(), Rule detectors that double as features of the ML monitor: stuck / noisy sensor,, Seconds at which the detector fired. ``stream(t) -> list[Observation]``., Modules joined by open hatches are at the same pressure: the other three say whi (+7 more)

### Community 60 - "Community 60"
Cohesion: 0.33
Nodes (15): _bare(), _engine(), _fire(), _hab(), Station without the monitoring system: pure physics., test_extinguisher_puts_the_fire_out_and_everything_is_restored(), test_fire_dies_with_its_fuel_and_in_thin_air(), test_fire_in_the_hub_sends_the_crew_into_the_escape_vehicle() (+7 more)

### Community 61 - "Community 61"
Cohesion: 0.21
Nodes (13): DiagnoserModel, _Clf, _model(), CrewRun, Path, The medical family of the diagnoser on the crew dataset: the decision rule with, _run(), test_a_class_that_is_not_live_is_ignored_even_when_it_is_the_most_likely() (+5 more)

### Community 62 - "Community 62"
Cohesion: 0.18
Nodes (13): main(), Online = offline for the crew stage A: run a nominal scenario with the test moni, ema(), Exponential mean of a series sampled every ``every_s`` seconds, starting at its, wilson(), alarms(), decisions(), flag_scores() (+5 more)

### Community 63 - "Community 63"
Cohesion: 0.17
Nodes (15): check_identity(), fallback_visible(), find_twin(), is_training_run(), platform_of(), prepare(), Prepared, Without a twin: the start + ``ramp_s`` (+ 1 h for the dehydration, which has no (+7 more)

### Community 64 - "Community 64"
Cohesion: 0.31
Nodes (11): BaselineModel, BaselineParams, HumanParams, ProfileModel, ProfileParams, PLACEHOLDER - awaiting review by Luca (bioengineer). Baseline model + optional p, StepContext, ModuleState (+3 more)

### Community 65 - "Community 65"
Cohesion: 0.19
Nodes (14): alveolar_ventilation_stpd_ml_min(), VA from the CO2 output: VA(BTPS) = 0.863 * VCO2 / FACO2, converted to STPD for t, _co_source(), _eq(), _exposed(), The station with a CO source in the hub; by default nobody reacts, so the exposu, test_a_control_without_co_keeps_its_resting_cohb(), test_cfk_kinetics_slow_rise_and_elimination_half_time_in_the_reported_range() (+6 more)

### Community 66 - "Community 66"
Cohesion: 0.29
Nodes (7): The leak search (core/leaksearch.py) on a made-up station: a hub with a cabin th, Pressures that follow the hatches: the modules joined by open hatches share one, _Station, test_a_hatch_on_the_crews_way_to_the_vehicle_stays_open_and_is_cut_in_a_second_round(), test_a_hatch_that_does_not_close_does_not_hang_the_search(), test_a_leak_in_the_hub_seals_the_hub_with_the_cabin_that_cannot_be_closed(), test_every_hatch_is_closed_at_once_and_one_look_finds_the_module_that_keeps_falling()

### Community 67 - "Community 67"
Cohesion: 0.29
Nodes (14): _em(), _engine(), _fire(), _log(), F4: the ``power`` action (cut the supply of a module) and ``sensor substitute``, _responder(), test_a_faulty_sensor_is_replaced_by_its_redundant_one_and_back_when_the_emergency_clears(), test_a_module_left_dark_gets_its_power_back_when_nobody_answers() (+6 more)

### Community 68 - "Community 68"
Cohesion: 0.31
Nodes (14): _eng_with_leak(), _hatch(), _leak(), The leak search finds the hole in another module than the one first blamed: the, Step until ``cond(result)`` is true; returns every event seen so far., _run_until(), test_anyone_can_approve(), test_anyone_can_reject_and_the_step_does_not_come_back() (+6 more)

### Community 69 - "Community 69"
Cohesion: 0.18
Nodes (10): AlarmEvent, AlarmRule, Running mean over ``window_s``. A window longer than an hour keeps at most ~3600, _Window, module_metric(), T [degC], RH [%], ppCO2 [mmHg], pO2 [kPa], PIO2 [mmHg], P [kPa]., T [degC], RH [%], ppCO2 [mmHg], pO2 [kPa], PIO2 [mmHg], P [kPa], CO [ppm], smoke, AlarmEvent (+2 more)

### Community 70 - "Community 70"
Cohesion: 0.26
Nodes (12): _detector(), model_path(), Stage A: a PCA trained on nominal features flags a sensor that stops following i, The features look 6 h back: the fault and the step of its repair stay in them fo, Three sensors of one place: a shared slow signal, their own noise; from ``fault_, _rows(), _run(), _stream() (+4 more)

### Community 71 - "Community 71"
Cohesion: 0.19
Nodes (12): _leak(), One track per crew member: when they walk from one module to another the emergen, Every hatch the search closes makes a new group of modules, each with the dip st, test_a_medical_emergency_follows_the_person_instead_of_restarting_in_each_module(), test_alert_class_lookup_prefers_the_most_specific_key(), test_group_by_connected_keeps_a_leak_in_the_module_that_falls_fastest(), test_injected_leak_is_detected_confirmed_with_tres_and_cleared(), test_leak_goes_passive_alert_reaction_passive() (+4 more)

### Community 72 - "Community 72"
Cohesion: 0.44
Nodes (13): _engine(), _proc(), Crew procedures: steps of every kind, branching, who closes them, and the outcom, _status(), _step(), test_a_check_passes_on_sensed_values_and_fails_after_its_time_with_a_branch(), test_a_finished_checklist_is_not_started_again_while_the_emergency_stays_open(), test_a_question_branches_on_the_answer() (+5 more)

### Community 73 - "Community 73"
Cohesion: 0.24
Nodes (11): _drive(), _em(), _load(), _obs(), _procedures(), Medical crew procedures (scenarios/monitor_placeholder.yaml): every cause the mo, Walk the procedure of ``cause``: the crew closes every instruction / question (t, _runner() (+3 more)

### Community 74 - "Community 74"
Cohesion: 0.23
Nodes (11): 1 N1, 2 N2, 3 N3, 5 REM. Fixed template: N1, N2, N3, N2, REM in each 90 min cycl, sleep_stage(), _run(), test_af_spo2_wanders_between_91_and_94(), test_atrial_fibrillation_makes_the_rr_series_irregular(), test_dead_rows_are_labelled_dead(), test_decompression_is_survivable_unless_death_is_enabled(), test_decompression_starts_from_the_briefs_vitals_and_death_is_zero() (+3 more)

### Community 75 - "Community 75"
Cohesion: 0.17
Nodes (11): entryPoints, excludeExternals, excludeInternal, excludePrivate, name, navigation, includeCategories, includeGroups (+3 more)

### Community 76 - "Community 76"
Cohesion: 0.23
Nodes (9): Event, episodes(), event_scores(), EventScores, _overlaps(), Event-based metrics for the alert model, as in the ESA anomaly benchmark (ESA-AD, (start, confirmation time) of every stretch of ``over`` (a boolean per row) that, Score a list of alarms (start, confirmation) against the real events (start, end (+1 more)

### Community 77 - "Community 77"
Cohesion: 0.24
Nodes (9): CELL, CellId, cellOffset, CELLS, SPOTS, TRIGGER, U, V (+1 more)

### Community 78 - "Community 78"
Cohesion: 0.20
Nodes (11): _fault(), The full monitor on the ISS station (rules + ML + procedures): quiet on a nomina, The monitor keeps the cause of the detector listed first. The crew baseline name, 4 h: past the 3 h the ML needs to be ready, so the anomaly detectors really judg, The fire is the smoke rule's. The ML's fire class, alone (3-day runs: a slow CO, station_scenario(), test_a_diagnosis_that_names_the_cause_replaces_the_crew_baseline_and_a_rule_still_wins(), test_a_fire_seen_only_by_the_ml_opens_a_caution_not_the_fire_playbook() (+3 more)

### Community 79 - "Community 79"
Cohesion: 0.22
Nodes (9): AlertClass, ClassifierConfig, DiagnosisClass, Debounce: an emergency is ``confirmed`` after ``confirm_s`` of continuous signal, What a diagnosed class (a label of the fault catalog) becomes in the monitor: a, _engine(), Stage B plumbing: a ``diagnosis`` detector names the fault, the config table say, test_a_diagnosed_class_opens_the_emergency_the_table_says_with_its_own_timing() (+1 more)

### Community 80 - "Community 80"
Cohesion: 0.25
Nodes (10): candidates(), _fault(), _fmt(), main(), probe_one(), Probe of the exposures of the crew dataset: which sources take the TRUE air of t, ``{name: {"job": ..., "start_tod_h": ..., "modules": [...] | None, "skip": [...], Run one candidate; returns ``(name, rows)`` with a row ``[max ppCO2, max COHb, m (+2 more)

### Community 81 - "Community 81"
Cohesion: 0.20
Nodes (10): 120+ sensors from a handful of rules: the layout is data, the engine does not ca, _rows(), test_closed_system_conserves_every_species(), test_emergency_labels_follow_the_fault_window(), test_environment_can_be_swapped_without_touching_the_layout(), test_export_chunks_and_manifest(), test_metabolism_reproduces_bvad_at_reference_mass(), test_nominal_hour_has_no_alarm_or_label() (+2 more)

### Community 82 - "Community 82"
Cohesion: 0.29
Nodes (8): _jobs(), Path, The dataset generator runs independent simulations in parallel and must not chan, Four different jobs: another seed, another fault, the fault-free run. The fault, test_fault_overrides_reach_the_engine(), test_job_ids_are_unique_and_stable(), test_resume_skips_what_is_written(), test_same_jobs_give_the_same_rows_with_1_and_4_workers()

### Community 83 - "Community 83"
Cohesion: 0.33
Nodes (5): DiagnoserModel, The rule of the live detector on a MATRIX of probabilities (rows x ``classes_``, family -> (most likely non-nominal class, its probability); the probability is o, (phrases of the ``top`` features that are far from nominal and in the signature, ndarray

### Community 84 - "Community 84"
Cohesion: 0.27
Nodes (9): _log_interp(), _pio2_at_ft(), PLACEHOLDER - awaiting review by Luca (bioengineer). A crew member as an organis, PIO2 (mmHg) breathing air at a standard-atmosphere altitude (used only to place, Space motion sickness over the mission day: onset within hours, plateau to day 2, _sms_profile(), tloc_co2_s(), tuc_hypoxia_s() (+1 more)

### Community 85 - "Community 85"
Cohesion: 0.33
Nodes (9): The feature extractor is shared by the online detector and the dataset generator, Pushing the same stream tick by tick or with a sensor split in two pushes gives, _run(), _stat(), test_a_ramp_shows_in_the_slopes(), test_a_stuck_sensor_has_no_noise_and_a_silent_one_no_samples(), test_chunking_does_not_change_the_row(), test_noise_count_and_level_independence() (+1 more)

### Community 87 - "Community 87"
Cohesion: 0.54
Nodes (4): ModuleState, NPCState, StepContext, VitalsUpdate

### Community 88 - "Community 88"
Cohesion: 0.64
Nodes (7): _engine(), _fire(), test_a_fire_the_extinguisher_cannot_put_out_sends_everyone_to_the_vehicle(), test_an_extinguished_fire_does_not_trigger_the_evacuation(), test_the_crew_comes_back_from_the_vehicle_after_the_all_clear(), test_the_engineer_repairs_the_scrubber_and_goes_back_to_work(), _until()

### Community 89 - "Community 89"
Cohesion: 0.29
Nodes (7): Dashboard (Vite/React), dashboard index.html, Dashboard Vite template README, Third Party Notices, BodyHologram Component, gganatogram GPL-2 anatomy data, VitalsSource and VitalsAdapter Interfaces

### Community 90 - "Community 90"
Cohesion: 0.29
Nodes (6): ignoreIssues, src/telemetry/index.ts, src/telemetry/types.ts, src/telemetry/websocket.ts, project, $schema

### Community 91 - "Community 91"
Cohesion: 0.38
Nodes (5): The last ``n_bins`` CLOSED bins, oldest first., Feature vector at ``t_s`` (call after the ``push`` of that tick); NaN where a ke, Least-squares slope (per bin) of each row of ``y``, ignoring NaN; NaN where fewe, _slope(), ndarray

### Community 92 - "Community 92"
Cohesion: 0.48
Nodes (5): _leak(), test_inject_does_not_edit_the_scenario(), test_inject_rejects_unknown_target_and_duplicate_id(), test_inject_starts_now_and_labels_rows(), test_stop_event_ends_it()

### Community 94 - "Community 94"
Cohesion: 0.33
Nodes (5): description, name, private, scripts, dev

### Community 95 - "Community 95"
Cohesion: 0.33
Nodes (5): plugins, rules, react/only-export-components, react/rules-of-hooks, $schema

### Community 96 - "Community 96"
Cohesion: 0.33
Nodes (5): compilerOptions, paths, files, @/*, references

### Community 98 - "Community 98"
Cohesion: 0.33
Nodes (5): b_alarms(), fmt(), The test of the crew models, opened ONCE with the models frozen: the medical fam, The alarms of the medical family on one run (every live class, the tuned thresho, ValRun

### Community 99 - "Community 99"
Cohesion: 0.40
Nodes (4): Plugin resolution. ``kind`` in YAML is either ``"package.module:ClassName"`` (an, register(), resolve(), T

### Community 100 - "Community 100"
Cohesion: 0.50
Nodes (4): _imports(), Path, Layering: plugin authors must be able to work against the SDK alone, and nothing, test_layering()

### Community 103 - "Community 103"
Cohesion: 0.50
Nodes (3): main(), Namespace, A stand-in for the dashboard: connects to ``ares3 serve``, injects a fault of th

### Community 104 - "Community 104"
Cohesion: 0.67
Nodes (3): Anomaly Labelling (label_row), Chunked Parquet/CSV Export, Output Format (long/wide parquet, manifest)

## Knowledge Gaps
- **235 isolated node(s):** `$schema`, `plugins`, `react/rules-of-hooks`, `react/only-export-components`, `name` (+230 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **9 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Engine` connect `Community 0` to `Community 1`, `Community 7`, `Community 8`, `Community 9`, `Community 12`, `Community 17`, `Community 19`, `Community 22`, `Community 29`, `Community 30`, `Community 35`, `Community 36`, `Community 44`, `Community 52`, `Community 53`, `Community 58`, `Community 60`, `Community 62`, `Community 65`, `Community 67`, `Community 68`, `Community 71`, `Community 72`, `Community 74`, `Community 78`, `Community 79`, `Community 80`, `Community 81`, `Community 88`, `Community 92`, `Community 93`?**
  _High betweenness centrality (0.197) - this node is a cross-community bridge._
- **Why does `FeatureExtractor` connect `Community 31` to `Community 70`, `Community 12`, `Community 47`, `Community 83`, `Community 23`, `Community 85`, `Community 55`, `Community 91`?**
  _High betweenness centrality (0.063) - this node is a cross-community bridge._
- **Why does `load_scenario()` connect `Community 22` to `Community 65`, `Community 35`, `Community 74`, `Community 12`, `Community 13`, `Community 78`, `Community 48`, `Community 81`, `Community 18`, `Community 19`, `Community 53`, `Community 57`, `Community 60`?**
  _High betweenness centrality (0.062) - this node is a cross-community bridge._
- **Are the 100 inferred relationships involving `Engine` (e.g. with `_run()` and `_validate()`) actually correct?**
  _`Engine` has 100 INFERRED edges - model-reasoned connections that need verification._
- **Are the 59 inferred relationships involving `Observation` (e.g. with `Engine` and `StepResult`) actually correct?**
  _`Observation` has 59 INFERRED edges - model-reasoned connections that need verification._
- **Are the 59 inferred relationships involving `MonitorEvent` (e.g. with `ActionSpec` and `Engine`) actually correct?**
  _`MonitorEvent` has 59 INFERRED edges - model-reasoned connections that need verification._
- **Are the 43 inferred relationships involving `StepContext` (e.g. with `Engine` and `StepResult`) actually correct?**
  _`StepContext` has 43 INFERRED edges - model-reasoned connections that need verification._