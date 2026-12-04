import time, collections
from . import config
_hits = collections.defaultdict(collections.deque)
def reset(): _hits.clear()
def allow(key, limit=None):
    now = time.monotonic(); q = _hits[key]
    while q and now - q[0] > 60: q.popleft()
    if len(q) >= (limit or config.RATE_PER_MIN): return False
    q.append(now); return True
