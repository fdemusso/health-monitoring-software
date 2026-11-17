"""What the crew does with a module the search has sealed on a leak or a release of CO: patch it, work around it, or leave.

The search (``core/leaksearch.py``) ends with the unit that holds the event sealed. Nothing in the playbook brings the station back from
there: a leaking unit falls to vacuum, the pressure floor keeps the emergency open and the make-up gas stays off; a unit with CO waits for
the gas to decay. This is the crew's decision, so it goes through a request on screen, like every other life-safety step:

1. a crew member picked at random (seeded) offers to go in: "X wants to repair the leak" / "X wants to go in with a mask and secure the
   source of the CO", accept or refuse (``Responder.propose``; anyone can answer; no answer in ``repair_offer_s`` is a refusal). The offer
   is made only while there is something to do: a leak while the air of the module can still be breathed (``repair_min_pio2_mmhg``;
   nobody walks into a vacuum, and no breathing apparatus is modelled for it), a release while the CO is still above the alarm limit;
2. accepted. A LEAK: the hatches of the sealed unit open again (only the hatches), the volunteer goes in and after ``repair_breach_s`` the
   hole is patched (the engine stops the leak, the emergency clears and the playbook gives the make-up gas back to the automatic
   control). A RELEASE: the hatches stay closed (the CO must not spread), the volunteer goes in WITH A MASK (the engine does not let them
   breathe the CO of the module: a PBA lasts 7 minutes, so ``repair_toxic_s`` is kept inside that), secures the source and sets up a
   portable scrubber (the module is purged faster); when the air is clean its hatches open again;
3. refused, not answered or too late: if every capable crew member can still reach the return vehicle the station goes on without the
   module. A leak stays closed for good (unpowered, the monitor stops reading it, the schedules that need it are carried out in the nearest
   module); a release only until the air has cleared by itself (the crew keeps away, the emergency stays open meanwhile). If somebody is
   cut off from the return vehicle by the closed module, every closed hatch is opened (only the hatches) and the crew evacuates at once
   through the module (a leak only equalizes with the rest of the station: reserve time of hours, not minutes).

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
CO_CLEAR_PPM = 25.0  # the ``combustion_co`` limit of the station monitor: at or below it there is no release left to answer
REOPEN_CO_PPM = 10.0  # ESTIMATE: a purged module is opened to the station again below this (the ISS 24 h SMAC for CO is of this order)


@dataclass
class RecoveryOut:
    orders: dict[str, ActivityBlock] = field(default_factory=dict)  # the volunteer's order, over the group alarm's
    open_hatches: list[tuple[str, str]] = field(default_factory=list)
    repairs: list[str] = field(default_factory=list)  # modules whose hole the volunteer has patched
    secures: list[str] = field(default_factory=list)  # modules whose source of CO the volunteer has secured
    purge: list[str] = field(default_factory=list)  # modules that are purged from now on
    masked: set[str] = field(default_factory=set)  # crew who do not breathe the contaminants of the module they are in
    contain: list[tuple[frozenset[str], str]] = field(default_factory=list)  # (unit left closed, module its schedules move to)
    evacuate: str | None = None  # why everyone must go to the return vehicle now
    events: list[MonitorEvent] = field(default_factory=list)


@dataclass
class _Case:
    emergency_id: str
    kind: str  # "depressurization" (a leak) or "toxic" (a release of CO)
    module: str
    unit: frozenset[str]
    t0: float
    phase: str = "start"  # start -> asking -> repairing (-> venting), or decide (after a refusal) -> contain / evacuate
    why: str = ""
    volunteer: str = ""
    action_id: str = ""
    t_in: float | None = None  # when the volunteer got into the module
    moot: bool = False  # the offer was withdrawn because there is nothing left to do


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

    def _nothing_to_do(self, tick: SimulationTick, c: _Case) -> bool:
        """The module cannot be entered (a leak: the air can no longer be breathed) or there is nothing left to do in it (a release: the
        CO is already under the alarm limit)."""
        m = tick.modules[c.module]
        return m.co_ppm <= CO_CLEAR_PPM if c.kind == "toxic" else m.pio2_mmhg < self.cfg.repair_min_pio2_mmhg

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

    @staticmethod
    def _border(tick: SimulationTick, unit: frozenset[str], vehicles: set[str]) -> list[tuple[str, str]]:
        """The closed hatches on the border of ``unit`` (never the vehicle's own)."""
        return [(h.a, h.b) for h in tick.hatches
                if not h.open and (h.a in unit) != (h.b in unit) and h.a not in vehicles and h.b not in vehicles]

    # ---- one tick --------------------------------------------------------------------------------
    def step(self, t: float, tick: SimulationTick, located: tuple[str, str, frozenset[str]] | None, responder: Responder) -> RecoveryOut:
        out = RecoveryOut()
        if located is not None and self._case is None and located[0] not in self._handled:
            eid, module, unit = located
            em = next((e for e in tick.emergencies if e.id == eid), None)
            if em is not None and em.kind in ("depressurization", "toxic") and module in tick.modules:
                self._handled.add(eid)
                self._case = _Case(eid, em.kind, module, unit, t)
        c = self._case
        if c is None:
            return out
        em = next((e for e in tick.emergencies if e.id == c.emergency_id), None)
        over = em is None or em.state == "cleared"
        if over and c.phase in ("start", "asking", "decide"):
            self._case = None  # the event is gone before the crew had to decide anything (the request is dropped with the emergency)
            return out
        if c.phase == "start":
            self._offer(t, tick, c, responder, out)
        elif c.phase == "asking":
            self._asking(t, tick, c, responder, out)
        elif c.phase == "repairing":
            self._repairing(t, tick, c, out)
        elif c.phase == "venting":
            self._venting(t, tick, c, out)
        if c.phase == "decide" and t >= c.t0 + SETTLE_TICKS * tick.dt_s:
            self._decide(t, tick, c, out)
        return out

    def _offer(self, t: float, tick: SimulationTick, c: _Case, responder: Responder, out: RecoveryOut) -> None:
        capable = self._capable(tick)
        toxic = c.kind == "toxic"
        if not capable:
            c.phase, c.why = "decide", "nobody is able to go"
        elif self._nothing_to_do(tick, c):
            if toxic:
                self._case = None  # the air has cleared by itself: the emergency ends on its own
                return
            c.phase, c.why = "decide", f"the air in {c.module} can no longer be breathed"
        else:
            c.volunteer = capable[int(self._rng.integers(len(capable)))]
            what = "go in with a mask and secure the source of the CO" if toxic else "repair the leak"
            c.action_id = responder.propose(
                t, c.emergency_id, "repair", c.module, "secure" if toxic else "leak", value_id=c.volunteer, confirm_s=self.cfg.repair_offer_s,
                events=out.events, reason=f"{c.volunteer} wants to {what} in {c.module}: accept or refuse")
            out.events.append(MonitorEvent(
                t_s=t, kind="crew_volunteers", emergency_id=c.emergency_id,
                message=f"{c.volunteer} volunteers to go into {c.module} " + ("with a mask and secure the source" if toxic else "and patch the leak")))
            c.phase = "asking"

    def _asking(self, t: float, tick: SimulationTick, c: _Case, responder: Responder, out: RecoveryOut) -> None:
        outcome = responder.outcome(c.action_id)
        toxic = c.kind == "toxic"
        if outcome == "pending":
            if self._nothing_to_do(tick, c):  # the air went (a leak) or cleared (a release) while the crew was deciding: the offer is withdrawn
                c.moot = toxic
                c.why = (f"the air in {c.module} is clear" if toxic else f"the air in {c.module} can no longer be breathed") + ": the offer is withdrawn"
                responder.reject(c.action_id, None)
            return
        if outcome != "executed":
            if c.moot:
                self._case = None
            else:
                c.phase, c.why = "decide", c.why or "the repair was refused or nobody answered"
        elif self._nothing_to_do(tick, c) or c.volunteer not in self._capable(tick):
            if toxic and c.volunteer in self._capable(tick):
                self._case = None  # accepted, but the air has cleared: nothing to do
            else:
                c.phase, c.why = "decide", f"too late to go into {c.module}"
        else:
            c.phase = "repairing"
            if not toxic:  # the hatches of the unit the search sealed: open again, only them (a release must not spread: they stay closed)
                out.open_hatches += self._border(tick, c.unit, self.vehicles)
            self._repairing(t, tick, c, out)

    def _repairing(self, t: float, tick: SimulationTick, c: _Case, out: RecoveryOut) -> None:
        toxic = c.kind == "toxic"
        if c.volunteer not in self._capable(tick):
            out.events.append(MonitorEvent(t_s=t, kind="crew_repairing", emergency_id=c.emergency_id,
                                           message=f"{c.volunteer} is down: the work in {c.module} is abandoned"))
            self._case = None
            return
        out.orders[c.volunteer] = ActivityBlock(from_h=0, to_h=24, activity="nominal", module=c.module, met=self.cfg.gather_met)
        if toxic:
            out.masked.add(c.volunteer)
        if tick.npcs[c.volunteer].module_id != c.module:
            return
        if c.t_in is None:
            c.t_in = t
            out.events.append(MonitorEvent(
                t_s=t, kind="crew_repairing", emergency_id=c.emergency_id,
                message=f"{c.volunteer} starts " + (f"securing the source of the CO in {c.module}, in a mask" if toxic else f"repairing the leak in {c.module}")))
        if t - c.t_in >= (self.cfg.repair_toxic_s if toxic else self.cfg.repair_breach_s):
            if toxic:
                out.secures += sorted(c.unit)
                out.purge += sorted(c.unit)
                out.masked.discard(c.volunteer)  # the work is over: out of the module, out of the mask
                c.phase = "venting"
            else:
                out.repairs.append(c.module)
                self._case = None

    def _venting(self, t: float, tick: SimulationTick, c: _Case, out: RecoveryOut) -> None:
        """The source is secured and the module is purged: when the air is clean its hatches open again."""
        if tick.modules[c.module].co_ppm > REOPEN_CO_PPM:
            return
        out.open_hatches += self._border(tick, c.unit, self.vehicles)
        out.events.append(MonitorEvent(t_s=t, kind="crew_repaired", emergency_id=c.emergency_id,
                                       message=f"the air in {c.module} is clear: its hatches are open again"))
        self._case = None

    def _decide(self, t: float, tick: SimulationTick, c: _Case, out: RecoveryOut) -> None:
        cut = self._cut_off(tick, self._capable(tick))
        if cut:
            # the closed unit is on the way to the return vehicle: open every hatch (nothing else) and go
            out.open_hatches = [(h.a, h.b) for h in tick.hatches if not h.open and h.a not in self.vehicles and h.b not in self.vehicles]
            out.evacuate = f"{', '.join(cut)} cannot reach the return vehicle with {c.module} closed: every hatch is opened and everyone evacuates"
        elif c.kind == "toxic":  # the CO decays by itself: the module stays closed until the air is clear, the emergency stays open meanwhile
            out.events.append(MonitorEvent(
                t_s=t, kind="crew_contained", emergency_id=c.emergency_id,
                message=f"{c.why}: {', '.join(sorted(c.unit))} stays closed and the crew keeps away until the air is clear"))
        else:
            replacement = self._stand_in(c.unit)
            self._closed |= set(c.unit)
            out.contain.append((c.unit, replacement))
            out.events.append(MonitorEvent(
                t_s=t, kind="crew_contained", emergency_id=c.emergency_id,
                message=f"{c.why}: {', '.join(sorted(c.unit))} stays closed off, the crew goes on working around it (in {replacement})"))
        self._case = None
