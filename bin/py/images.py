"""User images for the Custom-layout 'Image' widget: uploaded into the images folder, scaled to the widget's box and drawn as rectangles."""
import base64
import io
import os
import re

from PIL import Image

from util import DATA, new_elem

IMG_DIR = os.path.join(DATA, 'images')
NAME_RE = re.compile(r'^[\w .\-()]{1,60}\.png$')
MAX_UPLOAD = 6 * 1024 * 1024
MAX_RECTS = 1500
Image.MAX_IMAGE_PIXELS = 40_000_000
_cache = {}
RADIO_PREFIX = 'radio - '
CD_PREFIX = 'countdown - '
SPR_PREFIX = 'sprite - '
_spr = {'at': 0.0, 'map': {}}
_radio = {'at': 0.0, 'map': {}}


def radio_files():
    """{'radio - station.png': picture path} for the station icons kept in the sprite library (category Radio)."""
    import splib
    import time
    if time.time() - _radio['at'] < 5 and _radio['map']:
        return _radio['map']
    out = {}
    for n, (cat, path) in splib.registry().items():
        if cat not in ('Radio', 'Countdown'):
            continue
        f = path if os.path.isfile(path) else next(iter((splib._state_files(n).get('walk') or [''])), '')
        if f:
            out[(RADIO_PREFIX if cat == 'Radio' else CD_PREFIX) + n + '.png'] = f
    _radio.update(at=time.time(), map=out)
    return out


def sprite_files():
    """{'sprite - Name.png': picture path} for every sprite in the library (its first picture): used to pick a sprite as an icon."""
    import splib
    import time
    if time.time() - _spr['at'] < 5 and _spr['map']:
        return _spr['map']
    out = {}
    for n, (cat, path) in splib.registry().items():
        f = path if os.path.isfile(path) else next(iter((splib._state_files(n).get('walk') or [''])), '')
        if not f:
            fs = splib._state_files(n)
            f = next((v[0] for v in fs.values() if v), '')
        if f:
            out[SPR_PREFIX + n + '.png'] = f
    _spr.update(at=time.time(), map=out)
    return out


def image_path(name):
    """Where a picture name lives: the images folder, else (radio - Station.png) the Radio sprites."""
    name = str(name)
    p = os.path.join(IMG_DIR, name)
    if os.path.isfile(p) or not name.startswith((RADIO_PREFIX, CD_PREFIX, SPR_PREFIX)):
        return p
    if name.startswith(SPR_PREFIX):
        return sprite_files().get(name) or p
    return radio_files().get(name) or p


def list_images():
    try:
        names = sorted(f for f in os.listdir(IMG_DIR) if NAME_RE.match(f))
    except OSError:
        return []
    out = []
    for n in names:
        try:
            with Image.open(os.path.join(IMG_DIR, n)) as im:
                out.append({'name': n, 'w': im.width, 'h': im.height})
        except Exception:
            pass
    have = set(names)
    for n, f in radio_files().items():
        if n in have:
            continue
        try:
            with Image.open(f) as im:
                out.append({'name': n, 'w': im.width, 'h': im.height})
        except Exception:
            pass
    out.sort(key=lambda x: x['name'].lower())
    return out


def save_upload(filename, b64):
    """Decode, check it really is an image, shrink it if huge, and store it as a PNG. Returns the stored name."""
    raw = base64.b64decode(b64, validate=False)
    if not raw or len(raw) > MAX_UPLOAD:
        raise ValueError('The image must be under 6 MB')
    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
    except Exception:
        raise ValueError('That file is not an image Pillow can read (use PNG, JPG, GIF, BMP or WebP)')
    stem = re.sub(r'[^\w .\-()]', '', os.path.splitext(os.path.basename(str(filename)))[0]).strip(' .')[:50] or 'image'
    name = stem + '.png'
    im = im.convert('RGBA')
    im.thumbnail((1024, 1024))
    os.makedirs(IMG_DIR, exist_ok=True)
    im.save(os.path.join(IMG_DIR, name), 'PNG')
    _cache.clear()
    return name


