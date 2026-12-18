"""Other UPnP media servers (a NAS, for example) as a source for the Remote: browse them, search them and play from them.

  - Browsing uses the server's ContentDirectory (Browse). The Remote's buttons are the folders of the server's Music folder
    (on a Synology: By Album, By Artist, Playlist, By Genre ...).
  - Searching: many servers (the Synology among them) offer no search, so the app reads the server's "All music" list once
    (about 10 seconds for 40,000 songs) and searches that. It is kept in app_config/media-<id>.json and read again after a day.
  - Playing goes through the same queue as Lyrion (lyrion.QUEUE): by UPnP, the song now and the next one, so Next / Previous and
    the move to the next song work the same way. Only reads from the server."""
import html
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
from xml.sax.saxutils import escape

from util import S

CD = 'urn:schemas-upnp-org:service:ContentDirectory:1'
PAGE = 500
MAX_QUEUE = 300
SOUND_BASE = ''         # http://<this PC>:<port>/sound?u= (set by roku_ui at start-up): videos are played as their sound, converted by ffmpeg
_CTL = {}                                   # udn -> control URL
_IDX = {}                                   # udn -> {'rows': [...], 'at': time, 'busy': bool, 'done': n, 'total': n, 'error': ''}
_LOCK = threading.Lock()


def _server(src):
    """'upnp:<udn>' -> the found server {'udn', 'name', 'host', 'loc'}."""
    import sources
    udn = str(src or '').split(':', 1)[-1]
    for d in sources.servers(wait=True):
        if d['udn'] == udn:
            return d
    raise ValueError('that media server was not found on the network just now')


def _control(d):
    if d['udn'] in _CTL:
        return _CTL[d['udn']]
    x = urllib.request.urlopen(d['loc'], timeout=5).read(200000).decode('utf-8', 'replace')
    for svc in re.findall(r'<service>(.*?)</service>', x, re.S):
        if 'ContentDirectory' in svc:
            m = re.search(r'<controlURL>\s*(.*?)\s*</controlURL>', svc, re.S)
            if m:
                _CTL[d['udn']] = urllib.parse.urljoin(d['loc'], html.unescape(m.group(1)))
                return _CTL[d['udn']]
    raise ValueError('that server has no music listing (ContentDirectory)')


def _call(d, action, args, timeout=15):
    body = ''.join(f'<{k}>{escape(str(v))}</{k}>' for k, v in args)
    env = ('<?xml version="1.0" encoding="utf-8"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
           's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
           f'<u:{action} xmlns:u="{CD}">{body}</u:{action}></s:Body></s:Envelope>')
    req = urllib.request.Request(_control(d), env.encode('utf-8'), {'Content-Type': 'text/xml; charset="utf-8"', 'SOAPACTION': f'"{CD}#{action}"'})
    try:
        return urllib.request.urlopen(req, timeout=timeout).read().decode('utf-8', 'replace')
    except OSError as e:
        raise ValueError(f'{d["name"]} did not answer ({e})')


def _tag(x, t):
    m = re.search(rf'<{t}\b[^>]*>(.*?)</{t}>', x, re.S)
    return html.unescape(m.group(1)).strip() if m else ''


def _secs(t):
    m = re.match(r'^(\d+):(\d+):(\d+)', str(t or ''))
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) if m else 0


