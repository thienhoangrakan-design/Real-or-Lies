"""Reusable geometric Pygame-CE UI widgets (zero external image files)."""

from __future__ import annotations

import math
from typing import Optional

import pygame

from core.deck import Card, Suit
from ui.theme import Colors, FontManager


def wrap_text(text: str, font: pygame.font.Font, max_width: int) -> list[str]:
    """Word-wrap UTF-8 Vietnamese strings to fit within `max_width` pixels."""
    if not text:
        return []
    words = text.split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        test = f"{current} {word}".strip()
        if font.size(test)[0] <= max_width or not current:
            current = test
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


class Button:
    """Minimalist rounded button with hover and disabled visual states."""

    def __init__(
        self,
        rect: pygame.Rect,
        label: str,
        *,
        bg: tuple[int, int, int] = Colors.BTN_NEUTRAL,
        hover_bg: tuple[int, int, int] = Colors.BTN_NEUTRAL_HOVER,
        text_color: tuple[int, int, int] = Colors.TEXT_PRIMARY,
        font_size: int = 16,
        bold: bool = True,
        enabled: bool = True,
        radius: int = 10,
    ) -> None:
        self.rect = pygame.Rect(rect)
        self.label = label
        self.bg = bg
        self.hover_bg = hover_bg
        self.text_color = text_color
        self.font_size = font_size
        self.bold = bold
        self.enabled = enabled
        self.radius = radius

    def is_hovered(self, mouse_pos: tuple[int, int]) -> bool:
        return self.enabled and self.rect.collidepoint(mouse_pos)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if (
            self.enabled
            and event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and self.rect.collidepoint(event.pos)
        ):
            return True
        return False

    def draw(self, surface: pygame.Surface, fonts: FontManager, mouse_pos: tuple[int, int]) -> None:
        if not self.enabled:
            color = Colors.BTN_DISABLED
            fg = Colors.TEXT_MUTED
            border = (48, 56, 68)
        elif self.rect.collidepoint(mouse_pos):
            color = self.hover_bg
            fg = self.text_color
            border = (180, 200, 224)
        else:
            color = self.bg
            fg = self.text_color
            border = (84, 98, 118)

        pygame.draw.rect(surface, color, self.rect, border_radius=self.radius)
        pygame.draw.rect(surface, border, self.rect, width=1, border_radius=self.radius)

        font = fonts.get(self.font_size, bold=self.bold)
        txt = font.render(self.label, True, fg)
        surface.blit(txt, txt.get_rect(center=self.rect.center))


class BetSlider:
    """Interactive chip slider that counts adjustments for Hesitation Tracking."""

    def __init__(
        self,
        rect: pygame.Rect,
        min_val: int = 5,
        max_val: int = 1000,
        step: int = 5,
    ) -> None:
        self.rect = pygame.Rect(rect)
        self.min_val = min_val
        self.max_val = max(min_val, max_val)
        self.step = max(1, step)
        self.value = min_val
        self.dragging = False
        self.enabled = True
        self.change_count = 0

    def configure(self, min_val: int, max_val: int, initial: Optional[int] = None) -> None:
        self.min_val = max(1, int(min_val))
        self.max_val = max(self.min_val, int(max_val))
        val = self.min_val if initial is None else int(initial)
        self.value = max(self.min_val, min(self.max_val, val))
        self.dragging = False

    def reset_tracking(self) -> None:
        self.change_count = 0

    def set_value(self, new_val: int, *, count_as_change: bool = True) -> None:
        clamped = max(self.min_val, min(self.max_val, int(new_val)))
        if clamped != self.value:
            self.value = clamped
            if count_as_change:
                self.change_count += 1

    def _value_from_x(self, x: int) -> int:
        if self.max_val <= self.min_val:
            return self.min_val
        track_left = self.rect.left + 12
        track_right = self.rect.right - 12
        ratio = max(0.0, min(1.0, (x - track_left) / max(1, track_right - track_left)))
        raw = self.min_val + ratio * (self.max_val - self.min_val)
        if raw >= self.max_val - self.step / 2:
            return self.max_val
        snapped = int(round(raw / self.step) * self.step)
        return max(self.min_val, min(self.max_val, snapped))

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.enabled:
            self.dragging = False
            return False

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            hit = self.rect.inflate(10, 18)
            if hit.collidepoint(event.pos):
                self.dragging = True
                prev = self.value
                self.set_value(self._value_from_x(event.pos[0]), count_as_change=True)
                return self.value != prev
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging = False
        elif event.type == pygame.MOUSEMOTION and self.dragging:
            prev = self.value
            self.set_value(self._value_from_x(event.pos[0]), count_as_change=True)
            return self.value != prev
        return False

    def draw(self, surface: pygame.Surface, fonts: FontManager) -> None:
        track_y = self.rect.centery
        track_left = self.rect.left + 12
        track_right = self.rect.right - 12
        track_w = max(1, track_right - track_left)

        # Base track
        pygame.draw.rect(
            surface,
            (46, 56, 72),
            pygame.Rect(track_left, track_y - 4, track_w, 8),
            border_radius=4,
        )

        ratio = 0.0 if self.max_val <= self.min_val else (self.value - self.min_val) / (self.max_val - self.min_val)
        knob_x = int(track_left + ratio * track_w)

        fill_color = Colors.TEXT_GOLD if self.enabled else Colors.TEXT_MUTED
        if knob_x > track_left:
            pygame.draw.rect(
                surface,
                fill_color,
                pygame.Rect(track_left, track_y - 4, knob_x - track_left, 8),
                border_radius=4,
            )

        knob_color = Colors.CARD_WHITE if self.enabled else Colors.TEXT_MUTED
        pygame.draw.circle(surface, knob_color, (knob_x, track_y), 11)
        pygame.draw.circle(surface, Colors.BG_DARK, (knob_x, track_y), 11, width=2)

        # Value label above slider
        font = fonts.get(14, bold=True)
        lbl = font.render(f"Mức cược: {self.value} chip", True, Colors.TEXT_GOLD if self.enabled else Colors.TEXT_MUTED)
        surface.blit(lbl, (self.rect.left, self.rect.top - 22))


