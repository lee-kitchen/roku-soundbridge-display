"""Now playing data: a real Roku track (RCP, polled in the background) or a simulated track that counts from the entered length."""
import math
import re
import time
import urllib.parse

import rcp
from config import len_seconds
from util import S, new_elem

NP_CL_DIGIT = 14                      # natural digit width for add_font_cells
_np_bar = {'geom': '', 'fill': 0, 'key': None}
_np_job = [None]
_np_job_at = [0.0]


def hms_seconds(t):
    p = str(t).split(':')
    try:
        if len(p) == 3:
            return int(p[0]) * 3600 + int(p[1]) * 60 + int(p[2].split('.')[0])
    except ValueError:
        pass
    return 0


def format_mmss(sec, pad=False):
    sec = int(sec)
    m, s = divmod(sec, 60)
    return f'{m:02d}:{s:02d}' if pad else f'{m}:{s:02d}'


_presets = {'map': {}, 'at': 0.0, 'job': None}


def _refresh_presets():
    """URL -> name of the Roku's own presets, so a station started from the unit's remote can still be named."""
    p = _presets
    j = p['job']
    if j is not None:
        if not j.done:
            return
        m = {}
        for res in j.results:
            nm = url = ''
            for ln in res:
                if ln.startswith('GetPresetInfo: name: '):
                    nm = ln[21:].strip()
                elif ln.startswith('GetPresetInfo: URL: '):
                    url = ln[20:].strip()
            if nm and url:
                m[url] = nm
        p['map'], p['job'] = m, None
        return
    if time.time() - p['at'] > 120:
        p['at'] = time.time()
        rcp.RC_N.set_ip(str(S.cfg['ip']))
        p['job'] = rcp.RC_N.get(rcp.RC_N.enqueue([f'GetPresetInfo {i}' for i in range(18)]))


def station_name(fields):
    """The name of what is playing: the one this app started, else a matching station of yours, else a matching Roku preset."""
    if S.station_name:
        return S.station_name
    pl = str(fields.get('playlisturl') or fields.get('resource[0] url') or '')
    if not pl:
        return ''
    if '/radio?u=' in pl:
        src = urllib.parse.unquote(pl.split('/radio?u=', 1)[1])
    elif '/radio?s=' in pl:                                    # a short link to the stream address
        import shortlinks
        src = shortlinks.resolve(pl.split('/radio?s=', 1)[1].split('&')[0]) or pl
    else:
        src = pl
    for st in S.cfg.get('stations', []):
        if st['url'] in (pl, src):
            return st['name']
    return _presets['map'].get(pl) or _presets['map'].get(src) or ''


_SEPS = ((' - ', False), (' – ', False), (' — ', False), (' ‒ ', False), (' / ', True), (' | ', True), (' ~ ', False))


def split_stream(shown):
    """A stream's one title line -> (artist, title), or None. Stations send "Artist - Title" (also with en/em dashes) or "Title / Artist"."""
    shown = re.sub(r'\s+', ' ', str(shown or '')).strip()
    for sep, swap in _SEPS:
        if sep in shown:
            a, b = (x.strip() for x in shown.split(sep, 1))
            if a and b:
                return (b, a) if swap else (a, b)
    m = re.match(r'^(.+?)\s*-\s+(.+)$', shown) or re.match(r'^(.+?)\s+-\s*(.+)$', shown)       # a dash with a space on one side only
    return (m.group(1).strip(), m.group(2).strip()) if m else None


def np_view():
    """The track on show. With the facts switched on, wherever the artist is shown it takes turns with facts about the song (see trackinfo)."""
    v = _np_view()
    if S.cfg['np'].get('infoOn') and v.get('active') and (v.get('tot', 0) > 0 or v.get('parsed')) and str(v.get('artist') or '').strip():
        import trackinfo
        v = dict(v)
        full = v['artist']
        v['artist_real'] = v.get('artist_plain') or full
        v['artist'], v['fact_is_artist'] = trackinfo.artist_pick(v)
        if v['fact_is_artist'] and v['artist'] == v['artist_real']:
            v['artist'] = full                                 # the station's name stays in front of the artist's own name
    return v


