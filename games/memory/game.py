"""Memory game scene - find matching pairs (local, bot, LAN)."""

import math
import random

import pygame

from games.base_game import BaseGame
from games.memory.bot import THINK_DELAY, MemoryBot
from core.ui import Button, draw_title, get_font
from core.localization import get_text
from core.particles import ParticleSystem
from core.network import NetworkMessage
from settings import COLORS

GRID = 4
TOTAL = GRID * GRID

EMOJI_POOL = [
    "\U0001f34e", "\U0001f34c", "\U0001f347", "\U0001f353", "\U0001f352",
    "\U0001f349", "\U0001f34b", "\U0001f351", "\U0001f34d", "\U0001f3c0",
    "\U0001f3af", "\U0001f3b2", "\U0001f680", "\U0001f31f",
    "\U0001f381", "\U0001f984", "\U0001f419", "\U0001f98b", "\U0001f308",
    "\U0001f355", "\U0001f36a", "\U0001f433", "\U0001f335",
]

P1_COLOR = COLORS["x_color"]
P2_COLOR = COLORS["o_color"]


class MemoryGame(BaseGame):
    GAME_ID = "memory"

    def __init__(self, engine, mode="local", **kwargs):
        super().__init__(engine, mode, **kwargs)
        self.difficulty = kwargs.get("difficulty", "medium")

        self.deck = []
        self.flipped = set()    # face-up, not yet matched (max 2)
        self.matched = set()    # solved pairs
        self.scores = [0, 0]
        self.turn = 1
        self.resolving = False
        self.resolve_timer = 0.0
        self.game_over = False
        self.winner = None  # 1, 2 or None (draw)

        self.bot = MemoryBot(self.difficulty) if mode == "bot" else None
        self.bot_thinking = False
        self.bot_timer = 0.0

        # Layout and animation
        self.grid_x = 0
        self.grid_y = 0
        self.cell_size = 0
        self.gap = 0
        self.card_anims = [0.0] * TOTAL
        self.anim_time = 0
        self.hover_card = -1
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
        top_margin = 135
        bottom_margin = 95
        self.cell_size = max(30, min((w - 140) // GRID,
                                     (h - top_margin - bottom_margin) // GRID))
        self.gap = max(6, self.cell_size // 8)
        grid_w = self.cell_size * GRID + self.gap * (GRID - 1)
        grid_h = grid_w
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
        faces = random.sample(EMOJI_POOL, TOTAL // 2)
        self.deck = faces * 2
        random.shuffle(self.deck)
        self.flipped = set()
        self.matched = set()
        self.scores = [0, 0]
        self.turn = 1
        self.resolving = False
        self.resolve_timer = 0.0
        self.game_over = False
        self.winner = None
        self.card_anims = [0.0] * TOTAL
        self.bot_thinking = False
        self.bot_timer = 0.0
        if self.bot:
            self.bot = MemoryBot(self.difficulty)
        self._update_status()

    def _play_again(self):
        self._reset_game()
        self._build_buttons()
        if self.mode == "network":
            self.send_network_message({"type": "restart"})
            self._broadcast_state()

    # === Game logic ===

    def _flip(self, index):
        """Authoritative flip (runs on this machine as the rules engine)."""
        if self.game_over or self.resolving:
            return False
        if not (0 <= index < TOTAL):
            return False
        if index in self.flipped or index in self.matched:
            return False

        self.flipped.add(index)
        self._flip_effect(index)
        if self.mode == "bot" and self.bot:
            self.bot.remember(index, self.deck[index])

        if len(self.flipped) == 2:
            a, b = tuple(self.flipped)
            if self.deck[a] == self.deck[b]:
                self.matched.add(a)
                self.matched.add(b)
                self.scores[self.turn - 1] += 1
                self.flipped.clear()
                self._match_effect(a, b)
                self._check_game_over()
            else:
                self.resolving = True
                self.resolve_timer = 0.9

        self._update_status()
        return True

    def _check_game_over(self):
        if len(self.matched) < TOTAL:
            return
        self.game_over = True
        if self.scores[0] > self.scores[1]:
            self.winner = 1
        elif self.scores[1] > self.scores[0]:
            self.winner = 2
        else:
            self.winner = None

        if self.mode == "bot":
            self.record_result("win" if self.winner == 1
                               else "loss" if self.winner == 2 else "draw")
        elif self.mode == "network":
            self.record_result("win" if self.winner == self.my_player
                               else "loss" if self.winner is not None
                               else "draw")
        self._celebrate()
        self._build_buttons()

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
                    "memory_p1_wins" if self.winner == 1 else "memory_p2_wins",
                    self.lang)
        elif self.mode == "network":
            self.status_text = get_text(
                "your_turn" if self.turn == self.my_player else "opponent_turn",
                self.lang)
        elif self.mode == "bot":
            self.status_text = get_text(
                "bot_thinking" if self.turn == 2 else "your_turn", self.lang)
        else:
            self.status_text = get_text(
                "memory_p1_turn" if self.turn == 1 else "memory_p2_turn",
                self.lang)

    # === Effects ===

    def _card_center(self, index):
        col, row = index % GRID, index // GRID
        x = self.grid_x + col * (self.cell_size + self.gap)
        y = self.grid_y + row * (self.cell_size + self.gap)
        return (x + self.cell_size // 2, y + self.cell_size // 2)

    def _flip_effect(self, index):
        cx, cy = self._card_center(index)
        self.particles.emit(
            x=cx, y=cy, color=COLORS["primary"], count=8,
            speed=110, lifetime=0.5, size=2, glow=True, friction=0.9,
        )

    def _match_effect(self, a, b):
        for index in (a, b):
            cx, cy = self._card_center(index)
            self.particles.emit(
                x=cx, y=cy, color=COLORS["win_color"], count=18,
                speed=160, lifetime=0.9, size=3, glow=True, friction=0.93,
            )

    def _celebrate(self):
        w, h = self.engine.screen.get_size()
        for _ in range(3):
            self.particles.emit(
                x=w // 2, y=h // 2, color=COLORS["win_color"],
                count=35, speed=260, lifetime=2.0, size=5,
                glow=True, gravity=90, friction=0.96,
            )

    # === Network (host is authoritative) ===

    def _broadcast_state(self):
        if self.network_role != "host":
            return
        self.send_network_message({
            "type": "sync",
            "data": {
                "deck": self.deck,
                "flipped": list(self.flipped),
                "matched": list(self.matched),
                "scores": self.scores,
                "turn": self.turn,
                "resolving": self.resolving,
                "game_over": self.game_over,
                "winner": self.winner,
            },
        })

    def _apply_state(self, data):
        if data.get("deck"):
            self.deck = list(data["deck"])
        self.flipped = set(data.get("flipped", list(self.flipped)))
        self.matched = set(data.get("matched", list(self.matched)))
        if "scores" in data:
            self.scores = list(data["scores"])
        self.turn = data.get("turn", self.turn)
        self.resolving = data.get("resolving", False)
        was_over = self.game_over
        self.game_over = data.get("game_over", False)
        self.winner = data.get("winner")
        if self.game_over and not was_over:
            self.record_result("win" if self.winner == self.my_player
                               else "loss" if self.winner is not None
                               else "draw")
            self._celebrate()
        self._update_status()
        if self.game_over != was_over:
            self._build_buttons()

    def _update_network(self):
        msgs = self.get_network_messages()
        for msg in msgs:
            if not isinstance(msg, NetworkMessage):
                continue
            if msg.msg_type == "flip" and self.network_role == "host":
                index = msg.data.get("index")
                if (self.turn == 2 and not self.resolving
                        and isinstance(index, int)):
                    if self._flip(index):
                        self._broadcast_state()
            elif msg.msg_type == "sync":
                self._apply_state(msg.data)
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

            if event.type == pygame.MOUSEMOTION:
                self.hover_card = self._card_at_pos(event.pos)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self._on_click(self._card_at_pos(event.pos))

    def _card_at_pos(self, pos):
        mx, my = pos
        for index in range(TOTAL):
            col, row = index % GRID, index // GRID
            x = self.grid_x + col * (self.cell_size + self.gap)
            y = self.grid_y + row * (self.cell_size + self.gap)
            rect = pygame.Rect(x, y, self.cell_size, self.cell_size)
            if rect.collidepoint(mx, my):
                return index
        return -1

    def _on_click(self, index):
        if index < 0 or self.game_over or self.resolving:
            return
        if index in self.flipped or index in self.matched:
            return

        if self.mode == "local":
            self._flip(index)
        elif self.mode == "bot":
            if self.turn == 1:
                self._flip(index)
        elif self.mode == "network":
            if (self.turn == self.my_player and not self.is_disconnected
                    and self.network_role == "client"):
                self.send_network_message({"type": "flip",
                                           "data": {"index": index}})
            elif self.turn == self.my_player and self.network_role == "host":
                if self._flip(index):
                    self._broadcast_state()

    # === Update ===

    def update(self, dt):
        self.anim_time += dt
        self.update_disconnect(dt)

        # Card flip animation
        for i in range(TOTAL):
            target = 1.0 if (i in self.flipped or i in self.matched) else 0.0
            self.card_anims[i] += (target - self.card_anims[i]) * min(1, dt * 12)

        # Resolve timer (host/local machine that runs the rules)
        if self.resolving and (self.mode != "network"
                               or self.network_role == "host"):
            self.resolve_timer -= dt
            if self.resolve_timer <= 0:
                self.flipped.clear()
                self.resolving = False
                self.turn = 2 if self.turn == 1 else 1
                self._update_status()
                if self.mode == "network":
                    self._broadcast_state()

        # Bot thinking
        if self.mode == "bot" and not self.game_over and self.turn == 2:
            if self.bot_thinking:
                self.bot_timer -= dt
                if self.bot_timer <= 0:
                    self.bot_thinking = False
                    move = self.bot.choose_flip(self.deck, self.flipped,
                                                self.matched)
                    if move is not None:
                        self._flip(move)
                    if (not self.game_over and not self.resolving
                            and self.turn == 2):
                        self.bot_thinking = True
                        self.bot_timer = THINK_DELAY[self.difficulty] * 0.7
            elif not self.resolving:
                self.bot_thinking = True
                self.bot_timer = THINK_DELAY[self.difficulty]

        if self.mode == "network" and not self.is_disconnected:
            self._update_network()

        self.particles.update(dt)
        for btn in self.buttons:
            btn.update(dt)

    # === Drawing ===

    def draw(self, screen):
        w, h = screen.get_size()

        draw_title(screen, get_text("memory", self.lang), y=12, font_size=30)

        # Ping (network mode)
        if self.mode == "network" and not self.is_disconnected:
            ping = self.get_ping()
            ping_font = get_font(14)
            ping_color = COLORS["accent"] if ping < 100 else (
                COLORS["warning"] if ping < 300 else COLORS["danger"])
            ping_surf = ping_font.render(f"\U0001f3d3 {ping}ms", True, ping_color)
            screen.blit(ping_surf, (w - ping_surf.get_width() - 15, 15))

        self._draw_score(screen)

        # Status
        if self.game_over:
            color = COLORS["win_color"] if (
                self.winner is None or self.winner == (
                    self.my_player or 1)) else COLORS["danger"]
        elif self.mode == "network":
            color = (COLORS["accent"] if self.turn == self.my_player
                     else COLORS["text_gray"])
        else:
            color = P1_COLOR if self.turn == 1 else P2_COLOR
        status = get_font(21, bold=True).render(self.status_text, True, color)
        screen.blit(status, (w // 2 - status.get_width() // 2, 92))

        for index in range(TOTAL):
            self._draw_card(screen, index)

        self.particles.draw(screen)
        for btn in self.buttons:
            btn.draw(screen)

        self.draw_disconnect_overlay(screen)

    def _draw_score(self, screen):
        w, _ = screen.get_size()
        font = get_font(26, bold=True)
        s1 = font.render(str(self.scores[0]), True, P1_COLOR)
        sep = font.render(":", True, COLORS["text_gray"])
        s2 = font.render(str(self.scores[1]), True, P2_COLOR)
        y = 52
        x = w // 2 - (s1.get_width() + sep.get_width() + s2.get_width()
                      + 24) // 2
        screen.blit(s1, (x, y))
        screen.blit(sep, (x + s1.get_width() + 12, y))
        screen.blit(s2, (x + s1.get_width() + 12 + sep.get_width() + 12, y))

    def _draw_card(self, screen, index):
        col, row = index % GRID, index // GRID
        x = self.grid_x + col * (self.cell_size + self.gap)
        y = self.grid_y + row * (self.cell_size + self.gap)
        anim = self.card_anims[index]

        # Flip squash: width collapses at the middle of the animation
        w_scale = max(0.06, abs(math.cos(anim * math.pi)))
        face_up = anim >= 0.5

        draw_w = max(6, int(self.cell_size * w_scale))
        rect = pygame.Rect(0, 0, draw_w, self.cell_size)
        rect.center = (x + self.cell_size // 2, y + self.cell_size // 2)

        is_matched = index in self.matched
        hover = (index == self.hover_card and not face_up
                 and self._can_flip(index))

        if face_up:
            bg = COLORS["bg_light"] if not is_matched else (25, 60, 45)
            border = (COLORS["win_color"] if is_matched else COLORS["primary"])
        else:
            bg = COLORS["bg_medium"] if not hover else COLORS["bg_light"]
            border = (COLORS["primary"] if hover else COLORS["border"])

        pygame.draw.rect(screen, bg, rect, border_radius=10)
        pygame.draw.rect(screen, border, rect, 2, border_radius=10)

        if face_up and self.deck:
            emoji = self.deck[index]
            font = get_font(int(self.cell_size * 0.5))
            face = font.render(emoji, True, COLORS["text_white"])
            if face.get_width() > 2:
                screen.blit(face, (rect.centerx - face.get_width() // 2,
                                   rect.centery - face.get_height() // 2))
            else:
                # Emoji font missing: fall back to a colored gem.
                pygame.draw.circle(screen,
                                   COLORS["win_color"] if is_matched
                                   else COLORS["secondary"],
                                   rect.center, self.cell_size // 4)
        elif not face_up:
            # Card back pattern
            dot = max(2, self.cell_size // 12)
            pygame.draw.circle(screen, COLORS["border_light"],
                               rect.center, dot)

    def _can_flip(self, index):
        if self.game_over or self.resolving:
            return False
        if index in self.flipped or index in self.matched:
            return False
        if self.mode == "bot":
            return self.turn == 1
        if self.mode == "network":
            return self.turn == self.my_player and not self.is_disconnected
        return True