def delete_image(name):
    if not NAME_RE.match(str(name)):
        raise ValueError('bad name')
    p = os.path.join(IMG_DIR, name)
    if os.path.isfile(p):
        os.remove(p)
    _cache.clear()


def _bitmap(name, bw, bh, mode):
    """(pixels as rows of 0/1, width, height) of the image fitted inside bw x bh."""
    with Image.open(image_path(name)) as src:
        im = src.convert('RGBA')
    sc = min(bw / im.width, bh / im.height)
    iw, ih = max(1, int(im.width * sc)), max(1, int(im.height * sc))
    im = im.resize((iw, ih), Image.LANCZOS)
    alpha = im.getchannel("A")
    g = im.convert("L")
    if mode == "inverted":
        g = g.point(lambda v: 255 - v)
    lum = Image.new("L", im.size, 0)
    lum.paste(g, mask=alpha)                                       # transparent areas stay unlit
    px = lum.convert('1') if mode == 'dithered' else lum.point(lambda v: 255 if v >= 128 else 0).convert('1')
    data = px.load()
    return [[1 if data[x, y] else 0 for x in range(iw)] for y in range(ih)], iw, ih


def _rects(rows):
    """Horizontal runs, merged vertically when the next row has the same run: [(x, y, w, h)]."""
    out, open_ = [], {}
    for y, row in enumerate(rows + [[0] * len(rows[0])]):
        runs, x, n = set(), 0, len(row)
        while x < n:
            if row[x]:
                s = x
                while x < n and row[x]:
                    x += 1
                runs.add((s, x - s))
            else:
                x += 1
        # close runs that ended, extend those that continue
        for k, y0 in list(open_.items()):
            if k not in runs:
                out.append((k[0], y0, k[1], y - y0))
                del open_[k]
        for k in runs:
            open_.setdefault(k, y)
    return [r for r in out if r]


