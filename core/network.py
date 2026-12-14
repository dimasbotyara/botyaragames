"""Network module - Socket.IO transport with disconnect handling, ping, reconnect.

Transport is JSON-based Socket.IO (WebSocket with polling fallback) served by
a threaded Werkzeug WSGI server. A UDP broadcast beacon provides LAN
auto-discovery of hosted games.
"""

import json
import logging
import math
import socket
import threading
import time

import socketio
from werkzeug.serving import make_server

# Ensure PyInstaller collects the threading async driver (WebSocket support
# is provided by simple_websocket through this module).
import engineio.async_drivers.threading  # noqa: F401

# Werkzeug logs every HTTP request and noisy errors from dead websocket
# frames; silence it (bind failures surface as exceptions anyway).
logging.getLogger("werkzeug").setLevel(logging.CRITICAL)

DEFAULT_PORT = 5555
DISCOVERY_PORT = 5556
DISCOVERY_APP = "botyaragames"

# Engine.IO liveness. Deliberately loose: on a slow or heavily loaded
# machine a tight window produces "spurious" disconnects, and reacting to
# those costs far more than noticing a dead peer 20s later. The peer is
# still noticed within ~30s, before the app-level reconnect window closes.
EIO_PING_INTERVAL = 10
EIO_PING_TIMEOUT = 20


