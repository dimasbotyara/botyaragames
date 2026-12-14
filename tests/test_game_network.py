"""End-to-end tests for networked game state (host + client in one process)."""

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


class GameNetworkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine()

    def _connected_endpoints(self):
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

    def test_snake_state_input_and_game_over(self):
        from games.snake.game import SnakeGame

        server, client = self._connected_endpoints()
        host = SnakeGame(self.engine, mode="network", network_role="host",
                         server=server)
        guest = SnakeGame(self.engine, mode="network", network_role="client",
                          client=client)
        host.on_enter()
        guest.on_enter()
        host.ready_timer = 0

        def pump(predicate, timeout=45):
            deadline = time.time() + timeout
            while time.time() < deadline:
                host.update(0.03)
                guest.update(0.03)
                if predicate():
                    return True
                time.sleep(0.005)
            return predicate()

        # The guest sees the host's board and follows it tick by tick.
        self.assertTrue(pump(lambda: guest.snake1 == host.snake1
                             and guest.snake2 == host.snake2),
                        "snake state not synced")

        # The guest steers its snake; the host applies the input.
        guest._on_direction_key(2, "up")
        self.assertTrue(pump(lambda: host.next_dir2 == "up"),
                        "guest input not applied on host")
        self.assertTrue(pump(lambda: guest.snake2 == host.snake2),
                        "snake desync after input")

        # Force a crash into the wall; both sides must see the same outcome.
        host.snake2 = [[5, 0], [5, 1], [5, 2]]
        host.dir2 = host.next_dir2 = "up"
        self.assertTrue(pump(lambda: host.game_over), "host did not finish")
        self.assertTrue(pump(lambda: guest.game_over
                             and guest.winner == host.winner),
                        "game_over desync")
        self.assertEqual(host.winner, 1)

    def test_memory_flip_turns_and_restart(self):
        from games.memory.game import MemoryGame

        server, client = self._connected_endpoints()
        host = MemoryGame(self.engine, mode="network", network_role="host",
                          server=server)
        guest = MemoryGame(self.engine, mode="network", network_role="client",
                           client=client)
        host.on_enter()
        guest.on_enter()

        def pump(predicate, timeout=45):
            deadline = time.time() + timeout
            while time.time() < deadline:
                host.update(0.03)
                guest.update(0.03)
                if predicate():
                    return True
                time.sleep(0.005)
            return predicate()

        # The deck is shared by the host.
        self.assertTrue(pump(lambda: guest.deck == host.deck
                             and len(guest.deck) == 16),
                        "deck not synced")

        # A host flip is visible to the guest.
        host._on_click(3)
        self.assertTrue(pump(lambda: 3 in guest.flipped),
                        "host flip not visible to guest")

        # Finish the turn with a guaranteed mismatch: turn passes to the guest.
        mismatched = [j for j in range(16)
                      if j != 3 and host.deck[j] != host.deck[3]]
        host._on_click(mismatched[0])
        self.assertTrue(pump(lambda: host.turn == 2 and guest.turn == 2
                             and not host.resolving),
                        "turn did not pass to guest")

        # The guest flips a matching pair: score + extra turn on both sides.
        guest._on_click(0)
        self.assertTrue(pump(lambda: 0 in host.flipped),
                        "guest flip not applied on host")
        pair = [i for i in range(16)
                if host.deck[i] == host.deck[0] and i != 0]
        guest._on_click(pair[0])
        self.assertTrue(pump(lambda: host.scores[1] == 1
                             and guest.scores[1] == 1),
                        "guest match not scored")
        self.assertEqual(host.turn, 2)
        self.assertEqual(guest.turn, 2)

        # Restart from the host resets both sides.
        host._play_again()
        self.assertTrue(pump(lambda: guest.scores == [0, 0]
                             and len(guest.matched) == 0),
                        "restart not propagated")

    def test_reaction_signals_and_presses(self):
        from games.reaction.game import ReactionGame

        server, client = self._connected_endpoints()
        host = ReactionGame(self.engine, mode="network", network_role="host",
                            server=server)
        guest = ReactionGame(self.engine, mode="network", network_role="client",
                             client=client)
        host.on_enter()
        guest.on_enter()

        def pump(predicate, timeout=60):
            deadline = time.time() + timeout
            while time.time() < deadline:
                host.update(0.03)
                guest.update(0.03)
                if predicate():
                    return True
                time.sleep(0.005)
            return predicate()

        self.assertTrue(pump(lambda: host.state != "intro"
                             and guest.state != "intro"))

        # The host's signals must be mirrored to the guest (fakes included).
        self.assertTrue(pump(lambda: host.state == "real_signal"
                             and guest.state == "real_signal"),
                        "signal not mirrored to guest")

        # The clearly faster player wins the round on both sides.
        p1_key = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE,
                                    unicode=" ")
        p2_key = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN,
                                    unicode="\r")
        host.handle_events([p1_key])
        time.sleep(0.4)  # real wall-clock gap: deterministic winner
        guest.handle_events([p2_key])
        self.assertTrue(pump(lambda: host.score_p1 == 1
                             and guest.score_p1 == 1
                             and host.score_p2 == 0
                             and guest.score_p2 == 0),
                        f"scores {host.score_p1},{host.score_p2} / "
                        f"{guest.score_p1},{guest.score_p2}")


if __name__ == "__main__":
    unittest.main()
