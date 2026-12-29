"""Pure game logic for Let's Draw.

This module has no I/O and no asyncio. A :class:`Room` is a plain state machine:
every mutating method takes the current time (``now``, seconds) explicitly and
returns a list of :class:`Out` envelopes describing *which players* must receive
*which message*. The transport layer (``rooms.py`` / ``consumers.py``) only
delivers those envelopes and schedules ``on_timeout`` at ``room.deadline``.

Keeping visibility decisions here (instead of in the consumer) is what makes
the secrecy rules testable: if a message isn't addressed to a player in an
``Out``, that player never receives it.
"""

from __future__ import annotations

import math
import random
import re
import secrets
import unicodedata
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Literal

Phase = Literal["lobby", "choosing", "drawing", "reveal", "game_over"]
GuessStatus = Literal["pending", "correct", "wrong"]
Tool = Literal["pen", "eraser"]
Message = dict[str, Any]

# --- Configuration -----------------------------------------------------------

MIN_PLAYERS = 2
MAX_PLAYERS = 8
MAX_NAME_LEN = 20
MAX_GUESS_LEN = 60

ROUNDS_MIN, ROUNDS_MAX, ROUNDS_DEFAULT = 1, 5, 3
DRAW_TIME_MIN, DRAW_TIME_MAX, DRAW_TIME_DEFAULT = 30, 120, 80
CHOOSE_SECONDS = 10
REVEAL_SECONDS = 3
WORD_OPTION_COUNT = 3

# Guess rate limiting: at least GUESS_MIN_INTERVAL between guesses and at most
# GUESS_BURST guesses per GUESS_BURST_WINDOW seconds.
GUESS_MIN_INTERVAL = 0.5
GUESS_BURST = 5
GUESS_BURST_WINDOW = 5.0

# Scoring
GUESSER_BASE_POINTS = 50
GUESSER_TIME_POINTS = 250  # scaled by fraction of draw time remaining when sent
FIRST_GUESS_BONUS = 50
DRAWER_POINTS_PER_CORRECT = 50

# Drawing limits
MAX_POINTS_PER_MESSAGE = 300
MAX_STROKES_PER_TURN = 3000
MAX_POINTS_PER_TURN = 120_000
MIN_BRUSH_SIZE = 0.001
MAX_BRUSH_SIZE = 0.1
MAX_STROKE_ID_LEN = 40

MAX_CHAT_ENTRIES = 150

ROOM_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
ROOM_CODE_LEN = 6
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
STROKE_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


