"""Snake - registration and localization."""

from games.registry import register_game
from core.localization import register_strings

register_strings({
    "snake": {
        "en": "Snake",
        "ru": "Змейка",
    },
    "snake_desc": {
        "en": "Eat apples, don't crash!",
        "ru": "Ешь яблоки и не врезайся!",
    },
    "snake_controls_p1": {
        "en": "P1: WASD",
        "ru": "Игрок 1: WASD",
    },
    "snake_controls_p2": {
        "en": "P2: Arrows",
        "ru": "Игрок 2: Стрелки",
    },
    "snake_controls": {
        "en": "WASD / Arrows",
        "ru": "WASD / Стрелки",
    },
    "snake_score": {
        "en": "{} : {}",
        "ru": "{} : {}",
    },
    "snake_p1_wins": {
        "en": "Player 1 wins!",
        "ru": "Игрок 1 победил!",
    },
    "snake_p2_wins": {
        "en": "Player 2 wins!",
        "ru": "Игрок 2 победил!",
    },
    "snake_get_ready": {
        "en": "Get Ready!",
        "ru": "Приготовьтесь!",
    },
    "snake_difficulty": {
        "en": "Difficulty",
        "ru": "Сложность",
    },
    "snake_easy": {
        "en": "🟢  Easy",
        "ru": "🟢  Легко",
    },
    "snake_medium": {
        "en": "🟡  Medium",
        "ru": "🟡  Средне",
    },
    "snake_hard": {
        "en": "🔴  Hard",
        "ru": "🔴  Сложно",
    },
})


def _create(engine, mode, **kwargs):
    if mode == "bot":
        from games.snake.difficulty_select import SnakeDifficultySelect
        return SnakeDifficultySelect(engine, **kwargs)
    from games.snake.game import SnakeGame
    return SnakeGame(engine, mode, **kwargs)


register_game(
    game_id="snake",
    name_key="snake",
    desc_key="snake_desc",
    create_func=_create,
    supports_local=True,
    supports_bot=True,
    supports_network=True,
    network_protocol="tcp",
)
