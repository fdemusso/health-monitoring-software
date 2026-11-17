"""What the crew does with a leak the search has sealed (core/leakrecovery.py): a volunteer offers to patch it, the crew answers on screen;
refused, the station goes on without the module, or evacuates when the closed module cuts someone off from the return vehicle."""

from types import SimpleNamespace

import pytest

from ares3.core.engine import Engine
from ares3.core.leakrecovery import SETTLE_TICKS, LeakRecovery
from ares3.core.npc import NPC
from ares3.schemas.crew import ActivityBlock
from ares3.schemas.faults import FaultSpec
from ares3.schemas.monitor import CrewResponseConfig
from ares3.schemas.scenario import load_scenario
from ares3.sdk.types import HatchState
from conftest import SCENARIOS

CFG = CrewResponseConfig(roles={}, succession=[], repair_breach_s=100.0, repair_toxic_s=100.0, repair_offer_s=200.0)
# a chain A - HUB - B, a vehicle on the hub and a lab next to A
HATCHES = [("A", "HUB"), ("HUB", "B"), ("HUB", "boat"), ("A", "LAB")]
LOCATED = ("em1", "A", frozenset({"A"}))


class _Responder:
    """Just what the recovery uses of the Responder: it proposes, it says how the request ended, it can withdraw it."""

    def __init__(self):
        self.proposed, self.rejected, self.state = [], [], "pending"

    def propose(self, t, emergency_id, kind, target, command, *, value_id=None, reason="", confirm_s=300.0, events):
        self.proposed.append(SimpleNamespace(kind=kind, target=target, value_id=value_id, reason=reason, confirm_s=confirm_s))
        return "a1"

    def outcome(self, action_id):
        return self.state

    def reject(self, action_id, by):
        self.rejected.append(action_id)


def _tick(where, open_hatches=(), pio2=140.0, emergency_state="confirmed", health=0.0, co=0.0, kind="depressurization"):
    """``where``: crew id -> module; ``open_hatches``: the hatches that are open (the vehicle's is closed)."""
    npcs = {nid: SimpleNamespace(module_id=m, vitals={"health_state": health}) for nid, m in where.items()}
    mods = {m: SimpleNamespace(pio2_mmhg=pio2, co_ppm=co) for m in ("A", "HUB", "B", "LAB", "boat")}
    hatches = [HatchState(a=a, b=b, diffusion_coeff=0.1, open=frozenset((a, b)) in {frozenset(p) for p in open_hatches}, closable=True)
               for a, b in HATCHES]
    em = SimpleNamespace(id="em1", kind=kind, state=emergency_state)
    return SimpleNamespace(npcs=npcs, modules=mods, hatches=hatches, emergencies=(em,), dt_s=1.0)


def _recovery(seed=3):
    members = [SimpleNamespace(id=i) for i in ("cmd", "eng", "med", "bot")]
    return LeakRecovery(CFG, members, HATCHES, {"boat"}, seed)


def _settled(rec, tick, resp, t0=0.0):
    """Step until the hatches the search closed are in effect, answering nothing; what was decided on the way, all in one."""
    total = rec.step(t0, tick, LOCATED, resp)
    for k in range(1, SETTLE_TICKS + 2):
        out = rec.step(t0 + k, tick, None, resp)
        total.contain += out.contain
        total.open_hatches += out.open_hatches
        total.events += out.events
        total.evacuate = out.evacuate or total.evacuate
    return total


WHERE = {"cmd": "HUB", "eng": "HUB", "med": "B", "bot": "B"}
SEALED = (("HUB", "B"),)  # A is sealed (its hatches closed), the rest of the station is joined: the crew can reach the vehicle


def test_a_random_member_offers_to_repair_while_the_air_can_be_breathed():
    resp = _Responder()
    rec = _recovery()
    out = rec.step(0.0, _tick(WHERE, SEALED), LOCATED, resp)
    (req,) = resp.proposed
    assert req.kind == "repair" and req.target == "A" and req.value_id in WHERE and req.confirm_s == 200.0
    assert req.value_id in req.reason and "accept or refuse" in req.reason
    assert [e.kind for e in out.events] == ["crew_volunteers"]
    # the same seed picks the same volunteer, a different one can pick another
    again = _Responder()
    _recovery().step(0.0, _tick(WHERE, SEALED), LOCATED, again)
    assert again.proposed[0].value_id == req.value_id
    assert {r for s in range(12) for r in [_pick(s)]} - {req.value_id}


def _pick(seed):
    resp = _Responder()
    _recovery(seed).step(0.0, _tick(WHERE, SEALED), LOCATED, resp)
    return resp.proposed[0].value_id


