"""The widget engine: every text-like screen (Message, Custom layouts, Clock/Now playing with typefaces, Headlines) is drawn
by passing a list of widgets through invoke_custom_pass -> add_custom_widget."""
import json
import math
import re
import time

import display
import fonts
import ha
import icons
import levels
import images
import mqtt
import npview
import sprites
import weather
from cells import add_font_cells, cell_w, cells_width, dotnet_fmt
import config
from config import get_custom_layout
from util import COLON_CELL, FONT_ADV, FONT_H, S, format_fit, format_text, new_elem, now, pint

FONT_INK = {1: (0, 7), 2: (2, 14), 3: (5, 26), 11: (2, 14), 12: (1, 14), 14: (3, 13)}      # measured ink rows (top, bottom+1) per font
GRAPHICS = ('line', 'box', 'rect', 'np-bar', 'np-art', 'np-eq', 'np-vu', 'np-beat')
_EQ = {}


EQ_STYLES = {                                       # style name -> how a column is spaced and drawn
    'Bars': dict(pitch=6, bw=5, kind='bar'),
    'Bars from the right': dict(pitch=6, bw=5, kind='bar', rev=True),
    'Mirrored bars': dict(pitch=6, bw=5, kind='mirror'),
    'Blocks': dict(pitch=6, bw=5, kind='blocks'),
    'Thin lines': dict(pitch=3, bw=1, kind='bar'),
    'Dots': dict(pitch=6, bw=5, kind='dots'),
    'Oscilloscope': dict(pitch=4, bw=3, kind='scope', wave=True),
    'Filled wave': dict(pitch=3, bw=3, kind='bar', wave=True),
}


_VU = {}


