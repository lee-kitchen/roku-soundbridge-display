"""SoundBridge models and their displays; best-effort auto-detection over the network."""
import re
import socket
import time

from util import S

PROFILES = {
    'M2000': {'w': 512, 'h': 32, 'label': 'M2000 (512 x 32 VFD)'},
    'M1000': {'w': 280, 'h': 16, 'label': 'M1000 (280 x 16 VFD, 2 lines max)'},
    'M1001': {'w': 280, 'h': 16, 'label': 'M1001 (280 x 16 VFD, 2 lines max)'},
    'M500': {'w': 280, 'h': 16, 'text': True, 'label': 'M500 (text only, 40 x 2 characters)'},
    'R1000': {'w': 280, 'h': 32, 'label': 'R1000 SoundBridge Radio (280 x 32 VFD)'},
    'M1001HR': {'w': 280, 'h': 32, 'label': 'Pinnacle M1001HR (280 x 32, as reported)'},
    'M400PX': {'w': 280, 'h': 16, 'text': True, 'label': 'Pinnacle M400PX (text only, 2 x 16 characters, as reported)'},
    'P-M1001': {'w': 280, 'h': 16, 'label': 'Pinnacle SoundBridge, M1001-like (280 x 16)'},
    'P-RADIO': {'w': 280, 'h': 32, 'label': 'Pinnacle SoundBridge Radio (280 x 32)'},
}
DEFAULT = 'M2000'
FORCE = {'model': None}                                      # set for a moment while pictures of the screens are drawn for another model
DET = {'model': '', 'raw': '', 'at': 0.0, 'error': ''}      # last detection result


def profile():
    """The display in use: the chosen model, or the detected one when set to auto."""
    m = FORCE['model'] or (S.cfg or {}).get('model', 'auto')
    if m == 'auto':
        m = DET['model'] or DEFAULT
    p = PROFILES.get(m, PROFILES[DEFAULT])
    return {'model': m, 'w': p['w'], 'h': p['h'], 'text': bool(p.get('text'))}


def width():
    return profile()['w']


def height():
    return profile()['h']


def _ask(host, port, cmds, wait=0.6):
    out = []
    s = socket.create_connection((host, port), timeout=3)
    try:
        s.settimeout(0.4)
        def drain(t):
            buf = b''; end = time.time() + t
            while time.time() < end:
                try:
                    b = s.recv(4096)
                    if not b:
                        break
                    buf += b
                except socket.timeout:
                    if buf:
                        break
            return buf.decode('utf-8', 'replace')
        out.append(drain(wait))
        for c in cmds:
            s.sendall((c + '\r\n').encode())
            out.append(f'> {c}\n' + drain(wait))
    finally:
        s.close()
    return '\n'.join(out)


def romcheck():
    """Read the unit's own flash chip sizes from its 'romcheck' shell command, so a software-update size limit can be
    checked against the real hardware rather than guessed from the model name. Returns {'roms': [(index, bytes, sectors), ...],
    'limit': bytes or None, 'raw': text, 'error': ''}. 'limit' is the biggest rom's capacity minus three 64 KB erase sectors,
    the rule confirmed against an M2000 (2 MB chip, limit 1,900,544 bytes)."""
    ip = S.cfg['ip']
    try:
        txt = _ask(ip, 4444, ['romcheck'])
    except OSError as e:
        return {'roms': [], 'limit': None, 'raw': '', 'error': f'Not connected: {e}'}
    body = txt.split('> romcheck', 1)[-1]
    roms = []
    for m in re.finditer(r'rom\s*(\d+)\s*:\s*bytes\s*=\s*(\d+)\s*,\s*sectors\s*=\s*(\d+)', body, re.I):
        roms.append((int(m.group(1)), int(m.group(2)), int(m.group(3))))
    if not roms:
        return {'roms': [], 'limit': None, 'raw': txt, 'error': "Could not read rom sizes from 'romcheck'"}
    cap = max(r[1] for r in roms)
    return {'roms': roms, 'limit': cap - 3 * 65536, 'raw': txt, 'error': ''}


def detect():
    """Ask the unit what it is. Tries the telnet shell and RCP; looks for an M-number in any reply."""
    ip = S.cfg['ip']
    try:                                                   # the shell command 'displaytype' names the attached display
        txt = _ask(ip, 4444, ['displaytype'])
        DET['raw'] = txt
        low = txt.split('> displaytype', 1)[-1].lower()
        for key, mdl in (('large', 'M2000'), ('small', 'M1000'), ('lcd', 'M500'), ('text', 'M500'), ('char', 'M500')):
            if key in low:
                DET.update(model=mdl, at=time.time(), error='')
                return DET
    except OSError as e:
        DET['error'] = f'Not connected: {e}'
    raw = ''
    DET['error'] = ''
    for port, cmds in ((5555, ['GetVersion', 'GetSoftwareVersion', 'GetHardwareVersion', 'GetSerialNumber']),
                       (4444, ['version', 'help'])):
        try:
            txt = _ask(ip, port, cmds)
        except OSError as e:
            DET['error'] = f'Not connected: {e}'
            continue
        raw += f'[{port}]\n{txt}\n'
        m = re.search(r'\bM\s?(500|1000|1001|2000)\b', txt, re.I)
        if m:
            DET.update(model='M' + m.group(1), raw=raw, at=time.time(), error='')
            return DET
    DET.update(model='', raw=raw, at=time.time())
    if not DET['error'] and not raw.strip():
        DET['error'] = 'No reply'
    elif not DET['error']:
        DET['error'] = 'The unit did not say which model it is: choose it from the list'
    return DET
