"""Weather (Open-Meteo, free, no key): fetch every 15 min, icons built from shapes, and the Weather scene."""
import display
import math
import re
import time
import urllib.parse
from datetime import datetime

import fonts
from fonts import format_fit_px
from net import http_json
from rectcover import cover
from util import FONT_ADV, S, format_fit, format_text, new_elem

WX = {'key': None, 'ok': False, 'at': 0.0, 'tryAt': 0.0, 'error': '', 'geo': None, 'data': None}
WX_DESC = {0: 'Clear sky', 1: 'Mainly clear', 2: 'Partly cloudy', 3: 'Overcast', 45: 'Fog', 48: 'Freezing fog',
           51: 'Light drizzle', 53: 'Drizzle', 55: 'Heavy drizzle', 56: 'Freezing drizzle', 57: 'Freezing drizzle',
           61: 'Light rain', 63: 'Rain', 65: 'Heavy rain', 66: 'Freezing rain', 67: 'Freezing rain',
           71: 'Light snow', 73: 'Snow', 75: 'Heavy snow', 77: 'Snow grains', 80: 'Light showers', 81: 'Showers', 82: 'Heavy showers',
           85: 'Snow showers', 86: 'Snow showers', 95: 'Thunderstorm', 96: 'Thunder and hail', 99: 'Thunder and hail'}
DEG = chr(176)


def wx_kind(code):
    if code == 0:
        return 'clear'
    if code in (1, 2):
        return 'partly'
    if code == 3:
        return 'cloud'
    if code in (45, 48):
        return 'fog'
    if code in (71, 73, 75, 77, 85, 86):
        return 'snow'
    if code >= 95:
        return 'storm'
    return 'rain'


def update_weather(needed):
    c = S.cfg
    w = WX
    if not needed:
        return
    place = str(c['weather']['place'])
    if w['key'] != place:
        w.update(key=place, ok=False, geo=None, at=0.0, tryAt=0.0, data=None)
    if w['ok'] and time.time() - w['at'] < 15 * 60:
        return
    if time.time() - w['tryAt'] < 120:
        return
    w['tryAt'] = time.time()
    try:
        if not w['geo']:
            m = re.match(r'^\s*(-?\d+(\.\d+)?)\s*,\s*(-?\d+(\.\d+)?)\s*$', place)
            if m:
                w['geo'] = {'lat': float(m.group(1)), 'lon': float(m.group(3)), 'name': 'Custom'}
            else:
                g = http_json('https://geocoding-api.open-meteo.com/v1/search?count=1&language=en&name=' + urllib.parse.quote(place), 12)
                if not g.get('results'):
                    raise RuntimeError(f'Place not found: {place}')
                r0 = g['results'][0]
                w['geo'] = {'lat': float(r0['latitude']), 'lon': float(r0['longitude']), 'name': str(r0['name'])}
        u = ('https://api.open-meteo.com/v1/forecast?latitude={}&longitude={}&current=temperature_2m,apparent_temperature,relative_humidity_2m,'
             'weather_code,wind_speed_10m,wind_direction_10m&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max'
             '&timezone=auto&forecast_days=3&wind_speed_unit=mph').format(repr(w['geo']['lat']), repr(w['geo']['lon']))
        r = http_json(u, 12)
        d = r['daily']
        days = [{'time': d['time'][i], 'code': int(d['weather_code'][i]), 'min': float(d['temperature_2m_min'][i]),
                 'max': float(d['temperature_2m_max'][i]), 'pop': int(d['precipitation_probability_max'][i] or 0)} for i in range(len(d['time']))]
        cur = r['current']
        w['data'] = {'name': w['geo']['name'], 'temp': float(cur['temperature_2m']), 'feels': float(cur['apparent_temperature']),
                     'hum': int(cur['relative_humidity_2m']), 'wind': int(round(cur['wind_speed_10m'])), 'dir': float(cur['wind_direction_10m']),
                     'code': int(cur['weather_code']), 'days': days}
        w['ok'] = True
        w['at'] = time.time()
        w['error'] = ''
    except Exception as e:
        w['error'] = str(e)
        if not w['ok']:
            w['geo'] = None


