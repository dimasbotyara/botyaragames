"""Reversi game scene - flip discs to own the board (local, bot, LAN)."""

import math

import pygame

from games.base_game import BaseGame
from games.reversi.bot import (
    SIZE, THINK_DELAY, apply_move, choose_move, count_discs,
    initial_board, valid_moves,
)
from core.ui import Button, draw_title, get_font
from core.localization import get_text
from core.particles import ParticleSystem
from core.network import NetworkMessage
from settings import COLORS

P1_COLOR = COLORS["x_color"]
P2_COLOR = COLORS["secondary"]
BOARD_COLOR = (24, 60, 52)
BOARD_LIGHT = (32, 82, 70)
GRID_COLOR = (60, 120, 100)


class ReversiGame(BaseGame):
    GAME_ID = "reversi"

    def __init__(self, engine, mode="local", **kwargs):
        super().__init__(engine, mode, **kwargs)
        self.difficulty = kwargs.get("difficulty", "medium")

        self.board = initial_board()
        self.current_player = 1
        self.game_over = False
        self.winner = None
        self.last_move = None
        self.hover_cell = None
        self.flip_anim = {}
        self.pass_notice = ""
        self.pass_player = None
        self.pass_timer = 0.0

        self.grid_x = 0
        self.grid_y = 0
        self.cell = 0
        self.anim_time = 0
        self.status_text = ""

        self.bot_thinking = False
        self.bot_delay = 0.0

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
        top_margin = 150
        bottom_margin = 90
        self.cell = max(24, min((w - 90) // SIZE,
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
        self.board = initial_board()
        self.current_player = 1
        self.game_over = False
        self.winner = None
        self.last_move = None
        self.hover_cell = None
        self.flip_anim = {}
        self.pass_notice = ""
        self.pass_player = None
        self.pass_timer = 0.0
        self.bot_thinking = False
        self.bot_delay = 0.0
        self._update_status()

    def _play_again(self):
        self._reset_game()
        self._build_buttons()
        if self.mode == "network":
            self.send_network_message({"type": "restart"})
            if self.network_role == "host":
                self._broadcast_state()

    # === Rules ===

    def _make_move(self, row, col, player):
        """Apply a legal move and advance the turn."""
        if self.game_over or player != self.current_player:
            return False
        if not isinstance(row, int) or not isinstance(col, int):
            return False
        if not (0 <= row < SIZE and 0 <= col < SIZE):
            return False
        if self.board[row][col] != 0:
            return False
        flips = apply_move(self.board, player, row, col)
        if not flips:
            return False

        self.last_move = (row, col)
        self.flip_anim[(row, col)] = 1.0
        for rr, cc in flips:
            self.flip_anim[(rr, cc)] = 1.0
        self._move_effect(row, col, flips, player)
        self._advance_turn(player)
        self._update_status()
        return True

    def _advance_turn(self, last_player):
        nxt = 3 - last_player
        if valid_moves(self.board, nxt):
            self.current_player = nxt
            self.pass_notice = ""
            self.pass_player = None
            self.pass_timer = 0.0
            return
        if valid_moves(self.board, last_player):
            self.current_player = last_player
            self.pass_player = nxt
            self.pass_notice = get_text(
                "reversi_passes", self.lang, self._player_name(nxt))
            self.pass_timer = 1.8
            return
        self._finish_game()

    def _finish_game(self):
        blue = count_discs(self.board, 1)
        pink = count_discs(self.board, 2)
        self.game_over = True
        if blue > pink:
            self.winner = 1
        elif pink > blue:
            self.winner = 2
        else:
            self.winner = None

        if self.mode == "bot":
            if self.winner == 1:
                self.record_result("win")
            elif self.winner == 2:
                self.record_result("loss")
            else:
                self.record_result("draw")
        elif self.mode == "network":
            if self.winner is None:
                self.record_result("draw")
            else:
                self.record_result(
                    "win" if self.winner == self.my_player else "loss")

        self.bot_thinking = False
        self._celebrate()
        self._update_status()
        self._build_buttons()

    def _player_name(self, player):
        if self.mode == "bot" and player == 2:
            return get_text("reversi_bot_name", self.lang)
        return get_text(
            "reversi_blue" if player == 1 else "reversi_pink", self.lang)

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
                    "reversi_p1_wins" if self.winner == 1
                    else "reversi_p2_wins", self.lang)
        elif self.mode == "bot" and self.current_player == 2:
            self.status_text = get_text("bot_thinking", self.lang)
        elif self.mode == "network":
            self.status_text = get_text(
                "your_turn" if self.current_player == self.my_player
                else "opponent_turn", self.lang)
        else:
            self.status_text = get_text(
                "reversi_p1_turn" if self.current_player == 1
                else "reversi_p2_turn", self.lang)

    # === Effects ===

    def _cell_center(self, row, col):
        return (self.grid_x + col * self.cell + self.cell // 2,
                self.grid_y + row * self.cell + self.cell // 2)

    def _move_effect(self, row, col, flips, player):
        color = P1_COLOR if player == 1 else P2_COLOR
        x, y = self._cell_center(row, col)
        self.particles.emit(
            x=x, y=y, color=color, count=10,
            speed=110, lifetime=0.5, size=2, glow=True, friction=0.9,
        )
        for rr, cc in flips[:6]:
            px, py = self._cell_center(rr, cc)
            self.particles.emit(
                x=px, y=py, color=color, count=4,
                speed=70, lifetime=0.4, size=2, glow=True, friction=0.9,
            )

    def _celebrate(self):
        if self.winner is None:
            return
        w, h = self.engine.screen.get_size()
        color = P1_COLOR if self.winner == 1 else P2_COLOR
        for _ in range(3):
            self.particles.emit(
                x=w // 2, y=h // 2, color=color, count=30,
                speed=250, lifetime=1.9, size=4,
                glow=True, gravity=90, friction=0.96,
            )

    # === Network (host is authoritative) ===

    def _state_snapshot(self):
        return {
            "board": [row[:] for row in self.board],
            "current_player": self.current_player,
            "game_over": self.game_over,
            "winner": self.winner,
            "last_move": list(self.last_move) if self.last_move else None,
            "pass_player": (self.pass_player
                            if self.pass_timer > 0 else None),
        }

    def _broadcast_state(self):
        if self.network_role != "host":
            return
        self.send_network_message({"type": "sync",
                                   "data": self._state_snapshot()})

    def _apply_state(self, data):
        board = data.get("board")
        was_over = self.game_over
        if board:
            new_board = [list(row) for row in board]
            for row in range(SIZE):
                for col in range(SIZE):
                    if self.board[row][col] != new_board[row][col]:
                        self.flip_anim[(row, col)] = 1.0
            self.board = new_board
        self.current_player = data.get("current_player", self.current_player)
        self.game_over = data.get("game_over", False)
        self.winner = data.get("winner")
        last = data.get("last_move")
        if (isinstance(last, list) and len(last) == 2
                and all(isinstance(v, int) and 0 <= v < SIZE for v in last)):
            self.last_move = tuple(last)
            self._move_effect(last[0], last[1], [],
                              self.board[last[0]][last[1]])
        pass_player = data.get("pass_player")
        if pass_player in (1, 2):
            self.pass_player = pass_player
            self.pass_notice = get_text(
                "reversi_passes", self.lang, self._player_name(pass_player))
            self.pass_timer = 1.8
        else:
            self.pass_player = None
            self.pass_notice = ""
            self.pass_timer = 0.0
        if self.game_over and not was_over:
            self._celebrate()
            if self.winner is None:
                self.record_result("draw")
            else:
                self.record_result(
                    "win" if self.winner == self.my_player else "loss")
            self._build_buttons()
        self._update_status()

    def _update_network(self):
        for msg in self.get_network_messages():
            if not isinstance(msg, NetworkMessage):
                continue
            if msg.msg_type == "move" and self.network_role == "host":
                row = msg.data.get("row")
                col = msg.data.get("col")
                if (self.current_player == 2
                        and self._make_move(row, col, 2)):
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
        return (int((my - self.grid_y) // self.cell),
                int((mx - self.grid_x) // self.cell))

    def _can_play(self):
        if self.game_over or self.is_disconnected:
            return False
        if self.mode == "bot":
            return self.current_player == 1
        if self.mode == "network":
            return self.current_player == self.my_player
        return True

    def _on_click(self, row, col):
        if not self._can_play():
            return
        if not valid_moves(self.board, self.current_player).get((row, col)):
            return

        if self.mode == "network" and self.network_role == "client":
            self.send_network_message({
                "type": "move", "data": {"row": row, "col": col},
            })
            return

        if self._make_move(row, col, self.current_player):
            if self.mode == "network":
                self._broadcast_state()

    # === Update ===

    def update(self, dt):
        self.anim_time += dt
        self.update_disconnect(dt)

        if self.pass_timer > 0:
            self.pass_timer -= dt
            if self.pass_timer <= 0:
                self.pass_notice = ""
                self.pass_player = None

        for cell in list(self.flip_anim):
            self.flip_anim[cell] -= dt * 2.6
            if self.flip_anim[cell] <= 0:
                del self.flip_anim[cell]

        if (self.mode == "bot" and not self.game_over
                and self.current_player == 2):
            if not self.bot_thinking:
                self.bot_thinking = True
                self.bot_delay = THINK_DELAY.get(self.difficulty, 0.5)
                self._update_status()
            else:
                self.bot_delay -= dt
                if self.bot_delay <= 0:
                    self.bot_thinking = False
                    move = choose_move(self.board, 2, self.difficulty)
                    if move:
                        self._make_move(move[0], move[1], 2)
                    else:
                        self._advance_turn(2)
                        self._update_status()

        if self.mode == "network" and not self.is_disconnected:
            self._update_network()

        self.particles.update(dt)
        for btn in self.buttons:
            btn.update(dt)

    # === Drawing ===

    def draw(self, screen):
        w, _ = screen.get_size()

        draw_title(screen, get_text("reversi", self.lang), y=12, font_size=30)

        if self.mode == "network" and not self.is_disconnected:
            ping = self.get_ping()
            ping_font = get_font(14)
            ping_color = COLORS["accent"] if ping < 100 else (
                COLORS["warning"] if ping < 300 else COLORS["danger"])
            ping_surf = ping_font.render(f"🏓 {ping}ms", True, ping_color)
            screen.blit(ping_surf, (w - ping_surf.get_width() - 15, 15))

        self._draw_hud(screen)
        self._draw_board(screen)
        self.particles.draw(screen)
        for btn in self.buttons:
            btn.draw(screen)

        self.draw_disconnect_overlay(screen)

    def _draw_hud(self, screen):
        w, h = screen.get_size()
        blue = count_discs(self.board, 1)
        pink = count_discs(self.board, 2)

        font = get_font(24, bold=True)
        b_surf = font.render(str(blue), True, P1_COLOR)
        p_surf = font.render(str(pink), True, P2_COLOR)

        bar_w = min(320, w - 260)
        bar_x = w // 2 - bar_w // 2
        bar_y = 62
        pygame.draw.rect(screen, COLORS["bg_dark"],
                         (bar_x, bar_y, bar_w, 12), border_radius=6)
        total = max(1, blue + pink)
        blue_w = int(bar_w * blue / total)
        pygame.draw.rect(screen, P1_COLOR,
                         (bar_x, bar_y, blue_w, 12), border_radius=6)
        pygame.draw.rect(screen, P2_COLOR,
                         (bar_x + blue_w, bar_y, bar_w - blue_w, 12),
                         border_bottom_right_radius=6,
                         border_top_right_radius=6)
        pygame.draw.rect(screen, COLORS["border"],
                         (bar_x, bar_y, bar_w, 12), 1, border_radius=6)

        screen.blit(b_surf, (bar_x - b_surf.get_width() - 12,
                             bar_y - 8))
        screen.blit(p_surf, (bar_x + bar_w + 12, bar_y - 8))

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
        status = get_font(20, bold=True).render(self.status_text, True, color)
        screen.blit(status, (w // 2 - status.get_width() // 2, 86))

        if self.pass_notice:
            notice = get_font(16).render(self.pass_notice, True,
                                         COLORS["warning"])
            screen.blit(notice, (w // 2 - notice.get_width() // 2, 115))

    def _draw_board(self, screen):
        board_px = self.cell * SIZE
        panel = pygame.Rect(self.grid_x - 8, self.grid_y - 8,
                            board_px + 16, board_px + 16)

        pygame.draw.rect(screen, BOARD_COLOR, panel, border_radius=14)
        pygame.draw.rect(screen, COLORS["border"], panel, 2, border_radius=14)

        # Felt texture: faint checker.
        for row in range(SIZE):
            for col in range(SIZE):
                if (row + col) % 2 == 0:
                    rect = pygame.Rect(self.grid_x + col * self.cell,
                                       self.grid_y + row * self.cell,
                                       self.cell, self.cell)
                    pygame.draw.rect(screen, BOARD_LIGHT, rect)

        for i in range(SIZE + 1):
            pos = self.grid_x + i * self.cell
            pygame.draw.line(screen, GRID_COLOR,
                             (pos, self.grid_y),
                             (pos, self.grid_y + board_px), 1)
            pos = self.grid_y + i * self.cell
            pygame.draw.line(screen, GRID_COLOR,
                             (self.grid_x, pos),
                             (self.grid_x + board_px, pos), 1)

        # Legal move hints for the local human player.
        show_hints = self._can_play()
        legal = (valid_moves(self.board, self.current_player)
                 if show_hints else {})
        pulse = 0.5 + 0.5 * math.sin(self.anim_time * 4)
        for row, col in legal:
            x, y = self._cell_center(row, col)
            radius = max(3, int(self.cell * (0.12 + 0.04 * pulse)))
            hint = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
            pygame.draw.circle(hint, (255, 255, 255, 70),
                               (radius, radius), radius)
            screen.blit(hint, (x - radius, y - radius))

        # Discs.
        for row in range(SIZE):
            for col in range(SIZE):
                player = self.board[row][col]
                if player:
                    self._draw_disc(screen, row, col, player)

        # Last move marker.
        if self.last_move:
            row, col = self.last_move
            x, y = self._cell_center(row, col)
            pygame.draw.circle(screen, COLORS["warning"], (x, y),
                               max(2, self.cell // 9))

        # Hover preview.
        if (self.hover_cell and show_hints
                and self.hover_cell in legal):
            row, col = self.hover_cell
            x, y = self._cell_center(row, col)
            color = P1_COLOR if self.current_player == 1 else P2_COLOR
            preview = pygame.Surface((self.cell, self.cell), pygame.SRCALPHA)
            pygame.draw.circle(preview, (*color, 90),
                               (self.cell // 2, self.cell // 2),
                               int(self.cell * 0.38))
            screen.blit(preview, (x - self.cell // 2, y - self.cell // 2))

    def _draw_disc(self, screen, row, col, player):
        x, y = self._cell_center(row, col)
        base = P1_COLOR if player == 1 else P2_COLOR
        radius = max(4, int(self.cell * 0.39))

        anim = self.flip_anim.get((row, col), 0.0)
        if anim > 0:
            scale = abs(math.cos(math.pi * min(1.0, anim)))
            scale = max(0.08, scale)
        else:
            scale = 1.0

        draw_w = max(2, int(radius * 2 * scale))
        rect = pygame.Rect(0, 0, draw_w, radius * 2)
        rect.center = (x, y)

        shadow = rect.move(0, 3)
        shadow_surf = pygame.Surface(shadow.size, pygame.SRCALPHA)
        pygame.draw.ellipse(shadow_surf, (0, 0, 0, 90), shadow_surf.get_rect())
        screen.blit(shadow_surf, shadow.topleft)

        pygame.draw.ellipse(screen, base, rect)
        light = tuple(min(255, c + 80) for c in base)
        highlight = pygame.Rect(0, 0, max(2, draw_w // 2),
                                max(2, radius // 2))
        highlight.center = (x - radius // 3, y - radius // 3)
        if draw_w > 4:
            pygame.draw.ellipse(screen, light, highlight)
        pygame.draw.ellipse(screen, (10, 10, 20), rect, 2)
