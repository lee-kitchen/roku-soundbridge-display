"""Presets and favourites of one SoundBridge on this network. No login, so it answers this PC only.

The radio service (bin/py/roku_radio.py) reads the same per-unit files. Saving a preset writes the whole list and a
flag; at the unit's next check (every 10 minutes, with Data Upload on) it collects the list.

Set up in app_config/radio/site.json: {"unit_ip": "...", "mac": "00:0D:4B:..", "relay": "http://<pc>:8090/radio?u="}.
Without that file the feature is off."""
import json
import os
import re
import threading
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from flask import abort, jsonify, request

DATA = os.environ.get('RADIO_DATA') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app_config', 'radio')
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


def unit_presets(c):
    """The presets as they are on the unit now."""
    names = [x for x in rcp(c, 'ListPresets') if x.startswith('ListPresets: ') and 'ListResult' not in x]
    out = []
    for i in range(min(len(names), 18)):
        f = {}
        for line in rcp(c, 'GetPresetInfo %d' % i):
            k, sep, v = line.partition('GetPresetInfo: ')[2].partition(': ')
            if sep:
                f[k] = v
        if f.get('URL') and SLOT.match(f.get('preset', '')):
            out.append({'slot': f['preset'], 'name': f.get('name', ''), 'url': f['URL'],
                        'internet': f.get('type') == 'kInternetPreset'})
    return out


def waiting_presets(c):
    """The list saved here that the unit has not collected yet."""
    root = ET.parse(path(c, '.presets.xml')).getroot()
    return [{'slot': p.findtext('preset'), 'name': p.findtext('name') or '', 'url': p.findtext('value') or '',
             'internet': True} for p in root.findall('Presets/Preset')]


def current(c):
    pending = os.path.exists(path(c, '.update'))
    return pending, waiting_presets(c) if pending else unit_presets(c)


def state(c):
    pending, presets = current(c)
    favs = set(read_json(c, '.favorites.json'))
    return jsonify(enabled=True, pending=pending,
                   presets=[{'slot': p['slot'], 'name': p['name']} for p in presets],
                   favourites=[{'id': s['id'], 'name': s['name']} for s in read_json(c, '.stations.json') if s['id'] in favs])


def playable(c, url):
    """The unit cannot play https or HLS itself, so streams go through the app's relay when there is one."""
    url = str(url or '').strip()
    if not re.match(r'^https?://[^\s"\'<>]{4,400}$', url, re.I):
        raise RadioError('That station has no usable address.')
    relay = c.get('relay')
    if relay and not url.startswith(relay):
        url = relay + urllib.parse.quote(url, safe='')
    if len(url) > 190:
        raise RadioError("That station's address is too long for the radio.")
    return url


def clean_name(name):
    return ' '.join(str(name or '').split())[:60] or 'Station'


def register(app):
    def ready():
        # this PC only: another host name here would mean a web page elsewhere is trying to reach us
        if request.remote_addr != '127.0.0.1' or request.host.split(':')[0] not in ('127.0.0.1', 'localhost'):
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

    @app.put('/api/radio/presets/<slot>')
    def set_preset(slot):
        c = ready()
        if not SLOT.match(slot):
            abort(404)
        d = request.get_json(silent=True) or {}
        new = {'slot': slot, 'name': clean_name(d.get('name')), 'url': playable(c, d.get('url'))}
        with _lock:
            _pending, presets = current(c)
            # the whole list is replaced on the unit, so anything we cannot write back would be lost
            if not all(p['internet'] for p in presets):
                raise RadioError('The radio has presets that are not internet stations, so they cannot be edited here.')
            presets = [p for p in presets if p['slot'] != slot] + [new]
            root = ET.Element('request')
            client = ET.SubElement(root, 'client')
            ET.SubElement(client, 'mac').text = c['mac']
            box = ET.SubElement(root, 'Presets')
            for p in sorted(presets, key=lambda p: p['slot']):
                e = ET.SubElement(box, 'Preset')
                for tag, value in (('name', p['name']), ('type', 'Url'), ('preset', p['slot']), ('value', p['url'])):
                    ET.SubElement(e, tag).text = value
            write(c, '.presets.xml', ET.tostring(root, encoding='utf-8'))
            write(c, '.update', b'1')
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
