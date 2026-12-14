"""Overhead flights: live aircraft near your home from a free community ADS-B feed (adsb.lol, then airplanes.live), no account or key.
The route (from / to) of the nearest few comes from the free adsbdb.com callsign lookup. Only your coordinates and a callsign are sent."""
import math
import re
import time
import urllib.parse


import display
import tface
from engine import invoke_custom_pass
from net import http_json
from util import S, format_fit, format_text, new_elem

FL = {'key': None, 'ok': False, 'at': 0.0, 'tryAt': 0.0, 'error': '', 'geo': None, 'data': None}
_ROUTE = {}                                     # callsign -> (time, route dict or None)
SOURCES = ('https://api.adsb.lol/v2/point/{lat}/{lon}/{nm}', 'https://opendata.adsb.fi/api/v2/lat/{lat}/lon/{lon}/dist/{nm}',
           'https://api.airplanes.live/v2/point/{lat}/{lon}/{nm}')          # tried in turn until one answers
CALLSIGN_SOURCES = ('https://api.adsb.lol/v2/callsign/{c}', 'https://opendata.adsb.fi/api/v2/callsign/{c}')
_HEX = {}                                       # aircraft hex id -> (time, {'reg', 'type', 'owner'} or None), from hexdb.io
COMPASS = ('N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW')
# the airline an ICAO callsign prefix means, for the common ones (the route lookup gives the full name when it knows the flight)
AIRLINES = {'BAW': 'British Airways', 'EZY': 'easyJet', 'RYR': 'Ryanair', 'VIR': 'Virgin Atlantic', 'TOM': 'TUI', 'TUI': 'TUI', 'JBU': 'JetBlue',
            'AAL': 'American', 'DAL': 'Delta', 'UAL': 'United', 'DLH': 'Lufthansa', 'AFR': 'Air France', 'KLM': 'KLM', 'IBE': 'Iberia',
            'SAS': 'SAS', 'FIN': 'Finnair', 'EIN': 'Aer Lingus', 'UAE': 'Emirates', 'QTR': 'Qatar', 'ETD': 'Etihad', 'THY': 'Turkish',
            'SIA': 'Singapore', 'CPA': 'Cathay', 'ANZ': 'Air NZ', 'QFA': 'Qantas', 'WZZ': 'Wizz Air', 'VLG': 'Vueling', 'NAX': 'Norwegian',
            'LOG': 'Loganair', 'SWR': 'Swiss', 'AUA': 'Austrian', 'TAP': 'TAP', 'ACA': 'Air Canada', 'RRR': 'RAF', 'CFE': 'BA CityFlyer',
            'EXS': 'Jet2', 'JET': 'Jet2', 'BEE': 'Flybe', 'SHT': 'BA Shuttle', 'FDX': 'FedEx', 'UPS': 'UPS', 'GTI': 'Atlas Air'}


def _geo(place):
    m = re.match(r'^\s*(-?\d+(\.\d+)?)\s*,\s*(-?\d+(\.\d+)?)\s*$', place)
    if m:
        return {'lat': float(m.group(1)), 'lon': float(m.group(3)), 'name': 'Custom'}
    g = http_json('https://geocoding-api.open-meteo.com/v1/search?count=1&language=en&name=' + urllib.parse.quote(place), 12)
    if not g.get('results'):
        raise RuntimeError(f'Place not found: {place}')
    r0 = g['results'][0]
    return {'lat': float(r0['latitude']), 'lon': float(r0['longitude']), 'name': str(r0['name'])}


def _dist_dir(lat0, lon0, lat1, lon1):
    """Great-circle distance in nautical miles and the bearing from the first point to the second."""
    p0, p1 = math.radians(lat0), math.radians(lat1)
    dl = math.radians(lon1 - lon0)
    a = math.sin((p1 - p0) / 2) ** 2 + math.cos(p0) * math.cos(p1) * math.sin(dl / 2) ** 2
    d = 2 * 3440.065 * math.asin(min(1.0, math.sqrt(a)))
    y = math.sin(dl) * math.cos(p1)
    x = math.cos(p0) * math.sin(p1) - math.sin(p0) * math.cos(p1) * math.cos(dl)
    return d, (math.degrees(math.atan2(y, x)) + 360) % 360


