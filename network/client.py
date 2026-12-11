"""Threaded non-blocking TCP client for Real or Lies Multiplayer."""

from __future__ import annotations

import socket
import threading
from typing import Any, Optional

from network.protocol import recv_packet, send_packet


class GameRoomClient:
    """Connects to a `GameRoomServer` and exposes thread-safe snapshots for the UI."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._sock: Optional[socket.socket] = None
        self._connected = False

        self.player_id: Optional[str] = None
        self.player_name: str = ""
        self.is_host: bool = False
        self.host_ip: str = ""
        self.port: int = 0
        self.lobby_state: Optional[dict[str, Any]] = None
        self.game_state: Optional[dict[str, Any]] = None
        self.last_error: str = ""
        self._state_version: int = 0

    @property
    def connected(self) -> bool:
        with self._lock:
            return self._connected

    @property
    def state_version(self) -> int:
        with self._lock:
            return self._state_version

    def connect(self, host: str, port: int, player_name: str, timeout: float = 4.0) -> tuple[bool, str]:
        """Connect to `host:port` and send JOIN handshake."""
        self.close()
        try:
            sock = socket.create_connection((host.strip(), int(port)), timeout=timeout)
            sock.settimeout(None)
        except OSError as exc:
            msg = f"Không thể kết nối tới {host}:{port} ({exc})"
            with self._lock:
                self.last_error = msg
            return False, msg

        with self._lock:
            self._sock = sock
            self._connected = True
            self.last_error = ""
            self.lobby_state = None
            self.game_state = None
            self.player_name = player_name.strip() or "Người chơi"

        try:
            send_packet(sock, {"type": "join", "name": self.player_name})
        except OSError as exc:
            self.close()
            return False, f"Lỗi gửi yêu cầu vào phòng: {exc}"

        threading.Thread(target=self._recv_loop, args=(sock,), name="MP-ClientRecv", daemon=True).start()
        return True, "Đã kết nối!"

    def close(self) -> None:
        with self._lock:
            self._connected = False
            sock = self._sock
            self._sock = None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    def _recv_loop(self, sock: socket.socket) -> None:
        try:
            while True:
                pkt = recv_packet(sock)
                if pkt is None:
                    break
                self._handle_packet(pkt)
        except (OSError, ValueError):
            pass
        finally:
            with self._lock:
                if self._sock is sock:
                    self._connected = False
                    if not self.last_error:
                        self.last_error = "Đã mất kết nối với máy chủ phòng."
                    self._state_version += 1

    def _handle_packet(self, pkt: dict[str, Any]) -> None:
        msg_type = str(pkt.get("type", ""))
        with self._lock:
            if msg_type == "welcome":
                self.player_id = str(pkt.get("player_id", ""))
                self.player_name = str(pkt.get("name", self.player_name))
                self.is_host = bool(pkt.get("is_host", False))
                self.host_ip = str(pkt.get("host_ip", ""))
                self.port = int(pkt.get("port", 0))
            elif msg_type == "lobby_state":
                self.lobby_state = pkt
                if not pkt.get("in_game", False):
                    self.game_state = None
            elif msg_type == "game_state":
                self.game_state = pkt.get("state")
            elif msg_type == "error":
                self.last_error = str(pkt.get("message", "Lỗi máy chủ."))
            self._state_version += 1

    def snapshot(self) -> dict[str, Any]:
        """Return a thread-safe shallow copy of current client status & latest states."""
        with self._lock:
            return {
                "connected": self._connected,
                "player_id": self.player_id,
                "player_name": self.player_name,
                "is_host": self.is_host,
                "host_ip": self.host_ip,
                "port": self.port,
                "lobby_state": self.lobby_state,
                "game_state": self.game_state,
                "last_error": self.last_error,
                "state_version": self._state_version,
            }

    def _send(self, payload: dict[str, Any]) -> bool:
        with self._lock:
            sock = self._sock
            if not self._connected or sock is None:
                return False
        try:
            send_packet(sock, payload)
            return True
        except OSError:
            self.close()
            return False

    def send_lobby_config(self, mode: str, ai_count: int) -> bool:
        return self._send({"type": "lobby_config", "mode": mode, "ai_count": ai_count})

    def send_start_game(self) -> bool:
        return self._send({"type": "start_game"})

    def send_return_lobby(self) -> bool:
        return self._send({"type": "return_lobby"})

    def send_poker_action(
        self,
        action: str,
        target_bet_to: int = 0,
        decision_time_sec: float = 2.0,
        slider_changes: int = 0,
    ) -> bool:
        return self._send(
            {
                "type": "poker_action",
                "action": action,
                "target_bet_to": int(target_bet_to),
                "decision_time_sec": round(float(decision_time_sec), 3),
                "slider_changes": int(slider_changes),
            }
        )

    def send_bj_wager(
        self,
        amount: int,
        decision_time_sec: float = 2.0,
        slider_changes: int = 0,
    ) -> bool:
        return self._send(
            {
                "type": "bj_wager",
                "amount": int(amount),
                "decision_time_sec": round(float(decision_time_sec), 3),
                "slider_changes": int(slider_changes),
            }
        )

    def send_bj_action(self, action: str, decision_time_sec: float = 2.0) -> bool:
        return self._send(
            {
                "type": "bj_action",
                "action": action,
                "decision_time_sec": round(float(decision_time_sec), 3),
            }
        )

    def send_next_round(self) -> bool:
        return self._send({"type": "next_round"})

    def send_reset_chips(self) -> bool:
        return self._send({"type": "reset_chips"})
