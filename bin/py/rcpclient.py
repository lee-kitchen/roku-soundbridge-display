"""Short, one-off RCP requests to a SoundBridge, shared by the Radio Guide and Roku Remote. (rcp.py is the Roku UI app's
own long-running channel.) Reads use HTTP /RCP on port 80; commands that change something use a session on port 5555."""
import socket
import urllib.parse
import urllib.request


class RadioError(Exception):
    pass


UNREACHABLE = 'The radio cannot be reached. Is it switched on?'


def rcp(ip, command):
    body = urllib.parse.urlencode({'command': command}).encode()
    try:
        with urllib.request.urlopen('http://%s/RCP' % ip, body, timeout=6) as r:
            return r.read(20000).decode('utf-8', 'replace').splitlines()
    except OSError:
        raise RadioError(UNREACHABLE)


def fields(ip, command):
    """A reply of 'Command: key: value' lines as a dict."""
    out = {}
    for line in rcp(ip, command):
        k, sep, v = line.partition(command.split()[0] + ': ')[2].partition(': ')
        if sep:
            out[k] = v
    return out


def value(ip, command):
    for line in rcp(ip, command):
        if line.startswith(command + ': '):
            return line[len(command) + 2:].strip()
    return ''


def send(ip, commands):
    """Run commands in one session: the unit keeps the 'working song' per session."""
    try:
        with socket.create_connection((ip, 5555), 6) as s:
            f = s.makefile('rb')
            f.readline()                                     # "roku: ready"
            for command in commands:
                s.sendall((command + '\r\n').encode())
                name = command.split()[0] + ': '
                for _ in range(20):
                    reply = f.readline().decode('utf-8', 'replace').strip()
                    if reply.startswith(name) or not reply:
                        break
                if not reply.startswith(name) or 'Error' in reply:
                    raise RadioError('The radio did not accept that (%s).' % (reply or 'no reply'))
    except OSError:
        raise RadioError(UNREACHABLE)


def now_playing(ip):
    song = fields(ip, 'GetCurrentSongInfo')
    vol = value(ip, 'GetVolume')
    return {'power': value(ip, 'GetPowerState'), 'transport': value(ip, 'GetTransportState'),
            'title': song.get('title', ''), 'station': song.get('artist', ''),
            'volume': int(vol) if vol.isdigit() else None}


def session(ip, commands, timeout=30):
    """Commands whose replies run to several lines (lists, and connecting, which takes a while), in one session.
    Returns the lines of each reply."""
    out = []
    try:
        with socket.create_connection((ip, 5555), 6) as s:
            s.settimeout(timeout)
            f = s.makefile('rb')
            f.readline()                                     # "roku: ready"
            for command in commands:
                s.sendall((command + '\r\n').encode())
                name, lines = command.split()[0] + ': ', []
                for _ in range(400):
                    reply = f.readline().decode('utf-8', 'replace').strip()
                    if not reply:
                        break
                    if not reply.startswith(name):
                        continue
                    lines.append(reply[len(name):])
                    last = lines[-1]
                    if 'Error' in last:
                        raise RadioError('The radio did not accept that (%s).' % reply)
                    # done: the end of a list or a transaction, or a plain one-line answer
                    if last in ('ListResultEnd', 'TransactionComplete', 'OK') or (len(lines) == 1 and last != 'TransactionInitiated'
                                                                                  and not last.startswith('ListResultSize')):
                        break
                out.append(lines)
    except OSError:
        raise RadioError(UNREACHABLE)
    return out


def has_tuner(ip):
    """A SoundBridge Radio (R1000), the model with AM and FM, is the one with a 280 x 32 display: 1120 bytes."""
    lines = session(ip, ['GetDisplayData'], 8)[0]
    return any(x.replace(' ', '') == 'databytes:1120' for x in lines)


def screen(ip):
    """The bytes of what is on the unit's display (4 per column, top dot = highest bit), b'' if it did not send them."""
    try:
        with socket.create_connection((ip, 5555), 6) as s:
            s.settimeout(4)
            f = s.makefile('rb')
            f.readline()                                     # "roku: ready"
            s.sendall(b'GetDisplayData\r\n')
            for _ in range(5):
                size = f.readline().decode('ascii', 'replace').rpartition('data bytes: ')[2].strip()
                if size.isdigit():
                    return bytes.fromhex(f.read(int(size) * 2).decode('ascii'))
    except (OSError, ValueError):
        pass
    return b''
