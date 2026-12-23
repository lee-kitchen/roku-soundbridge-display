"""Roku Remote: a phone-friendly remote control for a SoundBridge on this network. Needs nothing but the unit.

The unit's address comes from ROKU_IP, or data/remote.json: {"unit_ip": "192.168.1.149"}.
Without a password (REMOTE_PASSWORD) it answers this computer only."""
import hmac
import ipaddress
import json
import os
import re
import sys
import threading
import time
import urllib.parse
import urllib.request

from flask import Flask, abort, jsonify, render_template, request

HERE = os.path.dirname(os.path.abspath(__file__))
SHARED = os.path.normpath(os.path.join(HERE, '..', 'bin', 'py'))      # in Docker rcpclient.py sits beside this file
if os.path.isdir(SHARED):
    sys.path.append(SHARED)

import rcpclient  # noqa: E402

DATA = os.environ.get('REMOTE_DATA') or os.path.join(HERE, 'data')
PASSWORD = os.environ.get('REMOTE_PASSWORD', '')
KEYS = {'CK_' + k for k in ('POWER', 'MENU', 'EXIT', 'BRIGHTNESS', 'NORTH', 'SOUTH', 'EAST', 'WEST', 'SELECT', 'PREVIOUS',
                            'PAUSE', 'STOP', 'NEXT', 'SOURCE', 'SEARCH', 'VOLUME_UP', 'VOLUME_DOWN', 'SHUFFLE', 'REPEAT')}

STREAM = re.compile(r'''^https?://[^\s"'<>]{4,600}\Z''', re.I)
ROKU_UI = os.environ.get('ROKU_UI_URL', 'http://127.0.0.1:8090').rstrip('/')

app = Flask(__name__)
_wrong = {}                                  # visitor address -> (minute, wrong passwords)
_lock = threading.Lock()


def relay():
    """Where streams the unit cannot play are sent, for example http://<server>:8096/radio?u= ('' = none)."""
    url = os.environ.get('RELAY', '')
    if not url:
        try:
            with open(os.path.join(DATA, 'remote.json'), encoding='utf-8') as f:
                url = json.load(f).get('relay', '')
        except (OSError, ValueError, AttributeError):
            pass
    return url


def unit_ip():
    ip = os.environ.get('ROKU_IP', '')
    if not ip:
        try:
            with open(os.path.join(DATA, 'remote.json'), encoding='utf-8') as f:
                ip = json.load(f)['unit_ip']
        except (OSError, ValueError, KeyError, TypeError):
            abort(503, 'Put the unit address in data/remote.json or ROKU_IP.')
    return ip


