"""Material Design Icons (the icon set Home Assistant uses): SVG path -> small bitmap -> rectangles.
SVGs are fetched on demand from the public @mdi/svg package (jsDelivr) and cached in the icons folder. No Home Assistant data is sent."""
import math
import os
import re
import time

from net import http_get
from rectcover import cover
from util import DATA

ICON_DIR = os.path.join(DATA, 'icons')
_rect_cache = {}
_miss = {}


# ---------------------------------------------------------------- SVG path parser (M L H V C S Q T A Z, absolute and relative)
class _P:
    def __init__(self, d):
        self.d = d
        self.i = 0

    def skip(self):
        d = self.d
        while self.i < len(d) and d[self.i] in ' ,\t\r\n':
            self.i += 1

    def num(self):
        self.skip()
        d = self.d
        s = self.i
        if self.i < len(d) and d[self.i] in '-+':
            self.i += 1
        while self.i < len(d) and d[self.i].isdigit():
            self.i += 1
        if self.i < len(d) and d[self.i] == '.':
            self.i += 1
            while self.i < len(d) and d[self.i].isdigit():
                self.i += 1
        if self.i < len(d) and d[self.i] in 'eE':
            self.i += 1
            if self.i < len(d) and d[self.i] in '-+':
                self.i += 1
            while self.i < len(d) and d[self.i].isdigit():
                self.i += 1
        return float(d[s:self.i])

    def flag(self):
        self.skip()
        v = 1 if self.d[self.i] == '1' else 0
        self.i += 1
        return v


def _arc(cur, x1, y1, rx, ry, phi, fa, fs, x2, y2):
    if rx == 0 or ry == 0 or (x1 == x2 and y1 == y2):
        cur.append((x2, y2))
        return
    cp, sp = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    xp, yp = cp * dx + sp * dy, -sp * dx + cp * dy
    lam = (xp * xp) / (rx * rx) + (yp * yp) / (ry * ry)
    if lam > 1:
        s = math.sqrt(lam)
        rx *= s
        ry *= s
    num = rx * rx * ry * ry - rx * rx * yp * yp - ry * ry * xp * xp
    den = rx * rx * yp * yp + ry * ry * xp * xp
    co = math.sqrt(max(0, num / den))
    if fa == fs:
        co = -co
    cxp, cyp = co * rx * yp / ry, -co * ry * xp / rx
    ccx = cp * cxp - sp * cyp + (x1 + x2) / 2
    ccy = sp * cxp + cp * cyp + (y1 + y2) / 2
    th1 = math.atan2((yp - cyp) / ry, (xp - cxp) / rx)
    th2 = math.atan2((-yp - cyp) / ry, (-xp - cxp) / rx)
    dth = th2 - th1
    if fs == 0 and dth > 0:
        dth -= 2 * math.pi
    elif fs == 1 and dth < 0:
        dth += 2 * math.pi
    n = max(4, int(math.ceil(abs(dth) / (math.pi / 12))))
    for k in range(1, n + 1):
        t = th1 + dth * k / n
        ex, ey = rx * math.cos(t), ry * math.sin(t)
        cur.append((cp * ex - sp * ey + ccx, sp * ex + cp * ey + ccy))


