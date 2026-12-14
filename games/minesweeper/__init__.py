"""Minesweeper - registration and localization."""

from games.registry import register_game
from core.localization import register_strings

register_strings({
    "minesweeper": {
        "en": "Minesweeper",
        "ru": "Сапёр",
    },
    "minesweeper_desc": {
        "en": "Clear the field without hitting a mine",
        "ru": "Очисти поле, не подорвавшись на мине",
    },
    "minesweeper_difficulty": {
        "en": "Difficulty",
        "ru": "Сложность",
    },
    "minesweeper_easy": {
        "en": "🟢  Easy (9×9, 10 mines)",
        "ru": "🟢  Легко (9×9, 10 мин)",
    },
    "minesweeper_medium": {
        "en": "🟡  Medium (12×12, 22 mines)",
        "ru": "🟡  Средне (12×12, 22 мины)",
    },
    "minesweeper_hard": {
        "en": "🔴  Hard (16×16, 40 mines)",
        "ru": "🔴  Сложно (16×16, 40 мин)",
    },
    "minesweeper_new_game": {
        "en": "New game",
        "ru": "Новая игра",
    },
    "minesweeper_time": {
        "en": "Time",
        "ru": "Время",
    },
    "minesweeper_mines": {
        "en": "Mines",
        "ru": "Мины",
    },
    "minesweeper_level_easy": {
        "en": "Easy board",
        "ru": "Лёгкое поле",
    },
    "minesweeper_level_medium": {
        "en": "Medium board",
        "ru": "Среднее поле",
    },
    "minesweeper_level_hard": {
        "en": "Hard board",
        "ru": "Сложное поле",
    },
    "minesweeper_win": {
        "en": "Field cleared!",
        "ru": "Поле очищено!",
    },
    "minesweeper_lose": {
        "en": "Boom! You hit a mine",
        "ru": "Бум! Ты подорвался на мине",
    },
    "minesweeper_controls": {
        "en": "LMB — open • RMB — flag • R — restart",
        "ru": "ЛКМ — открыть • ПКМ — флаг • R — заново",
    },
    "minesweeper_first_click": {
        "en": "Click any cell to start",
        "ru": "Кликни по любой клетке, чтобы начать",
    },
})


def _create(engine, mode, **kwargs):
    from games.minesweeper.difficulty_select import MinesweeperDifficultySelect
    return MinesweeperDifficultySelect(engine, **kwargs)


register_game(
    game_id="minesweeper",
    name_key="minesweeper",
    desc_key="minesweeper_desc",
    create_func=_create,
    supports_local=True,
    supports_bot=False,
    supports_network=False,
    network_protocol="tcp",
)
