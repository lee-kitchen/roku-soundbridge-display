"""The Roku command report (documentation/manuals/Roku-RCP-commands.md and .html), rebuilt from documentation/manuals/rcp-commands.json.

    py -3 py/rcp_report.py            rebuild the report (the app also does this each time it starts)
    py -3 py/rcp_report.py --probe    first re-test the read-only commands on the Roku, update their ticks, then rebuild

"In the app" is worked out from the source files, so it is always current. The "Works" column comes from the json file:
    ok       tried on the unit and it works          assumed  used every day and changes something, taken as working
    fail     tried and it does not work (say why in note)       (blank)  not tried
    "pin": true on a command stops --probe changing it
When something new works, change its "works" in rcp-commands.json (or run with --probe) and the report follows."""
import glob
import html
import io
import json
import os
import re
import socket
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
ROOT = os.path.dirname(APP)
DATA_FILE = os.path.join(ROOT, 'documentation', 'manuals', 'rcp-commands.json')
OUT_MD = os.path.join(ROOT, 'documentation', 'manuals', 'Roku-RCP-commands.md')
OUT_HTML = os.path.join(ROOT, 'documentation', 'manuals', 'Roku-RCP-commands.html')
TICK, CROSS = '✓', '✗'


def used_commands(cmds):
    src = ''
    for f in [os.path.join(APP, 'ui.html')] + glob.glob(os.path.join(HERE, '*.py')):
        if 'before' in os.path.basename(f) or os.path.basename(f) == 'rcp_report.py':
            continue
        try:
            src += open(f, encoding='utf-8', errors='ignore').read()
        except OSError:
            pass
    return {c for c in cmds if c not in ('exit', 'help') and re.search(r"['\"`\s]" + re.escape(c) + r"\b", src)}


def probe(data, ip):
    """Re-test the read-only commands (Get... and List...) on the Roku and update their ok / fail."""
    s = socket.create_connection((ip, 5555), timeout=4)
    s.settimeout(0.3)

    def cmd(c, w=6):
        s.sendall((c + '\r\n').encode())
        b, t, last = '', time.time(), time.time()
        while time.time() - t < w:
            try:
                d = s.recv(65536)
                if not d:
                    break
                b += d.decode('latin1')
                last = time.time()
            except Exception:
                if b and time.time() - last > 0.7:
                    break
        return b.replace('\r', '')
    cmd('x', 0.7)
    args = {'GetPresetInfo': ' 0', 'GetOption': ' standbyMode'}
    skip = {'GetDisplayData', 'GetListResult', 'GetDataResultType', 'GetSongInfo', 'ListPlaylistSongs', 'GetVizDataVU', 'GetVizDataFreq', 'GetVizDataScope', 'ListContainerContents'}
    changed = 0
    for cat in data['categories']:
        for x in cat['commands']:
            c = x['cmd']
            if x.get('pin'):                                    # a result decided by hand stays as it is
                continue
            if not (c.startswith(('Get', 'List')) or c.startswith('Search')) or c in skip or c.startswith('Search'):
                continue
            b = cmd(c + args.get(c, ''), 8 if c.startswith('List') else 2.5)
            lines = [l for l in b.split('\n') if l.strip() and 'TransactionInitiated' not in l]
            first = lines[0] if lines else ''
            bad = (not first) or bool(re.search(r'Error|UnknownCommand', first + ' ' + ' '.join(lines[:3])))
            m = re.search(r'ListResultSize (\d+)', b)
            empty = c.startswith('List') and m is not None and m.group(1) == '0'
            new = 'fail' if (bad or empty) else ('ok' if x['works'] != 'assumed' else 'assumed')
            if new != x['works']:
                x['works'] = new
                changed += 1
    s.close()
    return changed


