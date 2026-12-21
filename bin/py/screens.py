"""Headlines and Trains screens, the Playlist, scene selection and the display loop."""
import contextlib
import copy
import display
import json
import math
import queue
import threading
import os
import re
import time
import urllib.parse

import fonts
import ha
import link
import mqtt
import nowplaying
import npview
import countdown
import flights
import tface
import weather
from clock import add_clock_scene
from config import get_custom_layout
from engine import adapt_widgets, add_custom_scene, add_message_scene, invoke_custom_pass
from feeds import HEADLINE_FEEDS, headline_list, split_text_lines, train_list
from net import http_get, http_json
from nowplaying import add_now_playing_scene
from sprites import add_sprite_scene
import screenlib
from util import CONF, DATA, FONT_H, S, cfg_override, format_fit, format_text, new_elem, save_json

# ------------------------------------------------------------------ Headlines
HL = {'sums': [], 'times': [], 'channel': '', 'key': None, 'ok': False, 'at': 0.0, 'tryAt': 0.0, 'error': '', 'items': []}


def headline_url():
    h = S.cfg['headlines']
    for f in h.get('feeds', []):
        if f['id'] == h['feed']:
            return str(f['url'])
    return ''


def update_headlines():
    c = S.cfg
    if not (c['mode'] == 'headlines' or playlist_has('headlines') or c['clock']['template'] == 'ticker'):
        return
    h = HL
    url = headline_url()
    if h['key'] != url:
        h.update(key=url, ok=False, items=[], at=0.0, tryAt=0.0)
    if h['ok'] and time.time() - h['at'] < 15 * 60:
        return
    if time.time() - h['tryAt'] < 120:
        return
    h['tryAt'] = time.time()
    try:
        if not re.match(r'^https?://', url):
            raise RuntimeError('Enter the feed address (starting https://) in the Headlines tab')
        xml = http_get(url, 12)
        sums, times = [], []
        items = headline_list(xml, 15, sums, times)
        m = re.search(r'<channel[^>]*>.*?<title[^>]*>(?:<!\[CDATA\[)?\s*([^<\]]+)', xml, re.S)
        h['channel'] = m.group(1).strip() if m else ''
        if not items:
            raise RuntimeError('No headlines found in that feed')
        h.update(items=items, sums=sums, times=times, ok=True, at=time.time(), error='')
    except Exception as e:
        h['error'] = str(e)


