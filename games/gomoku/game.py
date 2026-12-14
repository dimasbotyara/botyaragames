"""Gomoku game scene - five stones in a row (local, bot, LAN)."""

import math

import pygame

from games.base_game import BaseGame
from games.gomoku.bot import (
    SIZE, THINK_DELAY, check_winner, get_bot_move,
)
from core.ui import Button, draw_title, get_font
from core.localization import get_text
from core.particles import ParticleSystem
from core.network import NetworkMessage
from settings import COLORS

P1_COLOR = COLORS["x_color"]
P2_COLOR = COLORS["o_color"]
BOARD_BG = (32, 32, 58)
BOARD_BG_LIGHT = (40, 40, 70)
GRID_COLOR = (70, 70, 115)
STAR_POINTS = ((3, 3), (3, 11), (11, 3), (11, 11), (7, 7))


class GomokuGame(BaseGame):
    GAME_ID = "gomoku"

    def __init__(self, engine, mode="local", **kwargs):
        super().__init__(engine, mode, **kwargs)
        self.difficulty = kwargs.get("difficulty", "medium")

        self.board = [[0] * SIZE for _ in range(SIZE)]
        self.current_player = 1
        self.winner = None
        self.win_cells = None
        self.game_over = False
        self.move_count = 0
        self.last_move = None

        self.grid_x = 0
        self.grid_y = 0
        self.cell = 0
        self.hover_cell = None
        self.anim_time = 0
        self.win_pulse = 0

        self.bot_thinking = False
        self.bot_delay = 0

        self.status_text = ""
        self.particles = ParticleSystem()
        self.buttons = []

        if mode == "network":
            self.my_player = 1 if self.network_role == "host" else 2
        else:
            self.my_player = None

    # === Setup ===

    def on_enter(self, **kwargs):
        self._reset_game()
        self._calc_layout()
        self._build_buttons()
        if self.mode == "network":
            if self.network_role == "host":
                self._broadcast_state()
            else:
                self.send_network_message({"type": "sync_request"})

    def on_resize(self, w, h):
        self._calc_layout()
        self._build_buttons()

    def _calc_layout(self):
        w, h = self.engine.screen.get_size()
        top_margin = 128
        bottom_margin = 92
        self.cell = max(16, min((w - 90) // SIZE,
                                (h - top_margin - bottom_margin) // SIZE))
        board_px = self.cell * SIZE
        self.grid_x = (w - board_px) // 2
        self.grid_y = top_margin + max(
            0, (h - top_margin - bottom_margin - board_px) // 2)

    def _build_buttons(self):
        w, h = self.engine.screen.get_size()
        cx = w // 2
        btn_y = h - 72

        self.buttons = []
        if self.game_over:
            self.buttons.append(
                Button(cx - 170, btn_y, 160, 50,
                       get_text("play_again", self.lang), font_size=20,
                       hover_color=COLORS["primary_dark"],
                       on_click=self._play_again)
            )
        self.buttons.append(
            Button(cx + 10 if self.game_over else cx - 80, btn_y, 160, 50,
                   get_text("back", self.lang), font_size=20,
                   color=COLORS["bg_light"],
                   hover_color=(80, 30, 30),
                   on_click=self.exit_game)
        )

    def _reset_game(self):
        self.board = [[0] * SIZE for _ in range(SIZE)]
        self.current_player = 1
        self.winner = None
        self.win_cells = None
        self.game_over = False
        self.move_count = 0
        self.last_move = None
        self.hover_cell = None
        self.win_pulse = 0
        self.bot_thinking = False
        self.bot_delay = 0
        self._update_status()

    def _play_again(self):
        self._reset_game()
        self._build_buttons()
        if self.mode == "network":
            self.send_network_message({"type": "restart"})
            if self.network_role == "host":
                self._broadcast_state()

    # === Rules ===

    def _place(self, row, col, player):
        """Apply a move. Returns True if it was legal and applied."""
        if self.game_over:
            return False
        if not isinstance(row, int) or not isinstance(col, int):
            return False
        if not (0 <= row < SIZE and 0 <= col < SIZE):
            return False
        if self.board[row][col] != 0 or player != self.current_player:
            return False

        self.board[row][col] = player
        self.last_move = (row, col)
        self.move_count += 1
        self._place_effect(row, col, player)

        cells = check_winner(self.board, row, col)
        if cells:
            self.game_over = True
            self.winner = player
            self.win_cells = cells
            self._on_game_over()
        elif self.move_count >= SIZE * SIZE:
            self.game_over = True
            self.winner = None
            self._on_game_over()
        else:
            self.current_player = 3 - player
            self._update_status()
        return True

    def _on_game_over(self):
        self._update_status()
        self._build_buttons()
        if self.winner:
            cells = self.win_cells or []
            for row, col in cells:
                x, y = self._cell_center(row, col)
                self.particles.emit(
                    x=x, y=y, color=COLORS["win_color"], count=22,
                    speed=180, lifetime=1.3, size=4,
                    glow=True, friction=0.94,
                )
            w, h = self.engine.screen.get_size()
            self.particles.emit(
                x=w // 2, y=h // 2, color=COLORS["warning"], count=40,
                speed=260, lifetime=1.8, size=4,
                glow=True, gravity=80, friction=0.96,
            )

        if self.mode == "bot" and self.winner == 1:
            self.record_result("win")
        elif self.mode == "bot" and self.winner == 2:
            self.record_result("loss")
        elif self.mode == "bot" and self.winner is None:
            self.record_result("draw")
        elif self.mode == "network":
            if self.winner is None:
                self.record_result("draw")
            else:
                self.record_result(
                    "win" if self.winner == self.my_player else "loss")

    def _update_status(self):
        if self.game_over:
            if self.winner is None:
                self.status_text = get_text("draw", self.lang)
            elif self.mode == "bot":
                self.status_text = get_text(
                    "you_win" if self.winner == 1 else "you_lose", self.lang)
            elif self.mode == "network":
                self.status_text = get_text(
                    "you_win" if self.winner == self.my_player else "you_lose",
                    self.lang)
            else:
                self.status_text = get_text(
                    "gomoku_p1_wins" if self.winner == 1 else "gomoku_p2_wins",
                    self.lang)
        elif self.mode == "bot" and self.current_player == 2:
            self.status_text = get_text("bot_thinking", self.lang)
        elif self.mode == "network":
            self.status_text = get_text(
                "your_turn" if self.current_player == self.my_player
                else "opponent_turn", self.lang)
        else:
            self.status_text = get_text(
                "gomoku_p1_turn" if self.current_player == 1
                else "gomoku_p2_turn", self.lang)

    # === Effects ===

    def _cell_center(self, row, col):
        return (self.grid_x + col * self.cell + self.cell // 2,
                self.grid_y + row * self.cell + self.cell // 2)

    def _place_effect(self, row, col, player):
        x, y = self._cell_center(row, col)
        color = P1_COLOR if player == 1 else P2_COLOR
        self.particles.emit(
            x=x, y=y, color=color, count=12,
            speed=120, lifetime=0.55, size=2,
            glow=True, friction=0.9,
        )

    # === Network (host is authoritative) ===

    def _state_snapshot(self):
        return {
            "board": [row[:] for row in self.board],
            "current_player": self.current_player,
            "game_over": self.game_over,
            "winner": self.winner,
            "move_count": self.move_count,
            "last_move": list(self.last_move) if self.last_move else None,
        }

    def _broadcast_state(self):
        if self.network_role != "host":
            return
        self.send_network_message({"type": "sync",
                                   "data": self._state_snapshot()})

    def _apply_state(self, data):
        board = data.get("board")
        if board:
            self.board = [list(row) for row in board]
        was_over = self.game_over
        self.current_player = data.get("current_player", self.current_player)
        self.game_over = data.get("game_over", False)
        self.winner = data.get("winner")
        self.move_count = data.get("move_count", self.move_count)
        last = data.get("last_move")
        if (isinstance(last, list) and len(last) == 2
                and all(isinstance(v, int) and 0 <= v < SIZE for v in last)):
            self.last_move = tuple(last)
        else:
            self.last_move = None

        self.win_cells = None
        if self.winner and self.last_move:
            self.win_cells = check_winner(
                self.board, self.last_move[0], self.last_move[1])
        if self.game_over and not was_over:
            self._celebration()
            if self.winner is None:
                self.record_result("draw")
            else:
                self.record_result(
                    "win" if self.winner == self.my_player else "loss")
            self._build_buttons()
        self._update_status()

    def _celebration(self):
        if self.winner is None:
            return
        w, h = self.engine.screen.get_size()
        for _ in range(3):
            self.particles.emit(
                x=w // 2, y=h // 2,
                color=P1_COLOR if self.winner == 1 else P2_COLOR,
                count=30, speed=240, lifetime=1.8, size=4,
                glow=True, gravity=90, friction=0.96,
            )

    def _update_network(self):
        for msg in self.get_network_messages():
            if not isinstance(msg, NetworkMessage):
                continue
            if msg.msg_type == "move" and self.network_role == "host":
                row = msg.data.get("row")
                col = msg.data.get("col")
                if (self.current_player == 2 and self._place(row, col, 2)):
                    self._broadcast_state()
            elif msg.msg_type == "sync":
                self._apply_state(msg.data)
            elif msg.msg_type == "restart":
                self._reset_game()
                self._build_buttons()
            elif (msg.msg_type == "sync_request"
                  and self.network_role == "host"):
                self._broadcast_state()
        if self.drain_resync():
            if self.network_role == "host":
                self._broadcast_state()
            else:
                self.send_network_message({"type": "sync_request"})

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
                if event.key == pygame.K_r and self.game_over:
                    self._play_again()
                    continue

            if event.type == pygame.MOUSEMOTION:
                self.hover_cell = self._cell_at(event.pos)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                cell = self._cell_at(event.pos)
                if cell:
                    self._on_click(*cell)

    def _cell_at(self, pos):
        mx, my = pos
        if not (self.grid_x <= mx < self.grid_x + self.cell * SIZE
                and self.grid_y <= my < self.grid_y + self.cell * SIZE):
            return None
        col = (mx - self.grid_x) // self.cell
        row = (my - self.grid_y) // self.cell
        return int(row), int(col)

    def _can_play(self):
        if self.game_over or self.is_disconnected:
            return False
        if self.mode == "bot":
            return self.current_player == 1 and not self.bot_thinking
        if self.mode == "network":
            return self.current_player == self.my_player
        return True

    def _on_click(self, row, col):
        if not self._can_play():
            return
        if self.board[row][col] != 0:
            return

        if self.mode == "network" and self.network_role == "client":
            self.send_network_message({
                "type": "move", "data": {"row": row, "col": col},
            })
            return

        if self._place(row, col, self.current_player):
            if self.mode == "network":
                self._broadcast_state()

    # === Update ===

    def update(self, dt):
        self.anim_time += dt
        self.update_disconnect(dt)

        if self.game_over and self.winner:
            self.win_pulse = min(1.0, self.win_pulse + dt * 2)

        if (self.mode == "bot" and not self.game_over
                and self.current_player == 2):
            if not self.bot_thinking:
                self.bot_thinking = True
                self.bot_delay = THINK_DELAY.get(self.difficulty, 0.45)
                self._update_status()
            else:
                self.bot_delay -= dt
                if self.bot_delay <= 0:
                    self.bot_thinking = False
                    move = get_bot_move(self.board, 2, self.difficulty)
                    if move:
                        self._place(move[0], move[1], 2)
                    else:
                        self._update_status()

        if self.mode == "network" and not self.is_disconnected:
            self._update_network()

        self.particles.update(dt)
        for btn in self.buttons:
            btn.update(dt)

    # === Drawing ===

    def draw(self, screen):
        w, h = screen.get_size()

        draw_title(screen, get_text("gomoku", self.lang), y=12, font_size=30)

        if self.mode == "network" and not self.is_disconnected:
            ping = self.get_ping()
            ping_font = get_font(14)
            ping_color = COLORS["accent"] if ping < 100 else (
                COLORS["warning"] if ping < 300 else COLORS["danger"])
            ping_surf = ping_font.render(f"🏓 {ping}ms", True, ping_color)
            screen.blit(ping_surf, (w - ping_surf.get_width() - 15, 15))

        self._draw_status(screen)
        self._draw_board(screen)
        self.particles.draw(screen)

        for btn in self.buttons:
            btn.draw(screen)

        self.draw_disconnect_overlay(screen)

    def _draw_status(self, screen):
        w = screen.get_width()
        if self.game_over and self.winner is not None:
            color = COLORS["win_color"]
        elif self.mode == "network":
            color = (COLORS["accent"]
                     if self.current_player == self.my_player
                     else COLORS["text_gray"])
        elif self.mode == "bot" and self.current_player == 2:
            color = COLORS["text_gray"]
        else:
            color = P1_COLOR if self.current_player == 1 else P2_COLOR

        status = get_font(21, bold=True).render(self.status_text, True, color)
        screen.blit(status, (w // 2 - status.get_width() // 2, 82))
        return status

    def _draw_board(self, screen):
        board_px = self.cell * SIZE
        panel = pygame.Rect(self.grid_x - 10, self.grid_y - 10,
                            board_px + 20, board_px + 20)

        # Panel with a subtle vertical gradient.
        for i in range(0, panel.height, 4):
            ratio = i / max(1, panel.height)
            color = (
                int(BOARD_BG[0] + (BOARD_BG_LIGHT[0] - BOARD_BG[0]) * ratio),
                int(BOARD_BG[1] + (BOARD_BG_LIGHT[1] - BOARD_BG[1]) * ratio),
                int(BOARD_BG[2] + (BOARD_BG_LIGHT[2] - BOARD_BG[2]) * ratio),
            )
            pygame.draw.rect(screen, color,
                             (panel.x, panel.y + i, panel.width,
                              min(4, panel.height - i)),
                             border_top_left_radius=14 if i == 0 else 0,
                             border_top_right_radius=14 if i == 0 else 0,
                             border_bottom_left_radius=(14 if i + 4 >= panel.height else 0),
                             border_bottom_right_radius=(14 if i + 4 >= panel.height else 0))
        pygame.draw.rect(screen, COLORS["border"], panel, 2, border_radius=14)

        # Grid lines.
        for i in range(SIZE):
            pos = self.grid_x + i * self.cell
            pygame.draw.line(screen, GRID_COLOR,
                             (pos, self.grid_y),
                             (pos, self.grid_y + (SIZE - 1) * self.cell), 1)
            pos = self.grid_y + i * self.cell
            pygame.draw.line(screen, GRID_COLOR,
                             (self.grid_x, pos),
                             (self.grid_x + (SIZE - 1) * self.cell, pos), 1)

        # Star points.
        for row, col in STAR_POINTS:
            x, y = self._cell_center(row, col)
            pygame.draw.circle(screen, COLORS["text_dark"], (x, y),
                               max(2, self.cell // 10))

        # Turn indicator frame + hover ghost.
        if (self.hover_cell and self._can_play()
                and self.board[self.hover_cell[0]][self.hover_cell[1]] == 0):
            row, col = self.hover_cell
            x, y = self._cell_center(row, col)
            color = P1_COLOR if self.current_player == 1 else P2_COLOR
            ghost = pygame.Surface((self.cell, self.cell), pygame.SRCALPHA)
            pygame.draw.circle(ghost, (*color, 70),
                               (self.cell // 2, self.cell // 2),
                               int(self.cell * 0.4))
            screen.blit(ghost, (x - self.cell // 2, y - self.cell // 2))

        # Stones.
        for row in range(SIZE):
            for col in range(SIZE):
                player = self.board[row][col]
                if player:
                    self._draw_stone(screen, row, col, player)

        # Winning line glow.
        if self.win_cells:
            pulse = 0.5 + 0.5 * math.sin(self.anim_time * 6)
            for row, col in self.win_cells:
                x, y = self._cell_center(row, col)
                radius = int(self.cell * (0.55 + 0.08 * pulse))
                glow = pygame.Surface((radius * 2, radius * 2),
                                      pygame.SRCALPHA)
                pygame.draw.circle(glow, (*COLORS["win_color"], 45),
                                   (radius, radius), radius)
                screen.blit(glow, (x - radius, y - radius))

    def _draw_stone(self, screen, row, col, player):
        x, y = self._cell_center(row, col)
        base = P1_COLOR if player == 1 else P2_COLOR
        radius = max(4, int(self.cell * 0.4))
        is_last = self.last_move == (row, col)

        # Soft glow.
        glow_r = radius + max(3, radius // 3)
        glow = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
        pygame.draw.circle(glow, (*base, 55), (glow_r, glow_r), glow_r)
        screen.blit(glow, (x - glow_r, y - glow_r))

        # Body with highlight.
        pygame.draw.circle(screen, base, (x, y), radius)
        light = tuple(min(255, c + 70) for c in base)
        pygame.draw.circle(screen, light, (x - radius // 3, y - radius // 3),
                           max(2, radius // 3))
        pygame.draw.circle(screen, (12, 12, 22), (x, y), radius, 2)

        if is_last:
            pygame.draw.circle(screen, COLORS["text_white"], (x, y),
                               max(2, radius // 4))
