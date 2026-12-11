"""Authoritative TCP Multiplayer Game Room Server for Poker & Blackjack.

Runs directly inside the Host's game process (or standalone), enforcing all
international rules from `core/`, keeping opponents' face-down hole cards
private from other clients, and running per-player `Real or Lies` profilers.
"""

from __future__ import annotations

from dataclasses import dataclass
import socket
import threading
import time
from typing import Any, Optional

from core.ai_agents import AI_ROSTER, AIReaction, BlackjackAI, PokerAI
from core.blackjack_engine import BJAction, BJParticipant, BJPhase, BlackjackEngine
from core.chips import ChipStack, DEFAULT_STARTING_CHIPS, MIN_BET
from core.poker_engine import (
    HandEvaluator,
    PokerAction,
    PokerEngine,
    PokerPlayer,
    PokerStreet,
)
from core.profiler import PlayerProfiler, Verdict
from network.protocol import DEFAULT_PORT, get_local_ip, recv_packet, send_packet


@dataclass
class _ClientConn:
    player_id: str
    name: str
    sock: socket.socket
    is_host: bool = False
    connected: bool = True


class GameRoomServer:
    """Authoritative TCP game server supporting 1..5 humans + AI bots."""

    MAX_SEATS = 5

    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = DEFAULT_PORT,
        game_mode: str = "poker",
        ai_count: int = 1,
        ai_step_delay: float = 0.55,
    ) -> None:
        self.host = host
        self.port = port
        self.game_mode = game_mode if game_mode in ("poker", "blackjack") else "poker"
        self.ai_count = max(0, min(4, ai_count))
        self.ai_step_delay = ai_step_delay

        self._lock = threading.RLock()
        self._server_sock: Optional[socket.socket] = None
        self._running = False
        self._clients: dict[str, _ClientConn] = {}
        self._player_order: list[str] = []
        self._next_id_num = 1
        self._in_game = False

        # Game engines & AI
        self._poker_engine: Optional[PokerEngine] = None
        self._bj_engine: Optional[BlackjackEngine] = None
        self._poker_ai = PokerAI()
        self._bj_ai = BlackjackAI()
        self._profilers: dict[str, PlayerProfiler] = {}
        self._ai_reactions: dict[str, AIReaction] = {}
        self._dealer_reaction = AIReaction(Verdict.NEUTRAL, Verdict.NEUTRAL.value, "")
        self._last_human_aggressor_id: Optional[str] = None
        self._bj_pending_bets: dict[str, int] = {}
        self._showdown_recorded = False
        self._next_auto_step_time: float = 0.0

        self.local_ip = get_local_ip()

    @property
    def bound_port(self) -> int:
        if self._server_sock is not None:
            return int(self._server_sock.getsockname()[1])
        return self.port

    def start(self) -> int:
        """Bind TCP socket and start background accept & game-tick threads."""
        if self._running:
            return self.bound_port

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((self.host, self.port))
        sock.listen(16)
        sock.settimeout(0.25)

        self._server_sock = sock
        self.port = int(sock.getsockname()[1])
        self._running = True

        threading.Thread(target=self._accept_loop, name="MP-Accept", daemon=True).start()
        threading.Thread(target=self._tick_loop, name="MP-Tick", daemon=True).start()
        return self.port

    def stop(self) -> None:
        """Cleanly shut down server socket and disconnect all clients."""
        self._running = False
        with self._lock:
            for client in list(self._clients.values()):
                try:
                    client.sock.close()
                except OSError:
                    pass
            self._clients.clear()
            self._player_order.clear()
        if self._server_sock is not None:
            try:
                self._server_sock.close()
            except OSError:
                pass
            self._server_sock = None

    def _accept_loop(self) -> None:
        while self._running and self._server_sock is not None:
            try:
                conn, _addr = self._server_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            conn.settimeout(None)
            threading.Thread(target=self._handle_client, args=(conn,), daemon=True).start()

    def _handle_client(self, conn: socket.socket) -> None:
        player_id: Optional[str] = None
        try:
            first = recv_packet(conn)
            if not first or first.get("type") != "join":
                self._safe_send(conn, {"type": "error", "message": "Gói kết nối không hợp lệ."})
                conn.close()
                return

            req_name = str(first.get("name", "Người chơi")).strip()[:18] or "Người chơi"

            with self._lock:
                if self._in_game:
                    self._safe_send(conn, {"type": "error", "message": "Phòng đang chơi ván bài, vui lòng chờ về sảnh."})
                    conn.close()
                    return
                if len(self._clients) >= self.MAX_SEATS:
                    self._safe_send(conn, {"type": "error", "message": "Phòng đã đủ 5 người chơi."})
                    conn.close()
                    return

                player_id = f"p{self._next_id_num}"
                self._next_id_num += 1
                is_host = len(self._clients) == 0

                # Ensure distinct display name
                existing_names = {c.name for c in self._clients.values()}
                final_name = req_name
                suffix = 2
                while final_name in existing_names:
                    final_name = f"{req_name[:15]} {suffix}"
                    suffix += 1

                client = _ClientConn(player_id=player_id, name=final_name, sock=conn, is_host=is_host)
                self._clients[player_id] = client
                self._player_order.append(player_id)
                self._profilers[player_id] = PlayerProfiler()

                # Clamp ai_count so total seats <= MAX_SEATS
                self.ai_count = min(self.ai_count, self.MAX_SEATS - len(self._clients))

                self._safe_send(
                    conn,
                    {
                        "type": "welcome",
                        "player_id": player_id,
                        "name": final_name,
                        "is_host": is_host,
                        "host_ip": self.local_ip,
                        "port": self.port,
                    },
                )
                self._broadcast_lobby()

            # Message receive loop
            while self._running:
                pkt = recv_packet(conn)
                if pkt is None:
                    break
                self._process_packet(player_id, pkt)

        except (OSError, ValueError):
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass
            if player_id is not None:
                self._on_disconnect(player_id)

    def _on_disconnect(self, player_id: str) -> None:
        with self._lock:
            client = self._clients.pop(player_id, None)
            if client is None:
                return
            client.connected = False
            if player_id in self._player_order:
                self._player_order.remove(player_id)

            # Promote next player to host if host left
            if client.is_host and self._player_order:
                new_host_id = self._player_order[0]
                self._clients[new_host_id].is_host = True
                self._safe_send(
                    self._clients[new_host_id].sock,
                    {
                        "type": "welcome",
                        "player_id": new_host_id,
                        "name": self._clients[new_host_id].name,
                        "is_host": True,
                        "host_ip": self.local_ip,
                        "port": self.port,
                    },
                )

            if not self._in_game:
                self._broadcast_lobby()
            else:
                self._handle_midgame_disconnect(player_id)

    def _handle_midgame_disconnect(self, player_id: str) -> None:
        if self.game_mode == "poker" and self._poker_engine is not None:
            eng = self._poker_engine
            try:
                p = eng.get_player(player_id)
                if eng.current_player is not None and eng.current_player.player_id == player_id:
                    eng.apply_action(player_id, PokerAction.FOLD)
                elif not p.folded:
                    p.folded = True
                    p.last_action_text = "Rời phòng"
                    eng.pot_manager.mark_folded(player_id)
            except (KeyError, ValueError):
                pass
            self._next_auto_step_time = time.perf_counter() + self.ai_step_delay
            self._broadcast_game_state()

        elif self.game_mode == "blackjack" and self._bj_engine is not None:
            eng = self._bj_engine
            if eng.phase is BJPhase.BETTING:
                self._bj_pending_bets.pop(player_id, None)
                self._try_start_bj_round_if_all_bet()
            elif eng.phase is BJPhase.PLAYER_TURN:
                actor = eng.current_human_actor()
                if actor is not None and actor.player_id == player_id:
                    while eng.phase is BJPhase.PLAYER_TURN and eng.current_human_actor() is actor:
                        eng.apply_action(player_id, BJAction.STAND)
            self._next_auto_step_time = time.perf_counter() + self.ai_step_delay
            self._broadcast_game_state()

    def _process_packet(self, player_id: str, pkt: dict[str, Any]) -> None:
        msg_type = str(pkt.get("type", ""))
        with self._lock:
            client = self._clients.get(player_id)
            if client is None:
                return

            if msg_type == "lobby_config":
                if not client.is_host or self._in_game:
                    return
                mode = str(pkt.get("mode", self.game_mode))
                if mode in ("poker", "blackjack"):
                    self.game_mode = mode
                ai_cnt = int(pkt.get("ai_count", self.ai_count))
                max_ai = max(0, self.MAX_SEATS - len(self._clients))
                self.ai_count = max(0, min(max_ai, ai_cnt))
                self._broadcast_lobby()

            elif msg_type == "start_game":
                if not client.is_host or self._in_game:
                    return
                total_seats = len(self._clients) + self.ai_count
                if self.game_mode == "poker" and total_seats < 2:
                    self._safe_send(client.sock, {"type": "error", "message": "Poker cần ít nhất 2 người (hoặc thêm 1 AI)."})
                    return
                self._start_match()

            elif msg_type == "return_lobby":
                if not client.is_host:
                    return
                self._in_game = False
                self._poker_engine = None
                self._bj_engine = None
                self._broadcast_lobby()

            elif msg_type == "poker_action":
                self._handle_poker_action(player_id, pkt)

            elif msg_type == "bj_wager":
                self._handle_bj_wager(player_id, pkt)

            elif msg_type == "bj_action":
                self._handle_bj_action(player_id, pkt)

            elif msg_type == "next_round":
                if not client.is_host:
                    return
                self._handle_next_round()

            elif msg_type == "reset_chips":
                if not client.is_host:
                    return
                self._handle_reset_chips()

    # ------------------------------------------------------------------
    # Match lifecycle
    # ------------------------------------------------------------------
    def _start_match(self) -> None:
        self._in_game = True
        self._ai_reactions.clear()
        self._dealer_reaction = AIReaction(Verdict.NEUTRAL, Verdict.NEUTRAL.value, "")
        self._last_human_aggressor_id = None
        self._showdown_recorded = False

        if self.game_mode == "poker":
            players: list[PokerPlayer] = []
            for pid in self._player_order:
                c = self._clients[pid]
                players.append(PokerPlayer(pid, c.name, True, ChipStack(DEFAULT_STARTING_CHIPS)))
            for idx in range(self.ai_count):
                bot_name, personality = AI_ROSTER[idx % len(AI_ROSTER)]
                ai_id = f"ai_{idx + 1}"
                players.append(
                    PokerPlayer(ai_id, bot_name, False, ChipStack(DEFAULT_STARTING_CHIPS), personality=personality.value)
                )
                self._ai_reactions[ai_id] = AIReaction(Verdict.NEUTRAL, Verdict.NEUTRAL.value, "")

            self._poker_engine = PokerEngine(players, small_blind=MIN_BET, big_blind=MIN_BET * 2)
            self._bj_engine = None
            for prof in self._profilers.values():
                prof.start_new_hand()
            self._poker_engine.start_hand()
            self._next_auto_step_time = time.perf_counter() + self.ai_step_delay
            self._broadcast_game_state()
        else:
            seats: list[BJParticipant] = []
            for pid in self._player_order:
                c = self._clients[pid]
                seats.append(BJParticipant(pid, c.name, True, ChipStack(DEFAULT_STARTING_CHIPS)))
            for idx in range(self.ai_count):
                bot_name, personality = AI_ROSTER[idx % len(AI_ROSTER)]
                ai_id = f"ai_{idx + 1}"
                seats.append(
                    BJParticipant(ai_id, bot_name, False, ChipStack(DEFAULT_STARTING_CHIPS), personality=personality.value)
                )
                self._ai_reactions[ai_id] = AIReaction(Verdict.NEUTRAL, Verdict.NEUTRAL.value, "")

            self._bj_engine = BlackjackEngine(seats, num_decks=6, min_bet=MIN_BET)
            self._poker_engine = None
            self._prepare_bj_betting()
            self._broadcast_game_state()

    def _prepare_bj_betting(self) -> None:
        assert self._bj_engine is not None
        self._bj_pending_bets.clear()
        self._showdown_recorded = False
        for prof in self._profilers.values():
            prof.start_new_hand()
        self._bj_engine.prepare_new_round()
        self._dealer_reaction = AIReaction(self._dealer_reaction.verdict, self._dealer_reaction.ring_color_key, "")
        for ai_id, prev in list(self._ai_reactions.items()):
            self._ai_reactions[ai_id] = AIReaction(prev.verdict, prev.ring_color_key, "")

    def _handle_next_round(self) -> None:
        if self.game_mode == "poker" and self._poker_engine is not None:
            eng = self._poker_engine
            if eng.street not in (PokerStreet.SHOWDOWN, PokerStreet.IDLE):
                return
            if len(eng.active_chip_indices()) < 2:
                self._handle_reset_chips()
                return
            self._showdown_recorded = False
            self._last_human_aggressor_id = None
            for prof in self._profilers.values():
                prof.start_new_hand()
            for ai_id, prev in list(self._ai_reactions.items()):
                self._ai_reactions[ai_id] = AIReaction(prev.verdict, prev.ring_color_key, "")
            eng.start_hand()
            self._next_auto_step_time = time.perf_counter() + self.ai_step_delay
            self._broadcast_game_state()

        elif self.game_mode == "blackjack" and self._bj_engine is not None:
            if self._bj_engine.phase is not BJPhase.SETTLEMENT:
                return
            active_humans = [p for p in self._bj_engine.human_participants if not p.chips.is_busted]
            if not active_humans:
                self._handle_reset_chips()
                return
            self._prepare_bj_betting()
            self._broadcast_game_state()

    def _handle_reset_chips(self) -> None:
        if self.game_mode == "poker" and self._poker_engine is not None:
            for p in self._poker_engine.players:
                p.chips.reset(DEFAULT_STARTING_CHIPS)
            self._showdown_recorded = False
            self._last_human_aggressor_id = None
            for prof in self._profilers.values():
                prof.start_new_hand()
            self._poker_engine.start_hand()
            self._next_auto_step_time = time.perf_counter() + self.ai_step_delay
            self._broadcast_game_state()
        elif self.game_mode == "blackjack" and self._bj_engine is not None:
            for p in self._bj_engine.participants:
                p.chips.reset(DEFAULT_STARTING_CHIPS)
            self._prepare_bj_betting()
            self._broadcast_game_state()

    # ------------------------------------------------------------------
    # Poker actions
    # ------------------------------------------------------------------
    def _handle_poker_action(self, player_id: str, pkt: dict[str, Any]) -> None:
        eng = self._poker_engine
        if eng is None or eng.current_player is None or eng.current_player.player_id != player_id:
            return
        try:
            action = PokerAction(str(pkt.get("action", "")))
        except ValueError:
            return

        target_bet_to = int(pkt.get("target_bet_to", 0))
        decision_time = float(pkt.get("decision_time_sec", 2.0))
        slider_changes = int(pkt.get("slider_changes", 0))
        pot_before = eng.total_pot
        street_name = eng.street.value

        try:
            res = eng.apply_action(player_id, action, target_bet_to=target_bet_to)
        except ValueError as exc:
            self._safe_send(self._clients[player_id].sock, {"type": "error", "message": str(exc)})
            return

        added = int(res["added_chips"])
        if action in (PokerAction.BET, PokerAction.RAISE, PokerAction.ALL_IN):
            self._last_human_aggressor_id = player_id

        profiler = self._profilers.setdefault(player_id, PlayerProfiler())
        assessment = profiler.observe_action(
            game_mode="poker",
            street=street_name,
            action_type=action.value,
            bet_amount=added,
            pot_size=pot_before,
            stack_size=eng.get_player(player_id).chips.balance,
            decision_time_sec=decision_time,
            slider_changes=slider_changes,
        )

        # Update AI psychological reactions to latest human action
        for p in eng.players:
            if not p.is_human and p.in_hand:
                self._ai_reactions[p.player_id] = self._poker_ai.react_to_human(p.personality, assessment)

        self._record_poker_showdowns_if_done()
        self._next_auto_step_time = time.perf_counter() + self.ai_step_delay
        self._broadcast_game_state()

    def _record_poker_showdowns_if_done(self) -> None:
        eng = self._poker_engine
        if eng is None or self._showdown_recorded:
            return
        if eng.street is PokerStreet.SHOWDOWN and eng.last_summary is not None:
            if not eng.last_summary.won_by_fold:
                for p in eng.players:
                    if p.is_human and p.in_hand and p.player_id in self._profilers:
                        strength = HandEvaluator.estimate_strength(p.hole_cards, eng.community_cards)
                        self._profilers[p.player_id].record_showdown(game_mode="poker", hand_strength=strength)
            self._showdown_recorded = True

    # ------------------------------------------------------------------
    # Blackjack actions
    # ------------------------------------------------------------------
    def _handle_bj_wager(self, player_id: str, pkt: dict[str, Any]) -> None:
        eng = self._bj_engine
        if eng is None or eng.phase is not BJPhase.BETTING:
            return
        try:
            participant = eng.get_participant(player_id)
        except KeyError:
            return
        if participant.chips.is_busted:
            return

        wager = int(pkt.get("amount", MIN_BET))
        wager = min(participant.chips.balance, max(MIN_BET if participant.chips.balance >= MIN_BET else participant.chips.balance, wager))
        decision_time = float(pkt.get("decision_time_sec", 2.0))
        slider_changes = int(pkt.get("slider_changes", 0))

        self._bj_pending_bets[player_id] = wager
        participant.last_action_text = f"Đã cược {wager}"

        profiler = self._profilers.setdefault(player_id, PlayerProfiler())
        assessment = profiler.observe_action(
            game_mode="blackjack",
            street="betting",
            action_type="wager",
            bet_amount=wager,
            pot_size=wager * 2,
            stack_size=participant.chips.balance - wager,
            decision_time_sec=decision_time,
            slider_changes=slider_changes,
        )
        self._broadcast_bj_reactions(assessment)
        self._try_start_bj_round_if_all_bet()
        self._broadcast_game_state()

    def _try_start_bj_round_if_all_bet(self) -> None:
        eng = self._bj_engine
        if eng is None or eng.phase is not BJPhase.BETTING:
            return
        active_connected_humans = [
            p for p in eng.human_participants
            if p.player_id in self._clients and not p.chips.is_busted
        ]
        if not active_connected_humans:
            return
        if all(p.player_id in self._bj_pending_bets for p in active_connected_humans):
            bets = dict(self._bj_pending_bets)
            for ai in eng.ai_participants:
                if not ai.chips.is_busted:
                    bets[ai.player_id] = self._bj_ai.choose_bet(ai)
            eng.start_round(bets)
            self._next_auto_step_time = time.perf_counter() + self.ai_step_delay
            self._record_bj_showdowns_if_done()

    def _handle_bj_action(self, player_id: str, pkt: dict[str, Any]) -> None:
        eng = self._bj_engine
        if eng is None or eng.phase is not BJPhase.PLAYER_TURN:
            return
        actor = eng.current_human_actor()
        if actor is None or actor.player_id != player_id:
            return
        try:
            action = BJAction(str(pkt.get("action", "")))
        except ValueError:
            return

        decision_time = float(pkt.get("decision_time_sec", 2.0))
        try:
            res = eng.apply_action(player_id, action)
        except ValueError as exc:
            self._safe_send(self._clients[player_id].sock, {"type": "error", "message": str(exc)})
            return

        extra_bet = int(res["extra_bet"])
        profiler = self._profilers.setdefault(player_id, PlayerProfiler())
        assessment = profiler.observe_action(
            game_mode="blackjack",
            street="play",
            action_type=action.value,
            bet_amount=extra_bet,
            pot_size=actor.total_bet * 2,
            stack_size=actor.chips.balance,
            decision_time_sec=decision_time,
            slider_changes=0,
        )
        self._broadcast_bj_reactions(assessment)
        self._record_bj_showdowns_if_done()
        self._next_auto_step_time = time.perf_counter() + self.ai_step_delay
        self._broadcast_game_state()

    def _broadcast_bj_reactions(self, assessment) -> None:
        self._dealer_reaction = self._bj_ai.react_to_human(assessment, is_dealer=True)
        if self._bj_engine is not None:
            for ai in self._bj_engine.ai_participants:
                if not ai.chips.is_busted:
                    self._ai_reactions[ai.player_id] = self._bj_ai.react_to_human(
                        assessment, is_dealer=False, personality_name=ai.personality
                    )

    def _record_bj_showdowns_if_done(self) -> None:
        eng = self._bj_engine
        if eng is None or self._showdown_recorded:
            return
        if eng.phase is BJPhase.SETTLEMENT:
            for p in eng.human_participants:
                if p.hands and p.player_id in self._profilers:
                    self._profilers[p.player_id].record_showdown(
                        game_mode="blackjack",
                        hand_strength=eng.hand_strength_estimate_for(p.player_id),
                    )
            self._showdown_recorded = True

    # ------------------------------------------------------------------
    # Server background tick for AI & Dealer turns
    # ------------------------------------------------------------------
    def _tick_loop(self) -> None:
        while self._running:
            time.sleep(0.05)
            now = time.perf_counter()
            with self._lock:
                if not self._in_game or now < self._next_auto_step_time:
                    continue

                if self.game_mode == "poker" and self._poker_engine is not None:
                    eng = self._poker_engine
                    cur = eng.current_player
                    if (
                        cur is not None
                        and not cur.is_human
                        and eng.street not in (PokerStreet.SHOWDOWN, PokerStreet.IDLE)
                    ):
                        target_pid = self._last_human_aggressor_id
                        if target_pid and target_pid in self._profilers:
                            assessment = self._profilers[target_pid].last_assessment
                            human_aggr = True
                        else:
                            first_prof = next(iter(self._profilers.values()), PlayerProfiler())
                            assessment = first_prof.last_assessment
                            human_aggr = False

                        action, target_to, reaction = self._poker_ai.decide_action(
                            eng, cur, assessment, human_is_aggressor=human_aggr
                        )
                        self._ai_reactions[cur.player_id] = reaction
                        eng.apply_action(cur.player_id, action, target_bet_to=target_to)
                        self._record_poker_showdowns_if_done()
                        self._next_auto_step_time = now + self.ai_step_delay
                        self._broadcast_game_state()

                elif self.game_mode == "blackjack" and self._bj_engine is not None:
                    eng = self._bj_engine
                    if eng.phase is BJPhase.AI_TURNS:
                        actor = eng.current_ai_actor()
                        if actor is not None:
                            act = self._bj_ai.decide_action(eng, actor)
                            eng.apply_action(actor.player_id, act)
                            self._record_bj_showdowns_if_done()
                            self._next_auto_step_time = now + self.ai_step_delay
                            self._broadcast_game_state()
                    elif eng.phase is BJPhase.DEALER_TURN:
                        eng.step_dealer_draw()
                        self._record_bj_showdowns_if_done()
                        self._next_auto_step_time = now + self.ai_step_delay
                        self._broadcast_game_state()

    # ------------------------------------------------------------------
    # Serialization & Broadcasting
    # ------------------------------------------------------------------
    def _safe_send(self, sock: socket.socket, payload: dict[str, Any]) -> None:
        try:
            send_packet(sock, payload)
        except OSError:
            pass

    def _broadcast_lobby(self) -> None:
        players_info = [
            {
                "player_id": pid,
                "name": self._clients[pid].name,
                "is_host": self._clients[pid].is_host,
            }
            for pid in self._player_order
            if pid in self._clients
        ]
        pkt = {
            "type": "lobby_state",
            "mode": self.game_mode,
            "ai_count": self.ai_count,
            "host_ip": self.local_ip,
            "port": self.port,
            "in_game": self._in_game,
            "players": players_info,
        }
        for c in list(self._clients.values()):
            self._safe_send(c.sock, pkt)

    def _broadcast_game_state(self) -> None:
        for pid, client in list(self._clients.items()):
            if self.game_mode == "poker":
                state = self._serialize_poker_for(pid, client.is_host)
            else:
                state = self._serialize_bj_for(pid, client.is_host)
            self._safe_send(client.sock, {"type": "game_state", "state": state})

    def _serialize_poker_for(self, viewer_id: str, is_host: bool) -> dict[str, Any]:
        eng = self._poker_engine
        assert eng is not None
        reveal_all = eng.street is PokerStreet.SHOWDOWN and (
            eng.last_summary is not None and not eng.last_summary.won_by_fold
        )
        players_out = []
        for idx, p in enumerate(eng.players):
            show_cards = (p.player_id == viewer_id) or (reveal_all and not p.folded)
            cards_out = [c.code if show_cards else "??" for c in p.hole_cards]
            react = self._ai_reactions.get(p.player_id)
            hand_label = ""
            if show_cards and len(p.hole_cards) == 2 and len(eng.community_cards) >= 3 and not p.folded:
                hand_label = HandEvaluator.evaluate(p.hole_cards + eng.community_cards).label_vi

            players_out.append(
                {
                    "player_id": p.player_id,
                    "name": p.name,
                    "is_human": p.is_human,
                    "chips": p.chips.balance,
                    "current_bet": p.current_bet,
                    "folded": p.folded,
                    "all_in": p.all_in,
                    "last_action_text": p.last_action_text,
                    "is_dealer": idx == eng.dealer_index,
                    "ring_color_key": react.ring_color_key if react else "neutral",
                    "speech": react.speech if react else "",
                    "cards": cards_out,
                    "hand_label": hand_label,
                }
            )

        legal = eng.get_legal_actions(viewer_id)
        legal_serialized = {
            "actions": [a.value for a in legal["actions"]],  # type: ignore[union-attr]
            "to_call": int(legal["to_call"]),
            "min_raise_to": int(legal["min_raise_to"]),
            "max_bet_to": int(legal["max_bet_to"]),
        }

        prof = self._profilers.get(viewer_id)
        return {
            "mode": "poker",
            "viewer_id": viewer_id,
            "is_host": is_host,
            "host_ip": self.local_ip,
            "port": self.port,
            "hand_number": eng.hand_number,
            "street": eng.street.value,
            "street_vi": eng.street.label_vi,
            "pot": eng.total_pot,
            "small_blind": eng.small_blind,
            "big_blind": eng.big_blind,
            "current_bet": eng.current_bet,
            "current_turn_id": eng.current_player.player_id if eng.current_player else None,
            "community_cards": [c.code for c in eng.community_cards],
            "players": players_out,
            "legal": legal_serialized,
            "summary_message": eng.last_summary.message_vi if eng.last_summary else "",
            "needs_reset": len(eng.active_chip_indices()) < 2,
            "debug_metrics": prof.get_debug_metrics() if prof else {},
        }

    def _serialize_bj_for(self, viewer_id: str, is_host: bool) -> dict[str, Any]:
        eng = self._bj_engine
        assert eng is not None
        dealer_cards_out = [
            c.code if (idx == 0 or eng.dealer_hole_revealed) else "??"
            for idx, c in enumerate(eng.dealer_cards)
        ]

        current_turn_id: Optional[str] = None
        if eng.phase is BJPhase.PLAYER_TURN:
            act_h = eng.current_human_actor()
            current_turn_id = act_h.player_id if act_h else None
        elif eng.phase is BJPhase.AI_TURNS:
            act_a = eng.current_ai_actor()
            current_turn_id = act_a.player_id if act_a else None

        players_out = []
        for p in eng.participants:
            react = self._ai_reactions.get(p.player_id)
            hands_out = []
            for h_idx, h in enumerate(p.hands):
                hands_out.append(
                    {
                        "cards": [c.code for c in h.cards],
                        "bet": h.bet,
                        "value": h.value,
                        "is_soft": h.is_soft,
                        "result": h.result,
                        "result_vi": h.result_vi,
                        "is_active": (current_turn_id == p.player_id and p.active_hand_index == h_idx),
                    }
                )
            players_out.append(
                {
                    "player_id": p.player_id,
                    "name": p.name,
                    "is_human": p.is_human,
                    "chips": p.chips.balance,
                    "total_bet": p.total_bet,
                    "last_action_text": p.last_action_text,
                    "ring_color_key": react.ring_color_key if react else "neutral",
                    "speech": react.speech if react else "",
                    "hands": hands_out,
                }
            )

        legal_actions: list[str] = []
        if eng.phase is BJPhase.PLAYER_TURN and current_turn_id == viewer_id:
            legal_actions = [a.value for a in eng.get_legal_actions(viewer_id)]

        active_humans = [p for p in eng.human_participants if p.player_id in self._clients and not p.chips.is_busted]
        prof = self._profilers.get(viewer_id)
        return {
            "mode": "blackjack",
            "viewer_id": viewer_id,
            "is_host": is_host,
            "host_ip": self.local_ip,
            "port": self.port,
            "round_number": eng.round_number,
            "phase": eng.phase.value,
            "phase_vi": eng.phase.label_vi,
            "last_message_vi": eng.last_message_vi,
            "dealer_cards": dealer_cards_out,
            "dealer_value": eng.dealer_value,
            "dealer_hole_revealed": eng.dealer_hole_revealed,
            "dealer_ring": self._dealer_reaction.ring_color_key,
            "dealer_speech": self._dealer_reaction.speech,
            "current_turn_id": current_turn_id,
            "my_bet_submitted": viewer_id in self._bj_pending_bets,
            "pending_bet_count": sum(1 for p in active_humans if p.player_id not in self._bj_pending_bets),
            "players": players_out,
            "legal_actions": legal_actions,
            "needs_reset": len(active_humans) == 0,
            "debug_metrics": prof.get_debug_metrics() if prof else {},
        }
