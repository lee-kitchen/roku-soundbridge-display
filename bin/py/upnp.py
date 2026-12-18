"""A small UPnP / DLNA media server, so the SoundBridge can browse this app's own playlists (and a music folder) under Change Library.

  - SSDP (UDP 1900, multicast): announces the server and answers searches.
  - HTTP (default port 8091): the device description, the ContentDirectory / ConnectionManager services (SOAP),
    the audio files of the music folder (with Range support) and the stream relay for internet-radio items.
  - The playlists live in playlists.json in the app_config folder.

Tree shown to the Roku:   Playlists > <playlist> > items        Music folder > folders > files"""
import base64
import json
import mimetypes
import os
import random
import re
import socket
import struct
import threading
import time
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.sax.saxutils import escape

import proxy
try:
    import mutagen                                   # reads the artist / title / album tags of song files (optional)
except ImportError:
    mutagen = None
from util import CONF, DATA, S

PATH = os.path.join(CONF, 'playlists.json')
MCAST = '239.255.255.250'
DEV_TYPE = 'urn:schemas-upnp-org:device:MediaServer:1'
CD_TYPE = 'urn:schemas-upnp-org:service:ContentDirectory:1'
CM_TYPE = 'urn:schemas-upnp-org:service:ConnectionManager:1'
AUDIO = {'.mp3': 'audio/mpeg', '.m4a': 'audio/mp4', '.aac': 'audio/aac', '.wma': 'audio/x-ms-wma', '.wav': 'audio/wav',
         '.flac': 'audio/flac', '.ogg': 'audio/ogg', '.oga': 'audio/ogg', '.aif': 'audio/aiff', '.aiff': 'audio/aiff'}
MAX_LISTS, MAX_ITEMS = 100, 1000
SEARCH_TITLE = 'Search results'
LYRION_TITLE = 'Lyrion'
_SEARCH = {'items': []}                                   # the tracks of the last search the remote asked to play (not saved)


def lyrion_items():
    import lyrion
    return lyrion.QUEUE['items']


def _ly_item(i):
    x = lyrion_items()[i]
    return _item(f'ly:{i}', 'ly', x['title'], x['url'], x['mime'], 'object.item.audioItem.musicTrack', None, x['artist'], x['album'], {'length': x['length']})


def set_search(rels):
    _SEARCH['items'] = list(rels)

_lock = threading.RLock()
_doc = {}
_loaded = [False]
_run = {'on': False, 'stop': None, 'httpd': None, 'port': 0, 'ips': [], 'error': '', 'threads': []}


# ---------------------------------------------------------------- the stored playlists

def _default():
    return {'udn': str(uuid.uuid4()), 'name': 'Roku UI playlists', 'enabled': True, 'musicDir': '', 'updateId': 1, 'playlists': []}


_tag_cache = {}


def tags(path):
    """{'title','artist','album'} from a song file's own tags (empty strings when there are none)."""
    try:
        key = (path, os.path.getmtime(path))
    except OSError:
        return {'title': '', 'artist': '', 'album': '', 'track': '', 'genre': '', 'year': '', 'length': 0}
    if key in _tag_cache:
        return _tag_cache[key]
    out = {'title': '', 'artist': '', 'album': '', 'track': '', 'genre': '', 'year': '', 'length': 0}
    if mutagen:
        f = None
        try:
            f = mutagen.File(path, easy=True)
        except Exception:
            if path.lower().endswith('.mp3'):                       # an mp3 whose audio frames are odd can still have good ID3 tags
                try:
                    from mutagen.easyid3 import EasyID3
                    f = EasyID3(path)
                except Exception:
                    f = None
        if f is not None:
            for k, tk in (('title', 'title'), ('artist', 'artist'), ('album', 'album'), ('track', 'tracknumber'), ('genre', 'genre'), ('year', 'date')):
                try:
                    v = f.get(tk)
                except Exception:
                    v = None
                if v:
                    out[k] = ' '.join(str(v[0]).split())[:120]
            out['year'] = out['year'][:4]
            out['track'] = out['track'].split('/')[0].strip()
            try:
                out['length'] = int(getattr(f, 'info', None).length)
            except Exception:
                pass
    if len(_tag_cache) > 5000:
        _tag_cache.clear()
    _tag_cache[key] = out
    return out


def _clean_item(it):
    if not isinstance(it, dict):
        return None
    title = ' '.join(str(it.get('title') or '').split())[:120]
    if it.get('kind') == 'file':
        p = str(it.get('path') or '').replace('\\', '/').strip('/')
        if not p or '..' in p.split('/'):
            return None
        return {'kind': 'file', 'title': title or os.path.splitext(os.path.basename(p))[0], 'path': p, 'artist': ' '.join(str(it.get('artist') or '').split())[:120]}
    url = str(it.get('url') or '').strip()
    if not re.match(r'^https?://\S{4,2000}$', url):
        return None
    return {'kind': 'stream', 'title': title or url[:60], 'url': url, 'artist': ' '.join(str(it.get('artist') or '').split())[:120]}


