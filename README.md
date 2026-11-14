# 🕹️ botyaragames

Mini-games hub on Pygame: four classics — **Connect Four**, **Pong**, **Reaction**, **Tic-Tac-Toe** — in a single launcher.

## Features

- 4 games auto-discovered through a pluggable **game registry**
- Three modes per game: **local**, **vs bot**, **over LAN** (TCP)
- Shared engine: scenes, particles, UI, networking, EN/RU localization
- Pure Pygame, zero engine bloat

## Quick start

```bash
pip install pygame
python main.py
```

## Adding a game

Create a folder under `games/`, register it via `register_game(...)` from `games/registry.py` — the hub picks it up automatically, including local/bot/network flags.
