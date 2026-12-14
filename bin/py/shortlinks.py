"""Short links for the stream relay: a long station address is stored here under a short id, so the address stored in a Roku preset
(limited to 190 characters) can be  http://<pc>:8090/radio?s=<id>  instead of the whole encoded address."""
import hashlib
import json
import os
import re
import threading

from util import CONF, DATA

PATH = os.path.join(CONF, 'shortlinks.json')
_lock = threading.Lock()
_map = {}
_loaded = [False]
MAX = 500


def _load():
    if _loaded[0]:
        return
    _loaded[0] = True
    try:
        with open(PATH, encoding='utf-8') as f:
            d = json.load(f)
        if isinstance(d, dict):
            _map.update({k: v for k, v in d.items() if re.match(r'^[a-z0-9]{4,12}$', k) and isinstance(v, str)})
    except (OSError, ValueError):
        pass


def _save():
    try:
        with open(PATH, 'w', encoding='utf-8') as f:
            json.dump(_map, f)
    except OSError:
        pass


def shorten(url):
    url = str(url or '').strip()
    if not re.match(r'^https?://\S{4,2000}$', url):
        raise ValueError('That is not a stream address')
    with _lock:
        _load()
        for k, v in _map.items():
            if v == url:
                return k
        n = int(hashlib.sha1(url.encode()).hexdigest(), 16)
        for extra in range(50):
            k = ''
            x = n + extra
            for _ in range(6):
                k += '0123456789abcdefghijklmnopqrstuvwxyz'[x % 36]
                x //= 36
            if k not in _map:
                break
        _map[k] = url
        while len(_map) > MAX:
            _map.pop(next(iter(_map)))
        _save()
        return k


def resolve(sid):
    with _lock:
        _load()
        return _map.get(str(sid or ''), '')
