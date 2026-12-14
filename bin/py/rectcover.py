"""Fewest-rectangles cover of a bitmap (rectangles may overlap since drawing only adds pixels).
Greedy: repeatedly pick the all-ones rectangle covering the most still-uncovered pixels."""


def _pop(v):
    return bin(v).count('1')


def cover(rows, width):
    """rows: list of int bitmasks (bit c = column c). Returns flat [x, y, w, h, ...]."""
    h = len(rows)
    unc = list(rows)
    res = []
    while True:
        best_score = 0
        bx = by = bw = bh = 0
        for r0 in range(h):
            acc = 0xFFFFFFFF
            for r1 in range(r0, h):
                acc &= rows[r1]
                if acc == 0:
                    break
                c = 0
                while c < width:
                    if not (acc >> c) & 1:
                        c += 1
                        continue
                    s = c
                    while c < width and (acc >> c) & 1:
                        c += 1
                    w = c - s
                    mask = ((1 << w) - 1) << s
                    score = 0
                    for r in range(r0, r1 + 1):
                        score += _pop(unc[r] & mask)
                    area = w * (r1 - r0 + 1)
                    if score > best_score or (score == best_score and score > 0 and area > bw * bh):
                        best_score = score
                        bx, by, bw, bh = s, r0, w, r1 - r0 + 1
        if best_score == 0:
            break
        m = ((1 << bw) - 1) << bx
        for r in range(by, by + bh):
            unc[r] &= ~m & 0xFFFFFFFF
        res += [bx, by, bw, bh]
    return res
