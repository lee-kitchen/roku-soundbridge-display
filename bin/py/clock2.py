"""More clock templates: bigcentre, binary, dual, timewx, countdown, daybar, flip, dualdial, ticker.
Each draws into the scene list with new_elem() like the other templates; only the elements that change are redrawn."""
import math
import re
from datetime import date, datetime, timedelta, timezone

import display
import fonts
import weather
from cells import add_ampm, add_date_block, add_font_cells, cell_w, cells_width, dotnet_fmt
from clock import date_fmt, day_fmt, daydate_fmt, time_parts
from engine import adapt_widgets, invoke_custom_pass
from util import COLON_CELL, FONT_ADV, S, format_fit, format_text, new_elem, pint

NEW_TEMPLATES = ('bigcentre', 'binary', 'dual', 'timewx', 'countdown', 'daybar', 'flip', 'dualdial', 'ticker')


def core_of(dt, cl, secs):
    """The time string for a datetime (same rules as time_parts) and its am/pm text."""
    tf = str(cl['fmt']['time'])
    core = dotnet_fmt(dt, 'HH:mm' if cl['h24'] else 'hh:mm')
    if secs:
        core += dotnet_fmt(dt, ':ss')
    if core[0] == '0' and (not cl['h24'] or tf == 'nolead'):
        core = ' ' + core[1:]
    ap = '' if cl['h24'] else dotnet_fmt(dt, 'tt')
    return core, (ap.lower() if tf == 'lower' else ap.upper())


def zone_now(tz):
    """Current time in another zone: an IANA name (needs the tzdata package on Windows) or a fixed offset such as +5:30. None if unusable."""
    tz = str(tz).strip()
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo(tz)).replace(tzinfo=None)
    except Exception:
        pass
    m = re.match(r'^(?:UTC|GMT)?\s*([+-])\s*(\d{1,2})(?::?(\d{2}))?$', tz, re.I)
    if m:
        off = timedelta(hours=int(m.group(2)), minutes=int(m.group(3) or 0))
        if m.group(1) == '-':
            off = -off
        return datetime.now(timezone.utc).replace(tzinfo=None) + off
    return None


def t_bigcentre(s, cl, p):
    W, dt, digit = display.width(), p['now'], cl['digit']
    core, ap = core_of(dt, cl, False)
    dw, cw = cell_w(3, digit), COLON_CELL[3]
    x = pint((W - cells_width(core, dw, cw) - (30 if ap else 0)) / 2)
    end = add_font_cells(s, x, 0, 3, digit, core, 't', p['colonOn'], 32)
    add_ampm(s, end + 4, 0, ap)
    n = max(1, min(W, int(W * (dt.second + 1) / 60)))              # seconds progress bar along the bottom edge
    s.append(new_elem('bar', 0, 30, W, 2, [f'rect 0 30 {n} 2']))


