"""The Screen library: a Screen is a named way for the LCD to look (a template plus its settings). Each one is a file of its own in
the `screens` folder (inside the data folder), so it can be copied, backed up or shared by hand.

    screens/<id>.json = {"id", "name", "template", "favourite", "when", "order", "patch"}

`patch` is a piece of the app's config (the mode and that template's settings); choosing the Screen merges it over the current
config. `favourite` Screens are the ones the remote's layout key flicks through; `when` limits a Screen to tracks or radio streams."""
import json
import os
import re
import time

from util import DATA

DIR = os.path.join(DATA, 'screens')
TEMPLATES = ('nowplaying', 'clock', 'weather', 'headlines', 'trains', 'flights', 'mqtt', 'countdown', 'custom', 'sprites', 'message', 'playlist', 'auto')
WHEN = ('any', 'track', 'stream')
PATCH_KEYS = ('mode', 'np', 'clock', 'weather', 'headlines', 'trains', 'flights', 'mqtt', 'countdown', 'custom', 'sprites', 'playlist',
              'layout', 'font', 'align', 'scroll', 'scrollSpeed', 'lineOpts', 'face', 'px', 'bold', 'lines')
MAX_PATCH = 150000
_ID = re.compile(r'^[a-z0-9][a-z0-9-]{0,39}$')


def _slug(name):
    s = re.sub(r'[^a-z0-9]+', '-', str(name).lower()).strip('-')[:40].strip('-')
    return s or 'screen'


def _path(sid):
    return os.path.join(DIR, sid + '.json')


def _clean(doc, old=None):
    old = old or {}
    if not isinstance(doc, dict):
        raise ValueError('not a screen')
    name = re.sub(r'\s+', ' ', str(doc.get('name') or old.get('name') or '')).strip()[:60]
    if not name:
        raise ValueError('give the screen a name')
    patch = doc['patch'] if 'patch' in doc else old.get('patch', {})
    if not isinstance(patch, dict):
        raise ValueError('bad settings')
    patch = {k: v for k, v in patch.items() if k in PATCH_KEYS}
    if len(json.dumps(patch)) > MAX_PATCH:
        raise ValueError('that screen is too large')
    try:
        order = int(doc.get('order', old.get('order', 0)) or 0)
    except (TypeError, ValueError):
        order = 0
    df = _size(doc.get('designedFor')) if 'designedFor' in doc else None
    if df is None and 'patch' not in doc:
        df = _size(old.get('designedFor'))
    if df is None and _pixel(patch):
        df = _here()                                                    # new or re-saved: made on the display that is connected now
    out = {'id': str(old.get('id') or ''), 'name': name,
            'template': doc.get('template') if doc.get('template') in TEMPLATES else old.get('template', 'custom'),
            'favourite': bool(doc.get('favourite', old.get('favourite', False))),
            'when': doc.get('when') if doc.get('when') in WHEN else old.get('when', 'any'),
            'order': order, 'patch': patch}
    if df:
        out['designedFor'] = df
    return out


def _size(v):
    try:
        w, h = int(v['w']), int(v['h'])
    except (TypeError, ValueError, KeyError):
        return None
    return {'w': w, 'h': h} if 1 <= w <= 512 and 1 <= h <= 32 else None


def _here():
    import display
    return {'w': display.width(), 'h': display.height()}


def _pixel(patch):
    """True when the screen holds hand-placed pixel positions (a Custom layout that is not auto-fit, or Now playing sections): those do not move by themselves."""
    c = patch.get('custom') if isinstance(patch, dict) else None
    if isinstance(c, dict) and any(isinstance(l, dict) and not l.get('autofit') and l.get('widgets') for l in (c.get('layouts') or [])):
        return True
    n = patch.get('np') if isinstance(patch, dict) else None
    return isinstance(n, dict) and n.get('layout') == 'sections' and isinstance(n.get('sections'), dict)


_BUILTIN_H = {1: 8, 2: 16, 3: 32}


def _font_for(font, h):
    """Keep the typeface if its line still fits the new box, else the largest built-in font that does."""
    from util import FONT_H
    if FONT_H.get(font, 16) <= h:
        return font
    best = 1
    for f, fh in _BUILTIN_H.items():
        if fh <= h:
            best = f
    return best


