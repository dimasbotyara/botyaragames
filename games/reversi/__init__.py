"""Reversi (Othello) - registration and localization."""

from games.registry import register_game
from core.localization import register_strings

register_strings({
    "reversi": {
        "en": "Reversi",
        "ru": "Реверси",
    },
    "reversi_desc": {
        "en": "Flip discs and own the board",
        "ru": "Переворачивай диски и захвати поле",
    },
    "reversi_difficulty": {
        "en": "Difficulty",
        "ru": "Сложность",
    },
    "reversi_easy": {
        "en": "🟢  Easy",
        "ru": "🟢  Легко",
    },
    "reversi_medium": {
        "en": "🟡  Medium",
        "ru": "🟡  Средне",
    },
    "reversi_hard": {
        "en": "🔴  Hard",
        "ru": "🔴  Сложно",
    },
    "reversi_p1_turn": {
        "en": "Blue's turn",
        "ru": "Ход синего",
    },
    "reversi_p2_turn": {
        "en": "Pink's turn",
        "ru": "Ход розового",
    },
    "reversi_p1_wins": {
        "en": "Blue wins!",
        "ru": "Синий победил!",
    },
    "reversi_p2_wins": {
        "en": "Pink wins!",
        "ru": "Розовый победил!",
    },
    "reversi_blue": {
        "en": "Blue",
        "ru": "Синий",
    },
    "reversi_pink": {
        "en": "Pink",
        "ru": "Розовый",
    },
    "reversi_bot_name": {
        "en": "Bot",
        "ru": "Бот",
    },
    "reversi_passes": {
        "en": "{} has no moves and passes",
        "ru": "{} не может ходить и пропускает ход",
    },
})


def _create(engine, mode, **kwargs):
    if mode == "bot":
        from games.reversi.difficulty_select import ReversiDifficultySelect
        return ReversiDifficultySelect(engine, **kwargs)
    from games.reversi.game import ReversiGame
    return ReversiGame(engine, mode, **kwargs)


register_game(
    game_id="reversi",
    name_key="reversi",
    desc_key="reversi_desc",
    create_func=_create,
    supports_local=True,
    supports_bot=True,
    supports_network=True,
    network_protocol="tcp",
)