def t_binary(s, cl, p):
    W, dt, digit = display.width(), p['now'], cl['digit']
    digits, bits = [dt.hour // 10, dt.hour % 10, dt.minute // 10, dt.minute % 10], [2, 4, 3, 4]
    if cl['seconds']:
        digits += [dt.second // 10, dt.second % 10]
        bits += [3, 4]
    x = 8
    for i, (d, nb) in enumerate(zip(digits, bits)):
        cmds = []
        for r in range(4):                                         # top row = 8, bottom row = 1
            bit = 3 - r
            if bit >= nb:
                continue
            cmds.append(f'rect {x} {r * 8 + 1} 7 6' if (d >> bit) & 1 else f'rect {x + 3} {r * 8 + 3} 2 2')
        s.append(new_elem(f'b{i}', x, 0, 8, 32, cmds))
        x += 12 + (6 if i % 2 else 0)
    core, ap = core_of(dt, cl, cl['seconds'])
    tx = x + 24
    end = add_font_cells(s, tx, 0, 3, digit, core, 't', p['colonOn'], 32)
    add_ampm(s, end + 4, 0, ap)
    if cl['date']:
        add_date_block(s, end + (36 if ap else 28), dt, 2, day_fmt(cl), date_fmt(cl))


def t_dual(s, cl, p):
    W, digit = display.width(), cl['digit']
    z2 = cl['zone2']
    d2 = zone_now(z2['tz'])
    for i, (label, dt) in enumerate(((str(cl['zone1']), p['now']), (str(z2['label']), d2))):
        label = format_text(label.upper())[:5]
        x = 14 + i * (W // 2)
        lw = len(label) * FONT_ADV[2]
        s.append(new_elem(f'l{i}', x, 8, lw + 2, 16, ['font 2', f'text {x} 8 "{label}"']))
        x += lw + 10
        if dt is None:
            s.append(new_elem(f'e{i}', x, 8, 150, 16, ['font 2', 'text %d 8 "Set time zone"' % x]))
            continue
        core, ap = core_of(dt, cl, False)
        end = add_font_cells(s, x, 0, 3, digit, core, f'c{i}', p['colonOn'], 32)
        add_ampm(s, end + 4, 0, ap)
    s.append(new_elem('sep', W // 2 - 6, 2, 1, 28, [f'rect {W // 2 - 6} 2 1 28']))


def t_timewx(s, cl, p):
    W, dt, digit = display.width(), p['now'], cl['digit']
    core, ap = core_of(dt, cl, False)
    end = add_font_cells(s, 8, 0, 3, digit, core, 't', p['colonOn'], 32)
    add_ampm(s, end + 4, 0, ap)
    x0 = end + (36 if ap else 20)
    s.append(new_elem('sep', x0 - 10, 3, 1, 26, [f'rect {x0 - 10} 3 1 26']))
    w = weather.WX
    d = w['data']
    if not (w['ok'] and d):
        msg = 'Weather unavailable' if w['error'] else 'Fetching weather...'
        s.append(new_elem('wmsg', x0, 8, W - x0, 16, ['font 2', f'text {x0} 8 "{msg}"']))
        return
    u = S.cfg['weather']['units']
    weather.add_wx_icon(s, 'icon', x0, weather.wx_kind(d['code']))
    tt = weather.wx_text(x0 + 40, 0, 3, f"{weather.fmt_temp(d['temp'], u)}{weather.DEG}{u}")
    s.append(new_elem('temp', x0 + 40, 0, tt['end'] - x0 - 36, 32, tt['cmds']))
    xd = tt['end'] + 18
    desc = weather.WX_DESC.get(int(d['code']), 'Unknown')
    s.append(new_elem('desc', xd, 0, W - xd, 16, ['font 2', f'text {xd} 0 "{format_text(format_fit(desc, max(8, (W - xd) // 8)))}"']))
    day = d['days'][0]
    hi = weather.wx_text(xd, 16, 2, f"H {weather.fmt_temp(day['max'], u)}{weather.DEG}")
    lo = weather.wx_text(hi['end'] + 12, 16, 2, f"L {weather.fmt_temp(day['min'], u)}{weather.DEG}")
    s.append(new_elem('hilo', xd, 16, W - xd, 16, hi['cmds'] + lo['cmds'] + ['font 2', f"text {lo['end'] + 12} 16 \"{day['pop']}% rain\""]))


def t_countdown(s, cl, p):
    W, dt, digit = display.width(), p['now'], cl['digit']
    cd = cl['countdown']
    try:
        days = (datetime.strptime(str(cd['date']), '%Y-%m-%d').date() - dt.date()).days
    except ValueError:
        days = None
    big = '--' if days is None else str(abs(days))
    end = add_font_cells(s, 8, 0, 3, digit, big, 'd', True, 32)
    if days is None:
        l1 = 'Set a date'
    elif days == 0:
        l1 = 'Today!'
    elif days < 0:
        l1 = 'day ago' if days == -1 else 'days ago'
    else:
        l1 = 'day to go' if days == 1 else 'days to go'
    x = end + 12
    s.append(new_elem('l1', x, 0, 140, 16, ['font 2', f'text {x} 0 "{l1}"']))
    s.append(new_elem('l2', x, 16, 190, 16, ['font 2', f'text {x} 16 "{format_text(format_fit(str(cd["label"]), 23))}"']))
    core, ap = core_of(dt, cl, False)
    tw = cells_width(core, cell_w(3, digit), COLON_CELL[3])
    add_ap = 30 if ap else 0
    tx = W - 8 - tw - add_ap
    end = add_font_cells(s, tx, 0, 3, digit, core, 't', p['colonOn'], 32)
    add_ampm(s, end + 4, 0, ap)


def t_daybar(s, cl, p):
    W, dt, digit = display.width(), p['now'], cl['digit']
    core, ap = core_of(dt, cl, False)
    end = add_font_cells(s, 8, 0, 3, digit, core, 't', p['colonOn'], 32)
    add_ampm(s, end + 4, 0, ap)
    x0 = end + (46 if ap else 30)
    for i, ch in enumerate('MTWTFSS'):
        x = x0 + i * 34
        if i == dt.weekday():
            cmds = [f'rect {x} 0 30 16', 'color 0'] + (fonts.glyph_rects(2, ch, x + 11, 0) or ['font 2', f'text {x + 11} 0 "{ch}"']) + ['color 1']
        else:
            cmds = ['font 2', f'text {x + 11} 0 "{ch}"']
        s.append(new_elem(f'w{i}', x, 0, 30, 16, cmds))
    frac = (dt.hour * 60 + dt.minute) / 1440.0
    bw = 7 * 34 - 4
    n = int((bw - 2) * frac)
    s.append(new_elem('bar', x0, 20, bw, 12, [f'framerect {x0} 21 {bw} 10'] + ([f'rect {x0 + 1} 22 {n} 8'] if n else [])))
    px = x0 + 7 * 34 + 4
    s.append(new_elem('pct', px, 16, W - px, 16, ['font 2', f'text {px} 16 "{int(frac * 100)}%"']))


def t_flip(s, cl, p):
    W, dt = display.width(), p['now']
    core, ap = core_of(dt, cl, cl['seconds'])
    widths = [10 if ch == ':' else 24 for ch in core]
    total = sum(widths) + 4 * (len(core) - 1)
    x = 20 if cl['date'] else pint((W - total) / 2)
    for i, ch in enumerate(core):
        if ch == ':':
            if p['colonOn']:
                s.append(new_elem(f'c{i}', x, 0, 10, 32, [f'rect {x + 3} 8 4 4', f'rect {x + 3} 20 4 4']))
        else:
            s.append(new_elem(f'fr{i}', x, 0, 24, 32, [f'framerect {x} 0 24 32']))     # the frame is drawn once and never again
            cmds = []
            if ch != ' ':                                                      # only the inside of the flap is replaced when a digit changes; the digit is drawn from its pixels,
                cmds += fonts.glyph_rects(3, ch, x + 5, 0) or ['font 3', f'text {x + 5} 0 "{ch}"', f'rect {x + 5} 0 14 1', f'rect {x + 5} 31 14 1']      # so the Roku's text box never wipes the frame's top and bottom
            cmds += ['color 0', f'rect {x + 1} 15 22 2', 'color 1']            # the split across the middle of a flap
            s.append(new_elem(f'f{i}', x + 1, 1, 22, 30, cmds))
        x += widths[i] + 4
    add_ampm(s, x, 0, ap)
    if cl['date']:
        add_date_block(s, x + (34 if ap else 24), dt, 2, day_fmt(cl), date_fmt(cl))


def _dial(cx, cy, r, ticks=True):
    pts = [(int(round(cx + r * math.sin(i * math.pi / 8))), int(round(cy - r * math.cos(i * math.pi / 8)))) for i in range(17)]
    cmds = [f'line {pts[i][0]} {pts[i][1]} {pts[i + 1][0]} {pts[i + 1][1]}' for i in range(16)]
    if ticks:
        cmds += [f'rect {cx - 1} {cy - r + 1} 2 2', f'rect {cx + r - 3} {cy - 1} 2 2', f'rect {cx - 1} {cy + r - 3} 2 2', f'rect {cx - r + 1} {cy - 1} 2 2']
    return cmds


def _ticks(cx, cy, r, w, ln):
    """Marks at 12, 3, 6 and 9 o'clock instead of a circle: w thick, ln long, the outer end r from the centre."""
    a = w // 2
    return [f'rect {cx - a} {cy - r} {w} {ln}', f'rect {cx + r - ln + 1} {cy - a} {ln} {w}', f'rect {cx - a} {cy + r - ln + 1} {w} {ln}', f'rect {cx - r} {cy - a} {ln} {w}']


def _hand(cx, cy, deg, ln):
    a = deg * math.pi / 180
    return f'line {cx} {cy} {int(round(cx + ln * math.sin(a)))} {int(round(cy - ln * math.cos(a)))}'


def t_dualdial(s, cl, p):
    W, dt, digit = display.width(), p['now'], cl['digit']
    s.append(new_elem('face', 8, 0, 32, 32, _ticks(24, 16, 15, 2, 3)))
    h = ((dt.hour % 12) + dt.minute / 60.0) * 30
    m = (dt.minute + dt.second / 60.0) * 6
    s.append(new_elem('hands', 12, 4, 24, 24, [_hand(24, 16, h, 6), _hand(24, 16, m, 9)]))
    s.append(new_elem('sface', 48, 6, 22, 20, _ticks(58, 16, 10, 2, 2)))
    s.append(new_elem('shand', 50, 8, 16, 16, [_hand(58, 16, dt.second * 6, 7)]))
    core, ap = core_of(dt, cl, False)
    end = add_font_cells(s, 82, 0, 3, digit, core, 't', p['colonOn'], 32)
    add_ampm(s, end + 4, 0, ap)
    wx = end + (44 if ap else 26)
    ww = W - wx - 8
    s.append(new_elem('win', wx, 3, ww, 26, [f'framerect {wx} 3 {ww} 26']))
    txt = format_text(format_fit(dotnet_fmt(dt, daydate_fmt(cl)), max(6, ww // FONT_ADV[2] - 1)))
    tx = wx + max(4, (ww - len(txt) * FONT_ADV[2]) // 2)
    s.append(new_elem('wtxt', wx + 2, 8, ww - 4, 16, ['font 2', f'text {tx} 8 "{txt}"']))


def t_ticker(s, cl, p):
    from screens import HL
    W, dt, digit = display.width(), p['now'], cl['digit']
    core, ap = core_of(dt, cl, False)
    end = add_font_cells(s, 8, 0, 3, digit, core, 't', p['colonOn'], 32)
    add_ampm(s, end + 4, 0, ap)
    x0 = end + (40 if ap else 22)
    s.append(new_elem('sep', x0 - 10, 3, 1, 26, [f'rect {x0 - 10} 3 1 26']))
    parts = [dotnet_fmt(dt, daydate_fmt(cl))]
    w = weather.WX
    if w['ok'] and w['data']:
        d = w['data']
        u = S.cfg['weather']['units']
        parts.append(f"{weather.fmt_temp(d['temp'], u)}{u} {weather.WX_DESC.get(int(d['code']), '')}".strip())
    if HL['ok'] and HL['items']:
        parts += [str(t) for t in HL['items'][:3]]
    text = format_text('   |   '.join(parts))
    sty = {'font': 2, 'face': '', 'px': 14, 'bold': False}
    from clock import clock_widget
    wd = clock_widget('clk-tick', 'text', x0, 8, W - x0 - 4, '', sty)
    wd.update(text=text, scroll=True, speed=45, dir='left')
    S.group = f"clock:ticker:{cl['h24']}:{cl['digit']}"
    invoke_custom_pass(adapt_widgets([wd]), None, s, False)


TEMPLATES = {'bigcentre': t_bigcentre, 'binary': t_binary, 'dual': t_dual, 'timewx': t_timewx, 'countdown': t_countdown,
             'daybar': t_daybar, 'flip': t_flip, 'dualdial': t_dualdial, 'ticker': t_ticker}


# ---- 16 px high displays (M1000, M1001): each template redrawn in one row of the 16 px font (digits in font 2)
def _ctime(s, x, cl, p, dt, prefix='t', secs=False):
    core, ap = core_of(dt, cl, secs)
    end = add_font_cells(s, x, 0, 2, cl['digit'], core, prefix, p['colonOn'], 16)
    if ap:
        s.append(new_elem(prefix + 'ap', end + 2, 0, 20, 16, ['font 2', f'text {end + 2} 0 "{ap}"']))
        end += 22
    return end


def _ctext(s, eid, x, text, w=None):
    w = w or max(8, display.width() - x)
    s.append(new_elem(eid, x, 0, w, 16, ['font 2', f'text {x} 0 "{format_text(format_fit(text, max(1, w // 8)))}"']))


def c_bigcentre(s, cl, p):
    W, dt = display.width(), p['now']
    core, ap = core_of(dt, cl, False)
    tw = cells_width(core, cell_w(2, cl['digit']), COLON_CELL[2]) + (22 if ap else 0)
    _ctime(s, pint((W - tw) / 2), cl, p, dt)
    n = max(1, min(W, int(W * (dt.second + 1) / 60)))
    s.append(new_elem('bar', 0, 15, W, 1, [f'rect 0 15 {n} 1']))


def c_binary(s, cl, p):
    dt = p['now']
    digits, bits = [dt.hour // 10, dt.hour % 10, dt.minute // 10, dt.minute % 10], [2, 4, 3, 4]
    if cl['seconds']:
        digits += [dt.second // 10, dt.second % 10]
        bits += [3, 4]
    x = 8
    for i, (d, nb) in enumerate(zip(digits, bits)):
        cmds = []
        for r in range(4):                                         # top row = 8, bottom row = 1; 4 px rows
            bit = 3 - r
            if bit < nb:
                cmds.append(f'rect {x} {r * 4} 6 3' if (d >> bit) & 1 else f'rect {x + 2} {r * 4 + 1} 2 1')
        s.append(new_elem(f'b{i}', x, 0, 7, 16, cmds))
        x += 9 + (5 if i % 2 else 0)
    end = _ctime(s, x + 20, cl, p, dt, 't', cl['seconds'])
    if cl['date']:
        _ctext(s, 'date', end + 16, dotnet_fmt(dt, daydate_fmt(cl)))


def c_dual(s, cl, p):
    W = display.width()
    z2 = cl['zone2']
    for i, (label, dt) in enumerate(((str(cl['zone1']), p['now']), (str(z2['label']), zone_now(z2['tz'])))):
        x = 4 + i * (W // 2)
        label = format_text(label.upper())[:4]
        s.append(new_elem(f'l{i}', x, 0, len(label) * 8 + 2, 16, ['font 2', f'text {x} 0 "{label}"']))
        x += len(label) * 8 + 8
        if dt is None:
            _ctext(s, f'e{i}', x, 'Set zone', W // 2 - 4 - (x - i * (W // 2)))
            continue
        _ctime(s, x, cl, p, dt, f'c{i}')
    s.append(new_elem('sep', W // 2 - 4, 1, 1, 14, [f'rect {W // 2 - 4} 1 1 14']))


def c_timewx(s, cl, p):
    W, dt = display.width(), p['now']
    end = _ctime(s, 4, cl, p, dt)
    x0 = end + 10
    s.append(new_elem('sep', x0 - 6, 1, 1, 14, [f'rect {x0 - 6} 1 1 14']))
    w = weather.WX
    d = w['data']
    if not (w['ok'] and d):
        _ctext(s, 'wmsg', x0, 'Weather unavailable' if w['error'] else 'Fetching weather...')
        return
    u = S.cfg['weather']['units']
    weather._icon16(s, 'icon', x0, weather.wx_kind(d['code']))
    tt = weather.wx_text(x0 + 20, 0, 2, f"{weather.fmt_temp(d['temp'], u)}{weather.DEG}{u}")
    s.append(new_elem('temp', x0 + 20, 0, tt['end'] - x0 - 18, 16, tt['cmds']))
    day = d['days'][0]
    _ctext(s, 'desc', tt['end'] + 8, f"{weather.WX_DESC.get(int(d['code']), '')} {weather.fmt_temp(day['max'], u)}/{weather.fmt_temp(day['min'], u)}")


def c_countdown(s, cl, p):
    W, dt = display.width(), p['now']
    cd = cl['countdown']
    try:
        days = (datetime.strptime(str(cd['date']), '%Y-%m-%d').date() - dt.date()).days
    except ValueError:
        days = None
    if days is None:
        l1 = 'Set a date'
    elif days == 0:
        l1 = 'Today!'
    elif days < 0:
        l1 = f'{-days} day ago' if days == -1 else f'{-days} days ago'
    else:
        l1 = f'{days} day to go' if days == 1 else f'{days} days to go'
    core, ap = core_of(dt, cl, False)
    tw = cells_width(core, cell_w(2, cl['digit']), COLON_CELL[2]) + (22 if ap else 0)
    tx = W - 4 - tw
    _ctime(s, tx, cl, p, dt)
    _ctext(s, 'l1', 4, f"{l1}  {cd['label']}", tx - 12)


def c_daybar(s, cl, p):
    dt = p['now']
    end = _ctime(s, 4, cl, p, dt)
    x0 = end + 10
    for i, ch in enumerate('MTWTFSS'):
        x = x0 + i * 13
        if i == dt.weekday():
            cmds = [f'rect {x} 0 12 16', 'color 0'] + (fonts.glyph_rects(2, ch, x + 2, 0) or ['font 2', f'text {x + 2} 0 "{ch}"']) + ['color 1']
        else:
            cmds = ['font 2', f'text {x + 2} 0 "{ch}"']
        s.append(new_elem(f'w{i}', x, 0, 12, 16, cmds))
    frac = (dt.hour * 60 + dt.minute) / 1440.0
    bx = x0 + 7 * 13 + 8
    bw = max(20, display.width() - bx - 40)
    n = int((bw - 2) * frac)
    s.append(new_elem('bar', bx, 4, bw, 8, [f'framerect {bx} 4 {bw} 8'] + ([f'rect {bx + 1} 5 {n} 6'] if n else [])))
    px = bx + bw + 4
    _ctext(s, 'pct', px, f'{int(frac * 100)}%')


def c_flip(s, cl, p):
    W, dt = display.width(), p['now']
    core, ap = core_of(dt, cl, cl['seconds'])
    widths = [6 if ch == ':' else 11 for ch in core]
    total = sum(widths) + 2 * (len(core) - 1)
    x = 8 if cl['date'] else pint((W - total) / 2)
    for i, ch in enumerate(core):
        if ch == ':':
            if p['colonOn']:
                s.append(new_elem(f'c{i}', x, 0, 6, 16, [f'rect {x + 2} 4 2 2', f'rect {x + 2} 10 2 2']))
        else:
            s.append(new_elem(f'fr{i}', x, 0, 11, 16, [f'framerect {x} 0 11 16']))
            cmds = []
            if ch != ' ':
                cmds += ['font 1', f'text {x + 3} 4 "{ch}"']
            cmds += ['color 0', f'rect {x + 1} 7 9 1', 'color 1']
            s.append(new_elem(f'f{i}', x + 1, 1, 9, 14, cmds))
        x += widths[i] + 2
    if ap:
        s.append(new_elem('ampm', x, 0, 20, 16, ['font 2', f'text {x} 0 "{ap}"']))
        x += 22
    if cl['date']:
        _ctext(s, 'date', x + 10, dotnet_fmt(dt, daydate_fmt(cl)))


def c_dualdial(s, cl, p):
    W, dt = display.width(), p['now']
    s.append(new_elem('face', 2, 0, 17, 16, _ticks(10, 8, 7, 2, 1)))
    h = ((dt.hour % 12) + dt.minute / 60.0) * 30
    m = (dt.minute + dt.second / 60.0) * 6
    s.append(new_elem('hands', 4, 2, 12, 12, [_hand(10, 8, h, 3), _hand(10, 8, m, 5)]))
    s.append(new_elem('sface', 22, 3, 11, 11, ['rect 27 3 1 1', 'rect 27 13 1 1', 'rect 22 8 1 1', 'rect 32 8 1 1']))
    s.append(new_elem('shand', 23, 4, 8, 8, [_hand(27, 8, dt.second * 6, 3)]))
    end = _ctime(s, 40, cl, p, dt)
    wx = end + 10
    ww = W - wx - 4
    s.append(new_elem('win', wx, 0, ww, 16, [f'framerect {wx} 0 {ww} 16']))
    txt = format_text(format_fit(dotnet_fmt(dt, daydate_fmt(cl)), max(4, ww // 8 - 1)))
    s.append(new_elem('wtxt', wx + 2, 0, ww - 4, 16, ['font 2', f'text {wx + max(4, (ww - len(txt) * 8) // 2)} 0 "{txt}"']))


def c_ticker(s, cl, p):
    from screens import HL
    W, dt = display.width(), p['now']
    end = _ctime(s, 4, cl, p, dt)
    x0 = end + 10
    s.append(new_elem('sep', x0 - 6, 1, 1, 14, [f'rect {x0 - 6} 1 1 14']))
    parts = [dotnet_fmt(dt, daydate_fmt(cl))]
    w = weather.WX
    if w['ok'] and w['data']:
        d = w['data']
        u = S.cfg['weather']['units']
        parts.append(f"{weather.fmt_temp(d['temp'], u)}{u} {weather.WX_DESC.get(int(d['code']), '')}".strip())
    if HL['ok'] and HL['items']:
        parts += [str(t) for t in HL['items'][:3]]
    text = format_text('   |   '.join(parts))
    sty = {'font': 2, 'face': '', 'px': 14, 'bold': False}
    from clock import clock_widget
    wd = clock_widget('clk-tick', 'text', x0, 0, W - x0 - 2, '', sty)
    wd.update(text=text, scroll=True, speed=45, dir='left')
    S.group = f"clock:ticker:{cl['h24']}:{cl['digit']}"
    invoke_custom_pass(adapt_widgets([wd]), None, s, False)


COMPACT = {'bigcentre': c_bigcentre, 'binary': c_binary, 'dual': c_dual, 'timewx': c_timewx, 'countdown': c_countdown,
           'daybar': c_daybar, 'flip': c_flip, 'dualdial': c_dualdial, 'ticker': c_ticker}


def add_new_clock(s, c):
    cl = c['clock']
    tpl = str(cl['template'])
    p = time_parts(cl)
    if tpl != 'ticker':
        S.group = (f"clock:{tpl}:{cl['date']}:{cl['h24']}:{cl['seconds']}:{cl['digit']}:{'|'.join(cl['fmt'].values())}:"
                   f"{cl['zone1']}:{cl['zone2']['label']}:{cl['zone2']['tz']}:{cl['countdown']['label']}:{cl['countdown']['date']}")
    (COMPACT if display.height() < 32 else TEMPLATES)[tpl](s, cl, p)
