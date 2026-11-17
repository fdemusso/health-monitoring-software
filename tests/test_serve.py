import asyncio
import json

import pytest

from ares3.schemas.faults import FaultSpec
from ares3.serve import Session

_FIRE = {"id": "dbg", "type": "fire", "targets": ["lab"], "start_s": 0, "params": {"heat_w": 1000},
         "anomaly_type": "fire", "priority": 10}


def _cmd(cmd, rid=1, **args):
    return {"type": "command", "id": rid, "cmd": cmd, "args": args}


def test_frame_carries_the_events_of_every_skipped_tick(station):
    s = Session(station, paused=True)
    s.handle(_cmd("inject_event", fault=_FIRE))
    s.advance(200)
    tick = json.loads(s.frame())["tick"]
    assert tick["tick"] == 199 and {"emergencies", "pending_actions", "monitor_events"} <= tick.keys()
    assert any(e["kind"] == "emergency_confirmed" for e in tick["monitor_events"])  # confirmed several ticks before the frame
    s.advance(1)
    assert all(e["kind"] != "emergency_confirmed" for e in json.loads(s.frame())["tick"]["monitor_events"])  # sent once


def test_commands_drive_the_engine(station):
    s = Session(station, paused=True)
    r = s.handle(_cmd("inject_event", rid="a", fault=_FIRE))
    assert r["ok"] and r["id"] == "a" and r["data"]["id"] == "dbg"
    pending = []
    for _ in range(300):  # until the monitor has confirmed the fire and proposes the extinguisher
        s.advance(1)
        pending = json.loads(s.frame())["tick"]["pending_actions"]
        if pending:
            break
    assert pending
    assert s.handle(_cmd("approve_action", action_id=pending[0]["action"]["id"], by="ui"))["ok"]
    assert s.handle(_cmd("declare_emergency", kind="fire", module_id="hab"))["data"]
    assert s.handle(_cmd("stop_event", fault_id="dbg"))["ok"]


def test_bad_messages_are_replies_not_crashes(station):
    s = Session(station, paused=True)
    for msg in (None, "x", {"type": "command"}, _cmd("nope"), _cmd("approve_action", action_id="zzz"),
                _cmd("inject_event", fault={"id": "x"}), _cmd("inject_event"), _cmd("set_speed", speed=-1)):
        r = s.handle(msg)
        assert r["ok"] is False and r["error"]


def test_pause_speed_and_reset(station):
    s = Session(station, paused=True, speed=5.0)
    s.advance(10)
    assert s.handle(_cmd("set_speed", speed=60))["ok"] and s.speed == 60.0
    s.handle(_cmd("resume"))
    assert s.paused is False
    s.handle(_cmd("reset"))
    assert s.frame() is None
    s.advance(1)
    assert json.loads(s.frame())["tick"]["tick"] == 0


def test_pacing_loop_runs_at_the_requested_speed(station):
    s = Session(station, speed=100.0, max_fps=50.0)  # dt 1 s -> 100 ticks per real second
    frames: list[str] = []

    async def go():
        task = asyncio.create_task(s.run(frames.append))
        await asyncio.sleep(0.5)
        task.cancel()

    asyncio.run(go())
    assert frames
    assert 20 <= json.loads(frames[-1])["tick"]["tick"] <= 80


def test_websocket_end_to_end(station):
    pytest.importorskip("websockets")
    from websockets.asyncio.client import connect

    from ares3.serve.server import serve

    async def go():
        s = Session(station, speed=200.0, max_fps=20.0)
        ready = asyncio.get_running_loop().create_future()
        server = asyncio.create_task(serve(s, "127.0.0.1", 0, ready))
        port = await ready
        try:
            async with connect(f"ws://127.0.0.1:{port}") as ws:
                assert json.loads(await ws.recv())["type"] == "hello"
                await ws.send(json.dumps(_cmd("inject_event", rid=7, fault=_FIRE)))
                seen_result, tick = False, None
                while not (seen_result and tick and tick["emergencies"]):
                    m = json.loads(await asyncio.wait_for(ws.recv(), 10))
                    if m["type"] == "result":
                        assert m["id"] == 7 and m["ok"]
                        seen_result = True
                    elif m["type"] == "tick":
                        tick = m["tick"]
                assert tick["emergencies"][0]["kind"] == "fire"
        finally:
            server.cancel()
            await asyncio.wait([server], timeout=5)

    asyncio.run(go())


