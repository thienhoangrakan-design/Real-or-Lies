# Real or Lies — 2D Poker & Blackjack with Psychological AI & LAN Multiplayer

A Python + `pygame-ce` 2D card game featuring **Texas Hold'em Poker** and **Blackjack (21)**, built around a custom **Real or Lies** behavioral profiler and an authoritative TCP multiplayer server.

## Key Features

- **Two Game Modes:** Texas Hold'em Poker & Blackjack (21) with complete rules and unit-tested game engines.
- **Real or Lies Psychological Profiler (`core/profiler.py`):** Tracks player betting spikes, decision time hesitation, slider adjustments, and showdown history to classify actions as `NEUTRAL` (Gray), `SUSPICIOUS` (Yellow), `LIES` / Bluff (Red), or `REAL` / Strong hand (Blue). Press `[Tab]` in-game to toggle the Debug HUD.
- **Offline vs AI (`core/ai_agents.py`):** Play against 1–4 AI opponents that adapt decisions using live psychological assessments.
- **Authoritative LAN / IP Multiplayer (`network/`):** Host a room for up to 5 seats (combining human players and AI bots). The server enforces rules and keeps opponents' face-down hole cards private from other clients.

## Project Structure

- `core/` — UI-agnostic engines (`poker_engine.py`, `blackjack_engine.py`, `deck.py`, `chips.py`, `profiler.py`, `ai_agents.py`)
- `network/` — TCP protocol, authoritative `GameRoomServer`, and client networking (`server.py`, `client.py`, `protocol.py`)
- `ui/` — `pygame-ce` screens, custom widgets, table view, and theme
- `tests/` — Automated `pytest` suite (`test_poker_engine.py`, `test_blackjack_engine.py`, `test_deck_and_chips.py`, `test_profiler_and_ai.py`, `test_multiplayer.py`)
- `HUONG_DAN_CHOI.txt` — Detailed Vietnamese player & LAN/VPN setup guide

## Quick Start

```powershell
pip install -r requirements.txt
python main.py
```

## Run Tests

```powershell
pytest tests -v
```
