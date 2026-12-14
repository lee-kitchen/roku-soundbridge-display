"""Search the music folder (the one the app's media server shows the Roku) and play a result on the Roku.
The folder is indexed once in the background (about 12 s for 40,000 tracks); a search is then instant. Playing puts the chosen tracks into the media
server's "Search results" folder and tells the Roku to open that folder and play it, so the Roku shows proper artist / title details."""
import os
import threading
import time
import unicodedata

import rcp
import upnp

_IDX = {'files': [], 'at': 0.0, 'busy': False, 'error': ''}
_LOCK = threading.Lock()
MAX_PLAY = 300


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower()
    return ''.join(ch if ch.isalnum() else ' ' for ch in s)


def build():
    """Walk the music folder (background). Each entry: (relative path, normalised 'artist album title')."""
    with _LOCK:
        if _IDX['busy']:
            return
        _IDX['busy'] = True
    try:
        root = upnp._root()
        files = []
        if root:
            for dp, dn, fn in os.walk(root):
                dn[:] = sorted(d for d in dn if not d.startswith('.'))
                rel = os.path.relpath(dp, root).replace(os.sep, '/')
                rel = '' if rel == '.' else rel
                for f in sorted(fn):
                    if f.startswith('.') or os.path.splitext(f)[1].lower() not in upnp.AUDIO:
                        continue
                    p = (rel + '/' + f).strip('/')
                    files.append((p, _norm(p)))
        _IDX.update(files=files, at=time.time(), error='' if root else 'There is no music folder set on the Music page.')
    except Exception as e:
        _IDX['error'] = str(e)
    finally:
        _IDX['busy'] = False


def _loop():
    while True:
        try:
            build()
        except Exception:
            pass
        time.sleep(3600)


def start():
    threading.Thread(target=_loop, daemon=True).start()


def _parts(p):
    s = p.split('/')
    title = os.path.splitext(s[-1])[0]
    artist = s[0] if len(s) >= 2 else ''
    album = s[1] if len(s) >= 3 else ''
    return artist, album, title


def search(q, limit=40):
    toks = _norm(q).split()
    if not toks:
        return {'ready': bool(_IDX['at']), 'busy': _IDX['busy'], 'artists': [], 'albums': [], 'songs': [], 'error': _IDX['error'], 'count': len(_IDX['files'])}
    artists, albums, songs = {}, {}, []
    for p, n in _IDX['files']:
        if not all(t in n for t in toks):
            continue
        ar, al, ti = _parts(p)
        if len(songs) < limit:
            songs.append({'path': p, 'artist': ar, 'album': al, 'title': ti})
        if al:
            albums.setdefault((ar, al), 0)
            albums[(ar, al)] += 1
        if ar:
            artists[ar] = artists.get(ar, 0) + 1
    pa = lambda a: all(t in _norm(a) for t in toks)
    art = [{'artist': a, 'tracks': c} for a, c in sorted(artists.items(), key=lambda x: x[0].lower()) if pa(a)][:12]
    alb = [{'artist': a, 'album': b, 'tracks': c} for (a, b), c in sorted(albums.items(), key=lambda x: (x[0][0].lower(), x[0][1].lower())) if all(t in _norm(a + ' ' + b) for t in toks)][:20]
    return {'ready': bool(_IDX['at']), 'busy': _IDX['busy'], 'artists': art, 'albums': alb, 'songs': songs, 'error': _IDX['error'], 'count': len(_IDX['files'])}


def tracks_for(kind, path='', artist='', album=''):
    if kind == 'song':
        return [path] if any(p == path for p, _ in _IDX['files']) else []
    if kind == 'album':
        pre = f'{artist}/{album}/'
    else:
        pre = f'{artist}/'
    return [p for p, _ in _IDX['files'] if p.startswith(pre)][:MAX_PLAY]


def _run(cmds, wait=60, ch=None):
    ch = ch or rcp.RC_B
    from util import S
    ch.set_ip(str(S.cfg['ip']))
    job = ch.get(ch.enqueue(cmds))
    t0 = time.time()
    while not job.done and time.time() - t0 < wait:
        time.sleep(0.1)
    if job.error:
        raise ValueError(job.error)
    if not job.done:
        raise ValueError('the Roku took too long to answer')
    return job.results


def _names(lines):
    return [l.split(': ', 1)[1] for l in lines if l.startswith('ListContainerContents: ') and not l.endswith(('TransactionInitiated', 'TransactionComplete')) and 'ListResult' not in l.split(': ', 1)[1][:10]]


