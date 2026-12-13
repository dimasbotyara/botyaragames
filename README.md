# 🕹️ botyaragames

Mini-games hub on Pygame: **Connect Four**, **Pong**, **Reaction**, **Tic-Tac-Toe**, **Snake** and **Memory** in one launcher, with local, bot and LAN modes.

## Networking

LAN games run over [Socket.IO](https://python-socketio.readthedocs.io/) (WebSocket with automatic polling fallback) on a local TCP port (5555 by default): JSON messages, app-level ping display, automatic reconnection with a 30-second grace window and a full state resync after every reconnect. Hosted games announce themselves with a UDP broadcast beacon (port 5556), so the join screen automatically lists games on your local network — no IP typing needed (manual entry still works as a fallback).

## Run from source

Python 3.11 is used in CI. Create a virtual environment, then:

```bash
python -m pip install -r requirements.txt
python main.py
```

## Releases

Download the archive for your operating system from GitHub Releases, extract it completely and run `botyaragames` (or `botyaragames.exe` on Windows). Linux builds target x86-64, Windows builds x86-64, and macOS builds Apple Silicon. Linux may require a graphical desktop and compatible system libraries; macOS may require approving an unsigned app in Privacy & Security.

A push of a `v*` Git tag builds all three platforms and publishes the archives to the corresponding GitHub Release. PRs also build and smoke-test the packages without publishing. To make a new release, tag the desired commit (for example `v0.1.0`) and push that tag; the workflow needs Actions enabled and permission to write repository contents. A manually published GitHub Release also triggers the build.

## Data and resources

Settings and statistics are stored in the OS user configuration directory: typically `~/.config/botyaragames` on Linux (or `$XDG_CONFIG_HOME/botyaragames`), `~/Library/Application Support/botyaragames` on macOS, and `%LOCALAPPDATA%`/`%APPDATA%` under `botyaragames` on Windows (as determined by platformdirs). On first load, existing JSON files next to the source script or packaged executable are copied there if no new file exists; originals are left untouched. If moving from an older installation, leave the old files next to the new executable for the first run, or copy them into the configuration folder yourself.

There are currently no external image, audio or font assets: visuals are drawn with Pygame, text uses system fonts with Pygame's fallback, and localization is Python code. The build collects the game modules and Pygame's bundled dependencies; no working-directory-relative resources are needed. System fonts and emoji coverage vary by OS.

## Adding a game

Create a folder under `games/`, register it via `register_game(...)` from `games/registry.py`, and import it in `games/__init__.py`. Include any new assets in the PyInstaller build and resolve them relative to the module/bundle rather than the working directory.
