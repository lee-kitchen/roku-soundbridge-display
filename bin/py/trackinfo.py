"""Extra facts about the song that is playing, for the "Details in turn" line and the next-info button.
What the Roku reports (album, track, year, genre) is joined by lookups on free services, made once per song in a background thread:
iTunes (album, year, genre, length), MusicBrainz (where and when the artist began) and Wikipedia (a one-line description)."""
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

UA = {'User-Agent': 'RokuDisplayApp/1.0 (home display)'}
HOLD = 12.0                                                    # seconds the display stays on an item picked with the button
_cache = {}                                                    # (artist, title) -> {'items': [...], 'done': bool}
_lock = threading.Lock()
_ALBUM = {}                                                    # (artist, title) -> the album the Roku named, used to find the album's page
_pick = {'i': 0, 'since': time.time(), 'text': '', 'hold': 0.0, 'blank': 0.0}


def _get(url, timeout=8):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8', 'replace'))


def plain(t):
    """Text the Roku's own fonts can draw and measure: ASCII only (accents dropped, curly quotes and dashes made plain, odd spaces made ordinary)."""
    import unicodedata
    t = str(t or '')
    for a, b in (('‘', "'"), ('’', "'"), ('“', '"'), ('”', '"'), ('–', '-'), ('—', '-'), ('‐', '-'), ('‑', '-'),
                 ('‒', '-'), ('…', '...'), ('&', '&')):
        t = t.replace(a, b)
    t = ''.join(' ' if unicodedata.category(c) in ('Zs', 'Cc', 'Cf') else c for c in t)
    t = unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'\s+', ' ', t).strip()


def _first_sentence(t, mx=190):
    t = plain(t)
    t = re.sub(r'\s*\([^)]*\)', '', t)                         # pronunciations and dates in brackets only clutter a small display
    m = re.match(r'^(.+?[.!?])(\s|$)', t)
    t = m.group(1) if m else t
    return t[:mx].rstrip()


def _lookup(key):
    artist, title = key
    out = {}
    try:
        q = urllib.parse.quote(f'{artist} {title}')
        r = (_get(f'https://itunes.apple.com/search?term={q}&entity=song&limit=5').get('results') or [])
        r = [x for x in r if artist.lower() in str(x.get('artistName', '')).lower()] or r
        if r:
            x = r[0]
            out['album'] = x.get('collectionName') or ''
            out['year'] = str(x.get('releaseDate') or '')[:4]
            out['genre'] = x.get('primaryGenreName') or ''
            if x.get('trackCount'):
                out['trackcount'] = int(x['trackCount'])
            ms = int(x.get('trackTimeMillis') or 0)
            if ms:
                out['length'] = f'{ms // 60000}:{ms // 1000 % 60:02d}'
    except Exception:
        pass
    try:
        q = urllib.parse.quote(f'artist:"{artist}"')
        for tries in range(3):                                 # MusicBrainz answers 503 when asked too often: wait a moment and ask again
            try:
                a = (_get(f'https://musicbrainz.org/ws/2/artist/?query={q}&fmt=json&limit=1').get('artists') or [None])[0]
                break
            except urllib.error.HTTPError:
                time.sleep(2 + tries)
        else:
            a = None
        if a and str(a.get('name', '')).lower() == artist.lower():
            yr = str((a.get('life-span') or {}).get('begin') or '')[:4]
            place = ((a.get('begin-area') or {}).get('name')) or ((a.get('area') or {}).get('name')) or ''
            kind = 'Formed' if a.get('type') == 'Group' else 'Born' if a.get('type') == 'Person' else 'From'
            bits = [p for p in ((kind + ' ' + yr) if yr else '', place) if p]
            if bits:
                out['origin'] = ' in '.join(bits) if len(bits) == 2 else bits[0]
            if a.get('disambiguation'):
                out['about'] = a['disambiguation']
    except Exception:
        pass
    try:
        for name in (artist, artist + ' (band)', artist + ' (singer)'):
            w = _get('https://en.wikipedia.org/api/rest_v1/page/summary/' + urllib.parse.quote(name.replace(' ', '_')))
            d = str(w.get('description') or '').lower()
            if w.get('type') == 'standard' and re.search(r'band|singer|musician|rapper|group|duo|composer|songwriter|dj|producer', d):
                out['bio'] = _first_sentence(w.get('extract'))
                out['desc'] = str(w.get('description') or '')
                break
    except Exception:
        pass
    album = re.sub(r'\s*[\(\[].*?[\)\]]', '', str(_ALBUM.get(key, '')) or out.get('album') or '').strip()
    for fld, name, kinds in (('songbio', title, r'song|single|track'), ('albumbio', album, r'album|ep|soundtrack|compilation|mixtape')):
        if not name:
            continue
        try:
            hits = _get('https://en.wikipedia.org/w/api.php?action=query&list=search&format=json&srlimit=4&srsearch='
                        + urllib.parse.quote(f'"{name}" {artist} ' + ('song' if fld == 'songbio' else 'album')))['query']['search']
            for h in hits:
                w = _get('https://en.wikipedia.org/api/rest_v1/page/summary/' + urllib.parse.quote(h['title'].replace(' ', '_')))
                ex = str(w.get('extract') or '')
                if (re.search(kinds, str(w.get('description') or '').lower() + ' ' + ex[:120].lower()) and artist.lower() in ex.lower()
                        and name.lower() in (str(w.get('title') or '') + ' ' + ex[:200]).lower()):
                    out[fld] = _first_sentence(ex, 240)
                    break
        except Exception:
            pass
    with _lock:
        _cache[key] = {'data': out, 'done': True}


