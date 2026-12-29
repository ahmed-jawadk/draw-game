import json
import random
from typing import Any

from game.logic import Out, Room

# Distinctive words so "word in serialized message" checks can't false-positive.
WORDS = ["zebracorn", "quokkalamp", "flamingoboat", "narwhalhat", "axolotlcar"]


def make_room(n_players: int = 3, seed: int = 1) -> tuple[Room, list[str]]:
    room = Room("ABC234", list(WORDS), rng=random.Random(seed))
    ids = []
    for i in range(n_players):
        player, _ = room.add_player(f"P{i + 1}", now=0.0)
        ids.append(player.id)
    return room, ids


def msgs_for(outs: list[Out], pid: str) -> list[dict[str, Any]]:
    return [o.msg for o in outs if pid in o.to]


def of_type(outs: list[Out], pid: str, kind: str) -> list[dict[str, Any]]:
    return [m for m in msgs_for(outs, pid) if m["type"] == kind]


def start_drawing(room: Room, host: str, now: float = 0.0) -> tuple[str, str, list[Out]]:
    """Start the game and have the drawer choose option 0. Returns (drawer, word, outs)."""
    outs = room.start_game(host, now)
    drawer = room.drawer_id
    assert drawer is not None
    outs += room.choose_word(drawer, 0, now)
    assert room.word is not None
    return drawer, room.word, outs


def leaks(outs: list[Out], pid: str, word: str) -> bool:
    return any(word in json.dumps(m) for m in msgs_for(outs, pid))
