"""Read the Roku's screen back (RCP GetDisplayData: 512 x 32, 4 bytes per column, top pixel = most significant bit) for the page's LCD preview."""
import base64
import re
import socket
import threading
import time

from util import S

_lock = threading.Lock()
_cache = {'at': 0.0, 'b64': ''}


def grab():
    """-> base64 of the 2048 display bytes, or '' if the Roku did not answer. Cached for a quarter of a second."""
    with _lock:
        if time.time() - _cache['at'] < 0.25 and _cache['b64']:
            return _cache['b64']
        try:
            s = socket.create_connection((str(S.cfg['ip']), 5555), 3)
            s.settimeout(3)
            buf = b''
            while b'roku: ready' not in buf:
                d = s.recv(4096)
                if not d:
                    raise OSError('closed')
                buf += d
            s.sendall(b'GetDisplayData\r\n')
            buf = b''
            while True:
                d = s.recv(65536)
                if not d:
                    break
                buf += d
                m = re.search(rb'data bytes: (\d+)\r\n', buf)
                if m and len(buf) - m.end() >= int(m.group(1)) * 2:
                    break
            s.close()
            m = re.search(rb'data bytes: (\d+)\r\n', buf)
            n = int(m.group(1))
            raw = bytes.fromhex(buf[m.end():m.end() + n * 2].decode('ascii'))
            _cache.update(at=time.time(), b64=base64.b64encode(raw).decode('ascii'))
        except Exception:
            _cache['b64'] = ''
        return _cache['b64']