def fit_patch(patch, fw, fh, tw, th):
    """A copy of a screen's settings with every hand-placed position and size rescaled from a fw x fh display to a tw x th one."""
    import copy
    p = copy.deepcopy(patch)
    sx, sy = tw / fw, th / fh

    def box(o, minh):
        x = max(0, min(tw - 1, int(round(o['x'] * sx)))); y = max(0, min(th - 1, int(round(o['y'] * sy))))
        w = max(1, min(tw - x, int(round(o['w'] * sx)))); h = max(1, min(th - y, int(round(o['h'] * sy))))
        o['x'], o['y'], o['w'], o['h'] = x, y, w, max(h, min(minh, th - y))
    c = p.get('custom')
    if isinstance(c, dict):
        for l in c.get('layouts') or []:
            if not isinstance(l, dict) or l.get('autofit'):
                continue
            for w in l.get('widgets') or []:
                if not isinstance(w, dict):
                    continue
                try:
                    box(w, 8)
                except (KeyError, TypeError, ValueError):
                    continue
                if 'font' in w:
                    try:
                        w['font'] = _font_for(int(w['font']), w['h'])
                    except (TypeError, ValueError):
                        pass
                if w.get('px'):
                    w['px'] = max(8, min(int(w['px']), th, 30))
                if w.get('size') in (24, 32) and w['h'] < w['size']:
                    w['size'] = 16
    n = p.get('np')
    if isinstance(n, dict) and isinstance(n.get('sections'), dict):
        for o in n['sections'].values():
            if isinstance(o, dict):
                try:
                    box(o, 8)
                except (KeyError, TypeError, ValueError):
                    pass
    return p


def get(sid):
    if not _ID.match(str(sid)):
        return None
    try:
        with open(_path(sid), encoding='utf-8-sig') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def list_all():
    out = []
    try:
        names = sorted(os.listdir(DIR))
    except OSError:
        return out
    for fn in names:
        if fn.endswith('.json') and _ID.match(fn[:-5]):
            d = get(fn[:-5])
            if d and d.get('name'):
                d['id'] = fn[:-5]
                d['pixel'] = _pixel(d.get('patch') or {})
                if d['pixel']:
                    df = _size(d.get('designedFor'))
                    d['designedAssumed'] = df is None
                    d['designedFor'] = df or {'w': 512, 'h': 32}      # saved before this was recorded: assume the M2000
                    h = _here()
                    d['fits'] = d['designedFor']['w'] == h['w'] and d['designedFor']['h'] == h['h']
                out.append(d)
    out.sort(key=lambda d: (int(d.get('order') or 0), str(d['name']).lower()))
    return out


def put(doc):
    """Create (no id, or one that is not there) or update one screen; returns the saved screen."""
    old = get(str(doc.get('id') or '')) if isinstance(doc, dict) else None
    if old is not None:
        old['id'] = str(doc['id'])
    d = _clean(doc, old)
    if not d['id']:
        base, n = _slug(d['name']), 1
        d['id'] = base
        while os.path.exists(_path(d['id'])):
            n += 1
            d['id'] = f'{base}-{n}'
        if not d['order']:
            d['order'] = 1000000 + int(time.time()) % 100000000
    os.makedirs(DIR, exist_ok=True)
    tmp = _path(d['id']) + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, _path(d['id']))
    return d


def remove(sid):
    if not _ID.match(str(sid)):
        raise ValueError('bad id')
    try:
        os.remove(_path(sid))
    except OSError:
        pass


NP_SEEDS = (
    ('classic', 'Artist and title, time and bar', True), ('wide', 'Wide line with a long bar', True), ('big', 'One big line', False),
    ('countdown', 'Countdown to the end', False), ('album', 'Title, then artist and album', True), ('track', 'Track number and title', False),
    ('art', 'Cover art', True), ('eq', 'Equaliser', True), ('segments', 'Segment bar', True),
)
CLOCK_SEEDS = (('classic', 'Classic', True), ('segments', 'Seven-segment', False), ('dashboard', 'Dashboard', False), ('stacked', 'Stacked', False),
               ('oneline', 'One line', False), ('analogue', 'Analogue', False), ('bigcentre', 'Big centre', False), ('binary', 'Binary', False),
               ('dual', 'Two time zones', False), ('timewx', 'Time and weather', False), ('countdown', 'Countdown', False), ('daybar', 'Day bar', False),
               ('flip', 'Flip', False), ('dualdial', 'Two dials', False), ('ticker', 'Ticker', False))
