"""Statistics scene."""

import pygame
from core.scene import Scene
from core.ui import Button, draw_title, get_font
from core.localization import get_text
from games.registry import get_registered_games
from settings import COLORS, load_stats, save_stats

ENTRY_HEIGHT = 167


class StatsScene(Scene):
    def __init__(self, engine):
        super().__init__(engine)
        self.buttons = []
        self.stats = {}
        self.scroll = 0.0
        self.scroll_target = 0.0
        self.max_scroll = 0.0

    def on_enter(self, **kwargs):
        self.stats = load_stats()
        self.scroll = 0.0
        self.scroll_target = 0.0
        self._build_ui()

    def on_resume(self):
        self.stats = load_stats()
        self._build_ui()

    def on_resize(self, w, h):
        self._build_ui()

    def _build_ui(self):
        w, h = self.engine.screen.get_size()
        cx = w // 2

        self.buttons = [
            Button(cx - 170, h - 80, 160, 50,
                   get_text("reset_stats", self.lang), font_size=16,
                   color=COLORS["bg_light"],
                   hover_color=(120, 30, 30),
                   on_click=self._reset),
            Button(cx + 10, h - 80, 160, 50,
                   get_text("back", self.lang), font_size=20,
                   color=COLORS["bg_light"],
                   hover_color=(80, 30, 30),
                   on_click=lambda: self.engine.pop_scene()),
        ]
        self._update_scroll_bounds()

    def _reset(self):
        self.stats = {}
        self.scroll = 0.0
        self.scroll_target = 0.0
        save_stats(self.stats)
        self._update_scroll_bounds()

    def _content_height(self):
        games = get_registered_games()
        count = sum(1 for game_id in games if self.stats.get(game_id))
        return 120 + count * ENTRY_HEIGHT

    def _update_scroll_bounds(self):
        _, h = self.engine.screen.get_size()
        self.max_scroll = max(0.0, self._content_height() - (h - 100))
        self.scroll_target = max(0.0, min(self.max_scroll, self.scroll_target))
        self.scroll = max(0.0, min(self.max_scroll, self.scroll))

    def handle_events(self, events):
        for event in events:
            for btn in self.buttons:
                btn.handle_event(event)
            if event.type == pygame.MOUSEWHEEL:
                self.scroll_target = max(
                    0.0, min(self.max_scroll,
                             self.scroll_target - event.y * 50))
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.engine.pop_scene()

    def update(self, dt):
        self._update_scroll_bounds()
        self.scroll += (self.scroll_target - self.scroll) * min(1, dt * 12)
        for btn in self.buttons:
            btn.update(dt)

    def draw(self, screen):
        w, h = screen.get_size()
        cx = w // 2

        draw_title(screen, get_text("stats_title", self.lang),
                   y=30, font_size=38)

        games = get_registered_games()
        font_title = get_font(24, bold=True)
        font_stat = get_font(20)

        if not self.stats:
            no_stats = get_font(22).render(
                get_text("no_stats", self.lang), True, COLORS["text_dark"]
            )
            screen.blit(no_stats, (cx - no_stats.get_width() // 2, h // 2 - 20))
        else:
            clip = screen.get_clip()
            screen.set_clip(pygame.Rect(0, 100, w, h - 190))
            y = 120 - int(self.scroll)

            for game_id, game_info in games.items():
                game_stats = self.stats.get(game_id, {})
                if not game_stats:
                    continue

                name = get_text(game_info["name_key"], self.lang)
                title_surf = font_title.render(name, True, COLORS["primary"])
                screen.blit(title_surf, (cx - 200, y))
                y += 35

                wins = game_stats.get("wins", 0)
                losses = game_stats.get("losses", 0)
                draws = game_stats.get("draws", 0)
                total = wins + losses + draws

                stats_items = [
                    (get_text("wins", self.lang), str(wins), COLORS["accent"]),
                    (get_text("losses", self.lang), str(losses),
                     COLORS["danger"]),
                    (get_text("draws", self.lang), str(draws),
                     COLORS["warning"]),
                    (get_text("total_games", self.lang), str(total),
                     COLORS["text_gray"]),
                ]

                for label, value, color in stats_items:
                    surf = font_stat.render(f"{label}: ", True,
                                            COLORS["text_gray"])
                    screen.blit(surf, (cx - 180, y))
                    val_surf = font_stat.render(value, True, color)
                    screen.blit(val_surf, (cx - 180 + surf.get_width(), y))
                    y += 28

                y += 20

            screen.set_clip(clip)

            if self.max_scroll > 0:
                self._draw_scrollbar(screen, h)

        for btn in self.buttons:
            btn.draw(screen)

    def _draw_scrollbar(self, screen, h):
        track = pygame.Rect(screen.get_width() - 18, 110, 8, h - 210)
        pygame.draw.rect(screen, COLORS["bg_dark"], track, border_radius=4)
        visible_ratio = track.height / (track.height + self.max_scroll)
        bar_h = max(30, int(track.height * visible_ratio))
        bar_y = track.y + int(
            (self.scroll / self.max_scroll) * (track.height - bar_h))
        pygame.draw.rect(screen, COLORS["border_light"],
                         (track.x, bar_y, track.width, bar_h),
                         border_radius=4)
