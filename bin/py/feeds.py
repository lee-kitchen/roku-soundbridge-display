"""Data helpers for the Headlines and Trains screens (no display code)."""
import datetime
import email.utils
import html
import re
import xml.etree.ElementTree as ET
from collections import OrderedDict

HEADLINE_FEEDS = OrderedDict([
    ('top', ('Top stories', 'https://feeds.bbci.co.uk/news/rss.xml')),
    ('uk', ('UK', 'https://feeds.bbci.co.uk/news/uk/rss.xml')),
    ('world', ('World', 'https://feeds.bbci.co.uk/news/world/rss.xml')),
    ('england', ('England', 'https://feeds.bbci.co.uk/news/england/rss.xml')),
    ('hampshire', ('Hampshire and IoW', 'https://feeds.bbci.co.uk/news/england/hampshire/rss.xml')),
    ('business', ('Business', 'https://feeds.bbci.co.uk/news/business/rss.xml')),
    ('technology', ('Technology', 'https://feeds.bbci.co.uk/news/technology/rss.xml')),
    ('science', ('Science and environment', 'https://feeds.bbci.co.uk/news/science_and_environment/rss.xml')),
    ('ents', ('Entertainment and arts', 'https://feeds.bbci.co.uk/news/entertainment_and_arts/rss.xml')),
    ('sport', ('Sport', 'https://feeds.bbci.co.uk/sport/rss.xml')),
])


def to_roku_text(t):
    """The Roku fonts are plain Latin: map typographic characters, drop anything else."""
    t = html.unescape(str(t))
    t = re.sub('[\u2018\u2019\u201B]', "'", t)
    t = re.sub('[\u201C\u201D]', "'", t).replace('"', "'")
    t = re.sub('[\u2013\u2014\u2212]', '-', t).replace('\u2026', '...').replace('\u00A0', ' ')
    t = ''.join(ch if (32 <= ord(ch) <= 126 or ord(ch) in (163, 176)) else ' ' for ch in t)
    return re.sub(r'\s+', ' ', t).strip()


def _pub_time(it):
    """When an RSS/Atom item was published (seconds since 1970), or None."""
    for c in it:
        if c.tag.split('}')[-1] in ('pubDate', 'published', 'updated', 'date'):
            v = (c.text or '').strip()
            try:
                return email.utils.parsedate_to_datetime(v).timestamp()
            except (TypeError, ValueError):
                pass
            try:
                return datetime.datetime.fromisoformat(v.replace('Z', '+00:00')).timestamp()
            except ValueError:
                pass
    return None


def headline_list(xml_text, mx=15, summaries=None, times=None):
    root = ET.fromstring(xml_text)
    items = root.findall('.//item')
    if not items:
        items = [e for e in root.iter() if e.tag.split('}')[-1] == 'entry']
    out = []
    for it in items:
        tn = it.find('title')
        if tn is None:
            tn = next((c for c in it if c.tag.split('}')[-1] == 'title'), None)
        if tn is None:
            continue
        t = to_roku_text(''.join(tn.itertext()))
        if t:
            out.append(t)
            if times is not None:
                times.append(_pub_time(it))
            if summaries is not None:
                dn = it.find('description')
                if dn is None:
                    dn = next((c for c in it if c.tag.split('}')[-1] in ('summary', 'description')), None)
                d = ''.join(dn.itertext()) if dn is not None else ''
                d = re.sub(r'<[^>]+>', ' ', html.unescape(d))
                summaries.append(' '.join(to_roku_text(d).split()))
        if len(out) >= mx:
            break
    return out


def split_text_lines(text, width=60, lines=2, measure=len):
    """Word-wrap into at most `lines` lines no wider than `width` (as measured by `measure`); the last is shortened with ~ if needed."""
    def fit(t):
        t = t.strip()
        if measure(t) <= width:
            return t
        while len(t) > 1 and measure(t + '~') > width:
            t = t[:-1]
        return t + '~'

    out, cur = [], ''
    words = [w for w in text.split(' ') if w]
    i = 0
    while i < len(words):
        w = fit(words[i])
        if not cur:
            cur = w
        elif measure(cur + ' ' + w) <= width:
            cur += ' ' + w
        else:
            if len(out) == lines - 1:                              # last line is full: shorten and stop
                cur = fit(cur + ' ' + ' '.join(words[i:]))
                words = []
                break
            out.append(cur)
            cur = w
        i += 1
    if cur:
        out.append(cur)
    return out


def train_list(j, mx=4):
    """Huxley departures json -> {station, services:[{time,dest,plat,status,bad}]}"""
    svc = []
    for t in (j.get('trainServices') or []):
        if not t:
            continue
        dest = ' & '.join(d.get('locationName', '') for d in (t.get('destination') or []))
        etd = str(t.get('etd') or '')
        cancelled = bool(t.get('isCancelled')) or etd == 'Cancelled'
        if cancelled:
            status = 'Cancelled'
        elif re.match(r'^\d\d:\d\d$', etd):
            status = f'Exp {etd}'
        else:
            status = etd or 'On time'
        svc.append({'time': str(t.get('std') or ''), 'dest': to_roku_text(dest), 'plat': str(t.get('platform') or ''),
                    'status': status, 'bad': cancelled or bool(re.match(r'^(Delayed|\d\d:\d\d)$', etd))})
        if len(svc) >= mx:
            break
    return {'station': to_roku_text(j.get('locationName') or ''), 'services': svc}
