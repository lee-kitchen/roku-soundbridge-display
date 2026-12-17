#!/usr/bin/env python3
"""Extract the built-in web server's files from the decompressed main image.

Usage:  python extract_web.py main.bin IDR_SOUNDBRIDGE_STRINGS_table.tsv OUTDIR

Read-only on its inputs; refuses to write into an OUTDIR that already exists.
Findings behind each step are in Firmware_Web_Server.md.

1. main.bin is 49 boot records (4-byte address, 4-byte length, 2-byte flags,
   payload). The records below 0x01000000 are laid out at their addresses to
   give the memory image the web server's pointers refer to.
2. The web server's object table entries are: name pointer, pointer to a list
   of (type, pointer) pairs, 0, byte length, 0, content-type code, ...
3. Static files (GIF, ICO): list items of type 2 point at chunks of a 2-byte
   big-endian length followed by up to 496 bytes.
4. Pages, CSS, JS and XML: type-1 items are null-terminated text in which bytes
   0x80-0xDF stand for entries of a 96-phrase table, and 0xFF followed by
   '@'..'F' for entries of a short variable table. Other item types are filled
   in by the unit when the page is served; they are written as [placeholders],
   except type 5, which names a message key and is replaced by its English text.
"""
import csv
import os
import re
import struct
import sys

PHRASE_TABLE = 0x215564   # 96 pointers; token byte = 0x80 + index
VARIABLE_TABLE = 0x211E8C  # pointers for 0xFF '@'..'F'
LO, HI = 0x200000, 0x2C0000
KIND = {4: 'value', 7: 'form', 8: 'text-field', 13: 'image-button', 15: 'button',
        17: 'button', 22: 'drop-down', 24: 'drop-down', 35: 'text-field',
        37: 'number-field', 38: 'file-upload', 41: 'image', 43: 'repeat'}


def memory_image(main):
    mem = bytearray(0x2D0000)
    p = 0
    while p < len(main):
        addr, n, _flags = struct.unpack_from('<IIH', main, p)
        if addr < 0x01000000 and n:
            mem[addr:addr + n] = main[p + 10:p + 10 + n]
        p += 10 + n
    if p != len(main):
        sys.exit('main.bin does not walk as boot records; wrong file?')
    return bytes(mem)


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    m = memory_image(open(sys.argv[1], 'rb').read())
    english = {}
    with open(sys.argv[2], encoding='utf-8') as f:
        for row in csv.reader(f, delimiter='\t'):
            if row and row[0].startswith('SR_'):
                english[row[0]] = row[1]
    out = sys.argv[3]
    os.makedirs(out)  # fails if it exists
    os.makedirs(os.path.join(out, 'pictures'))

    def cstr(a):
        if not LO <= a < HI:
            return None
        s = m[a:m.find(b'\0', a)]
        return s.decode('latin1') if 0 < len(s) < 80 and all(32 <= c < 127 for c in s) else None

    def ptr(a):
        return struct.unpack_from('<I', m, a)[0]

    def expand(b):
        res, i = bytearray(), 0
        while i < len(b):
            c = b[i]
            if 0x80 <= c < 0xE0:
                a = ptr(PHRASE_TABLE + 4 * (c - 0x80))
                res += expand(m[a:m.find(b'\0', a)])
                i += 1
            elif c == 0xFF and i + 1 < len(b) and 0x40 <= b[i + 1] <= 0x46:
                a = ptr(VARIABLE_TABLE + 4 * (b[i + 1] - 0x40))
                res += expand(m[a:m.find(b'\0', a)])
                i += 2
            else:
                res.append(c)
                i += 1
        return bytes(res)

    def is_list(a):
        if not LO <= a < HI or a % 4:
            return False
        for n in range(400):
            t, p = struct.unpack_from('<II', m, a + 8 * n)
            if t == 0:
                return n > 0
            if not (1 <= t <= 60 and LO <= p < HI):
                return False
        return False

    def render(a, depth=0):
        text = ''
        while True:
            t, p = struct.unpack_from('<II', m, a)
            a += 8
            if t == 0:
                return text
            if t == 1:
                text += expand(m[p:m.find(b'\0', p)]).decode('utf-8', 'replace')
                continue
            words = struct.unpack_from('<8I', m, p)
            name = next((cstr(w) for w in words[:3] if cstr(w)), None)
            if t == 5 and name in english:
                text += english[name]
                continue
            text += '[%s%s]' % (KIND.get(t, 'item%d' % t), ' ' + name if name else '')
            if depth < 6:
                for w in words:
                    if w != p and is_list(w):
                        text += render(w, depth + 1)

    seen = set()
    for k in range(LO, HI, 2):
        name = cstr(ptr(k))
        if not name or not name.startswith('/') or name in seen:
            continue
        lst = ptr(k + 4)
        if not LO <= lst < HI:
            continue
        seen.add(name)
        first_type = struct.unpack_from('<I', m, lst)[0]
        safe = name.strip('/').replace('/', '_')
        if first_type == 2:
            data, a = bytearray(), lst
            while True:
                t, p = struct.unpack_from('<II', m, a)
                a += 8
                if t != 2:
                    break
                n = struct.unpack_from('>H', m, p)[0]
                data += m[p + 2:p + 2 + n]
            open(os.path.join(out, 'pictures', safe), 'wb').write(data)
            print('%-32s %7d bytes (static)' % (name, len(data)))
        elif first_type == 1 and re.search(r'\.(html|css|js|xml)$', name):
            text = render(lst)
            open(os.path.join(out, safe), 'w', encoding='utf-8', newline='').write(text)
            print('%-32s %7d chars (rendered)' % (name, len(text)))


if __name__ == '__main__':
    main()