def _ll(a):
    try:
        return (float(a['latitude']), float(a['longitude']))
    except (KeyError, TypeError, ValueError):
        return None


def _route(call):
    hit = _ROUTE.get(call)
    if hit and time.time() - hit[0] < (6 * 3600 if hit[1] else 600):
        return hit[1]
    r = None
    try:
        fr = http_json('https://api.adsbdb.com/v0/callsign/' + urllib.parse.quote(call), 6).get('response', {}).get('flightroute')
        if fr:
            o, d = fr.get('origin') or {}, fr.get('destination') or {}
            r = {'from': str(o.get('iata_code') or o.get('icao_code') or ''), 'to': str(d.get('iata_code') or d.get('icao_code') or ''),
                 'fromName': str(o.get('municipality') or ''), 'toName': str(d.get('municipality') or ''),
                 'fromLL': _ll(o), 'toLL': _ll(d),
                 'airline': str((fr.get('airline') or {}).get('name') or ''), 'icao': str(fr.get('callsign_icao') or '')}
    except Exception:
        r = None
    _ROUTE[call] = (time.time(), r)
    if len(_ROUTE) > 300:
        _ROUTE.pop(next(iter(_ROUTE)))
    return r


def _hexinfo(hexid):
    """Registration, type and owner of an aircraft from its hex id (hexdb.io, free). Only the id is sent."""
    hit = _HEX.get(hexid)
    if hit and time.time() - hit[0] < (24 * 3600 if hit[1] else 1800):
        return hit[1]
    r = None
    try:
        j = http_json('https://hexdb.io/api/v1/aircraft/' + urllib.parse.quote(hexid), 4)
        if j.get('Registration') or j.get('ICAOTypeCode'):
            r = {'reg': str(j.get('Registration') or ''), 'type': str(j.get('ICAOTypeCode') or ''), 'owner': str(j.get('RegisteredOwners') or '')}
    except Exception:
        r = None
    _HEX[hexid] = (time.time(), r)
    if len(_HEX) > 400:
        _HEX.pop(next(iter(_HEX)))
    return r


def fill_details(planes):
    """Fill in what the feed left blank (registration, type, owner) from hexdb.io, for the aircraft that are shown."""
    for v in planes:
        if v.get('hex') and (not v['reg'] or not v['type'] or not v['airline']):
            i = _hexinfo(v['hex'])
            if i:
                v['reg'] = v['reg'] or i['reg']
                v['type'] = v['type'] or i['type']
                v['owner'] = i['owner']
                if not v['airline'] and i['owner']:
                    v['airline'] = i['owner']


def parse_aircraft(ac, lat, lon, limit=5, ground=False):
    out = []
    for a in ac or []:
        call = str(a.get('flight') or '').strip()
        alt = a.get('alt_baro')
        if ground and alt == 'ground':
            alt = 0
        if not call or not isinstance(alt, (int, float)) or (alt <= 0 and not ground):
            continue                                                     # on the ground (unless asked for), or no callsign
        try:
            if a.get('dst') is not None and a.get('dir') is not None:
                d, b = float(a['dst']), float(a['dir'])
            else:
                d, b = _dist_dir(lat, lon, float(a['lat']), float(a['lon']))
        except (KeyError, TypeError, ValueError):
            continue
        try:
            trk = float(a.get('track') if a.get('track') is not None else a.get('true_heading'))
        except (TypeError, ValueError):
            trk = None
        try:
            pos = (float(a['lat']), float(a['lon']))
        except (KeyError, TypeError, ValueError):
            pos = None
        vr = next((a[k] for k in ('baro_rate', 'geom_rate') if isinstance(a.get(k), (int, float))), None)
        out.append({'trk': trk, 'pos': pos, 'vr': vr, 'sq': str(a.get('squawk') or ''), 'hex': str(a.get('hex') or '').upper(), 'desc': str(a.get('desc') or '').strip(), 'owner': '',
                    'call': call, 'type': str(a.get('t') or ''), 'reg': str(a.get('r') or ''), 'alt': int(alt), 'gs': int(a.get('gs') or 0),
                    'nm': d, 'brg': b, 'airline': AIRLINES.get(call[:3].upper() if re.match(r'^[A-Za-z]{3}\d', call) else '', ''), 'route': None})
    out.sort(key=lambda v: v['nm'])
    return out[:limit]


