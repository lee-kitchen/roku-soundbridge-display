"""Config defaults, validation (the same rules as ConvertTo-RokuConfig) and the custom-widget registry."""
import copy
import json
import os
import re
import uuid

import countdown

from util import APP, FONT_H, TRANSITIONS, S, clamp, save_json, to_bool, to_int
from feeds import HEADLINE_FEEDS

# ---- widget registry (the page reads this through /api/state) ----
WIDGET_TYPES = [
    dict(type='time', label='Time', section='Time and date', w=120, font=3, props=['font', 'align', 'face', 'px', 'bold', 'fmt'], fmts=['HH:mm', 'HH:mm:ss', 'hh:mm', 'hh:mm:ss']),
    dict(type='seconds', label='Seconds', section='Time and date', w=30, font=3, props=['font', 'align', 'face', 'px', 'bold']),
    dict(type='ampm', label='AM / PM', section='Time and date', w=28, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='date', label='Date', section='Time and date', w=200, font=2, props=['font', 'align', 'face', 'px', 'bold', 'fmt', 'scroll'],
         fmts=['dddd', 'ddd', 'd MMMM yyyy', 'dddd d MMMM', 'dddd d MMMM yyyy', 'dd/MM/yyyy', 'd MMM', 'MMMM yyyy']),
    dict(type='analogue', label='Analogue clock', section='Time and date', w=32, h=32, font=2, props=[]),
    dict(type='np-artist', label='Artist', section='Now playing', w=340, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='np-title', label='Title', section='Now playing', w=340, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='np-both', label='Artist - Title', section='Now playing', w=500, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='np-album', label='Album', section='Now playing', w=200, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='np-track', label='Track number', section='Now playing', w=70, font=2, props=['font', 'align', 'face', 'px', 'bold', 'fmt', 'scroll'],
         fmts=['Track 1', 'Track 01', 'Track - 1', 'Track - 01', '1', '01']),
    dict(type='np-trackttl', label='Track number and title', section='Now playing', w=340, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='np-detail', label='Artist - Album', section='Now playing', w=340, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='np-cycle', label='Details in turn (artist, album, track, year, genre)', section='Now playing', w=200, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='np-art', label='Cover art / station logo', section='Now playing', w=32, h=32, font=2, props=[]),
    dict(type='np-eq', label='Equaliser / visualiser', section='Now playing', w=72, h=32, font=2, props=['h', 'fmt'],
         fmts=['Bars', 'Bars from the right', 'Mirrored bars', 'Blocks', 'Thin lines', 'Dots', 'Oscilloscope', 'Filled wave']),
    dict(type='np-vu', label='Level meter (left / right)', section='Now playing', w=100, h=16, font=2, props=['h', 'fmt', 'noborder'], fmts=['Horizontal', 'Vertical']),
    dict(type='np-beat', label='Beat flash', section='Now playing', w=32, h=32, font=2, props=['h', 'fmt'], fmts=['Flash', 'Bar', 'Outline']),
    dict(type='np-elapsed', label='Elapsed time', section='Now playing', w=44, font=2, props=['font', 'align', 'face', 'px', 'bold']),
    dict(type='np-total', label='Total time', section='Now playing', w=44, font=2, props=['font', 'align', 'face', 'px', 'bold']),
    dict(type='np-remaining', label='Time remaining', section='Now playing', w=52, font=2, props=['font', 'align', 'face', 'px', 'bold']),
    dict(type='np-titleartist', label='Title with artist / album underneath (grouped)', section='Now playing', w=300, h=32, font=2, props=['h', 'font', 'align', 'face', 'px', 'bold', 'scroll', 'fmt'],
         fmts=['Artist', 'Album', 'Artist - Album', 'Album - Artist']),
    dict(type='np-timebar', label='Time with progress bar underneath (grouped)', section='Now playing', w=200, h=32, font=2, align='center', valign='middle', sepsp=True, props=['h', 'font', 'align', 'face', 'px', 'bold', 'fmt', 'sep', 'round', 'barstyle'],
         fmts=['Elapsed / total', 'Elapsed / remaining', 'Elapsed only', 'Remaining only']),
    dict(type='np-bar', label='Progress bar', section='Now playing', w=100, h=10, font=2, props=['h', 'round', 'barstyle']),
    dict(type='np-pause', label='Pause marker', section='Now playing', w=24, font=2, props=['font']),
    dict(type='np-playstate', label='Play / pause icon', section='Now playing', w=18, h=18, size=24, font=2, props=['fmt', 'size', 'align'], fmts=['Solid', 'Outline', 'Text']),
    dict(type='np-shuffle', label='Shuffle icon (when shuffle is on)', section='Now playing', w=22, h=18, size=24, font=2, props=['fmt', 'size', 'align'], fmts=['Arrows', 'Text']),
    dict(type='np-repeat', label='Repeat icon (all / one)', section='Now playing', w=20, h=18, size=24, font=2, props=['fmt', 'size', 'align'], fmts=['Arrows', 'Text']),
    dict(type='np-station', label='Station name', section='Now playing', w=200, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='np-year', label='Year', section='Now playing', w=40, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='np-genre', label='Genre', section='Now playing', w=120, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='wx-icon', label='Weather icon', section='Weather', w=32, h=32, font=2, props=[]),
    dict(type='wx-temp', label='Temperature', section='Weather', w=70, font=3, props=['font', 'align', 'face', 'px', 'bold']),
    dict(type='wx-desc', label='Conditions', section='Weather', w=150, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='wx-feels', label='Feels like', section='Weather', w=80, font=2, props=['font', 'align', 'face', 'px', 'bold']),
    dict(type='wx-wind', label='Wind', section='Weather', w=90, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='wx-humidity', label='Humidity', section='Weather', w=100, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='wx-rain', label='Rain chance', section='Weather', w=80, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='wx-hilo', label='Low / high today', section='Weather', w=90, font=2, props=['font', 'face', 'px', 'bold']),
    dict(type='wx-dayicon', label='Forecast day: icon', section='Weather', w=32, h=32, font=2, props=['fmt'], fmts=['Today', 'Tomorrow', 'Day 3']),
    dict(type='wx-dayname', label='Forecast day: name', section='Weather', w=120, font=2, props=['font', 'align', 'face', 'px', 'bold', 'fmt', 'scroll'], fmts=['Today', 'Tomorrow', 'Day 3']),
    dict(type='wx-daytemp', label='Forecast day: low / high', section='Weather', w=90, font=2, props=['font', 'face', 'px', 'bold', 'fmt', 'scroll'], fmts=['Today', 'Tomorrow', 'Day 3']),
    dict(type='wx-daypop', label='Forecast day: rain chance', section='Weather', w=50, font=2, props=['font', 'align', 'face', 'px', 'bold', 'fmt', 'scroll'], fmts=['Today', 'Tomorrow', 'Day 3']),
    dict(type='wx-daybar', label='Forecast day: rain bar', section='Weather', w=152, h=10, font=2, props=['h', 'fmt'], fmts=['Today', 'Tomorrow', 'Day 3']),
    dict(type='msg-line', label='Message text', section='Message', w=200, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll', 'text']),
    dict(type='hl-text', label='Headline', section='Headlines', w=400, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll', 'fmt'], fmts=['Rotating', 'Headline 1', 'Headline 2', 'Headline 3', 'All, scrolling']),
    dict(type='tr-time', label='Train: time', section='Trains', w=50, font=2, props=['font', 'face', 'px', 'bold', 'fmt', 'scroll'], fmts=['Train 1', 'Train 2', 'Train 3', 'Train 4']),
    dict(type='tr-dest', label='Train: destination', section='Trains', w=220, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll', 'fmt'], fmts=['Train 1', 'Train 2', 'Train 3', 'Train 4']),
    dict(type='tr-status', label='Train: platform and status', section='Trains', w=150, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll', 'fmt'], fmts=['Train 1', 'Train 2', 'Train 3', 'Train 4']),
    dict(type='fl-top', label='Aircraft: call sign and route', section='Flights', w=420, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='fl-detail', label='Aircraft: type, height, speed', section='Flights', w=420, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='fl-count', label='Aircraft: 1 of 3', section='Flights', w=70, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll']),
    dict(type='ha-value', label='Home Assistant value', section='Home Assistant', w=150, font=2, props=['entity', 'iconpos', 'icon', 'size', 'font', 'align', 'face', 'px', 'bold', 'scroll', 'text', 'attach']),
    dict(type='ha-bar', label='Home Assistant bar (0-100)', section='Home Assistant', w=100, h=10, font=2, props=['entity', 'h']),
    dict(type='ha-icon', label='Icon (Home Assistant / MDI)', section='Home Assistant', w=16, h=16, font=2, props=['entity', 'icon', 'size']),
    dict(type='mqtt-value', label='MQTT value', section='MQTT', w=150, font=2, props=['mqtt', 'font', 'align', 'face', 'px', 'bold', 'scroll', 'text', 'fmt'],
         fmts=['as received', '0 decimals', '1 decimal', '2 decimals', '3 decimals']),
    dict(type='sprite', label='Sprite (walks back and forth)', section='Sprites', w=200, h=32, font=2, props=['fmt', 'speed', 'align', 'scroll'],
         fmts=['random', 'xmas', 'explorer', 'wizard', 'ghost', 'robot', 'alien', 'chomper', 'santa', 'reindeer', 'snowman', 'tree', 'snowflake', 'flake', 'sparkle']),
    dict(type='cd-days', label='Countdown: number of days', section='Countdown', w=60, font=3, props=['font', 'align', 'face', 'px', 'bold', 'cdate', 'scroll']),
    dict(type='cd-unit', label='Countdown: "days until" / "sleeps until"', section='Countdown', w=90, font=1, props=['font', 'align', 'face', 'px', 'bold', 'cdate', 'fmt', 'scroll'], fmts=['As the Countdown page', 'Days', 'Sleeps']),
    dict(type='cd-name', label='Countdown: name', section='Countdown', w=200, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll', 'cdate', 'cname']),
    dict(type='cd-togo', label='Countdown: "13 days to go" / "13 sleeps to go"', section='Countdown', w=160, font=2, props=['font', 'align', 'face', 'px', 'bold', 'cdate', 'fmt', 'scroll'], fmts=['As the Countdown page', 'Days', 'Sleeps']),
    dict(type='cd-dhm', label='Countdown: days, hours and minutes', section='Countdown', w=160, font=3, props=['font', 'align', 'face', 'px', 'bold', 'cdate', 'scroll']),
    dict(type='cd-target', label='Countdown: target date and time', section='Countdown', w=240, font=2, props=['font', 'align', 'face', 'px', 'bold', 'cdate', 'fmt', 'scroll'], fmts=['Default', 'Fri 1 Jan 2027', '1 January 2027', 'Friday 1 January', '01/01/2027', '2027-01-01', 'Fri 1 Jan', '1 Jan']),
    dict(type='cd-now', label='Countdown: current date and time', section='Countdown', w=240, font=2, props=['font', 'align', 'face', 'px', 'bold', 'fmt', 'scroll'], fmts=['Default', 'Fri 1 Jan 2027', '1 January 2027', 'Friday 1 January', '01/01/2027', '2027-01-01', 'Fri 1 Jan', '1 Jan']),
    dict(type='image', label='Image (your own upload)', section='Other', w=64, h=32, font=2, props=['image', 'align', 'fmt', 'h'], fmts=['normal', 'inverted', 'dithered']),
    dict(type='text', label='Fixed text', section='Other', w=150, font=2, props=['font', 'align', 'face', 'px', 'bold', 'scroll', 'text']),
    dict(type='line', label='Line', section='Other', w=100, h=1, font=2, props=['h']),
    dict(type='box', label='Box outline', section='Other', w=100, h=10, font=2, props=['h']),
    dict(type='rect', label='Filled block', section='Other', w=100, h=4, font=2, props=['h']),
]
for _t in WIDGET_TYPES:                         # parts that draw text (and the little icons) can be placed at the top, middle or bottom of their box
    if 'face' in _t['props'] or _t['type'] in ('np-playstate', 'np-shuffle', 'np-repeat'):
        _t['props'] = list(_t['props']) + ['valign']
WIDGET_TYPE_MAP = {t['type']: t for t in WIDGET_TYPES}
WX_LAYOUTS = ('icon', 'big', 'forecast', 'compact', 'hilo', 'wind', 'rain', 'minimal')
CLOCK_TIME_FMTS = ('auto', 'nolead', 'lower')
CLOCK_DAY_FMTS = ('dddd', 'ddd')
CLOCK_DATE_FMTS = ('d MMMM yyyy', 'd MMM yyyy', 'd MMMM', 'd MMM', 'MMMM d, yyyy', 'MMM d, yyyy', 'dd/MM/yyyy', 'dd/MM/yy', 'MM/dd/yyyy', 'yyyy-MM-dd', 'dd.MM.yyyy')

FACE_RE = re.compile(r'^[\w .\-()]{1,60}$')


def _uid():
    return uuid.uuid4().hex[:6]


def _valid_date(v):
    try:
        countdown.date.fromisoformat(v)
        return bool(re.match(r'^\d{4}-\d{2}-\d{2}$', v))
    except ValueError:
        return False


def new_widget(type_, x, y, w=0, font=0, align='left', text='Text', fmt='', h=0):
    t = WIDGET_TYPE_MAP[type_]
    return {'id': _uid(), 'type': type_, 'x': x, 'y': y,
            'w': w or t['w'], 'h': h or t.get('h') or 16,
            'font': font or t['font'], 'align': t.get('align') or align, 'text': '' if (text == 'Text' and type_ not in ('text', 'msg-line')) else text,
            'fmt': fmt or (t['fmts'][0] if t.get('fmts') else ''), 'entity': '', 'icon': '', 'size': t.get('size', 16), 'attach': True,
            'face': '', 'px': 16, 'bold': False, 'scroll': False, 'once': False, 'speed': 30, 'dir': 'left', 'enabled': True, 'topic': '', 'key': '', 'valign': t.get('valign', 'top'), 'sep': '/', 'sepsp': bool(t.get('sepsp', False)), 'when': 'any', 'iconpos': 'left' if type_ == 'ha-value' else '', 'cdate': '', 'ctime': '', 'cname': ''}


def new_pl_step(screen, sec, layout='', skip_idle=True):
    return {'id': _uid(), 'screen': screen, 'layout': layout, 'sid': '', 'seconds': sec, 'enabled': True, 'skipIdle': skip_idle, 'transition': 'cut'}


PL_DEFAULTS = {'playlist': 'now-playing-cover-art', 'idlePlaylist': 'weather-icon-and-temperature', 'standbyPlaylist': 'clock-classic'}      # the Screen each playlist starts with; none may be empty


def default_step(sid):
    st = new_pl_step('screen', 15)
    st['sid'] = sid
    return st


INFO_FACTS = ('artist', 'album', 'track', 'year', 'genre', 'length', 'origin', 'about', 'bio', 'songbio', 'albumbio', 'format', 'lyrion')      # the facts the Cycling details layout can show


def default_custom():
    music = [new_widget('np-artist', 0, 0, 340), new_widget('np-title', 0, 16, 340), new_widget('np-elapsed', 350, 0),
             new_widget('text', 395, 0, 12, text='/'), new_widget('np-total', 411, 0), new_widget('np-bar', 350, 18, 100, h=10)]
    cw = [new_widget('time', 8, 0, 130, 3, fmt='HH:mm:ss'), new_widget('date', 160, 0, 160, 2, fmt='dddd'),
          new_widget('date', 160, 16, 160, 2, fmt='d MMMM yyyy'), new_widget('wx-icon', 340, 0),
          new_widget('wx-temp', 380, 0, 70, 3), new_widget('wx-desc', 380, 0, 130, 2)]
    cw[5]['y'] = 0
    cw[4]['x'] = 378; cw[5]['x'] = 378; cw[5]['y'] = 16; cw[4]['font'] = 2
    return {'active': 'Music', 'autoPlaying': '', 'autoIdle': '',
            'layouts': [{'name': 'Music', 'widgets': music, 'autofit': False}, {'name': 'Clock and weather', 'widgets': cw, 'autofit': False}]}


def default_config(ip=''):
    def ovr3(*names):
        return {n: {'face': '', 'px': 0, 'bold': False, 'font': 0} for n in names}
    return {
        'setupDone': False, 'model': 'auto', 'ip': ip, 'screen': '', 'idleScreen': 'clock-classic', 'standbyScreen': 'standby-blank-screen', 'mode': 'message', 'layout': 'two', 'font': 2, 'align': 'center', 'scroll': False,
        'lines': ['Hello', 'from Claude', '', ''], 'face': '', 'px': 14, 'bold': False, 'scrollSpeed': 30,
        'lineOpts': [{'face': '', 'px': 0, 'bold': False, 'scroll': False, 'dir': 'left', 'align': ''} for _ in range(4)],
        'clock': {'template': 'classic', 'seconds': True, 'h24': True, 'date': True, 'digit': 16, 'font': 2, 'timeFont': 0, 'blink': False, 'face': '', 'px': 28, 'bold': False,
                  'fmt': {'time': 'auto', 'day': 'dddd', 'date': 'd MMMM yyyy'},
                  'zone1': 'HOME', 'zone2': {'label': 'NYC', 'tz': 'America/New_York'}, 'countdown': {'label': 'Christmas', 'date': '2026-12-25'},
                  'ovr': ovr3('time', 'day', 'date')},
        'sprites': {'character': 'random', 'speed': 25, 'step': 3},
        'np': {'font': 2, 'stationIcon': True, 'stationIcons': {}, 'stationPrefix': True, 'stream': 'normal', 'source': 'device', 'layout': 'classic', 'designs': [], 'artist': 'Pet Shop Boys', 'title': 'Left To My Own Devices', 'album': 'Actually', 'track': '3',
               'length': '3:59', 'startAt': '0:00', 'loop': True, 'restart': 0, 'face': '', 'px': 14, 'bold': False, 'scroll': 'none', 'scrollSpeed': 30, 'scrollDir': 'left', 'iconPos': 'off', 'iconPlay': True, 'iconRepeat': True, 'iconShuffle': True, 'infoOn': True, 'infoLong': 'pages', 'infoSec': 4, 'infoEvery': 20, 'infoMode': 'screen', 'infoFacts': list(INFO_FACTS),
               'sections': {'artist': {'enabled': True, 'x': 0, 'y': 0, 'w': 340, 'h': 16, 'align': 'left'},
                            'title': {'enabled': True, 'x': 0, 'y': 16, 'w': 340, 'h': 16, 'align': 'left'},
                            'time': {'enabled': True, 'x': 350, 'y': 0, 'w': 150, 'h': 32, 'align': 'left', 'mode': 'elapsed-total', 'bar': True}},
               'ovr': ovr3('artist', 'title', 'times')},
        'weather': {'place': 'Southampton', 'units': 'C', 'layout': 'icon', 'font': 2, 'face': '', 'px': 14, 'bold': False, 'rotate': False, 'rotateSec': 30, 'cycle': False, 'cycleSec': 10, 'cycleList': ['icon', 'forecast']},
        'headlines': {'feed': 'top', 'feeds': [{'id': k, 'name': 'BBC ' + v[0], 'url': v[1]} for k, v in HEADLINE_FEEDS.items()], 'url': '', 'showFeed': False, 'showSummary': False, 'feedTitle': '', 'seconds': 8, 'style': 'wrap', 'font': 2, 'face': '', 'px': 14, 'bold': False, 'align': 'left', 'dir': 'left', 'speed': 30},
        'trains': {'station': 'Southampton Central', 'to': '', 'layout': 'rows', 'font': 2, 'face': '', 'px': 14, 'bold': False},
        'flights': {'place': '', 'radius': 15, 'units': 'mi', 'route': True, 'mode': 'overhead', 'track': [], 'seconds': 7, 'count': True, 'countdown': True, 'bar': True, 'fields': ['progress', 'vs'], 'layout': 'rows', 'font': 2, 'face': '', 'px': 14, 'bold': False},
        'stations': [],
        'countdown': {'active': 'christmas', 'layout': 'icon', 'unit': 'days', 'font': 3, 'face': '', 'px': 14, 'bold': False, 'iconL': True, 'iconR': True, 'iconLN': '', 'iconRN': '', 'events': countdown.default_events()},
        'mqtt': {'host': '', 'port': 1883, 'tls': False, 'user': '', 'topic': '', 'key': '', 'decimals': -1, 'label': '', 'unit': '', 'stack': False,
                 'font': 2, 'face': '', 'px': 14, 'bold': False, 'align': 'center', 'scroll': False, 'dir': 'left', 'speed': 30},
        'custom': default_custom(),
        'ha': {'url': ''},
        'playlist': {'steps': [default_step('now-playing-cover-art')]},          # when something is playing
        'idlePlaylist': {'steps': [default_step('weather-icon-and-temperature')]},        # when nothing is playing
        'standbyPlaylist': {'steps': [default_step('clock-classic')]},        # in standby
    }


def len_seconds(t):
    """'3:59' / '1:02:03' / '240' -> seconds (0 if not understood)."""
    parts = str(t).strip().split(':')
    if len(parts) > 3:
        return 0
    n = 0
    for p in parts:
        try:
            v = int(p)
        except ValueError:
            return 0
        if v < 0:
            return 0
        n = n * 60 + v
    return n


def _g(o, k, default=None):
    return o.get(k, default) if isinstance(o, dict) else default


def _s(v):
    return '' if v is None else str(v)


def custom_config(o):
    d = default_custom()
    if not isinstance(o, dict) or o.get('layouts') is None:
        return d
    out = []
    for l in list(o.get('layouts') or [])[:20]:
        name = _s(_g(l, 'name')).strip()
        if not name:
            continue
        name = name[:40]
        if any(x['name'] == name for x in out):
            continue
        ws = []
        for w in list(_g(l, 'widgets') or [])[:40]:
            t = WIDGET_TYPE_MAP.get(_s(_g(w, 'type')))
            if not t:
                continue
            wid = re.sub(r'[^A-Za-z0-9]', '', _s(_g(w, 'id'))) or _uid()
            wid = wid[:12]
            fmt = _s(_g(w, 'fmt'))
            if t.get('fmts') and fmt not in t['fmts']:
                fmt = t['fmts'][0]
            font = to_int(_g(w, 'font'))
            if font not in FONT_H:
                font = t['font']
            al = _s(_g(w, 'align'))
            if al not in ('left', 'center', 'right'):
                al = 'left'
            ent = _s(_g(w, 'entity'))
            icon = _s(_g(w, 'icon'))
            px = to_int(_g(w, 'px')); speed = to_int(_g(w, 'speed'))
            ws.append({'id': wid, 'type': _s(_g(w, 'type')),
                       'x': clamp(to_int(_g(w, 'x')), 0, 511), 'y': clamp(to_int(_g(w, 'y')), 0, 31),
                       'w': clamp(to_int(_g(w, 'w')), 1, 512), 'h': clamp(to_int(_g(w, 'h')), 1, 32),
                       'font': font, 'align': al, 'text': ('' if (_s(_g(w, 'text')) == 'Text' and _s(_g(w, 'type')) in ('ha-value', 'mqtt-value')) else _s(_g(w, 'text'))[:100]), 'fmt': fmt,
                       'entity': ent if re.match(r'^[a-z_]+\.[A-Za-z0-9_]+$', ent) else '',
                       'icon': icon if re.match(r'^[a-z0-9\-]{1,60}$', icon) else '',
                       'size': to_int(_g(w, 'size')) if to_int(_g(w, 'size')) in (16, 24, 32) else 16,
                       'attach': _g(w, 'attach') is None or to_bool(_g(w, 'attach')),
                       'topic': _s(_g(w, 'topic')) if re.match(r'^[^\x00-\x1f#+]{1,200}$', _s(_g(w, 'topic'))) else '',
                       'key': _s(_g(w, 'key')) if re.match(r'^[A-Za-z0-9_.\- ]{1,60}$', _s(_g(w, 'key'))) else '',
                       'face': _s(_g(w, 'face')) if FACE_RE.match(_s(_g(w, 'face'))) else '',
                       'px': px if 8 <= px <= 30 else 16, 'bold': to_bool(_g(w, 'bold')), 'scroll': to_bool(_g(w, 'scroll')), 'once': to_bool(_g(w, 'once')),
                       'sepsp': to_bool(_g(w, 'sepsp')), 'noborder': to_bool(_g(w, 'noborder')), 'round': to_bool(_g(w, 'round')), 'barstyle': _s(_g(w, 'barstyle')) if _s(_g(w, 'barstyle')) in ('blocks', 'marker', 'dotted', 'ticks', 'double') else '',
                       'iconpos': _s(_g(w, 'iconpos')) if _s(_g(w, 'iconpos')) in ('left', 'right') else '',
                       'cdate': _s(_g(w, 'cdate')) if _valid_date(_s(_g(w, 'cdate'))) else '',
                       'ctime': _s(_g(w, 'ctime')) if re.match(r'^([01]\d|2[0-3]):[0-5]\d$', _s(_g(w, 'ctime'))) else '',
                       'cname': re.sub(r'["\\\x00-\x1f]', '', _s(_g(w, 'cname')))[:30],
                       'when': _s(_g(w, 'when')) if _s(_g(w, 'when')) in ('track', 'radio') else 'any',
                       'sep': (_g(w, 'sep') if _g(w, 'sep') in ('/', '-', '|', ' ', '') else '/'),
                       'valign': _s(_g(w, 'valign')) if _s(_g(w, 'valign')) in ('middle', 'bottom') else 'top',
                       'dir': 'right' if _s(_g(w, 'dir')) == 'right' else 'left',
                       'speed': speed if 5 <= speed <= 100 else 30,
                       'enabled': _g(w, 'enabled') is None or to_bool(_g(w, 'enabled'))})
        out.append({'name': name, 'widgets': ws, 'autofit': to_bool(_g(l, 'autofit'))})
    d['layouts'] = out
    names = [x['name'] for x in out]
    d['active'] = _s(_g(o, 'active')) if _s(_g(o, 'active')) in names else (names[0] if names else '')
    d['autoPlaying'] = _s(_g(o, 'autoPlaying')) if _s(_g(o, 'autoPlaying')) in names else ''
    d['autoIdle'] = _s(_g(o, 'autoIdle')) if _s(_g(o, 'autoIdle')) in names else ''
    return d


def _clean_typeface(src, dst):
    if to_int(src.get('font')) in (1, 2, 3, 11, 12, 14):
        dst['font'] = to_int(src['font'])
    if FACE_RE.match(_s(src.get('face'))):
        dst['face'] = _s(src['face'])
    if 8 <= to_int(src.get('px')) <= 30:
        dst['px'] = to_int(src['px'])
    if 'bold' in src:
        dst['bold'] = to_bool(src.get('bold'))


_STATION_RE = re.compile(r"^[A-Za-z][A-Za-z .&'-]{1,39}$")


def _clean_steps(pl):
    """The steps of a playlist, as the page sent them: only known kinds of step, bounded sizes."""
    steps = []
    for x in list(pl.get('steps') or [])[:30]:
        if _s(_g(x, 'screen')) not in ('clock', 'weather', 'headlines', 'trains', 'flights', 'mqtt', 'countdown', 'nowplaying', 'message', 'sprites', 'custom', 'screen'):
            continue
        sidv = _s(_g(x, 'sid'))
        if _s(_g(x, 'screen')) == 'screen' and not re.match(r'^[a-z0-9][a-z0-9-]{0,39}$', sidv):
            continue                                                  # a step that shows one of the Screens (its file in the screens folder)
        sid = re.sub(r'[^A-Za-z0-9]', '', _s(_g(x, 'id'))) or _uid()
        sec = clamp(to_int(_g(x, 'seconds')), 3, 3600)
        steps.append({'id': sid[:12], 'screen': _s(_g(x, 'screen')), 'layout': _s(_g(x, 'layout'))[:40], 'sid': sidv if _s(_g(x, 'screen')) == 'screen' else '', 'seconds': sec,
                      'enabled': _g(x, 'enabled') is None or to_bool(_g(x, 'enabled')),
                      'skipIdle': _g(x, 'skipIdle') is None or to_bool(_g(x, 'skipIdle')),
                      'transition': _s(_g(x, 'transition')) if _s(_g(x, 'transition')) in TRANSITIONS else 'cut'})
    return steps


def normalise(o, ip=''):
    """ConvertTo-RokuConfig: take whatever the page (or the saved file) sent and return a safe, complete config."""
    d = default_config(ip)
    if not isinstance(o, dict):
        return d
    if re.match(r'^\d{1,3}(\.\d{1,3}){3}$', _s(o.get('ip'))):
        d['ip'] = _s(o['ip'])
    if o.get('model') == 'auto' or o.get('model') in __import__('display').PROFILES:
        d['model'] = o['model']
    if o.get('mode') in ('message', 'clock', 'nowplaying', 'auto', 'sprites', 'weather', 'headlines', 'trains', 'flights', 'mqtt', 'countdown', 'custom', 'playlist', 'off'):
        d['mode'] = o['mode']
    if re.match(r'^[a-z0-9][a-z0-9-]{0,39}$', _s(o.get('screen'))):        # the Screen last chosen (its file in the screens folder)
        d['screen'] = _s(o['screen'])
    if 'standbyScreen' in o and (re.match(r'^[a-z0-9][a-z0-9-]{0,39}$', _s(o.get('standbyScreen'))) or _s(o.get('standbyScreen')) in ('', '@playlist')):
        d['standbyScreen'] = _s(o['standbyScreen'])                       # the Screen shown while in standby ('' = a blank display)
    if 'idleScreen' in o and (re.match(r'^[a-z0-9][a-z0-9-]{0,39}$', _s(o.get('idleScreen'))) or _s(o.get('idleScreen')) in ('', '@playlist')):
        d['idleScreen'] = _s(o['idleScreen'])                              # the Screen shown while nothing is playing ('' = the built-in clock)
    st = o.get('stations')
    if isinstance(st, list):
        d['stations'] = [{'name': _s(x.get('name'))[:40], 'url': _s(x.get('url'))[:400]} for x in st[:18]
                         if isinstance(x, dict) and _s(x.get('name')) and re.match(r'^https?://\S{4,}$', _s(x.get('url')))]
    cdo = o.get('countdown')
    if isinstance(cdo, dict):
        cd = d['countdown']
        _clean_typeface(cdo, cd)
        for k in ('iconLN', 'iconRN'):
            if k in cdo:
                cd[k] = _s(cdo.get(k)) if countdown.valid_icon(_s(cdo.get(k))) else ''
        for k in ('iconL', 'iconR'):
            if k in cdo:
                cd[k] = to_bool(cdo.get(k))
        if _s(cdo.get('layout')) in ('icon', 'dhm', 'both', 'line', 'two', 'datetime', 'dtico'):
            cd['layout'] = _s(cdo['layout'])
        if _s(cdo.get('unit')) in ('days', 'sleeps'):
            cd['unit'] = _s(cdo['unit'])
        evs = []
        for e in list(cdo.get('events') or [])[:40]:
            if not isinstance(e, dict) or not re.match(r'^[a-z0-9][a-z0-9-]{0,29}$', _s(e.get('id'))) or any(x['id'] == _s(e['id']) for x in evs):
                continue
            dt = _s(e.get('date'))
            if dt and not re.match(r'^\d{4}-\d{2}-\d{2}$', dt):
                dt = ''
            try:
                if dt:
                    countdown.date.fromisoformat(dt)
            except ValueError:
                dt = ''
            tm = _s(e.get('time'))
            tm = tm if re.match(r'^([01]\d|2[0-3]):[0-5]\d$', tm) else ''
            ic = _s(e.get('icon'))
            evs.append({'id': _s(e['id']), 'name': re.sub(r'["\\\x00-\x1f]', '', _s(e.get('name')))[:30] or 'Countdown', 'icon': ic if countdown.valid_icon(ic) else 'Calendar',
                        'rule': _s(e.get('rule')) if _s(e.get('rule')) in countdown.RULES else '', 'date': dt, 'time': tm, 'yearly': to_bool(e.get('yearly'))})
        if evs:
            cd['events'] = evs
        a = _s(cdo.get('active'))
        cd['active'] = a if any(x['id'] == a for x in cd['events']) else cd['events'][0]['id']
    mq = o.get('mqtt')
    if isinstance(mq, dict):
        m = d['mqtt']
        if re.match(r'^[A-Za-z0-9.\-]{1,100}$', _s(mq.get('host')).strip()):
            m['host'] = _s(mq.get('host')).strip()
        if 1 <= to_int(mq.get('port')) <= 65535:
            m['port'] = to_int(mq['port'])
        m['tls'] = to_bool(mq.get('tls'))
        if re.match(r'^[^\x00-\x1f]{0,64}$', _s(mq.get('user'))):
            m['user'] = _s(mq.get('user'))
        if re.match(r'^[^\x00-\x1f]{0,200}$', _s(mq.get('topic')).strip()):
            m['topic'] = _s(mq.get('topic')).strip()
        if re.match(r'^[A-Za-z0-9_.\- ]{0,60}$', _s(mq.get('key'))):
            m['key'] = _s(mq['key']).strip()
        if -1 <= to_int(mq.get('decimals')) <= 6:
            m['decimals'] = to_int(mq['decimals'])
        m['label'] = _s(mq.get('label'))[:40]
        m['unit'] = _s(mq.get('unit'))[:12]
        m['stack'] = to_bool(mq.get('stack'))
        if to_int(mq.get('font')) in (1, 2, 3, 11, 12, 14):
            m['font'] = to_int(mq['font'])
        if FACE_RE.match(_s(mq.get('face'))):
            m['face'] = _s(mq['face'])
        if 8 <= to_int(mq.get('px')) <= 30:
            m['px'] = to_int(mq['px'])
        m['bold'] = to_bool(mq.get('bold'))
        m['scroll'] = to_bool(mq.get('scroll'))
        if _s(mq.get('dir')) == 'right':
            m['dir'] = 'right'
        if 5 <= to_int(mq.get('speed')) <= 100:
            m['speed'] = to_int(mq['speed'])
        if _s(mq.get('align')) in ('left', 'center', 'right'):
            m['align'] = _s(mq['align'])
    hl = o.get('headlines')
    if isinstance(hl, dict):
        h = d['headlines']
        fl = hl.get('feeds')
        if isinstance(fl, list):                                    # the user's feed list (add / delete)
            out, seen = [], set()
            for it in fl[:60]:
                if not isinstance(it, dict):
                    continue
                fid, nm, fu = _s(it.get('id')), re.sub(r'["\\\r\n]', '', _s(it.get('name'))).strip()[:40], _s(it.get('url')).strip()
                if re.match(r'^[\w-]{1,24}$', fid) and fid not in seen and nm and re.match(r'^https?://\S{4,300}$', fu):
                    seen.add(fid)
                    out.append({'id': fid, 'name': nm, 'url': fu})
            if out:                                                 # an empty list is never a real choice (the picker needs one): keep the standard BBC feeds instead
                h['feeds'] = out
        elif _s(hl.get('feed')) == 'custom' and re.match(r'^https?://\S{4,300}$', _s(hl.get('url'))):
            u = _s(hl['url'])                                       # an older config: keep its own address as a saved feed
            host = re.sub(r'^www\.', '', re.sub(r'^https?://([^/]+).*$', r'\1', u))[:40] or 'My feed'
            h['feeds'] = h['feeds'] + [{'id': 'my1', 'name': host, 'url': u}]
            hl = dict(hl, feed='my1')
        if _s(hl.get('feed')) in [f['id'] for f in h['feeds']]:
            h['feed'] = _s(hl['feed'])
        elif h['feeds'] and h['feed'] not in [f['id'] for f in h['feeds']]:
            h['feed'] = h['feeds'][0]['id']
        h['showFeed'] = bool(hl.get('showFeed'))
        h['showSummary'] = bool(hl.get('showSummary'))
        h['feedTitle'] = _s(hl.get('feedTitle'))[:30]
        if to_int(hl.get('seconds')):
            h['seconds'] = clamp(to_int(hl['seconds']), 3, 60)
        if _s(hl.get('style')) in ('wrap', 'scroll', 'list', 'age'):
            h['style'] = _s(hl['style'])
        if to_int(hl.get('font')) in (1, 2, 3, 11, 12, 14):
            h['font'] = to_int(hl['font'])
        if FACE_RE.match(_s(hl.get('face'))):
            h['face'] = _s(hl['face'])
        if 8 <= to_int(hl.get('px')) <= 30:
            h['px'] = to_int(hl['px'])
        h['bold'] = to_bool(hl.get('bold'))
        if _s(hl.get('align')) in ('left', 'center', 'right'):
            h['align'] = _s(hl['align'])
        if _s(hl.get('dir')) == 'right':
            h['dir'] = 'right'
        if 5 <= to_int(hl.get('speed')) <= 100:
            h['speed'] = to_int(hl['speed'])
    tr = o.get('trains')
    if isinstance(tr, dict):
        if _STATION_RE.match(_s(tr.get('station')).strip()):
            d['trains']['station'] = _s(tr['station']).strip()
        d['trains']['to'] = _s(tr.get('to')).strip() if _STATION_RE.match(_s(tr.get('to')).strip()) else ''
        if _s(tr.get('layout')) in ('rows', 'next'):
            d['trains']['layout'] = _s(tr['layout'])
        _clean_typeface(tr, d['trains'])
    fl = o.get('flights')
    if isinstance(fl, dict):
        pl = _s(fl.get('place')).strip()
        d['flights']['place'] = pl if re.match(r"^[\w .,'&()-]{0,60}$", pl) else d['flights']['place']
        rd = to_int(fl.get('radius'))
        if 1 <= rd <= 100:
            d['flights']['radius'] = rd
        if fl.get('units') in ('mi', 'km', 'nm'):
            d['flights']['units'] = fl['units']
        if isinstance(fl.get('route'), bool):
            d['flights']['route'] = fl['route']
        if _s(fl.get('layout')) in ('rows', 'scroll', 'all'):
            d['flights']['layout'] = _s(fl['layout'])
        if _s(fl.get('mode')) in ('overhead', 'track'):
            d['flights']['mode'] = _s(fl['mode'])
        if 'track' in fl:
            raw = fl['track'] if isinstance(fl['track'], list) else re.split(r'[,;\s]+', _s(fl['track']))
            tr = []
            for x in raw:
                x = _s(x).strip().upper()
                if re.match(r'^[A-Z0-9]{2,3}\d{1,4}[A-Z]?$', x) and x not in tr:
                    tr.append(x)
            d['flights']['track'] = tr[:6]
        if 3 <= to_int(fl.get('seconds')) <= 60:
            d['flights']['seconds'] = to_int(fl['seconds'])
        if 'bar' in fl:
            d['flights']['bar'] = to_bool(fl.get('bar'))
        if 'countdown' in fl:
            d['flights']['countdown'] = to_bool(fl.get('countdown'))
        if 'count' in fl:
            d['flights']['count'] = to_bool(fl.get('count'))
        if isinstance(fl.get('fields'), list):
            d['flights']['fields'] = [x for i, x in enumerate(fl['fields']) if x in ('reg', 'typename', 'vs', 'hdg', 'approach', 'squawk', 'progress', 'togo', 'eta') and x not in fl['fields'][:i]]
        _clean_typeface(fl, d['flights'])
    sp = o.get('sprites')
    if isinstance(sp, dict):
        if sp.get('character') in ('random', 'xmas', 'chase', 'eat') or re.match(r'^[\w .\-()]{1,40}$', _s(sp.get('character'))):
            d['sprites']['character'] = _s(sp['character'])
        sv = to_int(sp.get('speed'))
        if 1 <= sv <= 5 and not sp.get('step'):
            d['sprites']['speed'] = {1: 10, 2: 15, 3: 25, 4: 35, 5: 50}[sv]
            d['sprites']['step'] = {1: 1, 2: 2, 3: 3, 4: 4, 5: 6}[sv]
        else:
            if sv:
                d['sprites']['speed'] = clamp(sv, 5, 100)
            if sp.get('step'):
                d['sprites']['step'] = clamp(to_int(sp['step']), 1, 8)
    ha = o.get('ha')
    if isinstance(ha, dict) and re.match(r'^https?://[A-Za-z0-9.\-]+(:\d{1,5})?/?$', _s(ha.get('url'))):
        d['ha']['url'] = _s(ha['url']).rstrip('/')
    if o.get('custom'):
        d['custom'] = custom_config(o['custom'])
    for key in ('playlist', 'idlePlaylist', 'standbyPlaylist'):      # the three playlists: when playing, when nothing is playing, and standby
        pl = o.get(key)
        if isinstance(pl, dict) and pl.get('steps') is not None:
            d[key]['steps'] = _clean_steps(pl)
    for pk, sk in (('idlePlaylist', 'idleScreen'), ('standbyPlaylist', 'standbyScreen')):      # these two are managed from the playlists now: an older single screen becomes the playlist's one step
        if d.get(sk) != '@playlist':
            if d.get(sk) and not d[pk]['steps']:
                st = new_pl_step('screen', 30)
                st['sid'] = d[sk]
                d[pk]['steps'] = [st]
            d[sk] = '@playlist'
    for key, sid in PL_DEFAULTS.items():                              # an empty playlist shows nothing: each of the three always has at least one step
        if not d[key]['steps']:
            d[key]['steps'] = [default_step(sid)]
    wx = o.get('weather')
    if isinstance(wx, dict):
        w = d['weather']
        if _s(wx.get('place')).strip():
            w['place'] = _s(wx['place']).strip()[:80]
        if wx.get('units') in ('C', 'F'):
            w['units'] = wx['units']
        if wx.get('layout') in WX_LAYOUTS:
            w['layout'] = wx['layout']
        w['cycle'] = False                                     # the weather stays on the layout that was chosen
        if to_int(wx.get('cycleSec')):
            w['cycleSec'] = clamp(to_int(wx['cycleSec']), 3, 120)
        if isinstance(wx.get('cycleList'), list):
            w['cycleList'] = [x for i, x in enumerate(wx['cycleList']) if x in WX_LAYOUTS and x not in wx['cycleList'][:i]]
        _clean_typeface(wx, w)
        w['rotate'] = False
        if to_int(wx.get('rotateSec')):
            w['rotateSec'] = clamp(to_int(wx['rotateSec']), 10, 300)
    n = o.get('np')
    if isinstance(n, dict):
        q = d['np']
        if n.get('source') in ('simulated', 'device'):
            q['source'] = n['source']
        q['stationPrefix'] = to_bool(n.get('stationPrefix'))
        q['stationIcon'] = to_bool(n.get('stationIcon'))
        if isinstance(n.get('stationIcons'), dict):                 # {station name: picture in the images folder}
            q['stationIcons'] = {_s(k).replace('"', '').strip().lower()[:60]: _s(v) for k, v in list(n['stationIcons'].items())[:60]
                                 if re.match(r'^[\w .\-()]{1,60}\.png$', _s(v)) and _s(k).strip()}
        if to_int(n.get('font')) in (1, 2, 3, 11, 12, 14):
            q['font'] = to_int(n['font'])
        if n.get('stream') in ('normal', 'time', 'date', 'both'):
            q['stream'] = n['stream']
        if n.get('layout') in ('classic', 'wide', 'big', 'countdown', 'album', 'track', 'art', 'eq', 'segments', 'sections', 'roku') or re.match(r'^design:.{1,40}$', _s(n.get('layout'))):
            q['layout'] = _s(n['layout'])
        elif _s(n.get('layout')) == 'cycle':                   # the old Cycling details layout: the Classic layout with the facts switched on
            q['layout'] = 'classic'
            q['infoOn'] = True
        if isinstance(n.get('designs'), list):                 # layouts made in the Now playing designer: only time, date and now playing parts
            ds = custom_config({'layouts': n['designs']})['layouts']
            for lay in ds:
                lay['widgets'] = [w for w in lay['widgets'] if WIDGET_TYPE_MAP[w['type']]['section'] in ('Time and date', 'Now playing')]
            q['designs'] = ds
        if n.get('artist') is not None:
            q['artist'] = _s(n['artist'])[:100]
        if n.get('title') is not None:
            q['title'] = _s(n['title'])[:100]
        if n.get('album') is not None:
            q['album'] = _s(n['album'])[:100]
        if n.get('track') is not None:
            q['track'] = re.sub(r'[^0-9]', '', _s(n['track']))[:3]
        if len_seconds(_s(n.get('length'))) > 0:
            q['length'] = _s(n['length']).strip()
        if n.get('startAt') is not None and _s(n['startAt']).strip() != '' and len_seconds(_s(n['startAt'])) >= 0 and _s(n['startAt']).strip() not in ('-',):
            if all(c.isdigit() or c == ':' for c in _s(n['startAt']).strip()):
                q['startAt'] = _s(n['startAt']).strip()
        q['loop'] = to_bool(n.get('loop'))
        if FACE_RE.match(_s(n.get('face'))):
            q['face'] = _s(n['face'])
        if 8 <= to_int(n.get('px')) <= 30:
            q['px'] = to_int(n['px'])
        q['bold'] = to_bool(n.get('bold'))
        if _s(n.get('scroll')) in ('none', 'artist', 'title', 'both'):
            q['scroll'] = _s(n['scroll'])
        if 5 <= to_int(n.get('scrollSpeed')) <= 100:
            q['scrollSpeed'] = to_int(n['scrollSpeed'])
        if isinstance(n.get('infoFacts'), list):               # which facts the "Cycling details" layout shows
            got = [_s(x) for x in n['infoFacts']]
            if not {'songbio', 'albumbio'} & set(got) and set(got) >= {'artist', 'bio'}:       # a list saved before the song and album facts existed: switch them on too
                got += ['songbio', 'albumbio']
            q['infoFacts'] = [f for i, f in enumerate(got) if f in INFO_FACTS and f not in got[:i]]      # the order the person chose
        if _s(n.get('infoLong')) in ('pages', 'scroll'):
            q['infoLong'] = _s(n['infoLong'])
        if _s(n.get('iconPos')) in ('off', 'tr', 'br'):
            q['iconPos'] = _s(n['iconPos'])
        for k in ('iconPlay', 'iconRepeat', 'iconShuffle'):
            if n.get(k) is not None:
                q[k] = to_bool(n[k])
        q['infoOn'] = True                                     # the facts always take turns with the artist (there is no switch for it any more)
        if n.get('infoSec') is not None and 0 <= to_int(n.get('infoSec')) <= 30:       # 0 = the facts do not take turns
            q['infoSec'] = to_int(n['infoSec'])
        if n.get('infoEvery') is not None and 5 <= to_int(n.get('infoEvery')) <= 600:   # seconds of the normal screen between visits of the facts screen
            q['infoEvery'] = to_int(n['infoEvery'])
        if _s(n.get('infoMode')) in ('screen', 'inline'):          # the facts on a screen of their own (the default), or in the artist's place (the old way)
            q['infoMode'] = _s(n['infoMode'])
        if _s(n.get('scrollDir')) == 'right':
            q['scrollDir'] = 'right'
        secs = n.get('sections')
        if isinstance(secs, dict):
            for k in ('artist', 'title', 'time'):
                sq = secs.get(k)
                if not isinstance(sq, dict):
                    continue
                so = q['sections'][k]
                so['enabled'] = sq.get('enabled') is None or to_bool(sq.get('enabled'))
                so['x'] = clamp(to_int(sq.get('x')), 0, 511); so['y'] = clamp(to_int(sq.get('y')), 0, 31)
                so['w'] = clamp(to_int(sq.get('w')), 8, 512 - so['x']); so['h'] = clamp(to_int(sq.get('h')), 8, 32 - so['y'])
                if _s(sq.get('align')) in ('left', 'center', 'right'):
                    so['align'] = _s(sq['align'])
                if k == 'time':
                    if _s(sq.get('mode')) in ('elapsed-total', 'elapsed-remaining', 'remaining', 'elapsed'):
                        so['mode'] = _s(sq['mode'])
                    so['bar'] = to_bool(sq.get('bar'))
        ov = n.get('ovr')
        if isinstance(ov, dict):
            for k in ('artist', 'title', 'times'):
                qq = ov.get(k)
                if not isinstance(qq, dict):
                    continue
                if re.match(r'^(@builtin|[\w .\-()]{1,60})$', _s(qq.get('face'))):
                    q['ovr'][k]['face'] = _s(qq['face'])
                if 8 <= to_int(qq.get('px')) <= 30:
                    q['ovr'][k]['px'] = to_int(qq['px'])
                q['ovr'][k]['bold'] = to_bool(qq.get('bold'))
                if 'font' in qq and to_int(qq.get('font')) in (0, 1, 2, 11, 12, 14):
                    q['ovr'][k]['font'] = to_int(qq['font'])
        if n.get('restart'):
            try:
                q['restart'] = float(n['restart'])
            except (TypeError, ValueError):
                pass
    if o.get('layout') in ('two', 'big', 'four'):
        d['layout'] = o['layout']
    if to_int(o.get('font')) in (1, 2, 3, 11, 12, 14):
        d['font'] = to_int(o['font'])
    if o.get('align') in ('left', 'center'):
        d['align'] = o['align']
    d['scroll'] = to_bool(o.get('scroll'))
    if FACE_RE.match(_s(o.get('face'))):
        d['face'] = _s(o['face'])
    if 8 <= to_int(o.get('px')) <= 30:
        d['px'] = to_int(o['px'])
    d['bold'] = to_bool(o.get('bold'))
    if 5 <= to_int(o.get('scrollSpeed')) <= 100:
        d['scrollSpeed'] = to_int(o['scrollSpeed'])
    for li, lq in enumerate(list(o.get('lineOpts') or [])[:4]):
        if not isinstance(lq, dict):
            continue
        if re.match(r'^(b:\d{1,2}|[\w .\-()]{1,60})$', _s(lq.get('face'))):
            d['lineOpts'][li]['face'] = _s(lq['face'])
        if 8 <= to_int(lq.get('px')) <= 30:
            d['lineOpts'][li]['px'] = to_int(lq['px'])
        d['lineOpts'][li]['bold'] = to_bool(lq.get('bold')); d['lineOpts'][li]['scroll'] = to_bool(lq.get('scroll'))
        d['lineOpts'][li]['dir'] = 'right' if _s(lq.get('dir')) == 'right' else 'left'
        if _s(lq.get('align')) in ('left', 'center', 'right'):
            d['lineOpts'][li]['align'] = _s(lq['align'])
    ls = [_s(t)[:200] for t in (o.get('lines') or [])]
    d['lines'] = [ls[i] if i < len(ls) else '' for i in range(4)]
    ck = o.get('clock')
    if isinstance(ck, dict):
        c = d['clock']
        c['seconds'] = to_bool(ck.get('seconds')); c['h24'] = to_bool(ck.get('h24')); c['date'] = to_bool(ck.get('date'))
        if ck.get('digit'):
            c['digit'] = clamp(to_int(ck['digit']), 13, 30)
        if ck.get('template') in ('classic', 'segments', 'dashboard', 'stacked', 'oneline', 'analogue', 'bigcentre', 'binary', 'dual', 'timewx', 'countdown', 'daybar', 'flip', 'dualdial', 'ticker'):
            c['template'] = ck['template']
        if to_int(ck.get('font')) in (1, 2, 11, 12, 14):
            c['font'] = to_int(ck['font'])
        if 'timeFont' in ck and to_int(ck.get('timeFont')) in (0, 1, 2, 3, 11, 12, 14):
            c['timeFont'] = to_int(ck['timeFont'])
        c['blink'] = to_bool(ck.get('blink'))
        if FACE_RE.match(_s(ck.get('face'))):
            c['face'] = _s(ck['face'])
        if 8 <= to_int(ck.get('px')) <= 30:
            c['px'] = to_int(ck['px'])
        c['bold'] = to_bool(ck.get('bold'))
        if 'zone1' in ck and re.match(r'^[\w .\-]{0,5}$', _s(ck['zone1'])):
            c['zone1'] = _s(ck['zone1'])
        z2 = ck.get('zone2')
        if isinstance(z2, dict):
            if re.match(r'^[\w .\-]{0,5}$', _s(z2.get('label'))):
                c['zone2']['label'] = _s(z2['label'])
            if re.match(r'^[A-Za-z0-9_/+:\- ]{1,40}$', _s(z2.get('tz'))):
                c['zone2']['tz'] = _s(z2['tz']).strip()
        cdn = ck.get('countdown')
        if isinstance(cdn, dict):
            c['countdown']['label'] = re.sub(r'["\\\r\n]', '', _s(cdn.get('label')))[:30]
            if re.match(r'^\d{4}-\d{2}-\d{2}$', _s(cdn.get('date'))):
                c['countdown']['date'] = _s(cdn['date'])
        fm = ck.get('fmt')
        if isinstance(fm, dict):
            for k, ok in (('time', CLOCK_TIME_FMTS), ('day', CLOCK_DAY_FMTS), ('date', CLOCK_DATE_FMTS)):
                if _s(fm.get(k)) in ok:
                    c['fmt'][k] = _s(fm[k])
        ov = ck.get('ovr')
        if isinstance(ov, dict):
            for k in ('time', 'day', 'date'):
                qq = ov.get(k)
                if not isinstance(qq, dict):
                    continue
                if re.match(r'^(@builtin|[\w .\-()]{1,60})$', _s(qq.get('face'))):
                    c['ovr'][k]['face'] = _s(qq['face'])
                if 8 <= to_int(qq.get('px')) <= 30:
                    c['ovr'][k]['px'] = to_int(qq['px'])
                c['ovr'][k]['bold'] = to_bool(qq.get('bold'))
                if 'font' in qq and to_int(qq.get('font')) in (0, 1, 2, 3, 11, 12, 14):
                    c['ovr'][k]['font'] = to_int(qq['font'])
    return d


def load_config(ip=None):
    cfg = None
    try:
        with open(S.config_path, 'r', encoding='utf-8-sig') as f:
            raw = json.load(f)
        cfg = normalise(raw, ip or '')
        cfg['setupDone'] = bool(raw.get('setupDone', True))              # a config from before the first-run setup existed counts as set up
    except (OSError, ValueError):
        cfg = None
    if cfg is None:                                                  # no settings yet: start from the shipped defaults, else the built-in ones
        try:
            with open(os.path.join(APP, 'roku-config.default.json'), 'r', encoding='utf-8-sig') as f:
                cfg = normalise(json.load(f), ip or '')
            cfg['setupDone'] = False
        except (OSError, ValueError):
            cfg = None
    if cfg is None:
        cfg = default_config(ip or '')
    if ip:
        cfg['ip'] = ip
        cfg['setupDone'] = True
    return cfg


def save_config():
    save_json(S.config_path, S.cfg, indent=2)


def get_custom_layout(name):
    for l in S.cfg['custom']['layouts']:
        if l['name'] == name:
            return l
    return None
