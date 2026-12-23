"""Roku display web UI.

Starts a small web server (default http://localhost:8090/), serves ui.html, and keeps ONE telnet "sketch" session open to the Roku so
whatever you configure in the page is shown on the display (and mirrored in the page's preview). Settings are saved to roku-config.json.

  python roku_ui.py                 start on port 8090, reachable on your local network (needed for the Roku to
                                    stream audio back from the app, and for phones / other computers; private addresses only)
  python roku_ui.py --no-lan        restrict to this computer only (the Roku then cannot stream the demo/speech/radio audio)
  python roku_ui.py --port 9000 --no-browser --ip 192.168.1.50

Needs Python 3.9+ and Pillow (pip install Pillow). Stop with Ctrl+C: the display is released back to the normal Roku screen.
"""
import argparse
import atexit
import ipaddress
import base64
import fwserver
import radioserver
import json
import os
import re
import socket
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import backup                                    # noqa: E402
import config                                    # noqa: E402
import discover                                 # noqa: E402
import diag                                     # noqa: E402
import display                                  # noqa: E402
import proxy                                    # noqa: E402
import speech                                   # noqa: E402
import demo                                     # noqa: E402
import devices                                  # noqa: E402
import radiosearch                              # noqa: E402
import shortlinks                               # noqa: E402
import sources                                  # noqa: E402
import mediaserver                              # noqa: E402
import nowplaying                               # noqa: E402
import fonts                                     # noqa: E402
import mirror                                    # noqa: E402
import ha                                        # noqa: E402
import icons                                     # noqa: E402
import images                                    # noqa: E402
import link                                      # noqa: E402
import lyrion                                    # noqa: E402
import mqtt                                      # noqa: E402
import musicsearch                               # noqa: E402
import presetbanks                               # noqa: E402
import rcp                                       # noqa: E402
import screens                                   # noqa: E402
import sprites                                   # noqa: E402
import splib                                     # noqa: E402
import upnp                                      # noqa: E402
import screenlib                                 # noqa: E402
import settings                                  # noqa: E402
import weather                                   # noqa: E402
from util import APP, CONF, DATA, S, cfg_override, app_version           # noqa: E402

_pass_count = [0]
_wake = threading.Event()
_reset_link = [False]
_ui_stamp = {'v': 0, 'at': 0.0}


def ui_stamp():
    """Changes whenever ui.html is edited, so an open page can reload itself."""
    if time.time() - _ui_stamp['at'] > 2:
        _ui_stamp['at'] = time.time()
        try:
            _ui_stamp['v'] = int(os.stat(S.html_path).st_mtime_ns)
        except OSError:
            pass
    return _ui_stamp['v']


def _widget_types():
    """The widget list, with the Sprite widget's choices taken from the sprite library."""
    out = []
    for t in config.WIDGET_TYPES:
        if t['type'] == 'sprite':
            nm = splib.names()
            t = dict(t, fmts=['random', 'xmas'] + nm, cats={n: splib.category_of(n) for n in nm})        # cats: each character's folder (Cars, Radio...), for the editor's tray
        out.append(t)
    return out


def state_json():
    d = {
        'config': S.cfg, 'devices': devices.listing(), 'scene': list(S.scene), 'connected': S.shell is not None, 'error': S.last_error, 'np': S.np,
        'widgetTypes': _widget_types(), 'playlist': S.pl_now, 'ui': ui_stamp(), 'source': sources.selected(), 'npFresh': time.time() - (S.np_at or 0) < 30,
        'ha': {'ok': ha.HA['ok'], 'error': ha.HA['error'], 'hasToken': os.path.exists(os.path.join(CONF, 'ha-token.txt')), 'count': len(ha.HA['states'])},
        'wx': {'ok': weather.WX['ok'], 'error': weather.WX['error'], 'name': weather.WX['data']['name'] if weather.WX['data'] else ''},
        'hl': {'ok': screens.HL['ok'], 'error': screens.HL['error'], 'count': len(screens.HL['items'])},
        'fl': {'ok': screens.flights.FL['ok'], 'error': screens.flights.FL['error'], 'count': len(screens.flights.FL['data']['planes']) if screens.flights.FL['data'] else 0},
        'tr': {'ok': screens.TR['ok'], 'error': screens.TR['error'],
               'station': screens.TR['data']['station'] if screens.TR['data'] else '', 'count': len(screens.TR['data']['services']) if screens.TR['data'] else 0},
        'setup': {'needed': not S.cfg.get('setupDone', True)}, 'released': screens.is_released(), 'blank': bool(S.blank), 'standby': bool(S.standby), 'proxy': PROXY_BASE, 'presetsOff': {'n': PRESET_CHECK['off'], 'names': PRESET_CHECK['names']}, 'ffmpeg': bool(proxy.find_ffmpeg()),
        'display': dict(display.profile(), detected=display.DET['model'], error=display.DET['error'], models={k: v['label'] for k, v in display.PROFILES.items()}),
        'mq': {'ok': mqtt.M['ok'], 'error': mqtt.M['error'], 'topic': mqtt.M['topic'], 'payload': mqtt.M['payload'][:80], 'count': mqtt.M['count'], 'fields': mqtt.json_fields(),
               'hasPassword': bool(mqtt.password())},
    }
    return json.dumps(d, separators=(',', ':'))


PROXY_BASE = ''
PRESET_CHECK = {'off': 0, 'names': [], 'at': 0}        # radio presets whose stream address goes through a different machine's relay than this one


def _check_presets():
    """Radio presets saved with another machine's relay address (this app on the NAS or on a PC) stop playing when that machine is off: count them."""
    ch = rcp.RcpChannel()
    ch.set_ip(str(S.cfg['ip']))
    job = ch.get(ch.enqueue([f'GetPresetInfo {i}' for i in range(18)]))
    t0 = time.time()
    while not job.done and time.time() - t0 < 30:
        time.sleep(0.2)
    ch._close()
    if job.error or not job.done or not PROXY_BASE:
        return
    mine = re.match(r'^(http://[^/]+)/radio\?u=', PROXY_BASE)
    names = []
    for r in job.results:
        nm = next((l.split(': name: ', 1)[1].strip() for l in r if ': name: ' in l), '')
        url = next((l.split(': URL: ', 1)[1].strip() for l in r if ': URL: ' in l), '')
        m = re.match(r'^(http://[^/]+)/radio\?u=', url)
        if m and mine and m.group(1) != mine.group(1):
            names.append(nm or url[:40])
    PRESET_CHECK.update(off=len(names), names=names[:20], at=time.time())


def _preset_check_loop():
    time.sleep(20)
    while True:
        try:
            _check_presets()
        except Exception:
            pass
        time.sleep(300)


def is_private(addr):
    try:
        ip = ipaddress.ip_address(addr.split('%')[0])
    except ValueError:
        return False
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_loopback or ip.is_private


