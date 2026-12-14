"""Find internet radio stations: the free radio-browser.info directory (no key), searched by name, country and genre.
Also turns a station's logo into a small black-and-white icon for the images folder."""
import io
import ipaddress
import json
import os
import re
import socket
import time
import urllib.parse
import urllib.request

from PIL import Image

import images

HOSTS = ('de1.api.radio-browser.info', 'nl1.api.radio-browser.info', 'at1.api.radio-browser.info')
UA = {'User-Agent': 'RokuDisplay/1.0'}
_cache = {}


def _get(url, timeout=12, limit=1_500_000):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read(limit)


def search(name='', country='GB', tag='', limit=40):
    name, tag, country = str(name or '').strip()[:60], str(tag or '').strip()[:40], str(country or '').strip().upper()[:2]
    if not name and not tag:
        raise ValueError('Type a station name or a genre to search for')
    key = (name.lower(), country, tag.lower(), limit)
    c = _cache.get(key)
    if c and time.time() - c[0] < 300:
        return c[1]
    q = {'hidebroken': 'true', 'order': 'clickcount', 'reverse': 'true', 'limit': str(max(5, min(60, int(limit))))}
    if name:
        q['name'] = name
    if tag:
        q['tag'] = tag
    if re.match(r'^[A-Z]{2}$', country):
        q['countrycode'] = country
    data, err = None, ''
    for h in HOSTS:
        try:
            data = json.loads(_get(f'https://{h}/json/stations/search?' + urllib.parse.urlencode(q)))
            break
        except Exception as e:
            err = str(e)
    if data is None:
        raise ValueError('The station directory could not be reached: ' + err)
    out = []
    for x in data:
        u = str(x.get('url_resolved') or x.get('url') or '').strip()
        if not re.match(r'^https?://\S{4,300}$', u):
            continue
        out.append({'name': str(x.get('name') or '').strip()[:60] or 'Station', 'url': u, 'favicon': str(x.get('favicon') or '') if str(x.get('favicon') or '').startswith('http') else '',
                    'country': str(x.get('country') or ''), 'codec': str(x.get('codec') or ''), 'bitrate': int(x.get('bitrate') or 0),
                    'tags': ', '.join([t for t in str(x.get('tags') or '').split(',') if t.strip()][:4]), 'hls': bool(x.get('hls')) or '.m3u8' in u.lower()})
    _cache[key] = (time.time(), out)
    return out


def _public(host):
    try:
        for fam, _t, _p, _c, sa in socket.getaddrinfo(host, None):
            a = ipaddress.ip_address(sa[0])
            if a.is_private or a.is_loopback or a.is_link_local or a.is_reserved:
                return False
        return True
    except (OSError, ValueError):
        return False


def _otsu(hist, total):
    sum_all = sum(i * h for i, h in enumerate(hist))
    wb, sb, best, thr = 0, 0, 0, 128
    for t in range(256):
        wb += hist[t]
        if wb == 0:
            continue
        wf = total - wb
        if wf == 0:
            break
        sb += t * hist[t]
        v = wb * wf * (sb / wb - (sum_all - sb) / wf) ** 2
        if v > best:
            best, thr = v, t
    return thr


def _mono(im):
    """A station logo as a white-on-transparent icon, 32 pixels tall: the smaller of the two tones is taken as the picture."""
    im = im.convert('RGBA')
    if min(im.size) < 8:
        return None
    sc = min(4.0, 128.0 / im.height)
    im = im.resize((max(1, int(im.width * sc)), max(1, int(im.height * sc))), Image.LANCZOS)
    alpha = im.getchannel('A')
    px = im.width * im.height
    transp = sum(1 for v in alpha.tobytes() if v < 128) / px > 0.08
    bg = Image.new('RGBA', im.size, (255, 255, 255, 255))
    bg.alpha_composite(im)
    g = bg.convert('L')
    hist = g.histogram()
    thr = _otsu(hist, px)
    dark = sum(hist[:thr + 1])
    lit_dark = True if transp else dark < px - dark
    mask = g.point(lambda v: 255 if ((v <= thr) if lit_dark else (v > thr)) else 0)
    if transp:
        mask = Image.composite(mask, Image.new('L', mask.size, 0), alpha.point(lambda v: 255 if v >= 128 else 0))
    bb = mask.getbbox()
    if not bb:
        return None
    mask = mask.crop(bb)
    w = min(120, max(1, round(mask.width * 32 / mask.height)))
    mask = mask.resize((w, 32), Image.LANCZOS).point(lambda v: 255 if v >= 110 else 0)
    out = Image.new('RGBA', (w, 32), (255, 255, 255, 0))
    out.paste((255, 255, 255, 255), mask=mask)
    return out


