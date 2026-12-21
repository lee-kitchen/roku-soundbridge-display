"""Now playing screen: classic, wide, big, countdown, sections; plus the typeface variants."""
import display
import json
import os
import math
import time

import fonts
from cells import add_font_cells, cell_w, cells_width, dotnet_fmt
from clock import clock_time_width
from engine import adapt_widgets, add_custom_scene, draw_eq, invoke_custom_pass
from npview import NP_CL_DIGIT, add_np_bar, format_mmss, np_view
from util import COLON_CELL, FONT_ADV, FONT_H, S, format_fit, format_text, new_elem, now


def field_style(field):
    """Effective typeface for a field: its own override, else the Now playing typeface (face '' = built-in)."""
    n = S.cfg['np']
    o = n['ovr'].get(field)
    face = str(n['face'])
    px = int(n['px'])
    bold = bool(n['bold'])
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
    return {'face': face, 'px': max(8, min(30, px)), 'bold': bold, 'field': field}


def eff_layout(n):
    """The layout to draw: the two-line layouts become "Cycling details" when the facts are switched on for them."""
    return str(n['layout'])


def test_np_custom(n):
    if str(n['face']) or str(n['scroll']) in ('artist', 'title', 'both'):
        return True
    return any(str(n['ovr'][k]['face']) and str(n['ovr'][k]['face']) != '@builtin' for k in ('artist', 'title', 'times'))


OV_FONTS = (1, 2, 11, 12, 14)


def ov_font(field):
    """The Roku font chosen for this field on its own (artist, title, times); 0 = follow the main font."""
    try:
        f = int(((S.cfg['np'].get('ovr') or {}).get(field) or {}).get('font') or 0)
    except (TypeError, ValueError):
        return 0
    return f if f in OV_FONTS else 0


def _tf():
    return ov_font('times') or 2


def _nf():
    """The Roku font chosen for the text of the Now Playing screen."""
    f = int(S.cfg['np'].get('font', 2))
    return f if f in (1, 2, 3, 11, 12, 14) else 2


def np_widget(wid, typ, x, y, w, h, sty, align='left', text='', scroll=False, font=None):
    n = S.cfg['np']
    font = (ov_font(sty.get('field', '')) or _nf()) if font is None else font
    return {'id': wid, 'type': typ, 'x': x, 'y': y, 'w': w, 'h': h, 'font': font, 'align': align, 'text': text, 'fmt': '', 'entity': '', 'icon': '', 'size': 16,
            'attach': True, 'face': str(sty['face']), 'px': int(sty['px']), 'bold': bool(sty['bold']), 'scroll': scroll,
            'dir': str(n['scrollDir']), 'speed': int(n['scrollSpeed']), 'enabled': True}


def style_h(sty, font=2):
    font = ov_font(sty.get('field', '')) or font
    if sty['face']:
        r = fonts.font_text(sty['face'], sty['px'], sty['bold'], '0', 32)
        if r:
            return r['h']
    return FONT_H[font]


def time_w(sty, text, font=2):
    font = ov_font(sty.get('field', '')) or font
    if sty['face']:
        return clock_time_width(sty['face'], sty['px'], sty['bold'], text)
    return cells_width(text, FONT_ADV[font], COLON_CELL[font])


def _fl(v):
    return int(math.floor(v))


def _stream():
    """True while something with no length (a radio stream) is playing: the progress bar would never move, so the date is shown instead."""
    v = np_view()
    return bool(v['active']) and v['tot'] <= 0


def _date_text():
    return dotnet_fmt(now(), 'ddd d MMM yyyy')


def _clock_text():
    return dotnet_fmt(now(), 'HH:mm:ss')


def np_custom_widgets(n):
    """The parts of the classic, wide, big, countdown, album, track and cycle layouts, and the key that tells the display when they changed.
    None if the main typeface can't be used (the caller then draws the built-in layout)."""
    lay = eff_layout(n)
    A, T, M = field_style('artist'), field_style('title'), field_style('times')
    for sty in (A, T, M):
        if sty['face'] and not fonts.font_text(sty['face'], sty['px'], sty['bold'], '0', 32):
            return None
    if lay in ('classic', 'wide', 'album', 'track', 'cycle'):
        for sty in (A, T, M):
            sty['px'] = min(sty['px'], 15)
    sa = str(n['scroll']) in ('artist', 'both')
    st = str(n['scroll']) in ('title', 'both')
    sb = sa or st
    ws = []

    def row_y(row, h):
        return max(0, row * 16 + _fl((16 - min(16, h)) / 2))
    hA, hT, hM = style_h(A), style_h(T), style_h(M)
    if lay == 'wide':
        ws.append(np_widget('np-line', 'np-both', 0, row_y(0, hA), display.width(), 16, A, 'center', '', sb))
        tw, rw = time_w(M, '00:00'), time_w(M, '-00:00')
        ws.append(np_widget('np-el', 'np-elapsed', 0, row_y(1, hM), tw, 16, M))
        ws.append(np_widget('np-rem', 'np-remaining', display.width() - rw, row_y(1, hM), rw, 16, M))
        bx = tw + 8
        ws.append(np_widget('np-bar', 'np-bar', bx, 19, display.width() - rw - 8 - bx, 10, M))
    elif lay == 'big':
        F = 2 if A['face'] else 3
        hb = style_h(A, F)
        ws.append(np_widget('np-line', 'np-both', 0, max(0, _fl((27 - hb) / 2)), display.width(), 28, A, 'center', '', sb, F))
        ws.append(np_widget('np-bar', 'np-bar', 0, 28, display.width(), 4, M))
    elif lay == 'countdown':
        B = {'face': M['face'], 'px': min(30, int(round(M['px'] * 1.8))), 'bold': M['bold']}
        FB = 2 if M['face'] else 3
        hB = style_h(B, FB)
        rw = time_w(B, '-0:00', FB)
        ws.append(np_widget('np-a', 'np-artist', 0, row_y(0, hA), 500 - rw, 16, A, 'left', '', sa))
        ws.append(np_widget('np-t', 'np-title', 0, row_y(1, hT), 500 - rw, 16, T, 'left', '', st))
        ws.append(np_widget('np-rem', 'np-remaining', 506 - rw, max(0, _fl((32 - hB) / 2)), rw, 32, B, 'left', '', False, FB))
    else:                                                      # classic and the three with more track details: two lines on the left, elapsed / total and the bar on the right
        first, second = {'album': ('np-title', 'np-detail'), 'track': ('np-trackttl', 'np-artist'), 'cycle': ('np-title', 'np-cycle')}.get(lay, ('np-artist', 'np-title'))
        two = lay in ('album', 'track', 'cycle')
        ws.append(np_widget('np-a', first, 0, row_y(0, hA), 340, 16, A, 'left', '', sb if two else sa))
        ws.append(np_widget('np-t', second, 0, row_y(1, hT), 340, 16, T, 'left', '', sb if two else st))
        tw = time_w(M, '00:00')
        if M['face']:
            q = fonts.font_text(M['face'], M['px'], M['bold'], '/', 32)
            sw = q['w'] if q else 6
        else:
            sw = FONT_ADV[_tf()]
        x2 = 350 + tw + 6
        x3 = x2 + sw + 6
        stm = _stream()
        ws.append(np_widget('np-el', 'np-elapsed', 350, row_y(0, hM), 150 if stm else tw, 16, M, 'center' if stm else 'left'))   # a stream: the clock, centred above the date
        if not stm:
            ws.append(np_widget('np-sl', 'text', x2, row_y(0, hM), sw + 2, 16, M, 'left', '/'))
            ws.append(np_widget('np-to', 'np-total', x3, row_y(0, hM), tw + 2, 16, M))
        ws.append(np_widget('np-bar', 'np-bar', 350, 18, 150 if stm else x3 + tw - 350, 10, M))   # as wide as the whole time block above it (a stream has no bar: the widget shows the date)
    return ws, f"np:face:{'s' if _stream() else ''}:{lay}:{A['face']}:{A['px']}:{T['face']}:{T['px']}:{M['face']}:{M['px']}:{n['scroll']}"