def test_ack_step_closes_a_procedure_step_from_the_ui(station):
    s = Session(station, paused=True)
    s.engine.procedures.follow = False  # nobody but the UI closes steps
    s.handle(_cmd("declare_emergency", kind="medical", module_id="hab"))
    procedure = None
    for _ in range(10):
        s.advance(1)
        procs = json.loads(s.frame())["tick"]["procedures"]
        if procs:
            procedure = procs[0]
            break
    assert procedure and procedure["current"] == "s1" and procedure["steps"][0]["status"] == "active"
    tick = json.loads(s.frame())["tick"]
    assert tick["monitor_mode"] == "reaction" and tick["ml"] == {} and tick["powered_off"] == []
    assert s.handle(_cmd("ack_step", procedure_id=procedure["id"], step_id="s1", by="ui-user"))["ok"]
    s.advance(1)
    step = json.loads(s.frame())["tick"]["procedures"][0]["steps"][0]
    assert step["status"] == "done" and step["by"] == "ui-user"
    assert s.handle(_cmd("ack_step", procedure_id=procedure["id"], step_id="zzz"))["ok"] is False


def test_warm_up_fills_the_history_a_new_client_receives(station):
    s = Session(station, paused=True)
    assert s.history() is None  # nothing recorded yet: no message
    progress = []
    s.warm_up(1200, progress.append)
    msg = json.loads(s.history())
    assert msg["type"] == "history" and len(msg["samples"]) == 20  # one per simulated minute
    first = msg["samples"][0]
    assert {"t_sim_s", "npcs", "modules"} <= first.keys() and first["npcs"] and first["modules"]
    assert msg["samples"][1]["t_sim_s"] - first["t_sim_s"] == 60.0
    assert progress[-1] == 1.0
    assert json.loads(s.frame())["tick"]["tick"] == 1199 and json.loads(s.frame())["tick"]["monitor_events"] == []  # the hours before are not replayed
    s.handle(_cmd("reset"))
    assert s.history() is None  # a reset starts cold


def test_history_is_capped_at_six_hours(station):
    s = Session(station, paused=True)
    s.advance(7 * 3600)
    assert len(json.loads(s.history())["samples"]) == 360


def test_token_makes_an_operator_and_origins_are_checked(station):
    pytest.importorskip("websockets")
    from websockets.asyncio.client import connect
    from websockets.exceptions import InvalidStatus

    from ares3.serve.server import serve

    async def go():
        s = Session(station, speed=50.0, max_fps=20.0, max_speed=200.0)
        ready = asyncio.get_running_loop().create_future()
        server = asyncio.create_task(serve(s, "127.0.0.1", 0, ready, token="s3cret", origins=["https://ares.example"]))
        port = await ready
        try:
            async def ask(url, cmd, **kw):
                async with connect(url, **kw) as ws:
                    hello = json.loads(await ws.recv())
                    await ws.send(json.dumps(_cmd(cmd, rid=3, **({"speed": 100000} if cmd == "set_speed" else {}))))
                    while (m := json.loads(await ws.recv()))["type"] != "result":
                        pass
                    return hello["role"], m

            ok = {"origin": "https://ares.example"}
            role, reply = await ask(f"ws://127.0.0.1:{port}/?token=s3cret", "pause", **ok)
            assert role == "operator" and reply["ok"]
            role, reply = await ask(f"ws://127.0.0.1:{port}/", "pause", **ok)  # no token: watches only
            assert role == "viewer" and not reply["ok"] and "read-only" in reply["error"]
            role, reply = await ask(f"ws://127.0.0.1:{port}/?token=wrong", "pause", **ok)
            assert role == "viewer" and not reply["ok"]
            _, reply = await ask(f"ws://127.0.0.1:{port}/?token=s3cret", "set_speed", **ok)  # the server's own ceiling
            assert not reply["ok"] and "200" in reply["error"]
            with pytest.raises(InvalidStatus) as err:  # a page of another site
                await ask(f"ws://127.0.0.1:{port}/?token=s3cret", "pause", origin="https://evil.example")
            assert err.value.response.status_code == 403
            role, _ = await ask(f"ws://127.0.0.1:{port}/?token=s3cret", "pause")  # a script sends no Origin
            assert role == "operator"
        finally:
            server.cancel()
            await asyncio.wait([server], timeout=5)

    asyncio.run(go())


