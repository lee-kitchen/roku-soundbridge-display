"""Clock screen: classic, segments, dashboard, stacked, oneline, analogue; plus the typeface (custom font) rebuild."""
import display
import math

import fonts
from cells import (add_ampm, add_date_block, add_font_cells, add_seg_cells, cell_w, cells_width, dotnet_fmt, seg_width)
from engine import adapt_widgets, invoke_custom_pass
from util import COLON_CELL, FONT_ADV, FONT_H, S, new_elem, now, pint


def day_fmt(cl):
    return str(cl['fmt']['day'])


def date_fmt(cl):
    return str(cl['fmt']['date'])


def daydate_fmt(cl):
    return day_fmt(cl) + ' ' + date_fmt(cl)


def time_parts(cl):
    nw = now()
    tf = str(cl['fmt']['time'])
    core = dotnet_fmt(nw, 'HH:mm' if cl['h24'] else 'hh:mm')
    if cl['seconds']:
        core += dotnet_fmt(nw, ':ss')
    if core[0] == '0' and (not cl['h24'] or tf == 'nolead'):
        core = ' ' + core[1:]                                   # 9:05 not 09:05
    ap = '' if cl['h24'] else dotnet_fmt(nw, 'tt')
    return {'now': nw, 'core': core, 'ampm': ap.lower() if tf == 'lower' else ap.upper(),
            'colonOn': (not cl['blink']) or (nw.second % 2 == 0)}


# ---- clock with typefaces: the template is rebuilt from custom-layout widgets
def field_style(field):
    cl = S.cfg['clock']
    o = cl['ovr'].get(field)
    px = int(cl['px'])
    if field != 'time':
        px = max(8, min(16, int(round(px * 0.5))))
    face = str(cl['face'])
    bold = bool(cl['bold'])
    if o and str(o['face']):
        if str(o['face']) == '@builtin':
            face = ''
        else:
            face = str(o['face'])
            if int(o['px']) >= 8:
                px = int(o['px'])
            bold = bool(o['bold'])
    elif o and int(o['px']) >= 8 and face:
        px = int(o['px'])
    of = int((o or {}).get('font') or 0)                       # a Roku font chosen for this field, else the clock's own (the time's is Big 32 unless set)
    font = of or (int(cl.get('timeFont') or 0) or 3 if field == 'time' else int(cl['font']))
    return {'face': face, 'px': max(8, min(30, px)), 'bold': bold, 'font': font}


def test_clock_custom(cl):
    if str(cl['face']):
        return True
    if display.height() < 32 and str(cl['template']) not in ('analogue', 'segments', 'dashboard'):
        return True                                             # a 16 px display: the clock is built from parts that shrink to fit (the analogue has its own small face)
    if any(str(cl['ovr'][k]['face']) and str(cl['ovr'][k]['face']) != '@builtin' for k in ('time', 'day', 'date')):
        return True
    return int(cl.get('timeFont') or 0) not in (0, 3) or any(int(cl['ovr'][k].get('font') or 0) for k in ('time', 'day', 'date'))     # a Roku font chosen for the time or a field


def clock_widget(wid, typ, x, y, w, fmt, sty, align='left'):
    return {'id': wid, 'type': typ, 'x': x, 'y': y, 'w': w, 'h': 16, 'font': int(sty['font']), 'align': align, 'text': '', 'fmt': fmt, 'entity': '', 'icon': '',
            'size': 16, 'attach': True, 'face': str(sty['face']), 'px': int(sty['px']), 'bold': bool(sty['bold']), 'scroll': False, 'speed': 30, 'dir': 'left', 'enabled': True}


def clock_time_width(face, px, bold, text):
    """Width of a digit string drawn per cell in the custom font (digits share the widest digit's cell)."""
    dw = 0
    for d in '0123456789':
        r = fonts.font_text(face, px, bold, d, 32)
        if r:
            dw = max(dw, r['w'])
    rc = fonts.font_text(face, px, bold, ':', 32)
    cw = rc['w'] + 2 if rc else 6
    return sum(cw if ch == ':' else dw for ch in text)


