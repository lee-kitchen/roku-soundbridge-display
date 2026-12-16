"""Custom fonts (Pillow), the Roku's built-in font metrics, and the two scrolling-text engines."""
import json
import math
import os
import sys
import threading
import time

from PIL import Image, ImageDraw, ImageFont

from util import APP, DATA, FONT_ADV, new_elem

FONT_DIR = os.path.join(DATA, 'fonts')
_lock = threading.RLock()
_family = {}                  # family name -> {'regular': path, 'bold': path}
_files = []                   # [{name, file, bold}] for the project's fonts folder
_project_names = set()
_scanned = False
_font_cache = {}              # (path, px) -> ImageFont
_text_cache = {}


# ------------------------------------------------------------ finding fonts
def _system_dirs():
    if sys.platform.startswith('win'):
        return [os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts'), os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Microsoft', 'Windows', 'Fonts')]
    if sys.platform == 'darwin':
        return ['/System/Library/Fonts', '/Library/Fonts', os.path.expanduser('~/Library/Fonts')]
    return ['/usr/share/fonts', '/usr/local/share/fonts', os.path.expanduser('~/.fonts'), os.path.expanduser('~/.local/share/fonts')]


def _scan_dir(d, project):
    """Yields (family, style, (path, index), filename). .ttc collections contribute one entry per face."""
    found = []
    for base, _dirs, names in os.walk(d):
        for fn in names:
            low = fn.lower()
            if not low.endswith(('.ttf', '.otf', '.ttc')):
                continue
            p = os.path.join(base, fn)
            for idx in range(0, 32 if low.endswith('.ttc') else 1):
                try:
                    fam, style = ImageFont.truetype(p, 12, index=idx).getname()
                except Exception:
                    break
                found.append((fam, style, (p, idx), fn))
        if project:
            break
    return found


_PLAIN = ('regular', 'normal', 'book', 'roman', '')


def _add_family(fam, style, ref):
    """Register a face. GDI-style family names are also registered: 'Chakra Petch' + style 'Light' is also the family 'Chakra Petch Light'."""
    s = (style or '').lower()
    italic = 'italic' in s or 'oblique' in s
    names = [fam]
    if s not in _PLAIN and s not in ('bold',) and not italic:
        names.append(f'{fam} {style}')
    for nm in names:
        e = _family.setdefault(nm, {})
        if nm == fam:
            if s == 'bold' or (s.endswith('bold') and not italic and 'semi' not in s and 'extra' not in s and 'demi' not in s):
                e.setdefault('bold', ref)
            elif s in _PLAIN:
                e['regular'] = ref
            else:
                e.setdefault('other', ref)
        else:
            e['regular'] = ref


def init_fonts(force=False):
    global _scanned, _files
    with _lock:
        if _scanned and not force:
            return
        _family.clear(); _font_cache.clear(); _text_cache.clear(); _files = []
        _project_names.clear()
        if os.path.isdir(FONT_DIR):
            for fam, style, p, fn in _scan_dir(FONT_DIR, True):
                _files.append({'name': fam, 'file': fn, 'bold': 'bold' in os.path.splitext(fn)[0].lower()})
                _project_names.add(fam)
                _add_family(fam, style, p)
        for d in _system_dirs():
            if os.path.isdir(d):
                for fam, style, p, fn in _scan_dir(d, False):
                    _add_family(fam, style, p)
        _scanned = True


def font_names():
    init_fonts()
    fd = os.path.normcase(os.path.abspath(FONT_DIR))
    proj = sorted(n for n, refs in _family.items() if any(os.path.normcase(os.path.abspath(r[0])).startswith(fd) for r in refs.values()))
    return {'files': proj, 'installed': sorted(_family), 'fileMap': list(_files)}


def _load(ref, px):
    path, idx = ref
    k = (path, idx, px)
    f = _font_cache.get(k)
    if f is None:
        f = ImageFont.truetype(path, px, index=idx)
        _font_cache[k] = f
    return f


