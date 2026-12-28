"""How many answers the API takes in ten minutes or a day, per client address and from everyone.

The count is kept in memory, so a restart clears it and two server processes would each keep
their own. The daily limit on model use is the one that has to last, and it is in the database.
"""

import time
from collections import deque
from ipaddress import ip_address, ip_network
from threading import Lock

WINDOW_SECONDS = 600
DAY_SECONDS = 24 * 60 * 60


def client_key(host: str) -> str:
    """The name one client's answers are counted under."""
    try:
        address = ip_address(host)
    except ValueError:
        return host
    if address.version == 4:
        return host
    # a server that takes both kinds writes an IPv4 visitor as ::ffff:203.0.113.7, and the /64
    # of that is the same for every IPv4 address there is
    if address.ipv4_mapped:
        return str(address.ipv4_mapped)
    # one home connection usually gets a whole /64 network, so its owner could use a new
    # address for every request
    return str(ip_network((address, 64), strict=False))


class RateLimiter:
    """Lets an answer in while its client and everyone together are under their limits."""

    def __init__(
        self, per_client: int, total: float, window: int = WINDOW_SECONDS, clock=time.monotonic
    ):
        self.per_client = per_client
        self.total = total
        self.window = window
        self._clock = clock
        self._recent = deque()
        # two requests in two worker threads could both take the last free place
        self._lock = Lock()

    def allow(self, client: str) -> bool:
        with self._lock:
            now = self._clock()
            while self._recent and now - self._recent[0][0] >= self.window:
                self._recent.popleft()
            mine = sum(1 for _, who in self._recent if who == client)
            if mine >= self.per_client or len(self._recent) >= self.total:
                # a refused answer is not counted, so trying again does not make the wait longer
                return False
            self._recent.append((now, client))
            return True

    def forget(self, client: str) -> None:
        with self._lock:
            self._recent = deque(item for item in self._recent if item[1] != client)
