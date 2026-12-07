"""Small fail-open Redis cache. Redis is an accelerator only: when REDIS_URL is empty or Redis is unreachable every call
quietly degrades to "miss", so the API behaves exactly as it did before. Keys: ag:<entity>:<kind>:<id>."""
import json
import logging
import os
import time

log = logging.getLogger(__name__)
_client = {'obj': None, 'tried': False, 'down_until': 0.0}
BREAKER_SECONDS = 60  # after a failure skip Redis for this long, so an outage costs ~nothing per request


def _fail():
    _client['down_until'] = time.monotonic() + BREAKER_SECONDS


def _redis():
    if _client['tried']:
        return _client['obj']
    _client['tried'] = True
    url = (os.environ.get('REDIS_URL') or '').strip()
    if not url:
        return None
    try:
        import redis
        _client['obj'] = redis.Redis.from_url(url, socket_connect_timeout=0.5, socket_timeout=0.5, decode_responses=True)
    except Exception as e:  # missing package or bad URL: run without cache
        log.warning('redis cache disabled: %s', e.__class__.__name__)
    return _client['obj']


def get_json(key):
    r = _redis()
    if r is None or time.monotonic() < _client['down_until']:
        return None
    try:
        v = r.get(key)
        return json.loads(v) if v else None
    except Exception:
        _fail()
        return None


def set_json(key, value, ttl):
    r = _redis()
    if r is None or time.monotonic() < _client['down_until']:
        return
    try:
        r.setex(key, int(ttl), json.dumps(value, default=str))
    except Exception:
        _fail()


def version(entity):
    """Invalidation token for an entity; bump() makes every key built from the old token unreachable."""
    r = _redis()
    if r is None or time.monotonic() < _client['down_until']:
        return '0'
    try:
        return r.get(f'ag:{entity}:version') or '0'
    except Exception:
        _fail()
        return '0'


def bump(entity):
    r = _redis()
    if r is None or time.monotonic() < _client['down_until']:
        return
    try:
        r.incr(f'ag:{entity}:version')
    except Exception:
        _fail()


_local_claims = {}


def claim(key, ttl):
    """Take a short lock (SET NX). False means somebody else holds it. Without Redis the lock is per process."""
    r = _redis()
    if r is not None and time.monotonic() >= _client['down_until']:
        try:
            return bool(r.set(key, '1', nx=True, ex=int(ttl)))
        except Exception:
            _fail()
    now = time.monotonic()
    if _local_claims.get(key, 0) > now:
        return False
    _local_claims[key] = now + ttl
    return True


def release(key):
    _local_claims.pop(key, None)
    r = _redis()
    if r is None or time.monotonic() < _client['down_until']:
        return
    try:
        r.delete(key)
    except Exception:
        _fail()


_local_hits = {}


def hit_limit(bucket, limit, window_seconds):
    """Fixed-window counter shared by all replicas through Redis. Returns True when `limit` is exceeded.
    Without Redis a per-process counter is used (each worker counts separately, so the real limit is looser but bounded)."""
    r = _redis()
    if r is not None and time.monotonic() >= _client['down_until']:
        try:
            key = 'ag:ratelimit:%s:%d' % (bucket, int(time.time() // window_seconds))
            n = r.incr(key)
            if n == 1:
                r.expire(key, int(window_seconds) + 5)
            return n > limit
        except Exception:
            _fail()
    now = time.time()
    state = _local_hits.get(bucket)
    if not state or now - state[0] >= window_seconds:
        state = _local_hits[bucket] = [now, 0]
    state[1] += 1
    if len(_local_hits) > 5000:
        _local_hits.clear()
    return state[1] > limit