class GameError(Exception):
    """A rule violation that should be reported to the sender as ``error``."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Out:
    """A message addressed to a set of player ids."""

    to: tuple[str, ...]
    msg: Message


# --- Pure helpers ------------------------------------------------------------


def generate_room_code(rng: random.Random | None = None) -> str:
    chooser = rng.choice if rng else secrets.choice
    return "".join(chooser(ROOM_CODE_ALPHABET) for _ in range(ROOM_CODE_LEN))


def normalize(text: str) -> str:
    """Case-insensitive, trimmed, whitespace-collapsed form used for matching."""
    return " ".join(text.strip().lower().split())


def clean_text(raw: object, max_len: int) -> str:
    """Strip control characters, collapse whitespace. Raises if too long."""
    if not isinstance(raw, str):
        raise GameError("invalid_text", "Text must be a string.")
    text = "".join(ch for ch in raw if unicodedata.category(ch)[0] != "C")
    text = " ".join(text.split())
    if len(text) > max_len:
        raise GameError("too_long", f"Maximum length is {max_len} characters.")
    return text


def clean_name(raw: object) -> str:
    name = clean_text(raw, MAX_NAME_LEN)
    if not name:
        raise GameError("invalid_name", "Please enter a nickname.")
    return name


def mask_word(word: str) -> str:
    """Replace letters/digits by underscores, keep spaces and punctuation."""
    return "".join("_" if ch.isalnum() else ch for ch in word)


def letter_count(word: str) -> int:
    return sum(1 for ch in word if ch.isalnum())


def guesser_points(remaining_seconds: float, draw_time: int) -> int:
    """Points for a correct guess, based on time remaining when it was *sent*."""
    fraction = 0.0 if draw_time <= 0 else max(0.0, min(1.0, remaining_seconds / draw_time))
    return GUESSER_BASE_POINTS + round(GUESSER_TIME_POINTS * fraction)


# --- State objects -----------------------------------------------------------


@dataclass
class Player:
    id: str
    name: str
    token: str
    order: int
    score: int = 0
    connected: bool = True
    guessed: bool = False  # marked correct during the current turn
    guess_times: deque[float] = field(default_factory=lambda: deque(maxlen=GUESS_BURST))


@dataclass
class Guess:
    id: str
    seq: int
    player_id: str
    player_name: str
    text: str
    remaining_at_send: float
    is_match: bool
    status: GuessStatus = "pending"

    def view(self, for_drawer: bool) -> Message:
        data: Message = {
            "id": self.id,
            "playerId": self.player_id,
            "playerName": self.player_name,
            "text": self.text,
            "status": self.status,
        }
        # The match hint is a function of the secret word: only the drawer gets it.
        if for_drawer:
            data["isMatch"] = self.is_match
        return data


@dataclass
class Stroke:
    id: str
    color: str
    size: float
    tool: Tool
    points: list[list[float]]

    def to_dict(self) -> Message:
        return {
            "id": self.id,
            "color": self.color,
            "size": self.size,
            "tool": self.tool,
            "points": self.points,
        }


# --- Room --------------------------------------------------------------------


class Room:
    def __init__(self, code: str, words: list[str], rng: random.Random | None = None) -> None:
        if len(words) < WORD_OPTION_COUNT:
            raise ValueError("Word list is too short.")
        self.code = code
        self.words = words
        self.rng = rng or random.Random()

        self.players: dict[str, Player] = {}
        self.host_id: str | None = None
        self.rounds = ROUNDS_DEFAULT
        self.draw_time = DRAW_TIME_DEFAULT

        self.phase: Phase = "lobby"
        self.round = 0
        self.round_queue: list[str] = []
        self.drawer_id: str | None = None
        self.word_options: list[str] = []
        self.word: str | None = None
        self.deadline: float | None = None
        self.used_words: set[str] = set()

        self.strokes: list[Stroke] = []
        self.stroke_points = 0
        self.guesses: dict[str, Guess] = {}
        self.turn_points: dict[str, int] = {}
        self.first_bonus: tuple[str, int] | None = None  # (player_id, guess seq)
        self.last_turn: Message | None = None
        self.chat: list[Message] = []

        self._seq = 0
        self._order = 0

    # ----- small helpers -----------------------------------------------------

    def _next_id(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}{self._seq}"

    def _ordered_players(self) -> list[Player]:
        return sorted(self.players.values(), key=lambda p: p.order)

    def _all(self) -> tuple[str, ...]:
        return tuple(p.id for p in self._ordered_players())

    def _others(self, *exclude: str) -> tuple[str, ...]:
        return tuple(pid for pid in self._all() if pid not in exclude)

    def _require_player(self, pid: str) -> Player:
        player = self.players.get(pid)
        if player is None:
            raise GameError("not_in_room", "You are not in this room.")
        return player

    def _require_host(self, pid: str) -> None:
        self._require_player(pid)
        if pid != self.host_id:
            raise GameError("not_host", "Only the host can do that.")

    def _remaining_ms(self, now: float) -> int | None:
        if self.deadline is None:
            return None
        return max(0, int((self.deadline - now) * 1000))

    def is_empty(self) -> bool:
        return not self.players

    @property
    def in_game(self) -> bool:
        return self.phase in ("choosing", "drawing", "reveal")

    def public_player(self, p: Player) -> Message:
        return {
            "id": p.id,
            "name": p.name,
            "score": p.score,
            "connected": p.connected,
            "isHost": p.id == self.host_id,
            "isDrawer": self.in_game and p.id == self.drawer_id,
            "hasGuessed": p.guessed,
        }

    def public_players(self) -> list[Message]:
        return [self.public_player(p) for p in self._ordered_players()]

    def _player_list(self) -> Out:
        return Out(
            self._all(),
            {"type": "player_list", "players": self.public_players(), "hostId": self.host_id},
        )

    def _add_chat(self, kind: str, player: Player | None, text: str) -> Message:
        entry: Message = {
            "id": self._next_id("c"),
            "kind": kind,
            "playerId": player.id if player else None,
            "name": player.name if player else "",
            "text": text,
        }
        self.chat.append(entry)
        if len(self.chat) > MAX_CHAT_ENTRIES:
            del self.chat[: len(self.chat) - MAX_CHAT_ENTRIES]
        return entry

    def _system(self, text: str) -> Out:
        return Out(self._all(), {"type": "chat_system", "entry": self._add_chat("system", None, text)})

    def _unique_name(self, name: str) -> str:
        taken = {normalize(p.name) for p in self.players.values()}
        if normalize(name) not in taken:
            return name
        n = 2
        while True:
            suffix = f" {n}"
            candidate = name[: MAX_NAME_LEN - len(suffix)] + suffix
            if normalize(candidate) not in taken:
                return candidate
            n += 1

    # ----- snapshots ----------------------------------------------------------

    def snapshot_for(self, pid: str, now: float) -> Message:
        """Everything ``pid`` is allowed to know, used on join / reconnect."""
        is_drawer = self.in_game and pid == self.drawer_id
        reveal_word = is_drawer or self.phase == "reveal"
        word = self.word if self.phase in ("drawing", "reveal") else None
        guesses = [g.view(for_drawer=is_drawer) for g in self.guesses.values() if is_drawer or g.player_id == pid]
        return {
            "code": self.code,
            "hostId": self.host_id,
            "phase": self.phase,
            "settings": {"rounds": self.rounds, "drawTime": self.draw_time},
            "round": self.round,
            "totalRounds": self.rounds,
            "drawerId": self.drawer_id if self.in_game else None,
            "players": self.public_players(),
            "word": word if reveal_word else None,
            "mask": mask_word(word) if word else None,
            "wordLength": letter_count(word) if word else 0,
            "wordOptions": list(self.word_options) if is_drawer and self.phase == "choosing" else None,
            "remainingMs": self._remaining_ms(now),
            "drawTime": self.draw_time,
            "strokes": [s.to_dict() for s in self.strokes] if self.in_game else [],
            "guesses": guesses if self.in_game else [],
            "chat": list(self.chat),
            "lastTurn": self.last_turn if self.phase == "reveal" else None,
        }

    def _joined(self, player: Player, now: float) -> Out:
        return Out(
            (player.id,),
            {
                "type": "joined",
                "playerId": player.id,
                "token": player.token,
                "state": self.snapshot_for(player.id, now),
            },
        )

    # ----- membership -----------------------------------------------------------

    def add_player(self, raw_name: object, now: float) -> tuple[Player, list[Out]]:
        name = clean_name(raw_name)
        if len(self.players) >= MAX_PLAYERS:
            raise GameError("room_full", f"This room is full ({MAX_PLAYERS} players max).")
        self._order += 1
        player = Player(
            id=secrets.token_hex(8),
            name=self._unique_name(name),
            token=secrets.token_urlsafe(18),
            order=self._order,
        )
        self.players[player.id] = player
        if self.host_id is None:
            self.host_id = player.id
        if self.in_game:
            # Late joiners get a drawing turn later in the current round.
            self.round_queue.append(player.id)
        outs = [self._system(f"{player.name} joined the room")]
        outs.append(self._joined(player, now))
        outs.append(self._player_list())
        return player, outs

    def reconnect(self, pid: str, token: object, now: float) -> list[Out]:
        player = self.players.get(pid)
        if player is None or not isinstance(token, str) or not secrets.compare_digest(player.token, token):
            raise GameError("invalid_session", "Session expired.")
        player.connected = True
        return [self._joined(player, now), self._player_list()]

    def set_disconnected(self, pid: str) -> list[Out]:
        player = self.players.get(pid)
        if player is None or not player.connected:
            return []
        player.connected = False
        return [self._player_list()]

    def remove_player(self, pid: str, now: float) -> list[Out]:
        player = self.players.pop(pid, None)
        if player is None:
            return []
        if pid in self.round_queue:
            self.round_queue.remove(pid)
        if not self.players:
            self.host_id = None
            self.deadline = None
            return []

        outs: list[Out] = [self._system(f"{player.name} left the room")]
        if self.host_id == pid:
            self.host_id = self._ordered_players()[0].id
            outs.append(self._system(f"{self.players[self.host_id].name} is now the host"))

        # Resolve the leaver's pending guesses so the drawer isn't stuck with them.
        if self.drawer_id and self.drawer_id in self.players:
            for g in self.guesses.values():
                if g.player_id == pid and g.status == "pending":
                    g.status = "wrong"
                    outs.append(Out((self.drawer_id,), {"type": "guess_marked", "guessId": g.id, "status": "wrong"}))

        if self.in_game:
            if len(self.players) < MIN_PLAYERS:
                outs.append(self._system("Not enough players to continue"))
                outs.extend(self._end_game())
                return outs
            if pid == self.drawer_id and self.phase in ("choosing", "drawing"):
                outs.extend(self._end_turn(now, "drawer_left"))
                return outs
            if self.phase == "drawing" and self._all_guessed():
                outs.extend(self._end_turn(now, "all_guessed"))
                return outs
        outs.append(self._player_list())
        return outs

    # ----- lobby ----------------------------------------------------------------

    def update_settings(self, pid: str, rounds: object, draw_time: object) -> list[Out]:
        self._require_host(pid)
        if self.phase != "lobby":
            raise GameError("wrong_phase", "Settings can only be changed in the lobby.")
        if not isinstance(rounds, int) or isinstance(rounds, bool) or not ROUNDS_MIN <= rounds <= ROUNDS_MAX:
            raise GameError("invalid_settings", f"Rounds must be {ROUNDS_MIN}-{ROUNDS_MAX}.")
        if (
            not isinstance(draw_time, int)
            or isinstance(draw_time, bool)
            or not DRAW_TIME_MIN <= draw_time <= DRAW_TIME_MAX
        ):
            raise GameError("invalid_settings", f"Draw time must be {DRAW_TIME_MIN}-{DRAW_TIME_MAX}s.")
        self.rounds = rounds
        self.draw_time = draw_time
        return [Out(self._all(), {"type": "settings", "settings": {"rounds": rounds, "drawTime": draw_time}})]

    def start_game(self, pid: str, now: float) -> list[Out]:
        self._require_host(pid)
        if self.phase != "lobby":
            raise GameError("wrong_phase", "The game has already started.")
        if len(self.players) < MIN_PLAYERS:
            raise GameError("not_enough_players", f"At least {MIN_PLAYERS} players are needed.")
        for p in self.players.values():
            p.score = 0
            p.guessed = False
        self.round = 0
        self.round_queue = []
        self.used_words.clear()
        self.last_turn = None
        outs = [self._system("Game started!")]
        outs.extend(self._next_turn(now))
        return outs

    def play_again(self, pid: str, now: float) -> list[Out]:
        self._require_host(pid)
        if self.phase != "game_over":
            raise GameError("wrong_phase", "The game is not over yet.")
        self.phase = "lobby"
        self.round = 0
        self.round_queue = []
        self.drawer_id = None
        self.word = None
        self.word_options = []
        self.deadline = None
        self.strokes = []
        self.guesses = {}
        self.last_turn = None
        for p in self.players.values():
            p.score = 0
            p.guessed = False
        return [
            Out((p.id,), {"type": "room_state", "state": self.snapshot_for(p.id, now)}) for p in self._ordered_players()
        ]

    # ----- turn flow ------------------------------------------------------------

    def _next_turn(self, now: float) -> list[Out]:
        while True:
            while self.round_queue:
                pid = self.round_queue.pop(0)
                if pid in self.players:
                    return self._begin_choosing(pid, now)
            self.round += 1
            if self.round > self.rounds:
                self.round = self.rounds
                return self._end_game()
            self.round_queue = list(self._all())

    def _pick_options(self) -> list[str]:
        available = [w for w in self.words if w not in self.used_words]
        if len(available) < WORD_OPTION_COUNT:
            self.used_words.clear()
            available = list(self.words)
        return self.rng.sample(available, WORD_OPTION_COUNT)

    def _reset_turn_state(self) -> None:
        self.strokes = []
        self.stroke_points = 0
        self.guesses = {}
        self.turn_points = {}
        self.first_bonus = None
        self.word = None
        self.word_options = []
        for p in self.players.values():
            p.guessed = False
            p.guess_times.clear()

    def _begin_choosing(self, drawer_id: str, now: float) -> list[Out]:
        self._reset_turn_state()
        self.phase = "choosing"
        self.drawer_id = drawer_id
        self.word_options = self._pick_options()
        self.deadline = now + CHOOSE_SECONDS
        remaining = self._remaining_ms(now)
        return [
            Out(
                self._all(),
                {
                    "type": "turn_choosing",
                    "round": self.round,
                    "totalRounds": self.rounds,
                    "drawerId": drawer_id,
                    "remainingMs": remaining,
                },
            ),
            Out((drawer_id,), {"type": "word_options", "options": list(self.word_options), "remainingMs": remaining}),
            self._player_list(),
        ]

    def choose_word(self, pid: str, index: object, now: float) -> list[Out]:
        if self.phase != "choosing" or pid != self.drawer_id:
            raise GameError("not_your_turn", "You can't choose a word right now.")
        if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(self.word_options):
            raise GameError("invalid_choice", "Invalid word choice.")
        return self._begin_drawing(self.word_options[index], now)

    def _begin_drawing(self, word: str, now: float) -> list[Out]:
        assert self.drawer_id is not None
        self.phase = "drawing"
        self.word = word
        self.word_options = []
        self.used_words.add(word)
        self.deadline = now + self.draw_time
        base: Message = {
            "type": "turn_start",
            "round": self.round,
            "totalRounds": self.rounds,
            "drawerId": self.drawer_id,
            "mask": mask_word(word),
            "wordLength": letter_count(word),
            "remainingMs": self._remaining_ms(now),
            "drawTime": self.draw_time,
        }
        return [
            Out((self.drawer_id,), {**base, "word": word}),
            Out(self._others(self.drawer_id), {**base, "word": None}),
        ]

    def _all_guessed(self) -> bool:
        guessers = [p for p in self.players.values() if p.id != self.drawer_id]
        return bool(guessers) and all(p.guessed for p in guessers)

    def _end_turn(self, now: float, reason: str) -> list[Out]:
        outs: list[Out] = []
        drawer_present = self.drawer_id in self.players
        # Unmarked guesses are auto-marked wrong (and become public, like any ✗).
        for g in self.guesses.values():
            if g.status != "pending":
                continue
            g.status = "wrong"
            recipients = tuple(
                pid for pid in ((self.drawer_id,) if drawer_present else ()) + (g.player_id,) if pid in self.players
            )
            if recipients:
                outs.append(
                    Out(tuple(dict.fromkeys(recipients)), {"type": "guess_marked", "guessId": g.id, "status": "wrong"})
                )
            guesser = self.players.get(g.player_id)
            if guesser is not None:
                entry = self._add_chat("wrong_guess", guesser, g.text)
                outs.append(Out(self._all(), {"type": "chat_wrong_guess", "entry": entry}))

        self.phase = "reveal"
        self.deadline = now + REVEAL_SECONDS
        self.last_turn = {
            "word": self.word,
            "reason": reason,
            "drawerId": self.drawer_id,
            "pointsGained": dict(self.turn_points),
        }
        outs.append(
            Out(
                self._all(),
                {
                    "type": "turn_end",
                    "result": self.last_turn,
                    "remainingMs": self._remaining_ms(now),
                    "players": self.public_players(),
                },
            )
        )
        outs.append(self._player_list())
        return outs

    def _end_game(self) -> list[Out]:
        self.phase = "game_over"
        self.deadline = None
        self.drawer_id = None
        self.word = None
        self.word_options = []
        self.round_queue = []
        standings = sorted(self.public_players(), key=lambda p: -p["score"])
        return [Out(self._all(), {"type": "game_over", "players": standings}), self._player_list()]

    def on_timeout(self, now: float) -> list[Out]:
        """Called by the runtime when ``deadline`` passes. Safe to call early."""
        if self.deadline is None or now + 0.05 < self.deadline:
            return []
        if self.phase == "choosing":
            return self._begin_drawing(self.rng.choice(self.word_options), now)
        if self.phase == "drawing":
            return self._end_turn(now, "time_up")
        if self.phase == "reveal":
            return self._next_turn(now)
        self.deadline = None
        return []

    # ----- drawing --------------------------------------------------------------

    def _require_drawing(self, pid: str) -> None:
        if self.phase != "drawing" or pid != self.drawer_id:
            raise GameError("not_drawer", "Only the current drawer can draw.")

    def stroke(self, pid: str, data: Message) -> list[Out]:
        self._require_drawing(pid)
        stroke_id = data.get("strokeId")
        if (
            not isinstance(stroke_id, str)
            or not 0 < len(stroke_id) <= MAX_STROKE_ID_LEN
            or not STROKE_ID_RE.match(stroke_id)
        ):
            raise GameError("invalid_stroke", "Invalid stroke id.")
        color = data.get("color")
        if not isinstance(color, str) or not HEX_COLOR_RE.match(color):
            raise GameError("invalid_stroke", "Invalid color.")
        size = data.get("size")
        if not isinstance(size, (int, float)) or isinstance(size, bool) or not math.isfinite(size):
            raise GameError("invalid_stroke", "Invalid size.")
        size = max(MIN_BRUSH_SIZE, min(MAX_BRUSH_SIZE, float(size)))
        tool = data.get("tool")
        if tool not in ("pen", "eraser"):
            raise GameError("invalid_stroke", "Invalid tool.")
        raw_points = data.get("points")
        if not isinstance(raw_points, list) or not 0 < len(raw_points) <= MAX_POINTS_PER_MESSAGE:
            raise GameError("invalid_stroke", "Invalid points.")
        points: list[list[float]] = []
        for pt in raw_points:
            if (
                not isinstance(pt, list)
                or len(pt) != 2
                or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in pt)
            ):
                raise GameError("invalid_stroke", "Invalid point.")
            points.append([round(max(0.0, min(1.0, float(pt[0]))), 4), round(max(0.0, min(1.0, float(pt[1]))), 4)])

        if self.stroke_points + len(points) > MAX_POINTS_PER_TURN:
            raise GameError("drawing_limit", "Drawing is too complex, please clear the canvas.")

        last = self.strokes[-1] if self.strokes else None
        if last is not None and last.id == stroke_id:
            last.points.extend(points)
            color, size, tool = last.color, last.size, last.tool
        else:
            if any(s.id == stroke_id for s in self.strokes):
                raise GameError("invalid_stroke", "Can only extend the latest stroke.")
            if len(self.strokes) >= MAX_STROKES_PER_TURN:
                raise GameError("drawing_limit", "Too many strokes, please clear the canvas.")
            self.strokes.append(Stroke(id=stroke_id, color=color, size=size, tool=tool, points=points))
        self.stroke_points += len(points)
        msg: Message = {
            "type": "stroke",
            "strokeId": stroke_id,
            "color": color,
            "size": size,
            "tool": tool,
            "points": points,
        }
        return [Out(self._others(pid), msg)]

    def undo(self, pid: str) -> list[Out]:
        self._require_drawing(pid)
        if not self.strokes:
            return []
        removed = self.strokes.pop()
        self.stroke_points -= len(removed.points)
        return [Out(self._all(), {"type": "undo", "strokeId": removed.id})]

    def clear(self, pid: str) -> list[Out]:
        self._require_drawing(pid)
        self.strokes = []
        self.stroke_points = 0
        return [Out(self._all(), {"type": "clear"})]

    # ----- guessing -------------------------------------------------------------

    def guess(self, pid: str, raw_text: object, now: float) -> list[Out]:
        player = self._require_player(pid)
        if self.phase != "drawing":
            raise GameError("not_guessing", "You can only guess while someone is drawing.")
        # Drawer and players already marked correct are silently ignored.
        if pid == self.drawer_id or player.guessed:
            return []
        text = clean_text(raw_text, MAX_GUESS_LEN)
        if not text:
            return []
        times = player.guess_times
        if times and now - times[-1] < GUESS_MIN_INTERVAL:
            raise GameError("rate_limited", "Slow down a little!")
        if len(times) == GUESS_BURST and now - times[0] < GUESS_BURST_WINDOW:
            raise GameError("rate_limited", "Too many guesses, wait a moment.")
        times.append(now)

        assert self.drawer_id is not None and self.word is not None and self.deadline is not None
        guess = Guess(
            id=self._next_id("g"),
            seq=self._seq,
            player_id=pid,
            player_name=player.name,
            text=text,
            remaining_at_send=max(0.0, self.deadline - now),
            is_match=normalize(text) == normalize(self.word),
        )
        self.guesses[guess.id] = guess
        return [
            Out((self.drawer_id,), {"type": "guess_received", "guess": guess.view(for_drawer=True)}),
            Out((pid,), {"type": "guess_received", "guess": guess.view(for_drawer=False)}),
        ]

    def mark_guess(self, pid: str, guess_id: object, correct: object, now: float) -> list[Out]:
        if self.phase != "drawing" or pid != self.drawer_id:
            raise GameError("not_drawer", "Only the drawer can judge guesses during the turn.")
        if not isinstance(guess_id, str) or not isinstance(correct, bool):
            raise GameError("invalid_mark", "Invalid mark request.")
        guess = self.guesses.get(guess_id)  # only the current turn's guesses exist here
        if guess is None:
            raise GameError("unknown_guess", "That guess doesn't exist in this turn.")
        if guess.status != "pending":
            raise GameError("already_marked", "That guess was already judged.")
        guesser = self.players.get(guess.player_id)
        if guesser is None:
            raise GameError("unknown_guess", "That player has left.")

        audience = (pid, guesser.id)
        outs: list[Out] = []
        if not correct:
            guess.status = "wrong"
            public_text = guess.text
            if self.word and normalize(self.word) in normalize(guess.text):
                public_text = "(hidden guess)"  # never leak the word through a ✗ on an exact match
            entry = self._add_chat("wrong_guess", guesser, public_text)
            outs.append(Out(audience, {"type": "guess_marked", "guessId": guess.id, "status": "wrong"}))
            outs.append(Out(self._all(), {"type": "chat_wrong_guess", "entry": entry}))
            return outs

        guess.status = "correct"
        guesser.guessed = True
        points = guesser_points(guess.remaining_at_send, self.draw_time)
        self._award(guesser.id, points)
        self._award(pid, DRAWER_POINTS_PER_CORRECT)

        # First-guess bonus goes to the earliest *sent* correct guess.
        if self.first_bonus is None or guess.seq < self.first_bonus[1]:
            if self.first_bonus is not None:
                self._award(self.first_bonus[0], -FIRST_GUESS_BONUS)
            self.first_bonus = (guesser.id, guess.seq)
            self._award(guesser.id, FIRST_GUESS_BONUS)

        outs.append(Out(audience, {"type": "guess_marked", "guessId": guess.id, "status": "correct"}))
        # The guesser's other pending guesses are closed privately (never published).
        for other in self.guesses.values():
            if other.player_id == guesser.id and other.status == "pending":
                other.status = "wrong"
                outs.append(Out(audience, {"type": "guess_marked", "guessId": other.id, "status": "wrong"}))
        entry = self._add_chat("correct", guesser, f"{guesser.name} guessed the word!")
        outs.append(
            Out(self._all(), {"type": "player_guessed", "playerId": guesser.id, "name": guesser.name, "entry": entry})
        )
        if self._all_guessed():
            outs.extend(self._end_turn(now, "all_guessed"))
        else:
            outs.append(self._player_list())
        return outs

    def _award(self, pid: str, points: int) -> None:
        player = self.players.get(pid)
        if player is None:
            return
        player.score += points
        self.turn_points[pid] = self.turn_points.get(pid, 0) + points
