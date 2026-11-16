"""Leak search by bisection: finds the module that leaks (or that holds a release) by cutting the station in two, one hatch at a time.

Through open hatches every module falls at almost the same rate, so no reading says which one has the hole. What does say is a
cut: close a hatch and the side that keeps falling is the one that leaks. The station's hatches form a tree (a closed hatch splits
the air in two), so each cut halves the candidates and a search takes about log2(modules) cuts instead of one per module.

``search:<module>`` in a playbook starts it, with the module the monitor blamed as a prior (it counts double). Per step:

1. pick the closable hatch that splits the candidates most evenly (the guard may refuse it: never cut the crew off from the
   return vehicle), close it;
2. watch the SENSED pressure of both sides until their slopes differ clearly (or ``MAX_OBSERVE_S``): the side that falls more keeps
   the leak, the other one is healthy (the monitor forgets its pressure history, it only shared the dip);
3. when one unit is left, seal it (every closable hatch around it) and reopen the hatches the search had closed elsewhere.

The same search finds the source of a toxic release (``toxic`` emergency): there the SENSED CO of the two sides is watched and the side
where it keeps rising holds the source. ISS: the module that contains the spill is isolated [SpaceOps 2023, 3.3.3].

Modules joined by a hatch that cannot be closed (the cabins on NOD2) are one unit: nothing can tell them apart.
The class only decides; the engine applies the returned actions on the next tick, like every command.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Callable

from ares3.sdk.types import Action, MonitorEvent, Observation, SimulationTick

SEARCH = "search:"  # hatch target "search:USL": find the leak, seeded with USL
SEARCH_REASON = "leak search"  # reason carried by the hatch actions of the search (the engine does not treat them as an isolation)

MIN_OBSERVE_S = 30.0  # wait at least this long after a cut before reading the two sides
MAX_OBSERVE_S = 150.0  # ... and decide by then even if they are still close
Z = 4.0  # the slopes must differ by this many standard errors to decide before the maximum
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
        self._cands: set[str] = set()  # units where the leak may be
        self._closed: list[frozenset[str]] = []  # hatches the search closed
        self._metric = "P"
        self._cut: tuple[str, str] | None = None
        self._sides: tuple[set[str], set[str]] = (set(), set())
        self._t_start = self._t_obs = 0.0
        self._series: dict[str, list[tuple[float, float]]] = {}

    def _settle(self, t: float, healthy: set[str]) -> None:
        self._settle_until, self._settling = t + SETTLE_S, healthy

    # ---- entry ------------------------------------------------------------------------------------
    def start(self, t: float, emergency_id: str, module: str, tick: SimulationTick, metric: str = "P") -> list[MonitorEvent]:
        """``metric``: ``P`` (the side that keeps falling leaks) or ``CO`` (the side where it keeps rising holds the source)."""
        if self.active or module not in self._unit or t < self._settle_until:
            return []
        self.reset()
        self._metric = metric
        self.active, self._emergency, self._prior, self._t_start = True, emergency_id, self._find(module), t
        self._cands = self._group(self._prior, tick)
        return [MonitorEvent(t_s=t, kind="leak_search_started", emergency_id=emergency_id,
                             message=f"leak search from {module}: {len(self._cands)} unit(s) to tell apart")]

    # ---- one tick ---------------------------------------------------------------------------------
    def step(self, t: float, tick: SimulationTick, observations: list[Observation]) -> tuple[list[Action], list[MonitorEvent], set[str]]:
        """-> (hatch actions, events, modules that turned out healthy: the monitor forgets their pressure history)."""
        if not self.active:
            return [], [], (set(self._settling) if t < self._settle_until else set())
        acts: list[Action] = []
        events: list[MonitorEvent] = []
        healthy: set[str] = set()
        if self._cut is None:
            if len(self._cands) <= 1 or t - self._t_start > MAX_SEARCH_S:
                self._finish(t, tick, acts, events)
            else:
                self._cut_next(t, tick, acts, events)
            return acts, events, healthy
        state = {frozenset((h.a, h.b)): h.open for h in tick.hatches}
        if state.get(frozenset(self._cut), True):  # the cut is not in effect yet (or was undone): keep waiting
            self._t_obs = t
            self._series.clear()
            return acts, events, healthy
        for o in observations:
            if o.metric == self._metric:
                u = self._find(o.entity_id) if o.entity_id in self._unit else None
                if u in self._cands:
                    self._series.setdefault(o.entity_id, []).append((o.t_s, o.value))
        waited = t - self._t_obs
        if waited < MIN_OBSERVE_S:
            return acts, events, healthy
        a_side, b_side = self._sides
        sa, sb = self._side_slope(a_side), self._side_slope(b_side)
        if sa is None or sb is None:
            if waited >= MAX_OBSERVE_S:
                keep = a_side if self._prior in a_side else b_side
                healthy = self._modules(self._cands - keep)
                self._decide(t, keep, healthy, "no reading", acts, events)
            return acts, events, healthy
        gap = (sa[0] - sb[0]) / math.hypot(sa[1], sb[1]) if math.hypot(sa[1], sb[1]) > 0 else 0.0
        if self._metric != "P":
            gap = -gap  # a rising quantity: the side that rises more is the one that holds the source
        if abs(gap) >= Z or waited >= MAX_OBSERVE_S:
            keep = a_side if gap < 0 else b_side  # the side that falls more (rises more, for a release)
            healthy = self._modules(b_side if gap < 0 else a_side)
            unit = "kPa/min" if self._metric == "P" else "ppm/min"
            self._decide(t, keep, healthy, f"{self._metric} slopes {sa[0] * 60:+.3f} / {sb[0] * 60:+.3f} {unit}", acts, events)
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

    def _split(self, adj: dict[str, set[str]], a: str, b: str) -> tuple[set[str], set[str]]:
        """The candidates on the a side and on the b side of the hatch a-b (the candidate graph is a tree)."""
        side, todo = {a}, deque([a])
        while todo:
            u = todo.popleft()
            for n in adj[u]:
                if n in self._cands and n not in side and {u, n} != {a, b}:
                    side.add(n)
                    todo.append(n)
        return side, self._cands - side

    def _weight(self, units: set[str]) -> float:
        return sum(2.0 if u == self._prior else 1.0 for u in units)

    def _action(self, emergency: str, a: str, b: str, command: str, why: str) -> Action:
        self._n += 1
        return Action(id=f"s{self._n}", emergency_id=emergency, kind="hatch", target=f"{a}:{b}", command=command,
                      reason=f"{SEARCH_REASON}: {why}")

    def _cut_next(self, t: float, tick: SimulationTick, acts: list[Action], events: list[MonitorEvent]) -> None:
        adj = self._graph(tick)
        edges = {frozenset((self._find(h.a), self._find(h.b))): (h.a, h.b) for h in tick.hatches
                 if h.open and h.a not in self.vehicles and h.b not in self.vehicles
                 and self._find(h.a) in self._cands and self._find(h.b) in self._cands and self._find(h.a) != self._find(h.b)}
        total = self._weight(self._cands)
        options = []
        for ha, hb in edges.values():
            near, far = self._split(adj, self._find(ha), self._find(hb))
            options.append((abs(self._weight(near) - total / 2.0), ha, hb, near, far))
        for _, ha, hb, near, far in sorted(options, key=lambda o: (o[0], o[1], o[2])):
            act = self._action(self._emergency, ha, hb, "close", f"is the leak on the {ha} side or the {hb} side?")
            reason = self.guard(act)
            if reason:
                events.append(MonitorEvent(t_s=t, kind="action_blocked", emergency_id=self._emergency, action_id=act.id,
                                           message=f"blocked hatch {ha}:{hb} -> close ({act.reason}): {reason}"))
                continue
            self._cut, self._sides = (ha, hb), (near, far)
            self._closed.append(frozenset((ha, hb)))
            self._t_obs, self._series = t, {}
            acts.append(act)
            events.append(MonitorEvent(t_s=t, kind="leak_cut", emergency_id=self._emergency, action_id=act.id,
                                       message=f"hatch {ha}:{hb} closed to tell the two sides apart "
                                               f"({len(near)} / {len(far)} unit(s))"))
            return
        # nothing can be cut (the guard, or no closable hatch left): seal what is blamed
        self._cands = {self._prior} if self._prior in self._cands else {min(self._cands)}
        self._finish(t, tick, acts, events)

    def _decide(self, t: float, keep: set[str], healthy: set[str], why: str, acts: list[Action], events: list[MonitorEvent]) -> None:
        self._cands = set(keep)
        self._cut = None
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
                                   message=f"{'leak' if self._metric == 'P' else 'source'} located in {', '.join(sorted(inside))} after {len(self._closed)} cut(s) "
                                           f"and {t - self._t_start:.0f} s: sealed"))
        self.reset()
