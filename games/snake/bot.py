"""Snake AI - greedy apple chase with survival checks."""

import random

DIRECTIONS = {
    "up": (0, -1),
    "down": (0, 1),
    "left": (-1, 0),
    "right": (1, 0),
}
OPPOSITE = {"up": "down", "down": "up", "left": "right", "right": "left"}


def _free(x, y, cols, rows, blocked):
    return 0 <= x < cols and 0 <= y < rows and (x, y) not in blocked


def _flood_space(x, y, cols, rows, blocked, limit=24):
    """Count reachable free cells from (x, y), up to `limit`."""
    seen = {(x, y)}
    stack = [(x, y)]
    while stack and len(seen) < limit:
        cx, cy = stack.pop()
        for dx, dy in DIRECTIONS.values():
            nx, ny = cx + dx, cy + dy
            if (nx, ny) not in seen and _free(nx, ny, cols, rows, blocked):
                seen.add((nx, ny))
                stack.append((nx, ny))
    return len(seen)


def get_bot_direction(snake, direction, apple, other_snake, cols, rows,
                      difficulty="medium"):
    """Pick the next direction for the bot snake.

    Difficulty controls how often the bot plays randomly (easy) and how
    deeply it checks its options (hard adds a flood-fill safety test).
    """
    head = snake[0]
    body = {tuple(seg) for seg in snake} | {tuple(seg) for seg in other_snake}

    options = []
    for name, (dx, dy) in DIRECTIONS.items():
        if name == OPPOSITE.get(direction):
            continue
        nx, ny = head[0] + dx, head[1] + dy
        if not _free(nx, ny, cols, rows, body):
            continue
        dist = abs(nx - apple[0]) + abs(ny - apple[1])
        options.append((dist, name, nx, ny))

    if not options:
        return direction  # nowhere to go; keep moving and die with dignity

    if difficulty == "easy" and random.random() < 0.5:
        return random.choice(options)[1]

    options.sort()
    if difficulty == "hard" and len(options) > 1:
        # Prefer moves that leave room to maneuver.
        best = None
        for dist, name, nx, ny in options[:3]:
            blocked = body | {(nx, ny)}
            space = _flood_space(nx, ny, cols, rows, blocked)
            score = (dist, -space)
            if best is None or score < best[0]:
                best = (score, name)
        return best[1]

    return options[0][1]
