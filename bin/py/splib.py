"""The sprite library: a folder per sprite, a folder per state inside it, the frames as image files.

    sprites/
      Radio/                   a category with a ".category" file: it holds flat sprites, one picture each: BBC Radio 2.png
        BBC Radio 2.png        a static sprite is just its picture (an optional BBC Radio 2.json beside it holds its settings;
                               ".category" holds the settings the category's sprites share)
      Cars/                    a category (a folder of sprites; a sprite can also sit directly in sprites/ with no category)
        BMW/
          sprite.json          optional: {"scale": 2, "invert": false, "speed": 25}
          walk/   1.png 2.png  a state: its frames in name order (PNG, GIF (animated), WebP, BMP, JPG)
          idle.gif             a state can also be one loose file; walk-1.png, walk-2.png group into the state "walk"

State and frame names come from the files. Pictures with transparency light the opaque pixels; opaque pictures light the bright pixels
(the invert option swaps that). The tallest a sprite can be on the display is 32 pixels."""
import base64
import io
import json
import os
import re
import shutil
import time

from PIL import Image, ImageSequence

from util import DATA

SPR_DIR = os.path.join(DATA, 'sprites')
NAME_RE = re.compile(r'^[\w .\-()]{1,40}$')
EXTS = ('.png', '.gif', '.webp', '.bmp', '.jpg', '.jpeg')
MAX_FILE = 2 * 1024 * 1024
MAX_FRAMES = 24
MAX_SPRITES = 1000
MAX_H = 32
Image.MAX_IMAGE_PIXELS = 20_000_000
_cache = {}


def clean(n):
    n = re.sub(r'[^\w .\-()]', '', str(n or '')).strip(' .')[:40]
    if not NAME_RE.match(n):
        raise ValueError('Give the sprite or state a name (letters, numbers, spaces, - and _)')
    return n


def _has_images(p):
    try:
        return any(f.lower().endswith(EXTS) for f in os.listdir(p))
    except OSError:
        return False


def _is_sprite_dir(p):
    """A sprite folder has a sprite.json, or pictures in it, or state folders that hold pictures."""
    try:
        entries = os.listdir(p)
    except OSError:
        return False
    if 'sprite.json' in entries:
        return True
    if CATEGORY_FILE in entries:
        return False
    for e in entries:                                                  # a folder holding sprite folders (they have a sprite.json) is a category, not a sprite
        if os.path.isfile(os.path.join(p, e, 'sprite.json')):
            return False
    for e in entries:
        fp = os.path.join(p, e)
        if os.path.isfile(fp) and e.lower().endswith(EXTS):
            return True
        if os.path.isdir(fp) and _has_images(fp):
            return True
    return False


CATEGORY_FILE = '.category'
_reg = {'at': 0.0, 'map': {}, 'cats': []}
_migrated = [False]


def _migrate():
    """Older libraries kept the category in sprite.json: move those sprites into a folder of that name, once."""
    if _migrated[0]:
        return
    _migrated[0] = True
    try:
        for d in os.listdir(SPR_DIR):
            p = os.path.join(SPR_DIR, d)
            jp = os.path.join(p, 'sprite.json')
            if not (os.path.isdir(p) and os.path.isfile(jp)):
                continue
            try:
                with open(jp, encoding='utf-8') as f:
                    j = json.load(f)
            except (OSError, ValueError):
                continue
            cat = re.sub(r'[^\w .\-()]', '', str(j.get('category') or '')).strip(' .')[:30]
            if cat and not os.path.exists(os.path.join(SPR_DIR, cat, d)):
                os.makedirs(os.path.join(SPR_DIR, cat), exist_ok=True)
                j.pop('category', None)
                with open(jp, 'w', encoding='utf-8') as f:
                    json.dump(j, f)
                shutil.move(p, os.path.join(SPR_DIR, cat, d))
    except OSError:
        pass


