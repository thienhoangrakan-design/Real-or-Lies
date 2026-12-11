"""Interactive International Casino Blackjack screen with Real or Lies psychology."""

from __future__ import annotations

import time
from typing import Optional

import pygame

from core.ai_agents import AI_ROSTER, AIReaction, BlackjackAI
from core.blackjack_engine import BJAction, BJParticipant, BJPhase, BlackjackEngine
from core.chips import ChipStack, DEFAULT_STARTING_CHIPS, MIN_BET
from core.profiler import PlayerProfiler, Verdict
from ui.table_view import TableView
from ui.theme import Colors, FontManager
from ui.widgets import AvatarRenderer, BetSlider, Button, CardRenderer, DebugOverlay


class BlackjackScreen:
    """Minimalist 2D Casino Blackjack game screen (3:2, Dealer 17, Double, Split)."""

    STEP_DELAY_SEC = 0.60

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
        self.bj_ai = BlackjackAI()

        self.participants: list[BJParticipant] = self._create_participants()
        self.engine = BlackjackEngine(self.participants, num_decks=6, min_bet=MIN_BET)

        self.dealer_reaction = AIReaction(Verdict.NEUTRAL, Verdict.NEUTRAL.value, "")
        self.ai_reactions: dict[str, AIReaction] = {
            p.player_id: AIReaction(Verdict.NEUTRAL, Verdict.NEUTRAL.value, "")
            for p in self.participants[1:]
        }

        self._turn_start: float = time.perf_counter()
        self._next_auto_step: float = 0.0
        self._round_recorded: bool = False

        self._build_controls()
        self._enter_betting_phase()

    def _create_participants(self) -> list[BJParticipant]:
        seats = [
            BJParticipant(
                player_id="human",
                name="Bạn",
                is_human=True,
                chips=ChipStack(DEFAULT_STARTING_CHIPS),
            )
        ]
        for idx in range(self.num_bots):
            bot_name, personality = AI_ROSTER[idx]
            seats.append(
                BJParticipant(
                    player_id=f"ai_{idx + 1}",
                    name=bot_name,
                    is_human=False,
                    chips=ChipStack(DEFAULT_STARTING_CHIPS),
                    personality=personality.value,
                )
            )
        return seats

    @property
    def human(self) -> BJParticipant:
        return self.participants[0]

    def _build_controls(self) -> None:
        # Top navigation bar
        self.btn_menu = Button(pygame.Rect(18, 12, 112, 34), "← Về Menu", font_size=14, radius=8)
        self.btn_reset_chips = Button(
            pygame.Rect(140, 12, 148, 34),
            "Reset 1000 Chip",
            bg=Colors.BTN_WARN,
            hover_bg=Colors.BTN_WARN_HOVER,
            font_size=13,
            radius=8,
        )

        # Bottom action buttons (Play phase)
        dock_y = self.height - 96
        self.btn_hit = Button(
            pygame.Rect(42, dock_y + 24, 134, 46),
            "Rút (Hit)",
            bg=Colors.BTN_PRIMARY,
            hover_bg=Colors.BTN_PRIMARY_HOVER,
            font_size=16,
        )
        self.btn_stand = Button(
            pygame.Rect(188, dock_y + 24, 142, 46),
            "Dừng (Stand)",
            bg=Colors.BTN_ACCENT,
            hover_bg=Colors.BTN_ACCENT_HOVER,
            font_size=16,
        )
        self.btn_double = Button(
            pygame.Rect(342, dock_y + 24, 152, 46),
            "Gấp đôi (2x)",
            bg=Colors.BTN_WARN,
            hover_bg=Colors.BTN_WARN_HOVER,
            font_size=16,
        )
        self.btn_split = Button(
            pygame.Rect(506, dock_y + 24, 132, 46),
            "Tách bài",
            bg=Colors.BTN_NEUTRAL,
            hover_bg=Colors.BTN_NEUTRAL_HOVER,
            font_size=16,
        )

        # Betting phase slider & Deal button
        slider_x = 670
        self.slider = BetSlider(pygame.Rect(slider_x, dock_y + 38, 280, 26), min_val=MIN_BET, max_val=1000, step=5)
        self.btn_q_min = Button(pygame.Rect(slider_x + 294, dock_y + 24, 68, 38), "Min 5", font_size=13, radius=8)
        self.btn_q_25 = Button(pygame.Rect(slider_x + 368, dock_y + 24, 58, 38), "25", font_size=13, radius=8)
        self.btn_q_half = Button(pygame.Rect(slider_x + 432, dock_y + 24, 76, 38), "1/2 Chip", font_size=12, radius=8)
        self.btn_q_allin = Button(pygame.Rect(slider_x + 514, dock_y + 24, 72, 38), "All-in", font_size=13, radius=8)

        # Center contextual CTA (Deal / Next Round / Reset)
        self.btn_center_cta = Button(
            pygame.Rect(self.width // 2 - 125, self.height - 154, 250, 44),
            "Chia bài (Deal)",
            bg=Colors.BTN_PRIMARY,
            hover_bg=Colors.BTN_PRIMARY_HOVER,
            font_size=17,
            radius=10,
        )

    def _enter_betting_phase(self) -> None:
        self.profiler.start_new_hand()
        self.engine.prepare_new_round()
        self._round_recorded = False
        self._turn_start = time.perf_counter()

        max_bet = max(MIN_BET, self.human.chips.balance)
        default_bet = min(max_bet, max(MIN_BET, min(20, max_bet)))
        self.slider.configure(MIN_BET if self.human.chips.balance >= MIN_BET else max(1, self.human.chips.balance), max_bet, initial=default_bet)
        self.slider.reset_tracking()

        # Keep ring color from prior impression, clear stale speech bubbles
        self.dealer_reaction = AIReaction(self.dealer_reaction.verdict, self.dealer_reaction.ring_color_key, "")
        for p in self.participants[1:]:
            prev = self.ai_reactions[p.player_id]
            self.ai_reactions[p.player_id] = AIReaction(prev.verdict, prev.ring_color_key, "")

    def _reset_all_chips(self) -> None:
        for p in self.participants:
            p.chips.reset(DEFAULT_STARTING_CHIPS)
        self._enter_betting_phase()

    def _broadcast_reactions(self, assessment) -> None:
        self.dealer_reaction = self.bj_ai.react_to_human(assessment, is_dealer=True)
        for p in self.participants[1:]:
            if not p.chips.is_busted:
                self.ai_reactions[p.player_id] = self.bj_ai.react_to_human(
                    assessment,
                    is_dealer=False,
                    personality_name=p.personality,
                )

    def _deal_round(self) -> None:
        if self.human.chips.is_busted:
            self._reset_all_chips()
            return

        wager = min(self.human.chips.balance, max(MIN_BET if self.human.chips.balance >= MIN_BET else self.human.chips.balance, self.slider.value))
        decision_time = max(0.2, time.perf_counter() - self._turn_start)
        slider_changes = self.slider.change_count

        assessment = self.profiler.observe_action(
            game_mode="blackjack",
            street="betting",
            action_type="wager",
            bet_amount=wager,
            pot_size=wager * 2,
            stack_size=self.human.chips.balance - wager,
            decision_time_sec=decision_time,
            slider_changes=slider_changes,
        )
        self._broadcast_reactions(assessment)

        bets: dict[str, int] = {"human": wager}
        for ai in self.participants[1:]:
            if ai.chips.is_busted:
                # Top-up busted AI silently only on reset; otherwise they sit out
                continue
            bets[ai.player_id] = self.bj_ai.choose_bet(ai)

        self.engine.start_round(bets)
        self._turn_start = time.perf_counter()
        self._next_auto_step = time.perf_counter() + self.STEP_DELAY_SEC
        if self.engine.phase is BJPhase.SETTLEMENT:
            self._record_round_if_needed()

    def _execute_human_action(self, action: BJAction) -> None:
        decision_time = max(0.2, time.perf_counter() - self._turn_start)
        res = self.engine.apply_action(self.human.player_id, action)
        extra_bet = int(res["extra_bet"])

        assessment = self.profiler.observe_action(
            game_mode="blackjack",
            street="play",
            action_type=action.value,
            bet_amount=extra_bet,
            pot_size=self.human.total_bet * 2,
            stack_size=self.human.chips.balance,
            decision_time_sec=decision_time,
            slider_changes=0,
        )
        self._broadcast_reactions(assessment)
        self._turn_start = time.perf_counter()
        self._next_auto_step = time.perf_counter() + self.STEP_DELAY_SEC
        if self.engine.phase is BJPhase.SETTLEMENT:
            self._record_round_if_needed()

    def _record_round_if_needed(self) -> None:
        if self._round_recorded or self.engine.phase is not BJPhase.SETTLEMENT:
            return
        self.profiler.record_showdown(
            game_mode="blackjack",
            hand_strength=self.engine.human_hand_strength_estimate(),
        )
        self._round_recorded = True

    def update(self) -> None:
        now = time.perf_counter()
        if now < self._next_auto_step:
            return

        if self.engine.phase is BJPhase.AI_TURNS:
            actor = self.engine.current_ai_actor()
            if actor is not None:
                act = self.bj_ai.decide_action(self.engine, actor)
                self.engine.apply_action(actor.player_id, act)
                self._next_auto_step = now + self.STEP_DELAY_SEC
                if self.engine.phase is BJPhase.SETTLEMENT:
                    self._record_round_if_needed()

        elif self.engine.phase is BJPhase.DEALER_TURN:
            done = self.engine.step_dealer_draw()
            self._next_auto_step = now + self.STEP_DELAY_SEC
            if done:
                self._record_round_if_needed()

    def handle_event(self, event: pygame.event.Event) -> Optional[dict[str, object]]:
        if self.btn_menu.handle_event(event):
            return {"action": "menu"}
        if self.btn_reset_chips.handle_event(event):
            self._reset_all_chips()
            return None

        if self.engine.phase is BJPhase.BETTING:
            self.slider.enabled = not self.human.chips.is_busted
            self.slider.handle_event(event)
            if not self.human.chips.is_busted:
                if self.btn_q_min.handle_event(event):
                    self.slider.set_value(self.slider.min_val, count_as_change=True)
                    return None
                if self.btn_q_25.handle_event(event):
                    self.slider.set_value(min(self.slider.max_val, 25), count_as_change=True)
                    return None
                if self.btn_q_half.handle_event(event):
                    half = max(MIN_BET, int(round((self.human.chips.balance // 2) / 5.0) * 5))
                    self.slider.set_value(min(self.slider.max_val, half), count_as_change=True)
                    return None
                if self.btn_q_allin.handle_event(event):
                    self.slider.set_value(self.slider.max_val, count_as_change=True)
                    return None

            if self.btn_center_cta.handle_event(event):
                self._deal_round()
            return None

        if self.engine.phase is BJPhase.PLAYER_TURN:
            legal = self.engine.get_legal_actions(self.human.player_id)
            if BJAction.HIT in legal and self.btn_hit.handle_event(event):
                self._execute_human_action(BJAction.HIT)
            elif BJAction.STAND in legal and self.btn_stand.handle_event(event):
                self._execute_human_action(BJAction.STAND)
            elif BJAction.DOUBLE in legal and self.btn_double.handle_event(event):
                self._execute_human_action(BJAction.DOUBLE)
            elif BJAction.SPLIT in legal and self.btn_split.handle_event(event):
                self._execute_human_action(BJAction.SPLIT)
            return None

        if self.engine.phase is BJPhase.SETTLEMENT:
            if self.btn_center_cta.handle_event(event):
                if self.human.chips.is_busted:
                    self._reset_all_chips()
                else:
                    self._enter_betting_phase()
            return None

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
            f"BLACKJACK QUỐC TẾ (3:2)  •  Ván #{self.engine.round_number}  •  {self.engine.phase.label_vi}",
            True,
            Colors.TEXT_PRIMARY,
        )
        surface.blit(header, header.get_rect(centerx=self.width // 2, centery=28))

        tab_hint = fonts.get(12, bold=False).render("[Tab] Bật/Tắt Debug AI", True, Colors.TEXT_MUTED)
        surface.blit(tab_hint, (self.width - tab_hint.get_width() - 18, 20))

        # Oval green casino table
        table_rect = TableView.draw_table(surface, self.width, self.height)

        # Dealer circular avatar at top center
        dealer_pos = (table_rect.centerx, table_rect.top - 16)
        dealer_score_txt = (
            f"Điểm: {self.engine.dealer_value}" + ("" if self.engine.dealer_hole_revealed else " + ?")
            if self.engine.dealer_cards
            else "Dừng từ 17+"
        )
        AvatarRenderer.draw_avatar(
            surface,
            fonts,
            dealer_pos,
            name="Nhà cái (Dealer)",
            chips_text="Luật Casino S17",
            action_text=dealer_score_txt,
            ring_color_key=self.dealer_reaction.ring_color_key,
            fill_color=Colors.DEALER_FILL,
            is_active_turn=self.engine.phase is BJPhase.DEALER_TURN,
            speech=self.dealer_reaction.speech,
            ticks_ms=ticks,
            bubble_direction="right",
        )

        # Dealer cards below dealer avatar
        if self.engine.dealer_cards:
            cw, ch, overlap = 68, 96, 46
            total_w = cw + (len(self.engine.dealer_cards) - 1) * overlap
            dx = table_rect.centerx - total_w // 2
            dy = table_rect.top + 96
            for idx, card in enumerate(self.engine.dealer_cards):
                face_up = idx == 0 or self.engine.dealer_hole_revealed
                CardRenderer.draw_card(surface, fonts, card, dx + idx * overlap, dy, cw, ch, face_up=face_up)

        # Table rule subtitle in center felt
        rule_surf = fonts.get(13, bold=False).render(
            "BLACKJACK TRẢ 3:2  •  NHÀ CÁI RÚT DƯỚI 17, DỪNG TỪ 17+",
            True,
            Colors.TABLE_LINE,
        )
        surface.blit(rule_surf, rule_surf.get_rect(centerx=table_rect.centerx, centery=table_rect.centery + 20))

        # AI tablemates around oval
        ais = self.participants[1:]
        seats = TableView.blackjack_ai_seats(self.width, self.height, len(ais))
        active_ai = self.engine.current_ai_actor()

        for idx, ai in enumerate(ais):
            (sx, sy), bubble_dir = seats[idx]
            reaction = self.ai_reactions[ai.player_id]
            is_turn = active_ai is not None and active_ai.player_id == ai.player_id
            AvatarRenderer.draw_avatar(
                surface,
                fonts,
                (sx, sy),
                name=ai.name,
                chips_text=f"{ai.chips.balance} chip",
                action_text=ai.last_action_text,
                ring_color_key=reaction.ring_color_key,
                fill_color=Colors.AVATAR_FILLS[idx % len(Colors.AVATAR_FILLS)],
                is_active_turn=is_turn,
                is_folded=ai.chips.is_busted and not ai.hands,
                speech=reaction.speech,
                ticks_ms=ticks,
                bubble_direction=bubble_dir,
            )

            # Render compact cards for AI participant
            if ai.hands:
                mini_w, mini_h, step = 40, 56, 20
                hand_to_show = ai.hands[0]
                cx_start = sx + 42 if sx <= table_rect.centerx else sx - 42 - (mini_w + step * max(0, len(hand_to_show.cards) - 1))
                cy_start = sy - 18
                for c_idx, card in enumerate(hand_to_show.cards):
                    CardRenderer.draw_card(surface, fonts, card, cx_start + c_idx * step, cy_start, mini_w, mini_h, face_up=True)

        # Human hands at bottom center of table
        self._draw_human_hands(surface, fonts, table_rect)

        # Status message banner
        msg_surf = fonts.get(15, bold=True).render(self.engine.last_message_vi, True, Colors.TEXT_GOLD)
        brect = pygame.Rect(0, 0, max(380, msg_surf.get_width() + 36), 34)
        brect.centerx = self.width // 2
        brect.bottom = self.height - 164
        pygame.draw.rect(surface, (18, 28, 38), brect, border_radius=9)
        pygame.draw.rect(surface, Colors.BORDER_SUBTLE, brect, width=1, border_radius=9)
        surface.blit(msg_surf, msg_surf.get_rect(center=brect.center))

        # Contextual CTA button (Deal / Next Round / Reset)
        if self.engine.phase is BJPhase.BETTING:
            if self.human.chips.is_busted:
                self.btn_center_cta.label = "Hết chip — Reset 1000 Chip"
                self.btn_center_cta.bg = Colors.BTN_WARN
                self.btn_center_cta.hover_bg = Colors.BTN_WARN_HOVER
            else:
                self.btn_center_cta.label = f"Chia bài (Cược {self.slider.value})"
                self.btn_center_cta.bg = Colors.BTN_PRIMARY
                self.btn_center_cta.hover_bg = Colors.BTN_PRIMARY_HOVER
            self.btn_center_cta.draw(surface, fonts, mouse_pos)
        elif self.engine.phase is BJPhase.SETTLEMENT:
            if self.human.chips.is_busted:
                self.btn_center_cta.label = "Reset 1000 Chip & Chơi lại"
                self.btn_center_cta.bg = Colors.BTN_WARN
                self.btn_center_cta.hover_bg = Colors.BTN_WARN_HOVER
            else:
                self.btn_center_cta.label = "Ván tiếp theo"
                self.btn_center_cta.bg = Colors.BTN_PRIMARY
                self.btn_center_cta.hover_bg = Colors.BTN_PRIMARY_HOVER
            self.btn_center_cta.draw(surface, fonts, mouse_pos)

        # Bottom control bar
        dock_rect = pygame.Rect(0, self.height - 96, self.width, 96)
        pygame.draw.rect(surface, Colors.BG_PANEL, dock_rect)
        pygame.draw.line(surface, Colors.BORDER_SUBTLE, (0, dock_rect.top), (self.width, dock_rect.top), 1)

        self._update_controls_state()
        self.btn_hit.draw(surface, fonts, mouse_pos)
        self.btn_stand.draw(surface, fonts, mouse_pos)
        self.btn_double.draw(surface, fonts, mouse_pos)
        self.btn_split.draw(surface, fonts, mouse_pos)

        self.slider.draw(surface, fonts)
        self.btn_q_min.draw(surface, fonts, mouse_pos)
        self.btn_q_25.draw(surface, fonts, mouse_pos)
        self.btn_q_half.draw(surface, fonts, mouse_pos)
        self.btn_q_allin.draw(surface, fonts, mouse_pos)

        if show_debug:
            DebugOverlay.draw(surface, fonts, self.profiler.get_debug_metrics(), (self.width - 14, 66))

    def _draw_human_hands(self, surface: pygame.Surface, fonts: FontManager, table_rect: pygame.Rect) -> None:
        hx = table_rect.centerx
        hy = table_rect.bottom - 62

        # Human chip balance card on left
        info_rect = pygame.Rect(hx - 355, hy + 2, 195, 60)
        pygame.draw.rect(surface, Colors.BG_PANEL, info_rect, border_radius=10)
        pygame.draw.rect(surface, Colors.BORDER_SUBTLE, info_rect, width=1, border_radius=10)
        s1 = fonts.get(15, bold=True).render(f"Bạn  •  {self.human.chips.balance} chip", True, Colors.TEXT_GOLD)
        s2 = fonts.get(13, bold=False).render(f"Tổng cược: {self.human.total_bet} chip", True, Colors.TEXT_PRIMARY)
        surface.blit(s1, (info_rect.left + 12, info_rect.top + 8))
        surface.blit(s2, (info_rect.left + 12, info_rect.top + 34))

        if not self.human.hands:
            return

        cw, ch, overlap = 68, 96, 34
        num_hands = len(self.human.hands)
        hand_spacing = 210 if num_hands > 1 else 0
        base_cx = hx - (hand_spacing // 2 if num_hands == 2 else 0)

        for h_idx, hand in enumerate(self.human.hands):
            center_x = base_cx + h_idx * hand_spacing
            total_w = cw + (len(hand.cards) - 1) * overlap
            start_x = center_x - total_w // 2
            is_active = self.engine.phase is BJPhase.PLAYER_TURN and self.human.active_hand_index == h_idx

            for c_idx, card in enumerate(hand.cards):
                CardRenderer.draw_card(
                    surface,
                    fonts,
                    card,
                    start_x + c_idx * overlap,
                    hy - 26,
                    cw,
                    ch,
                    face_up=True,
                    highlight=is_active,
                )

            # Value & result badge below hand
            soft_str = " (Mềm)" if hand.is_soft and hand.value <= 21 else ""
            res_str = f" • {hand.result_vi}" if hand.result else ""
            lbl = f"{hand.value} điểm{soft_str} | Cược {hand.bet}{res_str}"
            lbl_surf = fonts.get(13, bold=True).render(lbl, True, Colors.TEXT_GOLD if is_active else Colors.TEXT_PRIMARY)
            pill = pygame.Rect(0, 0, lbl_surf.get_width() + 18, 24)
            pill.centerx = center_x
            pill.top = hy + 74
            pygame.draw.rect(surface, Colors.BG_PANEL, pill, border_radius=8)
            pygame.draw.rect(surface, Colors.TEXT_GOLD if is_active else Colors.BORDER_SUBTLE, pill, width=1, border_radius=8)
            surface.blit(lbl_surf, lbl_surf.get_rect(center=pill.center))

    def _update_controls_state(self) -> None:
        is_betting = self.engine.phase is BJPhase.BETTING and not self.human.chips.is_busted
        self.slider.enabled = is_betting
        self.btn_q_min.enabled = is_betting
        self.btn_q_25.enabled = is_betting
        self.btn_q_half.enabled = is_betting
        self.btn_q_allin.enabled = is_betting

        if self.engine.phase is BJPhase.PLAYER_TURN:
            legal = self.engine.get_legal_actions(self.human.player_id)
            self.btn_hit.enabled = BJAction.HIT in legal
            self.btn_stand.enabled = BJAction.STAND in legal
            self.btn_double.enabled = BJAction.DOUBLE in legal
            self.btn_split.enabled = BJAction.SPLIT in legal
        else:
            self.btn_hit.enabled = False
            self.btn_stand.enabled = False
            self.btn_double.enabled = False
            self.btn_split.enabled = False