def clean(d, old=None):
    """A stored document from whatever the page sent: only known fields, bounded sizes."""
    old = old or _default()
    out = {'udn': old['udn'], 'enabled': bool(d.get('enabled', old.get('enabled', True))), 'updateId': int(old.get('updateId') or 1) + 1,
           'announced': str(old.get('announced') or ''), 'oldNames': [str(x)[:60] for x in (old.get('oldNames') or [])][:5]}     # (kept by the app, not taken from the page)
    out['name'] = ' '.join(str(d.get('name') or old.get('name') or 'Roku UI playlists').split())[:60] or 'Roku UI playlists'
    md = str(d.get('musicDir') if 'musicDir' in d else old.get('musicDir') or '').strip()
    if md and not os.path.isdir(md) and os.path.isdir('/music') and re.match(r'^/(volume\d*|mnt|share|srv|data)/', md):
        md = '/music'                                  # a NAS path typed into the Docker copy: use the folder mounted at /music instead
    out['musicDir'] = md[:500]
    pls, seen = [], set()
    for pl in (d.get('playlists') or [])[:MAX_LISTS]:
        if not isinstance(pl, dict):
            continue
        name = ' '.join(str(pl.get('name') or '').split())[:80]
        if not name:
            continue
        pid = re.sub(r'[^a-z0-9]', '', str(pl.get('id') or '').lower())[:12]
        while not pid or pid in seen:
            pid = uuid.uuid4().hex[:8]
        seen.add(pid)
        items = [x for x in (_clean_item(i) for i in (pl.get('items') or [])[:MAX_ITEMS]) if x]
        pls.append({'id': pid, 'name': name, 'items': items})
    out['playlists'] = pls
    return out


def load():
    with _lock:
        if not _loaded[0]:
            _loaded[0] = True
            try:
                with open(PATH, encoding='utf-8') as f:
                    d = json.load(f)
                base = _default()
                base['udn'] = str(d.get('udn') or base['udn'])
                base['announced'] = str(d.get('announced') or '')
                base['oldNames'] = d.get('oldNames') or []
                _doc.update(clean(d, base))
                _doc['updateId'] = int(d.get('updateId') or 1)
            except (OSError, ValueError):
                _doc.update(_default())
                _save()
        return _doc


def _save():
    try:
        tmp = PATH + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(_doc, f, indent=1)
        os.replace(tmp, PATH)
    except OSError:
        pass


def get():
    with _lock:
        return json.loads(json.dumps(load()))


def put(d):
    """Replace the playlists (from the page) and tell the Roku the library changed; start or stop the server to match 'enabled'."""
    with _lock:
        load()
        new = clean(d if isinstance(d, dict) else {}, _doc)
        _doc.clear()
        _doc.update(new)
        _save()
    if _doc['enabled'] and not _run['on'] and _run['port']:
        start(_run['port'])
    elif not _doc['enabled'] and _run['on']:
        stop()
    return get()


# ---------------------------------------------------------------- the music folder

def _root():
    md = load().get('musicDir') or ''
    return os.path.realpath(md) if md and os.path.isdir(md) else ''


def _safe(rel):
    root = _root()
    if not root:
        return None
    p = os.path.realpath(os.path.join(root, rel.replace('/', os.sep)))
    return p if p == root or p.startswith(root + os.sep) else None


def list_dir(rel=''):
    """Folders and audio files directly inside rel (for the page's file picker)."""
    p = _safe(rel or '')
    if p is None or not os.path.isdir(p):
        raise ValueError('The music folder is not set, or cannot be found from this app' if not _root() else 'No such folder')
    dirs, files = [], []
    try:
        for n in sorted(os.listdir(p), key=str.lower):
            if n.startswith('.'):
                continue
            fp = os.path.join(p, n)
            if os.path.isdir(fp):
                dirs.append(n)
            elif os.path.splitext(n)[1].lower() in AUDIO:
                files.append(n)
    except OSError as e:
        raise ValueError(str(e))
    return {'path': (rel or '').strip('/'), 'dirs': dirs, 'files': files, 'tags': {n: tags(os.path.join(p, n)) for n in files[:300]}}


def _b64(s):
    return base64.urlsafe_b64encode(s.encode('utf-8')).decode().rstrip('=')


def _unb64(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4)).decode('utf-8')


def cover_bytes(url):
    """The cover picture of a song this server is serving (its address is the url): the picture in the file's tags, else folder.jpg and the like."""
    import lyrion
    if lyrion.is_song(url):                                                     # a song from the Lyrion page: Lyrion has the cover
        return lyrion.cover_bytes(url)
    m = re.search(r'/f/([A-Za-z0-9_\-]+)\.\w+$', str(url).split('?')[0])
    if not m:
        return None
    try:
        p = _safe(_unb64(m.group(1)))
    except ValueError:
        return None
    if not p or not os.path.isfile(p):
        return None
    if mutagen:
        try:
            f = mutagen.File(p)
            if f is not None:
                if getattr(f, 'pictures', None):                                   # FLAC / Ogg
                    return f.pictures[0].data
                tg = getattr(f, 'tags', None)
                if tg is not None:
                    if hasattr(tg, 'getall') and tg.getall('APIC'):                  # MP3
                        return tg.getall('APIC')[0].data
                    if 'covr' in tg and tg['covr']:                                  # M4A
                        return bytes(tg['covr'][0])
        except Exception:
            pass
        if p.lower().endswith('.mp3'):                                           # an mp3 with odd audio frames can still carry a good picture
            try:
                from mutagen.id3 import ID3
                pics = ID3(p).getall('APIC')
                if pics:
                    return pics[0].data
            except Exception:
                pass
    d = os.path.dirname(p)
    for n in ('cover.jpg', 'folder.jpg', 'front.jpg', 'albumart.jpg', 'cover.png', 'folder.png', 'Cover.jpg', 'Folder.jpg'):
        fp = os.path.join(d, n)
        if os.path.isfile(fp):
            try:
                with open(fp, 'rb') as fh:
                    return fh.read()
            except OSError:
                return None
    return None


# ---------------------------------------------------------------- DIDL-Lite (what the Roku lists)

DIDL_HEAD = ('<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" xmlns:dc="http://purl.org/dc/elements/1.1/" '
             'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/" xmlns:dlna="urn:schemas-dlna-org:metadata-1-0/">')


def _container(oid, parent, title, count, cls='object.container'):
    return (f'<container id="{escape(oid)}" parentID="{escape(parent)}" restricted="1" childCount="{count}">'
            f'<dc:title>{escape(title)}</dc:title><upnp:class>{cls}</upnp:class></container>')