def registry():
    """{sprite name: (category, folder)} from what is on disk (cached for a moment)."""
    if time.time() - _reg['at'] < 1.5 and _reg['map']:
        return _reg['map']
    _migrate()
    _flatten()
    out, cats = {}, []
    try:
        for d in sorted(os.listdir(SPR_DIR), key=str.lower):
            p = os.path.join(SPR_DIR, d)
            if os.path.isfile(p):                                                  # a flat sprite with no category
                st, ext = os.path.splitext(d)
                if ext.lower() in EXTS and NAME_RE.match(st):
                    out.setdefault(st, ('', p))
                continue
            if not os.path.isdir(p) or d.startswith('.') or not NAME_RE.match(d) or d.lower() == 'music':        # 'music' holds album covers, not a sprite
                continue
            if _is_sprite_dir(p):
                out.setdefault(d, ('', p))
            else:                                             # a category: its sub-folders are the sprites
                cats.append(d)
                for c in sorted(os.listdir(p), key=str.lower):
                    cp = os.path.join(p, c)
                    if os.path.isdir(cp) and NAME_RE.match(c) and _is_sprite_dir(cp):
                        out.setdefault(c, (d, cp))
                    elif os.path.isfile(cp):                                       # a flat sprite: just the picture
                        st, ext = os.path.splitext(c)
                        if ext.lower() in EXTS and NAME_RE.match(st):
                            out.setdefault(st, (d, cp))
    except OSError:
        pass
    _reg.update(at=time.time(), map=out, cats=cats)
    return out


def _forget():
    _reg['at'] = 0.0
    _cache.clear()


def _dir(name):
    name = clean(name)
    r = registry().get(name)
    return r[1] if r else os.path.join(SPR_DIR, name)


def category_of(name):
    r = registry().get(clean(name))
    return r[0] if r else ''


def _is_flat(name):
    return os.path.isfile(_dir(name))


def _side(path):
    return os.path.splitext(path)[0] + '.json'


def _same(a, b):
    return all(a.get(k) == b.get(k) for k in ('scale', 'invert', 'speed', 'norandom'))


def _cat_defaults(cat):
    """What a flat sprite in this category has when it has no .json of its own."""
    m = {'scale': 2, 'invert': False, 'speed': 25, 'builtin': False, 'norandom': False}
    if cat:
        try:
            with open(os.path.join(SPR_DIR, cat, CATEGORY_FILE), encoding='utf-8') as f:
                m.update(_clean_meta(json.load(f)))
        except (OSError, ValueError):
            pass
    return m


def _clean_meta(j):
    m = {}
    if not isinstance(j, dict):
        return m
    if j.get('scale') in (1, 2, 3, 4):
        m['scale'] = j['scale']
    if 'invert' in j:
        m['invert'] = bool(j['invert'])
    if isinstance(j.get('speed'), int):
        m['speed'] = max(5, min(100, j['speed']))
    if 'builtin' in j:
        m['builtin'] = bool(j['builtin'])
    if 'norandom' in j:
        m['norandom'] = bool(j['norandom'])
    return m


def ensure_category(cat, defaults=None):
    """Make a category folder that holds flat sprites (the .category file says so; its settings are the sprites' defaults)."""
    folder = os.path.join(SPR_DIR, cat)
    os.makedirs(folder, exist_ok=True)
    cf = os.path.join(folder, CATEGORY_FILE)
    if not os.path.exists(cf):
        with open(cf, 'w', encoding='utf-8') as f:
            json.dump({k: defaults[k] for k in ('scale', 'invert', 'speed', 'norandom') if k in defaults} if defaults else {}, f)
    return folder


_flat_done = [False]


