import pytest

from game.logic import (
    DRAWER_POINTS_PER_CORRECT,
    FIRST_GUESS_BONUS,
    GUESSER_BASE_POINTS,
    GUESSER_TIME_POINTS,
    MAX_GUESS_LEN,
    MAX_NAME_LEN,
    MAX_PLAYERS,
    REVEAL_SECONDS,
    GameError,
    guesser_points,
    mask_word,
    normalize,
)

from .helpers import WORDS, leaks, make_room, msgs_for, of_type, start_drawing

# --------------------------------------------------------------------------- scoring


class TestScoring:
    def test_guesser_points_scale_with_time(self) -> None:
        assert guesser_points(80, 80) == GUESSER_BASE_POINTS + GUESSER_TIME_POINTS
        assert guesser_points(40, 80) == GUESSER_BASE_POINTS + GUESSER_TIME_POINTS // 2
        assert guesser_points(0, 80) == GUESSER_BASE_POINTS
        assert guesser_points(-5, 80) == GUESSER_BASE_POINTS

    def test_points_use_send_time_not_mark_time(self) -> None:
        room, ids = make_room(2)
        drawer, word, _ = start_drawing(room, ids[0], now=0.0)
        guesser = next(p for p in ids if p != drawer)
        room.guess(guesser, word, now=20.0)  # 60s of 80s left when sent
        guess_id = next(iter(room.guesses))
        room.mark_guess(drawer, guess_id, True, now=79.0)  # judged very late
        expected = guesser_points(60, 80) + FIRST_GUESS_BONUS
        assert room.players[guesser].score == expected

    def test_drawer_earns_per_correct_guesser(self) -> None:
        room, ids = make_room(3)
        drawer, word, _ = start_drawing(room, ids[0])
        guessers = [p for p in ids if p != drawer]
        room.guess(guessers[0], word, now=1.0)
        room.guess(guessers[1], word, now=2.0)
        for gid in list(room.guesses):
            if room.phase == "drawing":
                room.mark_guess(drawer, gid, True, now=3.0)
        assert room.players[drawer].score == 2 * DRAWER_POINTS_PER_CORRECT

    def test_first_bonus_goes_to_earliest_sent_guess(self) -> None:
        room, ids = make_room(3)
        drawer, word, _ = start_drawing(room, ids[0])
        a, b = [p for p in ids if p != drawer]
        room.guess(a, word, now=1.0)  # sent first
        room.guess(b, word, now=2.0)
        ga, gb = list(room.guesses)
        room.mark_guess(drawer, gb, True, now=5.0)  # b judged first...
        assert room.players[b].score == guesser_points(78, 80) + FIRST_GUESS_BONUS
        room.mark_guess(drawer, ga, True, now=6.0)  # ...but a sent first: bonus moves
        assert room.players[a].score == guesser_points(79, 80) + FIRST_GUESS_BONUS
        assert room.players[b].score == guesser_points(78, 80)

    def test_turn_end_reports_points_gained(self) -> None:
        room, ids = make_room(2)
        drawer, word, _ = start_drawing(room, ids[0])
        guesser = next(p for p in ids if p != drawer)
        room.guess(guesser, word, now=0.0)
        outs = room.mark_guess(drawer, next(iter(room.guesses)), True, now=1.0)
        end = of_type(outs, guesser, "turn_end")[0]
        gained = end["result"]["pointsGained"]
        assert gained[guesser] == guesser_points(80, 80) + FIRST_GUESS_BONUS
        assert gained[drawer] == DRAWER_POINTS_PER_CORRECT
        assert end["result"]["reason"] == "all_guessed"


# --------------------------------------------------------------------------- manual marking