def remote_app():
    """Where Roku Remote answers ({'url': ''} if it does not). ROKU_REMOTE_URL says where to look."""
    url = (os.environ.get('ROKU_REMOTE_URL') or 'http://127.0.0.1:8094').rstrip('/')
    try:
        with urllib.request.urlopen(url + '/api/ping', timeout=1) as r:
            d = json.loads(r.read(1000))
        if d.get('app') == 'roku-remote':
            return {'url': url, 'lan': bool(d.get('lan'))}
    except (OSError, ValueError):
        pass
    return {'url': ''}


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'RokuUI'

    def log_message(self, fmt, *args):
        pass

    def _send(self, body, ctype='application/json', code=200, extra=None):
        b = body if isinstance(body, bytes) else body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype if 'charset' in ctype or not ctype.startswith('text') else ctype + '; charset=utf-8')
        self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', 'no-store')
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def _body(self):
        n = int(self.headers.get('Content-Length') or 0)
        return self.rfile.read(n) if n else b''

    def _guard(self):
        if not is_private(self.client_address[0]):                # LAN/private addresses only
            self.send_response(403)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return False
        return True

    def _sound(self, q):
        """A video on a media server the app has found (a TV recording on a Humax, say) -> its sound, as MP3, for the Roku."""
        url = (q.get('u') or [''])[0]
        self.close_connection = True
        host = (urllib.parse.urlparse(url).hostname or '').lower()
        if not host or not any(host == (d.get('host') or '').lower() for d in sources.servers()):
            self._send('Only videos on a media server the app has found can be played as sound.', 'text/plain', 403)
            return
        sent = []

        def head(ctype):
            self.wfile.write(('HTTP/1.0 200 OK\r\nContent-Type: ' + ctype + '\r\nCache-Control: no-cache\r\nConnection: close\r\n\r\n').encode())
            sent.append(1)
        try:
            proxy.sound_only(url, head, self.wfile.write)
        except proxy.ProxyError as e:
            if not sent:
                self._send('Could not play its sound: ' + str(e), 'text/plain', 502)
        except OSError:
            pass                                                # the Roku stopped listening (ffmpeg is stopped too)

    def _radio(self, q):
        """Relay an https / HLS / playlist address to the old Roku as a plain http audio stream."""
        url = (q.get('u') or [''])[0] or shortlinks.resolve((q.get('s') or [''])[0])           # the address itself, or a short link to it
        self.close_connection = True
        sent = []

        icy = (self.headers.get('Icy-MetaData') or '') == '1'
        S.radio_headers = dict(self.headers.items())                 # what the Roku asks for (handy when debugging)

        def head(ctype):
            hdr = 'HTTP/1.0 200 OK\r\nContent-Type: ' + ctype + '\r\nCache-Control: no-cache\r\nConnection: close\r\n'
            if icy:
                hdr += 'icy-metaint: ' + str(proxy.Relay.METAINT) + '\r\n'
            self.wfile.write((hdr + '\r\n').encode())
            sent.append(1)
        try:
            rl = proxy.Relay(head, self.wfile.write, (q.get('raw') or [''])[0] != '1', lambda s: setattr(S, 'stream_title', s), icy)
            try:
                rl.run(url)
            finally:
                rl.close()
        except proxy.ProxyError as e:
            if not sent:
                self._send('Could not relay this stream: ' + str(e), 'text/plain', 502)
        except OSError:
            pass                                                # the Roku stopped listening

    def do_GET(self):
        if not self._guard():
            return
        u = urllib.parse.urlparse(self.path)
        p = u.path
        try:
            if p in ('/', '/index.html'):
                with open(S.html_path, 'rb') as f:
                    self._send(f.read(), 'text/html')
            elif p == '/api/state':
                self._send(state_json())
            elif p == '/api/remoteapp':                     # is the separate Roku Remote app running? the Remote button opens it if so
                self._send(json.dumps(remote_app()))
            elif p == '/api/version':                       # the app's version and release date
                self._send(json.dumps(app_version()))
            elif p == '/api/radio/search':                  # internet radio stations from the free radio-browser.info directory
                q = urllib.parse.parse_qs(u.query)
                try:
                    self._send(json.dumps({'stations': radiosearch.search((q.get('name') or [''])[0], (q.get('country') or ['GB'])[0], (q.get('tag') or [''])[0])}))
                except ValueError as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/sprites/names':                  # every sprite's name and category (light: for picking an icon)
                self._send(json.dumps({'sprites': [{'n': n, 'c': c} for n, (c, _p) in sorted(splib.registry().items(), key=lambda kv: kv[0].lower())]}))
            elif p == '/api/sprites':
                self._send(json.dumps({'sprites': splib.list_all(), 'files': {n: splib.frame_names(n) for n in splib.names()}}))
            elif p == '/api/screens':                         # the Screen library (one file each in the screens folder)
                self._send(json.dumps({'screens': screenlib.list_all()}))
            elif p == '/api/widgetpreviews':                  # tiny pictures of the kinds of part, for the editor's tray
                try:
                    want = [i for i in urllib.parse.parse_qs(u.query).get('types', [''])[0].split(',') if re.match(r'^[a-z0-9\-]{1,30}(:[\w .\-()]{1,60})?$', i)]
                    self._send(json.dumps(screens.widget_previews(want[:24])))
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 503)
            elif p == '/api/screens/previews':                # a small picture of every screen (drawn with a sample track)
                try:
                    want = [i for i in urllib.parse.parse_qs(u.query).get('ids', [''])[0].split(',') if i]
                    mdl = urllib.parse.parse_qs(u.query).get('model', [''])[0]
                    self._send(json.dumps(screens.preview_scenes([(x['id'], x.get('patch') or {}) for x in screenlib.list_all() if not want or x['id'] in want], mdl if mdl in ('M2000', 'M1000', 'M1001') else None)))
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 503)
            elif p == '/api/presetbanks':                     # the saved banks of radio presets
                self._send(json.dumps({'banks': presetbanks.listing(True)}))
            elif p == '/api/playlists':                       # the app's own playlists, shared with the SoundBridge as a UPnP media server
                self._send(json.dumps({'doc': upnp.get(), 'status': upnp.status()}))
            elif p == '/api/playlists/files':                 # folders and audio files in the music folder (for the page's picker)
                q = urllib.parse.parse_qs(u.query)
                try:
                    self._send(json.dumps(upnp.list_dir((q.get('path') or [''])[0])))
                except ValueError as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/lyrion':                          # the Lyrion Music Server page: its address and whether it answers
                self._send(json.dumps(dict(lyrion.status(), last=list(musicsearch.WHY), queue=lyrion.queue_state())))
            elif p in ('/api/media/home', '/api/media/browse', '/api/media/search'):      # another UPnP media server: its folders, a folder, a search
                q = urllib.parse.parse_qs(u.query)
                g = lambda k: (q.get(k) or [''])[0]
                try:
                    if p.endswith('/home'):
                        r = mediaserver.home(g('src'))
                    elif p.endswith('/browse'):
                        r = mediaserver.browse(g('src'), g('id'), int(g('start') or 0), g('q')[:80])
                    else:
                        r = mediaserver.search(g('src'), g('q'))
                    self._send(json.dumps(r))
                except (ValueError, OSError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/source':                          # the Remote's chosen source for this SoundBridge (cheap: no search)
                self._send(json.dumps(sources.selected()))
            elif p == '/api/sources':                         # the Remote's Source list (app mode): radio, Lyrion, this app's server, other media servers, and the chosen one
                self._send(json.dumps(sources.listing()))
            elif p == '/api/lyrion/queue':                    # is a Lyrion queue being played by the app (the Remote's Next / Previous then skip in it)
                self._send(json.dumps(lyrion.queue_state()))
            elif p == '/api/lyrion/browse':
                q = urllib.parse.parse_qs(u.query)
                try:
                    self._send(json.dumps({'items': lyrion.browse((q.get('kind') or [''])[0], (q.get('id') or [''])[0], (q.get('q') or [''])[0])}))
                except ValueError as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/display':                         # the Roku's own screen, read back (for the page's LCD preview)
                self._send(json.dumps({'b64': mirror.grab()}))
            elif p == '/radio':
                self._radio(urllib.parse.parse_qs(u.query))
            elif p == '/sound':
                self._sound(urllib.parse.parse_qs(u.query))
            elif p.startswith('/demo/') and p.rsplit('.', 1)[-1] in ('mp3', 'pls') and any(p[6:].rsplit('.', 1)[0] == demo.files(k)[0][:-4] for k in demo.KINDS):      # the Demo's soundtracks (played by the Roku like a radio station)
                stem = p[6:].rsplit('.', 1)[0]
                if p.endswith('.pls'):
                    host = (self.headers.get('Host') or '').strip() or socket.gethostname()
                    self._send('[playlist]\r\nNumberOfEntries=1\r\nFile1=http://' + host + '/demo/' + stem + '.mp3\r\nTitle1=Roku UI Demo\r\nLength1=-1\r\nVersion=2\r\n', 'audio/x-scpls')
                else:
                    try:
                        with open(os.path.join(demo.DIR, stem + '.mp3'), 'rb') as f:
                            self._send(f.read(), 'audio/mpeg')
                    except OSError:
                        self._send(b'', 'text/plain', 404)
            elif p == '/api/demo':
                self._send(json.dumps(demo.status()))
            elif p.startswith('/speech/') and p.endswith('.pls'):        # the same clip as a one-entry playlist (what the Roku's "play this address" expects)
                nm = p[8:-4] + '.mp3'
                if speech.read(nm) is None:
                    self._send(b'', 'text/plain', 404)
                else:
                    host = (self.headers.get('Host') or '').strip() or socket.gethostname()
                    self._send('[playlist]\r\nNumberOfEntries=1\r\nFile1=http://' + host + '/speech/' + nm + '\r\nTitle1=Roku UI\r\nLength1=-1\r\nVersion=2\r\n', 'audio/x-scpls')
            elif p.startswith('/speech/'):                    # a spoken diagnostics clip, played by the Roku itself
                b = speech.read(p[8:])
                self._send(b if b is not None else b'', 'audio/mpeg', 200 if b is not None else 404)
            elif p == '/api/backup':                          # everything of yours, as one file to keep
                self._send(json.dumps(backup.make()), 'application/json', 200, {'Content-Disposition': 'attachment; filename="roku-ui-backup-' + time.strftime('%Y%m%d-%H%M') + '.json"'})
            elif p == '/api/music/list':                   # the music folder by artist / album (the remote's Artists and Albums buttons)
                q = urllib.parse.parse_qs(u.query)
                g = lambda k: (q.get(k) or [''])[0]
                try:
                    self._send(json.dumps(musicsearch.lists(g('kind'), g('artist'), g('album'))))
                except ValueError as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/music/search':                 # find songs, albums and artists in the music folder (the remote's search)
                q = urllib.parse.parse_qs(u.query)
                self._send(json.dumps(musicsearch.search((q.get('q') or [''])[0][:80])))
            elif p == '/api/rc/job':
                q = urllib.parse.parse_qs(u.query)
                self._send(json.dumps(rcp.job_json(int((q.get('id') or ['0'])[0]), (q.get('ch') or [''])[0])))
            elif p == '/api/sleep':
                import sleeptimer
                self._send(json.dumps(sleeptimer.status()))
            elif p == '/api/npinfo':                        # the facts about the playing song, and which one the display shows now
                import npview, trackinfo
                it = trackinfo.items(npview.np_view(), True, bool(S.cfg['np'].get('infoOn')))
                i = trackinfo.where([t for _, t in it])[0]
                v = npview.np_view()
                shown = ''
                if it:
                    shown = it[i][1]
                    if it[i][0] == 'Artist' and v.get('album'):             # as the display does: the album follows the artist's name
                        shown += ' - ' + str(v['album'])
                self._send(json.dumps({'items': [{'label': a, 'text': b} for a, b in it], 'index': i, 'shown': shown, 'music': (v.get('tot', 0) > 0 or bool(v.get('parsed'))) and bool(v.get('active')), 'layout': str(S.cfg['np'].get('layout')), 'on': bool(S.cfg['np'].get('infoOn')), 'seconds': trackinfo.seconds()}))
            elif p == '/api/devices/probe':                 # ask each device who it is (its own name and model): read-only
                from concurrent.futures import ThreadPoolExecutor
                lst = devices.listing()['devices']
                with ThreadPoolExecutor(4) as ex:
                    res = list(ex.map(lambda x: discover.probe(x['ip'], (display.DET['model'] if x['active'] and S.shell is not None else '')) if x['ip'] else None, lst))
                self._send(json.dumps({x['id']: ({'name': r['name'], 'model': r['model']} if r else None) for x, r in zip(lst, res)}))
            elif p == '/api/devices':                       # the SoundBridges this app knows, and which one is in use
                self._send(json.dumps(devices.listing()))
            elif p == '/api/diag/last':                     # the newest saved diagnostics report
                self._send(json.dumps(diag.last_saved()))
            elif p == '/api/diag':                          # progress of the diagnostics run (and the finished report)
                self._send(json.dumps(diag.status()))
            elif p == '/api/fwtrial':                       # the update-check trial: its state and what the Roku has asked
                self._send(json.dumps(fwserver.status()))
            elif p == '/api/radiosvc':                      # the Roku Radio replacement: its state and what the Roku has asked
                self._send(json.dumps(radioserver.status()))
            elif p == '/api/fontglyphs':                        # the real pixels of the Roku's built-in fonts (made by /api/fontcapture)
                try:
                    with open(os.path.join(APP, 'fontglyphs.json'), 'rb') as fh:
                        self._send(fh.read().decode('utf-8'), 'application/json')
                except OSError:
                    self._send(json.dumps({'error': 'not captured yet'}), 'application/json', 404)
            elif p == '/api/fonts':
                if 'reload' in u.query:
                    fonts.init_fonts(True)
                self._send(json.dumps(fonts.font_names()))
            elif p == '/api/presetcheck':                       # look at the presets again now (after the app has changed them), so the warning banner clears at once
                try:
                    _check_presets()
                except Exception:
                    pass
                self._send(json.dumps({'n': PRESET_CHECK['off'], 'names': PRESET_CHECK['names']}))
            elif p == '/guide':
                self.send_response(301)
                self.send_header('Location', '/guide/')
                self.send_header('Content-Length', '0')
                self.end_headers()
            elif p.startswith('/guide/'):                       # the user guide (bin/guide): plain pages, a stylesheet and a small script
                fn = os.path.basename(urllib.parse.unquote(p)) or 'index.html'
                fp = os.path.join(APP, 'guide', fn)
                ct = {'html': 'text/html; charset=utf-8', 'css': 'text/css', 'js': 'application/javascript', 'png': 'image/png', 'jpg': 'image/jpeg', 'svg': 'image/svg+xml'}.get(fn.rsplit('.', 1)[-1], '')
                if ct and re.match(r'^[\w.\-]+$', fn) and os.path.isfile(fp):
                    with open(fp, 'rb') as f:
                        self._send(f.read(), ct, 200, {'Cache-Control': 'no-cache'})
                else:
                    self._send('Not found', 'text/plain', 404)
            elif p == '/firmware-docs' or p.startswith('/firmware-docs/'):       # the firmware write-ups and the interactive ROM map (documentation/firmware), read-only
                base = os.path.realpath(os.path.join(DATA, 'documentation', 'firmware'))
                rel = urllib.parse.unquote(p[len('/firmware-docs/'):]) or 'Firmware_Map.html'
                fp = os.path.realpath(os.path.join(base, rel))
                ext = fp.rsplit('.', 1)[-1].lower()
                ct = {'html': 'text/html; charset=utf-8', 'md': 'text/plain; charset=utf-8', 'txt': 'text/plain; charset=utf-8', 'png': 'image/png', 'svg': 'image/svg+xml', 'tsv': 'text/plain; charset=utf-8'}.get(ext, '')
                if ct and fp.startswith(base + os.sep) and os.path.isfile(fp):
                    with open(fp, 'rb') as f:
                        self._send(f.read(), ct, 200, {'Cache-Control': 'no-cache'})
                else:
                    self._send('Not found', 'text/plain', 404)
            elif p.startswith('/menuicons/'):                    # the menu and panel icons: plain SVGs the user can replace
                fn = os.path.basename(urllib.parse.unquote(p))
                fp = os.path.join(APP, 'menuicons', fn)
                if re.match(r'^[\w.\-]+\.(svg|png)$', fn) and os.path.isfile(fp):
                    with open(fp, 'rb') as f:
                        self._send(f.read(), 'image/svg+xml' if fn.endswith('.svg') else 'image/png', 200, {'Cache-Control': 'no-cache'})
                else:
                    self._send('Not found', 'text/plain', 404)
            elif p == '/api/stationicon':                      # a station's picture by its name (the Remote's radio list), as the display finds it
                fp = nowplaying.station_icon_file((urllib.parse.parse_qs(u.query).get('n') or [''])[0])
                if fp:
                    with open(fp, 'rb') as f:
                        self._send(f.read(), 'image/png', 200, {'Cache-Control': 'max-age=300'})
                else:
                    self._send('Not found', 'text/plain', 404)
            elif p.startswith('/images/'):                      # the pictures in the images folder (thumbnails for the station icon picker)
                fn = os.path.basename(urllib.parse.unquote(p))
                fp = images.image_path(fn)
                if images.NAME_RE.match(fn) and os.path.isfile(fp):
                    with open(fp, 'rb') as f:
                        self._send(f.read(), 'image/png', 200, {'Cache-Control': 'max-age=60'})
                else:
                    self._send('Not found', 'text/plain', 404)
            elif p in ('/favicon.ico', '/manifest.webmanifest') or p.startswith('/pwa/'):       # the web app's icons, launch screens and manifest
                fn = p[1:] if p in ('/favicon.ico', '/manifest.webmanifest') else os.path.basename(urllib.parse.unquote(p))
                fp = os.path.join(APP, 'pwa', fn)
                ct = {'png': 'image/png', 'svg': 'image/svg+xml', 'ico': 'image/x-icon', 'webmanifest': 'application/manifest+json'}.get(fn.rsplit('.', 1)[-1], '')
                if ct and re.match(r'^[\w.\-]+$', fn) and os.path.isfile(fp):
                    with open(fp, 'rb') as f:
                        self._send(f.read(), ct, 200, {'Cache-Control': 'max-age=86400'})
                else:
                    self._send('Not found', 'text/plain', 404)
            elif p.startswith('/fonts/'):
                fn = os.path.basename(urllib.parse.unquote(p))
                fp = os.path.join(fonts.FONT_DIR, fn)
                if re.match(r'^[\w .\-()]+\.(ttf|otf)$', fn) and os.path.isfile(fp):
                    with open(fp, 'rb') as f:
                        self._send(f.read(), 'font/ttf', 200, {'Cache-Control': 'max-age=3600'})
                else:
                    self._send('Not found', 'text/plain', 404)
            elif p == '/api/mdi/names':
                self._send(json.dumps(icons.mdi_names()))
            elif p == '/api/ha/entities':
                ha.update_ha(True)
                self._send(json.dumps({'ok': ha.HA['ok'], 'error': ha.HA['error'], 'entities': ha.entity_list()}))
            elif p == '/api/secrets':
                self._send(json.dumps(settings.secret_flags()))
            elif p == '/api/images':
                self._send(json.dumps(images.list_images()))
            elif p == '/api/mqtt/topics':
                mqtt.touch()
                mqtt.update_mqtt(True)
                self._send(json.dumps({'ok': mqtt.M['ok'], 'error': '' if mqtt.M['ok'] else (mqtt.M['error'] or 'not connected'), 'topics': mqtt.topic_list()}))
            else:
                self._send('Not found', 'text/plain', 404)
        except Exception as e:
            try:
                self._send('Server error: ' + str(e), 'text/plain', 500)
            except Exception:
                pass

    def do_POST(self):
        if not self._guard():
            return
        p = urllib.parse.urlparse(self.path).path
        try:
            if not (self.headers.get('Content-Type') or '').startswith('application/json'):
                self._send('JSON only', 'text/plain', 415)
                return
            raw = self._body()
            if p == '/api/restore':                         # put a backup back, then load the config it held
                try:
                    done = backup.restore(json.loads(raw.decode('utf-8-sig')))
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
                    return
                if 'roku-config.json' in done:
                    with open(S.config_path, 'r', encoding='utf-8-sig') as f:
                        S.cfg = config.normalise(json.load(f), S.cfg['ip'])      # keep this Roku's address
                    S.cfg['setupDone'] = True
                    S.clear_next = True
                    config.save_config()
                self._send(json.dumps({'ok': True, 'files': len(done)}))
                return
            if p == '/api/config':
                old_ip = S.cfg['ip']
                old_np = _np_key(S.cfg['np'])
                old_pl = json.dumps(S.cfg['playlist'], sort_keys=True)
                new = config.normalise(json.loads(raw.decode('utf-8-sig')), old_ip)
                if json.dumps(new['playlist'], sort_keys=True) != old_pl:
                    S.pl_start = time.time()
                if _np_key(new['np']) != old_np:
                    S.sim_start = time.time()                       # new track details: count again from the start
                lk = lambda c: (c['np']['layout'], c['clock']['template'], c['weather']['layout'], c['layout'], c['headlines']['style'], c['mode'], c['countdown']['layout'], c['countdown']['active'], c['countdown']['iconL'], c['countdown']['iconR'], c['countdown']['iconLN'], c['countdown']['iconRN'])
                if lk(new) != lk(S.cfg):
                    S.clear_next = True                             # a layout was chosen: start from a clean display
                if new['sprites']['character'] != S.cfg['sprites']['character']:
                    sprites.reset_sprite()                          # a new sprite: clear the display and start it from the beginning
                    S.clear_next = True
                new['setupDone'] = S.cfg.get('setupDone', True)         # the page does not send this: keep it
                S.cfg = new
                config.save_config()
                if new['ip'] != old_ip:
                    _reset_link[0] = True
                S.next_try = 0.0
                S.np_at = 0.0
                n0 = _pass_count[0]
                _wake.set()
                t0 = time.time()
                while _pass_count[0] == n0 and time.time() - t0 < 2.0:
                    time.sleep(0.01)
                self._send(state_json())
            elif p == '/api/devices':                         # add, rename, remove or switch between SoundBridges
                try:
                    d = json.loads(raw.decode('utf-8-sig'))
                    act = d.get('action')
                    if act == 'add':
                        res = devices.add(d.get('name'), str(d.get('ip') or ''), str(d.get('model') or 'auto'))
                    elif act == 'rename':
                        res = devices.rename(str(d.get('id')), d.get('name'))
                    elif act == 'remove':
                        res = devices.remove(str(d.get('id')))
                    elif act == 'switch':
                        if (demo.status() or {}).get('running') or diag.status().get('running') or fwserver.FW.get('on'):
                            raise ValueError('Finish or stop the demo, the diagnostics or the firmware update first, then switch')
                        if devices.switch(str(d.get('id'))):
                            display.DET.update(model='', raw='', at=0.0, error='')
                            S.clear_next = True
                            S.pl_start = time.time()
                            S.sim_start = time.time()
                            S.next_try = 0.0
                            S.np_at = 0.0
                            sprites.reset_sprite()
                            _reset_link[0] = True
                            _wake.set()
                        res = devices.listing()
                    else:
                        raise ValueError('Unknown action')
                    self._send(json.dumps(dict(res, ok=True)))
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/shorten':
                try:
                    d = json.loads(raw.decode('utf-8-sig'))
                    self._send(json.dumps({'id': shortlinks.shorten(d.get('url'))}))
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/radio/check':                     # are these preset streams alive? (tests the original address, a few at a time)
                try:
                    d = json.loads(raw.decode('utf-8-sig'))
                    urls = [str(x or '') for x in (d.get('urls') or [])][:18]
                    def orig(u):
                        q = urllib.parse.parse_qs(urllib.parse.urlparse(u).query) if '/radio?' in u else {}
                        return (q.get('u') or [''])[0] or (shortlinks.resolve((q.get('s') or [''])[0]) if q.get('s') else '') or u
                    from concurrent.futures import ThreadPoolExecutor
                    with ThreadPoolExecutor(6) as ex:
                        res = list(ex.map(lambda u: radiosearch.check(orig(u)) if u else {'state': 'skip', 'why': ''}, urls))
                    self._send(json.dumps({'results': res}))
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/radio/logo':
                try:
                    d = json.loads(raw.decode('utf-8-sig'))
                    self._send(json.dumps({'name': radiosearch.save_logo(d.get('url'), d.get('name')), 'images': images.list_images()}))
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/scan':                            # look for SoundBridges on the network (a few seconds)
                try:
                    self._send(json.dumps({'found': discover.scan()}))
                except Exception as e:
                    self._send(json.dumps({'found': [], 'error': str(e)}))
            elif p == '/api/setup':                           # first-run setup: use the SoundBridge that was found, or skip it
                try:
                    d = json.loads(raw.decode('utf-8-sig'))
                    ip = str(d.get('ip') or '')
                    if ip:
                        if not re.match(r'^\d{1,3}(\.\d{1,3}){3}$', ip):
                            raise ValueError('bad address')
                        S.cfg['ip'] = ip
                        display.DET.update(model='', at=0.0, error='')
                        _reset_link[0] = True
                    S.cfg['setupDone'] = True
                    config.save_config()
                    S.next_try = 0.0
                    _wake.set()
                    self._send(state_json())
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/live':                            # the screen being designed, shown on the Roku as it is edited (not saved; it lapses after 30 seconds unless sent again)
                try:
                    d = json.loads(raw.decode('utf-8-sig'))
                    if d.get('clear') or not isinstance(d.get('patch'), dict):
                        screens.LIVE = None
                        S.last_hash = None
                    else:
                        import npview
                        m = screens.merged_config(d['patch'], True)
                        if not npview.np_view()['active']:
                            m['np'].update(screens.SAMPLE_TRACK)       # nothing is playing: the Now playing parts show a sample track, so there is something to see while designing
                        screens.LIVE = {'cfg': m, 'until': time.time() + 30}
                    _wake.set()
                    self._send(json.dumps({'ok': True}))
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/preview':                         # the picture of a layout being edited, drawn with sample data
                try:
                    d = json.loads(raw.decode('utf-8-sig'))
                    r = screens.preview_scenes([('ve', d.get('patch') if isinstance(d.get('patch'), dict) else {})], d.get('model') if isinstance(d.get('model'), str) else None, d.get('sample') if isinstance(d.get('sample'), dict) else None, bool(d.get('animate')))
                    self._send(json.dumps(r.get('ve') or {'scene': [], 'w': 512, 'h': 32}))
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 503)
            elif p == '/api/screens/fit':                     # a copy of a hand-placed screen, rescaled for the display that is connected now
                try:
                    d = json.loads(raw.decode('utf-8-sig'))
                    sc = screenlib.get(str(d.get('id')))
                    if not sc:
                        raise ValueError('no such screen')
                    fr = screenlib._size(sc.get('designedFor')) or {'w': 512, 'h': 32}
                    to = screenlib._here()
                    if fr == to:
                        raise ValueError('that screen is already the size of this display')
                    patch = screenlib.fit_patch(sc.get('patch') or {}, fr['w'], fr['h'], to['w'], to['h'])
                    for l in ((patch.get('custom') or {}).get('layouts') or []):      # a layout name of its own, so the copy does not replace the original
                        if isinstance(l, dict) and l.get('name') and not l.get('autofit'):
                            old_n = str(l['name']); l['name'] = (old_n[:30] + ' ' + str(to['w']) + 'x' + str(to['h']))[:40]
                            if patch['custom'].get('active') == old_n:
                                patch['custom']['active'] = l['name']
                    one = screenlib.put({'name': (str(sc.get('name', 'Screen'))[:44] + ' (' + str(to['w']) + 'x' + str(to['h']) + ')'), 'template': sc.get('template'), 'patch': patch, 'designedFor': to, 'favourite': False, 'when': sc.get('when', 'any')})
                    self._send(json.dumps({'screens': screenlib.list_all(), 'saved': one}))
                except (ValueError, TypeError, OSError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/screens/convert':                 # a Now playing / Clock screen as a hand-arranged copy
                try:
                    d = json.loads(raw.decode('utf-8-sig'))
                    sc = screenlib.get(str(d.get('id'))) if d.get('id') else {'patch': d.get('patch') if isinstance(d.get('patch'), dict) else None, 'name': ''}
                    if not sc or sc.get('patch') is None:
                        raise ValueError('no such screen')
                    nm, patch = screens.convert_to_parts(sc.get('patch') or {}, str(d.get('name') or (sc.get('name', '') + ' (parts)')))
                    self._send(json.dumps({'name': nm, 'patch': patch}))
                except (ValueError, TypeError, OSError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p in ('/api/screens', '/api/screens/delete'):
                try:
                    d = json.loads(raw.decode('utf-8-sig'))
                    if p.endswith('/delete'):
                        screenlib.remove(str(d.get('id')))
                        one = None
                    else:
                        one = screenlib.put(d)
                    self._send(json.dumps({'screens': screenlib.list_all(), 'saved': one}))
                except (ValueError, TypeError, OSError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/presetbanks':
                try:
                    self._send(json.dumps({'banks': presetbanks.act(json.loads(raw.decode('utf-8-sig')))}))
                except (ValueError, TypeError, OSError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/playlists':
                try:
                    doc = upnp.put(json.loads(raw.decode('utf-8-sig')))
                    self._send(json.dumps({'doc': doc, 'status': upnp.status()}))
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p in ('/api/blank', '/api/standby'):     # the remote's power button: standby (stop playing, show the standby Screen) / back on
                try:
                    d = json.loads(raw.decode('utf-8-sig'))
                    screens.set_standby(bool(d.get('on')))
                    n0 = _pass_count[0]
                    _wake.set()
                    t0 = time.time()
                    while _pass_count[0] == n0 and time.time() - t0 < 2.0:
                        time.sleep(0.01)
                    self._send(state_json())
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/sleep':                       # the sleep timer: {minutes} (0 cancels)
                try:
                    import sleeptimer
                    self._send(json.dumps(sleeptimer.set_minutes(int(json.loads(raw.decode('utf-8-sig')).get('minutes') or 0))))
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/trackwait':                   # the skip buttons were pressed: say so on the display until the new track is playing
                import npview
                n = S.np or {}
                S.wait_ref = (str(n.get('title') or ''), npview.hms_seconds(n.get('el') or '0:00:00'), time.time())
                try:
                    d = json.loads(raw.decode('utf-8-sig') or '{}')
                except ValueError:
                    d = {}
                S.wait_text = str(d.get('text') or '')[:60]
                S.wait_until = time.time() + max(2.0, min(20.0, float(d.get('seconds') or 6.0)))
                S.next_try = 0.0
                _wake.set()
                self._send(json.dumps({'ok': True}))
            elif p == '/api/volshow':                     # show the volume bar on the display for a moment
                try:
                    d = json.loads(raw.decode('utf-8-sig'))
                    S.vol_val = max(0, min(100, int(d.get('v'))))
                    S.vol_until = time.time() + 2.5
                    S.next_try = 0.0
                    _wake.set()
                    self._send(json.dumps({'ok': True}))
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/fontcapture':                 # read the real pixels of every built-in font character back from the Roku (takes a few minutes)
                if not _CAP['running']:
                    threading.Thread(target=_capture_glyphs, daemon=True).start()
                self._send(json.dumps(_CAP))
            elif p == '/api/npinfo/next':                   # the next-info button: step on to the next fact and hold it for a few seconds
                import npview, trackinfo
                it = (trackinfo.items(npview.np_view(), True, False, False) if trackinfo.screen_mode() else trackinfo.items(npview.np_view(), True, bool(S.cfg['np'].get('infoOn'))))   # the facts screen uses the same list as the display
                i = trackinfo.advance([t for _, t in it])
                S.next_try = 0.0
                _wake.set()
                self._send(json.dumps({'items': [{'label': a, 'text': b} for a, b in it], 'index': i, 'layout': str(S.cfg['np'].get('layout')), 'on': bool(S.cfg['np'].get('infoOn'))}))
            elif p == '/api/diag':                            # a read-only report of everything the connected Roku will tell us
                av = app_version()
                try:
                    body = json.loads(raw.decode('utf-8-sig') or '{}')
                    hide, adv, spk = bool(body.get('hide')), bool(body.get('advanced')), bool(body.get('speak'))
                except ValueError:
                    hide = adv = spk = False
                self._send(json.dumps(diag.start((av or {}).get('version') if isinstance(av, dict) else None, wake=lambda: (setattr(S, 'next_try', 0.0), _wake.set()), hide=hide, advanced=adv, speak_port=(self.server.server_address[1] if spk else 0))))
            elif p == '/api/demo':                            # start or stop the Demo (a showcase on the Roku's display, with sound)
                try:
                    act = str(json.loads(raw.decode('utf-8-sig') or '{}').get('action') or '')
                except ValueError:
                    act = ''
                if act == 'stop':
                    self._send(json.dumps(demo.stop()))
                else:
                    self._send(json.dumps(demo.start(str(S.cfg.get('ip') or '') if S.shell is not None else '', self.server.server_address[1], wake=lambda: (setattr(S, 'next_try', 0.0), _wake.set()))))
            elif p == '/api/fwtrial':
                d = json.loads(raw.decode('utf-8-sig'))
                blocked = None
                if d.get('on'):
                    _, filesize = fwserver._file()
                    if not filesize:
                        blocked = 'No firmware file is in the firmware folder, so there is nothing to offer.'
                    else:
                        rc = display.romcheck()
                        if rc['error']:
                            blocked = f"Could not read the connected unit's own flash size to check it fits ({rc['error']}): refusing to risk it."
                        elif filesize > rc['limit']:
                            blocked = (f"This model cannot be updated as we do not yet have a local working firmware update file. "
                                       f"Its own 'romcheck' reports a flash limit of {rc['limit']:,} bytes, and this firmware file is {filesize:,} bytes.")
                        elif radioserver.R['on']:
                            blocked = 'The radio service is on and is using port 80. Switch it off first.'
                        else:
                            fwserver.start()
                elif 'on' not in d:
                    pass
                else:
                    fwserver.stop()
                self._send(json.dumps(dict(fwserver.status(), blocked=blocked)))
            elif p == '/api/radiosvc':                    # switch the Roku Radio replacement on or off: {on: true|false, dns: true|false}
                d = json.loads(raw.decode('utf-8-sig'))
                if d.get('on'):
                    radioserver.start(with_dns=bool(d.get('dns', True)))
                elif 'on' in d:
                    radioserver.stop()
                self._send(json.dumps(radioserver.status()))
            elif p == '/api/fonttest':                    # character-set pages of the Roku's built-in fonts, to photograph: {page: n} shows page n, {off: true} ends it
                try:
                    d = json.loads(raw.decode('utf-8-sig'))
                    spec = {'face': str(d.get('face') or ''), 'px': int(d.get('px') or 16), 'bold': bool(d.get('bold'))} if d.get('face') else ({'rawfont': int(d['font'])} if d.get('rawfont') or d.get('probe') else {})
                    pages = screens.font_test_pages(spec)
                    if d.get('off'):
                        S.fonttest = None
                    else:
                        S.fonttest = dict(spec, page=max(0, min(len(pages) - 1, int(d.get('page') or 0))))
                    S.pause_until = 0.0
                    S.next_try = 0.0
                    _wake.set()
                    pg = S.fonttest['page'] if S.fonttest else None
                    self._send(json.dumps({'ok': True, 'page': pg, 'pages': [{'font': f, 'set': n, 'rows': len(r)} for f, n, r in pages]}), 'application/json')
                except Exception as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/pause':                       # hand the display back to the Roku's own screen for a while (brightness menu)
                try:
                    d = json.loads(raw.decode('utf-8-sig'))
                    S.pause_until = time.time() + max(1, min(720, int(d.get('minutes') or 15))) * 60 if d.get('on') else 0.0
                    S.next_try = 0.0
                    n0 = _pass_count[0]
                    _wake.set()
                    t0 = time.time()
                    while _pass_count[0] == n0 and time.time() - t0 < 2.0:
                        time.sleep(0.01)
                    self._send(state_json())
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p in ('/api/secret', '/api/test'):
                try:
                    d = json.loads(raw.decode('utf-8-sig'))
                    if p == '/api/secret':
                        settings.set_secret(str(d.get('name')), d.get('value'))
                        self._send(json.dumps({'secrets': settings.secret_flags()}))
                    else:
                        ok, msg = settings.run_test(str(d.get('what')))
                        self._send(json.dumps({'ok': ok, 'message': msg}))
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p in ('/api/sprites/upload', '/api/sprites/delete', '/api/sprites/meta', '/api/sprites/create'):
                try:
                    d = json.loads(raw.decode('utf-8-sig'))
                    res = {}
                    if p == '/api/sprites/upload':
                        sp, stt = splib.save_file(d.get('sprite'), d.get('state'), d.get('filename'), d.get('data'), d.get('category'))
                        res = {'sprite': sp, 'state': stt}
                    elif p == '/api/sprites/delete':
                        splib.delete(d.get('sprite'), d.get('state') or None, d.get('frame') or None)
                    elif p == '/api/sprites/create':
                        res = {'sprite': splib.create(d.get('sprite'), d.get('category'))}
                    else:
                        splib.set_meta(d.get('sprite'), int(d.get('scale') or 0), d.get('invert'), int(d.get('speed') or 0), d.get('category') if 'category' in d else None)
                    res.update(sprites=splib.list_all(), files={n: splib.frame_names(n) for n in splib.names()})
                    self._send(json.dumps(res))
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p in ('/api/image', '/api/image/delete'):
                try:
                    d = json.loads(raw.decode('utf-8-sig'))
                    if p == '/api/image':
                        nm = images.save_upload(d.get('filename'), d.get('data'))
                    else:
                        images.delete_image(d.get('name'))
                        nm = ''
                    self._send(json.dumps({'name': nm, 'images': images.list_images()}))
                except (ValueError, TypeError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/lyrion':                        # change the Lyrion server address
                d = json.loads(raw.decode('utf-8-sig'))
                try:
                    lyrion.save(d.get('server'))
                    if not str(d.get('server') or '').strip():
                        lyrion._NEG['until'] = 0.0
                    self._send(json.dumps(lyrion.status()))
                except ValueError as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/source':                        # choose the Remote's source for this SoundBridge
                d = json.loads(raw.decode('utf-8-sig'))
                try:
                    self._send(json.dumps(sources.select(d.get('id'), str(d.get('name') or ''))))
                except ValueError as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/media/play':                    # play from another UPnP media server (through the Lyrion queue, by UPnP)
                d = json.loads(raw.decode('utf-8-sig'))
                try:
                    src = str(d.get('src') or '')
                    n = mediaserver.play(src, str(d.get('kind') or ''), str(d.get('id') or ''), str(d.get('artist') or ''), str(d.get('album') or ''))
                    sources.select(src)
                    _np_real()
                    threading.Thread(target=_retake_display, daemon=True).start()
                    self._send(json.dumps({'ok': True, 'tracks': n}))
                except (ValueError, OSError) as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/lyrion/skip':                   # next / previous song of the Lyrion queue
                d = json.loads(raw.decode('utf-8-sig'))
                try:
                    lyrion.skip(1 if int(d.get('delta') or 1) > 0 else -1)
                    self._send(json.dumps(dict(ok=True, queue=lyrion.queue_state())))
                except ValueError as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/lyrion/play':                   # play a Lyrion album / artist / playlist / song on the Roku (as a playlist file it fetches itself)
                d = json.loads(raw.decode('utf-8-sig'))
                try:
                    n = lyrion.play_items(str(d.get('kind') or ''), str(d.get('id') or ''))
                    mode = 'stream'                                         # (the Roku will not reliably open this app's media server while it plays a stream, so the songs go as a playlist file; the track details come from Lyrion)
                    if not lyrion.start():
                        raise ValueError('the Roku did not start playing: is it on, and can it reach Lyrion?')
                    musicsearch.LAST['plain'] = True
                    sources.select('lyrion')
                    _np_real()
                    threading.Thread(target=_retake_display, daemon=True).start()
                    self._send(json.dumps({'ok': True, 'tracks': n, 'mode': mode, 'why': '; '.join(musicsearch.WHY)}))
                except ValueError as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/music/play':                    # play a found song / album / artist on the Roku
                d = json.loads(raw.decode('utf-8-sig'))
                try:
                    n = musicsearch.play(str(d.get('kind') or ''), str(d.get('path') or ''), str(d.get('artist') or ''), str(d.get('album') or ''))
                    sources.select('app')
                    _np_real()
                    def retake():                                   # starting a song from here leaves the Roku's own browse / now playing screen in front of the app's session: let go of the display and take it again, as the remote's app / roku button does twice
                        time.sleep(3.0)
                        if screens.is_released():
                            return
                        S.pause_until = time.time() + 120
                        _wake.set()
                        time.sleep(3.0)
                        if time.time() < S.pause_until:                 # nobody else has changed it meanwhile
                            S.pause_until = 0.0
                            S.fresh = True
                            S.next_try = 0.0
                            _wake.set()
                    threading.Thread(target=retake, daemon=True).start()
                    self._send(json.dumps({'ok': True, 'tracks': n, 'plain': bool(musicsearch.LAST['plain'])}))
                except ValueError as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            elif p == '/api/rc':
                try:
                    body = json.loads(raw.decode('utf-8-sig'))
                    jid = rcp.request(body)
                    if any(re.match(r'^\s*(PlayPreset|PlayStation|QueueAndPlay|QueueAndPlayOne|PlayIndex)\b', str(c)) for c in (body.get('cmds') or [])):
                        threading.Thread(target=_retake_after, args=(jid, str(body.get('ch') or 's')), daemon=True).start()     # a station or playlist started: the Roku puts its own screen in front
                    self._send(json.dumps({'id': jid}))
                except ValueError as e:
                    self._send(json.dumps({'error': str(e)}), 'application/json', 400)
            else:
                self._send('Not found', 'text/plain', 404)
        except Exception as e:
            try:
                self._send('Server error: ' + str(e), 'text/plain', 500)
            except Exception:
                pass


def _np_real():
    """Music was started from the Remote: Now playing shows the real track again if it was set to the simulated one (Now playing page > Source)."""
    n = S.cfg.get('np') or {}
    if n.get('source') != 'device':
        n['source'] = 'device'
        config.save_config()
        try:
            devices.sync_active()
        except Exception:
            pass


def _retake_after(jid, ch):
    """Once the Roku has answered a play command (a preset, a station, a playlist), take the display back from the Roku's own now playing screen."""
    c = rcp.RC_B if ch == 'b' else rcp.RC_S
    t0 = time.time()
    while time.time() - t0 < 30:
        j = c.get(jid)
        if not j or j.done:
            break
        time.sleep(0.2)
    _retake_display()


def _retake_display():
    """Starting music from the page leaves the Roku's own browse / now playing screen in front of the app's session: let go of the display and take it again."""
    time.sleep(3.0)
    if screens.is_released():
        return
    S.pause_until = time.time() + 120
    _wake.set()
    time.sleep(3.0)
    if time.time() < S.pause_until:
        S.pause_until = 0.0
        S.fresh = True
        S.next_try = 0.0
        _wake.set()


def _np_key(n):
    return f"{n['source']}|{n['artist']}|{n['title']}|{n['length']}|{n['startAt']}|{n['loop']}|{n['restart']}"


_CAP = {'running': False, 'done': 0, 'total': 0, 'error': '', 'saved': ''}


def _capture_glyphs():
    """Draw characters of each built-in font on the Roku, read the screen back (GetDisplayData) and save every glyph's pixels to fontglyphs.json:
    its left offset, its advance and its columns (32 bit, top pixel = most significant bit)."""
    import mirror
    _CAP.update(running=True, done=0, error='', saved='', total=0)

    def look(g, tries=3):
        for _ in range(tries):
            S.fonttest = {'glyph': g}
            S.pause_until = 0.0
            S.next_try = 0.0
            n0 = _pass_count[0]
            _wake.set()
            t0 = time.time()
            while _pass_count[0] < n0 + 2 and time.time() - t0 < 6.0:
                time.sleep(0.05)
            time.sleep(0.9)
            mirror._cache['at'] = 0.0
            b64 = mirror.grab()
            if b64:
                raw = base64.b64decode(b64)
                return [int.from_bytes(raw[i * 4:i * 4 + 4], 'big') for i in range(512)]
        raise RuntimeError('could not read the Roku display back')

    try:
        out = {}
        sets = list(range(32, 127)) + list(range(161, 256))
        sets = [c for c in sets if c not in (34, 92)]
        fl = (1, 2, 11, 12, 14, 3)
        per = 12
        _CAP['total'] = len(fl) * (1 + (len(sets) + per - 1) // per)
        for f in fl:
            cols = look({'font': f, 'codes': [73], 'x0': 0, 'step': 40, 'alone': True})
            ink = [x for x in range(512) if cols[x]]
            if not ink:
                raise RuntimeError(f'font {f} drew nothing')
            sI, wI = ink[0], ink[-1] - ink[0] + 1
            _CAP['done'] += 1
            font = {}
            for k in range(0, len(sets), per):
                codes = sets[k:k + per]
                step = 40
                cols = look({'font': f, 'codes': codes, 'x0': 2, 'step': step})
                for i, code in enumerate(codes):
                    a, b = 2 + i * step, 2 + (i + 1) * step
                    seg = [x for x in range(a, min(b, 512)) if cols[x]]
                    if not seg:
                        font[str(code)] = {'o': 0, 'a': 0, 'c': []}
                        continue
                    last = seg[-1]
                    startI = last - wI + 1                          # where the I that follows begins
                    gl = [x for x in seg if x < startI - 0]         # the character's own columns (those before the I)
                    adv = startI - sI - (a - 0) + 0
                    c0 = gl[0] if gl else a
                    font[str(code)] = {'o': c0 - a, 'a': adv, 'c': [cols[x] for x in range(c0, (gl[-1] if gl else c0) + 1)] if gl else []}
                _CAP['done'] += 1
            out[str(f)] = font
        with open(os.path.join(APP, 'fontglyphs.json'), 'w', encoding='utf-8') as fh:
            json.dump(out, fh, separators=(',', ':'))
        _CAP['saved'] = 'fontglyphs.json'
    except Exception as e:
        _CAP['error'] = str(e)
    finally:
        S.fonttest = None
        S.next_try = 0.0
        _wake.set()
        _CAP['running'] = False


_lv_np = {'key': None}


def _live_np_watch():
    """While a design is shown live, keep reading what the Roku is playing (the design itself may use a sample track), and when the Roku starts or changes a track, draw the design over its own repaint again."""
    import npview
    npview.update_now_playing(True)
    n = S.np or {}
    key = (str(n.get('state') or ''), str(n.get('title') or ''))
    if _lv_np['key'] is not None and key != _lv_np['key']:
        S.clear_next = True
    _lv_np['key'] = key


def display_loop():
    while True:
        try:
            if _reset_link[0]:
                _reset_link[0] = False
                link.close_shell()
            screens.run_jobs()
            lv = screens.LIVE
            if lv and time.time() < lv['until']:
                _live_np_watch()
                with cfg_override(lv['cfg']):                      # the editor's work in progress, shown on the Roku (nothing is saved)
                    screens.update_display()
            else:
                if lv:
                    screens.LIVE = None
                    _lv_np['key'] = None
                    S.last_hash = None                             # back to the real screen
                screens.update_display()
        except Exception as e:
            S.last_error = f'Display error: {e}'
            S.next_try = time.time() + 2
            if os.environ.get('ROKU_DEBUG'):
                traceback.print_exc()
        _pass_count[0] += 1
        _wake.wait(0.015)
        _wake.clear()


def lan_addresses():
    out = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            a = info[4][0]
            if not a.startswith('127.') and not a.startswith('169.254.') and a not in out:
                out.append(a)
    except OSError:
        pass
    try:                                                          # the address used for the default route (works without DNS)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('10.255.255.255', 1))
        a = s.getsockname()[0]
        s.close()
        if a not in out and not a.startswith('127.'):
            out.insert(0, a)
    except OSError:
        pass
    return out


class Server(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets a second copy bind the same port; two copies would then both draw on the Roku. Refuse instead.
    allow_reuse_address = os.name != 'nt'
    daemon_threads = True


def main():
    ap = argparse.ArgumentParser(description='Roku display web UI')
    ap.add_argument('--ip', default=None, help='the Roku\'s address (default: from roku-config.json; the first-run box can scan for it)')
    ap.add_argument('--port', type=int, default=8090)
    ap.add_argument('--no-browser', action='store_true')
    ap.add_argument('--lan', action=argparse.BooleanOptionalAction, default=True,
                    help='listen on the local network so the Roku can stream audio (demo, speech, radio) '
                         'from the app (default: on; pass --no-lan to restrict to this computer only)')
    ap.add_argument('--full-redraw', action='store_true', help='fallback: clear and redraw everything on every change')
    a = ap.parse_args()

    S.full_redraw = a.full_redraw
    S.cfg = config.load_config(a.ip)
    screens.load_standby()
    try:
        screenlib.seed(S.cfg)                         # first run: a Screen file for each layout the app already offers
        screenlib.embed(S.cfg)                        # a Screen that names a layout gets its own copy of it
        screenlib.ensure_presets()                    # the two standby Screens
    except OSError:
        pass
    threading.Thread(target=fonts.init_fonts, daemon=True).start()   # scan installed fonts in the background

    host = '0.0.0.0' if a.lan else '127.0.0.1'
    try:
        httpd = Server((host, a.port), Handler)
    except OSError as e:
        sys.exit(f'Could not listen on port {a.port}: it is probably already running (close the other window first). {e}')
    httpd.daemon_threads = True
    _v = app_version()
    print(f"Roku display UI {_v['version']} ({_v['date'] or 'no date'}) running at http://localhost:{a.port}/   (Roku {S.cfg['ip']})   Ctrl+C to stop")
    global PROXY_BASE
    _ads = lan_addresses()
    host_ad = os.environ.get('ROKU_HOST', '').strip() or (_ads[0] if _ads else '')            # ROKU_HOST: the address the Roku uses to reach this app (needed in Docker's bridge mode)
    PROXY_BASE = f'http://{host_ad}:{os.environ.get("ROKU_PUBLIC_PORT") or a.port}/radio?u=' if host_ad else ''
    mediaserver.SOUND_BASE = PROXY_BASE.replace('/radio?u=', '/sound?u=')              # videos on a media server, played as their sound
    if a.lan:
        for ad in lan_addresses():
            print(f'  From your phone (same Wi-Fi): http://{ad}:{a.port}/')

    def _report():                                                # keep documentation/manuals/Roku-RCP-commands.* in step with what the app uses
        try:
            import rcp_report
            rcp_report.build()
        except Exception:
            pass
    threading.Thread(target=_report, daemon=True).start()
    threading.Thread(target=display_loop, daemon=True).start()
    threading.Thread(target=_preset_check_loop, daemon=True).start()
    lyrion.resume()                                               # carry on with a Lyrion queue that was playing when the app stopped
    musicsearch.start()                                           # index the music folder in the background (for the remote's search)
    if os.environ.get('ROKU_UPNP', '1') != '0':                   # the playlists server the SoundBridge can browse (its own port, local network only)
        upnp.start(int(os.environ.get('ROKU_UPNP_PORT') or 8091))
    atexit.register(upnp.stop)
    atexit.register(lambda: link.release_display())
    if not a.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(f'http://localhost:{a.port}/')).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            link.release_display()
        except Exception:
            pass
        httpd.server_close()


if __name__ == '__main__':
    main()