def draw_vu(s, wid, x, y, w, h, active):
    """A stereo level meter: two horizontal bars (left over right) that follow the Roku's real VU levels. Only the changed slice of each bar is sent."""
    gap = 2 if h >= 12 else 1
    bh = max(1, (h - gap) // 2)
    lv = levels.vu() if (active and levels.want(False, True)) else None
    lv = lv or (0.0, 0.0)
    fw = max(1, w - 2)
    fills = [int(round(fw * v)) for v in lv]
    rows = [y, y + bh + gap]
    st = _VU.setdefault(wid, {'key': None, 'f': None, 'geom': None})
    geom = (x, y, w, h)
    now_t = time.time()
    pk = st.get('pk') if st.get('geom') == geom and st.get('pk') else [0, 0]
    dt = min(0.5, now_t - st.get('t', now_t)) if st.get('t') else 0.0
    pk = [max(f, p - int(round(dt * fw * 0.5))) if now_t - st.get('hold', [0, 0])[i] > 0.6 else p for i, (f, p) in enumerate(zip(fills, pk))]
    hold = list(st.get('hold') or [0, 0])
    for i, f in enumerate(fills):
        if f >= pk[i]:
            pk[i] = f
            hold[i] = now_t                                          # the peak tick hangs for a moment, then falls
    inner = max(1, bh - 2)
    cmds = []
    for r, f, p in zip(rows, fills, pk):
        cmds.append(f'framerect {x} {r} {w} {bh}')
        if f > 0 and bh > 2:
            cmds.append(f'rect {x + 1} {r + 1} {f} {inner}')
        if p > f and bh > 2:
            cmds.append(f'rect {x + 1 + min(p, fw - 1)} {r + 1} 1 {inner}')
    e = new_elem(wid, x, y, w, h, cmds)
    oldf, oldp = st.get('f'), st.get('pks')
    if oldf and oldp and st['key'] and st['geom'] == geom and (oldf != fills or oldp != pk):
        er, dr = [], []
        for r, a0, a1, p0, p1 in zip(rows, oldf, fills, oldp, pk):
            if a1 < a0:
                er.append(f'rect {x + 1 + a1} {r + 1} {a0 - a1} {inner}')
            if p0 > a0 and p0 != p1 and p0 >= a1:
                er.append(f'rect {x + 1 + min(p0, fw - 1)} {r + 1} 1 {inner}')       # the old peak tick
            if a1 > a0:
                dr.append(f'rect {x + 1 + a0} {r + 1} {a1 - a0} {inner}')
            if p1 > a1:
                dr.append(f'rect {x + 1 + min(p1, fw - 1)} {r + 1} 1 {inner}')
        e['inc'] = (['color 0'] + er + ['color 1'] if er else []) + dr
        e['incFrom'] = st['key']
    st.update(pk=pk, pks=list(pk), hold=hold, t=now_t)
    st.update(key=e['key'], f=fills, geom=geom)
    s.append(e)


def bar_args(x, y, w, h, rnd):
    """(outline commands, fill x, fill y, fill width, fill height) for a progress bar; rounded corners drop the four corner pixels and keep the fill inside the outline."""
    if rnd and w >= 6 and h >= 3:
        return ([f'line {x + 1} {y} {x + w - 2} {y}', f'line {x + 1} {y + h - 1} {x + w - 2} {y + h - 1}',
                 f'line {x} {y + 1} {x} {y + h - 2}', f'line {x + w - 1} {y + 1} {x + w - 1} {y + h - 2}'], x + 1, y + 1, w - 2, h - 2)
    return ([f'framerect {x} {y} {w} {h}'], x, y, w, h)


def draw_vu_v(s, wid, x, y, w, h, active, nb=False):
    """The same stereo level meter standing up: two vertical bars (left beside right) that rise from the bottom. Only the changed slice of each bar is sent."""
    gap = 2 if w >= 12 else 1
    bw_ = max(1, (w - gap) // 2)
    lv = levels.vu() if (active and levels.want(False, True)) else None
    lv = lv or (0.0, 0.0)
    B = 0 if nb else 1                                                # border width: none when the frame is hidden
    fh = max(1, h - 2 * B)                                                # the room inside the frame, top to bottom
    iw = max(1, bw_ - 2 * B)
    fills = [int(round(fh * v)) for v in lv]
    cols = [x, x + bw_ + gap]
    st = _VU.setdefault(wid, {'key': None, 'f': None, 'geom': None})
    geom = (x, y, w, h, 'v', B)
    now_t = time.time()
    pk = st.get('pk') if st.get('geom') == geom and st.get('pk') else [0, 0]
    dt = min(0.5, now_t - st.get('t', now_t)) if st.get('t') else 0.0
    pk = [max(f, p - int(round(dt * fh * 0.5))) if now_t - st.get('hold', [0, 0])[i] > 0.6 else p for i, (f, p) in enumerate(zip(fills, pk))]
    hold = list(st.get('hold') or [0, 0])
    for i, f in enumerate(fills):
        if f >= pk[i]:
            pk[i] = f
            hold[i] = now_t
    top = lambda n: y + B + (fh - n)                                  # the row where a bar of height n starts
    cmds = []
    for c, f, p in zip(cols, fills, pk):
        if not nb:
            cmds.append(f'framerect {c} {y} {bw_} {h}')
        if f > 0 and bw_ > 2 * B:
            cmds.append(f'rect {c + B} {top(f)} {iw} {f}')
        if p > f and bw_ > 2 * B:
            cmds.append(f'rect {c + B} {top(min(p, fh))} {iw} 1')
    e = new_elem(wid, x, y, w, h, cmds)
    oldf, oldp = st.get('f'), st.get('pks')
    if oldf and oldp and st['key'] and st['geom'] == geom and (oldf != fills or oldp != pk):
        er, dr = [], []
        for c, a0, a1, p0, p1 in zip(cols, oldf, fills, oldp, pk):
            if a1 < a0:
                er.append(f'rect {c + B} {top(a0)} {iw} {a0 - a1}')
            if p0 > a0 and p0 != p1 and p0 >= a1:
                er.append(f'rect {c + B} {top(min(p0, fh))} {iw} 1')          # the old peak tick
            if a1 > a0:
                dr.append(f'rect {c + B} {top(a1)} {iw} {a1 - a0}')
            if p1 > a1:
                dr.append(f'rect {c + B} {top(min(p1, fh))} {iw} 1')
        e['inc'] = (['color 0'] + er + ['color 1'] if er else []) + dr
        e['incFrom'] = st['key']
    st.update(pk=pk, pks=list(pk), hold=hold, t=now_t)
    st.update(key=e['key'], f=fills, geom=geom)
    s.append(e)


_BEAT = {}


def draw_beat(s, wid, x, y, w, h, active, style='Flash'):
    """Pulses on the beat of the music (the bass jumping): 'Flash' fills the box on each beat, 'Bar' grows a centred bar, 'Outline' thickens the frame."""
    b = levels.beat() if (active and levels.want()) else None
    if b is None:
        b = 0.0
    lvl = int(round(b * 4))                                           # four brightness steps keep the changes (and what is sent) small
    key = (x, y, w, h, style, lvl)
    st = _BEAT.get(wid)
    if st is not None and st[0] == key:
        s.append(st[1])
        return
    cmds = [f'framerect {x} {y} {w} {h}']
    if style == 'Bar':
        bw = max(0, int(round((w - 2) * lvl / 4.0)))
        if bw > 0:
            cmds.append(f'rect {x + (w - bw) // 2} {y + 1} {bw} {max(1, h - 2)}')
    elif style == 'Outline':
        for k in range(1, min(lvl, max(1, (min(w, h) - 1) // 2)) + 1):
            cmds.append(f'framerect {x + k} {y + k} {max(1, w - 2 * k)} {max(1, h - 2 * k)}')
    elif lvl >= 2:
        cmds.append(f'rect {x + 1} {y + 1} {max(1, w - 2)} {max(1, h - 2)}')
    e = new_elem(wid, x, y, w, h, cmds)
    _BEAT[wid] = (key, e)
    s.append(e)


def draw_eq(s, wid, x, y, w, h, active, style='Bars'):
    """A bouncing equaliser / visualiser (real levels from the Roku via levels.py when they are available, otherwise decoration). The Roku draws about one rectangle every 20 ms, so each beat only the few
    columns furthest from their target take a step, and only the changed part is sent: nothing is wiped and redrawn."""
    sp = EQ_STYLES.get(style) or EQ_STYLES['Bars']
    pitch, bw, kind, wave, rev = sp['pitch'], sp['bw'], sp['kind'], bool(sp.get('wave')), bool(sp.get('rev'))
    nb = max(1, w // pitch)
    unit = max(1, (h - 2) // 7)
    st = _EQ.setdefault(wid, {'key': None, 'h': None, 'tq': None, 'style': None})
    pic = bool(getattr(S, 'sample_art', False))                     # a picture on the screens page / in the editor: show a mid-bounce frame, and leave the live animation alone
    if pic:
        st = {'key': None, 'h': None, 'tq': None, 'style': style}
    if st['style'] != style:
        st.update(key=None, h=None, tq=None, style=style)
    live = None
    if active and not pic:                                           # the Roku's real audio levels (None until they arrive: then the decorative motion below)
        if levels.want(kind == 'scope'):
            live = levels.wave(nb) if kind == 'scope' else levels.bands(nb)
    tq = int(time.time() * (6 if live else 4)) / (6.0 if live else 4.0)       # beats a second
    cur = st['h'] if st['h'] and len(st['h']) == nb else [2] * nb
    if st['tq'] != tq:
        st['tq'] = tq
        tgt = []
        for i in range(nb):
            if live:
                tgt.append(2 + unit * int(round(min(1.0, live[i] ** 0.8) * 7)))
            elif not active:
                tgt.append(2)
            elif wave:                                               # a smooth travelling wave
                a = 0.5 + 0.5 * math.sin(tq * 1.7 + i * 0.55)
                b = 0.5 + 0.5 * math.sin(tq * 0.9 - i * 0.23)
                tgt.append(2 + unit * int(round((0.1 + 0.9 * (a * 0.65 + b * 0.35)) * 7)))
            else:
                a = 0.5 + 0.5 * math.sin(tq * (2.1 + 0.37 * i) + i * 1.7)
                b = 0.5 + 0.5 * math.sin(tq * (1.3 + 0.21 * i) + i * 0.9)
                tgt.append(2 + unit * int(round(min(1.0, 0.15 + 0.85 * (a * b * 0.65 + a * 0.35)) * 7)))
        order = sorted(range(nb), key=lambda i: (-abs(tgt[i] - cur[i]), (i + int(tq * 4)) % nb))
        cur = list(cur)
        if pic:
            cur = list(tgt)
        for i in order[:(12 if live else 8 if wave and kind != 'scope' else 6)]:
            if tgt[i] != cur[i]:
                cur[i] += max(-2 * unit, min(2 * unit, tgt[i] - cur[i]))
    hs = cur

    def cx(i):
        return x + ((nb - 1 - i) if rev else i) * pitch

    def col(i, v):                                                   # the rectangles that draw column i at height v
        X = cx(i)
        if kind == 'mirror':
            return [f'rect {X} {y + (h - v) // 2} {bw} {v}']
        if kind == 'blocks':
            lv = max(0, (v - 2) // unit)
            return [f'rect {X} {y + h - 2} {bw} 2'] + [f'rect {X} {y + h - 2 - unit * j} {bw} {max(1, unit - 1)}' for j in range(1, lv + 1)]
        if kind in ('dots', 'scope'):
            return [f'rect {X} {y + h - v} {bw} 2']
        return [f'rect {X} {y + h - v} {bw} {v}']
    e = new_elem(wid, x, y, nb * pitch, h, [c for i, v in enumerate(hs) for c in col(i, v)])
    old = st['h']
    if old and len(old) == nb and st['key'] and old != hs:
        if kind == 'bar':                                            # only the slice that changed
            er = [f'rect {cx(i)} {y + h - a0} {bw} {a0 - a1}' for i, (a0, a1) in enumerate(zip(old, hs)) if a1 < a0]
            dr = [f'rect {cx(i)} {y + h - a1} {bw} {a1 - a0}' for i, (a0, a1) in enumerate(zip(old, hs)) if a1 > a0]
        elif kind == 'blocks':                                       # only the blocks that came or went
            lvl = lambda v: max(0, (v - 2) // unit)
            blk = lambda i, j: f'rect {cx(i)} {y + h - 2 - unit * j} {bw} {max(1, unit - 1)}'
            er = [blk(i, j) for i, (a0, a1) in enumerate(zip(old, hs)) if lvl(a1) < lvl(a0) for j in range(lvl(a1) + 1, lvl(a0) + 1)]
            dr = [blk(i, j) for i, (a0, a1) in enumerate(zip(old, hs)) if lvl(a1) > lvl(a0) for j in range(lvl(a0) + 1, lvl(a1) + 1)]
        else:                                                        # the changed columns: wipe the old shape, draw the new
            er = [c for i, (a0, a1) in enumerate(zip(old, hs)) if a0 != a1 for c in col(i, a0)]
            dr = [c for i, (a0, a1) in enumerate(zip(old, hs)) if a0 != a1 for c in col(i, a1)]
        e['inc'] = (['color 0'] + er + ['color 1'] if er else []) + dr
        e['incFrom'] = st['key']
    st.update(key=e['key'], h=hs)
    s.append(e)


def add_custom_widget(s, w):
    t = str(w['type'])
    wh = str(w.get('when') or 'any')                       # 'Show on': every part, only while a track plays, or only while a radio stream plays
    if wh in ('track', 'radio'):
        vw = npview.np_view()
        if (('radio' if vw['tot'] <= 0 else 'track') if vw['active'] else 'idle') != wh:
            return
    wid = f"c{w['id']}"
    x = int(w['x']); y = int(w['y']); bw = int(w['w']); bh = int(w['h'])
    f = int(w['font'])
    if f not in FONT_H:
        f = 2
    adv = FONT_ADV[f]
    al = str(w['align'])
    h = max(1, min(FONT_H[f], 32 - y))

    def ax(tw):
        if al == 'center':
            return x + max(0, pint((bw - tw) / 2))
        if al == 'right':
            return x + max(0, bw - tw)
        return x

    face = str(w.get('face') or '')
    textonly = display.profile()['text']
    if textonly:
        face = ''                                              # the M500 has no bitmap drawing: built-in fonts only
    custom = bool(face)
    if w.get('scroll') and not custom and not textonly and not fonts.font_metrics(int(w['font'])):
        face = 'Segoe UI'
        custom = True                                          # scrolling needs a bitmap font
    pxs = int(w.get('px') or 16)
    if pxs < 8 or pxs > 30:
        pxs = 16
    bold = bool(w.get('bold'))
    max_h = max(1, 32 - y)
    va = str(w.get('valign') or 'top')
    if va in ('middle', 'bottom') and t not in ('np-playstate', 'np-shuffle', 'np-repeat') and 'valign' in (config.WIDGET_TYPE_MAP.get(t) or {}).get('props', ()):
        ch = (pxs + 2) if custom else FONT_H[f]
        if t == 'np-titleartist':
            ch *= 2                                                            # a group: the title row and the line under it move together
        if t == 'np-timebar':
            ch += 1 + max(3, min(bh - ch - 1, 8))                              # a group: the text row, a gap and the bar under it move together
        room = min(bh, 32 - y) - ch                                            # the text (or group) sits at the top, middle or bottom of its box
        if room > 0:
            y += room // 2 if va == 'middle' else room
            h = max(1, min(FONT_H[f], 32 - y))
            max_h = max(1, 32 - y)

    def ftext(string):             # custom-font bitmap of the text, shortened with ~ if wider than the widget; None if the font can't be used
        s2 = str(string)
        r = fonts.font_text(face, pxs, bold, s2, max_h)
        k = 0
        while r and k < 6 and r['w'] > bw and len(s2) > 2:
            n = max(1, int(math.floor(len(s2) * bw / r['w'])) - 1)
            s2 = s2[:n] + '~'
            r = fonts.font_text(face, pxs, bold, s2, max_h)
            k += 1
        return r

    def txt(string):
        string = str(string)
        if t == 'np-artist':                 # the facts take the artist's place: tell them how wide the box is, so each stays for one whole scroll
            import trackinfo
            trackinfo.note_box(string, bw, bool(w.get('scroll')))
        ow = None
        if t == 'np-artist':
            import trackinfo
            ow = lambda: trackinfo.note_wrap(string)
        if not custom and w.get('scroll') and fonts.add_native_scroll(s, wid, x, y, bw, h, f, string, int(w.get('speed') or 30), str(w.get('dir') or 'left'), ow, bool(w.get('once'))):
            return
        if custom and w.get('scroll'):
            rr = fonts.font_text(face, pxs, bold, string, max_h)
            if rr and rr['w'] > bw:
                fonts.add_scroll_text(s, wid, x, y, bw, rr, int(w.get('speed') or 30), str(w.get('dir') or 'left'), ow, bool(w.get('once')))
                return
        if custom:
            r = ftext(string)
            if r:
                cm = fonts.font_cmds(r, ax(r['w']), y)
                s.append(new_elem(wid, x, y, bw, r['h'], cm))
                return
        string = format_text(fonts.format_fit_px(string, f, bw))
        s.append(new_elem(wid, x, y, bw, h, [f'font {f}', f'text {ax(fonts.text_w(string, f))} {y} "{string}"']))

    def cells(string):
        if custom:
            dw = 0
            for d in '0123456789':
                rd = fonts.font_text(face, pxs, bold, d, max_h)
                if rd:
                    dw = max(dw, rd['w'])
            if dw > 0:
                cw = []
                tot = 0
                for ch in string:
                    wd = dw
                    if ch == ':':
                        rc = fonts.font_text(face, pxs, bold, ':', max_h)
                        wd = rc['w'] + 2 if rc else 6
                    elif not re.match(r'[0-9 ]', ch):
                        rc = fonts.font_text(face, pxs, bold, ch, max_h)
                        wd = rc['w'] + 1 if rc else dw
                    cw.append(wd)
                    tot += wd
                cx = ax(tot)
                for i, ch in enumerate(string):
                    if ch != ' ':
                        rc = fonts.font_text(face, pxs, bold, ch, max_h)
                        if rc:
                            s.append(new_elem(f'{wid}{i}', cx, y, cw[i], rc['h'], fonts.font_cmds(rc, cx + pint((cw[i] - rc['w']) / 2), y)))
                    cx += cw[i]
                return
        tw = cells_width(string, adv, COLON_CELL[f])
        add_font_cells(s, ax(tw), y, f, npview.NP_CL_DIGIT, string, wid, True, h)

    def deg_text(string):          # text with a drawn degree sign, aligned using a first measuring pass
        if custom:
            txt(string)
            return
        m = weather.wx_text(0, y, f, string)
        r = weather.wx_text(ax(m['end']), y, f, string)
        s.append(new_elem(wid, x, y, bw, h, r['cmds']))

    nw = now()
    if t == 'time':
        fmt = str(w['fmt'])
        string = dotnet_fmt(nw, fmt)
        if fmt.startswith('hh') and string[0] == '0':
            string = ' ' + string[1:]
        cells(string)
    elif t == 'seconds':
        cells(dotnet_fmt(nw, 'ss'))
    elif t == 'ampm':
        txt(dotnet_fmt(nw, 'tt').lower() if str(w.get('fmt')) == 'lower' else dotnet_fmt(nw, 'tt').upper())
    elif t == 'date':
        txt(dotnet_fmt(nw, str(w['fmt'])))
    elif t == 'text':
        txt(str(w.get('text') or ''))
    elif t == 'msg-line':                                                  # a line of message: the words typed into the part (add more parts for more lines)
        txt(str(w.get('text') or ''))
    elif t == 'analogue':
        D = 16 if display.height() < 32 else 32                    # face size: 32 px, or 16 px on a short display
        c, r = D // 2, D // 2 - 1
        ln = 3 if D == 32 else 1                                    # marks at 12, 3, 6 and 9 instead of a circle
        face_cmds = [f'rect {x + c - 1} {y + 1} 2 {ln}', f'rect {x + D - ln} {y + c - 1} {ln} 2', f'rect {x + c - 1} {y + D - 1 - ln + 1} 2 {ln}', f'rect {x + 1} {y + c - 1} {ln} 2']
        s.append(new_elem(f'{wid}-f', x, y, D, D, face_cmds))

        def hand(deg, ln):
            a = deg * math.pi / 180
            return f'line {x + c} {y + c} {x + int(round(c + ln * math.sin(a)))} {y + int(round(c - ln * math.cos(a)))}'
        hh = ((nw.hour % 12) + nw.minute / 60.0) * 30
        mm = (nw.minute + nw.second / 60.0) * 6
        ss = nw.second * 6
        L = (6, 9, 11) if D == 32 else (3, 4, 5)
        m = 4 if D == 32 else 2                                     # the hands' box stops short of the marks
        s.append(new_elem(f'{wid}-h', x + m, y + m, D - 2 * m, D - 2 * m, [hand(hh, L[0]), hand(mm, L[1]), hand(ss, L[2])]))
    elif t in ('line', 'rect'):
        s.append(new_elem(wid, x, y, bw, bh, [f'rect {x} {y} {bw} {bh}']))
    elif t == 'box':
        s.append(new_elem(wid, x, y, bw, bh, [f'framerect {x} {y} {bw} {bh}']))
    elif t.startswith('np-'):
        v = npview.np_view()
        if not v['active']:
            return
        art = str(v['artist'])
        ttl = str(v['title'])
        if t == 'np-artist':
            txt(art)
        elif t == 'np-title':
            txt(ttl)
        elif t == 'np-both':
            txt(f'{art} - {ttl}' if art and ttl else art + ttl)
        elif t == 'np-art':                                              # the cover of the song (or the station's logo), 32 high
            import nowplaying
            pic = nowplaying._np_cover16(v) if display.height() < 32 else nowplaying._np_cover(v)       # a 16 pixel display: the small cover (16 x 16) or station logo (30 x 16)
            if pic:
                oy = max(0, (bh - pic[2]) // 2)
                s.append(new_elem(wid, x, y, pic[1], min(bh, 32), [f'rect {x + int(c.split()[1])} {y + oy + int(c.split()[2])} {c.split()[3]} {c.split()[4]}' for c in pic[0]]))
        elif t == 'np-eq':
            draw_eq(s, wid, x, y, bw, max(8, min(bh, 32 - y)), not v['paused'], str(w.get('fmt') or 'Bars'))
        elif t == 'np-vu':
            _vact = not v['paused'] and not getattr(S, 'sample_art', False)
            if str(w.get('fmt') or '') == 'Vertical':
                draw_vu_v(s, wid, x, y, bw, max(4, min(bh, 32 - y)), _vact, bool(w.get('noborder')))
            else:
                draw_vu(s, wid, x, y, bw, max(4, min(bh, 32 - y)), _vact)
        elif t == 'np-beat':
            draw_beat(s, wid, x, y, bw, max(4, min(bh, 32 - y)), not v['paused'] and not getattr(S, 'sample_art', False), str(w.get('fmt') or 'Flash'))
        elif t == 'np-album':
            txt(str(v.get('album') or ''))
        elif t == 'np-track':
            tn = str(v.get('track') or '').strip()
            if tn:
                nn = tn.zfill(2) if tn.isdigit() else tn                  # 1 -> 01
                f2 = str(w.get('fmt') or 'Track 1')
                txt({'Track 1': 'Track ' + tn, 'Track 01': 'Track ' + nn, 'Track - 1': 'Track - ' + tn, 'Track - 01': 'Track - ' + nn, '1': tn, '01': nn}.get(f2, 'Track ' + tn))
            else:
                txt('')
        elif t == 'np-trackttl':                                         # "3. Title"
            txt((str(v['track']) + '. ' if v.get('track') else '') + ttl)
        elif t == 'np-detail':                                           # "Artist - Album"
            txt(' - '.join(p for p in (art, str(v.get('album') or '') if v.get('fact_is_artist', True) else '') if p))      # the album follows the artist's name only, not the other facts
        elif t == 'np-cycle':                                            # one line that shows the artist, album, track number, year and genre in turn
            import trackinfo
            txt(trackinfo.current_text(v))
        elif t == 'np-elapsed':
            cells(dotnet_fmt(nw, 'HH:mm:ss') if v['tot'] <= 0 else npview.format_mmss(v['el'], True))   # a radio stream has no length: show the time of day instead
        elif t == 'np-total':
            if v['tot'] > 0:                                             # a radio stream has no length
                cells(npview.format_mmss(v['tot'], True))
        elif t == 'np-titleartist':                                       # the title, with the artist and / or album on a second line under it
            alb = str(v.get('album') or '')
            sub = {'Artist': art, 'Album': alb, 'Artist - Album': ' - '.join(p for p in (art, alb) if p), 'Album - Artist': ' - '.join(p for p in (alb, art) if p)}.get(str(w.get('fmt') or 'Artist'), art)
            th = (pxs + 2) if custom else FONT_H[f]
            txt(ttl)
            if sub and y + th < 32:
                y0, wid0 = y, wid
                y, wid = y0 + th, wid0 + 'b'
                h = max(1, min(FONT_H[f], 32 - y))
                max_h = max(1, 32 - y)
                txt(sub)
                y, wid = y0, wid0
        elif t == 'np-timebar':                                          # the times on one line with the progress bar under them, as wide as the part
            tot, el = v['tot'], v['el']
            if tot <= 0:                                                 # a radio stream has no length, so there is nothing to show here: give the part the "Show on: Tracks" setting and put a clock part beside it set to "Radio"
                return
            else:
                e1, t1, r1 = npview.format_mmss(el, True), npview.format_mmss(tot, True), '-' + npview.format_mmss(max(0, tot - el))
                sp = w.get('sep')
                sp = '/' if sp is None else str(sp)[:1]                          # the divider between the two times
                fm = str(w.get('fmt') or 'Elapsed / total')
                if fm == 'Elapsed only':
                    cells(e1)
                elif fm == 'Remaining only':
                    cells(r1)
                else:
                    right_t = r1 if fm == 'Elapsed / remaining' else t1
                    spaced = bool(w.get('sepsp')) and bool(sp.strip())            # optional spaces either side of the divider
                    if custom or textonly:
                        pad = ' ' if spaced else ''
                        cells(f'{e1}{pad}{sp}{pad}{right_t}')
                    else:                                                          # built-in font: the divider takes just its own width, so nothing but the chosen spaces sits beside it
                        dw_, cw_ = cell_w(f, npview.NP_CL_DIGIT), COLON_CELL[f]
                        lw, rw = cells_width(e1, dw_, cw_), cells_width(right_t, dw_, cw_)
                        sw = fonts.text_w(sp, f) if sp else 0
                        gp = fonts.text_w(' ', f) if spaced else 0
                        x0 = ax(lw + gp + sw + gp + rw)
                        add_font_cells(s, x0, y, f, npview.NP_CL_DIGIT, e1, wid, True, h)
                        xs = x0 + lw + gp
                        if sp.strip():
                            s.append(new_elem(f'{wid}s', xs, y, max(1, sw), h, [f'font {f}', f'text {xs} {y} "{sp}"']))
                        add_font_cells(s, xs + sw + gp, y, f, npview.NP_CL_DIGIT, right_t, wid + 'r', True, h)          # one cell per character: only what changed is redrawn
                th = (pxs + 2) if custom else FONT_H[f]
                by = y + th + 1
                bhh = max(3, min(bh - th - 1, 8))
                if by + bhh <= 32:
                    npview.np_bar(s, x, by, bw, bhh, min(1.0, float(el) / tot), wid + 'b', w.get('round'), w.get('barstyle'))
        elif t == 'np-remaining':
            if v['tot'] > 0:
                cells('-' + npview.format_mmss(max(0, v['tot'] - v['el'])))
        elif t in ('np-playstate', 'np-shuffle', 'np-repeat'):            # the same little icons as the corner icons of the Now playing page, in a style and size of your choice
            import npicons
            demo = getattr(S, 'sample_art', False)                          # the tray's pictures always show the icon
            k = {16: 1, 24: 2, 32: 3}.get(int(w.get('size') or 16), 1)
            k = max(1, min(k, (32 - y) // 9))                               # never taller than what is left of the display
            room = min(bh, 32 - y) - 9 * k
            if room > 0 and va in ('middle', 'bottom'):
                y += room // 2 if va == 'middle' else room
            style = str(w.get('fmt') or '')
            if t == 'np-playstate':
                txtv = '||' if v['paused'] else '>'
                bm, iw, extra = ((npicons.PAUSE_O if style == 'Outline' else npicons.PAUSE) if v['paused'] else (npicons.PLAY_O if style == 'Outline' else npicons.PLAY)), 7, None
            elif t == 'np-shuffle':
                on = str(v.get('shuffle') or '') == 'on' or demo
                txtv, bm, iw, extra = ('SHUF' if on else ''), (npicons.SHUFFLE if on else None), 11, None
            else:
                rp = str(v.get('repeat') or ('all' if demo else ''))
                txtv = {'all': 'RPT', 'one': 'RPT 1'}.get(rp, '')
                bm, iw, extra = (npicons.REPEAT if rp in ('all', 'one') else None), 10, ([(3, 2, npicons.ONE)] if rp == 'one' else None)
            if style == 'Text':
                if txtv:
                    fn = max(1, min(3, k))
                    tx = ax(fonts.text_w(txtv, fn))
                    s.append(new_elem(wid, x, y, bw, h, [f'font {fn}', f'text {tx} {y} "{txtv}"']))
            elif bm:
                ix = ax(iw * k)                                              # left, centre or right in the part's width
                s.append(new_elem(wid, ix, y, iw * k, 9 * k, npicons.scaled(bm, ix, y, k, extra)))
        elif t == 'np-station':
            txt(str(v.get('station') or ('Station name' if getattr(S, 'sample_art', False) else '')))
        elif t == 'np-year':
            txt(str(v.get('year') or ('1984' if getattr(S, 'sample_art', False) else '')))
        elif t == 'np-genre':
            txt(str(v.get('genre') or ('Genre' if getattr(S, 'sample_art', False) else '')))
        elif t == 'np-pause':
            if v['paused']:
                s.append(new_elem(wid, x, y, bw, h, [f'font {f}', f'text {x} {y} "||"']))
        elif t == 'np-bar' and v['tot'] <= 0:                            # a radio stream has no length, so the bar would never move: show the date instead
            y = min(y, 16)                                               # (a bar is short; the date needs a whole text row)
            h = max(1, min(FONT_H[f], 32 - y))
            max_h = 32 - y
            al = 'center'
            txt(dotnet_fmt(nw, 'ddd d MMM yyyy'))
        elif t == 'np-bar':
            frac = min(1.0, float(v['el']) / v['tot']) if v['tot'] > 0 else 0.0
            npview.np_bar(s, x, y, bw, bh, frac, wid + 'b', w.get('round'), w.get('barstyle'))
    elif t == 'ha-icon':
        size = int(w.get('size') or 16)
        if size not in (16, 24, 32):
            size = 16
        size = min(size, 32 - y)
        if size < 8:
            return
        e = ha.HA['states'].get(str(w.get('entity'))) if w.get('entity') else None
        if re.match(r'^[a-z0-9\-]+$', str(w.get('icon') or '')):
            name = str(w['icon'])
        elif e:
            name = icons.ha_icon_name(e)
        else:
            return
        if e and name.startswith('battery'):            # a battery icon follows the entity's percentage
            try:
                pn = float(e['state'])
                if e['unit'] == '%' or e['dc'] == 'battery':
                    name = icons.battery_icon(name, pn)
            except ValueError:
                pass
        cmds = [f'rect {x + q[0]} {y + q[1]} {q[2]} {q[3]}' for q in icons.mdi_rects(name, size)]
        if cmds:
            s.append(new_elem(wid, x, y, size, size, cmds))
    elif t.startswith('ha-'):
        e = ha.HA['states'].get(str(w.get('entity')))
        if not e:
            return
        v = ha.format_value(e)
        u = str(e['unit'])
        if t == 'ha-bar':
            try:
                n = float(e['state'])
                fr = max(0.0, min(1.0, n / 100))
            except ValueError:
                fr = 0.0
            fill = int(math.floor((bw - 2) * fr))
            cmds = [f'framerect {x} {y} {bw} {bh}'] + ([f'rect {x + 1} {y + 1} {fill} {bh - 2}'] if fill > 0 else [])
            s.append(new_elem(wid, x, y, bw, bh, cmds))
            return
        ip = str(w.get('iconpos') or '')
        if t == 'ha-value' and ip in ('left', 'right'):         # the item's own icon (or the one named in the options) beside the value
            isz = int(w.get('size') or 16)
            isz = min(isz if isz in (16, 24, 32) else 16, 32 - y)
            if isz >= 8:
                iname = str(w['icon']) if re.match(r'^[a-z0-9\-]+$', str(w.get('icon') or '')) else icons.ha_icon_name(e)
                if iname.startswith('battery'):
                    try:
                        if e['unit'] == '%' or e['dc'] == 'battery':
                            iname = icons.battery_icon(iname, float(e['state']))
                    except ValueError:
                        pass
                ix = x if ip == 'left' else x + bw - isz
                icmds = [f'rect {ix + q[0]} {y + q[1]} {q[2]} {q[3]}' for q in icons.mdi_rects(iname, isz)]
                if icmds:
                    s.append(new_elem(wid + 'i', ix, y, isz, isz, icmds))
                if ip == 'left':
                    x, bw = x + isz + 3, max(1, bw - isz - 3)
                else:
                    bw = max(1, bw - isz - 3)
        lab = str(w.get('text') or '')
        if u.startswith(weather.DEG) and not lab:
            deg_text(v + u)
            return
        u = u.replace(weather.DEG, '')
        sep = '' if (u == '%' or not u) else ' '
        txt(lab + v + sep + u)
    elif t == 'image':
        images.add_image_widget(s, w)
    elif t == 'sprite':
        sprites.add_sprite_widget(s, w)
    elif t == 'mqtt-value':
        v = mqtt.topic_value(str(w.get('topic') or ''), str(w.get('key') or ''), str(w.get('fmt') or ''))
        if v is None:
            return
        lab = str(w.get('text') or '')
        txt(lab.replace('{v}', v) if '{v}' in lab else lab + v)
    elif t.startswith('fl-'):
        import flights
        pv = flights.plane_view()
        if pv:
            txt(pv[{'fl-top': 'top', 'fl-detail': 'detail', 'fl-count': 'count'}[t]])
    elif t.startswith('tr-'):
        import screens
        tr = screens.TR
        svc = tr['data']['services'] if tr['ok'] and tr['data'] else []
        try:
            ti = max(0, int(str(w.get('fmt') or 'Train 1').split()[-1]) - 1)
        except ValueError:
            ti = 0
        if ti < len(svc):
            v = svc[ti]
            txt(v['time'] if t == 'tr-time' else v['dest'] if t == 'tr-dest' else ((('Plat ' + v['plat'] + '  ') if v['plat'] else '') + v['status']))
    elif t == 'hl-text':
        import screens
        hl = screens.HL
        items = hl['items'] if hl['ok'] else []
        if items:
            fm = str(w.get('fmt') or 'Rotating')
            if fm.startswith('All'):
                txt('   //   '.join(items))
            else:
                if fm == 'Rotating':
                    hi = int(time.time() // max(3, int(S.cfg['headlines'].get('seconds') or 8))) % len(items)
                else:
                    hi = min(len(items) - 1, int(fm.split()[-1]) - 1)
                txt(items[hi])
    elif t.startswith('cd-'):
        import countdown
        v = countdown.part_text(t, None, w)
        if v:
            txt(v)
    elif t.startswith('wx-'):
        wx = weather.WX
        d = wx['data']
        if not wx['ok'] or not d:
            return
        u = str(S.cfg['weather']['units'])
        deg = weather.DEG
        day = d['days'][0] if d['days'] else {'min': 0, 'max': 0, 'pop': 0}
        if t in ('wx-dayicon', 'wx-dayname', 'wx-daytemp', 'wx-daypop', 'wx-daybar'):               # one day of the forecast: the part's option says which
            di = {'Today': 0, 'Tomorrow': 1, 'Day 3': 2}.get(str(w.get('fmt') or 'Today'), 0)
            if di >= len(d['days']):
                return
            dd = d['days'][di]
            if t == 'wx-dayicon':
                weather.add_wx_icon(s, wid, x, weather.wx_kind(dd['code']))
            elif t == 'wx-dayname':
                txt('Today' if di == 0 else 'Tomorrow' if di == 1 else weather.datetime.strptime(dd['time'], '%Y-%m-%d').strftime('%A'))
            elif t == 'wx-daypop':
                txt(f"{dd['pop']}%")
            elif t == 'wx-daybar':
                n = int((bw - 4) * max(0, min(100, dd['pop'])) / 100)
                s.append(new_elem(wid, x, y, bw, bh, [f'framerect {x} {y} {bw} {bh}'] + ([f'rect {x + 2} {y + 2} {n} {bh - 4}'] if n else [])))
            elif custom:
                txt(f"{weather.fmt_temp(dd['min'], u)}{deg} / {weather.fmt_temp(dd['max'], u)}{deg}")
            else:
                lo = weather.wx_text(x, y, f, f"{weather.fmt_temp(dd['min'], u)}{deg}")
                hi = weather.wx_text(x + 5 * adv, y, f, f"{weather.fmt_temp(dd['max'], u)}{deg}")
                s.append(new_elem(wid, x, y, bw, h, lo['cmds'] + hi['cmds']))
            return
        if t == 'wx-icon':
            weather.add_wx_icon(s, wid, x, weather.wx_kind(d['code']))
        elif t == 'wx-temp':
            deg_text(f"{weather.fmt_temp(d['temp'], u)}{deg}{u}")
        elif t == 'wx-desc':
            txt(weather.WX_DESC.get(int(d['code'])) or 'Unknown')
        elif t == 'wx-feels':
            deg_text(f"{weather.fmt_temp(d['feels'], u)}{deg} feels")
        elif t == 'wx-wind':
            txt(f"{d['wind']} mph {weather.compass(d['dir'])}")
        elif t == 'wx-humidity':
            txt(f"{d['hum']}% humid")
        elif t == 'wx-rain':
            txt(f"{day['pop']}% rain")
        elif t == 'wx-hilo':
            if custom:
                txt(f"{weather.fmt_temp(day['min'], u)}{deg} / {weather.fmt_temp(day['max'], u)}{deg}")
                return
            lo = weather.wx_text(x, y, f, f"{weather.fmt_temp(day['min'], u)}{deg}")
            hi = weather.wx_text(x + 5 * adv, y, f, f"{weather.fmt_temp(day['max'], u)}{deg}")
            s.append(new_elem(wid, x, y, bw, h, lo['cmds'] + hi['cmds']))


def elems_extent(elems):
    """What a list of elements actually draws: (min x, max x, min y, max y), text measured by font ink rows."""
    minx = 10 ** 9
    maxx = -1
    miny = 10 ** 9
    maxy = -1
    f = 2
    for e in elems:
        for c in e['cmds']:
            m = re.match(r'^font (\d+)$', c)
            if m:
                f = int(m.group(1))
                continue
            m = re.match(r'^text (\d+) (\d+) "(.*)"$', c)
            if m:
                x = int(m.group(1)); y = int(m.group(2))
                ink = FONT_INK.get(f, (0, 16))
                minx = min(minx, x); maxx = max(maxx, x + fonts.text_w(m.group(3), f))
                miny = min(miny, y + ink[0]); maxy = max(maxy, y + ink[1])
                continue
            m = re.match(r'^(rect|framerect) (\d+) (\d+) (\d+) (\d+)$', c)
            if m:
                x = int(m.group(2)); y = int(m.group(3))
                minx = min(minx, x); maxx = max(maxx, x + int(m.group(4)))
                miny = min(miny, y); maxy = max(maxy, y + int(m.group(5)))
                continue
            m = re.match(r'^line (\d+) (\d+) (\d+) (\d+)$', c)
            if m:
                a = int(m.group(1)); b = int(m.group(3))
                minx = min(minx, a, b); maxx = max(maxx, max(a, b) + 1)
                miny = min(miny, int(m.group(2)), int(m.group(4))); maxy = max(maxy, max(int(m.group(2)), int(m.group(4))) + 1)
    return None if maxx < 0 else (minx, maxx, miny, maxy)


_BUILTIN_FONT_H = ((1, 8), (2, 16), (3, 32))


def adapt_widgets(ws):
    """The built-in screens (clocks, Now playing, headlines...) are drawn for a 512 x 32 display. On a smaller one (280 x 16) shrink their
    parts to fit: heights are scaled and a font that no longer fits the box is swapped for a smaller built-in one; parts that run off
    the right edge are scaled across. Hand-placed Custom layouts are not touched (they are fitted from the Screens page)."""
    W, H = display.width(), display.height()
    if W >= 512 and H >= 32:
        return ws
    out = []
    for w in ws:
        n = dict(w)
        try:
            x, y, ww, hh = int(n['x']), int(n['y']), int(n['w']), int(n.get('h') or 16)
        except (KeyError, TypeError, ValueError):
            out.append(n)
            continue
        if W < 512 and x + ww > W:
            k = W / 512
            x, ww = int(round(x * k)), max(1, int(round(ww * k)))
        ww = max(1, min(ww, W - x)) if x < W else 1
        if H < 32:
            k = H / 32
            y, hh = int(round(y * k)), max(1, int(round(hh * k)))
            if 'font' in n and n.get('type') not in GRAPHICS:
                hh = max(hh, 8)
            y = max(0, min(y, H - hh)) if hh <= H else 0
            hh = min(hh, H - y)
            if 'font' in n:
                try:
                    f = int(n['font'])
                    if FONT_H.get(f, 16) > hh + 2:                      # a line a couple of pixels taller than its box still reads fine
                        n['font'] = max([bf for bf, bh in _BUILTIN_FONT_H if bh <= hh + 2] or [1])
                except (TypeError, ValueError):
                    pass
            if n.get('face') and n.get('px'):
                try:
                    n['px'] = max(8, min(int(n['px']), hh, H, 12 if W < 512 and n.get('type') in ('np-remaining', 'np-elapsed', 'np-total') else H))
                except (TypeError, ValueError):
                    pass
            if n.get('size') in (24, 32) and hh < int(n['size']):
                n['size'] = 16
        n['x'], n['y'], n['w'], n['h'] = x, y, ww, hh
        out.append(n)
    return out


def invoke_custom_pass(widgets, shift, sink, measure):
    """One pass over a layout's enabled widgets. Groups (for left/right spacing) = a widget plus any label-less value attached to it.
    measure=True: draw nothing; return {g: extent per group, w: vertical ink extent per widget}.
    Otherwise draw into sink, shifting each group by shift['g'][group] = dx and each widget by shift['w'][index] = dy."""
    ext = {}
    vy = {}
    g = -1
    idx = -1
    prev = None
    for w in widgets:
        idx += 1
        ww = dict(w)
        if w['type'] in GRAPHICS:                              # graphics keep their own position
            if not measure:
                try:
                    add_custom_widget(sink, ww)
                except Exception:
                    pass
            prev = ww
            continue
        attached = (w['type'] == 'ha-value' and not str(w.get('text') or '') and w.get('attach') is not False
                    and prev is not None and prev['type'] == 'ha-icon')
        if attached:
            isz = int(prev.get('size') or 16)
            if isz not in (16, 24, 32):
                isz = 16
            isz = min(isz, 32 - int(prev['y']))
            ww['x'] = int(prev['x']) + isz + 4
            ww['w'] = max(1, min(int(w['w']), display.width() - ww['x']))
        else:
            g += 1
            dx = int(shift['g'].get(g, 0)) if shift else 0
            ww['x'] = int(w['x']) + dx
        if shift and idx in shift['w']:
            ww['y'] = max(0, int(w['y']) + int(shift['w'][idx]))
        if measure:
            tmp = []
            try:
                add_custom_widget(tmp, ww)
            except Exception:
                pass
            e = elems_extent(tmp)
            if e:
                if g in ext:
                    ext[g] = (min(ext[g][0], e[0]), max(ext[g][1], e[1]))
                else:
                    ext[g] = (e[0], e[1])
                vy[idx] = (e[2], e[3])
        else:
            try:
                add_custom_widget(sink, ww)
            except Exception:
                pass
        prev = ww
    return {'g': ext, 'w': vy}


def add_custom_scene(s, name, lay=None):
    lay = lay or (get_custom_layout(name) if name else None)
    if not lay:
        S.group = 'custom:none'
        s.append(new_elem('cu-none', 0, 0, display.width(), display.height(), ['font 2', f'text c {(display.height() - 16) // 2} "No custom layout selected"']))
        return
    sig = json.dumps(lay['widgets'], separators=(',', ':')) if lay['widgets'] else ''
    ws = [w for w in lay['widgets'] if w.get('enabled')]
    S.has_np = any(str(w.get('type')).startswith('np-') for w in ws)    # a screen that shows what is playing: the facts screen may take its place
    own = next((w for w in ws if w['type'].startswith('cd-') and w.get('cdate')), None)
    if own:                                                    # countdown parts without a date of their own follow the layout's first one
        ws = [dict(w, cdate=own['cdate'], ctime=own.get('ctime', ''), cname=w.get('cname') or own.get('cname', ''))
              if w['type'].startswith('cd-') and w['type'] != 'cd-now' and not w.get('cdate') else w for w in ws]
    mq = '|'.join(str(mqtt.topic_value(str(w.get('topic') or ''), str(w.get('key') or ''), str(w.get('fmt') or ''))) for w in ws if w['type'] == 'mqtt-value')
    S.group = f"custom:{name}:{lay['autofit']}:{hash(sig)}:{hash(mq)}"     # a changed MQTT value changes the group: the screen is cleared first
    shift = None
    if lay['autofit']:
        # left/right: spread the groups evenly (equal gaps incl. both edges) in list order.
        # up/down: centre every widget on the display's middle line by its actual ink.
        m = invoke_custom_pass(ws, None, None, True)
        ext = m['g']
        keys = sorted(ext)
        shift = {'g': {}, 'w': {}}
        if keys:
            total = sum(ext[k][1] - ext[k][0] for k in keys)
            gap = max(0.0, (display.width() - total) / (len(keys) + 1))
            pos = gap
            for k in keys:
                shift['g'][k] = int(round(pos - ext[k][0]))
                pos += (ext[k][1] - ext[k][0]) + gap
        for i, (top, bot) in m['w'].items():
            shift['w'][i] = int(math.floor((32 - (bot - top)) / 2 - top + 0.5))
    invoke_custom_pass(ws, shift, s, False)


def add_message_scene(s, c):
    """Each line is its own text widget: its own typeface (built-in Roku font or custom), size, bold, alignment and scrolling."""
    ws = message_widgets(c)
    sig = ';'.join(f"{w['face']}|{w['px']}|{w['bold']}|{w['font']}|{w['align']}|{w['scroll']}|{w['dir']}|{w['y']}" for w in ws)
    S.group = f"message:{c['layout']}:{hash(sig)}"
    invoke_custom_pass(ws, None, s, False)


def message_widgets(c):
    """The message screen's lines as text parts (also what 'copy to Custom' keeps)."""
    rows, rh, n, lf = [0, 16], 16, 2, int(c['font'])
    short = display.height() < 32
    lay = c['layout'] if not short else ('big' if c['layout'] == 'big' else 'two')          # 16 px displays: two 8 px lines, or one 16 px line
    if short:
        rows, rh, n, lf = [0, 8], 8, 2, 1                            # two 8 px lines fit a 16 px display
        if lay == 'big':
            lf = int(c['font']) if FONT_H.get(int(c['font'])) == 16 else 2
    if lay == 'big' and short:
        rows, rh, n = [0], 16, 1
    elif lay == 'big':
        rows, rh, n, lf = [0], 32, 1, 3
    elif lay == 'four':
        rows, rh, n, lf = [0, 8, 16, 24], 8, 4, 1
    ws = []
    for i in range(n):
        txt = str(c['lines'][i])
        if not txt.strip():
            continue
        lo = c['lineOpts'][i]
        face, px, bold, font = '', 14, False, lf
        lface = str(lo['face'])
        if not lface:
            if str(c['face']):
                face, px, bold = str(c['face']), int(c['px']), bool(c['bold'])
        elif re.match(r'^b:(\d+)$', lface):
            font = int(lface[2:])
        else:
            face = lface
            px = int(lo['px']) if int(lo['px']) >= 8 else (int(c['px']) if str(c['face']) else 14)
            bold = bool(lo['bold'])
        if face and not fonts.font_text(face, px, bold, '0', 32):
            face = ''                                           # font not usable: built-in instead
        if font not in FONT_H:
            font = lf
        hh = fonts.font_text(face, px, bold, '0', 32)['h'] if face else FONT_H[font]
        y = rows[i] + max(0, int(math.floor((rh - min(rh, hh)) / 2)))
        al = str(lo['align']) if str(lo['align']) else str(c['align'])
        sc = bool(lo['scroll']) or (i == 0 and bool(c['scroll']))
        ws.append({'id': f'msg{i}', 'type': 'text', 'x': 0, 'y': y, 'w': display.width(), 'h': rh, 'font': font, 'align': al, 'text': txt, 'fmt': '', 'entity': '', 'icon': '',
                   'size': 16, 'attach': True, 'face': face, 'px': px, 'bold': bold, 'scroll': sc,
                   'dir': 'right' if str(lo['dir']) == 'right' else 'left', 'speed': int(c['scrollSpeed']), 'enabled': True})
    return ws
