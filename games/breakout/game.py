"""Breakout game scene - bounce the ball and clear every brick."""

import math
import random

import pygame

from games.base_game import BaseGame
from core.ui import Button, draw_title, get_font
from core.localization import get_text
from core.particles import ParticleSystem
from settings import COLORS

ROW_COLORS = [
    (0, 200, 255),
    (100, 255, 150),
    (255, 220, 70),
    (255, 150, 60),
    (255, 90, 150),
    (180, 110, 255),
]
ROWS = 6
COLS = 10
START_LIVES = 3
BASE_SPEED = 340
MAX_SPEED = 640


class BreakoutGame(BaseGame):
    GAME_ID = "breakout"

    def __init__(self, engine, mode="local", **kwargs):
        super().__init__(engine, mode, **kwargs)
        self.score = 0
        self.lives = START_LIVES
        self.state = "ready"  # ready, playing, won, game_over
        self.result_recorded = False

        self.paddle = pygame.Rect(0, 0, 120, 14)
        self.paddle_x = 0.0
        self.ball = {"x": 0.0, "y": 0.0, "vx": 0.0, "vy": 0.0, "r": 7.0}
        self.bricks = []
        self.mouse_x = None

        self.top = 110
        self.brick_w = 70
        self.brick_h = 22
        self.brick_gap = 6
        self.grid_x = 0
        self.brick_y = 130

        self.shake = 0.0
        self.anim_time = 0.0
        self.hits = 0
        self.particles = ParticleSystem()
        self.buttons = []

    # === Setup ===

    def on_enter(self, **kwargs):
        self._calc_layout()
        self._reset_game()

    def on_resize(self, w, h):
        self._calc_layout()
        self._clamp_paddle()
        self._build_buttons()

    def _calc_layout(self):
        w, h = self.engine.screen.get_size()
        self.top = 100
        self.brick_gap = max(4, w // 240)
        self.brick_w = max(20, min(92, (w - 100 - self.brick_gap * (COLS - 1))
                                   // COLS))
        self.brick_h = max(12, int(self.brick_w * 0.32))
        grid_w = self.brick_w * COLS + self.brick_gap * (COLS - 1)
        self.grid_x = (w - grid_w) // 2
        self.brick_y = 128

        self.paddle.w = max(80, min(190, w // 7))
        self.paddle.h = max(10, h // 70)
        self.paddle.y = h - 62
        self.ball["r"] = max(5.0, min(10.0, w / 150))

    def _build_buttons(self):
        w, h = self.engine.screen.get_size()
        cx = w // 2
        self.buttons = []
        if self.state in ("won", "game_over"):
            self.buttons = [
                Button(cx - 170, h - 70, 160, 48,
                       get_text("play_again", self.lang), font_size=19,
                       hover_color=COLORS["primary_dark"],
                       on_click=self._new_game),
                Button(cx + 10, h - 70, 160, 48,
                       get_text("back", self.lang), font_size=19,
                       color=COLORS["bg_light"],
                       hover_color=(80, 30, 30),
                       on_click=self.exit_game),
            ]

    def _new_game(self):
        self._reset_game()

    def _reset_game(self):
        w, h = self.engine.screen.get_size()
        self.score = 0
        self.lives = START_LIVES
        self.hits = 0
        self.state = "ready"
        self.result_recorded = False
        self.bricks = [{"row": row, "col": col, "alive": True}
                       for row in range(ROWS) for col in range(COLS)]
        self.paddle.centerx = w // 2
        self.paddle_x = float(self.paddle.centerx)
        self.ball["vx"] = 0.0
        self.ball["vy"] = 0.0
        self._stick_ball()
        self._build_buttons()

    def _stick_ball(self):
        self.ball["x"] = float(self.paddle.centerx)
        self.ball["y"] = float(self.paddle.top - self.ball["r"] - 2)

    def _clamp_paddle(self):
        w = self.engine.screen.get_width()
        half = self.paddle.w // 2
        self.paddle_x = max(half, min(w - half, self.paddle_x))
        self.paddle.centerx = int(self.paddle_x)

    # === Rules ===

    def _launch(self):
        if self.state != "ready":
            return
        angle = math.radians(random.choice([-1, 1]) * random.uniform(20, 55))
        speed = BASE_SPEED
        self.ball["vx"] = math.sin(angle) * speed
        self.ball["vy"] = -abs(math.cos(angle) * speed)
        self.state = "playing"

    def _ball_rect(self):
        r = self.ball["r"]
        return pygame.Rect(self.ball["x"] - r, self.ball["y"] - r,
                           r * 2, r * 2)

    def _brick_rect(self, row, col):
        return pygame.Rect(
            self.grid_x + col * (self.brick_w + self.brick_gap),
            self.brick_y + row * (self.brick_h + self.brick_gap),
            self.brick_w, self.brick_h)

    def _ball_speed(self):
        return math.hypot(self.ball["vx"], self.ball["vy"])

    def _speed_up(self, factor=1.015):
        speed = self._ball_speed()
        if speed <= 0:
            return
        target = min(MAX_SPEED, speed * factor)
        self.ball["vx"] *= target / speed
        self.ball["vy"] *= target / speed

    def _lose_life(self):
        self.lives -= 1
        w, h = self.engine.screen.get_size()
        self.particles.emit(
            x=self.ball["x"], y=h - 20, color=COLORS["danger"], count=24,
            speed=180, lifetime=0.8, size=3, glow=True, friction=0.92,
        )
        self.shake = 0.35
        if self.lives <= 0:
            self.state = "game_over"
            if not self.result_recorded:
                self.record_result("loss")
                self.result_recorded = True
            self._build_buttons()
        else:
            self.state = "ready"
            self.ball["vx"] = 0.0
            self.ball["vy"] = 0.0
            self.paddle.centerx = w // 2
            self.paddle_x = float(self.paddle.centerx)
            self._stick_ball()

    def _hit_brick(self, brick):
        rect = self._brick_rect(brick["row"], brick["col"])
        brick["alive"] = False
        self.hits += 1
        self.score += 10 * (ROWS - brick["row"])
        color = ROW_COLORS[brick["row"] % len(ROW_COLORS)]
        self.particles.emit(
            x=rect.centerx, y=rect.centery, color=color, count=14,
            speed=160, lifetime=0.7, size=3, glow=True,
            gravity=120, friction=0.94,
        )
        self.shake = max(self.shake, 0.12)

        # Bounce off the face that was hit.
        ball = self.ball
        dx = ball["x"] - rect.centerx
        dy = ball["y"] - rect.centery
        if abs(dx) / max(1, rect.width) > abs(dy) / max(1, rect.height):
            ball["vx"] = abs(ball["vx"]) * (1 if dx > 0 else -1)
        else:
            ball["vy"] = abs(ball["vy"]) * (1 if dy > 0 else -1)
        self._speed_up()

        if not any(b["alive"] for b in self.bricks):
            self.state = "won"
            if not self.result_recorded:
                self.record_result("win")
                self.result_recorded = True
            w, h = self.engine.screen.get_size()
            for _ in range(3):
                self.particles.emit(
                    x=w // 2, y=h // 2, color=COLORS["win_color"],
                    count=35, speed=260, lifetime=1.8, size=4,
                    glow=True, gravity=90, friction=0.96,
                )
            self._build_buttons()

    def _handle_ball_step(self):
        ball = self.ball
        w, h = self.engine.screen.get_size()
        r = ball["r"]

        # Walls.
        if ball["x"] - r < 8:
            ball["x"] = 8 + r
            ball["vx"] = abs(ball["vx"])
        elif ball["x"] + r > w - 8:
            ball["x"] = w - 8 - r
            ball["vx"] = -abs(ball["vx"])
        if ball["y"] - r < self.top - 30:
            ball["y"] = self.top - 30 + r
            ball["vy"] = abs(ball["vy"])

        # Ball fell below the paddle.
        if ball["y"] - r > h:
            self._lose_life()
            return

        ball_rect = self._ball_rect()

        # Paddle.
        if ball["vy"] > 0 and ball_rect.colliderect(self.paddle):
            ball["y"] = self.paddle.top - r
            speed = min(MAX_SPEED, self._ball_speed() * 1.02)
            offset = (ball["x"] - self.paddle.centerx) / (self.paddle.w / 2)
            offset = max(-1.0, min(1.0, offset))
            vx = speed * offset * 0.85
            if abs(vx) < speed * 0.22:
                vx = math.copysign(speed * 0.22, vx or 1)
            vy = -math.sqrt(max(0.0, speed * speed - vx * vx))
            ball["vx"], ball["vy"] = vx, vy
            self.particles.emit(
                x=ball["x"], y=self.paddle.top, color=COLORS["primary"],
                count=6, speed=70, lifetime=0.3, size=2, glow=True,
            )

        # Bricks.
        for brick in self.bricks:
            if not brick["alive"]:
                continue
            if ball_rect.colliderect(self._brick_rect(brick["row"],
                                                      brick["col"])):
                self._hit_brick(brick)
                break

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
                if event.key == pygame.K_r and self.state in ("won", "game_over"):
                    self._new_game()
                    continue
                if event.key == pygame.K_SPACE:
                    if self.state == "ready":
                        self._launch()
                    elif self.state in ("won", "game_over"):
                        self._new_game()

            if event.type == pygame.MOUSEMOTION:
                self.mouse_x = event.pos[0]
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.mouse_x = event.pos[0]
                if self.state == "ready":
                    self._launch()

    # === Update ===

    def update(self, dt):
        self.anim_time += dt
        self.shake = max(0.0, self.shake - dt)
        w, _ = self.engine.screen.get_size()

        # Paddle control: follow the mouse, arrows as a fallback.
        keys = pygame.key.get_pressed()
        if keys[pygame.K_LEFT]:
            self.paddle_x -= 620 * dt
            self.mouse_x = None
        if keys[pygame.K_RIGHT]:
            self.paddle_x += 620 * dt
            self.mouse_x = None
        if self.mouse_x is not None:
            self.paddle_x += (self.mouse_x - self.paddle_x) * min(1, dt * 18)
        self.paddle_x = max(self.paddle.w // 2,
                            min(w - self.paddle.w // 2, self.paddle_x))
        self.paddle.centerx = int(self.paddle_x)

        if self.state == "ready":
            self._stick_ball()
        elif self.state == "playing":
            speed = self._ball_speed()
            steps = max(1, int(speed * dt / 6) + 1)
            step_dt = dt / steps
            for _ in range(steps):
                if self.state != "playing":
                    break
                self.ball["x"] += self.ball["vx"] * step_dt
                self.ball["y"] += self.ball["vy"] * step_dt
                self._handle_ball_step()

        self.particles.update(dt)
        for btn in self.buttons:
            btn.update(dt)

    # === Drawing ===

    def draw(self, screen):
        w, h = screen.get_size()

        draw_title(screen, get_text("breakout", self.lang), y=10, font_size=30)
        self._draw_hud(screen)

        sx = sy = 0
        if self.shake > 0:
            amount = int(6 * min(1.0, self.shake / 0.2))
            sx = random.randint(-amount, amount)
            sy = random.randint(-amount, amount)

        offset = (sx, sy)
        self._draw_bricks(screen, offset)
        self._draw_paddle(screen, offset)
        self._draw_ball(screen, offset)
        self.particles.draw(screen)

        if self.state == "ready":
            text = get_font(20, bold=True).render(
                get_text("breakout_launch", self.lang), True,
                COLORS["text_white"])
            screen.blit(text, (w // 2 - text.get_width() // 2,
                               h - 120))
        elif self.state == "won":
            self._draw_overlay(screen, get_text("breakout_won", self.lang),
                               COLORS["win_color"])
        elif self.state == "game_over":
            self._draw_overlay(screen, get_text("breakout_lost", self.lang),
                               COLORS["danger"])

        if self.state not in ("won", "game_over"):
            hint = get_font(13).render(
                get_text("breakout_controls", self.lang), True,
                COLORS["text_dark"])
            screen.blit(hint, (w // 2 - hint.get_width() // 2, h - 22))

        for btn in self.buttons:
            btn.draw(screen)

        self.draw_disconnect_overlay(screen)

    def _draw_hud(self, screen):
        w, _ = screen.get_size()
        font = get_font(20, bold=True)
        label_font = get_font(13)

        score_label = label_font.render(
            get_text("breakout_score", self.lang).upper(), True,
            COLORS["text_gray"])
        score_val = font.render(str(self.score), True, COLORS["text_white"])
        screen.blit(score_label, (30, 56))
        screen.blit(score_val, (30, 70))

        lives_label = label_font.render(
            get_text("breakout_lives", self.lang).upper(), True,
            COLORS["text_gray"])
        screen.blit(lives_label, (w - 160, 56))
        for i in range(self.lives):
            color = COLORS["accent"] if i == 0 else COLORS["text_gray"]
            pygame.draw.circle(screen, color, (w - 150 + i * 26, 84), 8)
            pygame.draw.circle(screen, (10, 10, 20),
                               (w - 150 + i * 26, 84), 8, 2)

        level = self.hits // 12 + 1
        lvl = get_font(15).render(
            f"{get_text('breakout_level', self.lang)} {level}",
            True, COLORS["primary"])
        screen.blit(lvl, (w // 2 - lvl.get_width() // 2, 68))

    def _draw_bricks(self, screen, offset):
        for brick in self.bricks:
            if not brick["alive"]:
                continue
            rect = self._brick_rect(brick["row"], brick["col"]).move(*offset)
            color = ROW_COLORS[brick["row"] % len(ROW_COLORS)]
            light = tuple(min(255, c + 55) for c in color)

            glow = pygame.Surface((rect.width + 10, rect.height + 10),
                                  pygame.SRCALPHA)
            pygame.draw.rect(glow, (*color, 45), glow.get_rect(),
                             border_radius=8)
            screen.blit(glow, (rect.x - 5, rect.y - 5))

            pygame.draw.rect(screen, color, rect, border_radius=6)
            top_strip = pygame.Rect(rect.x + 3, rect.y + 3,
                                    rect.width - 6, max(2, rect.height // 4))
            pygame.draw.rect(screen, light, top_strip, border_radius=3)
            pygame.draw.rect(screen, (12, 12, 22), rect, 2, border_radius=6)

    def _draw_paddle(self, screen, offset):
        rect = self.paddle.move(*offset)
        glow = pygame.Surface((rect.width + 24, rect.height + 24),
                              pygame.SRCALPHA)
        pygame.draw.rect(glow, (*COLORS["primary"], 45), glow.get_rect(),
                         border_radius=12)
        screen.blit(glow, (rect.x - 12, rect.y - 12))

        pygame.draw.rect(screen, COLORS["primary_dark"], rect,
                         border_radius=rect.height // 2)
        inner = rect.inflate(-8, -rect.height // 2)
        inner.centery = rect.centery
        pygame.draw.rect(screen, COLORS["primary"], inner,
                         border_radius=inner.height // 2)
        pygame.draw.rect(screen, (12, 12, 22), rect, 2,
                         border_radius=rect.height // 2)

    def _draw_ball(self, screen, offset):
        x = int(self.ball["x"]) + offset[0]
        y = int(self.ball["y"]) + offset[1]
        r = int(self.ball["r"])
        glow_r = r * 3
        glow = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
        pygame.draw.circle(glow, (*COLORS["primary"], 60),
                           (glow_r, glow_r), glow_r)
        screen.blit(glow, (x - glow_r, y - glow_r))
        pygame.draw.circle(screen, COLORS["text_white"], (x, y), r)
        pygame.draw.circle(screen, COLORS["primary"],
                           (x - max(1, r // 3), y - max(1, r // 3)),
                           max(1, r // 3))

    def _draw_overlay(self, screen, text, color):
        w, h = screen.get_size()
        overlay = pygame.Surface((w, h), pygame.SRCALPHA)
        overlay.fill((*COLORS["bg_dark"], 170))
        screen.blit(overlay, (0, 0))

        title = get_font(40, bold=True).render(text, True, color)
        screen.blit(title, (w // 2 - title.get_width() // 2, h // 2 - 100))

        score = get_font(22).render(
            f"{get_text('breakout_score', self.lang)}: {self.score}",
            True, COLORS["text_white"])
        screen.blit(score, (w // 2 - score.get_width() // 2, h // 2 - 30))