def _track(want, g):
    """The flights the user chose, wherever they are: the live position from the callsign lookup, the route from adsbdb."""
    out = []
    for w in want[:6]:
        r = _route(w)                                                    # adsbdb takes the airline's own number (BA123) or the callsign (BAW123)
        icao = (r or {}).get('icao') or (w if re.match(r'^[A-Z]{3}\d', w) else '')
        found = []
        if icao:
            for tpl in CALLSIGN_SOURCES:                                 # the first feed that has it
                try:
                    found = parse_aircraft(http_json(tpl.format(c=urllib.parse.quote(icao)), 8).get('ac'), g['lat'], g['lon'], 1, True)
                except Exception:
                    found = []
                if found:
                    break
        v = found[0] if found else {'call': w, 'type': '', 'reg': '', 'alt': 0, 'gs': 0, 'nm': 0.0, 'brg': 0.0, 'trk': None, 'pos': None, 'vr': None, 'sq': '', 'airline': ''}
        v.update(call=w, live=bool(found), route=r)
        if found:
            fill_details([v])
        if r and r['airline']:
            v['airline'] = r['airline']
        elif not v['airline']:
            v['airline'] = AIRLINES.get(icao[:3], '')
        out.append(v)
    return out


def update_flights(needed):
    c = S.cfg['flights']
    f = FL
    if not needed:
        return
    place = str(c['place'] or S.cfg['weather']['place'])
    track = c.get('mode') == 'track'
    key = f"track|{place}|{','.join(c.get('track') or [])}" if track else f"{place}|{c['radius']}"
    if f['key'] != key:
        f.update(key=key, ok=False, geo=None, at=0.0, tryAt=0.0, data=None)
    every = max(15 if track else 5, min(60, int(c.get('seconds') or 7)))     # fetched about as often as each aircraft is shown, so its figures are fresh
    if time.time() - f['tryAt'] < (every if f['ok'] else 60):
        return
    f['tryAt'] = time.time()
    try:
        if not f['geo']:
            f['geo'] = _geo(place)
        g = f['geo']
        if track:
            want = list(c.get('track') or [])
            if not want:
                f.update(data={'name': g['name'], 'planes': [], 'total': 0}, ok=True, at=time.time(), error='')
                return
            f.update(data={'name': g['name'], 'planes': _track(want, g), 'total': len(want)}, ok=True, at=time.time(), error='')
            return
        nm = max(1, min(250, int(round(float(c['radius']) * (1 if c['units'] == 'nm' else 0.868976 if c['units'] == 'mi' else 0.539957)))))
        err = None
        for tpl in SOURCES:
            try:
                r = http_json(tpl.format(lat=repr(g['lat']), lon=repr(g['lon']), nm=nm), 10)
                break
            except Exception as e:
                err = e
        else:
            raise RuntimeError(str(getattr(err, 'reason', err)) or 'flight feed unavailable')
        planes = parse_aircraft(r.get('ac') or r.get('aircraft'), g['lat'], g['lon'], 5)
        fill_details(planes)
        if c['route']:
            for v in planes[:5]:
                v['route'] = _route(v['call']) if re.match(r'^[A-Za-z]{3}\d', v['call']) else None   # only airline flight numbers have a scheduled route
                if v['route'] and v['route']['airline']:
                    v['airline'] = v['route']['airline']
        f.update(data={'name': g['name'], 'planes': planes, 'total': len(r.get('ac') or r.get('aircraft') or [])}, ok=True, at=time.time(), error='')
    except Exception as e:
        f['error'] = str(getattr(e, 'reason', e)) or e.__class__.__name__


