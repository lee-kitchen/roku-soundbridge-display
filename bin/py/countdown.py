"""Countdown screens: days to Christmas, a Disney holiday, a birthday... Templates with icons (sprites/Countdown) and your own dates."""
import re
from datetime import date, datetime, time as dtime, timedelta

import display
import fonts
import images
from util import FONT_H, S, new_elem, now

# id, name, icon (a picture in sprites/Countdown), rule ('' = needs a date from the user), yearly
TEMPLATES = [
    ('christmas', 'Christmas', 'Christmas Tree', 'xmas', True),
    ('newyear', "New Year's Day", 'Party', 'newyear', True),
    ('halloween', 'Halloween', 'Pumpkin', 'halloween', True),
    ('bonfire', 'Bonfire Night', 'Star', 'bonfire', True),
    ('valentine', "Valentine's Day", 'Heart', 'valentine', True),
    ('easter', 'Easter', 'Bunny', 'easter', True),
    ('disney', 'Disney Holiday', 'Castle', '', False),
    ('holiday', 'Holiday', 'Plane', '', False),
    ('cruise', 'Cruise', 'Cruise Ship', '', False),
    ('birthday', 'Birthday', 'Birthday Cake', '', True),
    ('wedding', 'Wedding', 'Rings', '', False),
    ('anniversary', 'Anniversary', 'Heart', '', True),
    ('baby', 'New Baby', 'Baby', '', False),
    ('school', 'Back to School', 'School Bag', '', False),
    ('graduation', 'Graduation', 'Graduation', '', False),
    ('retire', 'Retirement', 'Palm Tree', '', False),
    ('concert', 'Concert', 'Music', '', False),
    ('match', 'Big Match', 'Football', '', False),
    ('camping', 'Camping Trip', 'Tent', '', False),
]
ICONS = ['Christmas Tree', 'Party', 'Pumpkin', 'Star', 'Heart', 'Bunny', 'Castle', 'Plane', 'Cruise Ship', 'Birthday Cake', 'Rings', 'Baby', 'School Bag', 'Graduation',
         'Palm Tree', 'Music', 'Football', 'Tent', 'Car', 'Gift', 'Snowman', 'Balloon', 'Calendar', 'Clock', 'Trophy', 'Ticket']
RULES = ('', 'xmas', 'newyear', 'halloween', 'bonfire', 'valentine', 'easter')
_FIXED = {'xmas': (12, 25), 'newyear': (1, 1), 'halloween': (10, 31), 'bonfire': (11, 5), 'valentine': (2, 14)}


def valid_icon(n):
    import splib
    return n in ICONS or n in splib.registry()


def img(name):
    """The picture name for an icon: the Countdown sprites keep their own prefix, any other sprite in the library is 'sprite - Name.png'."""
    import splib
    n = str(name or '')
    r = splib.registry().get(n)
    return ('sprite - ' if r and r[0] != 'Countdown' else 'countdown - ') + n + '.png'


def default_events():
    return [{'id': i, 'name': n, 'icon': ic, 'rule': r, 'date': '', 'time': '', 'yearly': y} for i, n, ic, r, y in TEMPLATES]


def easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mo = (h + l - 7 * m + 114) // 31
    return date(y, mo, ((h + l - 7 * m + 114) % 31) + 1)


def _on(y, m, d):
    try:
        return date(y, m, d)
    except ValueError:
        return date(y, 2, 28)                                  # 29 February in a year that has none


def target(ev, today):
    """The date the countdown is heading for (the next one for yearly events), or None when no date is set."""
    r = ev.get('rule') or ''
    if r:
        for y in (today.year, today.year + 1):
            t = easter(y) if r == 'easter' else _on(y, *_FIXED[r])
            if t >= today:
                return t
        return None
    try:
        t = date.fromisoformat(str(ev.get('date') or ''))
    except ValueError:
        return None
    if ev.get('yearly'):
        for y in (today.year, today.year + 1):
            c = _on(y, t.month, t.day)
            if c >= today:
                return c
    return t


def find(c):
    cd = c['countdown']
    return next((e for e in cd['events'] if e['id'] == cd['active']), cd['events'][0] if cd['events'] else None)


