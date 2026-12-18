"""Shared helpers and global state for the Roku display UI."""
import contextlib
import json
import os
import re
import threading
import time
from datetime import datetime

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))       # the bin folder (ui.html, fontmetrics.json, pwa, menuicons live here)
ROOT = os.path.dirname(APP)                                               # the roku folder (your settings live here unless ROKU_DATA is set)
DATA = os.environ.get('ROKU_DATA') or ROOT                              # your own files: config, secrets, images, sprites, fonts, icons (a Docker volume when ROKU_DATA is set)
CONF = os.path.join(DATA, 'app_config')                                   # your settings and secrets (roku-config.json, playlists, short links, tokens ...)
_CONF_FILES = ('roku-config.json', 'playlists.json', 'presetbanks.json', 'shortlinks.json', 'standby.json', 'ha-token.txt', 'mqtt-password.txt', 'rail-token.txt')
try:
    os.makedirs(CONF, exist_ok=True)
    for _f in _CONF_FILES:                                                # an older install kept these in the data folder itself: move them in once
        if os.path.isfile(os.path.join(DATA, _f)) and not os.path.exists(os.path.join(CONF, _f)):
            os.replace(os.path.join(DATA, _f), os.path.join(CONF, _f))
except OSError:
    pass
LOCK = threading.RLock()                                                  # guards cfg + scene state shared by the display loop and the web threads
_SAVE_LOCK = threading.Lock()                                             # one save at a time (several web threads can save the same file at once)


def save_json(path, data, **dump_args):
    """Write data to path as JSON without ever leaving a half-written file: it goes to a temporary file first, which then
    replaces the old one in a single step. A power cut or crash mid-save leaves the previous file whole."""
    with _SAVE_LOCK:
        for attempt in range(3):
            try:
                text = json.dumps(data, **dump_args)                      # made into text first, so a failure here touches no file
                break
            except RuntimeError:                                          # another thread changed the data while it was being read: read it again
                if attempt == 2:
                    raise
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())                                          # on the disk, not just in the cache, before it replaces the old file
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:                                       # Windows: a virus scanner or the indexer has the file open for a moment
                if attempt == 4:
                    raise
                time.sleep(0.1)

def app_version():
    """The app's version and release date from bin/version.json (written by the pre-commit hook); 'dev' if the file is missing."""
    try:
        import json
        with open(os.path.join(APP, 'version.json'), encoding='utf-8') as f:
            v = json.load(f)
        return {'version': str(v.get('version', 'dev')), 'date': str(v.get('date', ''))}
    except (OSError, ValueError):
        return {'version': 'dev', 'date': ''}



_TL = threading.local()


@contextlib.contextmanager
def cfg_override(c):
    """For this thread only, `S.cfg` is c (the screens page draws pictures of screens with their own settings on the display thread, and the web threads must go on seeing the real config)."""
    old = getattr(_TL, 'cfg', None)
    _TL.cfg = c
    try:
        yield
    finally:
        _TL.cfg = old


class State:
    """Mutable global state (one instance, `S`)."""
    _cfg = None

    @property
    def cfg(self):
        o = getattr(_TL, 'cfg', None)
        return o if o is not None else self._cfg

    @cfg.setter
    def cfg(self, v):
        self._cfg = v
    config_path = os.environ.get('ROKU_CONFIG') or os.path.join(CONF, 'roku-config.json')
    html_path = os.path.join(APP, 'ui.html')
    full_redraw = False
    clear_next = False                     # the next draw starts from a cleared display (a layout was just chosen)
    # display link
    shell = None
    marquee = False
    scene = []                # flat command list (page preview)
    elems = []
    group = ''
    prev_elems = {}
    prev_group = None
    last_hash = None
    fresh = True
    last_error = ''
    next_try = 0.0
    last_ping = 0.0
    reveal = None
    pl_last_idx = -9
    # now playing
    np = {'state': '', 'fields': {}, 'el': '', 'tot': '', 'artist': '', 'title': ''}
    stream_title = ''                      # the track the radio stream itself reports (ICY metadata), via the relay
    radio_headers = {}
    own_prev = False                       # the Roku's own now-playing screen was being shown on the last pass
    blank = False                          # the display is switched off from the remote's power button
    demo = None                            # while the Demo runs: {'t0', 'tl', 'total', 'playing', ...} (see demo.py)
    diag = None                            # while the diagnostics run: {'n', 'total', 'label', 'done', 'until'}, drawn on the display by screens.add_diag_scene
    wait_text = ''                         # what the "selecting" message says ('' = the track message)
    wait_until = 0.0                       # while now < this, the display says it is selecting a track (set when the skip buttons are pressed)
    wait_ref = ('', 0, 0.0)                # the track (title, elapsed seconds) and the time when it was pressed: the message ends when the track changes
    vol_until = 0.0                        # while now < this, the display shows the volume bar (vol_val)
    vol_val = 0
    standby = False                        # the power button was pressed: the display shows the standby Screen until it is pressed again
    standby_at = 0.0
    fonttest = None                        # {'font', 'set', 'page'} while the character-set test pages are on the Roku's display
    pause_until = 0.0                      # while now < this, the display is handed back to the Roku's own screen
    station_name = ''                      # the radio station started from this app (streams carry no title of their own)
    np_at = 0.0
    sim_start = time.time()
    pl_start = time.time()
    pl_now = {'idx': -1, 'left': 0}


S = State()


def now():
    return datetime.now()


def mono():
    return time.time()


def format_text(t):
    t = str(t).replace('"', "'")
    return re.sub(r'[\r\n]+', ' ', t)


def format_fit(t, mx=28):
    t = str(t)
    return t[:mx - 1] + '~' if len(t) > mx else t


def new_elem(eid, x, y, w, h, cmds):
    """An element: the area to erase (x y w h) and the sketch commands that draw it."""
    cmds = [str(c) for c in cmds]
    return {'id': eid, 'x': int(x), 'y': int(y), 'w': int(w), 'h': int(h), 'cmds': cmds,
            'key': '\n'.join(cmds) + f'|{int(x)},{int(y)},{int(w)},{int(h)}'}


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def to_int(v, default=0):
    try:
        if isinstance(v, bool):
            return int(v)
        if v is None or v == '':
            return default
        return int(float(v))
    except (TypeError, ValueError):
        return default


def to_bool(v):
    if isinstance(v, str):
        return v.strip().lower() in ('1', 'true', 'yes', 'on')
    return bool(v)


def ps_round(v):
    """Banker's rounding (half to even), which the layout maths relies on."""
    return int(round(v))


pint = ps_round          # an int cast that rounds half to even (Python's own int() truncates)


FONT_H = {1: 8, 2: 16, 3: 32, 11: 16, 12: 16, 14: 16}
FONT_ADV = {1: 6, 2: 8, 3: 14, 11: 8, 12: 8, 14: 7}
COLON_CELL = {1: 4, 2: 5, 3: 8, 11: 5, 12: 6, 14: 4}
TRANSITIONS = ('cut', 'fade', 'wipe-right', 'wipe-left', 'wipe-centre', 'wipe-edges',
               'scroll-left', 'scroll-right', 'scroll-up', 'scroll-down')
