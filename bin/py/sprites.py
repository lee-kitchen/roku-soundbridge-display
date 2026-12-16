"""8-bit style sprites and the Chase scene, drawn with rectangles (2x scale = 32 px tall)."""
import display
import random
import time

from rectcover import cover
from util import S, new_elem

SPRITE_DEFS = {}


_VW = [512]                                                  # the width the characters walk across, in 32 px high drawing units (wider on a smaller display: see add_sprite_scene)

def _def(name, base, legs_a, legs_b):
    SPRITE_DEFS[name] = {'A': list(base) + list(legs_a), 'B': list(base) + list(legs_b)}


_def('explorer', ['................', '......####......', '.....######.....', '....########....', '..############..',
                  '......####......', '.....#.##.#.....', '.....######.....', '......####......', '...##########...',
                  '..#.########.#..', '..#.########.#..', '....########....'],
     ['....##....##....', '....##....##....', '...###....###...'], ['.....##..##.....', '......####......', '.....###.###....'])
_def('wizard', ['.......##.......', '......####......', '......####......', '.....######.....', '....########....',
                '..############..', '......####......', '.....#.##.#.....', '.....######.....', '....########....',
                '...##########...', '...##########...', '..############..', '..############..', '..############..'],
     ['...##......##...'], ['.....##..##.....'])
_def('ghost', ['......####......', '....########....', '...##########...', '..############..', '..##..####..##..',
               '..##..####..##..', '..############..', '..############..', '..############..', '..############..',
               '..############..', '..############..', '..############..', '..############..'],
     ['..############..', '..###..##..###..'], ['..############..', '...##..##..##...'])
_def('robot', ['.......##.......', '.......##.......', '....########....', '...##########...', '...##..##..##...',
               '...##########...', '....########....', '......####......', '..############..', '.##.########.##.',
               '.##.########.##.', '.##.########.##.', '....########....'],
     ['....##....##....', '....##....##....', '...####..####...'], ['.....##..##.....', '.....##..##.....', '....###..###....'])
_def('alien', ['................', '................', '................', '................', '....#......#....',
               '.....#....#.....', '....########....', '...##.####.##...', '..############..', '..#.########.#..',
               '..#.#......#.#..'],
     ['.....##..##.....', '...##......##...', '................', '................', '................'],
     ['....##....##....', '.....##..##.....', '................', '................', '................'])
_def('scared', ['......####......', '....########....', '...##########...', '..############..', '..###..##..###..',
                '..###..##..###..', '..############..', '..############..', '..#.##.##.##.#..', '..############..',
                '..############..', '..############..', '..############..', '..############..'],
     ['..############..', '..###..##..###..'], ['..############..', '...##..##..##...'])
SPRITE_DEFS['chomper'] = {
    'A': ['......####......', '....########....', '...##########...', '..############..', '..############..', '.##############.',
          '.##############.', '.##############.', '.##############.', '.##############.', '.##############.', '..############..',
          '..############..', '...##########...', '....########....', '......####......'],
    'B': ['......####......', '....########....', '...##########...', '..############..', '..###########...', '.###########....',
          '.##########.....', '.########.......', '.########.......', '.##########.....', '.###########....', '..###########...',
          '..############..', '...##########...', '....########....', '......####......'],
    'C': ['......####......', '....########....', '...#########....', '..#########.....', '..########......', '.#######........',
          '.######.........', '.#####..........', '.#####..........', '.######.........', '.#######........', '..########......',
          '..#########.....', '...#########....', '....########....', '......####......'],
}
SPRITE_DEFS['chomper']['D'] = SPRITE_DEFS['chomper']['B']

# ---- Christmas set (16x16, two frames each)
def _sparse(rows):
    """{row: pattern} -> 16 rows, blank where not given."""
    return [rows.get(i, '.' * 16) for i in range(16)]


_def('snowflake', [],
     _sparse({0: '.......##.......', 1: '...#...##...#...', 2: '....#..##..#....', 3: '.....#.##.#.....', 4: '......####......', 5: '.......##.......', 6: '.......##.......',
              7: '.##############.', 8: '.##############.', 9: '.......##.......', 10: '.......##.......', 11: '......####......', 12: '.....#.##.#.....',
              13: '....#..##..#....', 14: '...#...##...#...', 15: '.......##.......'}),
     _sparse({0: '#..............#', 1: '.##..........##.', 2: '..##........##..', 3: '...##......##...', 4: '....##....##....', 5: '.....##..##.....', 6: '......####......',
              7: '.......##.......', 8: '.......##.......', 9: '......####......', 10: '.....##..##.....', 11: '....##....##....', 12: '...##......##...', 13: '..##........##..',
              14: '.##..........##.', 15: '#..............#'}))