# ------------------------------------------------------------ rasterising text
def _render(path, px, synth_bold, text, max_h, threshold=110):
    f = _load(path, px)
    asc, desc = f.getmetrics()
    w = int(math.ceil(f.getlength(text))) + 1 + (1 if synth_bold else 0)
    h = asc + desc
    width = max(1, min(w, 2048)); height = max(1, min(h, max(1, max_h)))
    img = Image.new('L', (width, height), 0)
    d = ImageDraw.Draw(img)
    d.text((0, 0), text, font=f, fill=255)
    if synth_bold:
        d.text((1, 0), text, font=f, fill=255)
    pix = img.load()
    res = []
    open_runs = {}
    for y in range(height):
        nxt = {}
        x = 0
        while x < width:
            if pix[x, y] < threshold:
                x += 1
                continue
            x0 = x
            while x < width and pix[x, y] >= threshold:
                x += 1
            key = (x0, x - x0)
            idx = open_runs.get(key)
            if idx is not None:
                res[idx + 3] += 1
            else:
                idx = len(res)
                res.extend([x0, y, x - x0, 1])
            nxt[key] = idx
        open_runs = nxt
    return {'w': width, 'h': height, 'rects': res}


def font_text(face, px, bold, text, max_h=32):
    """Cached {w, h, rects(flat x,y,w,h)} for text in a font at px (em size); None if the font is unavailable."""
    if text == '':
        return None
    key = (face, px, bool(bold), max_h, text)
    with _lock:
        if key in _text_cache:
            return _text_cache[key]
    init_fonts()
    fam = _family.get(face)
    res = None
    if fam:
        synth = False
        if bold and fam.get('bold'):
            path = fam['bold']
        else:
            path = fam.get('regular') or fam.get('bold') or fam.get('other')
            synth = bool(bold and path and not fam.get('bold'))
        if path:
            try:
                res = _render(path, px, synth, text, max(1, max_h))
            except Exception:
                res = None
    with _lock:
        if len(_text_cache) > 2000:
            _text_cache.clear()
        _text_cache[key] = res
    return res


def font_text_fit(face, px, bold, text, max_w, max_h):
    s2 = text
    r = font_text(face, px, bold, s2, max_h)
    k = 0
    while r and k < 6 and r['w'] > max_w and len(s2) > 2:
        n = max(1, int(math.floor(len(s2) * max_w / r['w'])) - 1)
        s2 = s2[:n] + '~'
        r = font_text(face, px, bold, s2, max_h)
        k += 1
    return r


def font_cmds(r, x, y):
    a = r['rects']
    return [f'rect {x + a[i]} {y + a[i + 1]} {a[i + 2]} {a[i + 3]}' for i in range(0, len(a), 4)]


# ------------------------------------------------------------ the Roku's own fonts (measured on the device)
_metrics = None


def font_metrics(font):
    global _metrics
    if _metrics is None:
        _metrics = {}
        try:
            with open(os.path.join(APP, 'fontmetrics.json'), 'r', encoding='utf-8-sig') as fh:
                j = json.load(fh)
            for fk, cm in j.items():
                _metrics[int(fk)] = {int(c): int(v) for c, v in cm.items()}
        except (OSError, ValueError):
            pass
        try:                                                   # the advances read back from the Roku's own display are the true ones (font 2's older table is about 12% too wide)
            with open(os.path.join(APP, 'fontglyphs.json'), 'r', encoding='utf-8-sig') as fh:
                gj = json.load(fh)
            for fk, gm in gj.items():
                cm = _metrics.get(int(fk))
                if cm is None:
                    continue
                for c, gl in gm.items():
                    if 32 <= int(c) <= 126 and int(c) in cm and gl.get('a'):
                        cm[int(c)] = int(gl['a'])
        except (OSError, ValueError):
            pass
    return _metrics.get(font)


_glyphs = None


def glyph_rects(font, text, x, y):
    """The pixels of a built-in font's text as rect commands (from the glyphs read back from the Roku), so the text can be drawn in the
    current colour whatever the Roku does with the colour of its own text command. None if the glyphs are not captured."""
    global _glyphs
    if _glyphs is None:
        try:
            with open(os.path.join(APP, 'fontglyphs.json'), 'r', encoding='utf-8-sig') as fh:
                _glyphs = json.load(fh)
        except (OSError, ValueError):
            _glyphs = {}
    g = _glyphs.get(str(font))
    if not g:
        return None
    out = []
    for ch in text:
        gl = g.get(str(ord(ch)))
        if gl is None:
            return None
        cols = gl['c']
        key = (font, ch)
        cover = _COVER.get(key)
        if cover is None:
            cover = _COVER[key] = _cover(cols)
        for cx, cy, w, h in cover:
            out.append(f"rect {x + gl['o'] + cx} {y + cy} {w} {h}")
        x += gl['a']
    return out


_COVER = {}


