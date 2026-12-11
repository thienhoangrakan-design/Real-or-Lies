"""LAN / TCP Online Multiplayer package (pure Python stdlib, UI-agnostic)."""

from network.client import GameRoomClient
from network.protocol import DEFAULT_PORT, get_local_ip
from network.server import GameRoomServer

__all__ = [
    "DEFAULT_PORT",
    "GameRoomClient",
    "GameRoomServer",
    "get_local_ip",
]