class TestMarking:
    def setup_method(self) -> None:
        self.room, self.ids = make_room(3)
        self.drawer, self.word, _ = start_drawing(self.room, self.ids[0])
        self.g1, self.g2 = [p for p in self.ids if p != self.drawer]

    def test_only_drawer_can_mark(self) -> None:
        self.room.guess(self.g1, "something", now=1.0)
        gid = next(iter(self.room.guesses))
        with pytest.raises(GameError) as err:
            self.room.mark_guess(self.g2, gid, True, now=2.0)
        assert err.value.code == "not_drawer"
        with pytest.raises(GameError):
            self.room.mark_guess(self.g1, gid, True, now=2.0)  # not even your own guess

    def test_guess_can_only_be_marked_once(self) -> None:
        self.room.guess(self.g1, "something", now=1.0)
        gid = next(iter(self.room.guesses))
        self.room.mark_guess(self.drawer, gid, False, now=2.0)
        with pytest.raises(GameError) as err:
            self.room.mark_guess(self.drawer, gid, True, now=3.0)
        assert err.value.code == "already_marked"
        assert self.room.guesses[gid].status == "wrong"

    def test_guess_from_previous_turn_cannot_be_marked(self) -> None:
        self.room.guess(self.g1, "old guess", now=1.0)
        old_gid = next(iter(self.room.guesses))
        self.room.on_timeout(80.0)  # time up -> reveal
        self.room.on_timeout(80.0 + REVEAL_SECONDS)  # next turn -> choosing
        new_drawer = self.room.drawer_id
        assert new_drawer is not None
        self.room.choose_word(new_drawer, 0, now=84.0)
        with pytest.raises(GameError) as err:
            self.room.mark_guess(new_drawer, old_gid, True, now=85.0)
        assert err.value.code == "unknown_guess"

    def test_cannot_mark_outside_drawing_phase(self) -> None:
        self.room.guess(self.g1, "x", now=1.0)
        gid = next(iter(self.room.guesses))
        self.room.on_timeout(80.0)
        assert self.room.phase == "reveal"
        with pytest.raises(GameError):
            self.room.mark_guess(self.drawer, gid, True, now=81.0)

    def test_drawer_guesses_are_ignored(self) -> None:
        assert self.room.guess(self.drawer, self.word, now=1.0) == []
        assert not self.room.guesses

    def test_correct_players_cannot_guess_again(self) -> None:
        self.room.guess(self.g1, self.word, now=1.0)
        self.room.mark_guess(self.drawer, next(iter(self.room.guesses)), True, now=2.0)
        assert self.room.guess(self.g1, "another", now=5.0) == []
        assert len(self.room.guesses) == 1

    def test_correct_mark_closes_other_pending_guesses_of_that_player(self) -> None:
        self.room.guess(self.g1, "first try", now=1.0)
        self.room.guess(self.g1, self.word, now=2.0)
        g_first, g_right = list(self.room.guesses)
        outs = self.room.mark_guess(self.drawer, g_right, True, now=3.0)
        assert self.room.guesses[g_first].status == "wrong"
        # closed privately: not published to the public chat
        assert not of_type(outs, self.g2, "chat_wrong_guess")

    def test_unmarked_guesses_auto_marked_wrong_at_turn_end(self) -> None:
        self.room.guess(self.g1, "pending one", now=1.0)
        outs = self.room.on_timeout(80.0)
        gid = next(iter(self.room.guesses))
        assert self.room.guesses[gid].status == "wrong"
        assert of_type(outs, self.g1, "guess_marked")[0]["status"] == "wrong"
        assert of_type(outs, self.g2, "chat_wrong_guess")[0]["entry"]["text"] == "pending one"
        assert of_type(outs, self.g2, "turn_end")[0]["result"]["reason"] == "time_up"

    def test_turn_ends_when_all_guessers_correct(self) -> None:
        self.room.guess(self.g1, self.word, now=1.0)
        self.room.guess(self.g2, self.word, now=2.0)
        a, b = list(self.room.guesses)
        self.room.mark_guess(self.drawer, a, True, now=3.0)
        assert self.room.phase == "drawing"
        self.room.mark_guess(self.drawer, b, True, now=4.0)
        assert self.room.phase == "reveal"

    def test_exact_match_is_highlighted_for_drawer_only(self) -> None:
        outs = self.room.guess(self.g1, f"  {self.word.upper()} ", now=1.0)
        drawer_card = of_type(outs, self.drawer, "guess_received")[0]["guess"]
        own_card = of_type(outs, self.g1, "guess_received")[0]["guess"]
        assert drawer_card["isMatch"] is True
        assert "isMatch" not in own_card
        outs = self.room.guess(self.g2, "nope", now=1.0)
        assert of_type(outs, self.drawer, "guess_received")[0]["guess"]["isMatch"] is False