def _flatten():
    """Once: a sprite that is a folder holding one still picture becomes just that picture (name.png), and the original library is zipped first."""
    if _flat_done[0]:
        return
    _flat_done[0] = True
    marker = os.path.join(SPR_DIR, '.flat')
    if os.path.exists(marker) or not os.path.isdir(SPR_DIR):
        return
    try:
        todo = []                                                         # (category, name, folder, file, meta)
        def scan(cat, base):
            for d in sorted(os.listdir(base)):
                fp = os.path.join(base, d)
                if not os.path.isdir(fp) or not NAME_RE.match(d) or d.startswith('.') or not _is_sprite_dir(fp):
                    continue
                try:
                    with open(os.path.join(fp, 'sprite.json'), encoding='utf-8') as f:
                        j = json.load(f)
                except (OSError, ValueError):
                    j = {}
                m = {'scale': j.get('scale') if j.get('scale') in (1, 2, 3, 4) else 1, 'invert': bool(j.get('invert')), 'speed': j.get('speed') if isinstance(j.get('speed'), int) else 25, 'norandom': bool(j.get('norandom'))}
                if j.get('builtin'):
                    continue
                files = []
                for e in sorted(os.listdir(fp)):
                    ep = os.path.join(fp, e)
                    if os.path.isdir(ep):
                        files += [(e, os.path.join(ep, x)) for x in sorted(os.listdir(ep)) if x.lower().endswith(EXTS)]
                    elif e.lower().endswith(EXTS):
                        files.append((_stem_state(e) if not _stem_state(e).isdigit() and _stem_state(e).lower() != d.lower() else 'walk', ep))
                if len(files) == 1 and files[0][0] == 'walk':
                    todo.append((cat, d, fp, files[0][1], m))
        for d in sorted(os.listdir(SPR_DIR)):
            p = os.path.join(SPR_DIR, d)
            if not os.path.isdir(p) or d.startswith('.') or not NAME_RE.match(d) or d.lower() == 'music':
                continue
            if _is_sprite_dir(p):
                continue                                                  # a sprite folder at the top: left as it is
            scan(d, p)
        if not todo:
            open(marker, 'w').write('flat')
            return
        import zipfile
        bk = os.path.join(DATA, 'sprites.before-flat.zip')
        if not os.path.exists(bk):
            with zipfile.ZipFile(bk, 'w', zipfile.ZIP_DEFLATED) as z:
                for root, _d, fs in os.walk(SPR_DIR):
                    for f in fs:
                        fp = os.path.join(root, f)
                        z.write(fp, os.path.relpath(fp, DATA))
        bycat = {}
        for t in todo:
            bycat.setdefault(t[0], []).append(t)
        for cat, items in bycat.items():
            keys = [tuple(sorted(t[4].items())) for t in items]
            common = dict(max(set(keys), key=keys.count))
            ensure_category(cat, common)
            for _c, name, fp, f, m in items:
                dst = os.path.join(SPR_DIR, cat, name + os.path.splitext(f)[1].lower())
                if os.path.exists(dst):
                    continue
                shutil.move(f, dst)
                if not _same(m, common):
                    with open(_side(dst), 'w', encoding='utf-8') as fh:
                        json.dump({'scale': m['scale'], 'invert': m['invert'], 'speed': m['speed'], 'norandom': m['norandom']}, fh)
                shutil.rmtree(fp, ignore_errors=True)
        open(marker, 'w').write('flat')
    except OSError:
        pass


def _promote(name):
    """A flat sprite that is about to get more frames or states becomes a folder again (name/walk/1.png)."""
    path = _dir(name)
    if not os.path.isfile(path):
        return
    m = read_meta(name)
    cat = category_of(name)
    folder = os.path.splitext(path)[0]
    os.makedirs(os.path.join(folder, 'walk'), exist_ok=True)
    shutil.move(path, os.path.join(folder, 'walk', '1' + os.path.splitext(path)[1].lower()))
    sc = _side(path)
    if os.path.exists(sc):
        os.remove(sc)
    write_meta_at(folder, m)
    _forget()


def _cat_clean(c):
    return re.sub(r'[^\w .\-()]', '', str(c or '')).strip(' .')[:30]


