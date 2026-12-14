"""Live audio levels from the Roku (RCP GetVizDataFreq / GetVizDataScope): 16 frequency bands and 128 waveform samples of what is playing now.
A background thread polls only while a visualiser is on the display (draw_eq calls want()), on its own connection so it never delays the display loop."""
import threading
import time

import rcp
from util import S

CH = rcp.RcpChannel()
_want = {'at': 0.0, 'scope': False, 'vu': False}
_data = {'freq': None, 'scope': None, 'vu': None, 'at': 0.0}
_started = [False]
_beat = {'avg': 0.0, 'at': 0.0, 'n': 0}
_peak = {'freq': 60.0, 'scope': 24.0, 'vu': 60.0}                    # slow auto-gain: loud and quiet tracks both fill the display


def want(scope=False, vu=False):
    """A visualiser is being drawn: keep polling for a few seconds. Returns True while real levels are fresh."""
    _want['at'] = time.time()
    _want['scope'] = _want['scope'] or scope
    _want['vu'] = _want['vu'] or vu
    if not _started[0]:
        _started[0] = True
        threading.Thread(target=_loop, daemon=True).start()
    return time.time() - _data['at'] < 1.5 and _data['freq'] is not None


def _hex(lines, cmd):
    """The bytes of a GetVizData reply: a 'data bytes: n' line, then the hex."""
    for i, ln in enumerate(lines):
        if ln.startswith(cmd + ': data bytes') and i + 1 < len(lines):
            h = lines[i + 1].strip()
            try:
                return list(bytes.fromhex(h))
            except ValueError:
                return None
    return None


def _loop():
    while True:
        if time.time() - _want['at'] > 3:
            _want['scope'] = _want['vu'] = False
            time.sleep(0.3)
            continue
        try:
            CH.set_ip(str(S.cfg['ip']))
            cmds = ['GetVizDataFreq'] + (['GetVizDataScope'] if _want['scope'] else []) + (['GetVizDataVU'] if _want['vu'] else [])
            job = CH.get(CH.enqueue(cmds))
            t0 = time.time()
            while not job.done and time.time() - t0 < 4:
                time.sleep(0.01)
            if job.error or not job.done:
                _data['freq'] = None
                time.sleep(1)
                continue
            f = _hex(job.results[0], 'GetVizDataFreq') if job.results else None
            sc = vu = None
            for r in job.results[1:]:
                sc = _hex(r, 'GetVizDataScope') or sc
                vu = _hex(r, 'GetVizDataVU') or vu
            if vu and len(vu) >= 2:
                _data['vu'] = vu[:2]
            if f:
                _data['freq'] = f
                _data['at'] = time.time()
                _detect_beat(f)
            if sc:
                _data['scope'] = sc
        except Exception:
            _data['freq'] = None
            time.sleep(1)
        time.sleep(0.02)


def _detect_beat(f):
    """A beat is the bass (lowest bands) jumping well above its recent average, at most about six a second."""
    e = sum(f[:3]) / 3.0
    b = _beat
    b['avg'] = e if b['n'] == 0 else b['avg'] * 0.9 + e * 0.1
    b['n'] += 1
    now = time.time()
    if e > b['avg'] * 1.3 and e > 12 and now - b['at'] > 0.17:
        b['at'] = now


def beat(decay=0.28):
    """0..1: 1 at the moment of a beat, fading to 0 over `decay` seconds (None when there are no live levels)."""
    if time.time() - _data['at'] > 1.5 or _data['freq'] is None:
        return None
    return max(0.0, 1.0 - (time.time() - _beat['at']) / decay)


def bands(n):
    """n levels 0..1 across the spectrum (the Roku's 16 bands, stretched or merged to n)."""
    f = _data['freq']
    if not f:
        return None
    _peak['freq'] = max(40.0, _peak['freq'] * 0.995, float(max(f)))
    out = []
    for i in range(n):
        a = i * len(f) / n
        b = max(a + 1e-6, (i + 1) * len(f) / n)
        lo, hi = int(a), min(len(f), int(b) + (1 if b % 1 else 0))
        seg = f[lo:max(hi, lo + 1)]
        out.append(min(1.0, (sum(seg) / len(seg)) / _peak['freq']))
    return out


def wave(n):
    """n waveform levels 0..1 (distance from the centre line) across the display."""
    sc = _data['scope']
    if not sc:
        return bands(n)
    dev = [abs(v - 128) for v in sc]
    _peak['scope'] = max(16.0, _peak['scope'] * 0.995, float(max(dev)))
    out = []
    for i in range(n):
        a = i * len(dev) // n
        b = max(a + 1, (i + 1) * len(dev) // n)
        seg = dev[a:b]
        out.append(min(1.0, max(seg) / _peak['scope']))
    return out


def vu():
    """(left, right) levels 0..1, or None."""
    v = _data['vu']
    if not v:
        return None
    _peak['vu'] = max(40.0, _peak['vu'] * 0.998, float(max(v)))
    return tuple(min(1.0, x / _peak['vu']) for x in v)
