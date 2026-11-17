"""The full monitor on the ISS station (rules + ML + procedures): quiet on a nominal run, and the F4 reactions end to end."""

import pytest

from ares3.core.engine import Engine
from ares3.schemas.faults import FaultSpec
from ares3.schemas.scenario import load_scenario
from conftest import SCENARIOS


@pytest.fixture(scope="module")
def station_scenario():
    return load_scenario(SCENARIOS / "station" / "nominal.yaml")


def _fault(fid, ftype, targets, **params):
    return FaultSpec(id=fid, type=ftype, targets=targets, start_s=0, params=params, anomaly_type=ftype, priority=5)


def test_nominal_station_stays_passive_with_every_detector_running(station_scenario):
    """4 h: past the 3 h the ML needs to be ready, so the anomaly detectors really judged for an hour."""
    eng = Engine(station_scenario)
    modes, events, ml = set(), [], {}
    for res in eng.run(4 * 3600 + 600):
        modes.add(res.tick.monitor_mode)
        events += [e for e in res.tick.monitor_events if e.kind != "mode_changed"]
        ml = res.tick.ml or ml
    assert modes == {"passive"} and not events
    assert set(ml) >= {"ml_atmosphere_co2", "ml_thermal_humidity"} and max(ml.values()) < 1.0  # scored, below their limits


def test_a_stuck_sensor_is_found_proposed_a_substitute_and_the_control_loops_read_it(station_scenario):
    eng = Engine(station_scenario)
    for _ in eng.run(4500):  # the noise baseline of each sensor is learned in the first 70 minutes
        pass
    eng.inject(_fault("stuck_co2", "stuck", ["nod2_ppCO2_a"]))
    pending = None
    for res in eng.run(3600):
        pending = next((p for p in res.tick.pending_actions if p.action.kind == "sensor"), None)
        if pending:
            break
    assert pending, "the stuck sensor was never found"
    assert (pending.action.target, pending.action.value_id) == ("nod2_ppCO2_a", "nod2_ppCO2_b")
    em = next(e for e in res.tick.emergencies if e.kind == "sensor_fault")
    assert em.subject == "nod2_ppCO2_a" and em.alert_class == "caution"
    eng.approve_action(pending.action.id, by="eng")
    for _ in eng.run(5):
        pass
    assert eng._ctx(eng._last_tick, {}).reading("nod2_ppCO2_a") == eng._readings["nod2_ppCO2_b"].value  # a controller would read b
    assert any(p.procedure_id == "sensor_check" and p.subject == "nod2_ppCO2_a" for p in res.tick.procedures)  # the checklist runs next to the playbook


def test_fire_cuts_the_power_of_an_ordinary_module_at_once_and_asks_before_a_vital_one(station_scenario):
    eng = Engine(station_scenario)
    for _ in eng.run(60):
        pass
    eng.inject(_fault("fire_col", "fire", ["COL"], heat_w=300.0))
    for res in eng.run(240):
        if "COL" in res.tick.powered_off:
            break
    assert res.tick.powered_off == ("COL",)

    eng = Engine(station_scenario)
    for _ in eng.run(60):
        pass
    eng.inject(_fault("fire_usl", "fire", ["USL"], heat_w=300.0, extinguishable=False))
    proposal = None
    for res in eng.run(240):
        proposal = next((p for p in res.tick.pending_actions if p.action.kind == "power"), None)
        if proposal:
            break
    assert proposal and proposal.action.target == "USL" and proposal.on_timeout == "execute" and not res.tick.powered_off
    for res in eng.run(80):  # nobody answers: the life-saving step runs on its timeout
        if res.tick.powered_off:
            break
    assert res.tick.powered_off == ("USL",)


def test_a_fire_seen_only_by_the_ml_opens_a_caution_not_the_fire_playbook(station_scenario):
    """The fire is the smoke rule's. The ML's fire class, alone (3-day runs: a slow CO source, a pressure rising behind a stuck valve,
    with no smoke at all), opened CRITICAL fires that cut the power of a module and discharged an extinguisher. Now it is an anomaly:
    the crew is told what the ML sees, nothing irreversible runs."""
    from types import SimpleNamespace

    from ares3.core.monitor import Monitor
    from ares3.core.responder import Responder
    from ares3.sdk import BaseDetector, Signal

    class Diagnosis(BaseDetector):
        def detect(self, ctx, observations):
            return [Signal(detector_id="ml_diagnosis", emergency="anomaly", module_id="CQ1", severity="warning", value=1.0,
                           cause="incendio", detail="incendio (100%): Fire: smoke, carbon monoxide and a local rise of temperature")]

    cfg = station_scenario.monitor
    mon = Monitor(cfg, [m.id for m in station_scenario.layout.modules], 1)
    mon.detectors = [Diagnosis.from_config("ml_diagnosis", {}, None, metric=None, targets=[])]
    resp = Responder(cfg.playbooks, {a.id for a in station_scenario.layout.actuators},
                     {frozenset((h.a, h.b)) for h in station_scenario.layout.hatches}, lambda a, **kw: None,
                     {m.id for m in station_scenario.layout.modules})
    acts, kinds = [], set()
    for t in range(120):
        em, _ = mon.step(SimpleNamespace(tick=SimpleNamespace(t_sim_s=float(t), hatches=(), npcs={})), [])
        kinds |= {(e.kind, e.cause, e.alert_class) for e in em}
        acts += resp.step(float(t), em)[0]
    assert kinds == {("anomaly", "incendio", "caution")}
    assert not acts and mon.mode == "alert"  # no fans off, no power cut, no extinguisher: the crew looks


def test_a_diagnosis_that_names_the_cause_replaces_the_crew_baseline_and_a_rule_still_wins(station_scenario):
    """The monitor keeps the cause of the detector listed first. The crew baseline names none ("out of their own baseline"), so it
    is listed after the diagnosis: before, it came first and an atrial fibrillation stayed `crew_baseline` for ever. A rule that names
    a cause (SpO2 -> hypoxia) is still listed before both."""
    from types import SimpleNamespace

    from ares3.core.monitor import Monitor
    from ares3.sdk import BaseDetector, Signal

    class Fake(BaseDetector):
        since = 0

        def detect(self, ctx, observations):
            if ctx.tick.t_sim_s < self.since:
                return []
            kind = "anomaly" if self.id == "ml_diagnosis" else "medical"  # the diagnoser's signal; the table says what it opens
            cause = {"ml_crew_slow": "crew_baseline", "ml_diagnosis": "atrial_fibrillation_suspected"}.get(self.id)
            return [Signal(detector_id=self.id, emergency=kind, module_id="USL", severity="warning", subject="eng", value=1.0, cause=cause)]

    fakes = {i: Fake.from_config(i, {}, None, metric=None, targets=[]) for i in ("low_spo2", "ml_diagnosis", "ml_crew_slow")}
    fakes["ml_diagnosis"].since, fakes["low_spo2"].since = 100, 200
    mon = Monitor(station_scenario.monitor, [m.id for m in station_scenario.layout.modules], 1, ["eng"])
    mon.detectors = list(fakes.values())
    causes = {}
    for t in range(260):
        em, _ = mon.step(SimpleNamespace(tick=SimpleNamespace(t_sim_s=float(t), hatches=(), npcs={})), [])
        causes[t] = next(e.cause for e in em if e.kind == "medical")
    assert causes[50] == "crew_baseline"
    assert causes[150] == "atrial_fibrillation_suspected"  # the diagnosis names it
    assert causes[250] == "hypoxia"  # a rule that names a cause wins over the ML