def _play_pls(files):
    """The simple way: tell the Roku to play this app's "Search results" playlist file, straight from the address. It needs no media server connection, which the Roku can refuse for a minute at a time."""
    from util import S
    try:
        base = upnp.base_for(str(S.cfg['ip']))
        r = _run([f'PlayStation {base}/sr.pls'], 40, rcp.RC_S)[0]
        if any('Error' in l for l in r):
            return False
        for _ in range(12):
            time.sleep(1)
            st = _run(['GetTransportState'], 10, rcp.RC_S)[0]
            if any(l.endswith((': Play', ': Buffering')) for l in st):
                S.station_name = ''
                S.stream_title = ''
                return True
    except ValueError:
        return False
    return False


LAST = {'plain': False}                                             # the last play went by the playlist file (the Roku shows "Internet Radio" and Next does not skip)


def _power():
    l = _run(['GetPowerState'], 15, rcp.RC_S)[0]
    return l[0].split(': ', 1)[-1].strip() if l else ''


def _wait_power(want, secs):
    for _ in range(secs):
        time.sleep(1)
        try:
            if _power() == want:
                return True
        except ValueError:
            pass
    return False


def _unwedge(idx):
    """The Roku's own screen can end up holding the connection to the media server, and then it will not let the app browse it. While the Roku is in standby that
    connection is dropped, so: standby, connect the app's session to the server, wake the Roku. The app's session then keeps the connection."""
    try:
        was = _power()
        if was == 'on':
            _run(['IrDispatchCommand CK_POWER'], 15, rcp.RC_S)
            if not _wait_power('standby', 12):
                return False
        elif was != 'standby':
            return False
        _run(['ServerDisconnect', 'ListServers', f'ServerConnect {idx[-1]}'])
        if was == 'on':
            _run(['IrDispatchCommand CK_POWER'], 15, rcp.RC_S)
            _wait_power('on', 25)
            time.sleep(3)
        return True
    except ValueError:
        return False


def _open_and_play(idx, name, files):
    """Connect the app's session to the media server, open "Search results" and play it. Returns the number of tracks, or None if the Roku would not let it."""
    def active():
        l = _run(['GetActiveServerInfo'])[0]
        return {k.strip(): v.strip() for k, v in (x.split(': ', 2)[1:] for x in l if x.count(': ') >= 2 and x.startswith('GetActiveServerInfo: '))}
    try:
        if active().get('Name') != name:
            # playing a radio station leaves the Roku "connected" to Internet Radio: its own "last music server" key moves it off
            _run(['IrDispatchCommand CK_LAST_MUSIC_SERVER'])
            for _ in range(10):
                time.sleep(1)
                if active().get('Name') == name:
                    break
    except ValueError:
        pass
    for i in idx:                                                   # a stale duplicate entry may be listed too: try each
        r = _run(['ServerDisconnect', 'ListServers', f'ServerConnect {i}'])
        if r[2] and any(l.endswith((': Connected', 'AlreadyConnected')) for l in r[2]):
            r = _run(['ContainerExit'] * 6 + ['ListContainerContents'])     # back to the top of the server (the extra exits just answer an error)
            root = [l.split(': ', 1)[1] for l in r[-1] if l.startswith('ListContainerContents: ') and l.split(': ', 1)[1] not in ('TransactionInitiated', 'TransactionComplete') and not l.split(': ', 1)[1].startswith('ListResult')]
            if upnp.SEARCH_TITLE in root:
                k = root.index(upnp.SEARCH_TITLE)
                r = _run([f'ContainerEnter {k}', 'ListContainerContents', 'QueueAndPlay 0'])
                bad = next((l for res in r for l in res if 'Error' in l), '')
                if bad:
                    raise ValueError('the Roku answered: ' + bad.split(': ', 1)[-1])
                return len(files)
    return None


def play(kind, path='', artist='', album=''):
    """Put the tracks in the "Search results" folder, then have the Roku connect to this app's media server, open that folder and play it."""
    files = tracks_for(kind, path, artist, album)
    if not files:
        raise ValueError('nothing to play')
    LAST['plain'] = False
    upnp.set_search(files)
    name = upnp.load()['name']
    ls = _run(['ListServers'])[0]
    servers = [l.split(': ', 1)[1] for l in ls if l.startswith('ListServers: ') and 'ListResult' not in l]
    idx = [i for i, n in enumerate(servers) if n == name]
    if not idx:
        raise ValueError(f'the Roku cannot see the media server "{name}" (Music page): check that it is switched on')
    n = _open_and_play(idx, name, files)
    if n is None and _unwedge(idx):                                 # the Roku would not open the server: free it up (a short standby) and try again
        n = _open_and_play(idx, name, files)
    if n is not None:
        return n
    # still no: play the results as a playlist file instead. It plays straight through, but Next does not skip and the details are plainer.
    if _play_pls(files):
        LAST['plain'] = True
        return len(files)
    raise ValueError('could not connect to the media server')