def test_a_viewer_may_send_only_the_guest_commands(station):
    pytest.importorskip("websockets")
    from websockets.asyncio.client import connect

    from ares3.serve.server import serve

    async def go():
        s = Session(station, speed=50.0, max_fps=20.0)
        ready = asyncio.get_running_loop().create_future()
        server = asyncio.create_task(serve(s, "127.0.0.1", 0, ready, token="s3cret", guest_commands=frozenset({"approve_action"})))
        port = await ready
        try:
            async with connect(f"ws://127.0.0.1:{port}/") as ws:  # a visitor, no token
                assert json.loads(await ws.recv())["role"] == "viewer"

                async def reply(cmd, **args):
                    await ws.send(json.dumps(_cmd(cmd, rid=9, **args)))
                    while (m := json.loads(await ws.recv()))["type"] != "result":
                        pass
                    return m

                allowed = await reply("approve_action", action_id="nope")  # reaches the session: its own error, not the read-only one
                assert "read-only" not in allowed.get("error", "")
                refused = await reply("pause")
                assert not refused["ok"] and "'pause' needs the operator token" in refused["error"]
        finally:
            server.cancel()
            await asyncio.wait([server], timeout=5)

    asyncio.run(go())


def test_a_server_with_nobody_connected_stands_still(station):
    async def go():
        s = Session(station, speed=500.0, max_fps=50.0, pause_when_idle=True)
        task = asyncio.create_task(s.run(lambda frame: None))
        try:
            await asyncio.sleep(0.3)
            assert s._latest is None  # nobody watches: no tick was made
            s.watchers = 1
            await asyncio.sleep(0.5)
            assert s._latest is not None and s._latest.tick > 50  # the first visitor wakes it
            s.watchers = 0
            stopped = s._latest.tick
            await asyncio.sleep(0.4)
            assert s._latest.tick - stopped < 5  # and it stops again
        finally:
            task.cancel()
            await asyncio.wait([task], timeout=5)

    asyncio.run(go())


def test_a_warm_up_that_is_served_reports_progress_and_refuses_commands(station):
    s = Session(station, paused=True)
    frames, during = [], []

    def emit(frame):
        frames.append(json.loads(frame))
        if len(frames) == 1:  # a client that asks something while the engine is running ahead
            during.append((json.loads(s.hello())["state"], s.history(), s.handle(_cmd("pause"))))

    asyncio.run(s.warm_up_async(1200, emit, chunk=100, report_every_s=0))
    state, history, reply = during[0]
    assert state == "warming" and history is None and not reply["ok"] and "warming up" in reply["error"]
    kinds = [f["type"] for f in frames]
    assert kinds[-2:] == ["history", "ready"] and kinds.count("warming") >= 3
    progress = [f["progress"] for f in frames if f["type"] == "warming"]
    assert progress == sorted(progress) and progress[-1] == 1.0 and frames[0]["total_s"] == 1200.0
    assert len(frames[-2]["samples"]) == 20  # the charts of every client start full
    assert json.loads(s.hello())["state"] == "live" and s.handle(_cmd("pause"))["ok"]
    assert json.loads(s.frame())["tick"]["monitor_events"] == []  # the hours before are not replayed