# --------------------------------------------------------------------------- visibility


class TestGuessVisibility:
    def setup_method(self) -> None:
        self.room, self.ids = make_room(3)
        self.drawer, self.word, _ = start_drawing(self.room, self.ids[0])
        self.g1, self.g2 = [p for p in self.ids if p != self.drawer]

    def test_new_guess_only_visible_to_drawer_and_sender(self) -> None:
        outs = self.room.guess(self.g1, "a horse", now=1.0)
        assert of_type(outs, self.drawer, "guess_received")
        sender_view = of_type(outs, self.g1, "guess_received")[0]["guess"]
        assert sender_view["status"] == "pending"
        assert msgs_for(outs, self.g2) == []

    def test_wrong_guess_becomes_public(self) -> None:
        self.room.guess(self.g1, "a horse", now=1.0)
        outs = self.room.mark_guess(self.drawer, next(iter(self.room.guesses)), False, now=2.0)
        entry = of_type(outs, self.g2, "chat_wrong_guess")[0]["entry"]
        assert entry["text"] == "a horse" and entry["playerId"] == self.g1
        # The status update itself only goes to drawer + guesser
        assert of_type(outs, self.g1, "guess_marked")
        assert not of_type(outs, self.g2, "guess_marked")

    def test_correct_guess_text_is_never_shown_to_others(self) -> None:
        self.room.guess(self.g1, self.word, now=1.0)
        outs = self.room.mark_guess(self.drawer, next(iter(self.room.guesses)), True, now=2.0)
        announced = of_type(outs, self.g2, "player_guessed")[0]
        assert announced["playerId"] == self.g1
        assert "guessed the word" in announced["entry"]["text"]
        assert not leaks(outs, self.g2, self.word)

    def test_wrong_mark_on_exact_match_does_not_leak_word(self) -> None:
        self.room.guess(self.g1, self.word, now=1.0)
        outs = self.room.mark_guess(self.drawer, next(iter(self.room.guesses)), False, now=2.0)
        assert not leaks(outs, self.g2, self.word)

    def test_snapshot_only_contains_own_guesses(self) -> None:
        self.room.guess(self.g1, "guess one", now=1.0)
        self.room.guess(self.g2, "guess two", now=1.0)
        snap_g1 = self.room.snapshot_for(self.g1, now=2.0)
        assert [g["text"] for g in snap_g1["guesses"]] == ["guess one"]
        snap_drawer = self.room.snapshot_for(self.drawer, now=2.0)
        assert len(snap_drawer["guesses"]) == 2


# --------------------------------------------------------------------------- word secrecy


class TestWordSecrecy:
    def test_word_options_only_sent_to_drawer(self) -> None:
        room, ids = make_room(3)
        outs = room.start_game(ids[0], now=0.0)
        drawer = room.drawer_id
        assert drawer is not None
        assert of_type(outs, drawer, "word_options")
        for pid in ids:
            if pid != drawer:
                assert not of_type(outs, pid, "word_options")
                assert not any(leaks(outs, pid, w) for w in WORDS)

    def test_turn_start_hides_word_from_guessers(self) -> None:
        room, ids = make_room(3)
        drawer, word, outs = start_drawing(room, ids[0])
        assert of_type(outs, drawer, "turn_start")[0]["word"] == word
        for pid in ids:
            if pid == drawer:
                continue
            start = of_type(outs, pid, "turn_start")[0]
            assert start["word"] is None
            assert start["mask"] == mask_word(word)
            assert not leaks(outs, pid, word)

    def test_snapshot_for_guesser_and_late_joiner_hides_word(self) -> None:
        room, ids = make_room(2)
        drawer, word, _ = start_drawing(room, ids[0])
        guesser = next(p for p in ids if p != drawer)
        snap = room.snapshot_for(guesser, now=1.0)
        assert snap["word"] is None and snap["wordOptions"] is None
        late, outs = room.add_player("Late", now=2.0)
        assert not leaks(outs, late.id, word)
        assert room.snapshot_for(drawer, now=1.0)["word"] == word

    def test_snapshot_during_choosing_hides_options(self) -> None:
        room, ids = make_room(2)
        room.start_game(ids[0], now=0.0)
        guesser = next(p for p in ids if p != room.drawer_id)
        snap = room.snapshot_for(guesser, now=1.0)
        assert snap["wordOptions"] is None
        assert room.snapshot_for(room.drawer_id or "", now=1.0)["wordOptions"]

    def test_word_revealed_to_all_at_turn_end(self) -> None:
        room, ids = make_room(2)
        drawer, word, _ = start_drawing(room, ids[0])
        guesser = next(p for p in ids if p != drawer)
        outs = room.on_timeout(80.0)
        assert of_type(outs, guesser, "turn_end")[0]["result"]["word"] == word

    def test_whole_turn_never_leaks_word_to_guessers(self) -> None:
        room, ids = make_room(3)
        drawer, word, outs = start_drawing(room, ids[0])
        g1, g2 = [p for p in ids if p != drawer]
        outs += room.stroke(
            drawer, {"strokeId": "s1", "color": "#000000", "size": 0.01, "tool": "pen", "points": [[0.1, 0.1]]}
        )
        outs += room.guess(g1, word, now=1.0)
        outs += room.guess(g2, "wrong", now=1.0)
        outs += room.mark_guess(drawer, list(room.guesses)[1], False, now=2.0)
        outs += room.mark_guess(drawer, next(iter(room.guesses)), True, now=2.0)
        assert room.phase == "drawing"
        assert not leaks(outs, g2, word)


