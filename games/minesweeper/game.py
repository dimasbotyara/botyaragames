"""Minesweeper game scene - clear the field, flag the mines."""

import math
import random

import pygame

from games.base_game import BaseGame
from core.ui import Button, draw_title, get_font
from core.localization import get_text
from core.particles import ParticleSystem
from settings import COLORS

CONFIGS = {
    "easy": (9, 9, 10),
    "medium": (12, 12, 22),
    "hard": (16, 16, 40),
}

NUMBER_COLORS = {
    1: (90, 190, 255),
    2: (100, 235, 150),
    3: (255, 120, 130),
    4: (190, 130, 255),
    5: (255, 200, 90),
    6: (110, 230, 220),
    7: (230, 230, 240),
    8: (160, 160, 190),
}

NEIGHBORS = ((-1, -1), (-1, 0), (-1, 1), (0, -1),
             (0, 1), (1, -1), (1, 0), (1, 1))


class MinesweeperGame(BaseGame):
    GAME_ID = "minesweeper"

    def __init__(self, engine, mode="local", **kwargs):
        super().__init__(engine, mode, **kwargs)
        self.difficulty = kwargs.get("difficulty", "medium")
        self.rows, self.cols, self.mines = CONFIGS.get(
            self.difficulty, CONFIGS["medium"])

        self.mine = []
        self.counts = []
        self.revealed = []
        self.flagged = []
        self.generated = False
        self.game_over = False
        self.won = False
        self.exploded = None
        self.flags_used = 0
        self.revealed_count = 0
        self.elapsed = 0.0
        self.hover_cell = None

        self.grid_x = 0
        self.grid_y = 0
        self.cell = 24
        self.anim_time = 0.0
        self.particles = ParticleSystem()
        self.buttons = []

        self._reset_game()

    # === Setup ===

    def on_enter(self, **kwargs):
        self._calc_layout()
        self._reset_game()

    def on_resize(self, w, h):
        self._calc_layout()
        self._build_buttons()

    def _calc_layout(self):
        w, h = self.engine.screen.get_size()
        top = 132
        bottom = 122
        self.cell = max(14, min((w - 80) // self.cols,
                                (h - top - bottom) // self.rows, 42))
        grid_w = self.cell * self.cols
        grid_h = self.cell * self.rows
        self.grid_x = (w - grid_w) // 2
        self.grid_y = top + max(0, (h - top - bottom - grid_h) // 2)

    def _build_buttons(self):
        w, h = self.engine.screen.get_size()
        cx = w // 2
        self.buttons = [
            Button(cx - 170, h - 62, 160, 44,
                   get_text("minesweeper_new_game", self.lang), font_size=16,
                   hover_color=COLORS["primary_dark"],
                   on_click=self._reset_game),
            Button(cx + 10, h - 62, 160, 44,
                   get_text("back", self.lang), font_size=18,
                   color=COLORS["bg_light"],
                   hover_color=(80, 30, 30),
                   on_click=self.exit_game),
        ]

    def _reset_game(self):
        self.mine = [[False] * self.cols for _ in range(self.rows)]
        self.counts = [[0] * self.cols for _ in range(self.rows)]
        self.revealed = [[False] * self.cols for _ in range(self.rows)]
        self.flagged = [[False] * self.cols for _ in range(self.rows)]
        self.generated = False
        self.game_over = False
        self.won = False
        self.exploded = None
        self.flags_used = 0
        self.revealed_count = 0
        self.elapsed = 0.0
        self.hover_cell = None
        self._build_buttons()

    def _generate(self, safe_row, safe_col):
        """Place mines, keeping the first clicked cell and its neighbours safe."""
        safe = set()
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                rr, cc = safe_row + dr, safe_col + dc
                if 0 <= rr < self.rows and 0 <= cc < self.cols:
                    safe.add((rr, cc))

        candidates = [(r, c) for r in range(self.rows)
                      for c in range(self.cols) if (r, c) not in safe]
        mine_count = min(self.mines, len(candidates))
        for row, col in random.sample(candidates, mine_count):
            self.mine[row][col] = True

        for row in range(self.rows):
            for col in range(self.cols):
                if self.mine[row][col]:
                    continue
                self.counts[row][col] = sum(
                    1 for dr, dc in NEIGHBORS
                    if 0 <= row + dr < self.rows
                    and 0 <= col + dc < self.cols
                    and self.mine[row + dr][col + dc])
        self.generated = True

    # === Rules ===

    def _neighbors(self, row, col):
        for dr, dc in NEIGHBORS:
            rr, cc = row + dr, col + dc
            if 0 <= rr < self.rows and 0 <= cc < self.cols:
                yield rr, cc

    def _reveal(self, row, col):
        if self.game_over or not (0 <= row < self.rows
                                  and 0 <= col < self.cols):
            return
        if self.revealed[row][col] or self.flagged[row][col]:
            return

        if not self.generated:
            self._generate(row, col)

        if self.mine[row][col]:
            self.exploded = (row, col)
            self.game_over = True
            self.revealed[row][col] = True
            self._explosion_effect(row, col)
            self.record_result("loss")
            return

        stack = [(row, col)]
        while stack:
            r, c = stack.pop()
            if self.revealed[r][c] or self.flagged[r][c]:
                continue
            self.revealed[r][c] = True
            self.revealed_count += 1
            if self.counts[r][c] == 0:
                for rr, cc in self._neighbors(r, c):
                    if not self.revealed[rr][cc] and not self.flagged[rr][cc]:
                        stack.append((rr, cc))

        if self.revealed_count >= self.rows * self.cols - self.mines:
            self._win()

    def _win(self):
        self.game_over = True
        self.won = True
        for row in range(self.rows):
            for col in range(self.cols):
                if self.mine[row][col]:
                    self.flagged[row][col] = True
        self.flags_used = self.mines
        self.record_result("win")

        w, h = self.engine.screen.get_size()
        for _ in range(3):
            self.particles.emit(
                x=w // 2, y=h // 2, color=COLORS["win_color"], count=32,
                speed=250, lifetime=1.8, size=4,
                glow=True, gravity=90, friction=0.96,
            )

    def _toggle_flag(self, row, col):
        if self.game_over or self.revealed[row][col]:
            return
        if not self.flagged[row][col] and self.flags_used >= self.mines:
            return
        self.flagged[row][col] = not self.flagged[row][col]
        self.flags_used += 1 if self.flagged[row][col] else -1

    def _explosion_effect(self, row, col):
        x, y = self._cell_center(row, col)
        for color in (COLORS["danger"], COLORS["warning"], (255, 240, 200)):
            self.particles.emit(
                x=x, y=y, color=color, count=18,
                speed=220, lifetime=0.9, size=4,
                glow=True, gravity=100, friction=0.93,
            )
        w, h = self.engine.screen.get_size()
        self.particles.emit(
            x=w // 2, y=h // 2, color=COLORS["danger"], count=30,
            speed=280, lifetime=1.1, size=4, glow=True, friction=0.95,
        )

    # === Input ===

    def handle_events(self, events):
        if self.handle_disconnect_events(events):
            return

        for event in events:
            for btn in self.buttons:
                btn.handle_event(event)

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.exit_game()
                    return
                if event.key == pygame.K_r:
                    self._reset_game()
                    continue

            if event.type == pygame.MOUSEMOTION:
                self.hover_cell = self._cell_at(event.pos)
            elif event.type == pygame.MOUSEBUTTONDOWN:
                cell = self._cell_at(event.pos)
                if not cell:
                    continue
                if event.button == 1:
                    self._reveal(*cell)
                elif event.button == 3:
                    self._toggle_flag(*cell)

    def _cell_at(self, pos):
        mx, my = pos
        if not (self.grid_x <= mx < self.grid_x + self.cell * self.cols
                and self.grid_y <= my < self.grid_y + self.cell * self.rows):
            return None
        return (int((my - self.grid_y) // self.cell),
                int((mx - self.grid_x) // self.cell))

    def _cell_center(self, row, col):
        return (self.grid_x + col * self.cell + self.cell // 2,
                self.grid_y + row * self.cell + self.cell // 2)

    # === Update ===

    def update(self, dt):
        self.anim_time += dt
        if self.generated and not self.game_over:
            self.elapsed += dt
        self.particles.update(dt)
        for btn in self.buttons:
            btn.update(dt)

    # === Drawing ===

    def draw(self, screen):
        w, h = screen.get_size()

        draw_title(screen, get_text("minesweeper", self.lang),
                   y=4, font_size=26)
        self._draw_hud(screen)
        self._draw_grid(screen)
        self.particles.draw(screen)

        if self.game_over:
            self._draw_overlay(screen)

        hint = get_font(13).render(
            get_text("minesweeper_controls", self.lang), True,
            COLORS["text_dark"])
        screen.blit(hint, (w // 2 - hint.get_width() // 2, h - 92))

        for btn in self.buttons:
            btn.draw(screen)

        self.draw_disconnect_overlay(screen)

    def _draw_hud(self, screen):
        w, _ = screen.get_size()
        label_font = get_font(13)
        value_font = get_font(22, bold=True)

        mine_label = label_font.render(
            get_text("minesweeper_mines", self.lang).upper(), True,
            COLORS["text_gray"])
        mine_val = value_font.render(str(max(0, self.mines - self.flags_used)),
                                     True, COLORS["danger"])
        screen.blit(mine_label, (self.grid_x, 62))
        screen.blit(mine_val, (self.grid_x, 76))

        time_label = label_font.render(
            get_text("minesweeper_time", self.lang).upper(), True,
            COLORS["text_gray"])
        time_val = value_font.render(f"{int(self.elapsed)}s", True,
                                     COLORS["primary"])
        time_x = self.grid_x + self.cell * self.cols - time_val.get_width()
        screen.blit(time_label, (time_x, 62))
        screen.blit(time_val, (time_x, 76))

        if self.game_over:
            if self.won:
                status = get_text("minesweeper_win", self.lang)
                color = COLORS["win_color"]
            else:
                status = get_text("minesweeper_lose", self.lang)
                color = COLORS["danger"]
        elif not self.generated:
            status = get_text("minesweeper_first_click", self.lang)
            color = COLORS["text_gray"]
        else:
            status = get_text(
                "minesweeper_level_" + self.difficulty, self.lang)
            color = COLORS["text_gray"]
        surf = get_font(15, bold=True).render(status, True, color)
        screen.blit(surf, (w // 2 - surf.get_width() // 2, 40))

    def _draw_grid(self, screen):
        grid_w = self.cell * self.cols
        grid_h = self.cell * self.rows
        panel = pygame.Rect(self.grid_x - 6, self.grid_y - 6,
                            grid_w + 12, grid_h + 12)
        pygame.draw.rect(screen, COLORS["bg_panel"], panel, border_radius=10)
        pygame.draw.rect(screen, COLORS["border"], panel, 2, border_radius=10)

        hovered = self.hover_cell if not self.game_over else None
        for row in range(self.rows):
            for col in range(self.cols):
                rect = pygame.Rect(self.grid_x + col * self.cell,
                                   self.grid_y + row * self.cell,
                                   self.cell, self.cell)
                inner = rect.inflate(-2, -2)

                if self.revealed[row][col]:
                    self._draw_revealed(screen, row, col, inner)
                else:
                    is_hover = hovered == (row, col)
                    base = (COLORS["bg_light"] if is_hover
                            else COLORS["bg_medium"])
                    if self.game_over and self.mine[row][col]:
                        base = (90, 40, 45) if self.won else (60, 30, 40)
                    pygame.draw.rect(screen, base, inner, border_radius=4)
                    top_edge = pygame.Rect(inner.x + 2, inner.y + 2,
                                           inner.width - 4,
                                           max(1, inner.height // 7))
                    pygame.draw.rect(screen, COLORS["border_light"],
                                     top_edge, border_radius=2)
                    pygame.draw.rect(screen, COLORS["border"], inner, 1,
                                     border_radius=4)
                    if self.flagged[row][col]:
                        self._draw_flag(screen, inner)
                    elif self.game_over and self.mine[row][col]:
                        self._draw_mine(screen, inner,
                                        exploded=(self.exploded == (row, col)))

    def _draw_revealed(self, screen, row, col, rect):
        exploded = self.exploded == (row, col)
        bg = (100, 30, 36) if exploded else (22, 22, 40)
        pygame.draw.rect(screen, bg, rect, border_radius=3)
        pygame.draw.rect(screen, (16, 16, 28), rect, 1, border_radius=3)

        if self.mine[row][col]:
            self._draw_mine(screen, rect, exploded=exploded)
            return

        count = self.counts[row][col]
        if count:
            color = NUMBER_COLORS.get(count, COLORS["text_white"])
            font = get_font(max(9, int(self.cell * 0.58)), bold=True)
            surf = font.render(str(count), True, color)
            screen.blit(surf, (rect.centerx - surf.get_width() // 2,
                               rect.centery - surf.get_height() // 2))

    def _draw_mine(self, screen, rect, exploded=False):
        center = rect.center
        radius = max(3, int(rect.width * 0.24))
        color = COLORS["danger"] if exploded else COLORS["text_gray"]
        for angle in range(0, 360, 45):
            rad = math.radians(angle)
            end = (center[0] + math.cos(rad) * radius * 1.8,
                   center[1] + math.sin(rad) * radius * 1.8)
            pygame.draw.line(screen, color, center, end, 2)
        pygame.draw.circle(screen, color, center, radius)
        pygame.draw.circle(screen, (255, 255, 255),
                           (center[0] - radius // 3, center[1] - radius // 3),
                           max(1, radius // 3))

    def _draw_flag(self, screen, rect):
        x = rect.centerx
        base_y = rect.centery + rect.height // 5
        pole_top = rect.centery - rect.height // 4
        pygame.draw.line(screen, COLORS["text_gray"], (x, base_y),
                         (x, pole_top), 2)
        size = max(3, rect.width // 4)
        points = [(x, pole_top), (x + size * 2, pole_top + size),
                  (x, pole_top + size * 2)]
        pygame.draw.polygon(screen, COLORS["danger"], points)
        pygame.draw.line(screen, COLORS["text_dark"],
                         (x - size, base_y), (x + size, base_y), 2)

    def _draw_overlay(self, screen):
        w, h = screen.get_size()
        overlay = pygame.Surface((w, h), pygame.SRCALPHA)
        overlay.fill((*COLORS["bg_dark"], 150))
        screen.blit(overlay, (0, 0))

        title = get_font(34, bold=True).render(
            get_text("minesweeper_win" if self.won
                     else "minesweeper_lose", self.lang),
            True, COLORS["win_color"] if self.won else COLORS["danger"])
        screen.blit(title, (w // 2 - title.get_width() // 2, h // 2 - 130))

        info = get_font(19).render(
            f"{get_text('minesweeper_time', self.lang)}: {int(self.elapsed)}s",
            True, COLORS["text_white"])
        screen.blit(info, (w // 2 - info.get_width() // 2, h // 2 - 70))