# ---- icons: 16x16 masks built from shapes, drawn at 2x (32 px) with the same rectangle cover the sprites use
_icon_cache = {}


def _px(m, x, y, on=True):
    if x < 0 or x > 15 or y < 0 or y > 15:
        return
    if on:
        m[y] |= 1 << x
    else:
        m[y] &= ~(1 << x)


def _disc(m, cx, cy, r, on=True):
    for y in range(16):
        for x in range(16):
            if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                _px(m, x, y, on)


def _cloud(m, dx, dy, g=0, on=True):
    _disc(m, 5 + dx, 9 + dy, 3.2 + g, on)
    _disc(m, 9 + dx, 7 + dy, 4 + g, on)
    _disc(m, 12 + dx, 10 + dy, 2.8 + g, on)
    for y in range(int(round(9 + dy)), int(round(12 + dy + g)) + 1):
        for x in range(int(round(3 + dx - g)), int(round(13 + dx + g)) + 1):
            _px(m, x, y, on)


def _sun(m, cx, cy, r, r1, r2):
    _disc(m, cx, cy, r)
    for k in range(8):
        a = k * math.pi / 4
        d = r1
        while d <= r2:
            _px(m, int(round(cx + d * math.sin(a))), int(round(cy - d * math.cos(a))))
            d += 1


def icon_rects(kind):
    if kind not in _icon_cache:
        m = [0] * 16
        if kind == 'clear':
            _sun(m, 7.5, 7.5, 3.2, 5.2, 7)
        elif kind == 'partly':
            _sun(m, 5, 5, 2.6, 4.4, 5.6)
            _cloud(m, 1, 3, 1.2, False)
            _cloud(m, 1, 3)
        elif kind == 'cloud':
            _cloud(m, 0, 1)
        elif kind == 'rain':
            _cloud(m, 0, -3)
            for x in (4, 8, 12):
                _px(m, x, 11); _px(m, x - 1, 12); _px(m, x, 13); _px(m, x - 1, 14)
        elif kind == 'snow':
            _cloud(m, 0, -3)
            for p in ((4, 11), (8, 13), (12, 11), (6, 14), (10, 15)):
                _px(m, p[0], p[1]); _px(m, p[0] + 1, p[1]); _px(m, p[0], p[1] - 1)
        elif kind == 'storm':
            _cloud(m, 0, -3)
            for p in ((9, 10), (10, 10), (8, 11), (9, 11), (7, 12), (8, 12), (9, 12), (10, 12), (8, 13), (9, 13), (7, 14), (8, 14)):
                _px(m, p[0], p[1])
        elif kind == 'fog':
            for row in (3, 6, 9, 12):
                for x in range(2 + (row % 2) * 2, 12 + (row % 2) * 2 + 1):
                    _px(m, x, row); _px(m, x, row + 1)
        flat = cover(m, 16)
        _icon_cache[kind] = [tuple(flat[i:i + 4]) for i in range(0, len(flat), 4)]
    return _icon_cache[kind]


def add_wx_icon(s, eid, x, kind):
    cmds = [f'rect {x + 2 * q[0]} {2 * q[1]} {2 * q[2]} {2 * q[3]}' for q in icon_rects(kind)]
    s.append(new_elem(eid, x, 0, 32, 32, cmds))


_TF = None                                    # the typeface chosen for the weather's 16 px text while a scene is built (None = the Roku's own Zurich Bold 16)
_TXT = re.compile(r'^text (-?\d+) (-?\d+) "(.*)"$')


class _Tf:
    def __init__(self, cfg):
        import tface
        f = tface.Face({'face': cfg.get('face'), 'px': cfg.get('px'), 'bold': cfg.get('bold'), 'font': cfg.get('font') if cfg.get('font') in (2, 11, 12, 14) else 2})
        self.f = f
        self.adv = FONT_ADV[f.font]

    def w(self, t):
        return self.f.w(t)

    def text(self, x, y, t, width):
        """Commands that draw t at x, y in the chosen typeface, cut to fit width."""
        t = self.f.fit(t, max(1, width))
        if not t:
            return []
        if self.f.face:
            r = fonts.font_text(self.f.face, self.f.px, self.f.bold, t, 16)
            return fonts.font_cmds(r, x, y) if r else []
        return [f'font {self.f.font}', f'text {x} {y} "{t}"']


