"""Now playing, controls, presets and favourites of the SoundBridges on this network (the list is in radios.py). Without a site password it answers
this computer only.

Everything is sent straight to the radio and takes effect at once. Favourites are files that the radio service
(bin/py/roku_radio.py) reads. (That service can also hand a whole preset list to a radio the server cannot reach, see
Firmware_Radio_Protocol.md 5c; this module does not need that.)

Set up in data/site.json: {"unit_ip": "...", "mac": "00:0D:4B:..", "relay": "http://<server>:8096/radio?u="}.
Which radio a request is for is given as ?radio=<MAC address>."""
import ipaddress
import json
import os
import re
import threading
import time
import urllib.parse

from flask import abort, jsonify, request

from paths import DATA

import banks
import radios
import rcpclient
import shortlinks
from rcpclient import RadioError

SLOT = re.compile(r'^[A-C][1-6]$')
_lock = threading.Lock()


def config(mac=''):
    """The settings for one radio (the first one when none is named), or None."""
    r = radios.pick(mac)
    return dict(radios.site(), unit_ip=r['ip'], mac=r.get('mac', '')) if r else None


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
    return rcpclient.rcp(c['unit_ip'], command)


def fields(c, command):
    return rcpclient.fields(c['unit_ip'], command)


def send(c, commands):
    rcpclient.send(c['unit_ip'], commands)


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


def all_slots(items):
    """Presets as the 18 of a bank, A1 to C6."""
    out = [{'name': '', 'url': '', 'empty': True} for _ in range(18)]
    for p in items:
        out[slot_index(p['slot'])] = {'name': p['name'], 'url': p['url'], 'empty': False}
    return out


def slot_index(slot):
    return (ord(slot[0]) - 65) * 6 + int(slot[1]) - 1


