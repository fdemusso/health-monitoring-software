"""Playbook executor: turns confirmed emergencies into actions, ISS style.

* ``auto`` steps run at once (reversible safing). ``confirm`` steps become a :class:`PendingAction` that
  any crew member (or the UI) can approve or reject until its deadline; on timeout ``on_timeout`` decides.
* Every executed action goes through the safety guard first: a hatch is never closed in a way that cuts an
  occupant off from a return vehicle (NASA SpaceOps 2023, "Safe Haven and Safe Return").
* When an emergency clears, actuators that were forced ``on``/``off`` go back to ``auto``. Hatches stay as
  they are: reopening a sealed module is a crew decision. So is restoring the power of a module: the responder only
  PROPOSES it (a ``confirm`` step that lapses if nobody answers). A sensor substitution is undone at once.

The responder only *decides*; the engine applies the returned actions on the next tick.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from ares3.schemas.monitor import MODULE_TEMPLATE, SUBJECT_TEMPLATE, ActionKind, ActionSpec, Playbook
from ares3.sdk.types import Action, Emergency, MonitorEvent, PendingAction

Guard = Callable[..., str | None]  # (action, also_closed=...) -> the reason to block an action, or None
ISOLATE = "isolate:"  # hatch target "isolate:USL": close every closable hatch of that module
SEARCH = "search:"  # hatch target "search:USL": find the leaking module by closing hatches (core/leaksearch.py), seeded with USL


class Responder:
    def __init__(self, playbooks: list[Playbook], actuators: set[str], hatches: set[frozenset[str]],
                 guard: Guard, modules: set[str] = frozenset(), closable: frozenset[frozenset[str]] | None = None,
                 sensors: set[str] = frozenset(), substitutes: Mapping[str, Sequence[str]] | None = None) -> None:
        self.playbooks = playbooks
        self.actuators = actuators
        self.hatches = hatches
        self.closable = hatches if closable is None else closable  # hatches that can be shut (not the vent openings)
        self.modules = modules
        self.sensors = sensors
        self.substitutes = substitutes or {}  # faulty sensor -> redundant sensors that see the same air, best first
        self.guard = guard
        self._started: set[tuple[str, str]] = set()  # (emergency id, severity) whose playbooks already ran
        self._where: dict[str, str] = {}  # emergency id -> the module its playbook ran for
        self._pending: dict[str, tuple[PendingAction, ActionSpec]] = {}
        self._forced: dict[str, list[tuple[str, str]]] = {}  # emergency id -> (kind, target) forced, restored on clear
        self._unpowered: dict[str, list[str]] = {}  # emergency id -> modules whose power the playbook cut
        self._substituted: dict[str, list[str]] = {}  # emergency id -> sensors replaced by a redundant one
        self._approved: dict[str, str | None] = {}
        self._rejected: dict[str, str | None] = {}
        self._outcome: dict[str, str] = {}  # action id -> executed / blocked / dropped, once it is not pending any more
        self._n = 0

    # ---- requests from the outside (ControlAPI) --------------------------------------------------
    def approve(self, action_id: str, by: str | None) -> None:
        if action_id not in self._pending:
            raise KeyError(f"no pending action {action_id}")
        self._approved.setdefault(action_id, by)  # the first approver is the one logged

    def reject(self, action_id: str, by: str | None) -> None:
        if action_id not in self._pending:
            raise KeyError(f"no pending action {action_id}")
        self._rejected[action_id] = by

    def propose(self, t: float, emergency_id: str, kind: ActionKind, target: str, command: str, *, value_id: str | None = None,
                reason: str = "", confirm_s: float = 300.0, events: list[MonitorEvent]) -> str:
        """A request that is not a step of a playbook (the crew's offer to patch a sealed module, ``core/leakrecovery.py``): it waits for
        an answer like any ``confirm`` step and is DISCARDED when nobody answers. Returns the action id; ``outcome`` says how it ended."""
        self._n += 1
        spec = ActionSpec(do=kind, target=target, command=command, value_id=value_id, level="confirm", confirm_timeout_s=confirm_s,
                          on_timeout="discard", reason=reason)
        action = Action(id=f"a{self._n}", emergency_id=emergency_id, kind=kind, target=target, command=command, value_id=value_id,
                        level="confirm", reason=reason)
        self._pending[action.id] = (PendingAction(action=action, t_proposed_s=t, deadline_s=t + confirm_s, on_timeout="discard"), spec)
        events.append(MonitorEvent(t_s=t, kind="action_proposed", emergency_id=emergency_id, action_id=action.id,
                                   message=f"proposed: {self._describe(action)} (confirm within {confirm_s:.0f} s)"))
        return action.id

    @property
    def pending(self) -> tuple[PendingAction, ...]:
        return tuple(pa for pa, _ in self._pending.values())

    # ---- one tick --------------------------------------------------------------------------------
    def step(self, t: float, emergencies: tuple[Emergency, ...]) -> tuple[list[Action], list[MonitorEvent]]:
        run: list[Action] = []
        events: list[MonitorEvent] = []

        for em in emergencies:
            if em.state == "confirmed" and (em.id, em.severity) not in self._started:
                self._started.add((em.id, em.severity))  # a worse severity later runs its own playbook once more
                self._where[em.id] = em.module_id
                self._start(t, em, run, events)
            elif em.state == "confirmed" and self._where[em.id] != em.module_id:
                self._move(t, em, self._where[em.id], run, events)
                self._where[em.id] = em.module_id
            elif em.state == "cleared":
                self._where.pop(em.id, None)
                self._finish(t, em, run, events)

        for aid, by in self._approved.items():
            pa, _ = self._pending.pop(aid)
            events.append(MonitorEvent(t_s=t, kind="action_approved", emergency_id=pa.action.emergency_id, action_id=aid,
                                       by=by, message=f"approved: {self._describe(pa.action)}"))
            self._execute(t, pa.action, run, events)
        for aid, by in self._rejected.items():
            if aid in self._pending:  # an approval of the same action in the same tick wins
                pa, _ = self._pending.pop(aid)
                self._outcome[aid] = "dropped"
                events.append(MonitorEvent(t_s=t, kind="action_rejected", emergency_id=pa.action.emergency_id,
                                           action_id=aid, by=by, message=f"rejected: {self._describe(pa.action)}"))
        self._approved.clear()
        self._rejected.clear()

        for aid, (pa, _) in list(self._pending.items()):
            if t < pa.deadline_s:
                continue
            del self._pending[aid]
            if pa.on_timeout == "execute":
                events.append(MonitorEvent(t_s=t, kind="action_expired_executed", emergency_id=pa.action.emergency_id,
                                           action_id=aid, message=f"no answer, going ahead: {self._describe(pa.action)}"))
                self._execute(t, pa.action, run, events)
            else:
                self._outcome[aid] = "dropped"
                events.append(MonitorEvent(t_s=t, kind="action_expired_discarded", emergency_id=pa.action.emergency_id,
                                           action_id=aid, message=f"no answer, dropped: {self._describe(pa.action)}"))
        return run, events

    # ---- internals -------------------------------------------------------------------------------
    @staticmethod
    def _describe(a: Action) -> str:
        return (f"{a.kind} {a.target} -> {a.command}" + (f" {a.value_id}" if a.value_id else "")
                + (f" ({a.reason})" if a.reason else ""))

    def _start(self, t: float, em: Emergency, run: list[Action], events: list[MonitorEvent]) -> None:
        specs = [s for pb in self.playbooks if pb.emergency == em.kind and pb.severity in (None, em.severity)
                 for s in pb.actions]
        for spec in specs:
            self.run_spec(t, em, spec, run, events)

    def _move(self, t: float, em: Emergency, old: str, run: list[Action], events: list[MonitorEvent]) -> None:
        """The emergency is about another module than the one its playbook ran for (the leak search found where the event really
        is; a person in trouble moved): the reversible steps about ``{module}`` (fans, an actuator of the module) are undone in the
        old one and run for the new one. Hatches and power are not repeated: the search seals the module itself."""
        specs = [s for pb in self.playbooks if pb.emergency == em.kind and pb.severity in (None, em.severity) for s in pb.actions
                 if MODULE_TEMPLATE in s.target and s.do in ("actuator", "ventilation")]
        forced = self._forced.get(em.id, [])
        for spec in specs:
            entry = (spec.do, spec.target.replace(MODULE_TEMPLATE, old))
            if entry in forced:
                forced.remove(entry)
                self._n += 1
                a = Action(id=f"a{self._n}", emergency_id=em.id, kind=spec.do, target=entry[1],
                           command="auto" if spec.do == "actuator" else "on",
                           reason=f"the emergency is in {em.module_id}, not here: back to automatic control")
                run.append(a)
                events.append(MonitorEvent(t_s=t, kind="action_executed", emergency_id=em.id, action_id=a.id,
                                           message=self._describe(a)))
            self.run_spec(t, em, spec, run, events)

    def run_spec(self, t: float, em: Emergency, spec: ActionSpec, run: list[Action], events: list[MonitorEvent]) -> str | None:
        """Run one step for ``em`` (a playbook step, or an ``action`` step of a procedure): ``auto`` at once, ``confirm`` as a
        proposal. Returns the id of the action, or None when the step does not apply to this emergency (module filters)."""
        if (spec.in_modules is not None and em.module_id not in spec.in_modules) or em.module_id in spec.except_modules:
            return None
        target = spec.target.replace(MODULE_TEMPLATE, em.module_id).replace(SUBJECT_TEMPLATE, em.subject or "")
        if spec.do == "hatch" and not target.startswith((ISOLATE, SEARCH)) and len(set(target.split(":"))) == 1:
            return None  # "hab:hab": the playbook step is about the hatch between this module and another: none here
        value_id = spec.value_id
        if spec.do == "sensor" and spec.command == "substitute" and "~" in target:
            # two redundant sensors disagree and nothing says which one is wrong: nothing to substitute, the crew is told to check them
            self._n += 1
            action = Action(id=f"a{self._n}", emergency_id=em.id, kind="announce", target="crew", command="sensor_mismatch",
                            reason=f"{target.replace('~', ' and ')} disagree and neither is known to be wrong: check them against a portable instrument")
            self._execute(t, action, run, events)
            return action.id
        self._n += 1
        if spec.do == "sensor" and spec.command == "substitute" and value_id in (None, "auto"):
            value_id = next((c for c in self.substitutes.get(target, ()) if c != target), None)
        action = Action(id=f"a{self._n}", emergency_id=em.id, kind=spec.do,
                        target=target, command=spec.command, value=spec.value, value_id=value_id,
                        level=spec.level, reversible=spec.reversible, reason=spec.reason)
        problem = self._unknown_target(action)
        if problem:
            self._outcome[action.id] = "blocked"
            events.append(MonitorEvent(t_s=t, kind="action_blocked", emergency_id=em.id, action_id=action.id,
                                       message=f"skipped {self._describe(action)}: {problem}"))
        elif spec.level == "auto":
            self._execute(t, action, run, events)
        else:
            pa = PendingAction(action=action, t_proposed_s=t, deadline_s=t + spec.confirm_timeout_s,
                               on_timeout=spec.on_timeout)
            self._pending[action.id] = (pa, spec)
            events.append(MonitorEvent(t_s=t, kind="action_proposed", emergency_id=em.id, action_id=action.id,
                                       message=f"proposed: {self._describe(action)} "
                                               f"(confirm within {spec.confirm_timeout_s:.0f} s)"))
        return action.id

    def outcome(self, action_id: str) -> str:
        """``pending`` (waiting for a human), ``executed``, ``blocked`` (the guard or an unknown target) or ``dropped``
        (rejected, expired, or the emergency ended)."""
        return "pending" if action_id in self._pending else self._outcome.get(action_id, "dropped")

    def _unknown_target(self, a: Action) -> str | None:
        if a.kind == "actuator" and a.target not in self.actuators:
            return f"no actuator {a.target}"
        if a.kind in ("ventilation", "extinguish", "power", "repair") and a.target not in self.modules:
            return f"no module {a.target}"
        if a.kind == "sensor":
            if a.target not in self.sensors:
                return f"no sensor {a.target}" if a.target else "no sensor named by the emergency"
            if a.command == "substitute" and (a.value_id is None or a.value_id not in self.sensors):
                return f"no redundant sensor for {a.target}"
        if a.kind == "hatch" and a.target.startswith((ISOLATE, SEARCH)):
            module = a.target.split(":", 1)[1]
            return None if module in self.modules else f"no module {module}"
        if a.kind == "hatch":
            ends = a.target.split(":")
            if len(ends) != 2 or frozenset(ends) not in self.hatches:
                return f"no hatch {a.target}"
        return None

    def _isolate(self, t: float, a: Action, run: list[Action], events: list[MonitorEvent]) -> None:
        """Close every closable hatch of a module, each one through the guard (the ones already closed by this step count)."""
        module = a.target[len(ISOLATE):]
        closed: set[frozenset[str]] = set()
        for pair in sorted(self.closable, key=sorted):
            if module not in pair:
                continue
            (other,) = pair - {module}
            sub = a.model_copy(update={"target": f"{module}:{other}", "command": "close"})
            reason = self.guard(sub, also_closed=frozenset(closed))
            if reason:
                events.append(MonitorEvent(t_s=t, kind="action_blocked", emergency_id=a.emergency_id, action_id=a.id,
                                           message=f"blocked {self._describe(sub)}: {reason}"))
                continue
            closed.add(pair)
            run.append(sub)
            events.append(MonitorEvent(t_s=t, kind="action_executed", emergency_id=a.emergency_id, action_id=a.id,
                                       message=self._describe(sub)))

    def _execute(self, t: float, a: Action, run: list[Action], events: list[MonitorEvent]) -> None:
        if a.kind == "hatch" and a.target.startswith(ISOLATE):
            return self._isolate(t, a, run, events)
        if a.kind == "hatch" and a.target.startswith(SEARCH):  # the engine hands it to the leak search, which has its own guard
            self._outcome[a.id] = "executed"
            run.append(a)
            events.append(MonitorEvent(t_s=t, kind="action_executed", emergency_id=a.emergency_id, action_id=a.id,
                                       message=f"hatch {a.target} (find the leak by closing the hatches between the modules)"))
            return
        reason = self.guard(a)
        if reason:
            self._outcome[a.id] = "blocked"
            events.append(MonitorEvent(t_s=t, kind="action_blocked", emergency_id=a.emergency_id, action_id=a.id,
                                       message=f"blocked {self._describe(a)}: {reason}"))
            return
        forced = a.command == "off" or (a.kind == "actuator" and a.command == "on")  # ventilation is only ever forced off
        if a.kind in ("actuator", "ventilation") and forced and a.reversible:
            self._forced.setdefault(a.emergency_id, []).append((a.kind, a.target))
        if a.kind == "power" and a.command == "off":
            self._unpowered.setdefault(a.emergency_id, []).append(a.target)
        elif a.kind == "sensor" and a.command == "substitute":
            self._substituted.setdefault(a.emergency_id, []).append(a.target)
        self._outcome[a.id] = "executed"
        run.append(a)
        events.append(MonitorEvent(t_s=t, kind="action_executed", emergency_id=a.emergency_id, action_id=a.id,
                                   message=self._describe(a)))

    def _finish(self, t: float, em: Emergency, run: list[Action], events: list[MonitorEvent]) -> None:
        for aid, (pa, _) in list(self._pending.items()):
            if pa.action.emergency_id == em.id:
                del self._pending[aid]
                self._outcome[aid] = "dropped"
                events.append(MonitorEvent(t_s=t, kind="action_expired_discarded", emergency_id=em.id, action_id=aid,
                                           message=f"emergency over, dropped: {self._describe(pa.action)}"))
        for module in self._unpowered.pop(em.id, []):  # restoring power is proposed to the crew; if nobody answers in time it is done (a module left dark would never come back)
            self._n += 1
            spec = ActionSpec(do="power", target=module, command="on", level="confirm", confirm_timeout_s=600.0,
                              on_timeout="execute", reason="the emergency is over: restore the power of the module")
            action = Action(id=f"a{self._n}", emergency_id=em.id, kind="power", target=module, command="on", level="confirm",
                            reason=spec.reason)
            self._pending[action.id] = (PendingAction(action=action, t_proposed_s=t, deadline_s=t + spec.confirm_timeout_s,
                                                      on_timeout="execute"), spec)
            events.append(MonitorEvent(t_s=t, kind="action_proposed", emergency_id=em.id, action_id=action.id,
                                       message=f"proposed: {self._describe(action)} (confirm within 600 s)"))
        for sensor in self._substituted.pop(em.id, []):  # the control loops read their own sensor again
            self._n += 1
            a = Action(id=f"a{self._n}", emergency_id=em.id, kind="sensor", target=sensor, command="restore",
                       reason="emergency cleared: back to the sensor's own reading")
            run.append(a)
            events.append(MonitorEvent(t_s=t, kind="action_executed", emergency_id=em.id, action_id=a.id,
                                       message=self._describe(a)))
        for kind, target in self._forced.pop(em.id, []):
            self._n += 1
            a = Action(id=f"a{self._n}", emergency_id=em.id, kind=kind, target=target,
                       command="auto" if kind == "actuator" else "on",
                       reason="emergency cleared: back to automatic control")
            run.append(a)
            events.append(MonitorEvent(t_s=t, kind="action_executed", emergency_id=em.id, action_id=a.id,
                                       message=self._describe(a)))