def sty_w(sty, text):
    if sty['face']:
        return clock_time_width(sty['face'], sty['px'], sty['bold'], text)
    return cells_width(text, FONT_ADV[int(sty['font'])], COLON_CELL[int(sty['font'])])


def sty_h(sty):
    if sty['face']:
        r = fonts.font_text(sty['face'], sty['px'], sty['bold'], '0', 32)
        if r:
            return r['h']
    return FONT_H[int(sty['font'])]


def clock_custom_widgets(c):
    """The clock as parts, in the typeface chosen for it, and the key that tells the display when they changed. Only the classic, stacked, oneline and
    analogue templates are built from parts; others return None."""
    cl = c['clock']
    tpl = str(cl['template'])
    T, D, Dt = field_style('time'), field_style('day'), field_style('date')
    for sty in (T, D, Dt):
        if sty['face'] and not fonts.font_text(sty['face'], sty['px'], sty['bold'], '0', 32):
            sty['face'] = ''
    H = display.height()
    native = H < 32 and tpl in ('classic', 'segments', 'dashboard', 'oneline')      # a 16 px display: laid out for its own height, not scaled down from 32
    if native:
        for sty in (T, D, Dt):
            if not sty['face'] and FONT_H[int(sty['font'])] > H:
                sty['font'] = 2
            if sty['face']:
                sty['px'] = min(sty['px'], H)
    if tpl == 'stacked' and cl['date']:                         # two rows of 16 px
        if T['face']:
            T['px'] = min(T['px'], 14)
        else:
            T['font'] = Dt['font']
        if Dt['face']:
            Dt['px'] = 13
    hb, hD, hDt = sty_h(T), sty_h(D), sty_h(Dt)
    if cl['h24']:
        fmt = 'HH:mm:ss' if cl['seconds'] else 'HH:mm'
    else:
        fmt = 'hh:mm:ss' if cl['seconds'] else 'hh:mm'
    nolead = str(cl['fmt']['time']) == 'nolead'
    if nolead:
        fmt = fmt.replace('HH', 'H').replace('hh', 'h')
    tstr = '00:00:00' if cl['seconds'] else '00:00'
    tw = sty_w(T, tstr)
    aw = 0
    if not cl['h24']:
        low = str(cl['fmt']['time']) == 'lower'
        if Dt['face']:
            q = fonts.font_text(Dt['face'], Dt['px'], Dt['bold'], 'pm' if low else 'PM', 32)
            pw = q['w'] if q else 16
        else:
            pw = (3 if low else 2) * FONT_ADV[int(Dt['font'])]          # lower-case m is wider than the fixed advance
        aw = pw + 4
    ws = []

    def add_time(region_x, region_w, y):
        total = tw + aw
        x0 = region_x + max(0, pint((region_w - total) / 2))
        ws.append(clock_widget('clk-time', 'time', x0, y, tw, fmt, T))
        if aw:
            ws.append(clock_widget('clk-ampm', 'ampm', x0 + tw + 4, max(0, y + hb - hDt - 5), aw - 4, 'lower' if str(cl['fmt']['time']) == 'lower' else '', Dt))

    yb = max(0, int(math.floor((32 - hb) / 2)))
    y1 = max(0, int(math.floor((32 - (hD + hDt)) / 2)))
    y2 = y1 + hD
    y_dt = max(0, int(math.floor((32 - hDt) / 2)))
    if tpl == 'stacked':
        if cl['date']:
            add_time(0, display.width(), 0)
            ws.append(clock_widget('clk-date', 'date', 0, min(32 - hDt, 16), display.width(), daydate_fmt(cl), Dt, 'center'))
        else:
            add_time(0, display.width(), yb)
    elif tpl == 'oneline' and not native:
        add_time(8, min(display.width(), tw + aw + 8), yb)
        if cl['date']:
            ws.append(clock_widget('clk-date', 'date', 0, y_dt, 504, daydate_fmt(cl), Dt, 'right'))
    elif tpl == 'analogue':
        ws.append(clock_widget('clk-face', 'analogue', 8, 0, 32, '', Dt))
        if cl['date']:
            add_time(48, 262, yb)
            ws.append(clock_widget('clk-day', 'date', 322, y1, 188, day_fmt(cl), D))
            ws.append(clock_widget('clk-date', 'date', 322, y2, 188, date_fmt(cl), Dt))
        else:
            add_time(48, 464, yb)
    elif native:                                                # 16 px display: the time at the left, the day and date beside it (one line if both will not fit)
        yb = max(0, (H - hb) // 2)
        if tpl == 'oneline':                                    # the time at the left, the day and date at the right on the same line (the day is dropped if they would touch)
            add_time(4, tw + aw, yb)
            if cl['date']:
                nw0 = time_parts(cl)['now']
                xr = 4 + tw + aw + 10
                wr = max(8, display.width() - xr - 4)

                def mw(fmt):
                    t = dotnet_fmt(nw0, fmt)
                    if Dt['face']:
                        r = fonts.font_text(Dt['face'], Dt['px'], Dt['bold'], t, 32)
                        return int(r['w']) if r else 0
                    return fonts.text_w(t, int(Dt['font']))
                fmt2 = daydate_fmt(cl)
                if mw(fmt2) > wr:
                    fmt2 = date_fmt(cl)
                ws.append(clock_widget('clk-date', 'date', xr, max(0, (H - hDt) // 2), wr, fmt2, Dt, 'right'))
        elif cl['date']:
            add_time(4, tw + aw, yb)
            xr = 4 + tw + aw + 14
            wr = max(8, display.width() - xr - 4)
            if hD + hDt <= H:
                y1n = max(0, (H - (hD + hDt)) // 2)
                ws.append(clock_widget('clk-day', 'date', xr, y1n, wr, day_fmt(cl), D))
                ws.append(clock_widget('clk-date', 'date', xr, y1n + hD, wr, date_fmt(cl), Dt))
            else:
                ws.append(clock_widget('clk-date', 'date', xr, max(0, (H - hDt) // 2), wr, daydate_fmt(cl), Dt))
        else:
            add_time(0, display.width(), yb)
        for w in ws:
            w['noadapt'] = True
            w['h'] = min(H - w['y'], hb if w['id'] == 'clk-time' else hD if w['id'] == 'clk-day' else hDt)
    else:                                                       # classic, segments, dashboard
        if cl['date']:
            add_time(0, 300, yb)
            ws.append(clock_widget('clk-day', 'date', 316, y1, 194, day_fmt(cl), D))
            ws.append(clock_widget('clk-date', 'date', 316, y2, 194, date_fmt(cl), Dt))
        else:
            add_time(0, display.width(), yb)
    return ws, (f"clock:face:{tpl}:{T['face']}:{T['px']}:{T['font']}:{D['face']}:{D['px']}:{D['font']}:{Dt['face']}:{Dt['px']}:{Dt['font']}:{T['bold']}{D['bold']}{Dt['bold']}:"
                f"{cl['date']}:{cl['h24']}:{cl['seconds']}:{'|'.join(cl['fmt'].values())}")


def add_clock_custom(s, c):
    """Returns False if the fonts can't be used (the caller then draws the normal template)."""
    ws, key = clock_custom_widgets(c)
    S.group = key
    invoke_custom_pass(ws if any(w.get('noadapt') for w in ws) else adapt_widgets(ws), None, s, False)
    return True


def _hand(deg, ln, ox=16, oy=16):
    a = deg * math.pi / 180
    return f'line 16 16 {int(round(16 + ln * math.sin(a)))} {int(round(16 - ln * math.cos(a)))}'


_SEG16 = {'a': (1, 0, 9, 2), 'g': (1, 7, 9, 2), 'd': (1, 14, 9, 2), 'f': (0, 1, 2, 7), 'b': (9, 1, 2, 7), 'e': (0, 8, 2, 7), 'c': (9, 8, 2, 7)}


def add_seg16(s, x, text, prefix, colon_on):
    """7-segment digits 11 wide and 16 high, for a 16 px display. Returns the x after the last one."""
    from cells import SEG_MAP
    for i, ch in enumerate(text):
        if ch == ':':
            if colon_on:
                s.append(new_elem(f'{prefix}{i}', x, 0, 5, 16, [f'rect {x + 1} 4 2 2', f'rect {x + 1} 10 2 2']))
            x += 5
        else:
            if ch in SEG_MAP:
                s.append(new_elem(f'{prefix}{i}', x, 0, 11, 16, [f'rect {x + sx} {sy} {sw} {sh}' for sx, sy, sw, sh in (_SEG16[k] for k in SEG_MAP[ch])]))
            x += 13
    return x - 2


def add_clock_compact_seg(s, cl, p, tpl):
    """Segments and Dashboard on a 16 px display."""
    nw = p['now']
    if tpl == 'segments':                                       # the time alone, centred
        w = sum(5 if ch == ':' else 13 for ch in p['core']) - 2 + (18 if p['ampm'] else 0)
        end = add_seg16(s, pint((display.width() - w) / 2), p['core'][:8], 't', p['colonOn'])
        if p['ampm']:
            s.append(new_elem('ampm', end + 4, 8, 14, 8, ['font 1', f'text {end + 4} 8 "{p["ampm"]}"']))
        return
    hm = p['core'][:5]                                          # dashboard: HH:MM in segments, the seconds small beside it, the day and date at the right
    end = add_seg16(s, 4, hm, 't', p['colonOn'])
    if cl['seconds'] or p['ampm']:                              # a small column beside the time: am/pm above, the seconds below
        xs = end + 4
        if p['ampm']:
            s.append(new_elem('ampm', xs, 0, 14, 8, ['font 1', f'text {xs} 0 "{p["ampm"]}"']))
        if cl['seconds']:
            s.append(new_elem('sec', xs, 8, 14, 8, ['font 1', f'text {xs} 8 "{p["core"][6:8]}"']))
        end += 18
    if cl['date']:
        x = end + 12
        s.append(new_elem('day', x, 0, display.width() - x, 8, ['font 1', f'text {x} 0 "{dotnet_fmt(nw, day_fmt(cl))}"']))
        s.append(new_elem('date', x, 8, display.width() - x, 8, ['font 1', f'text {x} 8 "{dotnet_fmt(nw, date_fmt(cl))}"']))


def add_clock_scene(s, c):
    cl = c['clock']
    import clock2
    if str(cl['template']) in clock2.NEW_TEMPLATES:
        clock2.add_new_clock(s, c)
        return
    if test_clock_custom(cl) and add_clock_custom(s, c):
        return
    p = time_parts(cl)
    nw = p['now']
    f = int(cl['font'])
    digit = cl['digit']
    S.group = f"clock:{cl['template']}:{cl['date']}:{cl['h24']}:{cl['seconds']}:{cl['digit']}:{cl['font']}:{'|'.join(cl['fmt'].values())}"
    tpl = cl['template']
    if display.height() < 32 and tpl in ('segments', 'dashboard'):
        add_clock_compact_seg(s, cl, p, tpl)
        return
    if tpl == 'segments':                                       # big 7-segment time, centred
        x = pint((display.width() - seg_width(p['core'], digit) - (32 if p['ampm'] else 0)) / 2)
        end = add_seg_cells(s, x, p['core'], 't', digit, p['colonOn'])
        add_ampm(s, end - 2, 16, p['ampm'])
    elif tpl == 'dashboard':                                    # big HH:MM segments + seconds in font 3 + date block
        hm = p['core'][:5]
        sec = p['core'][6:8] if cl['seconds'] else ''
        dw3 = cell_w(3, digit)
        w = seg_width(hm, digit)
        if sec:
            w += 10 + 2 * dw3
        if p['ampm']:
            w += 32
        if cl['date']:
            w += 30 + 130
        x = 12 if cl['date'] else pint((display.width() - w) / 2)
        end = add_seg_cells(s, x, hm, 'h', digit, p['colonOn']) - 4
        if sec:
            end = add_font_cells(s, end + 10, 6, 3, digit, sec, 's', True, 26)
        if p['ampm']:
            add_ampm(s, end + 6, 16, p['ampm'])
            end += 34
        if cl['date']:
            add_date_block(s, end + 30, nw, 2, day_fmt(cl), date_fmt(cl))
    elif tpl == 'stacked':                                      # time centred on line 1, date centred on line 2
        dw, cw = cell_w(f, digit), COLON_CELL[f]
        w = cells_width(p['core'], dw, cw) + (28 if p['ampm'] else 0)
        y = 0 if cl['date'] else 8
        end = add_font_cells(s, pint((display.width() - w) / 2), y, f, digit, p['core'], 't', p['colonOn'])
        add_ampm(s, end + 4, y, p['ampm'])
        if cl['date']:
            s.append(new_elem('date', 0, 16, display.width(), 16, [f'font {f}', f'text c 16 "{dotnet_fmt(nw, daydate_fmt(cl))}"']))
    elif tpl == 'oneline':                                      # everything on one line
        end = add_font_cells(s, 16, 8, f, digit, p['core'], 't', p['colonOn'])
        add_ampm(s, end + 4, 8, p['ampm'])
        if p['ampm']:
            end += 32
        if cl['date']:
            s.append(new_elem('date', end + 24, 8, display.width() - end - 24, 16, [f'font {f}', f'text {end + 24} 8 "{dotnet_fmt(nw, daydate_fmt(cl))}"']))
    elif tpl == 'analogue':                                     # clock face (static) + hands + digital time + date
        if display.height() < 32:                               # 16 px display: a 16 px face, then the time and date on one row
            s.append(new_elem('face', 4, 0, 16, 16, ['rect 11 1 2 1', 'rect 19 7 1 2', 'rect 11 15 2 1', 'rect 5 7 1 2']))      # marks at 12, 3, 6 and 9 instead of a circle
            hh = ((nw.hour % 12) + nw.minute / 60.0) * 30
            mm = (nw.minute + nw.second / 60.0) * 6
            cx, cy = 12, 8
            hl = [(hh, 3), (mm, 5)] + ([(nw.second * 6, 5)] if cl['seconds'] else [])
            s.append(new_elem('hands', 6, 2, 12, 12, [f'line {cx} {cy} {int(round(cx + n * math.sin(a * math.pi / 180)))} {int(round(cy - n * math.cos(a * math.pi / 180)))}' for a, n in hl]))
            end = add_font_cells(s, 32, 0, 2, digit, p['core'], 't', p['colonOn'], 16)
            if p['ampm']:
                add_ampm(s, end + 2, 0, p['ampm'])
                end += 22
            if cl['date']:
                dtx = dotnet_fmt(nw, daydate_fmt(cl))
                s.append(new_elem('date', end + 14, 0, display.width() - end - 14, 16, ['font 2', f'text {end + 14} 0 "{dtx}"']))
            return
        pts = []
        for i in range(17):
            a = i * 2 * math.pi / 16
            pts.append(f'{int(round(16 + 15 * math.sin(a)))} {int(round(16 - 15 * math.cos(a)))}')
        face = ['rect 15 1 2 3', 'rect 29 15 3 2', 'rect 15 29 2 3', 'rect 1 15 3 2']                # marks at 12, 3, 6 and 9 instead of a circle
        s.append(new_elem('face', 0, 0, 32, 32, face))
        h = ((nw.hour % 12) + nw.minute / 60.0) * 30
        m = (nw.minute + nw.second / 60.0) * 6
        sc = nw.second * 6
        hands = [_hand(h, 6), _hand(m, 9), _hand(sc, 11)]
        if not cl['seconds']:
            hands = hands[:2]
        s.append(new_elem('hands', 4, 4, 24, 24, hands))
        end = add_font_cells(s, 48, 0, 3, digit, p['core'], 't', p['colonOn'], 32)
        add_ampm(s, end + 4, 8, p['ampm'])
        if p['ampm']:
            end += 32
        if cl['date']:
            add_date_block(s, end + 30, nw, f, day_fmt(cl), date_fmt(cl))
    else:                                                       # classic: big font-3 time + day/date on the right
        dw, cw = cell_w(3, digit), COLON_CELL[3]
        w = cells_width(p['core'], dw, cw) + (32 if p['ampm'] else 0)
        x = 20 if cl['date'] else pint((display.width() - w) / 2)
        end = add_font_cells(s, x, 0, 3, digit, p['core'], 't', p['colonOn'], 32)
        add_ampm(s, end + 4, 8, p['ampm'])
        if cl['date']:
            add_date_block(s, 300, nw, 2, day_fmt(cl), date_fmt(cl))
