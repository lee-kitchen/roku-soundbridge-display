"""Lyrion Music Server (formerly Logitech Media Server / SlimServer) as a source for the Roku.

The SoundBridge cannot be a Lyrion player, but it can play a web address. So: browse Lyrion's library through its JSON-RPC interface (port 9000),
put the chosen tracks in a queue, and play it: by UPnP where the Roku accepts it (the song now and the next one, so it moves on by itself; see avt.py),
otherwise one song at a time as a .pls playlist (/lyr/<n>.pls from the media server) that the Roku plays with PlayStation.
Read-only on the Lyrion side: this only ever asks it questions."""
import json
import os
import re
import socket
import time
import urllib.request

from util import S, save_json

QUEUE = {'items': []}                       # [(url, 'Artist - Title')]  what /lyr.pls serves
MIME = {'mp3': 'audio/mpeg', 'flc': 'audio/flac', 'flac': 'audio/flac', 'ogg': 'audio/ogg', 'aac': 'audio/aac', 'mp4': 'audio/mp4', 'alc': 'audio/mp4', 'wav': 'audio/wav', 'aif': 'audio/aiff', 'wma': 'audio/x-ms-wma'}
LIMIT = 300
TAGS = 'tags:aAlKdo'                         # artist, album artist, album, artwork id, duration


def _path():
    return os.path.join(os.path.dirname(S.config_path), 'lyrion.json')


def load():
    try:
        with open(_path(), encoding='utf-8-sig') as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    return {'server': str(d.get('server') or '')[:80], 'auto': bool(d.get('auto'))}


def save(server, auto=False):
    """Remember the server (name or address, with an optional :port). Empty forgets it, and the app looks for one again."""
    server = str(server or '').strip()
    if server:
        host, _, port = server.partition(':')
        if not host or not all(c.isalnum() or c in '-._' for c in host) or (port and not port.isdigit()):
            raise ValueError('enter the server as name:port or address:port, for example 192.168.1.50:9000')
        server = host + ':' + (port or '9000')
    save_json(_path(), {'server': server, 'auto': bool(auto and server)})
    _NEG['until'] = 0.0
    return server


_NEG = {'until': 0.0}                       # no server was found: do not broadcast again until then


