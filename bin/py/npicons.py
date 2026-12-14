"""Small status icons for the Now playing display: play / pause, repeat, shuffle (drawn from tiny bitmaps)."""
from rectcover import cover
from util import S, new_elem

# '#' = lit pixel; every icon is 9 px tall
PLAY = ['#......', '##.....', '###....', '####...', '#####..', '####...', '###....', '##.....', '#......']
PAUSE = ['##..##.'] * 9
REPEAT = ['..#####.#.',
          '.#.....###',
          '#.......#.',
          '#.........',
          '#.........',
          '#.......#.',
          '.#.....#..',
          '..#####...',
          '..........']
SHUFFLE = ['.........#.',
           '###....####',
           '..##..##.#.',
           '...####....',
           '....##.....',
           '...####....',
           '..##..##.#.',
           '###....####',
           '.........#.']
PLAY_O = ['#......', '##.....', '#.#....', '#..#...', '#...#..', '#..#...', '#.#....', '##.....', '#......']
PAUSE_O = ['###.###'] + ['#.#.#.#'] * 7 + ['###.###']
ONE = ['.#.', '##.', '.#.', '.#.', '###']          # the "1" of repeat-one (3 x 5)


def _rows(bm):
    w = max(len(r) for r in bm)
    return [sum(1 << c for c, ch in enumerate(r) if ch == '#') for r in bm], w


def _cmds(bm, x, y, extra=None):
    rows, w = _rows(bm)
    out = [f'rect {x + a} {y + b} {c} {d}' for a, b, c, d in zip(*[iter(cover(rows, w))] * 4)]
    for r, (ex, ey, bm2) in enumerate(extra or []):
        rows2, w2 = _rows(bm2)
        out += [f'rect {x + ex + a} {y + ey + b} {c} {d}' for a, b, c, d in zip(*[iter(cover(rows2, w2))] * 4)]
    return out


def scaled(bm, x, y, k, extra=None):
    """The same icon drawn k times bigger (each pixel becomes a k x k block)."""
    rows, w = _rows(bm)
    out = [f'rect {x + a * k} {y + b * k} {c * k} {d * k}' for a, b, c, d in zip(*[iter(cover(rows, w))] * 4)]
    for ex, ey, bm2 in (extra or []):
        rows2, w2 = _rows(bm2)
        out += [f'rect {x + (ex + a) * k} {y + (ey + b) * k} {c * k} {d * k}' for a, b, c, d in zip(*[iter(cover(rows2, w2))] * 4)]
    return out


def add_np_icons(s, v):
    """The icons the Now playing page asks for, in the corner it chose (drawn last, over the layout)."""
    n = S.cfg['np']
    pos = str(n.get('iconPos', 'off'))
    if pos not in ('tr', 'br') or not v.get('active'):
        return
    import display
    items = []                                     # (bitmap, width, extra)
    if n.get('iconShuffle', True) and str(v.get('shuffle') or '') == 'on':
        items.append((SHUFFLE, 11, None))
    rp = str(v.get('repeat') or '')
    if n.get('iconRepeat', True) and rp in ('all', 'one'):
        items.append((REPEAT, 10, [(3, 2, ONE)] if rp == 'one' else None))
    if n.get('iconPlay', True):
        items.append((PAUSE if v.get('paused') else PLAY, 7, None))
    if not items:
        return
    gap = 3
    tot = sum(i[1] for i in items) + gap * (len(items) - 1)
    x = display.width() - tot - 1
    y = 1 if pos == 'tr' else display.height() - 10
    cmds = []
    for bm, w, extra in items:
        cmds += _cmds(bm, x, y, extra)
        x += w + gap
    x0 = display.width() - tot - 1
    s.append(new_elem('np-icons', x0 - 1, y - 1, tot + 2, 11, cmds))


if __name__ == '__main__':
    for nm in ('PLAY', 'PAUSE', 'REPEAT', 'SHUFFLE'):
        print(nm)
        for r in globals()[nm]:
            print(r.replace('.', ' '))
