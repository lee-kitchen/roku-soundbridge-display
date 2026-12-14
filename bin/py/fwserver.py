"""A trial of the SoundBridge software-update check, on this PC, to find out whether the Roku can fetch a firmware file from the local network.

The Roku asks soundbridgeupgrade.rokulabs.com (plain HTTP, port 80) whether a newer version exists. The answer is in HTTP response headers:
Url, Versionnumber, Md5sum and Bytesize. The Roku then downloads the file, checks its MD5, and only then erases and rewrites its flash.

THIS IS A DRY RUN. The reply always carries a deliberately wrong MD5, so the Roku downloads the file, finds that the checksum does not match and
stops before it writes anything. If a real firmware file is in the 'firmware' folder (UPDATE.ROK) it is what is offered, still with the wrong MD5;
otherwise a block of zeros is. There is no switch here that gives the real MD5."""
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
FW = {'upstream': os.environ.get('ROKU_DNS_UPSTREAM', '192.168.1.1'), 'dns': False, 'on': False, 'error': '', 'port': 80, 'since': 0.0, 'log': [], 'version': '3.0.99', 'source': '', 'advertise': None, 'cut': None}
_srv = {'httpd': None, 'timer': None}
DUMMY = 256 * 1024                          # the size of the file of zeros offered when there is no firmware file
AUTO_OFF = 30 * 60                          # the trial switches itself off after half an hour


def _log(ip, what):
    FW['log'].append({'at': time.strftime('%H:%M:%S'), 'ip': ip, 'what': what})
    del FW['log'][:-60]


def _file():
    """(path or None, size). None means the block of zeros."""
    p = os.path.join(DIR, 'UPDATE.ROK')
    if os.path.isfile(p):
        return p, os.path.getsize(p)
    return None, DUMMY


def _wrong_md5():
    p, n = _file()
    h = hashlib.md5()
    if p:
        with open(p, 'rb') as f:
            for blk in iter(lambda: f.read(65536), b''):
                h.update(blk)
    else:
        h.update(b'\0' * DUMMY)
    return hashlib.md5((h.hexdigest() + ' dry run, not the real checksum').encode()).hexdigest()


class _H(BaseHTTPRequestHandler):
    server_version = 'SBUpdateTrial/1'

    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        ip = self.client_address[0]
        if u.path == '/cgi-bin/check-for-upgrades':
            p, size = _file()
            host = self.connection.getsockname()[0]
            if FW['advertise']:
                size = int(FW['advertise'])                 # test mode: claim a different size (see 'cut')
            FW['source'] = 'UPDATE.ROK from the firmware folder' if p else 'a block of zeros (no firmware file in the firmware folder)'
            _log(ip, f'asked whether there is an update ({u.query[:80]}): offered version {FW["version"]}, {size} bytes, from {FW["source"]}, with a wrong checksum on purpose')
            self.send_response(200)
            for k, v in (('Url', f'http://{host}/soundbridge/UPDATE.ROK'), ('Versionnumber', FW['version']), ('Md5sum', _wrong_md5()), ('Bytesize', str(size)),
                         ('Cache-Control', 'no-store'), ('Content-Type', 'text/xml'), ('Content-Length', '0')):
                self.send_header(k, v)
            self.end_headers()
        elif u.path.startswith('/soundbridge'):
            p, size = _file()
            if FW['advertise']:
                size = int(FW['advertise'])
            cut = FW['cut']                                 # test mode: stop after this many bytes so the download never completes
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Length', str(size))
            self.end_headers()
            sent = 0
            try:
                if cut is not None:
                    n = max(0, min(int(cut), size))
                    if p:
                        with open(p, 'rb') as f:
                            self.wfile.write(f.read(n))
                    else:
                        self.wfile.write(b'\0' * n)
                    self.wfile.flush()
                    self.close_connection = True
                    _log(ip, f'DOWNLOAD STARTED: sent {n} of the {size} bytes it was told to expect, then hung up on purpose. The unit cannot install an incomplete file')
                    return
                if p:
                    with open(p, 'rb') as f:
                        for blk in iter(lambda: f.read(16384), b''):
                            self.wfile.write(blk)
                            sent += len(blk)
                else:
                    while sent < size:
                        n = min(16384, size - sent)
                        self.wfile.write(b'\0' * n)
                        sent += n
                _log(ip, f'DOWNLOADED the whole file ({sent} bytes): the Roku can read a file from this PC. It should now reject it, because the checksum is wrong')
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
    _log('app', 'update trial switched on')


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
        _log('app', 'update trial switched off')
    FW['on'] = False


def status():
    p, size = _file()
    return {'on': FW['on'], 'error': FW['error'], 'port': FW['port'], 'ip': lan_ip(), 'log': list(FW['log']), 'file': 'UPDATE.ROK (' + str(size) + ' bytes)' if p else 'none: a block of zeros is used',
            'left': max(0, int(AUTO_OFF - (time.time() - FW['since']))) if FW['on'] else 0, 'host': 'soundbridgeupgrade.rokulabs.com', 'dns': FW['dns'], 'upstream': FW['upstream'], 'advertise': FW['advertise'], 'cut': FW['cut']}