def test_history_and_frames_carry_what_the_wearables_read(station):
    s = Session(station, paused=True)
    s.advance(1200)
    msg = json.loads(s.history())
    assert len(msg["vitals"]) == 120 and msg["vitals"][1]["t_sim_s"] - msg["vitals"][0]["t_sim_s"] == 10.0  # one per 10 simulated s
    crew = next(iter(json.loads(s.frame())["tick"]["npcs"]))
    assert {"hr", "spo2"} <= msg["vitals"][-1]["w"][crew].keys()
    frame = json.loads(s.frame())
    assert frame["wearables"][crew]["hr"] != frame["tick"]["npcs"][crew]["vitals"]["hr"]  # measured (noisy), not the ground truth
    s.advance(7 * 3600)
    assert len(json.loads(s.history())["vitals"]) == 2160


def test_hello_carries_the_procedure_catalog(station):
    s = Session(station, paused=True)
    procs = json.loads(s.hello())["procedures"]
    assert procs and all({"id", "emergency", "cause", "title", "steps"} <= p.keys() for p in procs)
    assert all(st["kind"] in {"instruction", "action", "check", "question", "escalate"} for p in procs for st in p["steps"])


def test_warm_up_cache_restores_the_same_state(station, tmp_path):
    from ares3.serve import cache

    key = cache.cache_key(station, 600)
    assert cache.cache_key(station, 1200) != key  # another warm-up length, another cache
    a = Session(station, paused=True)
    assert not cache.load(a, tmp_path, key)  # nothing cached yet: the session is untouched
    a.warm_up(600)
    assert cache.save(a, tmp_path, key) is not None
    b = Session(station, paused=True)
    assert cache.load(b, tmp_path, key) and b.state == "live"
    assert json.loads(b.history()) == json.loads(a.history())
    a.advance(30)
    b.advance(30)
    assert json.loads(a.frame())["tick"] == json.loads(b.frame())["tick"]  # the restored engine continues exactly like the original


def test_warm_up_cache_keeps_only_the_latest_and_survives_garbage(station, tmp_path):
    from ares3.serve import cache

    s = Session(station, paused=True)
    s.warm_up(60)
    cache.save(s, tmp_path, "old")
    cache.save(s, tmp_path, "new")
    assert [p.name for p in tmp_path.glob("warmup-*.pkl")] == ["warmup-new.pkl"]
    (tmp_path / "warmup-bad.pkl").write_bytes(b"not a pickle")
    assert not cache.load(Session(station, paused=True), tmp_path, "bad")  # unreadable: warm up normally


_POISON = [
    {"id": "p1", "type": "leak", "targets": ["hab"], "params": {"kg_day": "x"}},
    {"id": "p2", "type": "fire", "targets": ["hab"], "params": {"heat_w": 1e999}},
    {"id": "p3", "type": "leak", "targets": ["hab"], "params": {"kg_day": 1e30}},
    {"id": "p4", "type": "leak", "targets": ["hab"], "params": {"steps": [[0, [[[[1]]]]]]}},
]


def test_a_visitor_cannot_inject_poisoned_fault_params(station):
    s = Session(station, paused=True)
    for f in _POISON:
        r = s.handle(_cmd("inject_event", fault=f))
        assert r["ok"] is False and "param" in r["error"], f
    assert s.handle(_cmd("inject_event", fault={"id": "ok", "type": "fire", "targets": ["hab"], "params": {"heat_w": 1000}}))["ok"]
    for bad in ({"fault": "x"}, {"fault": None}):  # wrong shapes are replies, not dropped connections
        assert s.handle(_cmd("inject_event", **bad))["ok"] is False
    assert s.handle({"type": "command", "id": 1, "cmd": "pause", "args": [1]})["ok"] is False


def test_too_many_injected_faults_are_refused(station):
    s = Session(station, paused=True)
    for i in range(200):
        assert s.handle(_cmd("inject_event", fault={"id": f"f{i}", "type": "co2_source", "targets": ["hab"], "params": {"mol_s": 0.0}}))["ok"]
    assert "too many" in s.handle(_cmd("inject_event", fault={"id": "x", "type": "co2_source", "targets": ["hab"]}))["error"]
    s.handle(_cmd("reset"))
    assert s.handle(_cmd("inject_event", fault={"id": "x", "type": "co2_source", "targets": ["hab"]}))["ok"]