_def('flake', [],
     _sparse({3: '.......##.......', 4: '.......##.......', 5: '.......##.......', 6: '.......##.......', 7: '...##########...', 8: '...##########...',
              9: '.......##.......', 10: '.......##.......', 11: '.......##.......', 12: '.......##.......'}),
     _sparse({3: '...##......##...', 4: '....##....##....', 5: '.....##..##.....', 6: '......####......', 7: '.......##.......', 8: '.......##.......',
              9: '......####......', 10: '.....##..##.....', 11: '....##....##....', 12: '...##......##...'}))
_def('sparkle', [],
     _sparse({2: '.......##.......', 3: '.......##.......', 4: '.......##.......', 5: '......####......', 6: '......####......', 7: '..############..', 8: '..############..',
              9: '......####......', 10: '......####......', 11: '.......##.......', 12: '.......##.......', 13: '.......##.......'}),
     _sparse({5: '.......##.......', 6: '......####......', 7: '.....######.....', 8: '.....######.....', 9: '......####......', 10: '.......##.......'}))
_def('snowman', ['......####......', '......####......', '....########....', '.....######.....', '....########....', '....##.##.##....', '....########....', '.....######.....'],
     ['..#.########.#..', '...##########...', '..############..', '..############..', '..############..', '...##########...', '....########....'],
     ['...##########...', '..############..', '#.############.#', '#.############.#', '..############..', '...##########...', '....########....'])
_def('santa', ['.......##.......', '......####......', '.....######.....', '....########....', '..############..', '.....#.##.#.....', '....########....', '...##########...',
               '...##########...', '....########....', '..############..', '..#.########.#..', '..############..', '...##########...'],
     ['....##....##....', '...###....###...'], ['.....##..##.....', '......####......'])
_def('reindeer', ['..........#..#..', '..........#.#...', '.........#####..', '.........#####.#', '.........#####..', '.........###....', '#.########......', '.#############..',
                  '..############..', '..############..'],
     ['..##........##..', '..##........##..', '.##.........##..', '.##.........##..'], ['...##......##...', '....##....##....', '....##....##....', '...###....###...'])
_TREE = ['.......##.......', '.......##.......', '......####......', '.....######.....', '......####......', '.....######.....', '....########....', '...##########...', '.....######.....',
         '....########....', '...##########...', '..############..', '.##############.', '.......##.......', '.......##.......']
_def('tree', _TREE[:4], _TREE[4:], [r if i not in (1, 3, 6, 8) else r[:5] + '.' + r[6:9] + '.' + r[10:] for i, r in enumerate(_TREE[4:])])
XMAS = ['snowflake', 'flake', 'sparkle', 'snowman', 'santa', 'reindeer', 'tree']
PLAIN = ['explorer', 'wizard', 'ghost', 'robot', 'alien']
CHARACTERS = PLAIN + XMAS + ['chomper']

_rect_cache = {}
_BUILTIN_DEFS = dict(SPRITE_DEFS)                  # the built-in drawings (the library is seeded from these)
_lib_stamp = {}


def _norandom(name):
    try:
        import splib
        d = splib.load(name)
        return bool(d and d.get('norandom'))
    except Exception:
        return False


def lib_names():
    try:
        import splib
        return splib.names()
    except Exception:
        return []


def ensure_def(name):
    """Make a library sprite usable by the fast drawing path (16 px wide, two frames, drawn at 2x). False if it needs the general one."""
    import splib
    d = splib.load(name)
    if not d or not d['states']:
        return False
    if name in _BUILTIN_DEFS and name not in _lib_stamp and splib.read_meta(name).get('builtin') and 'C' in _BUILTIN_DEFS[name]:
        return True                                                       # the chomper's four frames stay as drawn in code
    if d['w'] > 16 or d['h'] > 16 or d['scale'] != 2:
        return False
    state = 'walk' if 'walk' in d['states'] else sorted(d['states'])[0]
    fr = d['states'][state]
    a = [r.ljust(16, '.')[:16] for r in fr[0]]
    b = [r.ljust(16, '.')[:16] for r in (fr[1] if len(fr) > 1 else fr[0])]
    key = (id(d),)
    if _lib_stamp.get(name) != key:
        _lib_stamp[name] = key
        SPRITE_DEFS[name] = {'A': a, 'B': b}
        for k in [k for k in _rect_cache if k[0] == name]:
            del _rect_cache[k]
    return True