def _parse(d):
    p = _P(d)
    polys = []
    cur = None
    cx = cy = sx = sy = lx = ly = 0.0
    cmd = prev = ' '
    while True:
        p.skip()
        if p.i >= len(d):
            break
        if d[p.i].isalpha():
            cmd = d[p.i]
            p.i += 1
        elif cmd == 'M':
            cmd = 'L'
        elif cmd == 'm':
            cmd = 'l'
        rel = cmd.islower()
        u = cmd.upper()
        if u == 'Z':
            if cur is not None:
                polys.append(cur)
                cur = None
            cx, cy = sx, sy
            prev = 'Z'
            continue
        if u != 'M' and cur is None:
            cur = [(cx, cy)]
        if u == 'M':
            if cur is not None:
                polys.append(cur)
            x, y = p.num(), p.num()
            if rel:
                x += cx
                y += cy
            cx, cy, sx, sy = x, y, x, y
            cur = [(cx, cy)]
        elif u in 'LHV':
            x, y = cx, cy
            if u == 'L':
                x, y = p.num(), p.num()
                if rel:
                    x += cx
                    y += cy
            elif u == 'H':
                x = p.num()
                if rel:
                    x += cx
            else:
                y = p.num()
                if rel:
                    y += cy
            cx, cy = x, y
            cur.append((cx, cy))
        elif u in 'CS':
            if u == 'C':
                x1, y1 = p.num(), p.num()
                if rel:
                    x1 += cx
                    y1 += cy
            else:
                x1, y1 = (2 * cx - lx, 2 * cy - ly) if prev in 'CS' else (cx, cy)
            x2, y2, x, y = p.num(), p.num(), p.num(), p.num()
            if rel:
                x2 += cx; y2 += cy; x += cx; y += cy
            for k in range(1, 15):
                t = k / 14.0
                m = 1 - t
                cur.append((m * m * m * cx + 3 * m * m * t * x1 + 3 * m * t * t * x2 + t * t * t * x,
                            m * m * m * cy + 3 * m * m * t * y1 + 3 * m * t * t * y2 + t * t * t * y))
            lx, ly, cx, cy = x2, y2, x, y
        elif u in 'QT':
            if u == 'Q':
                x1, y1 = p.num(), p.num()
                if rel:
                    x1 += cx
                    y1 += cy
            else:
                x1, y1 = (2 * cx - lx, 2 * cy - ly) if prev in 'QT' else (cx, cy)
            x, y = p.num(), p.num()
            if rel:
                x += cx
                y += cy
            for k in range(1, 11):
                t = k / 10.0
                m = 1 - t
                cur.append((m * m * cx + 2 * m * t * x1 + t * t * x, m * m * cy + 2 * m * t * y1 + t * t * y))
            lx, ly, cx, cy = x1, y1, x, y
        elif u == 'A':
            rx, ry, rot = abs(p.num()), abs(p.num()), p.num() * math.pi / 180
            fa, fs = p.flag(), p.flag()
            x, y = p.num(), p.num()
            if rel:
                x += cx
                y += cy
            _arc(cur, cx, cy, rx, ry, rot, fa, fs, x, y)
            cx, cy = x, y
        else:
            break
        prev = u
    if cur is not None:
        polys.append(cur)
    return polys


def render(path, size):
    """Path scaled to fit a size x size box (centred); one int bitmask per row (bit x = column x)."""
    polys = _parse(path)
    pts = [q for poly in polys for q in poly]
    rows = [0] * size
    if not pts:
        return rows
    minx = min(q[0] for q in pts); maxx = max(q[0] for q in pts)
    miny = min(q[1] for q in pts); maxy = max(q[1] for q in pts)
    if maxx <= minx or maxy <= miny:
        return rows
    w, h = maxx - minx, maxy - miny
    sc = size / max(w, h)
    ox = (size - w * sc) / 2 - minx * sc
    oy = (size - h * sc) / 2 - miny * sc
    edges = []
    for poly in polys:
        n = len(poly)
        for i in range(n):
            a = poly[i]
            b = poly[(i + 1) % n]
            edges.append((a[0] * sc + ox, a[1] * sc + oy, b[0] * sc + ox, b[1] * sc + oy))
    SS = 4
    for py in range(size):
        # edges that can matter on this pixel row
        ymin, ymax = py, py + 1
        row_edges = [e for e in edges if not (max(e[1], e[3]) < ymin or min(e[1], e[3]) > ymax)]
        for px in range(size):
            cnt = 0
            for sy in range(SS):
                y = py + (sy + 0.5) / SS
                for sx in range(SS):
                    x = px + (sx + 0.5) / SS
                    wn = 0
                    for e in row_edges:
                        y0, y1 = e[1], e[3]
                        if y0 <= y:
                            if y1 > y and ((e[2] - e[0]) * (y - y0) - (x - e[0]) * (y1 - y0)) > 0:
                                wn += 1
                        elif y1 <= y and ((e[2] - e[0]) * (y - y0) - (x - e[0]) * (y1 - y0)) < 0:
                            wn -= 1
                    if wn != 0:
                        cnt += 1
            if cnt * 2 >= SS * SS:
                rows[py] |= 1 << px
    return rows