@app.before_request
def guard():
    here = ipaddress.ip_address(request.remote_addr or '0.0.0.0')
    if request.path == '/api/ping':          # lets the Roku UI app see that the remote is running
        return None
    if PASSWORD:
        if not (here.is_private or here.is_loopback):
            abort(403)
        minute, who = int(time.time() // 60), str(here)
        with _lock:
            m, n = _wrong.get(who, (minute, 0))
        if m == minute and n >= 10:
            return 'Too many wrong passwords. Wait a minute.', 429
        given = request.authorization.password if request.authorization else None
        if given is None or not hmac.compare_digest(given.encode(), PASSWORD.encode()):
            if given is not None:
                with _lock:
                    _wrong[who] = (minute, n + 1 if m == minute else 1)
            return 'Password needed', 401, {'WWW-Authenticate': 'Basic realm="Roku Remote", charset="UTF-8"'}
    # no password: this computer only; another host name would mean a web page elsewhere is trying to reach us
    elif not here.is_loopback or request.host.split(':')[0] not in ('127.0.0.1', 'localhost'):
        abort(403)
    if request.method == 'POST' and not request.is_json:
        abort(415)
    return None


@app.after_request
def headers(resp):
    resp.headers['Content-Security-Policy'] = "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    return resp


@app.errorhandler(rcpclient.RadioError)
def radio_error(e):
    return jsonify(error=str(e)), 502


@app.get('/')
def index():
    return render_template('index.html')


@app.get('/api/ping')
def ping():
    return jsonify(app='roku-remote', lan=bool(PASSWORD))


_sleep = {'until': 0.0, 'timer': None}
SLEEP = (15, 30, 60, 90)


def sleep_left():
    """Whole minutes left on the sleep timer, 0 when it is off."""
    left = _sleep['until'] - time.time()
    return int(left // 60) + 1 if left > 0 else 0


def fade_and_pause(ip):
    try:
        vol = rcpclient.value(ip, 'GetVolume')
        start = int(vol) if vol.isdigit() else 0
        for step in range(1, 6):
            rcpclient.send(ip, ['SetVolume %d' % (start * (5 - step) // 5)])
            time.sleep(2)
        rcpclient.send(ip, ['Pause', 'SetVolume %d' % start])
    except rcpclient.RadioError:
        pass                                 # the unit is off already


@app.post('/api/sleep')
def sleep():
    """Each press steps 15, 30, 60, 90 minutes, then off. The timer lives here, so it needs this program running."""
    ip = unit_ip()
    with _lock:
        nxt = next((m for m in SLEEP if m > sleep_left()), 0)
        if _sleep['timer']:
            _sleep['timer'].cancel()
        _sleep.update(until=time.time() + nxt * 60 - 1 if nxt else 0.0, timer=None)
        if nxt:
            _sleep['timer'] = threading.Timer(nxt * 60, fade_and_pause, [ip])
            _sleep['timer'].daemon = True
            _sleep['timer'].start()
    return jsonify(sleep=nxt)


@app.get('/api/now')
def now():
    ip = unit_ip()
    d = rcpclient.now_playing(ip)
    d.update(sleep=sleep_left())
    return jsonify(d)


@app.get('/api/queue')
def queue():
    lines = rcpclient.rcp(unit_ip(), 'ListNowPlayingQueue')
    names = [x.partition(': ')[2] for x in lines if x.startswith('ListNowPlayingQueue: ') and 'ListResult' not in x]
    return jsonify([{'index': i, 'name': n} for i, n in enumerate(names[:200])])


@app.get('/api/presets')
def presets():
    """The unit's presets; index is what PlayPreset takes (0 = A1)."""
    ip = unit_ip()
    names = [x for x in rcpclient.rcp(ip, 'ListPresets') if x.startswith('ListPresets: ') and 'ListResult' not in x]
    out = []
    for i in range(min(len(names), 18)):
        f = rcpclient.fields(ip, 'GetPresetInfo %d' % i)
        slot = f.get('preset', '')
        if f.get('URL') and len(slot) == 2 and slot[0] in 'ABC' and slot[1] in '123456':
            out.append({'slot': slot, 'index': (ord(slot[0]) - 65) * 6 + int(slot[1]) - 1, 'name': f.get('name', '')})
    return jsonify(out)


def release_display():
    """While the Roku UI app is drawing on the display the unit ignores its menu keys. Ask the app to let go for two
    minutes (each press starts the two minutes again, then the app takes the display back by itself)."""
    body = json.dumps({'on': True, 'minutes': 2}).encode()
    try:
        with urllib.request.urlopen(ROKU_UI + '/api/state', timeout=4) as r:
            drawing = not json.loads(r.read()).get('released')
        req = urllib.request.Request(ROKU_UI + '/api/pause', body, {'Content-Type': 'application/json'})
        urllib.request.urlopen(req, timeout=8).close()
        if drawing:
            time.sleep(2)                    # keys sent at once arrive late, while the unit is still leaving the app's picture
    except (OSError, ValueError):
        pass                                 # no Roku UI app: nothing is holding the display


def command_for(ip, key):
    """Playback keys have commands of their own, which work whatever is on the display."""
    if key == 'CK_PAUSE':
        return 'Pause' if rcpclient.value(ip, 'GetTransportState') == 'Play' else 'Play'
    if key in ('CK_STOP', 'CK_NEXT', 'CK_PREVIOUS'):
        return key[3:].title()
    release_display()
    return 'IrDispatchCommand ' + key


@app.get('/api/search')
def search():
    """Stations from the free radio-browser.info directory, each with the address the unit is to be given."""
    name = request.args.get('q', '').strip()[:60]
    if not name:
        return jsonify([])
    via = relay()
    q = {'name': name, 'hidebroken': 'true', 'order': 'clickcount', 'reverse': 'true', 'limit': 40 if via else 150}
    if not via:
        q['is_https'] = 'false'
    for host in ('all.api.radio-browser.info', 'de1.api.radio-browser.info', 'de2.api.radio-browser.info'):
        try:
            req = urllib.request.Request('https://%s/json/stations/search?%s' % (host, urllib.parse.urlencode(q)),
                                         headers={'User-Agent': 'RokuRemote/0.1'})
            with urllib.request.urlopen(req, timeout=10) as r:
                rows = json.loads(r.read(3_000_000))
            break
        except (OSError, ValueError):
            continue
    else:
        return jsonify(error='The station directory cannot be reached. Try again shortly.'), 502
    out = []
    for x in rows:
        url = str(x.get('url_resolved') or x.get('url') or '')
        if not STREAM.match(url):
            continue
        direct = (url.lower().startswith('http://') and not x.get('hls') and str(x.get('codec')).upper() in ('MP3', 'WMA')
                  and not urllib.parse.urlparse(url).path.lower().endswith(('.m3u', '.m3u8', '.pls')))
        if direct or via:
            out.append({'name': str(x.get('name') or '').strip()[:80] or 'Station', 'kbps': int(x.get('bitrate') or 0),
                        'play': url if direct else via + urllib.parse.quote(url, safe='')})
    return jsonify(out[:40])


_tuner = {}                                  # unit address -> has it AM and FM
_source_lock = threading.Lock()              # one source press is watched at a time
try:
    with open(os.path.join(SHARED if os.path.isdir(SHARED) else HERE, '..' if os.path.isdir(SHARED) else '', 'fontglyphs.json'), encoding='utf-8') as f:
        BANNER = json.load(f)['3']           # the large font the source names are shown in
except (OSError, ValueError, KeyError):
    BANNER = {}


def outline(columns):
    """The lit dots of (x, 32-bit column) pairs, moved to the top left, so that position does not matter."""
    dots = {(x, y) for x, c in columns for y in range(32) if c >> (31 - y) & 1}
    if not dots:
        return frozenset()
    left, top = min(x for x, _ in dots), min(y for _, y in dots)
    return frozenset((x - left, y - top) for x, y in dots)


def words(text):
    """What the unit's screen shows for these words."""
    x, columns = 0, []
    for ch in text:
        g = BANNER.get(str(ord(ch)))
        if not g:
            return None
        columns += [(x + g['o'] + i, c) for i, c in enumerate(g['c'])]
        x += g['a']
    return outline(columns)


def press_source(ip):
    """The unit's own source key, stepping on past AM and FM on a unit that has no tuner (its key offers them anyway)."""
    if ip not in _tuner:
        _tuner[ip] = rcpclient.has_tuner(ip)
    release_display()
    with _source_lock:
        rcpclient.send(ip, ['IrDispatchCommand CK_SOURCE'])
        if not _tuner[ip]:
            skip_tuner(ip)


def skip_tuner(ip):
    """Watch the screen after a source press. A name scrolls in and stays about a second, and only a press made while it
    is still there moves on, so press again the moment AM or FM shows."""
    skip = [words('AM Radio'), words('FM Radio')]
    last, end = None, time.time() + 0.9
    while time.time() < end:
        raw = rcpclient.screen(ip)
        shown = outline((i // 4, int.from_bytes(raw[i:i + 4], 'big')) for i in range(0, len(raw), 4))
        if shown in skip:
            rcpclient.send(ip, ['IrDispatchCommand CK_SOURCE'])
            last, end = None, time.time() + 0.9
        elif shown == last and len(shown) > 500:
            return                           # another source's name, no longer moving
        else:
            last = shown
            time.sleep(0.05)


@app.post('/api/do')
def do():
    d = request.get_json(silent=True) or {}
    action, v = d.get('action'), d.get('value')
    if action == 'key' and v == 'CK_SOURCE':
        press_source(unit_ip())
        return jsonify(ok=True)
    if action == 'key' and v in KEYS:
        command = command_for(unit_ip(), v)
    elif action == 'volume' and isinstance(v, int) and 0 <= v <= 100:
        command = 'SetVolume %d' % v
    elif action == 'queue' and isinstance(v, int) and 0 <= v < 200:
        command = 'PlayIndex %d' % v
    elif action == 'station' and isinstance(v, str) and v.startswith('http://') and STREAM.match(v):
        command = 'PlayStation ' + v          # no spaces or line breaks get this far, so it stays one command
    elif action == 'preset' and isinstance(v, int) and 0 <= v < 18:
        command = 'PlayPreset %d' % v
    else:
        abort(400)
    rcpclient.send(unit_ip(), [command])
    return jsonify(ok=True)


if __name__ == '__main__':
    from waitress import serve
    host = '0.0.0.0' if PASSWORD else '127.0.0.1'
    port = int(os.environ.get('PORT', 8094))
    print('Roku Remote on http://%s:%d' % (host, port), flush=True)
    serve(app, host=host, port=port, threads=8)
