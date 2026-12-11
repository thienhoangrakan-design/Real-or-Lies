"""Integration tests for TCP LAN/IP Multiplayer (Poker, Blackjack, anti-cheat privacy)."""

from __future__ import annotations

import os
import time
from typing import Callable

from network.client import GameRoomClient
from network.server import GameRoomServer


def _wait_until(predicate: Callable[[], bool], timeout: float = 4.0) -> bool:
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def test_multiplayer_poker_two_clients_privacy_and_full_hand() -> None:
    server = GameRoomServer(host="127.0.0.1", port=0, game_mode="poker", ai_count=0, ai_step_delay=0.05)
    port = server.start()
    c1 = GameRoomClient()
    c2 = GameRoomClient()
    try:
        ok1, _ = c1.connect("127.0.0.1", port, "An")
        ok2, _ = c2.connect("127.0.0.1", port, "Binh")
        assert ok1 and ok2

        assert _wait_until(lambda: c1.snapshot()["lobby_state"] is not None and len(c1.snapshot()["lobby_state"]["players"]) == 2)
        assert c1.snapshot()["is_host"] is True
        assert c2.snapshot()["is_host"] is False

        # Host starts Multiplayer Poker hand
        c1.send_start_game()
        assert _wait_until(lambda: c1.snapshot()["game_state"] is not None and c2.snapshot()["game_state"] is not None)

        s1 = c1.snapshot()["game_state"]
        s2 = c2.snapshot()["game_state"]
        assert s1["mode"] == "poker"
        assert s1["street"] == "preflop"

        # Verify anti-cheat card privacy: each player only sees their own hole cards!
        p1_in_s1 = next(p for p in s1["players"] if p["player_id"] == s1["viewer_id"])
        p2_in_s1 = next(p for p in s1["players"] if p["player_id"] != s1["viewer_id"])
        assert all(code != "??" for code in p1_in_s1["cards"])
        assert p2_in_s1["cards"] == ["??", "??"]

        p2_in_s2 = next(p for p in s2["players"] if p["player_id"] == s2["viewer_id"])
        p1_in_s2 = next(p for p in s2["players"] if p["player_id"] != s2["viewer_id"])
        assert all(code != "??" for code in p2_in_s2["cards"])
        assert p1_in_s2["cards"] == ["??", "??"]

        # Play the entire hand to showdown via real TCP packets
        clients_by_id = {c1.snapshot()["player_id"]: c1, c2.snapshot()["player_id"]: c2}
        steps = 0
        while steps < 20:
            st = c1.snapshot()["game_state"]
            if st["street"] == "showdown":
                break
            turn_id = st["current_turn_id"]
            assert turn_id in clients_by_id
            actor_client = clients_by_id[turn_id]
            actor_state = actor_client.snapshot()["game_state"]
            allowed = actor_state["legal"]["actions"]
            prev_ver = actor_client.state_version
            if "check" in allowed:
                actor_client.send_poker_action("check", 0, decision_time_sec=1.6, slider_changes=0)
            elif "call" in allowed:
                actor_client.send_poker_action("call", 0, decision_time_sec=2.1, slider_changes=1)
            else:
                actor_client.send_poker_action("fold", 0, decision_time_sec=1.5, slider_changes=0)
            assert _wait_until(lambda: actor_client.state_version > prev_ver)
            steps += 1

        assert _wait_until(lambda: c1.snapshot()["game_state"]["street"] == "showdown")
        final_s1 = c1.snapshot()["game_state"]
        assert len(final_s1["community_cards"]) == 5
        assert sum(p["chips"] for p in final_s1["players"]) == 2000
        # At showdown, opponent hole cards are revealed
        opp_final = next(p for p in final_s1["players"] if p["player_id"] != final_s1["viewer_id"])
        assert all(code != "??" for code in opp_final["cards"])
    finally:
        c1.close()
        c2.close()
        server.stop()


def test_multiplayer_blackjack_two_humans_plus_ai_and_dealer() -> None:
    server = GameRoomServer(host="127.0.0.1", port=0, game_mode="blackjack", ai_count=1, ai_step_delay=0.05)
    port = server.start()
    c1 = GameRoomClient()
    c2 = GameRoomClient()
    try:
        assert c1.connect("127.0.0.1", port, "An")[0]
        assert c2.connect("127.0.0.1", port, "Binh")[0]
        assert _wait_until(lambda: c1.snapshot()["lobby_state"] is not None and len(c1.snapshot()["lobby_state"]["players"]) == 2)

        c1.send_start_game()
        assert _wait_until(lambda: c1.snapshot()["game_state"] is not None and c1.snapshot()["game_state"]["phase"] == "betting")

        # Both humans place wagers
        c1.send_bj_wager(25, decision_time_sec=2.0, slider_changes=1)
        c2.send_bj_wager(50, decision_time_sec=3.5, slider_changes=3)

        assert _wait_until(lambda: c1.snapshot()["game_state"]["phase"] != "betting")

        # Stand whenever it's either human's turn until settlement
        clients_by_id = {c1.snapshot()["player_id"]: c1, c2.snapshot()["player_id"]: c2}
        deadline = time.perf_counter() + 5.0
        while time.perf_counter() < deadline:
            st = c1.snapshot()["game_state"]
            if st["phase"] == "settlement":
                break
            if st["phase"] == "player_turn":
                tid = st["current_turn_id"]
                if tid in clients_by_id:
                    prev_ver = clients_by_id[tid].state_version
                    clients_by_id[tid].send_bj_action("stand", decision_time_sec=1.5)
                    _wait_until(lambda: clients_by_id[tid].state_version > prev_ver, timeout=1.0)
            time.sleep(0.03)

        assert _wait_until(lambda: c1.snapshot()["game_state"]["phase"] == "settlement")
        final_bj = c1.snapshot()["game_state"]
        assert final_bj["dealer_hole_revealed"] is True
        assert all(code != "??" for code in final_bj["dealer_cards"])
    finally:
        c1.close()
        c2.close()
        server.stop()


def test_multiplayer_ui_headless_smoke() -> None:
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    import pygame
    from ui.mp_game_screen import MultiplayerGameScreen
    from ui.multiplayer_lobby import MultiplayerLobbyScreen
    from ui.theme import FontManager

    pygame.init()
    server = GameRoomServer(host="127.0.0.1", port=0, game_mode="poker", ai_count=1, ai_step_delay=0.2)
    port = server.start()
    client = GameRoomClient()
    try:
        surf = pygame.Surface((1280, 760))
        fonts = FontManager()

        lobby = MultiplayerLobbyScreen(1280, 760)
        lobby.draw(surf, fonts, (640, 380))

        assert client.connect("127.0.0.1", port, "Tester")[0]
        assert _wait_until(lambda: client.snapshot()["lobby_state"] is not None)
        client.send_start_game()
        assert _wait_until(lambda: client.snapshot()["game_state"] is not None)

        mp_screen = MultiplayerGameScreen(1280, 760, client=client, server=None)
        mp_screen.draw(surf, fonts, (640, 380), show_debug=True)
    finally:
        client.close()
        server.stop()
        pygame.quit()