def _lib_cmds(d, state, idx, direction, x, y, clip_lo=0, clip_hi=None):
    """Rectangles for any library sprite frame at screen (x, y), scaled, flipped for direction, clipped to clip_lo..clip_hi horizontally."""
    clip_hi = _VW[0] if clip_hi is None else clip_hi
    from rectcover import cover
    import re
    runs_y = {}
    fr = d['states'][state]
    rows = fr[idx % len(fr)]
    w, sc = d['w'], d['scale']
    key = ('lib', d['name'], state, idx % len(fr), direction, id(d))
    if key not in _rect_cache:
        rr = [r[::-1] for r in rows] if direction < 0 else rows
        if w <= 32:
            masks = [sum(1 << c for c, ch in enumerate(r) if ch == '#') for r in rr]
            flat = cover(masks, w)
            _rect_cache[key] = [(flat[i], flat[i + 1], flat[i + 2], flat[i + 3]) for i in range(0, len(flat), 4)]
        else:                                                    # wide sprites: horizontal runs, merged downwards when identical (the greedy cover only handles 32 columns)
            runs = {}
            done = []
            for y, r in enumerate(rr):
                cur = {(m.start(), m.end() - m.start()) for m in re.finditer(r'#+', r)}
                for k in list(runs):
                    if k not in cur:
                        x0, w0 = k
                        done.append((x0, runs.pop(k), w0, y - runs_y[k]))
                for k in cur:
                    if k not in runs:
                        runs[k] = y
                        runs_y[k] = y
            for k, y0 in runs.items():
                done.append((k[0], y0, k[1], len(rr) - y0))
            _rect_cache[key] = done
    out = []
    for qx, qy, qw, qh in _rect_cache[key]:
        rx, ry, rw, rh = x + qx * sc, y + qy * sc, qw * sc, qh * sc
        if rx + rw <= clip_lo or rx >= clip_hi or ry >= 32:
            continue
        if rx < clip_lo:
            rw -= clip_lo - rx
            rx = clip_lo
        if rx + rw > clip_hi:
            rw = clip_hi - rx
        out.append(f'rect {rx} {ry} {rw} {min(rh, 32 - ry)}')
    return out


def _masks(name, frame, direction, min_row=0, min_col=0, max_col=15):
    rows = list(SPRITE_DEFS[name][frame])
    while len(rows) < 16:
        rows.append('.' * 16)
    if direction < 0:
        rows = [r[::-1] for r in rows]
    out = [0] * 16
    for r in range(min_row, 16):
        m = 0
        for c in range(min_col, max_col + 1):
            if rows[r][c] == '#':
                m |= 1 << c
        out[r] = m
    return out


def leg_top(name):
    A = SPRITE_DEFS[name]['A']
    B = SPRITE_DEFS[name]['B']
    for i in range(16):
        a = A[i] if i < len(A) else '.' * 16
        b = B[i] if i < len(B) else '.' * 16
        if a != b:
            return i
    return 16


def sprite_rects(name, frame, direction, legs_only=False, min_col=0, max_col=15):
    """Rectangle cover as [1, x, y, w, h] in sprite pixels."""
    key = (name, frame, direction, legs_only, min_col, max_col)
    if key not in _rect_cache:
        mn = leg_top(name) if legs_only else 0
        flat = cover(_masks(name, frame, direction, mn, min_col, max_col), 16)
        _rect_cache[key] = [(1, flat[i], flat[i + 1], flat[i + 2], flat[i + 3]) for i in range(0, len(flat), 4)]
    return _rect_cache[key]


def rect_cmds(rects, x):
    """Sprite-pixel rectangles -> screen 'rect' commands at x offset (2x scale), clipped to 0..511."""
    out = []
    for q in rects:
        rx = x + q[1] * 2
        rw = q[3] * 2
        if rx + rw <= 0 or rx >= _VW[0]:
            continue
        if rx < 0:
            rw += rx
            rx = 0
        if rx + rw > _VW[0]:
            rw = _VW[0] - rx
        out.append(f'rect {rx} {q[2] * 2} {rw} {q[4] * 2}')
    return out