def discover(timeout=1.5):
    """Look for a Lyrion server the way its players do: one UDP broadcast to port 3483. Returns (address, port, name) or None. Read-only."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.settimeout(timeout)
        s.sendto(b'eNAME\x00JSON\x00VERS\x00', ('255.255.255.255', 3483))
        t0 = time.time()
        while time.time() - t0 < timeout:
            d, a = s.recvfrom(1024)
            if not d.startswith(b'E'):
                continue
            tl, i = {}, 1
            while i + 5 <= len(d):
                n = d[i + 4]
                tl[d[i:i + 4]] = d[i + 5:i + 5 + n].decode('utf-8', 'replace')
                i += 5 + n
            if tl.get(b'JSON', '').isdigit():
                ip = a[0]
                if ip.startswith('127.'):                          # Lyrion is on this PC: the Roku needs this PC's own address on the network
                    import upnp
                    ip = upnp._local_ip_for(str(S.cfg['ip']))
                return ip, int(tl[b'JSON']), tl.get(b'NAME', '')
    except OSError:
        pass
    finally:
        s.close()
    return None


def _server():
    d = load()
    if d['server']:
        return d['server']
    if time.time() < _NEG['until']:
        raise ValueError('no Lyrion server found on the network (you can type its address under Connections)')
    r = discover()
    if not r:
        _NEG['until'] = time.time() + 60
        raise ValueError('no Lyrion server found on the network (you can type its address under Connections)')
    return save(f'{r[0]}:{r[1]}', True)


def _addr():
    """(ip, port): the Roku fetches the tracks itself and may not resolve names, so the stream addresses use the IP."""
    host, _, port = _server().partition(':')
    try:
        ip = socket.gethostbyname(host)
    except OSError:
        raise ValueError(f'cannot find "{host}" on the network')
    return ip, int(port or 9000)


def _rpc(*cmd, timeout=10, player=''):
    ip, port = _addr()
    req = urllib.request.Request(f'http://{ip}:{port}/jsonrpc.js', data=json.dumps({'id': 1, 'method': 'slim.request', 'params': [player, list(cmd)]}).encode(), headers={'Content-Type': 'application/json'})
    try:
        return json.load(urllib.request.urlopen(req, timeout=timeout)).get('result') or {}
    except (OSError, ValueError) as e:
        raise ValueError(f'Lyrion at {ip}:{port} did not answer ({e})')


def status():
    try:
        try:
            r = _rpc('serverstatus', 0, 1)
        except ValueError:
            if not load()['auto']:
                raise
            save('')                                                   # a server found earlier has gone (or moved): look again
            r = _rpc('serverstatus', 0, 1)
    except ValueError as e:
        return {'ok': False, 'error': str(e), 'server': load()['server']}
    return {'ok': True, 'auto': load()['auto'], 'server': load()['server'], 'version': r.get('version', ''), 'songs': r.get('info total songs', 0), 'albums': r.get('info total albums', 0), 'artists': r.get('info total artists', 0), 'scanning': bool(r.get('rescan'))}


def _rows(r, key, make):
    return [make(x) for x in (r.get(key) or [])]


def browse(kind, ident='', q=''):
    """Items to show: {'id','name','sub','kind'} where kind is what to open or play next."""
    if kind == 'artists':
        return _rows(_rpc('artists', 0, LIMIT), 'artists_loop', lambda x: {'id': str(x['id']), 'name': x.get('artist', ''), 'sub': 'artist', 'kind': 'artist'})
    if kind == 'albums':
        return _rows(_rpc('albums', 0, LIMIT, 'sort:album', 'tags:ajyl'), 'albums_loop', _album)
    if kind == 'artist':
        return _rows(_rpc('albums', 0, LIMIT, 'artist_id:' + _num(ident), 'sort:yearalbum', 'tags:ajyl'), 'albums_loop', _album)
    if kind == 'playlists':
        return _rows(_rpc('playlists', 0, LIMIT), 'playlists_loop', lambda x: {'id': str(x['id']), 'name': x.get('playlist', ''), 'sub': 'playlist', 'kind': 'playlist'})
    if kind in ('album', 'playlist', 'tracks'):
        return [_track(x) for x in _tracks(kind, ident)]
    if kind == 'search':
        q = str(q or '').strip()[:60]
        if not q:
            return []
        out = []
        for a in _rows(_rpc('artists', 0, 20, 'search:' + q), 'artists_loop', lambda x: {'id': str(x['id']), 'name': x.get('artist', ''), 'sub': 'artist', 'kind': 'artist'}):
            out.append(a)
        out += _rows(_rpc('albums', 0, 30, 'search:' + q, 'tags:ajyl'), 'albums_loop', _album)
        out += [_track(x) for x in (_rpc('titles', 0, 50, 'search:' + q, TAGS).get('titles_loop') or [])]
        return out
    raise ValueError('unknown list')


def _num(v):
    v = str(v)
    if not v.lstrip('-').isdigit():
        raise ValueError('bad id')
    return v


def _album(x):
    sub = x.get('artist') or ''
    if x.get('year') and 1900 < int(x['year']) < 2100:
        sub += (' · ' if sub else '') + str(x['year'])
    return {'id': str(x['id']), 'name': x.get('album', ''), 'sub': sub, 'kind': 'album'}


def _track(x):
    return {'id': str(x['id']), 'name': x.get('title', ''), 'sub': ' · '.join(s for s in (x.get('artist'), x.get('album')) if s), 'kind': 'track'}


def _tracks(kind, ident):
    ident = _num(ident)
    if kind == 'album':
        r = _rpc('titles', 0, LIMIT, 'album_id:' + ident, 'sort:tracknum', TAGS)
    elif kind == 'artist':
        r = _rpc('titles', 0, LIMIT, 'artist_id:' + ident, 'sort:albumtrack', TAGS)
    elif kind == 'playlist':
        r = _rpc('playlists', 'tracks', 0, LIMIT, 'playlist_id:' + ident, TAGS)
        return r.get('playlisttracks_loop') or []
    else:
        r = _rpc('titles', 0, 1, 'track_id:' + ident, TAGS)
    return r.get('titles_loop') or []


def play_items(kind, ident):
    """Fill the queue (what /lyr.pls serves) with the tracks of an album, artist, playlist or one song. Returns how many."""
    ip, port = _addr()
    rows = []
    for x in _tracks(kind, ident):
        rows.append({'url': f'http://{ip}:{port}/music/{int(x["id"])}/download', 'title': x.get('title') or x.get('track') or 'Track', 'artist': x.get('artist') or '',
                     'album': x.get('album') or '', 'length': int(float(x.get('duration') or 0)), 'mime': MIME.get(str(x.get('type') or '').lower(), 'audio/mpeg')})
    if not rows:
        raise ValueError('Lyrion has no tracks there')
    set_queue(rows)
    return len(rows)


def set_queue(rows):
    """Put songs in the queue (from Lyrion, or another media server: mediaserver.py). Each: url, title, artist, album, length, mime;
    songs not from Lyrion also carry track, year, genre, art (a cover address) and src (the source id)."""
    QUEUE['items'] = rows
    QUEUE['pos'] = 0
    _save_q()


def queued(url):
    """The queue's song at this address (a song from another media server is known only from the queue), or None."""
    url = str(url or '')
    if not url:
        return None
    return next((x for x in QUEUE['items'] if x.get('url') == url), None)