def add_image_widget(s, w):
    name = str(w.get('text') or '')
    wid = f"c{w['id']}"
    x0, y0, bw = int(w['x']), int(w['y']), int(w['w'])
    bh = min(int(w['h']), 32 - y0)
    if not NAME_RE.match(name) or bw < 1 or bh < 1:
        return
    p = image_path(name)
    try:
        mt = os.path.getmtime(p)
    except OSError:
        s.append(new_elem(wid, x0, y0, min(bw, 150), min(16, bh), ['font 2', f'text {x0} {y0} "Image missing"']))
        return
    mode = str(w.get('fmt') or 'normal')
    key = (name, mt, bw, bh, mode)
    if key not in _cache:
        rows, iw, ih = _bitmap(name, bw, bh, mode)
        rects = _rects(rows)
        _cache[key] = (rects, iw, ih)
    rects, iw, ih = _cache[key]
    al = str(w.get('align'))
    ox = x0 + (bw - iw if al == 'right' else (bw - iw) // 2 if al == 'center' else 0)
    oy = y0 + (bh - ih) // 2
    if len(rects) > MAX_RECTS:
        s.append(new_elem(wid, x0, y0, min(bw, 220), min(16, bh), ['font 2', f'text {x0} {y0} "Image too detailed"']))
        return
    s.append(new_elem(wid, x0, y0, bw, bh, [f'rect {ox + r[0]} {oy + r[1]} {r[2]} {r[3]}' for r in rects]))


def rect_count(name, bw=512, bh=32, mode='normal'):
    return len(_rects(_bitmap(name, bw, bh, mode)[0]))


_icon_cache = {}
_art_cache = {}


def art_cmds(key, data, size=32, budget=320):
    """([rect commands at 0,0], width, height) for a cover picture (bytes): dithered when that stays cheap to draw, else plain black and white."""
    if key in _art_cache:
        return _art_cache[key]
    out = None
    try:
        from PIL import ImageOps
        with Image.open(io.BytesIO(data)) as src:
            im = src.convert('RGB')
        im = ImageOps.autocontrast(im.convert('L'), cutoff=2).resize((size, size), Image.LANCZOS)
        for px in (im.convert('1'), im.point(lambda v: 255 if v >= 118 else 0).convert('1')):        # Floyd-Steinberg first, then a plain threshold
            d = px.load()
            rects = _rects([[1 if d[x, y] else 0 for x in range(size)] for y in range(size)])
            if rects and len(rects) <= budget:
                out = ([f'rect {r[0]} {r[1]} {r[2]} {r[3]}' for r in rects], size, size)
                break
    except Exception:
        out = None
    if len(_art_cache) > 200:
        _art_cache.clear()
    _art_cache[key] = out
    return out


def icon_cmds(name, maxw=64, maxh=32, mode='normal'):
    """([rect commands at 0,0], width, height) for a station icon, or None if the picture is missing or too detailed."""
    if not NAME_RE.match(str(name)):
        return None
    p = image_path(name)
    try:
        mt = os.path.getmtime(p)
    except OSError:
        return None
    key = (name, mt, maxw, maxh, mode)
    if key not in _icon_cache:
        try:
            rows, iw, ih = _bitmap(name, maxw, maxh, mode)
            rects = _rects(rows)
        except Exception:
            return None
        _icon_cache[key] = None if (not rects or len(rects) > MAX_RECTS) else ([f'rect {r[0]} {r[1]} {r[2]} {r[3]}' for r in rects], iw, ih)
    return _icon_cache[key]


# ---------------------------------------------------------------- album covers kept in sprites/music
MUSIC_DIR = os.path.join(DATA, 'sprites', 'music')
_MUSIC_EXT = ('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp')


def music_name(artist, album, title=''):
    """The file name (no extension) for a song's cover: 'Artist - Album', or 'Artist - Title' when there is no album."""
    clean = lambda t: re.sub(r"\s+", " ", re.sub(r"[^\w .,&'()\-]", "", str(t or ""))).strip(" .")
    a, b = clean(artist), clean(album) or clean(title)
    return (f'{a} - {b}' if a and b else a or b)[:100].strip(' .')


def music_file(name):
    """The picture saved (or put there by hand) for this name, or None. Any common picture type, any capitals."""
    if not name:
        return None
    try:
        have = {f.lower(): f for f in os.listdir(MUSIC_DIR)}
    except OSError:
        return None
    for ext in _MUSIC_EXT:
        f = have.get((name + ext).lower())
        if f:
            return os.path.join(MUSIC_DIR, f)
    return None


def music_cover(artist, album, title, key, fetch, size=32, budget=320):
    """(rect commands, w, h) for a cover. A picture in sprites/music for the song comes first (so it can be replaced by hand); otherwise the cover is
    fetched, drawn, and the black-and-white picture is saved there for next time. Returns (art, file mtime) so a caller can tell when the file changed."""
    name = music_name(artist, album, title)
    path = music_file(name)
    if path:
        try:
            mt = os.path.getmtime(path)
            with open(path, 'rb') as f:
                data = f.read()
            art = art_cmds(('music', path, mt, size), data, size, budget)
            if art:
                return art, mt
        except OSError:
            pass
    data = fetch()
    art = art_cmds(key, data, size, budget) if data else None
    if art and name and size >= 32 and not path:
        try:                                                                  # keep what was drawn, as a picture the user can swap
            os.makedirs(MUSIC_DIR, exist_ok=True)
            im = Image.new('1', (art[1], art[2]), 0)
            px = im.load()
            for c in art[0]:
                _, x, y, w, h = c.split()
                for yy in range(int(y), int(y) + int(h)):
                    for xx in range(int(x), int(x) + int(w)):
                        px[xx, yy] = 1
            im.save(os.path.join(MUSIC_DIR, name + '.png'))
        except Exception:
            pass
    return art, 0