def add_np_custom(s, n):
    """Returns False if the main typeface can't be used (caller falls back to the built-in layout)."""
    r = np_custom_widgets(n)
    if r is None:
        return False
    S.group = r[1]
    invoke_custom_pass(adapt_widgets(r[0]), None, s, False)
    return True


def add_np_sections(s, n):
    sec = n['sections']
    A, T, M = field_style('artist'), field_style('title'), field_style('times')
    for sty in (A, T, M):
        if sty['face'] and not fonts.font_text(sty['face'], sty['px'], sty['bold'], '0', 32):
            sty['face'] = ''
    sa = str(n['scroll']) in ('artist', 'both')
    st = str(n['scroll']) in ('title', 'both')
    ws = []

    def mid(c, h):
        return max(int(c['y']), int(c['y']) + _fl((int(c['h']) - min(int(c['h']), h)) / 2))
    for k, sty, typ, scr in (('artist', A, 'np-artist', sa), ('title', T, 'np-title', st)):
        c = sec[k]
        if not c['enabled']:
            continue
        ws.append(np_widget(f'sec-{k}', typ, int(c['x']), mid(c, style_h(sty)), int(c['w']), int(c['h']), sty, str(c['align']), '', scr))
    c = sec['time']
    if c['enabled']:
        hM = style_h(M)
        bh = max(4, min(10, int(c['h']) - hM - 2)) if c['bar'] else 0
        block_h = hM + (2 + bh if bh else 0)
        y0 = max(int(c['y']), int(c['y']) + _fl((int(c['h']) - min(int(c['h']), block_h)) / 2))
        tw, rw = time_w(M, '00:00'), time_w(M, '-00:00')
        if M['face']:
            q = fonts.font_text(M['face'], M['px'], M['bold'], '/', 32)
            sw = q['w'] if q else 6
        else:
            sw = 8
        bx, bw = int(c['x']), int(c['w'])

        def place(gw):
            al = str(c['align'])
            if al == 'center':
                return bx + max(0, int(round((bw - gw) / 2)))
            if al == 'right':
                return bx + max(0, bw - gw)
            return bx
        mode = str(c['mode'])
        if mode == 'remaining':
            ws.append(np_widget('sec-rem', 'np-remaining', place(rw), y0, rw, hM, M))
        elif mode == 'elapsed':
            ws.append(np_widget('sec-el', 'np-elapsed', place(tw), y0, tw, hM, M))
        elif mode == 'elapsed-remaining':
            ws.append(np_widget('sec-el', 'np-elapsed', bx, y0, tw, hM, M))
            ws.append(np_widget('sec-rem', 'np-remaining', bx + bw - rw, y0, rw, hM, M))
        else:
            gw = tw + 6 + sw + 6 + tw
            x1 = place(gw)
            ws.append(np_widget('sec-el', 'np-elapsed', x1, y0, tw, hM, M))
            if not _stream():
                ws.append(np_widget('sec-sl', 'text', x1 + tw + 6, y0, sw + 2, hM, M, 'left', '/'))
                ws.append(np_widget('sec-to', 'np-total', x1 + tw + 12 + sw, y0, tw + 2, hM, M))
        if bh:
            ws.append(np_widget('sec-bar', 'np-bar', bx, y0 + hM + 2, bw, bh, M))
    S.group = f"np:sections:{n['face']}" + str(hash(json.dumps(sec, sort_keys=True)))
    invoke_custom_pass(ws, None, s, False)


def _add_np_time(s, x, y, font, text, prefix):
    font = _tf() if font == 2 else font                       # 2 = the default time font: the Time field's own Roku font replaces it
    return add_font_cells(s, x, y, font, NP_CL_DIGIT, text, prefix, True, 0)