def is_song(url):
    """A song the app queued (Lyrion or another media server), as opposed to a station."""
    return is_url(url) or bool(queued(url))


def pls(only=None):
    """The queue as a .pls file, or just song number `only` (the Roku plays the first address of a playlist file and treats the rest as spares)."""
    nl = chr(10)
    rows = QUEUE['items']
    if only is not None:
        rows = rows[only:only + 1]
    out = ['[playlist]', f'NumberOfEntries={len(rows)}']
    for n, x in enumerate(rows, 1):
        t = (x['artist'] + ' - ' if x['artist'] else '') + x['title']
        out += [f'File{n}={x["url"]}', 'Title%d=%s' % (n, ' '.join(t.split())), f'Length{n}=-1']
    out.append('Version=2')
    return nl.join(out) + nl


_INFO = {}                                  # Lyrion track id -> {'artist','title','album','track','year','genre','tot'}; False while being fetched


def _fetch(tid):
    try:
        r = _rpc('titles', 0, 1, 'track_id:' + str(tid), 'tags:aAlKdoytg')
        x = (r.get('titles_loop') or [None])[0]
        if x:
            sec = int(float(x.get('duration') or 0))
            y = str(x.get('year') or '')
            _INFO[tid] = {'artist': x.get('artist') or x.get('trackartist') or '', 'title': x.get('title') or '', 'album': x.get('album') or '', 'track': str(x.get('tracknum') or ''),
                          'year': y if y.isdigit() and 1900 < int(y) < 2100 else '', 'genre': x.get('genre') or '', 'tot': '%d:%02d:%02d' % (sec // 3600, sec // 60 % 60, sec % 60)}
            return
    except (ValueError, TypeError):
        pass
    _INFO[tid] = None


def np_info(url):
    """The Lyrion song the Roku is playing (from the address it reports), or None. The lookup runs in the background; until it is done this answers None."""
    import re
    import threading
    m = re.search(r'/music/(\d+)/download', str(url or ''))
    if not m:
        x = queued(url)                                 # a song from another media server: what it said about the song when it was queued
        if not x or not x.get('src'):
            return None
        sec = int(x.get('length') or 0)
        return {'artist': x.get('artist') or '', 'title': x.get('title') or '', 'album': x.get('album') or '', 'track': str(x.get('track') or ''),
                'year': str(x.get('year') or ''), 'genre': x.get('genre') or '', 'tot': '%d:%02d:%02d' % (sec // 3600, sec // 60 % 60, sec % 60) if sec else ''}
    tid = int(m.group(1))
    if tid not in _INFO:
        _INFO[tid] = False
        if len(_INFO) > 500:
            for k in list(_INFO)[:100]:
                _INFO.pop(k, None)
        threading.Thread(target=_fetch, args=(tid,), daemon=True).start()
    return _INFO.get(tid) or None


# ---------------------------------------------------------------- the queue, run by the app
# Two ways to play it. UPnP (preferred): the app plays a song with SetAVTransportURI and tells the Roku the next one with
# SetNextAVTransportURI, and the Roku moves on by itself when the song ends; the watcher only notices the change and tells it the
# song after that. Playlist file (fallback, used when UPnP fails): the Roku plays one song per playlist address, so the watcher
# starts the next song itself when one ends.

USE_UPNP = True
_DRV = {'gen': 0}
QUEUE['pos'] = 0
QUEUE['mode'] = 'pls'                       # how the song now playing was started: 'upnp' or 'pls'
QUEUE['next'] = None                        # the queue position the Roku has been told comes next (UPnP), or None


def _secs(t):
    try:
        h, m, s = (int(x) for x in str(t).strip().split(':'))
        return h * 3600 + m * 60 + s
    except ValueError:
        return -1


def _tell_next(pos):
    """UPnP: tell the Roku which song follows song `pos` (nothing to tell after the last). True if it took it."""
    import avt
    QUEUE['next'] = None
    if pos + 1 >= len(QUEUE['items']):
        return True
    try:
        avt.set_next(str(S.cfg['ip']), QUEUE['items'][pos + 1])
    except ValueError:
        return False
    QUEUE['next'] = pos + 1
    return True


def _upnp_start(pos):
    """Play song `pos` by UPnP and tell the Roku the one after. True once the Roku says it is playing."""
    import avt
    import musicsearch
    import rcp
    try:
        avt.play_now(str(S.cfg['ip']), QUEUE['items'][pos])
    except ValueError:
        return False
    for _ in range(12):
        time.sleep(1)
        try:
            st = musicsearch._run(['GetTransportState'], 10, rcp.RC_S)[0]
        except ValueError:
            continue
        if any(l.endswith((': Play', ': Buffering')) for l in st):
            S.station_name = ''
            S.stream_title = ''
            QUEUE['pos'] = pos
            QUEUE['mode'] = 'upnp'
            _save_q()
            _tell_next(pos)
            return True
    return False


def _play_at(pos):
    """Play song `pos` of the queue: by UPnP if the Roku takes it, otherwise by the playlist file. True if the Roku started it."""
    import musicsearch
    if USE_UPNP and _upnp_start(pos):
        return True
    QUEUE['mode'] = 'pls'
    QUEUE['next'] = None
    if not musicsearch._play_pls([], f'lyr/{pos}.pls'):
        return False
    QUEUE['pos'] = pos
    _save_q()
    return True


def _start_driver():
    import threading
    _DRV['gen'] += 1
    threading.Thread(target=_drive, args=(_DRV['gen'],), daemon=True, name='lyrion-drive').start()


def start():
    """Play song 0 of the queue and keep going through it. Returns True if the Roku started it."""
    _DRV['gen'] += 1                                          # an older watcher stops now
    if not _play_at(0):
        return False
    _start_driver()
    return True


def stop_driver():
    _DRV['gen'] += 1


def _drive(gen):
    import musicsearch
    import rcp
    stuck = 0
    last_el = -1
    stopped = 0                                               # polls in a row in which the Roku said it had stopped (UPnP mode)
    grace = 8                                                 # polls in which the Roku may still be switching to the song just started
    while _DRV['gen'] == gen:
        time.sleep(2)
        pos = QUEUE['pos']
        items = QUEUE['items']
        if pos >= len(items):
            return
        try:
            r = musicsearch._run(['GetTransportState', 'GetElapsedTime', 'GetCurrentSongInfo'], 15, rcp.RC_S)
        except ValueError:
            continue
        state = (r[0][0].split(': ', 1)[-1] if r[0] else '').strip()
        el = _secs(r[1][0].split(': ', 1)[-1]) if r[1] else -1
        cur = next((l.split(': ', 1)[-1] for l in r[2] if 'resource[0] url' in l), '')
        if _DRV['gen'] != gen:
            return
        want = items[pos]['length']
        upnp_next = QUEUE['mode'] == 'upnp' and QUEUE['next'] == pos + 1
        if upnp_next and cur and items[pos + 1]['url'] in cur:     # UPnP: the Roku moved on to the next song by itself
            pos += 1
            QUEUE['pos'] = pos
            _save_q()
            _tell_next(pos)
            stuck = stopped = 0
            last_el = -1
            grace = 8
            continue
        if upnp_next and state.startswith('Stop') and want and last_el >= want - 8:
            stopped += 1                                      # it stopped at the end instead of moving on: start the next song here
            if stopped >= 2:
                if not _play_at(pos + 1):
                    return
                stuck = stopped = 0
                last_el = -1
                grace = 8
            continue
        stopped = 0
        if items[pos]['url'] not in cur:                      # something else is playing now (the user chose it): leave it alone
            grace -= 1
            if grace < 0:
                return
            continue
        grace = 8
        if state.startswith('Stop'):
            return
        stuck = stuck + 1 if el == last_el else 0
        last_el = el
        if upnp_next:                                         # the Roku will move on by itself
            continue
        if want and el >= want - 1 or (el > 0 and stuck >= 3 and want and el >= want - 6):
            if pos + 1 >= len(items):
                return
            if not _play_at(pos + 1):
                return
            stuck = 0
            last_el = -1
            grace = 8


def skip(delta):
    """Move to the next (+1) or previous (-1) song of the queue and play it. The queue's watcher carries on from there."""
    items = QUEUE['items']
    if not items:
        raise ValueError('nothing is queued: play something from Lyrion first')
    pos = QUEUE['pos'] + int(delta)
    if pos < 0 or pos >= len(items):
        raise ValueError('that is the ' + ('first' if pos < 0 else 'last') + ' song in the queue')
    _DRV['gen'] += 1                                          # the watcher steps aside while the song changes
    if not _play_at(pos):
        raise ValueError('the Roku would not start it')
    _start_driver()
    return pos


def queue_state():
    import threading
    return {'active': any(t.name == 'lyrion-drive' and t.is_alive() for t in threading.enumerate()), 'pos': QUEUE['pos'], 'count': len(QUEUE['items']), 'now': (QUEUE['items'][QUEUE['pos']]['title'] if QUEUE['pos'] < len(QUEUE['items']) else ''), 'names': [x['title'] for x in QUEUE['items']],
            'mode': QUEUE['mode']}


def _qpath():
    return os.path.join(os.path.dirname(S.config_path), 'lyrion-queue.json')


def _save_q():
    try:
        save_json(_qpath(), {'items': QUEUE['items'], 'pos': QUEUE['pos'], 'mode': QUEUE['mode'], 'next': QUEUE['next'], 'at': time.time()})
    except OSError:
        pass


def resume():
    """After the app restarts: pick the queue up again, so the songs carry on. (If the Roku is not playing that song any more the watcher stops by itself.)"""
    try:
        with open(_qpath(), encoding='utf-8') as f:
            d = json.load(f)
    except (OSError, ValueError):
        return
    items = d.get('items') or []
    if not items or time.time() - float(d.get('at') or 0) > 6 * 3600 or not (0 <= int(d.get('pos') or 0) < len(items)):
        return
    QUEUE['items'] = items
    QUEUE['pos'] = int(d['pos'])
    QUEUE['mode'] = 'upnp' if d.get('mode') == 'upnp' else 'pls'
    QUEUE['next'] = d.get('next') if isinstance(d.get('next'), int) else None
    _start_driver()


# ---------------------------------------------------------------- cover art and a logo for the display

_URL = re.compile(r'^(https?://[^/]+)/music/(\d+)/download')


def is_url(url):
    return bool(_URL.match(str(url or '')))


def cover_bytes(url):
    """The cover picture Lyrion has for the song at this address (a small JPEG), or None."""
    m = _URL.match(str(url or ''))
    if not m:
        x = queued(url)
        art = str((x or {}).get('art') or '')
        if not art.startswith('http'):
            return None
        try:
            with urllib.request.urlopen(art, timeout=6) as r:
                if str(r.headers.get('Content-Type', '')).startswith('image/'):
                    return r.read(2_000_000)
        except (OSError, ValueError):
            pass
        return None
    try:
        with urllib.request.urlopen(f'{m.group(1)}/music/{m.group(2)}/cover_300x300_o', timeout=6) as r:
            if str(r.headers.get('Content-Type', '')).startswith('image/'):
                return r.read(2_000_000)
    except (OSError, ValueError):
        pass
    return None


_NAT = {'at': 0.0, 'busy': False, 'data': None, 'seen': 0.0}      # what Lyrion says the SoundBridge (as one of its players) is playing


def _native_fetch(roku_ip):
    """Ask Lyrion which of its players has this address, and what that player is playing. Read-only. Stores the answer in _NAT."""
    data = None
    try:
        pid = ''
        rows = _rpc('players', 0, 50, timeout=4).get('players_loop') or []
        for p in rows:
            if str(p.get('ip') or '').split(':')[0] == roku_ip:
                pid = str(p.get('playerid') or '')
                break
        if not pid:                                    # Lyrion in Docker (or behind NAT) sees another address: a player whose MAC is Roku's (00:0d:4b) is the SoundBridge
            roku = [p for p in rows if str(p.get('playerid') or '').lower().startswith('00:0d:4b') and p.get('connected', 1)]
            pid = str(roku[0].get('playerid') or '') if len(roku) == 1 else ''
        if pid:
            r = _rpc('status', '-', 1, 'tags:aAlKdoytgcrIuk', timeout=4, player=pid)
            mode = str(r.get('mode') or '')
            x = (r.get('playlist_loop') or [None])[0]
            if x and mode in ('play', 'pause'):
                ip, port = _addr()
                tid = int(x.get('id') or 0)
                sec = int(float(x.get('duration') or r.get('duration') or 0))
                y = str(x.get('year') or '')
                kind = str(x.get('type') or '').upper()
                rate = (re.search(r'\d+', str(x.get('bitrate') or '')) or [''])[0]
                sr = str(x.get('samplerate') or '')
                fmt = ' '.join(b for b in (kind, (str(int(sr) / 1000).rstrip('0').rstrip('.') + ' kHz') if sr.isdigit() and int(sr) > 1000 else '', (rate + ' kbps') if rate else '') if b)
                data = {'mode': mode, 'id': tid, 'url': f'http://{ip}:{port}/music/{tid}/download' if tid > 0 else '', 'player': pid,
                        'artist': x.get('artist') or x.get('trackartist') or '', 'title': x.get('title') or x.get('remote_title') or '', 'album': x.get('album') or '',
                        'track': str(x.get('tracknum') or ''), 'year': y if y.isdigit() and 1900 < int(y) < 2100 else '', 'genre': x.get('genre') or '',
                        'remote': bool(x.get('remote')) or tid <= 0, 'station': x.get('remote_title') or '', 'time': float(r.get('time') or 0), 'tot': sec,
                        'format': fmt, 'comment': str(x.get('comment') or ''), 'at': time.time()}
    except (ValueError, TypeError, OSError):
        data = None
    _NAT['data'] = data
    _NAT['at'] = time.time()
    _NAT['busy'] = False


def native_info(roku_ip):
    """What Lyrion says the Roku itself is playing, when the Roku has been set up as a Lyrion player (Change Library, then the server), or None.
    The Roku reports that to the app as an internet radio stream, so the title, cover and times come from here. The lookup runs in the
    background (at most every 3 seconds), so this answers at once with the last result; it stays quiet unless a Lyrion server is known."""
    import threading
    if not load()['server']:
        return None
    if not _NAT['busy'] and time.time() - _NAT['at'] > 3:
        _NAT['busy'] = True
        threading.Thread(target=_native_fetch, args=(str(roku_ip),), daemon=True).start()
    d = _NAT['data']
    if not d or time.time() - d['at'] > 12:
        return None
    d = dict(d)
    d['el'] = int(d['time'] + (time.time() - d['at'] if d['mode'] == 'play' else 0))
    if d['tot']:
        d['el'] = min(d['el'], d['tot'])
    return d


_LMSLOGO = {}


def lms_logo(h):
    """A simple LMS mark for the display, as ([rect commands], w, h): a ring around a bold L. Drawn here, not Lyrion's own logo."""
    if h not in _LMSLOGO:
        from PIL import Image, ImageDraw
        import images
        s = int(h)
        im = Image.new('L', (s, s), 0)
        d = ImageDraw.Draw(im)
        d.ellipse((0, 0, s - 1, s - 1), outline=255, width=max(1, s // 10))
        bw = max(2, round(s * 0.16))
        x0, x1, y0, y1 = s * 0.33, s * 0.69, s * 0.24, s * 0.76
        d.rectangle((x0, y0, x0 + bw - 1, y1), fill=255)
        d.rectangle((x0, y1 - bw + 1, x1, y1), fill=255)
        px = im.load()
        rects = images._rects([[1 if px[x, y] >= 128 else 0 for x in range(s)] for y in range(s)])
        _LMSLOGO[h] = ([f'rect {r[0]} {r[1]} {r[2]} {r[3]}' for r in rects], s, s)
    return _LMSLOGO[h]


_LOGO = {}


def logo(h):
    """A simple disc (rings and a hub), as ([rect commands], w, h) for the display, for songs Lyrion has no cover for. Drawn here, not Lyrion's own logo."""
    if h not in _LOGO:
        from PIL import Image, ImageDraw
        import images
        s = int(h)
        im = Image.new('L', (s, s), 0)
        d = ImageDraw.Draw(im)
        d.ellipse((0, 0, s - 1, s - 1), outline=255, width=max(1, s // 9))
        c, r = (s - 1) / 2, s * 0.24
        d.ellipse((c - r, c - r, c + r, c + r), outline=255, width=max(1, s // 14))
        q = max(1.0, s * 0.07)
        d.ellipse((c - q, c - q, c + q, c + q), fill=255)
        px = im.load()
        rects = images._rects([[1 if px[x, y] >= 128 else 0 for x in range(s)] for y in range(s)])
        _LOGO[h] = ([f'rect {r[0]} {r[1]} {r[2]} {r[3]}' for r in rects], s, s)
    return _LOGO[h]
