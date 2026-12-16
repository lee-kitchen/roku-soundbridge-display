"""The Demo: a short showcase of what the app can put on the connected Roku, with a spoken narration over arcade-style music.

The pictures are a script of scenes (SCENES below), each one a settings patch that the app's own screen engine draws, so the demo shows exactly
what a user can make. The sound is one MP3 (bin/demo/demo.mp3, made by demo_audio.py) that the Roku plays like an internet radio station; its
timeline file says when each scene starts, so the pictures follow the narration. Playing it needs no extra software; only making a new
soundtrack needs Windows (the voice) and ffmpeg."""
import json
import os
import socket
import threading
import time

from util import APP, S

DIR = os.path.join(APP, 'demo')
AUDIO = 'demo.mp3'
TIMELINE = os.path.join(DIR, 'timeline.json')
LATENCY = 1.6                    # seconds between the Roku accepting the stream and the first sound coming out (its buffering)
_lock = threading.Lock()


ARCADE = {'face': 'Press Start 2P', 'px': 24, 'bold': False, 'scroll': False, 'dir': 'left', 'align': 'center'}      # the arcade typeface (it comes with the app, in the fonts folder) for the title and the end


def _bars(style, label):
    """One scene for a progress bar style: the bar across most of the display with its name at the left."""
    return {'mode': 'custom', 'np': {'source': 'simulated', 'artist': 'Roku UI Band', 'title': 'Arcade Dreams', 'album': 'Demo', 'track': '1', 'length': '2:05', 'startAt': '0:20', 'loop': True},
            'custom': {'active': 'Demo', 'layouts': [{'name': 'Demo', 'autofit': False, 'widgets': [
                {'id': 'dt', 'type': 'text', 'x': 4, 'y': 8, 'w': 118, 'h': 16, 'font': 2, 'align': 'left', 'text': label, 'enabled': True},
                {'id': 'db', 'type': 'np-bar', 'x': 130, 'y': 10, 'w': 372, 'h': 12, 'font': 2, 'barstyle': style, 'round': style == '', 'enabled': True}]}]}}


# (id, narration or None, shortest time in seconds, settings patch, needs live weather)
def _music_screen():
    """A custom screen like one a person might build: the cover, the song with facts about it, a progress bar and a level meter."""
    from config import new_widget
    art = new_widget('np-art', 0, 0, 32, h=32)
    ta = new_widget('np-titleartist', 40, 0, 249, h=32, font=11, fmt='Artist - Album')
    ta['scroll'] = True
    tb = new_widget('np-timebar', 296, 0, 128, h=32, fmt='Elapsed / total')
    tb.update(face='Seven Segment', bold=True, sepsp=True, round=True, barstyle='blocks', when='track', align='center', valign='middle')
    vu = new_widget('np-vu', 480, 0, 24, h=32, fmt='Vertical')
    vu['noborder'] = False                                           # keep the frame, so the meter is there even when the music is quiet
    return {'name': 'Demo music', 'widgets': [art, ta, tb, vu], 'autofit': False}


FACTS_KEY = ('Roku UI Band', 'Arcade Dreams')


def seed_facts():
    """The facts for the demo's own song, so the music scene needs no internet (and no one is asked about a song that is not real)."""
    import trackinfo
    with trackinfo._lock:
        trackinfo._cache[FACTS_KEY] = {'data': {'album': 'Demo', 'year': '1984', 'genre': 'Chiptune', 'origin': 'The arcade', 'desc': 'A tune made for this demo', 'trackcount': '8'}, 'done': True}