def slot_name(i):
    return 'ABC'[i // 6] + str(i % 6 + 1)


def held(p):
    """What a slot holds, for comparing: None when empty."""
    return None if not p or p.get('empty') or not p.get('url') else (p.get('name', ''), p['url'])


def write_slot(c, i, p):
    if not held(p):
        send(c, ['ClearWorkingSong', 'SetPreset %s working' % slot_name(i)])
        time.sleep(2)
        return
    if not re.match(r'^https?://[^\s"\'<>]{4,190}$', p['url'], re.I) or len(p['url']) > 190:
        raise RadioError("%s's address cannot be saved on the radio." % (p.get('name') or slot_name(i)))
    save_preset(c, slot_name(i), clean_name(p.get('name')), p['url'])


def home_address(text):
    try:
        a = ipaddress.ip_address(text.strip())
    except ValueError:
        return False
    return a.is_private or a.is_loopback


def open_to(req):
    """LAN_OPEN=1: no password, for anyone on the home network. Not for a visitor passed on from the internet by a
    reverse proxy, nor under a public name (which is how a web page elsewhere could try to reach us)."""
    name = req.host.rsplit(':', 1)[0].lower()
    passed_on = [x for x in req.headers.get('X-Forwarded-For', '').split(',') if x.strip()]
    return (home_address(req.remote_addr or '') and all(map(home_address, passed_on))
            and (home_address(name) or name == 'localhost' or '.' not in name or name.endswith(('.local', '.lan', '.home'))))


def register(app, password, finder):
    """finder(genres, country) gives stations, in no particular order, for filling empty presets."""
    def allowed():
        # the radio is on the home network, so only the home network may drive it
        here = ipaddress.ip_address(request.remote_addr or '0.0.0.0')
        if password:
            return here.is_private or here.is_loopback
        if os.environ.get('LAN_OPEN') == '1':
            return open_to(request)
        # no password: this computer only; another host name would mean a web page elsewhere is trying to reach us
        return here.is_loopback and request.host.split(':')[0] in ('127.0.0.1', 'localhost')

    def check():
        if not allowed():
            abort(403)
        if request.method in ('POST', 'PUT') and not request.is_json:
            abort(415)

    def ready():
        check()
        c = config(request.args.get('radio', ''))
        if not c:
            raise RadioError('That radio is not in the list.')
        if not c['mac']:
            raise RadioError('That radio has not answered yet.')
        return c

    @app.errorhandler(RadioError)
    def radio_error(e):
        return jsonify(error=str(e)), 502

    @app.get('/api/radios')
    def radio_list():
        if not allowed():
            return jsonify(enabled=False)
        return jsonify(enabled=True, radios=radios.listing())

    @app.post('/api/radios')
    def radio_change():
        check()
        d = request.get_json(silent=True) or {}
        action, found = d.get('action'), None
        if action == 'scan':
            found = radios.scan()
        elif action == 'add':
            radios.add(d.get('ip'), d.get('name'))
        elif action == 'rename':
            radios.rename(str(d.get('mac') or ''), d.get('name'))
        elif action == 'remove':
            radios.remove(str(d.get('mac') or ''))
        else:
            abort(400)
        return jsonify(enabled=True, radios=radios.listing(), found=found)

    @app.get('/api/radio')
    def radio():
        return state(ready())

    @app.get('/api/radio/now')
    def now():
        return jsonify(rcpclient.now_playing(ready()['unit_ip']))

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
            command = 'PlayPreset %d' % slot_index(v)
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

    def pick_station(d, used):
        """A random station not already in the list, as a preset with an address the radio can play."""
        genres = [str(g)[:30] for g in d.get('genres') or [] if isinstance(g, str)][:30]
        relay = not d.get('direct') and radios.site().get('relay')
        urls = {p['url'] for p in used if held(p)}
        names = {p['name'].lower() for p in used if held(p)}
        for s in finder(genres, str(d.get('country') or '')[:2]):
            if s['name'].lower() in names or not (s['direct'] or relay):
                continue
            url = s['url'] if s['direct'] else playable(radios.site(), s['url'])
            if url not in urls and len(url) <= 190:
                return {'name': clean_name(s['name']), 'url': url, 'empty': False}
        return None

    def bank_list():
        items, shared, writable = banks.listing()
        return jsonify(shared=shared, writable=writable, banks=[
            {'id': b['id'], 'name': b['name'],
             'presets': [{'slot': slot_name(i), 'name': p.get('name', '')} for i, p in enumerate(b['presets'][:18]) if held(p)]}
            for b in items])

    @app.get('/api/banks')
    def get_banks():
        check()
        return bank_list()

    @app.post('/api/banks')
    def change_bank():
        check()
        d = request.get_json(silent=True) or {}
        action, bank_id = d.get('action'), str(d.get('id') or '')
        name = ' '.join(str(d.get('name') or '').split())[:40]
        with _lock:
            if action in ('new', 'keep'):                 # an empty bank, or what is on the radio now
                if any(b['name'].lower() == name.lower() for b in banks.listing()[0]):
                    raise RadioError('There is already a bank called "%s".' % name)
                items = unit_presets(ready()) if action == 'keep' else []
                banks.act({'action': 'save', 'name': name, 'presets': all_slots(items)})
            elif action == 'rename':
                banks.act({'action': 'rename', 'id': bank_id, 'name': name})
            elif action == 'delete':
                banks.act({'action': 'delete', 'id': bank_id})
            elif action in ('set', 'fill'):
                b = banks.get(bank_id)
                presets = [dict(p) for p in b['presets'][:18]]
                presets += [{'name': '', 'url': '', 'empty': True}] * (18 - len(presets))
                if action == 'set':
                    slot = str(d.get('slot') or '')
                    if not SLOT.match(slot):
                        abort(400)
                    url = str(d.get('url') or '')
                    if url and not d.get('direct'):
                        url = playable(radios.site(), url)
                    presets[slot_index(slot)] = {'name': clean_name(d.get('name')) if url else '', 'url': url, 'empty': not url}
                else:
                    for i in range(18):
                        if not held(presets[i]):
                            p = pick_station(d, presets)
                            if not p:
                                break
                            presets[i] = p
                banks.act({'action': 'save', 'id': b['id'], 'name': b['name'], 'presets': presets})
            else:
                abort(400)
        return bank_list()

    @app.get('/api/banks/<bank_id>/changes')
    def bank_changes(bank_id):
        """The slots of the radio that loading this bank would rewrite."""
        c = ready()
        now, want = all_slots(unit_presets(c)), banks.get(bank_id)['presets']
        return jsonify(slots=[slot_name(i) for i in range(18) if held(now[i]) != held(want[i] if i < len(want) else None)])

    @app.post('/api/banks/<bank_id>/load/<slot>')
    def bank_load(bank_id, slot):
        c = ready()
        if not SLOT.match(slot):
            abort(404)
        want = banks.get(bank_id)['presets']
        i = slot_index(slot)
        with _lock:
            write_slot(c, i, want[i] if i < len(want) else None)
            try:                                  # a list still waiting for the unit would undo this
                os.remove(path(c, '.update'))
            except OSError:
                pass
        return jsonify(ok=True)

    @app.post('/api/radio/fill/<slot>')
    def fill_slot(slot):
        c = ready()
        if not SLOT.match(slot):
            abort(404)
        with _lock:
            now = all_slots(unit_presets(c))
            if not held(now[slot_index(slot)]):
                p = pick_station(request.get_json(silent=True) or {}, now)
                if not p:
                    raise RadioError('No more suitable stations were found.')
                write_slot(c, slot_index(slot), p)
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
