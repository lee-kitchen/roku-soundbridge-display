"""Now playing, controls, presets and favourites of one SoundBridge on this network. Without a site password it answers
this computer only.

Everything is sent straight to the radio and takes effect at once. Favourites are files that the radio service
(bin/py/roku_radio.py) reads. (That service can also hand a whole preset list to a radio the server cannot reach, see
Firmware_Radio_Protocol.md 5c; this module does not need that.)

Set up in data/site.json: {"unit_ip": "...", "mac": "00:0D:4B:..", "relay": "http://<server>:8096/radio?u="}.
Without that file the feature is off."""
import ipaddress
import json
import os
import re
import socket
import threading
import time
import urllib.parse
import urllib.request

from flask import abort, jsonify, request

from paths import DATA

import shortlinks

SLOT = re.compile(r'^[A-C][1-6]$')
_lock = threading.Lock()


class RadioError(Exception):
    pass


def config():
    try:
        with open(os.path.join(DATA, 'site.json'), encoding='utf-8') as f:
            c = json.load(f)
        if re.match(r'^[0-9A-F]{2}(:[0-9A-F]{2}){5}$', c['mac']) and c['unit_ip']:
            return c
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def path(c, ext):
    return os.path.join(DATA, c['mac'].replace(':', '-') + ext)


