"""Breakout (Arkanoid) - registration and localization."""

from games.registry import register_game
from core.localization import register_strings

register_strings({
    "breakout": {
        "en": "Breakout",
        "ru": "Арканоид",
    },
    "breakout_desc": {
        "en": "Smash every brick with the ball",
        "ru": "Разбей все кирпичи мячом",
    },
    "breakout_score": {
        "en": "Score",
        "ru": "Счёт",
    },
    "breakout_lives": {
        "en": "Lives",
        "ru": "Жизни",
    },
    "breakout_launch": {
        "en": "Click or press SPACE to launch",
        "ru": "Клик или ПРОБЕЛ — запуск мяча",
    },
    "breakout_controls": {
        "en": "Move: mouse / ← → • ESC — exit",
        "ru": "Управление: мышь / ← → • ESC — выход",
    },
    "breakout_won": {
        "en": "All bricks destroyed!",
        "ru": "Все кирпичи разбиты!",
    },
    "breakout_lost": {
        "en": "Out of lives!",
        "ru": "Жизни закончились!",
    },
    "breakout_level": {
        "en": "Level",
        "ru": "Уровень",
    },
})


def _create(engine, mode, **kwargs):
    from games.breakout.game import BreakoutGame
    return BreakoutGame(engine, mode, **kwargs)


register_game(
    game_id="breakout",
    name_key="breakout",
    desc_key="breakout_desc",
    create_func=_create,
    supports_local=True,
    supports_bot=False,
    supports_network=False,
    network_protocol="tcp",
)