def target_dt(ev, nowdt):
    """The moment the countdown is heading for: the date plus the optional time (midnight when none is set). A yearly one whose time has passed today moves on a year."""
    today = nowdt.date()
    t = target(ev, today)
    if t is None:
        return None
    hh, mm = (int(x) for x in (ev.get('time') or '00:00').split(':'))
    dt = datetime.combine(t, dtime(hh, mm))
    if ev.get('time') and dt <= nowdt and (ev.get('yearly') or ev.get('rule')):
        t2 = target(ev, today + timedelta(days=1))
        if t2:
            dt = datetime.combine(t2, dtime(hh, mm))
    return dt


def info(ev, today=None):
    """{'days': n (negative = passed), 'date': iso or ''} for the preview cards in the page."""
    today = today or now().date()
    t = target(ev, today)
    return {'days': (t - today).days if t else None, 'date': t.isoformat() if t else ''}


def _icon(ev, x, size=30, name=None):
    ic = images.icon_cmds(img(name or ev.get('icon')), size, size)
    if not ic:
        return None, 0
    cmds, w, h = ic
    oy = (32 - h) // 2
    out = []
    for cmd in cmds:
        m = re.match(r'^rect (\d+) (\d+) (\d+) (\d+)$', cmd)
        if m:
            out.append(f'rect {x + int(m.group(1))} {oy + int(m.group(2))} {m.group(3)} {m.group(4)}')
    return out, w


def _clean(t, n=40):
    return re.sub(r'["\\]', '', str(t))[:n]


class _Type:
    """The chosen typeface: a custom one at a size, or a Roku font. draw() gives (commands, width, height) for text in a role (num = big, main, small)."""
    def __init__(self, cd):
        self.face, self.px, self.bold = str(cd.get('face') or ''), int(cd.get('px') or 14), bool(cd.get('bold'))
        self.font = int(cd.get('font') or 3)
        if self.face and not fonts.font_text(self.face, self.px, self.bold, '0', 32):
            self.face = ''

    def draw(self, role, text, x, y, maxh, cell=None):
        text = str(text)
        if not text:
            return [], 0, 0
        if self.face:
            px = min(30, max(8, int(self.px * 1.9))) if role == 'num' else max(8, int(self.px * 0.6)) if role == 'small' else self.px
            r = fonts.font_text(self.face, px, self.bold, text, maxh)
            if r:
                oy = y + (maxh - int(r['h'])) // 2 if cell is None else y + (cell - int(r['h'])) // 2
                return fonts.font_cmds(r, x, oy), int(r['w']), int(r['h'])
        f = 3 if role == 'num' else 1 if role == 'small' else self.font
        if f == 3 and (maxh < 32 or role == 'main' and cell):
            f = 2
        if f not in FONT_H:
            f = 2
        h = FONT_H[f]
        oy = y + ((cell if cell is not None else maxh) - h) // 2
        return [f'font {f}', f'text {x} {oy} "{text}"'], fonts.text_w(text, f), h

    def fit(self, role, text, width, maxh):
        text = str(text)
        while len(text) > 1 and self.draw(role, text, 0, 0, maxh)[1] > width:
            text = text[:-1]
        return text


def date_text(dt, f=''):
    """A date in one of the formats a Countdown date part offers ('' or 'Default' keeps the original Fri 01 Jan 2027)."""
    d = str(dt.day)
    return {'Fri 1 Jan 2027': dt.strftime('%a ') + d + dt.strftime(' %b %Y'), '1 January 2027': d + dt.strftime(' %B %Y'),
            'Friday 1 January': dt.strftime('%A ') + d + dt.strftime(' %B'), '01/01/2027': dt.strftime('%d/%m/%Y'), '2027-01-01': dt.strftime('%Y-%m-%d'),
            'Fri 1 Jan': dt.strftime('%a ') + d + dt.strftime(' %b'), '1 Jan': d + dt.strftime(' %b')}.get(f) or dt.strftime('%a %d %b %Y')


def _when(dt, ev, f=''):
    return date_text(dt, f) + (' ' + dt.strftime('%H:%M') if ev.get('time') else '')