def _active(cfg):
    c = {'face': cfg.get('face') or '', 'px': cfg.get('px') or 14, 'bold': bool(cfg.get('bold')), 'font': cfg.get('font') or 2}
    if not c['face'] and c['font'] not in (11, 12, 14):
        return None                                                       # the default: nothing to change
    return _Tf(c)


def _retype(elems, start):
    """Redraw the 16 px text of the elements added since start in the chosen typeface."""
    tf = _TF
    if tf is None:
        return
    for e in elems[start:]:
        out, cur, changed = [], None, False
        for c in e['cmds']:
            if c.startswith('font '):
                cur = c
                continue
            m = _TXT.match(c) if c.startswith('text ') else None
            if cur == 'font 2' and m:
                x = int(m.group(1))
                out += tf.text(x, int(m.group(2)), m.group(3), e['x'] + e['w'] - x)
                changed = True
            else:
                if cur and c.startswith('text '):
                    out.append(cur)
                out.append(c)
        if changed:
            e['cmds'] = out
            e['key'] = chr(10).join(out) + f"|{e['x']},{e['y']},{e['w']},{e['h']}"


def wx_text(x, y, font, text):
    """Text with a drawn degree sign (the fonts' own glyph is not relied on). Only use after fixed-width digits."""
    tf = _TF if font == 2 else None
    adv = FONT_ADV[font]
    ds = 6 if font == 3 else 4
    dy = 5 if font == 3 else 3
    cmds = [] if tf else [f'font {font}']
    parts = text.split(DEG)
    for i, p in enumerate(parts):
        if p:
            if tf:
                cmds += tf.text(x, y, p, 512)
                x += tf.w(p)
            else:
                cmds.append(f'text {x} {y} "{p}"')
                x += len(p) * adv
        if i < len(parts) - 1:
            cmds.append(f'framerect {x} {y + dy} {ds} {ds}')
            x += ds + 2
    return {'cmds': cmds, 'end': x}


def fmt_temp(c, units):
    v = c * 9 / 5 + 32 if units == 'F' else c
    return str(int(round(v)))


def compass(deg):
    return ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'][int(round(deg / 45)) % 8]


LAYOUTS = ('icon', 'big', 'forecast', 'compact', 'hilo', 'wind', 'rain', 'minimal')


def current_layout(cfg):
    """The layout the user chose; the weather never changes it by itself."""
    return cfg['layout']


def _day_name(day, i):
    if i == 0:
        return 'Today'
    return datetime.strptime(day['time'], '%Y-%m-%d').strftime('%a')


def _dtext(x, y, font, text):
    """wx_text for the small fonts: font 1 (8 px high) gets a smaller drawn degree sign."""
    if font != 1:
        return wx_text(x, y, font, text)
    adv = FONT_ADV[1]
    cmds = ['font 1']
    parts = text.split(DEG)
    for i, p in enumerate(parts):
        if p:
            cmds.append(f'text {x} {y} "{p}"')
            x += len(p) * adv
        if i < len(parts) - 1:
            cmds.append(f'framerect {x} {y} 3 3')
            x += 5
    return {'cmds': cmds, 'end': x}


def _icon16(s, eid, x, kind):
    s.append(new_elem(eid, x, 0, 16, 16, [f'rect {x + q[0]} {q[1]} {q[2]} {q[3]}' for q in icon_rects(kind)]))