def add_headlines_scene(s):
    cfg = S.cfg['headlines']
    h = HL
    S.group = 'hl'
    if not h['ok'] or not h['items']:
        msg = f"Headlines unavailable: {h['error']}" if h['error'] else 'Fetching headlines...'
        s.append(new_elem('hl-msg', 0, 0, display.width(), display.height(), ['font 2', f'text c {(display.height() - 16) // 2} "{format_text(format_fit(msg, 60))}"']))
        return
    n = len(h['items'])
    # typeface, size and font exactly as on the other text screens: a custom typeface if one is chosen (and usable), else a built-in Roku font
    face, px, bold, font = str(cfg['face']), int(cfg['px']), bool(cfg['bold']), int(cfg['font'])
    if face and not fonts.font_text(face, px, bold, '0', 32):
        face = ''
    if font not in FONT_H:
        font = 2
    lh = fonts.font_text(face, px, bold, '0', 32)['h'] if face else FONT_H[font]
    lh = max(1, min(32, int(lh)))

    def fix(t):                                                # the built-in fonts have no pound sign
        return t if face else t.replace(chr(163), 'GBP')

    def widget(wid, x, y, w, text, scroll):
        return {'id': wid, 'type': 'text', 'x': x, 'y': y, 'w': w, 'h': lh, 'font': font, 'align': str(cfg['align']), 'text': text, 'fmt': '', 'entity': '', 'icon': '',
                'size': 16, 'attach': True, 'face': face, 'px': px, 'bold': bold, 'scroll': scroll, 'dir': str(cfg['dir']), 'speed': int(cfg['speed']), 'enabled': True}
    ws = []
    W, H = display.width(), display.height()
    if face:
        def measure(t):
            r = fonts.font_text(face, px, bold, t, 32)
            return int(r['w']) if r else 0
    else:
        def measure(t):
            return fonts.text_w(t, font)
    x0 = 4 if cfg['style'] != 'scroll' else 0
    ttl = ''
    if cfg.get('showFeed'):                                    # the feed's name sits at the left, the headline follows it
        ttl = str(cfg.get('feedTitle') or '').strip()
        if not ttl:
            ttl = next((f['name'] for f in cfg.get('feeds', []) if f['id'] == cfg['feed']), '') or (h.get('channel') or 'News')
        ttl = fix(ttl)
        tw = measure(ttl + ':')
        ws.append(dict(widget('hlt', x0, int(math.floor((H - lh) / 2)) if cfg['style'] == 'scroll' else 0, tw + 2, ttl + ':', False), align='left'))
        x0 += tw + 8
    avail = max(20, W - x0 - (0 if cfg['style'] == 'scroll' else 4))
    if cfg['style'] == 'scroll':                               # one continuous ticker of every headline
        ws.append(widget('hl0', x0, int(math.floor((H - lh) / 2)), avail, fix('   //   '.join(h['items'][k] + (' - ' + h['sums'][k] if cfg.get('showSummary') and k < len(h.get('sums') or []) and h['sums'][k] else '') for k in range(n))), True))
    elif cfg['style'] == 'list':                               # several numbered headlines at once, a page of them at a time
        sec = max(3, int(cfg['seconds']))
        nrows = max(1, int(math.floor(H / lh)))
        pages = max(1, int(math.ceil(n / nrows)))
        pg = int(time.time() // sec) % pages
        y0 = int(math.floor((H - nrows * lh) / 2))
        for k in range(nrows):
            i = pg * nrows + k
            if i >= n:
                break
            t = f'{i + 1}. ' + fix(h['items'][i])
            while len(t) > 4 and measure(t) > avail:
                t = t[:-1]
            ws.append(widget(f'hl{k}', x0, y0 + k * lh, avail, t, False))
        S.group = f"hl:list:{face}|{px}|{bold}|{font}|{cfg['align']}|{lh}|{nrows}"
        invoke_custom_pass(ws, None, s, False)
        return
    else:                                                      # one headline at a time, wrapped over as many lines as fit
        sec = max(3, int(cfg['seconds']))
        sums = h.get('sums') or []
        use_sum = bool(cfg.get('showSummary')) and any(sums)
        ssec = int(sec * 1.5) if use_sum else 0                # the summary is longer, so it stays a little longer
        pos = time.time() % (n * (sec + ssec))
        i = int(pos // (sec + ssec)); phase = pos - i * (sec + ssec)
        txt = h['items'][i]
        if use_sum and phase >= sec and i < len(sums) and sums[i]:
            txt = sums[i]
        max_lines = max(1, min(4, int(math.floor(H / lh))))
        age = ''
        if cfg['style'] == 'age':                              # how long ago the story was published, at the right of the first line
            tm = (h.get('times') or [None] * n)
            t0 = tm[i] if i < len(tm) else None
            if t0:
                d = max(0, int(time.time() - t0))
                age = 'now' if d < 90 else f'{d // 60}m' if d < 5400 else f'{d // 3600}h' if d < 172800 else f'{d // 86400}d'
        aw = measure(age) + 8 if age else 0
        lines = split_text_lines(fix(txt), avail - aw, max_lines, measure)
        y0 = int(math.floor((H - len(lines) * lh) / 2))
        for k, ln in enumerate(lines):
            ws.append(widget(f'hl{k}', x0, y0 + k * lh, avail - aw, ln, False))
        if age:
            ws.append(dict(widget('hla', x0 + avail - aw + 8, y0, aw - 8, age, False), align='right'))
        if ttl:
            ws[0]['y'] = y0                                    # the title lines up with the first line of the headline
    S.group = f"hl:{cfg['style']}:{face}|{px}|{bold}|{font}|{cfg['align']}|{cfg['dir']}|{lh}|{ttl}"
    invoke_custom_pass(ws, None, s, False)


# ------------------------------------------------------------------ Trains
TR = {'key': None, 'ok': False, 'at': 0.0, 'tryAt': 0.0, 'error': '', 'data': None}
_crs = {}
HUXLEY = 'https://huxley2.azurewebsites.net'


def resolve_crs(q):
    """'SOU' stays as is; a name ('Southampton Central') is looked up."""
    if re.match(r'^[A-Za-z]{3}$', q):
        return q.upper()
    if q not in _crs:
        r = http_json(f'{HUXLEY}/crs/' + urllib.parse.quote(q), 10)
        if not r:
            raise RuntimeError(f'Station not found: {q}')
        _crs[q] = str(r[0]['crsCode'])
    return _crs[q]


def update_trains():
    c = S.cfg
    if not (c['mode'] == 'trains' or playlist_has('trains')):
        return
    t = TR
    key = f"{c['trains']['station']}|{c['trains']['to']}"
    if t['key'] != key:
        t.update(key=key, ok=False, data=None, at=0.0, tryAt=0.0)
    if t['ok'] and time.time() - t['at'] < 60:
        return
    if time.time() - t['tryAt'] < (30 if t['ok'] else 90):
        return
    t['tryAt'] = time.time()
    tok = ''
    try:
        with open(os.path.join(CONF, 'rail-token.txt'), 'r', encoding='utf-8-sig') as f:
            tok = f.read().strip()
    except OSError:
        pass
    try:
        crs = resolve_crs(str(c['trains']['station']))
        u = f'{HUXLEY}/departures/{crs}'
        if c['trains']['to']:
            u += '/to/' + resolve_crs(str(c['trains']['to']))
        u += '/6?expand=true'
        if re.match(r'^[\w-]{8,64}$', tok):
            u += '&accessToken=' + tok
        d = train_list(http_json(u, 12), 4)
        if not d['station']:
            d['station'] = str(c['trains']['station'])
        t.update(data=d, ok=True, at=time.time(), error='')
    except Exception as e:
        m = str(e)
        mm = re.search(r'error: (\d\d\d)', m)
        if mm and not tok:
            t['error'] = 'add a free token in Settings'
        elif mm:
            t['error'] = f'train service error ({mm.group(1)})'
        else:
            t['error'] = m


def add_trains_scene(s):
    t = TR
    S.group = 'tr'
    W, H = display.width(), display.height()
    if not t['ok'] or not t['data']:
        msg = f"Trains unavailable: {t['error']}" if t['error'] else 'Fetching departures...'
        s.append(new_elem('tr-msg', 0, 0, W, H, ['font 2', f'text c {(H - 16) // 2} "{format_text(format_fit(msg, W // 8))}"']))
        return
    svc = t['data']['services']
    if not svc:
        s.append(new_elem('tr-none', 0, 0, W, H, ['font 2', f"text c {(H - 16) // 2} \"{format_text(format_fit('No departures: ' + t['data']['station'], W // 8))}\""]))
        return
    cfg = S.cfg['trains']
    F = tface.Face(cfg)
    nrows = max(1, H // F.lh)
    rows = []                                                       # each row: (the time, the destination or platform, the right-hand text)
    if cfg['layout'] == 'next':                                     # only the next train, over two lines
        v = svc[0]
        rows = [(v['time'], v['dest'], ''), ('', ('Platform ' + v['plat']) if v['plat'] else '', v['status'])]
    else:
        rows = [(v['time'], v['dest'], ((('Plat ' + v['plat'] + '  ') if v['plat'] else '') + v['status'])) for v in svc]
    pages = int(math.ceil(len(rows) / nrows))
    pg = int(math.floor(time.time() / (4 if cfg['layout'] == 'next' else 8)) % pages)
    y0 = (H - nrows * F.lh) // 2
    tw = F.w('00:00') if any(r[0] for r in rows) else 0
    ws = []
    for i, (tm, mid, right) in enumerate(rows[pg * nrows:(pg + 1) * nrows]):
        y = y0 + i * F.lh
        right = F.fix(right)
        rw = min(F.w(right), W // 2) if right else 0
        xm = 4 + (tw + 10 if tw else 0)
        if tm:
            ws.append(F.widget(f'tt{i}', 4, y, tw + 2, tm))
        if right:
            ws.append(F.widget(f'tr{i}', W - 4 - rw, y, rw + 2, F.fit(right, rw), 'right'))
        mw = W - 4 - xm - (rw + 10 if rw else 0)
        if mid and mw > 8:
            ws.append(F.widget(f'td{i}', xm, y, mw, F.fit(mid, mw)))
    S.group = f"tr:{F.key}|{cfg['layout']}|{pg}"
    invoke_custom_pass(ws, None, s, False)


# ------------------------------------------------------------------ MQTT
def add_mqtt_scene(s):
    cfg = S.cfg['mqtt']
    S.group = 'mq'
    M = mqtt.M
    if not M['ok'] or not M['at']:
        msg = f"MQTT: {M['error']}" if M['error'] and M['error'] != 'connecting' else ('Waiting for a message on ' + cfg['topic'] if M['ok'] else 'Connecting to MQTT...')
        s.append(new_elem('mq-msg', 0, 0, display.width(), display.height(), ['font 2', f'text c {(display.height() - 16) // 2} "{format_text(format_fit(msg, 60))}"']))
        return
    face, px, bold, font = str(cfg['face']), int(cfg['px']), bool(cfg['bold']), int(cfg['font'])
    if face and not fonts.font_text(face, px, bold, '0', 32):
        face = ''
    if font not in FONT_H:
        font = 2
    lh = fonts.font_text(face, px, bold, '0', 32)['h'] if face else FONT_H[font]
    lh = max(1, min(32, int(lh)))

    def fix(t):
        return t if face else t.replace(chr(163), 'GBP').replace(chr(176), 'o')

    val = mqtt.value_text(cfg) + str(cfg['unit'])
    label = str(cfg['label']).strip()
    if face:
        def measure(t):
            r = fonts.font_text(face, px, bold, t, 32)
            return int(r['w']) if r else 0
    else:
        def measure(t):
            return fonts.text_w(t, font)
    max_lines = max(1, min(4, int(math.floor(32 / lh))))
    scroll = bool(cfg['scroll'])
    if scroll:                                                 # one continuous line that scrolls
        lines = [fix((label + ' ' if label else '') + val)]
        max_lines = 1
    elif label and cfg['stack'] and max_lines >= 2:
        raw = [label, val]
        lines = [split_text_lines(fix(t), 504, 1, measure)[0] if t else '' for t in raw]
    else:
        lines = split_text_lines(fix((label + ' ' if label else '') + val), 504, max_lines, measure)
    y0 = int(math.floor((32 - len(lines) * lh) / 2))
    ws = []
    for k, ln in enumerate(lines):
        ws.append({'id': f'mq{k}', 'type': 'text', 'x': 4, 'y': y0 + k * lh, 'w': 504, 'h': lh, 'font': font, 'align': str(cfg['align']), 'text': ln, 'fmt': '', 'entity': '',
                   'icon': '', 'size': 16, 'attach': True, 'face': face, 'px': px, 'bold': bold, 'scroll': scroll, 'dir': str(cfg['dir']), 'speed': int(cfg['speed']), 'enabled': True})
    S.group = f"mq:{face}|{px}|{bold}|{font}|{cfg['align']}|{lh}|{scroll}|{cfg['dir']}|{cfg['speed']}|{'/'.join(lines)}"   # a changed value changes the group: the screen is cleared first
    invoke_custom_pass(adapt_widgets(ws), None, s, False)


# ------------------------------------------------------------------ Playlist
_SCD = {}                                       # sid -> (read at, screen file): a step that shows a Screen reads its file at most every two seconds
_STEPM = {}                                     # sid -> (config object, screen file, merged config): the Screen laid over the live config, rebuilt only when either changes


def step_screen(st):
    sid = str(st.get('sid') or '')
    hit = _SCD.get(sid)
    if not hit or time.time() - hit[0] > 2:
        hit = (time.time(), screenlib.get(sid))
        _SCD[sid] = hit
    return hit[1]


def step_config(st):
    """The live config with a Screen step's settings laid over it (None if that Screen is gone)."""
    sc = step_screen(st)
    if not sc:
        return None
    sid = str(st.get('sid'))
    hit = _STEPM.get(sid)
    if hit and hit[0] is S.cfg and hit[1] is sc:
        return hit[2]
    m = merged_config(sc.get('patch') or {})
    _STEPM[sid] = (S.cfg, sc, m)
    return m


def _step_mode(st):
    """The kind of display a step shows ('weather', 'nowplaying', 'custom'...); a Screen step takes it from the Screen."""
    if st['screen'] != 'screen':
        return st['screen']
    sc = step_screen(st)
    return str(((sc or {}).get('patch') or {}).get('mode') or '')


def _live_steps():
    """The steps of every playlist that can be on the display: the Screen playlist when it is the mode, and the one for "nothing is playing" when that is chosen."""
    c = S.cfg
    out = []
    if c['mode'] == 'playlist':
        out += c['playlist']['steps']
    if c.get('idleScreen') == '@playlist':
        out += c['idlePlaylist']['steps']
    if c.get('standbyScreen') == '@playlist' and S.standby:
        out += c['standbyPlaylist']['steps']
    return out


def playlist_has(screen):
    return any(st['enabled'] and _step_mode(st) == screen for st in _live_steps())


def custom_uses(prefix):
    """Does any layout that could be on screen use widgets whose type starts with prefix?"""
    c = S.cfg
    names = []
    if c['mode'] == 'custom':
        names = [c['custom']['active']]
    elif c['mode'] == 'auto':
        names = [c['custom']['autoPlaying'], c['custom']['autoIdle']]
    elif c['mode'] == 'playlist' or c.get('idleScreen') == '@playlist' or (c.get('standbyScreen') == '@playlist' and S.standby):
        names = [st['layout'] for st in _live_steps() if st['enabled'] and st['screen'] == 'custom']
        for st in _live_steps():                                   # a Screen step that is hand-arranged carries its own layout
            if st['enabled'] and st['screen'] == 'screen':
                pt = ((step_screen(st) or {}).get('patch') or {})
                for l in ((pt.get('custom') or {}).get('layouts') or []) + ((pt.get('np') or {}).get('designs') or []):
                    if isinstance(l, dict) and any(str(w.get('type')).startswith(prefix) for w in (l.get('widgets') or [])):
                        return True
    for n in names:
        if not n:
            continue
        l = get_custom_layout(n)
        if l and any(str(w['type']).startswith(prefix) for w in l['widgets']):
            return True
    return False


def _eligible_steps(steps):
    """The (index, step) pairs that can be shown right now: not switched off, not for tracks while nothing plays, not a deleted Screen."""
    elig = []
    np_active = None
    for i, st in enumerate(steps):
        if not st['enabled']:
            continue
        if st['screen'] == 'screen':
            sc = step_screen(st)
            if not sc:
                continue                                           # the Screen was deleted
            v = npview.np_view()
            kind = ('stream' if v['tot'] <= 0 else 'track') if v['active'] else 'idle'
            if sc.get('when') in ('track', 'stream') and sc['when'] != kind:
                continue                                           # the Screen is only for tracks / radio
            if _step_mode(st) == 'nowplaying' and st['skipIdle'] and kind == 'idle':
                continue
        if st['screen'] == 'nowplaying' and st['skipIdle']:
            if np_active is None:
                np_active = bool(npview.np_view()['active'])
            if not np_active:
                continue
        if st['screen'] == 'custom' and not get_custom_layout(str(st['layout'])):
            continue
        elig.append((i, st))
    return elig


def get_playlist_step():
    steps = S.cfg['playlist']['steps']
    elig = _eligible_steps(steps)
    if not elig:
        S.pl_now = {'idx': -1, 'left': 0}
        return None
    total = sum(int(st['seconds']) for _, st in elig)
    t = (time.time() - S.pl_start) % max(1, total)
    for i, st in elig:
        sec = int(st['seconds'])
        if t < sec:
            S.pl_now = {'idx': i, 'left': int(math.ceil(sec - t)), 'trans': str(st['transition'])}
            return st
        t -= sec
    return None


def add_playlist_scene(s, c):
    if not npview.np_view()['active']:                          # the Screen playlist is "when playing": with nothing playing the "nothing is playing" behaviour takes over
        S.pl_now = {'idx': -1, 'left': 0}
        add_idle_scene(s)
        return
    st = get_playlist_step()
    if not st:
        S.group = 'pl:empty'
        s.append(new_elem('pl-empty', 0, 0, display.width(), display.height(), ['font 2', f'text c {(display.height() - 16) // 2} "Playlist is empty"']))
        return
    _draw_step(s, c, st)


def get_idle_step(key='idlePlaylist'):
    """The step of the "nothing is playing" (or standby) playlist to show now (the playlist runs on the clock time, so it keeps cycling whatever else happens)."""
    elig = _eligible_steps(S.cfg[key]['steps'])
    if not elig:
        return None
    total = sum(int(st['seconds']) for _, st in elig)
    t = time.time() % max(1, total)
    for _, st in elig:
        sec = int(st['seconds'])
        if t < sec:
            return st
        t -= sec
    return elig[-1][1]


def _first_idle_step(key='idlePlaylist'):
    elig = _eligible_steps(S.cfg[key]['steps'])
    return elig[0][1] if elig else None


def _draw_step(s, c, st):
    scr = st['screen']
    if scr == 'screen':                                            # one of the Screens from the Screens page
        m = step_config(st)
        if not m or m['mode'] in ('playlist', 'off'):
            S.group = 'pl:missing'
            s.append(new_elem('pl-missing', 0, 0, display.width(), display.height(), ['font 2', f'text c {(display.height() - 16) // 2} "Screen not available"']))
            return
        with cfg_override(m):
            _scene_for_mode(s, m)
        S.group = f"plscr:{st['sid']}:{S.group}"
    elif scr == 'weather':
        weather.add_weather_scene(s)
    elif scr == 'headlines':
        add_headlines_scene(s)
    elif scr == 'trains':
        add_trains_scene(s)
    elif scr == 'flights':
        flights.add_flights_scene(s)
    elif scr == 'mqtt':
        add_mqtt_scene(s)
    elif scr == 'countdown':
        countdown.add_countdown_scene(s, c)
    elif scr == 'nowplaying':
        add_now_playing_scene(s)
    elif scr == 'message':
        add_message_scene(s, c)
    elif scr == 'sprites':
        add_sprite_scene(s)
    elif scr == 'custom':
        add_custom_scene(s, str(st['layout']))
    else:
        add_clock_scene(s, c)


def roku_own():
    """True when the chosen Now Playing layout is the Roku's own screen and the Now Playing screen is the one that would be shown."""
    c = S.cfg
    if S.standby or c['np']['layout'] != 'roku' or c['np']['source'] != 'device':      # the Roku's own screen cannot show a simulated track (and standby shows its own Screen)
        return False
    if c['mode'] == 'nowplaying':
        return True
    return c['mode'] == 'auto' and npview.np_view()['active'] and not c['custom']['autoPlaying']


def is_released():
    """True while the display belongs to the Roku's own screen (off, powered off, paused, or the Roku's own Now Playing layout)."""
    return S.cfg['mode'] == 'off' or bool(S.blank) or roku_own() or time.time() < S.pause_until


def _roku_redraw():
    """The Roku does not repaint its own screen when the app lets go of it; flipping its view mode and back makes it."""
    import threading
    import rcp

    def ask(cmd):
        jid = rcp.request({'ch': 'b', 'cmds': [cmd]})
        for _ in range(30):
            j = rcp.job_json(jid, 'b')
            if j['done']:
                return j['results'][0]['lines'][0] if j['results'] and j['results'][0]['lines'] else ''
            time.sleep(0.1)
        return ''

    def run():
        try:
            time.sleep(3)
            cur = 'full' if ask('GetVisualizerMode').endswith('full') else 'partial'
            ask('SetVisualizerMode ' + ('partial' if cur == 'full' else 'full'))
            time.sleep(0.3)
            ask('SetVisualizerMode ' + cur)
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()


def wait_active():
    """True while the \"selecting a track\" message is up: until the new track is playing (another title, or the same one started again), or a few seconds have passed."""
    if time.time() >= S.wait_until:
        return False
    title, el, t0 = S.wait_ref
    n = S.np or {}
    if time.time() - t0 > 0.8 and 'Play' in str(n.get('state') or ''):
        import npview
        if str(n.get('title') or '') != title or npview.hms_seconds(n.get('el') or '0:00:00') < el - 1:
            S.wait_until = 0.0
            return False
    return True


def _wait_line():
    t = (S.wait_text or 'Selecting Track').replace(chr(34), '')
    return t if len(t) > 26 else t + ' - Please Wait'                # a long line (a playlist's name) has no room for the second half


def add_wait_scene(s):
    S.group = 'wait'
    s.append(new_elem('wait', 0, 0, display.width(), display.height(), ['font 2', f'text c {(display.height() - 16) // 2} "{_wait_line()}"']))


def demo_active():
    return bool(S.demo)


_DEMO_M = {}


_DEMO_LAST = [None]


def add_demo_scene(s):
    """The scene of the Demo that is on now (demo.py holds the script): drawn by the same code that draws the real screens."""
    import demo
    import weather
    cur = demo.current()
    if not cur:
        return
    _, patch, sid = cur
    if sid in demo.NEEDS_WEATHER and not weather.WX['ok']:               # no live weather (no place set, or no internet): show a sample so the scene still means something
        weather.WX.update(ok=True, data=dict(demo.SAMPLE_WEATHER), at=time.time(), error='', demo=True)
    if sid == 'mycustom':
        demo.seed_facts()
    ck = f"{(S.demo or {}).get('kind', 'full')}:{sid}"
    hit = _DEMO_M.get(ck)
    if not hit or hit[0] is not S.cfg:
        hit = (S.cfg, merged_config(patch))
        _DEMO_M[ck] = hit
    m = hit[1]
    if sid != _DEMO_LAST[0]:
        _DEMO_LAST[0] = sid
        if sid == 'sprites':                                                 # the chomper starts his run as the scene appears, so the sound effects line up with him
            import sprites
            sprites.reset_sprite()
    with cfg_override(m):
        _scene_for_mode(s, m)
    S.group = f'demo:{sid}:{S.group}'


def diag_active():
    d = S.diag
    return bool(d) and time.time() < d['until']


def add_diag_scene(s):
    """The diagnostics' progress, laid out for the connected display, built from small pieces so that an update draws only what changed.
    The title and the bar's frame are drawn once. The bar is a row of little blocks, one element each, so a step adds one block and nothing
    else moves. The count is one element per character, so only the digit that changed is redrawn. Only the step line is redrawn as a
    whole. M2000 (512 x 32): title, bar and count on line one, the step on line two. M1000 / M1001 (280 x 16): two lines of the small
    font. A text-only M500 has room for one line."""
    d = S.diag
    n, tot = int(d['n']), max(1, int(d['total']))
    lab = str(d['label']).replace(chr(34), "'").replace('Roku remote: ', 'remote ').replace('Roku shell: ', 'shell ').replace('Roku list: ', 'list ').replace('Roku help: ', 'help ')
    W, H = display.width(), display.height()
    S.group = 'diag'
    if display.profile()['text']:                                     # M500: one line of text only
        S.wait_text = 'Diagnostics done' if d['done'] else f'Diagnostics {n}/{tot}'
        add_wait_scene(s)
        S.group = 'diag'
        return
    count = 'done' if d['done'] else f'{n}/{tot}'
    if H >= 32:                                                       # M2000
        bx, bw, cw = 118, W - 118 - 74, 7
        cells = (bw - 4) // cw
        lit = cells if d['done'] else min(cells, cells * n // tot)
        s.append(new_elem('dg-t', 4, 0, 112, 16, ['font 2', 'text 4 0 "Diagnostics"']))
        s.append(new_elem('dg-f', bx, 3, bw, 11, [f'framerect {bx} 3 {bw} 11']))
        for k in range(lit):                                          # one block per step of progress: a new one is drawn, the others are left alone
            s.append(new_elem(f'dg-c{k}', bx + 2 + k * cw, 5, cw - 1, 7, [f'rect {bx + 2 + k * cw} 5 {cw - 1} 7']))
        nx = bx + bw + 6
        for k, ch in enumerate(count.ljust(6)):                       # the count, a character at a time, so only a changed digit is redrawn
            s.append(new_elem(f'dg-n{k}', nx + k * 9, 0, 9, 16, ['font 2', f'text {nx + k * 9} 0 "{ch}"']))
        s.append(new_elem('dg-l', 4, 17, W - 8, 15, ['font 2', f'text 4 17 "{lab[:62]}"']))
        return
    s.append(new_elem('dg-t', 0, 0, 66, 8, ['font 1', 'text 0 0 "Diagnostics"']))                    # M1000 / M1001
    for k, ch in enumerate(count.ljust(6)):
        s.append(new_elem(f'dg-n{k}', 72 + k * 6, 0, 6, 8, ['font 1', f'text {72 + k * 6} 0 "{ch}"']))
    s.append(new_elem('dg-l', 0, 8, W, 8, ['font 1', f'text 0 8 "{lab[:44]}"']))


def add_volume_scene(s, v):
    """A volume bar, shown for a moment after the volume is changed from the page."""
    W = display.width()
    v = max(0, min(100, int(v)))
    S.group = 'volume'
    bx, bw = 112, W - 112 - 64
    n = int((bw - 4) * v / 100)
    s.append(new_elem('vol-l', 8, 8, 100, 16, ['font 2', 'text 8 8 "Volume"']))
    s.append(new_elem('vol-b', bx, 6, bw, 20, [f'framerect {bx} 6 {bw} 20'] + ([f'rect {bx + 2} 8 {n} 16'] if n else [])))
    s.append(new_elem('vol-n', bx + bw + 8, 4, 56, 24, ['font 2', f'text {bx + bw + 8} 8 "{v}"']))


STANDBY_FILE = os.path.join(CONF, 'standby.json')


def load_standby():
    try:
        with open(STANDBY_FILE, encoding='utf-8') as f:
            S.standby = bool(json.load(f).get('on'))
    except (OSError, ValueError):
        S.standby = False


def set_standby(on):
    """The power button: standby stops whatever is playing and shows the standby Screen; switching on again puts the display back as it was
    (the mode and Screen were never changed, so there is nothing to restore)."""
    on = bool(on)
    if on and not S.standby:
        try:
            import rcp
            rcp.request({'ch': 's', 'cmds': ['Stop']})
        except Exception:
            pass
    S.standby = on
    S.standby_at = time.time()
    S.next_try = 0.0
    try:
        save_json(STANDBY_FILE, {'on': on})
    except OSError:
        pass


def add_standby_scene(s):
    c = S.cfg
    sid = str(c.get('standbyScreen') or '')
    if sid == '@playlist':                                     # a playlist of screens that cycles in standby
        st = get_idle_step('standbyPlaylist')
        if st:
            _IDLE_DEPTH[0] += 1                                # a Now playing step cannot show anything in standby: it would fall back to the clock
            try:
                _draw_step(s, c, st)
            finally:
                _IDLE_DEPTH[0] -= 1
            S.group = f"standbypl:{st['id']}:{S.group}"
            return
        sid = ''
    m = step_config({'sid': sid}) if sid else None
    if m and m['mode'] not in ('nowplaying', 'auto', 'playlist', 'off'):
        with cfg_override(m):
            _scene_for_mode(s, m)
        S.group = f'standby:{sid}:{S.group}'
        return
    S.group = 'standby:blank'
    s.append(new_elem('standby', 0, 0, display.width(), display.height(), []))


def add_idle_scene(s):
    """What the display shows while nothing is playing: the Screen chosen for that (a clock by default), never a Now playing layout."""
    c = S.cfg
    if _IDLE_DEPTH[0]:                                         # an idle step that itself wants the Now playing screen: do not loop, show the clock
        add_clock_scene(s, c)
        return
    _IDLE_DEPTH[0] += 1
    try:
        _add_idle_scene(s, c)
    finally:
        _IDLE_DEPTH[0] -= 1


_IDLE_DEPTH = [0]


def _add_idle_scene(s, c):
    sid = str(c.get('idleScreen') or '')
    if sid == '@playlist':                                     # a playlist of screens that cycles while nothing is playing
        st = get_idle_step() if S.cfg.get('mode') == 'playlist' else _first_idle_step()   # Scroll off: stay on the first idle screen instead of cycling
        if st:
            _draw_step(s, c, st)
            S.group = f"idlepl:{st['id']}:{S.group}"
            return
        sid = ''
    m = step_config({'sid': sid}) if sid else None
    if m and m['mode'] not in ('nowplaying', 'auto', 'playlist', 'off'):
        with cfg_override(m):
            _scene_for_mode(s, m)
        S.group = f'idle:{sid}:{S.group}'
        return
    add_clock_scene(s, c)
    S.group = f'idle:clock:{S.group}'


nowplaying.IDLE_HOOK[0] = add_idle_scene


def _scene_for_mode(s, c):
    """The elements for whatever the config's mode shows (not the volume bar)."""
    mode = c['mode']
    if mode == 'sprites':
        add_sprite_scene(s)
    elif mode == 'message':
        add_message_scene(s, c)
    elif mode == 'clock':
        add_clock_scene(s, c)
    elif mode == 'nowplaying':
        add_now_playing_scene(s)
    elif mode == 'weather':
        weather.add_weather_scene(s)
    elif mode == 'headlines':
        add_headlines_scene(s)
    elif mode == 'trains':
        add_trains_scene(s)
    elif mode == 'flights':
        flights.add_flights_scene(s)
    elif mode == 'mqtt':
        add_mqtt_scene(s)
    elif mode == 'countdown':
        countdown.add_countdown_scene(s, c)
    elif mode == 'custom':
        add_custom_scene(s, c['custom']['active'])
    elif mode == 'playlist':
        add_playlist_scene(s, c)
    elif mode == 'auto':
        wx_turn = c['weather']['rotate'] and weather.WX['ok'] and int(math.floor(time.time() / int(c['weather']['rotateSec'])) % 2) == 1
        if npview.np_view()['active']:
            if c['custom']['autoPlaying']:
                add_custom_scene(s, c['custom']['autoPlaying'])
            else:
                add_now_playing_scene(s)
        elif wx_turn:
            weather.add_weather_scene(s)
        elif c['custom']['autoIdle']:
            add_custom_scene(s, c['custom']['autoIdle'])
        else:
            add_idle_scene(s)


def font_test_pages(spec=None):
    """Every character of each built-in Roku font, as pages of whole rows: (font, set name, [rows of text])."""
    sets = (('ASCII', ''.join(chr(i) for i in range(32, 127) if i != 92)), ('Latin-1', ''.join(chr(i) for i in range(161, 256))))
    pages = []
    if spec and spec.get('rawfont'):                               # an unlisted Roku font number, to see whether the Roku has it
        f = int(spec['rawfont'])
        return [(f, 'ASCII', ['!#$%&()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRS', 'TUVWXYZ[]^_abcdefghijklmnopqrstuvwxyz{|}~'])]
    if spec and spec.get('face'):                                  # one of the app's typefaces at a size, normal or bold, instead of the Roku's own fonts
        F = tface.Face(spec)
        if not F.face:
            raise ValueError('That typeface is not available')
        for name, chars in sets:
            rows, cur = [], ''
            for ch in chars:
                if cur and F.w(cur + ch) > 508:
                    rows.append(cur)
                    cur = ''
                cur += ch
            if cur:
                rows.append(cur)
            n = max(1, 32 // F.lh)
            for i in range(0, len(rows), n):
                pages.append((F.face, name, rows[i:i + n]))
        return pages
    for f in (1, 2, 11, 12, 14, 3):
        nrows = max(1, 32 // FONT_H[f])
        for name, chars in sets:
            rows, cur = [], ''
            for ch in chars:
                if cur and fonts.text_w(cur + ch, f) > 508:
                    rows.append(cur)
                    cur = ''
                cur += ch
            if cur:
                rows.append(cur)
            for i in range(0, len(rows), nrows):
                pages.append((f, name, rows[i:i + nrows]))
    return pages


def add_font_test_scene(s, ft):
    if ft.get('glyph'):                                            # glyph capture: characters (each followed by an I, to measure its advance) spaced across the display
        g = ft['glyph']
        for i, code in enumerate(g['codes']):
            x = g['x0'] + i * g['step']
            txt = chr(code) if g.get('alone') else chr(code) + 'I'
            s.append(new_elem(f'gl{i}', x, 0, g['step'], 32, [f'font {g["font"]}', f'text {x} 0 "{txt}"']))
        S.group = f"glyph:{g['font']}:{g['codes'][0]}:{g.get('alone')}"
        return
    pages = font_test_pages(ft)
    f, name, rows = pages[max(0, min(len(pages) - 1, int(ft.get('page') or 0)))]
    if ft.get('face'):
        F = tface.Face(ft)
        ws = [F.widget(f'ft{i}', 0, i * F.lh, 512, r) for i, r in enumerate(rows)]
        S.group = f"fonttest:{F.key}:{name}:{ft.get('page')}"
        invoke_custom_pass(ws, None, s, False)
        return
    for i, r in enumerate(rows):                                  # drawn in short pieces: a long text command may be cut short by the Roku
        y = i * FONT_H.get(f, 16)
        cmds, x, k = [f'font {f}'], 0, 0
        while k < len(r):
            j = k + 1 if r[k] == chr(92) else min(len(r), k + 24)       # a backslash on its own, in case it is read as an escape
            if r[k] != chr(92):
                j = min(j, r.find(chr(92), k) if chr(92) in r[k:j] else j)
            seg = r[k:j]
            cmds.append(f'text {x} {y} "{format_text(seg)}"')
            x += fonts.text_w(seg, f)
            k = j
        s.append(new_elem(f'ft{i}', 0, y, 512, FONT_H.get(f, 16), cmds))
    S.group = f'fonttest:{f}:{name}:{ft.get("page")}'


def build_scene():
    s = []
    c = S.cfg
    S.group = ''
    if S.fonttest:
        add_font_test_scene(s, S.fonttest)
    elif S.standby:
        add_standby_scene(s)
    elif time.time() < S.vol_until:
        add_volume_scene(s, S.vol_val)
    elif demo_active():
        add_demo_scene(s)
    elif diag_active():
        add_diag_scene(s)
    elif wait_active():
        add_wait_scene(s)
    else:
        S.has_np = False
        _scene_for_mode(s, c)
        if c['np'].get('infoOn') and (S.group.startswith('np:') or S.has_np):          # a screen with the song on it: the facts screen may take its place for a while
            v = npview.np_view()
            if v.get('active'):
                import trackinfo
                fs = trackinfo.screen_fact(v)
                if fs:
                    s = []
                    nowplaying.add_fact_screen(s, fs[0], fs[1])
    S.elems = s
    S.scene = [cmd for e in s for cmd in ([f"clip {e['x']} {e['y']} {e['w']} {e['h']}"] + e['cmds'] + ['clip off'])]               # flat command list, used by the page preview


# ------------------------------------------------------------------ jobs that borrow the display loop's scene builders
_JOBS = queue.Queue()


def run_in_display(fn, timeout=10.0):
    """Run fn() on the display thread, between two passes: it may then borrow the live config and the scene builders without racing the display."""
    box, ev = {}, threading.Event()
    _JOBS.put((fn, box, ev))
    if not ev.wait(timeout):
        raise ValueError('the display is busy, try again')
    if 'err' in box:
        raise box['err']
    return box.get('val')


def run_jobs():
    while True:
        try:
            fn, box, ev = _JOBS.get_nowait()
        except queue.Empty:
            return
        try:
            box['val'] = fn()
        except Exception as e:                  # handed back to the web thread that asked
            box['err'] = e
        ev.set()


def _merge(a, b):
    """Lay a Screen's patch over a config; the layouts and designs a patch carries are added by name rather than replacing the lists."""
    for k, v in b.items():
        if k in ('layouts', 'designs') and isinstance(a.get(k), list) and isinstance(v, list):
            for d in v:
                i = next((j for j, x in enumerate(a[k]) if isinstance(x, dict) and isinstance(d, dict) and x.get('name') == d.get('name')), -1)
                if i < 0:
                    a[k].append(copy.deepcopy(d))
                else:
                    a[k][i] = copy.deepcopy(d)
        elif isinstance(v, dict) and isinstance(a.get(k), dict):
            _merge(a[k], v)
        else:
            a[k] = copy.deepcopy(v)
    return a


LIVE = None                       # while a screen is being designed: {'cfg': the config to show, 'until': when to stop unless the page says again}; the Roku shows it without saving anything


def merged_config(patch, bare=False):
    import config
    base = copy.deepcopy(S.cfg)
    if bare and isinstance(patch, dict) and isinstance((patch.get('custom') or {}).get('layouts'), list):
        base['custom']['layouts'] = []                    # a picture of one screen needs only that screen's own layouts (the app keeps at most 20, so a full list could push it out)
    _merge(base, patch if isinstance(patch, dict) else {})
    return config.normalise(base, S.cfg['ip'])


SAMPLE_TRACK = {'source': 'simulated', 'artist': 'Artist name', 'title': 'Track title', 'album': 'Album title', 'track': '4', 'length': '3:59', 'startAt': '1:12', 'loop': True,
                'stationIcon': False}


def _scene_for(merged):
    """The flat command list a config would draw right now (display thread only). The live config and scene are put back afterwards."""
    keep = (S.group, getattr(S, 'elems', []), S.scene, S.vol_until)
    S.vol_until = 0
    S.sample_art = not getattr(S, 'pv_device', False)        # a device mirror shows the real cover and icons; any other picture shows the sample ones
    try:
        with cfg_override(merged):                 # only this (the display) thread sees the other config; the web threads keep the real one
            es = []                                # draw what the screen itself shows: not the Roku's standby, volume bar or "selecting a track" overlays, which would make every picture look the same
            S.group = ''
            _scene_for_mode(es, S.cfg)
            S.elems = es
            S.scene = [cmd for e in es for cmd in ([f"clip {e['x']} {e['y']} {e['w']} {e['h']}"] + e['cmds'] + ['clip off'])]
        return list(S.scene)
    finally:
        S.sample_art = False
        S.group, S.elems, S.scene, S.vol_until = keep


def _sample_weather():
    place = str(S.cfg['weather']['place']).split(',')[0].strip() or 'Your town'
    return {'ok': True, 'at': time.time(), 'tryAt': time.time(), 'error': '', 'key': S.cfg['weather']['place'], 'geo': {'lat': 51.0, 'lon': -1.0, 'name': place},
            'data': {'name': place, 'temp': 18.0, 'feels': 16.0, 'hum': 64, 'wind': 9, 'dir': 225.0, 'code': 2,
                     'days': [{'time': '2026-12-03', 'code': 2, 'min': 11.0, 'max': 19.0, 'pop': 20}, {'time': '2026-12-04', 'code': 61, 'min': 9.0, 'max': 15.0, 'pop': 70},
                              {'time': '2026-12-05', 'code': 0, 'min': 6.0, 'max': 14.0, 'pop': 5}]}}


SAMPLE_HEADLINES = ['Sample headline: the first story appears here', 'A second sample headline, a little longer so you can see how it wraps on two lines',
                    'Third sample headline: weather, sport or news']
SAMPLE_SUMMARIES = ['A short summary of the first story sits under its headline.', 'Another summary, used by the layouts that show one.', 'And a third.']
SAMPLE_TRAINS = {'station': 'Sample Station', 'services': [
    {'time': '12:15', 'dest': 'London Waterloo', 'plat': '3', 'status': 'On time', 'bad': False}, {'time': '12:27', 'dest': 'Portsmouth Harbour', 'plat': '1', 'status': 'Exp 12:31', 'bad': True},
    {'time': '12:40', 'dest': 'Bournemouth', 'plat': '2', 'status': 'On time', 'bad': False}, {'time': '12:52', 'dest': 'London Waterloo', 'plat': '4', 'status': 'Cancelled', 'bad': True}]}


SAMPLE_FLIGHTS = {'name': 'Home', 'total': 3, 'planes': [
    {'call': 'BAW117', 'type': 'B789', 'reg': 'G-ZBKA', 'alt': 36000, 'gs': 482, 'nm': 4.2, 'brg': 40, 'airline': 'British Airways',
     'route': {'from': 'LHR', 'to': 'JFK', 'fromName': 'London', 'toName': 'New York', 'airline': 'British Airways'}},
    {'call': 'EZY83CK', 'type': 'A320', 'reg': 'G-UZHA', 'alt': 11500, 'gs': 310, 'nm': 7.9, 'brg': 200, 'airline': 'easyJet', 'route': None}]}


@contextlib.contextmanager
def _sample_data():
    """While the pictures are drawn the weather, headlines, departures and MQTT value are made-up samples (the live ones are put back afterwards),
    so every picture looks the same whatever is online and nothing has to be fetched."""
    saved = [(d, dict(d)) for d in (weather.WX, HL, TR, mqtt.M, flights.FL)]
    try:
        weather.WX.update(_sample_weather())
        HL.update(ok=True, at=time.time(), tryAt=time.time(), error='', items=list(SAMPLE_HEADLINES), sums=list(SAMPLE_SUMMARIES), channel='Sample News')
        TR.update(ok=True, at=time.time(), tryAt=time.time(), error='', data=copy.deepcopy(SAMPLE_TRAINS))
        flights.FL.update(ok=True, at=time.time(), tryAt=time.time(), error='', data=copy.deepcopy(SAMPLE_FLIGHTS))
        yield
    finally:
        for d, old in saved:
            d.clear()
            d.update(old)


def _sample_mqtt(cfg):
    """A sample value for the MQTT screen: a number, or a JSON message holding one where the screen reads a field."""
    payload = '21.5'
    key = str(cfg.get('key') or '').strip()
    if key:
        v = 21.5
        for part in reversed(key.split('.')):
            v = [v] if part.isdigit() and int(part) == 0 else {part: v}
        payload = json.dumps(v)
    mqtt.M.update(ok=True, error='', at=time.time(), count=1, topic=str(cfg.get('topic') or 'sample/topic'), payload=payload)


_PV = {}                                        # id -> (key, time, picture): a screen's picture is only drawn again when it or the settings behind it change


def preview_scenes(items, model=None, sample=None, animate=False):
    """items = [(id, patch)]: a small picture of each screen, drawn with a sample track. Returns {id: {scene, w, h}} (None where a screen can't be drawn on its own)."""
    import hashlib

    def job():
        out = {}
        base = {k: v for k, v in S.cfg.items() if k not in ('mode', 'screen')}
        display.FORCE['model'] = model if model in display.PROFILES else None
        fonts.PV['on'] = bool(animate)                                                  # an animated preview keeps its own scroll positions and is never taken from the cache
        try:
            return _job(out, base)
        finally:
            fonts.PV['on'] = False
            display.FORCE['model'] = None
            S.sample_fact = ''
            S.pv_device = False

    def _job(out, base):
        with _sample_data():
            for sid, patch in items:
                pk = sid + '@' + model if model else sid
                try:
                    dev = bool((sample or {}).get('source') == 'device')              # the editor's "mirror the device" choice: draw what is playing on the Roku now, not a sample track
                    live_np = [S.np.get('state'), S.np.get('title'), S.np.get('el'), S.np.get('shuffle'), S.np.get('repeat')] if dev else None
                    key = hashlib.sha1(json.dumps([patch, base, model, sample, live_np], sort_keys=True, default=str).encode()).hexdigest()
                    hit = None if animate else _PV.get(pk)
                    if hit and hit[0] == key and time.time() - hit[1] < 300:
                        out[sid] = hit[2]
                        continue
                    m = merged_config(patch, True)
                    if m['mode'] in ('playlist', 'off'):
                        out[sid] = None
                        continue
                    S.pv_device = dev
                    if not dev:
                        m['np'].update(SAMPLE_TRACK)
                        m['np'].update({k: str(v)[:200] for k, v in (sample or {}).items() if k in ('artist', 'title', 'album') and str(v).strip()})          # the person's own sample words for the editor's picture
                        S.sample_fact = str((sample or {}).get('fact') or '')[:400]
                        if (sample or {}).get('kind') == 'radio':
                            m['np']['simRadio'] = True                                   # preview it as a radio stream
                    _sample_mqtt(m['mqtt'])
                    out[sid] = {'scene': _scene_for(m), 'w': display.width(), 'h': display.height()}
                    if not animate:
                        _PV[pk] = (key, time.time(), out[sid])
                except Exception:
                    out[sid] = None
        return out
    return run_in_display(job)


def widget_previews(types):
    """A tiny picture of each kind of part (drawn with sample data), for the editor's tray of parts: {type: {scene, w, h}}."""
    import config
    items = []
    for spec in types:
        t, _, fmt = spec.partition(':')                    # 'sprite:wizard' = a sprite part with that character
        if t not in config.WIDGET_TYPE_MAP:
            continue
        w = config.new_widget(t, 0, 0, fmt=fmt)
        if t in ('np-art', 'wx-icon', 'analogue'):
            w['w'] = 32
        elif t == 'sprite':
            w['w'] = 48
        t = spec
        items.append(('w:' + t, {'mode': 'custom', 'custom': {'active': 'P', 'layouts': [{'name': 'P', 'autofit': False, 'widgets': [w]}]}}))
    out = preview_scenes(items)
    return {k[2:]: v for k, v in out.items()}


def _extra_parts(m):
    """The other screens as parts (for 'copy to Custom'): sprites, trains, headlines, flights, some more clocks, and the Now playing sections. None if there is no way."""
    import config
    from config import new_widget
    W, H = display.width(), display.height()
    mode = m['mode']

    def sty(wd, cfg):
        if cfg.get('face'):
            wd.update(face=cfg['face'], px=cfg.get('px') or 14, bold=bool(cfg.get('bold')))
        return wd

    def mk(t, x, y, w, cfg, fmt='', scroll=False, align='left', font=None, h=16):
        wd = new_widget(t, x, y, w, font or int(cfg.get('font') or 2), align=align, fmt=fmt, h=h)
        wd['scroll'] = scroll
        return sty(wd, cfg)
    if mode == 'sprites':
        ch = str(m['sprites'].get('character') or 'random')
        fm = (config.WIDGET_TYPE_MAP['sprite'].get('fmts') or ['random'])
        wd = new_widget('sprite', 0, 0, W, 2, fmt=ch if ch in fm else 'random', h=H)
        wd['speed'] = int(m['sprites'].get('speed') or 25)
        return [wd]
    if mode == 'trains':
        c = m['trains']
        lh = 16
        n = max(1, H // lh)
        ws = []
        for i in range(n):
            f = f'Train {i + 1}'
            y = (H - n * lh) // 2 + i * lh
            ws += [mk('tr-time', 4, y, 50, c, f), mk('tr-dest', 64, y, W - 64 - 164, c, f, True), mk('tr-status', W - 4 - 150, y, 150, c, f, False, 'right')]
        return ws
    if mode == 'headlines':
        c = m['headlines']
        st = str(c.get('style') or '')
        if st == 'scroll':
            return [mk('hl-text', 0, (H - 16) // 2, W, c, 'All, scrolling', True)]
        if st == 'list':
            return [mk('hl-text', 4, (H - 2 * 16) // 2 + i * 16, W - 8, c, f'Headline {i + 1}') for i in range(max(1, min(3, H // 16)))]
        return [mk('hl-text', 4, (H - 16) // 2, W - 8, c, 'Rotating', True)]
    if mode == 'flights':
        c = m['flights']
        return [mk('fl-top', 4, 0, W - 84, c, '', True), mk('fl-detail', 4, 16, W - 8, c, '', True), mk('fl-count', W - 74, 0, 70, c, '', False, 'right')]
    if mode == 'clock':
        cl = m['clock']
        tpl = str(cl['template'])
        tf = ('HH:mm:ss' if cl['seconds'] else 'HH:mm') if cl['h24'] else ('hh:mm:ss' if cl['seconds'] else 'hh:mm')
        if tpl in ('segments', 'bigcentre'):
            return [new_widget('time', 0, 0, W, 3, align='center', fmt=tf, h=32)]
        if tpl == 'dashboard':
            return [new_widget('time', 8, 0, 250, 3, fmt=tf, h=32), new_widget('date', 280, 0, W - 288, 2, fmt='dddd'), new_widget('date', 280, 16, W - 288, 2, fmt='d MMMM yyyy')]
        if tpl == 'ticker':
            hl = new_widget('hl-text', 190, (H - 16) // 2, W - 194, 2, fmt='All, scrolling')
            hl['scroll'] = True
            return [new_widget('time', 8, 0, 170, 3, fmt=tf, h=32), hl]
        if tpl == 'timewx':
            return [new_widget('time', 8, 0, 200, 3, fmt=tf, h=32), new_widget('date', 220, 0, 140, 2, fmt='dddd'), new_widget('date', 220, 16, 140, 2, fmt='d MMM'),
                    new_widget('wx-icon', 372, 0, 32, 2, h=32), new_widget('wx-temp', 412, 0, 100, 3, h=32)]
        return None
    if mode == 'nowplaying' and str(m['np']['layout']) == 'sections':
        import nowplaying
        A, T, M = nowplaying._np_styles()
        sc = m['np'].get('sections') or {}
        ws = []
        for key, typ, st in (('artist', 'np-artist', A), ('title', 'np-title', T)):
            q = sc.get(key) or {}
            if q.get('enabled', True):
                ws.append(nowplaying.np_widget('np-' + key, typ, int(q['x']), int(q['y']), int(q['w']), int(q['h']), st, str(q.get('align') or 'left'), '', True))
        q = sc.get('time') or {}
        if q.get('enabled', True):
            wd = nowplaying.np_widget('np-time', 'np-timebar', int(q['x']), int(q['y']), int(q['w']), int(q['h']), M, str(q.get('align') or 'left'))
            wd['fmt'] = 'Elapsed / total'
            ws.append(wd)
        return ws or None
    return None


def convert_to_parts(patch, name):
    """A Now playing or Clock screen as a hand-arranged layout (its parts, in its own typefaces): returns (name, patch of a Custom screen)."""
    def job():
        import nowplaying
        import clock
        import weather
        m = merged_config(patch)
        with cfg_override(m):
            if m['mode'] == 'nowplaying':
                ws = nowplaying.np_template_widgets(m['np'])
            elif m['mode'] == 'clock' and str(m['clock']['template']) in ('classic', 'stacked', 'oneline', 'analogue'):
                ws = clock.clock_custom_widgets(m)[0]
            elif m['mode'] == 'weather':
                ws = weather.weather_custom_widgets(m)
            elif m['mode'] == 'message':
                import engine
                ws = engine.message_widgets(m)
            elif m['mode'] == 'countdown':
                ws = countdown.parts(m)
            else:
                ws = None
            if ws is None:
                ws = _extra_parts(m)
        return ws
    ws = run_in_display(job)
    if not ws:
        raise ValueError('That screen is drawn specially, so it cannot be split into parts yet. Cannot be copied: the Binary, Dual time zone, Countdown, Day progress, Flip and Analogue wide clocks, and the Roku Default Now playing view. Everything else can.')
    have = {str(l.get('name')) for l in (S.cfg.get('custom') or {}).get('layouts') or [] if isinstance(l, dict)}
    nm, i = (name or 'Arranged copy')[:40], 2
    base = nm
    while nm in have:
        nm = f'{base[:36]} {i}'
        i += 1
    return nm, {'mode': 'custom', 'custom': {'active': nm, 'layouts': [{'name': nm, 'widgets': ws, 'autofit': False}]}}


# ------------------------------------------------------------------ the display loop body
def update_display():
    if time.time() < S.next_try:
        return
    c = S.cfg
    np_needed = (c['mode'] in ('nowplaying', 'auto')) or custom_uses('np-') or playlist_has('nowplaying') or S.standby
    npview.update_now_playing(np_needed)
    if S.standby and c['np']['source'] == 'device' and time.time() - S.standby_at > 8 and npview.np_view()['active']:
        set_standby(False)                                      # something started playing on the Roku itself: wake up
    weather.update_weather((c['mode'] == 'weather') or (c['mode'] == 'auto' and c['weather']['rotate']) or custom_uses('wx-') or playlist_has('weather') or c['clock']['template'] in ('timewx', 'ticker'))
    update_headlines()
    update_trains()
    flights.update_flights(c['mode'] == 'flights' or playlist_has('flights'))
    mqtt.update_mqtt(c['mode'] == 'mqtt' or playlist_has('mqtt') or custom_uses('mqtt-'))
    if custom_uses('ha-'):
        ha.update_ha()
    build_scene()
    trans = None
    if c['mode'] == 'playlist':
        pi = S.pl_now['idx']
        if pi != S.pl_last_idx:
            if S.pl_last_idx != -9 and pi >= 0 and S.pl_now.get('trans') and S.pl_now['trans'] != 'cut':
                trans = S.pl_now['trans']
            S.pl_last_idx = pi
    else:
        S.pl_last_idx = -9
    h = '\n'.join(S.scene) + '|' + S.group
    try:
        own = roku_own()
        if own and not S.own_prev:
            _roku_redraw()
        S.own_prev = own
        if not S.fonttest and (c['mode'] == 'off' or S.blank or own or time.time() < S.pause_until):           # off / powered off from the remote: the Roku shows its own screen (its clock)           # off, or paused for a few minutes (the brightness controls)
            if S.shell or h != S.last_hash:
                link.release_display()
            S.last_hash = h
            S.last_error = ''
        elif h != S.last_hash or S.fresh or S.clear_next:
            if trans and not S.fresh and S.shell:
                link.transition_out(trans)
                S.fresh = True
                S.reveal = trans
            link.send_to_roku()
            S.last_hash = h
            S.last_error = ''
        elif S.shell and time.time() - S.last_ping > 6:
            link.send_batch(['color 1'])                            # keep-alive / detects a dead link
            S.last_ping = time.time()
    except Exception as e:
        S.last_error = str(e)
        link.close_shell()
        S.next_try = time.time() + 3
