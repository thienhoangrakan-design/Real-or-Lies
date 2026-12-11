"""Interactive Texas Hold'em Poker screen connected to PokerEngine & Real or Lies."""

from __future__ import annotations

import time
from typing import Optional

import pygame

from core.ai_agents import AI_ROSTER, AIReaction, PokerAI
from core.chips import ChipStack, DEFAULT_STARTING_CHIPS, MIN_BET
from core.poker_engine import HandEvaluator, PokerAction, PokerEngine, PokerPlayer, PokerStreet
from core.profiler import PlayerProfiler, Verdict
from ui.table_view import TableView
from ui.theme import Colors, FontManager
from ui.widgets import AvatarRenderer, BetSlider, Button, CardRenderer, DebugOverlay


class PokerScreen:
    """Minimalist 2D Texas Hold'em Poker game screen."""

    AI_STEP_DELAY_SEC = 0.65

    def __init__(
        self,
        width: int,
        height: int,
        num_bots: int,
        profiler: PlayerProfiler,
    ) -> None:
        self.width = width
        self.height = height
        self.num_bots = max(1, min(4, num_bots))
        self.profiler = profiler
        self.poker_ai = PokerAI()

        self.players: list[PokerPlayer] = self._create_players()
        self.engine = PokerEngine(self.players, small_blind=MIN_BET, big_blind=MIN_BET * 2)
        self.ai_reactions: dict[str, AIReaction] = {}
        self._human_turn_start: float = 0.0
        self._human_turn_active: bool = False
        self._human_was_aggressor: bool = False
        self._ai_next_step_time: float = 0.0
        self._showdown_recorded: bool = False

        self._build_controls()
        self._start_new_hand()

    def _create_players(self) -> list[PokerPlayer]:
        players = [
            PokerPlayer(
                player_id="human",
                name="Bạn",
                is_human=True,
                chips=ChipStack(DEFAULT_STARTING_CHIPS),
            )
        ]
        for idx in range(self.num_bots):
            bot_name, personality = AI_ROSTER[idx]
            players.append(
                PokerPlayer(
                    player_id=f"ai_{idx + 1}",
                    name=bot_name,
                    is_human=False,
                    chips=ChipStack(DEFAULT_STARTING_CHIPS),
                    personality=personality.value,
                )
            )
        return players

    @property
    def human(self) -> PokerPlayer:
        return self.players[0]

    def _build_controls(self) -> None:
        # Top navigation bar buttons
        self.btn_menu = Button(
            pygame.Rect(18, 12, 112, 34),
            "← Về Menu",
            font_size=14,
            radius=8,
        )
        self.btn_reset_chips = Button(
            pygame.Rect(140, 12, 148, 34),
            "Reset 1000 Chip",
            bg=Colors.BTN_WARN,
            hover_bg=Colors.BTN_WARN_HOVER,
            font_size=13,
            radius=8,
        )

        # Bottom control bar
        dock_y = self.height - 96
        self.btn_fold = Button(
            pygame.Rect(42, dock_y + 24, 124, 46),
            "Bỏ bài",
            bg=Colors.BTN_DANGER,
            hover_bg=Colors.BTN_DANGER_HOVER,
            font_size=16,
        )
        self.btn_check_call = Button(
            pygame.Rect(178, dock_y + 24, 152, 46),
            "Xem bài",
            bg=Colors.BTN_ACCENT,
            hover_bg=Colors.BTN_ACCENT_HOVER,
            font_size=16,
        )
        self.btn_bet_raise = Button(
            pygame.Rect(342, dock_y + 24, 158, 46),
            "Tố 20",
            bg=Colors.BTN_PRIMARY,
            hover_bg=Colors.BTN_PRIMARY_HOVER,
            font_size=16,
        )
        self.btn_all_in = Button(
            pygame.Rect(512, dock_y + 24, 112, 46),
            "All-in",
            bg=Colors.BTN_WARN,
            hover_bg=Colors.BTN_WARN_HOVER,
            font_size=16,
        )

        # Slider & quick-bet buttons on right half of bottom bar
        slider_x = 656
        self.slider = BetSlider(pygame.Rect(slider_x, dock_y + 38, 310, 26), min_val=MIN_BET, max_val=1000, step=5)
        self.btn_q_min = Button(pygame.Rect(slider_x + 328, dock_y + 24, 78, 38), "Min 5", font_size=13, radius=8)
        self.btn_q_half = Button(pygame.Rect(slider_x + 414, dock_y + 24, 86, 38), "1/2 Pot", font_size=13, radius=8)
        self.btn_q_allin = Button(pygame.Rect(slider_x + 508, dock_y + 24, 78, 38), "All-in", font_size=13, radius=8)

        # End-of-hand overlay button
        self.btn_next_hand = Button(
            pygame.Rect(self.width // 2 - 115, self.height - 154, 230, 44),
            "Ván tiếp theo",
            bg=Colors.BTN_PRIMARY,
            hover_bg=Colors.BTN_PRIMARY_HOVER,
            font_size=17,
            radius=10,
        )

    def _start_new_hand(self) -> None:
        self.profiler.start_new_hand()
        self._human_was_aggressor = False
        self._human_turn_active = False
        self._showdown_recorded = False
        for p in self.players[1:]:
            prev = self.ai_reactions.get(p.player_id)
            ring = prev.ring_color_key if prev else Verdict.NEUTRAL.value
            self.ai_reactions[p.player_id] = AIReaction(
                verdict=Verdict(ring),
                ring_color_key=ring,
                speech="",
            )

        started = self.engine.start_hand()
        if started:
            self._sync_turn_state()

    def _reset_all_chips(self) -> None:
        for p in self.players:
            p.chips.reset(DEFAULT_STARTING_CHIPS)
        self._start_new_hand()

    def _sync_turn_state(self) -> None:
        cur = self.engine.current_player
        if cur is None or self.engine.street in (PokerStreet.SHOWDOWN, PokerStreet.IDLE):
            self._human_turn_active = False
            self._record_showdown_if_needed()
            return

        if cur.is_human:
            if not self._human_turn_active:
                self._human_turn_active = True
                self._human_turn_start = time.perf_counter()
                legal = self.engine.get_legal_actions(self.human.player_id)
                min_to = int(legal["min_raise_to"])
                max_to = int(legal["max_bet_to"])
                self.slider.configure(max(MIN_BET, min_to), max(MIN_BET, max_to), initial=max(MIN_BET, min_to))
                self.slider.reset_tracking()
        else:
            self._human_turn_active = False
            self._ai_next_step_time = time.perf_counter() + self.AI_STEP_DELAY_SEC

    def _record_showdown_if_needed(self) -> None:
        if self._showdown_recorded:
            return
        summary = self.engine.last_summary
        if summary is not None and summary.human_went_to_showdown:
            self.profiler.record_showdown(
                game_mode="poker",
                hand_strength=summary.human_hand_strength,
            )
            self._showdown_recorded = True

    def _execute_human_action(self, action: PokerAction, target_bet_to: int = 0) -> None:
        if not self._human_turn_active:
            return
        decision_time = max(0.2, time.perf_counter() - self._human_turn_start)
        slider_changes = self.slider.change_count
        pot_before = self.engine.total_pot
        street_name = self.engine.street.value

        result = self.engine.apply_action(self.human.player_id, action, target_bet_to=target_bet_to)
        added = int(result["added_chips"])
        self._human_turn_active = False

        if action in (PokerAction.BET, PokerAction.RAISE, PokerAction.ALL_IN):
            self._human_was_aggressor = True

        assessment = self.profiler.observe_action(
            game_mode="poker",
            street=street_name,
            action_type=action.value,
            bet_amount=added,
            pot_size=pot_before,
            stack_size=self.human.chips.balance,
            decision_time_sec=decision_time,
            slider_changes=slider_changes,
        )

        # Broadcast Real or Lies psychological reaction to active AI seats
        for p in self.players[1:]:
            if p.in_hand:
                self.ai_reactions[p.player_id] = self.poker_ai.react_to_human(p.personality, assessment)

        self._sync_turn_state()

    def update(self) -> None:
        cur = self.engine.current_player
        if (
            cur is not None
            and not cur.is_human
            and self.engine.street not in (PokerStreet.SHOWDOWN, PokerStreet.IDLE)
            and time.perf_counter() >= self._ai_next_step_time
        ):
            action, target_to, reaction = self.poker_ai.decide_action(
                self.engine,
                cur,
                self.profiler.last_assessment,
                human_is_aggressor=self._human_was_aggressor,
            )
            self.ai_reactions[cur.player_id] = reaction
            self.engine.apply_action(cur.player_id, action, target_bet_to=target_to)
            self._sync_turn_state()

    def handle_event(self, event: pygame.event.Event) -> Optional[dict[str, object]]:
        if self.btn_menu.handle_event(event):
            return {"action": "menu"}
        if self.btn_reset_chips.handle_event(event):
            self._reset_all_chips()
            return None

        # Hand finished or game stopped -> next hand / reset chips
        if self.engine.street in (PokerStreet.SHOWDOWN, PokerStreet.IDLE):
            if self.btn_next_hand.handle_event(event):
                if self.human.chips.is_busted or len(self.engine.active_chip_indices()) < 2:
                    self._reset_all_chips()
                else:
                    self._start_new_hand()
            return None

        if not self._human_turn_active:
            return None

        legal = self.engine.get_legal_actions(self.human.player_id)
        allowed: list[PokerAction] = legal["actions"]  # type: ignore[assignment]
        min_to = int(legal["min_raise_to"])
        max_to = int(legal["max_bet_to"])
        can_raise = (PokerAction.BET in allowed) or (PokerAction.RAISE in allowed)

        self.slider.enabled = can_raise
        self.slider.handle_event(event)

        # Quick-bet buttons
        if can_raise:
            if self.btn_q_min.handle_event(event):
                self.slider.set_value(min_to, count_as_change=True)
                return None
            if self.btn_q_half.handle_event(event):
                half_pot = max(min_to, int(round((self.engine.current_bet + max(MIN_BET, self.engine.total_pot // 2)) / 5.0) * 5))
                self.slider.set_value(min(max_to, half_pot), count_as_change=True)
                return None
            if self.btn_q_allin.handle_event(event):
                self.slider.set_value(max_to, count_as_change=True)
                return None

        # Core action buttons
        if PokerAction.FOLD in allowed and self.btn_fold.handle_event(event):
            self._execute_human_action(PokerAction.FOLD)
        elif PokerAction.CHECK in allowed and self.btn_check_call.handle_event(event):
            self._execute_human_action(PokerAction.CHECK)
        elif PokerAction.CALL in allowed and self.btn_check_call.handle_event(event):
            self._execute_human_action(PokerAction.CALL)
        elif can_raise and self.btn_bet_raise.handle_event(event):
            act = PokerAction.BET if PokerAction.BET in allowed else PokerAction.RAISE
            self._execute_human_action(act, target_bet_to=self.slider.value)
        elif PokerAction.ALL_IN in allowed and self.btn_all_in.handle_event(event):
            self._execute_human_action(PokerAction.ALL_IN, target_bet_to=max_to)

        return None

    def draw(
        self,
        surface: pygame.Surface,
        fonts: FontManager,
        mouse_pos: tuple[int, int],
        show_debug: bool,
    ) -> None:
        surface.fill(Colors.BG_DARK)
        ticks = pygame.time.get_ticks()

        # Top bar
        pygame.draw.rect(surface, Colors.BG_PANEL, pygame.Rect(0, 0, self.width, 56))
        pygame.draw.line(surface, Colors.BORDER_SUBTLE, (0, 56), (self.width, 56), 1)
        self.btn_menu.draw(surface, fonts, mouse_pos)
        self.btn_reset_chips.draw(surface, fonts, mouse_pos)

        header = fonts.get(18, bold=True).render(
            f"TEXAS HOLD'EM POKER  •  Ván #{self.engine.hand_number}  •  {self.engine.street.label_vi}",
            True,
            Colors.TEXT_PRIMARY,
        )
        surface.blit(header, header.get_rect(centerx=self.width // 2, centery=28))

        tab_hint = fonts.get(12, bold=False).render("[Tab] Bật/Tắt Debug AI", True, Colors.TEXT_MUTED)
        surface.blit(tab_hint, (self.width - tab_hint.get_width() - 18, 20))

        # Oval casino felt table
        table_rect = TableView.draw_table(surface, self.width, self.height)

        # Center Pot badge
        TableView.draw_pot_badge(
            surface,
            fonts,
            (table_rect.centerx, table_rect.centery - 74),
            self.engine.total_pot,
            subtitle=f"Blind: {self.engine.small_blind}/{self.engine.big_blind}  •  Cược hiện tại: {self.engine.current_bet}",
        )

        # Community cards (5 slots)
        card_w, card_h, gap = 70, 98, 12
        total_w = 5 * card_w + 4 * gap
        start_x = table_rect.centerx - total_w // 2
        cards_y = table_rect.centery - 24
        for idx in range(5):
            cx = start_x + idx * (card_w + gap)
            if idx < len(self.engine.community_cards):
                CardRenderer.draw_card(surface, fonts, self.engine.community_cards[idx], cx, cards_y, card_w, card_h, face_up=True)
            else:
                slot = pygame.Rect(cx, cards_y, card_w, card_h)
                pygame.draw.rect(surface, (16, 76, 48), slot, width=2, border_radius=8)

        # Draw AI circular avatars & hole cards
        ai_players = self.players[1:]
        seats = TableView.poker_ai_seats(self.width, self.height, len(ai_players))
        reveal_ai_cards = self.engine.street is PokerStreet.SHOWDOWN and (
            self.engine.last_summary is not None and not self.engine.last_summary.won_by_fold
        )

        for idx, ai in enumerate(ai_players):
            (sx, sy), bubble_dir = seats[idx]
            reaction = self.ai_reactions.get(ai.player_id)
            ring_key = reaction.ring_color_key if reaction else "neutral"
            speech = reaction.speech if reaction else ""
            is_turn = self.engine.current_player is not None and self.engine.current_player.player_id == ai.player_id
            is_dealer = self.engine.dealer_index == (idx + 1)

            AvatarRenderer.draw_avatar(
                surface,
                fonts,
                (sx, sy),
                name=ai.name,
                chips_text=f"{ai.chips.balance} chip",
                action_text=ai.last_action_text,
                ring_color_key=ring_key,
                fill_color=Colors.AVATAR_FILLS[idx % len(Colors.AVATAR_FILLS)],
                is_active_turn=is_turn,
                is_folded=ai.folded or ai.chips.is_busted and not ai.hole_cards,
                is_dealer_button=is_dealer,
                speech=speech,
                ticks_ms=ticks,
                bubble_direction=bubble_dir,
            )

            # Small hole cards right beside AI avatar
            if ai.hole_cards and not ai.folded:
                mini_w, mini_h = 44, 62
                card_base_x = sx + 42 if sx <= table_rect.centerx else sx - 42 - (mini_w * 2 + 4)
                card_base_y = sy - 22
                for c_idx, card in enumerate(ai.hole_cards):
                    CardRenderer.draw_card(
                        surface,
                        fonts,
                        card,
                        card_base_x + c_idx * (mini_w + 4),
                        card_base_y,
                        mini_w,
                        mini_h,
                        face_up=reveal_ai_cards,
                    )

        # Human cards & info near bottom of table
        hx = table_rect.centerx
        hy = table_rect.bottom - 52
        if self.human.hole_cards:
            hw, hh = 74, 104
            for c_idx, card in enumerate(self.human.hole_cards):
                CardRenderer.draw_card(
                    surface,
                    fonts,
                    card,
                    hx - hw - 6 + c_idx * (hw + 12),
                    hy - 22,
                    hw,
                    hh,
                    face_up=True,
                    highlight=self._human_turn_active,
                )

        # Human status badge on left of human cards
        human_hand_label = ""
        if len(self.human.hole_cards) == 2 and len(self.engine.community_cards) >= 3 and not self.human.folded:
            hr = HandEvaluator.evaluate(self.human.hole_cards + self.engine.community_cards)
            human_hand_label = hr.label_vi

        info_box = pygame.Rect(hx - 275, hy + 8, 185, 62)
        pygame.draw.rect(surface, Colors.BG_PANEL, info_box, border_radius=10)
        pygame.draw.rect(
            surface,
            Colors.TEXT_GOLD if self._human_turn_active else Colors.BORDER_SUBTLE,
            info_box,
            width=2 if self._human_turn_active else 1,
            border_radius=10,
        )
        dealer_tag = " [D]" if self.engine.dealer_index == 0 else ""
        n_s = fonts.get(15, bold=True).render(f"Bạn{dealer_tag}  •  {self.human.chips.balance} chip", True, Colors.TEXT_GOLD)
        surface.blit(n_s, (info_box.left + 12, info_box.top + 8))
        sub_label = human_hand_label or self.human.last_action_text or "Sẵn sàng"
        s_s = fonts.get(13, bold=False).render(sub_label, True, Colors.TEXT_PRIMARY)
        surface.blit(s_s, (info_box.left + 12, info_box.top + 34))

        # Showdown / result banner
        if self.engine.street in (PokerStreet.SHOWDOWN, PokerStreet.IDLE):
            msg = self.engine.last_summary.message_vi if self.engine.last_summary else "Hết chip — nhấn Reset để chơi lại."
            banner_font = fonts.get(16, bold=True)
            msg_surf = banner_font.render(msg, True, Colors.TEXT_GOLD)
            brect = pygame.Rect(0, 0, max(360, msg_surf.get_width() + 40), 38)
            brect.centerx = self.width // 2
            brect.bottom = self.height - 166
            pygame.draw.rect(surface, (18, 28, 38), brect, border_radius=10)
            pygame.draw.rect(surface, Colors.TEXT_GOLD, brect, width=2, border_radius=10)
            surface.blit(msg_surf, msg_surf.get_rect(center=brect.center))

            needs_reset = self.human.chips.is_busted or len(self.engine.active_chip_indices()) < 2
            self.btn_next_hand.label = "Reset 1000 Chip & Chơi lại" if needs_reset else "Chia ván tiếp theo"
            self.btn_next_hand.bg = Colors.BTN_WARN if needs_reset else Colors.BTN_PRIMARY
            self.btn_next_hand.hover_bg = Colors.BTN_WARN_HOVER if needs_reset else Colors.BTN_PRIMARY_HOVER
            self.btn_next_hand.draw(surface, fonts, mouse_pos)

        # Bottom control dock
        dock_rect = pygame.Rect(0, self.height - 96, self.width, 96)
        pygame.draw.rect(surface, Colors.BG_PANEL, dock_rect)
        pygame.draw.line(surface, Colors.BORDER_SUBTLE, (0, dock_rect.top), (self.width, dock_rect.top), 1)

        self._update_action_buttons()
        self.btn_fold.draw(surface, fonts, mouse_pos)
        self.btn_check_call.draw(surface, fonts, mouse_pos)
        self.btn_bet_raise.draw(surface, fonts, mouse_pos)
        self.btn_all_in.draw(surface, fonts, mouse_pos)

        self.slider.draw(surface, fonts)
        self.btn_q_min.draw(surface, fonts, mouse_pos)
        self.btn_q_half.draw(surface, fonts, mouse_pos)
        self.btn_q_allin.draw(surface, fonts, mouse_pos)

        if show_debug:
            DebugOverlay.draw(surface, fonts, self.profiler.get_debug_metrics(), (self.width - 14, 66))

    def _update_action_buttons(self) -> None:
        if not self._human_turn_active:
            for btn in (
                self.btn_fold,
                self.btn_check_call,
                self.btn_bet_raise,
                self.btn_all_in,
                self.btn_q_min,
                self.btn_q_half,
                self.btn_q_allin,
            ):
                btn.enabled = False
            self.slider.enabled = False
            return

        legal = self.engine.get_legal_actions(self.human.player_id)
        allowed: list[PokerAction] = legal["actions"]  # type: ignore[assignment]
        to_call = int(legal["to_call"])

        self.btn_fold.enabled = PokerAction.FOLD in allowed

        if PokerAction.CHECK in allowed:
            self.btn_check_call.enabled = True
            self.btn_check_call.label = "Xem bài (Check)"
        elif PokerAction.CALL in allowed:
            self.btn_check_call.enabled = True
            self.btn_check_call.label = f"Theo {to_call} (Call)"
        else:
            self.btn_check_call.enabled = False
            self.btn_check_call.label = "Xem / Theo"

        can_raise = (PokerAction.BET in allowed) or (PokerAction.RAISE in allowed)
        self.btn_bet_raise.enabled = can_raise
        verb = "Cược" if PokerAction.BET in allowed else "Tố"
        self.btn_bet_raise.label = f"{verb} {self.slider.value}"

        self.btn_all_in.enabled = PokerAction.ALL_IN in allowed
        self.slider.enabled = can_raise
        self.btn_q_min.enabled = can_raise
        self.btn_q_half.enabled = can_raise
        self.btn_q_allin.enabled = can_raise