def get_local_ip():
    """Get local network IP address."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


class NetworkMessage:
    """Wrapper for network messages (JSON-serializable)."""

    def __init__(self, msg_type, data=None):
        self.msg_type = msg_type
        self.data = data if data is not None else {}
        self.timestamp = time.time()

    def to_payload(self):
        """Serialize to a JSON-safe dict for the wire."""
        return {"t": self.msg_type, "d": self.data, "ts": self.timestamp}

    @classmethod
    def from_payload(cls, payload):
        """Rebuild from a wire payload; passes unknown payloads through."""
        if isinstance(payload, dict) and "t" in payload:
            return cls(payload["t"], payload.get("d") or {})
        return payload


# === Internal message types (not forwarded to game) ===
_INTERNAL_TYPES = {"_ping", "_pong", "_reconnect", "_reconnect_ack",
                   "_disconnect", "_reconnecting"}


def _measure_rtt(stamp, fallback=None):
    """Round-trip time in whole ms, or None when there is nothing to measure.

    ``stamp`` is our own monotonic clock value that the peer echoed back, so
    the subtraction never mixes two machines' clocks, and a late duplicate
    ``_pong`` cannot pollute the number. A loopback trip can take well under
    a millisecond, so the result is rounded and may legitimately be 0; code
    that needs "a measurement happened" must use ``ping_count`` instead of
    ``ping_ms > 0``.
    """
    sent_at = stamp if isinstance(stamp, (int, float)) else fallback
    if not isinstance(sent_at, (int, float)) or not math.isfinite(sent_at):
        return None
    if not sent_at:
        return None
    elapsed = time.monotonic() - sent_at
    if elapsed < 0:
        return None  # clock went backwards; nothing sane to report
    return int(round(elapsed * 1000))


class SIOServer:
    """Socket.IO game server: one client slot, ping, reconnect window."""

    PING_INTERVAL = 2.0        # App-level ping every 2s (RTT measurement)
    RECONNECT_WINDOW = 30.0    # Allow reconnect within 30s

    def __init__(self, port=DEFAULT_PORT):
        self.port = port
        self.running = False
        self.connected = False
        self.message_queue = []
        self._lock = threading.Lock()
        self.error = None

        # Callbacks
        self.on_connect = None
        self.on_disconnect = None
        self.on_reconnect = None

        # Ping tracking
        self.last_ping_sent = 0
        self.ping_ms = 0            # last measured round-trip time, ms
        self.ping_count = 0         # completed ping round trips
        self._ping_send_time = 0.0  # monotonic timestamp of the ping in flight

        # Disconnect state
        self.disconnect_time = None
        self.peer_disconnected = False
        self._accepting_reconnect = False
        self._client_sid = None
        self._client_addr = None
        self._ever_had_client = False
        self._last_activity = 0

        # Transport
        self._sio = None
        self._httpd = None
        self._send_lock = threading.Lock()

    # === Lifecycle ===

    def start(self):
        """Start server in background thread."""
        self.running = True
        self.error = None
        self.disconnect_time = None
        self.peer_disconnected = False
        self._accepting_reconnect = False

        try:
            self._sio = socketio.Server(
                async_mode="threading",
                ping_interval=EIO_PING_INTERVAL,
                ping_timeout=EIO_PING_TIMEOUT,
                cors_allowed_origins="*",
            )
            self._sio.on("connect", handler=self._on_connect)
            self._sio.on("disconnect", handler=self._on_disconnect)
            self._sio.on("message", handler=self._on_message)

            app = socketio.WSGIApp(self._sio)
            self._httpd = make_server("0.0.0.0", self.port, app, threaded=True)
            # Port 0 asks the OS for a free port; expose the real one so
            # callers (and tests) can connect to it.
            self.port = self._httpd.server_port or self.port
        except Exception as e:
            self.error = str(e)
            self.running = False
            return

        threading.Thread(target=self._httpd.serve_forever, daemon=True).start()
        threading.Thread(target=self._ping_loop, daemon=True).start()

    def stop(self):
        """Stop server and send graceful disconnect to the client."""
        self.running = False
        sid = self._client_sid
        self._client_sid = None  # the resulting disconnect event is expected
        if sid and self.connected:
            try:
                self._emit(sid, NetworkMessage("_disconnect",
                                               {"reason": "server_closed"}))
                # Give the write loop a moment to flush the goodbye.
                time.sleep(0.15)
            except Exception:
                pass
        self.connected = False
        self.peer_disconnected = False

        if self._sio and sid:
            try:
                self._sio.disconnect(sid)
            except Exception:
                pass

        if self._httpd:
            try:
                self._httpd.shutdown()
                self._httpd.server_close()
            except Exception:
                pass
            self._httpd = None

    # === Socket.IO event handlers (run on transport threads) ===

    def _on_connect(self, sid, environ, auth=None):
        if self._client_sid is not None and sid != self._client_sid:
            if self.connected and time.time() - self._last_activity < 3 * self.PING_INTERVAL:
                # Healthy session already in progress: this is a third party.
                return False
            # The old session is a zombie (peer reconnected before we noticed
            # the drop): replace it instead of rejecting the new connection.
            old_sid = self._client_sid
            self._client_sid = None
            try:
                self._sio.disconnect(old_sid)
            except Exception:
                pass

        self._client_sid = sid
        self._client_addr = (environ.get("REMOTE_ADDR", "?"), 0)
        self.connected = True
        self.peer_disconnected = False
        self.last_ping_sent = time.time()
        self._last_activity = time.time()

        if self._ever_had_client or self._accepting_reconnect:
            # A player is coming back after a drop: ack the reconnect.
            self._accepting_reconnect = False
            self.disconnect_time = None
            self._emit(sid, NetworkMessage("_reconnect_ack"))
            with self._lock:
                self.message_queue.append(NetworkMessage("_reconnect_ack"))
            if self.on_reconnect:
                self.on_reconnect(self._client_addr)
        else:
            self._ever_had_client = True
            if self.on_connect:
                self.on_connect(self._client_addr)

    def _on_disconnect(self, sid, reason=None):
        if sid != self._client_sid:
            return  # Stale session we already replaced
        self._client_sid = None
        self.connected = False

        if not self.running:
            return  # Server is shutting down

        self.disconnect_time = time.time()
        self._accepting_reconnect = True
        self.peer_disconnected = True

        if self.on_disconnect:
            self.on_disconnect()

        with self._lock:
            self.message_queue.append(
                NetworkMessage("_disconnect", {"reason": "connection_lost",
                                               "reconnect_possible": True})
            )
        threading.Thread(target=self._reconnect_window_loop,
                         daemon=True).start()

    def _on_message(self, sid, payload):
        if sid != self._client_sid:
            return
        self._last_activity = time.time()
        msg = NetworkMessage.from_payload(payload)
        if not isinstance(msg, NetworkMessage):
            return

        if msg.msg_type == "_ping":
            self._emit(sid, NetworkMessage("_pong", {"t": msg.data.get("t")}))
            return
        elif msg.msg_type == "_pong":
            rtt = _measure_rtt(msg.data.get("t"), self._ping_send_time)
            if rtt is not None:
                self.ping_ms = rtt
                self.ping_count += 1
                self._ping_send_time = 0.0
            return
        elif msg.msg_type == "_disconnect":
            # Graceful goodbye from the client: no reconnect expected.
            self.connected = False
            self.peer_disconnected = True
            self._accepting_reconnect = False
            self._client_sid = None
            with self._lock:
                self.message_queue.append(
                    NetworkMessage("_disconnect",
                                   {"reason": msg.data.get("reason", "client_left"),
                                    "reconnect_possible": False})
                )
            return

        with self._lock:
            self.message_queue.append(msg)

    # === Background loops ===

    def _ping_loop(self):
        while self.running:
            time.sleep(self.PING_INTERVAL)
            self.ping()

    def _reconnect_window_loop(self):
        """Declare the game over if the peer does not return in time."""
        while self.running and self._accepting_reconnect and not self.connected:
            if time.time() - self.disconnect_time > self.RECONNECT_WINDOW:
                self._accepting_reconnect = False
                with self._lock:
                    self.message_queue.append(
                        NetworkMessage("_disconnect",
                                       {"reason": "reconnect_timeout"})
                    )
                return
            time.sleep(1.0)

    # === API used by lobby and games ===

    def _emit(self, sid, msg):
        with self._send_lock:
            self._sio.emit("message", msg.to_payload(), to=sid)

    def send(self, msg):
        """Send a message to the connected client."""
        if self._sio and self.connected and self._client_sid:
            try:
                self._emit(self._client_sid, msg)
            except Exception:
                self.connected = False

    def ping(self):
        """Send an app-level ping now; the background loop does this too."""
        if not (self.running and self.connected and self._client_sid):
            return False
        try:
            self._ping_send_time = time.monotonic()
            self.last_ping_sent = time.time()
            self._emit(self._client_sid,
                       NetworkMessage("_ping", {"t": self._ping_send_time}))
        except Exception:
            return False
        return True

    def get_messages(self):
        """Get and clear message queue (including disconnect notifications)."""
        with self._lock:
            msgs = self.message_queue[:]
            self.message_queue.clear()
        return msgs

    def is_peer_disconnected(self):
        """Check if peer is currently disconnected."""
        return self.peer_disconnected

    def get_disconnect_elapsed(self):
        """How long since disconnect (seconds)."""
        if self.disconnect_time:
            return time.time() - self.disconnect_time
        return 0

    def get_reconnect_remaining(self):
        """Seconds remaining for reconnect window."""
        if self.disconnect_time:
            remaining = self.RECONNECT_WINDOW - (time.time() - self.disconnect_time)
            return max(0, remaining)
        return 0


class SIOClient:
    """Socket.IO game client with automatic reconnection."""

    PING_INTERVAL = 2.0
    MAX_RECONNECT_ATTEMPTS = 5
    RECONNECT_DELAY = 2.0
    # A transient handshake failure (loaded machine, slow DNS) should not
    # immediately surface as "connection failed": retry a few times first.
    INITIAL_CONNECT_ATTEMPTS = 3
    INITIAL_RETRY_DELAY = 0.5

    def __init__(self):
        self.connected = False
        self.message_queue = []
        self._lock = threading.Lock()
        self.running = False
        self.error = None

        # Connection info (for reconnect)
        self._url = None

        # Ping
        self.last_ping_sent = 0
        self.ping_ms = 0
        self.ping_count = 0
        self._ping_send_time = 0.0

        # Reconnect state
        self.reconnecting = False
        self.reconnect_attempt = 0
        self.peer_disconnected = False
        self.disconnect_time = None

        # Callbacks
        self.on_disconnect = None
        self.on_reconnect = None

        # Internal. _session_gen isolates events of dropped sessions from
        # the currently active one.
        self._sio = None
        self._session_gen = 0
        self._send_lock = threading.Lock()
        self._session_end = threading.Event()
        self._graceful = False
        self._ever_connected = False

    # === Lifecycle ===

    def connect(self, host, port=DEFAULT_PORT):
        """Connect to server in background."""
        self._url = f"http://{host}:{port}"
        self.running = True
        self.error = None
        self.reconnecting = False
        self.reconnect_attempt = 0
        self.peer_disconnected = False
        self.disconnect_time = None
        self._graceful = False
        self._ever_connected = False
        self._session_end.clear()
        threading.Thread(target=self._main_thread, daemon=True).start()

    def disconnect(self):
        """Graceful disconnect."""
        self._graceful = True
        self.running = False
        if self._sio and self.connected:
            try:
                self._emit(NetworkMessage("_disconnect",
                                          {"reason": "client_left"}))
            except Exception:
                pass
        self.connected = False
        if self._sio and self._ever_connected:
            # Give the write loop a moment to flush the goodbye.
            time.sleep(0.15)
        self._close_sio()
        self._session_end.set()

    def _main_thread(self):
        connected = False
        for attempt in range(self.INITIAL_CONNECT_ATTEMPTS):
            if not self.running:
                return
            if self._open_session(timeout=5):
                connected = True
                break
            if attempt + 1 < self.INITIAL_CONNECT_ATTEMPTS:
                pause = self.INITIAL_RETRY_DELAY * (attempt + 1)
                deadline = time.time() + pause
                while self.running and time.time() < deadline:
                    time.sleep(0.05)
        if not connected:
            self.error = self.error or "connection failed"
            return

        threading.Thread(target=self._ping_loop, daemon=True).start()

        # Session life loop: wait for drops, reconnect as needed.
        while self.running and not self.peer_disconnected:
            self._session_end.wait()
            self._session_end.clear()
            if self.connected:
                continue  # spurious wake: a session is already alive
            if not self.running or self._graceful or self.peer_disconnected:
                return
            if not self._reconnect_loop():
                return

    def _open_session(self, timeout=5):
        self._session_gen += 1
        gen = self._session_gen
        self._session_end.clear()
        try:
            # ping_interval/ping_timeout are dictated by the server handshake.
            sio = socketio.Client(reconnection=False)
            sio.on("connect", handler=lambda: self._on_connect(gen))
            sio.on("disconnect",
                   handler=lambda reason=None: self._on_disconnect(gen, reason))
            sio.on("message",
                   handler=lambda payload: self._on_message(gen, payload))
            self._sio = sio
            sio.connect(self._url, wait_timeout=timeout)
            self.connected = True
            self._ever_connected = True
            self.error = None
            self.last_ping_sent = time.time()
            return True
        except Exception as e:
            self.error = str(e)
            self.connected = False
            self._close_sio()
            return False

    def _close_sio(self):
        self._session_gen += 1  # invalidate late events of the closed session
        sio = self._sio
        self._sio = None
        if sio is not None:
            try:
                sio.disconnect()
            except Exception:
                pass

    def _reconnect_loop(self):
        """Try to restore the session. Returns True if reconnected."""
        self.reconnecting = True
        self.disconnect_time = time.time()

        if self.on_disconnect:
            self.on_disconnect()

        with self._lock:
            self.message_queue.append(
                NetworkMessage("_disconnect",
                               {"reason": "connection_lost",
                                "reconnect_possible": True})
            )

        attempt = 0
        while (self.running and not self.peer_disconnected
               and attempt < self.MAX_RECONNECT_ATTEMPTS):
            attempt += 1
            self.reconnect_attempt = attempt

            with self._lock:
                self.message_queue.append(
                    NetworkMessage("_reconnecting",
                                   {"attempt": attempt,
                                    "max_attempts": self.MAX_RECONNECT_ATTEMPTS})
                )

            time.sleep(self.RECONNECT_DELAY)
            if not self.running:
                return False

            self._close_sio()
            if self._open_session(timeout=5):
                self.reconnecting = False
                self.reconnect_attempt = 0
                self.disconnect_time = None
                return True

        self.reconnecting = False
        if self.running and not self.peer_disconnected:
            self.peer_disconnected = True
            with self._lock:
                self.message_queue.append(
                    NetworkMessage("_disconnect",
                                   {"reason": "reconnect_failed",
                                    "reconnect_possible": False})
                )
        return False

    # === Socket.IO event handlers ===

    def _on_connect(self, gen):
        if gen != self._session_gen:
            return
        self.connected = True

    def _on_disconnect(self, gen, reason=None):
        if gen != self._session_gen:
            return  # Event of an already replaced session
        self.connected = False
        # Wake the session loop: it decides whether to reconnect or exit.
        self._session_end.set()

    def _on_message(self, gen, payload):
        if gen != self._session_gen:
            return
        msg = NetworkMessage.from_payload(payload)
        if not isinstance(msg, NetworkMessage):
            return

        if msg.msg_type == "_ping":
            try:
                self._emit(NetworkMessage("_pong", {"t": msg.data.get("t")}))
            except Exception:
                pass
            return
        elif msg.msg_type == "_pong":
            rtt = _measure_rtt(msg.data.get("t"), self._ping_send_time)
            if rtt is not None:
                self.ping_ms = rtt
                self.ping_count += 1
                self._ping_send_time = 0.0
            return
        elif msg.msg_type == "_disconnect":
            reason = msg.data.get("reason", "unknown")
            if reason == "server_closed":
                # Server said goodbye: do not try to reconnect.
                self._graceful = True
                self.peer_disconnected = True
            with self._lock:
                self.message_queue.append(msg)
            return
        elif msg.msg_type == "_reconnect_ack":
            self.reconnecting = False
            self.reconnect_attempt = 0
            self.disconnect_time = None
            self.peer_disconnected = False
            if self.on_reconnect:
                self.on_reconnect()
            with self._lock:
                self.message_queue.append(msg)
            return

        with self._lock:
            self.message_queue.append(msg)

    # === Background loops ===

    def _ping_loop(self):
        # Measure once right after connect so the UI shows latency early,
        # then keep refreshing it on the normal interval.
        time.sleep(0.25)
        while self.running:
            self.ping()
            time.sleep(self.PING_INTERVAL)

    # === API used by lobby and games ===

    def _emit(self, msg):
        with self._send_lock:
            self._sio.emit("message", msg.to_payload())

    def send(self, msg):
        if self._sio and self.connected:
            try:
                self._emit(msg)
            except Exception:
                self.connected = False

    def ping(self):
        """Send an app-level ping now; the background loop does this too."""
        if not (self.running and self.connected) or self._sio is None:
            return False
        try:
            self._ping_send_time = time.monotonic()
            self.last_ping_sent = time.time()
            self._emit(NetworkMessage("_ping", {"t": self._ping_send_time}))
        except Exception:
            return False
        return True

    def get_messages(self):
        with self._lock:
            msgs = self.message_queue[:]
            self.message_queue.clear()
        return msgs

    def is_peer_disconnected(self):
        return self.peer_disconnected

    def is_reconnecting(self):
        return self.reconnecting


class LANBroadcaster:
    """UDP broadcast beacon announcing a hosted game on the LAN."""

    INTERVAL = 1.0

    def __init__(self, game_id, game_name="", port=DEFAULT_PORT,
                 broadcast_port=DISCOVERY_PORT, broadcast_addr="<broadcast>"):
        self.game_id = game_id
        self.game_name = game_name
        self.port = port
        self.broadcast_port = broadcast_port
        self.broadcast_addr = broadcast_addr
        self.running = False
        self._socket = None

    def start(self):
        self.running = True
        try:
            self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        except Exception:
            self._socket = None
            return
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        payload = json.dumps({
            "app": DISCOVERY_APP,
            "game_id": self.game_id,
            "game_name": self.game_name,
            "port": self.port,
        }).encode("utf-8")
        while self.running:
            if self._socket:
                try:
                    self._socket.sendto(
                        payload, (self.broadcast_addr, self.broadcast_port))
                except OSError:
                    pass  # No network right now; try again next tick
            time.sleep(self.INTERVAL)

    def stop(self):
        self.running = False
        if self._socket:
            try:
                self._socket.close()
            except Exception:
                pass
            self._socket = None


class LANBrowser:
    """Discover hosted games on the LAN via UDP broadcast."""

    EXPIRE = 4.0

    def __init__(self, listen_port=DISCOVERY_PORT):
        self.listen_port = listen_port
        self.running = False
        self._socket = None
        self._lock = threading.Lock()
        self._hosts = {}

    def start(self):
        self.running = True
        try:
            self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._socket.settimeout(0.5)
            self._socket.bind(("", self.listen_port))
            # Expose the actual port when 0 was requested.
            self.listen_port = self._socket.getsockname()[1]
        except Exception:
            self._socket = None
            return
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.running and self._socket:
            try:
                data, addr = self._socket.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                payload = json.loads(data.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                continue
            if (isinstance(payload, dict) and
                    payload.get("app") == DISCOVERY_APP and
                    payload.get("game_id")):
                ip = addr[0]
                with self._lock:
                    self._hosts[ip] = {
                        "ip": ip,
                        "port": payload.get("port", DEFAULT_PORT),
                        "game_id": payload["game_id"],
                        "game_name": payload.get("game_name", ""),
                        "last_seen": time.time(),
                    }

    def get_hosts(self):
        """Known hosts, newest first, expired entries removed."""
        now = time.time()
        with self._lock:
            expired = [ip for ip, info in self._hosts.items()
                       if now - info["last_seen"] > self.EXPIRE]
            for ip in expired:
                del self._hosts[ip]
            return sorted(self._hosts.values(),
                          key=lambda info: info["last_seen"], reverse=True)

    def stop(self):
        self.running = False
        if self._socket:
            try:
                self._socket.close()
            except Exception:
                pass
            self._socket = None
