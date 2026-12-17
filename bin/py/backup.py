"""Back up and restore the app's own settings: the layout config, playlists, short links, standby playlist and the pictures, sprites, icons and screens you made.
One JSON file, so it is easy to keep. The Home Assistant token and the program itself are not included."""
import base64
import json
import os
import re
import time

from util import CONF, DATA

FILES = ('roku-config.json', 'devices.json', 'playlists.json', 'shortlinks.json', 'standby.json', 'presetbanks.json')
DIRS = ('screens', 'sprites', 'images', 'icons')
SAFE = re.compile(r'^[\w .,()&\'-]+$')
SKIP = ('thumbs.db', 'desktop.ini', '.ds_store')              # Windows and Mac housekeeping files
MAX_BYTES = 40 * 1024 * 1024


def _where(rel):
    """Where a backed-up name lives on disk: the settings files are in app_config, the picture folders in the data folder."""
    return os.path.join(CONF, rel) if rel in FILES else os.path.join(DATA, *rel.split('/'))


def _paths():
    for f in FILES:
        if os.path.isfile(os.path.join(CONF, f)):
            yield f
    for d in DIRS:
        for root, _dirs, names in os.walk(os.path.join(DATA, d)):
            for n in names:
                if n.lower() in SKIP:
                    continue
                yield os.path.relpath(os.path.join(root, n), DATA).replace(os.sep, '/')


def make():
    files = {}
    for rel in _paths():
        with open(_where(rel), 'rb') as f:
            files[rel] = base64.b64encode(f.read()).decode('ascii')
    return {'rokuUiBackup': 1, 'made': time.strftime('%Y-%m-%d %H:%M:%S'), 'files': files}


def _ok(rel):
    parts = rel.split('/')
    if not rel or rel.startswith('/') or chr(92) in rel or any(p in ('', '.', '..') or not SAFE.match(p) for p in parts):
        return False
    return rel in FILES or (len(parts) >= 2 and parts[0] in DIRS and len(parts) <= 6)


def restore(obj):
    """Put the files of a backup back. The current config is kept as roku-config.before-restore.json first. Returns the names written."""
    if not isinstance(obj, dict) or obj.get('rokuUiBackup') != 1 or not isinstance(obj.get('files'), dict):
        raise ValueError('that is not a backup file made by this app')
    todo, total = [], 0
    for rel, b64 in obj['files'].items():
        if not _ok(rel):
            raise ValueError('the backup holds a file name that is not allowed: ' + str(rel)[:60])
        if rel.rsplit('/', 1)[-1].lower() in SKIP:
            continue
        data = base64.b64decode(b64, validate=True)
        total += len(data)
        if total > MAX_BYTES:
            raise ValueError('the backup is too big')
        todo.append((rel, data))
    cfg = os.path.join(CONF, 'roku-config.json')
    if os.path.isfile(cfg):
        with open(cfg, 'rb') as f, open(os.path.join(CONF, 'roku-config.before-restore.json'), 'wb') as g:
            g.write(f.read())
    for rel, data in todo:
        p = _where(rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(data)
    return [r for r, _ in todo]
