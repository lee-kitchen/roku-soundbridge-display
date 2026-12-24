"""Public radio station guide, phase 1: search, browse and play. No login.
Station data comes from the free radio-browser.info directory and is cached here."""
import hmac
import json
import os
import random
import re
import threading
import time
import urllib.parse
import urllib.request

from flask import Flask, abort, jsonify, render_template, request

import myradio

SITE_NAME = os.environ.get('SITE_NAME', 'Radio Guide')
HOSTS = ('all.api.radio-browser.info', 'de1.api.radio-browser.info', 'de2.api.radio-browser.info')
UA = {'User-Agent': 'RadioGuide/0.1'}
UUID = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', re.I)
PAGE = 25
PASSWORD = os.environ.get('SITE_PASSWORD', '')

app = Flask(__name__)
if os.environ.get('BEHIND_PROXY'):          # take the visitor's address from the reverse proxy
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

_lock = threading.Lock()
_cache = {}                                  # url path -> (time, data)
_hits = {}                                   # visitor address -> (minute, count)


class DirectoryError(Exception):
    pass


def directory(path, ttl=600):
    """GET a radio-browser path, cached for ttl seconds (ttl 0 = never cached)."""
    now = time.time()
    with _lock:
        c = _cache.get(path)
    if ttl and c and now - c[0] < ttl:
        return c[1]
    for host in HOSTS:
        try:
            req = urllib.request.Request('https://' + host + path, headers=UA)
            with urllib.request.urlopen(req, timeout=10) as r:
                data = json.loads(r.read(3_000_000))
            break
        except (OSError, ValueError):
            continue
    else:
        if c:                                # an old answer is better than none
            return c[1]
        raise DirectoryError()
    if ttl:
        with _lock:
            if len(_cache) >= 500:
                _cache.pop(min(_cache, key=lambda k: _cache[k][0]))
            _cache[path] = (now, data)
    return data


def web_url(u):
    u = str(u or '').strip()
    return u if re.match(r'^https?://[^\s"\'<>]{4,500}$', u, re.I) else ''


def direct(x, url):
    """Can the SoundBridge play this itself: plain http MP3 or WMA, not HLS or a playlist? Going by the directory's details."""
    return (url.lower().startswith('http://') and len(url) <= 190 and not x.get('hls')
            and str(x.get('codec') or '').upper() in ('MP3', 'WMA')
            and not urllib.parse.urlparse(url).path.lower().endswith(('.m3u', '.m3u8', '.pls')))


def station(x):
    url = web_url(x.get('url_resolved') or x.get('url'))
    return {
        'id': x.get('stationuuid', ''),
        'name': str(x.get('name') or '').strip()[:80] or 'Station',
        'url': url,
        'direct': direct(x, url),
        'icon': web_url(x.get('favicon')),
        'home': web_url(x.get('homepage')),
        'country': str(x.get('country') or ''),
        'language': str(x.get('language') or ''),
        'codec': str(x.get('codec') or ''),
        'bitrate': int(x.get('bitrate') or 0),
        'votes': int(x.get('votes') or 0),
        'tags': [t.strip() for t in str(x.get('tags') or '').split(',') if t.strip()][:4],
    }