def add_np_stream(s, n):
    A, T, M = field_style('artist'), field_style('title'), field_style('times')
    for sty in (A, T, M):
        if sty['face'] and not fonts.font_text(sty['face'], sty['px'], sty['bold'], '0', 32):
            sty['face'] = ''
    sa = str(n['scroll']) in ('artist', 'both')
    st = str(n['scroll']) in ('title', 'both')
    mode = n.get('stream', 'time')
    W = display.width()
    two_lines = display.height() >= 32
    rw = 150 if W >= 400 else 90                                # the right-hand block
    lw = W - rw - 10
    ws = []

    def row_y(row, h):
        return max(0, row * 16 + _fl((16 - min(16, h)) / 2))                  # laid out for 32 px; adapt_widgets() scales it down for a 16 px display
    hA, hT, hM = style_h(A), style_h(T), style_h(M)
    lay = str(n.get('layout', 'classic'))
    if lay not in ('wide', 'big', 'countdown'):
        lay = 'classic'
    v = np_view()
    art, ttl = format_text(v['artist']), format_text(v['title'])
    line = f'{art} - {ttl}' if art and ttl else art + ttl
    plain = {'face': '', 'px': 14, 'bold': False}
    extra = []
    icon = None                                                # the station's icon, drawn at the left (the text then starts after it)
    if n.get('stationIcon') and two_lines:
        icons = n.get('stationIcons') or {}                    # the station's name, or the artist field (a preset reports its own name there)
        fn = next((icons[k] for k in (str(v.get('station') or '').strip().lower(), str(v.get('artist') or '').strip().lower()) if k and k in icons), '')
        if fn:
            import images
            ic = images.icon_cmds(fn, 60, 32, 'normal')
            if ic:
                icon = (fn, ic[0], ic[1], ic[2])
    X0 = (icon[2] + 8) if icon else 0
    if lay == 'wide':                                          # one centred "artist - title" line, the date / time centred under it
        ws.append(np_widget('np-l', 'text', X0, row_y(0, hA), W - X0, 16, A, 'center', line, sa or st))
        # the date is one widget (it changes once a day); the time is a 'time' widget, which draws each digit as its own cell,
        # so only the digit that changes is repainted (as in the clock screen)
        fnt = _nf() if _nf() in (2, 11, 12, 14) else 2
        nw = now()
        dstr = {'both': dotnet_fmt(nw, 'ddd d MMM'), 'date': dotnet_fmt(nw, 'ddd d MMM yyyy')}.get(mode, '')
        tstr = dotnet_fmt(nw, 'HH:mm:ss') if mode in ('both', 'time') else ''
        if M['face']:
            r = fonts.font_text(M['face'], M['px'], M['bold'], dstr, 16) if dstr else None
            dw = r['w'] if r else 8 * len(dstr)
            tw = clock_time_width(M['face'], M['px'], M['bold'], tstr) if tstr else 0
        else:
            dw = fonts.text_w(dstr, fnt) if dstr else 0
            tw = cells_width(tstr, cell_w(fnt, NP_CL_DIGIT), COLON_CELL[fnt]) if tstr else 0
        gap = 18 if (dstr and tstr) else 0
        x0 = X0 + max(0, (W - X0 - (dw + gap + tw)) // 2)
        if dstr:
            wd = np_widget('np-dt', 'date', x0, row_y(1, hM), dw + 6, 16, M, 'left', font=fnt)
            wd['fmt'] = 'ddd d MMM yyyy' if mode == 'date' else 'ddd d MMM'
            ws.append(wd)
        if tstr:
            wt = np_widget('np-tm', 'time', x0 + dw + gap, row_y(1, hM), tw + 6, 16, M, 'left', font=fnt)
            wt['fmt'] = 'HH:mm:ss'
            ws.append(wt)
    elif lay == 'big':                                         # one big line, a thin seconds line along the bottom
        ws.append(np_widget('np-l', 'text', X0, 0, W - X0, 28, plain, 'center', line, True, font=3))
        sy = display.height() - 2
        extra.append(lambda: new_elem('np-sec', X0, sy, W - X0, 2, [f'rect {X0} {sy} {max(1, int((W - X0) * (now().second + 1) / 60))} 2']))
    elif lay == 'countdown':                                   # artist / title on the left, the time big on the right, in the chosen Time typeface
        if M['face']:
            B = {'face': M['face'], 'px': min(30, int(round(M['px'] * 1.8))), 'bold': M['bold']}
            bw = clock_time_width(B['face'], B['px'], B['bold'], '00:00:00') + 8
            bfont = 2
        else:
            B, bw, bfont = plain, 110, 3
        cw = bw if mode != 'date' else 0
        ws.append(np_widget('np-a', 'np-artist', X0, row_y(0, hA), W - cw - 14 - X0, 16, A, 'left', '', sa))
        ws.append(np_widget('np-t', 'np-title', X0, row_y(1, hT), W - cw - 14 - X0, 16, T, 'left', '', st))
        if cw:
            w = np_widget('np-c', 'time', W - cw - 4, 0, cw, 32, B, 'right', font=bfont)
            w['fmt'] = 'HH:mm:ss'
            ws.append(w)
        else:
            w = np_widget('np-d', 'date', W - 154, 8, 150, 16, M, 'right')
            w['fmt'] = 'ddd d MMM yyyy'
            ws.append(w)
    else:
        ws.append(np_widget('np-a', 'np-artist', X0, row_y(0, hA), lw - X0, 16, A, 'left', '', sa))
        ws.append(np_widget('np-t', 'np-title', X0, row_y(1, hT), lw - X0, 16, T, 'left', '', st))
    x = W - rw

    def dt(wid, typ, y, fmt):
        w = np_widget(wid, typ, x, y, rw - 4, 16, M, 'right')            # a 4 px margin: the preview's wider glyphs would otherwise be clipped at the edge
        w['fmt'] = fmt
        return w
    if lay != 'classic':
        pass
    elif mode == 'both':
        ws.append(dt('np-d', 'date', row_y(0, hM), 'ddd d MMM'))
        ws.append(dt('np-c', 'time', row_y(1, hM), 'HH:mm:ss'))
    elif mode == 'date':
        ws.append(dt('np-d', 'date', max(0, _fl((32 - hM) / 2)), 'ddd d MMM yyyy'))
    else:
        ws.append(dt('np-c', 'time', max(0, _fl((32 - hM) / 2)), 'HH:mm:ss'))
    if icon:
        iw, ih = icon[2], icon[3]
        oy = max(0, (display.height() - ih) // 2)
        cm = []
        for c in icon[1]:
            _, a, b, w2, h2 = c.split()
            cm.append(f'rect {a} {int(b) + oy} {w2} {h2}')
        s.append(new_elem('np-ic', 0, oy, iw, ih, cm))
    S.group = f"np:stream:{lay}:{icon[0] if icon else ''}:{mode}:{A['face']}:{A['px']}:{T['face']}:{T['px']}:{M['face']}:{M['px']}:{n['scroll']}"
    invoke_custom_pass(adapt_widgets(ws), None, s, False)
    for f in extra:
        s.append(f())


def np_two_lines(v, lay, art, ttl):
    """The two text lines of the layouts that show more than artist and title."""
    alb, trk = str(v.get('album') or ''), str(v.get('track') or '')
    if lay == 'album':
        return ttl, ' - '.join(p for p in (art, alb if v.get('fact_is_artist', True) else '') if p)
    if lay == 'track':
        return (trk + '. ' if trk else '') + ttl, art
    if lay == 'cycle':
        import trackinfo
        return ttl, trackinfo.current_text(v)
    return art, ttl


COOL_LAYOUTS = ('art', 'eq', 'segments')
_cover = {'url': None, 'art': None}


def _np_cover(v):
    """(rect commands, w, h) of the picture to show beside the text: the cover of a song from this app's own media server, else the station icon, else None."""
    if getattr(S, 'sample_art', False) or str(S.cfg['np'].get('source')) == 'simulated':      # a picture on the screens page / the editor, or a simulated track: show a station logo (BBC Radio 2) so the layout has something in the picture slot
        import images
        npc = S.cfg['np']
        if images.music_file(images.music_name(npc.get('artist'), npc.get('album'), npc.get('title'))):          # a simulated track with a cover picture of its own (the Demo's)
            art = images.music_cover(npc.get('artist'), npc.get('album'), npc.get('title'), 'sim', lambda: None)[0]
            if art:
                return art
        ic = images.icon_cmds('radio - BBC Radio 2.png', 60, 32, 'normal')
        if ic:
            return ic
    fl = S.np.get('fields') or {}
    url = str(fl.get('resource[0] url') or '')
    import lyrion
    if url and ('/f/' in url or lyrion.is_song(url)):
        import images
        nm = images.music_name(fl.get('artist'), fl.get('album'), fl.get('title'))
        pf = images.music_file(nm)
        mt = 0.0
        try:
            mt = os.path.getmtime(pf) if pf else 0.0
        except OSError:
            pass
        if _cover['url'] != (url, mt):                                         # a new song, or its picture in sprites/music was changed or added by hand
            _cover['url'] = (url, mt)
            art = None
            try:
                import upnp
                art = images.music_cover(fl.get('artist'), fl.get('album'), fl.get('title'), url, lambda: upnp.cover_bytes(url))[0]
            except Exception:
                art = None
            _cover['art'] = art
        if _cover['art']:
            return _cover['art']
        if lyrion.is_song(url):                                                 # no cover from Lyrion: a disc instead of a station logo
            return lyrion.lms_logo(32) if S.np.get('lms') else lyrion.logo(32)
    if S.np.get('lms'):                                                         # Lyrion's own radio stream or a track with no usable address: the LMS mark
        return lyrion.lms_logo(32)
    return _station_logo(v)


def _station_logo(v):
    """The picture of the station that is playing: the one chosen for it on the Now playing page, else a picture in the images folder named for it ("radio - <station>.png")."""
    import images
    names = [x for x in (str(v.get('station') or '').strip(), str(v.get('artist') or '').strip(), str(v.get('title') or '').strip()) if x]
    icons = S.cfg['np'].get('stationIcons') or {}
    fn = next((icons[k.lower()] for k in names if k.lower() in icons), '')
    if not fn:
        try:
            have = {f.lower(): f for f in os.listdir(images.IMG_DIR)}
        except OSError:
            have = {}
        have.update({k.lower(): k for k in images.radio_files() if k.lower() not in have})
        fn = next((have['radio - ' + k.lower() + '.png'] for k in names if 'radio - ' + k.lower() + '.png' in have), '')
    return images.icon_cmds(fn, 60, 32, 'normal') if fn else None


def station_icon_file(name):
    """The picture file for a station name, found as the display finds it (the Remote's radio list shows it), or ''."""
    import images
    k = str(name or '').strip().lower()
    if not k:
        return ''
    fn = (S.cfg['np'].get('stationIcons') or {}).get(k, '')
    if not fn:
        try:
            have = {f.lower(): f for f in os.listdir(images.IMG_DIR)}
        except OSError:
            have = {}
        have.update({x.lower(): x for x in images.radio_files() if x.lower() not in have})
        fn = have.get('radio - ' + k + '.png', '')
    p = images.image_path(fn) if fn else ''
    return p if p and os.path.isfile(p) else ''


def _np_styles():
    """Artist, title and time typefaces; one the Roku can't draw falls back to the built-in font."""
    st = [field_style('artist'), field_style('title'), field_style('times')]
    for sty in st:
        if sty['face'] and not fonts.font_text(sty['face'], sty['px'], sty['bold'], '0', 32):
            sty['face'] = ''
        sty['px'] = min(sty['px'], 15)
    return st


def _row_y(row, h):
    return max(0, row * 16 + _fl((16 - min(16, h)) / 2))


def _np_time_widgets(ws, M, x0=350, stm=False, paused=False):
    """Elapsed / total with the bar under it, as parts (a stream: the clock centred above the date)."""
    hM = style_h(M)
    tw = time_w(M, '00:00')
    q = fonts.font_text(M['face'], M['px'], M['bold'], '/', 32) if M['face'] else None
    sw = q['w'] if q else (6 if M['face'] else FONT_ADV[_tf()])
    x2 = x0 + tw + 6
    x3 = x2 + sw + 6
    ws.append(np_widget('np-el', 'np-elapsed', x0, _row_y(0, hM), 150 if stm else tw, 16, M, 'center' if stm else 'left'))   # a stream: the clock, centred above the date
    if not stm:
        ws.append(np_widget('np-sl', 'text', x2, _row_y(0, hM), sw + 2, 16, M, 'left', '/'))
        ws.append(np_widget('np-to', 'np-total', x3, _row_y(0, hM), tw + 2, 16, M))
    ws.append(np_widget('np-bar', 'np-bar', x0, 18, 150 if stm else x3 + tw - x0, 10, M))    # as wide as the whole time block above it (a stream: the date)
    if paused:
        ws.append(np_widget('np-ps', 'text', x3 + tw + 10, _row_y(0, hM), 24, 16, M, 'left', '||'))


def np_template_widgets(n):
    """The parts of a Now playing layout, for 'make an arranged copy'. None if the layout is not one that can be split into parts."""
    lay = str(n['layout'])
    if lay in ('classic', 'wide', 'big', 'countdown', 'album', 'track', 'cycle'):
        r = np_custom_widgets(n)
        return r[0] if r else None
    A, T, M = _np_styles()
    W = display.width()
    ws = []
    if lay in ('eq', 'art'):
        if lay == 'eq':
            ws.append(np_widget('np-eq', 'np-eq', 0, 0, 72, 32, A))
            x0 = 84
        else:
            ws.append(np_widget('np-art', 'np-art', 0, 0, 44, 32, A))
            x0 = 52
        ws.append(np_widget('np-a', 'np-title', x0, _row_y(0, style_h(A)), 350 - x0 - 8, 16, A, 'left', '', True))
        ws.append(np_widget('np-t', 'np-detail', x0, _row_y(1, style_h(T)), 350 - x0 - 8, 16, T, 'left', '', True))
        _np_time_widgets(ws, M, 350)
    elif lay == 'segments':                                    # the segment ladder is drawn specially: the parts version uses the ordinary bar
        hM = style_h(M)
        tw, rw = time_w(M, '00:00'), time_w(M, '-00:00')
        ws.append(np_widget('np-l', 'np-both', 0, _row_y(0, style_h(A)), W, 16, A, 'center', '', True))
        ws.append(np_widget('np-el', 'np-elapsed', 0, _row_y(1, hM), tw, 16, M))
        ws.append(np_widget('np-rem', 'np-remaining', W - rw, _row_y(1, hM), rw, 16, M))
        ws.append(np_widget('np-bar', 'np-bar', tw + 8, 19, W - rw - 8 - (tw + 8), 10, M))
    else:
        return None
    return ws


def _np_clock_date(s, x0, w):
    """Built-in font: the current time with the date centred under it, in a block w wide starting at x0."""
    ct = _clock_text()
    tf = _tf()
    cx = x0 + max(0, (w - cells_width(ct, cell_w(tf, NP_CL_DIGIT), COLON_CELL[tf])) // 2)
    _add_np_time(s, cx, 0, 2, ct, 'el')
    ds = _date_text()
    dx = x0 + max(0, (w - fonts.text_w(ds, tf)) // 2)
    s.append(new_elem('dt', dx, 16, w - (dx - x0), 16, [f'font {tf}', f'text {dx} 16 "{ds}"']))


def _np_time_block(s, ws, v, frac, M, x0=350):
    """Elapsed / total with the progress bar under it (the classic right-hand block), starting at x0, in the Time typeface."""
    if M['face']:                                              # a chosen typeface: the same widgets as the typeface variant of the classic layout
        _np_time_widgets(ws, M, x0, v['tot'] <= 0, v['paused'])
        return
    if v['tot'] <= 0:                                          # a stream has no length: the clock with the date centred under it, instead of elapsed / total and the bar
        _np_clock_date(s, x0, 150)
        return
    tf = _tf()
    ad = FONT_ADV[tf]
    x = _add_np_time(s, x0, 0, 2, format_mmss(v['el'], True), 'el')
    s.append(new_elem('sl', x + ad, 0, ad, 16, [f'font {tf}', f'text {x + ad} 0 "/"']))
    end = _add_np_time(s, x + 3 * ad, 0, 2, format_mmss(v['tot'], True), 'tt')
    bw = end - x0                                              # the bar is as wide as the whole time block above it
    add_np_bar(s, x0, 18, bw, 10, [f'framerect {x0} 18 {bw} 10'], x0, 18, bw, 10, frac)
    if v['paused']:
        s.append(new_elem('pause', end + 10, 0, 24, 16, [f'font {tf}', f'text {end + 10} 0 "||"']))


_cover16 = {'url': None, 'art': None}


def _np_cover16(v):
    """The picture for a 16 px display: (rect commands, w, h) of the song's cover or the station logo, at most 16 x 16 (logos 30 x 16)."""
    import images
    if getattr(S, 'sample_art', False) or str(S.cfg['np'].get('source')) == 'simulated':
        npc = S.cfg['np']
        if images.music_file(images.music_name(npc.get('artist'), npc.get('album'), npc.get('title'))):         # a simulated track with a cover picture of its own (the Demo's)
            art = images.music_cover(npc.get('artist'), npc.get('album'), npc.get('title'), 'sim16', lambda: None, 16, 200)[0]
            if art:
                return art
        ic = images.icon_cmds('radio - BBC Radio 2.png', 30, 16, 'normal')
        if ic:
            return ic
    url = str((S.np.get('fields') or {}).get('resource[0] url') or '')
    import lyrion
    if url and ('/f/' in url or lyrion.is_song(url)):
        fl16 = S.np.get('fields') or {}
        pf = images.music_file(images.music_name(fl16.get('artist'), fl16.get('album'), fl16.get('title')))
        try:
            mt16 = os.path.getmtime(pf) if pf else 0.0
        except OSError:
            mt16 = 0.0
        if _cover16['url'] != (url, mt16):
            _cover16['url'] = (url, mt16)
            try:
                import upnp
                _cover16['art'] = images.music_cover(fl16.get('artist'), fl16.get('album'), fl16.get('title'), url + '#16', lambda: upnp.cover_bytes(url), 16, 200)[0]
            except Exception:
                _cover16['art'] = None
        if _cover16['art']:
            return _cover16['art']
        if lyrion.is_song(url):
            return lyrion.lms_logo(16) if S.np.get('lms') else lyrion.logo(16)
    if S.np.get('lms'):
        return lyrion.lms_logo(16)
    names = [x for x in (str(v.get('station') or '').strip(), str(v.get('artist') or '').strip(), str(v.get('title') or '').strip()) if x]
    icons = S.cfg['np'].get('stationIcons') or {}
    fn = next((icons[k.lower()] for k in names if k.lower() in icons), '')
    return images.icon_cmds(fn, 30, 16, 'normal') if fn else None


def add_np_cool_compact(s, n, lay, v):
    """The art, equaliser and segment layouts on a 16 px display: the compact classic layout with the picture, equaliser or segmented bar added. False if it cannot be drawn."""
    r = np_custom_widgets(dict(n, layout='classic'))
    if r is None:
        return False
    ws = adapt_widgets(r[0])
    frac = min(1.0, float(v['el']) / v['tot']) if v['tot'] > 0 else 0.0
    x0 = 0
    key = r[1] + ':cool:' + lay
    if lay == 'eq':
        x0 = 36 + 6
        draw_eq(s, 'eq', 0, 0, 36, 16, v['active'] and not v['paused'])
    elif lay == 'art':
        art = _np_cover16(v)
        if art:
            oy = max(0, (16 - art[2]) // 2)
            s.append(new_elem('np-art', 0, 0, art[1], 16, [f'rect {int(c.split()[1])} {int(c.split()[2]) + oy} {c.split()[3]} {c.split()[4]}' for c in art[0]]))
            x0 = art[1] + 6
            key += ':' + str(art[1]) + str(_cover16['url'] if art else '')
    if x0:
        for w in ws:                                                   # the two text lines start after the picture
            if str(w.get('type')) in ('np-artist', 'np-title', 'np-both', 'text') and int(w['x']) < 4:
                w['x'] = x0
                w['w'] = max(20, int(w['w']) - x0)
        txt = sorted((w for w in ws if str(w.get('type')) in ('np-artist', 'np-title') and int(w['x']) == x0), key=lambda w: w['y'])
        if len(txt) == 2:                                              # the cool layouts show the title, then the album and artist
            txt[0]['type'], txt[1]['type'] = 'np-title', 'np-detail'
    if lay == 'segments':
        for w in ws:
            if str(w.get('type')) == 'np-bar':
                ws.remove(w)
                nb = max(1, int(w['w']) // 4)
                lit = int(round(nb * frac)) if v['tot'] > 0 else 0
                for i in range(nb):
                    bx = int(w['x']) + i * 4
                    s.append(new_elem(f'sg{i}', bx, int(w['y']), 3, int(w['h']), [f'rect {bx} {int(w["y"])} 3 {int(w["h"])}'] if i < lit else [f'rect {bx} {int(w["y"]) + int(w["h"]) - 1} 3 1']))
                key += f':{nb}'
                break
    S.group = key + (':p' if v['paused'] else '')
    invoke_custom_pass(ws, None, s, False)
    return True


def add_np_cool(s, n, lay, v):
    """The showpiece layouts: cover art, a bouncing equaliser, a segmented progress ladder."""
    W = display.width()
    A, T, M = _np_styles()
    sty_key = f"{A['face']}:{A['px']}:{T['face']}:{T['px']}:{M['face']}:{M['px']}:{M['bold']}"
    frac = min(1.0, float(v['el']) / v['tot']) if v['tot'] > 0 else 0.0
    ws = []
    art = _np_cover(v) if lay == 'art' else None
    x0 = 0
    if lay == 'segments':
        ws.append(np_widget('np-l', 'np-both', 0, _row_y(0, style_h(A)), W, 16, A, 'center', '', True))
        rt = '-' + format_mmss(max(0, v['tot'] - v['el']))
        if M['face']:
            hM = style_h(M)
            stm = v['tot'] <= 0                                # a stream: the clock replaces the elapsed time, and there is no remaining time
            ex, rw = time_w(M, '00:00:00' if stm else '00:00'), time_w(M, '-00:00')
            ws.append(np_widget('np-el', 'np-elapsed', 0, _row_y(1, hM), ex, 16, M))
            ws.append(np_widget('np-rem', 'np-remaining', W - rw, _row_y(1, hM), rw, 16, M))
        else:
            ex = _add_np_time(s, 0, 16, 2, _clock_text() if v['tot'] <= 0 else format_mmss(v['el'], True), 'el')
            rw = cells_width(rt, FONT_ADV[_tf()], COLON_CELL[_tf()])
            if v['tot'] > 0:
                _add_np_time(s, W - rw, 16, 2, rt, 'rem')
        bx0, bx1 = ex + 8, W - rw - 8
        n_blk = max(1, (bx1 - bx0) // 6)
        lit = int(round(n_blk * frac))
        if v['tot'] <= 0:                                      # a stream: no progress to show, the date goes where the ladder would be
            n_blk = 0
            bx1 = W - 8
            dw = ex + 8 + (bx1 - bx0 - 140) // 2
            ws.append(np_widget('np-dt', 'date', max(bx0, dw), _row_y(1, 16), 150, 16, M, 'left', font=None))
            ws[-1]['fmt'] = 'ddd d MMM yyyy'
        for i in range(n_blk):
            bx = bx0 + i * 6
            s.append(new_elem(f'sg{i}', bx, 19, 5, 10, [f'rect {bx} 19 5 10'] if i < lit else [f'rect {bx} 27 5 2']))
        S.group = f'np:cool:segments:{n_blk}:{sty_key}'
    elif lay == 'eq':
        nb, bw = 12, 5
        x0 = nb * 6 + 12
        active = v['active'] and not v['paused']
        draw_eq(s, 'eq', 0, 0, nb * 6, 32, active)
        ws.append(np_widget('np-a', 'np-title', x0, _row_y(0, style_h(A)), 350 - x0 - 8, 16, A, 'left', '', True))
        ws.append(np_widget('np-t', 'np-detail', x0, _row_y(1, style_h(T)), 350 - x0 - 8, 16, T, 'left', '', True))
        _np_time_block(s, ws, v, frac, M)
        S.group = 'np:cool:eq:' + sty_key + (':p' if v['paused'] else '')
    else:                                                                # art
        if art:
            ax = art[1]
            oy = max(0, (32 - art[2]) // 2)
            s.append(new_elem('np-art', 0, 0, ax, 32, [f'rect {int(c.split()[1])} {int(c.split()[2]) + oy} {c.split()[3]} {c.split()[4]}' for c in art[0]]))
            x0 = ax + 8
        ws.append(np_widget('np-a', 'np-title', x0, _row_y(0, style_h(A)), 350 - x0 - 8, 16, A, 'left', '', True))
        ws.append(np_widget('np-t', 'np-detail', x0, _row_y(1, style_h(T)), 350 - x0 - 8, 16, T, 'left', '', True))
        _np_time_block(s, ws, v, frac, M)
        S.group = f"np:cool:art:{x0}:{_cover['url'] if art else ''}:{sty_key}" + (':p' if v['paused'] else '')
    if ws:
        invoke_custom_pass(ws, None, s, False)


IDLE_HOOK = [None]                                              # set by screens.py: draws the Screen chosen for "nothing is playing"


def add_fact_screen(s, label, text):
    """A fact on a screen of its own. A 32 px display: the name of the fact on the first line, the fact on the second; a 16 px display: one line, with the name in front.
    A fact too wide for the line scrolls once, then the next fact (or the normal screen) takes over."""
    import trackinfo
    W, H = display.width(), display.height()
    S.group = 'np:fact'
    name = trackinfo.LABELS.get(label.split(' ')[0], label)
    clean = format_text(trackinfo.plain(text))
    two = H >= 32
    line = clean if (two or label.split(' ')[0] in trackinfo.SELF) else f'{name}: {clean}'
    bw = W - 8
    rows = [(0, name, False), (16, clean, True)] if two else [(0, line, True)]
    for y, string, long in rows:
        wid = 'fact' + str(y)
        if long:
            trackinfo.note_box(string, bw, fonts.text_w(string, 2) > bw)
            ow = (lambda t=string: trackinfo.note_wrap(t))
            if fonts.add_native_scroll(s, wid, 4, y, bw, 16, 2, string, int(n_speed()), str(S.cfg['np'].get('scrollDir', 'left')), ow, True):
                continue
        shown = format_text(fonts.format_fit_px(string, 2, bw))
        x = 4 if two and not long else max(4, (W - fonts.text_w(shown, 2)) // 2) if not long else 4
        s.append(new_elem(wid, x, y, bw, 16, ['font 2', f'text {x} {y} "{shown}"']))


def n_speed():
    try:
        return max(5, int(S.cfg['np'].get('scrollSpeed', 30)))
    except Exception:
        return 30


def add_now_playing_scene(s):
    _add_now_playing_scene(s)
    v = np_view()
    if v['active'] and S.group != 'np:fact':
        import npicons
        npicons.add_np_icons(s, v)


def _add_now_playing_scene(s):
    v = np_view()
    n = S.cfg['np']
    if not v['active']:                                        # nothing is playing: show the Screen chosen for that (the clock unless you pick another)
        if IDLE_HOOK[0]:
            IDLE_HOOK[0](s)
            return
        S.group = 'np:idle'
        s.append(new_elem('idle', 0, 0, display.width(), display.height(), ['font 2', f'text c {(display.height() - 16) // 2} "Nothing playing"']))
        return
    if (n.get('stream', 'normal') != 'normal' and n['source'] == 'device' and v['tot'] <= 0
            and str(n['layout']) in ('classic', 'wide', 'big', 'countdown')):   # the other layouts draw streams themselves
        add_np_stream(s, n)                                    # a radio stream has no length: show the date and/or time instead of progress
        return
    if str(n['layout']).startswith('design:'):                           # one of your own layouts from the Now playing designer
        nm = str(n['layout'])[7:]
        add_custom_scene(s, 'np:' + nm, next((d for d in (n.get('designs') or []) if d['name'] == nm), None))
        return
    if n['layout'] in COOL_LAYOUTS and display.height() >= 32 and display.width() >= 400:
        add_np_cool(s, n, n['layout'], v)
        return
    if n['layout'] in COOL_LAYOUTS and display.height() < 32 and add_np_cool_compact(s, n, n['layout'], v):
        return
    if n['layout'] == 'sections':
        add_np_sections(s, n)
        return
    if test_np_custom(n) and add_np_custom(s, n):
        return
    S.group = f"np:{eff_layout(n)}" + (':stream' if v['tot'] <= 0 else '')
    frac = min(1.0, float(v['el']) / v['tot']) if v['tot'] > 0 else 0.0
    rem = max(0, v['tot'] - v['el'])
    art = format_text(v['artist'])
    ttl = format_text(v['title'])
    lay = eff_layout(n)
    if display.height() < 32 and lay in ('wide', 'big', 'countdown'):          # a 16 px display: the same three layouts, with 8 px text where two rows are needed
        W = display.width()
        line = f'{art} - {ttl}' if art and ttl else art + ttl
        if lay == 'wide':
            s.append(new_elem('line', 0, 0, W, 8, ['font 1', f'text c 0 "{format_text(format_fit(line, W // 6 - 1))}"']))
            ex = _add_np_time(s, 0, 8, 1, _clock_text() if v['tot'] <= 0 else format_mmss(v['el'], True), 'el')
            if v['tot'] <= 0:
                dstr = _date_text()
                dx = ex + max(6, (W - ex - fonts.text_w(dstr, 1)) // 2)
                s.append(new_elem('dt', dx, 8, W - dx, 8, ['font 1', f'text {dx} 8 "{dstr}"']))
                return
            rt = '-' + format_mmss(rem)
            rx = W - cells_width(rt, 6, 4)
            _add_np_time(s, rx, 8, 1, rt, 'rem')
            bx, bw = ex + 6, rx - ex - 12
            add_np_bar(s, bx, 9, bw, 7, [f'framerect {bx} 9 {bw} 7'], bx, 9, bw, 7, frac)
        elif lay == 'big':
            s.append(new_elem('line', 0, 0, W, 14, ['font 2', f'text c 0 "{format_text(format_fit(line, W // 8 - 1))}"']))
            add_np_bar(s, 0, 14, W, 2, [f'rect 0 15 {W} 1'], 0, 14, W, 2, frac)
        else:
            rt = '-' + format_mmss(rem)
            rw = cells_width(rt, 8, 5)
            tw = max(20, W - rw - 8)
            s.append(new_elem('artist', 0, 0, tw, 8, ['font 1', f'text 0 0 "{format_text(format_fit(art, tw // 6))}"']))
            s.append(new_elem('title', 0, 8, tw, 8, ['font 1', f'text 0 8 "{format_text(format_fit(ttl, tw // 6))}"']))
            _add_np_time(s, W - 2 - rw, 0, 2, rt, 'rem')
    elif lay == 'wide':                                        # "Artist - Title" centred, elapsed | long bar | remaining
        line = f'{art} - {ttl}' if art and ttl else art + ttl
        s.append(new_elem('line', 0, 0, display.width(), 16, [f'font {ov_font("artist") or _nf()}', f'text c 0 "{format_text(format_fit(line, min(62, display.width() // 8 - 1)))}"']))
        ex = _add_np_time(s, 0, 16, 2, _clock_text() if v['tot'] <= 0 else format_mmss(v['el'], True), 'el')
        if v['tot'] <= 0:                                      # a stream: the date in place of the remaining time and the bar
            dstr = _date_text()
            dx = ex + max(8, (display.width() - ex - fonts.text_w(dstr, 2)) // 2)
            s.append(new_elem('dt', dx, 16, display.width() - dx, 16, ['font 2', f'text {dx} 16 "{dstr}"']))
            return
        rt = '-' + format_mmss(rem)
        _add_np_time(s, display.width() - cells_width(rt, FONT_ADV[_tf()], COLON_CELL[_tf()]), 16, 2, rt, 'rem')
        bw = min(408, display.width() - cells_width(rt, FONT_ADV[_tf()], COLON_CELL[_tf()]) - ex - 16)      # on a narrower display the bar fits between the two times
        bx = 48 if display.width() >= 512 else ex + 6
        add_np_bar(s, bx, 19, bw, 10, [f'framerect {bx} 19 {bw} 10'], bx, 19, bw, 10, frac)
    elif lay == 'big':                                         # one big line, thin progress line along the bottom
        line = f'{art} - {ttl}' if art and ttl else art + ttl
        s.append(new_elem('line', 0, 0, display.width(), 28, ['font 3', f'text c 0 "{format_text(format_fit(line, min(35, display.width() // 14 - 1)))}"']))
        add_np_bar(s, 0, 29, display.width(), 3, [f'rect 0 31 {display.width()} 1'], 0, 29, display.width(), 3, frac)
    elif lay == 'countdown':                                   # artist/title left, big remaining-time countdown right
        rt = '-' + format_mmss(rem)
        W = display.width()
        tw = 410 if W >= 512 else max(40, W - cells_width(rt, 14, 8) - 12)
        s.append(new_elem('artist', 0, 0, tw, 16, [f'font {ov_font("artist") or _nf()}', f'text 0 0 "{format_text(format_fit(art, 50 if W >= 512 else tw // 8))}"']))
        s.append(new_elem('title', 0, 16, tw, 16, [f'font {ov_font("title") or _nf()}', f'text 0 16 "{format_text(format_fit(ttl, 50 if W >= 512 else tw // 8))}"']))
        _add_np_time(s, W - 6 - cells_width(rt, 14, 8), 0, 3, rt, 'rem')
    else:                                                      # classic, and the layouts with more track details (the same right-hand block: elapsed / total and the bar)
        l1, l2 = np_two_lines(v, lay, art, ttl)
        tf = _tf()
        ad = FONT_ADV[tf]
        W = display.width()
        if W >= 512:
            bx0, tw = 350, 340
        else:                                                  # a narrower display: the time block sits against the right edge
            bx0 = W - (cells_width(format_mmss(v['tot'], True), ad, COLON_CELL[tf]) * 2 + 3 * ad) - 4 if v['tot'] > 0 else W - 156
            tw = max(40, bx0 - 8)
        s.append(new_elem('artist', 0, 0, tw, 16, [f'font {ov_font("artist") or _nf()}', f'text 0 0 "{format_text(format_fit(l1, 42 if W >= 512 else tw // 8))}"']))
        s.append(new_elem('title', 0, 16, tw, 16, [f'font {ov_font("title") or _nf()}', f'text 0 16 "{format_text(format_fit(l2, 42 if W >= 512 else tw // 8))}"']))
        if v['tot'] <= 0:                                      # a stream: the clock with the date centred under it, instead of elapsed / total and the bar
            _np_clock_date(s, bx0, 150)
            return
        x = _add_np_time(s, bx0, 0, 2, format_mmss(v['el'], True), 'el')
        s.append(new_elem('sl', x + ad, 0, ad, 16, [f'font {tf}', f'text {x + ad} 0 "/"']))
        end = _add_np_time(s, x + 3 * ad, 0, 2, format_mmss(v['tot'], True), 'tt')
        bw = end - bx0                                         # the bar is as wide as the whole time block above it
        add_np_bar(s, bx0, 18, bw, 10, [f'framerect {bx0} 18 {bw} 10'], bx0, 18, bw, 10, frac)
        if v['paused']:
            s.append(new_elem('pause', end + 10, 0, 24, 16, [f'font {tf}', f'text {end + 10} 0 "||"']))