def read_json(c, ext):
    try:
        with open(path(c, ext), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def write(c, ext, data):
    tmp = path(c, ext) + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(data)
    os.replace(tmp, path(c, ext))


def rcp(c, command):
    body = urllib.parse.urlencode({'command': command}).encode()
    try:
        with urllib.request.urlopen('http://%s/RCP' % c['unit_ip'], body, timeout=6) as r:
            return r.read(20000).decode('utf-8', 'replace').splitlines()
    except OSError:
        raise RadioError('The radio cannot be reached. Is it switched on?')


def fields(c, command):
    """A reply of 'Command: key: value' lines as a dict."""
    out = {}
    for line in rcp(c, command):
        k, sep, v = line.partition(command.split()[0] + ': ')[2].partition(': ')
        if sep:
            out[k] = v
    return out


def value(c, command):
    for line in rcp(c, command):
        if line.startswith(command + ': '):
            return line[len(command) + 2:].strip()
    return ''


def send(c, commands):
    """Changes go over one RCP session (port 5555): the unit keeps the 'working song' per session."""
    try:
        with socket.create_connection((c['unit_ip'], 5555), 6) as s:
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
        raise RadioError('The radio cannot be reached. Is it switched on?')


def unit_presets(c):
    """The presets as they are on the unit now."""
    names = [x for x in rcp(c, 'ListPresets') if x.startswith('ListPresets: ') and 'ListResult' not in x]
    out = []
    for i in range(min(len(names), 18)):
        f = fields(c, 'GetPresetInfo %d' % i)
        if f.get('URL') and SLOT.match(f.get('preset', '')):
            out.append({'slot': f['preset'], 'name': f.get('name', ''), 'url': f['URL']})
    return out


def state(c):
    favs = set(read_json(c, '.favorites.json'))
    return jsonify(enabled=True, presets=[{'slot': p['slot'], 'name': p['name']} for p in unit_presets(c)],
                   favourites=[{'id': s['id'], 'name': s['name']} for s in read_json(c, '.stations.json') if s['id'] in favs])


def playable(c, url):
    """The unit cannot play https or HLS itself, so streams go through the app's relay when there is one."""
    url = str(url or '').strip()
    if not re.match(r'^https?://[^\s"\'<>]{4,400}$', url, re.I):
        raise RadioError('That station has no usable address.')
    relay = c.get('relay')
    if relay and not url.startswith(relay.split('?')[0]):
        wrapped = relay + urllib.parse.quote(url, safe='')
        if len(wrapped) > 190:                  # the unit keeps 190 characters: store the address here under a short id
            wrapped = relay.split('?')[0] + '?s=' + shortlinks.shorten(url)
        url = wrapped
    if len(url) > 190:
        raise RadioError("That station's address is too long for the radio.")
    return url


def clean_name(name):
    return ' '.join(str(name or '').split())[:60] or 'Station'


def save_preset(c, slot, name, url):
    send(c, ['ClearWorkingSong', 'SetWorkingSongInfo remoteStream 1', 'SetWorkingSongInfo playlistURL ' + url,
             'SetWorkingSongInfo format remotePLS', 'SetWorkingSongInfo url ' + url,      # names are case-sensitive
             'SetWorkingSongInfo title ' + name, 'SetWorkingSongInfo artist Internet Radio',
             'SetPreset %s working' % slot])
    time.sleep(2)                                # the unit takes a moment to store it


def register(app, password):
    def ready():
        # the radio is on the home network, so only the home network may drive it
        here = ipaddress.ip_address(request.remote_addr or '0.0.0.0')
        if password:
            if not (here.is_private or here.is_loopback):
                abort(403)
        # no password: this computer only; another host name would mean a web page elsewhere is trying to reach us
        elif not here.is_loopback or request.host.split(':')[0] not in ('127.0.0.1', 'localhost'):
            abort(403)
        if request.method in ('POST', 'PUT') and not request.is_json:
            abort(415)
        c = config()
        if not c:
            abort(404)
        return c

    @app.errorhandler(RadioError)
    def radio_error(e):
        return jsonify(error=str(e)), 502

    @app.get('/api/radio')
    def radio():
        if not config():
            return jsonify(enabled=False)
        return state(ready())

    @app.get('/api/radio/now')
    def now():
        c = ready()
        song = fields(c, 'GetCurrentSongInfo')
        vol = value(c, 'GetVolume')
        return jsonify(power=value(c, 'GetPowerState'), transport=value(c, 'GetTransportState'),
                       title=song.get('title', ''), station=song.get('artist', ''),
                       volume=int(vol) if vol.isdigit() else None)

    @app.post('/api/radio/control')
    def control():
        c = ready()
        d = request.get_json(silent=True) or {}
        action, v = d.get('action'), d.get('value')
        if action in ('play', 'pause'):
            command = action.title()
        elif action == 'volume' and isinstance(v, int) and 0 <= v <= 100:
            command = 'SetVolume %d' % v
        elif action == 'preset' and isinstance(v, str) and SLOT.match(v):
            command = 'PlayPreset %d' % ((ord(v[0]) - 65) * 6 + int(v[1]) - 1)
        elif action == 'station':
            command = 'PlayStation ' + playable(c, d.get('url'))
        else:
            abort(400)
        with _lock:
            send(c, [command])
        return jsonify(ok=True)

    @app.put('/api/radio/presets/<slot>')
    def set_preset(slot):
        c = ready()
        if not SLOT.match(slot):
            abort(404)
        d = request.get_json(silent=True) or {}
        name, url = clean_name(d.get('name')), playable(c, d.get('url'))
        with _lock:
            save_preset(c, slot, name, url)
            try:                                  # a list still waiting for the unit would undo this
                os.remove(path(c, '.update'))
            except OSError:
                pass
        return state(c)

    @app.post('/api/radio/favourites')
    def add_favourite():
        c = ready()
        d = request.get_json(silent=True) or {}
        sid = str(d.get('id') or '')
        if not re.match(r'^[0-9a-f-]{36}$', sid, re.I):
            abort(400)
        tags = d.get('tags') if isinstance(d.get('tags'), list) else []
        entry = {'id': sid, 'name': clean_name(d.get('name')), 'url': playable(c, d.get('url')),
                 'Description': clean_name(d.get('name')), 'Genre': str(tags[0] if tags else '')[:40],
                 'Country': str(d.get('country') or '')[:60], 'Language': str(d.get('language') or '')[:40]}
        with _lock:
            stations = [s for s in read_json(c, '.stations.json') if s['id'] != sid] + [entry]
            write(c, '.stations.json', json.dumps(stations).encode())
            write(c, '.favorites.json', json.dumps(sorted(set(read_json(c, '.favorites.json')) | {sid})).encode())
        return state(c)

    @app.delete('/api/radio/favourites/<sid>')
    def remove_favourite(sid):
        c = ready()
        with _lock:
            # the station's details stay: the unit may still ask for it by id
            write(c, '.favorites.json', json.dumps(sorted(set(read_json(c, '.favorites.json')) - {sid})).encode())
        return state(c)
