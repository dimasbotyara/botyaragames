"""Gomoku (Five in a Row) - registration and localization."""

from games.registry import register_game
from core.localization import register_strings

register_strings({
    "gomoku": {
        "en": "Gomoku",
        "ru": "Пять в ряд",
    },
    "gomoku_desc": {
        "en": "Line up five stones in a row",
        "ru": "Выстрой пять камней в ряд",
    },
    "gomoku_difficulty": {
        "en": "Difficulty",
        "ru": "Сложность",
    },
    "gomoku_easy": {
        "en": "🟢  Easy",
        "ru": "🟢  Легко",
    },
    "gomoku_medium": {
        "en": "🟡  Medium",
        "ru": "🟡  Средне",
    },
    "gomoku_hard": {
        "en": "🔴  Hard",
        "ru": "🔴  Сложно",
    },
    "gomoku_p1_turn": {
        "en": "Blue's turn",
        "ru": "Ход синего",
    },
    "gomoku_p2_turn": {
        "en": "Pink's turn",
        "ru": "Ход розового",
    },
    "gomoku_p1_wins": {
        "en": "Blue wins!",
        "ru": "Синий победил!",
    },
    "gomoku_p2_wins": {
        "en": "Pink wins!",
        "ru": "Розовый победил!",
    },
})


def _create(engine, mode, **kwargs):
    if mode == "bot":
        from games.gomoku.difficulty_select import GomokuDifficultySelect
        return GomokuDifficultySelect(engine, **kwargs)
    from games.gomoku.game import GomokuGame
    return GomokuGame(engine, mode, **kwargs)


register_game(
    game_id="gomoku",
    name_key="gomoku",
    desc_key="gomoku_desc",
    create_func=_create,
    supports_local=True,
    supports_bot=True,
    supports_network=True,
    network_protocol="tcp",
)
