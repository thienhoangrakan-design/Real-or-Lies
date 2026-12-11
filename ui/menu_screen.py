"""Main Menu screen for Real or Lies (Poker & Blackjack)."""

from __future__ import annotations

from typing import Optional

import pygame

from core.profiler import PlayerProfiler
from ui.theme import Colors, FontManager
from ui.widgets import Button


class MenuScreen:
    """Minimalist main menu for choosing game mode, bot count (1-4), and reset."""

    def __init__(self, width: int, height: int, profiler: PlayerProfiler) -> None:
        self.width = width
        self.height = height
        self.profiler = profiler
        self.selected_mode: str = "poker"  # "poker" | "blackjack"
        self.num_bots: int = 3
        self.status_note: str = ""

        self._build_layout()

    def _build_layout(self) -> None:
        cx = self.width // 2

        self.btn_poker = Button(
            pygame.Rect(cx - 330, 210, 310, 128),
            "Texas Hold'em Poker",
            bg=Colors.BG_PANEL_ALT,
            hover_bg=(42, 54, 70),
            font_size=22,
        )
        self.btn_blackjack = Button(
            pygame.Rect(cx + 20, 210, 310, 128),
            "Blackjack (21)",
            bg=Colors.BG_PANEL_ALT,
            hover_bg=(42, 54, 70),
            font_size=22,
        )

        self.bot_buttons: list[Button] = []
        start_x = cx - 210
        for i in range(1, 5):
            self.bot_buttons.append(
                Button(
                    pygame.Rect(start_x + (i - 1) * 108, 410, 96, 46),
                    f"{i} Bot",
                    bg=Colors.BG_PANEL_ALT,
                    hover_bg=(46, 58, 76),
                    font_size=16,
                )
            )

        self.btn_start = Button(
            pygame.Rect(cx - 330, 500, 315, 56),
            "Chơi Offline (Với AI)",
            bg=Colors.BTN_PRIMARY,
            hover_bg=Colors.BTN_PRIMARY_HOVER,
            font_size=19,
            radius=12,
        )

        self.btn_multiplayer = Button(
            pygame.Rect(cx + 15, 500, 315, 56),
            "Chơi Multiplayer (LAN / IP)",
            bg=Colors.BTN_ACCENT,
            hover_bg=Colors.BTN_ACCENT_HOVER,
            font_size=19,
            radius=12,
        )

        self.btn_reset_profile = Button(
            pygame.Rect(cx - 135, 574, 270, 40),
            "Đặt lại hồ sơ AI (Reset)",
            bg=Colors.BTN_NEUTRAL,
            hover_bg=Colors.BTN_NEUTRAL_HOVER,
            font_size=14,
            radius=9,
        )

    def handle_event(self, event: pygame.event.Event) -> Optional[dict[str, object]]:
        if self.btn_poker.handle_event(event):
            self.selected_mode = "poker"
            self.status_note = ""
        elif self.btn_blackjack.handle_event(event):
            self.selected_mode = "blackjack"
            self.status_note = ""
        elif self.btn_start.handle_event(event):
            return {"action": "start", "mode": self.selected_mode, "num_bots": self.num_bots}
        elif self.btn_multiplayer.handle_event(event):
            return {"action": "multiplayer"}
        elif self.btn_reset_profile.handle_event(event):
            self.profiler.reset_all()
            self.status_note = "Đã xóa lịch sử hành vi — AI sẽ học lại từ đầu."
        else:
            for idx, btn in enumerate(self.bot_buttons, start=1):
                if btn.handle_event(event):
                    self.num_bots = idx
                    break
        return None

    def draw(self, surface: pygame.Surface, fonts: FontManager, mouse_pos: tuple[int, int]) -> None:
        surface.fill(Colors.BG_DARK)
        cx = self.width // 2

        # Subtle decorative oval table silhouette in background
        bg_oval = pygame.Rect(cx - 460, 120, 920, 540)
        pygame.draw.ellipse(surface, (18, 34, 28), bg_oval)
        pygame.draw.ellipse(surface, (28, 56, 44), bg_oval, width=2)

        # Title
        title_surf = fonts.get(44, bold=True).render("REAL OR LIES", True, Colors.TEXT_GOLD)
        surface.blit(title_surf, title_surf.get_rect(centerx=cx, top=54))

        sub_surf = fonts.get(17, bold=False).render(
            "Poker & Blackjack 2D  •  Offline & LAN/IP Multiplayer  •  AI Đọc Vị Tâm Lý",
            True,
            Colors.TEXT_SECONDARY,
        )
        surface.blit(sub_surf, sub_surf.get_rect(centerx=cx, top=112))

        sec1 = fonts.get(15, bold=True).render("1. CHỌN CHẾ ĐỘ CHƠI", True, Colors.TEXT_MUTED)
        surface.blit(sec1, sec1.get_rect(centerx=cx, top=175))

        # Mode selection cards
        for mode_key, btn, desc1, desc2 in [
            (
                "poker",
                self.btn_poker,
                "Luật Texas Hold'em quốc tế (Blind 5/10)",
                "Pre-Flop • Flop • Turn • River • Side-Pot",
            ),
            (
                "blackjack",
                self.btn_blackjack,
                "Luật Casino quốc tế (Trả 3:2 • Dealer dừng 17)",
                "Hit • Stand • Double Down • Split",
            ),
        ]:
            selected = self.selected_mode == mode_key
            fill = (24, 62, 48) if selected else Colors.BG_PANEL
            border = Colors.TEXT_GOLD if selected else Colors.BORDER_SUBTLE
            if btn.rect.collidepoint(mouse_pos) and not selected:
                fill = Colors.BG_PANEL_ALT
            pygame.draw.rect(surface, fill, btn.rect, border_radius=14)
            pygame.draw.rect(surface, border, btn.rect, width=3 if selected else 1, border_radius=14)

            t_surf = fonts.get(22, bold=True).render(btn.label, True, Colors.TEXT_PRIMARY)
            d1_surf = fonts.get(13, bold=False).render(desc1, True, Colors.TEXT_GOLD if selected else Colors.TEXT_SECONDARY)
            d2_surf = fonts.get(12, bold=False).render(desc2, True, Colors.TEXT_MUTED)

            surface.blit(t_surf, t_surf.get_rect(centerx=btn.rect.centerx, top=btn.rect.top + 24))
            surface.blit(d1_surf, d1_surf.get_rect(centerx=btn.rect.centerx, top=btn.rect.top + 64))
            surface.blit(d2_surf, d2_surf.get_rect(centerx=btn.rect.centerx, top=btn.rect.top + 90))

        # Bot count selector
        sec2 = fonts.get(15, bold=True).render("2. SỐ LƯỢNG ĐỐI THỦ AI (1 – 4 BOT)", True, Colors.TEXT_MUTED)
        surface.blit(sec2, sec2.get_rect(centerx=cx, top=374))

        for idx, btn in enumerate(self.bot_buttons, start=1):
            selected = self.num_bots == idx
            btn.bg = Colors.BTN_ACCENT if selected else Colors.BG_PANEL_ALT
            btn.hover_bg = Colors.BTN_ACCENT_HOVER if selected else (54, 68, 88)
            btn.draw(surface, fonts, mouse_pos)

        # Start, Multiplayer & Reset buttons
        self.btn_start.draw(surface, fonts, mouse_pos)
        self.btn_multiplayer.draw(surface, fonts, mouse_pos)
        self.btn_reset_profile.draw(surface, fonts, mouse_pos)

        if self.status_note:
            note = fonts.get(13, bold=False).render(self.status_note, True, Colors.TEXT_GOLD)
            surface.blit(note, note.get_rect(centerx=cx, top=630))

        # Footer legend for Real or Lies ring colors
        legend_y = self.height - 76
        info_txt = fonts.get(13, bold=False).render(
            "Khởi đầu: 1000 chip / người  •  Cược tối thiểu: 5 chip  •  Nhấn [Tab] trong game để bật Debug Real or Lies",
            True,
            Colors.TEXT_SECONDARY,
        )
        surface.blit(info_txt, info_txt.get_rect(centerx=cx, top=legend_y))

        legend_items = [
            (Colors.RING_NEUTRAL, "Xám: Bình thường"),
            (Colors.RING_SUSPICIOUS, "Vàng: Nghi ngờ"),
            (Colors.RING_LIES, "Đỏ: Nghi Bluff (Lies)"),
            (Colors.RING_REAL, "Xanh dương: Tin bài mạnh (Real)"),
        ]
        lx = cx - 355
        ly = self.height - 42
        lfont = fonts.get(13, bold=False)
        for col, text in legend_items:
            pygame.draw.circle(surface, col, (lx, ly + 8), 6)
            ts = lfont.render(text, True, Colors.TEXT_MUTED)
            surface.blit(ts, (lx + 12, ly))
            lx += ts.get_width() + 36