def _ensure(artist, title):
    key = (artist.strip(), title.strip())
    if not key[0]:
        return None
    with _lock:
        c = _cache.get(key)
        if c is None:
            if len(_cache) > 60:
                _cache.pop(next(iter(_cache)))
            _cache[key] = c = {'data': {}, 'done': False}
            threading.Thread(target=_lookup, args=(key,), daemon=True).start()
        return c


def items(v, lookup=True, with_artist=False):
    """The facts to show for the track in np_view() v, as a list of (label, text); what has not arrived yet is simply missing."""
    art0 = str(v.get('artist_real') or v.get('artist') or '')
    v = dict(v, artist=art0)
    if v.get('album'):                                         # the album the Roku names is the one to look up (a search can pick a compilation instead)
        _ALBUM[(str(v.get('artist') or '').strip(), str(v.get('title') or '').strip())] = str(v['album'])
    c = _ensure(str(v.get('artist') or ''), str(v.get('title') or '')) if lookup and (v.get('tot', 1) > 0 or v.get('parsed')) else None
    d = dict(c['data']) if c else {}
    try:
        from util import S as _S
        if getattr(_S, 'sample_fact', ''):
            d['desc'] = d['songbio'] = _S.sample_fact           # the editor's own sample fact (shown whichever of these facts is switched on)
    except Exception:
        pass
    album = str(v.get('album') or '') or d.get('album', '')
    year = str(v.get('year') or '') or d.get('year', '')
    genre = str(v.get('genre') or '') or d.get('genre', '')
    rows = [('Artist', str(v.get('artist') or '')), ('Album', album), ('Track', ('Track ' + str(v['track']) + (' of ' + str(d['trackcount']) if d.get('trackcount') and int(d['trackcount']) >= int(re.sub(r'\D', '', str(v['track'])) or 0) else '')) if v.get('track') else ''),
            ('Year', year), ('Genre', genre), ('Length', ('Length ' + d['length']) if d.get('length') else ''),
            ('Origin', d.get('origin', '')), ('About', d.get('desc', '')), ('Bio', d.get('bio', '')), ('SongBio', d.get('songbio', '')), ('AlbumBio', d.get('albumbio', ''))]
    try:
        from util import S
        want = S.cfg['np'].get('infoFacts')
    except Exception:
        want = None
    seen, out = set(), []
    if want:                                                   # the order the person chose; the artist leads if it is not in the list (and always when the display stays on it: 0 seconds)
        pos = {k: n for n, k in enumerate(want)}
        stay = seconds() == 0
        rows = sorted(rows, key=lambda r: -1 if r[0] == 'Artist' and (stay or r[0].lower() not in pos) else pos.get(r[0].lower(), 999))
    for lab, t in rows:
        t = plain(t)
        if want is not None and lab.lower() not in want and not (with_artist and lab == 'Artist'):
            continue
        t = t.strip()
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append((lab, t))
    try:
        pages = str(S.cfg['np'].get('infoLong', 'pages')) == 'pages'
    except Exception:
        pages = True
    if pages:                                                  # a fact too wide for the box is shown in pieces of whole words instead of scrolling
        res = []
        for lab, t in out:
            pg = split_pages(t)
            res += [(lab if len(pg) == 1 else f'{lab} {k + 1}/{len(pg)}', x) for k, x in enumerate(pg)]
        return res
    return out


def _width(t):
    import fonts
    try:
        from util import S
        f = int(S.cfg['np'].get('font', 2))
    except Exception:
        f = 2
    m = fonts.font_metrics(f)
    return sum(m.get(ord(c), 8) for c in t) if m else len(t) * 8


