"""The Roku Radio replacement, run from inside this app (for home use).

The retired Roku Radio service (www.radioroku.com) is replaced by roku_radio.py. This module starts it on port 80 on this PC, using the
stations from your radio presets (presetbanks.json), and keeps each unit's favourites and saved preset list in app_config/radio, one set per
MAC address. For the Roku to ask this PC, the name www.radioroku.com has to point here: either in your router's DNS or host settings, or by
the small DNS server in fwdns.py (which answers only the Roku Radio names and passes everything else to your router).

For a public or always-on service, run roku_radio.py on its own instead (see its header). It is the same code."""
import os
import socket
import threading
import time
from http.server import ThreadingHTTPServer

import fwdns
import fwserver
import roku_radio
from util import CONF

NAMES = {'www.radioroku.com', 'radioroku.com', 'services1.radioroku.com'}
R = {'on': False, 'error': '', 'port': 80, 'dns': False, 'log': [], 'since': 0.0, 'stations': 0, 'upstream': fwserver.FW['upstream']}
_srv = {'httpd': None}


def _log(who, what):
    R['log'].append({'at': time.strftime('%H:%M:%S'), 'ip': who, 'what': what})
    del R['log'][:-80]


def start(with_dns=True):
    if _srv['httpd']:
        return
    R['error'] = ''
    if fwserver.FW.get('on'):
        R['error'] = 'The software update server is on and is using port 80. Switch it off first.'
        return
    roku_radio.DATA_DIR = os.path.join(CONF, 'radio')
    roku_radio.LOG = _log
    try:
        R['stations'] = roku_radio.load_presets(os.path.join(CONF, 'presetbanks.json'))
    except (OSError, ValueError) as e:
        R['stations'] = 0
        R['error'] = f'Could not read your radio presets: {e}'
        return
    if not R['stations']:
        R['error'] = 'You have no radio presets yet, so there are no stations to offer. Add some in Radio presets first.'
        return
    try:
        httpd = ThreadingHTTPServer(('0.0.0.0', R['port']), roku_radio.H)
    except OSError as e:
        R['error'] = f'Could not listen on port {R["port"]}: {e.strerror or e}. Something else may be using it, or it needs administrator rights.'
        return
    _srv['httpd'] = httpd
    if with_dns:
        fwdns.EXTRA = set(NAMES)
        err = fwdns.start(fwserver.lan_ip(), R['upstream'], _log)
        R['dns'] = not err
        R['error'] = err
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    R.update(on=True, since=time.time())
    _log('app', f'radio service switched on with {R["stations"]} stations')


def stop():
    h = _srv['httpd']
    _srv['httpd'] = None
    if R['dns']:
        fwdns.EXTRA = set()
        fwdns.stop()
        R['dns'] = False
    if h:
        try:
            h.shutdown()
            h.server_close()
        except OSError:
            pass
        _log('app', 'radio service switched off')
    R['on'] = False


def units():
    """How many units (MAC addresses) have stored favourites or presets."""
    try:
        return len({f.split('.')[0] for f in os.listdir(roku_radio.DATA_DIR) if f.endswith(('.favorites.json', '.presets.xml'))})
    except OSError:
        return 0


def status():
    return {'on': R['on'], 'error': R['error'], 'port': R['port'], 'ip': fwserver.lan_ip(), 'log': list(R['log']), 'dns': R['dns'],
            'stations': R['stations'], 'units': units(), 'names': sorted(NAMES), 'upstream': R['upstream']}
