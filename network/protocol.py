"""Length-prefixed JSON TCP framing protocol for Real or Lies Multiplayer."""

from __future__ import annotations

import json
import socket
import struct
from typing import Any, Optional

DEFAULT_PORT = 5555
MAX_PACKET_BYTES = 1024 * 1024  # 1 MiB safety limit
_HEADER_STRUCT = struct.Struct("!I")


def get_local_ip() -> str:
    """Detect local LAN IPv4 address for easy sharing with friends."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(0.3)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip:
            return ip
    except OSError:
        pass
    return "127.0.0.1"


def send_packet(sock: socket.socket, payload: dict[str, Any]) -> None:
    """Serialize `payload` as UTF-8 JSON with a 4-byte big-endian length header."""
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if len(raw) > MAX_PACKET_BYTES:
        raise ValueError("Packet exceeds maximum allowed size")
    sock.sendall(_HEADER_STRUCT.pack(len(raw)) + raw)


def _recv_exact(sock: socket.socket, size: int) -> Optional[bytes]:
    chunks = bytearray()
    while len(chunks) < size:
        try:
            chunk = sock.recv(size - len(chunks))
        except OSError:
            return None
        if not chunk:
            return None
        chunks.extend(chunk)
    return bytes(chunks)


def recv_packet(sock: socket.socket) -> Optional[dict[str, Any]]:
    """Read one framed JSON packet from `sock`. Returns None on EOF/disconnect."""
    header = _recv_exact(sock, _HEADER_STRUCT.size)
    if header is None:
        return None
    (length,) = _HEADER_STRUCT.unpack(header)
    if length == 0 or length > MAX_PACKET_BYTES:
        raise ValueError(f"Invalid packet length: {length}")
    body = _recv_exact(sock, length)
    if body is None:
        return None
    data = json.loads(body.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Packet payload must be a JSON object")
    return data
