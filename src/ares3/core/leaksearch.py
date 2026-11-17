"""Leak search: finds the module that leaks (or that holds a release) by closing the hatches between the candidates and watching
which compartment keeps falling.

Through open hatches every module falls at almost the same rate, so no reading says which one has the hole. What does say is a
cut: close a hatch and the side that keeps falling is the one that leaks. The station's hatches form a tree (a closed hatch splits
the air in two), so closing every hatch between the candidates leaves each unit on its own air: the leaking one then falls at the
full rate of its hole (no longer diluted by the volume of the whole station) and the others stop at once. One look is enough when
every hatch can be closed; the hatches on the crew's way to the return vehicle stay open (the guard), so the units they join are
told apart in a second round, once the crew has gathered.

``search:<module>`` in a playbook starts it, with the module the monitor blamed as a prior (it only breaks ties: through open
hatches the monitor's guess is little more than noise). Per round:

1. close every closable hatch between two candidate units that the guard allows (never cut the crew off from the return vehicle);
2. watch the SENSED pressure of each part until one stands out from the next by ``Z`` standard errors (or ``MAX_OBSERVE_S``): the
   part that falls most keeps the leak, the others are healthy (the monitor forgets their pressure history, they only shared the dip);
3. when one unit is left, seal it (every closable hatch around it) and reopen the hatches the search had closed elsewhere.

While it runs the search is the arbiter of WHERE the event is: ``candidates`` and ``scope`` tell the monitor which modules may
still hold it, so that the others open no emergency of their own (``Monitor.follow_search``).

The same search finds the source of a toxic release (``toxic`` emergency): there the SENSED CO of the parts is watched and the part
where it keeps rising holds the source. ISS: the module that contains the spill is isolated [SpaceOps 2023, 3.3.3].

Modules joined by a hatch that cannot be closed (the cabins on NOD2) are one unit: nothing can tell them apart.
The class only decides; the engine applies the returned actions on the next tick, like every command.
"""

from __future__ import annotations

import math
from collections.abc import Callable

from ares3.sdk.types import Action, MonitorEvent, Observation, SimulationTick

SEARCH = "search:"  # hatch target "search:USL": find the leak, seeded with USL
SEARCH_REASON = "leak search"  # reason carried by the hatch actions of the search (the engine does not treat them as an isolation)

# ESTIMATE, from a Monte Carlo of the rule below with the station's pressure probe (0.05 kPa of noise, 1 sample/s, 2 to 10 parts): a part
# that falls 0.2 kPa/min or more than the others was never taken for another one with 10 s or more; a critical leak alone in its unit
# falls ~1 kPa/min at least and stands out in 15-20 s
MIN_OBSERVE_S = 15.0  # wait at least this long after a cut before reading the parts
MAX_OBSERVE_S = 150.0  # ... and decide by then even if they are still close
Z = 4.0  # the steepest part must stand out from the next one by this many standard errors to decide before the maximum
CUT_GRACE_S = 5.0  # a hatch still open this long after the command will not close (stuck): go on with the hatches as they are
GUARD_WAIT_S = 60.0  # every cut is refused because the crew is in the way: wait this long for them to gather before giving up
MAX_SEARCH_S = 900.0  # a search that takes longer seals its best guess
SETTLE_S = 180.0  # after a search the healthy modules are joined again and their pressures even out: that fall is not a new leak

Guard = Callable[..., str | None]


def _slope(points: list[tuple[float, float]]) -> tuple[float, float] | None:
    """(least-squares slope, its standard error) of (t, value) points, or None with too few."""
    n = len(points)
    if n < 8:
        return None
    t0 = points[0][0]
    xs = [t - t0 for t, _ in points]
    mx, my = sum(xs) / n, sum(v for _, v in points) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx <= 0.0:
        return None
    b = sum((x - mx) * (v - my) for x, (_, v) in zip(xs, points, strict=True)) / sxx
    resid = sum((v - my - b * (x - mx)) ** 2 for x, (_, v) in zip(xs, points, strict=True)) / max(1, n - 2)
    return b, math.sqrt(resid / sxx)


