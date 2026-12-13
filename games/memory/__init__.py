"""Memory - registration and localization."""

from games.registry import register_game
from core.localization import register_strings

register_strings({
    "memory": {
        "en": "Memory",
        "ru": "Память",
    },
    "memory_desc": {
        "en": "Find all the matching pairs!",
        "ru": "Найди все пары!",
    },
    "memory_p1_turn": {
        "en": "Player 1's turn",
        "ru": "Ход игрока 1",
    },
    "memory_p2_turn": {
        "en": "Player 2's turn",
        "ru": "Ход игрока 2",
    },
    "memory_p1_wins": {
        "en": "Player 1 wins!",
        "ru": "Игрок 1 победил!",
    },
    "memory_p2_wins": {
        "en": "Player 2 wins!",
        "ru": "Игрок 2 победил!",
    },
    "memory_pairs": {
        "en": "Pairs: {}",
        "ru": "Пары: {}",
    },
    "memory_difficulty": {
        "en": "Difficulty",
        "ru": "Сложность",
    },
    "memory_easy": {
        "en": "🟢  Easy",
        "ru": "🟢  Легко",
    },
    "memory_medium": {
        "en": "🟡  Medium",
        "ru": "🟡  Средне",
    },
    "memory_hard": {
        "en": "🔴  Hard",
        "ru": "🔴  Сложно",
    },
})


def _create(engine, mode, **kwargs):
    if mode == "bot":
        from games.memory.difficulty_select import MemoryDifficultySelect
        return MemoryDifficultySelect(engine, **kwargs)
    from games.memory.game import MemoryGame
    return MemoryGame(engine, mode, **kwargs)


register_game(
    game_id="memory",
    name_key="memory",
    desc_key="memory_desc",
    create_func=_create,
    supports_local=True,
    supports_bot=True,
    supports_network=True,
    network_protocol="tcp",
)
