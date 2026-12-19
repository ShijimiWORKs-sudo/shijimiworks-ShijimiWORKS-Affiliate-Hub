import hashlib
import hmac
import secrets
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


@dataclass
class Session:
    csrf: str
    created: float
    active: float


class Security:
    def __init__(self, code: str, clock: Callable[[], float] = time.monotonic):
        self.code_hash = digest(code)
        self.clock = clock
        self.expiry = clock() + 300
        self.consumed = False
        self.attempts: deque[float] = deque()
        self.sessions: dict[str, Session] = {}
        self.lock = threading.RLock()

    def login(self, code: str):
        with self.lock:
            now = self.clock()
            while self.attempts and self.attempts[0] <= now - 60:
                self.attempts.popleft()
            if len(self.attempts) >= 5:
                return 429, None, None
            self.attempts.append(now)
            if self.consumed or now >= self.expiry or not hmac.compare_digest(digest(code), self.code_hash):
                return 401, None, None
            self.consumed = True
            token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            self.sessions[digest(token)] = Session(csrf, now, now)
            return 201, token, csrf

    def get(self, token: str | None, csrf: str | None = None, require_csrf: bool = False):
        with self.lock:
            if not token:
                return None
            key = digest(token)
            session = self.sessions.get(key)
            now = self.clock()
            if session is None:
                return None
            if now - session.created >= 8 * 3600 or now - session.active >= 1800:
                self.sessions.pop(key, None)
                return None
            if require_csrf and (not csrf or not hmac.compare_digest(csrf, session.csrf)):
                return None
            session.active = now
            return session

    def logout(self, token: str):
        with self.lock:
            self.sessions.pop(digest(token), None)
            # A new login requires restarting the local server; no reusable code.