class CardRenderer:
    """Pure-Pygame vector playing card renderer (sharp geometric suits, no PNGs)."""

    @staticmethod
    def draw_suit(surface: pygame.Surface, suit: Suit, cx: int, cy: int, size: int) -> None:
        color = Colors.CARD_RED if suit.is_red else Colors.CARD_BLACK
        r = max(3, size)

        if suit is Suit.DIAMONDS:
            pts = [
                (cx, cy - r),
                (cx + int(r * 0.78), cy),
                (cx, cy + r),
                (cx - int(r * 0.78), cy),
            ]
            pygame.draw.polygon(surface, color, pts)

        elif suit is Suit.HEARTS:
            cr = max(2, int(r * 0.48))
            offset_x = int(r * 0.42)
            offset_y = int(r * 0.25)
            pygame.draw.circle(surface, color, (cx - offset_x, cy - offset_y), cr)
            pygame.draw.circle(surface, color, (cx + offset_x, cy - offset_y), cr)
            pts = [
                (cx - int(r * 0.88), cy - int(r * 0.08)),
                (cx + int(r * 0.88), cy - int(r * 0.08)),
                (cx, cy + r),
            ]
            pygame.draw.polygon(surface, color, pts)

        elif suit is Suit.SPADES:
            cr = max(2, int(r * 0.42))
            offset_x = int(r * 0.38)
            offset_y = int(r * 0.20)
            pts = [
                (cx, cy - r),
                (cx + int(r * 0.84), cy + int(r * 0.12)),
                (cx - int(r * 0.84), cy + int(r * 0.12)),
            ]
            pygame.draw.polygon(surface, color, pts)
            pygame.draw.circle(surface, color, (cx - offset_x, cy + offset_y), cr)
            pygame.draw.circle(surface, color, (cx + offset_x, cy + offset_y), cr)
            stem = [
                (cx, cy + int(r * 0.2)),
                (cx + int(r * 0.36), cy + r),
                (cx - int(r * 0.36), cy + r),
            ]
            pygame.draw.polygon(surface, color, stem)

        elif suit is Suit.CLUBS:
            cr = max(2, int(r * 0.42))
            pygame.draw.circle(surface, color, (cx, cy - int(r * 0.42)), cr)
            pygame.draw.circle(surface, color, (cx - int(r * 0.46), cy + int(r * 0.14)), cr)
            pygame.draw.circle(surface, color, (cx + int(r * 0.46), cy + int(r * 0.14)), cr)
            pygame.draw.circle(surface, color, (cx, cy + int(r * 0.05)), max(2, int(r * 0.24)))
            stem = [
                (cx, cy + int(r * 0.15)),
                (cx + int(r * 0.34), cy + r),
                (cx - int(r * 0.34), cy + r),
            ]
            pygame.draw.polygon(surface, color, stem)

    @classmethod
    def draw_card(
        cls,
        surface: pygame.Surface,
        fonts: FontManager,
        card: Optional[Card],
        x: int,
        y: int,
        width: int = 68,
        height: int = 96,
        face_up: bool = True,
        highlight: bool = False,
    ) -> None:
        rect = pygame.Rect(x, y, width, height)
        shadow = rect.move(2, 4)
        pygame.draw.rect(surface, Colors.CARD_SHADOW, shadow, border_radius=8)

        if not face_up or card is None:
            pygame.draw.rect(surface, Colors.CARD_WHITE, rect, border_radius=8)
            inner = rect.inflate(-6, -6)
            pygame.draw.rect(surface, Colors.CARD_BACK_BG, inner, border_radius=6)
            # Minimalist diamond back motif
            cx, cy = inner.center
            pts = [(cx, cy - 16), (cx + 12, cy), (cx, cy + 16), (cx - 12, cy)]
            pygame.draw.polygon(surface, Colors.CARD_BACK_PATTERN, pts, width=2)
            pygame.draw.rect(surface, Colors.CARD_BACK_PATTERN, inner.inflate(-8, -8), width=1, border_radius=4)
            return

        pygame.draw.rect(surface, Colors.CARD_WHITE, rect, border_radius=8)
        border_color = Colors.TEXT_GOLD if highlight else Colors.CARD_BORDER
        border_w = 2 if highlight else 1
        pygame.draw.rect(surface, border_color, rect, width=border_w, border_radius=8)

        fg = Colors.CARD_RED if card.is_red else Colors.CARD_BLACK
        rank_size = max(13, int(height * 0.20))
        rank_font = fonts.get(rank_size, bold=True)
        rank_surf = rank_font.render(card.rank.label, True, fg)

        surface.blit(rank_surf, (x + 6, y + 4))
        cls.draw_suit(surface, card.suit, x + 13, y + 6 + rank_size + 5, max(4, int(width * 0.09)))

        # Center large suit glyph
        cls.draw_suit(surface, card.suit, rect.centerx, rect.centery + 4, max(8, int(width * 0.21)))

        # Bottom-right subtle rank mirror
        small_font = fonts.get(max(11, int(height * 0.15)), bold=True)
        br_surf = small_font.render(card.rank.label, True, fg)
        surface.blit(br_surf, (rect.right - br_surf.get_width() - 6, rect.bottom - br_surf.get_height() - 4))