def save_logo(url, name):
    """Fetch a station's logo, make an icon of it and store it as a Radio sprite (sprites/Radio/<station>.png). Returns the picture name (radio - <station>.png)."""
    u = urllib.parse.urlparse(str(url))
    if u.scheme not in ('http', 'https') or not u.hostname or not _public(u.hostname):
        raise ValueError('That logo address cannot be used')
    try:
        im = Image.open(io.BytesIO(_get(url, 10, 1_000_000)))
        im.load()
    except Exception:
        raise ValueError('The logo could not be read as a picture')
    ic = _mono(im)
    if ic is None:
        raise ValueError('The logo has nothing in it that can be drawn')
    stem = re.sub(r'[^\w .\-()]', '', str(name)).strip(' .')[:40] or 'station'
    fn = f'radio - {stem}.png'
    import splib
    reg = splib.registry()
    if stem not in reg or splib.category_of(stem) == 'Radio':             # the icon is one picture in the sprite library: sprites/Radio/<station>.png
        folder = splib.ensure_category('Radio', {'scale': 1, 'invert': False, 'speed': 25, 'norandom': True})
        if stem in reg and os.path.isdir(splib._dir(stem)):               # an older folder-style sprite of that name is replaced
            import shutil
            shutil.rmtree(splib._dir(stem), ignore_errors=True)
        ic.save(os.path.join(folder, stem + '.png'), 'PNG')
        splib._forget()
    else:                                                                 # the name belongs to another sprite: keep the icon in the images folder
        os.makedirs(images.IMG_DIR, exist_ok=True)
        ic.save(os.path.join(images.IMG_DIR, fn), 'PNG')
    images._cache.clear()
    images._radio['at'] = 0.0
    return fn


def check(url):
    """Is this stream alive? -> {'state': 'ok'|'dead'|'skip', 'why': text}. Works on the original address (not the relay)."""
    import proxy
    import urllib.parse as up
    try:
        for _ in range(3):                                  # a playlist can point at the stream: follow up to 2 hops
            host = up.urlparse(url).hostname or ''
            if not re.match(r'^https?://', url, re.I) or not host:
                return {'state': 'dead', 'why': 'not an http(s) address'}
            try:
                socket.getaddrinfo(host, None)
            except OSError:
                return {'state': 'dead', 'why': 'the host name no longer exists'}
            if not _public(host):
                return {'state': 'skip', 'why': 'a local or unresolvable address, not tested'}
            r = proxy._open(url, timeout=7)
            try:
                code = getattr(r, 'status', 200)
                ct = (r.headers.get('Content-Type') or '').lower()
                chunk = r.read(4096)
            finally:
                r.close()
            if code >= 400:
                return {'state': 'dead', 'why': 'HTTP ' + str(code)}
            txt = chunk.decode('utf-8', 'replace')
            if ct.startswith('text/html') or txt.lstrip()[:15].lower().startswith(('<!doctype', '<html')):
                return {'state': 'dead', 'why': 'a web page, not audio'}
            if url.lower().split('?')[0].endswith(('.m3u8',)) or '#EXTM3U' in txt[:10] and '#EXT-X' in txt:
                return {'state': 'ok', 'why': 'HLS playlist'}
            if ct in proxy.PLAYLIST_TYPES or url.lower().split('?')[0].endswith(('.pls', '.m3u')) or txt.lstrip().startswith(('[playlist]', '#EXTM3U')):
                url = proxy._resolve_playlist(url, txt)
                continue
            if not chunk:
                return {'state': 'dead', 'why': 'connected but no data'}
            return {'state': 'ok', 'why': 'audio is flowing'}
        return {'state': 'dead', 'why': 'playlist loop'}
    except proxy.ProxyError as e:
        return {'state': 'dead', 'why': str(e)[:80]}
    except Exception as e:
        return {'state': 'dead', 'why': (str(e) or e.__class__.__name__)[:80]}
