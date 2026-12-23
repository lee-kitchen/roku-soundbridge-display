"""The SoundBridges this site can control, kept in data/radios.json: [{"name", "ip", "mac", "model"}].

Until that file exists the one radio in data/site.json ("unit_ip" and "mac") is the list. A radio is known by its
MAC address, so its favourites stay with it when its network address changes.

When the Roku UI app is running (ROKU_UI_URL, by default on this computer; set it empty to turn this off) the two
share one list and one set of names. Roku UI is the master: a device added, renamed or removed there follows here, and
a change made here is sent to it, straight away or the next time it answers."""
import concurrent.futures
import ipaddress
import json
import os
import re
import threading
import urllib.request

from paths import DATA

import discover
import rcpclient
from rcpclient import RadioError

MAC = re.compile(r'^[0-9A-F]{2}(:[0-9A-F]{2}){5}$')
UI = os.environ.get('ROKU_UI_URL', 'http://127.0.0.1:8090').rstrip('/')
UNNAMED = 'My SoundBridge'                     # Roku UI's name for a device nobody has named
_lock = threading.RLock()


def _path():
    return os.path.join(DATA, 'radios.json')


def _json(path):
    try:
        with open(path, encoding='utf-8-sig') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def site():
    s = _json(os.path.join(DATA, 'site.json'))
    return s if isinstance(s, dict) else {}


def load():
    d = _json(_path())
    if not isinstance(d, list):
        s = site()
        d = [{'name': '', 'ip': s.get('unit_ip'), 'mac': s.get('mac'), 'model': ''}]
    return [r for r in d if isinstance(r, dict) and r.get('ip') and (not r.get('mac') or MAC.match(str(r['mac'])))]


def key(r):
    """What the page calls a radio: its MAC address, or its network address until it has answered once."""
    return r.get('mac') or r['ip']


def save(lst):
    os.makedirs(DATA, exist_ok=True)
    tmp = _path() + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(lst, f, indent=2)
    os.replace(tmp, _path())


def pick(wanted=''):
    """The radio asked for, or the first one when none is named. None if there is no such radio."""
    lst = load()
    return next((r for r in lst if not wanted or key(r) == wanted), None)


