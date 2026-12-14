"""2048 game scene - slide and merge tiles to reach 2048."""

import math
import random

import pygame

from games.base_game import BaseGame
from core.ui import Button, draw_title, get_font
from core.localization import get_text
from core.particles import ParticleSystem
from settings import COLORS, load_stats, save_stats

SIZE = 4
TARGET = 2048
SLIDE_TIME = 0.085
MOVE_COOLDOWN = 0.055

BOARD_BG = (28, 28, 48)
CELL_BG = (40, 40, 66)

TILE_STYLES = {
    2: ((62, 74, 112), (220, 230, 255)),
    4: ((72, 88, 138), (232, 240, 255)),
    8: ((0, 148, 196), (240, 250, 255)),
    16: ((0, 190, 176), (235, 255, 252)),
    32: ((66, 214, 138), (18, 42, 30)),
    64: ((178, 236, 90), (32, 46, 16)),
    128: ((255, 214, 64), (52, 40, 8)),
    256: ((255, 170, 52), (52, 32, 6)),
    512: ((255, 112, 80), (255, 244, 238)),
    1024: ((255, 80, 148), (255, 240, 248)),
    2048: ((172, 104, 255), (250, 244, 255)),
}
HIGH_TILE_STYLE = ((120, 220, 255), (14, 32, 46))


def tile_style(value):
    return TILE_STYLES.get(value, HIGH_TILE_STYLE)


def tile_font_size(cell, value):
    digits = len(str(value))
    factor = {1: 0.42, 2: 0.4, 3: 0.34, 4: 0.28, 5: 0.23}.get(digits, 0.2)
    return max(10, int(cell * factor))


class Tile:
    """One sliding tile with its own animation state."""

    __slots__ = ("value", "row", "col", "from_row", "from_col",
                 "slide", "pop", "dead")

    def __init__(self, value, row, col, pop=0.0):
        self.value = value
        self.row = row
        self.col = col
        self.from_row = row
        self.from_col = col
        self.slide = 1.0
        self.pop = pop
        self.dead = False


