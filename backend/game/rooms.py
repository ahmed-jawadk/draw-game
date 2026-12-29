"""Runtime around the pure game logic: room registry, delivery and timers.

* Every action on a room runs under that room's ``asyncio.Lock`` so mutations
  and the delivery of the resulting messages are serialized (clients always see
  events in the order the server applied them).
* Server-side timers: after each action we (re)schedule one task per room that
  fires ``Room.on_timeout`` at ``room.deadline``.
* Disconnects get a short grace period so a page refresh or a flaky network
  doesn't kick the player out of the game.

State is in process memory, so run a single Daphne worker.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from channels.layers import get_channel_layer
from django.conf import settings

from .logic import GameError, Out, Room, generate_room_code
from .words import load_words

log = logging.getLogger("game")

DISCONNECT_GRACE_SECONDS = 10.0


@dataclass
class RoomRuntime:
    room: Room
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    channels: dict[str, str] = field(default_factory=dict)  # player_id -> channel_name
    timer: asyncio.Task[None] | None = None
    timer_deadline: float | None = None
    grace: dict[str, asyncio.Task[None]] = field(default_factory=dict)


class RoomManager:
    def __init__(self, words_loader: Callable[[], list[str]] = load_words) -> None:
        self.rooms: dict[str, RoomRuntime] = {}
        self._words_loader = words_loader

    # ----- delivery -------------------------------------------------------------

    async def _deliver(self, rt: RoomRuntime, outs: list[Out]) -> None:
        layer = get_channel_layer()
        if layer is None:
            raise RuntimeError("No channel layer configured.")
        for out in outs:
            for pid in out.to:
                channel = rt.channels.get(pid)
                if channel is None:
                    continue
                try:
                    await layer.send(channel, {"type": "game.message", "payload": out.msg})
                except Exception:  # pragma: no cover - e.g. ChannelFull for a dead socket
                    log.warning("Failed to deliver %s to %s", out.msg.get("type"), pid)

    async def _apply(self, rt: RoomRuntime, action: Callable[[], list[Out]]) -> None:
        """Run a logic action under the room lock, deliver, reschedule timers."""
        async with rt.lock:
            outs = action()
            await self._deliver(rt, outs)
            self._after_change(rt)

    def _after_change(self, rt: RoomRuntime) -> None:
        room = rt.room
        if room.is_empty():
            self._destroy(rt)
            return
        if rt.timer_deadline == room.deadline and rt.timer is not None:
            return
        if rt.timer is not None and rt.timer is not asyncio.current_task():
            rt.timer.cancel()
        rt.timer = None
        rt.timer_deadline = room.deadline
        if room.deadline is not None:
            rt.timer = asyncio.get_running_loop().create_task(self._run_timer(rt, room.deadline))

    async def _run_timer(self, rt: RoomRuntime, deadline: float) -> None:
        await asyncio.sleep(max(0.0, deadline - time.time()))
        if self.rooms.get(rt.room.code) is not rt or rt.room.deadline != deadline:
            return
        rt.timer = None
        rt.timer_deadline = None
        await self._apply(rt, lambda: rt.room.on_timeout(time.time()))

    def _destroy(self, rt: RoomRuntime) -> None:
        if rt.timer is not None and rt.timer is not asyncio.current_task():
            rt.timer.cancel()
        for task in rt.grace.values():
            if task is not asyncio.current_task():
                task.cancel()
        rt.grace.clear()
        if self.rooms.get(rt.room.code) is rt:
            del self.rooms[rt.room.code]
            log.info("Room %s removed (empty)", rt.room.code)

    # ----- joining ----------------------------------------------------------------

    async def create_room(self, channel_name: str, name: object) -> tuple[str, str]:
        if len(self.rooms) >= settings.MAX_ROOMS:
            # Memory guard: every room lives in this process.
            raise GameError("server_full", "The server is full right now, please try again in a few minutes.")
        code = generate_room_code()
        while code in self.rooms:
            code = generate_room_code()
        rt = RoomRuntime(room=Room(code, self._words_loader()))
        self.rooms[code] = rt
        try:
            return await self._add(rt, channel_name, name)
        except GameError:
            self.rooms.pop(code, None)
            raise

    async def join_room(
        self,
        channel_name: str,
        code: object,
        name: object,
        player_id: object = None,
        token: object = None,
    ) -> tuple[str, str]:
        if not isinstance(code, str):
            raise GameError("room_not_found", "Room not found.")
        rt = self.rooms.get(code.strip().upper())
        if rt is None:
            raise GameError("room_not_found", "That room doesn't exist (anymore).")
        # Reconnect with an existing session if the credentials are still valid.
        if isinstance(player_id, str) and player_id in rt.room.players:
            pid = player_id
            async with rt.lock:
                try:
                    outs = rt.room.reconnect(pid, token, time.time())
                except GameError:
                    outs = None  # bad token: fall through and join as a new player
                if outs is not None:
                    old = rt.grace.pop(pid, None)
                    if old is not None:
                        old.cancel()
                    rt.channels[pid] = channel_name
                    await self._deliver(rt, outs)
                    self._after_change(rt)
                    return rt.room.code, pid
        return await self._add(rt, channel_name, name)

    async def _add(self, rt: RoomRuntime, channel_name: str, name: object) -> tuple[str, str]:
        async with rt.lock:
            player, outs = rt.room.add_player(name, time.time())
            rt.channels[player.id] = channel_name
            await self._deliver(rt, outs)
            self._after_change(rt)
        log.info("%s joined room %s", player.id, rt.room.code)
        return rt.room.code, player.id

    # ----- leaving ----------------------------------------------------------------

    async def disconnect(self, code: str, pid: str, channel_name: str) -> None:
        rt = self.rooms.get(code)
        if rt is None or rt.channels.get(pid) != channel_name:
            return  # unknown room, or the player already reconnected on a newer socket
        async with rt.lock:
            del rt.channels[pid]
            outs = rt.room.set_disconnected(pid)
            await self._deliver(rt, outs)
            rt.grace[pid] = asyncio.get_running_loop().create_task(self._expire(rt, pid))

    async def _expire(self, rt: RoomRuntime, pid: str) -> None:
        await asyncio.sleep(DISCONNECT_GRACE_SECONDS)
        if rt.grace.get(pid) is asyncio.current_task():
            del rt.grace[pid]
        if pid in rt.channels:
            return  # came back
        await self._apply(rt, lambda: rt.room.remove_player(pid, time.time()))

    async def leave(self, code: str, pid: str) -> None:
        rt = self.rooms.get(code)
        if rt is None:
            return
        task = rt.grace.pop(pid, None)
        if task is not None:
            task.cancel()
        rt.channels.pop(pid, None)
        await self._apply(rt, lambda: rt.room.remove_player(pid, time.time()))

    # ----- in-room actions -------------------------------------------------------

    async def handle(self, code: str, pid: str, msg: dict[str, object]) -> None:
        rt = self.rooms.get(code)
        if rt is None:
            raise GameError("room_not_found", "Room not found.")
        room = rt.room
        kind = msg.get("type")
        now = time.time

        actions: dict[str, Callable[[], list[Out]]] = {
            "update_settings": lambda: room.update_settings(pid, msg.get("rounds"), msg.get("drawTime")),
            "start_game": lambda: room.start_game(pid, now()),
            "choose_word": lambda: room.choose_word(pid, msg.get("index"), now()),
            "stroke": lambda: room.stroke(pid, msg),
            "undo": lambda: room.undo(pid),
            "clear": lambda: room.clear(pid),
            "guess": lambda: room.guess(pid, msg.get("text"), now()),
            "mark_guess": lambda: room.mark_guess(pid, msg.get("guessId"), msg.get("correct"), now()),
            "play_again": lambda: room.play_again(pid, now()),
        }
        action = actions.get(kind) if isinstance(kind, str) else None
        if action is None:
            raise GameError("unknown_message", f"Unknown message type: {kind!r}")
        await self._apply(rt, action)


manager = RoomManager()
