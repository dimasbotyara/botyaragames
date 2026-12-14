"""Integration tests for the Socket.IO network layer and LAN discovery."""

import time
import unittest

from core.network import (LANBroadcaster, LANBrowser, NetworkMessage, SIOClient,
                          SIOServer, _measure_rtt)


def wait_until(predicate, timeout=45.0, interval=0.05):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return predicate()


def wait_for_ping(endpoint, timeout=30.0):
    """Wait until the endpoint completes at least one ping round trip.

    The background loop pings on its own; nudging it here keeps the test
    honest about *measuring* latency without depending on the exact
    cadence or on a session blip happening to land between two pings.
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        if endpoint.ping_count > 0:
            return True
        endpoint.ping()
        time.sleep(0.1)
    return endpoint.ping_count > 0


def collect_messages(endpoint, timeout=2.0):
    """Drain messages from an endpoint for a short window."""
    collected = []
    deadline = time.time() + timeout
    while time.time() < deadline:
        collected.extend(endpoint.get_messages())
        time.sleep(0.05)
    collected.extend(endpoint.get_messages())
    return collected


class PingMeasurementTest(unittest.TestCase):
    """Guard the arithmetic behind ``ping_ms``/``ping_count``."""

    def test_sub_millisecond_round_trip_counts_as_measured(self):
        # A loopback round trip can be far under 1 ms and rounds to 0; that
        # must still be a valid measurement, which is why the counter exists.
        self.assertLessEqual(_measure_rtt(time.monotonic()), 2)
        self.assertIsNone(_measure_rtt(None))
        self.assertGreaterEqual(_measure_rtt(None, time.monotonic() - 0.25), 200)

    def test_bogus_echo_timestamp_is_ignored(self):
        # A peer echoing garbage (or a duplicate pong with no ping in
        # flight) must not produce a wild ping value.
        self.assertIsNone(_measure_rtt("oops"))
        self.assertIsNone(_measure_rtt(float("nan")))
        self.assertIsNone(_measure_rtt(time.monotonic() + 60))


class NetworkTest(unittest.TestCase):
    def test_message_roundtrip_and_ping(self):
        server = SIOServer(port=0)
        server.start()
        self.assertIsNone(server.error)

        client = SIOClient()
        client.connect("127.0.0.1", server.port)
        try:
            self.assertTrue(wait_until(lambda: client.connected),
                            f"client did not connect: {client.error}")
            self.assertTrue(wait_until(lambda: server.connected))

            client.send(NetworkMessage("move", {"cell": 4}))
            msgs = collect_messages(server)
            self.assertTrue(any(m.msg_type == "move" and m.data["cell"] == 4
                                for m in msgs if isinstance(m, NetworkMessage)))

            server.send(NetworkMessage("state", {"score": 2}))
            msgs = collect_messages(client)
            self.assertTrue(any(m.msg_type == "state" and m.data["score"] == 2
                                for m in msgs if isinstance(m, NetworkMessage)))

            # App-level ping measures RTT on both sides. The completed
            # round trip is what matters, not the rounded millisecond value:
            # on loopback a round trip can legitimately measure 0 ms.
            self.assertTrue(
                wait_for_ping(client),
                f"client never measured an RTT: connected={client.connected}"
                f" reconnecting={client.reconnecting}"
                f" error={client.error}")
            self.assertTrue(
                wait_for_ping(server),
                f"server never measured an RTT: connected={server.connected}"
                f" client_error={client.error}")
            self.assertGreaterEqual(client.ping_ms, 0)
            self.assertGreaterEqual(server.ping_ms, 0)
        finally:
            client.disconnect()
            server.stop()

        # Graceful client leave is reported to the server.
        msgs = [m for m in collect_messages(server)
                if isinstance(m, NetworkMessage) and m.msg_type == "_disconnect"]
        self.assertTrue(any(m.data.get("reason") == "client_left" for m in msgs))

    def test_reconnect_after_session_drop(self):
        server = SIOServer(port=0)
        server.start()
        self.assertIsNone(server.error)
        client = SIOClient()
        client.connect("127.0.0.1", server.port)
        try:
            self.assertTrue(wait_until(lambda: client.connected and server.connected))

            # Simulate a network drop: kill the session from the server side.
            server._sio.disconnect(server._client_sid)

            self.assertTrue(wait_until(lambda: client.reconnecting or
                                       not client.connected, timeout=10))
            # Client should restore the session on its own.
            self.assertTrue(wait_until(lambda: client.connected and server.connected,
                                       timeout=45))

            msgs = collect_messages(client)
            self.assertTrue(any(getattr(m, "msg_type", None) == "_reconnect_ack"
                                for m in msgs))
            self.assertFalse(client.is_reconnecting())

            # Traffic flows again after the reconnect.
            client.send(NetworkMessage("move", {"cell": 7}))
            msgs = collect_messages(server)
            self.assertTrue(any(getattr(m, "msg_type", None) == "move"
                                and m.data.get("cell") == 7 for m in msgs))
        finally:
            client.disconnect()
            server.stop()

    def test_server_goodbye_stops_reconnecting(self):
        server = SIOServer(port=0)
        server.start()
        self.assertIsNone(server.error)
        client = SIOClient()
        client.connect("127.0.0.1", server.port)
        try:
            self.assertTrue(wait_until(lambda: client.connected and server.connected))
            server.stop()
            msgs = collect_messages(client, timeout=10)
            self.assertTrue(any(getattr(m, "msg_type", None) == "_disconnect"
                                and m.data.get("reason") == "server_closed"
                                for m in msgs))
            time.sleep(1.0)
            self.assertFalse(client.connected)
            self.assertFalse(client.is_reconnecting())
        finally:
            client.disconnect()

    def test_connection_refused_sets_error(self):
        # Reserve a real port, then close it: connecting must fail.
        probe = SIOServer(port=0)
        probe.start()
        self.assertIsNone(probe.error)
        closed_port = probe.port
        probe.stop()

        client = SIOClient()
        client.connect("127.0.0.1", closed_port)  # nothing listens here
        try:
            self.assertTrue(wait_until(lambda: client.error is not None,
                                       timeout=45))
            self.assertFalse(client.connected)
        finally:
            client.disconnect()


class DiscoveryTest(unittest.TestCase):
    def test_broadcast_discovery(self):
        browser = LANBrowser(listen_port=0)
        browser.start()
        self.assertIsNotNone(browser._socket)
        broadcaster = LANBroadcaster("snake", game_name="Snake", port=5555,
                                     broadcast_port=browser.listen_port,
                                     broadcast_addr="127.0.0.1")
        broadcaster.start()
        try:
            self.assertTrue(wait_until(lambda: len(browser.get_hosts()) > 0,
                                       timeout=30))
            host = browser.get_hosts()[0]
            self.assertEqual(host["game_id"], "snake")
            self.assertEqual(host["game_name"], "Snake")
            self.assertEqual(host["port"], 5555)

            # Expired entries disappear once beacons stop.
            broadcaster.stop()
            time.sleep(browser.EXPIRE + 1.5)
            self.assertEqual(browser.get_hosts(), [])
        finally:
            broadcaster.stop()
            browser.stop()


if __name__ == "__main__":
    unittest.main()
