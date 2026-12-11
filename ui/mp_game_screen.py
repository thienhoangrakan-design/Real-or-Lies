"""Unified Multiplayer Table Screen (Poker & Blackjack over TCP)."""

from __future__ import annotations

import time
from typing import Any, Optional

import pygame

from core.chips import MIN_BET
from core.deck import parse_card
from network.client import GameRoomClient
from network.server import GameRoomServer
from ui.table_view import TableView
from ui.theme import Colors, FontManager
from ui.widgets import AvatarRenderer, BetSlider, Button, CardRenderer, DebugOverlay


class MultiplayerGameScreen:
    """Renders authoritative server snapshots for Multiplayer Poker & Blackjack."""

    def __init__(
        self,
        width: int,
        height: int,
        client: GameRoomClient,
        server: Optional[GameRoomServer] = None,
    ) -> None:
        self.width = width
        self.height = height
        self.client = client
        self.server = server

        self._was_my_turn: bool = False
        self._turn_start_time: float = time.perf_counter()
        self._last_betting_round: int = -1

        self._build_controls()

    def _build_controls(self) -> None:
        self.btn_leave = Button(pygame.Rect(18, 12, 126, 34), "← Rời phòng", font_size=14, radius=8)
        self.btn_lobby = Button(pygame.Rect(154, 12, 118, 34), "Về Sảnh", font_size=13, radius=8)
        self.btn_reset = Button(
            pygame.Rect(282, 12, 142, 34),
            "Reset 1000 Chip",
            bg=Colors.BTN_WARN,
            hover_bg=Colors.BTN_WARN_HOVER,
            font_size=13,
            radius=8,
        )

        dock_y = self.height - 96
        # Action buttons (relabelled dynamically for Poker vs Blackjack)
        self.btn_act1 = Button(pygame.Rect(42, dock_y + 24, 126, 46), "Bỏ bài", bg=Colors.BTN_DANGER, hover_bg=Colors.BTN_DANGER_HOVER, font_size=16)
        self.btn_act2 = Button(pygame.Rect(180, dock_y + 24, 152, 46), "Xem bài", bg=Colors.BTN_ACCENT, hover_bg=Colors.BTN_ACCENT_HOVER, font_size=16)
        self.btn_act3 = Button(pygame.Rect(344, dock_y + 24, 156, 46), "Tố", bg=Colors.BTN_PRIMARY, hover_bg=Colors.BTN_PRIMARY_HOVER, font_size=16)
        self.btn_act4 = Button(pygame.Rect(512, dock_y + 24, 118, 46), "All-in", bg=Colors.BTN_WARN, hover_bg=Colors.BTN_WARN_HOVER, font_size=16)

        slider_x = 656
        self.slider = BetSlider(pygame.Rect(slider_x, dock_y + 38, 300, 26), min_val=MIN_BET, max_val=1000, step=5)
        self.btn_q_min = Button(pygame.Rect(slider_x + 318, dock_y + 24, 78, 38), "Min 5", font_size=13, radius=8)
        self.btn_q_half = Button(pygame.Rect(slider_x + 404, dock_y + 24, 88, 38), "1/2 Pot", font_size=13, radius=8)
        self.btn_q_allin = Button(pygame.Rect(slider_x + 500, dock_y + 24, 78, 38), "All-in", font_size=13, radius=8)

        self.btn_center_cta = Button(
            pygame.Rect(self.width // 2 - 125, self.height - 154, 250, 44),
            "Ván tiếp theo",
            bg=Colors.BTN_PRIMARY,
            hover_bg=Colors.BTN_PRIMARY_HOVER,
            font_size=17,
            radius=10,
        )

    def shutdown_network(self) -> None:
        self.client.close()
        if self.server is not None:
            self.server.stop()
            self.server = None

    def _sync_local_turn_timer(self, state: dict[str, Any]) -> None:
        viewer_id = state.get("viewer_id")
        mode = state.get("mode")

        if mode == "poker":
            is_my_turn = (state.get("current_turn_id") == viewer_id) and state.get("street") not in ("showdown", "idle")
            if is_my_turn and not self._was_my_turn:
                self._turn_start_time = time.perf_counter()
                legal = state.get("legal", {})
                min_to = max(MIN_BET, int(legal.get("min_raise_to", MIN_BET)))
                max_to = max(min_to, int(legal.get("max_bet_to", min_to)))
                self.slider.configure(min_to, max_to, initial=min_to)
                self.slider.reset_tracking()
            self._was_my_turn = is_my_turn
        else:
            phase = state.get("phase")
            round_no = int(state.get("round_number", 0))
            me = next((p for p in state.get("players", []) if p["player_id"] == viewer_id), None)
            if phase == "betting" and not state.get("my_bet_submitted", False):
                if self._last_betting_round != round_no:
                    self._last_betting_round = round_no
                    self._turn_start_time = time.perf_counter()
                    bal = int(me["chips"]) if me else 1000
                    min_b = MIN_BET if bal >= MIN_BET else max(1, bal)
                    self.slider.configure(min_b, max(min_b, bal), initial=min(max(min_b, 20), max(min_b, bal)))
                    self.slider.reset_tracking()
            is_my_play = (phase == "player_turn") and (state.get("current_turn_id") == viewer_id)
            if is_my_play and not self._was_my_turn:
                self._turn_start_time = time.perf_counter()
            self._was_my_turn = is_my_play

    def update(self) -> Optional[dict[str, object]]:
        snap = self.client.snapshot()
        if not snap["connected"]:
            return {"action": "disconnected"}
        if snap["game_state"] is None and snap["lobby_state"] is not None:
            return {"action": "back_to_lobby"}
        if snap["game_state"] is not None:
            self._sync_local_turn_timer(snap["game_state"])
        return None

    def handle_event(self, event: pygame.event.Event) -> Optional[dict[str, object]]:
        if self.btn_leave.handle_event(event):
            self.shutdown_network()
            return {"action": "menu"}

        snap = self.client.snapshot()
        state = snap["game_state"]
        if state is None:
            return None

        is_host = bool(state.get("is_host", False))
        if is_host and self.btn_lobby.handle_event(event):
            self.client.send_return_lobby()
            return None
        if is_host and self.btn_reset.handle_event(event):
            self.client.send_reset_chips()
            return None

        if state.get("mode") == "poker":
            self._handle_poker_event(event, state)
        else:
            self._handle_bj_event(event, state)
        return None

    def _handle_poker_event(self, event: pygame.event.Event, state: dict[str, Any]) -> None:
        street = state.get("street")
        is_host = bool(state.get("is_host", False))
        if street in ("showdown", "idle"):
            if is_host and self.btn_center_cta.handle_event(event):
                if state.get("needs_reset"):
                    self.client.send_reset_chips()
                else:
                    self.client.send_next_round()
            return

        if state.get("current_turn_id") != state.get("viewer_id"):
            return

        legal = state.get("legal", {})
        allowed = set(legal.get("actions", []))
        min_to = int(legal.get("min_raise_to", MIN_BET))
        max_to = int(legal.get("max_bet_to", MIN_BET))
        can_raise = ("bet" in allowed) or ("raise" in allowed)

        self.slider.enabled = can_raise
        self.slider.handle_event(event)

        if can_raise:
            if self.btn_q_min.handle_event(event):
                self.slider.set_value(min_to, count_as_change=True)
                return
            if self.btn_q_half.handle_event(event):
                pot = int(state.get("pot", 20))
                cur_bet = int(state.get("current_bet", 0))
                half = max(min_to, int(round((cur_bet + max(MIN_BET, pot // 2)) / 5.0) * 5))
                self.slider.set_value(min(max_to, half), count_as_change=True)
                return
            if self.btn_q_allin.handle_event(event):
                self.slider.set_value(max_to, count_as_change=True)
                return

        dt = max(0.2, time.perf_counter() - self._turn_start_time)
        sc = self.slider.change_count

        if "fold" in allowed and self.btn_act1.handle_event(event):
            self.client.send_poker_action("fold", 0, dt, sc)
        elif "check" in allowed and self.btn_act2.handle_event(event):
            self.client.send_poker_action("check", 0, dt, sc)
        elif "call" in allowed and self.btn_act2.handle_event(event):
            self.client.send_poker_action("call", 0, dt, sc)
        elif can_raise and self.btn_act3.handle_event(event):
            act = "bet" if "bet" in allowed else "raise"
            self.client.send_poker_action(act, self.slider.value, dt, sc)
        elif "all_in" in allowed and self.btn_act4.handle_event(event):
            self.client.send_poker_action("all_in", max_to, dt, sc)

    def _handle_bj_event(self, event: pygame.event.Event, state: dict[str, Any]) -> None:
        phase = state.get("phase")
        viewer_id = state.get("viewer_id")
        is_host = bool(state.get("is_host", False))
        me = next((p for p in state.get("players", []) if p["player_id"] == viewer_id), None)
        my_chips = int(me["chips"]) if me else 0

        if phase == "betting":
            can_bet = (not state.get("my_bet_submitted", False)) and my_chips > 0
            self.slider.enabled = can_bet
            if can_bet:
                self.slider.handle_event(event)
                if self.btn_q_min.handle_event(event):
                    self.slider.set_value(self.slider.min_val, count_as_change=True)
                    return
                if self.btn_q_half.handle_event(event):
                    half = max(MIN_BET, int(round((my_chips // 2) / 5.0) * 5))
                    self.slider.set_value(min(self.slider.max_val, half), count_as_change=True)
                    return
                if self.btn_q_allin.handle_event(event):
                    self.slider.set_value(self.slider.max_val, count_as_change=True)
                    return
                if self.btn_center_cta.handle_event(event):
                    dt = max(0.2, time.perf_counter() - self._turn_start_time)
                    self.client.send_bj_wager(self.slider.value, dt, self.slider.change_count)
            return

        if phase == "player_turn" and state.get("current_turn_id") == viewer_id:
            legal = set(state.get("legal_actions", []))
            dt = max(0.2, time.perf_counter() - self._turn_start_time)
            if "hit" in legal and self.btn_act1.handle_event(event):
                self.client.send_bj_action("hit", dt)
            elif "stand" in legal and self.btn_act2.handle_event(event):
                self.client.send_bj_action("stand", dt)
            elif "double" in legal and self.btn_act3.handle_event(event):
                self.client.send_bj_action("double", dt)
            elif "split" in legal and self.btn_act4.handle_event(event):
                self.client.send_bj_action("split", dt)
            return

        if phase == "settlement" and is_host:
            if self.btn_center_cta.handle_event(event):
                if state.get("needs_reset"):
                    self.client.send_reset_chips()
                else:
                    self.client.send_next_round()

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------
    def draw(
        self,
        surface: pygame.Surface,
        fonts: FontManager,
        mouse_pos: tuple[int, int],
        show_debug: bool,
    ) -> None:
        surface.fill(Colors.BG_DARK)
        snap = self.client.snapshot()
        state = snap["game_state"]
        if state is None:
            wait = fonts.get(18, bold=True).render("Đang đồng bộ bàn chơi...", True, Colors.TEXT_GOLD)
            surface.blit(wait, wait.get_rect(center=(self.width // 2, self.height // 2)))
            return

        if state.get("mode") == "poker":
            self._draw_poker(surface, fonts, mouse_pos, state, show_debug)
        else:
            self._draw_bj(surface, fonts, mouse_pos, state, show_debug)

    def _draw_top_bar(
        self,
        surface: pygame.Surface,
        fonts: FontManager,
        mouse_pos: tuple[int, int],
        title: str,
        state: dict[str, Any],
    ) -> None:
        pygame.draw.rect(surface, Colors.BG_PANEL, pygame.Rect(0, 0, self.width, 56))
        pygame.draw.line(surface, Colors.BORDER_SUBTLE, (0, 56), (self.width, 56), 1)
        self.btn_leave.draw(surface, fonts, mouse_pos)
        if state.get("is_host"):
            self.btn_lobby.draw(surface, fonts, mouse_pos)
            self.btn_reset.draw(surface, fonts, mouse_pos)

        hdr = fonts.get(17, bold=True).render(title, True, Colors.TEXT_PRIMARY)
        surface.blit(hdr, hdr.get_rect(centerx=self.width // 2 + 40, centery=28))

        room_lbl = fonts.get(12, bold=False).render(
            f"IP: {state.get('host_ip')}:{state.get('port')}  •  [Tab] Debug",
            True,
            Colors.TEXT_MUTED,
        )
        surface.blit(room_lbl, (self.width - room_lbl.get_width() - 16, 20))

    @staticmethod
    def _draw_card_code(
        surface: pygame.Surface,
        fonts: FontManager,
        code: str,
        x: int,
        y: int,
        w: int,
        h: int,
        highlight: bool = False,
    ) -> None:
        if code == "??":
            CardRenderer.draw_card(surface, fonts, None, x, y, w, h, face_up=False)
        else:
            CardRenderer.draw_card(surface, fonts, parse_card(code), x, y, w, h, face_up=True, highlight=highlight)

    def _draw_poker(
        self,
        surface: pygame.Surface,
        fonts: FontManager,
        mouse_pos: tuple[int, int],
        state: dict[str, Any],
        show_debug: bool,
    ) -> None:
        ticks = pygame.time.get_ticks()
        self._draw_top_bar(
            surface,
            fonts,
            mouse_pos,
            f"MULTIPLAYER POKER  •  Ván #{state['hand_number']}  •  {state['street_vi']}",
            state,
        )
        table_rect = TableView.draw_table(surface, self.width, self.height)

        TableView.draw_pot_badge(
            surface,
            fonts,
            (table_rect.centerx, table_rect.centery - 74),
            int(state["pot"]),
            subtitle=f"Blind: {state['small_blind']}/{state['big_blind']}  •  Cược hiện tại: {state['current_bet']}",
        )

        # Community cards
        comm = state.get("community_cards", [])
        card_w, card_h, gap = 70, 98, 12
        start_x = table_rect.centerx - (5 * card_w + 4 * gap) // 2
        cards_y = table_rect.centery - 24
        for idx in range(5):
            cx = start_x + idx * (card_w + gap)
            if idx < len(comm):
                self._draw_card_code(surface, fonts, comm[idx], cx, cards_y, card_w, card_h)
            else:
                pygame.draw.rect(surface, (16, 76, 48), pygame.Rect(cx, cards_y, card_w, card_h), width=2, border_radius=8)

        viewer_id = state["viewer_id"]
        players = state["players"]
        me = next((p for p in players if p["player_id"] == viewer_id), players[0])
        others = [p for p in players if p["player_id"] != viewer_id]

        seats = TableView.poker_ai_seats(self.width, self.height, max(1, len(others)))
        for idx, opp in enumerate(others[:4]):
            (sx, sy), bubble_dir = seats[idx]
            is_turn = state.get("current_turn_id") == opp["player_id"]
            AvatarRenderer.draw_avatar(
                surface,
                fonts,
                (sx, sy),
                name=opp["name"],
                chips_text=f"{opp['chips']} chip",
                action_text=opp["last_action_text"],
                ring_color_key=opp.get("ring_color_key", "neutral"),
                fill_color=Colors.AVATAR_FILLS[idx % len(Colors.AVATAR_FILLS)],
                is_active_turn=is_turn,
                is_folded=bool(opp["folded"]),
                is_dealer_button=bool(opp["is_dealer"]),
                speech=opp.get("speech", ""),
                ticks_ms=ticks,
                bubble_direction=bubble_dir,
            )
            if opp["cards"] and not opp["folded"]:
                mw, mh = 44, 62
                bx = sx + 42 if sx <= table_rect.centerx else sx - 42 - (mw * 2 + 4)
                for c_idx, code in enumerate(opp["cards"]):
                    self._draw_card_code(surface, fonts, code, bx + c_idx * (mw + 4), sy - 22, mw, mh)

        # Local player cards at bottom center
        hx, hy = table_rect.centerx, table_rect.bottom - 52
        is_my_turn = state.get("current_turn_id") == viewer_id and state["street"] not in ("showdown", "idle")
        if me["cards"]:
            hw, hh = 74, 104
            for c_idx, code in enumerate(me["cards"]):
                self._draw_card_code(surface, fonts, code, hx - hw - 6 + c_idx * (hw + 12), hy - 22, hw, hh, highlight=is_my_turn)

        info_box = pygame.Rect(hx - 290, hy + 8, 200, 62)
        pygame.draw.rect(surface, Colors.BG_PANEL, info_box, border_radius=10)
        pygame.draw.rect(surface, Colors.TEXT_GOLD if is_my_turn else Colors.BORDER_SUBTLE, info_box, width=2 if is_my_turn else 1, border_radius=10)
        d_tag = " [D]" if me.get("is_dealer") else ""
        surface.blit(fonts.get(14, bold=True).render(f"{me['name']}{d_tag} • {me['chips']} chip", True, Colors.TEXT_GOLD), (info_box.left + 10, info_box.top + 8))
        sub = me.get("hand_label") or me.get("last_action_text") or ("Đến lượt bạn!" if is_my_turn else "Đang chờ...")
        surface.blit(fonts.get(13, bold=False).render(sub, True, Colors.TEXT_PRIMARY), (info_box.left + 10, info_box.top + 34))

        # Showdown banner
        if state["street"] in ("showdown", "idle"):
            msg = state.get("summary_message") or "Kết thúc ván bài."
            ms = fonts.get(15, bold=True).render(msg, True, Colors.TEXT_GOLD)
            br = pygame.Rect(0, 0, max(380, ms.get_width() + 36), 36)
            br.centerx = self.width // 2
            br.bottom = self.height - 166
            pygame.draw.rect(surface, (18, 28, 38), br, border_radius=10)
            pygame.draw.rect(surface, Colors.TEXT_GOLD, br, width=2, border_radius=10)
            surface.blit(ms, ms.get_rect(center=br.center))

            if state.get("is_host"):
                self.btn_center_cta.label = "Reset 1000 Chip & Chơi lại" if state.get("needs_reset") else "Chia ván tiếp theo"
                self.btn_center_cta.draw(surface, fonts, mouse_pos)
            else:
                w = fonts.get(14, bold=False).render("Đang chờ Chủ phòng chia ván tiếp theo...", True, Colors.TEXT_SECONDARY)
                surface.blit(w, w.get_rect(centerx=self.width // 2, top=self.height - 144))

        # Dock controls
        dock = pygame.Rect(0, self.height - 96, self.width, 96)
        pygame.draw.rect(surface, Colors.BG_PANEL, dock)
        pygame.draw.line(surface, Colors.BORDER_SUBTLE, (0, dock.top), (self.width, dock.top), 1)

        legal = state.get("legal", {})
        allowed = set(legal.get("actions", []))
        to_call = int(legal.get("to_call", 0))
        can_raise = is_my_turn and (("bet" in allowed) or ("raise" in allowed))

        self.btn_act1.label = "Bỏ bài"
        self.btn_act1.bg, self.btn_act1.hover_bg = Colors.BTN_DANGER, Colors.BTN_DANGER_HOVER
        self.btn_act1.enabled = is_my_turn and "fold" in allowed

        self.btn_act2.label = "Xem bài (Check)" if "check" in allowed else f"Theo {to_call} (Call)"
        self.btn_act2.bg, self.btn_act2.hover_bg = Colors.BTN_ACCENT, Colors.BTN_ACCENT_HOVER
        self.btn_act2.enabled = is_my_turn and (("check" in allowed) or ("call" in allowed))

        self.btn_act3.label = f"{'Cược' if 'bet' in allowed else 'Tố'} {self.slider.value}"
        self.btn_act3.bg, self.btn_act3.hover_bg = Colors.BTN_PRIMARY, Colors.BTN_PRIMARY_HOVER
        self.btn_act3.enabled = can_raise

        self.btn_act4.label = "All-in"
        self.btn_act4.bg, self.btn_act4.hover_bg = Colors.BTN_WARN, Colors.BTN_WARN_HOVER
        self.btn_act4.enabled = is_my_turn and "all_in" in allowed

        self.slider.enabled = can_raise
        self.btn_q_min.enabled = can_raise
        self.btn_q_half.label = "1/2 Pot"
        self.btn_q_half.enabled = can_raise
        self.btn_q_allin.enabled = can_raise

        for b in (self.btn_act1, self.btn_act2, self.btn_act3, self.btn_act4, self.btn_q_min, self.btn_q_half, self.btn_q_allin):
            b.draw(surface, fonts, mouse_pos)
        self.slider.draw(surface, fonts)

        if show_debug and state.get("debug_metrics"):
            DebugOverlay.draw(surface, fonts, state["debug_metrics"], (self.width - 14, 66))

    def _draw_bj(
        self,
        surface: pygame.Surface,
        fonts: FontManager,
        mouse_pos: tuple[int, int],
        state: dict[str, Any],
        show_debug: bool,
    ) -> None:
        ticks = pygame.time.get_ticks()
        self._draw_top_bar(
            surface,
            fonts,
            mouse_pos,
            f"MULTIPLAYER BLACKJACK (3:2)  •  Ván #{state['round_number']}  •  {state['phase_vi']}",
            state,
        )
        table_rect = TableView.draw_table(surface, self.width, self.height)

        # Dealer avatar at top center
        dealer_pos = (table_rect.centerx, table_rect.top - 16)
        d_cards = state.get("dealer_cards", [])
        d_txt = (
            f"Điểm: {state['dealer_value']}" + ("" if state["dealer_hole_revealed"] else " + ?")
            if d_cards
            else "Dừng từ 17+"
        )
        AvatarRenderer.draw_avatar(
            surface,
            fonts,
            dealer_pos,
            name="Nhà cái (Dealer)",
            chips_text="Luật Casino S17",
            action_text=d_txt,
            ring_color_key=state.get("dealer_ring", "neutral"),
            fill_color=Colors.DEALER_FILL,
            is_active_turn=state.get("phase") == "dealer_turn",
            speech=state.get("dealer_speech", ""),
            ticks_ms=ticks,
            bubble_direction="right",
        )
        if d_cards:
            cw, ch, ov = 68, 96, 46
            dx = table_rect.centerx - (cw + (len(d_cards) - 1) * ov) // 2
            for idx, code in enumerate(d_cards):
                self._draw_card_code(surface, fonts, code, dx + idx * ov, table_rect.top + 96, cw, ch)

        viewer_id = state["viewer_id"]
        players = state["players"]
        me = next((p for p in players if p["player_id"] == viewer_id), players[0])
        others = [p for p in players if p["player_id"] != viewer_id]

        seats = TableView.blackjack_ai_seats(self.width, self.height, max(1, len(others)))
        for idx, opp in enumerate(others[:4]):
            (sx, sy), bubble_dir = seats[idx]
            is_turn = state.get("current_turn_id") == opp["player_id"]
            AvatarRenderer.draw_avatar(
                surface,
                fonts,
                (sx, sy),
                name=opp["name"],
                chips_text=f"{opp['chips']} chip",
                action_text=opp["last_action_text"],
                ring_color_key=opp.get("ring_color_key", "neutral"),
                fill_color=Colors.AVATAR_FILLS[idx % len(Colors.AVATAR_FILLS)],
                is_active_turn=is_turn,
                speech=opp.get("speech", ""),
                ticks_ms=ticks,
                bubble_direction=bubble_dir,
            )
            if opp["hands"]:
                mw, mh, st = 40, 56, 20
                h0 = opp["hands"][0]["cards"]
                bx = sx + 42 if sx <= table_rect.centerx else sx - 42 - (mw + st * max(0, len(h0) - 1))
                for c_idx, code in enumerate(h0):
                    self._draw_card_code(surface, fonts, code, bx + c_idx * st, sy - 18, mw, mh)

        # Local player hands at bottom
        hx, hy = table_rect.centerx, table_rect.bottom - 62
        info_rect = pygame.Rect(hx - 355, hy + 2, 195, 60)
        pygame.draw.rect(surface, Colors.BG_PANEL, info_rect, border_radius=10)
        pygame.draw.rect(surface, Colors.BORDER_SUBTLE, info_rect, width=1, border_radius=10)
        surface.blit(fonts.get(14, bold=True).render(f"{me['name']} • {me['chips']} chip", True, Colors.TEXT_GOLD), (info_rect.left + 10, info_rect.top + 8))
        surface.blit(fonts.get(13, bold=False).render(f"Tổng cược: {me['total_bet']} chip", True, Colors.TEXT_PRIMARY), (info_rect.left + 10, info_rect.top + 34))

        my_hands = me.get("hands", [])
        if my_hands:
            cw, ch, ov = 68, 96, 34
            spacing = 210 if len(my_hands) > 1 else 0
            base_cx = hx - (spacing // 2 if len(my_hands) == 2 else 0)
            for h_idx, hand in enumerate(my_hands):
                cx_h = base_cx + h_idx * spacing
                cards = hand["cards"]
                sx_h = cx_h - (cw + (len(cards) - 1) * ov) // 2
                for c_idx, code in enumerate(cards):
                    self._draw_card_code(surface, fonts, code, sx_h + c_idx * ov, hy - 26, cw, ch, highlight=bool(hand["is_active"]))
                soft_s = " (Mềm)" if hand["is_soft"] and hand["value"] <= 21 else ""
                res_s = f" • {hand['result_vi']}" if hand["result"] else ""
                lbl = f"{hand['value']} điểm{soft_s} | Cược {hand['bet']}{res_s}"
                ls = fonts.get(13, bold=True).render(lbl, True, Colors.TEXT_GOLD if hand["is_active"] else Colors.TEXT_PRIMARY)
                pill = pygame.Rect(0, 0, ls.get_width() + 18, 24)
                pill.centerx, pill.top = cx_h, hy + 74
                pygame.draw.rect(surface, Colors.BG_PANEL, pill, border_radius=8)
                pygame.draw.rect(surface, Colors.BORDER_SUBTLE, pill, width=1, border_radius=8)
                surface.blit(ls, ls.get_rect(center=pill.center))

        # Status banner
        msg = state.get("last_message_vi", "")
        if state["phase"] == "betting" and state.get("my_bet_submitted"):
            msg = f"Bạn đã chốt cược — đang chờ {state.get('pending_bet_count', 0)} người chơi khác..."
        ms = fonts.get(15, bold=True).render(msg, True, Colors.TEXT_GOLD)
        br = pygame.Rect(0, 0, max(380, ms.get_width() + 36), 34)
        br.centerx, br.bottom = self.width // 2, self.height - 164
        pygame.draw.rect(surface, (18, 28, 38), br, border_radius=9)
        pygame.draw.rect(surface, Colors.BORDER_SUBTLE, br, width=1, border_radius=9)
        surface.blit(ms, ms.get_rect(center=br.center))

        phase = state["phase"]
        can_bet = phase == "betting" and (not state.get("my_bet_submitted")) and me["chips"] > 0
        if can_bet:
            self.btn_center_cta.label = f"Chốt cược ({self.slider.value} chip)"
            self.btn_center_cta.draw(surface, fonts, mouse_pos)
        elif phase == "settlement":
            if state.get("is_host"):
                self.btn_center_cta.label = "Reset 1000 Chip & Chơi lại" if state.get("needs_reset") else "Ván tiếp theo"
                self.btn_center_cta.draw(surface, fonts, mouse_pos)
            else:
                w = fonts.get(14, bold=False).render("Đang chờ Chủ phòng bắt đầu ván tiếp theo...", True, Colors.TEXT_SECONDARY)
                surface.blit(w, w.get_rect(centerx=self.width // 2, top=self.height - 144))

        # Dock controls
        dock = pygame.Rect(0, self.height - 96, self.width, 96)
        pygame.draw.rect(surface, Colors.BG_PANEL, dock)
        pygame.draw.line(surface, Colors.BORDER_SUBTLE, (0, dock.top), (self.width, dock.top), 1)

        legal = set(state.get("legal_actions", []))
        is_my_play = phase == "player_turn" and state.get("current_turn_id") == viewer_id

        self.btn_act1.label = "Rút (Hit)"
        self.btn_act1.bg, self.btn_act1.hover_bg = Colors.BTN_PRIMARY, Colors.BTN_PRIMARY_HOVER
        self.btn_act1.enabled = is_my_play and "hit" in legal

        self.btn_act2.label = "Dừng (Stand)"
        self.btn_act2.bg, self.btn_act2.hover_bg = Colors.BTN_ACCENT, Colors.BTN_ACCENT_HOVER
        self.btn_act2.enabled = is_my_play and "stand" in legal

        self.btn_act3.label = "Gấp đôi (2x)"
        self.btn_act3.bg, self.btn_act3.hover_bg = Colors.BTN_WARN, Colors.BTN_WARN_HOVER
        self.btn_act3.enabled = is_my_play and "double" in legal

        self.btn_act4.label = "Tách bài"
        self.btn_act4.bg, self.btn_act4.hover_bg = Colors.BTN_NEUTRAL, Colors.BTN_NEUTRAL_HOVER
        self.btn_act4.enabled = is_my_play and "split" in legal

        self.slider.enabled = can_bet
        self.btn_q_min.enabled = can_bet
        self.btn_q_half.label = "1/2 Chip"
        self.btn_q_half.enabled = can_bet
        self.btn_q_allin.enabled = can_bet

        for b in (self.btn_act1, self.btn_act2, self.btn_act3, self.btn_act4, self.btn_q_min, self.btn_q_half, self.btn_q_allin):
            b.draw(surface, fonts, mouse_pos)
        self.slider.draw(surface, fonts)

        if show_debug and state.get("debug_metrics"):
            DebugOverlay.draw(surface, fonts, state["debug_metrics"], (self.width - 14, 66))
