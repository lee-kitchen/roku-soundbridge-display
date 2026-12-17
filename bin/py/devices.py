"""Several SoundBridges: each device has its own name, address, model, screens, playlists and display settings. Only one is active at a time.

The active device's settings are the ordinary settings the rest of the app already uses (S.cfg), so nothing else has to know about devices. The other
devices wait in app_config/devices.json; switching saves the active device's settings there and loads the chosen device's settings into S.cfg.
Shared by every device: the screen library, sprites, fonts, the Home Assistant / MQTT connections and the saved stations."""
import json
import os
import re
import threading
import time

from util import S

# the settings that belong to one device (the display it has decides most of them)
PER = ('model', 'ip', 'screen', 'idleScreen', 'standbyScreen', 'mode', 'layout', 'font', 'align', 'scroll', 'lines', 'face', 'px', 'bold', 'scrollSpeed',
       'lineOpts', 'clock', 'sprites', 'np', 'weather', 'headlines', 'trains', 'flights', 'countdown', 'playlist', 'idlePlaylist', 'standbyPlaylist')
LOCK = threading.Lock()


def _path():
    return os.path.join(os.path.dirname(S.config_path), 'devices.json')


def _new_id(have):
    n = 1
    while f'd{n}' in have:
        n += 1
    return f'd{n}'


def _snap():
    """The active device's per-device settings, as they are now."""
    return json.loads(json.dumps({k: S.cfg[k] for k in PER if k in S.cfg}))


def _load():
    try:
        with open(_path(), 'r', encoding='utf-8-sig') as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get('devices'), list) and d['devices']:
            if d.get('active') not in [x.get('id') for x in d['devices']]:
                d['active'] = d['devices'][0]['id']
            return d
    except (OSError, ValueError):
        pass
    return {'active': 'd1', 'devices': [{'id': 'd1', 'name': 'My SoundBridge', 'settings': {}}]}


def _save(d):
    tmp = _path() + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, indent=2)
    os.replace(tmp, _path())


def _clean_name(n, fallback='SoundBridge'):
    n = re.sub(r'[^\w .\'-]+', '', str(n or ''), flags=re.U).strip()[:32]
    return n or fallback


def listing():
    """-> {'active': id, 'devices': [{'id','name','ip','model','active'}]} (the active one is read from the live settings)."""
    with LOCK:
        d = _load()
        out = []
        for x in d['devices']:
            st = _snap() if x['id'] == d['active'] else x.get('settings', {})
            out.append({'id': x['id'], 'name': x['name'], 'ip': str(st.get('ip', '')), 'model': str(st.get('model', 'auto')), 'active': x['id'] == d['active']})
        return {'active': d['active'], 'devices': out}


def add(name, ip, model='auto'):
    """A new device that starts as a copy of the active one's screens and settings, with its own address (and model)."""
    import display
    if not re.match(r'^\d{1,3}(\.\d{1,3}){3}$', str(ip or '')):
        raise ValueError('Enter the new SoundBridge\'s address as four numbers, like 192.168.1.50')
    if model != 'auto' and model not in display.PROFILES:
        model = 'auto'
    with LOCK:
        d = _load()
        if any((_snap() if x['id'] == d['active'] else x.get('settings', {})).get('ip') == ip for x in d['devices']):
            raise ValueError('A device with that address is already in the list')
        st = _snap()
        st['ip'] = ip
        st['model'] = model
        d['devices'].append({'id': _new_id({x['id'] for x in d['devices']}), 'name': _clean_name(name, 'SoundBridge ' + str(len(d['devices']) + 1)), 'settings': st})
        _save(d)
    return listing()


def rename(dev_id, name):
    with LOCK:
        d = _load()
        for x in d['devices']:
            if x['id'] == dev_id:
                x['name'] = _clean_name(name, x['name'])
                _save(d)
                break
        else:
            raise ValueError('No such device')
    return listing()


def remove(dev_id):
    with LOCK:
        d = _load()
        if dev_id == d['active']:
            raise ValueError('Switch to another device first: the one in use cannot be removed')
        if len(d['devices']) < 2:
            raise ValueError('There must be at least one device')
        d['devices'] = [x for x in d['devices'] if x['id'] != dev_id]
        _save(d)
    return listing()


def switch(dev_id):
    """Make another device the active one: keep the current one's settings, load the chosen one's into S.cfg. Returns True if anything changed."""
    import config
    with LOCK:
        d = _load()
        if dev_id == d['active']:
            return False
        tgt = next((x for x in d['devices'] if x['id'] == dev_id), None)
        if not tgt:
            raise ValueError('No such device')
        for x in d['devices']:
            if x['id'] == d['active']:
                x['settings'] = _snap()
        merged = dict(S.cfg)
        merged.update(tgt.get('settings') or {})
        new = config.normalise(merged, str(merged.get('ip') or ''))
        new['setupDone'] = S.cfg.get('setupDone', True)
        d['active'] = dev_id
        S.cfg = new
        config.save_config()
        _save(d)
    return True


def sync_active():
    """Keep the saved copy of the active device's settings up to date (called when the settings are saved)."""
    with LOCK:
        d = _load()
        for x in d['devices']:
            if x['id'] == d['active']:
                x['settings'] = _snap()
        _save(d)