_sp = {'name': 'explorer', 'x': 0, 'dir': 1, 'frame': 'A', 'at': 0.0, 'prevKey': None, 'prevX': 0, 'prevName': '', 'prevDir': 0, 'prevFrame': 'A', 'walk': 0}
_last_sprite_key = [None]
_ch = {'x': 0, 'dir': 1, 'pac': 0, 'walkP': 0, 'ghost': 'A', 'walkG': 6, 'at': 0.0, 'prevKey': None, 'prevX': 0, 'prevDir': 0, 'prevPac': 0, 'prevGhost': 'A'}
_last_chase_key = [None]
_eat = {'x': 60, 'pac': 1, 'walkP': 0, 'at': 0.0, 'hold': 0.0, 'prevKey': None, 'prevX': 0, 'prevPac': 0}
_last_eat_key = [None]                  # the "eat" scene: the chomper runs across, the ghosts stand still and vanish as it reaches them
EAT_GHOSTS = 3
EAT_GAP = 56                            # ghost to ghost, left edge to left edge (a ghost is 32 wide)


def reset_sprite():
    """A different character was chosen: start again from the beginning (at the left edge, facing right, first frame)."""
    _sp.update(x=0, dir=1, frame='A', walk=0, n=0, at=0.0, prevKey=None, prevX=0, prevName='', prevDir=0, prevFrame='A', prevN=0, pw=32)
    _last_sprite_key[0] = None
    _ch.update(x=0, dir=1, pac=0, walkP=0, ghost='A', walkG=6, at=0.0, prevKey=None, prevX=0, prevDir=0, prevPac=0, prevGhost='A')
    _last_chase_key[0] = None
    _eat.update(x=60, pac=1, walkP=0, at=0.0, hold=0.0, t0=0, prevKey=None); _last_eat_key[0] = None; _last_eat_g.clear()
    _wst.clear()
CHASE_W = 164


def _step_sprite():
    cfg = S.cfg['sprites']
    sp = _sp
    names = XMAS if cfg['character'] == 'xmas' else PLAIN + [n for n in lib_names() if n not in PLAIN and n not in XMAS and n not in ('chomper', 'scared') and not _norandom(n)]
    if cfg['character'] not in ('random', 'xmas'):
        sp['name'] = cfg['character']
    elif sp['name'] not in names:
        sp['name'] = random.choice(names)
    step = int(cfg['step'])
    interval = 1000.0 * step / max(1, int(cfg['speed']))
    due = sp['at'] + interval / 1000.0
    if time.time() < due:
        return
    sp['at'] = time.time() if (time.time() - due) * 1000 > interval else due
    sp['prevKey'] = _last_sprite_key[0]; sp['prevX'] = sp['x']; sp['prevName'] = sp['name']; sp['prevDir'] = sp['dir']; sp['prevFrame'] = sp['frame']; sp['prevN'] = sp.get('n', 0)
    sp['x'] += step * sp['dir']
    sp['walk'] += step
    if sp['walk'] >= 12:
        sp['walk'] -= 12
        sp['frame'] = 'B' if sp['frame'] == 'A' else 'A'
        sp['n'] = sp.get('n', 0) + 1
    turn = False
    pw = sp.get('pw', 32)
    if pw > 32:                                                  # a wide sprite (a logo, say) bounces between the edges so it is always seen whole
        if sp['dir'] > 0 and sp['x'] >= _VW[0] - pw:
            sp['dir'] = -1; sp['x'] = _VW[0] - pw; turn = True
        elif sp['dir'] < 0 and sp['x'] <= 0:
            sp['dir'] = 1; sp['x'] = 0; turn = True
    elif sp['dir'] > 0 and sp['x'] > _VW[0]:
        sp['dir'] = -1; sp['x'] = _VW[0]; turn = True
    elif sp['dir'] < 0 and sp['x'] < -pw:
        sp['dir'] = 1; sp['x'] = -pw; turn = True
    if turn and cfg['character'] in ('random', 'xmas'):
        sp['name'] = random.choice([n for n in names if n != sp['name']])


