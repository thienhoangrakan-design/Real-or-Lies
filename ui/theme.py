"""Minimalist color palette and Unicode Vietnamese font manager."""

from __future__ import annotations

import pygame


class Colors:
    """Minimalist dark casino theme + Real or Lies psychological ring palette."""

    BG_DARK = (16, 20, 26)
    BG_PANEL = (24, 30, 39)
    BG_PANEL_ALT = (32, 40, 52)
    BORDER_SUBTLE = (54, 65, 82)

    # Casino oval table
    TABLE_RAIL_OUTER = (52, 36, 24)
    TABLE_RAIL_GOLD = (182, 146, 78)
    TABLE_FELT = (20, 92, 58)
    TABLE_FELT_INNER = (25, 108, 69)
    TABLE_LINE = (46, 134, 90)

    # Text
    TEXT_PRIMARY = (242, 246, 252)
    TEXT_SECONDARY = (168, 179, 196)
    TEXT_MUTED = (116, 128, 146)
    TEXT_GOLD = (242, 201, 76)

    # Playing cards
    CARD_WHITE = (248, 249, 250)
    CARD_BORDER = (202, 210, 220)
    CARD_SHADOW = (8, 18, 13)
    CARD_RED = (214, 48, 49)
    CARD_BLACK = (28, 34, 44)
    CARD_BACK_BG = (32, 62, 108)
    CARD_BACK_PATTERN = (58, 98, 158)

    # Buttons
    BTN_PRIMARY = (39, 130, 92)
    BTN_PRIMARY_HOVER = (48, 156, 110)
    BTN_DANGER = (185, 56, 56)
    BTN_DANGER_HOVER = (212, 72, 72)
    BTN_ACCENT = (47, 116, 212)
    BTN_ACCENT_HOVER = (66, 138, 238)
    BTN_WARN = (196, 134, 32)
    BTN_WARN_HOVER = (222, 156, 48)
    BTN_NEUTRAL = (50, 60, 76)
    BTN_NEUTRAL_HOVER = (68, 82, 104)
    BTN_DISABLED = (36, 42, 52)

    # Real or Lies avatar ring colors
    RING_NEUTRAL = (139, 148, 158)     # Gray
    RING_SUSPICIOUS = (242, 201, 76)   # Yellow
    RING_LIES = (235, 87, 87)          # Red
    RING_REAL = (47, 128, 237)         # Blue

    # Avatar fills (distinct per bot seat)
    AVATAR_FILLS = [
        (42, 64, 92),
        (88, 46, 56),
        (46, 82, 70),
        (72, 54, 96),
    ]
    DEALER_FILL = (56, 52, 62)

    @classmethod
    def ring_for_key(cls, key: str) -> tuple[int, int, int]:
        return {
            "neutral": cls.RING_NEUTRAL,
            "suspicious": cls.RING_SUSPICIOUS,
            "lies": cls.RING_LIES,
            "real": cls.RING_REAL,
        }.get(key, cls.RING_NEUTRAL)


class FontManager:
    """Loads and caches system fonts supporting full Vietnamese UTF-8 diacritics."""

    PREFERRED_FONTS = [
        "Segoe UI",
        "Arial",
        "Tahoma",
        "DejaVu Sans",
        "Liberation Sans",
        "Noto Sans",
    ]

    def __init__(self) -> None:
        self._cache: dict[tuple[int, bool], pygame.font.Font] = {}
        self._font_name = self._detect_font_name()

    def _detect_font_name(self) -> str:
        available = {f.lower(): f for f in pygame.font.get_fonts()}
        for candidate in self.PREFERRED_FONTS:
            key = candidate.lower().replace(" ", "")
            if key in available:
                return available[key]
            # Also try match_font directly
            matched = pygame.font.match_font(candidate)
            if matched:
                return candidate
        return "arial"

    def get(self, size: int, bold: bool = False) -> pygame.font.Font:
        key = (size, bold)
        if key not in self._cache:
            self._cache[key] = pygame.font.SysFont(self._font_name, size, bold=bold)
        return self._cache[key]