def _item(oid, parent, title, url, mime, cls, size=None, artist='', album='', tg=None):
    sz = f' size="{size}"' if size is not None else ''
    tg = tg or {}
    if tg.get('length'):
        sz += ' duration="%d:%02d:%02d"' % (tg['length'] // 3600, tg['length'] // 60 % 60, tg['length'] % 60)
    meta = ''
    if artist:
        meta += f'<upnp:artist>{escape(artist)}</upnp:artist><dc:creator>{escape(artist)}</dc:creator>'
    if album:
        meta += f'<upnp:album>{escape(album)}</upnp:album>'
    if tg.get('track', '').isdigit():
        meta += f'<upnp:originalTrackNumber>{int(tg["track"])}</upnp:originalTrackNumber>'
    if tg.get('genre'):
        meta += f'<upnp:genre>{escape(tg["genre"])}</upnp:genre>'
    if tg.get('year'):
        meta += f'<dc:date>{escape(tg["year"])}</dc:date>'
    return (f'<item id="{escape(oid)}" parentID="{escape(parent)}" restricted="1"><dc:title>{escape(title)}</dc:title>{meta}'
            f'<upnp:class>{cls}</upnp:class><res protocolInfo="http-get:*:{mime}:*"{sz}>{escape(url)}</res></item>')


def _fs_children(rel):
    p = _safe(rel)
    if p is None or not os.path.isdir(p):
        return []
    out = []
    try:
        names = sorted(os.listdir(p), key=str.lower)
    except OSError:
        return []
    dirs = [n for n in names if not n.startswith('.') and os.path.isdir(os.path.join(p, n))]
    files = [n for n in names if not n.startswith('.') and os.path.splitext(n)[1].lower() in AUDIO and os.path.isfile(os.path.join(p, n))]
    for n in dirs:
        out.append(('d', (rel + '/' + n).strip('/'), n))
    for n in files:
        out.append(('f', (rel + '/' + n).strip('/'), n))
    return out


def _count_dir(rel):
    return len(_fs_children(rel))


def _file_url(base, rel):
    return f'{base}/f/{_b64(rel)}{os.path.splitext(rel)[1].lower()}'


def _plist(pid):
    return next((p for p in load()['playlists'] if p['id'] == pid), None)


def _meta(oid, base):
    """DIDL for one object (BrowseMetadata) or None."""
    d = load()
    if oid == '0':
        return _container('0', '-1', d['name'], 3 if _root() else 1)
    if oid == 'pl':
        return _container('pl', '0', 'Playlists', len(d['playlists']))
    if oid == 'fs' and _root():
        return _container('fs', '0', 'Music folder', _count_dir(''))
    if oid.startswith('sr:') and _root():
        try:
            return _sr_item(int(oid[3:]), base)
        except (ValueError, IndexError):
            return None
    if oid == 'sr' and _root():
        return _container('sr', '0', SEARCH_TITLE, len(_SEARCH['items']))
    if oid == 'ly':
        return _container('ly', '0', LYRION_TITLE, len(lyrion_items()))
    if oid.startswith('ly:') and oid[3:].isdigit() and int(oid[3:]) < len(lyrion_items()):
        return _ly_item(int(oid[3:]))
    if oid.startswith('pl:'):
        parts = oid.split(':')
        pl = _plist(parts[1])
        if not pl:
            return None
        if len(parts) == 2:
            return _container(oid, 'pl', pl['name'], len(pl['items']), 'object.container.playlistContainer')
        try:
            return _pl_item(pl, int(parts[2]), base)
        except (ValueError, IndexError):
            return None
    if oid.startswith('fs:'):
        try:
            rel = _unb64(oid[3:])
        except ValueError:
            return None
        p = _safe(rel)
        if p is None:
            return None
        par = 'fs' if '/' not in rel else 'fs:' + _b64(rel.rsplit('/', 1)[0])
        if os.path.isdir(p):
            return _container(oid, par, rel.rsplit('/', 1)[-1], _count_dir(rel), 'object.container.storageFolder')
        if os.path.isfile(p):
            return _fs_item(rel, par, base)
    return None


def _pl_item(pl, i, base):
    it = pl['items'][i]
    oid = f"pl:{pl['id']}:{i}"
    if it['kind'] == 'file':
        p = _safe(it['path'])
        if p is None or not os.path.isfile(p):
            return _item(oid, 'pl:' + pl['id'], it['title'] + ' (missing)', base + '/missing', 'audio/mpeg', 'object.item.audioItem.musicTrack')
        tg = tags(p)
        title = tg['title'] if tg['title'] and it['title'] == os.path.splitext(os.path.basename(p))[0] else it['title']       # an untouched filename title gives way to the song's own title
        return _item(oid, 'pl:' + pl['id'], title, _file_url(base, it['path']), AUDIO.get(os.path.splitext(p)[1].lower(), 'audio/mpeg'),
                     'object.item.audioItem.musicTrack', os.path.getsize(p), it.get('artist') or tg['artist'], tg['album'], tg)
    return _item(oid, 'pl:' + pl['id'], it['title'], f"{base}/s/{pl['id']}/{i}", 'audio/mpeg', 'object.item.audioItem.audioBroadcast', None, it.get('artist') or '')


NL = chr(10)


def search_pls(base):
    """The "Search results" as a PLS file: the Roku's "play this address" (PlayStation) plays it straight through, with no media server connection to open first."""
    rows = []
    for rel in _SEARCH['items']:
        p = _safe(rel)
        if p is None or not os.path.isfile(p):
            continue
        tg = tags(p)
        title = tg['title'] or os.path.splitext(os.path.basename(p))[0]
        rows.append((_file_url(base, rel), (tg['artist'] + ' - ' if tg['artist'] else '') + title))
    out = ['[playlist]', f'NumberOfEntries={len(rows)}']
    for n, (u, t) in enumerate(rows, 1):
        out += [f'File{n}={u}', 'Title%d=%s' % (n, ' '.join(str(t).split())), f'Length{n}=-1']
    out.append('Version=2')
    return NL.join(out) + NL


def base_for(peer):
    """This app's media server address as seen from the device at `peer` (the Roku)."""
    return f'http://{_local_ip_for(peer)}:{_run["port"]}'


def pls(pid, base):
    """The playlist as a PLS file (every song or station in it, in order)."""
    pl = _plist(pid)
    if not pl:
        return NL.join(['[playlist]', 'NumberOfEntries=0', 'Version=2', ''])
    rows = []
    for i, it in enumerate(pl['items']):
        if it['kind'] == 'file':
            p = _safe(it['path'])
            if p is None or not os.path.isfile(p):
                continue                                                  # a missing file is left out rather than stopping the playlist
            tg = tags(p)
            title = tg['title'] if tg['title'] and it['title'] == os.path.splitext(os.path.basename(p))[0] else it['title']
            who = it.get('artist') or tg['artist']
            rows.append((_file_url(base, it['path']), (who + ' - ' if who else '') + title))
        else:
            rows.append((f"{base}/s/{pl['id']}/{i}", it['title']))
    out = ['[playlist]', f'NumberOfEntries={len(rows)}']
    for n, (u, t) in enumerate(rows, 1):
        out += [f'File{n}={u}', 'Title%d=%s' % (n, ' '.join(str(t).split())), f'Length{n}=-1']
    out.append('Version=2')
    return NL.join(out) + NL


def _sr_item(i, base):
    """A search result under a short id: the Roku refuses the long ids that a deep path makes."""
    d = _fs_item(_SEARCH['items'][i], 'sr', base)
    return d.replace('id="fs:' + _b64(_SEARCH['items'][i]) + '"', f'id="sr:{i}"', 1)


def _fs_item(rel, parent, base):
    p = _safe(rel)
    ext = os.path.splitext(rel)[1].lower()
    tg = tags(p) if p else {'title': '', 'artist': '', 'album': '', 'track': '', 'genre': '', 'year': '', 'length': 0}
    return _item('fs:' + _b64(rel), parent, tg['title'] or os.path.splitext(rel.rsplit('/', 1)[-1])[0], _file_url(base, rel), AUDIO.get(ext, 'audio/mpeg'),
                 'object.item.audioItem.musicTrack', os.path.getsize(p) if p and os.path.isfile(p) else None, tg['artist'], tg['album'], tg)


def _children(oid, base):
    """The DIDL fragments for everything directly inside a container; None if there is no such container."""
    d = load()
    if oid == '0':
        out = [_container('pl', '0', 'Playlists', len(d['playlists']))]
        if lyrion_items():
            out.append(_container('ly', '0', LYRION_TITLE, len(lyrion_items())))
        if _root():
            out.append(_container('fs', '0', 'Music folder', _count_dir('')))
            out.append(_container('sr', '0', SEARCH_TITLE, len(_SEARCH['items'])))
        return out
    if oid == 'sr':
        return [_sr_item(i, base) for i in range(len(_SEARCH['items']))]
    if oid == 'ly':
        return [_ly_item(i) for i in range(len(lyrion_items()))]
    if oid == 'pl':
        return [_container('pl:' + p['id'], 'pl', p['name'], len(p['items']), 'object.container.playlistContainer') for p in d['playlists']]
    if oid.startswith('pl:') and oid.count(':') == 1:
        pl = _plist(oid.split(':')[1])
        return None if not pl else [_pl_item(pl, i, base) for i in range(len(pl['items']))]
    if oid == 'fs' or oid.startswith('fs:'):
        try:
            rel = '' if oid == 'fs' else _unb64(oid[3:])
        except ValueError:
            return None
        p = _safe(rel)
        if p is None or not os.path.isdir(p):
            return None
        par = oid
        out = []
        for kind, r, n in _fs_children(rel):
            if kind == 'd':
                out.append(_container('fs:' + _b64(r), par, n, _count_dir(r), 'object.container.storageFolder'))
            else:
                out.append(_fs_item(r, par, base))
        return out
    return None


# ---------------------------------------------------------------- device and service descriptions

def _arg(name, direction, var):
    return f'<argument><name>{name}</name><direction>{direction}</direction><relatedStateVariable>{var}</relatedStateVariable></argument>'


def _scpd(actions, variables):
    a = ''.join(f'<action><name>{n}</name><argumentList>{"".join(_arg(*g) for g in args)}</argumentList></action>' for n, args in actions)
    v = ''.join(f'<stateVariable sendEvents="{ev}"><name>{n}</name><dataType>{t}</dataType>'
                + (''.join(['<allowedValueList>'] + [f'<allowedValue>{x}</allowedValue>' for x in vals] + ['</allowedValueList>']) if vals else '')
                + '</stateVariable>' for n, t, ev, vals in variables)
    return ('<?xml version="1.0"?><scpd xmlns="urn:schemas-upnp-org:service-1-0"><specVersion><major>1</major><minor>0</minor></specVersion>'
            f'<actionList>{a}</actionList><serviceStateTable>{v}</serviceStateTable></scpd>')


def cd_scpd():
    return _scpd([
        ('GetSearchCapabilities', [('SearchCaps', 'out', 'SearchCapabilities')]),
        ('GetSortCapabilities', [('SortCaps', 'out', 'SortCapabilities')]),
        ('GetSystemUpdateID', [('Id', 'out', 'SystemUpdateID')]),
        ('Browse', [('ObjectID', 'in', 'A_ARG_TYPE_ObjectID'), ('BrowseFlag', 'in', 'A_ARG_TYPE_BrowseFlag'), ('Filter', 'in', 'A_ARG_TYPE_Filter'),
                    ('StartingIndex', 'in', 'A_ARG_TYPE_Index'), ('RequestedCount', 'in', 'A_ARG_TYPE_Count'), ('SortCriteria', 'in', 'A_ARG_TYPE_SortCriteria'),
                    ('Result', 'out', 'A_ARG_TYPE_Result'), ('NumberReturned', 'out', 'A_ARG_TYPE_Count'), ('TotalMatches', 'out', 'A_ARG_TYPE_Count'),
                    ('UpdateID', 'out', 'A_ARG_TYPE_UpdateID')]),
        ('Search', [('ContainerID', 'in', 'A_ARG_TYPE_ObjectID'), ('SearchCriteria', 'in', 'A_ARG_TYPE_SearchCriteria'), ('Filter', 'in', 'A_ARG_TYPE_Filter'),
                    ('StartingIndex', 'in', 'A_ARG_TYPE_Index'), ('RequestedCount', 'in', 'A_ARG_TYPE_Count'), ('SortCriteria', 'in', 'A_ARG_TYPE_SortCriteria'),
                    ('Result', 'out', 'A_ARG_TYPE_Result'), ('NumberReturned', 'out', 'A_ARG_TYPE_Count'), ('TotalMatches', 'out', 'A_ARG_TYPE_Count'),
                    ('UpdateID', 'out', 'A_ARG_TYPE_UpdateID')]),
    ], [
        ('A_ARG_TYPE_ObjectID', 'string', 'no', None), ('A_ARG_TYPE_Result', 'string', 'no', None), ('A_ARG_TYPE_SearchCriteria', 'string', 'no', None),
        ('A_ARG_TYPE_BrowseFlag', 'string', 'no', ['BrowseMetadata', 'BrowseDirectChildren']), ('A_ARG_TYPE_Filter', 'string', 'no', None),
        ('A_ARG_TYPE_SortCriteria', 'string', 'no', None), ('A_ARG_TYPE_Index', 'ui4', 'no', None), ('A_ARG_TYPE_Count', 'ui4', 'no', None),
        ('A_ARG_TYPE_UpdateID', 'ui4', 'no', None), ('SearchCapabilities', 'string', 'no', None), ('SortCapabilities', 'string', 'no', None),
        ('SystemUpdateID', 'ui4', 'yes', None)])


def cm_scpd():
    return _scpd([
        ('GetProtocolInfo', [('Source', 'out', 'SourceProtocolInfo'), ('Sink', 'out', 'SinkProtocolInfo')]),
        ('GetCurrentConnectionIDs', [('ConnectionIDs', 'out', 'CurrentConnectionIDs')]),
        ('GetCurrentConnectionInfo', [('ConnectionID', 'in', 'A_ARG_TYPE_ConnectionID'), ('RcsID', 'out', 'A_ARG_TYPE_RcsID'),
                                      ('AVTransportID', 'out', 'A_ARG_TYPE_AVTransportID'), ('ProtocolInfo', 'out', 'A_ARG_TYPE_ProtocolInfo'),
                                      ('PeerConnectionManager', 'out', 'A_ARG_TYPE_ConnectionManager'), ('PeerConnectionID', 'out', 'A_ARG_TYPE_ConnectionID'),
                                      ('Direction', 'out', 'A_ARG_TYPE_Direction'), ('Status', 'out', 'A_ARG_TYPE_ConnectionStatus')]),
    ], [
        ('SourceProtocolInfo', 'string', 'yes', None), ('SinkProtocolInfo', 'string', 'yes', None), ('CurrentConnectionIDs', 'string', 'yes', None),
        ('A_ARG_TYPE_ConnectionStatus', 'string', 'no', ['OK', 'ContentFormatMismatch', 'InsufficientBandwidth', 'UnreliableChannel', 'Unknown']),
        ('A_ARG_TYPE_ConnectionManager', 'string', 'no', None), ('A_ARG_TYPE_Direction', 'string', 'no', ['Input', 'Output']),
        ('A_ARG_TYPE_ProtocolInfo', 'string', 'no', None), ('A_ARG_TYPE_ConnectionID', 'i4', 'no', None), ('A_ARG_TYPE_AVTransportID', 'i4', 'no', None),
        ('A_ARG_TYPE_RcsID', 'i4', 'no', None)])


def description(base):
    d = load()
    return ('<?xml version="1.0"?><root xmlns="urn:schemas-upnp-org:device-1-0" xmlns:dlna="urn:schemas-dlna-org:device-1-0">'
            '<specVersion><major>1</major><minor>0</minor></specVersion>'
            f'<URLBase>{escape(base)}/</URLBase><device><deviceType>{DEV_TYPE}</deviceType>'
            f'<friendlyName>{escape(d["name"])}</friendlyName><manufacturer>Roku UI</manufacturer><modelName>Roku UI playlists</modelName>'
            f'<modelDescription>Playlists and music folder for the SoundBridge</modelDescription><modelNumber>1</modelNumber>'
            f'<UDN>uuid:{d["udn"]}</UDN><dlna:X_DLNADOC>DMS-1.50</dlna:X_DLNADOC><serviceList>'
            f'<service><serviceType>{CD_TYPE}</serviceType><serviceId>urn:upnp-org:serviceId:ContentDirectory</serviceId>'
            '<SCPDURL>/cd.xml</SCPDURL><controlURL>/cd/ctl</controlURL><eventSubURL>/cd/evt</eventSubURL></service>'
            f'<service><serviceType>{CM_TYPE}</serviceType><serviceId>urn:upnp-org:serviceId:ConnectionManager</serviceId>'
            '<SCPDURL>/cm.xml</SCPDURL><controlURL>/cm/ctl</controlURL><eventSubURL>/cm/evt</eventSubURL></service>'
            '</serviceList></device></root>')


# ---------------------------------------------------------------- SOAP actions

class SoapError(Exception):
    def __init__(self, code, text):
        Exception.__init__(self, text)
        self.code, self.text = code, text


def _soap(svc, action, pairs):
    body = ''.join(f'<{k}>{v}</{k}>' for k, v in pairs)
    return ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
            f'<u:{action}Response xmlns:u="{svc}">{body}</u:{action}Response></s:Body></s:Envelope>')


