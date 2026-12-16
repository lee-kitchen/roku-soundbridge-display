"""The telnet 'sketch' link to the Roku (port 4444) and the partial-redraw sender."""
import math
import re
import socket
import time

from util import S


class Link:
    def __init__(self, address, port, timeout=3.0):
        self.sock = socket.create_connection((address, port), timeout=timeout)
        self.sock.setblocking(False)

    def send(self, text):
        self.sock.sendall(text.encode('utf-8'))

    def wait(self, prompt='', count=1, regex='', ms=3000):
        """Read until `prompt` has appeared `count` times (or the regex matches); raise if that takes longer than ms."""
        acc = ''
        end = time.time() + ms / 1000.0
        rx = re.compile(regex) if regex else None
        while time.time() < end:
            try:
                while True:
                    b = self.sock.recv(16384)
                    if not b:
                        raise RuntimeError('connection closed by the Roku')
                    acc += b.decode('utf-8', errors='replace')
            except (BlockingIOError, InterruptedError):
                pass
            if prompt and acc.count(prompt) >= count:
                return acc
            if rx and rx.search(acc):
                return acc
            time.sleep(0.015)
        raise RuntimeError('the Roku did not respond in time')

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def connect_shell():
    if S.shell:
        return
    link = Link(S.cfg['ip'], 4444)
    try:
        link.wait('SoundBridge>')
        link.send('sketch\r\n'); link.wait('sketch>')
        link.send('encoding utf8\r\n'); link.wait('sketch>')
    except Exception:
        link.close()
        raise
    S.shell = link
    S.marquee = False
    S.last_ping = time.time()
    import display, threading
    if S.cfg.get('model') == 'auto' and not display.DET['model'] and time.time() - display.DET['at'] > 300:
        display.DET['at'] = time.time()
        threading.Thread(target=display.detect, daemon=True).start()


def close_shell():
    if S.shell:
        S.shell.close()
    S.shell = None
    S.marquee = False
    S.fresh = True
    S.prev_elems = {}
    S.prev_group = None


def send_batch(cmds):
    import display
    if display.profile()['text']:                       # M500: a character display, so only font and text commands
        cmds = [c for c in cmds if c.split(' ', 1)[0] in ('font', 'text', 'clear')]
        if not cmds:
            return
    if display.width() < 512:                           # the unit centres 'text c' on its own panel: on a narrower display (chosen, or a smaller model) work the x out here
        import fonts
        W, fnt, out = display.width(), 2, []
        for c in cmds:
            if c.startswith('font '):
                try:
                    fnt = int(c[5:].split()[0])
                except ValueError:
                    pass
            elif c.startswith('text c '):
                try:
                    y, rest = c[7:].split(' ', 1)
                    txt = rest[1:rest.rindex('"')]
                    c = f'text {max(0, (W - fonts.text_w(txt, fnt)) // 2)} {y} {rest}'
                except (ValueError, IndexError):
                    pass
            out.append(c)
        cmds = out
    # long drawings (custom fonts can be hundreds of rectangles) go in chunks so each wait stays within its timeout
    for i in range(0, len(cmds), 60):
        chunk = cmds[i:i + 60]
        S.shell.send('\r\n'.join(chunk) + '\r\n')
        S.shell.wait('sketch>', count=len(chunk), ms=max(3000, 1500 + 60 * len(chunk)))


def transition_out(name):
    """The old screen leaves; the new one is drawn by send_to_roku afterwards."""
    if not S.shell:
        return
    if name == 'wipe-right':
        send_batch(['color 0'])
        for x in range(0, 512, 64):
            send_batch([f'rect {x} 0 64 32'])
        send_batch(['color 1'])
    elif name == 'wipe-left':
        send_batch(['color 0'])
        for x in range(448, -1, -64):
            send_batch([f'rect {x} 0 64 32'])
        send_batch(['color 1'])
    elif name == 'wipe-centre':
        send_batch(['color 0'])
        for d in range(0, 256, 32):
            send_batch([f'rect {224 - d} 0 32 32', f'rect {256 + d} 0 32 32'])
        send_batch(['color 1'])
    elif name == 'wipe-edges':
        send_batch(['color 0'])
        for d in range(0, 256, 32):
            send_batch([f'rect {d} 0 32 32', f'rect {480 - d} 0 32 32'])
        send_batch(['color 1'])
    elif name == 'fade':
        for r in (0, 2, 1, 3):
            c = ['color 0'] + [f'rect 0 {y} 512 1' for y in range(r, 32, 4)] + ['color 1']
            send_batch(c)
            time.sleep(0.015)
    elif name == 'scroll-left':
        for _ in range(8):
            send_batch(['blit 0 0 64 0 448 32', 'color 0', 'rect 448 0 64 32', 'color 1'])
    elif name == 'scroll-right':
        for _ in range(8):
            send_batch(['blit 64 0 0 0 448 32', 'color 0', 'rect 0 0 64 32', 'color 1'])
    elif name == 'scroll-up':
        for _ in range(4):
            send_batch(['blit 0 0 0 8 512 24', 'color 0', 'rect 0 24 512 8', 'color 1'])
    elif name == 'scroll-down':
        for _ in range(4):
            send_batch(['blit 0 8 0 0 512 24', 'color 0', 'rect 0 0 512 8', 'color 1'])


