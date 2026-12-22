"""What the SoundBridge itself talks to, without the Roku UI app. No password (the unit cannot send one), so it only
answers addresses on the local network.

  relay port   http://<server>:8096/radio?u=<stream>  (or ?s=<short id>): https, HLS and playlists as plain http
  radio port   the replacement Roku Radio service (roku_radio.py): menus, favourites, My Favorites
  DNS          optional (DNS_IP set): answers the radioroku.com names with DNS_IP, passes everything else on"""
import ipaddress
import os
import threading
import urllib.parse
from http.server import ThreadingHTTPServer

from paths import DATA

import fwdns
import proxy
import roku_radio
import shortlinks

NAMES = {'www.radioroku.com', 'radioroku.com', 'services1.radioroku.com'}


class Handler(roku_radio.H):
    def _local(self):
        ip = ipaddress.ip_address(self.client_address[0])
        if ip.is_private or ip.is_loopback:
            return True
        self.send_error(403)
        return False

    def do_GET(self):
        if not self._local():
            return
        u = urllib.parse.urlparse(self.path)
        if u.path == '/radio':
            self._relay(urllib.parse.parse_qs(u.query))
        else:
            self._go()

    def do_POST(self):
        if self._local():
            self._go()

    def _relay(self, q):
        url = (q.get('u') or [''])[0] or shortlinks.resolve((q.get('s') or [''])[0])
        icy = self.headers.get('Icy-MetaData') == '1'        # the unit shows the track titles sent this way
        self.close_connection = True
        sent = []

        def head(ctype):
            hdr = 'HTTP/1.0 200 OK\r\nContent-Type: ' + ctype + '\r\nCache-Control: no-cache\r\nConnection: close\r\n'
            if icy:
                hdr += 'icy-metaint: ' + str(proxy.Relay.METAINT) + '\r\n'
            self.wfile.write((hdr + '\r\n').encode())
            sent.append(1)

        try:
            relay = proxy.Relay(head, self.wfile.write, True, None, icy)
            try:
                relay.run(url or '')
            finally:
                relay.close()
        except proxy.ProxyError as e:
            if not sent:
                self.send_error(502, explain=str(e))
        except OSError:
            pass                                             # the unit stopped listening


def stations():
    """The stations the unit's menus offer: data/presetbanks.json if there is one, otherwise only favourites."""
    path = os.path.join(DATA, 'presetbanks.json')
    roku_radio.STATIONS[:] = []
    roku_radio.TOP.clear()
    if os.path.exists(path):
        roku_radio.load_presets(path)


def start():
    roku_radio.DATA_DIR = DATA
    stations()
    for port in (int(os.environ.get('RELAY_PORT', 8096)), int(os.environ.get('RADIO_PORT', 8080))):
        server = ThreadingHTTPServer(('0.0.0.0', port), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
    ip = os.environ.get('DNS_IP')
    if ip:
        fwdns.EXTRA = set(NAMES)
        error = fwdns.start(ip, os.environ.get('DNS_UPSTREAM', '192.168.1.1'), lambda who, what: print(who, what))
        if error:
            print(error)
