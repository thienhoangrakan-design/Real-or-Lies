"""Minimalist casino oval table view and seat layout calculator."""

from __future__ import annotations

import pygame

from ui.theme import Colors, FontManager


class TableView:
    """Renders the centered green felt oval table, pot chips, and seat layout."""

    @staticmethod
    def table_rect(width: int, height: int) -> pygame.Rect:
        tw = min(920, int(width * 0.72))
        th = min(400, int(height * 0.50))
        cx = width // 2
        cy = int(height * 0.44)
        return pygame.Rect(cx - tw // 2, cy - th // 2, tw, th)

    @classmethod
    def draw_table(cls, surface: pygame.Surface, width: int, height: int) -> pygame.Rect:
        rect = cls.table_rect(width, height)

        # Outer dark wood rail
        outer = rect.inflate(36, 36)
        pygame.draw.ellipse(surface, Colors.TABLE_RAIL_OUTER, outer)
        pygame.draw.ellipse(surface, Colors.TABLE_RAIL_GOLD, outer.inflate(-4, -4), width=3)

        # Green casino felt
        pygame.draw.ellipse(surface, Colors.TABLE_FELT, rect)
        pygame.draw.ellipse(surface, Colors.TABLE_FELT_INNER, rect.inflate(-28, -24))
        pygame.draw.ellipse(surface, Colors.TABLE_LINE, rect.inflate(-38, -32), width=2)
        return rect

    @staticmethod
    def draw_pot_badge(
        surface: pygame.Surface,
        fonts: FontManager,
        center: tuple[int, int],
        pot_amount: int,
        subtitle: str = "",
    ) -> None:
        cx, cy = center
        # Minimalist chip stack icon (3 tiny stacked discs)
        chip_colors = [(235, 87, 87), (242, 201, 76), (47, 128, 237)]
        for idx, col in enumerate(chip_colors):
            pygame.draw.circle(surface, col, (cx - 58, cy + 4 - idx * 4), 8)
            pygame.draw.circle(surface, Colors.CARD_WHITE, (cx - 58, cy + 4 - idx * 4), 8, width=1)

        pot_font = fonts.get(18, bold=True)
        pot_surf = pot_font.render(f"POT: {pot_amount}", True, Colors.TEXT_GOLD)
        badge_w = max(150, pot_surf.get_width() + 56)
        badge_rect = pygame.Rect(cx - badge_w // 2, cy - 18, badge_w, 34)
        pygame.draw.rect(surface, (12, 46, 30), badge_rect, border_radius=17)
        pygame.draw.rect(surface, Colors.TABLE_LINE, badge_rect, width=1, border_radius=17)

        # Redraw chip icon on top of badge
        for idx, col in enumerate(chip_colors):
            pygame.draw.circle(surface, col, (badge_rect.left + 20, cy + 3 - idx * 3), 7)
            pygame.draw.circle(surface, Colors.CARD_WHITE, (badge_rect.left + 20, cy + 3 - idx * 3), 7, width=1)

        surface.blit(pot_surf, pot_surf.get_rect(midleft=(badge_rect.left + 36, cy - 1)))

        if subtitle:
            sub_font = fonts.get(13, bold=False)
            sub_surf = sub_font.render(subtitle, True, Colors.TEXT_PRIMARY)
            surface.blit(sub_surf, sub_surf.get_rect(centerx=cx, top=badge_rect.bottom + 5))

    @classmethod
    def poker_ai_seats(cls, width: int, height: int, count: int) -> list[tuple[tuple[int, int], str]]:
        """Return [(center_xy, bubble_direction)] for 1..4 Poker AI opponents."""
        t = cls.table_rect(width, height)
        cx, top_y, mid_y = t.centerx, t.top - 10, t.centery - 8

        layouts: dict[int, list[tuple[tuple[int, int], str]]] = {
            1: [((cx, top_y - 12), "right")],
            2: [
                ((t.left + int(t.width * 0.22), top_y + 2), "top"),
                ((t.right - int(t.width * 0.22), top_y + 2), "top"),
            ],
            3: [
                ((t.left - 34, mid_y), "top"),
                ((cx, top_y - 14), "right"),
                ((t.right + 34, mid_y), "top"),
            ],
            4: [
                ((t.left - 34, mid_y + 18), "top"),
                ((t.left + int(t.width * 0.25), top_y - 4), "top"),
                ((t.right - int(t.width * 0.25), top_y - 4), "top"),
                ((t.right + 34, mid_y + 18), "top"),
            ],
        }
        return layouts.get(max(1, min(4, count)), layouts[3])

    @classmethod
    def blackjack_ai_seats(cls, width: int, height: int, count: int) -> list[tuple[tuple[int, int], str]]:
        """Return [(center_xy, bubble_direction)] for 1..4 Blackjack AI seats (Dealer sits top center)."""
        t = cls.table_rect(width, height)
        mid_y = t.centery + 10

        layouts: dict[int, list[tuple[tuple[int, int], str]]] = {
            1: [((t.left - 34, mid_y), "top")],
            2: [
                ((t.left - 34, mid_y), "top"),
                ((t.right + 34, mid_y), "top"),
            ],
            3: [
                ((t.left - 44, mid_y + 38), "top"),
                ((t.left + 88, t.top + 36), "left"),
                ((t.right + 44, mid_y + 38), "top"),
            ],
            4: [
                ((t.left - 48, mid_y + 42), "top"),
                ((t.left + 72, t.top + 28), "left"),
                ((t.right - 72, t.top + 28), "right"),
                ((t.right + 48, mid_y + 42), "top"),
            ],
        }
        return layouts.get(max(1, min(4, count)), layouts[2])
