from __future__ import annotations

import json
import logging
import time
from typing import Any

from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .logic import GameError
from .rooms import manager

log = logging.getLogger("game")

MAX_MESSAGE_BYTES = 64 * 1024
# Token bucket per connection: generous enough for ~25 stroke batches/s.
BUCKET_CAPACITY = 120.0
BUCKET_REFILL_PER_SECOND = 60.0


class GameConsumer(AsyncJsonWebsocketConsumer):  # type: ignore[misc]  # channels is untyped
    """Thin transport adapter: parses messages and forwards them to the manager."""

    room_code: str | None
    player_id: str | None

    async def connect(self) -> None:
        self.room_code = None
        self.player_id = None
        self._tokens = BUCKET_CAPACITY
        self._last_refill = time.monotonic()
        await self.accept()

    async def disconnect(self, code: int) -> None:
        if self.room_code and self.player_id:
            await manager.disconnect(self.room_code, self.player_id, self.channel_name)

    # ----- inbound ---------------------------------------------------------------

    async def receive(self, text_data: str | None = None, bytes_data: bytes | None = None, **kwargs: Any) -> None:
        if text_data is None or len(text_data) > MAX_MESSAGE_BYTES:
            await self._error("invalid_message", "Message too large or not text.")
            return
        try:
            content = json.loads(text_data)
        except json.JSONDecodeError:
            await self._error("invalid_message", "Malformed JSON.")
            return
        await self.receive_json(content)

    def _allow(self) -> bool:
        now = time.monotonic()
        self._tokens = min(BUCKET_CAPACITY, self._tokens + (now - self._last_refill) * BUCKET_REFILL_PER_SECOND)
        self._last_refill = now
        if self._tokens < 1:
            return False
        self._tokens -= 1
        return True

    async def receive_json(self, content: Any, **kwargs: Any) -> None:
        if not isinstance(content, dict) or not isinstance(content.get("type"), str):
            await self._error("invalid_message", "Messages must be objects with a 'type'.")
            return
        if not self._allow():
            await self._error("rate_limited", "Too many messages.")
            return
        kind: str = content["type"]
        try:
            if kind == "create_room":
                await self._ensure_not_joined()
                self.room_code, self.player_id = await manager.create_room(self.channel_name, content.get("name"))
            elif kind == "join":
                await self._ensure_not_joined()
                self.room_code, self.player_id = await manager.join_room(
                    self.channel_name,
                    content.get("roomCode"),
                    content.get("name"),
                    content.get("playerId"),
                    content.get("token"),
                )
            elif kind == "leave":
                if self.room_code and self.player_id:
                    code, pid = self.room_code, self.player_id
                    self.room_code = self.player_id = None
                    await manager.leave(code, pid)
            elif kind == "ping":
                await self.send_json({"type": "pong"})
            else:
                if not (self.room_code and self.player_id):
                    raise GameError("not_in_room", "Join a room first.")
                await manager.handle(self.room_code, self.player_id, content)
        except GameError as err:
            await self._error(err.code, err.message)
        except Exception:
            log.exception("Unhandled error while processing %s", kind)
            await self._error("server_error", "Something went wrong on the server.")

    async def _ensure_not_joined(self) -> None:
        if self.room_code and self.player_id:
            code, pid = self.room_code, self.player_id
            self.room_code = self.player_id = None
            await manager.leave(code, pid)

    async def _error(self, code: str, message: str) -> None:
        await self.send_json({"type": "error", "code": code, "message": message})

    # ----- outbound (from the channel layer) ---------------------------------------------

    async def game_message(self, event: dict[str, Any]) -> None:
        await self.send_json(event["payload"])