def test_an_incapacitated_member_does_not_volunteer():
    resp = _Responder()
    tick = _tick(WHERE, SEALED)
    for nid in ("cmd", "eng", "med"):
        tick.npcs[nid].vitals["health_state"] = 3.0
    _recovery().step(0.0, tick, LOCATED, resp)
    assert resp.proposed[0].value_id == "bot"


def test_accepted_the_hatches_of_the_unit_open_and_the_volunteer_patches_the_leak():
    resp, rec = _Responder(), _recovery()
    rec.step(0.0, _tick(WHERE, SEALED), LOCATED, resp)
    volunteer = resp.proposed[0].value_id
    resp.state = "executed"
    out = rec.step(1.0, _tick(WHERE, SEALED), None, resp)
    assert out.open_hatches == [("A", "HUB"), ("A", "LAB")]  # only the hatches of the sealed unit
    assert out.orders[volunteer].module == "A" and not out.repairs
    inside = {**WHERE, volunteer: "A"}
    out = rec.step(2.0, _tick(inside, [*SEALED, ("A", "HUB")]), None, resp)
    assert [e.kind for e in out.events] == ["crew_repairing"] and not out.repairs
    assert not rec.step(50.0, _tick(inside), None, resp).repairs  # not yet: the patch takes repair_breach_s
    out = rec.step(103.0, _tick(inside), None, resp)
    assert out.repairs == ["A"] and not out.contain and out.evacuate is None
    assert rec.step(104.0, _tick(inside), None, resp).orders == {}  # over: the crew goes back to what it was doing


def test_the_repair_is_abandoned_when_the_volunteer_goes_down():
    resp, rec = _Responder(), _recovery()
    rec.step(0.0, _tick(WHERE, SEALED), LOCATED, resp)
    volunteer = resp.proposed[0].value_id
    resp.state = "executed"
    rec.step(1.0, _tick(WHERE, SEALED), None, resp)
    down = _tick({**WHERE, volunteer: "A"}, health=3.0)
    out = rec.step(2.0, down, None, resp)
    assert not out.repairs and not out.orders and "abandoned" in out.events[0].message


@pytest.mark.parametrize("answer", ["dropped", "blocked"])
def test_refused_with_the_vehicle_in_reach_the_unit_stays_closed_and_the_schedules_move_next_door(answer):
    resp, rec = _Responder(), _recovery()
    rec.step(0.0, _tick(WHERE, SEALED), LOCATED, resp)
    resp.state = answer
    out = _settled(rec, _tick(WHERE, SEALED), resp, 1.0)
    assert out.contain == [(frozenset({"A"}), "HUB")]  # next door, never the return vehicle
    assert out.evacuate is None and not out.open_hatches
    assert [e.kind for e in out.events] == ["crew_contained"]


def test_no_answer_in_time_is_a_refusal_the_responder_drops_the_request():
    resp, rec = _Responder(), _recovery()
    rec.step(0.0, _tick(WHERE, SEALED), LOCATED, resp)
    resp.state = "dropped"  # the Responder's timeout (discard)
    out = _settled(rec, _tick(WHERE, SEALED), resp, 1.0)
    assert out.contain and "refused or nobody answered" in out.events[0].message


def test_air_too_thin_to_go_in_means_no_offer_and_the_module_is_left():
    resp, rec = _Responder(), _recovery()
    thin = _tick(WHERE, SEALED, pio2=80.0)
    out = _settled(rec, thin, resp)
    assert not resp.proposed and out.contain and "can no longer be breathed" in out.events[0].message


def test_the_offer_is_withdrawn_when_the_air_goes_while_the_crew_decides():
    resp, rec = _Responder(), _recovery()
    rec.step(0.0, _tick(WHERE, SEALED), LOCATED, resp)
    rec.step(1.0, _tick(WHERE, SEALED, pio2=80.0), None, resp)
    assert resp.rejected == ["a1"]
    resp.state = "dropped"
    out = _settled(rec, _tick(WHERE, SEALED, pio2=80.0), resp, 2.0)
    assert out.contain and "offer is withdrawn" in out.events[0].message


def test_accepted_too_late_the_air_is_gone():
    resp, rec = _Responder(), _recovery()
    rec.step(0.0, _tick(WHERE, SEALED), LOCATED, resp)
    resp.state = "executed"
    out = rec.step(1.0, _tick(WHERE, SEALED, pio2=80.0), None, resp)
    assert not out.open_hatches and not out.orders
    out = _settled(rec, _tick(WHERE, SEALED, pio2=80.0), resp, 2.0)
    assert out.contain and "too late" in out.events[0].message


