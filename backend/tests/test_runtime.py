"""Real-time behaviour through the ASGI app: server timers, disconnect grace, cleanup.

Timer constants are shrunk with monkeypatch so these run in about a second.
"""

import asyncio

import pytest

import game.logic as logic
import game.rooms as rooms
from game.rooms import manager

from .test_consumer import connect, recv_until


@pytest.fixture(autouse=True)
def fast_timers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(logic, "CHOOSE_SECONDS", 0.2)
    monkeypatch.setattr(logic, "REVEAL_SECONDS", 0.2)
    monkeypatch.setattr(rooms, "DISCONNECT_GRACE_SECONDS", 0.3)


async def make_room(names: list[str]) -> tuple[str, list[object], list[dict[str, object]]]:
    comms = []
    joins = []
    host = await connect()
    await host.send_json_to({"type": "create_room", "name": names[0]})
    joined = await recv_until(host, "joined")
    code = joined["state"]["code"]
    comms.append(host)
    joins.append(joined)
    for name in names[1:]:
        c = await connect()
        await c.send_json_to({"type": "join", "roomCode": code, "name": name})
        joins.append(await recv_until(c, "joined"))
        comms.append(c)
    return code, comms, joins


async def test_auto_pick_time_up_auto_mark_and_next_turn() -> None:
    code, (a, b), joins = await make_room(["A", "B"])
    manager.rooms[code].room.draw_time = 1  # bypass the 30 s minimum for the test
    await a.send_json_to({"type": "start_game"})

    # Nobody chooses: the server auto-picks after CHOOSE_SECONDS.
    start_b = await recv_until(b, "turn_start")
    assert start_b["word"] is None and start_b["mask"]
    start_a = await recv_until(a, "turn_start")
    assert start_a["word"]  # host joined first, so A draws first

    await b.send_json_to({"type": "guess", "text": "some guess"})
    await recv_until(b, "guess_received")

    # Time runs out: pending guess auto-marked wrong and published, turn ends.
    marked = await recv_until(b, "guess_marked")
    assert marked["status"] == "wrong"
    assert (await recv_until(a, "chat_wrong_guess"))["entry"]["text"] == "some guess"
    end = await recv_until(b, "turn_end")
    assert end["result"]["reason"] == "time_up" and end["result"]["word"] == start_a["word"]

    # After the reveal, the drawer role rotates to B.
    nxt = await recv_until(a, "turn_choosing")
    assert nxt["drawerId"] == joins[1]["playerId"]

    for c in (a, b):
        await c.send_json_to({"type": "leave"})
        await c.disconnect()


async def test_drawer_disconnect_ends_turn_and_host_moves() -> None:
    code, (a, b, c), joins = await make_room(["A", "B", "C"])
    await a.send_json_to({"type": "start_game"})
    await recv_until(a, "word_options")
    await a.send_json_to({"type": "choose_word", "index": 0})
    await recv_until(b, "turn_start")

    await a.disconnect()  # drawer + host drops and does not come back
    offline = await recv_until(b, "player_list", lambda m: any(not p["connected"] for p in m["players"]))
    assert offline["hostId"] == joins[0]["playerId"]  # still in grace period

    end = await recv_until(b, "turn_end")
    assert end["result"]["reason"] == "drawer_left"
    plist = await recv_until(c, "player_list", lambda m: len(m["players"]) == 2)
    assert plist["hostId"] == joins[1]["playerId"]

    for comm in (b, c):
        await comm.send_json_to({"type": "leave"})
        await comm.disconnect()
    assert code not in manager.rooms


async def test_reconnect_within_grace_keeps_seat_and_drawing() -> None:
    code, (a, b), joins = await make_room(["A", "B"])
    await a.send_json_to({"type": "start_game"})
    await recv_until(a, "word_options")
    await a.send_json_to({"type": "choose_word", "index": 0})
    await recv_until(b, "turn_start")
    await a.send_json_to(
        {"type": "stroke", "strokeId": "s1", "color": "#000000", "size": 0.01, "tool": "pen", "points": [[0.2, 0.3]]}
    )
    await recv_until(b, "stroke")

    await b.disconnect()
    b2 = await connect()
    await b2.send_json_to(
        {"type": "join", "roomCode": code, "name": "B", "playerId": joins[1]["playerId"], "token": joins[1]["token"]}
    )
    again = await recv_until(b2, "joined")
    assert again["playerId"] == joins[1]["playerId"]
    assert again["state"]["strokes"][0]["points"] == [[0.2, 0.3]]  # drawing replayed
    assert again["state"]["word"] is None  # still secret after reconnect

    await asyncio.sleep(0.5)  # longer than the grace period
    assert joins[1]["playerId"] in manager.rooms[code].room.players  # not removed
    assert manager.rooms[code].room.phase == "drawing"

    for comm in (a, b2):
        await comm.send_json_to({"type": "leave"})
        await comm.disconnect()


async def test_abandoned_room_is_removed_after_grace() -> None:
    code, comms, _ = await make_room(["A", "B"])
    for comm in comms:
        await comm.disconnect()  # closing tabs, no explicit leave
    assert code in manager.rooms
    await asyncio.sleep(0.5)
    assert code not in manager.rooms


async def test_room_cap(settings_max_rooms: None) -> None:
    a = await connect()
    await a.send_json_to({"type": "create_room", "name": "A"})
    joined = await recv_until(a, "joined")
    b = await connect()
    await b.send_json_to({"type": "create_room", "name": "B"})
    err = await recv_until(b, "error")
    assert err["code"] == "server_full"
    await a.send_json_to({"type": "leave"})
    await a.disconnect()
    await b.disconnect()
    assert joined["state"]["code"] not in manager.rooms


@pytest.fixture
def settings_max_rooms(monkeypatch: pytest.MonkeyPatch) -> None:
    from django.conf import settings

    monkeypatch.setattr(settings, "MAX_ROOMS", len(manager.rooms) + 1)