def _parse(didl):
    """DIDL-Lite -> (containers, tracks)."""
    conts, tracks = [], []
    for m in re.finditer(r'<container\b([^>]*)>(.*?)</container>', didl, re.S):
        cid = re.search(r'\bid="([^"]*)"', m.group(1))
        conts.append({'id': html.unescape(cid.group(1)) if cid else '', 'name': _tag(m.group(2), 'dc:title'), 'cls': _tag(m.group(2), 'upnp:class')})
    for m in re.finditer(r'<item\b([^>]*)>(.*?)</item>', didl, re.S):
        x = m.group(2)
        cls = _tag(x, 'upnp:class')
        if 'audioItem' not in cls and 'videoItem' not in cls:
            continue
        res = None                                          # the first copy that is not copy-protected (DTCP) and is not a picture
        for r in re.finditer(r'<res\b([^>]*)>(.*?)</res>', x, re.S):
            pinfo = (re.search(r'protocolInfo="([^"]*)"', r.group(1)) or [None, ''])[1]
            if pinfo.startswith('http-get:') and 'dtcp' not in pinfo.lower() and ':image/' not in pinfo:
                res = r
                break
        if not res:
            continue
        pi = re.search(r'protocolInfo="[^:]*:[^:]*:([^:"]*)', res.group(1))
        du = re.search(r'duration="([^"]*)"', res.group(1))
        iid = re.search(r'\bid="([^"]*)"', m.group(1))
        y = _tag(x, 'dc:date')[:4]
        mime = pi.group(1) if pi else 'audio/mpeg'
        sound = 'videoItem' in cls or mime.startswith('video/') or 'MPEG_TS' in res.group(1)       # a video, or sound in a TV-style MPEG-TS file: the Roku gets its sound as MP3
        title, album = _tag(x, 'dc:title') or 'Track', _tag(x, 'upnp:album')
        rec = re.match(r'^(.*?)_(\d{4})(\d\d)(\d\d)_(\d\d)(\d\d)$', title) if sound else None       # a Humax recording: "Programme_20241117_1919"
        if rec:
            title = re.sub(r'_ ', ': ', rec.group(1)).replace('_', ' ').strip() or 'Recording'
            album = album or time.strftime('Recorded %d %b %Y %H:%M', (int(rec.group(2)), int(rec.group(3)), int(rec.group(4)), int(rec.group(5)), int(rec.group(6)), 0, 0, 1, 0))
            y = rec.group(2)
        tracks.append({'id': html.unescape(iid.group(1)) if iid else '', 'title': title, 'artist': _tag(x, 'upnp:artist') or ('' if rec else _tag(x, 'dc:creator')),   # a recorder names itself as the creator
                       'albumArtist': _tag(x, 'upnp:albumArtist'), 'album': album, 'genre': _tag(x, 'upnp:genre'),
                       'track': _tag(x, 'upnp:originalTrackNumber'), 'year': y if y.isdigit() and 1900 < int(y) < 2100 else '',
                       'url': html.unescape(res.group(2)).strip(), 'mime': mime, 'length': _secs(du.group(1) if du else ''),
                       'art': _tag(x, 'upnp:albumArtURI') or html.unescape((re.search(r'<res\b[^>]*protocolInfo="http-get:[^"]*:image/[^"]*"[^>]*>(.*?)</res>', x, re.S) or [None, ''])[1]).strip(),
                       'sound': sound, 'video': 'videoItem' in cls})
    return conts, tracks


def browse_page(d, oid, start=0, count=200):
    """One Browse call -> (containers, tracks, total, entries read). Entries read counts what the server
    sent, videos and pictures included, so the next page starts after them (some servers, such as a Humax
    recorder, also send fewer than asked for)."""
    r = _call(d, 'Browse', [('ObjectID', oid), ('BrowseFlag', 'BrowseDirectChildren'), ('Filter', '*'), ('StartingIndex', int(start)), ('RequestedCount', int(count)), ('SortCriteria', '')])
    m = re.search(r'<Result>(.*?)</Result>', r, re.S)
    tot = re.search(r'<TotalMatches>(\d+)</TotalMatches>', r)
    ret = re.search(r'<NumberReturned>(\d+)</NumberReturned>', r)
    didl = html.unescape(m.group(1)) if m else ''
    conts, tracks = _parse(didl)
    got = int(ret.group(1)) if ret else len(re.findall(r'<(?:container|item)\b', didl))
    return conts, tracks, int(tot.group(1)) if tot else len(conts) + len(tracks), got


def browse_raw(d, oid, start=0, count=200):
    conts, tracks, tot, _got = browse_page(d, oid, start, count)
    return conts, tracks, tot


def _music(d):
    """The server's Music folder (or the top if it has none) -> (id, its folders)."""
    conts, _t, _n = browse_raw(d, '0', 0, 50)
    mu = next((c for c in conts if re.match(r'^(music|audio)$', c['name'], re.I)), None)
    if not mu:
        return '0', conts
    sub, _t, _n = browse_raw(d, mu['id'], 0, 50)
    return mu['id'], sub


def home(src):
    d = _server(src)
    _mid, cats = _music(d)
    cats = [c for c in cats if not re.search(r'radio|photo|video|picture', c['name'], re.I)]
    st = index_state(d)
    return {'name': d['name'], 'cats': [{'id': c['id'], 'name': c['name']} for c in cats], 'search': st}


