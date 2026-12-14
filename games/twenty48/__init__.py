"""2048 - registration and localization."""

from games.registry import register_game
from core.localization import register_strings

register_strings({
    "twenty48": {
        "en": "2048",
        "ru": "2048",
    },
    "twenty48_desc": {
        "en": "Slide tiles and reach the 2048 tile",
        "ru": "Сдвигай плитки и собери 2048",
    },
    "twenty48_score": {
        "en": "Score",
        "ru": "Счёт",
    },
    "twenty48_best": {
        "en": "Best",
        "ru": "Рекорд",
    },
    "twenty48_controls": {
        "en": "Arrows / WASD — slide • R — restart • ESC — exit",
        "ru": "Стрелки / WASD — сдвиг • R — заново • ESC — выход",
    },
    "twenty48_reached": {
        "en": "You reached 2048!",
        "ru": "Ты собрал 2048!",
    },
    "twenty48_continue": {
        "en": "Keep playing",
        "ru": "Продолжить",
    },
    "twenty48_no_moves": {
        "en": "No moves left!",
        "ru": "Ходов больше нет!",
    },
    "twenty48_restart": {
        "en": "New game",
        "ru": "Новая игра",
    },
})


def _create(engine, mode, **kwargs):
    from games.twenty48.game import Twenty48Game
    return Twenty48Game(engine, mode, **kwargs)


register_game(
    game_id="twenty48",
    name_key="twenty48",
    desc_key="twenty48_desc",
    create_func=_create,
    supports_local=True,
    supports_bot=False,
    supports_network=False,
    network_protocol="tcp",
)
