"""Named banks of the Roku's 18 radio presets: save what is on the Roku now, put a saved bank back later."""
import json
import os
import re
import threading
import time

from util import CONF, DATA

PATH = os.path.join(CONF, 'presetbanks.json')
_lock = threading.Lock()
MAX_BANKS = 50


def _load():
    try:
        with open(PATH, encoding='utf-8-sig') as f:
            d = json.load(f)
        return d if isinstance(d, dict) and isinstance(d.get('banks'), list) else {'banks': []}
    except (OSError, ValueError):
        return {'banks': []}


def _store(d):
    tmp = PATH + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, PATH)


def listing(with_presets=False):
    out = []
    for b in _load()['banks']:
        o = {'id': b['id'], 'name': b['name'], 'saved': b.get('saved', 0), 'count': sum(1 for p in b['presets'] if not p.get('empty'))}
        if with_presets:
            o['presets'] = b['presets']
        out.append(o)
    return out


def _clean(presets):
    if not isinstance(presets, list) or not presets or len(presets) > 18:
        raise ValueError('Expected the 18 presets')
    out = []
    for p in presets:
        p = p if isinstance(p, dict) else {}
        name, url = str(p.get('name') or '')[:80], str(p.get('url') or '')[:400]
        if re.search(r'[\x00-\x1f]', name + url):
            raise ValueError('A preset has an invalid character')
        out.append({'name': name, 'url': url, 'empty': not (name or url) or bool(p.get('empty'))})
    while len(out) < 18:
        out.append({'name': '', 'url': '', 'empty': True})
    return out


def act(d):
    """{action: save|delete|rename, id, name, presets} -> the list of banks."""
    what = str(d.get('action') or '')
    with _lock:
        doc = _load()
        banks = doc['banks']
        name = re.sub(r'[\x00-\x1f]', '', str(d.get('name') or '')).strip()[:40]
        i = next((k for k, b in enumerate(banks) if b['id'] == str(d.get('id') or '')), -1)
        if what == 'save':
            if not name:
                raise ValueError('Give the bank a name')
            presets = _clean(d.get('presets'))
            if i < 0:
                i = next((k for k, b in enumerate(banks) if b['name'].lower() == name.lower()), -1)      # the same name replaces that bank
            if i >= 0:
                banks[i].update(name=name, presets=presets, saved=int(time.time()))
            else:
                if len(banks) >= MAX_BANKS:
                    raise ValueError('Too many saved banks: delete one first')
                banks.append({'id': format(int(time.time() * 1000), 'x'), 'name': name, 'presets': presets, 'saved': int(time.time())})
        elif what == 'delete':
            if i < 0:
                raise ValueError('No such bank')
            del banks[i]
        elif what == 'rename':
            if i < 0 or not name:
                raise ValueError('No such bank, or no name')
            banks[i]['name'] = name
        else:
            raise ValueError('Unknown action')
        _store(doc)
    return listing(True)