def _cover(cols):
    """Fewest rectangles (greedy, overlaps allowed) that together make up the glyph, so the Roku has fewer commands to draw."""
    on = {(i, r) for i, v in enumerate(cols) for r in range(32) if (v >> (31 - r)) & 1}
    todo = set(on)
    out = []
    while todo:
        best = None
        for (i, r) in on:                                        # every rectangle made only of lit pixels
            w = 0
            while (i + w, r) in on:
                w += 1
            h = 1
            while w:
                gain = sum(1 for k in range(w) for m in range(h) if (i + k, r + m) in todo)
                if best is None or gain > best[0]:
                    best = (gain, i, r, w, h)
                h += 1
                while w and any((i + k, r + h - 1) not in on for k in range(w)):
                    w -= 1
        gain, i, r, w, h = best
        out.append((i, r, w, h))
        for k in range(w):
            for m in range(h):
                todo.discard((i + k, r + m))
    return out


def text_w(s, font):
    m = font_metrics(font)
    if m:
        tot = 0
        for ch in s:
            v = m.get(ord(ch))
            if v is None:
                tot = None
                break
            tot += v
        if tot is not None:
            return tot
    a = FONT_ADV.get(font, 8)
    return len(s) * a if font in (1, 12) else int(len(s) * a * 0.92)


def format_fit_px(s, font, max_w):
    """Shorten with ~ until the built-in-font text is no wider than max_w pixels."""
    if text_w(s, font) <= max_w:
        return s
    for n in range(len(s) - 1, 0, -1):
        c2 = s[:n] + '~'
        if text_w(c2, font) <= max_w:
            return c2
    return '~'


# ------------------------------------------------------------ scrolling text with custom fonts
_scr = {}
_scr_pv, _nat_pv = {}, {}                                  # the scroll positions of the editor's preview, kept apart so it never moves the real display's scrolling
PV = {'on': False}


def _scroll_cmds(rects, period, off, x, y, a, b):
    out = []
    for c in range(2):
        cx = c * period - off
        for i in range(0, len(rects), 4):
            x0 = cx + rects[i]
            x1 = x0 + rects[i + 2]
            lo = max(x0, a)
            hi = min(x1, b)
            if hi > lo:
                out.append(f'rect {x + lo} {y + rects[i + 1]} {hi - lo} {rects[i + 3]}')
    return out


def add_scroll_text(s, eid, x, y, w, r, speed, direction='left', on_wrap=None, once=False):
    if speed < 5:
        speed = 30
    right = direction == 'right'
    period = r['w'] + max(32, int(w / 4))
    sig = f"{r['w']}|{r['h']}|{len(r['rects'])}|{w}|{direction}"
    book = _scr_pv if PV['on'] else _scr
    st = book.get(eid)
    if not st or st['sig'] != sig or (once and time.time() - st.get('seen', 0) > 5):   # a screen shown again after a while scrolls afresh
        st = {'off': 0, 'at': time.time(), 'key': None, 'sig': sig, 'done': False, 'dist': 0}
        book[eid] = st
    if st['done'] and not once:
        st['done'], st['dist'], st['at'] = False, 0, time.time()                        # "stop after one scroll" was switched off: scroll again
    st['seen'] = time.time()
    step1 = max(1, min(12, int(math.ceil(speed * 0.25))))
    interval = step1 / float(speed)
    prev_key = st['key']
    moved = False
    step = step1
    if time.time() - st['at'] >= interval and not st['done']:
        if not right:                                          # a slow pass moves on by several steps, so the scroll keeps to its speed
            step = step1 * max(1, min(4, int((time.time() - st['at']) / interval)))
        o2 = (st['off'] - step + period) % period if right else (st['off'] + step) % period
        if on_wrap and ((o2 > st['off']) if right else (o2 < st['off'])):
            on_wrap()                                          # one whole turn of the scroll is done
        st['dist'] += step
        if once and st['dist'] >= period:
            o2, st['done'] = 0, True                           # stop after one whole turn, with the start of the text showing
        st['off'] = o2
        st['at'] = time.time()
        moved = True
    e = new_elem(eid, x, y, w, r['h'], _scroll_cmds(r['rects'], period, st['off'], x, y, 0, w))
    if moved and prev_key:
        inc = []
        if right:
            inc.append(f"blit {x + step} {y} {x} {y} {w - step} {r['h']}")
            inc += ['color 0', f"rect {x} {y} {step} {r['h']}", 'color 1']
            inc += _scroll_cmds(r['rects'], period, st['off'], x, y, 0, step)
        else:
            inc.append(f"blit {x} {y} {x + step} {y} {w - step} {r['h']}")
            inc += ['color 0', f"rect {x + w - step} {y} {step} {r['h']}", 'color 1']
            inc += _scroll_cmds(r['rects'], period, st['off'], x, y, w - step, w)
        e['inc'] = inc
        e['incFrom'] = prev_key
    st['key'] = e['key']
    s.append(e)