def split_pages(t, box=None):
    """Cut a text into pieces that each fit the box, breaking only between words."""
    box = (box or BOX) - 6
    if _width(t) <= box:
        return [t]
    pages, cur = [], ''
    for w in t.split(' '):
        nxt = (cur + ' ' + w) if cur else w
        if cur and _width(nxt) > box:
            pages.append(cur)
            cur = w
        else:
            cur = nxt
    if cur:
        pages.append(cur)
    return pages


def seconds():
    try:
        from util import S
        v = int(S.cfg['np'].get('infoSec', 4))
        return 0 if v <= 0 else max(2, min(30, v))
    except Exception:
        return 4


GAP = 0.8                                                      # the box is left empty this long between one fact and the next
BOX = 340


def _speed():
    try:
        from util import S
        return max(5, int(S.cfg['np'].get('scrollSpeed', 30)))
    except Exception:
        return 30


SEEN = {}                                                      # text -> the width of the box it was last drawn in (99999 = it does not scroll there); noted by engine.py


def note_box(text, width, scrolls):
    if len(SEEN) > 300:
        SEEN.clear()
    SEEN[str(text)] = int(width) if scrolls else 99999


WRAP = {}                                                      # text -> when its scroll last finished a whole turn (noted by fonts.py via engine.py)


def note_wrap(text):
    if len(WRAP) > 300:
        WRAP.clear()
    WRAP[str(text)] = time.time()


def _turn_done(text, since, el, d):
    """False while a fact that scrolls has not yet finished a whole turn (the real scroll is slower than the speed setting says); gives up after a long while."""
    if SEEN.get(text, BOX) == 99999 or _width(text) <= SEEN.get(text, BOX):
        return True
    return WRAP.get(text, 0.0) >= since or el >= max(3 * d, d + 40)


def dwell(text):
    """How long a fact stays: the usual time; or, when it is too wide for its box and scrolls, long enough for one whole turn of the scroll."""
    w = _width(text)
    box = SEEN.get(text, BOX)
    if w <= box:
        return float(seconds())
    speed = min(_speed(), 28)                                  # the Roku cannot scroll faster than about 30 pixels a second
    return max(float(seconds()), (w + 16) / float(speed) + 1.0)


def where(texts):
    """(which fact, whether the box is empty just now). Each stays for its own time, then the box is cleared for a moment and the next follows;
    the button moves on one and holds it there for a while."""
    n = len(texts)
    if n <= 0:
        return 0, False
    p, now = _pick, time.time()
    if seconds() == 0:                                         # 0 seconds: no switching; the artist stays (the info buttons can still pick another fact)
        i = p['i'] % n
        if p['text'] and texts[i] != p['text'] and p['text'] in texts:
            i = texts.index(p['text'])
        p['i'], p['text'] = i, texts[i]
        return i, False
    if now < p['hold']:
        return p['i'] % n, now < p['blank']
    if p['hold']:
        p['hold'], p['i'], p['since'] = 0.0, p['i'] + 1, now
    i = p['i'] % n
    if p['text'] and texts[i] != p['text'] and p['text'] in texts:      # facts arriving from a lookup must not swap what is on show
        i = texts.index(p['text'])
    el, d = now - p['since'], dwell(texts[i])
    ok = _turn_done(texts[i], p['since'], el, d)
    if ok and el >= d + GAP:
        i = (i + 1) % n
        p['since'] = now
        el, d = 0.0, dwell(texts[i])
    p['i'], p['text'] = i, texts[i]
    return i, ok and el >= d


def advance(texts):
    n = len(texts)
    if n <= 0:
        return 0
    p, now = _pick, time.time()
    cur = where(texts)[0]
    p['i'] = (cur + 1) % n
    p['text'], p['since'], p['blank'] = texts[p['i']], now, now + GAP
    p['hold'] = now + GAP + max(HOLD, dwell(texts[p['i']]))
    return p['i']


def current_text(v, lookup=True):
    it = items(v, lookup)
    if not it:
        return ''
    i, blank = where([t for _, t in it])
    return '' if blank else it[i][1]


def artist_pick(v):
    """(text, is_artist): what to show where the artist goes, and whether it is the artist's own name that is showing (or the empty gap before it)."""
    it = items(v, True, True)
    if not it:
        return str(v.get('artist_real') or v.get('artist') or ''), True
    i, blank = where([t for _, t in it])
    return ('' if blank else it[i][1]), it[i][0] == 'Artist'


def artist_text(v):
    """What to show where the artist goes: the artist first, then the chosen facts, in turn (empty for a moment between them)."""
    it = items(v, True, True)
    if not it:
        return str(v.get('artist_real') or v.get('artist') or '')
    i, blank = where([t for _, t in it])
    return '' if blank else it[i][1]