FIELDS = ('reg', 'typename', 'vs', 'hdg', 'approach', 'squawk', 'progress', 'togo', 'eta')
TYPES = {'A318': 'Airbus A318', 'A319': 'Airbus A319', 'A320': 'Airbus A320', 'A321': 'Airbus A321', 'A20N': 'Airbus A320neo', 'A21N': 'Airbus A321neo',
         'A19N': 'Airbus A319neo', 'A332': 'Airbus A330-200', 'A333': 'Airbus A330-300', 'A339': 'Airbus A330-900', 'A359': 'Airbus A350-900',
         'A35K': 'Airbus A350-1000', 'A388': 'Airbus A380', 'A306': 'Airbus A300-600', 'A310': 'Airbus A310', 'B712': 'Boeing 717', 'B732': 'Boeing 737-200',
         'B733': 'Boeing 737-300', 'B734': 'Boeing 737-400', 'B735': 'Boeing 737-500', 'B736': 'Boeing 737-600', 'B737': 'Boeing 737-700', 'B738': 'Boeing 737-800',
         'B739': 'Boeing 737-900', 'B38M': 'Boeing 737 MAX 8', 'B39M': 'Boeing 737 MAX 9', 'B744': 'Boeing 747-400', 'B748': 'Boeing 747-8',
         'B752': 'Boeing 757-200', 'B753': 'Boeing 757-300', 'B762': 'Boeing 767-200', 'B763': 'Boeing 767-300', 'B764': 'Boeing 767-400', 'B772': 'Boeing 777-200',
         'B77L': 'Boeing 777-200LR', 'B77W': 'Boeing 777-300ER', 'B773': 'Boeing 777-300', 'B788': 'Boeing 787-8', 'B789': 'Boeing 787-9', 'B78X': 'Boeing 787-10',
         'E170': 'Embraer 170', 'E175': 'Embraer 175', 'E75L': 'Embraer 175', 'E75S': 'Embraer 175', 'E190': 'Embraer 190', 'E195': 'Embraer 195',
         'E290': 'Embraer E190-E2', 'E295': 'Embraer E195-E2', 'CRJ2': 'Bombardier CRJ200', 'CRJ7': 'Bombardier CRJ700', 'CRJ9': 'Bombardier CRJ900',
         'DH8D': 'Dash 8 Q400', 'AT72': 'ATR 72', 'AT76': 'ATR 72-600', 'AT75': 'ATR 72-500', 'AT45': 'ATR 42', 'SF34': 'Saab 340', 'BCS1': 'Airbus A220-100',
         'BCS3': 'Airbus A220-300', 'C172': 'Cessna 172', 'C152': 'Cessna 152', 'PA28': 'Piper Cherokee', 'PC12': 'Pilatus PC-12', 'GLF6': 'Gulfstream G650',
         'C25A': 'Cessna Citation CJ2', 'C56X': 'Cessna Citation Excel', 'F900': 'Falcon 900', 'H25B': 'Hawker 800'}


def _gc(p, q):
    return _dist_dir(p[0], p[1], q[0], q[1])[0]


def progress(v):
    """How far along its route an aircraft is: (fraction flown, nautical miles still to go) or None."""
    r = v.get('route')
    if not r or not v.get('pos') or not r.get('fromLL') or not r.get('toLL'):
        return None
    done, left = _gc(r['fromLL'], v['pos']), _gc(v['pos'], r['toLL'])
    if done + left < 1:
        return None
    return done / (done + left), left


def _len(nm, units):
    return f"{nm * 1.852:.0f}km" if units == 'km' else f"{nm:.0f}nm" if units == 'nm' else f"{nm * 1.15078:.0f}mi"


def extras(v, units, fields):
    """The chosen extra details for one aircraft, as one line of short phrases (the ones with no data are left out)."""
    if not v.get('live', True):
        return ''
    out = []
    for fld in fields:                                                    # in the order the user put them
        if fld not in FIELDS:
            continue
        t = ''
        if fld == 'reg':
            t = v['reg']
        elif fld == 'typename':
            t = TYPES.get(v['type'].upper()) or (v.get('desc') or '').title() or v['type']
        elif fld == 'vs' and v.get('vr') is not None:
            vr = int(v['vr'])
            t = 'level' if abs(vr) < 150 else f"{'climbing' if vr > 0 else 'descending'} {abs(vr) // 100 * 100}ft/min"
        elif fld == 'hdg' and v.get('trk') is not None:
            t = f"heading {int(round(v['trk'])) % 360} {COMPASS[int(((v['trk'] + 22.5) % 360) // 45)]}"
        elif fld == 'approach' and v.get('trk') is not None and v['gs'] > 20:
            diff = math.radians((v['trk'] - (v['brg'] + 180)) % 360)
            along = v['nm'] * math.cos(diff)
            if along > 0:
                secs = int(along / v['gs'] * 3600)
                miss = abs(v['nm'] * math.sin(diff))
                t = f"nearest {_len(miss, units) if miss >= 1 else 'overhead'} in {secs}s" if secs < 600 else 'approaching'
            else:
                t = 'moving away'
        elif fld == 'squawk' and v.get('sq'):
            t = ('EMERGENCY ' if v['sq'] in ('7500', '7600', '7700') else 'squawk ') + v['sq']
        elif fld in ('progress', 'togo', 'eta'):
            p = progress(v)
            if p:
                if fld == 'progress':
                    t = f"{int(round(p[0] * 100))}% flown"
                elif fld == 'togo':
                    mins = int(p[1] / v['gs'] * 60) if v['gs'] > 20 else 0
                    t = f"{_len(p[1], units)} to go" + (f", {mins // 60}h{mins % 60:02d}" if mins >= 60 else f", {mins}min" if mins else '')
                elif v['gs'] > 20:
                    t = 'arrives about ' + time.strftime('%H:%M', time.localtime(time.time() + p[1] / v['gs'] * 3600))
        if t:
            out.append(t)
    return '  '.join(out)