SCENES = [
    ('title', 'Welcome to Roku U I. Your SoundBridge, reimagined for the modern age.', 6,
     {'mode': 'message', 'layout': 'big', 'lines': ['ROKU UI', '', '', ''], 'font': 3, 'align': 'center', 'lineOpts': [ARCADE, {}, {}, {}]}),
    ('ready', 'Player one. Ready.', 3,
     {'mode': 'message', 'layout': 'big', 'lines': ['PLAYER 1 - READY', '', '', ''], 'font': 3, 'align': 'center', 'lineOpts': [dict(ARCADE, px=20), {}, {}, {}]}),
    ('sprites', 'Fancy some company? Meet the sprites: little characters, like this friendly robot, that walk across your display.', 11,
     {'mode': 'sprites', 'sprites': {'character': 'robot', 'speed': 45, 'step': 4}}),
    ('lines2', 'Write your own messages on one, two or four lines, in any typeface and size, and let long text scroll by itself.', 9,
     {'mode': 'message', 'layout': 'two', 'font': 2, 'align': 'left', 'lines': ['Scrolling text, as long as you like, drifts across the display all on its own, so a long message is never cut off: this one just keeps on going, and going, and going...', 'Two lines, each with its own style', '', ''],
      'lineOpts': [{'face': '', 'px': 0, 'bold': False, 'scroll': True, 'dir': 'left', 'align': ''}, {'face': '', 'px': 0, 'bold': False, 'scroll': False, 'dir': 'left', 'align': 'center'}, {}, {}]}),
    ('lines4', None, 4,
     {'mode': 'message', 'layout': 'four', 'font': 1, 'align': 'center', 'lines': ['FOUR LINES AT ONCE', 'in small type,', 'for lots of information', 'on one screen'],
      'lineOpts': [{'face': '', 'px': 0, 'bold': True, 'scroll': False, 'dir': 'left', 'align': ''}, {}, {}, {}]}),
    ('clock1', 'Clocks, in more styles than you will ever need. Digital, flip, analogue, even binary.', 5,
     {'mode': 'clock', 'clock': {'template': 'segments'}}),
    ('clock2', None, 4, {'mode': 'clock', 'clock': {'template': 'flip'}}),
    ('clock3', None, 4, {'mode': 'clock', 'clock': {'template': 'analogue'}}),
    ('clock4', None, 4, {'mode': 'clock', 'clock': {'template': 'binary'}}),
    ('weather1', 'Live weather for your own town, with a three day forecast and the rain to come.', 6,
     {'mode': 'weather', 'weather': {'layout': 'icon', 'cycle': False}}),
    ('weather2', None, 4, {'mode': 'weather', 'weather': {'layout': 'forecast', 'cycle': False}}),
    ('weather3', None, 4, {'mode': 'weather', 'weather': {'layout': 'rain', 'cycle': False}}),
    ('np1', 'When music plays, show what it is, with level meters that dance to the beat.', 6,
     {'mode': 'nowplaying', 'np': {'source': 'simulated', 'layout': 'eq', 'artist': 'Roku UI Band', 'title': 'Arcade Dreams', 'album': 'Demo', 'track': '1', 'length': '2:05', 'startAt': '0:12', 'loop': True}}),
    ('np2', 'Or a countdown to the end of the song.', 4,
     {'mode': 'nowplaying', 'np': {'source': 'simulated', 'layout': 'countdown', 'artist': 'Roku UI Band', 'title': 'Arcade Dreams', 'album': 'Demo', 'track': '1', 'length': '2:05', 'startAt': '0:40', 'loop': True}}),
    ('np3', None, 4,
     {'mode': 'nowplaying', 'np': {'source': 'simulated', 'layout': 'segments', 'artist': 'Roku UI Band', 'title': 'Arcade Dreams', 'album': 'Demo', 'track': '1', 'length': '2:05', 'startAt': '1:00', 'loop': True}}),
    ('mycustom', 'Or design your own screen in the custom editor: the album cover, the song, a progress bar and little facts about what is playing.', 13,
     {'mode': 'custom', 'custom': {'active': 'Demo music', 'layouts': [_music_screen()]},
      'np': {'source': 'simulated', 'artist': 'Roku UI Band', 'title': 'Arcade Dreams', 'album': 'Demo', 'track': '1', 'length': '2:05', 'startAt': '0:20', 'loop': True,
             'infoOn': True, 'infoSec': 3, 'infoFacts': ['artist', 'album', 'track', 'year', 'genre', 'origin', 'about']}}),
    ('bar1', 'Progress bars come in six styles: solid, blocks, a marker, dots, ticks and a double line.', 3, _bars('', 'Solid')),
    ('bar2', None, 3, _bars('blocks', 'Blocks')),
    ('bar3', None, 3, _bars('marker', 'Marker')),
    ('bar4', None, 3, _bars('dotted', 'Dotted')),
    ('bar5', None, 3, _bars('ticks', 'Ticks')),
    ('bar6', None, 3, _bars('double', 'Double line')),
    ('count', 'Count the days to Christmas, a holiday or a birthday.', 5,
     {'mode': 'countdown'}),
    ('sample', 'This is just a sample of what your device can do. We hope you enjoyed this demo.', 6,
     {'mode': 'message', 'layout': 'two', 'font': 2, 'align': 'center', 'lines': ['This is just a sample of what your device can do', 'We hope you enjoyed this demo', '', ''],
      'lineOpts': [{'face': '', 'px': 0, 'bold': True, 'scroll': False, 'dir': 'left', 'align': ''}, {}, {}, {}]}),
    ('end', 'That is Roku U I. Free, open, and made for your SoundBridge. Thanks for watching.', 7,
     {'mode': 'message', 'layout': 'big', 'lines': ['THANK YOU', '', '', ''], 'font': 3, 'align': 'center', 'lineOpts': [ARCADE, {}, {}, {}]}),
]
NEEDS_WEATHER = {'weather1', 'weather2', 'weather3'}
SAMPLE_WEATHER = {'name': 'Sampleton', 'temp': 14.0, 'feels': 12.0, 'hum': 72, 'wind': 11, 'dir': 230.0, 'code': 2,
                  'days': [{'time': '2026-12-16', 'code': 2, 'min': 8.0, 'max': 14.0, 'pop': 20}, {'time': '2026-12-17', 'code': 61, 'min': 7.0, 'max': 11.0, 'pop': 70},
                           {'time': '2026-12-18', 'code': 1, 'min': 5.0, 'max': 10.0, 'pop': 5}]}