@app.before_request
def guard():
    wrong = False
    if PASSWORD:
        given = request.authorization.password if request.authorization else None
        wrong = given is None or not hmac.compare_digest(given.encode(), PASSWORD.encode())
    if not wrong and not request.path.startswith('/api/'):
        return None
    minute, who = int(time.time() // 60), request.remote_addr or '?'
    with _lock:
        if len(_hits) > 10000:
            _hits.clear()
        m, n = _hits.get(who, (minute, 0))
        n = n + 1 if m == minute else 1
        _hits[who] = (minute, n)
    if n > 120:                  # also slows password guessing
        return jsonify(error='Too many requests. Wait a minute.'), 429
    if wrong:
        return 'Password needed', 401, {'WWW-Authenticate': 'Basic realm="Radio", charset="UTF-8"'}
    return None


@app.after_request
def headers(resp):
    resp.headers['Content-Security-Policy'] = (
        "default-src 'self'; img-src 'self' http: https:; media-src http: https:; "
        "object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    resp.headers['Referrer-Policy'] = 'no-referrer'
    return resp


@app.errorhandler(DirectoryError)
def no_directory(_e):
    return jsonify(error='The station directory cannot be reached. Try again shortly.'), 502


def app_version():
    """The repo's version and release date (bin/version.json, updated on every commit), or 'dev' without the file."""
    here = os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(here, 'version.json'), os.path.join(here, '..', 'bin', 'version.json')):  # Docker, repo
        try:
            with open(path, encoding='utf-8') as f:
                v = json.load(f)
            return str(v['version']), str(v.get('date', ''))
        except (OSError, ValueError, KeyError):
            pass
    return 'dev', ''


@app.get('/')
def index():
    version, released = app_version()
    return render_template('index.html', site=SITE_NAME, version=version, released=released)


@app.get('/favicon.ico')
def favicon():
    return app.send_static_file('app/favicon.ico')


@app.get('/manifest.webmanifest')
def manifest():
    """Name and icons used when the page is added to a home screen."""
    icons = [{'src': '/static/app/%s.png' % name, 'sizes': size, 'type': 'image/png', 'purpose': purpose}
             for name, size, purpose in (('icon-192', '192x192', 'any'), ('icon-512', '512x512', 'any'),
                                         ('icon-maskable-512', '512x512', 'maskable'))]
    resp = jsonify(name=SITE_NAME, short_name=SITE_NAME, start_url='/', display='standalone',
                   background_color='#14505c', theme_color='#14505c', icons=icons)
    resp.mimetype = 'application/manifest+json'
    return resp


@app.get('/api/stations')
def stations():
    a = request.args
    order = {'rating': 'votes', 'name': 'name'}.get(a.get('sort'), 'clickcount')
    q = {'hidebroken': 'true', 'order': order, 'reverse': 'false' if order == 'name' else 'true', 'limit': PAGE,
         'offset': max(0, min(a.get('offset', 0, type=int), 100000))}
    for ours, theirs in (('q', 'name'), ('genre', 'tag'), ('country', 'countrycode'), ('language', 'language')):
        v = a.get(ours, '').strip()[:60].lower()
        if v:
            q[theirs] = v.upper() if ours == 'country' else v
    if 'language' in q:
        q['languageExact'] = 'true'
    only = a.get('direct') == '1'
    if only:                     # the directory cannot filter on this: take bigger batches and pick from them
        q.update(limit=200, is_https='false')
    rows = directory('/json/stations/search?' + urllib.parse.urlencode(q))
    out, used = [], 0
    for s in map(station, rows):
        used += 1
        if s['url'] and (s['direct'] or not only):
            out.append(s)
            if len(out) == PAGE:
                break
    return jsonify(stations=out, more=used < len(rows) or len(rows) == q['limit'], next=q['offset'] + used)


@app.get('/api/lists/<kind>')
def lists(kind):
    order = 'hidebroken=true&order=stationcount&reverse=true'
    if kind == 'genres':
        rows = directory('/json/tags?limit=80&' + order, 86400)
        return jsonify([{'value': r['name'], 'label': r['name'], 'count': r['stationcount']} for r in rows])
    if kind == 'languages':
        rows = directory('/json/languages?limit=80&' + order, 86400)
        return jsonify([{'value': r['name'], 'label': r['name'], 'count': r['stationcount']} for r in rows])
    if kind == 'countries':
        rows = directory('/json/countries?' + order, 86400)
        return jsonify([{'value': r['iso_3166_1'], 'label': r['name'], 'count': r['stationcount']}
                        for r in rows if r.get('iso_3166_1')])
    abort(404)


@app.post('/api/played/<sid>')
def played(sid):
    """Tell the directory a station was played: it ranks stations by this."""
    if not UUID.match(sid):
        abort(404)
    directory('/json/url/' + sid, 0)
    return '', 204


GENRES = ['pop', 'rock', 'jazz', 'classical', 'dance', 'news', '80s', '90s', 'country', 'soul', 'chillout', 'talk',
          'oldies', 'electronic', 'indie', 'blues', 'reggae', 'folk', 'hits', 'classic rock']


def random_stations(genres, country):
    """Popular stations of the chosen genres (or any of them), a genre at a time, in random order."""
    tags = [g.lower() for g in genres] or list(GENRES)
    random.shuffle(tags)
    pools = []
    for tag in tags:
        q = {'hidebroken': 'true', 'order': 'clickcount', 'reverse': 'true', 'limit': 60, 'tag': tag}
        if re.match(r'^[A-Za-z]{2}$', country):
            q['countrycode'] = country.upper()
        pool = [s for s in map(station, directory('/json/stations/search?' + urllib.parse.urlencode(q))) if s['url']]
        random.shuffle(pool)
        pools.append(pool)
        if pool:
            yield pool.pop()                       # one of each genre first, so that a mix is a mix
    while any(pools):
        for pool in pools:
            if pool:
                yield pool.pop()


myradio.register(app, PASSWORD, random_stations)
