"""Reversi (Othello) rules and AI."""

import random

SIZE = 8
DIRECTIONS = ((-1, -1), (-1, 0), (-1, 1), (0, -1),
              (0, 1), (1, -1), (1, 0), (1, 1))
CORNERS = {(0, 0), (0, SIZE - 1), (SIZE - 1, 0), (SIZE - 1, SIZE - 1)}
X_SQUARES = {(1, 1), (1, SIZE - 2), (SIZE - 2, 1), (SIZE - 2, SIZE - 2)}
THINK_DELAY = {"easy": 0.7, "medium": 0.5, "hard": 0.35}


def in_bounds(row, col):
    return 0 <= row < SIZE and 0 <= col < SIZE


def initial_board():
    """Standard opening position: player 1 (dark) moves first."""
    board = [[0] * SIZE for _ in range(SIZE)]
    board[3][3] = 2
    board[4][4] = 2
    board[3][4] = 1
    board[4][3] = 1
    return board


def flips_for(board, player, row, col):
    """Discs that would be captured by `player` placing at (row, col)."""
    if not in_bounds(row, col) or board[row][col] != 0:
        return []
    opponent = 3 - player
    flips = []
    for dr, dc in DIRECTIONS:
        line = []
        rr, cc = row + dr, col + dc
        while in_bounds(rr, cc) and board[rr][cc] == opponent:
            line.append((rr, cc))
            rr += dr
            cc += dc
        if line and in_bounds(rr, cc) and board[rr][cc] == player:
            flips.extend(line)
    return flips


def valid_moves(board, player):
    """Map (row, col) -> captured discs for every legal move."""
    moves = {}
    for row in range(SIZE):
        for col in range(SIZE):
            if board[row][col] == 0:
                flips = flips_for(board, player, row, col)
                if flips:
                    moves[(row, col)] = flips
    return moves


def apply_move(board, player, row, col):
    """Place a disc and flip captured ones. Returns the flipped cells."""
    flips = flips_for(board, player, row, col)
    if not flips:
        return []
    board[row][col] = player
    for rr, cc in flips:
        board[rr][cc] = player
    return flips


def count_discs(board, player):
    return sum(row.count(player) for row in board)


def evaluate(board, player):
    """Static evaluation from `player`'s perspective."""
    opponent = 3 - player
    disc_diff = count_discs(board, player) - count_discs(board, opponent)
    my_moves = len(valid_moves(board, player))
    opp_moves = len(valid_moves(board, opponent))
    mobility = my_moves - opp_moves
    corner_diff = 0
    for row, col in CORNERS:
        if board[row][col] == player:
            corner_diff += 1
        elif board[row][col] == opponent:
            corner_diff -= 1
    return disc_diff + mobility * 9 + corner_diff * 25


def _search(board, turn, me, depth, alpha, beta):
    """Alpha-beta search. Returns a score from `me`'s perspective."""
    if depth <= 0:
        return evaluate(board, me)

    moves = valid_moves(board, turn)
    if not moves:
        # Pass; if neither side can move the game is over.
        if not valid_moves(board, 3 - turn):
            diff = count_discs(board, me) - count_discs(board, 3 - me)
            return diff * 1000
        return _search(board, 3 - turn, me, depth, alpha, beta)

    ordered = sorted(moves.items(),
                     key=lambda item: (-(item[0] in CORNERS),
                                       item[0] in X_SQUARES,
                                       -len(item[1])))
    maximizing = turn == me

    if maximizing:
        best = -10 ** 9
        for (row, col), _ in ordered:
            flips = apply_move(board, turn, row, col)
            score = _search(board, 3 - turn, me, depth - 1, alpha, beta)
            for rr, cc in flips:
                board[rr][cc] = turn
            board[row][col] = 0
            best = max(best, score)
            alpha = max(alpha, best)
            if beta <= alpha:
                break
        return best

    best = 10 ** 9
    for (row, col), _ in ordered:
        flips = apply_move(board, turn, row, col)
        score = _search(board, 3 - turn, me, depth - 1, alpha, beta)
        for rr, cc in flips:
            board[rr][cc] = 3 - turn
        board[row][col] = 0
        best = min(best, score)
        beta = min(beta, best)
        if beta <= alpha:
            break
    return best


def choose_move(board, player, difficulty="medium"):
    """Pick a legal move for `player`. Returns (row, col) or None."""
    moves = valid_moves(board, player)
    if not moves:
        return None

    difficulty = difficulty if difficulty in THINK_DELAY else "medium"
    if difficulty == "easy":
        # Mostly greedy, sometimes careless.
        if random.random() < 0.4:
            return random.choice(list(moves))
        return max(moves, key=lambda m: (m in CORNERS, len(moves[m])))

    if difficulty == "medium":
        scored = []
        for (row, col), flips in moves.items():
            work = [line[:] for line in board]
            apply_move(work, player, row, col)
            score = evaluate(work, player)
            if (row, col) in CORNERS:
                score += 40
            if (row, col) in X_SQUARES:
                score -= 30
            scored.append((score, row, col))
        scored.sort(reverse=True)
        # Small random tie-breaker for variety.
        top = [m for m in scored if m[0] >= scored[0][0] - 2]
        _, row, col = random.choice(top)
        return row, col

    work = [line[:] for line in board]
    best_score = -10 ** 9
    best_move = None
    for (row, col), _ in sorted(moves.items(),
                                key=lambda item: (-(item[0] in CORNERS),
                                                  len(item[1]))):
        flips = apply_move(work, player, row, col)
        score = _search(work, 3 - player, player, 3, -10 ** 9, 10 ** 9)
        for rr, cc in flips:
            work[rr][cc] = 3 - player
        work[row][col] = 0
        if score > best_score:
            best_score = score
            best_move = (row, col)
    return best_move or random.choice(list(moves))