def _ui(body=None):
    """Roku UI's device list, after making a change if one is given. None if it is not running or refuses."""
    if not UI:
        return None
    try:
        req = urllib.request.Request(UI + '/api/devices', None if body is None else json.dumps(body).encode(),
                                     {'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=3) as f:
            d = json.load(f)['devices']
        return [x for x in d if x.get('ip') and x.get('id') and isinstance(x.get('name'), str)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def sync():
    """Bring this list and Roku UI's into line."""
    with _lock:
        theirs = _ui()
        if theirs is None:
            return
        mine, out, left = load(), [], list(theirs)
        before = json.dumps(mine)                        # the entries are changed in place below

        def take(test):
            d = next((x for x in left if test(x)), None)
            if d:
                left.remove(d)
            return d

        for r in mine:
            d = take(lambda x: x['ip'] == r['ip']) or take(lambda x: x['id'] == r.get('ui') and x['name'] == r.get('name'))
            if not d:
                if r.get('ui'):                                   # it was there and has gone: removed in Roku UI
                    continue
                res = _ui({'action': 'add', 'name': r.get('name') or 'SoundBridge', 'ip': r['ip'],
                           'model': r.get('model') or 'auto'})
                d = next((x for x in res or [] if x['ip'] == r['ip']), None)
                if d:
                    r.update(ui=d['id'], name=d['name'])
                    r.pop('pending', None)
                out.append(r)
                continue
            r['ui'] = d['id']
            if r.get('name') and (r.get('pending') or d['name'] == UNNAMED):
                res = _ui({'action': 'rename', 'id': d['id'], 'name': r['name']})
                new = next((x for x in res or [] if x['id'] == d['id']), None)
                if new:
                    r['name'] = new['name']
                    r.pop('pending', None)
            else:
                r['name'] = d['name']
                r.pop('pending', None)
            if not r.get('mac'):
                r['ip'] = d['ip']
            out.append(r)
        for d in left:                                            # added in Roku UI
            model = d.get('model')
            out.append({'name': d['name'], 'ip': d['ip'], 'mac': '', 'model': '' if model == 'auto' else model,
                        'ui': d['id']})
        if out and (json.dumps(out) != before or not os.path.exists(_path())):
            save(out)


def _home_address(ip):
    try:
        a = ipaddress.IPv4Address(str(ip or '').strip())
    except ValueError:
        raise RadioError('Enter the address as four numbers, like 192.168.1.50.')
    if not a.is_private or a.is_loopback:
        raise RadioError('That is not an address on a home network.')
    return str(a)


def _value(ip, command):
    try:
        return rcpclient.value(ip, command)
    except (RadioError, OSError):
        return ''


def identify(ip, model=''):
    """What the radio at this address says it is, or None if no SoundBridge answers there. A model already known is
    passed in, so that the unit's shell (which the Roku UI app may be using) is left alone."""
    found = discover.probe(ip, model)
    if not found:
        return None
    mac = _value(ip, 'GetMACAddress').upper()
    if not MAC.match(mac):
        return None
    if not model:
        try:
            if rcpclient.has_tuner(ip):
                found['model'] = 'R1000'
        except (RadioError, OSError):
            pass
    return {'ip': ip, 'mac': mac, 'model': found['model'], 'unit': found['name'],
            'software': _value(ip, 'GetSoftwareVersion')}


def _keep(wanted, **changes):
    with _lock:
        lst = load()
        for r in lst:
            if key(r) == wanted:
                r.update(changes)
        save(lst)


def listing():
    """Every radio with what it says about itself now."""
    sync()
    lst = load()
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        seen = list(ex.map(lambda r: identify(r['ip'], r.get('model', '')), lst))
    out = []
    for r, s in zip(lst, seen):
        online = bool(s) and r.get('mac') in ('', s['mac'])        # another unit may have taken over the address
        model = (s['model'] if online else '') or r.get('model', '')
        mac = s['mac'] if online else r.get('mac', '')
        if model != r.get('model', '') or mac != r.get('mac', ''):
            _keep(key(r), model=model, mac=mac)
        out.append({'id': mac or r['ip'], 'mac': mac, 'ip': r['ip'], 'name': r.get('name') or (s['unit'] if online else 'SoundBridge'),
                    'model': model, 'online': online, 'unit': s['unit'] if online else '',
                    'software': s['software'] if online else ''})
    return out


def _clean(name):
    return ' '.join(str(name or '').split())[:32]


def add(ip, name=''):
    found = identify(_home_address(ip))
    if not found:
        raise RadioError('No SoundBridge answered at that address.')
    with _lock:
        lst = load()
        old = next((r for r in lst if r['mac'] == found['mac']), None)
        if old:                                                   # the same radio at a new address
            old.update(ip=found['ip'], name=_clean(name) or old.get('name', ''))
        else:
            lst.append({'name': _clean(name), 'ip': found['ip'], 'mac': found['mac'], 'model': found['model']})
        save(lst)


def scan():
    """Look for SoundBridges on the network: new ones are added, known ones get their new address. -> how many answered."""
    found = discover.scan()
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        macs = list(ex.map(lambda f: _value(f['ip'], 'GetMACAddress').upper(), found))
    with _lock:
        lst = load()
        known = {r['mac']: r for r in lst}
        for f, mac in zip(found, macs):
            if not MAC.match(mac):
                continue
            if mac in known:
                known[mac]['ip'] = f['ip']
            elif any(r['ip'] == f['ip'] and not r.get('mac') for r in lst):
                next(r for r in lst if r['ip'] == f['ip'] and not r.get('mac'))['mac'] = mac
            else:
                lst.append({'name': '', 'ip': f['ip'], 'mac': mac, 'model': f['model']})
        save(lst)
    return len(found)


def rename(wanted, name):
    name = re.sub(r'[^\w .\'-]+', '', _clean(name)).strip()         # the characters Roku UI accepts
    if not pick(wanted or '-'):
        raise RadioError('No such radio.')
    if not name:
        raise RadioError('Enter a name, such as Office.')
    _keep(wanted, name=name, pending=True)


def remove(wanted):
    with _lock:
        lst = load()
        if len(lst) < 2:
            raise RadioError('The only radio cannot be removed.')
        r = next((r for r in lst if key(r) == wanted), None)
        if r and r.get('ui') and UI:
            theirs = _ui()
            if theirs is None or any(x['id'] == r['ui'] for x in theirs):
                raise RadioError('This device is shared with Roku UI. Remove it there and it goes from here too.')
        save([r for r in lst if key(r) != wanted])