def _soap_fault(code, text):
    return ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><s:Fault><faultcode>s:Client</faultcode>'
            '<faultstring>UPnPError</faultstring><detail><UPnPError xmlns="urn:schemas-upnp-org:control-1-0">'
            f'<errorCode>{code}</errorCode><errorDescription>{escape(text)}</errorDescription></UPnPError></detail></s:Fault></s:Body></s:Envelope>')


def _args(body):
    from xml.etree import ElementTree as ET
    root = ET.fromstring(body)
    for el in root.iter():
        tag = el.tag.rsplit('}', 1)[-1]
        if el.tag.startswith('{http://schemas.xmlsoap.org/soap/envelope/}') and tag == 'Body':
            for act in el:
                return act.tag.rsplit('}', 1)[-1], {c.tag.rsplit('}', 1)[-1]: (c.text or '') for c in act}
    raise SoapError(401, 'Invalid Action')


def _toint(v, default=0):
    try:
        return max(0, int(v))
    except (TypeError, ValueError):
        return default


def cd_action(action, a, base):
    d = load()
    if action == 'GetSearchCapabilities':
        return _soap(CD_TYPE, action, [('SearchCaps', '')])
    if action == 'GetSortCapabilities':
        return _soap(CD_TYPE, action, [('SortCaps', '')])
    if action == 'GetSystemUpdateID':
        return _soap(CD_TYPE, action, [('Id', d['updateId'])])
    if action == 'Search':                                        # not offered: an empty answer keeps clients that try it happy
        return _soap(CD_TYPE, action, [('Result', escape(DIDL_HEAD + '</DIDL-Lite>')), ('NumberReturned', 0), ('TotalMatches', 0), ('UpdateID', d['updateId'])])
    if action == 'Browse':
        oid = a.get('ObjectID', '0') or '0'
        if a.get('BrowseFlag') == 'BrowseMetadata':
            m = _meta(oid, base)
            if m is None:
                raise SoapError(701, 'No such object')
            frag, total = [m], 1
        else:
            ch = _children(oid, base)
            if ch is None:
                raise SoapError(701, 'No such object')
            total = len(ch)
            start, cnt = _toint(a.get('StartingIndex')), _toint(a.get('RequestedCount'))
            frag = ch[start:start + cnt] if cnt else ch[start:]
        return _soap(CD_TYPE, action, [('Result', escape(DIDL_HEAD + ''.join(frag) + '</DIDL-Lite>')), ('NumberReturned', len(frag)),
                                       ('TotalMatches', total), ('UpdateID', d['updateId'])])
    raise SoapError(401, 'Invalid Action')


