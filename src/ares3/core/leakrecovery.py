"""What the crew does with a leak that the search has sealed in its module: patch it, work around it, or leave.

The leak search (``core/leaksearch.py``) ends with the leaking unit sealed. Nothing in the playbook brings the station back from there: the
unit falls to vacuum, the pressure floor keeps the emergency open, and the make-up gas stays off. This is the crew's decision, so it goes
through a request on screen, like every other life-safety step:

1. a crew member picked at random (seeded) offers to go in and patch the leak: "X wants to repair the leak, accept or refuse"
   (``Responder.propose``; anyone can answer; no answer in ``repair_offer_s`` is a refusal). The offer is made only while the air of the
   module can still be breathed (``repair_min_pio2_mmhg``): there is no breathing apparatus in the model, and nobody walks into a vacuum;
2. accepted: the hatches of the sealed unit are opened again (only the hatches), the volunteer goes in and after ``repair_breach_s`` the
   hole is patched (the engine stops the leak, the emergency clears and the playbook gives the make-up gas back to the automatic control);
3. refused, not answered or too late: if every capable crew member can still reach the return vehicle the station goes on without the
   module: it stays closed and unpowered, the monitor stops reading it, the schedules that need it are carried out in the nearest module.
   If somebody is cut off from the return vehicle by the closed module, every closed hatch is opened (only the hatches) and the crew
   evacuates at once through the module, which only equalizes with the rest of the station (the leak that is left drains the whole
   station at a rate of hours of reserve time, not minutes).

The class only decides; the engine applies what it returns on the next tick, like every command.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from ares3.schemas.crew import ActivityBlock, CrewMember
from ares3.schemas.monitor import CrewResponseConfig
from ares3.sdk.types import MonitorEvent, SimulationTick

from .responder import Responder
from .rng import derive

_INCAPACITATED = 3.0  # health_state: 3 unconscious, 4 dead
SETTLE_TICKS = 3  # the closing of the hatches by the search is in effect this many ticks after it ended


@dataclass
class RecoveryOut:
    orders: dict[str, ActivityBlock] = field(default_factory=dict)  # the volunteer's order, over the group alarm's
    open_hatches: list[tuple[str, str]] = field(default_factory=list)
    repairs: list[str] = field(default_factory=list)  # modules whose hole the volunteer has patched
    contain: list[tuple[frozenset[str], str]] = field(default_factory=list)  # (unit left closed, module its schedules move to)
    evacuate: str | None = None  # why everyone must go to the return vehicle now
    events: list[MonitorEvent] = field(default_factory=list)


@dataclass
class _Case:
    emergency_id: str
    module: str
    unit: frozenset[str]
    t0: float
    phase: str = "start"  # start -> asking -> repairing, or decide (after a refusal) -> contain / evacuate
    why: str = ""
    volunteer: str = ""
    action_id: str = ""
    t_in: float | None = None  # when the volunteer got into the module


class LeakRecovery:
    def __init__(self, config: CrewResponseConfig, members: list[CrewMember], hatches: list[tuple[str, str]], vehicles: set[str],
                 seed: int) -> None:
        self.cfg = config
        self.members = [m.id for m in members]
        self.vehicles = vehicles
        self._adj: dict[str, set[str]] = {}
        for a, b in hatches:
            self._adj.setdefault(a, set()).add(b)
            self._adj.setdefault(b, set()).add(a)
        self._rng = derive(seed, "leakrecovery")
        self._case: _Case | None = None
        self._handled: set[str] = set()  # emergencies that already had their offer
        self._closed: set[str] = set()  # modules left closed off for good

    # ---- helpers ---------------------------------------------------------------------------------
    @staticmethod
    def _capable(tick: SimulationTick) -> list[str]:
        return sorted(nid for nid, n in tick.npcs.items() if n.vitals.get("health_state", 0.0) < _INCAPACITATED)

    def _breathable(self, tick: SimulationTick, module: str) -> bool:
        return tick.modules[module].pio2_mmhg >= self.cfg.repair_min_pio2_mmhg

    def _cut_off(self, tick: SimulationTick, capable: list[str]) -> list[str]:
        """Crew who cannot reach a return vehicle through the hatches as they are now (the vehicle's own hatch counts as passable: the crew
        opens it when they retreat; the same rule as the guard and the crew response). A volume with no hatch is reached by schedule."""
        if not self.vehicles:
            return []
        adj: dict[str, set[str]] = {}
        for h in tick.hatches:
            adj.setdefault(h.a, set())
            adj.setdefault(h.b, set())
            if h.open or h.a in self.vehicles or h.b in self.vehicles:
                adj[h.a].add(h.b)
                adj[h.b].add(h.a)
        reach, todo = set(self.vehicles), list(self.vehicles)
        while todo:
            for n in adj.get(todo.pop(), ()):
                if n not in reach:
                    reach.add(n)
                    todo.append(n)
        return [nid for nid in capable if tick.npcs[nid].module_id in adj and tick.npcs[nid].module_id not in reach]

    def _stand_in(self, unit: frozenset[str]) -> str:
        """The module a schedule that needs the closed unit is carried out in: the nearest one that is open (hatches counted whatever their
        state: a person works next door), never the return vehicle."""
        gone = unit | self._closed
        dist = {m: 0 for m in unit}
        todo = deque(sorted(unit))
        while todo:
            m = todo.popleft()
            for n in sorted(self._adj.get(m, ())):
                if n not in dist:
                    dist[n] = dist[m] + 1
                    todo.append(n)
        options = [m for m in dist if m not in gone and m not in self.vehicles]
        return min(options, key=lambda m: (dist[m], m)) if options else min(unit)

    # ---- one tick --------------------------------------------------------------------------------
    def step(self, t: float, tick: SimulationTick, located: tuple[str, str, frozenset[str]] | None, responder: Responder) -> RecoveryOut:
        out = RecoveryOut()
        if located is not None and self._case is None and located[0] not in self._handled:
            eid, module, unit = located
            em = next((e for e in tick.emergencies if e.id == eid), None)
            if em is not None and em.kind == "depressurization" and module in tick.modules:
                self._handled.add(eid)
                self._case = _Case(eid, module, unit, t)
        c = self._case
        if c is None:
            return out
        em = next((e for e in tick.emergencies if e.id == c.emergency_id), None)
        over = em is None or em.state == "cleared"
        if over and c.phase in ("start", "asking", "decide"):
            self._case = None  # the leak is gone before the crew had to decide anything (the request is dropped with the emergency)
            return out
        if c.phase == "start":
            self._offer(t, tick, c, responder, out)
        elif c.phase == "asking":
            self._asking(t, tick, c, responder, out)
        elif c.phase == "repairing":
            self._repairing(t, tick, c, out)
        if c.phase == "decide" and t >= c.t0 + SETTLE_TICKS * tick.dt_s:
            self._decide(t, tick, c, out)
        return out

    def _offer(self, t: float, tick: SimulationTick, c: _Case, responder: Responder, out: RecoveryOut) -> None:
        capable = self._capable(tick)
        if not capable:
            c.phase, c.why = "decide", "nobody is able to go"
        elif not self._breathable(tick, c.module):
            c.phase, c.why = "decide", f"the air in {c.module} can no longer be breathed"
        else:
            c.volunteer = capable[int(self._rng.integers(len(capable)))]
            c.action_id = responder.propose(
                t, c.emergency_id, "repair", c.module, "leak", value_id=c.volunteer, confirm_s=self.cfg.repair_offer_s, events=out.events,
                reason=f"{c.volunteer} wants to repair the leak in {c.module}: accept or refuse")
            out.events.append(MonitorEvent(t_s=t, kind="crew_volunteers", emergency_id=c.emergency_id,
                                           message=f"{c.volunteer} volunteers to go into {c.module} and patch the leak"))
            c.phase = "asking"

    def _asking(self, t: float, tick: SimulationTick, c: _Case, responder: Responder, out: RecoveryOut) -> None:
        outcome = responder.outcome(c.action_id)
        if outcome == "pending":
            if not self._breathable(tick, c.module):  # the air went while the crew was deciding: the offer is withdrawn
                c.why = f"the air in {c.module} can no longer be breathed: the offer is withdrawn"
                responder.reject(c.action_id, None)
            return
        if outcome != "executed":
            c.phase, c.why = "decide", c.why or "the repair was refused or nobody answered"
        elif not self._breathable(tick, c.module) or c.volunteer not in self._capable(tick):
            c.phase, c.why = "decide", f"too late to go into {c.module}"
        else:
            c.phase = "repairing"
            for h in tick.hatches:  # the hatches of the unit the search sealed: open again, only them
                if not h.open and (h.a in c.unit) != (h.b in c.unit) and h.a not in self.vehicles and h.b not in self.vehicles:
                    out.open_hatches.append((h.a, h.b))
            self._repairing(t, tick, c, out)

    def _repairing(self, t: float, tick: SimulationTick, c: _Case, out: RecoveryOut) -> None:
        if c.volunteer not in self._capable(tick):
            out.events.append(MonitorEvent(t_s=t, kind="crew_repairing", emergency_id=c.emergency_id,
                                           message=f"{c.volunteer} is down: the repair of {c.module} is abandoned"))
            self._case = None
            return
        out.orders[c.volunteer] = ActivityBlock(from_h=0, to_h=24, activity="nominal", module=c.module, met=self.cfg.gather_met)
        if tick.npcs[c.volunteer].module_id != c.module:
            return
        if c.t_in is None:
            c.t_in = t
            out.events.append(MonitorEvent(t_s=t, kind="crew_repairing", emergency_id=c.emergency_id,
                                           message=f"{c.volunteer} starts repairing the leak in {c.module}"))
        if t - c.t_in >= self.cfg.repair_breach_s:
            out.repairs.append(c.module)
            self._case = None

    def _decide(self, t: float, tick: SimulationTick, c: _Case, out: RecoveryOut) -> None:
        cut = self._cut_off(tick, self._capable(tick))
        if cut:
            # the closed unit is on the way to the return vehicle: open every hatch (nothing else) and go
            out.open_hatches = [(h.a, h.b) for h in tick.hatches if not h.open and h.a not in self.vehicles and h.b not in self.vehicles]
            out.evacuate = f"{', '.join(cut)} cannot reach the return vehicle with {c.module} closed: every hatch is opened and everyone evacuates"
        else:
            replacement = self._stand_in(c.unit)
            self._closed |= set(c.unit)
            out.contain.append((c.unit, replacement))
            out.events.append(MonitorEvent(
                t_s=t, kind="crew_contained", emergency_id=c.emergency_id,
                message=f"{c.why}: {', '.join(sorted(c.unit))} stays closed off, the crew goes on working around it (in {replacement})"))
        self._case = None