def build(data=None):
    data = data or json.load(open(DATA_FILE, encoding='utf-8'))
    cmds = [x['cmd'] for c in data['categories'] for x in c['commands']]
    used = used_commands(cmds)
    n_ok = sum(1 for c in data['categories'] for x in c['commands'] if x['works'] == 'ok')
    n_as = sum(1 for c in data['categories'] for x in c['commands'] if x['works'] == 'assumed')
    n_bad = sum(1 for c in data['categories'] for x in c['commands'] if x['works'] == 'fail')
    mark = lambda w: TICK if w in ('ok', 'assumed') else CROSS if w == 'fail' else ''
    note = lambda x: (x['note'] + ('; ' if x['note'] else '') + 'in daily use, assumed good') if x['works'] == 'assumed' else x['note']
    when = time.strftime('%d %B %Y')
    md = io.StringIO()
    w = md.write
    w('# Roku SoundBridge commands: what the app uses and what works\n\nReport date: %s. Unit: %s.\n\n' % (when, data['unit']))
    w('The list of %d commands comes from the Roku itself (the `help` command on the control port, 5555). This page is rebuilt by `py/rcp_report.py` from `documentation/manuals/rcp-commands.json`.\n\n' % len(cmds))
    w('| Column | Meaning |\n|---|---|\n| **In the app** | ✓ = the app sends this command somewhere (worked out from the source). Blank = not used. |\n| **Works** | ✓ = works: tried on this unit, or (note says "in daily use, assumed good") used every day and changes something, so taken as working. ✗ = tried and does not work on this unit (the note says why). Blank = not tried. |\n\n')
    w('**Totals:** %d commands. The app uses %d. Working: %d (%d checked, %d assumed good from daily use). Not working: %d.\n\n' % (len(cmds), len(used), n_ok + n_as, n_ok, n_as, n_bad))
    for cat in data['categories']:
        w('## %s\n\n| Command | What it does | In the app | Works | Notes |\n|---|---|:-:|:-:|---|\n' % cat['name'])
        for x in cat['commands']:
            w('| `%s` | %s | %s | %s | %s |\n' % (x['cmd'], x['desc'], TICK if x['cmd'] in used else '', mark(x['works']), note(x)))
        w('\n')
    w('## Also used by the app, but not commands the Roku lists\n\n| Command | What it is |\n|---|---|\n')
    for e in data.get('extra', []):
        w('| `%s` | %s |\n' % (e['cmd'], e['what']))
    open(OUT_MD, 'w', encoding='utf-8').write(md.getvalue())
    H = html.escape
    h = io.StringIO()
    hw = h.write
    hw('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Roku SoundBridge commands</title><meta name="viewport" content="width=device-width,initial-scale=1"><style>')
    hw('body{font:14px/1.45 system-ui,Segoe UI,sans-serif;margin:0;background:#15171a;color:#e6e6e6}main{max-width:1180px;margin:0 auto;padding:20px 18px 60px}h1{font-size:22px;margin:0 0 6px}h2{font-size:17px;margin:28px 0 8px;color:#cfd4da}p{margin:6px 0;color:#aeb4bb}')
    hw('.sum{display:flex;gap:12px;flex-wrap:wrap;margin:14px 0}.sum div{background:#1e2126;border:1px solid #2c3036;border-radius:10px;padding:10px 16px}.sum b{display:block;font-size:22px;color:#fff}')
    hw('input{width:100%;max-width:380px;padding:9px 12px;border-radius:8px;border:1px solid #3a3f46;background:#1e2126;color:#fff;font:inherit;margin:8px 0}')
    hw('table{border-collapse:collapse;width:100%;background:#1b1e22;border:1px solid #2c3036;border-radius:8px;overflow:hidden}th,td{padding:7px 10px;text-align:left;border-top:1px solid #2a2e34;vertical-align:top}th{background:#23272d;color:#cfd4da;font-weight:600;border-top:0}')
    hw('td.c,th.c{text-align:center;width:84px}code{font:13px ui-monospace,Consolas,monospace;color:#9fe0b0}.ok{color:#46d37a;font-weight:700}.no{color:#ff6b6b;font-weight:700}.note{color:#9aa1a9}tr.hide{display:none}tr.gone td{text-decoration:line-through;opacity:.55}.key{display:flex;gap:18px;flex-wrap:wrap;margin:8px 0 4px}</style></head><body><main>')
    hw('<h1>Roku SoundBridge commands: what the app uses and what works</h1><p>Report date %s. Unit: %s. The %d commands come from the Roku itself (its <code>help</code> command). Rebuilt by <code>py/rcp_report.py</code>.</p>' % (when, H(data['unit']), len(cmds)))
    hw('<div class="sum"><div><b>%d</b>commands</div><div><b>%d</b>used by the app</div><div><b class="ok">%d</b>working</div><div><b class="no">%d</b>not working</div></div>' % (len(cmds), len(used), n_ok + n_as, n_bad))
    hw('<div class="key"><span><b>In the app ✓</b> the app sends it</span><span class="ok">✓ works (tried, or in daily use and assumed good)</span><span class="no">✗ tried, does not work here</span><span>blank = not tried</span></div><input id="q" placeholder="Filter commands..." oninput="f(this.value)">')
    for cat in data['categories']:
        hw('<h2>%s</h2><table><tr><th>Command</th><th>What it does</th><th class="c">In the app</th><th class="c">Works</th><th>Notes</th></tr>' % H(cat['name']))
        for x in cat['commands']:
            gone = 'no longer exist' in note(x).lower()                      # the service behind the command has gone: strike the whole row through
            hw('<tr%s><td><code>%s</code></td><td>%s</td><td class="c ok">%s</td><td class="c %s">%s</td><td class="note">%s</td></tr>' % (' class="gone"' if gone else '', x['cmd'], H(x['desc']), TICK if x['cmd'] in used else '', {'ok': 'ok', 'assumed': 'ok', 'fail': 'no'}.get(x['works'], ''), mark(x['works']), H(note(x))))
        hw('</table>')
    hw('<h2>Also used by the app, but not commands the Roku lists</h2><table><tr><th>Command</th><th>What it is</th></tr>')
    for e in data.get('extra', []):
        hw('<tr><td><code>%s</code></td><td>%s</td></tr>' % (H(e['cmd']), H(e['what'])))
    hw('</table><script>function f(v){v=v.toLowerCase();document.querySelectorAll("tr").forEach(function(r){if(r.querySelector("th"))return;r.classList.toggle("hide",v&&r.textContent.toLowerCase().indexOf(v)<0)})}</script></main></body></html>')
    open(OUT_HTML, 'w', encoding='utf-8').write(h.getvalue())
    return len(cmds), len(used), n_ok + n_as, n_bad


def main(argv):
    data = json.load(open(DATA_FILE, encoding='utf-8'))
    if '--probe' in argv:
        ip = ''
        try:
            ip = json.load(open(os.path.join(ROOT, 'app_config', 'roku-config.json'), encoding='utf-8')).get('ip', '')
        except (OSError, ValueError):
            pass
        n = probe(data, ip) if ip else 0
        json.dump(data, open(DATA_FILE, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
        print('probe: %d tick(s) changed' % n)
    print('%d commands, %d used by the app, %d working, %d not working' % build(data))


if __name__ == '__main__':
    main(sys.argv[1:])