def add_countdown_scene(s, c):
    cd = c['countdown']
    ev = find(c)
    W, H = display.width(), display.height()
    nowdt = now().replace(second=0, microsecond=0)
    today = nowdt.date()
    unit = 'sleep' if cd.get('unit') == 'sleeps' else 'day'
    T = _Type(cd)
    if not ev:
        s.append(new_elem('cd-none', 0, 0, W, H, ['font 2', f'text c {(H - 16) // 2} "No countdown chosen"']))
        S.group = 'countdown:none'
        return
    name = _clean(ev['name'])
    tdt = target_dt(ev, nowdt)
    if tdt is None:
        s.append(new_elem('cd-none', 0, 0, W, H, ['font 2', f'text c {(H - 16) // 2} "Set a date for {name}"']))
        S.group = f'countdown:nodate:{name}'
        return
    n = (tdt.date() - today).days
    lay = cd.get('layout') or 'icon'
    with_icon = H < 32 and lay in ('icon', 'dhm', 'both', 'dtico')       # a 16 pixel display shows these as one line, with the picture small at the left
    if with_icon:
        lay = 'line'
    if n == 0:
        big, sm = 'TODAY!', ''
    elif n > 0:
        big, sm = str(n), unit + ('' if n == 1 else 's') + ' until'
    else:
        big, sm = str(-n), unit + ('' if n == -1 else 's') + ' since'
    secs = int((tdt - nowdt).total_seconds())
    if lay == 'dhm':
        big, sm = ('Done', 'since') if secs <= 0 else (f'{secs // 86400}d {secs // 3600 % 24:02d}h {secs // 60 % 60:02d}m', 'until')
    sig = f'{lay}|{cd.get('iconL', True)}{cd.get('iconR', True)}{cd.get('iconLN')}{cd.get('iconRN')}|{ev["id"]}|{name}|{ev.get("icon")}|{big}|{sm}|{_when(tdt, ev)}|{nowdt:%d%H%M}|{T.face}{T.px}{T.bold}{T.font}'
    S.group = 'countdown:' + str(hash(sig))
    nowtxt = nowdt.strftime('%a %d %b %Y  %H:%M')

    def row(role, text, y, h, x0=0, width=None):                    # a centred line of text (between x0 and x0 + width)
        width = W if width is None else width
        text = T.fit(role, text, width - 4, h)
        w = T.draw(role, text, 0, y, h)[1]
        return T.draw(role, text, x0 + max(0, (width - w) // 2), y, h)[0]

    if lay == 'line':
        txt = f'TODAY is {name}!' if n == 0 else f'{big} {sm.replace(" until", " to")} {name}'
        ic16, iw16 = [], 0
        if with_icon and (cd.get('iconL', True) or cd.get('iconR', True)):
            got = images.icon_cmds(img(cd.get('iconLN') or ev.get('icon')), 16, 16)
            if got:
                oy = max(0, (H - got[2]) // 2)
                iw16 = got[1] + 6
                for cmd in got[0]:
                    m = re.match(r'^rect (\d+) (\d+) (\d+) (\d+)$', cmd)
                    if m:
                        ic16.append(f'rect {2 + int(m.group(1))} {oy + int(m.group(2))} {m.group(3)} {m.group(4)}')
        s.append(new_elem('cd-line', 0, 0, W, H, ic16 + row('main', txt, 0, H, iw16, W - iw16)))
        return
    if lay == 'two':
        bot = 'is TODAY!' if n == 0 else f'{big} {sm.replace(" until", " to go")}'
        s.append(new_elem('cd-two', 0, 0, W, H, row('main', name, 0, 16) + row('main', bot, 16, 16)))
        return
    if lay in ('datetime', 'dtico'):
        top = 'Now: ' + nowtxt
        bot = f'{name}: {_when(tdt, ev)}' + (f'  ({n} {unit}{"" if n == 1 else "s"})' if n > 0 else '')
        pre, post, x0, width = [], [], 0, W
        if lay == 'dtico':
            if cd.get('iconL', True):
                ic, iw = _icon(ev, 4, name=cd.get('iconLN'))
                if ic:
                    pre, x0, width = ic, iw + 10, width - iw - 10
            if cd.get('iconR', True):
                ic, iw = _icon(ev, 0, name=cd.get('iconRN'))
                if ic:
                    post, width = _icon(ev, W - 4 - iw, name=cd.get('iconRN'))[0], width - iw - 10
        s.append(new_elem('cd-dt', 0, 0, W, H, pre + post + row('main', top, 0, 16, x0, width) + row('main', bot, 16, 16, x0, width)))
        return
    # picture, a big number (or days / hours / minutes) and the name beside it; 'both' adds the two dates on the right
    gap = 12
    icmds, iw = _icon(ev, 0)
    numc, nw, _ = T.draw('num', big, 0, 0, 32)
    if sm:
        l1, w1, _ = T.draw('small', sm, 0, 0, 8)
        l2, w2, _ = T.draw('main', name, 0, 0, 16)
        tw = max(w1, w2)
    else:
        tw = T.draw('main', name, 0, 0, 16)[1]
    total = (iw + gap if iw else 0) + nw + gap + tw
    x = 8 if lay == 'both' else max(0, (W - total) // 2)
    cmds = []
    if icmds:
        cmds += _icon(ev, x)[0]
        x += iw + gap
    cmds += T.draw('num', big, x, 0, 32)[0]
    x += nw + gap
    if sm:
        cmds += T.draw('small', sm, x, 2, 8)[0] + T.draw('main', name, x, 12, 16)[0]
    else:
        cmds += T.draw('main', name, x, 8, 16)[0]
    if lay == 'both':
        r1, rw1, _ = T.draw('main', 'Now  ' + nowdt.strftime('%a %d %b %H:%M'), 0, 0, 16)
        tgt = 'Then ' + tdt.strftime('%a %d %b') + (' ' + tdt.strftime('%H:%M') if ev.get('time') else '')
        r2, rw2, _ = T.draw('main', tgt, 0, 16, 16)
        rx = W - 8 - max(rw1, rw2)
        if rx > x + 8:
            cmds += T.draw('main', 'Now  ' + nowdt.strftime('%a %d %b %H:%M'), rx, 0, 16)[0] + T.draw('main', tgt, rx, 16, 16)[0]
    s.append(new_elem('cd-icon', 0, 0, W, 32, cmds))


def _state(c):
    """(event, target moment, now, whole days to go) for the chosen countdown, or None when there is nothing to show."""
    ev = find(c)
    if not ev:
        return None
    nowdt = now().replace(second=0, microsecond=0)
    tdt = target_dt(ev, nowdt)
    if tdt is None:
        return None
    return ev, tdt, nowdt, (tdt.date() - nowdt.date()).days


def part_text(t, c=None, w=None):
    """The text of one Countdown part in a Custom screen (t is its type). A part with its own target date (w['cdate']) counts to that date instead of the chosen countdown."""
    c = c or S.cfg
    w = w or {}
    ev = find(c)
    if w.get('cdate'):
        ev = {'id': '', 'name': w.get('cname') or (ev or {}).get('name') or 'Countdown', 'date': w['cdate'], 'time': w.get('ctime') or '', 'yearly': False, 'rule': ''}
        nowdt = now().replace(second=0, microsecond=0)
        tdt = target_dt(ev, nowdt)
        st = None if tdt is None else (ev, tdt, nowdt, (tdt.date() - nowdt.date()).days)
    else:
        st = _state(c)
        if ev and w.get('cname'):
            ev = dict(ev, name=w['cname'])
        if st and w.get('cname'):
            st = (ev,) + st[1:]
    if st is None:
        return 'Set a date' if t == 'cd-togo' else (_clean(ev['name']) if ev and t == 'cd-name' else '')
    ev, tdt, nowdt, n = st
    unit = 'sleep' if c['countdown'].get('unit') == 'sleeps' else 'day'
    if w.get('fmt') in ('Days', 'Sleeps'):                       # a part can say days or sleeps whatever the Countdown page uses
        unit = 'sleep' if w['fmt'] == 'Sleeps' else 'day'
    if t == 'cd-days':
        return 'TODAY!' if n == 0 else str(abs(n))
    if t == 'cd-unit':
        return '' if n == 0 else unit + ('' if abs(n) == 1 else 's') + (' until' if n > 0 else ' since')
    if t == 'cd-name':
        return _clean(ev['name'])
    if t == 'cd-togo':
        return 'is TODAY!' if n == 0 else f'{abs(n)} {unit}{"" if abs(n) == 1 else "s"} ' + ('to go' if n > 0 else 'ago')
    if t == 'cd-dhm':
        secs = int((tdt - nowdt).total_seconds())
        return 'Done' if secs <= 0 else f'{secs // 86400}d {secs // 3600 % 24:02d}h {secs // 60 % 60:02d}m'
    if t == 'cd-target':
        return _when(tdt, ev, w.get('fmt'))
    if t == 'cd-now':
        return date_text(nowdt, w.get('fmt')) + nowdt.strftime('  %H:%M')
    return ''


def parts(m):
    """The chosen countdown screen as parts of a Custom screen (for 'copy to Custom')."""
    from config import new_widget
    cd = m['countdown']
    ev = find(m)
    if not ev:
        return None
    W, H = display.width(), display.height()
    T = _Type(cd)
    lay = cd.get('layout') or 'icon'
    if H < 32 and lay in ('icon', 'dhm', 'both', 'dtico'):
        lay = 'line'

    def mk(t, x, y, w, align='left', font=None, h=16):
        wd = new_widget(t, int(x), int(y), int(w), font or T.font, align=align, h=h)
        if T.face and font != 1 and t != 'cd-days':
            wd.update(face=T.face, px=T.px, bold=T.bold)
        elif font is None and t not in ('cd-days', 'cd-dhm', 'cd-unit'):
            wd['font'] = T.font if T.font in (1, 2, 11, 12, 14) else 2
        return wd
    if lay == 'line':
        return [mk('cd-togo', 0, (H - 16) // 2, W, 'center', 3 if H >= 32 else 2, H if H >= 32 else 16)]
    if lay == 'two':
        return [mk('cd-name', 0, 0, W, 'center'), mk('cd-togo', 0, 16, W, 'center')]
    if lay == 'datetime':
        return [mk('cd-now', 0, 0, W, 'center'), mk('cd-target', 0, 16, W, 'center')]
    if lay == 'dtico':
        imgs, x0, wd = [], 0, W
        for side, key in (('L', 'iconLN'), ('R', 'iconRN')):
            if not cd.get('icon' + side, True):
                continue
            nmx = cd.get(key) or ev.get('icon')
            ic, iw = _icon(ev, 0, name=nmx)
            if not ic:
                continue
            nm = img(nmx)
            imgs.append(new_widget('image', 4 if side == 'L' else W - 4 - iw, 0, iw, 2, text=nm, h=32))
            wd -= iw + 10
            if side == 'L':
                x0 = iw + 10
        return imgs + [mk('cd-now', x0, 0, wd, 'center'), mk('cd-target', x0, 16, wd, 'center')]
    ws = []
    big = part_text('cd-dhm' if lay == 'dhm' else 'cd-days', m)
    nw = max(T.draw('num', big, 0, 0, 32)[1], 3 * 14) + 4
    ic, iw = _icon(ev, 0)
    x = 8 if lay == 'both' else max(0, (W - ((iw + 12 if iw else 0) + nw + 12 + 190)) // 2)
    if ic:
        im = new_widget('image', x, 0, iw, 2, text=img(ev.get('icon')), h=32)
        ws.append(im)
        x += iw + 12
    ws.append(mk('cd-dhm' if lay == 'dhm' else 'cd-days', x, 0, nw, 'left', 3, 32))
    x += nw + 12
    ws += [mk('cd-name', x, 8, 190)] if lay == 'dhm' else [mk('cd-unit', x, 2, 100, 'left', 1, 8), mk('cd-name', x, 12, 190)]
    if lay == 'both':
        ws += [mk('cd-now', W - 8 - 200, 0, 200, 'right'), mk('cd-target', W - 8 - 200, 16, 200, 'right')]
    return ws
