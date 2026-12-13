"""Snake game scene - two snakes duel over apples (local, bot, LAN)."""

import math
import random

import pygame

from games.base_game import BaseGame
from games.snake.bot import DIRECTIONS, OPPOSITE, get_bot_direction
from core.ui import Button, draw_title, get_font
from core.localization import get_text
from core.particles import ParticleSystem
from core.network import NetworkMessage
from settings import COLORS

COLS, ROWS = 28, 18

P1_COLOR = (0, 220, 255)
P2_COLOR = (255, 100, 200)
APPLE_COLOR = (255, 90, 90)

KEYMAP = {
    pygame.K_w: (1, "up"), pygame.K_s: (1, "down"),
    pygame.K_a: (1, "left"), pygame.K_d: (1, "right"),
    pygame.K_UP: (2, "up"), pygame.K_DOWN: (2, "down"),
    pygame.K_LEFT: (2, "left"), pygame.K_RIGHT: (2, "right"),
}


class SnakeGame(BaseGame):
    GAME_ID = "snake"

    def __init__(self, engine, mode="local", **kwargs):
        super().__init__(engine, mode, **kwargs)
        self.difficulty = kwargs.get("difficulty", "medium")

        # Grid state: each snake is a list of [x, y], head first.
        self.snake1 = []
        self.snake2 = []
        self.dir1 = "right"
        self.dir2 = "left"
        self.next_dir1 = "right"
        self.next_dir2 = "left"
        self.apple = [0, 0]

        self.score1 = 0
        self.score2 = 0
        self.game_over = False
        self.winner = None  # 1, 2 or None (draw)

        # Timing
        self.move_interval = 0.15
        self.move_timer = 0.0
        self.ready_timer = 1.2

        # Layout
        self.grid_x = 0
        self.grid_y = 0
        self.cell_size = 0

        self.anim_time = 0
        self.particles = ParticleSystem()
        self.buttons = []

        # Network: which snake is mine
        if mode == "network":
            self.my_snake = 1 if self.network_role == "host" else 2
        else:
            self.my_snake = None

    # === Setup ===

    def on_enter(self, **kwargs):
        self._reset_game()
        self._calc_layout()
        self._build_buttons()
        if self.mode == "network":
            # Share the initial board immediately after the game opens.
            if self.network_role == "host":
                self._broadcast_state()
            else:
                self.send_network_message({"type": "sync_request"})

    def on_resize(self, w, h):
        self._calc_layout()
        self._build_buttons()

    def _calc_layout(self):
        w, h = self.engine.screen.get_size()
        top_margin = 105
        bottom_margin = 95
        self.cell_size = max(6, min((w - 40) // COLS,
                                    (h - top_margin - bottom_margin) // ROWS))
        grid_w = self.cell_size * COLS
        grid_h = self.cell_size * ROWS
        self.grid_x = (w - grid_w) // 2
        self.grid_y = top_margin + max(0, (h - top_margin - bottom_margin
                                           - grid_h) // 2)

    def _build_buttons(self):
        w, h = self.engine.screen.get_size()
        cx = w // 2
        btn_y = h - 75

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
        mid_y = ROWS // 2
        self.snake1 = [[6, mid_y], [5, mid_y], [4, mid_y]]
        self.snake2 = [[COLS - 7, mid_y], [COLS - 6, mid_y], [COLS - 5, mid_y]]
        self.dir1 = self.next_dir1 = "right"
        self.dir2 = self.next_dir2 = "left"
        self.score1 = 0
        self.score2 = 0
        self.game_over = False
        self.winner = None
        self.move_interval = 0.15
        self.move_timer = 0.0
        self.ready_timer = 1.2
        self._spawn_apple()

    def _play_again(self):
        self._reset_game()
        self._build_buttons()
        if self.mode == "network":
            self.send_network_message({"type": "restart"})
            self._broadcast_state()

    def _spawn_apple(self):
        occupied = {tuple(c) for c in self.snake1} | \
                   {tuple(c) for c in self.snake2}
        free = [(x, y) for x in range(COLS) for y in range(ROWS)
                if (x, y) not in occupied]
        if not free:
            # Board completely filled: nobody loses.
            self.game_over = True
            self.winner = None
            self._build_buttons()
            return
        self.apple = list(random.choice(free))

    # === Simulation ===

    def _set_direction(self, snake_no, name):
        """Queue a direction change; returns True if accepted."""
        if name not in DIRECTIONS:
            return False
        current = self.dir1 if snake_no == 1 else self.dir2
        if name == current or name == OPPOSITE.get(current):
            return False
        if snake_no == 1:
            self.next_dir1 = name
        else:
            self.next_dir2 = name
        return True

    def _step(self):
        if self.game_over:
            return

        if self.mode == "bot":
            self.next_dir2 = get_bot_direction(
                self.snake2, self.dir2, self.apple, self.snake1,
                COLS, ROWS, self.difficulty)

        self.dir1 = self.next_dir1
        self.dir2 = self.next_dir2
        d1 = DIRECTIONS[self.dir1]
        d2 = DIRECTIONS[self.dir2]

        head1 = [self.snake1[0][0] + d1[0], self.snake1[0][1] + d1[1]]
        head2 = [self.snake2[0][0] + d2[0], self.snake2[0][1] + d2[1]]

        eat1 = head1 == self.apple
        eat2 = head2 == self.apple

        # Cells still occupied after this step (tails move away unless eating)
        retained = {tuple(c) for c in (self.snake1 if eat1 else self.snake1[:-1])}
        retained |= {tuple(c) for c in (self.snake2 if eat2 else self.snake2[:-1])}

        def blocked(head):
            return not (0 <= head[0] < COLS and 0 <= head[1] < ROWS) \
                or tuple(head) in retained

        dead1 = blocked(head1)
        dead2 = blocked(head2)
        if head1 == head2:
            dead1 = dead2 = True

        if not dead1:
            self.snake1 = [head1] + (self.snake1 if eat1 else self.snake1[:-1])
        if not dead2:
            self.snake2 = [head2] + (self.snake2 if eat2 else self.snake2[:-1])

        if eat1 and not dead1:
            self.score1 += 1
            self._eat_effect(head1)
        if eat2 and not dead2:
            self.score2 += 1
            self._eat_effect(head2)
        if (eat1 and not dead1) or (eat2 and not dead2):
            self._spawn_apple()

        # Speed slowly ramps up with the total score
        self.move_interval = max(0.07, 0.15 - 0.004 * (self.score1 + self.score2))

        if dead1 or dead2:
            self.game_over = True
            if dead1 and dead2:
                self.winner = None
            else:
                self.winner = 2 if dead1 else 1
            self._on_game_over(dead1, dead2)

    def _eat_effect(self, head):
        cx, cy = self._cell_center(head[0], head[1])
        self.particles.emit(
            x=cx, y=cy, color=COLORS["accent"], count=12,
            speed=130, lifetime=0.7, size=3, glow=True, friction=0.92,
        )

    def _on_game_over(self, dead1, dead2):
        for dead, snake in ((dead1, self.snake1), (dead2, self.snake2)):
            if dead and snake:
                cx, cy = self._cell_center(snake[0][0], snake[0][1])
                self.particles.emit(
                    x=cx, y=cy, color=COLORS["danger"], count=30,
                    speed=220, lifetime=1.4, size=4, glow=True, friction=0.94,
                )
                self.particles.emit(
                    x=cx, y=cy, color=COLORS["warning"], count=15,
                    speed=160, lifetime=1.0, size=3, glow=True, friction=0.94,
                )

        if self.mode == "bot":
            self.record_result("win" if self.winner == 1
                               else "loss" if self.winner == 2 else "draw")
        elif self.mode == "network":
            self.record_result("win" if self.winner == self.my_snake
                               else "loss" if self.winner is not None else "draw")
        self._build_buttons()

    # === Network ===

    def _broadcast_state(self):
        """Host sends the authoritative state (each tick and after reconnect)."""
        if self.network_role != "host":
            return
        self.send_network_message({
            "type": "state",
            "data": {
                "s1": self.snake1,
                "s2": self.snake2,
                "apple": self.apple,
                "score1": self.score1,
                "score2": self.score2,
                "game_over": self.game_over,
                "winner": self.winner,
            },
        })

    def _apply_state(self, data):
        self.snake1 = [list(c) for c in data.get("s1", self.snake1)]
        self.snake2 = [list(c) for c in data.get("s2", self.snake2)]
        self.apple = list(data.get("apple", self.apple))
        self.score1 = data.get("score1", self.score1)
        self.score2 = data.get("score2", self.score2)
        was_over = self.game_over
        self.game_over = data.get("game_over", False)
        self.winner = data.get("winner")
        if self.game_over and not was_over:
            # Mirror the host's game-over effects on the client side.
            if self.mode == "network" and self.network_role == "client":
                self.record_result("win" if self.winner == self.my_snake
                                   else "loss" if self.winner is not None
                                   else "draw")
                for snake in (self.snake1, self.snake2):
                    if snake:
                        cx, cy = self._cell_center(snake[0][0], snake[0][1])
                        self.particles.emit(
                            x=cx, y=cy, color=COLORS["danger"], count=25,
                            speed=220, lifetime=1.4, size=4, glow=True,
                            friction=0.94,
                        )
            self._build_buttons()

    def _update_network(self):
        msgs = self.get_network_messages()
        for msg in msgs:
            if not isinstance(msg, NetworkMessage):
                continue
            if msg.msg_type == "state":
                self._apply_state(msg.data)
            elif msg.msg_type == "input" and self.network_role == "host":
                self._set_direction(2, msg.data.get("dir"))
            elif msg.msg_type == "restart":
                self._reset_game()
                self._build_buttons()
            elif msg.msg_type == "sync_request" and self.network_role == "host":
                self._broadcast_state()
        if self.drain_resync():
            if self.network_role == "host":
                self._broadcast_state()
            else:
                self.send_network_message({"type": "sync_request"})

    # === Events ===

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
                mapped = KEYMAP.get(event.key)
                if mapped:
                    self._on_direction_key(*mapped)

    def _on_direction_key(self, raw_snake, name):
        if self.game_over:
            return
        if self.mode == "local":
            self._set_direction(raw_snake, name)
        elif self.mode == "bot":
            self._set_direction(1, name)  # both key sets steer the human snake
        else:  # network
            if self.my_snake == 1:
                self._set_direction(1, name)
            elif self._set_direction(2, name):
                self.send_network_message({"type": "input",
                                           "data": {"dir": name}})

    # === Update ===

    def update(self, dt):
        self.anim_time += dt
        self.update_disconnect(dt)

        # The simulation runs on the host (or locally in single-PC modes)
        if self.mode != "network" or self.network_role == "host":
            if self.ready_timer > 0:
                self.ready_timer -= dt
            else:
                self.move_timer += dt
                steps = 0
                while self.move_timer >= self.move_interval and steps < 3:
                    self.move_timer -= self.move_interval
                    self._step()
                    steps += 1
                    if self.game_over:
                        break
                if self.mode == "network" and steps:
                    self._broadcast_state()

        if self.mode == "network" and not self.is_disconnected:
            self._update_network()

        self.particles.update(dt)
        for btn in self.buttons:
            btn.update(dt)

    # === Drawing ===

    def _cell_center(self, x, y):
        return (self.grid_x + x * self.cell_size + self.cell_size // 2,
                self.grid_y + y * self.cell_size + self.cell_size // 2)

    def draw(self, screen):
        w, h = screen.get_size()

        draw_title(screen, get_text("snake", self.lang), y=12, font_size=30)

        # Ping (network mode)
        if self.mode == "network" and not self.is_disconnected:
            ping = self.get_ping()
            ping_font = get_font(14)
            ping_color = COLORS["accent"] if ping < 100 else (
                COLORS["warning"] if ping < 300 else COLORS["danger"])
            ping_surf = ping_font.render(f"\U0001f3d3 {ping}ms", True, ping_color)
            screen.blit(ping_surf, (w - ping_surf.get_width() - 15, 15))

        self._draw_score(screen)

        self._draw_arena(screen)

        if self.snake2:
            self._draw_snake(screen, self.snake2, P2_COLOR, self.dir2)
        if self.snake1:
            self._draw_snake(screen, self.snake1, P1_COLOR, self.dir1)
        self._draw_apple(screen)

        # Status
        if self.ready_timer > 0:
            draw_title(screen, get_text("snake_get_ready", self.lang),
                       y=self.grid_y + 8, font_size=30, color=COLORS["warning"])
        elif self.game_over:
            if self.winner is None:
                text, color = get_text("draw", self.lang), COLORS["warning"]
            elif self.mode == "bot":
                won = self.winner == 1
                text = get_text("you_win" if won else "you_lose", self.lang)
                color = COLORS["win_color"] if won else COLORS["danger"]
            elif self.mode == "network":
                won = self.winner == self.my_snake
                text = get_text("you_win" if won else "you_lose", self.lang)
                color = COLORS["win_color"] if won else COLORS["danger"]
            else:
                text = get_text("snake_p1_wins" if self.winner == 1
                                else "snake_p2_wins", self.lang)
                color = COLORS["win_color"]
            draw_title(screen, text, y=self.grid_y + 8, font_size=30,
                       color=color)
        elif self.mode != "network":
            font = get_font(15)
            if self.mode == "local":
                hint = (f"{get_text('snake_controls_p1', self.lang)}"
                        f"   |   {get_text('snake_controls_p2', self.lang)}")
            else:
                hint = get_text("snake_controls", self.lang)
            surf = font.render(hint, True, COLORS["text_dark"])
            screen.blit(surf, (w // 2 - surf.get_width() // 2,
                               self.grid_y + self.cell_size * ROWS + 12))

        self.particles.draw(screen)
        for btn in self.buttons:
            btn.draw(screen)

        self.draw_disconnect_overlay(screen)

    def _draw_score(self, screen):
        w, _ = screen.get_size()
        font = get_font(28, bold=True)
        s1 = font.render(str(self.score1), True, P1_COLOR)
        sep = font.render(":", True, COLORS["text_gray"])
        s2 = font.render(str(self.score2), True, P2_COLOR)
        y = 55
        x = w // 2 - (s1.get_width() + sep.get_width() + s2.get_width()
                      + 24) // 2
        screen.blit(s1, (x, y))
        screen.blit(sep, (x + s1.get_width() + 12, y))
        screen.blit(s2, (x + s1.get_width() + 12 + sep.get_width() + 12, y))

    def _draw_arena(self, screen):
        grid_w = self.cell_size * COLS
        grid_h = self.cell_size * ROWS
        panel = pygame.Rect(self.grid_x - 6, self.grid_y - 6,
                            grid_w + 12, grid_h + 12)
        pygame.draw.rect(screen, COLORS["bg_medium"], panel, border_radius=10)
        pygame.draw.rect(screen, COLORS["border"], panel, 2, border_radius=10)

        # Subtle grid dots
        for x in range(COLS + 1):
            for y in range(ROWS + 1):
                px = self.grid_x + x * self.cell_size
                py = self.grid_y + y * self.cell_size
                screen.set_at((min(px, self.grid_x + grid_w - 1),
                               min(py, self.grid_y + grid_h - 1)),
                              COLORS["grid_color"])

    def _draw_snake(self, screen, snake, color, direction):
        pad = max(1, self.cell_size // 10)
        total = len(snake)
        for i, (x, y) in enumerate(snake):
            fade = 1.0 - 0.45 * (i / max(1, total - 1))
            seg_color = tuple(int(c * fade) for c in color)
            rect = pygame.Rect(self.grid_x + x * self.cell_size + pad,
                               self.grid_y + y * self.cell_size + pad,
                               self.cell_size - pad * 2,
                               self.cell_size - pad * 2)
            pygame.draw.rect(screen, seg_color, rect,
                             border_radius=max(2, self.cell_size // 4))
            if i == 0:
                # Head glow
                glow = pygame.Surface((self.cell_size * 2, self.cell_size * 2),
                                      pygame.SRCALPHA)
                pygame.draw.circle(glow, (*color, 45),
                                   (self.cell_size, self.cell_size),
                                   self.cell_size)
                screen.blit(glow, (rect.centerx - self.cell_size,
                                   rect.centery - self.cell_size))
                self._draw_eyes(screen, rect, direction)

    def _draw_eyes(self, screen, head_rect, direction):
        dx, dy = DIRECTIONS.get(direction, (1, 0))
        cx, cy = head_rect.center
        r = max(2, self.cell_size // 8)
        side_x = -dy * r * 2
        side_y = dx * r * 2
        fwd = self.cell_size // 5
        for side in (-1, 1):
            ex = int(cx + dx * fwd + side_x * side * 0.6)
            ey = int(cy + dy * fwd + side_y * side * 0.6)
            pygame.draw.circle(screen, COLORS["text_white"], (ex, ey), r)
            pygame.draw.circle(screen, (10, 10, 20),
                               (ex + dx, ey + dy), max(1, r // 2))

    def _draw_apple(self, screen):
        if not self.apple or self.game_over:
            return
        cx, cy = self._cell_center(self.apple[0], self.apple[1])
        pulse = 1.0 + 0.15 * math.sin(self.anim_time * 5)
        radius = int(self.cell_size * 0.32 * pulse)

        glow = pygame.Surface((self.cell_size * 2, self.cell_size * 2),
                              pygame.SRCALPHA)
        pygame.draw.circle(glow, (*APPLE_COLOR, 60),
                           (self.cell_size, self.cell_size), radius * 2)
        screen.blit(glow, (cx - self.cell_size, cy - self.cell_size))

        pygame.draw.circle(screen, APPLE_COLOR, (cx, cy), radius)
        pygame.draw.circle(screen, (255, 160, 160), (cx, cy),
                           max(2, radius // 2), 2)