# --------------------------------------------------------------------------- rotation & membership


class TestTurnRotation:
    def _finish_turn(self, room: object, now: float) -> float:
        from game.logic import Room

        assert isinstance(room, Room)
        room.on_timeout(now)  # choosing -> auto-pick
        now += room.draw_time
        room.on_timeout(now)  # drawing -> reveal
        now += REVEAL_SECONDS
        room.on_timeout(now)  # reveal -> next turn
        return now

    def test_every_player_draws_once_per_round(self) -> None:
        room, ids = make_room(3)
        room.update_settings(ids[0], 2, 30)
        room.start_game(ids[0], now=0.0)
        drawers = []
        now = 0.0
        for _ in range(6):
            drawers.append(room.drawer_id)
            now += 10
            now = self._finish_turn(room, now)
        assert drawers == ids + ids
        assert room.phase == "game_over"

    def test_round_counter(self) -> None:
        room, ids = make_room(2)
        room.update_settings(ids[0], 2, 30)
        room.start_game(ids[0], now=0.0)
        assert room.round == 1
        now = self._finish_turn(room, 10.0)
        assert room.round == 1
        self._finish_turn(room, now + 10)
        assert room.round == 2

    def test_choose_timeout_auto_picks(self) -> None:
        room, ids = make_room(2)
        room.start_game(ids[0], now=0.0)
        options = list(room.word_options)
        assert room.on_timeout(5.0) == []  # too early
        room.on_timeout(10.0)
        assert room.phase == "drawing" and room.word in options

    def test_drawer_leaving_ends_turn(self) -> None:
        room, ids = make_room(3)
        drawer, _, _ = start_drawing(room, ids[0])
        outs = room.remove_player(drawer, now=5.0)
        other = next(p for p in ids if p != drawer)
        assert room.phase == "reveal"
        assert of_type(outs, other, "turn_end")[0]["result"]["reason"] == "drawer_left"

    def test_game_over_when_too_few_players(self) -> None:
        room, ids = make_room(2)
        start_drawing(room, ids[0])
        outs = room.remove_player(ids[1], now=5.0)
        assert room.phase == "game_over"
        assert of_type(outs, ids[0], "game_over")

    def test_host_reassigned_and_empty_room(self) -> None:
        room, ids = make_room(3)
        assert room.host_id == ids[0]
        room.remove_player(ids[0], now=1.0)
        assert room.host_id == ids[1]
        room.remove_player(ids[1], now=1.0)
        room.remove_player(ids[2], now=1.0)
        assert room.is_empty()

    def test_only_host_can_start_and_needs_two_players(self) -> None:
        room, ids = make_room(1)
        with pytest.raises(GameError) as err:
            room.start_game(ids[0], now=0.0)
        assert err.value.code == "not_enough_players"
        p2, _ = room.add_player("Two", now=0.0)
        with pytest.raises(GameError) as err:
            room.start_game(p2.id, now=0.0)
        assert err.value.code == "not_host"

    def test_play_again_resets_to_lobby(self) -> None:
        room, ids = make_room(2)
        room.update_settings(ids[0], 1, 30)
        room.start_game(ids[0], now=0.0)
        now = self._finish_turn(room, 10.0)
        self._finish_turn(room, now + 10)
        assert room.phase == "game_over"
        room.play_again(ids[0], now=200.0)
        assert room.phase == "lobby"
        assert all(p.score == 0 for p in room.players.values())