def test_refused_with_the_vehicle_out_of_reach_every_hatch_opens_and_everybody_evacuates():
    """The closed unit is on the way: the crew behind it cannot reach the vehicle. Every closed hatch opens (the vehicle's own is left to the
    crew response), nothing is powered down and the schedules are not changed."""
    resp, rec = _Responder(), _recovery()
    where = {"cmd": "LAB", "eng": "HUB", "med": "B", "bot": "B"}  # LAB is behind A, which is sealed
    tick = _tick(where, SEALED)
    rec.step(0.0, tick, LOCATED, resp)
    resp.state = "dropped"
    out = _settled(rec, tick, resp, 1.0)
    assert out.evacuate and "cmd" in out.evacuate and not out.contain
    assert set(map(frozenset, out.open_hatches)) == {frozenset(p) for p in (("A", "HUB"), ("A", "LAB"))}  # HUB-B was already open


def test_a_leak_that_is_gone_before_anybody_answers_asks_for_nothing_more():
    resp, rec = _Responder(), _recovery()
    rec.step(0.0, _tick(WHERE, SEALED), LOCATED, resp)
    out = rec.step(5.0, _tick(WHERE, SEALED, emergency_state="cleared"), None, resp)
    assert not out.contain and out.evacuate is None and not out.events
    assert rec.step(6.0, _tick(WHERE, SEALED), None, resp).events == []  # and the case is closed


def test_a_search_that_was_already_offered_is_not_offered_again():
    resp, rec = _Responder(), _recovery()
    tick = _tick(WHERE, SEALED)
    rec.step(0.0, tick, LOCATED, resp)
    assert len(resp.proposed) == 1
    rec.step(2.0, _tick(WHERE, SEALED, emergency_state="cleared"), None, resp)
    rec.step(3.0, tick, LOCATED, resp)  # the same emergency located again
    assert len(resp.proposed) == 1


# ---- a release of CO ---------------------------------------------------------------------------------------------------
def _toxic(**kw):
    return _tick(WHERE, SEALED, kind="toxic", **{"co": 80.0, **kw})


def test_a_release_is_offered_with_a_mask_and_without_the_air_rule_of_a_leak():
    resp, rec = _Responder(), _recovery()
    rec.step(0.0, _toxic(pio2=50.0), LOCATED, resp)  # the air is thin: it does not matter, the mask is the PBA
    (req,) = resp.proposed
    assert req.kind == "repair" and req.target == "A" and "mask" in req.reason and "secure the source of the CO" in req.reason
    assert req.value_id in req.reason and "accept or refuse" in req.reason


def test_no_offer_when_the_co_is_already_under_the_alarm_limit():
    resp, rec = _Responder(), _recovery()
    out = rec.step(0.0, _toxic(co=20.0), LOCATED, resp)
    assert not resp.proposed and not out.events
    assert not _settled(rec, _toxic(co=20.0), resp, 1.0).contain  # and the case is closed: nothing is decided either


def test_the_release_offer_is_withdrawn_when_the_air_clears_while_the_crew_decides():
    resp, rec = _Responder(), _recovery()
    rec.step(0.0, _toxic(), LOCATED, resp)
    rec.step(1.0, _toxic(co=10.0), None, resp)
    assert resp.rejected == ["a1"]
    resp.state = "dropped"
    out = _settled(rec, _toxic(co=10.0), resp, 2.0)
    assert not out.contain and not out.events and out.evacuate is None  # nothing to answer for any more


def test_accepted_the_volunteer_works_in_a_mask_the_hatches_stay_closed_then_the_module_is_purged_and_reopened():
    resp, rec = _Responder(), _recovery()
    rec.step(0.0, _toxic(), LOCATED, resp)
    volunteer = resp.proposed[0].value_id
    resp.state = "executed"
    out = rec.step(1.0, _toxic(), None, resp)
    assert not out.open_hatches  # the CO must not spread
    assert out.orders[volunteer].module == "A" and out.masked == {volunteer}
    inside = {**WHERE, volunteer: "A"}
    out = rec.step(2.0, _tick(inside, SEALED, kind="toxic", co=80.0), None, resp)
    assert [e.kind for e in out.events] == ["crew_repairing"] and "mask" in out.events[0].message and out.masked == {volunteer}
    assert not rec.step(50.0, _tick(inside, SEALED, kind="toxic", co=60.0), None, resp).secures
    out = rec.step(103.0, _tick(inside, SEALED, kind="toxic", co=50.0), None, resp)
    assert out.secures == ["A"] and out.purge == ["A"] and volunteer not in out.masked and not out.open_hatches
    assert not rec.step(150.0, _tick(inside, SEALED, kind="toxic", co=30.0), None, resp).open_hatches  # purging: still too much CO
    out = rec.step(200.0, _tick(inside, SEALED, kind="toxic", co=5.0), None, resp)
    assert out.open_hatches == [("A", "HUB"), ("A", "LAB")] and [e.kind for e in out.events] == ["crew_repaired"]
    assert rec.step(201.0, _tick(inside, kind="toxic", co=5.0), None, resp).open_hatches == []  # done