def cm_action(action, a, base):
    if action == 'GetProtocolInfo':
        src = ','.join(f'http-get:*:{m}:*' for m in sorted(set(AUDIO.values())))
        return _soap(CM_TYPE, action, [('Source', src), ('Sink', '')])
    if action == 'GetCurrentConnectionIDs':
        return _soap(CM_TYPE, action, [('ConnectionIDs', '0')])
    if action == 'GetCurrentConnectionInfo':
        return _soap(CM_TYPE, action, [('RcsID', -1), ('AVTransportID', -1), ('ProtocolInfo', ''), ('PeerConnectionManager', ''),
                                       ('PeerConnectionID', -1), ('Direction', 'Output'), ('Status', 'OK')])
    raise SoapError(401, 'Invalid Action')


# ---------------------------------------------------------------- the HTTP side

def _private(addr):
    import ipaddress
    try:
        ip = ipaddress.ip_address(addr.split('%')[0])
    except ValueError:
        return False
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_loopback or ip.is_private


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'RokuUI-UPnP/1.0 UPnP/1.0'

    def log_message(self, fmt, *args):
        pass

    def _base(self):
        h = self.headers.get('Host') or ''
        return 'http://' + (h if h else f'{_local_ip_for(self.client_address[0])}:{_run["port"]}')

    def _send(self, body, ctype='text/xml; charset="utf-8"', code=200, extra=None, head_only=False):
        b = body if isinstance(body, bytes) else body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(b)))
        self.send_header('EXT', '')
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if not head_only:
            self.wfile.write(b)

    def do_HEAD(self):
        self.do_GET(True)

    def do_GET(self, head_only=False):
        if not _private(self.client_address[0]):
            self.send_response(403)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        p = urllib.parse.urlparse(self.path).path
        try:
            if p == '/desc.xml':
                self._send(description(self._base()), head_only=head_only)
            elif p == '/cd.xml':
                self._send(cd_scpd(), head_only=head_only)
            elif p == '/cm.xml':
                self._send(cm_scpd(), head_only=head_only)
            elif p.startswith('/f/'):
                self._file(p[3:], head_only)
            elif p.startswith('/s/'):
                self._stream(p[3:], head_only)
            elif p.startswith('/lyr/') and p.endswith('.pls') and p[5:-4].isdigit():       # one Lyrion song as a playlist file
                import lyrion
                self._send(lyrion.pls(int(p[5:-4])), 'audio/x-scpls', head_only=head_only)
            elif p == '/lyr.pls':                                       # the Lyrion tracks chosen on the Lyrion page, as a playlist
                import lyrion
                self._send(lyrion.pls(), 'audio/x-scpls', head_only=head_only)
            elif p == '/sr.pls':                                       # the current search results as a playlist
                self._send(search_pls(self._base()), 'audio/x-scpls', head_only=head_only)
            elif p.startswith('/pl/') and p.endswith('.pls'):           # a playlist as a .pls file: the Roku's "play this address" (PlayStation) plays it straight through
                self._send(pls(p[4:-4], self._base()), 'audio/x-scpls', head_only=head_only)
            else:
                self._send('Not found', 'text/plain', 404, head_only=head_only)
        except (OSError, ValueError):
            pass

    def do_POST(self):
        if not _private(self.client_address[0]):
            self.send_response(403)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        n = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(n) if n else b''
        p = self.path.split('?')[0]
        try:
            action, args = _args(raw)
            if p == '/cd/ctl':
                self._send(cd_action(action, args, self._base()))
            elif p == '/cm/ctl':
                self._send(cm_action(action, args, self._base()))
            else:
                self._send('Not found', 'text/plain', 404)
        except SoapError as e:
            self._send(_soap_fault(e.code, e.text), code=500)
        except Exception:
            self._send(_soap_fault(501, 'Action failed'), code=500)

    def do_SUBSCRIBE(self):                                       # events are accepted but never sent (the library is re-read on every Browse)
        self.rfile.read(int(self.headers.get('Content-Length') or 0))
        self._send('', 'text/plain', 200, {'SID': 'uuid:' + str(uuid.uuid4()), 'TIMEOUT': 'Second-1800'})

    def do_UNSUBSCRIBE(self):
        self._send('', 'text/plain', 200)

    def _file(self, name, head_only):
        rel = _unb64(os.path.splitext(name)[0])
        p = _safe(rel)
        if p is None or not os.path.isfile(p):
            self._send('Not found', 'text/plain', 404, head_only=head_only)
            return
        size = os.path.getsize(p)
        ctype = AUDIO.get(os.path.splitext(p)[1].lower()) or mimetypes.guess_type(p)[0] or 'application/octet-stream'
        a, b, code = 0, size - 1, 200
        m = re.match(r'^bytes=(\d*)-(\d*)$', (self.headers.get('Range') or '').strip())
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                a = int(m.group(1))
                b = min(size - 1, int(m.group(2))) if m.group(2) else size - 1
            else:
                a = max(0, size - int(m.group(2)))
            if a > b or a >= size:
                self._send('', 'text/plain', 416, {'Content-Range': f'bytes */{size}'})
                return
            code = 206
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(b - a + 1))
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('transferMode.dlna.org', 'Streaming')
        if code == 206:
            self.send_header('Content-Range', f'bytes {a}-{b}/{size}')
        self.end_headers()
        if head_only:
            return
        with open(p, 'rb') as f:
            f.seek(a)
            left = b - a + 1
            while left > 0:
                chunk = f.read(min(65536, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

    def _stream(self, rest, head_only):
        """An internet-radio item: the address goes through the same relay the presets use (https, HLS and playlists become plain http audio)."""
        try:
            pid, idx = rest.split('/')
            it = _plist(pid)['items'][int(idx)]
            url = it['url']
        except (ValueError, KeyError, IndexError, TypeError):
            self._send('Not found', 'text/plain', 404, head_only=head_only)
            return
        self.close_connection = True
        icy = (self.headers.get('Icy-MetaData') or '') == '1'
        sent = []

        def head(ctype):
            h = 'HTTP/1.0 200 OK\r\nContent-Type: ' + ctype + '\r\nCache-Control: no-cache\r\nConnection: close\r\n'
            if icy:
                h += 'icy-metaint: ' + str(proxy.Relay.METAINT) + '\r\n'
            self.wfile.write((h + '\r\n').encode())
            sent.append(1)
        if head_only:
            self.wfile.write(b'HTTP/1.0 200 OK\r\nContent-Type: audio/mpeg\r\nConnection: close\r\n\r\n')
            return
        try:
            rl = proxy.Relay(head, self.wfile.write, True, lambda s: setattr(S, 'stream_title', s), icy)
            try:
                rl.run(url)
            finally:
                rl.close()
        except proxy.ProxyError as e:
            if not sent:
                self._send('Could not relay this stream: ' + str(e), 'text/plain', 502)
        except OSError:
            pass


class _Httpd(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != 'nt'


# ---------------------------------------------------------------- SSDP (discovery)

def lan_ips():
    out = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            a = info[4][0]
            if not a.startswith('127.') and not a.startswith('169.254.') and a not in out:
                out.append(a)
    except OSError:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('10.255.255.255', 1))
        a = s.getsockname()[0]
        s.close()
        if a not in out and not a.startswith('127.'):
            out.insert(0, a)
    except OSError:
        pass
    return out


def _local_ip_for(peer):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect((peer, 1))
        a = s.getsockname()[0]
        s.close()
        return a
    except OSError:
        return (lan_ips() or ['127.0.0.1'])[0]


def _targets(udn=None):
    udn = 'uuid:' + (udn or load()['udn'])
    return [('upnp:rootdevice', udn + '::upnp:rootdevice'), (udn, udn), (DEV_TYPE, udn + '::' + DEV_TYPE),
            (CD_TYPE, udn + '::' + CD_TYPE), (CM_TYPE, udn + '::' + CM_TYPE)]


def _notify(sock, ip, port, nts, udn=None):
    for nt, usn in _targets(udn):
        msg = (f'NOTIFY * HTTP/1.1\r\nHOST: {MCAST}:1900\r\nNT: {nt}\r\nNTS: {nts}\r\nUSN: {usn}\r\n')
        if nts == 'ssdp:alive':
            msg += f'LOCATION: http://{ip}:{port}/desc.xml\r\nCACHE-CONTROL: max-age=1800\r\nSERVER: RokuUI/1.0 UPnP/1.0 RokuUI/1.0\r\n'
        try:
            sock.sendto((msg + '\r\n').encode(), (MCAST, 1900))
        except OSError:
            pass


def _ssdp_loop(stop, port):
    rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    rx.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if hasattr(socket, 'SO_REUSEPORT'):
        try:
            rx.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        except OSError:
            pass
    rx.bind(('', 1900))
    ips = lan_ips() or ['0.0.0.0']
    _run['ips'] = ips
    for ip in ips:
        try:
            rx.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(MCAST) + socket.inet_aton(ip))
        except OSError:
            pass
    rx.settimeout(1.0)
    tx = {}
    for ip in ips:                                                 # one sending socket per network card, so each announcement carries the matching address
        t = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            t.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
            t.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 4)
        except OSError:
            pass
        tx[ip] = t
    last = 0.0
    try:
        while not stop.is_set():
            old = _renamed()
            if old:                                                # renamed: the Roku keeps the name it first saw for a server, so the old one says goodbye and a new one (same files, new name) says hello
                for ip, t in tx.items():
                    _notify(t, ip, port, 'ssdp:byebye', old)
                last = 0.0
            if time.time() - last > 600:
                for ip, t in tx.items():
                    _notify(t, ip, port, 'ssdp:alive')
                last = time.time()
            try:
                data, addr = rx.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                continue
            txt = data.decode('latin-1', 'replace')
            if txt.upper().startswith('NOTIFY') and re.search(r'^NT:\s*\S*device:MediaServer:', txt, re.I | re.M) and re.search(r'^NTS:\s*ssdp:alive', txt, re.I | re.M):
                loc = re.search(r'^LOCATION:\s*(\S+)', txt, re.I | re.M)
                if loc:                                     # another media server announcing itself: the Remote's sources hear of it (some miss searches)
                    try:
                        import sources
                        sources.heard(loc.group(1))
                    except Exception:
                        pass
                continue
            if not txt.upper().startswith('M-SEARCH'):
                continue
            st = re.search(r'^ST:\s*(.+?)\s*$', txt, re.I | re.M)
            if not st:
                continue
            want = st.group(1).strip('"')
            mx = re.search(r'^MX:\s*(\d+)', txt, re.I | re.M)
            wait = random.uniform(0, max(0.1, min(int(mx.group(1)) if mx else 1, 5) - 0.5))
            for nt, usn in _targets():
                if want in ('ssdp:all', nt):
                    threading.Timer(wait, _reply, (addr, nt, usn, port)).start()
    finally:
        for ip, t in tx.items():
            _notify(t, ip, port, 'ssdp:byebye')
            t.close()
        rx.close()