def _erase(cmds, e):
    cmds += ['color 0', f"rect {e['x']} {e['y']} {e['w']} {e['h']}", 'color 1']


def send_to_roku():
    """Partial redraw: only elements whose content changed are erased and redrawn. A full clear + redraw happens on (re)connect,
    when the screen 'group' changes, or for marquee groups."""
    import display
    connect_shell()
    textonly = display.profile()['text']
    elems = S.elems
    group = S.group
    clr = S.clear_next
    S.clear_next = False                         # taken now, so a request that arrives while this draw is being sent is not lost
    full = textonly or S.fresh or S.full_redraw or clr or group != S.prev_group or group.startswith('marquee')
    cmds = []
    if full:
        if S.marquee:
            cmds.append('marquee -stop')
        if S.fresh or clr:                           # wipe every pixel first (the Roku's own screen can leave some behind), twice with a pause in case it is still painting
            for _ in range(2):
                send_batch(['clear', 'color 0', f'rect 0 0 {display.width()} 32', 'color 1'])
                time.sleep(0.2)
        cmds += ['clear', 'color 1']
        for e in elems:
            cmds += e['cmds']
    else:
        new_ids = {e['id'] for e in elems}
        for eid, pe in list(S.prev_elems.items()):
            if eid not in new_ids:
                _erase(cmds, pe)
        draws = []                                   # every changed element is erased first, then all of them are drawn, so e.g. both digits of 29 -> 30 clear together
        for e in elems:
            p = S.prev_elems.get(e['id'])
            if p and p['key'] == e['key']:
                continue
            if p and e.get('incFrom') and p['key'] == e['incFrom']:           # incremental update (blit)
                draws += e['inc']
                continue
            if p and (p['x'] != e['x'] or p['y'] != e['y'] or p['w'] != e['w'] or p['h'] != e['h']):
                ux = min(p['x'], e['x']); uy = min(p['y'], e['y'])
                ur = max(p['x'] + p['w'], e['x'] + e['w']); ub = max(p['y'] + p['h'], e['y'] + e['h'])
                _erase(cmds, {'x': ux, 'y': uy, 'w': ur - ux, 'h': ub - uy})
            else:
                _erase(cmds, e)
            draws += e['cmds']
        cmds += draws
    if full and S.reveal and S.reveal.startswith('wipe-'):
        # reveal the new screen piece by piece in the wipe direction instead of all at once
        send_batch(['color 1'])
        mid = lambda e: e['x'] + e['w'] / 2
        if S.reveal == 'wipe-right':
            srt = sorted(elems, key=lambda e: e['x'])
        elif S.reveal == 'wipe-left':
            srt = sorted(elems, key=lambda e: -(e['x'] + e['w']))
        elif S.reveal == 'wipe-centre':
            srt = sorted(elems, key=lambda e: abs(mid(e) - display.width() / 2))
        else:
            srt = sorted(elems, key=lambda e: -abs(mid(e) - display.width() / 2))
        per = max(1, int(math.ceil(len(srt) / 8.0)))
        for i in range(0, len(srt), per):
            chunk = []
            for e in srt[i:i + per]:
                chunk += e['cmds']
            if chunk:
                send_batch(chunk)
                time.sleep(0.02)
    elif cmds:
        send_batch(cmds)
    S.reveal = None
    S.marquee = group.startswith('marquee')
    S.prev_elems = {e['id']: e for e in elems}
    S.prev_group = group
    S.fresh = False
    S.last_ping = time.time()


def release_display():
    if not S.shell:
        return
    try:
        if S.marquee:
            S.shell.send('marquee -stop\r\n'); S.shell.wait('sketch>')
        S.shell.send('quit\r\n'); S.shell.wait('SoundBridge>', ms=1500)
    except Exception:
        pass
    close_shell()
