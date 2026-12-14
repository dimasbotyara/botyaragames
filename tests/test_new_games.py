"""Logic and LAN synchronization tests for the games added in 0.2."""

import os
import time
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

pygame.init()

from core.engine import Engine  # noqa: E402
from core.network import SIOClient, SIOServer  # noqa: E402


def wait_until(predicate, timeout=45.0, interval=0.05):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return predicate()


class RulesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine()

    def test_gomoku_win_and_block(self):
        from games.gomoku.bot import check_winner, get_bot_move, would_win

        board = [[0] * 15 for _ in range(15)]
        for col in range(4):
            board[7][col] = 1
        self.assertTrue(would_win(board, 7, 4, 1))
        board[7][4] = 1
        cells = check_winner(board, 7, 4)
        self.assertIsNotNone(cells)
        self.assertGreaterEqual(len(cells), 5)

        # The bot must block an immediate four-in-a-row threat.
        threat = [[0] * 15 for _ in range(15)]
        for col in range(4):
            threat[5][col] = 1
        move = get_bot_move(threat, 2, "hard")
        self.assertIn(move, [(5, 4), (5, 0)])

    def test_reversi_rules(self):
        from games.reversi.bot import (
            apply_move, count_discs, initial_board, valid_moves,
        )

        board = initial_board()
        moves = valid_moves(board, 1)
        self.assertEqual(set(moves), {(2, 3), (3, 2), (4, 5), (5, 4)})
        flips = apply_move(board, 1, 2, 3)
        self.assertEqual(flips, [(3, 3)])
        self.assertEqual(board[3][3], 1)
        self.assertEqual(count_discs(board, 1), 4)
        self.assertEqual(count_discs(board, 2), 1)

    def test_2048_merge(self):
        from games.twenty48.game import Twenty48Game

        game = Twenty48Game(self.engine, "local")
        game.on_enter()
        game.grid = [
            [2, 2, 0, 0],
            [4, 0, 4, 0],
            [0, 0, 0, 0],
            [0, 0, 0, 0],
        ]
        game.tiles = []
        game.move_cooldown = 0
        game._move("left")
        self.assertEqual(game.grid[0][0], 4)
        self.assertEqual(game.grid[1][0], 8)
        self.assertGreaterEqual(game.score, 12)

        # Sliding a full board without equal neighbours changes nothing.
        game.grid = [
            [2, 4, 2, 4],
            [4, 2, 4, 2],
            [2, 4, 2, 4],
            [4, 2, 4, 2],
        ]
        game.tiles = []
        game.move_cooldown = 0
        before = [row[:] for row in game.grid]
        game._move("left")
        self.assertEqual(game.grid, before)
        self.assertFalse(game._has_moves())  # full board, no equal neighbours
        game.update(1 / 60)
        game.draw(self.engine.screen)

    def test_minesweeper_first_click_and_win(self):
        from games.minesweeper.game import MinesweeperGame

        game = MinesweeperGame(self.engine, "local", difficulty="easy")
        game.on_enter()
        game._reveal(4, 4)
        self.assertTrue(game.generated)
        self.assertFalse(game.mine[4][4])
        for row in range(3, 6):
            for col in range(3, 6):
                self.assertFalse(game.mine[row][col])

        for row in range(game.rows):
            for col in range(game.cols):
                if not game.mine[row][col]:
                    game._reveal(row, col)
        self.assertTrue(game.game_over)
        self.assertTrue(game.won)
        game.update(1 / 60)
        game.draw(self.engine.screen)

    def test_breakout_clearing_bricks_wins(self):
        from games.breakout.game import BreakoutGame

        game = BreakoutGame(self.engine, "local")
        game.on_enter()
        self.assertEqual(len(game.bricks), 60)
        game._launch()
        self.assertEqual(game.state, "playing")
        for brick in game.bricks[:-1]:
            brick["alive"] = False
        game._hit_brick(game.bricks[-1])
        self.assertEqual(game.state, "won")
        game.update(1 / 60)
        game.draw(self.engine.screen)


class NewGameNetworkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine()

    def _endpoints(self):
        server = SIOServer(port=0)
        server.start()
        self.assertIsNone(server.error, "could not start the test server")
        client = SIOClient()
        client.connect("127.0.0.1", server.port)
        self.assertTrue(wait_until(lambda: server.connected and client.connected),
                        f"endpoints did not connect (client error: {client.error})")
        self.addCleanup(server.stop)
        self.addCleanup(client.disconnect)
        return server, client

    @staticmethod
    def _pump(host, guest, predicate, timeout=45):
        deadline = time.time() + timeout
        while time.time() < deadline:
            host.update(0.03)
            guest.update(0.03)
            if predicate():
                return True
            time.sleep(0.005)
        return predicate()

    def test_gomoku_moves_sync_both_ways(self):
        from games.gomoku.game import GomokuGame

        server, client = self._endpoints()
        host = GomokuGame(self.engine, mode="network", network_role="host",
                          server=server)
        guest = GomokuGame(self.engine, mode="network", network_role="client",
                           client=client)
        host.on_enter()
        guest.on_enter()

        self.assertTrue(self._pump(host, guest,
                                   lambda: guest.board == host.board),
                        "initial board not synced")

        host._on_click(7, 7)
        self.assertTrue(self._pump(host, guest,
                                   lambda: guest.board[7][7] == 1),
                        "host move not synced")

        guest._on_click(7, 8)
        self.assertTrue(self._pump(host, guest,
                                   lambda: host.board[7][8] == 2),
                        "guest move not applied on host")
        self.assertTrue(self._pump(host, guest,
                                   lambda: guest.board == host.board
                                   and guest.current_player == host.current_player),
                        "turns diverged")

    def test_reversi_moves_sync_both_ways(self):
        from games.reversi.game import ReversiGame
        from games.reversi.bot import valid_moves

        server, client = self._endpoints()
        host = ReversiGame(self.engine, mode="network", network_role="host",
                           server=server)
        guest = ReversiGame(self.engine, mode="network", network_role="client",
                            client=client)
        host.on_enter()
        guest.on_enter()

        self.assertTrue(self._pump(host, guest,
                                   lambda: guest.board == host.board),
                        "initial board not synced")

        host._on_click(2, 3)
        self.assertTrue(self._pump(host, guest,
                                   lambda: guest.board == host.board
                                   and guest.board[3][3] == 1),
                        "host move not synced")
        self.assertEqual(host.current_player, 2)
        self.assertEqual(guest.current_player, 2)

        move = next(iter(valid_moves(host.board, 2)))
        guest._on_click(*move)
        self.assertTrue(self._pump(host, guest,
                                   lambda: host.current_player == 1
                                   and guest.board == host.board),
                        "guest move not applied on host")


if __name__ == "__main__":
    unittest.main()
