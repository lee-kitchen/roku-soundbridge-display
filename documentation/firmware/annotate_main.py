#!/usr/bin/env python3
"""Lay out the SoundBridge main program and annotate its Blackfin disassembly.

Two steps, because the disassembler (binutils objdump for bfin-elf) usually
runs somewhere else, for example in WSL:

  1. python annotate_main.py layout main.bin OUTDIR
       Walks the 49 boot records in main.bin and writes:
         OUTDIR/low.bin   memory 0x0 .. 0x2ce014 as records 1 to 45 place it
         OUTDIR/code.bin  0x3c .. 0x1ee9ec (records 1 to 31), to disassemble
         OUTDIR/l1.bin    0xffa08000 .. 0xffa08e32 (records 46 to 48, L1 code)
       and prints the objdump commands to run.

  2. python annotate_main.py annotate OUTDIR
       Reads OUTDIR/low.bin, OUTDIR/code.dis and OUTDIR/l1.dis and writes:
         OUTDIR/main-annotated.txt  the listing with function headers, names,
                                    callers and the text of every string used
         OUTDIR/functions.tsv       one row per function
         OUTDIR/strings.tsv         one row per string used by code
         OUTDIR/shell-commands.tsv  the shell command tables

Everything here is static reading of one file. Function starts, names and
"uses" are inferred: see the notes written at the top of each output.
"""
import collections
import os
import re
import struct
import sys

LOW_END = 0x2CE014  # end of record 45
CODE_START, CODE_END = 0x3C, 0x1EE9EC
L1_START, L1_END = 0xFFA08000, 0xFFA08E32
DATA_START = 0x200000


def walk_records(data):
    recs, off = [], 0
    while off < len(data):
        addr, length, flags = struct.unpack_from('<IIH', data, off)
        recs.append((addr, length, flags, off + 10))
        off += 10 + length
    if off != len(data):
        raise SystemExit('records do not end exactly at the end of the file')
    return recs


def cmd_layout(main_path, outdir):
    data = open(main_path, 'rb').read()
    recs = walk_records(data)
    low = bytearray(LOW_END)
    l1 = bytearray(L1_END - L1_START)
    for addr, length, _flags, off in recs:
        chunk = data[off:off + length]
        if addr + length <= LOW_END:
            low[addr:addr + length] = chunk
        elif L1_START <= addr < L1_END:
            l1[addr - L1_START:addr - L1_START + length] = chunk
    os.makedirs(outdir, exist_ok=True)
    open(os.path.join(outdir, 'low.bin'), 'wb').write(low)
    open(os.path.join(outdir, 'code.bin'), 'wb').write(low[CODE_START:CODE_END])
    open(os.path.join(outdir, 'l1.bin'), 'wb').write(l1)
    print('%d records laid out. Now run, in OUTDIR:' % len(recs))
    print('  bfin-elf-objdump -D -z -b binary -m bfin --adjust-vma=0x%x code.bin > code.dis' % CODE_START)
    print('  bfin-elf-objdump -D -z -b binary -m bfin --adjust-vma=0x%x l1.bin > l1.dis' % L1_START)


# ---------------------------------------------------------------- listing

LINE_RE = re.compile(r'^\s*([0-9a-f]+):\t((?:[0-9a-f]{2} )+)\s*\t(.*)$')
CALL_RE = re.compile(r'\bCALL 0x0x([0-9a-f]+)')
JUMP_RE = re.compile(r'\bJUMP(?:\.[LS])? 0x0x([0-9a-f]+)')
VALUE_RE = re.compile(r'\b([RP][0-7])=0x([0-9a-f]+)')
HALF_HIGH_RE = re.compile(r'\b[RP][0-7]\.H = ')


def read_listing(path):
    out = []
    for line in open(path, encoding='latin-1'):
        m = LINE_RE.match(line.rstrip('\n'))
        if m:
            out.append((int(m.group(1), 16), m.group(2).strip(), m.group(3)))
    return out


def find_strings(mem):
    strings = {}
    for m in re.finditer(rb'[\x20-\x7e\t\r\n]{4,}\x00', mem):
        strings[m.start()] = m.group()[:-1].decode('ascii')
    return strings


def string_at(mem, strings, addr):
    """The string that starts at addr, also when addr points into a longer one."""
    if addr in strings:
        return strings[addr]
    if 0 <= addr < len(mem):
        m = re.match(rb'[\x20-\x7e\t\r\n]{4,}\x00', mem[addr:addr + 512])
        if m and (addr == 0 or mem[addr - 1] == 0):
            return m.group()[:-1].decode('ascii')
    return None