def test_a_release_that_is_refused_keeps_the_module_closed_until_the_air_clears_and_powers_nothing_down():
    resp, rec = _Responder(), _recovery()
    rec.step(0.0, _toxic(), LOCATED, resp)
    resp.state = "dropped"
    out = _settled(rec, _toxic(), resp, 1.0)
    assert not out.contain and not out.open_hatches and out.evacuate is None  # the CO decays by itself: no module is written off
    assert [e.kind for e in out.events] == ["crew_contained"] and "until the air is clear" in out.events[0].message


def test_a_release_that_is_refused_with_the_vehicle_out_of_reach_evacuates_too():
    resp, rec = _Responder(), _recovery()
    tick = _tick({"cmd": "LAB", "eng": "HUB", "med": "B", "bot": "B"}, SEALED, kind="toxic", co=80.0)
    rec.step(0.0, tick, LOCATED, resp)
    resp.state = "dropped"
    out = _settled(rec, tick, resp, 1.0)
    assert out.evacuate and "cmd" in out.evacuate and not out.contain


def test_a_closed_unit_is_avoided_by_the_schedule(monkeypatch):
    monkeypatch.setattr("ares3.core.npc.rates_for", lambda *a, **k: None)
    npc = NPC.from_spec(SimpleNamespace(body_mass_kg=70.0, schedule=[ActivityBlock(from_h=0, to_h=24, activity="nominal", module="USL")]))
    npc.update(1.0, {}, 70.0, {"USL": "NOD1"})
    assert npc.block.module == "NOD1" and npc.block.activity == "nominal"
    npc.update(1.0, {}, 70.0)
    assert npc.block.module == "USL"


# ---- the whole station ------------------------------------------------------------------------------------------------
def _leak_in_usl():
    sc = load_scenario(SCENARIOS / "station" / "nominal.yaml")
    eng = Engine(sc)
    for _ in range(3600):  # a calm hour: the pressure windows hold a normal station
        eng.step()
    eng.inject(FaultSpec(id="hole", type="leak", targets=["USL"], start_s=0, params={"kpa_min": 4.0}, duration_s=3600))
    return eng


def _run(eng, answer, steps):
    events, requests, in_usl = [], [], 0
    for _ in range(steps):
        tick = eng.step().tick
        events += tick.monitor_events
        for pa in tick.pending_actions:
            if pa.action.kind == "repair" and pa.action.id not in requests:
                requests.append(pa.action.id)
                if answer == "accept":
                    eng.approve_action(pa.action.id, "ui")
                elif answer == "refuse":
                    eng.reject_action(pa.action.id, "ui")
        if tick.t_sim_s > 5400:  # long after the leak was found
            in_usl += sum(n.module_id == "USL" for n in tick.npcs.values())
    return tick, events, requests, in_usl


def test_station_the_crew_accepts_the_repair_the_leak_stops_and_the_emergency_ends():
    eng = _leak_in_usl()
    tick, events, requests, _ = _run(eng, "accept", 1700)
    kinds = [e.kind for e in events]
    assert len(requests) == 1 and "crew_volunteers" in kinds
    assert next(e for e in events if e.kind == "crew_repairing")
    assert any(e.kind == "crew_repaired" and "leak patched in USL" in e.message for e in events)
    assert not [f for f in eng.injector.active(eng.clock.t_s) if f.type == "leak"]  # the hole is closed
    assert any(e.kind == "emergency_cleared" and "depressurization" in e.message for e in events)
    assert tick.modules["USL"].pressure_kpa > 85.0  # the module was open to the station while they worked: it never fell to vacuum
    assert "USL" not in eng._avoid and all(h.open for h in tick.hatches if "USL" in (h.a, h.b))  # the hatches the search closed are open again