# --------------------------------------------------------------------------- validation


class TestValidation:
    def test_name_limits(self) -> None:
        room, _ = make_room(0)
        with pytest.raises(GameError):
            room.add_player("   ", now=0.0)
        with pytest.raises(GameError):
            room.add_player("x" * (MAX_NAME_LEN + 1), now=0.0)

    def test_duplicate_names_get_suffix(self) -> None:
        room, _ = make_room(0)
        a, _ = room.add_player("Sam", now=0.0)
        b, _ = room.add_player("sam", now=0.0)
        assert a.name == "Sam" and b.name == "sam 2"

    def test_room_capacity(self) -> None:
        room, _ = make_room(MAX_PLAYERS)
        with pytest.raises(GameError) as err:
            room.add_player("Ninth", now=0.0)
        assert err.value.code == "room_full"

    def test_guess_length_and_rate_limit(self) -> None:
        room, ids = make_room(2)
        drawer, _, _ = start_drawing(room, ids[0])
        g = next(p for p in ids if p != drawer)
        with pytest.raises(GameError):
            room.guess(g, "x" * (MAX_GUESS_LEN + 1), now=1.0)
        room.guess(g, "one", now=1.0)
        with pytest.raises(GameError) as err:
            room.guess(g, "two", now=1.1)
        assert err.value.code == "rate_limited"

    def test_settings_bounds(self) -> None:
        room, ids = make_room(2)
        with pytest.raises(GameError):
            room.update_settings(ids[0], 6, 80)
        with pytest.raises(GameError):
            room.update_settings(ids[0], 3, 20)
        room.update_settings(ids[0], 5, 120)
        assert (room.rounds, room.draw_time) == (5, 120)

    def test_only_drawer_can_draw_and_points_are_clamped(self) -> None:
        room, ids = make_room(2)
        drawer, _, _ = start_drawing(room, ids[0])
        guesser = next(p for p in ids if p != drawer)
        stroke = {"strokeId": "s1", "color": "#ff0000", "size": 0.01, "tool": "pen", "points": [[1.5, -0.2]]}
        with pytest.raises(GameError):
            room.stroke(guesser, stroke)
        with pytest.raises(GameError):
            room.undo(guesser)
        with pytest.raises(GameError):
            room.clear(guesser)
        outs = room.stroke(drawer, stroke)
        assert of_type(outs, guesser, "stroke")[0]["points"] == [[1.0, 0.0]]
        assert not of_type(outs, drawer, "stroke")  # no echo to the drawer
        with pytest.raises(GameError):
            room.stroke(drawer, {**stroke, "color": "red"})

    def test_undo_and_late_join_replay(self) -> None:
        room, ids = make_room(2)
        drawer, _, _ = start_drawing(room, ids[0])
        base = {"color": "#000000", "size": 0.01, "tool": "pen"}
        room.stroke(drawer, {**base, "strokeId": "a", "points": [[0.1, 0.1]]})
        room.stroke(drawer, {**base, "strokeId": "a", "points": [[0.2, 0.2]]})
        room.stroke(drawer, {**base, "strokeId": "b", "points": [[0.3, 0.3]]})
        room.undo(drawer)
        late, _ = room.add_player("Late", now=1.0)
        strokes = room.snapshot_for(late.id, now=1.0)["strokes"]
        assert [s["id"] for s in strokes] == ["a"]
        assert strokes[0]["points"] == [[0.1, 0.1], [0.2, 0.2]]


def test_helpers() -> None:
    assert normalize("  Ice   CREAM ") == "ice cream"
    assert mask_word("ice cream") == "___ _____"
    assert mask_word("yo-yo") == "__-__"