class AvatarRenderer:
    """Draws minimalist circular avatars with Real-or-Lies halo rings & speech bubbles."""

    @staticmethod
    def draw_avatar(
        surface: pygame.Surface,
        fonts: FontManager,
        center: tuple[int, int],
        *,
        name: str,
        chips_text: str,
        action_text: str,
        ring_color_key: str = "neutral",
        fill_color: tuple[int, int, int] = (46, 62, 84),
        is_active_turn: bool = False,
        is_folded: bool = False,
        is_dealer_button: bool = False,
        speech: str = "",
        radius: int = 33,
        ticks_ms: int = 0,
        bubble_direction: str = "top",
    ) -> None:
        cx, cy = center
        ring_color = Colors.ring_for_key(ring_color_key)

        # Subtle pulsing outer glow when verdict is non-neutral or active turn
        if ring_color_key in ("lies", "real", "suspicious") and not is_folded:
            pulse = 0.5 + 0.5 * math.sin(ticks_ms * 0.006)
            glow_r = radius + 6 + int(pulse * 3)
            pygame.draw.circle(surface, ring_color, (cx, cy), glow_r, width=2)

        if is_active_turn:
            pygame.draw.circle(surface, Colors.TEXT_GOLD, (cx, cy), radius + 9, width=2)

        # Main Real-or-Lies colored circular border
        pygame.draw.circle(surface, ring_color, (cx, cy), radius + 4)

        # Inner avatar circle
        inner_fill = (38, 42, 48) if is_folded else fill_color
        pygame.draw.circle(surface, inner_fill, (cx, cy), radius)

        # Minimalist geometric person silhouette (head + shoulders)
        sil_color = (120, 130, 144) if is_folded else (228, 236, 246)
        pygame.draw.circle(surface, sil_color, (cx, cy - 8), 9)
        shoulder_rect = pygame.Rect(cx - 17, cy + 4, 34, 22)
        pygame.draw.arc(surface, sil_color, shoulder_rect, 0.0, math.pi, width=4)

        # Dealer button badge 'D'
        if is_dealer_button:
            dx, dy = cx + radius - 2, cy - radius + 4
            pygame.draw.circle(surface, Colors.TEXT_GOLD, (dx, dy), 11)
            pygame.draw.circle(surface, Colors.BG_DARK, (dx, dy), 11, width=2)
            d_surf = fonts.get(12, bold=True).render("D", True, Colors.BG_DARK)
            surface.blit(d_surf, d_surf.get_rect(center=(dx, dy)))

        # Name & chips pill beneath avatar
        name_font = fonts.get(13, bold=True)
        chip_font = fonts.get(12, bold=False)
        name_color = Colors.TEXT_MUTED if is_folded else Colors.TEXT_PRIMARY
        name_surf = name_font.render(name, True, name_color)
        chip_surf = chip_font.render(chips_text, True, Colors.TEXT_GOLD if not is_folded else Colors.TEXT_MUTED)

        plate_w = max(name_surf.get_width(), chip_surf.get_width()) + 18
        plate_h = 36
        plate_rect = pygame.Rect(cx - plate_w // 2, cy + radius + 6, plate_w, plate_h)
        pygame.draw.rect(surface, Colors.BG_PANEL, plate_rect, border_radius=8)
        pygame.draw.rect(surface, Colors.BORDER_SUBTLE, plate_rect, width=1, border_radius=8)

        surface.blit(name_surf, name_surf.get_rect(centerx=cx, top=plate_rect.top + 3))
        surface.blit(chip_surf, chip_surf.get_rect(centerx=cx, top=plate_rect.top + 19))

        # Action status pill below name plate
        if action_text:
            act_font = fonts.get(12, bold=True)
            act_surf = act_font.render(action_text, True, Colors.TEXT_PRIMARY)
            act_rect = pygame.Rect(0, 0, act_surf.get_width() + 14, 20)
            act_rect.centerx = cx
            act_rect.top = plate_rect.bottom + 4
            act_bg = (88, 36, 36) if "Bỏ" in action_text or "Quắc" in action_text else (34, 62, 86)
            pygame.draw.rect(surface, act_bg, act_rect, border_radius=6)
            surface.blit(act_surf, act_surf.get_rect(center=act_rect.center))

        # Psychological speech bubble (Real or Lies)
        if speech and not is_folded:
            AvatarRenderer._draw_speech_bubble(
                surface, fonts, center, radius, speech, ring_color, bubble_direction
            )

    @staticmethod
    def _draw_speech_bubble(
        surface: pygame.Surface,
        fonts: FontManager,
        center: tuple[int, int],
        radius: int,
        speech: str,
        border_color: tuple[int, int, int],
        direction: str,
    ) -> None:
        cx, cy = center
        font = fonts.get(12, bold=False)
        lines = wrap_text(speech, font, 175)[:2]
        if not lines:
            return

        line_h = font.get_linesize()
        w = max(font.size(line)[0] for line in lines) + 18
        h = len(lines) * line_h + 12

        screen_w, screen_h = surface.get_size()
        if direction == "right":
            bx = cx + radius + 14
            by = cy - h // 2
        elif direction == "left":
            bx = cx - radius - 14 - w
            by = cy - h // 2
        else:  # "top"
            bx = cx - w // 2
            by = cy - radius - h - 14

        bx = max(12, min(screen_w - w - 12, bx))
        by = max(56, min(screen_h - h - 12, by))
        rect = pygame.Rect(bx, by, w, h)

        pygame.draw.rect(surface, (20, 26, 36), rect, border_radius=9)
        pygame.draw.rect(surface, border_color, rect, width=2, border_radius=9)

        ty = rect.top + 6
        for line in lines:
            txt = font.render(line, True, Colors.TEXT_PRIMARY)
            surface.blit(txt, (rect.left + 9, ty))
            ty += line_h


class DebugOverlay:
    """Toggleable (Tab key) corner HUD showing live Real or Lies profiler metrics."""

    @staticmethod
    def draw(
        surface: pygame.Surface,
        fonts: FontManager,
        metrics: dict[str, object],
        top_right: tuple[int, int],
    ) -> None:
        panel_w = 320
        panel_h = 278
        x = top_right[0] - panel_w
        y = top_right[1]

        panel = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
        panel.fill((14, 18, 25, 228))
        surface.blit(panel, (x, y))

        rect = pygame.Rect(x, y, panel_w, panel_h)
        verdict_key = str(metrics.get("verdict", "neutral"))
        ring_color = Colors.ring_for_key(verdict_key)
        pygame.draw.rect(surface, ring_color, rect, width=2, border_radius=10)

        title_font = fonts.get(14, bold=True)
        body_font = fonts.get(12, bold=False)
        bold_body = fonts.get(12, bold=True)

        # Header
        pygame.draw.circle(surface, ring_color, (x + 16, y + 19), 6)
        title = title_font.render("DEBUG: REAL OR LIES [Tab]", True, Colors.TEXT_PRIMARY)
        surface.blit(title, (x + 28, y + 10))

        cur_y = y + 36
        verdict_lbl = bold_body.render(f"Phán đoán: {metrics.get('verdict_vi', '')}", True, ring_color)
        surface.blit(verdict_lbl, (x + 12, cur_y))
        cur_y += 22

        # Suspicion meter bar
        susp = float(metrics.get("suspicion_score", 0.0))
        susp_lbl = body_font.render(f"Điểm nghi ngờ: {susp:.1f} / 100", True, Colors.TEXT_SECONDARY)
        surface.blit(susp_lbl, (x + 12, cur_y))
        cur_y += 18
        bar_rect = pygame.Rect(x + 12, cur_y, panel_w - 24, 8)
        pygame.draw.rect(surface, (42, 50, 64), bar_rect, border_radius=4)
        fill_w = int(bar_rect.width * max(0.0, min(1.0, susp / 100.0)))
        if fill_w > 0:
            pygame.draw.rect(surface, ring_color, pygame.Rect(bar_rect.x, bar_rect.y, fill_w, 8), border_radius=4)
        cur_y += 16

        rows = [
            f"Lies (Bluff): {metrics.get('bluff_probability', 0)}%   |   Real: {metrics.get('real_probability', 0)}%",
            f"Đột biến cược (Spike): {metrics.get('bet_spike_score', 0)}%",
            f"Cược gần nhất: {metrics.get('last_bet', 0)} (TB gốc: {metrics.get('baseline_bet', 0)}, Chuỗi nhỏ: {metrics.get('low_bet_streak', 0)})",
            f"Độ do dự (Hesitation): {metrics.get('hesitation_score', 0)}%",
            f"Thời gian: {metrics.get('last_decision_time', 0)}s (TB: {metrics.get('avg_decision_time', 0)}s) | Kéo slider: {metrics.get('last_slider_changes', 0)}",
            f"Lật bài (Memory): {metrics.get('showdowns_seen', 0)} ván | Bluff khi Spike: {metrics.get('spike_bluff_history', '0/0')} ({metrics.get('spike_bluff_prior', 50)}%)",
        ]

        for line in rows:
            surf = body_font.render(line, True, Colors.TEXT_SECONDARY)
            surface.blit(surf, (x + 12, cur_y))
            cur_y += 19

        # Summary note
        cur_y += 4
        summary = str(metrics.get("summary_vi", ""))
        for sline in wrap_text(summary, body_font, panel_w - 24)[:2]:
            surf = body_font.render(sline, True, Colors.TEXT_PRIMARY)
            surface.blit(surf, (x + 12, cur_y))
            cur_y += 17


class TextInput:
    """Minimalist text input field supporting UTF-8 characters and focus state."""

    def __init__(
        self,
        rect: pygame.Rect,
        label: str,
        initial: str = "",
        *,
        max_len: int = 24,
        numeric_only: bool = False,
        ip_chars_only: bool = False,
    ) -> None:
        self.rect = pygame.Rect(rect)
        self.label = label
        self.text = initial
        self.max_len = max_len
        self.numeric_only = numeric_only
        self.ip_chars_only = ip_chars_only
        self.focused = False

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.focused = self.rect.collidepoint(event.pos)
        elif event.type == pygame.KEYDOWN and self.focused:
            if event.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
            elif event.key in (pygame.K_RETURN, pygame.K_ESCAPE, pygame.K_TAB):
                self.focused = False
            elif event.unicode and event.unicode.isprintable():
                ch = event.unicode
                if self.numeric_only and not ch.isdigit():
                    return
                if self.ip_chars_only and ch not in "0123456789.abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ:-":
                    return
                if len(self.text) < self.max_len:
                    self.text += ch

    def draw(self, surface: pygame.Surface, fonts: FontManager, ticks_ms: int = 0) -> None:
        lbl = fonts.get(13, bold=True).render(self.label, True, Colors.TEXT_SECONDARY)
        surface.blit(lbl, (self.rect.left, self.rect.top - 22))

        bg = (28, 36, 48) if self.focused else Colors.BG_PANEL
        border = Colors.TEXT_GOLD if self.focused else Colors.BORDER_SUBTLE
        pygame.draw.rect(surface, bg, self.rect, border_radius=9)
        pygame.draw.rect(surface, border, self.rect, width=2 if self.focused else 1, border_radius=9)

        font = fonts.get(16, bold=False)
        cursor = "|" if self.focused and (ticks_ms // 450) % 2 == 0 else ""
        txt_surf = font.render(self.text + cursor, True, Colors.TEXT_PRIMARY)
        surface.blit(txt_surf, txt_surf.get_rect(midleft=(self.rect.left + 12, self.rect.centery)))

