"""Main Pygame-CE application controller (Offline + LAN/IP Multiplayer)."""

from __future__ import annotations

from typing import Optional

import pygame

from core.profiler import PlayerProfiler
from ui.blackjack_screen import BlackjackScreen
from ui.menu_screen import MenuScreen
from ui.mp_game_screen import MultiplayerGameScreen
from ui.multiplayer_lobby import MultiplayerLobbyScreen
from ui.poker_screen import PokerScreen
from ui.theme import FontManager


class GameApp:
    """Manages window lifecycle, 60 FPS loop, screen routing, and Tab Debug toggle."""

    WINDOW_WIDTH = 1280
    WINDOW_HEIGHT = 760
    FPS = 60

    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption("Real or Lies — Poker & Blackjack 2D (Offline & Multiplayer)")
        self.screen = pygame.display.set_mode((self.WINDOW_WIDTH, self.WINDOW_HEIGHT))
        self.clock = pygame.time.Clock()
        self.fonts = FontManager()
        self.profiler = PlayerProfiler()

        self.show_debug: bool = True
        self.menu_screen = MenuScreen(self.WINDOW_WIDTH, self.WINDOW_HEIGHT, self.profiler)
        self.active_mode: str = "menu"  # "menu" | "poker" | "blackjack" | "mp_lobby" | "mp_game"
        self.game_screen: Optional[PokerScreen | BlackjackScreen] = None
        self.mp_lobby: Optional[MultiplayerLobbyScreen] = None
        self.mp_game: Optional[MultiplayerGameScreen] = None

    def _start_offline_game(self, mode: str, num_bots: int) -> None:
        if mode == "poker":
            self.game_screen = PokerScreen(self.WINDOW_WIDTH, self.WINDOW_HEIGHT, num_bots, self.profiler)
            self.active_mode = "poker"
        else:
            self.game_screen = BlackjackScreen(self.WINDOW_WIDTH, self.WINDOW_HEIGHT, num_bots, self.profiler)
            self.active_mode = "blackjack"

    def _enter_mp_lobby(self) -> None:
        if self.mp_lobby is None:
            self.mp_lobby = MultiplayerLobbyScreen(self.WINDOW_WIDTH, self.WINDOW_HEIGHT)
        self.active_mode = "mp_lobby"

    def _cleanup_mp(self) -> None:
        if self.mp_game is not None:
            self.mp_game.shutdown_network()
            self.mp_game = None
        if self.mp_lobby is not None:
            self.mp_lobby.shutdown_network()
            self.mp_lobby = None

    def run(self) -> None:
        running = True
        while running:
            mouse_pos = pygame.mouse.get_pos()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                    break

                if event.type == pygame.KEYDOWN and event.key == pygame.K_TAB and self.active_mode != "mp_lobby":
                    self.show_debug = not self.show_debug
                    continue

                if self.active_mode == "menu":
                    cmd = self.menu_screen.handle_event(event)
                    if cmd:
                        if cmd.get("action") == "start":
                            self._start_offline_game(str(cmd["mode"]), int(cmd["num_bots"]))
                        elif cmd.get("action") == "multiplayer":
                            self._enter_mp_lobby()

                elif self.active_mode in ("poker", "blackjack") and self.game_screen is not None:
                    cmd = self.game_screen.handle_event(event)
                    if cmd and cmd.get("action") == "menu":
                        self.active_mode = "menu"
                        self.game_screen = None

                elif self.active_mode == "mp_lobby" and self.mp_lobby is not None:
                    cmd = self.mp_lobby.handle_event(event)
                    if cmd and cmd.get("action") == "menu":
                        self._cleanup_mp()
                        self.active_mode = "menu"

                elif self.active_mode == "mp_game" and self.mp_game is not None:
                    cmd = self.mp_game.handle_event(event)
                    if cmd and cmd.get("action") == "menu":
                        self._cleanup_mp()
                        self.active_mode = "menu"

            # Per-frame updates & network transitions
            if self.active_mode in ("poker", "blackjack") and self.game_screen is not None:
                self.game_screen.update()

            elif self.active_mode == "mp_lobby" and self.mp_lobby is not None:
                trans = self.mp_lobby.poll_transition()
                if trans and trans.get("action") == "enter_mp_game":
                    self.mp_game = MultiplayerGameScreen(
                        self.WINDOW_WIDTH,
                        self.WINDOW_HEIGHT,
                        client=trans["client"],  # type: ignore[arg-type]
                        server=trans["server"],  # type: ignore[arg-type]
                    )
                    self.active_mode = "mp_game"

            elif self.active_mode == "mp_game" and self.mp_game is not None:
                trans = self.mp_game.update()
                if trans:
                    if trans.get("action") == "back_to_lobby":
                        self.mp_game = None
                        self.active_mode = "mp_lobby"
                    elif trans.get("action") == "disconnected":
                        self._cleanup_mp()
                        self.active_mode = "menu"

            # Draw active screen
            if self.active_mode == "menu":
                self.menu_screen.draw(self.screen, self.fonts, mouse_pos)
            elif self.active_mode in ("poker", "blackjack") and self.game_screen is not None:
                self.game_screen.draw(self.screen, self.fonts, mouse_pos, self.show_debug)
            elif self.active_mode == "mp_lobby" and self.mp_lobby is not None:
                self.mp_lobby.draw(self.screen, self.fonts, mouse_pos)
            elif self.active_mode == "mp_game" and self.mp_game is not None:
                self.mp_game.draw(self.screen, self.fonts, mouse_pos, self.show_debug)

            pygame.display.flip()
            self.clock.tick(self.FPS)

        self._cleanup_mp()
        pygame.quit()