def word(mem, addr):
    return struct.unpack_from('<I', mem, addr)[0]


def shell_tables(mem, strings, is_code):
    """Runs of 16-byte entries: name, handler, help, 0."""
    rows = []
    a = DATA_START
    while a + 16 <= len(mem):
        run = []
        b = a
        while b + 16 <= len(mem):
            name, fn, helptext, zero = struct.unpack_from('<IIII', mem, b)
            if zero != 0 or not is_code(fn):
                break
            n = string_at(mem, strings, name)
            if not n or not re.fullmatch(r'[a-z][a-z0-9_]{1,23}', n):
                break
            h = string_at(mem, strings, helptext) if helptext else ''
            if h is None:
                break
            run.append((b, n, fn, h))
            b += 16
        # long runs are tables; one or two entries count only with real help text
        if len(run) >= 3 or (run and all(len(h) >= 10 and ' ' in h for _b, _n, _f, h in run)):
            rows.extend(run)
            a = b
        else:
            a += 4
    return rows


# Functions identified by reading their code. Names are descriptive, not the
# original symbols (there are none in the image).
KNOWN = {
    0x0441dc: 'md5obj_construct',
    0x044258: 'md5obj_init',
    0x044286: 'md5obj_update',
    0x04429a: 'md5obj_final',
    0x0441b4: 'md5obj_copy_digest',
    0x044216: 'md5obj_destroy',
    0x0df0a0: 'md5_init',
    0x0dfb26: 'md5_update',
    0x0dfc18: 'md5_final',
    0x089118: 'font_script_priority',
    0x089520: 'font_find_family',
    0x0895da: 'font_get_metrics',
    0x089864: 'font_draw_missing_glyph_box',
    0x0899bc: 'font_draw_char',
    0x089f68: 'font_init_from_header',
    0x08a03a: 'font_construct_from_resource',
    0x08a0b6: 'font_construct_from_data',
    0x08a13a: 'font_register',
    0x08a1f0: 'font_copy_into_family_2',
    0x08a2da: 'font_set_script_priority',
    0x08a3c6: 'fonts_load_all',
    0x0ea6fe: 'keypool_stir_md5',
    0x0fe8d8: 'blobpool_append',
    0x0fe970: 'blobpool_take',
    0x07ce2a: 'display_settings_text_size_menu',
    0x07de68: 'settings_save_display',
    0x16515c: 'shell_register_command',
    0x165224: 'dbg_printf',
    0x166948: 'hidden_commands_unlocked',
    0x166954: 'mfg_unlock_hidden_commands',
    0x166b5e: 'shell_register_hidden_command',
    0x171cf0: 'assert_failed',
    0x174bbc: 'mem_alloc',
    0x174bf6: 'mem_free',
    0x17941e: 'resource_find',
    0x1c2840: 'memset',
    0x1c2fac: 'strcmp',
    0x1c7400: 'memcpy',
}

NAME_RE = re.compile(r'^((?:[A-Za-z_]\w*::)+~?[A-Za-z_]\w*)')
PREFIX_RE = re.compile(r'^([A-Za-z_][A-Za-z0-9_]{3,})(?:\(\))?: ')


def name_hint(s):
    m = NAME_RE.match(s)
    if m:
        return m.group(1)
    m = PREFIX_RE.match(s)
    if m and not m.group(1).isupper() and m.group(1) not in ('Error', 'ERROR', 'Warning', 'Usage', 'usage', 'error', 'warning'):
        return m.group(1)
    return None


