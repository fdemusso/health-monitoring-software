"""The monitoring system: detectors -> classifier -> emergencies (+ a log of what happened).

Detectors (plugins, from the YAML) read SENSED observations and return :class:`Signal`s. The classifier
debounces them per (emergency kind, module): ``suspected`` on the first signal, ``confirmed`` after
``confirm_s`` of continuous signal, ``cleared`` after ``clear_s`` without one. A cleared emergency is
reported once more in its tick (state ``cleared``) and then dropped. The YAML spec of a detector decides
the emergency kind and severity; the detector only supplies the evidence.

The whole system is also in one of three modes (``Monitor.mode``): ``passive`` (nothing open), ``alert`` (a problem is
being recognised) and ``reaction`` (a response is running). The mode is the maximum over the open emergencies; it rises at
once and falls only after ``mode_hold_s`` of quiet. Each ``Emergency`` carries its ``alert_class`` (emergency / warning /
caution / advisory) from ``classifier.classes``, so the UI needs no rules of its own.

Responses (playbooks, confirm/timeout) are the next layer and consume ``Emergency`` objects.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ares3.schemas.monitor import ClassifierConfig, DetectorSpec, MonitorConfig, MonitorMode
from ares3.sdk.base import BaseDetector
from ares3.sdk.context import StepContext
from ares3.sdk.registry import resolve
from ares3.sdk.types import Emergency, MonitorEvent, Observation, Signal

from .rng import derive

_SEVERITY_RANK = {"warning": 0, "critical": 1}
_MODE_RANK = {"passive": 0, "alert": 1, "reaction": 2}


@dataclass
class _Track:
    """One emergency being tracked: a (kind, module, subject) triple."""

    id: str
    kind: str
    module_id: str
    t_open_s: float
    confirmed: bool = False
    last_signal_s: float = 0.0
    streak_start_s: float = 0.0  # start of the current uninterrupted run of signals
    seen_prev: bool = False
    severity: str = "warning"
    detectors: set[str] = field(default_factory=set)
    tres_s: float | None = None
    detail: str = ""
    confirm_s: float = 0.0
    clear_s: float = 0.0
    subject: str | None = None
    cause: str | None = None
    cause_rank: int = 10**9  # index of the detector that gave the cause: lower = more specific
    evidence: tuple[str, ...] = ()


class Monitor:
    def __init__(self, config: MonitorConfig, module_ids: list[str], seed: int, npc_ids: list[str] = ()) -> None:
        self.config = config
        self._rank = {d.id: i for i, d in enumerate(config.detectors)}
        self.specs: dict[str, DetectorSpec] = {d.id: d for d in config.detectors}
        self.detectors: list[BaseDetector] = []
        for spec in config.detectors:
            targets = []
            for t in spec.targets:
                targets += module_ids if t == "all_modules" else list(npc_ids) if t == "all_npcs" else [t]
            self.detectors.append(resolve(spec.kind).from_config(
                spec.id, spec.params, derive(seed, "detector", spec.id), metric=spec.metric, targets=list(targets)))
        for d in self.detectors:
            d.reset()
        self._tracks: dict[tuple[str, str, str], _Track] = {}
        self._count = 0
        self._declared: list[MonitorEvent] = []  # events of manual alarms, flushed by the next step
        self._search: tuple[str, frozenset[str], frozenset[str]] | None = None  # a leak search is running: (its emergency, candidates, scope)
        self._absorbed: list[tuple[_Track, str]] = []  # tracks that ended at once (the event of another one, a module closed off): reported once more, as cleared, with why
        self._contained: set[str] = set()  # modules the crew has closed off for good: nothing in them is read any more
        self._explained: dict[str, float] = {}  # module -> until when a change made by the system itself explains the ML equipment diagnosis
        self.scores: dict[str, float] = {}  # score of each detector that has one (the ML ones), over its limit, after the last step
        self.mode: MonitorMode = "passive"  # state of the whole system after the last step
        self._mode_high_s = 0.0  # last time something asked for the current mode or a higher one

    def _target_mode(self, open_: list[Emergency]) -> MonitorMode:
        """The highest mode any open emergency asks for. A confirmed emergency whose class is ``emergency``/``warning``, or
        that has a playbook, is a REACTION; a suspected one, or a confirmed ``caution``/``advisory`` nobody responds to,
        is an ALERT."""
        mode: MonitorMode = "passive"
        for em in open_:
            if em.state == "confirmed" and (em.alert_class in ("emergency", "warning") or any(
                    pb.emergency == em.kind and pb.severity in (None, em.severity) for pb in self.config.playbooks)):
                return "reaction"
            mode = "alert"
        return mode

    def _update_mode(self, t: float, open_: list[Emergency], events: list[MonitorEvent]) -> None:
        target = self._target_mode(open_)
        if _MODE_RANK[target] >= _MODE_RANK[self.mode]:
            self._mode_high_s = t  # going up is immediate
        elif t - self._mode_high_s < self.config.classifier.mode_hold_s:
            return  # going down waits for ``mode_hold_s`` of quiet
        if target != self.mode:
            events.append(MonitorEvent(t_s=t, kind="mode_changed", message=f"monitoring: {self.mode} -> {target}"))
            self.mode = target

    def explain_change(self, module_id: str, until_s: float) -> None:
        """The system itself (a playbook step, a repair) changed an actuator in ``module_id``: the step it caused in the telemetry is
        not a fault, so a NEW ML diagnosis of an equipment fault there is not trusted until ``until_s`` (its features look 6 h back);
        one that is already open goes on. The stage A subsystems that are abnormal now are held too (``AnomalyDetector.forget``): the step
        stays in their windows as long."""
        self._explained[module_id] = max(until_s, self._explained.get(module_id, 0.0))
        self.forget(module_id, "anomaly")

    def forget(self, module_id: str, emergency: str | None = None) -> None:
        """A repair was done in ``module_id``: the detectors drop their history there, so the emergency it caused clears
        after its ``clear_s`` instead of when the evidence has slid out of a window that may span hours. With ``emergency``
        only the detectors of that kind forget (the others keep the baselines they learned)."""
        for det in self.detectors:
            if emergency is None or self.specs[det.id].emergency == emergency:
                det.forget(module_id)

    def follow_search(self, emergency_id: str | None, candidates: frozenset[str] = frozenset(), scope: frozenset[str] = frozenset()) -> None:
        """A leak search runs for ``emergency_id`` (None: no search): the search, not the detectors, says where that event is.
        ``scope`` are the modules that shared it when the search started, ``candidates`` the ones that may still hold it."""
        self._search = (emergency_id, frozenset(candidates), frozenset(scope)) if emergency_id else None

    def contain(self, modules: frozenset[str]) -> None:
        """The crew has closed ``modules`` off for good (a sealed leak nobody patches): the detectors' signals about them are dropped from
        now on, and the emergencies open there end at once (their ``clear_s`` can be half an hour, with the whole crew in alarm)."""
        self._contained |= set(modules)
        for key, tr in list(self._tracks.items()):
            if tr.module_id in modules and tr.kind != "medical":
                del self._tracks[key]
                self._absorbed.append((tr, "the module is closed off"))

    def locate(self, emergency_id: str, module_id: str, unit: frozenset[str]) -> None:
        """The search ended: the event of ``emergency_id`` is in ``unit``. The emergency is about ``module_id`` from now on, unless
        it already names a module of the unit."""
        key = next((k for k, tr in self._tracks.items() if tr.id == emergency_id), None)
        if key is not None and self._tracks[key].module_id not in unit:
            self._move(key, module_id)

    def _move(self, key: tuple[str, str, str], module_id: str) -> None:
        """The emergency under ``key`` is about ``module_id`` from now on (same id, same history). One of the same kind that was
        already open there is the same event: it ends."""
        tr = self._tracks.pop(key)
        other = self._tracks.pop((key[0], module_id, key[2]), None)
        if other is not None:
            self._absorbed.append((other, "the same event as the one being searched"))
        tr.module_id = module_id
        self._tracks[(key[0], module_id, key[2])] = tr

    def _follow(self, signals: list[Signal]) -> list[Signal]:
        """While a leak search runs, the event it looks for is ONE emergency, wherever the detectors see it. Every hatch the search
        closes makes a new group of modules, each with the dip still in its windows, and each would open an emergency (and run a
        playbook) of its own. So the signals of the candidates all go to the emergency of the search (one per detector, the deepest);
        the emergency keeps its module while that is a candidate and moves to the deepest candidate when the search clears it. The
        modules the search has cleared only shared the event: their rate / concentration signals are dropped (a pressure floor stays
        about its module), and an emergency that was open there for the same event ends."""
        eid, cands, scope = self._search
        key = next((k for k, tr in self._tracks.items() if tr.id == eid), None)
        if key is None:
            return signals
        tr = self._tracks[key]
        mine = [s for s in signals if s.emergency == tr.kind and s.module_id in cands and not s.subject]
        if tr.module_id not in cands and mine:
            self._move(key, min(mine, key=lambda s: (not self._fusible(s), self._depth(s))).module_id)
        out: list[Signal] = []
        best: dict[str, Signal] = {}
        for s in signals:
            if s.emergency != tr.kind or s.module_id not in scope or s.subject:
                out.append(s)
            elif s.module_id in cands:
                if s.detector_id not in best or self._depth(s) < self._depth(best[s.detector_id]):
                    best[s.detector_id] = s
            elif not self._fusible(s):
                out.append(s)
        alive = {(s.emergency, s.module_id, s.subject or "") for s in out}
        for k, other in list(self._tracks.items()):
            if other is not tr and other.kind == tr.kind and other.module_id in scope and not other.subject and k not in alive:
                self._absorbed.append((self._tracks.pop(k), "the same event as the one being searched"))
        return out + [s.model_copy(update={"module_id": tr.module_id}) for s in best.values()]

    def _timing(self, spec: DetectorSpec, signal: Signal | None = None) -> tuple[float, float]:
        c: ClassifierConfig = self.config.classifier
        confirm, clear = spec.confirm_s, spec.clear_s
        cls = self.config.diagnosis.get(signal.cause or "") if spec.emergency == "diagnosis" and signal else None
        if cls is not None:  # a diagnosed class has its own timing (plan D7)
            confirm, clear = cls.confirm_s if cls.confirm_s is not None else confirm, cls.clear_s if cls.clear_s is not None else clear
        return (c.confirm_s if confirm is None else confirm, c.clear_s if clear is None else clear)

    def _merge_leaks(self, ctx: StepContext, signals: list[Signal]) -> list[Signal]:
        """``group_by: connected``: per detector and per group of modules joined by open hatches, keep the leak signal of the module
        whose pressure fell the most over the window (``Signal.drop_kpa``; through open hatches the RATES differ by a few percent,
        noise decides, but the leaking module accumulates a deficit the others do not); the others are the same leak seen through the
        hatches. A module that already has an open emergency of the group keeps it: through open hatches the pressures fall almost
        alike, so the "fastest" one would otherwise change from tick to tick and every change restarts the confirmation. Only the
        rate detectors (they carry a TRes) are fused, and a toxic release (the module with the highest concentration keeps it):
        the pressure floor of a module stays about that module."""
        parent: dict[str, str] = {}

        def find(x: str) -> str:
            while parent.setdefault(x, x) != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for h in ctx.tick.hatches:
            if h.open:
                parent[find(h.a)] = find(h.b)
        leaks = [s for s in signals if self._fusible(s)]
        tracked = [s for s in leaks if (s.emergency, s.module_id, s.subject or "") in self._tracks]
        best: dict[tuple[str, str], Signal] = {}
        for s in (*tracked, *leaks):  # the modules already tracked decide first; a group without one takes the fastest
            key = (s.detector_id, find(s.module_id))
            if key not in best or (self._depth(s) < self._depth(best[key]) and (s in tracked) == (best[key] in tracked)):
                best[key] = s
        return [s for s in signals if not self._fusible(s) or best[(s.detector_id, find(s.module_id))] is s]

    @staticmethod
    def _fusible(s: Signal) -> bool:
        """A rate detector's leak signal, or a toxic release: one event seen through the open hatches by several modules."""
        return s.value is not None and ((s.emergency == "depressurization" and s.tres_s is not None) or s.emergency == "toxic")

    @staticmethod
    def _depth(s: Signal) -> float:
        """Which module of a group holds the event (lower = more): the pressure that fell most; the highest concentration for a release."""
        if s.emergency == "toxic":
            return -s.value
        return s.drop_kpa if s.drop_kpa is not None else s.value

    def _emergency(self, tr: _Track, state: str, t: float, seen: bool) -> Emergency:
        return Emergency(id=tr.id, kind=tr.kind, module_id=tr.module_id, severity=tr.severity, state=state,
                         t_open_s=tr.t_open_s, t_update_s=t, detectors=tuple(sorted(tr.detectors)),
                         tres_s=tr.tres_s if seen else None, detail=tr.detail, subject=tr.subject,
                         cause=tr.cause, evidence=tr.evidence, alert_class=self.config.classifier.alert_class(tr.kind, tr.severity, tr.cause))

    def declare(self, kind: str, module_id: str, t: float, by: str | None) -> str:
        """A crew member raises the alarm by hand: confirmed at once, closed after ``clear_s`` unless detectors back it."""
        key = (kind, module_id, "")
        tr = self._tracks.get(key)
        if tr is None:
            self._count += 1
            c = self.config.classifier
            tr = _Track(id=f"{kind}:{module_id}:{self._count}", kind=kind, module_id=module_id, t_open_s=t,
                        confirm_s=c.confirm_s, clear_s=c.clear_s, severity="critical")
            self._tracks[key] = tr
            self._declared.append(MonitorEvent(t_s=t, kind="emergency_opened", emergency_id=tr.id, by=by,
                                               message=f"{kind} declared in {module_id}"))
        if not tr.confirmed:
            tr.confirmed = True
            self._declared.append(MonitorEvent(t_s=t, kind="emergency_confirmed", emergency_id=tr.id, by=by,
                                               message=f"{kind} confirmed in {module_id} (manual alarm)"))
        tr.last_signal_s, tr.detail = t, f"declared by {by or 'crew'}"
        return tr.id

    def step(self, ctx: StepContext, observations: list[Observation]) -> tuple[tuple[Emergency, ...], tuple[MonitorEvent, ...]]:
        t = ctx.tick.t_sim_s
        signals: list[Signal] = []
        for det in self.detectors:
            spec = self.specs[det.id]
            for s in det.detect(ctx, observations):
                if spec.emergency == "diagnosis":  # stage B: the class table says what it is
                    cls = self.config.diagnosis.get(s.cause or "")
                    # a NEW equipment diagnosis right after the system itself changed an actuator there is that change, not a fault
                    # (one already open goes on: it is what the playbook is reacting to)
                    if cls is not None and not (cls.emergency == "equipment" and t < self._explained.get(s.module_id, -1.0)
                                                and ("equipment", s.module_id, s.subject or "") not in self._tracks):
                        signals.append(s.model_copy(update={"emergency": cls.emergency, "severity": cls.severity}))
                else:
                    signals.append(s.model_copy(update={"emergency": spec.emergency, "severity": spec.severity}))

        if self._contained:  # a module the crew has closed off is not read any more (a person in it would still be: a medical signal follows the person)
            signals = [s for s in signals if s.emergency == "medical" or s.module_id not in self._contained]
        if self._search is not None:
            signals = self._follow(signals)
        if self.config.classifier.group_by == "connected":
            signals = self._merge_leaks(ctx, signals)
        # a module that is being depressurized has sensors that flatline at vacuum: the leak explains it, it is not a sensor fault
        signals = [s for s in signals if not (s.emergency == "sensor_fault" and any(
            tr.kind == "depressurization" and tr.module_id == s.module_id and tr.severity == "critical" for tr in self._tracks.values()))]
        events: list[MonitorEvent] = self._declared
        self._declared = []
        seen: set[tuple[str, str, str]] = set()
        for s in signals:
            # a medical emergency is about a PERSON, who moves: one track per crew member, whose module follows them (a track per module
            # restarted the confirmation at every move and left the old one open for its clear time)
            key = (s.emergency, "" if s.emergency == "medical" and s.subject else s.module_id, s.subject or "")
            seen.add(key)
            confirm_s, clear_s = self._timing(self.specs[s.detector_id], s)
            tr = self._tracks.get(key)
            if tr is None:
                self._count += 1
                tr = _Track(id=f"{s.emergency}:{s.subject or s.module_id}:{self._count}", kind=s.emergency,
                            module_id=s.module_id, t_open_s=t, confirm_s=confirm_s, clear_s=clear_s, subject=s.subject)
                self._tracks[key] = tr
                events.append(MonitorEvent(t_s=t, kind="emergency_opened", emergency_id=tr.id,
                                           message=f"{s.emergency} suspected{f' for {s.subject}' if s.subject else ''} "
                                                   f"in {s.module_id}: {s.detail}"))
                tr.severity = s.severity
            if not tr.seen_prev:
                tr.streak_start_s = t
            tr.last_signal_s = t
            tr.module_id = s.module_id
            tr.confirm_s, tr.clear_s = min(tr.confirm_s, confirm_s), max(tr.clear_s, clear_s)
            tr.detectors.add(s.detector_id)
            spec = self.specs[s.detector_id]
            cause = spec.cause or s.cause
            if cause is not None and self._rank[s.detector_id] < tr.cause_rank:
                tr.cause, tr.cause_rank = cause, self._rank[s.detector_id]
            if _SEVERITY_RANK[s.severity] > _SEVERITY_RANK[tr.severity]:
                tr.severity = s.severity
            if s.tres_s is not None:
                tr.tres_s = s.tres_s if tr.tres_s is None else min(tr.tres_s, s.tres_s)
            tr.detail = s.detail
            if s.evidence:
                tr.evidence = s.evidence

        out: list[Emergency] = []
        for tr, why in self._absorbed:  # it was the event of another emergency (a leak search said so), or its module is closed off: over at once
            events.append(MonitorEvent(t_s=t, kind="emergency_cleared", emergency_id=tr.id,
                                       message=f"{tr.kind} cleared in {tr.module_id}: {why}"))
            out.append(self._emergency(tr, "cleared", t, False))
        self._absorbed = []
        for key, tr in list(self._tracks.items()):
            cleared = key not in seen and t - tr.last_signal_s >= tr.clear_s
            if not tr.confirmed and key in seen and t - tr.streak_start_s >= tr.confirm_s:
                tr.confirmed = True
                events.append(MonitorEvent(t_s=t, kind="emergency_confirmed", emergency_id=tr.id,
                                           message=f"{tr.kind} confirmed{f' for {tr.subject}' if tr.subject else ''} "
                                                   f"in {tr.module_id}{f' ({tr.cause})' if tr.cause else ''}: {tr.detail}"))
            if cleared:
                events.append(MonitorEvent(t_s=t, kind="emergency_cleared", emergency_id=tr.id,
                                           message=f"{tr.kind} cleared in {tr.module_id}"))
                del self._tracks[key]
            out.append(self._emergency(tr, "cleared" if cleared else ("confirmed" if tr.confirmed else "suspected"), t, key in seen))
            tr.seen_prev = key in seen
            tr.tres_s, tr.detectors = None, set()  # recomputed from the next tick's signals
        self._update_mode(t, [e for e in out if e.state != "cleared"], events)
        self.scores = {d.id: round(d.last_score, 3) for d in self.detectors if hasattr(d, "last_score")}
        return tuple(out), tuple(events)
