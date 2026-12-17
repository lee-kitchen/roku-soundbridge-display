"""Find SoundBridges on the local network: every address in the PC's /24 networks is asked if the Roku control port (5555) answers."""
import ipaddress
import os
import re
import socket
import threading

_MODELS = (('large', 'M2000'), ('small', 'M1000'), ('lcd', 'M500'), ('text', 'M500'), ('char', 'M500'))


def local_networks():
    env = [x.strip() for x in os.environ.get('ROKU_SCAN_NETS', '').split(',') if x.strip()]         # e.g. 192.168.1.0/24, for when the app cannot see the real network (Docker bridge mode)
    if env:
        out = []
        for x in env:
            try:
                out.append(ipaddress.ip_network(x, strict=False))
            except ValueError:
                pass
        if out:
            return out[:3]
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('192.0.2.1', 9))                       # no packet is sent; this just asks the OS which address it would use
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            ips.add(ip)
    except OSError:
        pass
    nets = []
    for ip in ips:
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if a.is_private and not a.is_loopback and not a.is_link_local:
            n = ipaddress.ip_network(ip + '/24', strict=False)
            if n not in nets:
                nets.append(n)
    return nets[:3]


def _read_until(s, marker, limit=4096):
    buf = b''
    while marker not in buf and len(buf) < limit:
        d = s.recv(2048)
        if not d:
            break
        buf += d
    return buf.decode('latin1', 'replace')


def _ask(ip, port, cmds, marker):
    s = socket.create_connection((ip, port), 1.5)
    s.settimeout(2.0)
    try:
        out = _read_until(s, marker.encode())
        for c in cmds:
            s.sendall((c + '\r\n').encode())
            out += _read_until(s, marker.encode()) if port == 4444 else s.recv(2048).decode('latin1', 'replace')
        return out
    finally:
        s.close()


def probe(ip, model_hint=''):
    """-> {'ip','name','model'} if a SoundBridge answers at ip, else None."""
    try:
        s = socket.create_connection((ip, 5555), 0.6)
    except OSError:
        return None
    name, model = '', ''
    try:
        s.settimeout(1.5)
        banner = _read_until(s, b'roku: ready', 200)
        if 'roku' not in banner.lower():
            return None
        s.sendall(b'GetFriendlyName\r\n')
        m = re.search(r'GetFriendlyName: ([^\r\n]+)', _read_until(s, b'\r\n', 300) + '')
        if m and m.group(1).strip() not in ('OK', 'ParameterError', 'GenericError'):
            name = m.group(1).strip()
    except OSError:
        pass
    finally:
        try:
            s.close()
        except OSError:
            pass
    if model_hint:                                     # already known (the unit this app is connected to): do not open another shell session on it
        return {'ip': ip, 'name': name or 'SoundBridge', 'model': model_hint}
    try:
        txt = _ask(ip, 4444, ['displaytype'], 'SoundBridge>')
        low = txt.split('displaytype', 1)[-1].lower()
        for key, mdl in _MODELS:
            if key in low:
                model = mdl
                break
    except OSError:
        pass
    return {'ip': ip, 'name': name or 'SoundBridge', 'model': model}


def scan():
    hosts = []
    for n in local_networks():
        hosts += [str(h) for h in n.hosts()]
    found, lock = [], threading.Lock()
    todo = list(dict.fromkeys(hosts))

    def worker():
        while True:
            with lock:
                if not todo:
                    return
                ip = todo.pop()
            r = probe(ip)
            if r:
                with lock:
                    found.append(r)
    ts = [threading.Thread(target=worker, daemon=True) for _ in range(120)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(40)
    return sorted(found, key=lambda r: [int(x) for x in r['ip'].split('.')])
