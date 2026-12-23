"""Preset banks: all 18 presets kept under a name.

While the Roku UI app is running (ROKU_UI_URL) its banks are the banks, so both apps show the same ones, and a copy is
kept here for when it is not. Without it (ROKU_UI_URL empty, or never reached) they are kept in data/presetbanks.json."""
import json
import os
import urllib.request

from paths import DATA

import presetbanks
import radios
from rcpclient import RadioError

presetbanks.PATH = os.path.join(DATA, 'presetbanks.json')


def _ui(body=None):
    """Roku UI's banks, after making a change if one is given. None if it is not running."""
    if not radios.UI:
        return None
    try:
        req = urllib.request.Request(radios.UI + '/api/presetbanks', None if body is None else json.dumps(body).encode(),
                                     {'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=4) as f:
            d = json.load(f)
        if 'error' in d:
            raise RadioError(str(d['error']))
        return [b for b in d['banks'] if b.get('id') and isinstance(b.get('presets'), list)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def listing():
    """-> (banks, shared with Roku UI now, can be changed)."""
    local = presetbanks._load()
    theirs = _ui()
    if theirs is None:
        linked = bool(radios.UI and local.get('shared'))
        return presetbanks.listing(True), False, not linked
    if not local.get('shared'):                        # first meeting: hand over the banks made here
        names = {b['name'].lower() for b in theirs}
        for b in local['banks']:
            name = b['name'] + (' (Radio Guide)' if b['name'].lower() in names else '')
            theirs = _ui({'action': 'save', 'name': name, 'presets': b['presets']}) or theirs
    os.makedirs(DATA, exist_ok=True)
    presetbanks._store({'banks': theirs, 'shared': True})
    return theirs, True, True


def get(bank_id):
    b = next((b for b in listing()[0] if b['id'] == bank_id), None)
    if not b:
        raise RadioError('That bank is not there any more.')
    return b


def act(body):
    """{action: save|rename|delete, id, name, presets}"""
    _banks, shared, writable = listing()
    if not writable:
        raise RadioError('Banks are shared with Roku UI, which is not running. Start it to change them.')
    try:
        if shared:
            if _ui(body) is None:
                raise RadioError('Roku UI did not answer. Try again.')
        else:
            os.makedirs(DATA, exist_ok=True)
            presetbanks.act(body)
    except ValueError as e:
        raise RadioError(str(e))
