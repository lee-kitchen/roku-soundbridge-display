"""A small MQTT 3.1.1 subscriber (no third-party package needed). Keeps the latest message of one topic filter."""
import json
import os
import socket
import ssl
import struct
import threading
import time

from util import CONF, DATA

M = {'key': None, 'ok': False, 'error': '', 'topic': '', 'payload': '', 'at': 0.0, 'count': 0, 'filter': None}
TOPICS = {}                      # every topic seen -> {'payload': str, 'at': float}  (the broker is subscribed to '#')
_MAX_TOPICS = 1500
_want_until = 0.0
_lock = threading.Lock()


def topic_match(flt, topic):
    """MQTT topic-filter match ('+' one level, '#' the rest)."""
    f, t = flt.split('/'), topic.split('/')
    for i, p in enumerate(f):
        if p == '#':
            return True
        if i >= len(t) or (p != '+' and p != t[i]):
            return False
    return len(f) == len(t)


def touch():
    """The page's topic picker is open: keep (or start) the connection for a while."""
    global _want_until
    _want_until = time.time() + 90


def reset():
    """Drop the connection so it reconnects (new password or broker settings)."""
    global _thread, _stop
    if _stop:
        _stop.set()
    _stop = _thread = None
    M.update(key=None, ok=False)


def topic_list():
    with _lock:
        return [{'topic': k, 'payload': v['payload'][:8000]} for k, v in sorted(TOPICS.items())]


def topic_value(topic, key='', fmt=''):
    """The text for one widget: the topic's latest payload, a JSON field out of it, rounded. None until a message has arrived."""
    e = TOPICS.get(topic)
    if not e:
        return None
    dec = int(fmt[0]) if fmt[:1].isdigit() else -1             # the widget's format list: 'as received', '0 decimals', '1 decimal', ...
    return _value({'key': key, 'decimals': dec}, e['payload'])
_thread = None
_stop = None


def _str(s):
    b = s.encode('utf-8')
    return struct.pack('>H', len(b)) + b


def _pkt(first, body):
    n = len(body)
    rl = bytearray()
    while True:
        d = n % 128
        n //= 128
        rl.append(d | (128 if n else 0))
        if not n:
            break
    return bytes([first]) + bytes(rl) + body


def _read_exact(sock, n):
    buf = b''
    while len(buf) < n:
        c = sock.recv(n - len(buf))
        if not c:
            raise ConnectionError('connection closed')
        buf += c
    return buf


def _read_packet(sock):
    first = _read_exact(sock, 1)[0]
    mult, n = 1, 0
    for _ in range(4):
        b = _read_exact(sock, 1)[0]
        n += (b & 127) * mult
        mult *= 128
        if not b & 128:
            break
    return first, (_read_exact(sock, n) if n else b'')


def password():
    """The password is kept in mqtt-password.txt (not in the config file)."""
    try:
        with open(os.path.join(CONF, 'mqtt-password.txt'), 'r', encoding='utf-8-sig') as f:
            return f.read().strip()
    except OSError:
        return ''


