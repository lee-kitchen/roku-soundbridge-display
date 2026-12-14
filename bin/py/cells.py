"""Character cells, 7-segment digits and .NET-style date formatting."""
import display
import re

from rectcover import cover
from util import COLON_CELL, FONT_ADV, new_elem

DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
_TOKEN = re.compile(r'yyyy|yy|MMMM|MMM|MM|M|dddd|ddd|dd|d|HH|H|hh|h|mm|m|ss|s|tt|t|.', re.S)


def dotnet_fmt(dt, fmt):
    """Format a datetime with a .NET custom format string (English names, invariant)."""
    out = []
    for tok in _TOKEN.findall(fmt):
        if tok == 'yyyy':
            out.append(f'{dt.year:04d}')
        elif tok == 'yy':
            out.append(f'{dt.year % 100:02d}')
        elif tok == 'MMMM':
            out.append(MONTHS[dt.month - 1])
        elif tok == 'MMM':
            out.append(MONTHS[dt.month - 1][:3])
        elif tok == 'MM':
            out.append(f'{dt.month:02d}')
        elif tok == 'M':
            out.append(str(dt.month))
        elif tok == 'dddd':
            out.append(DAYS[dt.weekday()])
        elif tok == 'ddd':
            out.append(DAYS[dt.weekday()][:3])
        elif tok == 'dd':
            out.append(f'{dt.day:02d}')
        elif tok == 'd':
            out.append(str(dt.day))
        elif tok == 'HH':
            out.append(f'{dt.hour:02d}')
        elif tok == 'H':
            out.append(str(dt.hour))
        elif tok == 'hh':
            out.append(f'{(dt.hour % 12) or 12:02d}')
        elif tok == 'h':
            out.append(str((dt.hour % 12) or 12))
        elif tok == 'mm':
            out.append(f'{dt.minute:02d}')
        elif tok == 'm':
            out.append(str(dt.minute))
        elif tok == 'ss':
            out.append(f'{dt.second:02d}')
        elif tok == 's':
            out.append(str(dt.second))
        elif tok == 'tt':
            out.append('AM' if dt.hour < 12 else 'PM')
        elif tok == 't':
            out.append('A' if dt.hour < 12 else 'P')
        else:
            out.append(tok)
    return ''.join(out)


def cell_w(font, digit):
    """Digit cell width: font advance adjusted by the user's digit-width setting (default 14)."""
    a = FONT_ADV[font]
    return max(a - 1, a + int(digit) - 14)


def cells_width(s, dw, cw):
    return sum(cw if ch == ':' else dw for ch in s)


def add_font_cells(s, x, y, font, digit, text, prefix, colon_on, band_h=0):
    """One element per character cell so only the changing digit is erased and redrawn. Returns the x after the last cell."""
    band = band_h if band_h else (32 - y if font == 3 else 16)
    dw = cell_w(font, digit)
    cw = COLON_CELL[font]
    for i, ch in enumerate(text):
        w = cw if ch == ':' else dw
        if ch != ' ' and (ch != ':' or colon_on):
            s.append(new_elem(f'{prefix}{i}', x, y, w, band, [f'font {font}', f'text {x} {y} "{ch}"']))
        x += w
    return x


# ---- 7-segment digits (22 x 32 px) built from rectangles; rectangle cover cached per digit
SEG_MAP = {'0': 'abcdef', '1': 'bc', '2': 'abged', '3': 'abgcd', '4': 'fgbc', '5': 'afgcd', '6': 'afgedc', '7': 'abc', '8': 'abcdefg', '9': 'abcdfg'}
SEG_BOX = {'a': (2, 0, 19, 3), 'g': (2, 14, 19, 17), 'd': (2, 28, 19, 31), 'f': (0, 2, 3, 14), 'b': (18, 2, 21, 14), 'e': (0, 17, 3, 29), 'c': (18, 17, 21, 29)}
_seg_cache = {}


def seg_rects(ch):
    if ch not in _seg_cache:
        m = [0] * 32
        for k in SEG_MAP[ch]:
            x0, y0, x1, y1 = SEG_BOX[k]
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    m[y] |= 1 << x
        flat = cover(m, 22)
        _seg_cache[ch] = [tuple(flat[i:i + 4]) for i in range(0, len(flat), 4)]
    return _seg_cache[ch]


def seg_pitch(digit):
    return 24 + int(digit) - 14


def add_seg_cells(s, x, text, prefix, digit, colon_on):
    pitch = seg_pitch(digit)
    for i, ch in enumerate(text):
        if ch == ':':
            if colon_on:
                s.append(new_elem(f'{prefix}{i}', x, 0, 10, 32, [f'rect {x + 3} 8 4 4', f'rect {x + 3} 20 4 4']))
            x += 10
        else:
            if ch != ' ':
                s.append(new_elem(f'{prefix}{i}', x, 0, 22, 32, [f'rect {x + q[0]} {q[1]} {q[2]} {q[3]}' for q in seg_rects(ch)]))
            x += pitch
    return x


def seg_width(text, digit):
    w = sum(10 if ch == ':' else seg_pitch(digit) for ch in text)
    return w - 4


def add_date_block(s, x, now, font=2, dfmt='dddd', tfmt='d MMMM yyyy'):
    s.append(new_elem('day', x, 0, display.width() - x, 16, [f'font {font}', f'text {x} 0 "{dotnet_fmt(now, dfmt)}"']))
    s.append(new_elem('date', x, 16, display.width() - x, 16, [f'font {font}', f'text {x} 16 "{dotnet_fmt(now, tfmt)}"']))


def add_ampm(s, x, y, t):
    if t:
        s.append(new_elem('ampm', x, y, 28, 16, ['font 2', f'text {x} {y} "{t}"']))