def names():
    """The server's name and the names it had before (the Roku may still list it under one of those)."""
    d = load()
    return [d['name']] + [n for n in d.get('oldNames') or [] if n != d['name']]


def _renamed():
    """If the name differs from the one last announced: give the server a new identity (udn) and return the old udn (to say goodbye), else None.
    The first time (nothing recorded yet) only a name other than the first default counts as a rename."""
    with _lock:
        d = load()
        was = d.get('announced') or ''
        if was == d['name']:
            return None
        if not was and d['name'] == 'Roku UI playlists':
            d['announced'] = d['name']
            _save()
            return None
        old = d['udn']
        prev = was or 'Roku UI playlists'
        d['oldNames'] = ([prev] + [n for n in d.get('oldNames') or [] if n not in (prev, d['name'])])[:5]
        d['udn'] = str(uuid.uuid4())
        d['announced'] = d['name']
        d['updateId'] = int(d.get('updateId') or 1) + 1
        _save()
        return old


def _reply(addr, nt, usn, port):
    ip = _local_ip_for(addr[0])
    msg = (f'HTTP/1.1 200 OK\r\nCACHE-CONTROL: max-age=1800\r\nEXT:\r\nLOCATION: http://{ip}:{port}/desc.xml\r\n'
           f'SERVER: RokuUI/1.0 UPnP/1.0 RokuUI/1.0\r\nST: {nt}\r\nUSN: {usn}\r\n\r\n')
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.sendto(msg.encode(), addr)
        s.close()
    except OSError:
        pass


