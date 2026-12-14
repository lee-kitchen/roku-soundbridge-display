"""Home Assistant (read-only). The token lives in app_config/ha-token.txt; it is never sent to the page or written elsewhere."""
import json
import os
import time
import urllib.error
import urllib.request

from icons import ha_icon_name
from util import CONF, DATA, S

HA = {'ok': False, 'error': '', 'states': {}, 'at': 0.0, 'tryAt': 0.0, 'hasToken': False}


def update_ha(force=False):
    h = HA
    if time.time() - h['tryAt'] < (4 if force else 15):
        return
    h['tryAt'] = time.time()
    tok = ''
    try:
        with open(os.path.join(CONF, 'ha-token.txt'), 'r', encoding='utf-8-sig') as f:
            tok = (f.readline() or '').strip()
    except OSError:
        pass
    h['hasToken'] = bool(tok)
    if not tok:
        h['ok'] = False
        h['error'] = 'No Home Assistant token: add one in Settings (a long-lived access token).'
        return
    try:
        req = urllib.request.Request(S.cfg['ha']['url'].rstrip('/') + '/api/states', headers={'Authorization': f'Bearer {tok}'})
        with urllib.request.urlopen(req, timeout=6) as r:
            data = json.loads(r.read().decode('utf-8', errors='replace'))
        st = {}
        for e in data:
            eid = str(e['entity_id'])
            at = e.get('attributes') or {}
            st[eid] = {'id': eid, 'name': str(at.get('friendly_name') or eid), 'state': str(e.get('state')),
                       'unit': str(at.get('unit_of_measurement') or ''), 'domain': eid.split('.')[0],
                       'icon': str(at.get('icon') or ''), 'dc': str(at.get('device_class') or '')}
        h['states'] = st
        h['ok'] = True
        h['error'] = ''
        h['at'] = time.time()
    except urllib.error.HTTPError as e:
        h['ok'] = False
        h['error'] = ('Home Assistant rejected the token (401). Create a new long-lived token and save it in Settings.'
                      if e.code == 401 else f'Home Assistant: {e}')
    except Exception as e:
        h['ok'] = False
        h['error'] = f'Home Assistant: {getattr(e, "reason", e)}'


def entity_list():
    items = sorted(HA['states'].values(), key=lambda e: (e['domain'], e['name']))
    return [{'id': e['id'], 'name': e['name'], 'state': e['state'], 'unit': e['unit'], 'domain': e['domain'], 'icon': ha_icon_name(e)} for e in items]


def format_value(e):
    """Numeric states are tidied (1 decimal, none when >= 100); text states are left alone."""
    v = str(e['state'])
    try:
        n = float(v)
        if abs(n) >= 100:
            return str(int(round(n)))
        s = f'{n:.1f}'
        return s[:-2] if s.endswith('.0') else s
    except ValueError:
        return v
