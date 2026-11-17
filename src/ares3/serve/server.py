"""WebSocket server around a :class:`Session` (needs the ``serve`` extra: ``uv sync --extra serve``)."""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
from collections.abc import Callable
from urllib.parse import parse_qs, urlsplit

from .session import Session

MAX_CLIENT_MESSAGE = 64 * 1024  # bytes: a command is a few hundred
log = logging.getLogger("ares3.serve")


async def serve(session: Session, host: str = "127.0.0.1", port: int = 8765, ready: asyncio.Future | None = None, *,
                token: str | None = None, origins: list[str] | None = None, max_clients: int = 100, max_per_ip: int = 0,
                guest_commands: frozenset[str] = frozenset(), warmup_s: float = 0.0,
                warmup_done: Callable[[], None] | None = None) -> None:
    """Serve until cancelled. Every client gets the same frames. ``ready`` (optional) receives the port.

    Without ``token`` every client may send commands (local development). With one, a client that connects with ``?token=<token>`` is
    an OPERATOR (commands allowed); any other is a VIEWER: it gets the frames and its commands are refused with a result. ``origins``
    (e.g. ``["https://ares.daado.dev"]``) lists the pages allowed to open the socket from a browser; clients that send no Origin
    (scripts) are let in, a browser always sends one. At most ``max_clients`` connections at a time (``max_per_ip`` of them from one address, 0 = no limit: behind
    the Cloudflare tunnel the address is ``CF-Connecting-IP``, which Cloudflare sets, so one visitor cannot fill every slot). When a client connects
    and the simulation is not running (its task died, or it stalled) the simulation is reset and restarted on the spot. A viewer may still send the
    commands named in ``guest_commands`` (e.g. ``approve_action``, ``ack_step``: the crew-facing ones, so a visitor can take part in
    the response without being able to inject faults, reset or change the speed). With ``warmup_s`` the port opens at once and the
    simulation runs that many seconds ahead while the clients get ``warming`` frames (see ``session.py``); ``warmup_done`` is called
    once it ends (the CLI saves the warm-up cache there)."""
    from websockets.asyncio.server import broadcast
    from websockets.asyncio.server import serve as ws_serve

    clients: set = set()
    per_ip: dict[str, int] = {}
    runner: asyncio.Task | None = None

    def start_runner() -> None:
        nonlocal runner
        runner = asyncio.create_task(supervised())

    async def supervised() -> None:
        """Keep the pacing loop alive: whatever kills it, log, start over cold and go on."""
        while True:
            try:
                await session.run(emit)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("simulation loop died: resetting the simulation")
                session.reset()

    def ensure_running() -> None:
        """Called when a client connects: a dead or stalled simulation is reset and restarted."""
        if runner is None:  # still warming up
            return
        if runner.done() or session.stalled():
            log.warning("simulation not running (task done=%s): reset on client connect", runner.done())
            runner.cancel()
            session.reset()
            start_runner()

    def address_of(ws) -> str:
        ip = ws.request.headers.get("CF-Connecting-IP")
        if ip:
            return ip.strip()[:64]
        remote = ws.remote_address
        return str(remote[0]) if remote else "?"

    def role_of(ws) -> str:
        if token is None:
            return "operator"
        given = parse_qs(urlsplit(ws.request.path).query).get("token", [""])[0]
        return "operator" if hmac.compare_digest(given.encode(), token.encode()) else "viewer"

    async def handler(ws) -> None:
        if len(clients) >= max_clients:
            await ws.close(1013, "server busy")
            return
        ip = address_of(ws)
        if max_per_ip and per_ip.get(ip, 0) >= max_per_ip:
            await ws.close(1013, "too many connections from your address")
            return
        role = role_of(ws)
        ensure_running()
        per_ip[ip] = per_ip.get(ip, 0) + 1
        clients.add(ws)
        session.watchers = len(clients)
        try:
            await ws.send(session.hello(role))
            if session.state == "warming":
                await ws.send(session.warming_frame())
            history = session.history()
            if history is not None:
                await ws.send(history)
            async for raw in ws:
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    msg = None
                if (role == "viewer" and isinstance(msg, dict) and msg.get("type") == "command"
                        and msg.get("cmd") not in guest_commands):
                    reply = {"type": "result", "id": msg.get("id"), "ok": False,
                             "error": f"read-only connection: {msg.get('cmd')!r} needs the operator token"}
                else:
                    reply = session.handle(msg)
                await ws.send(json.dumps(reply))
        finally:
            clients.discard(ws)
            per_ip[ip] -= 1
            if not per_ip[ip]:
                del per_ip[ip]
            session.watchers = len(clients)

    def health_response(connection, request):
        """``GET /health`` (plain HTTP, no upgrade): 200 when the simulation is alive (ok), 503 otherwise (warming, stalled). Anyone gets ``{"status": ...}``; the
        operator token (``?token=`` or ``Authorization: Bearer``) adds the details. A monitor (Uptime Kuma, the container healthcheck) uses it."""
        if urlsplit(request.path).path != "/health" or "websocket" in request.headers.get("Upgrade", "").lower():
            return None
        h = session.health()
        if runner is not None and runner.done():
            h["status"] = "stalled"
        bearer = request.headers.get("Authorization", "").removeprefix("Bearer ")
        given = parse_qs(urlsplit(request.path).query).get("token", [bearer])[0]
        body = h if token is not None and hmac.compare_digest(given.encode(), token.encode()) else {"status": h["status"]}
        response = connection.respond(200 if h["status"] == "ok" else 503, json.dumps(body, separators=(",", ":")) + "\n")
        response.headers["Content-Type"] = "application/json"
        response.headers["Cache-Control"] = "no-store"
        return response

    allowed = None if origins is None else [*origins, None]
    async with ws_serve(handler, host, port, origins=allowed, max_size=MAX_CLIENT_MESSAGE, process_request=health_response) as server:
        if ready is not None:
            ready.set_result(next(iter(server.sockets)).getsockname()[1])
        def emit(frame: str) -> None:
            broadcast(clients, frame)

        if warmup_s > 0:
            await session.warm_up_async(warmup_s, emit)
            if warmup_done is not None:
                warmup_done()
        start_runner()
        try:
            await server.serve_forever()
        finally:
            runner.cancel()
