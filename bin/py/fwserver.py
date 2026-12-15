"""The SoundBridge software-update check, served from this PC, so a Roku on the local network can fetch and install a firmware file from here
instead of from Roku's own (long-dead) update server.

The Roku asks soundbridgeupgrade.rokulabs.com (plain HTTP, port 80) whether a newer version exists. The answer is in HTTP response headers:
Url, Versionnumber, Md5sum and Bytesize. The Roku then downloads the file, checks the MD5 against what it was told, and only then erases and
rewrites its flash. This serves the real MD5 of whatever firmware file is in the 'firmware' folder (UPDATE.ROK), so a unit that accepts it will
actually flash it. The app itself checks the connected unit's own 'romcheck' flash size against the file before it will switch this on (see
roku_ui.py), and refuses to start if the file does not fit. If there is no real firmware file in the 'firmware' folder, this reports that there
is no update at all: it never invents a stand-in file, because once the checksum is real there is nothing safe to offer in place of one."""
import hashlib
import os
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import fwdns
from util import DATA

DIR = os.path.join(DATA, 'firmware')
FW = {'upstream': os.environ.get('ROKU_DNS_UPSTREAM', '192.168.1.1'), 'dns': False, 'on': False, 'error': '', 'port': 80, 'since': 0.0, 'log': [], 'version': '3.0.99', 'source': ''}
_srv = {'httpd': None, 'timer': None}
AUTO_OFF = 30 * 60                          # the update server switches itself off after half an hour


def _log(ip, what):
    FW['log'].append({'at': time.strftime('%H:%M:%S'), 'ip': ip, 'what': what})
    del FW['log'][:-60]


def _file():
    """(path, size) of the real firmware file, or (None, 0) if there is none to offer."""
    p = os.path.join(DIR, 'UPDATE.ROK')
    if os.path.isfile(p):
        return p, os.path.getsize(p)
    return None, 0


def _md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for blk in iter(lambda: f.read(65536), b''):
            h.update(blk)
    return h.hexdigest()


class _H(BaseHTTPRequestHandler):
    server_version = 'SBUpdate/1'

    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        ip = self.client_address[0]
        if u.path == '/cgi-bin/check-for-upgrades':
            p, size = _file()
            if not p:
                FW['source'] = 'none (no firmware file in the firmware folder)'
                _log(ip, f'asked whether there is an update ({u.query[:80]}): told it there is none, because no firmware file is in the firmware folder')
                self.send_response(404)
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            host = self.connection.getsockname()[0]
            FW['source'] = 'UPDATE.ROK from the firmware folder'
            _log(ip, f'asked whether there is an update ({u.query[:80]}): offered version {FW["version"]}, {size} bytes, from {FW["source"]}, with its real checksum')
            self.send_response(200)
            for k, v in (('Url', f'http://{host}/soundbridge/UPDATE.ROK'), ('Versionnumber', FW['version']), ('Md5sum', _md5(p)), ('Bytesize', str(size)),
                         ('Cache-Control', 'no-store'), ('Content-Type', 'text/xml'), ('Content-Length', '0')):
                self.send_header(k, v)
            self.end_headers()
        elif u.path.startswith('/soundbridge'):
            p, size = _file()
            if not p:
                self.send_response(404)
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Length', str(size))
            self.end_headers()
            sent = 0
            try:
                with open(p, 'rb') as f:
                    for blk in iter(lambda: f.read(16384), b''):
                        self.wfile.write(blk)
                        sent += len(blk)
                _log(ip, f'DOWNLOADED the whole file ({sent} bytes) with a correct checksum: it should now proceed to flash it')
            except OSError:
                _log(ip, f'started downloading but stopped after {sent} of {size} bytes')
        elif u.path == '/cgi-bin/debug4':
            _log(ip, 'sent its usage report (ignored)')
            self.send_response(200)
            self.send_header('Content-Length', '0')
            self.end_headers()
        else:
            _log(ip, f'asked for {u.path[:60]} (not found)')
            self.send_response(404)
            self.send_header('Content-Length', '0')
            self.end_headers()


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('192.0.2.1', 9))                 # no packet is sent: this only picks the address of the network card in use
        return s.getsockname()[0]
    except OSError:
        return ''
    finally:
        s.close()


def start():
    if _srv['httpd']:
        return
    FW['error'] = ''
    try:
        httpd = ThreadingHTTPServer(('0.0.0.0', FW['port']), _H)
    except OSError as e:
        FW['error'] = f'Could not listen on port {FW["port"]}: {e.strerror or e}. Something else may be using it, or it needs administrator rights.'
        return
    _srv['httpd'] = httpd
    err = fwdns.start(lan_ip(), FW['upstream'], _log)       # the name lookups: only used if the Roku has been pointed at this PC's DNS
    FW['dns'] = not err
    FW['error'] = err
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    FW.update(on=True, since=time.time())
    t = threading.Timer(AUTO_OFF, stop)
    t.daemon = True
    t.start()
    _srv['timer'] = t
    _log('app', 'update server switched on')


def stop():
    h, t = _srv['httpd'], _srv['timer']
    fwdns.stop()
    FW['dns'] = False
    _srv['httpd'] = _srv['timer'] = None
    if t:
        t.cancel()
    if h:
        try:
            h.shutdown()
            h.server_close()
        except OSError:
            pass
        _log('app', 'update server switched off')
    FW['on'] = False


def status():
    p, size = _file()
    return {'on': FW['on'], 'error': FW['error'], 'port': FW['port'], 'ip': lan_ip(), 'log': list(FW['log']), 'file': ('UPDATE.ROK (' + str(size) + ' bytes)') if p else 'none: no update will be offered',
            'left': max(0, int(AUTO_OFF - (time.time() - FW['since']))) if FW['on'] else 0, 'host': 'soundbridgeupgrade.rokulabs.com', 'dns': FW['dns'], 'upstream': FW['upstream']}
