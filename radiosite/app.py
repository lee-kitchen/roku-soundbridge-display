"""Public radio station guide, phase 1: search, browse and play. No login.
Station data comes from the free radio-browser.info directory and is cached here."""
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request

from flask import Flask, abort, jsonify, render_template, request

SITE_NAME = os.environ.get('SITE_NAME', 'Radio Guide')
HOSTS = ('all.api.radio-browser.info', 'de1.api.radio-browser.info', 'de2.api.radio-browser.info')
UA = {'User-Agent': 'RadioGuide/0.1'}
UUID = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', re.I)
PAGE = 25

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


def station(x):
    return {
        'id': x.get('stationuuid', ''),
        'name': str(x.get('name') or '').strip()[:80] or 'Station',
        'url': web_url(x.get('url_resolved') or x.get('url')),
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
def limit():
    if not request.path.startswith('/api/'):
        return None
    minute, who = int(time.time() // 60), request.remote_addr or '?'
    with _lock:
        if len(_hits) > 10000:
            _hits.clear()
        m, n = _hits.get(who, (minute, 0))
        n = n + 1 if m == minute else 1
        _hits[who] = (minute, n)
    if n > 120:
        return jsonify(error='Too many requests. Wait a minute.'), 429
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


@app.get('/')
def index():
    return render_template('index.html', site=SITE_NAME)


@app.get('/api/stations')
def stations():
    a = request.args
    q = {'hidebroken': 'true', 'order': 'clickcount', 'reverse': 'true', 'limit': PAGE,
         'offset': max(0, min(a.get('offset', 0, type=int), 100000))}
    for ours, theirs in (('q', 'name'), ('genre', 'tag'), ('country', 'countrycode'), ('language', 'language')):
        v = a.get(ours, '').strip()[:60].lower()
        if v:
            q[theirs] = v.upper() if ours == 'country' else v
    if 'language' in q:
        q['languageExact'] = 'true'
    rows = directory('/json/stations/search?' + urllib.parse.urlencode(q))
    out = [s for s in map(station, rows) if s['url']]
    return jsonify(stations=out, more=len(rows) == PAGE, next=q['offset'] + PAGE)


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


import myradio
myradio.register(app)

if __name__ == '__main__':
    app.run(port=int(os.environ.get('PORT', 8095)))
