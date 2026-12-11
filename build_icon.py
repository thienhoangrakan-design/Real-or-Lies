"""Generates a crisp 256x256 PNG-in-ICO icon for RealOrLies.exe and Desktop shortcut."""

from __future__ import annotations

import io
import os
from pathlib import Path
import struct

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame  # noqa: E402


def generate_icon(output_path: Path) -> None:
    pygame.init()
    try:
        size = 256
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        surf.fill((0, 0, 0, 0))

        # Circular dark gold-rimmed casino chip emblem
        cx, cy = size // 2, size // 2
        pygame.draw.circle(surf, (182, 146, 78, 255), (cx, cy), 120)
        pygame.draw.circle(surf, (20, 92, 58, 255), (cx, cy), 108)
        pygame.draw.circle(surf, (14, 68, 42, 255), (cx, cy), 92)

        # Two overlapping minimalist playing cards (red & black)
        # Back card (tilted effect via offset)
        c1 = pygame.Rect(68, 62, 82, 114)
        pygame.draw.rect(surf, (240, 242, 246, 255), c1, border_radius=12)
        pygame.draw.rect(surf, (235, 87, 87, 255), c1, width=4, border_radius=12)
        # Red diamond on back card
        dx, dy = c1.centerx, c1.centery
        pygame.draw.polygon(
            surf,
            (214, 48, 49, 255),
            [(dx, dy - 26), (dx + 20, dy), (dx, dy + 26), (dx - 20, dy)],
        )

        # Front card
        c2 = pygame.Rect(106, 82, 82, 114)
        pygame.draw.rect(surf, (10, 24, 18, 160), c2.move(4, 5), border_radius=12)
        pygame.draw.rect(surf, (250, 251, 252, 255), c2, border_radius=12)
        pygame.draw.rect(surf, (47, 128, 237, 255), c2, width=4, border_radius=12)
        # Black spade on front card
        sx, sy = c2.centerx, c2.centery - 2
        pygame.draw.polygon(
            surf,
            (28, 34, 44, 255),
            [(sx, sy - 26), (sx + 22, sy + 4), (sx - 22, sy + 4)],
        )
        pygame.draw.circle(surf, (28, 34, 44, 255), (sx - 10, sy + 6), 11)
        pygame.draw.circle(surf, (28, 34, 44, 255), (sx + 10, sy + 6), 11)
        pygame.draw.polygon(
            surf,
            (28, 34, 44, 255),
            [(sx, sy + 6), (sx + 10, sy + 26), (sx - 10, sy + 26)],
        )

        # Save PNG bytes into standard Windows Vista+ ICO container (256x256 PNG)
        buf = io.BytesIO()
        pygame.image.save(surf, buf, "icon.png")
        png_bytes = buf.getvalue()

        output_path.parent.mkdir(parents=True, exist_ok=True)
        # ICONDIR (6 bytes) + ICONDIRENTRY (16 bytes) + PNG payload
        icondir = struct.pack("<HHH", 0, 1, 1)
        entry = struct.pack(
            "<BBBBHHII",
            0,  # width 0 means 256
            0,  # height 0 means 256
            0,  # color palette
            0,  # reserved
            1,  # planes
            32,  # bpp
            len(png_bytes),
            6 + 16,  # offset
        )
        output_path.write_bytes(icondir + entry + png_bytes)
    finally:
        pygame.quit()


if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "assets" / "real_or_lies.ico"
    generate_icon(out)
    print(f"Generated icon: {out}")
