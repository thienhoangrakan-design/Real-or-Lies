"""Entry point for Real or Lies (2D Offline Poker & Blackjack)."""

from __future__ import annotations

from ui.app import GameApp


def main() -> None:
    app = GameApp()
    app.run()


if __name__ == "__main__":
    main()