def _row(t):
    return {'id': t['id'], 'name': t['title'], 'sub': ' · '.join(s for s in (t['artist'], t['album'], 'sound only' if t.get('video') else '') if s), 'kind': 'track', 'video': bool(t.get('video'))}


def browse(src, oid, start=0, q=''):
    """A folder's contents, 200 at a time; with q, only what matches q (the whole folder is read for that, up to 20,000 entries)."""
    d = _server(src)
    words = _norm(q).split()
    if words:
        conts, tracks, at, tot = [], [], 0, 1
        while at < tot and at < 20000:
            c, tr, tot, got = browse_page(d, oid, at, PAGE)
            if not got:
                break
            conts += [x for x in c if all(w in x['name'].lower() for w in words)]
            tracks += [x for x in tr if all(w in (x['title'] + ' ' + x['artist'] + ' ' + x['album']).lower() for w in words)]
            at += got
        conts, tracks = conts[:300], tracks[:300]
        items = [{'id': c['id'], 'name': c['name'], 'sub': '', 'kind': 'container'} for c in conts] + [_row(t) for t in tracks]
        return {'items': items, 'total': len(items), 'start': 0, 'tracks': 0, 'filtered': True}
    # read on until there is something to show (a recorder's folder can be page after page of videos,
    # which the Roku cannot play): at most 200 entries shown and 2,000 read per request
    conts, tracks, at, tot, t0 = [], [], int(start), int(start) + 1, time.time()
    while at < tot and len(conts) + len(tracks) < 200 and at - int(start) < 2000 and time.time() - t0 < 8:
        c, tr, tot, got = browse_page(d, oid, at, 200)
        if not got:
            break
        conts += c
        tracks += tr
        at += got
    items = [{'id': c['id'], 'name': c['name'], 'sub': '', 'kind': 'container'} for c in conts] + [_row(t) for t in tracks]
    return {'items': items, 'total': tot, 'start': int(start), 'next': min(at, tot), 'skipped': at - int(start) - len(items), 'tracks': len(tracks)}


# ---------------------------------------------------------------- the search index

def _ipath(udn):
    return os.path.join(os.path.dirname(S.config_path), 'media-' + re.sub(r'[^\w-]', '', udn)[:60] + '.json')


def index_state(d):
    ix = _IDX.get(d['udn'])
    if not ix:
        ix = _IDX[d['udn']] = {'rows': [], 'at': 0.0, 'busy': False, 'done': 0, 'total': 0, 'error': ''}
        try:
            with open(_ipath(d['udn']), encoding='utf-8') as f:
                j = json.load(f)
            ix.update(rows=j.get('rows') or [], at=float(j.get('at') or 0), total=len(j.get('rows') or []), done=len(j.get('rows') or []))
        except (OSError, ValueError):
            pass
    if not ix['busy'] and time.time() - ix['at'] > 86400:
        ix['busy'] = True
        threading.Thread(target=_build, args=(d,), daemon=True, name='media-index').start()
    return {'ready': bool(ix['rows']), 'busy': ix['busy'], 'done': ix['done'], 'total': ix['total'], 'error': ix['error'], 'count': len(ix['rows'])}


def _all_id(d):
    """The server's list of every song ("All music", "All tracks", ...), or None."""
    mid, cats = _music(d)
    c = next((c for c in cats if re.search(r'^all\b.*(music|tracks|songs|audio)|^(tracks|songs)$', c['name'], re.I)), None)
    return c['id'] if c else None


def _build(d):
    ix = _IDX[d['udn']]
    try:
        aid = _all_id(d)
        if not aid:
            ix.update(error='this server has no list of all its songs, so it cannot be searched (its folders can still be browsed)', at=time.time())
            return
        rows, start, tot = [], 0, 1
        while start < tot:
            _c, tracks, tot = browse_raw(d, aid, start, PAGE)
            if not tracks and not _c:
                break
            rows += [{k: t[k] for k in ('title', 'artist', 'albumArtist', 'album', 'track', 'year', 'genre', 'url', 'mime', 'length', 'art')} for t in tracks]
            start += PAGE
            ix.update(done=len(rows), total=tot)
        ix.update(rows=rows, at=time.time(), error='', done=len(rows), total=len(rows))
        tmp = _ipath(d['udn']) + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'at': ix['at'], 'name': d['name'], 'rows': rows}, f)
        os.replace(tmp, _ipath(d['udn']))
    except (ValueError, OSError) as e:
        ix.update(error=str(e), at=time.time() - 86400 + 300)          # try again in five minutes
    finally:
        ix['busy'] = False


