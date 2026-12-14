"""Gomoku AI - heuristic threat scoring on a 15x15 board."""

import random

SIZE = 15
WIN = 5

DIRECTIONS = ((1, 0), (0, 1), (1, 1), (1, -1))

# How strongly the bot values blocking the opponent, per difficulty.
DEFENSE = {"easy": 0.55, "medium": 0.9, "hard": 1.2}
# Chance of playing a random (non-best) move, per difficulty.
RANDOMNESS = {"easy": 0.35, "medium": 0.08, "hard": 0.0}
THINK_DELAY = {"easy": 0.65, "medium": 0.45, "hard": 0.3}


def in_bounds(row, col):
    return 0 <= row < SIZE and 0 <= col < SIZE


def check_winner(board, row, col):
    """Return the winning line (list of cells) for the stone at row/col."""
    player = board[row][col]
    if not player:
        return None
    for dr, dc in DIRECTIONS:
        cells = [(row, col)]
        for sign in (1, -1):
            rr, cc = row + dr * sign, col + dc * sign
            while in_bounds(rr, cc) and board[rr][cc] == player:
                cells.append((rr, cc))
                rr += dr * sign
                cc += dc * sign
        if len(cells) >= WIN:
            return cells
    return None


def _line_info(board, row, col, dr, dc, player):
    """Consecutive stones through (row, col) and number of open ends."""
    count = 1
    open_ends = 0
    for sign in (1, -1):
        rr, cc = row + dr * sign, col + dc * sign
        while in_bounds(rr, cc) and board[rr][cc] == player:
            count += 1
            rr += dr * sign
            cc += dc * sign
        if in_bounds(rr, cc) and board[rr][cc] == 0:
            open_ends += 1
    return count, open_ends


def _pattern_score(board, row, col, player):
    """Score a hypothetical stone placement from `player`'s point of view."""
    board[row][col] = player
    total = 0
    for dr, dc in DIRECTIONS:
        count, ends = _line_info(board, row, col, dr, dc, player)
        if count >= 5:
            total += 2_000_000
        elif count == 4:
            total += 120_000 if ends == 2 else (18_000 if ends == 1 else 0)
        elif count == 3:
            total += 9_000 if ends == 2 else (1_000 if ends == 1 else 0)
        elif count == 2:
            total += 600 if ends == 2 else (80 if ends == 1 else 0)
        else:
            total += 30 if ends == 2 else (8 if ends == 1 else 0)
    board[row][col] = 0
    return total


def would_win(board, row, col, player):
    """True if placing `player` at (row, col) makes five in a row."""
    board[row][col] = player
    won = False
    for dr, dc in DIRECTIONS:
        count, _ = _line_info(board, row, col, dr, dc, player)
        if count >= WIN:
            won = True
            break
    board[row][col] = 0
    return won


def candidate_moves(board, radius=2):
    """Empty cells near existing stones (or the centre on an empty board)."""
    occupied = [(r, c) for r in range(SIZE) for c in range(SIZE)
                if board[r][c]]
    if not occupied:
        return [(SIZE // 2, SIZE // 2)]

    candidates = set()
    for row, col in occupied:
        for dr in range(-radius, radius + 1):
            for dc in range(-radius, radius + 1):
                rr, cc = row + dr, col + dc
                if in_bounds(rr, cc) and board[rr][cc] == 0:
                    candidates.add((rr, cc))
    return list(candidates)


def get_bot_move(board, player, difficulty="medium"):
    """Pick a move for `player`. Returns (row, col) or None."""
    opponent = 3 - player
    candidates = candidate_moves(board)
    if not candidates:
        return None

    difficulty = difficulty if difficulty in DEFENSE else "medium"

    # Always take an immediate win if one exists.
    for row, col in candidates:
        if would_win(board, row, col, player):
            return row, col

    defense = DEFENSE[difficulty]
    center = (SIZE - 1) / 2.0
    scored = []
    for row, col in candidates:
        attack = _pattern_score(board, row, col, player)
        block = _pattern_score(board, row, col, opponent)
        # Prefer the centre a little to avoid aimless opening moves.
        bias = 12 - (abs(row - center) + abs(col - center))
        scored.append((attack + block * defense + bias, row, col))

    scored.sort(reverse=True)

    # Easy bots sometimes play a reasonable-but-random move.
    if random.random() < RANDOMNESS[difficulty]:
        top = scored[:max(2, len(scored) // 3)]
        _, row, col = random.choice(top)
        return row, col

    # A little variety so repeated games don't play out identically.
    if difficulty == "easy":
        pool = scored[:min(6, len(scored))]
        _, row, col = random.choice(pool)
    elif difficulty == "medium" and len(scored) > 1 and random.random() < 0.3:
        _, row, col = random.choice(scored[:2])
    else:
        _, row, col = scored[0]
    return row, col
