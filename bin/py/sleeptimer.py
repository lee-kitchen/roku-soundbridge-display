"""Sleep timer: after the chosen time the volume fades out, playback pauses (a stream is stopped) and the volume is put back."""
import threading
import time

import rcp
from util import S

_ch = rcp.RcpChannel()               # its own connection, so a fade never holds up the display or the remote
_st = {'end': 0.0, 'total': 0, 'gen': 0, 'fading': False}
_lock = threading.Lock()
FADE = 20.0


def _run(cmds, wait=8.0):
    _ch.set_ip(str(S.cfg['ip']))
    j = _ch.get(_ch.enqueue(cmds))
    t0 = time.time()
    while not j.done and time.time() - t0 < wait:
        time.sleep(0.05)
    return j.results if j.done else []


def _val(res, name):
    for r in res:
        for ln in r:
            if ln.startswith(name + ': '):
                return ln[len(name) + 2:].strip()
    return ''


def status():
    with _lock:
        left = max(0, int(round(_st['end'] - time.time()))) if _st['end'] else 0
        return {'left': left, 'total': _st['total'], 'fading': _st['fading']}


def set_minutes(minutes):
    """0 cancels. Returns the new status."""
    with _lock:
        _st['gen'] += 1
        gen = _st['gen']
        m = max(0, min(720, int(minutes)))
        _st['end'] = time.time() + m * 60 if m else 0.0
        _st['total'] = m * 60
        _st['fading'] = False
    if m:
        threading.Thread(target=_wait, args=(gen,), daemon=True).start()
    return status()


def _alive(gen):
    return _st['gen'] == gen


def _wait(gen):
    while _alive(gen) and time.time() < _st['end']:
        time.sleep(0.5)
    if not _alive(gen):
        return
    try:
        _fade(gen)
    except Exception:
        import traceback
        with open('sleep-error.log', 'a') as f:
            f.write(traceback.format_exc())
    with _lock:
        if _alive(gen):
            _st['end'] = 0.0
            _st['total'] = 0
            _st['fading'] = False


def _fade(gen):
    res = _run(['GetTransportState', 'GetVolume'])
    state, vol = _val(res, 'GetTransportState'), _val(res, 'GetVolume')
    if not state.startswith('Play'):
        return
    try:
        v0 = int(vol)
    except ValueError:
        v0 = -1
    _st['fading'] = True
    if v0 > 0:
        steps = 10
        for i in range(1, steps + 1):
            if not _alive(gen):
                _run([f'SetVolume {v0}'])                      # cancelled part way: put the volume back
                return
            _run([f'SetVolume {max(0, round(v0 * (steps - i) / steps))}'], 3)
            time.sleep(FADE / steps)
    _run(['Pause'])
    st = _val(_run(['GetTransportState']), 'GetTransportState')
    if st.startswith('Play'):                                  # a stream cannot be paused
        _run(['Stop'])
    if v0 > 0:
        _run([f'SetVolume {v0}'])