def _norm(s):
    return re.sub(r'\s+', ' ', str(s or '').lower()).strip()


def search(src, q):
    """-> {'ready', ..., 'artists': [{'artist', 'tracks'}], 'albums': [{'artist', 'album'}], 'songs': [{'n', 'title', 'artist', 'album'}]}"""
    d = _server(src)
    st = index_state(d)
    rows = _IDX[d['udn']]['rows']
    out = dict(st, artists=[], albums=[], songs=[])
    words = _norm(q).split()
    if not rows or not words:
        return out
    arts, albs = {}, {}
    for n, r in enumerate(rows):
        a = r['artist'] or ''
        al = r['album'] or ''
        if a and all(w in a.lower() for w in words):
            arts[a] = arts.get(a, 0) + 1
        aa = r['albumArtist'] or a
        if al and all(w in (al + ' ' + aa).lower() for w in words):
            albs.setdefault((aa, al), n)
        if len(out['songs']) < 50 and all(w in (r['title'] + ' ' + a + ' ' + al).lower() for w in words):
            out['songs'].append({'n': n, 'title': r['title'], 'artist': a, 'album': al})
    out['artists'] = [{'artist': k, 'tracks': v} for k, v in sorted(arts.items(), key=lambda kv: -kv[1])[:20]]
    out['albums'] = [{'artist': k[0], 'album': k[1]} for k in sorted(albs, key=lambda k: (k[1].lower(), k[0].lower()))[:30]]
    return out


# ---------------------------------------------------------------- playing

def _tn(r):
    try:
        return int(str(r.get('track') or '0').split('/')[0])
    except ValueError:
        return 0


def tracks_for(src, kind, ident='', artist='', album=''):
    """The songs to queue: a folder's songs, one song (by folder id or index number), an artist's or an album's (from the index)."""
    d = _server(src)
    if kind == 'container':
        out, start, tot = [], 0, 1
        while start < tot and len(out) < MAX_QUEUE:
            _c, tr, tot = browse_raw(d, ident, start, PAGE)
            if not tr and not _c:
                break
            out += tr
            start += PAGE
        return out[:MAX_QUEUE]
    if kind == 'track':                                     # a song shown while browsing: its folder id
        r = _call(d, 'Browse', [('ObjectID', ident), ('BrowseFlag', 'BrowseMetadata'), ('Filter', '*'), ('StartingIndex', 0), ('RequestedCount', 1), ('SortCriteria', '')])
        m = re.search(r'<Result>(.*?)</Result>', r, re.S)
        return _parse(html.unescape(m.group(1)) if m else '')[1][:1]
    index_state(d)
    rows = _IDX[d['udn']]['rows']
    if kind == 'song':
        n = int(ident)
        return [rows[n]] if 0 <= n < len(rows) else []
    if kind == 'album':
        got = [r for r in rows if r['album'] == album and (r['albumArtist'] or r['artist']) == artist]
        return sorted(got, key=_tn)[:MAX_QUEUE]
    if kind == 'artist':
        got = [r for r in rows if r['artist'] == artist]
        return sorted(got, key=lambda r: (r['album'].lower(), _tn(r)))[:MAX_QUEUE]
    raise ValueError('unknown kind')


def play(src, kind, ident='', artist='', album=''):
    """Queue the songs and start them on the Roku (the Lyrion queue, by UPnP). Returns how many."""
    import lyrion
    rows = tracks_for(src, kind, ident, artist, album)
    if not rows:
        raise ValueError('no songs there')
    if any(r.get('sound') for r in rows) and not SOUND_BASE:
        raise ValueError('this PC has no network address the Roku can reach for the sound of videos (start the app with --lan)')
    lyrion.set_queue([{'url': SOUND_BASE + urllib.parse.quote(r['url'], safe='') if r.get('sound') else r['url'],
                       'title': r['title'], 'artist': r['artist'], 'album': r['album'], 'length': int(r.get('length') or 0),
                       'mime': 'audio/mpeg' if r.get('sound') else r.get('mime') or 'audio/mpeg', 'track': str(r.get('track') or ''), 'year': r.get('year') or '', 'genre': r.get('genre') or '',
                       'art': r.get('art') or '', 'src': str(src)} for r in rows])
    if not lyrion.start():
        raise ValueError('the Roku did not start playing: is it on, and can it reach the server?')
    return len(rows)