KINDS = ('full', 'wide', 'small', 'text')


def kind():
    """Which demo suits the connected display: full (512 x 32), wide (the 280 x 32 players), small (280 x 16) or text (the text-only players)."""
    import display
    p = display.profile()
    if p['text']:
        return 'text'
    if p['h'] < 32:
        return 'small'
    if p['w'] < 512:
        return 'wide'
    return 'full'


def files(k):
    """(soundtrack, timeline) file names for a kind of demo."""
    return ('demo.mp3', 'timeline.json') if k == 'full' else (f'demo-{k}.mp3', f'timeline-{k}.json')


def adapt(patch, w, h):
    """The scene's patch for a narrower or shorter display. The M2000 (512 x 32) is what the scenes are drawn for. Other displays get the arcade type
    sized to fit, progress bars that fit, and a music screen made of what fits."""
    if h >= 32 and w >= 512:
        return patch
    import copy
    p = copy.deepcopy(patch)
    lines = p.get('lines') or []
    for n, o in enumerate(p.get('lineOpts') or []):
        if isinstance(o, dict) and o.get('px'):
            px = int(o['px'] * min(1.0, h / 32.0) + 0.5)
            ln = len(str(lines[n])) if n < len(lines) else 1
            o['px'] = max(8, min(px, (w - 8) // max(1, ln)))               # the arcade type is as wide as it is high: no wider than the line allows
    if w < 512 and p.get('mode') == 'message':                           # a line wider than the display scrolls, so none of it is cut off
        ops = p.setdefault('lineOpts', [{} for _ in range(4)])
        for n, ln in enumerate(lines):
            if n < len(ops) and len(str(ln)) * (8 if int(p.get('font') or 2) >= 2 else 6) > w - 8:
                ops[n] = dict({'face': '', 'px': 0, 'bold': False, 'align': ''}, **dict(ops[n] or {}))
                ops[n].update(scroll=True, dir='left')
    lay = ((p.get('custom') or {}).get('layouts') or [None])[0]
    if lay and lay.get('name') == 'Demo':                                 # a progress bar scene: its name and the bar side by side
        for wd in lay['widgets']:
            if wd['type'] == 'text':
                wd.update(x=4, w=100, **({'font': 1, 'y': 4, 'h': 8} if h < 32 else {}))
            else:
                wd.update(x=110, w=w - 120, **({'y': 4, 'h': 8} if h < 32 else {}))
    elif lay and lay.get('name') == 'Demo music':                         # the music screen: the song and its time (a 16 pixel display has room for a small cover but not the meter)
        from config import new_widget
        if h < 32:
            art = new_widget('np-art', 0, 0, 16, h=16)
            ta = new_widget('np-titleartist', 20, 0, 118, h=16, font=1, fmt='Artist - Album')
            tb = new_widget('np-timebar', 146, 0, w - 148, h=16, font=1, fmt='Elapsed / total')       # the time in the small type, so the bar fits under it
            ws = [art, ta, tb]
        else:
            art = new_widget('np-art', 0, 0, 32, h=32)
            ta = new_widget('np-titleartist', 38, 0, 130, h=32, font=11, fmt='Artist - Album')
            tb = new_widget('np-timebar', 172, 0, w - 174, h=32, fmt='Elapsed / total')
            ws = [art, ta, tb]
        ta['scroll'] = True
        tb.update(sepsp=True, round=True, barstyle='blocks', when='track', align='center', valign='middle')
        lay['widgets'] = ws
    return p


SAY_SMALL = {'mycustom': 'Or design your own screen in the custom editor: a small cover, the song, a progress bar and little facts about what is playing.',
             'lines2': 'Write your own messages on one or two lines, in any typeface and size, and let long text scroll by itself.'}
SAY_WIDE = {'np1': 'When music plays, show what it is: the artist, the title and the time.',
            'weather1': 'Live weather for your own town: the temperature, the conditions, the humidity and the wind.'}
SMALL_PATCH = {'lines4': {'mode': 'message', 'layout': 'two', 'font': 2, 'align': 'center', 'lines': ['TWO LINES AT ONCE', 'in the small type', '', ''],
                          'lineOpts': [{'face': '', 'px': 0, 'bold': True, 'scroll': False, 'dir': 'left', 'align': ''}, {}, {}, {}]}}      # a 16 pixel display has room for two lines, not four
WIDE_PATCH = {                                                       # layouts of the full demo that need the full width are swapped for ones that fit 280
    'np1': {'mode': 'nowplaying', 'np': {'source': 'simulated', 'layout': 'classic', 'artist': 'Roku UI Band', 'title': 'Arcade Dreams', 'album': 'Demo', 'track': '1', 'length': '2:05', 'startAt': '0:12', 'loop': True}},
    'np2': {'mode': 'nowplaying', 'np': {'source': 'simulated', 'layout': 'wide', 'artist': 'Roku UI Band', 'title': 'Arcade Dreams', 'album': 'Demo', 'track': '1', 'length': '2:05', 'startAt': '0:40', 'loop': True}},
    'np3': {'mode': 'nowplaying', 'np': {'source': 'simulated', 'layout': 'big', 'artist': 'Roku UI Band', 'title': 'Arcade Dreams', 'album': 'Demo', 'track': '1', 'length': '2:05', 'startAt': '1:00', 'loop': True}},
    'weather1': {'mode': 'custom', 'custom': {'active': 'Demo weather', 'layouts': [{'name': 'Demo weather', 'autofit': False, 'widgets': '@wide_weather'}]}},
    'weather2': {'mode': 'weather', 'weather': {'layout': 'forecast', 'cycle': False}},
    'weather3': {'mode': 'weather', 'weather': {'layout': 'compact', 'cycle': False}},
}

TEXT_SCENES = [                                                      # for the text-only players: two lines of built-in text, no drawing
    ('title', 'Welcome to Roku U I, the free display and remote for your SoundBridge. This is the demo for text displays.', 6,
     {'mode': 'message', 'layout': 'two', 'font': 2, 'align': 'center', 'lines': ['ROKU UI', 'Demo for text displays', '', '']}),
    ('lines', 'Your display shows two lines of text. Write your own messages, and change them whenever you like.', 6,
     {'mode': 'message', 'layout': 'two', 'font': 2, 'align': 'center', 'lines': ['Write your own messages', 'on two lines, any time', '', '']}),
    ('clock', 'Or show the time.', 4, {'mode': 'clock'}),
    ('tweather', 'Live weather for your own town.', 5, {'mode': 'weather', 'weather': {'layout': 'icon', 'cycle': False}}),
    ('count', 'Count the days to Christmas, a holiday or a birthday.', 5, {'mode': 'countdown'}),
    ('remote', 'Beyond the display, the app is a full remote control. Switch between your internet radio presets, find music in your library, and control the playback and the volume from any web browser.', 8,
     {'mode': 'message', 'layout': 'two', 'font': 2, 'align': 'center', 'lines': ['Presets, music and remote', 'all from your browser', '', '']}),
    ('diag', 'And a diagnostics report that checks the health of your SoundBridge.', 5,
     {'mode': 'message', 'layout': 'two', 'font': 2, 'align': 'center', 'lines': ['Diagnostics', 'a health check for your unit', '', '']}),
    ('sample', 'This is just a sample of what your device can do. We hope you enjoyed this demo.', 6,
     {'mode': 'message', 'layout': 'two', 'font': 2, 'align': 'center', 'lines': ['Just a sample of what', 'your device can do', '', '']}),
    ('end', 'That is Roku U I. Free, open, and made for your SoundBridge. Thanks for watching.', 7,
     {'mode': 'message', 'layout': 'two', 'font': 2, 'align': 'center', 'lines': ['THANK YOU', 'Thanks for watching', '', '']}),
]
NEEDS_WEATHER.add('tweather')

_KS = {}


def _wide_weather():
    """The weather on a 280 x 32 display: what fits in that width, with the humidity and the wind."""
    from config import new_widget
    return [new_widget('wx-icon', 0, 0, 32, h=32), new_widget('wx-temp', 36, 0, 72, h=32), new_widget('wx-desc', 112, 0, 168, h=16),
            new_widget('wx-humidity', 112, 16, 84, h=16), new_widget('wx-wind', 198, 16, 82, h=16)]


def scenes_for(k):
    """The script for a kind of demo: [(id, narration or None, shortest seconds, patch)]."""
    if k not in _KS:
        if k == 'text':
            _KS[k] = TEXT_SCENES
        elif k == 'full':
            _KS[k] = SCENES
        else:
            w, h = (280, 32) if k == 'wide' else (280, 16)
            out = []
            for sid, say, mn, patch in SCENES:
                if k == 'wide' and sid in WIDE_PATCH:
                    patch = WIDE_PATCH[sid]
                    if sid == 'weather1':
                        import copy
                        patch = copy.deepcopy(patch)
                        patch['custom']['layouts'][0]['widgets'] = _wide_weather()
                if k == 'small':
                    say = SAY_SMALL.get(sid, say)
                    patch = SMALL_PATCH.get(sid, patch)
                if k == 'wide':
                    say = SAY_WIDE.get(sid, say)
                out.append((sid, say, mn, adapt(patch, w, h)))
            _KS[k] = out
    return _KS[k]


def timeline(k='full'):
    """[(id, start seconds, length)] from the soundtrack's timeline file; without it, each scene lasts its shortest time."""
    sc_ = scenes_for(k)
    try:
        with open(os.path.join(DIR, files(k)[1]), encoding='utf-8') as f:
            tl = json.load(f)
        got = {x['id']: x for x in tl['scenes']}
        if all(sc[0] in got for sc in sc_):
            return [(sc[0], float(got[sc[0]]['start']), float(got[sc[0]]['len'])) for sc in sc_], float(tl.get('total') or 0)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    t, out = 0.0, []
    for sc in sc_:
        out.append((sc[0], t, float(sc[2])))
        t += sc[2]
    return out, t


def have_audio(k=None):
    return os.path.isfile(os.path.join(DIR, files(k or kind())[0]))


def current():
    """(scene index, patch, id) for the moment, or None when no demo is running."""
    d = S.demo
    if not d:
        return None
    el = time.time() - d['t0']
    idx = 0
    for i, (_, start, ln) in enumerate(d['tl']):
        if el >= start:
            idx = i
    sc = scenes_for(d.get('kind', 'full'))[idx]
    return idx, sc[3], sc[0]


def _rcp(ip, cmd, wait=1.0):
    s = socket.create_connection((ip, 5555), timeout=4)
    try:
        s.settimeout(0.5)
        try:
            s.recv(4096)
        except socket.timeout:
            pass
        s.sendall((cmd + '\r\n').encode())
        t0, buf = time.time(), b''
        while time.time() - t0 < wait:
            try:
                b = s.recv(4096)
                if not b:
                    break
                buf += b
                if (cmd.split()[0] + ':').encode() in buf and buf.rstrip().endswith((b'OK', b'Stop', b'Play', b'Pause')) or b'Error' in buf:
                    break
            except socket.timeout:
                if (cmd.split()[0] + ':').encode() in buf:
                    break
        return buf.decode('utf-8', 'replace')
    finally:
        s.close()


def start(ip, port, wake=None):
    """Begin the demo. Returns {'ok', 'error'}. Only when the Roku is idle; the sound is started first and the pictures follow it."""
    if not ip:
        return {'ok': False, 'error': 'No Roku is connected.'}
    with _lock:
        if S.demo:
            return {'ok': True, 'error': ''}
        S.demo = {'t0': time.time() + 3600, 'tl': [], 'total': 0.0, 'playing': False, 'sample_wx': False, 'stop': False, 'kind': kind()}
    try:
        if 'stop' not in _rcp(ip, 'GetTransportState').lower():
            S.demo = None
            return {'ok': False, 'error': 'The Roku is playing something. Stop it first, then start the demo.'}
    except OSError as e:
        S.demo = None
        return {'ok': False, 'error': f'The Roku could not be asked: {e}'}
    d = S.demo
    tl, total = timeline(d['kind'])
    d['tl'], d['total'] = tl, total

    def run():
        try:
            if have_audio(d['kind']):
                import speech
                try:
                    url = speech.url_for(ip, port, files(d['kind'])[0].replace('.mp3', '.pls'), 'demo')
                    ans = _rcp(ip, 'PlayStation ' + url)
                    d['playing'] = 'OK' in ans
                except OSError:
                    d['playing'] = False
            d['t0'] = time.time() + (LATENCY if d['playing'] else 0.3)
            if wake:
                wake()
            while not d['stop'] and time.time() < d['t0'] + total - 0.4:      # stop just before the music ends: the Roku starts a finished clip again
                time.sleep(0.25)
                if wake and int((time.time() - d['t0']) * 4) % 2 == 0:
                    wake()
        finally:
            _finish(ip, d)
    threading.Thread(target=run, daemon=True).start()
    if wake:
        wake()
    return {'ok': True, 'error': ''}


def _finish(ip, d):
    """Stop the sound (if the demo started it), put the display and weather back."""
    if d.get('playing'):
        for _ in range(4):                                                # the Roku sometimes ignores a Stop sent as it finishes: ask again until it says it has stopped
            try:
                _rcp(ip, 'Stop', 0.6)
                time.sleep(0.8)
                if 'stop' in _rcp(ip, 'GetTransportState').lower():
                    break
            except OSError:
                time.sleep(0.5)
    try:
        import weather
        if weather.WX.get('demo'):
            weather.WX.update(ok=False, data=None, at=0.0, tryAt=0.0, error='')
            weather.WX.pop('demo', None)
    except ImportError:
        pass
    S.demo = None
    S.next_try = 0.0


def stop():
    d = S.demo
    if d:
        d['stop'] = True
    return {'ok': True}


def status():
    d = S.demo
    if not d:
        return {'running': False, 'have_audio': have_audio(), 'scenes': len(scenes_for(kind()))}
    el = max(0.0, time.time() - d['t0'])
    cur = current()
    return {'running': True, 'elapsed': round(el, 1), 'total': round(d['total'], 1), 'scene': cur[2] if cur else '', 'playing': d['playing'], 'have_audio': have_audio(d.get('kind')), 'scenes': len(scenes_for(d.get('kind', 'full'))), 'kind': d.get('kind', 'full')}