def cmd_annotate(outdir):
    mem = open(os.path.join(outdir, 'low.bin'), 'rb').read()
    strings = find_strings(mem)
    listing = read_listing(os.path.join(outdir, 'code.dis')) + read_listing(os.path.join(outdir, 'l1.dis'))
    insn_at = {a: i for i, (a, _b, _t) in enumerate(listing)}

    def is_code(a):
        return (CODE_START <= a < CODE_END or L1_START <= a < L1_END) and a % 2 == 0

    # --- function starts
    def ends_flow(t):
        """True for an instruction after which a new function may begin."""
        return (t in ('RTS;', 'RTI;', 'RTX;', 'NOP;', 'ILLEGAL;')
                or t.startswith(('JUMP (P', 'JUMP.S 0x', 'JUMP.L 0x', 'JUMP 0x')))

    def prev_adjacent(i):
        if i == 0:
            return None
        pa, pb, pt = listing[i - 1]
        if pa + len(pb.split()) != listing[i][0]:
            return None
        return i - 1

    # 1. CALL targets; 2. prologues (LINK, or a manual "[--SP] = RETS"),
    # moved back over the few instructions the compiler schedules in front
    # of them (SSYNC, register pushes, argument moves) up to the end of the
    # previous function.
    callers = collections.defaultdict(set)
    calls = []
    starts = set()
    for i, (a, _b, t) in enumerate(listing):
        m = CALL_RE.search(t)
        if m:
            tgt = int(m.group(1), 16)
            if tgt in insn_at:
                calls.append((a, tgt))
                starts.add(tgt)
        if t.startswith('LINK ') or t == '[--SP] = RETS;':
            s, k = a, i
            for _ in range(4):
                p = prev_adjacent(k)
                if p is None or ends_flow(listing[p][2]) or a - listing[p][0] > 12:
                    break
                k, s = p, listing[p][0]
            if t == '[--SP] = RETS;' and s == a and (prev_adjacent(i) is None or not ends_flow(listing[i - 1][2])):
                continue  # a RETS push in the middle of code, not a prologue
            starts.add(s)

    # 3. code addresses stored in data (C++ vtables, callback tables) that
    # land on an instruction right after the end of a previous function
    data_ptrs = collections.defaultdict(list)
    for a in range(DATA_START, len(mem) - 3, 4):
        v = word(mem, a)
        if v in insn_at:
            i = insn_at[v]
            if v in starts or (listing[i][2] not in ('NOP;', 'ILLEGAL;')
                               and i > 0 and ends_flow(listing[i - 1][2])):
                data_ptrs[v].append(a)
    starts.update(data_ptrs)
    starts.update(k for k in KNOWN if k in insn_at)

    # a CALL target that is only NOP padding before a prologue is one
    # function with it, not two
    for s in sorted(starts):
        i = insn_at[s]
        j = i
        while j < len(listing) and listing[j][2] == 'NOP;':
            j += 1
        if j > i and j < len(listing) and listing[j][0] in starts and listing[j][0] - s <= 8:
            starts.discard(listing[j][0])
            if listing[j][0] in data_ptrs:
                data_ptrs.setdefault(s, []).extend(data_ptrs.pop(listing[j][0]))

    order = sorted(starts)
    bounds = {}
    for k, s in enumerate(order):
        e = order[k + 1] if k + 1 < len(order) else (CODE_END if s < CODE_END else L1_END)
        if s < CODE_END and e > CODE_END:
            e = CODE_END
        bounds[s] = e

    def owner(a):
        # binary search over order
        lo, hi = 0, len(order) - 1
        if not order or a < order[0]:
            return None
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if order[mid] <= a:
                lo = mid
            else:
                hi = mid - 1
        return order[lo]

    for a, tgt in calls:
        callers[owner(tgt)].add(owner(a))

    # --- string and data references from constants
    refs = collections.defaultdict(list)      # insn address -> [(value, text)]
    str_users = collections.defaultdict(set)  # string address -> functions
    fn_strings = collections.defaultdict(list)
    fn_consts = collections.defaultdict(set)
    for a, _b, t in listing:
        if not HALF_HIGH_RE.search(t):
            continue
        for reg, v in VALUE_RE.findall(t):
            v = int(v, 16)
            s = string_at(mem, strings, v) if v < len(mem) else None
            f = owner(a)
            if s is not None:
                refs[a].append((v, s))
                str_users[v].add(f)
                fn_strings[f].append(s)
            else:
                fn_consts[f].add(v)

    # --- names
    names = {}
    source = {}
    for f, n in KNOWN.items():
        if f in bounds:
            names[f] = n
            source[f] = 'read by hand (see MAIN-DISASSEMBLY.md)'
    shell = shell_tables(mem, strings, is_code)
    for _ta, n, fn, _h in shell:
        if fn in bounds:
            names.setdefault(fn, 'shell_' + n)
            source.setdefault(fn, 'shell command table')
    shell_names = {n for _ta, n, _fn, _h in shell}
    hint_users = collections.defaultdict(set)
    for f, ss in fn_strings.items():
        for s in ss:
            h = name_hint(s)
            if h:
                hint_users[h].add(f)

    def good_hint(h):
        if '::' in h:
            return True
        # "word: ..." counts only when it looks like an identifier or a
        # command name, and only one function prints it
        return len(hint_users[h]) == 1 and (h in shell_names or '_' in h or re.search(r'[a-z][A-Z]', h))

    for f, ss in fn_strings.items():
        if f in names or f is None:
            continue
        hints = collections.Counter(h for h in (name_hint(s) for s in ss) if h and good_hint(h))
        if hints:
            h, c = hints.most_common(1)[0]
            names[f] = h
            source[f] = 'debug text (%d of %d strings)' % (c, len(ss))
    # duplicate names get an address suffix
    seen = collections.Counter(names.values())
    for f in list(names):
        if seen[names[f]] > 1:
            names[f] = '%s@%x' % (names[f], f)

    def label(f):
        return names.get(f, 'fn_%06x' % f)

    # --- write the annotated listing
    with open(os.path.join(outdir, 'main-annotated.txt'), 'w', encoding='utf-8', newline='\n') as out:
        out.write('# SoundBridge 3.0.44 main program, Blackfin disassembly, annotated.\n'
                  '# Addresses are memory addresses (records laid at their own addresses).\n'
                  '# Function starts are inferred (CALL targets and LINK prologues); names\n'
                  '# come from the shell command tables or from debug text the function uses,\n'
                  '# and are guesses. A linear sweep also "disassembles" data inside the code\n'
                  '# area: stretches of ILLEGAL are data, not code.\n\n')
        for a, b, t in listing:
            if a in starts:
                cs = sorted(callers.get(a, ()), key=lambda x: x or 0)
                out.write('\n;; ---------------------------------------------------------------\n')
                out.write(';; %s  (0x%x .. 0x%x)%s\n' % (label(a), a, bounds[a], '  name from ' + source[a] if a in source else ''))
                if cs:
                    shown = ', '.join(label(c) if c is not None else '?' for c in cs[:12])
                    out.write(';; called from %d: %s%s\n' % (len(cs), shown, ' ...' if len(cs) > 12 else ''))
                if a in data_ptrs:
                    out.write(';; address stored in data at %s\n' % ', '.join('0x%x' % p for p in data_ptrs[a][:8]))
            comment = ''
            m = CALL_RE.search(t)
            if m:
                tgt = int(m.group(1), 16)
                if owner(tgt) is not None and tgt - owner(tgt) <= 8:
                    tgt = owner(tgt)
                    comment = '  ; -> ' + label(tgt)
            for v, s in refs.get(a, ()):
                comment += '  ; "%s"' % s.replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t')[:120]
            out.write('%8x:  %-24s %s%s\n' % (a, b, t, comment))

    # --- functions.tsv
    def clean(s):
        return s.replace('\t', '\\t').replace('\n', '\\n').replace('\r', '\\r')

    with open(os.path.join(outdir, 'functions.tsv'), 'w', encoding='utf-8', newline='\n') as out:
        out.write('address\tend\tbytes\tname\tname_source\tcallers\tin_data\tstrings_used\tfirst_strings\n')
        for f in order:
            ss = list(dict.fromkeys(fn_strings.get(f, ())))
            out.write('0x%x\t0x%x\t%d\t%s\t%s\t%d\t%d\t%d\t%s\n' % (
                f, bounds[f], bounds[f] - f, label(f), source.get(f, ''),
                len(callers.get(f, ())), len(data_ptrs.get(f, ())), len(ss),
                clean(' | '.join(s[:60] for s in ss[:4]))))

    with open(os.path.join(outdir, 'strings.tsv'), 'w', encoding='utf-8', newline='\n') as out:
        out.write('address\tused_by\ttext\n')
        for v in sorted(str_users):
            out.write('0x%x\t%s\t%s\n' % (v, ', '.join(label(f) for f in sorted(x for x in str_users[v] if x is not None)),
                                          clean(string_at(mem, strings, v))))

    with open(os.path.join(outdir, 'shell-commands.tsv'), 'w', encoding='utf-8', newline='\n') as out:
        out.write('table_entry\tcommand\thandler\thelp\n')
        for ta, n, fn, h in shell:
            out.write('0x%x\t%s\t0x%x\t%s\n' % (ta, n, fn, clean(h)))

    named = sum(1 for f in order if f in names)
    print('%d instructions, %d functions (%d named), %d strings used by code, %d shell table entries'
          % (len(listing), len(order), named, len(str_users), len(shell)))


if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == 'layout':
        cmd_layout(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 3 and sys.argv[1] == 'annotate':
        cmd_annotate(sys.argv[2])
    else:
        print(__doc__)
        sys.exit(2)