class Twenty48Game(BaseGame):
    GAME_ID = "twenty48"

    def __init__(self, engine, mode="local", **kwargs):
        super().__init__(engine, mode, **kwargs)
        self.grid = [[0] * SIZE for _ in range(SIZE)]
        self.tiles = []
        self.score = 0
        self.best = self._load_best()
        self.game_over = False
        self.win_overlay = False
        self.reached_target = False
        self.result_recorded = False
        self.move_cooldown = 0.0

        self.grid_x = 0
        self.grid_y = 0
        self.cell = 0
        self.padding = 0
        self.anim_time = 0.0
        self.particles = ParticleSystem()
        self.buttons = []

    # === Setup ===

    def on_enter(self, **kwargs):
        self._reset_game()
        self._calc_layout()
        self._build_buttons()

    def on_resize(self, w, h):
        self._calc_layout()
        self._build_buttons()

    def _load_best(self):
        try:
            return int(load_stats().get(self.GAME_ID, {}).get("best", 0))
        except (TypeError, ValueError):
            return 0

    def _persist_best(self):
        if self.score <= self.best:
            return
        self.best = self.score
        stats = load_stats()
        entry = stats.setdefault(self.GAME_ID, {"wins": 0, "losses": 0,
                                                "draws": 0})
        entry["best"] = self.best
        save_stats(stats)

    def _reset_game(self):
        self.grid = [[0] * SIZE for _ in range(SIZE)]
        self.tiles = []
        self.score = 0
        self.game_over = False
        self.win_overlay = False
        self.reached_target = False
        self.result_recorded = False
        self.move_cooldown = 0.0
        self._spawn_tile()
        self._spawn_tile()
        self._build_buttons()

    def _spawn_tile(self):
        empty = [(r, c) for r in range(SIZE) for c in range(SIZE)
                 if self.grid[r][c] == 0]
        if not empty:
            return
        row, col = random.choice(empty)
        value = 4 if random.random() < 0.1 else 2
        self.grid[row][col] = value
        self.tiles.append(Tile(value, row, col, pop=1.0))

    def _calc_layout(self):
        w, h = self.engine.screen.get_size()
        top = 150
        bottom = 92
        board_size = max(180, min(w - 140, h - top - bottom, 560))
        self.cell = board_size // SIZE
        board_px = self.cell * SIZE
        self.padding = max(6, self.cell // 12)
        self.grid_x = (w - board_px) // 2
        self.grid_y = top + max(0, (h - top - bottom - board_px) // 2)

    def _build_buttons(self):
        w, h = self.engine.screen.get_size()
        cx = w // 2
        btn_y = h - 66

        self.buttons = []
        if self.win_overlay:
            self.buttons = [
                Button(cx - 250, btn_y, 150, 46,
                       get_text("twenty48_continue", self.lang), font_size=17,
                       hover_color=COLORS["primary_dark"],
                       on_click=self._continue_after_win),
                Button(cx - 85, btn_y, 150, 46,
                       get_text("twenty48_restart", self.lang), font_size=17,
                       color=COLORS["bg_light"],
                       hover_color=(80, 60, 140),
                       on_click=self._new_game),
                Button(cx + 80, btn_y, 150, 46,
                       get_text("back", self.lang), font_size=17,
                       color=COLORS["bg_light"],
                       hover_color=(80, 30, 30),
                       on_click=self.exit_game),
            ]
        elif self.game_over:
            self.buttons = [
                Button(cx - 170, btn_y, 160, 46,
                       get_text("play_again", self.lang), font_size=18,
                       hover_color=COLORS["primary_dark"],
                       on_click=self._new_game),
                Button(cx + 10, btn_y, 160, 46,
                       get_text("back", self.lang), font_size=18,
                       color=COLORS["bg_light"],
                       hover_color=(80, 30, 30),
                       on_click=self.exit_game),
            ]
        else:
            self.buttons = []

    def _new_game(self):
        self._persist_best()
        self._reset_game()

    def _continue_after_win(self):
        self.win_overlay = False
        self._build_buttons()

    def exit_game(self):
        self._persist_best()
        super().exit_game()

    # === Rules ===

    def _has_moves(self):
        for row in range(SIZE):
            for col in range(SIZE):
                if self.grid[row][col] == 0:
                    return True
                if col + 1 < SIZE and self.grid[row][col] == self.grid[row][col + 1]:
                    return True
                if row + 1 < SIZE and self.grid[row][col] == self.grid[row + 1][col]:
                    return True
        return False

    def _move(self, direction):
        if self.game_over or self.win_overlay or self.move_cooldown > 0:
            return
        vectors = {
            "left": (0, -1), "right": (0, 1),
            "up": (-1, 0), "down": (1, 0),
        }
        if direction not in vectors:
            return
        dr, dc = vectors[direction]

        new_grid = [[0] * SIZE for _ in range(SIZE)]
        moves = {}
        merge_dests = set()
        merge_targets = []
        gained = 0
        moved = False

        for line in range(SIZE):
            if dc:
                order = [(line, c) for c in
                         (range(SIZE) if dc < 0 else range(SIZE - 1, -1, -1))]
            else:
                order = [(r, line) for r in
                         (range(SIZE) if dr < 0 else range(SIZE - 1, -1, -1))]

            stones = [(cell, self.grid[cell[0]][cell[1]]) for cell in order
                      if self.grid[cell[0]][cell[1]]]
            index = 0
            out_index = 0
            while index < len(stones):
                if (index + 1 < len(stones)
                        and stones[index][1] == stones[index + 1][1]):
                    dest = order[out_index]
                    value = stones[index][1] * 2
                    moves[stones[index][0]] = dest
                    moves[stones[index + 1][0]] = dest
                    merge_dests.add(dest)
                    merge_targets.append((dest, value))
                    new_grid[dest[0]][dest[1]] = value
                    gained += value
                    moved = True
                    index += 2
                else:
                    dest = order[out_index]
                    moves[stones[index][0]] = dest
                    new_grid[dest[0]][dest[1]] = stones[index][1]
                    if dest != stones[index][0]:
                        moved = True
                    index += 1
                out_index += 1

        if not moved:
            return

        tile_map = {(tile.row, tile.col): tile
                    for tile in self.tiles if not tile.dead}
        for pos, tile in tile_map.items():
            dest = moves.get(pos)
            if dest is None:
                continue
            tile.from_row, tile.from_col = tile.row, tile.col
            tile.row, tile.col = dest
            tile.slide = 0.0
            if dest in merge_dests:
                tile.dead = True
        for dest, value in merge_targets:
            self.tiles.append(Tile(value, dest[0], dest[1], pop=1.0))
            x, y = self._cell_center(dest[0], dest[1])
            self.particles.emit(
                x=x, y=y, color=tile_style(value)[0], count=10,
                speed=100, lifetime=0.45, size=2, glow=True, friction=0.9,
            )

        self.grid = new_grid
        self.score += gained
        self.move_cooldown = MOVE_COOLDOWN
        if self.score > self.best:
            self.best = self.score

        self._spawn_tile()

        top_value = max(max(row) for row in self.grid)
        if top_value >= TARGET and not self.reached_target:
            self.reached_target = True
            self.win_overlay = True
            self._persist_best()
            if not self.result_recorded:
                self.record_result("win")
                self.result_recorded = True
            w, _ = self.engine.screen.get_size()
            self.particles.emit(
                x=w // 2, y=self.grid_y + self.cell * SIZE // 2,
                color=COLORS["win_color"], count=50,
                speed=280, lifetime=1.8, size=5,
                glow=True, gravity=90, friction=0.96,
            )
            self._build_buttons()

        if not self._has_moves() and not self.game_over:
            self.game_over = True
            self._persist_best()
            if not self.result_recorded:
                self.record_result("loss")
                self.result_recorded = True
            self._build_buttons()

    # === Effects ===

    def _cell_center(self, row, col):
        size = self.cell - self.padding * 2
        x = self.grid_x + col * self.cell + self.padding + size // 2
        y = self.grid_y + row * self.cell + self.padding + size // 2
        return x, y

    # === Input ===

    def handle_events(self, events):
        if self.handle_disconnect_events(events):
            return

        key_map = {
            pygame.K_LEFT: "left", pygame.K_a: "left",
            pygame.K_RIGHT: "right", pygame.K_d: "right",
            pygame.K_UP: "up", pygame.K_w: "up",
            pygame.K_DOWN: "down", pygame.K_s: "down",
        }
        for event in events:
            for btn in self.buttons:
                btn.handle_event(event)

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.exit_game()
                    return
                if event.key == pygame.K_r:
                    self._new_game()
                    continue
                if event.key in key_map:
                    if self.win_overlay:
                        self._continue_after_win()
                    self._move(key_map[event.key])

    # === Update ===

    def update(self, dt):
        self.anim_time += dt
        self.move_cooldown = max(0.0, self.move_cooldown - dt)

        for tile in self.tiles:
            if tile.slide < 1.0:
                tile.slide = min(1.0, tile.slide + dt / SLIDE_TIME)
            if tile.pop > 0:
                tile.pop = max(0.0, tile.pop - dt * 4.5)
        self.tiles = [t for t in self.tiles
                      if not (t.dead and t.slide >= 1.0)]

        self.particles.update(dt)
        for btn in self.buttons:
            btn.update(dt)

    # === Drawing ===

    def draw(self, screen):
        w, h = screen.get_size()

        draw_title(screen, get_text("twenty48", self.lang), y=12, font_size=32)
        self._draw_hud(screen)
        self._draw_board(screen)
        self.particles.draw(screen)

        if self.win_overlay:
            self._draw_win_overlay(screen)
        elif self.game_over:
            self._draw_game_over(screen)

        if not self.game_over and not self.win_overlay:
            hint = get_font(14).render(
                get_text("twenty48_controls", self.lang), True,
                COLORS["text_dark"])
            screen.blit(hint, (w // 2 - hint.get_width() // 2, h - 26))

        for btn in self.buttons:
            btn.draw(screen)

        self.draw_disconnect_overlay(screen)

    def _draw_hud(self, screen):
        w, _ = screen.get_size()
        font_label = get_font(14)
        font_value = get_font(26, bold=True)

        score_label = font_label.render(
            get_text("twenty48_score", self.lang).upper(), True,
            COLORS["text_gray"])
        score_val = font_value.render(str(self.score), True, COLORS["text_white"])
        best_label = font_label.render(
            get_text("twenty48_best", self.lang).upper(), True,
            COLORS["text_gray"])
        best_val = font_value.render(str(self.best), True, COLORS["warning"])

        x = self.grid_x
        screen.blit(score_label, (x, 74))
        screen.blit(score_val, (x, 90))

        screen.blit(best_label, (x + 150, 74))
        screen.blit(best_val, (x + 150, 90))

        if self.reached_target:
            badge = get_font(18, bold=True).render("2048!", True,
                                                   COLORS["win_color"])
            screen.blit(badge, (self.grid_x + self.cell * SIZE
                                - badge.get_width(), 92))

    def _draw_board(self, screen):
        board_px = self.cell * SIZE
        panel = pygame.Rect(self.grid_x - 8, self.grid_y - 8,
                            board_px + 16, board_px + 16)
        pygame.draw.rect(screen, BOARD_BG, panel, border_radius=14)
        pygame.draw.rect(screen, COLORS["border"], panel, 2, border_radius=14)

        for row in range(SIZE):
            for col in range(SIZE):
                rect = pygame.Rect(
                    self.grid_x + col * self.cell + self.padding,
                    self.grid_y + row * self.cell + self.padding,
                    self.cell - self.padding * 2,
                    self.cell - self.padding * 2)
                pygame.draw.rect(screen, CELL_BG, rect, border_radius=8)

        # Dead (merged) tiles slide first so live tiles draw on top.
        for tile in [t for t in self.tiles if t.dead]:
            self._draw_tile(screen, tile)
        for tile in [t for t in self.tiles if not t.dead]:
            self._draw_tile(screen, tile)

    def _draw_tile(self, screen, tile):
        if tile.slide < 1.0:
            ease = 1 - (1 - tile.slide) ** 3
            row = tile.from_row + (tile.row - tile.from_row) * ease
            col = tile.from_col + (tile.col - tile.from_col) * ease
        else:
            row, col = tile.row, tile.col

        size = self.cell - self.padding * 2
        x = int(self.grid_x + col * self.cell + self.padding)
        y = int(self.grid_y + row * self.cell + self.padding)

        scale = 1.0 + 0.18 * tile.pop
        draw_size = max(4, int(size * scale))
        rect = pygame.Rect(0, 0, draw_size, draw_size)
        rect.center = (x + size // 2, y + size // 2)

        base, text_color = tile_style(tile.value)

        if tile.value >= 128:
            glow = pygame.Surface((draw_size + 16, draw_size + 16),
                                  pygame.SRCALPHA)
            pygame.draw.rect(glow, (*base, 40), glow.get_rect(),
                             border_radius=12)
            screen.blit(glow, (rect.x - 8, rect.y - 8))

        pygame.draw.rect(screen, base, rect, border_radius=8)
        pygame.draw.rect(screen, tuple(min(255, c + 40) for c in base),
                         rect, 2, border_radius=8)

        font = get_font(min(tile_font_size(size, tile.value),
                            int(draw_size * 0.6)), bold=True)
        text = font.render(str(tile.value), True, text_color)
        screen.blit(text, (rect.centerx - text.get_width() // 2,
                           rect.centery - text.get_height() // 2))

    def _draw_win_overlay(self, screen):
        w, h = screen.get_size()
        overlay = pygame.Surface((w, h), pygame.SRCALPHA)
        overlay.fill((*COLORS["bg_dark"], 185))
        screen.blit(overlay, (0, 0))

        pulse = 1.0 + 0.04 * math.sin(self.anim_time * 4)
        title = get_font(int(58 * pulse), bold=True).render(
            "2048!", True, COLORS["win_color"])
        screen.blit(title, (w // 2 - title.get_width() // 2, h // 2 - 100))

        text = get_font(24).render(get_text("twenty48_reached", self.lang),
                                   True, COLORS["text_white"])
        screen.blit(text, (w // 2 - text.get_width() // 2, h // 2 - 20))

        score = get_font(20).render(
            f"{get_text('twenty48_score', self.lang)}: {self.score}",
            True, COLORS["text_gray"])
        screen.blit(score, (w // 2 - score.get_width() // 2, h // 2 + 20))

    def _draw_game_over(self, screen):
        w, h = screen.get_size()
        overlay = pygame.Surface((w, h), pygame.SRCALPHA)
        overlay.fill((*COLORS["bg_dark"], 175))
        screen.blit(overlay, (0, 0))

        title = get_font(40, bold=True).render(
            get_text("twenty48_no_moves", self.lang), True, COLORS["danger"])
        screen.blit(title, (w // 2 - title.get_width() // 2, h // 2 - 90))

        score = get_font(24).render(
            f"{get_text('twenty48_score', self.lang)}: {self.score}",
            True, COLORS["text_white"])
        screen.blit(score, (w // 2 - score.get_width() // 2, h // 2 - 20))