def test_station_the_crew_refuses_the_module_stays_closed_and_the_station_goes_on():
    eng = _leak_in_usl()
    tick, events, requests, in_usl = _run(eng, "refuse", 2400)
    kinds = [e.kind for e in events]
    assert len(requests) == 1 and "crew_contained" in kinds and "crew_evacuating" not in kinds
    assert any(e.kind == "emergency_cleared" and "closed off" in e.message for e in events)  # not held open for half an hour by the floor
    assert tick.monitor_mode == "passive"
    assert not [e for e in tick.emergencies if e.module_id == "USL"]  # a vacuum module raises no sensor fault, no anomaly
    assert in_usl == 0 and eng._avoid["USL"] in tick.modules
    assert all(not h.open for h in tick.hatches if "USL" in (h.a, h.b))  # still closed
    assert "USL" in eng._unpowered
    assert all(m.pressure_kpa > 95.0 for k, m in tick.modules.items() if k not in ("USL", "eva", "lifeboat"))


def test_station_nobody_answers_is_a_refusal():
    eng = _leak_in_usl()
    _, events, requests, _ = _run(eng, "silent", 1500)
    assert len(requests) == 1
    assert any(e.kind in ("action_expired_discarded", "action_rejected") and "repair" in e.message for e in events)
    assert any(e.kind == "crew_contained" for e in events)


def test_station_refused_and_cut_off_every_hatch_opens_and_the_crew_evacuates_to_the_lifeboat(monkeypatch):
    """The guard rarely lets the search cut the crew off, so the cut is made up here: the wiring is what is tested (the hatches open, the
    crew goes to the vehicle through them, the vehicle is sealed), the reachability rule has its own tests above."""
    monkeypatch.setattr(LeakRecovery, "_cut_off", lambda self, tick, capable: ["cmd"])
    eng = _leak_in_usl()
    tick, events, requests, _ = _run(eng, "refuse", 900)
    kinds = [e.kind for e in events]
    assert len(requests) == 1 and "crew_contained" not in kinds
    evac = next(e for e in events if e.kind == "crew_evacuating")
    assert "cmd cannot reach the return vehicle" in evac.message
    assert "crew_sealed" in kinds and {n.module_id for n in tick.npcs.values()} == {"lifeboat"}
    assert "USL" not in eng._avoid and "USL" not in eng._unpowered  # nothing is switched off: the crew goes through it
    assert all(h.open for h in tick.hatches if "lifeboat" not in (h.a, h.b) and h.closable)  # every hatch is open: only hatches
    assert tick.modules["lifeboat"].pressure_kpa > 95.0


# ---- a release of CO, the whole station ---------------------------------------------------------------------------------
def _co_in_usl():
    sc = load_scenario(SCENARIOS / "station" / "nominal.yaml")
    eng = Engine(sc)
    for _ in range(3600):
        eng.step()
    eng.inject(FaultSpec(id="co", type="co_source", targets=["USL"], start_s=0, params={"mol_s": 0.01}, duration_s=3600, anomaly_type="co_release"))
    return eng


def test_station_a_release_the_volunteer_in_a_mask_secures_it_the_module_is_purged_and_opened_again():
    eng = _co_in_usl()
    tick, events, requests, _ = _run(eng, "accept", 2400)
    kinds = [e.kind for e in events]
    assert len(requests) == 1 and "crew_volunteers" in kinds and "crew_contained" not in kinds
    assert any(e.kind == "crew_repairing" and "in a mask" in e.message for e in events)
    assert not [f for f in eng.injector.active(eng.clock.t_s) if f.type == "co_source"]  # the source is secured
    assert "USL" in eng.world.purge
    assert tick.modules["USL"].co_ppm < 12.0  # without the purge it would still be in the hundreds (tau 900 s)
    assert max(n.vitals["cohb_pct"] for n in tick.npcs.values()) < 2.0  # nobody breathed it: the volunteer was in the module for 300 s
    assert any(e.kind == "crew_repaired" and "hatches are open again" in e.message for e in events)
    assert all(h.open for h in tick.hatches if "USL" in (h.a, h.b))
    assert any(e.kind == "emergency_cleared" and "toxic" in e.message for e in events)


def test_station_a_release_that_is_refused_decays_by_itself_with_the_module_closed():
    eng = _co_in_usl()
    tick, events, requests, _ = _run(eng, "refuse", 900)
    kinds = [e.kind for e in events]
    assert len(requests) == 1 and "crew_contained" in kinds and "crew_repairing" not in kinds
    assert "USL" not in eng.world.purge and "USL" not in eng._avoid and "USL" not in eng._unpowered  # the module is not written off
    assert all(not h.open for h in tick.hatches if "USL" in (h.a, h.b))
    assert [e for e in tick.emergencies if e.kind == "toxic" and e.module_id == "USL"]  # still open: the CO is still there