def _natural(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', s)]


def read_meta(name):
    m = {'scale': 1, 'invert': False, 'speed': 25, 'builtin': False, 'norandom': False, 'category': ''}
    flat = _is_flat(name)
    if flat:
        m.update(_cat_defaults(category_of(name)))
    try:
        with open(_side(_dir(name)) if flat else os.path.join(_dir(name), 'sprite.json'), encoding='utf-8') as f:
            j = json.load(f)
        if flat:
            m.update(_clean_meta(j))
            j = {}
        if j.get('scale') in (1, 2, 3, 4):
            m['scale'] = j['scale']
        if not flat:
            m['invert'] = bool(j.get('invert'))
            if isinstance(j.get('speed'), int):
                m['speed'] = max(5, min(100, j['speed']))
            m['builtin'] = bool(j.get('builtin'))
            m['norandom'] = bool(j.get('norandom'))
    except (OSError, ValueError):
        pass
    m['category'] = category_of(name)
    return m


def write_meta_at(folder, m):
    with open(os.path.join(folder, 'sprite.json'), 'w', encoding='utf-8') as f:
        json.dump({'scale': m['scale'], 'invert': bool(m['invert']), 'speed': m['speed'], 'builtin': bool(m.get('builtin')), 'norandom': bool(m.get('norandom'))}, f)


def write_meta(name, m):
    if _is_flat(name):                                                  # a flat sprite keeps a .json only when it differs from its category's defaults
        path = _dir(name)
        if _same(m, _cat_defaults(category_of(name))):
            if os.path.exists(_side(path)):
                os.remove(_side(path))
        else:
            with open(_side(path), 'w', encoding='utf-8') as f:
                json.dump({'scale': m['scale'], 'invert': bool(m['invert']), 'speed': m['speed'], 'norandom': bool(m.get('norandom'))}, f)
        _forget()
        return
    os.makedirs(_dir(name), exist_ok=True)
    with open(os.path.join(_dir(name), 'sprite.json'), 'w', encoding='utf-8') as f:
        json.dump({'scale': m['scale'], 'invert': bool(m['invert']), 'speed': m['speed'], 'builtin': bool(m.get('builtin')), 'norandom': bool(m.get('norandom'))}, f)
    _forget()


def _stem_state(fname):
    """walk-1.png -> 'walk'; idle.gif -> 'idle'."""
    stem = os.path.splitext(fname)[0]
    return re.sub(r'[\s._-]*\d+$', '', stem).strip(' .-_') or stem


def _state_files(name):
    """{state: [file paths in order]} from the folders and loose files of a sprite."""
    base = _dir(name)
    out = {}
    if os.path.isfile(base):
        return {'walk': [base]}
    try:
        entries = sorted(os.listdir(base), key=_natural)
    except OSError:
        return out
    for e in entries:
        p = os.path.join(base, e)
        if os.path.isdir(p):
            fs = [os.path.join(p, f) for f in sorted(os.listdir(p), key=_natural) if f.lower().endswith(EXTS)]
            if fs:
                out[e] = fs
        elif e.lower().endswith(EXTS):
            st = _stem_state(e)
            if st.isdigit() or st.lower() == name.lower():                 # 1.png, 2.png or robot.png: no state name given, so it is the walk
                st = 'walk'
            out.setdefault(st, []).append(p)
    return out


def _frames(path):
    with Image.open(path) as im:
        n = getattr(im, 'n_frames', 1)
        if n > 1:
            return [fr.convert('RGBA') for fr in ImageSequence.Iterator(im)][:MAX_FRAMES]
        return [im.convert('RGBA')]


def _rows(im, invert):
    w, h = im.size
    px = im.load()
    transparent = any(px[x, y][3] < 255 for y in range(h) for x in range(w))
    rows = []
    for y in range(h):
        r = []
        for x in range(w):
            R, G, B, A = px[x, y]
            lum = 0.299 * R + 0.587 * G + 0.114 * B
            if transparent:
                lit = A >= 128 and (lum < 128 if invert else True)
            else:
                lit = (lum < 128) if invert else (lum >= 128)
            r.append('#' if lit else '.')
        rows.append(''.join(r))
    return rows


def _stamp(name):
    t = 0.0
    if os.path.isfile(_dir(name)):
        for f in (_dir(name), _side(_dir(name))):
            try:
                t += os.path.getmtime(f)
            except OSError:
                pass
        return t
    for root, _d, files in os.walk(_dir(name)):
        for f in files:
            try:
                t += os.path.getmtime(os.path.join(root, f))
            except OSError:
                pass
    return t


def load(name):
    """{'name','w','h','scale','invert','speed','states': {state: [rows, ...]}} or None."""
    try:
        name = clean(name)
    except ValueError:
        return None
    if not os.path.exists(_dir(name)):
        return None
    st = _stamp(name)
    c = _cache.get(name)
    if c and c[0] == st:
        return c[1]
    meta = read_meta(name)
    states = {}
    for state, files in _state_files(name).items():
        frames = []
        for f in files:
            try:
                frames += _frames(f)
            except Exception:
                continue
        frames = frames[:MAX_FRAMES]
        if frames:
            states[state] = frames
    if not states:
        data = {'name': name, 'w': 0, 'h': 0, 'scale': meta['scale'], 'invert': meta['invert'], 'speed': meta['speed'], 'builtin': meta['builtin'], 'norandom': meta['norandom'], 'category': meta['category'], 'states': {}}
    else:
        W = max(f.width for fs in states.values() for f in fs)
        H = max(f.height for fs in states.values() for f in fs)
        k = 1.0
        if H > MAX_H:
            k = MAX_H / float(H)
            W, H = max(1, int(W * k)), MAX_H
        out = {}
        for state, fs in states.items():
            lst = []
            for f in fs:
                if k != 1.0:
                    f = f.resize((max(1, int(f.width * k)), max(1, int(f.height * k))), Image.NEAREST)
                rows = [r.ljust(W, '.') for r in _rows(f, meta['invert'])]       # decided on the picture itself, before any padding
                lst.append(['.' * W] * (H - len(rows)) + rows)                   # frames of different heights stand on the same ground line
            out[state] = lst
        scale = meta['scale']
        while scale > 1 and H * scale > MAX_H:
            scale -= 1
        data = {'name': name, 'w': W, 'h': H, 'scale': scale, 'invert': meta['invert'], 'speed': meta['speed'], 'builtin': meta['builtin'], 'norandom': meta['norandom'], 'category': meta['category'], 'states': out}
    _cache[name] = (st, data)
    return data


def names():
    seed()
    return sorted(registry(), key=str.lower)


def list_all():
    return [d for d in (load(n) for n in names()) if d]


def _save_png(rows, path):
    h, w = len(rows), len(rows[0])
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    px = im.load()
    for y, r in enumerate(rows):
        for x, ch in enumerate(r):
            if ch == '#':
                px[x, y] = (255, 255, 255, 255)
    im.save(path, 'PNG')


def seed():
    """The built-in characters become ordinary library entries, once (deleting one afterwards keeps it deleted)."""
    marker = os.path.join(SPR_DIR, '.seeded')
    if os.path.exists(marker):
        return
    import sprites
    os.makedirs(SPR_DIR, exist_ok=True)
    for name, d in sprites.SPRITE_DEFS.items():
        cat = 'Christmas' if name in ('snowflake', 'flake', 'sparkle', 'snowman', 'santa', 'reindeer', 'tree') else 'Characters'
        folder = os.path.join(SPR_DIR, cat, name)
        if os.path.exists(folder) or name in registry():
            continue
        state, keys = ('chomp', ['A', 'B', 'C', 'D']) if 'C' in d else ('walk', ['A', 'B'])
        os.makedirs(os.path.join(folder, state), exist_ok=True)
        for i, k in enumerate(keys, 1):
            rows = (list(d[k]) + ['.' * 16] * 16)[:16]
            _save_png([r.ljust(16, '.')[:16] for r in rows], os.path.join(folder, state, f'{i}.png'))
        write_meta_at(folder, {'scale': 2, 'invert': False, 'speed': 25, 'builtin': True})
    _forget()
    with open(marker, 'w') as f:
        f.write('seeded')


def create(name, category=None):
    seed()
    name = clean(name)
    if name in registry():                                           # it exists already: keep it where it is
        return name
    if len(names()) >= MAX_SPRITES:
        raise ValueError('The library is full')
    cat = _cat_clean(category)
    folder = os.path.join(SPR_DIR, cat, name) if cat else os.path.join(SPR_DIR, name)
    os.makedirs(folder, exist_ok=True)
    write_meta_at(folder, {'scale': 2, 'invert': False, 'speed': 25})
    _forget()
    return name


def save_file(sprite, state, filename, b64, category=None):
    """Store one uploaded picture as a frame of sprite/state (an animated GIF becomes several frames)."""
    seed()
    raw = base64.b64decode(b64 or '', validate=False)
    if not raw or len(raw) > MAX_FILE:
        raise ValueError('Each file must be under 2 MB')
    try:
        im = Image.open(io.BytesIO(raw))
        im.load()
    except Exception:
        raise ValueError('That file is not an image (use PNG, GIF, WebP, BMP or JPG)')
    state = clean(state)
    n = getattr(im, 'n_frames', 1)
    nm = clean(sprite)
    if nm not in registry() and n == 1 and state.lower() == 'walk' and len(names()) < MAX_SPRITES:
        cat = _cat_clean(category)                                       # a new still sprite is just a picture: Category/Name.png
        folder = ensure_category(cat) if cat else SPR_DIR
        os.makedirs(folder, exist_ok=True)
        im.convert('RGBA').save(os.path.join(folder, nm + '.png'), 'PNG')
        _forget()
        return nm, state
    sprite = create(sprite, category)
    _promote(sprite)
    folder = os.path.join(_dir(sprite), state)
    os.makedirs(folder, exist_ok=True)
    stem = re.sub(r'[^\w .\-()]', '', os.path.splitext(os.path.basename(str(filename)))[0]).strip(' .')[:30] or 'frame'
    existing = len([f for f in os.listdir(folder) if f.lower().endswith('.png')])
    if existing >= MAX_FRAMES:
        raise ValueError(f'A state can have up to {MAX_FRAMES} frames')
    if n > 1:
        for i, fr in enumerate(ImageSequence.Iterator(im)):
            if i >= MAX_FRAMES - existing:
                break
            fr.convert('RGBA').save(os.path.join(folder, f'{stem}-{i + 1:02d}.png'), 'PNG')
    else:
        im.convert('RGBA').save(os.path.join(folder, stem + '.png'), 'PNG')
    _cache.clear()
    return sprite, state


def delete(sprite, state=None, frame=None):
    seed()
    base = _dir(sprite)
    if os.path.isfile(base):                                              # a flat sprite has one picture: deleting any part deletes it
        os.remove(base)
        if os.path.exists(_side(base)):
            os.remove(_side(base))
        _prune(os.path.dirname(base))
        _forget()
        return
    if not os.path.isdir(base):
        return
    if state:
        folder = os.path.join(base, clean(state))
        if frame:
            p = os.path.join(folder, os.path.basename(str(frame)))
            if os.path.isfile(p):
                os.remove(p)
        elif os.path.isdir(folder):
            shutil.rmtree(folder)
        for e in os.listdir(base):                                    # loose files of that state
            if os.path.isfile(os.path.join(base, e)) and e.lower().endswith(EXTS) and _stem_state(e) == state:
                os.remove(os.path.join(base, e))
    else:
        shutil.rmtree(base)
        _prune(os.path.dirname(base))
    _forget()


def _prune(parent):
    """An empty category folder (apart from its .category file) goes too."""
    try:
        if os.path.abspath(parent) != os.path.abspath(SPR_DIR) and not [e for e in os.listdir(parent) if e != CATEGORY_FILE]:
            shutil.rmtree(parent)
    except OSError:
        pass


def set_meta(sprite, scale, invert, speed, category=None):
    seed()
    m = read_meta(sprite)
    if category is not None and _cat_clean(category) != category_of(sprite):      # a new category: the sprite's folder moves into the category's folder
        cat = _cat_clean(category)
        src = _dir(sprite)
        flat = os.path.isfile(src)
        dst = os.path.join(SPR_DIR, cat, clean(sprite) + (os.path.splitext(src)[1] if flat else '')) if cat else os.path.join(SPR_DIR, clean(sprite) + (os.path.splitext(src)[1] if flat else ''))
        if os.path.exists(dst):
            raise ValueError('There is already a sprite with that name in that category')
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if flat and cat:
            ensure_category(cat)
        old_parent = os.path.dirname(src)
        shutil.move(src, dst)
        if flat and os.path.exists(_side(src)):
            shutil.move(_side(src), _side(dst))
        _forget()
        _prune(old_parent)                                                        # the old category is empty now
    if scale in (1, 2, 3, 4):
        m['scale'] = scale
    m['invert'] = bool(invert)
    if isinstance(speed, int):
        m['speed'] = max(5, min(100, speed))
    write_meta(sprite, m)


def frame_names(sprite):
    """{state: [file names]} for the page's frame lists."""
    return {s: [os.path.basename(f) for f in fs] for s, fs in _state_files(sprite).items()}
