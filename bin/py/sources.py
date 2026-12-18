"""The Remote's sources (app mode): where music can come from, and which one is chosen for each SoundBridge.

  - Internet Radio is always there; Lyrion when it answers; this app's own media server when it runs; any other UPnP media server
    found on the network (an SSDP search sent from each of this PC's network addresses: on Windows a search sent without choosing the
    adapter can go out on a virtual one and find nothing). If the search finds none, the servers the Roku itself lists are offered instead.
  - The chosen source is kept per SoundBridge (device id) in app_config/source.json. It also follows what starts playing: a Lyrion song
    chooses Lyrion, a song from a media server chooses that server, anything else (a station) chooses Internet Radio.
In Roku mode the Remote's Source key goes to the Roku itself and none of this is used."""
import json
import os
import re
import socket
import threading
import time
import urllib.parse
import urllib.request

from util import S

ST = 'urn:schemas-upnp-org:device:MediaServer:1'
_LOCK = threading.Lock()
_FOUND = {'at': 0.0, 'servers': [], 'busy': False}          # the last search's media servers (other than this app's own)
_LAST_URL = ['']                                             # the song address the choice last followed
FRESH = 300                                                  # seconds a search is trusted


def _path():
    return os.path.join(os.path.dirname(S.config_path), 'source.json')


def _dev():
    try:
        import devices
        return devices.listing()['active']
    except Exception:
        return 'd1'


def _load():
    try:
        with open(_path(), 'r', encoding='utf-8-sig') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def selected():
    """-> {'id', 'name'} chosen for the active SoundBridge (Internet Radio until something else is chosen)."""
    x = _load().get(_dev())
    if isinstance(x, dict) and x.get('id'):
        return {'id': str(x['id']), 'name': str(x.get('name') or x['id'])}
    return {'id': 'radio', 'name': 'Internet Radio'}


def select(sid, name=''):
    """Choose a source for the active SoundBridge. Returns the choice."""
    sid = str(sid or '').strip()
    if not re.match(r'^(radio|lyrion|app|upnp:[\w:.-]{1,120}|roku:.{1,80})$', sid):
        raise ValueError('unknown source')
    if not name:
        name = next((s['name'] for s in listing(fast=True)['sources'] if s['id'] == sid), '') or {'radio': 'Internet Radio', 'lyrion': 'Lyrion', 'app': 'This app'}.get(sid, sid.split(':', 1)[-1])
    with _LOCK:
        d = _load()
        d[_dev()] = {'id': sid, 'name': str(name)[:80], 'at': int(time.time())}
        tmp = _path() + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, indent=2)
        os.replace(tmp, _path())
    return selected()


# ---------------------------------------------------------------- finding media servers

def _desc(loc):
    """A device description -> {'name', 'udn', 'host'} if it is a media server with a ContentDirectory, else None."""
    try:
        x = urllib.request.urlopen(loc, timeout=3).read(200000).decode('utf-8', 'replace')
    except (OSError, ValueError):
        return None
    if 'device:MediaServer:' not in x or 'service:ContentDirectory:' not in x:
        return None                                          # (some devices answer every search: a light bridge, a router)
    g = lambda t: (re.search(rf'<{t}>\s*(.*?)\s*</{t}>', x, re.S) or [None, ''])[1]
    udn = re.sub(r'^uuid:', '', g('UDN'))
    import html
    return {'name': html.unescape(g('friendlyName')) or loc, 'udn': udn, 'host': urllib.parse.urlsplit(loc).hostname or '', 'loc': loc}


def search(wait=2.5):
    """Send an SSDP search from each of this PC's addresses; -> media servers other than this app's own."""
    import upnp
    try:
        mine = upnp.load().get('udn', '')
    except Exception:
        mine = ''
    msg = ('M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 2\r\nST: ' + ST + '\r\n\r\n').encode()
    socks, locs = [], {}
    for ip in upnp.lan_ips():
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
            s.bind((ip, 0))
            s.settimeout(0.2)
            s.sendto(msg, ('239.255.255.250', 1900))
            socks.append(s)
        except OSError:
            continue
    end, again = time.time() + wait, time.time() + 0.8
    try:
        while time.time() < end and socks:
            if again and time.time() > again:               # once more: a search is one UDP packet, and some servers (a Humax recorder) miss one now and then
                again = 0
                for s in socks:
                    try:
                        s.sendto(msg, ('239.255.255.250', 1900))
                    except OSError:
                        pass
            for s in socks:
                try:
                    data, _a = s.recvfrom(4096)
                except OSError:
                    continue
                m = re.search(rb'(?im)^location:\s*(\S+)', data)
                if m:
                    locs[m.group(1).decode('latin-1')] = True
    finally:
        for s in socks:
            s.close()
    out, seen = [], set()
    for loc in locs:
        d = _desc(loc)
        if d and d['udn'] and d['udn'] != mine and d['udn'] not in seen:
            seen.add(d['udn'])
            out.append(d)
    out.sort(key=lambda d: d['name'].lower())
    return out


def _known_path():
    return os.path.join(os.path.dirname(S.config_path), 'mediaservers.json')