def _run(cfg, stop):
    host, port, topic = cfg['host'], int(cfg['port']), '#'
    while not stop.is_set():
        sock = None
        try:
            with _lock:
                M['ok'] = False
                M['error'] = 'connecting'
            sock = socket.create_connection((host, port), 10)
            if cfg['tls']:
                sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
            flags = 0x02
            body = _str('MQTT') + bytes([4])
            payload = _str(f'rokuui-{os.getpid()}-{int(time.time()) % 10000}')
            if cfg['user']:
                flags |= 0x80
                payload += _str(cfg['user'])
                pw = password()
                if pw:
                    flags |= 0x40
                    payload += _str(pw)
            keep = 30
            sock.sendall(_pkt(0x10, body + bytes([flags]) + struct.pack('>H', keep) + payload))
            sock.settimeout(10)
            first, data = _read_packet(sock)
            if first >> 4 != 2 or len(data) < 2:
                raise RuntimeError('unexpected reply from the broker')
            if data[1] != 0:
                raise RuntimeError({1: 'bad protocol', 2: 'client id refused', 3: 'broker unavailable',
                                    4: 'bad user name or password', 5: 'not authorised'}.get(data[1], f'refused ({data[1]})'))
            sock.sendall(_pkt(0x82, struct.pack('>H', 1) + _str(topic) + b'\x00'))
            with _lock:
                M['ok'] = True
                M['error'] = ''
            sock.settimeout(keep / 2)
            last_ping = time.time()
            while not stop.is_set():
                try:
                    first, data = _read_packet(sock)
                except socket.timeout:
                    sock.sendall(b'\xc0\x00')                       # PINGREQ
                    if time.time() - last_ping > keep * 3:
                        raise ConnectionError('no reply from the broker')
                    continue
                last_ping = time.time()
                if first >> 4 == 3 and len(data) >= 2:             # PUBLISH
                    tl = struct.unpack('>H', data[:2])[0]
                    t = data[2:2 + tl].decode('utf-8', 'replace')
                    pos = 2 + tl
                    qos = (first >> 1) & 3
                    if qos:
                        pid = data[pos:pos + 2]
                        pos += 2
                        if qos == 1:
                            sock.sendall(_pkt(0x40, pid))
                    pl = data[pos:].decode('utf-8', 'replace')
                    with _lock:
                        if t in TOPICS or len(TOPICS) < _MAX_TOPICS:
                            TOPICS[t] = {'payload': pl[:8000], 'at': time.time()}
                        from util import S
                        flt = str(S.cfg['mqtt']['topic'])
                        if flt and topic_match(flt, t):
                            M.update(topic=t, payload=pl, at=time.time(), count=M['count'] + 1)
        except Exception as e:
            with _lock:
                M['ok'] = False
                M['error'] = str(e) or e.__class__.__name__
        finally:
            try:
                if sock:
                    sock.close()
            except OSError:
                pass
        stop.wait(10)


def update_mqtt(wanted):
    """Start, restart (settings changed) or stop the subscriber thread."""
    global _thread, _stop
    from util import S
    cfg = S.cfg['mqtt']
    key = f"{cfg['host']}|{cfg['port']}|{cfg['tls']}|{cfg['user']}" if cfg['host'] else None
    wanted = wanted or time.time() < _want_until
    if not wanted or not key:
        if _stop:
            _stop.set()
            _stop = _thread = None
            M.update(key=None, ok=False)
        if wanted and not key:
            M['error'] = 'Enter the broker address in the MQTT tab'
        return
    flt = str(cfg['topic'])
    if M['filter'] != flt:                                     # the tab's topic changed: show the newest matching message we already hold
        M.update(filter=flt, topic='', payload='', at=0.0, count=0)
        with _lock:
            best = max(((v['at'], k, v['payload']) for k, v in TOPICS.items() if flt and topic_match(flt, k)), default=None)
            if best:
                M.update(topic=best[1], payload=best[2], at=best[0], count=1)
    if M['key'] != key or not (_thread and _thread.is_alive()):
        if _stop:
            _stop.set()
        TOPICS.clear()
        M.update(key=key, ok=False, error='connecting', topic='', payload='', at=0.0, count=0)
        _stop = threading.Event()
        _thread = threading.Thread(target=_run, args=(dict(cfg), _stop), daemon=True)
        _thread.start()


def json_fields(limit=80):
    """Every value path in the latest JSON payload ('a.b', 'list.0.c'), for the page's drop-down."""
    try:
        v = json.loads(M['payload'])
    except ValueError:
        return []
    out = []

    def walk(x, path):
        if len(out) >= limit:
            return
        if isinstance(x, dict):
            for k, y in x.items():
                walk(y, f'{path}.{k}' if path else str(k))
        elif isinstance(x, list):
            for i, y in enumerate(x[:10]):
                walk(y, f'{path}.{i}' if path else str(i))
        elif path:
            out.append(path)
    walk(v, '')
    return out


def value_text(cfg):
    """The MQTT tab's value: its latest message, optionally a JSON field, optionally rounded."""
    return _value(cfg, M['payload'])


def _value(cfg, payload):
    p = payload.strip()
    key = str(cfg['key']).strip()
    if key:
        try:
            v = json.loads(p)
            for part in key.split('.'):
                v = v[int(part)] if isinstance(v, list) else v[part]
            p = v if isinstance(v, str) else json.dumps(v) if isinstance(v, (dict, list)) else str(v).lower() if isinstance(v, bool) else str(v)
        except Exception:
            return '?'
    if str(cfg['decimals']) not in ('', '-1'):
        try:
            p = f"{float(p):.{int(cfg['decimals'])}f}"
        except ValueError:
            pass
    return ' '.join(p.split())                                 # newlines and tabs in the payload become single spaces