# ------------------------------------------------------------ scrolling text with the Roku's own fonts
_nat = {}


def _native_window(L, adv, k, w):
    n = len(L)
    tot = 0
    cnt = 0
    chars = []
    while cnt < n:
        i = (k + cnt) % n
        if tot + adv[i] > w:
            break
        tot += adv[i]
        chars.append(L[i])
        cnt += 1
    return {'str': ''.join(chars), 'count': cnt, 'w': tot}


def add_native_scroll(s, eid, x, y, w, h, font, text, speed, direction='left', on_wrap=None, once=False):
    """Returns True if it drew the (scrolling) text, False if it fits / can't be measured (the caller draws it normally)."""
    m = font_metrics(font)
    if not m:
        return False
    clean = text.replace('"', "'").replace('\r', ' ').replace('\n', ' ')
    L = clean + '    '
    n = len(L)
    adv = []
    total = 0
    for ch in L:
        v = m.get(ord(ch))
        if v is None:
            return False
        adv.append(v)
        total += v
    if total - 4 * m[32] <= w:
        return False
    if speed < 5:
        speed = 30
    right = direction == 'right'
    sig = f'{font}|{clean}|{w}|{direction}'
    book = _nat_pv if PV['on'] else _nat
    st = book.get(eid)
    if not st or st['sig'] != sig or (once and time.time() - st.get('seen', 0) > 5):   # a screen shown again after a while scrolls afresh
        st = {'k': 0, 'at': time.time(), 'key': None, 'sig': sig, 'done': False, 'dist': 0}
        book[eid] = st
    if st['done'] and not once:
        st['done'], st['dist'], st['at'] = False, 0, time.time()                        # "stop after one scroll" was switched off: scroll again
    st['seen'] = time.time()
    old = st['k']
    old_win = _native_window(L, adv, old, w)
    moved = False
    new_k = (old - 1 + n) % n if right else (old + 1) % n
    dx = adv[new_k] if right else adv[old]
    nowt = time.time()
    steps = 1
    if time.time() - st['at'] >= max(1, dx) / float(speed) and not st['done']:
        if not right:                                          # a slow pass (the Roku takes a while to draw) moves on by several characters, so the scroll keeps to its speed
            budget, dd, steps = (nowt - st['at']) * speed, 0, 0
            while steps < 4 and dd + max(1, adv[(old + steps) % n]) <= budget:
                dd += adv[(old + steps) % n]
                steps += 1
            steps = max(1, steps)
            dx = sum(adv[(old + j) % n] for j in range(steps))
            new_k = (old + steps) % n
            wrapped = old + steps >= n
        else:
            wrapped = new_k > old
        if on_wrap and wrapped:
            on_wrap()                                          # one whole turn of the scroll is done
        st['dist'] += steps
        if once and st['dist'] >= n:
            new_k, st['done'] = 0, True                        # stop after one whole turn, with the start of the text showing
        st['k'] = new_k
        st['at'] = nowt
        moved = True
    win = _native_window(L, adv, st['k'], w)
    prev_key = st['key']
    e = new_elem(eid, x, y, w, h, [f'font {font}', f'text {x} {y} "{win["str"]}"'])
    if moved and prev_key:
        inc = []
        if right:
            inc.append(f'blit {x + dx} {y} {x} {y} {w - dx} {h}')
            inc += ['color 0', f'rect {x} {y} {dx} {h}']
            if win['w'] < w:
                inc.append(f'rect {x + win["w"]} {y} {w - win["w"]} {h}')
            inc.append('color 1')
            inc += [f'font {font}', f'text {x} {y} "{L[new_k]}"']
        else:
            inc.append(f'blit {x} {y} {x + dx} {y} {w - dx} {h}')
            inc += ['color 0', f'rect {x + w - dx} {y} {dx} {h}', 'color 1']
            keep = max(0, old_win['count'] - steps)
            if steps > old_win['count']:
                st['steps'] = 11                               # moved further than the window is wide: the next full redraw fixes it
            if win['count'] > keep:
                inc += [f'font {font}', f'text {x + old_win["w"] - dx} {y} "{win["str"][keep:]}"']
        st['steps'] = st.get('steps', 0) + 1
        if st['steps'] % 12:                                   # every twelfth step is a full redraw, so any small error in the step-by-step drawing cannot build up into odd gaps
            e['inc'] = inc
            e['incFrom'] = prev_key
    st['key'] = e['key']
    s.append(e)
    return True