def _dist(v, units):
    far = v['nm'] >= 90                                                  # a flight on the other side of the world needs no decimals
    if units == 'km':
        return f"{v['nm'] * 1.852:.{0 if far else 1}f}km"
    if units == 'nm':
        return f"{v['nm']:.{0 if far else 1}f}nm"
    return f"{v['nm'] * 1.15078:.{0 if far else 1}f}mi"


def _alt(v):
    return f"FL{v['alt'] // 100:03d}" if v['alt'] >= 6000 else f"{v['alt']}ft"


_SHOWN = {}


def _bar(x, y, w, h, frac):
    """A progress bar: an outline with the flown part filled in."""
    n = int(round((w - 4) * max(0.0, min(1.0, frac))))
    return [f'framerect {x} {y} {w} {h}'] + ([f'rect {x + 2} {y + 2} {n} {max(1, h - 4)}'] if n else [])


def _all_rows(v, units, fields, l1, bar):
    """The rows of the 'all at once' layout: route, the aircraft, the route's progress, then the flight's movement.
    Returns the rows that have something to show and the index of the progress row that gets a bar (or -1)."""
    r = v['route']
    first = l1 + (f"  {v['airline']}" if r and r['fromName'] and v['airline'] else '')
    typ = (TYPES.get(v['type'].upper()) or (v.get('desc') or '').title() or v['type']) if 'typename' in fields else v['type']
    reg = v['reg'] if 'reg' in fields else ''
    second = '  '.join(x for x in (' '.join(x for x in (typ, reg) if x), _alt(v), f"{v['gs']}kt", f"{_dist(v, units)} {COMPASS[int(((v['brg'] + 22.5) % 360) // 45)]}") if x)
    if not v.get('live', True):
        second = 'Not airborne, or not being tracked'
    third = extras(v, units, [f for f in fields if f in ('progress', 'togo', 'eta')])
    fourth = extras(v, units, [f for f in fields if f in ('vs', 'approach', 'hdg', 'squawk')])
    haspct = bool(bar) and progress(v) is not None
    rows = [first, second, third or (' ' if haspct else ''), fourth]
    keep = [i for i, t in enumerate(rows) if t]
    return [rows[i] for i in keep], (keep.index(2) if haspct and 2 in keep else -1)


