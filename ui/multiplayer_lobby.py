"""Multiplayer Lobby screen (Host Room / Join Room via LAN or IP:Port)."""

from __future__ import annotations

from typing import Optional

import pygame

from network.client import GameRoomClient
from network.protocol import DEFAULT_PORT, get_local_ip
from network.server import GameRoomServer
from ui.theme import Colors, FontManager
from ui.widgets import Button, TextInput


class MultiplayerLobbyScreen:
    """Allows players to Host a room or Join a friend's room over TCP/IP."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.tab: str = "host"  # "host" | "join"
        self.selected_mode: str = "poker"
        self.selected_ai_count: int = 1
        self.local_ip: str = get_local_ip()

        self.server: Optional[GameRoomServer] = None
        self.client: Optional[GameRoomClient] = None
        self.status_msg: str = ""
        self.is_error: bool = False

        self._build_layout()

    def _build_layout(self) -> None:
        cx = self.width // 2

        self.btn_back = Button(pygame.Rect(24, 16, 124, 36), "← Về Menu", font_size=14, radius=8)

        # Setup tabs
        self.btn_tab_host = Button(pygame.Rect(cx - 260, 126, 250, 44), "Tạo phòng (Host)", font_size=16, radius=10)
        self.btn_tab_join = Button(pygame.Rect(cx + 10, 126, 250, 44), "Vào phòng (Join)", font_size=16, radius=10)

        # Inputs
        self.inp_name = TextInput(pygame.Rect(cx - 260, 224, 310, 42), "Tên người chơi", "Player", max_len=18)
        self.inp_port = TextInput(
            pygame.Rect(cx + 70, 224, 190, 42), "Cổng (Port)", str(DEFAULT_PORT), max_len=5, numeric_only=True
        )
        self.inp_ip = TextInput(
            pygame.Rect(cx - 260, 314, 520, 42), "Địa chỉ IP phòng (LAN / Radmin / ZeroTier)", "127.0.0.1", max_len=45, ip_chars_only=True
        )

        # Host config controls (shared between setup and room lobby)
        self.btn_mode_poker = Button(pygame.Rect(cx - 260, 316, 250, 44), "Texas Hold'em Poker", font_size=15, radius=9)
        self.btn_mode_bj = Button(pygame.Rect(cx + 10, 316, 250, 44), "Blackjack (21)", font_size=15, radius=9)

        self.ai_buttons: list[Button] = []
        for i in range(5):
            self.ai_buttons.append(
                Button(pygame.Rect(cx - 260 + i * 106, 404, 96, 40), f"{i} AI", font_size=14, radius=8)
            )

        self.btn_primary_action = Button(
            pygame.Rect(cx - 170, 488, 340, 52),
            "Mở phòng ngay",
            bg=Colors.BTN_PRIMARY,
            hover_bg=Colors.BTN_PRIMARY_HOVER,
            font_size=18,
            radius=11,
        )

        # In-room lobby buttons
        self.btn_room_poker = Button(pygame.Rect(cx + 30, 290, 220, 40), "Poker", font_size=15, radius=9)
        self.btn_room_bj = Button(pygame.Rect(cx + 262, 290, 220, 40), "Blackjack", font_size=15, radius=9)
        self.room_ai_buttons: list[Button] = [
            Button(pygame.Rect(cx + 30 + i * 92, 376, 82, 38), f"{i} AI", font_size=14, radius=8)
            for i in range(5)
        ]
        self.btn_start_match = Button(
            pygame.Rect(cx + 30, 462, 452, 52),
            "Bắt đầu ván chơi",
            bg=Colors.BTN_PRIMARY,
            hover_bg=Colors.BTN_PRIMARY_HOVER,
            font_size=18,
            radius=11,
        )
        self.btn_leave_room = Button(
            pygame.Rect(cx - 480, 566, 200, 42),
            "Rời phòng",
            bg=Colors.BTN_DANGER,
            hover_bg=Colors.BTN_DANGER_HOVER,
            font_size=15,
            radius=9,
        )

    def shutdown_network(self) -> None:
        if self.client is not None:
            self.client.close()
            self.client = None
        if self.server is not None:
            self.server.stop()
            self.server = None

    def _start_host_room(self) -> None:
        self.shutdown_network()
        port = int(self.inp_port.text or DEFAULT_PORT)
        port = max(1024, min(65535, port))
        player_name = self.inp_name.text.strip() or "Chủ phòng"

        server = GameRoomServer(
            host="0.0.0.0",
            port=port,
            game_mode=self.selected_mode,
            ai_count=self.selected_ai_count,
        )
        try:
            bound_port = server.start()
        except OSError as exc:
            self.status_msg = f"Không thể mở cổng {port}: {exc}"
            self.is_error = True
            return

        client = GameRoomClient()
        ok, msg = client.connect("127.0.0.1", bound_port, player_name)
        if not ok:
            server.stop()
            self.status_msg = msg
            self.is_error = True
            return

        self.server = server
        self.client = client
        self.local_ip = server.local_ip
        self.status_msg = f"Đã mở phòng trên cổng {bound_port}!"
        self.is_error = False

    def _join_room(self) -> None:
        self.shutdown_network()
        host = self.inp_ip.text.strip() or "127.0.0.1"
        port = int(self.inp_port.text or DEFAULT_PORT)
        player_name = self.inp_name.text.strip() or "Khách"

        client = GameRoomClient()
        ok, msg = client.connect(host, port, player_name)
        if not ok:
            self.status_msg = msg
            self.is_error = True
            return

        self.client = client
        self.status_msg = "Đã vào phòng thành công!"
        self.is_error = False

    def poll_transition(self) -> Optional[dict[str, object]]:
        """Check if server transitioned room into active game."""
        if self.client is None:
            return None
        snap = self.client.snapshot()
        if snap["last_error"]:
            self.status_msg = str(snap["last_error"])
            self.is_error = True
        if snap["game_state"] is not None:
            return {"action": "enter_mp_game", "client": self.client, "server": self.server}
        return None

    def handle_event(self, event: pygame.event.Event) -> Optional[dict[str, object]]:
        if self.btn_back.handle_event(event):
            self.shutdown_network()
            return {"action": "menu"}

        is_connected = self.client is not None and self.client.connected

        if not is_connected:
            self.inp_name.handle_event(event)
            self.inp_port.handle_event(event)
            if self.tab == "join":
                self.inp_ip.handle_event(event)

            if self.btn_tab_host.handle_event(event):
                self.tab = "host"
                self.status_msg = ""
            elif self.btn_tab_join.handle_event(event):
                self.tab = "join"
                self.status_msg = ""

            if self.tab == "host":
                if self.btn_mode_poker.handle_event(event):
                    self.selected_mode = "poker"
                elif self.btn_mode_bj.handle_event(event):
                    self.selected_mode = "blackjack"
                for i, btn in enumerate(self.ai_buttons):
                    if btn.handle_event(event):
                        self.selected_ai_count = i
                if self.btn_primary_action.handle_event(event):
                    self._start_host_room()
            else:
                if self.btn_primary_action.handle_event(event):
                    self._join_room()
            return None

        # Connected in Room Lobby
        assert self.client is not None
        snap = self.client.snapshot()
        lobby = snap["lobby_state"] or {}
        is_host = bool(snap["is_host"])

        if self.btn_leave_room.handle_event(event):
            self.shutdown_network()
            self.status_msg = "Đã rời khỏi phòng."
            self.is_error = False
            return None

        if is_host:
            cur_mode = str(lobby.get("mode", self.selected_mode))
            cur_ai = int(lobby.get("ai_count", self.selected_ai_count))
            if self.btn_room_poker.handle_event(event):
                self.client.send_lobby_config("poker", cur_ai)
            elif self.btn_room_bj.handle_event(event):
                self.client.send_lobby_config("blackjack", cur_ai)
            for i, btn in enumerate(self.room_ai_buttons):
                if btn.handle_event(event):
                    self.client.send_lobby_config(cur_mode, i)
            if self.btn_start_match.handle_event(event):
                self.status_msg = ""
                self.client.send_start_game()

        return None

    def draw(self, surface: pygame.Surface, fonts: FontManager, mouse_pos: tuple[int, int]) -> None:
        surface.fill(Colors.BG_DARK)
        ticks = pygame.time.get_ticks()
        cx = self.width // 2

        # Top header bar
        pygame.draw.rect(surface, Colors.BG_PANEL, pygame.Rect(0, 0, self.width, 64))
        pygame.draw.line(surface, Colors.BORDER_SUBTLE, (0, 64), (self.width, 64), 1)
        self.btn_back.draw(surface, fonts, mouse_pos)

        title = fonts.get(22, bold=True).render("CHƠI MULTIPLAYER (LAN / INTERNET IP)", True, Colors.TEXT_GOLD)
        surface.blit(title, title.get_rect(centerx=cx, centery=32))

        is_connected = self.client is not None and self.client.connected
        if not is_connected:
            self._draw_setup(surface, fonts, mouse_pos, ticks)
        else:
            self._draw_room_lobby(surface, fonts, mouse_pos)

        if self.status_msg:
            col = Colors.RING_LIES if self.is_error else Colors.TEXT_GOLD
            st = fonts.get(14, bold=True).render(self.status_msg, True, col)
            surface.blit(st, st.get_rect(centerx=cx, top=self.height - 62))

    def _draw_setup(
        self,
        surface: pygame.Surface,
        fonts: FontManager,
        mouse_pos: tuple[int, int],
        ticks: int,
    ) -> None:
        cx = self.width // 2
        card = pygame.Rect(cx - 300, 102, 600, 480)
        pygame.draw.rect(surface, Colors.BG_PANEL, card, border_radius=16)
        pygame.draw.rect(surface, Colors.BORDER_SUBTLE, card, width=1, border_radius=16)

        self.btn_tab_host.bg = Colors.BTN_ACCENT if self.tab == "host" else Colors.BG_PANEL_ALT
        self.btn_tab_join.bg = Colors.BTN_ACCENT if self.tab == "join" else Colors.BG_PANEL_ALT
        self.btn_tab_host.draw(surface, fonts, mouse_pos)
        self.btn_tab_join.draw(surface, fonts, mouse_pos)

        self.inp_name.draw(surface, fonts, ticks)
        self.inp_port.draw(surface, fonts, ticks)

        if self.tab == "host":
            lbl_mode = fonts.get(13, bold=True).render("Chế độ chơi", True, Colors.TEXT_SECONDARY)
            surface.blit(lbl_mode, (cx - 260, 292))
            self.btn_mode_poker.bg = Colors.BTN_PRIMARY if self.selected_mode == "poker" else Colors.BG_PANEL_ALT
            self.btn_mode_bj.bg = Colors.BTN_PRIMARY if self.selected_mode == "blackjack" else Colors.BG_PANEL_ALT
            self.btn_mode_poker.draw(surface, fonts, mouse_pos)
            self.btn_mode_bj.draw(surface, fonts, mouse_pos)

            lbl_ai = fonts.get(13, bold=True).render("Số AI bổ sung vào bàn (tối đa 5 ghế)", True, Colors.TEXT_SECONDARY)
            surface.blit(lbl_ai, (cx - 260, 380))
            for i, btn in enumerate(self.ai_buttons):
                btn.bg = Colors.BTN_ACCENT if self.selected_ai_count == i else Colors.BG_PANEL_ALT
                btn.draw(surface, fonts, mouse_pos)

            self.btn_primary_action.label = "Mở phòng ngay (Host)"
            self.btn_primary_action.draw(surface, fonts, mouse_pos)

            tip = fonts.get(13, bold=False).render(
                f"IP LAN máy bạn: {self.local_ip}  •  Gửi IP & Port này cho bạn bè nhập để vào phòng",
                True,
                Colors.TEXT_MUTED,
            )
            surface.blit(tip, tip.get_rect(centerx=cx, top=554))
        else:
            self.inp_ip.draw(surface, fonts, ticks)
            self.btn_primary_action.label = "Kết nối vào phòng (Join)"
            self.btn_primary_action.draw(surface, fonts, mouse_pos)

            tip = fonts.get(13, bold=False).render(
                "Cùng Wi-Fi/LAN: nhập IP LAN của Chủ phòng. Chơi xa qua mạng: dùng IP Radmin VPN / ZeroTier.",
                True,
                Colors.TEXT_MUTED,
            )
            surface.blit(tip, tip.get_rect(centerx=cx, top=554))

    def _draw_room_lobby(self, surface: pygame.Surface, fonts: FontManager, mouse_pos: tuple[int, int]) -> None:
        assert self.client is not None
        snap = self.client.snapshot()
        lobby = snap["lobby_state"] or {}
        players = lobby.get("players", [])
        is_host = bool(snap["is_host"])
        mode = str(lobby.get("mode", self.selected_mode))
        ai_count = int(lobby.get("ai_count", self.selected_ai_count))
        host_ip = str(lobby.get("host_ip", self.local_ip))
        port = int(lobby.get("port", snap["port"] or DEFAULT_PORT))

        cx = self.width // 2

        # Room address banner
        addr_box = pygame.Rect(cx - 480, 96, 960, 74)
        pygame.draw.rect(surface, (20, 44, 34), addr_box, border_radius=12)
        pygame.draw.rect(surface, Colors.TABLE_LINE, addr_box, width=2, border_radius=12)

        addr_title = fonts.get(20, bold=True).render(f"ĐỊA CHỈ PHÒNG:  {host_ip} : {port}", True, Colors.TEXT_GOLD)
        addr_sub = fonts.get(13, bold=False).render(
            "Gửi địa chỉ IP và Port này cho bạn bè (mở bản Portable -> Chơi Multiplayer -> Vào phòng)",
            True,
            Colors.TEXT_SECONDARY,
        )
        surface.blit(addr_title, addr_title.get_rect(centerx=cx, top=addr_box.top + 12))
        surface.blit(addr_sub, addr_sub.get_rect(centerx=cx, top=addr_box.top + 44))

        # Left column: Players in room
        left_panel = pygame.Rect(cx - 480, 196, 470, 350)
        pygame.draw.rect(surface, Colors.BG_PANEL, left_panel, border_radius=14)
        pygame.draw.rect(surface, Colors.BORDER_SUBTLE, left_panel, width=1, border_radius=14)

        p_hdr = fonts.get(16, bold=True).render(
            f"NGƯỜI CHƠI TRONG PHÒNG ({len(players)} người + {ai_count} AI / 5 ghế)",
            True,
            Colors.TEXT_PRIMARY,
        )
        surface.blit(p_hdr, (left_panel.left + 20, left_panel.top + 18))

        y = left_panel.top + 60
        for pl in players:
            row = pygame.Rect(left_panel.left + 20, y, left_panel.width - 40, 42)
            is_me = pl["player_id"] == snap["player_id"]
            pygame.draw.rect(surface, (30, 50, 68) if is_me else Colors.BG_PANEL_ALT, row, border_radius=8)
            tag = " [Chủ phòng]" if pl.get("is_host") else ""
            me_tag = " (Bạn)" if is_me else ""
            txt = fonts.get(15, bold=is_me).render(f"• {pl['name']}{me_tag}{tag}", True, Colors.TEXT_PRIMARY)
            surface.blit(txt, txt.get_rect(midleft=(row.left + 14, row.centery)))
            y += 50

        for idx in range(ai_count):
            row = pygame.Rect(left_panel.left + 20, y, left_panel.width - 40, 42)
            pygame.draw.rect(surface, (28, 34, 44), row, border_radius=8)
            txt = fonts.get(14, bold=False).render(f"• AI Bot #{idx + 1} (Tự động điền ghế)", True, Colors.TEXT_MUTED)
            surface.blit(txt, txt.get_rect(midleft=(row.left + 14, row.centery)))
            y += 50

        # Right column: Room settings
        right_panel = pygame.Rect(cx + 10, 196, 470, 350)
        pygame.draw.rect(surface, Colors.BG_PANEL, right_panel, border_radius=14)
        pygame.draw.rect(surface, Colors.BORDER_SUBTLE, right_panel, width=1, border_radius=14)

        c_hdr = fonts.get(16, bold=True).render("CÀI ĐẶT BÀN CHƠI", True, Colors.TEXT_PRIMARY)
        surface.blit(c_hdr, (right_panel.left + 20, right_panel.top + 18))

        mode_vi = "Texas Hold'em Poker" if mode == "poker" else "Blackjack (21)"
        m_lbl = fonts.get(14, bold=True).render(f"Chế độ hiện tại: {mode_vi}", True, Colors.TEXT_GOLD)
        surface.blit(m_lbl, (right_panel.left + 20, right_panel.top + 56))

        if is_host:
            self.btn_room_poker.bg = Colors.BTN_PRIMARY if mode == "poker" else Colors.BG_PANEL_ALT
            self.btn_room_bj.bg = Colors.BTN_PRIMARY if mode == "blackjack" else Colors.BG_PANEL_ALT
            self.btn_room_poker.draw(surface, fonts, mouse_pos)
            self.btn_room_bj.draw(surface, fonts, mouse_pos)

            ai_lbl = fonts.get(14, bold=True).render("Số AI Bot bổ sung:", True, Colors.TEXT_SECONDARY)
            surface.blit(ai_lbl, (right_panel.left + 20, right_panel.top + 150))
            max_ai = max(0, 5 - len(players))
            for i, btn in enumerate(self.room_ai_buttons):
                btn.enabled = i <= max_ai
                btn.bg = Colors.BTN_ACCENT if ai_count == i else Colors.BG_PANEL_ALT
                btn.draw(surface, fonts, mouse_pos)

            self.btn_start_match.enabled = (len(players) + ai_count) >= (2 if mode == "poker" else 1)
            self.btn_start_match.draw(surface, fonts, mouse_pos)
        else:
            wait = fonts.get(16, bold=False).render("Đang chờ Chủ phòng bắt đầu ván chơi...", True, Colors.TEXT_SECONDARY)
            surface.blit(wait, wait.get_rect(center=(right_panel.centerx, right_panel.centery + 20)))

        self.btn_leave_room.draw(surface, fonts, mouse_pos)