class LeakSearch:
    def __init__(self, modules: list[str], hatches: list[tuple[str, str, bool]], vehicles: set[str], guard: Guard) -> None:
        """``hatches``: (a, b, closable) of the layout. ``guard`` is the engine's safety guard."""
        self.vehicles = vehicles
        self.guard = guard
        self._unit: dict[str, str] = {m: m for m in modules}  # module -> representative of the units that cannot be told apart
        for a, b, closable in hatches:
            if not closable and a not in vehicles and b not in vehicles:
                self._merge(a, b)
        self._members: dict[str, set[str]] = {}
        for m in modules:
            self._members.setdefault(self._find(m), set()).add(m)
        self._n = 0
        self._settle_until, self._settling = 0.0, set()  # until when the modules rejoined by a finished search are not to be judged
        self.located: tuple[str, str, frozenset[str]] | None = None  # the search that ended in the last step: (emergency id, module to name, the unit)
        self.reset()

    def _find(self, m: str) -> str:
        while self._unit[m] != m:
            self._unit[m] = self._unit[self._unit[m]]
            m = self._unit[m]
        return m

    def _merge(self, a: str, b: str) -> None:
        ra, rb = self._find(a), self._find(b)
        if ra != rb:
            self._unit[max(ra, rb)] = min(ra, rb)

    def reset(self) -> None:
        self.active = False
        self._emergency = ""
        self._prior = ""
        self._start = ""  # the module the search was started from
        self._cands: set[str] = set()  # units where the leak may be
        self._scope: set[str] = set()  # every unit that shared the event when the search started
        self._closed: list[frozenset[str]] = []  # hatches the search closed
        self._metric = "P"
        self._cuts: list[frozenset[str]] | None = None  # hatches commanded in this round (None: no round is running)
        self._parts: list[set[str]] = []  # the candidates as the closed hatches split them, once the cuts are in effect
        self._t_start = self._t_cut = self._t_obs = 0.0
        self._t_blocked: float | None = None  # since when the guard refuses every cut
        self._series: dict[str, list[tuple[float, float]]] = {}
        self._sensed: set[str] = set()  # modules that gave a reading of the metric

    def _settle(self, t: float, healthy: set[str]) -> None:
        self._settle_until, self._settling = t + SETTLE_S, healthy

    # ---- entry ------------------------------------------------------------------------------------
    def start(self, t: float, emergency_id: str, module: str, tick: SimulationTick, metric: str = "P") -> list[MonitorEvent]:
        """``metric``: ``P`` (the part that keeps falling leaks) or ``CO`` (the part where it keeps rising holds the source)."""
        if self.active or module not in self._unit or t < self._settle_until:
            return []
        self.reset()
        self._metric = metric
        self.active, self._emergency, self._prior, self._start, self._t_start = True, emergency_id, self._find(module), module, t
        self._cands = self._group(self._prior, tick)
        self._scope = set(self._cands)
        return [MonitorEvent(t_s=t, kind="leak_search_started", emergency_id=emergency_id,
                             message=f"leak search from {module}: {len(self._cands)} unit(s) to tell apart")]

    # ---- what the monitor is told -------------------------------------------------------------------
    @property
    def emergency_id(self) -> str:
        return self._emergency

    @property
    def candidates(self) -> set[str]:
        """Modules that may still hold the event."""
        return self._modules(self._cands)

    @property
    def scope(self) -> set[str]:
        """Every module the search is about: the ones that shared the event when it started."""
        return self._modules(self._scope)

    # ---- one tick ---------------------------------------------------------------------------------
    def step(self, t: float, tick: SimulationTick, observations: list[Observation]) -> tuple[list[Action], list[MonitorEvent], set[str]]:
        """-> (hatch actions, events, modules that turned out healthy: the monitor forgets their pressure history)."""
        self.located = None
        if not self.active:
            return [], [], (set(self._settling) if t < self._settle_until else set())
        acts: list[Action] = []
        events: list[MonitorEvent] = []
        healthy: set[str] = set()
        if self._cuts is None:
            if len(self._cands) <= 1 or t - self._t_start > MAX_SEARCH_S:
                self._finish(t, tick, acts, events)
            else:
                self._cut_round(t, tick, acts, events)
            return acts, events, healthy
        if not self._parts:
            state = {frozenset((h.a, h.b)): h.open for h in tick.hatches}
            if any(state.get(c, True) for c in self._cuts) and t - self._t_cut <= CUT_GRACE_S:
                return acts, events, healthy  # the cuts are not in effect yet: keep waiting
            self._parts = self._components(tick)  # from the hatches as they are: one that did not close (stuck) joins its two sides
            self._t_obs, self._series = t, {}
            if len(self._parts) <= 1:  # nothing was cut after all: seal what is blamed
                self._cands = {self._prior} if self._prior in self._cands else {min(self._cands)}
                self._finish(t, tick, acts, events)
            return acts, events, healthy
        for o in observations:
            if o.metric == self._metric:
                u = self._find(o.entity_id) if o.entity_id in self._unit else None
                if u in self._cands:
                    self._series.setdefault(o.entity_id, []).append((o.t_s, o.value))
                    self._sensed.add(o.entity_id)
        waited = t - self._t_obs
        if waited < MIN_OBSERVE_S:
            return acts, events, healthy
        sign = -1.0 if self._metric == "P" else 1.0  # a leak falls, a release rises: the first of ``fits`` is the part that does so most
        fits = sorted(((sign * f[0], f[1], part) for part in self._parts if (f := self._side_slope(part)) is not None),
                      key=lambda f: -f[0])
        if len(fits) < 2:  # nothing to compare (parts with no sensor of the metric)
            if waited >= MAX_OBSERVE_S:
                keep = next((p for p in self._parts if self._prior in p), self._parts[0])
                healthy = self._modules(self._cands - keep)
                self._decide(t, keep, healthy, "no reading", events)
            return acts, events, healthy
        (lead, se, keep), (second, se2, _) = fits[0], fits[1]
        gap = (lead - second) / math.hypot(se, se2) if math.hypot(se, se2) > 0 else 0.0
        if gap >= Z or waited >= MAX_OBSERVE_S:
            healthy = self._modules(self._cands - keep)
            unit = "kPa/min" if self._metric == "P" else "ppm/min"
            self._decide(t, keep, healthy, f"{self._metric} slope {sign * lead * 60:+.3f} {unit}, the next one {sign * second * 60:+.3f}", events)
        return acts, events, healthy

    # ---- internals ----------------------------------------------------------------------------------
    def _modules(self, units: set[str]) -> set[str]:
        return {m for u in units for m in self._members[u]}

    def _side_slope(self, units: set[str]) -> tuple[float, float] | None:
        fits = [f for m in self._modules(units) if (f := _slope(self._series.get(m, []))) is not None]
        if not fits:
            return None
        return (sum(b for b, _ in fits) / len(fits), math.sqrt(sum(e * e for _, e in fits)) / len(fits))

    def _graph(self, tick: SimulationTick) -> dict[str, set[str]]:
        """Units joined by an open hatch (vehicles left out)."""
        adj: dict[str, set[str]] = {u: set() for u in self._members}
        for h in tick.hatches:
            if h.open and h.a not in self.vehicles and h.b not in self.vehicles:
                ua, ub = self._find(h.a), self._find(h.b)
                if ua != ub:
                    adj[ua].add(ub)
                    adj[ub].add(ua)
        return adj

    def _group(self, unit: str, tick: SimulationTick) -> set[str]:
        adj, seen, todo = self._graph(tick), {unit}, [unit]
        while todo:
            for n in adj[todo.pop()]:
                if n not in seen:
                    seen.add(n)
                    todo.append(n)
        return seen

    def _group_after(self, inside: set[str], tick: SimulationTick) -> set[str]:
        """Every unit the search touched (all of the original candidates and the units cut away): they are judged again after a pause."""
        return set(self._members) - {self._find(m) for m in self.vehicles if m in self._unit}

    def _components(self, tick: SimulationTick) -> list[set[str]]:
        """The candidate units as the open hatches join them now."""
        adj, left, parts = self._graph(tick), set(self._cands), []
        for u in sorted(self._cands):
            if u not in left:
                continue
            part, todo = {u}, [u]
            while todo:
                for n in adj[todo.pop()]:
                    if n in left and n not in part:
                        part.add(n)
                        todo.append(n)
            left -= part
            parts.append(part)
        return parts

    def _action(self, emergency: str, a: str, b: str, command: str, why: str) -> Action:
        self._n += 1
        return Action(id=f"s{self._n}", emergency_id=emergency, kind="hatch", target=f"{a}:{b}", command=command,
                      reason=f"{SEARCH_REASON}: {why}")

    def _cut_round(self, t: float, tick: SimulationTick, acts: list[Action], events: list[MonitorEvent]) -> None:
        """Close every hatch between two candidate units that the guard allows: each part is then on its own air."""
        edges = sorted({tuple(sorted((h.a, h.b))) for h in tick.hatches
                        if h.open and h.a not in self.vehicles and h.b not in self.vehicles
                        and self._find(h.a) in self._cands and self._find(h.b) in self._cands and self._find(h.a) != self._find(h.b)})
        cuts: list[frozenset[str]] = []
        kept_open: list[str] = []
        for ha, hb in edges:
            act = self._action(self._emergency, ha, hb, "close", "which side of this hatch holds the leak?")
            if self.guard(act, also_closed=frozenset(cuts)):
                kept_open.append(f"{ha}:{hb}")
                continue
            cuts.append(frozenset((ha, hb)))
            acts.append(act)
        if not cuts and not kept_open and len(self._components(tick)) > 1:
            self._cuts, self._parts, self._t_cut = [], [], t  # the candidates are apart already (a hatch someone else closed): just look
            return
        if not cuts:
            if kept_open and (self._t_blocked is None or t - self._t_blocked < GUARD_WAIT_S):
                self._t_blocked = t if self._t_blocked is None else self._t_blocked  # the crew is on its way to the return vehicle: try again
                return
            # nothing can be cut (the guard, or no closable hatch left): seal what is blamed
            self._cands = {self._prior} if self._prior in self._cands else {min(self._cands)}
            self._finish(t, tick, acts, events)
            return
        self._t_blocked = None
        self._cuts, self._parts, self._t_cut = cuts, [], t
        self._closed += cuts
        events.append(MonitorEvent(
            t_s=t, kind="leak_cut", emergency_id=self._emergency,
            message=f"{len(cuts)} hatch(es) closed to tell {len(self._cands)} unit(s) apart: {', '.join(':'.join(sorted(c)) for c in cuts)}"
                    + (f"; {', '.join(kept_open)} left open (the crew's way to the return vehicle)" if kept_open else "")))

    def _decide(self, t: float, keep: set[str], healthy: set[str], why: str, events: list[MonitorEvent]) -> None:
        self._cands = set(keep)
        self._cuts, self._parts = None, []
        self._series = {}
        events.append(MonitorEvent(t_s=t, kind="leak_cut", emergency_id=self._emergency,
                                   message=f"the leak is on the side of {', '.join(sorted(self._modules(keep)))} ({why}); "
                                           f"{', '.join(sorted(healthy)) or 'nothing'} is healthy"))

    def _finish(self, t: float, tick: SimulationTick, acts: list[Action], events: list[MonitorEvent]) -> None:
        unit = next(iter(self._cands)) if len(self._cands) == 1 else (self._prior if self._prior in self._cands else min(self._cands))
        inside = self._members[unit]
        state = {frozenset((h.a, h.b)): h for h in tick.hatches}
        closed_now: set[frozenset[str]] = set()
        for key, h in sorted(state.items(), key=lambda kv: sorted(kv[0])):
            if (h.a in inside) != (h.b in inside) and h.open:  # a hatch on the border of the unit
                act = self._action(self._emergency, h.a, h.b, "close", f"seal {', '.join(sorted(inside))}")
                reason = self.guard(act, also_closed=frozenset(closed_now))
                if reason:
                    events.append(MonitorEvent(t_s=t, kind="action_blocked", emergency_id=self._emergency, action_id=act.id,
                                               message=f"blocked hatch {h.a}:{h.b} -> close ({act.reason}): {reason}"))
                    continue
                closed_now.add(key)
                acts.append(act)
        for key in self._closed:  # the cuts made elsewhere were only to look: the healthy modules are joined again
            h = state.get(key)
            if h is not None and (h.a in inside) == (h.b in inside) and not h.open:
                acts.append(self._action(self._emergency, h.a, h.b, "open", "the leak is sealed off: join the healthy modules again"))
        self._settle(t, {m for u in self._group_after(inside, tick) for m in self._members[u]} - inside)
        events.append(MonitorEvent(t_s=t, kind="leak_located", emergency_id=self._emergency,
                                   message=f"{'leak' if self._metric == 'P' else 'source'} located in {', '.join(sorted(inside))} after "
                                           f"{len(self._closed)} cut(s) and {t - self._t_start:.0f} s: sealed"))
        # the module the emergency is about from now on: where it started if that is inside, else one that is measured
        self.located = (self._emergency, self._start if self._start in inside else min(inside & self._sensed or inside), frozenset(inside))
        self.reset()
