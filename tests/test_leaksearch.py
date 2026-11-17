"""The leak search (core/leaksearch.py) on a made-up station: a hub with a cabin that cannot be closed, three modules and a vehicle."""

import random
from types import SimpleNamespace

from ares3.core.leaksearch import MAX_SEARCH_S, MIN_OBSERVE_S, LeakSearch
from ares3.sdk.types import HatchState, Observation

MODULES = ["HUB", "CAB", "A", "B", "C", "boat"]
HATCHES = [("HUB", "A", True), ("HUB", "B", True), ("HUB", "C", True), ("HUB", "CAB", False), ("HUB", "boat", True)]


class _Station:
    """Pressures that follow the hatches: the modules joined by open hatches share one pressure, and the group that holds the
    hole falls (the smaller the group, the faster). Each module has one probe with the noise of the station's (0.05 kPa)."""

    def __init__(self, leak: str, rate_kpa_s: float = 0.02, in_the_way: tuple[str, str] | None = None, stuck: tuple[str, str] | None = None):
        self.open = {frozenset((a, b)): b != "boat" for a, b, _ in HATCHES}
        self.p = dict.fromkeys(MODULES, 101.3)
        self.leak, self.rate = leak, rate_kpa_s
        self.in_the_way = frozenset(in_the_way) if in_the_way else None  # a hatch the guard refuses (someone behind it)
        self.stuck = frozenset(stuck) if stuck else None
        self.rng = random.Random(7)
        self.t = 0.0
        self.search = LeakSearch(MODULES, HATCHES, {"boat"}, self.guard)
        self.events = []

    def guard(self, action, also_closed=frozenset()):
        return "would cut someone off from the return vehicle" if frozenset(action.target.split(":")) == self.in_the_way else None

    def tick(self):
        return SimpleNamespace(hatches=[HatchState(a=a, b=b, diffusion_coeff=0.1, open=self.open[frozenset((a, b))], closable=c)
                                        for a, b, c in HATCHES])

    def _group(self, module):
        group, todo = {module}, [module]
        while todo:
            m = todo.pop()
            for pair, is_open in self.open.items():
                if is_open and m in pair:
                    (other,) = pair - {m}
                    if other not in group:
                        group.add(other)
                        todo.append(other)
        return group

    def step(self):
        self.t += 1.0
        group = self._group(self.leak)
        level = sum(self.p[m] for m in group) / len(group) - self.rate * 5 / len(group)  # the same hole empties a small group faster
        for m in group:
            self.p[m] = level
        obs = [Observation(tick=int(self.t), t_s=self.t, sensor_id=f"{m}_P", entity_id=m, metric="P",
                           value=self.p[m] + self.rng.gauss(0.0, 0.05), value_true=self.p[m]) for m in MODULES if m != "CAB"]
        acts, events, _ = self.search.step(self.t, self.tick(), obs)
        self.events += events
        for a in acts:  # the engine applies them on the next tick
            pair = frozenset(a.target.split(":"))
            if pair != self.stuck:
                self.open[pair] = a.command == "open"

    def run(self, prior: str, max_s: float = 400.0):
        self.events += self.search.start(self.t, "em", prior, self.tick())
        located = None
        while self.t < max_s and located is None:
            self.step()
            located = self.search.located
        return located

    def closed(self):
        return {tuple(sorted(pair)) for pair, is_open in self.open.items() if not is_open and "boat" not in pair}


def test_every_hatch_is_closed_at_once_and_one_look_finds_the_module_that_keeps_falling():
    st = _Station(leak="B")
    located = st.run(prior="A")  # the monitor blamed the wrong module: through open hatches they all fall alike
    assert located == ("em", "B", frozenset({"B"}))
    assert st.t <= MIN_OBSERVE_S + 10  # one round: every unit was on its own air from the first tick
    assert st.closed() == {("B", "HUB")}  # B is sealed, the hatches closed only to look are open again
    assert [e.kind for e in st.events] == ["leak_search_started", "leak_cut", "leak_cut", "leak_located"]


def test_a_leak_in_the_hub_seals_the_hub_with_the_cabin_that_cannot_be_closed():
    st = _Station(leak="HUB")
    located = st.run(prior="A")
    assert located == ("em", "HUB", frozenset({"HUB", "CAB"}))  # named after the module that has a probe
    assert st.t <= MIN_OBSERVE_S + 10
    assert st.closed() == {("A", "HUB"), ("B", "HUB"), ("C", "HUB")}


def test_a_hatch_on_the_crews_way_to_the_vehicle_stays_open_and_is_cut_in_a_second_round():
    st = _Station(leak="A", in_the_way=("HUB", "A"))
    st.events += st.search.start(st.t, "em", "C", st.tick())
    while st.search.located is None and st.t < 400:
        st.step()
        if any("is healthy" in e.message for e in st.events):
            st.in_the_way = None  # by the second round the crew has gathered next to the vehicle
    assert st.search.located == ("em", "A", frozenset({"A"}))
    first = next(e.message for e in st.events if e.kind == "leak_cut")
    assert "2 hatch(es) closed" in first and "A:HUB left open" in first
    assert st.t <= 2 * (MIN_OBSERVE_S + 10)
    assert st.closed() == {("A", "HUB")}


def test_a_hatch_that_does_not_close_does_not_hang_the_search():
    st = _Station(leak="B", stuck=("HUB", "B"))
    located = st.run(prior="B", max_s=MAX_SEARCH_S)
    assert located is not None and "B" in located[2]  # B and the hub cannot be told apart: what was blamed is sealed
    assert st.t < 100  # and not after waiting for a hatch that will never close