def _with_known(found):
    """The servers found, plus any found before that missed this search but still answer at their address (asked directly:
    some servers answer the search only some of the time). Servers found are remembered in app_config/mediaservers.json."""
    try:
        with open(_known_path(), encoding='utf-8') as f:
            known = [k for k in json.load(f) if isinstance(k, dict) and k.get('udn') and k.get('loc')]
    except (OSError, ValueError):
        known = []
    have = {d['udn'] for d in found}
    out = list(found)
    for k in known:
        if k['udn'] in have:
            continue
        if time.time() - float(k.get('seen') or 0) > 30 * 86400:        # not seen for a month: forget it
            continue
        d = _desc(k['loc'])
        if d and d['udn'] == k['udn']:
            out.append(d)
            have.add(d['udn'])
    now = time.time()
    keep = {k['udn']: k for k in known if now - float(k.get('seen') or 0) <= 30 * 86400}
    for d in out:
        keep[d['udn']] = {'udn': d['udn'], 'loc': d['loc'], 'name': d['name'], 'seen': now}
    try:
        with open(_known_path(), 'w', encoding='utf-8') as f:
            json.dump(list(keep.values())[:40], f, indent=1)
    except OSError:
        pass
    out.sort(key=lambda d: d['name'].lower())
    return out


_HEARD = {}                                                  # announcement address -> when it was last looked at


def heard(loc):
    """A media server announced itself (SSDP NOTIFY alive, picked up by upnp.py's listener): add it to the list and
    remember it, if it is new. Looked at in the background, at most once every 10 minutes per address."""
    if time.time() - _HEARD.get(loc, 0) < 600 or len(_HEARD) > 200:
        return
    _HEARD[loc] = time.time()

    def look():
        try:
            import upnp
            mine = upnp.load().get('udn', '')
        except Exception:
            mine = ''
        d = _desc(loc)
        if not d or not d['udn'] or d['udn'] == mine:
            return
        with _LOCK:
            have = any(x['udn'] == d['udn'] for x in _FOUND['servers'])
            if not have:
                _FOUND['servers'] = sorted(_FOUND['servers'] + [d], key=lambda x: x['name'].lower())
        if not have:
            _with_known([d])                                 # (saves it; the result itself is not needed)
    threading.Thread(target=look, daemon=True, name='source-heard').start()


def _refresh():
    try:
        r = _with_known(search())
        with _LOCK:
            _FOUND.update(at=time.time(), servers=r)
    finally:
        _FOUND['busy'] = False


def servers(wait=True):
    """The media servers last found; a new search when the last is old (waits for it only when nothing has been found yet)."""
    with _LOCK:
        old = time.time() - _FOUND['at'] > FRESH
        start = old and not _FOUND['busy']
        if start:
            _FOUND['busy'] = True
    if start:
        th = threading.Thread(target=_refresh, daemon=True, name='source-search')
        th.start()
        if wait and not _FOUND['at']:
            th.join(8)
    return list(_FOUND['servers'])


def _roku_servers():
    """The servers the Roku lists itself (used only when the search found none)."""
    import musicsearch
    try:
        ls = musicsearch._run(['ListServers'], wait=10)[0]
    except (ValueError, IndexError):
        return []
    return [ln.split(': ', 1)[1].strip() for ln in ls if ln.startswith('ListServers: ') and 'ListResult' not in ln]


def listing(fast=False):
    """-> {'selected': {...}, 'sources': [{'id', 'name', 'kind', 'sub'}]} for the Remote's Source list."""
    import lyrion
    import upnp
    out = [{'id': 'radio', 'name': 'Internet Radio', 'kind': 'radio', 'sub': 'Your presets and stations'}]
    ly = {'ok': False} if fast else lyrion.status()
    if ly.get('ok') or (fast and lyrion.load().get('server')):
        out.append({'id': 'lyrion', 'name': 'Lyrion', 'kind': 'lyrion', 'sub': 'Lyrion Music Server ' + str(ly.get('server') or lyrion.load().get('server') or '')})
    st = upnp.status()
    if st.get('running'):
        out.append({'id': 'app', 'name': st.get('name') or 'This app', 'kind': 'app', 'sub': "This app's media server: your playlists and music folder"})
    found = servers(wait=not fast)
    for d in found:
        out.append({'id': 'upnp:' + d['udn'], 'name': d['name'], 'kind': 'upnp', 'sub': 'UPnP media server at ' + d['host']})
    if not found and not fast:
        have = {s['name'].lower() for s in out}
        for nm in _roku_servers():
            if nm.lower() in have or nm.lower() == 'internet radio' or (nm.startswith('SlimServer ') and any(s['id'] == 'lyrion' for s in out)):
                continue                                     # (the Roku lists Lyrion as "SlimServer <PC name>")
            out.append({'id': 'roku:' + nm, 'name': nm, 'kind': 'roku', 'sub': 'A music server the Roku knows'})
    return {'selected': selected(), 'sources': out}


# ---------------------------------------------------------------- following what plays

def follow(url, playing=True):
    """Called with the address of what the Roku plays: when it changes, choose the source it comes from."""
    url = str(url or '')
    if not playing or not url or url == _LAST_URL[0]:
        return
    _LAST_URL[0] = url
    sid = source_of(url)
    if sid and sid != selected()['id']:
        try:
            select(sid)
        except (OSError, ValueError):
            pass


def source_of(url):
    import lyrion
    import upnp
    try:
        if lyrion.is_url(url):
            return 'lyrion'
        x = lyrion.queued(url)                               # a song queued from another media server
        if x and x.get('src'):
            return x['src']
    except Exception:
        pass
    u = urllib.parse.urlsplit(url)
    host, port = u.hostname or '', u.port
    try:
        st = upnp.status()
        if st.get('running') and port == st.get('port') and (host in (st.get('ips') or []) or host in upnp.lan_ips()):
            return 'app'
    except Exception:
        pass
    for d in _FOUND['servers']:
        if host and host == d['host']:
            return 'upnp:' + d['udn']
    if u.scheme in ('http', 'https', 'mms', 'rtsp'):
        return 'radio'
    return ''