def add_weather_compact(s, layout, d, kind, desc, t, u):
    """The same layouts for a display 16 pixels high (M1000, M1001): one line of the 16 px font, or two lines of the 8 px font."""
    W = display.width()
    fit = lambda txt, x: format_text(format_fit(txt, max(1, (W - x) // 6)))
    fe = fmt_temp(d['feels'], u)
    if layout in ('big', 'minimal', 'compact'):
        tt = wx_text(0, 0, 2, f'{t}{DEG}{u}')
        tw = tt['end']
        if layout == 'compact':
            dtxt = format_text(format_fit(f"{d['name']}: {desc}", max(1, (W - tw - 24) // 8)))
            x = 4
        else:
            dtxt = format_text(format_fit(desc, max(1, (W - tw - 24) // 8)))
            x = max(0, (W - (tw + 16 + 8 * len(dtxt))) // 2) if layout == 'minimal' else 8
        tt = wx_text(x, 0, 2, f'{t}{DEG}{u}')
        s.append(new_elem('temp', x, 0, tt['end'] - x + 2, 16, tt['cmds']))
        s.append(new_elem('desc', tt['end'] + 12, 0, W - tt['end'] - 12, 16, ['font 2', f'text {tt["end"] + 12} 0 "{dtxt}"']))
    elif layout == 'rain':
        cw = W // 3
        for i in range(min(3, len(d['days']))):
            day = d['days'][i]
            x0 = i * cw + 4
            s.append(new_elem(f'r-n{i}', x0, 0, cw - 4, 8, ['font 1', f'text {x0} 0 "{_day_name(day, i)[:5]} {day["pop"]}%"']))
            bw = cw - 12
            n = int((bw - 4) * max(0, min(100, day['pop'])) / 100)
            s.append(new_elem(f'r-b{i}', x0, 9, bw, 7, [f'framerect {x0} 9 {bw} 7'] + ([f'rect {x0 + 2} 11 {n} 3'] if n else [])))
    elif layout == 'forecast':
        cw = W // 3
        for i in range(min(3, len(d['days']))):
            day = d['days'][i]
            x0 = i * cw + 4
            name = 'Today' if i == 0 else ('Tmrw' if i == 1 else datetime.strptime(day['time'], '%Y-%m-%d').strftime('%a'))
            s.append(new_elem(f'fn{i}', x0, 0, cw - 4, 8, ['font 1', f'text {x0} 0 "{name}"']))
            a = _dtext(x0, 8, 1, f"{fmt_temp(day['min'], u)}/{fmt_temp(day['max'], u)}{DEG} {day['pop']}%")
            s.append(new_elem(f'ft{i}', x0, 8, cw - 4, 8, a['cmds']))
    else:                                                           # icon, hilo, wind: a small icon, the temperature, two small lines of detail
        _icon16(s, 'icon', 2, kind)
        tt = wx_text(22, 0, 2, f'{t}{DEG}{u}')
        s.append(new_elem('temp', 22, 0, tt['end'] - 22 + 2, 16, tt['cmds']))
        x0 = tt['end'] + 10
        if layout == 'hilo':
            day = d['days'][0]
            l1 = _dtext(x0, 0, 1, f"High {fmt_temp(day['max'], u)}{DEG}  Low {fmt_temp(day['min'], u)}{DEG}")
            l2 = ['font 1', f'text {x0} 8 "{day["pop"]}% chance of rain"']
        elif layout == 'wind':
            l1 = {'cmds': ['font 1', f'text {x0} 0 "{fit("Wind " + str(d["wind"]) + " mph from " + compass(d["dir"]), x0)}"']}
            l2 = ['font 1', f'text {x0} 8 "{d["hum"]}% humidity"']
        else:
            l1 = {'cmds': ['font 1', f'text {x0} 0 "{fit(d["name"] + ": " + desc, x0)}"']}
            e2 = _dtext(x0, 8, 1, f"Feels {fe}{DEG}  {d['wind']} mph {compass(d['dir'])}  {d['hum']}%")
            l2 = e2['cmds']
        s.append(new_elem('l1', x0, 0, W - x0, 8, l1['cmds']))
        s.append(new_elem('l2', x0, 8, W - x0, 8, l2))


def add_weather_scene(s):
    global _TF
    start = len(s)
    _TF = _active(S.cfg['weather'])
    try:
        _weather_scene(s)
        _retype(s, start)
    finally:
        _TF = None


def _weather_scene(s):
    cfg = S.cfg['weather']
    w = WX
    d = w['data']
    u = cfg['units']
    layout = current_layout(cfg)
    S.group = f"wx:{layout}:{u}:{S.cfg['weather'].get('face')}:{S.cfg['weather'].get('px')}:{S.cfg['weather'].get('bold')}:{S.cfg['weather'].get('font')}"
    if not w['ok'] or not d:
        msg = f"Weather unavailable: {w['error']}" if w['error'] else 'Fetching weather...'
        my = (display.height() - 16) // 2
        s.append(new_elem('wx-msg', 0, 0, display.width(), display.height(), ['font 2', f'text c {my} "{format_text(format_fit(msg, 60))}"']))
        return
    kind = wx_kind(d['code'])
    desc = WX_DESC.get(int(d['code']), 'Unknown')
    t = fmt_temp(d['temp'], u)
    if display.height() < 32:
        add_weather_compact(s, layout, d, kind, desc, t, u)
        return
    n0 = len(s)
    if layout == 'compact':                                        # everything on one line
        s.append(new_elem('c-desc', 8, 8, 214, 16, ['font 2', f'text 8 8 "{format_text(format_fit(d["name"] + ": " + desc, 26))}"']))
        tt = wx_text(230, 8, 2, f'{t}{DEG}{u}')
        s.append(new_elem('c-temp', 230, 8, 60, 16, tt['cmds']))
        fl = wx_text(300, 8, 2, f"{fmt_temp(d['feels'], u)}{DEG}")
        s.append(new_elem('c-feels', 300, 8, 80, 16, fl['cmds'] + ['font 2', f'text {fl["end"] + 4} 8 "feels"']))
        s.append(new_elem('c-wind', 392, 8, 80, 16, ['font 2', f"text 392 8 \"{d['wind']} mph {compass(d['dir'])}\""]))
        s.append(new_elem('c-hum', 468, 8, 44, 16, ['font 2', f"text 468 8 \"{d['hum']}%\""]))
    elif layout == 'hilo':                                         # icon, big temperature, today's high / low and chance of rain
        add_wx_icon(s, 'icon', 8, kind)
        tt = wx_text(52, 0, 3, f'{t}{DEG}{u}')
        s.append(new_elem('temp', 52, 0, tt['end'] - 52 + 4, 32, tt['cmds']))
        x0 = tt['end'] + 28
        day = d['days'][0]
        hi = wx_text(x0, 0, 2, f"High {fmt_temp(day['max'], u)}{DEG}")
        lo = wx_text(hi['end'] + 20, 0, 2, f"Low {fmt_temp(day['min'], u)}{DEG}")
        s.append(new_elem('hilo', x0, 0, display.width() - x0, 16, hi['cmds'] + lo['cmds']))
        s.append(new_elem('rain', x0, 16, display.width() - x0, 16, ['font 2', f"text {x0} 16 \"{day['pop']}% chance of rain{(': ' + format_text(format_fit(desc, 20))) if display.width() >= 400 else ''}\""]))
    elif layout == 'wind':                                         # wind speed and direction, humidity, feels like
        n = str(d['wind'])
        x = 16
        s.append(new_elem('w-num', x, 0, 14 * len(n) + 2, 32, ['font 3', f'text {x} 0 "{n}"']))
        x += 14 * len(n) + 10
        s.append(new_elem('w-mph', x, 0, 80, 16, ['font 2', f'text {x} 0 "mph"']))
        s.append(new_elem('w-dir', x, 16, 80, 16, ['font 2', f'text {x} 16 "from {compass(d["dir"])}"']))
        s.append(new_elem('w-sep', 190, 3, 1, 26, ['rect 190 3 1 26']))
        h = f"{d['hum']}"
        s.append(new_elem('h-num', 210, 0, 14 * len(h) + 2, 32, ['font 3', f'text 210 0 "{h}"']))
        hx = 210 + 14 * len(h) + 4
        s.append(new_elem('h-pct', hx, 0, 24, 32, ['font 2', f'text {hx} 8 "%"']))
        s.append(new_elem('h-lab', hx + 22, 0, 110, 16, ['font 2', f'text {hx + 22} 0 "humidity"']))
        fl = wx_text(hx + 22, 16, 2, f"Feels {fmt_temp(d['feels'], u)}{DEG}")
        s.append(new_elem('h-feel', hx + 22, 16, 110, 16, fl['cmds']))
        add_wx_icon(s, 'icon', 470, kind)
    elif layout == 'rain':                                         # chance of rain, a bar per day
        ncol = 3 if display.width() >= 480 else 2
        cw = display.width() // ncol
        for i in range(min(ncol, len(d['days']))):
            day = d['days'][i]
            x0 = i * cw + 8
            s.append(new_elem(f'r-n{i}', x0, 0, 100, 16, ['font 2', f'text {x0} 0 "{_day_name(day, i)}"']))
            s.append(new_elem(f'r-p{i}', x0 + 100, 0, 60, 16, ['font 2', f"text {x0 + 100} 0 \"{day['pop']}%\""]))
            bw = min(152, cw - 16)
            n = int((bw - 4) * max(0, min(100, day['pop'])) / 100)
            s.append(new_elem(f'r-b{i}', x0, 19, bw, 11, [f'framerect {x0} 20 {bw} 10'] + ([f'rect {x0 + 2} 22 {n} 6'] if n else [])))
    elif layout == 'minimal':                                      # just the temperature and the description, centred
        tw = 14 * len(t) + 8 + (6 + 2) + 14
        dtxt = format_text(format_fit(desc, 22))
        total = tw + 24 + 8 * len(dtxt)
        x = max(0, (display.width() - total) // 2)
        tt = wx_text(x, 0, 3, f'{t}{DEG}{u}')
        s.append(new_elem('temp', x, 0, tt['end'] - x + 4, 32, tt['cmds']))
        s.append(new_elem('desc', tt['end'] + 24, 8, display.width() - tt['end'] - 24, 16, ['font 2', f'text {tt["end"] + 24} 8 "{dtxt}"']))
    elif layout == 'big':
        tt = wx_text(16, 0, 3, f'{t}{DEG}{u}')
        s.append(new_elem('temp', 16, 0, tt['end'] - 16 + 4, 32, tt['cmds']))
        x = tt['end'] + 24
        s.append(new_elem('desc', x, 0, display.width() - x, 32, ['font 3', f'text {x} 0 "{format_text(format_fit(desc, 20))}"']))
    elif layout == 'forecast':
        ncol = 3 if display.width() >= 480 else 2
        cw = display.width() // ncol
        for i in range(min(ncol, len(d['days']))):
            day = d['days'][i]
            x0 = i * cw + 2
            if i == 0:
                name = 'Today'
            elif i == 1:
                name = 'Tomorrow'
            else:
                name = datetime.strptime(day['time'], '%Y-%m-%d').strftime('%A')
            add_wx_icon(s, f'fi{i}', x0, wx_kind(day['code']))
            gap = 40 if ncol == 3 else 30                      # a narrower display packs the numbers closer
            ew = cw - 42
            s.append(new_elem(f'fn{i}', x0 + 38, 0, ew, 16, ['font 2', f'text {x0 + 38} 0 "{name}"']))
            lo = wx_text(x0 + 38, 16, 2, f"{fmt_temp(day['min'], u)}{DEG}")
            hi = wx_text(x0 + 38 + gap, 16, 2, f"{fmt_temp(day['max'], u)}{DEG}")
            s.append(new_elem(f'ft{i}', x0 + 38, 16, ew, 16, lo['cmds'] + hi['cmds'] + ['font 2', f"text {x0 + 38 + 2 * gap} 16 \"{day['pop']}%\""]))
    else:                                                          # icon: icon, big temperature, description + details
        add_wx_icon(s, 'icon', 8, kind)
        tt = wx_text(52, 0, 3, f'{t}{DEG}{u}')
        s.append(new_elem('temp', 52, 0, tt['end'] - 52 + 4, 32, tt['cmds']))
        x0 = tt['end'] + 28
        s.append(new_elem('desc', x0, 0, display.width() - x0, 16, ['font 2', f'text {x0} 0 "{format_text(format_fit(d["name"] + ": " + desc, max(1, (display.width() - x0) // 8)))}"']))
        fl = wx_text(x0, 16, 2, f"{fmt_temp(d['feels'], u)}{DEG}")
        s.append(new_elem('feels', x0, 16, 70, 16, fl['cmds'] + ['font 2', f'text {x0 + 34} 16 "feels"']))
        s.append(new_elem('wind', x0 + 78, 16, 100, 16, ['font 2', f"text {x0 + 78} 16 \"{d['wind']} mph {compass(d['dir'])}\""]))
        s.append(new_elem('hum', x0 + 182, 16, 100, 16, ['font 2', f"text {x0 + 182} 16 \"{d['hum']}% humid\""]))
    if display.width() < 512:                                      # on a narrower display nothing may be drawn past its edge (a real 512 panel would show it)
        s[n0:] = [e for e in s[n0:] if e['x'] + 8 <= display.width() and e['x'] + e['w'] <= display.width() + 40]


def weather_custom_widgets(c):
    """The weather screen as parts (for 'copy to Custom'): None for the layouts that cannot be built from parts (the forecast and rain ones)."""
    from config import new_widget
    cfg = c['weather']
    lay = str(cfg.get('layout') or 'icon')
    sm = int(cfg.get('font') or 2)

    def mk(t, x, y, w, font=0, h=16, fmt=''):
        wd = new_widget(t, x, y, w, font or sm, h=h, fmt=fmt)
        if cfg.get('face') and t != 'wx-icon':
            wd.update(face=cfg['face'], px=cfg.get('px') or 16, bold=bool(cfg.get('bold')))
        return wd
    if lay == 'icon':
        return [mk('wx-icon', 8, 0, 32, h=32), mk('wx-temp', 52, 0, 120, 3, 32), mk('wx-desc', 200, 0, 312), mk('wx-feels', 200, 16, 90),
                mk('wx-wind', 298, 16, 110), mk('wx-humidity', 416, 16, 96)]
    if lay == 'big':
        return [mk('wx-temp', 16, 0, 120, 3, 32), mk('wx-desc', 160, 0, 352, 3, 32)]
    if lay == 'minimal':
        return [mk('wx-temp', 100, 0, 120, 3, 32), mk('wx-desc', 244, 8, 268)]
    if lay == 'compact':
        return [mk('wx-desc', 8, 8, 170), mk('wx-temp', 184, 8, 60), mk('wx-feels', 250, 8, 84), mk('wx-wind', 340, 8, 100), mk('wx-humidity', 446, 8, 66)]
    if lay == 'hilo':
        return [mk('wx-icon', 8, 0, 32, h=32), mk('wx-temp', 52, 0, 120, 3, 32), mk('wx-hilo', 190, 0, 120), mk('wx-rain', 320, 0, 100), mk('wx-desc', 190, 16, 322)]
    if lay == 'wind':
        return [mk('wx-wind', 16, 0, 190, 3, 32), mk('wx-humidity', 230, 0, 150), mk('wx-feels', 230, 16, 150), mk('wx-icon', 470, 0, 32, h=32)]
    if lay == 'forecast':
        out = []
        for i, dn in enumerate(('Today', 'Tomorrow', 'Day 3')):
            x0 = i * 171 + 2
            out += [mk('wx-dayicon', x0, 0, 32, h=32, fmt=dn), mk('wx-dayname', x0 + 38, 0, 128, fmt=dn), mk('wx-daytemp', x0 + 38, 16, 78, fmt=dn), mk('wx-daypop', x0 + 118, 16, 48, fmt=dn)]
        return out
    if lay == 'rain':
        out = []
        for i, dn in enumerate(('Today', 'Tomorrow', 'Day 3')):
            x0 = i * 171 + 8
            out += [mk('wx-dayname', x0, 0, 100, fmt=dn), mk('wx-daypop', x0 + 100, 0, 52, fmt=dn), mk('wx-daybar', x0, 20, 152, h=10, fmt=dn)]
        return out
    return None