def _step_chase():
    cfg = S.cfg['sprites']
    ch = _ch
    step = int(cfg['step'])
    interval = 1000.0 * step / max(1, int(cfg['speed']))
    due = ch['at'] + interval / 1000.0
    if time.time() < due:
        return
    ch['at'] = time.time() if (time.time() - due) * 1000 > interval else due
    ch['prevKey'] = _last_chase_key[0]; ch['prevX'] = ch['x']; ch['prevDir'] = ch['dir']; ch['prevPac'] = ch['pac']; ch['prevGhost'] = ch['ghost']
    ch['x'] += step * ch['dir']
    ch['walkP'] += step
    if ch['walkP'] >= 12:
        ch['walkP'] -= 12
        ch['pac'] = (ch['pac'] + 1) % 4
    ch['walkG'] += step
    if ch['walkG'] >= 12:
        ch['walkG'] -= 12
        ch['ghost'] = 'B' if ch['ghost'] == 'A' else 'A'
    mx = _VW[0] - CHASE_W
    if ch['x'] >= mx:
        ch['x'] = mx; ch['dir'] = -1
    elif ch['x'] <= 0:
        ch['x'] = 0; ch['dir'] = 1


def _eat_ghost_x(i):
    """Where the i-th ghost stands (left edge): evenly along the display, still."""
    return (_VW[0] - (EAT_GHOSTS * EAT_GAP - (EAT_GAP - 32))) // 2 + EAT_GAP * i                   # a tight bunch in the middle of the display


GHOST_RATIO = 0.15                      # the ghosts drift away at this fraction of the chomper's speed, so he catches them up
EAT_START = 60


def _eat_goff(x):
    return int((x - EAT_START) * GHOST_RATIO)


def _wipe_cmds(rects, x, dx):
    """The pixels a sprite loses when it moves dx to the right: a sliver at the left end of each of its rectangles."""
    return [f'rect {x + q[1] * 2} {q[2] * 2} {min(dx, q[3] * 2)} {q[4] * 2}' for q in rects if x + q[1] * 2 >= 0]


def _step_eat():
    """Positions follow the clock (the chomper runs speed px a second, the ghosts GHOST_RATIO of that), so the pace is right however fast the unit takes updates."""
    cfg = S.cfg['sprites']
    e = _eat
    now = time.time()
    if now - e.get('seen', 0) > 2.0:                                # the scene has just (re)appeared: a fresh run
        e['hold'] = 0.0
        e['t0'] = 0
    e['seen'] = now
    if e['hold'] and now < e['hold']:
        return
    if e['hold'] or not e.get('t0'):                               # a new run (or the first): start from the left with all the ghosts back
        e.update(hold=0.0, x=EAT_START, pac=1, walkP=0, prevKey=None, prevX=EAT_START, t0=now)
        _last_eat_g.clear()
        _last_eat_key[0] = None
    nx = EAT_START + int(max(1.0, float(cfg['speed'])) * (now - e['t0']))
    if nx == e['x']:
        return
    e['prevX'], e['prevPac'], e['prevKey'] = e['x'], e['pac'], _last_eat_key[0]
    e['x'] = nx
    if nx >= _VW[0]:
        e['hold'] = now + 1e9                                      # one run only: when he is off the edge it stays over
        e['t0'] = 0


_last_eat_g = {}


