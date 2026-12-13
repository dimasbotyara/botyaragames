"""Global settings and constants."""

import json
import os
import shutil
import sys
from pathlib import Path

import pygame
from platformdirs import user_config_path

CONFIG_DIR = user_config_path("botyaragames", appauthor=False)
SETTINGS_FILE = CONFIG_DIR / "botyaragames_settings.json"
STATS_FILE = CONFIG_DIR / "botyaragames_stats.json"


def _migrate_legacy_file(destination):
    """Copy old data beside the script/executable once, without overwriting it."""
    legacy_dir = (Path(sys.executable).resolve().parent if getattr(sys, "frozen", False)
                  else Path(__file__).resolve().parent)
    legacy = legacy_dir / destination.name
    if not destination.exists() and legacy.is_file() and legacy != destination:
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            # Exclusive creation avoids overwriting a concurrently created file.
            with legacy.open("rb") as source, destination.open("xb") as target:
                shutil.copyfileobj(source, target)
        except FileExistsError:
            pass
        except OSError as exc:
            print(f"Could not migrate {legacy}: {exc}", file=sys.stderr)

# Defaults
DEFAULT_SETTINGS = {
    "language": None,  # None = not chosen yet
    "resolution": None,  # None = auto-detect
    "fullscreen": False,
    "fps": 60,
    "particle_density": 1.0,  # 0.0 - 2.0
    "sound_volume": 0.7,
    "music_volume": 0.5,
}

# Colors - Dark neon theme
COLORS = {
    "bg_dark": (15, 15, 25),
    "bg_medium": (25, 25, 45),
    "bg_light": (35, 35, 60),
    "bg_panel": (30, 30, 55),
    "primary": (0, 200, 255),
    "primary_dark": (0, 120, 180),
    "secondary": (255, 100, 200),
    "accent": (100, 255, 150),
    "warning": (255, 200, 50),
    "danger": (255, 80, 80),
    "text_white": (240, 240, 255),
    "text_gray": (150, 150, 180),
    "text_dark": (80, 80, 110),
    "border": (60, 60, 100),
    "border_light": (80, 80, 130),
    "shadow": (5, 5, 15),
    "transparent_dark": (10, 10, 20, 180),
    "glow_blue": (0, 150, 255, 60),
    "glow_pink": (255, 80, 180, 60),
    "glow_green": (80, 255, 150, 60),
    "x_color": (80, 200, 255),
    "o_color": (255, 100, 180),
    "win_color": (100, 255, 150),
    "grid_color": (60, 60, 120),
}

# Available resolutions
AVAILABLE_RESOLUTIONS = [
    (800, 600),
    (1024, 768),
    (1280, 720),
    (1280, 960),
    (1366, 768),
    (1600, 900),
    (1920, 1080),
]

APP_TITLE = "botyaragames"
APP_VERSION = "0.1.1"


def get_recommended_resolution():
    """Get recommended resolution based on display size."""
    try:
        pygame.display.init()
        info = pygame.display.Info()
        screen_w, screen_h = info.current_w, info.current_h
        # Pick resolution that's ~75% of screen
        target_w = int(screen_w * 0.75)
        target_h = int(screen_h * 0.75)
        best = (800, 600)
        for res in AVAILABLE_RESOLUTIONS:
            if res[0] <= target_w and res[1] <= target_h:
                best = res
        return best
    except Exception:
        return (1024, 768)


def load_settings():
    """Load settings from file."""
    _migrate_legacy_file(SETTINGS_FILE)
    settings = DEFAULT_SETTINGS.copy()
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                settings.update(saved)
        except (json.JSONDecodeError, IOError):
            pass
    if settings["resolution"] is None:
        settings["resolution"] = list(get_recommended_resolution())
    elif isinstance(settings["resolution"], list):
        settings["resolution"] = settings["resolution"]
    return settings


def save_settings(settings):
    """Save settings to file."""
    try:
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2, ensure_ascii=False)
    except OSError as exc:
        print(f"Could not save data: {exc}", file=sys.stderr)


def load_stats():
    """Load statistics from file."""
    _migrate_legacy_file(STATS_FILE)
    if os.path.exists(STATS_FILE):
        try:
            with open(STATS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return {}


def save_stats(stats):
    """Save statistics to file."""
    try:
        STATS_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(STATS_FILE, "w", encoding="utf-8") as f:
            json.dump(stats, f, indent=2, ensure_ascii=False)
    except OSError as exc:
        print(f"Could not save data: {exc}", file=sys.stderr)