def _np_view():
    n = S.cfg['np']
    if n['source'] == 'simulated':
        tot = max(1, len_seconds(n['length']))
        off = min(tot, len_seconds(n['startAt']))
        since = int(math.floor(time.time() - S.sim_start))
        if n['loop']:
            el = off + since if since < tot - off else (since - (tot - off)) % tot
        else:
            el = min(tot, off + since)
        if n.get('simRadio'):                                       # the editor's "as a radio stream" preview: no length, with a station name
            return {'active': True, 'paused': False, 'artist': n['artist'], 'title': n['title'], 'el': 0, 'tot': 0, 'station': 'Sample Radio',
                    'album': '', 'track': '', 'year': '', 'genre': ''}
        return {'active': True, 'paused': False, 'artist': n['artist'], 'title': n['title'], 'el': int(el), 'tot': tot,
                'album': n.get('album', ''), 'track': n.get('track', ''), 'year': '', 'genre': ''}
    np = S.np
    artist, title = np['artist'], np['title']
    generic = lambda s: s.strip().lower() in ('', 'internet radio')
    if S.cfg['np']['source'] == 'device' and re.search('Play|Pause', np['state']) and generic(artist):
        _refresh_presets()
    tot0 = hms_seconds(np['tot']) == 0
    sname = station_name(np.get('fields') or {}) if generic(artist) or n.get('stationPrefix') or tot0 else ''
    if tot0 and not generic(artist) and not S.stream_title and not generic(title) and split_stream(title) and 'Play' in np['state']:
        sname = sname or artist                                # the Roku gives the station as the artist and the whole "Artist - Title" line as the title
        artist = 'Internet Radio'
    plain_artist = ''                                          # the artist without the station's name in front of it
    parsed = False                                             # True when the artist and title are a real track the stream named (not just the station)
    if (generic(artist) or (tot0 and sname and artist.strip().lower() == sname.strip().lower())) and (sname or S.stream_title):             # an internet radio stream: show the station and what it is playing
        shown = S.stream_title or ('' if generic(title) else title)        # the stream's own title (ICY), as the relay or the Roku saw it
        if shown.strip().lower() == sname.strip().lower():                   # presets report their own name as the title: that is not track information
            shown = ''
        sp = split_stream(shown)
        if sp:
            artist, title = sp
            parsed = True
        else:
            artist, title = (sname or 'Internet Radio'), (shown or 'Internet Radio')
    if (n.get('stationPrefix') and sname and hms_seconds(np['tot']) == 0 and artist
            and artist.strip().lower() not in ('internet radio', sname.strip().lower())):
        plain_artist = artist
        artist = f'{sname}: {artist}'                          # the station (preset) name before the artist
    fl = np.get('fields') or {}
    one = lambda keys: next((str(fl[k]).strip() for k in keys if fl.get(k)), '')
    trk = one(['tracknumber', 'track', 'tracknum', 'trackno', 'originaltracknumber']).split('/')[0].strip()
    return {'active': bool(re.search('Play|Pause', np['state'])), 'paused': 'Pause' in np['state'], 'artist': artist, 'title': title,
            'el': hms_seconds(np['el']), 'tot': hms_seconds(np['tot']), 'station': sname or station_name(np.get('fields') or {}),
            'parsed': parsed, 'artist_plain': plain_artist, 'shuffle': np.get('shuffle', ''), 'repeat': np.get('repeat', ''), 'album': one(['album']), 'track': trk, 'year': one(['year', 'date'])[:4], 'genre': one(['genre'])}


_np_bars = {'bar': _np_bar}                  # the growth state of each bar, by its element name (the Now playing screens' own bar is 'bar')


def add_np_bar(s, x, y, w, h, base, fx, fy, fmax, fh, frac, eid='bar'):
    """Outline/track commands + a growing fill rectangle; growth is sent as just the new slice."""
    fill = int(math.floor(fmax * frac))
    cmds = list(base)
    if fill > 0:
        cmds.append(f'rect {fx} {fy} {fill} {fh}')
    e = new_elem(eid, x, y, w, h, cmds)
    geom = f"{';'.join(base)}|{x},{y},{w},{h}|{fx},{fy},{fmax},{fh}"
    b = _np_bars.setdefault(eid, {'geom': '', 'fill': 0, 'key': None})
    if b['geom'] == geom and b['key'] and fill > b['fill']:
        e['inc'] = [f"rect {fx + b['fill']} {fy} {fill - b['fill']} {fh}"]
        e['incFrom'] = b['key']
    b.update(geom=geom, fill=fill, key=e['key'])
    s.append(e)


def update_now_playing(needed):
    """Ask the Roku through a background worker (never blocks the display loop): one request in flight, the answer is picked up on a later pass."""
    c = S.cfg
    if not needed or c['np']['source'] != 'device':
        return                                   # (a request already sent is left to finish: the live editor reads the Roku outside the design's own settings)
    job = _np_job[0]
    if job:
        if not job.done:
            if time.time() - S.np_at > 20:
                _np_job[0] = None
            return
        _np_job[0] = None
        if job.error:
            S.np = {'state': 'unavailable', 'fields': {}, 'el': '', 'tot': '', 'artist': '', 'title': ''}
            return

        def val(cmd):
            for res in job.results:
                if res and res[0].startswith(cmd + ':'):
                    return res[0][len(cmd) + 1:].strip()
            return ''
        state = val('GetTransportState') or '?'
        f = {}
        el = tot = ''
        if re.search('Play|Pause', state):
            for res in job.results:
                for ln in res:
                    m = re.match(r'^GetCurrentSongInfo:\s*([^:]+):\s*(.*)$', ln)
                    if m:
                        f[m.group(1).strip().lower()] = m.group(2).strip()
            el = val('GetElapsedTime')
            tot = val('GetTotalTime')

        def pick(keys):
            for k in keys:
                if f.get(k):
                    return f[k]
            return ''
        S.np = {'state': state, 'fields': f, 'el': el, 'tot': tot, 'shuffle': val('Shuffle'), 'repeat': val('Repeat'), 'artist': pick(['artist', 'albumartist']), 'title': pick(['title', 'songtitle', 'name'])}
        return
    if (time.time() - S.np_at) * 1000 < 1000:
        return
    S.np_at = time.time()
    rcp.RC_N.set_ip(str(c['ip']))
    jid = rcp.RC_N.enqueue(['GetTransportState', 'GetCurrentSongInfo', 'GetElapsedTime', 'GetTotalTime', 'Shuffle', 'Repeat'])
    _np_job[0] = rcp.RC_N.get(jid)