def add_flights_scene(s):
    f = FL
    W, H = display.width(), display.height()
    S.group = 'fl'
    msg = None
    if not f['ok'] or not f['data']:
        msg = f"Flights unavailable: {f['error']}" if f['error'] else 'Looking for aircraft...'
    elif not f['data']['planes']:
        msg = 'Enter flight numbers on the Flights page' if S.cfg['flights'].get('mode') == 'track' else 'No aircraft overhead'
    if msg:
        s.append(new_elem('fl-msg', 0, 0, W, H, ['font 2', f'text c {(H - 16) // 2} "{format_text(format_fit(msg, W // 8))}"']))
        return
    cfg = S.cfg['flights']
    F = tface.Face(cfg)
    pl = f['data']['planes']
    units = cfg['units']

    fields = [x for x in (cfg.get('fields') or []) if x in FIELDS]
    sec = max(3, min(60, int(cfg.get('seconds') or 7)))                 # how long each aircraft is shown

    def counter(face, k, count, y, rows):
        """'1 of 3' at the top right when there is more than one aircraft, and under it the seconds until the next one:
        (the widgets, the width they take, how many rows they use)."""
        left = sec - int(time.time() % sec)
        if count == 1:                                                  # one aircraft: just the seconds until its figures are refreshed
            if not cfg.get('countdown', True):
                return [], 0, 0
            t2 = f'{left}s'
            w = face.w(t2) + 4
            return [face.widget('fld', W - 4 - w, y, w, t2, 'right')], w + 6, 1
        if count < 2 or not cfg.get('count', True):
            return [], 0, 0
        t = f'{k + 1} of {count}'
        t2 = f'{left}s' if cfg.get('countdown', True) and rows >= 2 else ''
        w = max(face.w(t), face.w(t2) if t2 else 0) + 4
        out = [face.widget('flc', W - 4 - w, y, w, t, 'right')]
        if t2:
            out.append(face.widget('fld', W - 4 - w, y + face.lh, w, t2, 'right'))
        return out, w + 6, 2 if t2 else 1

    def lines_for(v):
        r = v['route']
        path = f"{r['from']}>{r['to']}" if r and r['from'] and r['to'] else ''
        pos = f"{_dist(v, units)} {COMPASS[int(((v['brg'] + 22.5) % 360) // 45)]}"
        if r and r['fromName'] and r['toName']:
            l1 = f"{v['call']} {r['fromName']} to {r['toName']} ({r['to']})"
        else:
            l1 = f"{v['call']} {v['airline']}".strip() + ('  (route unknown)' if not path else '')
        l2 = f"{v['airline'] + '  ' if path and v['airline'] else ''}{v['type']} {_alt(v)} {v['gs']}kt {pos}".strip()
        short = (f"{v['call']} {path}".strip(), f"{v['type']} {_alt(v)} {pos}".strip())
        if not v.get('live', True):
            l2 = (v['airline'] + '  ' if v['airline'] else '') + 'Not airborne, or not being tracked'
            short = (f"{v['call']} {path}".strip(), 'not airborne')
        ex = extras(v, units, fields) if fields else ''
        pr = progress(v) if cfg.get('bar', True) else None
        return l1, l2, short, ex, (pr[0] if pr else None)

    if cfg['layout'] == 'all' and H >= 32:                              # everything about the nearest aircraft at once, four rows of the Roku's 8 px font
        near = pl[:6] if S.cfg['flights'].get('mode') == 'track' else sorted(pl[:5], key=lambda v: v['call'])
        slot = int(time.time() // sec)
        v = near[slot % len(near)]
        if _SHOWN.get('slot') != slot or _SHOWN.get('who') != v['call'] or 'all' not in _SHOWN:
            _SHOWN.update(slot=slot, who=v['call'], all=_all_rows(v, units, fields, lines_for(v)[0], cfg.get('bar', True)), pct=progress(v)[0] if progress(v) else None)
        small = tface.Face({'face': '', 'font': 1})
        rows, bi = _SHOWN['all']
        rows = rows[:H // small.lh]
        y0 = (H - len(rows) * small.lh) // 2
        cw_, cwidth, cused = counter(small, slot % len(near), len(near), y0, len(rows))
        bw = 100                                                        # the progress bar, at the left of its row
        ws = []
        for i, t in enumerate(rows):
            x = 4 + (bw + 8 if i == bi else 0)
            w = W - 4 - x - (cwidth if i < cused else 0)
            if t.strip():
                ws.append(small.widget(f'fl{i}', x, y0 + i * small.lh, w, small.fit(t, w)))
        ws += cw_
        S.group = f"fl:all:{len(rows)}:{cused}"
        invoke_custom_pass(ws, None, s, False)
        if 0 <= bi < len(rows) and _SHOWN.get('pct') is not None:
            s.append(new_elem('flbar', 4, y0 + bi * small.lh, bw, small.lh, _bar(4, y0 + bi * small.lh + 1, bw, small.lh - 2, _SHOWN['pct'])))
        return
    if cfg['layout'] == 'scroll':                                       # one continuous ticker of the nearest aircraft
        ids = tuple(v['call'] for v in pl[:4])
        if _SHOWN.get('ids') != ids or time.time() - _SHOWN.get('at', 0) > 60:      # the figures are only refreshed now and then, so the ticker is not restarted by every feed update
            _SHOWN.update(ids=ids, at=time.time(), txt='   //   '.join(' '.join(x for x in (lines_for(v)[:2] + (lines_for(v)[3],)) if x) for v in pl[:4]))
        txt = _SHOWN['txt']
        ws = [F.widget('fl0', 0, (H - F.lh) // 2, W, F.fix(txt), 'left', True, 40)]
        S.group = f"fl:scroll:{F.key}"
        invoke_custom_pass(ws, None, s, False)
        return
    near = pl[:6] if S.cfg['flights'].get('mode') == 'track' else sorted(pl[:5], key=lambda v: v['call'])                      # a steady order: the aircraft do not swap places each time the feed updates
    slot = int(time.time() // sec)
    k = slot % len(near)
    if _SHOWN.get('slot') != slot or _SHOWN.get('who') != near[k]['call'] or 'lines' not in _SHOWN:      # the figures are fixed for each aircraft's turn, so only the change of aircraft redraws
        _SHOWN.update(slot=slot, who=near[k]['call'], lines=lines_for(near[k]))
    l1, l2, short, ex, pct = _SHOWN['lines']
    nrows = max(1, H // F.lh)
    lines = [l1, l2] if (nrows >= 2 or H >= 32) else list(short)
    bar_line = -1
    if ex or pct is not None:
        lines.append(ex)                                                # the extra details, as a line of their own (a page of their own when the display has no room)
        bar_line = len(lines) - 1 if pct is not None else -1            # ... with the route's progress bar in front of them
    pages = int(math.ceil(len(lines) / nrows))
    pg = int(time.time() // 3) % pages if pages > 1 else 0
    y0 = (H - nrows * F.lh) // 2
    cw_, cwidth, cused = counter(F, k, len(near), y0, nrows)
    bw = 120
    ws = []
    for i, t in enumerate(lines[pg * nrows:(pg + 1) * nrows]):
        x = 4 + (bw + 8 if pg * nrows + i == bar_line else 0)
        w = W - 4 - x - (cwidth if i < cused else 0)
        if t.strip():
            ws.append(F.widget(f'fl{i}', x, y0 + i * F.lh, w, F.fit(t, w)))
    ws += cw_
    S.group = f"fl:{F.key}|{nrows}|{cused}"                                      # not the aircraft or page: those change only the lines that differ, not the whole display
    invoke_custom_pass(ws, None, s, False)
    bi = bar_line - pg * nrows
    if 0 <= bi < nrows and pct is not None:
        s.append(new_elem('flbar', 4, y0 + bi * F.lh, bw, F.lh, _bar(4, y0 + bi * F.lh + max(1, (F.lh - 8) // 2), bw, min(8, F.lh - 2), pct)))


def plane_view():
    """The aircraft on show now, as three texts (call sign and route, details, 'n of m') for the Flights parts of a Custom screen; None when there is none."""
    f = FL
    if not f['ok'] or not f['data'] or not f['data']['planes']:
        return None
    cfg = S.cfg['flights']
    units = cfg['units']
    pl = f['data']['planes']
    near = pl[:6] if cfg.get('mode') == 'track' else sorted(pl[:5], key=lambda v: v['call'])
    sec = max(3, min(60, int(cfg.get('seconds') or 7)))
    k = int(time.time() // sec) % len(near)
    v = near[k]
    r = v['route']
    pos = f"{_dist(v, units)} {COMPASS[int(((v['brg'] + 22.5) % 360) // 45)]}"
    if r and r['fromName'] and r['toName']:
        top = f"{v['call']} {r['fromName']} to {r['toName']} ({r['to']})"
    else:
        top = f"{v['call']} {v['airline']}".strip()
    if not v.get('live', True):
        det = (v['airline'] + '  ' if v['airline'] else '') + 'Not airborne, or not being tracked'
    else:
        det = f"{v['airline'] + '  ' if v['airline'] else ''}{v['type']} {_alt(v)} {v['gs']}kt {pos}".strip()
    return {'top': top, 'detail': det, 'count': f'{k + 1} of {len(near)}' if len(near) > 1 else ''}