WX_SEEDS = (('icon', 'Icon and temperature', True), ('big', 'Big temperature', False), ('forecast', 'Forecast', False), ('compact', 'Compact', False),
            ('hilo', 'High and low', False), ('wind', 'Wind', False), ('rain', 'Rain', False), ('minimal', 'Minimal', False))


STANDBY_PRESETS = (
    ('Standby: Blank screen', {'mode': 'message', 'layout': 'two', 'font': 2, 'align': 'center', 'lines': ['', '', '', '']}),
    ('Standby: In standby', {'mode': 'message', 'layout': 'two', 'font': 2, 'align': 'center', 'lines': ['In standby', '', '', '']}),
)


def ensure_presets():
    """The two Screens offered for standby (a blank display, or the words "In standby"): made if they are not there, never overwritten."""
    for name, patch in STANDBY_PRESETS:
        if not get(_slug(name)):
            put({'name': name, 'template': 'message', 'patch': patch, 'order': 900})


def seed(cfg):
    """First run only (no screens folder yet): one Screen for each layout the app already offers, plus the user's own layouts."""
    if os.path.isdir(DIR):
        return
    n = [0]

    def add(name, tpl, patch, fav=False):
        n[0] += 1
        put({'name': name, 'template': tpl, 'patch': patch, 'favourite': fav, 'order': n[0]})
    for k, nm, fav in NP_SEEDS:
        add('Now playing: ' + nm, 'nowplaying', {'mode': 'nowplaying', 'np': {'layout': k}}, fav)
    for k, nm, fav in CLOCK_SEEDS:
        add('Clock: ' + nm, 'clock', {'mode': 'clock', 'clock': {'template': k}}, fav)
    for k, nm, fav in WX_SEEDS:
        add('Weather: ' + nm, 'weather', {'mode': 'weather', 'weather': {'layout': k, 'cycle': False}}, fav)
    add('Headlines', 'headlines', {'mode': 'headlines'})
    add('Train departures', 'trains', {'mode': 'trains'})
    add('Overhead flights', 'flights', {'mode': 'flights'})
    add('Sprites', 'sprites', {'mode': 'sprites'})
    add('Auto: Now playing, otherwise the clock', 'auto', {'mode': 'auto'})
    for lay in (cfg.get('custom') or {}).get('layouts') or []:
        if isinstance(lay, dict) and lay.get('name'):
            add('Custom: ' + str(lay['name']), 'custom', {'mode': 'custom', 'custom': {'active': str(lay['name']), 'layouts': [lay]}})
    for lay in (cfg.get('np') or {}).get('designs') or []:
        if isinstance(lay, dict) and lay.get('name'):
            add('Now playing: ' + str(lay['name']), 'nowplaying', {'mode': 'nowplaying', 'np': {'layout': 'design:' + str(lay['name']), 'designs': [lay]}})


def embed(cfg):
    """Screens made before they carried their own layout (they only named one): copy the layout into the Screen's file, so the file is complete."""
    lays = {str(l.get('name')): l for l in (cfg.get('custom') or {}).get('layouts') or [] if isinstance(l, dict)}
    dess = {str(l.get('name')): l for l in (cfg.get('np') or {}).get('designs') or [] if isinstance(l, dict)}
    for sc in list_all():
        pt = sc.get('patch') or {}
        cu, np = pt.get('custom'), pt.get('np')
        changed = False
        if isinstance(cu, dict) and cu.get('active') and not cu.get('layouts') and cu['active'] in lays:
            cu['layouts'] = [lays[cu['active']]]
            changed = True
        if isinstance(np, dict) and str(np.get('layout', '')).startswith('design:') and not np.get('designs') and str(np['layout'])[7:] in dess:
            np['designs'] = [dess[str(np['layout'])[7:]]]
            changed = True
        if changed:
            try:
                put(sc)
            except (ValueError, OSError):
                pass