def _add_eat(s):
    """The original chomper runs left to right, faster than the three ghosts (one fixed picture each, not animated) that drift ahead of him; he catches and eats them one by one, once.
    The ghosts that are still whole move together, so they are one element (one copy command moves them all): the fewer commands per step, the smoother it runs on the unit."""
    _step_eat()
    S.group = 'eat'
    e = _eat
    px = int(e['x'])
    goff = _eat_goff(px)
    gr = sprite_rects('scared', 'A', 1)
    whole = []
    for i in range(EAT_GHOSTS):
        gx = _eat_ghost_x(i) + goff
        if e['hold'] or px + 32 >= gx + 30:                          # eaten right up, or the run is over
            continue
        bite = max(0, (px + 32 - gx + 1) // 2)                        # sprite columns of this ghost his mouth has already passed
        if bite:                                                     # he is in it: draw only what is left, so it is eaten away from the left
            gr2 = sprite_rects('scared', 'A', 1, False, bite, 15)
            s.append(new_elem(f'eat-g{i}', gx + 2 * bite, 0, 32 - 2 * bite, 32, rect_cmds(gr2, gx)))
        else:
            whole.append((i, gx))
    if whole:
        x0 = whole[0][1]
        x1 = whole[-1][1] + 32
        cmds = []
        for i, gx in whole:
            cmds += rect_cmds(gr, gx)
        el = new_elem('eat-gs', x0, 0, x1 - x0, 32, cmds)
        ids = tuple(i for i, _ in whole)
        last = _last_eat_g.get('b')                                  # (key, x, which ghosts) as last drawn
        if last and last[0] != el['key'] and last[2] == ids and 0 < x0 - last[1] < 32:
            dg = x0 - last[1]
            el['inc'] = [f'blit {x0} 0 {last[1]} 0 {x1 - x0} 32', 'color 0', f'rect {last[1]} 0 {dg} 32', 'color 1']
            el['incFrom'] = last[0]
        _last_eat_g['b'] = (el['key'], x0, ids)
        s.append(el)
    else:
        _last_eat_g.pop('b', None)
    if not e['hold'] and -32 < px < _VW[0]:
        pr = sprite_rects('chomper', 'B', 1)
        x0 = max(0, px)
        cmds = rect_cmds(pr, px)
        el = new_elem('eat-p', x0, 0, min(_VW[0] - x0, 32 + (px - x0)), 32, cmds)
        last = _last_eat_key[0]
        if last and last[0] != el['key'] and 0 < px - last[1] < 32 and last[1] >= 0 and px + 32 <= _VW[0]:
            dx = px - last[1]
            el['inc'] = [f'blit {px} 0 {last[1]} 0 32 32', 'color 0', f'rect {last[1]} 0 {dx} 32', 'color 1']
            el['incFrom'] = last[0]
        _last_eat_key[0] = (el['key'], px)
        s.append(el)


def _add_chase(s):
    _step_chase()
    S.group = 'chase'
    ch = _ch
    gx = int(ch['x'])
    W = CHASE_W
    frames = ['A', 'B', 'C', 'D']
    gname = 'scared' if ch['dir'] > 0 else 'ghost'
    cmds = list(rect_cmds(sprite_rects('chomper', frames[ch['pac']], ch['dir']), gx))
    for i in range(1, 4):
        cmds += rect_cmds(sprite_rects(gname, ch['ghost'], 1), gx + 44 * i)
    e = new_elem('chase', gx, 0, W, 32, cmds)
    px = int(ch['prevX'])
    dx = gx - px
    if ch['prevKey'] and ch['prevDir'] == ch['dir'] and dx != 0:
        pac_new = ch['pac'] != ch['prevPac']
        gh_new = ch['ghost'] != ch['prevGhost']
        ly = leg_top(gname) * 2
        inc = [f'blit {gx} 0 {px} 0 {W} 32', 'color 0']
        inc.append(f'rect {px} 0 {dx} 32' if dx > 0 else f'rect {gx + W} 0 {-dx} 32')
        mc0, mc1 = (4, 15) if ch['dir'] > 0 else (0, 11)
        if pac_new:
            inc.append(f'rect {gx + 2 * mc0} 0 {2 * (mc1 - mc0 + 1)} 32')
        if gh_new:
            inc.append(f'rect {gx + 44} {ly} 120 {32 - ly}')
        inc.append('color 1')
        if pac_new:
            inc += rect_cmds(sprite_rects('chomper', frames[ch['pac']], ch['dir'], False, mc0, mc1), gx)
        if gh_new:
            for i in range(1, 4):
                inc += rect_cmds(sprite_rects(gname, ch['ghost'], 1, True), gx + 44 * i)
        e['inc'] = inc
        e['incFrom'] = ch['prevKey']
    _last_chase_key[0] = e['key']
    s.append(e)


_wst = {}


def add_sprite_widget(s, w):
    """The Custom-layout 'Sprite' widget: a character that walks back and forth inside its own box (redrawn whole each move)."""
    wid = f"c{w['id']}"
    x0, y0, bw = int(w['x']), int(w['y']), int(w['w'])
    bh = 32 - y0
    if bh < 2 or bw < 4:
        return
    char = str(w.get('fmt') or 'random')
    hi = max(0, bw - 32)
    st = _wst.get(wid)
    if st is None:
        st = _wst[wid] = {'x': 0 if str(w.get('dir')) == 'right' else hi, 'dir': 1 if str(w.get('dir')) == 'right' else -1, 'frame': 'A', 'walk': 0, 'at': time.time(), 'name': ''}
    pool = XMAS if char == 'xmas' else PLAIN
    if char in ('random', 'xmas'):
        if st['name'] not in pool:
            st['name'] = random.choice(pool)
    elif char in lib_names() or char in SPRITE_DEFS:
        st['name'] = char
    else:
        st['name'] = 'explorer'
    if True:
        if not ensure_def(st['name']):
            import splib
            d = splib.load(st['name'])
            if d and d['states']:                                        # a sprite of another size: drawn by the general routine, walking back and forth in its box
                state = 'walk' if 'walk' in d['states'] else sorted(d['states'])[0]
                pw, ph = d['w'] * d['scale'], d['h'] * d['scale']
                hi2 = max(0, bw - pw)
                interval2 = 3 / max(1.0, float(int(w.get('speed') or 30)))
                if w.get('scroll'):
                    al = str(w.get('align'))
                    st['x'] = hi2 if al == 'right' else (hi2 // 2 if al == 'center' else 0)
                    st['dir'] = 1 if str(w.get('dir')) == 'right' else -1
                elif time.time() - st['at'] >= interval2:
                    st['at'] = time.time()
                    st['x'] += 3 * st['dir']
                    st['walk'] += 3
                    if st['walk'] >= 12:
                        st['walk'] -= 12
                        st['n'] = st.get('n', 0) + 1
                    if st['x'] >= hi2:
                        st['x'], st['dir'] = hi2, -1
                    elif st['x'] <= 0:
                        st['x'], st['dir'] = 0, 1
                st['x'] = min(st['x'], hi2)
                oy2 = y0 + max(0, bh - ph)
                s.append(new_elem(wid, x0, y0, bw, bh, _lib_cmds(d, state, st.get('n', 0), st['dir'], x0 + int(st['x']), oy2, x0, x0 + bw)))
                return
            st['name'] = 'explorer'
    step = 3
    interval = step / max(1.0, float(int(w.get('speed') or 30)))
    if w.get('scroll'):                                        # static: stands still (frame A), placed by the alignment
        st['frame'] = 'A'
        st['dir'] = 1 if str(w.get('dir')) == 'right' else -1
        al = str(w.get('align'))
        st['x'] = hi if al == 'right' else (hi // 2 if al == 'center' else 0)
    elif time.time() - st['at'] >= interval:
        st['at'] = time.time()
        st['x'] += step * st['dir']
        st['walk'] += step
        if st['walk'] >= 12:
            st['walk'] -= 12
            st['frame'] = 'B' if st['frame'] == 'A' else 'A'
        if st['x'] >= hi:
            st['x'], st['dir'] = hi, -1
            if char in ('random', 'xmas'):
                st['name'] = random.choice([n for n in pool if n != st['name']])
        elif st['x'] <= 0:
            st['x'], st['dir'] = 0, 1
            if char in ('random', 'xmas'):
                st['name'] = random.choice([n for n in pool if n != st['name']])
    if st['x'] > hi:
        st['x'] = hi
    ox, oy = x0 + int(st['x']), y0
    cmds = []
    for q in sprite_rects(st['name'], st['frame'], st['dir']):
        ry, rh = oy + q[2] * 2, q[4] * 2
        if ry >= 32:
            continue
        rh = min(rh, 32 - ry)
        rx, rw = ox + q[1] * 2, q[3] * 2
        rw = min(rw, x0 + bw - rx)
        if rw > 0 and rh > 0:
            cmds.append(f'rect {rx} {ry} {rw} {rh}')
    s.append(new_elem(wid, x0, y0, bw, bh, cmds))


_SK = {}


def _shrink(e, k):
    """One element drawn for a 32 px high display, redrawn k times as big (k < 1) for a smaller one."""
    import re

    def edge(v):
        return int(round(v * k))

    def one(c):
        t = c.split()
        try:
            if t[0] in ('rect', 'framerect') and len(t) == 5:
                x, y, w, h = map(int, t[1:])
                x0, y0 = edge(x), edge(y)
                return f'{t[0]} {x0} {y0} {max(1, edge(x + w) - x0)} {max(1, edge(y + h) - y0)}'
            if t[0] == 'blit' and len(t) == 7:
                dx, dy, sx, sy, w, h = map(int, t[1:])
                return f'blit {edge(dx)} {edge(dy)} {edge(sx)} {edge(sy)} {max(1, edge(w))} {max(1, edge(h))}'
            if t[0] == 'line' and len(t) == 5:
                return 'line ' + ' '.join(str(edge(int(v))) for v in t[1:])
        except ValueError:
            pass
        return c
    x0, y0 = edge(e['x']), edge(e['y'])
    n = new_elem(e['id'], x0, y0, max(1, edge(e['x'] + e['w']) - x0), max(1, edge(e['y'] + e['h']) - y0), [one(c) for c in e['cmds']])
    if e.get('inc') and _SK.get(e.get('incFrom')):
        n['inc'] = [one(c) for c in e['inc']]
        n['incFrom'] = _SK[e['incFrom']]
    _SK[e['key']] = n['key']
    if len(_SK) > 20:
        _SK.pop(next(iter(_SK)))
    return n


def add_sprite_scene(s):
    k = display.height() / 32.0
    if k >= 1.0:
        _VW[0] = 512
        _add_sprite_scene(s)
        return
    _VW[0] = int(round(display.width() / k))
    start = len(s)
    _add_sprite_scene(s)
    s[start:] = [_shrink(e, k) for e in s[start:]]


def _add_sprite_scene(s):
    if S.cfg['sprites']['character'] == 'chase':
        _add_chase(s)
        return
    if S.cfg['sprites']['character'] == 'eat':
        _add_eat(s)
        return
    _step_sprite()
    S.group = 'sprites'
    sp = _sp
    if True:
        if not ensure_def(sp['name']):                               # a sprite of another size or scale: the general drawing
            import splib
            d = splib.load(sp['name'])
            if not d or not d['states']:
                sp['name'] = 'explorer'
            else:
                sp['pw'] = d['w'] * d['scale']
                if sp['pw'] > 32:
                    sp['x'] = max(0, min(_VW[0] - sp['pw'], sp['x']))          # a wide sprite always starts (and stays) fully on the display
                state = 'walk' if 'walk' in d['states'] else sorted(d['states'])[0]
                x = int(sp['x'])
                pw, ph = sp['pw'], d['h'] * d['scale']
                y = 32 - ph
                ex = max(0, x)
                ew = min(_VW[0], x + pw) - ex
                if ew <= 0:
                    _last_sprite_key[0] = None
                    return
                e = new_elem('sprite', ex, y, ew, ph, _lib_cmds(d, state, sp.get('n', 0), sp['dir'], x, y))
                px, dx = int(sp['prevX']), x - int(sp['prevX'])
                nfr = len(d['states'][state])
                if (sp['prevKey'] and sp['prevName'] == sp['name'] and sp['prevDir'] == sp['dir'] and dx != 0 and abs(dx) < pw
                        and (sp.get('prevN', 0) % nfr) == (sp.get('n', 0) % nfr) and px >= 0 and px + pw <= _VW[0] and x >= 0 and x + pw <= _VW[0]):
                    strip = px if dx > 0 else x + pw                      # the sprite is scrolled by copying it (blit) and clearing the strip it left behind, not redrawn
                    e['inc'] = [f'blit {x} {y} {px} {y} {pw} {ph}', 'color 0', f'rect {strip} {y} {abs(dx)} {ph}', 'color 1']
                    e['incFrom'] = sp['prevKey']
                _last_sprite_key[0] = e['key']
                s.append(e)
                return
        else:
            sp['pw'] = 32
    x = int(sp['x'])
    ex = max(0, x)
    ew = min(_VW[0], x + 32) - ex
    if ew <= 0:
        _last_sprite_key[0] = None
        return
    cmds = rect_cmds(sprite_rects(sp['name'], sp['frame'], sp['dir']), x)
    e = new_elem('sprite', ex, 0, ew, 32, cmds)
    px = int(sp['prevX'])
    dx = x - px
    if (sp['prevKey'] and sp['prevName'] == sp['name'] and sp['prevDir'] == sp['dir'] and dx != 0 and abs(dx) <= 32
            and px >= 0 and px + 32 <= _VW[0] and x >= 0 and x + 32 <= _VW[0]):
        inc = [f'blit {x} 0 {px} 0 32 32']
        strip = px if dx > 0 else x + 32
        ly = leg_top(sp['name']) * 2
        legs = sp['frame'] != sp['prevFrame'] and ly < 32
        inc += ['color 0', f'rect {strip} 0 {abs(dx)} 32']
        if legs:
            inc.append(f'rect {x} {ly} 32 {32 - ly}')
        inc.append('color 1')
        if legs:
            inc += rect_cmds(sprite_rects(sp['name'], sp['frame'], sp['dir'], True), x)
        e['inc'] = inc
        e['incFrom'] = sp['prevKey']
    _last_sprite_key[0] = e['key']
    s.append(e)