# ---------------------------------------------------------------- start / stop

def start(port):
    """Start the server (HTTP + SSDP). A failure is kept in status() rather than stopping the app."""
    _run['port'] = port
    if _run['on'] or not load().get('enabled', True):
        return
    stop_ev = threading.Event()
    try:
        httpd = _Httpd(('0.0.0.0', port), Handler)
    except OSError as e:
        _run['error'] = f'Could not listen on port {port}: {e}'
        return
    _run.update(on=True, stop=stop_ev, httpd=httpd, error='')
    th = [threading.Thread(target=httpd.serve_forever, daemon=True), threading.Thread(target=_ssdp_safe, args=(stop_ev, port), daemon=True)]
    for t in th:
        t.start()
    _run['threads'] = th


def _ssdp_safe(stop_ev, port):
    try:
        _ssdp_loop(stop_ev, port)
    except OSError as e:
        _run['error'] = 'Discovery (SSDP) could not start: ' + str(e)


def stop():
    if not _run['on']:
        return
    _run['stop'].set()
    try:
        _run['httpd'].shutdown()
        _run['httpd'].server_close()
    except OSError:
        pass
    for t in _run['threads']:
        t.join(2)
    _run.update(on=False, httpd=None, threads=[])


def status():
    return {'running': _run['on'], 'port': _run['port'], 'ips': _run['ips'] or lan_ips(), 'error': _run['error'], 'name': load()['name'], 'names': names(),
            'musicOk': bool(_root()), 'docker': os.path.exists('/.dockerenv'), 'musicMount': os.path.isdir('/music')}
