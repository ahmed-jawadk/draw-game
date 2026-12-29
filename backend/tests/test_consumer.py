"""End-to-end tests through the real ASGI app (consumer + manager + channel layer)."""

from collections.abc import Callable
from typing import Any

from channels.testing import WebsocketCommunicator

from config.asgi import application
from game.rooms import manager

ORIGIN = [(b"origin", b"http://localhost:5173")]


async def connect() -> WebsocketCommunicator:
    comm = WebsocketCommunicator(application, "/ws/game/", headers=ORIGIN)
    connected, _ = await comm.connect()
    assert connected
    return comm


async def recv_until(
    comm: WebsocketCommunicator, kind: str, where: Callable[[dict[str, Any]], bool] = lambda _m: True, limit: int = 20
) -> dict[str, Any]:
    for _ in range(limit):
        msg: dict[str, Any] = await comm.receive_json_from(timeout=2)
        if msg["type"] == kind and where(msg):
            return msg
    raise AssertionError(f"never received {kind}")


async def test_create_join_start_and_guess_flow() -> None:
    host = await connect()
    await host.send_json_to({"type": "create_room", "name": "Host"})
    joined = await recv_until(host, "joined")
    code = joined["state"]["code"]
    assert len(code) == 6 and joined["state"]["phase"] == "lobby"

    guest = await connect()
    await guest.send_json_to({"type": "join", "roomCode": code.lower(), "name": "Guest"})
    guest_joined = await recv_until(guest, "joined")
    plist = await recv_until(host, "player_list", lambda m: len(m["players"]) == 2)
    assert [p["name"] for p in plist["players"]] == ["Host", "Guest"]

    # Guest is not the host
    await guest.send_json_to({"type": "start_game"})
    assert (await recv_until(guest, "error"))["code"] == "not_host"

    await host.send_json_to({"type": "start_game"})
    choosing = await recv_until(guest, "turn_choosing")
    drawer_id = choosing["drawerId"]
    drawer, guesser = (host, guest) if drawer_id == joined["playerId"] else (guest, host)

    options = await recv_until(drawer, "word_options")
    await drawer.send_json_to({"type": "choose_word", "index": 1})
    drawer_start = await recv_until(drawer, "turn_start")
    guesser_start = await recv_until(guesser, "turn_start")
    word = options["options"][1]
    assert drawer_start["word"] == word
    assert guesser_start["word"] is None

    await drawer.send_json_to(
        {"type": "stroke", "strokeId": "s1", "color": "#000000", "size": 0.01, "tool": "pen", "points": [[0.5, 0.5]]}
    )
    stroke = await recv_until(guesser, "stroke")
    assert stroke["points"] == [[0.5, 0.5]]

    await guesser.send_json_to({"type": "guess", "text": word})
    pending = await recv_until(guesser, "guess_received")
    assert pending["guess"]["status"] == "pending" and "isMatch" not in pending["guess"]
    card = await recv_until(drawer, "guess_received")
    assert card["guess"]["isMatch"] is True

    await drawer.send_json_to({"type": "mark_guess", "guessId": card["guess"]["id"], "correct": True})
    end = await recv_until(guesser, "turn_end")
    assert end["result"]["word"] == word and end["result"]["reason"] == "all_guessed"
    assert guest_joined["playerId"] in end["result"]["pointsGained"]

    await host.disconnect()
    await guest.disconnect()


async def test_reconnect_restores_session_and_drawing() -> None:
    a = await connect()
    await a.send_json_to({"type": "create_room", "name": "A"})
    a_joined = await recv_until(a, "joined")
    code = a_joined["state"]["code"]
    b = await connect()
    await b.send_json_to({"type": "join", "roomCode": code, "name": "B"})
    b_joined = await recv_until(b, "joined")

    await b.disconnect()
    await recv_until(a, "player_list", lambda m: any(not p["connected"] for p in m["players"]))

    b2 = await connect()
    await b2.send_json_to(
        {"type": "join", "roomCode": code, "name": "B", "playerId": b_joined["playerId"], "token": b_joined["token"]}
    )
    again = await recv_until(b2, "joined")
    assert again["playerId"] == b_joined["playerId"]
    assert len(manager.rooms[code].room.players) == 2

    # A forged token gets a fresh identity instead of hijacking B.
    c = await connect()
    await c.send_json_to(
        {"type": "join", "roomCode": code, "name": "C", "playerId": b_joined["playerId"], "token": "nope"}
    )
    forged = await recv_until(c, "joined")
    assert forged["playerId"] != b_joined["playerId"]

    for comm in (a, b2, c):
        await comm.send_json_to({"type": "leave"})
        await comm.disconnect()
    assert code not in manager.rooms  # empty rooms are removed


async def test_unknown_room_and_bad_messages() -> None:
    comm = await connect()
    await comm.send_json_to({"type": "join", "roomCode": "ZZZZZZ", "name": "X"})
    assert (await recv_until(comm, "error"))["code"] == "room_not_found"
    await comm.send_to(text_data="not json")
    assert (await recv_until(comm, "error"))["code"] == "invalid_message"
    await comm.send_json_to({"type": "guess", "text": "hi"})
    assert (await recv_until(comm, "error"))["code"] == "not_in_room"
    await comm.disconnect()


async def test_foreign_origin_is_rejected() -> None:
    comm = WebsocketCommunicator(application, "/ws/game/", headers=[(b"origin", b"http://evil.example")])
    connected, _ = await comm.connect()
    assert not connected
