"""Small HTTP helper. IPv4 addresses are tried first (a broken IPv6 route otherwise makes requests hang until they time out)."""
import json
import socket
import urllib.request

_orig_getaddrinfo = socket.getaddrinfo


def _ipv4_first(*args, **kwargs):
    res = _orig_getaddrinfo(*args, **kwargs)
    return sorted(res, key=lambda r: 0 if r[0] == socket.AF_INET else 1)


socket.getaddrinfo = _ipv4_first


def http_get(url, timeout=10, headers=None):
    """GET a URL and return the body as text. Raises RuntimeError with a short message on any failure (HTTP error, timeout, DNS)."""
    req = urllib.request.Request(url, headers={'User-Agent': 'roku-display-ui/1.0', **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode('utf-8', errors='replace')
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'HTTP error: {e.code}') from None
    except Exception as e:                                           # URLError, timeout, ssl, ...
        raise RuntimeError(str(getattr(e, 'reason', e)) or e.__class__.__name__) from None


def http_json(url, timeout=10, headers=None):
    return json.loads(http_get(url, timeout, headers))