def test_an_engine_failure_resets_the_simulation_instead_of_freezing_it(station):
    s = Session(station, paused=True)
    s.advance(5)
    s.engine.injector.add(FaultSpec(id="boom", type="leak", targets=["hab"], start_s=0, params={"kg_day": "x"}))  # bypasses the check
    s.advance(5)
    assert s.resets_after_crash == 1 and s.engine.clock.t_s < 5  # cold again
    s.advance(3)
    assert json.loads(s.frame())["tick"]["tick"] == 2


def test_connecting_restarts_a_dead_simulation_loop(station):
    pytest.importorskip("websockets")
    from websockets.asyncio.client import connect

    from ares3.serve.server import serve

    async def go():
        s = Session(station, speed=50.0, max_fps=20.0)
        real_run, calls = s.run, []

        async def run_once_then_die(emit):  # the first loop dies at once, the restarted one is the real one
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("boom")
            await real_run(emit)

        s.run = run_once_then_die
        ready = asyncio.get_running_loop().create_future()
        server = asyncio.create_task(serve(s, "127.0.0.1", 0, ready))
        port = await ready
        try:
            async with connect(f"ws://127.0.0.1:{port}/") as ws:
                assert json.loads(await ws.recv())["type"] == "hello"
                while json.loads(await asyncio.wait_for(ws.recv(), 10))["type"] != "tick":
                    pass
            assert len(calls) >= 2
        finally:
            server.cancel()
            await asyncio.wait([server], timeout=5)

    asyncio.run(go())


def test_one_address_cannot_fill_every_slot(station):
    pytest.importorskip("websockets")
    from websockets.asyncio.client import connect

    from ares3.serve.server import serve

    async def go():
        s = Session(station, speed=50.0, max_fps=20.0)
        ready = asyncio.get_running_loop().create_future()
        server = asyncio.create_task(serve(s, "127.0.0.1", 0, ready, max_clients=8, max_per_ip=2))
        port = await ready
        try:
            url = f"ws://127.0.0.1:{port}/"
            async with connect(url) as a, connect(url) as b:
                for ws in (a, b):
                    assert json.loads(await ws.recv())["type"] == "hello"
                async with connect(url) as c:
                    with pytest.raises(Exception) as err:
                        await asyncio.wait_for(c.recv(), 5)
                    assert "1013" in str(err.value)
                async with connect(url, additional_headers={"CF-Connecting-IP": "203.0.113.9"}) as d:  # another visitor
                    assert json.loads(await d.recv())["type"] == "hello"
        finally:
            server.cancel()
            await asyncio.wait([server], timeout=5)

    asyncio.run(go())


def test_health_endpoint_tells_a_monitor_whether_the_simulation_is_alive(station):
    pytest.importorskip("websockets")
    import urllib.error
    import urllib.request

    from websockets.asyncio.client import connect

    from ares3.serve.server import serve

    def get(url, **headers):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    async def go():
        s = Session(station, speed=50.0, max_fps=20.0, pause_when_idle=True)
        ready = asyncio.get_running_loop().create_future()
        server = asyncio.create_task(serve(s, "127.0.0.1", 0, ready, token="s3cret", origins=["https://ares.example"]))
        port = await ready
        base = f"http://127.0.0.1:{port}/health"
        run = asyncio.get_running_loop().run_in_executor
        try:
            assert await run(None, get, base) == (200, {"status": "ok"})  # idle: standing still is fine, and no details without the token
            code, body = await run(None, get, base + "?token=s3cret")
            assert code == 200 and body["idle"] is True and body["watchers"] == 0
            assert (await run(None, lambda: get(base, Authorization="Bearer s3cret")))[1]["state"] == "live"
            assert "state" not in (await run(None, get, base + "?token=wrong"))[1]
            async with connect(f"ws://127.0.0.1:{port}/", origin="https://ares.example") as ws:  # the socket still works next to it
                assert json.loads(await ws.recv())["type"] == "hello"
                s.last_advance -= 60  # someone is watching and no tick for a minute: a stall
                assert (await run(None, get, base))[0] == 503
            s.last_advance = asyncio.get_running_loop().time()
        finally:
            server.cancel()
            await asyncio.wait([server], timeout=5)

    asyncio.run(go())