# ---------------------------------------------------------------- icon files and lookups
def mdi_path(name):
    if not re.match(r'^[a-z0-9\-]{1,60}$', name):
        return None
    f = os.path.join(ICON_DIR, name + '.svg')
    if not os.path.exists(f):
        if name in _miss and time.time() - _miss[name] < 60:
            return None
        try:
            os.makedirs(ICON_DIR, exist_ok=True)
            txt = http_get(f'https://cdn.jsdelivr.net/npm/@mdi/svg@7/svg/{name}.svg', 10)
            with open(f, 'w', encoding='utf-8') as fh:
                fh.write(txt)
        except Exception:
            _miss[name] = time.time()
            return None
    with open(f, 'r', encoding='utf-8', errors='replace') as fh:
        m = re.search(r'\sd="([^"]+)"', fh.read())
    return m.group(1) if m else None


def mdi_rects(name, size):
    """Rectangles (x, y, w, h) covering the icon bitmap at `size` px."""
    key = (name, size)
    if key not in _rect_cache:
        d = mdi_path(name)
        if not d:
            return []
        try:
            flat = cover(render(d, size), size)
            _rect_cache[key] = [tuple(flat[i:i + 4]) for i in range(0, len(flat), 4)]
        except Exception:
            _rect_cache[key] = []
    return _rect_cache[key]


def mdi_names():
    f = os.path.join(ICON_DIR, 'names.txt')
    if not os.path.exists(f):
        try:
            import json
            os.makedirs(ICON_DIR, exist_ok=True)
            meta = json.loads(http_get('https://cdn.jsdelivr.net/npm/@mdi/svg@7/meta.json', 30))
            with open(f, 'w', encoding='utf-8') as fh:
                fh.write('\n'.join(sorted(str(e['name']) for e in meta)) + '\n')
        except Exception:
            return []
    with open(f, 'r', encoding='utf-8') as fh:
        return [l.strip() for l in fh if l.strip()]


def battery_icon(name, pct):
    m = re.match(r'^battery(-charging)?(-(\d+|outline|alert|unknown|high|medium|low))?$', name)
    if not m:
        return name
    chg = m.group(1)
    n = int(math.floor(max(0.0, min(100.0, pct)) / 10 + 0.5) * 10)           # round half away from zero
    if chg:
        return 'battery-charging-outline' if n == 0 else f'battery-charging-{n}'
    if n == 0:
        return 'battery-outline'
    return 'battery' if n >= 100 else f'battery-{n}'


def ha_icon_name(e):
    """The entity's own icon, else Home Assistant-style defaults from its kind / unit."""
    if not e:
        return 'help-circle-outline'
    m = re.match(r'^mdi:([a-z0-9\-]+)$', e.get('icon') or '')
    if m:
        return m.group(1)
    try:
        n = float(e.get('state'))
        is_num = True
    except (TypeError, ValueError):
        n = 0.0
        is_num = False
    u = e.get('unit') or ''
    dc = e.get('dc') or ''
    if dc == 'battery' or (u == '%' and re.search(r'battery|soc|state_of_charge', e.get('id', ''))):
        return battery_icon('battery', n) if is_num else 'battery-unknown'
    if dc == 'power' or u in ('W', 'kW'):
        return 'flash'
    if dc == 'energy' or u in ('kWh', 'Wh'):
        return 'lightning-bolt'
    if dc == 'voltage' or u == 'V':
        return 'sine-wave'
    if dc == 'current' or u == 'A':
        return 'current-ac'
    if dc == 'temperature' or u.endswith('C') or u.endswith('F'):
        return 'thermometer'
    if dc == 'humidity':
        return 'water-percent'
    return {'switch': 'toggle-switch', 'light': 'lightbulb', 'binary_sensor': 'checkbox-marked-circle-outline', 'climate': 'thermostat'}.get(e.get('domain'), 'eye')
