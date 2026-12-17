"""The Settings page's back end: write-only secrets (kept in the same text files as before, never sent back to the page) and connection tests."""
import os
import re
import time

import ha
import mqtt
from net import http_json
from util import CONF, DATA, S

SECRET_FILES = {'ha': 'ha-token.txt', 'mqtt': 'mqtt-password.txt', 'rail': 'rail-token.txt'}
HUXLEY = 'https://huxley2.azurewebsites.net'


def _path(name):
    if name not in SECRET_FILES:
        raise ValueError('unknown secret')
    return os.path.join(CONF, SECRET_FILES[name])


def read_secret(name):
    try:
        with open(_path(name), 'r', encoding='utf-8-sig') as f:
            return (f.readline() or '').strip()
    except OSError:
        return ''


def secret_flags():
    return {k: bool(read_secret(k)) for k in SECRET_FILES}


def set_secret(name, value):
    """Store (or, with an empty value, remove) a secret. It is only ever written, never returned."""
    p = _path(name)
    v = str(value or '').strip()
    if not v:
        if os.path.isfile(p):
            os.remove(p)
    else:
        if len(v) > 2000 or re.search(r'[\x00-\x1f]', v):
            raise ValueError('That does not look like a token or password (one line, up to 2000 characters)')
        with open(p, 'w', encoding='utf-8', newline='') as f:
            f.write(v)
    if name == 'ha':
        ha.HA['tryAt'] = 0.0
        ha.HA['ok'] = False
    elif name == 'mqtt':
        mqtt.reset()
    elif name == 'rail':
        try:
            import screens
            screens.TR['tryAt'] = 0.0
            screens.TR['ok'] = False
        except Exception:
            pass


def run_test(what):
    """-> (ok, message)"""
    if what == 'detect':
        import display
        d = display.detect()
        if d['model']:
            return True, f"Detected {d['model']}"
        return False, d['error'] or 'Not detected'
    if what == 'roku':
        if S.shell is not None:
            return True, f"Connected to the Roku at {S.cfg['ip']}"
        return False, 'Not connected: ' + (S.last_error or 'trying…')
    if what == 'wx':
        import weather
        place = str(S.cfg['weather']['place']).strip()
        if not place:
            return False, 'Enter a place first'
        weather.WX['tryAt'] = 0.0                      # a check now, even if no screen on the display is using the weather
        weather.update_weather(True)
        w = weather.WX
        if w['ok'] and w['data']:
            return True, 'Weather loaded for ' + w['data']['name']
        return False, w['error'] or 'Weather did not load'
    if what == 'ha':
        ha.HA['tryAt'] = 0.0
        ha.update_ha(True)
        if ha.HA['ok']:
            return True, f"Connected: {len(ha.HA['states'])} entities"
        return False, ha.HA['error'] or 'Not connected'
    if what == 'mqtt':
        if not S.cfg['mqtt']['host']:
            return False, 'Enter the broker address first'
        mqtt.touch()
        mqtt.update_mqtt(True)
        t0 = time.time()
        while time.time() - t0 < 5 and not mqtt.M['ok'] and mqtt.M['error'] in ('', 'connecting'):
            time.sleep(0.1)
        if mqtt.M['ok']:
            time.sleep(0.5)
            return True, f"Connected to {S.cfg['mqtt']['host']} ({len(mqtt.TOPICS)} topics seen so far)"
        return False, 'MQTT: ' + (mqtt.M['error'] if mqtt.M['error'] not in ('', 'connecting') else 'no reply from the broker')
    if what == 'rail':
        tok = read_secret('rail')
        if not tok:
            return False, 'No token saved'
        try:
            http_json(f'{HUXLEY}/departures/SOU/1?expand=true&accessToken={tok}', 12)
            return True, 'National Rail accepted the token'
        except Exception as e:
            m = re.search(r'error: (\d\d\d)', str(e))
            if m and m.group(1) in ('401', '403'):
                return False, f'National Rail rejected the token ({m.group(1)})'
            return False, str(e)
    raise ValueError('unknown test')
