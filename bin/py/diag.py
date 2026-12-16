"""Diagnostics: ask the connected SoundBridge everything it will tell us, read-only, and write it up as a Markdown report.

Only questions that cannot change the unit are asked. Over RCP (port 5555) that is Get... and List... commands. Over the shell
(port 4444) it is a fixed list of read-only commands. Nothing here sets anything, reboots, flashes or runs the hidden
manufacturing / network-setup commands ('mfg', 'ipset')."""
import os
import re
import socket
import threading
import time

import display
from util import S, DATA

OUT_DIR = os.path.join(DATA, 'diagnostics')

# the running job: what the page polls to show each action as it happens
JOB = {'running': False, 'total': 0, 'n': 0, 'steps': [], 'result': None, 'at': 0.0}
_lock = threading.Lock()
_wake = [None]                                      # called to make the app redraw the Roku's display straight away


_last_wake = [0.0]


def _roku_says(n, total, label, done=False, secs=60):
    """Show the progress on the Roku's own display (screens.add_diag_scene draws it for the connected model). The state is set at every
    step but the display is asked to redraw at most about twice a second, so it stays calm; the display loop catches up by itself."""
    S.diag = {'n': n, 'total': total, 'label': label, 'done': done, 'until': time.time() + secs}
    now = time.time()
    if _wake[0] and (done or now - _last_wake[0] >= 0.45):
        _last_wake[0] = now
        _wake[0]()


# ---- spoken progress: the Roku says the milestones out loud (speech.py makes the clips, the app serves them, PlayStation plays them) ----
SAYINGS = [('Roku remote:', 'Asking the unit about its settings.'), ('Roku shell:', 'Reading from the shell.'), ('Roku help:', 'Reading the help text.'),
           ('Scanning for open', 'Scanning the network ports.'), ('Reading the unit\'s web page: Status', 'Reading the unit\'s web pages.'),
           ('Screenshot of', 'Taking screenshots of the web pages.'), ('Capturing what the display', 'Capturing the display.'),
           ('Pinging', 'Checking the network.'), ('Volume: set to its own value', 'Starting the advanced checks. The volume will move a little.'),
           ('Comparing with the last', 'Nearly done.'), ('Writing the report', 'Writing the report.')]
SPOKEN = [t for _, t in SAYINGS] + ['Performing diagnostic checks.', 'Diagnostics complete. The report is saved.', 'Diagnostics did not finish.']      # every sentence that can be said
_SPK = {'on': False, 'ip': '', 'port': 0, 'said': set(), 'pending': None, 'played': False, 'lock': threading.Lock(), 'busy': False, 'last': 0.0}


def _spk_play(text):
    """Make (or fetch) the clip and ask the Roku to play it. Returns how many seconds the clip lasts, or 0."""
    import speech
    name = speech.make(text)
    if not name:
        return 0
    raw = speech.read(name) or b''
    try:
        s = socket.create_connection((_SPK['ip'], 5555), timeout=4)
        try:
            s.settimeout(1.0)
            try:
                s.recv(4096)
            except socket.timeout:
                pass
            s.sendall(('PlayStation ' + speech.url_for(_SPK['ip'], _SPK['port'], name[:-4] + '.pls') + '\r\n').encode())
            try:
                s.recv(4096)
            except socket.timeout:
                pass
        finally:
            s.close()
    except OSError:
        return 0
    _SPK['played'] = True
    return max(0.5, len(raw) / speech.BYTES_PER_SEC - speech.PAD)        # how long the words last (the silence after them is not counted)


def _spk_stop():
    """Stop the Roku's playback (it would otherwise replay a finished clip again and again)."""
    try:
        s = socket.create_connection((_SPK['ip'], 5555), timeout=4)
        try:
            s.sendall(b'Stop\r\n')
            time.sleep(0.4)
        finally:
            s.close()
    except OSError:
        pass


def _spk_worker():
    """Say the newest waiting phrase, never faster than one at a time with a short gap, so the speech cannot pile up."""
    while True:
        with _SPK['lock']:
            text = _SPK['pending']
            _SPK['pending'] = None
            if text is None:
                _SPK['busy'] = False
                return
        dur = _spk_play(text)
        time.sleep(dur + 1.8)                                  # the words, plus the unit's start-up delay: stopped inside the silence that follows
        _spk_stop()
        time.sleep(1.2)                                        # a clear gap before the next sentence


def _say(text):
    if not _SPK['on']:
        return
    with _SPK['lock']:
        _SPK['pending'] = text
        if _SPK['busy']:
            return
        _SPK['busy'] = True
    threading.Thread(target=_spk_worker, daemon=True).start()


def _spk_for(label):
    for key, text in SAYINGS:
        if label.startswith(key) and key not in _SPK['said']:
            _SPK['said'].add(key)
            _say(text)
            return


def _spk_finish(ok):
    """Say the last sentence, let it finish and stop the Roku's playback (only if this run started it)."""
    if not _SPK['on']:
        return
    with _SPK['lock']:
        _SPK['pending'] = None
    while _SPK['busy']:                                        # let a phrase that is being said finish first
        time.sleep(0.3)
    dur = _spk_play('Diagnostics complete. The report is saved.' if ok else 'Diagnostics did not finish.')
    time.sleep(dur + 1.8)
    if _SPK['played']:
        _spk_stop()
    _SPK['on'] = False


def _spk_begin(ip, port):
    """Start speaking, but only if the Roku is idle (never talk over something that is playing). Returns a note."""
    import speech
    if not (speech.can_make() or all(speech.cached(t) for t in SPOKEN)):
        return 'Spoken progress was asked for but some of the spoken clips are missing from bin/speech, and this computer cannot make them (that needs Windows and ffmpeg).'
    try:
        s = socket.create_connection((ip, 5555), timeout=4)
        s.settimeout(0.5)
        try:
            s.recv(4096)
        except socket.timeout:
            pass
        s.sendall(b'GetTransportState\r\n')
        time.sleep(0.5)
        st = s.recv(4096).decode('utf-8', 'replace')
        s.close()
    except OSError as e:
        return f'Spoken progress was asked for but the unit could not be asked ({e}).'
    if 'stop' not in st.lower():
        return 'Spoken progress was asked for but the unit was not idle (it was playing or paused), so nothing was spoken.'
    _SPK.update(on=True, ip=ip, port=port, said=set(), pending=None, played=False, busy=False)
    _say('Performing diagnostic checks.')
    return ''



def _begin(label):
    if _SPK['on']:
        _spk_for(label)
    with _lock:
        JOB['n'] += 1
        JOB['steps'].append({'label': label, 'ok': None, 'detail': ''})
        n, tot = JOB['n'], JOB['total']
    _roku_says(n, tot, label)


def _end(ok=True, detail=''):
    with _lock:
        if JOB['steps']:
            JOB['steps'][-1].update(ok=bool(ok), detail=detail)

# read-only shell commands (port 4444). Each is a plain 'tell me' command on the unit's own list ('?').
SHELL_CMDS = ['?', 'version', 'displaytype', 'romcheck', 'ifconfig', 'memstat', 'ps', 'uptime', 'time', 'cycles', 'log', 'irman list']

# read-only RCP commands (port 5555). (command, what it tells us)
RCP_CMDS = [
    ('GetFriendlyName', 'Name'), ('GetSoftwareVersion', 'Software version'), ('GetBootMode', 'Boot mode'),
    ('GetUniqueId', 'Unique id'), ('GetMACAddress', 'MAC address'), ('GetIPAddress', 'IP address'),
    ('GetLinkStatus', 'Network link'), ('GetIfConfig', 'Network interface'), ('GetPowerState', 'Power state'),
    ('GetTime', 'Clock'), ('GetDate', 'Date'), ('GetTimeZone', 'Time zone'), ('GetLanguage', 'Menu language'),
    ('GetOption standbyMode', 'Standby mode'), ('GetOption bootMode', 'Start-up behaviour'),
    ('GetInitialSetupComplete', 'First-time setup done'), ('GetRequiredSetupSteps', 'Setup steps still to do'),
    ('GetVolume', 'Volume'), ('GetTransportState', 'Playback state'), ('GetVisualizer', 'Current view'),
    ('GetVisualizerMode', 'View mode'), ('GetConnectedServer', 'Connected music server'), ('GetActiveServerInfo', 'Server in use'),
    ('GetWiFiNetworkSelection', 'Wi-Fi network chosen'), ('GetConnectedWiFiNetwork', 'Wi-Fi network joined'),
    ('GetWiFiSignalQuality', 'Wi-Fi signal'), ('ServerGetCapabilities', 'Server capabilities'),
    ('GetCurrentSongInfo', 'Current song'), ('GetElapsedTime', 'Elapsed time'), ('GetTotalTime', 'Total time'), ('GetCurrentNowPlayingIndex', 'Queue position'),
    ('GetTermsOfServiceUrl', 'Terms of service address'), ('GetProgressMode', 'Progress messages'), ('GetListResultType', 'List result type'), ('GetDataResultType', 'Data result type'),
    ('GetCurrentContainerPath', 'Browse position'),
    ('GetOption scrollLongInfo', 'Option: scroll long info'), ('GetOption skipUnchecked', 'Option: skip unchecked items'),
    ('GetOption wmaThreshold', 'Option: WMA Lossless threshold'), ('GetOption dataUpload', 'Option: data upload'),
]
RCP_LISTS = [('ListLanguages', 'Menu languages offered'), ('ListServers', 'Music servers seen'), ('ListPresets', 'Radio presets'), ('ListVisualizers', 'Views'), ('help', 'Commands the unit lists')]


def _shell(ip, cmds, label='Roku shell: '):
    """Run read-only shell commands, one at a time; returns {cmd: text}. Stops quietly if the unit goes quiet."""
    out = {}
    s = socket.create_connection((ip, 4444), timeout=4)
    try:
        s.settimeout(0.35)

        def drain(t):
            buf = b''
            end = time.time() + t
            while time.time() < end:
                try:
                    b = s.recv(8192)
                    if not b:
                        break
                    buf += b
                    end = max(end, time.time() + 0.25)        # more is still arriving
                except socket.timeout:
                    if buf:
                        break
            return buf.decode('utf-8', 'replace')
        drain(0.8)
        for c in cmds:
            _begin(label + c)
            s.sendall((c + '\r\n').encode())
            out[c] = drain(2.0 if c in ('ps', 'log') else (0.8 if c.startswith('help ') else 1.2))
            out[c + '@'] = repr(time.time())
            _end(bool(out[c].strip()), 'no reply' if not out[c].strip() else '')
    finally:
        s.close()
    return out


def _clean(txt, cmd):
    """The command's own output, without the echo, the prompt and blank edges."""
    t = txt.replace('\r', '')
    lines = [l for l in t.split('\n')]
    while lines and (lines[0].strip() == '' or lines[0].strip() == cmd or lines[0].strip().endswith('> ' + cmd)):
        lines.pop(0)
    while lines and (lines[-1].strip() == '' or lines[-1].strip().endswith('SoundBridge>')):
        lines.pop()
    return '\n'.join(lines).strip()


def _rcp(ip, cmds, lists):
    """Ask RCP one command at a time on a private session of its own. Returns {cmd: [lines]}."""
    out = {}
    s = socket.create_connection((ip, 5555), timeout=4)
    try:
        s.settimeout(0.3)

        def read(is_list):
            buf = b''
            start = last = time.time()
            limit = 8.0 if is_list else 2.0
            while time.time() - start < limit:
                try:
                    b = s.recv(65536)
                    if not b:
                        break
                    buf += b
                    last = time.time()
                    txt = buf.decode('utf-8', 'replace')
                    if is_list and 'ListResultEnd' in txt:
                        break
                except socket.timeout:
                    if buf and time.time() - last > (0.6 if is_list else 0.35):
                        break
            return buf.decode('utf-8', 'replace')
        read(False)                                                 # banner
        for c, is_list in [(c, False) for c in cmds] + [(c, True) for c in lists]:
            _begin(('Roku remote: ' if not is_list else 'Roku list: ') + c)
            s.sendall((c + '\r\n').encode())
            out[c] = [l.rstrip('\r') for l in read(is_list).split('\n') if l.strip()]
            bad = not out[c] or any(l.startswith(c.split(' ')[0] + ': ') and ('Error' in l or 'Generic' in l) for l in out[c])
            out[c + '@'] = [repr(time.time())]
            _end(not bad, (f'{len(out[c])} lines' if is_list and out[c] else '') if not bad else 'the unit gave an error or no answer')
    finally:
        s.close()
    return out


def _val(lines, cmd):
    """The value after 'Command:'. Commands that answer on several lines are joined with commas (the closing 'OK' is dropped)."""
    name = cmd.split(' ')[0]
    vals = [l[len(name) + 1:].strip() for l in lines or [] if l.startswith(name + ':')]
    vals = [x for x in vals if x != 'OK'] if len(vals) > 1 else vals
    return ', '.join(vals)


def _sec(title, body):
    return '\n## ' + title + '\n\n' + body.strip() + '\n'


def _code(txt):
    return '```\n' + (txt.strip() or '(no reply)') + '\n```'


def _table(rows, head=('Item', 'Value')):
    o = ['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)]
    for r in rows:
        o.append('| ' + ' | '.join(str(x).replace('|', '\\|').replace('\n', ' ') or '-' for x in r) + ' |')
    return '\n'.join(o)


# ---- extra read-only sources -------------------------------------------------------------------------------------------

# 'help <command>' prints a command's usage and does nothing else. The ones that act (restart, clear settings, clear the log,
# leave the shell, the manufacturing menu, the RCP shell, screen clearing) are left out so that nothing is ever near them.
HELP_SKIP = {'reboot', 'clearsettings', 'logclear', 'exit', 'mfg', 'rcp', 'clear', 'help', '?'}
HELP_CMDS = ['stty', 'consoleprint', 'version', 'cycles', 'uptime', 'ps', 'ifconfig', 'ping', 'ipset', 'sketch', 'irman', 'memstat', 'romcheck',
             'log', 'logadd', 'attract', 'irwait', 'displaytype', 'time', 'softwareupgrade', 'srbmod']
PORTS = [(21, 'FTP'), (23, 'Telnet'), (80, 'Web server'), (443, 'Secure web'), (3483, 'SlimProto'), (4444, 'Shell (telnet)'), (5555, 'RCP (remote control)'), (8080, 'Alternate web'), (9000, 'Slim web')]
EXTRA_STEPS = 25                                              # ports, 3 web pages, display picture, ROM size, firmware file, comparison, writing (+ counted below)
VOLATILE = {'Uptime', 'Unit time', 'Unit date', 'Shell `time`', 'Processor cycles', 'Playback state', 'Volume', 'Current view', 'View mode', 'Power state',
            'Connected music server', 'Server in use', 'Clock', 'Date', 'Display update counter', 'Memory in use', 'Memory in use, a minute later',
            'Highest memory use so far', 'Largest free block'}


def _http(ip, port, path, limit=2000000):
    """GET a page from the unit's own web server. Returns (status, server, text) or (0, '', error). Read only: no forms are ever posted."""
    import http.client
    try:
        c = http.client.HTTPConnection(ip, port, timeout=6)
        c.request('GET', path, headers={'User-Agent': 'roku-diagnostics'})
        r = c.getresponse()
        body = r.read(limit).decode('utf-8', 'replace')
        c.close()
        return r.status, r.getheader('Server') or '', body
    except (OSError, http.client.HTTPException) as e:
        return 0, '', str(e)


def _strip(t):
    import html
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', t))).strip()


def _web_status(body):
    rows = []
    m = re.search(r'running software version\s*([\w.]+)', _strip(body), re.I)
    if m:
        rows.append(['Software version (web page)', m.group(1)])
    for k, v in re.findall(r'<th>(.*?)</th>\s*<td>(.*?)</td>', body, re.S | re.I):
        rows.append([_strip(k).rstrip(':'), _strip(v)])
    return rows


def _web_config(body):
    """The Configuration page's current choices: each drop-down's selected option and each text box's value (nothing is submitted)."""
    rows = []
    for name, inner in re.findall(r'<SELECT NAME="([^"]+)"[^>]*>(.*?)</SELECT>', body, re.S | re.I):
        sel = re.search(r'<OPTION SELECTED>\s*([^\n<]*)', inner, re.I)
        rows.append([name, _strip(sel.group(1)) if sel else '(none marked)'])
    for name, val in re.findall(r'<INPUT TYPE="TEXT" NAME="([^"]+)"[^>]*?VALUE="([^"]*)"', body, re.I):
        rows.append([name, val if val != '' else '(blank)'])
    return rows


def _display_png(ip):
    """The unit's screen right now as a PNG (data address), from RCP GetDisplayData (512 x 32, 4 bytes per column, top pixel = top bit)."""
    import base64
    import struct
    import zlib
    import mirror
    b = base64.b64decode(mirror.grab() or '')
    if len(b) != 2048:
        return ''
    sc, W, H = 2, 512, 32
    raw = bytearray()
    for y in range(H * sc):
        row = bytearray([0])
        yy = y // sc
        for x in range(W * sc):
            on = (b[(x // sc) * 4 + (yy >> 3)] >> (7 - (yy & 7))) & 1
            row += bytes((98, 242, 224)) if on else bytes((12, 20, 22))
        raw += row

    def ck(t, d):
        c = struct.pack('>I', len(d)) + t + d
        return c + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    png = b'\x89PNG\r\n\x1a\n' + ck(b'IHDR', struct.pack('>IIBBBBB', W * sc, H * sc, 8, 2, 0, 0, 0)) + ck(b'IDAT', zlib.compress(bytes(raw), 9)) + ck(b'IEND', b'')
    return 'data:image/png;base64,' + base64.b64encode(png).decode()


def _counters(logtxt):
    return {k: int(v) for k, v in re.findall(r'^(\w+):\s*(\d+)\s*$', logtxt, re.M)}


def _fonts_section():
    rows = [['`Fixed8`, `Fixed16`', 'U+0020 to U+00FF', 'Western text, 8 and 16 pixels, fixed width'],
            ['`ZurichBold16`, `ZurichLite16`, `ZurichBold32`', 'U+0020 to U+00FF', 'Western text: the main display fonts (16 and 32 pixels)'],
            ['`SansSerif16`', 'U+0020 to U+00FF', 'Sans-serif Western text'],
            ['`MicrosoftSansSerif16`', 'U+0370 to U+046F', 'Greek and Cyrillic'],
            ['`KochiGothic16`', 'U+3000 to U+30FF, U+4E00 to U+9FFF, U+FF60 to U+FF9F', 'Japanese: kana, Han characters (about 12,157 drawn) and half-width katakana'],
            ['Zurich punctuation (16 and 32)', 'U+2000 to U+206F', 'Dashes, quotes, bullets'],
            ['Arphic simplified and traditional (14)', 'U+3000 to U+9FFF', 'Chinese: in the firmware file, but the unit offers no Chinese menu language'],
            ['Arphic compatibility (16)', 'U+FE30 to U+FFE5', 'CJK compatibility and full-width forms']]
    out = 'Taken from the firmware file (`Firmware_Fonts.md`), **not read from the unit**: the unit has no command that lists its fonts.\n\n' + _table(rows, ('Font', 'Characters', 'Used for'))
    try:
        import json
        from util import APP
        with open(os.path.join(APP, 'fontmetrics.json'), encoding='utf-8-sig') as f:
            m = json.load(f)
        mr = []
        for k in sorted(m, key=lambda x: int(x)):
            w = [v for v in m[k].values() if isinstance(v, (int, float))]
            if w:
                mr.append([f'`font {k}`', len(w), min(w), max(w), f'{sum(w) / len(w):.1f}'])
        out += '\n\nThe Roku\'s own numbered fonts (`font N` in the display commands) as this app measured them (widths in pixels):\n\n' + _table(mr, ('Font', 'Characters measured', 'Narrowest', 'Widest', 'Average'))
    except (OSError, ValueError):
        pass
    return out


def _tables(md):
    """{(section, item): value} for every two-column table row, to compare two reports."""
    out, sec = {}, ''
    for l in md.split('\n'):
        if l.startswith('## '):
            sec = l[3:].strip()
        m = re.match(r'^\| (.+?) \| (.*) \|$', l)
        if m and not set(m.group(1)) <= {'-', ' '} and m.group(1) not in ('Item', 'Feature', 'Font'):
            out[(sec, m.group(1))] = m.group(2)
    return out


def _scrub(text, secrets):
    """Replace every personal name that appears anywhere in the text (the player's name, Wi-Fi network, music servers, preset names, this PC's name and
    the Windows user) with (hidden), whatever table or raw output it turns up in."""
    import getpass, socket
    extra = []
    for f in (socket.gethostname, getpass.getuser):
        try:
            n_ = f()
            if len(n_) >= 5:                                  # a short name (info, pc) is also an ordinary word
                extra.append(n_)
        except Exception:
            pass
    seen = set()
    for s in sorted([str(x).strip() for x in list(secrets) + extra if x], key=len, reverse=True):
        if len(s) < 3 or s.lower() in seen or s.lower() in ('soundbridge', 'internet radio', 'none', 'unknown', 'unavailable', 'ok'):
            continue
        seen.add(s.lower())
        text = re.sub(r'(?<![A-Za-z0-9])' + re.escape(s) + r'(?![A-Za-z0-9])', '(hidden)', text, flags=re.I)
    try:
        text = re.sub(r'(?i)(Users[\\/])[^\\/\s]+', r'\1(hidden)', text)
    except re.error:
        pass
    return text


def _mask(text):
    """Hide addresses for a report that will be shared: MAC addresses keep their last byte, IPv4 addresses keep their first two numbers."""
    text = re.sub(r'\b(?:[0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})\b', lambda m: 'XX:XX:XX:XX:XX:' + m.group(1), text)
    return re.sub(r'\b(\d{1,3})\.(\d{1,3})\.\d{1,3}\.\d{1,3}\b', lambda m: m.group(0) if m.group(1) in ('0', '255') else f'{m.group(1)}.{m.group(2)}.x.x', text)


LANG_NAMES = {'eng': 'English', 'ger': 'German', 'spa': 'Spanish', 'fre': 'French', 'que': 'French (Canadian)', 'ita': 'Italian', 'dut': 'Dutch',
              'swe': 'Swedish', 'jpn': 'Japanese', 'cht': 'Chinese (Traditional)', 'chs': 'Chinese (Simplified)'}
ICON_MODELS = ['M2000', 'M1000', 'M1001', 'M500', 'M400', 'R1000', 'MR1000']


def _parse_strings(txt):
    """The language resource file: {language code: (strings present, strings that differ from the English text)} and the number of strings."""
    keys, cur = {}, None
    for l in txt.replace('\r', '').split('\n'):
        if l.startswith('SR_'):
            cur = l.strip()
            keys[cur] = {}
        elif cur and l.startswith('\t'):
            m = re.match(r'^\t(\w{3})\s+"(.*)"\s*$', l)
            if m:
                keys[cur][m.group(1)] = m.group(2)
    langs = {}
    for k, d in keys.items():
        for code, t in d.items():
            a, b = langs.get(code, (0, 0))
            langs[code] = (a + 1, b + (1 if t != d.get('eng', t) else 0))
    return langs, len(keys)


def _parse_presets(body):
    """The presets page: [(slot, name, kind, address)]. Read only."""
    out = []
    names = dict(re.findall(r'NAME="PresetName\?(\d+)"[^>]*VALUE="([^"]*)"', body, re.I))
    locs = dict(re.findall(r'NAME="PresetLocation\?(\d+)"[^>]*VALUE="([^"]*)"', body, re.I))
    kinds = {}
    for n, inner in re.findall(r'<SELECT NAME="PresetKind\?(\d+)"[^>]*>(.*?)</SELECT>', body, re.S | re.I):
        m = re.search(r'<OPTION SELECTED>\s*([^\n<]*)', inner, re.I)
        kinds[n] = m.group(1).strip() if m else '?'
    import html
    for n in sorted(names, key=int):
        out.append((int(n), html.unescape(names[n]), kinds.get(n, '?'), html.unescape(locs.get(n, ''))))
    return out


def _where(url):
    """Where a preset's stream address really goes: 'via this PC' (the app's relay) or the stream's own host. No query strings or tokens are kept."""
    import urllib.parse
    u = urllib.parse.urlparse(url)
    if u.path.rstrip('/').endswith('/radio') and 's=' in u.query and 'u=' not in u.query:        # one of this app's short links
        return 'via this PC', 'a short link on this app'
    if u.path.rstrip('/').endswith('/radio') and 'u=' in u.query:
        inner = urllib.parse.urlparse(urllib.parse.unquote(urllib.parse.parse_qs(u.query).get('u', [''])[0]))
        return 'via this PC', inner.netloc or '?'
    host = (u.hostname or '')
    if re.match(r'^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)', host):                 # an address on your own network
        return ('via this PC', u.netloc + ' (this app)') if u.port in (8090, 8091) else ('on your network', u.netloc)
    return 'direct', u.netloc or url[:40]


def _parse_ps(txt):
    """The thread list: [(name, status, stack size, most used)]."""
    rows = []
    for l in txt.split('\n'):
        m = re.match(r'^\s*(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\S+(?: \S+)*?)\s{2,}(\S.*?)\s*$', l)
        if m:
            rows.append((m.group(6), m.group(5), int(m.group(3)), int(m.group(4))))
    return rows


def _latency(ip):
    """How quickly the unit answers: TCP connect to each service, a web page, an RCP question and a shell command. Milliseconds, best of several."""
    res = {}

    def best(f, n=5):
        t = []
        for _ in range(n):
            try:
                t.append(f())
            except OSError:
                pass
        return (min(t), sum(t) / len(t), len(t)) if t else None

    def conn(port):
        def f():
            t0 = time.perf_counter()
            s = socket.create_connection((ip, port), timeout=2)
            d = time.perf_counter() - t0
            s.close()
            return d * 1000
        return f
    for port, nm in ((80, 'Web server connect'), (4444, 'Shell connect'), (5555, 'RCP connect')):
        res[nm] = best(conn(port))

    def web():
        t0 = time.perf_counter()
        c, _s, _b = _http(ip, 80, '/SoundBridgeNP.html', 20000)
        if not c:
            raise OSError('no page')
        return (time.perf_counter() - t0) * 1000
    res['Web page (Now Playing, 1.3 KB)'] = best(web, 3)

    def rcp():
        s = socket.create_connection((ip, 5555), timeout=3)
        try:
            s.settimeout(2)
            buf = b''
            while b'ready' not in buf:
                b = s.recv(4096)
                if not b:
                    raise OSError('closed')
                buf += b
            t = []
            for _ in range(5):
                t0 = time.perf_counter()
                s.sendall(b'GetVolume\r\n')
                r = b''
                while b'GetVolume:' not in r or not r.endswith(b'\n'):
                    b = s.recv(4096)
                    if not b:
                        raise OSError('closed')
                    r += b
                t.append((time.perf_counter() - t0) * 1000)
            return t
        finally:
            s.close()
    try:
        t = rcp()
        res['RCP question (GetVolume), on an open session'] = (min(t), sum(t) / len(t), len(t))
    except OSError:
        res['RCP question (GetVolume), on an open session'] = None
    return res


SHOT_PAGES = [('Now Playing', '/SoundBridge.html', 520), ('Presets', '/SoundBridgePresets.html', 1760), ('Configuration', '/SoundBridgeConfig.html', 1920), ('Status', '/SoundBridgeStatus.html', 480)]


def _browser():
    for p_ in (r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe', r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
               r'C:\Program Files\Google\Chrome\Application\chrome.exe', r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe'):
        if os.path.isfile(p_):
            return p_
    return ''


def _shot(ip, path, height):
    """A picture of one of the unit's own web pages, drawn by this PC's Edge or Chrome (headless). Returns a PNG data address, or ''."""
    import base64
    import subprocess
    import tempfile
    exe = _browser()
    if not exe:
        return ''
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'page.png')
        try:
            subprocess.run([exe, '--headless', '--disable-gpu', '--no-first-run', '--hide-scrollbars', '--user-data-dir=' + os.path.join(td, 'profile'),
                            f'--window-size=1000,{height}', '--screenshot=' + out, f'http://{ip}{path}'], capture_output=True, timeout=45, check=False)
        except (OSError, subprocess.SubprocessError):
            return ''
        try:
            with open(out, 'rb') as f:
                b = f.read()
        except OSError:
            return ''
    return 'data:image/png;base64,' + base64.b64encode(b).decode() if b[:4] == b'\x89PNG' else ''


def _http_len(ip, path):
    """(status, bytes, md5) of a file on the unit's web server."""
    import hashlib
    import http.client
    try:
        c = http.client.HTTPConnection(ip, 80, timeout=6)
        c.request('GET', path)
        r = c.getresponse()
        b = r.read(500000)
        c.close()
        return r.status, len(b), hashlib.md5(b).hexdigest()[:8]
    except (OSError, http.client.HTTPException):
        return 0, 0, ''


MENU_NAME = {'eng': 'English', 'ger': 'Deutsch', 'spa': 'Español', 'fre': 'Français', 'que': 'Français canadien', 'ita': 'Italiano', 'dut': 'Nederlands', 'swe': 'Svenska', 'jpn': '日本語'}


KNOWN_PORTS = {80: 'Web server', 4444: 'Shell (telnet)', 5555: 'RCP (remote control)', 8080: 'Alternate web server'}
EXTRA_PORTS = [1900, 2049, 3000, 3483, 3689, 5000, 5001, 5353, 5900, 6000, 7000, 8000, 8008, 8081, 8085, 8090, 8443, 8888, 9000, 9090, 9999, 10000, 49152, 49153, 50000, 52000, 54321, 60000]
WEB_FILES = ['/SoundBridge.html', '/SoundBridgeNP.html', '/SoundBridgePresets.html', '/SoundBridgeConfig.html', '/SoundBridgeStatus.html', '/SoundBridgeStyle.css',
             '/SoundBridgePresetStyle.css', '/SoundBridgePresetScript.js', '/FS/archive/SoundBridgeStrings.txt'] + \
            ['/' + g_ + '.gif' for g_ in ('next', 'prev', 'play-a', 'play-i', 'pause-a', 'pause-i', 'stop-a', 'stop-i', 'rpt-all', 'rpt-off', 'rpt-one', 'shuf-on', 'shuf-off')]


def _scan(ip):
    """Which TCP ports accept a connection: 1 to 1100 and a list of well-known higher ones. A connection is made and closed; nothing is sent.
    The unit's own ports are asked one at a time with a longer wait and a second try, because a busy unit is slow to accept; the rest are
    tried in parallel with a short wait."""
    import concurrent.futures as cf

    def one(p, wait):
        s = socket.socket()
        s.settimeout(wait)
        try:
            s.connect((ip, p))
            return p
        except OSError:
            return 0
        finally:
            s.close()
    found = set()
    for p in KNOWN_PORTS:
        for _ in range(2):
            if one(p, 2.0):
                found.add(p)
                break
            time.sleep(0.3)
    rest = [p for p in list(range(1, 1101)) + EXTRA_PORTS if p not in KNOWN_PORTS]
    with cf.ThreadPoolExecutor(48) as ex:
        found.update(x for x in ex.map(lambda p: one(p, 0.6), rest) if x)
    return sorted(found)


def _banners(ip):
    """What the shell and RCP ports say as soon as someone connects (nothing is sent)."""
    out = {}
    for port in (4444, 5555):
        try:
            s = socket.create_connection((ip, port), timeout=3)
            s.settimeout(1.2)
            buf = b''
            try:
                while True:
                    b = s.recv(2048)
                    if not b:
                        break
                    buf += b
                    s.settimeout(0.5)
            except socket.timeout:
                pass
            s.close()
            out[port] = buf.decode('utf-8', 'replace').replace('\r', '').strip()
        except OSError as e:
            out[port] = f'(no connection: {e})'
    return out


def _web_headers(ip):
    """The web server's headers for GET, HEAD and OPTIONS on '/', and what it says to a page that does not exist. Read only."""
    import http.client
    rows = []
    for method, path in (('GET', '/'), ('HEAD', '/'), ('OPTIONS', '/'), ('GET', '/no-such-page')):
        try:
            c = http.client.HTTPConnection(ip, 80, timeout=5)
            c.request(method, path)
            r = c.getresponse()
            r.read(200)
            hd = '; '.join(f'{k}: {v}' for k, v in r.getheaders())
            c.close()
            rows.append([f'{method} {path}', r.status, hd])
        except (OSError, http.client.HTTPException) as e:
            rows.append([f'{method} {path}', '-', str(e)])
    return rows


def _web_inventory(ip):
    """Every file the firmware says the web server holds, asked for in turn: (path, status, bytes, fingerprint)."""
    return [(p_,) + _http_len(ip, p_) for p_ in WEB_FILES]


def _ping(ip):
    """This PC's own ping of the unit (5 tries): {'loss', 'min', 'avg', 'max', 'ttl'} or {}."""
    import subprocess
    try:
        r = subprocess.run(['ping', '-n', '5', '-w', '1000', ip] if os.name == 'nt' else ['ping', '-c', '5', '-W', '1', ip], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return {}
    t = r.stdout
    out = {}
    m = re.search(r'(\d+)%\s*(?:loss|packet loss)', t)
    if m:
        out['loss'] = m.group(1) + '%'
    m = re.search(r'Minimum = (\d+)ms, Maximum = (\d+)ms, Average = (\d+)ms', t) or re.search(r'= ([\d.]+)/([\d.]+)/([\d.]+)', t)
    if m:
        a, b, c = m.groups()
        out.update(min=a, max=b if 'Minimum' in t else c, avg=c if 'Minimum' in t else b)
    m = re.search(r'TTL=(\d+)', t, re.I) or re.search(r'ttl=(\d+)', t)
    if m:
        out['ttl'] = m.group(1)
    return out


def _mdns(ip):
    """Ask, by direct and by multicast Bonjour (mDNS) question, which services the unit advertises. Returns the names heard from the unit (often none)."""
    import struct

    def q(name):
        return struct.pack('>HHHHHH', 0, 0, 1, 0, 0, 0) + b''.join(bytes([len(p)]) + p.encode() for p in name.split('.')) + b'\x00' + struct.pack('>HH', 12, 0x8001)
    heard = set()
    for dest in ((ip, 5353), ('224.0.0.251', 5353)):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.settimeout(1.2)
            s.bind(('', 0))
            s.sendto(q('_services._dns-sd._udp.local'), dest)
            end = time.time() + 1.2
            while time.time() < end:
                d, a = s.recvfrom(4096)
                if a[0] == ip:
                    heard.update(x.decode() for x in re.findall(rb'[\x20-\x7e]{4,}', d))
        except OSError:
            pass
        finally:
            s.close()
    return sorted(heard)


def _display_rate(ip):
    """The display's own update counter (RCP GetDisplayUpdateID read three times, a second apart): (updates per second, last value). The counter
    counts changes of the picture, so on a still display it does not move."""
    try:
        s = socket.create_connection((ip, 5555), timeout=3)
    except OSError:
        return 0.0, None
    try:
        s.settimeout(1.5)
        buf = b''
        while b'ready' not in buf:
            b = s.recv(2048)
            if not b:
                return 0.0, None
            buf += b
        pts = []
        for _ in range(3):
            s.sendall(b'GetDisplayUpdateID\r\n')
            r = b''
            while not r.endswith(b'\n'):
                b = s.recv(2048)
                if not b:
                    break
                r += b
            m = re.search(rb'GetDisplayUpdateID:\s*(\d+)', r)
            if m:
                pts.append((time.time(), int(m.group(1))))
            time.sleep(1.0)
        if len(pts) >= 2 and pts[-1][0] > pts[0][0]:
            return (pts[-1][1] - pts[0][1]) / (pts[-1][0] - pts[0][0]), pts[-1][1]
        return 0.0, (pts[-1][1] if pts else None)
    except OSError:
        pass
    finally:
        s.close()
    return 0.0, None


def _fw_language_note(winv):
    """Whether the unit's language file is the very same file as the one inside the supplied update.rok (compared by checksum)."""
    import hashlib
    from util import ROOT
    fp = os.path.join(ROOT, 'documentation', 'firmware', 'rom-map', 'resources', 'IDR_SOUNDBRIDGE_STRINGS.txt')
    try:
        with open(fp, 'rb') as f:
            local = f.read()
    except OSError:
        return '\nThe supplied firmware\'s decoded language resource was not found, so the two could not be compared.\n'
    unit = next((w_ for w_ in winv if w_[0].endswith('SoundBridgeStrings.txt')), None)
    if not unit or unit[1] != 200:
        return ''
    same = unit[3] == hashlib.md5(local).hexdigest()[:8] and unit[2] == len(local)
    return ('\n**Compared with the supplied firmware:** this file is ' + ('**byte for byte identical** to the language resource inside the supplied `update.rok` (same size and checksum), so this unit carries the same text as that image.' if same else
            f'**not identical** to the language resource inside the supplied `update.rok` (unit: {unit[2]:,} bytes, {unit[3]}; image: {len(local):,} bytes, {hashlib.md5(local).hexdigest()[:8]}).') + '\n')


ADV_STEPS = 17                                                # the advanced tests below, one step each (keep in step with _advanced)


class _Sess:
    """One private RCP session for the advanced tests: ask, get the answer lines."""
    def __init__(self, ip):
        self.s = socket.create_connection((ip, 5555), timeout=4)
        self.s.settimeout(0.3)
        self._read()

    def _read(self):
        buf, start, last = b'', time.time(), time.time()
        while time.time() - start < 2.5:
            try:
                b = self.s.recv(65536)
                if not b:
                    break
                buf += b
                last = time.time()
            except socket.timeout:
                if buf and time.time() - last > 0.35:
                    break
        return [l.rstrip('\r') for l in buf.decode('utf-8', 'replace').split('\n') if l.strip()]

    def ask(self, cmd):
        self.s.sendall((cmd + '\r\n').encode())
        return self._read()

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


def _got(lines, name):
    """The value a Get/Set answer carries, or the error text."""
    for l in lines:
        if l.startswith(name + ':'):
            return l[len(name) + 1:].strip()
    return ''


def _advanced(ip):
    """The advanced checks: set a value to itself, change one and put it back, each verified by reading it again, plus the display
    picture of this app's own progress screen, the unit's address on this PC's network and three timed readings. Returns markdown.
    Whatever is changed is restored (also if something goes wrong)."""
    rows, notes = [], []
    se = None
    try:
        se = _Sess(ip)
    except OSError as e:
        for _ in range(9):
            _begin('Advanced test skipped (no RCP connection)')
            _end(False, str(e))
        se = None

    def setget(label, getc, setc, name, newval=None):
        """Set to the current value (no change); then, if newval is given, change, read back, restore, read back."""
        _begin(label)
        cur = _got(se.ask(getc), getc.split(' ')[0])
        if not cur:
            rows.append([label, 'could not read the current value', '', '', ''])
            _end(False, 'no current value')
            return
        same = se.ask(setc.format(cur))
        sa = ' / '.join(x.split(':', 1)[1].strip() for x in same if ':' in x) or '(no answer)'
        after = _got(se.ask(getc), getc.split(' ')[0])
        ch = rb = ''
        if newval is not None:
            try:
                se.ask(setc.format(newval))
                ch = _got(se.ask(getc), getc.split(' ')[0])
            finally:
                se.ask(setc.format(cur))
            rb = _got(se.ask(getc), getc.split(' ')[0])
        okay = after == cur and (newval is None or (ch == str(newval) and rb == cur))
        rows.append([label, cur, sa + (f'; value after: {after}' if after != cur else '; unchanged'),
                     f'{newval} → read back {ch or "nothing"}' if newval is not None else 'not tried', ('restored to ' + rb) if newval is not None else ''])
        _end(okay, f'{cur}: ' + ('as expected' if okay else 'not as expected'))

    try:
        if se:
            v0 = _got(se.ask('GetVolume'), 'GetVolume')
            nv = None
            if v0.isdigit():
                nv = int(v0) + 2 if int(v0) <= 98 else int(v0) - 2
            setget('Volume: set to its own value, then change by 2 and restore', 'GetVolume', 'SetVolume {}', 'volume', nv)
            vm = _got(se.ask('GetVisualizerMode'), 'GetVisualizerMode')
            other = {'partial': 'full', 'full': 'partial'}.get(vm)
            setget('View mode: set to its own value, then flip and restore', 'GetVisualizerMode', 'SetVisualizerMode {}', 'mode', other)
            setget('View: set to its own value', 'GetVisualizer', 'SetVisualizer {}', 'view')
            for opt, flip in (('scrollLongInfo', {'0': '1', '1': '0'}), ('skipUnchecked', {'0': '1', '1': '0'})):
                cur = _got(se.ask('GetOption ' + opt), 'GetOption')
                setget(f'Option {opt}: own value, then flip and restore', 'GetOption ' + opt, 'SetOption ' + opt + ' {}', opt, flip.get(cur))
            for opt in ('wmaThreshold', 'dataUpload', 'standbyMode', 'bootMode'):
                setget(f'Option {opt}: set to its own value', 'GetOption ' + opt, 'SetOption ' + opt + ' {}', opt)
    except OSError as e:
        notes.append(f'The RCP session dropped during the tests: {e}')
    finally:
        if se:
            se.close()
    _begin('Capturing this app\'s own progress screen on the unit')
    try:
        pic = _display_png(ip)
    except Exception:
        pic = ''
    _end(bool(pic), '' if pic else 'not available for this display')
    _begin('Looking up the unit on this PC\'s network (ARP)')
    arp = ''
    try:
        import subprocess
        out = subprocess.run(['arp', '-a', ip], capture_output=True, text=True, timeout=8).stdout
        m = re.search(re.escape(ip) + r'\s+([0-9a-fA-F:-]{17})', out)
        arp = m.group(1).replace('-', ':').upper() if m else ''
    except (OSError, subprocess.SubprocessError):
        pass
    _end(bool(arp), arp or 'no entry')
    samples = []
    for i in range(3):
        if i:
            time.sleep(8)
        try:
            r = _shell(ip, ['uptime', 'memstat'], 'Roku shell (sample): ')
            mu = re.search(r'Bytes Used\s*=\s*(\d+)', r.get('memstat', ''))
            up = re.search(r'(\d+)\s*(?:s|sec)', r.get('uptime', ''))
            samples.append([str(i + 1), r.get('uptime', '').strip().replace('\n', ' ')[:60], f'{int(mu.group(1)):,}' if mu else '?'])
        except OSError:
            samples.append([str(i + 1), 'no answer', ''])
    body = ('These checks **wrote** to the unit, but each setting was set to the value it already had, or changed briefly and put back; '
            'every change was checked by asking again.\n\n' + (_table(rows, ('Setting', 'Value before', 'Set to its own value: answer', 'Changed to', 'After')) if rows else '(nothing ran)'))
    body += '\n\n### The unit\'s address on this PC\'s network\n\nThe MAC address seen on the wire for ' + ip + ': **' + (arp or 'not found') + '**.'
    body += '\n\n### Three timed readings\n\n' + _table(samples, ('Reading', 'Uptime', 'Memory in use (bytes)'))
    if pic:
        body += '\n\n### The unit\'s screen while this app drew its progress display\n\n![The display during the advanced tests](' + pic + ')'
    return body, notes


def prs_n_via(pr_body, pr_code):
    """A note when some presets go through this PC's relay (empty when none do)."""
    if pr_code != 200:
        return ''
    prs = _parse_presets(pr_body)
    via = sum(1 for _, _n, _k, a in prs if _where(a)[0] == 'via this PC')
    return f'{via} of the {len(prs)} presets go through this PC\'s relay, so they only play while this app and PC are running.' if via else ''


def report(app_ver=None, hide=False, advanced=False, speak_note=''):
    """Build the report. Returns {'ok', 'file', 'path', 'markdown', 'error'}. hide=True masks addresses and leaves out names and presets."""
    ip = str(S.cfg.get('ip') or '')
    if S.shell is None or not ip:
        return {'ok': False, 'error': 'No Roku is connected, so there is nothing to read.'}
    started = time.time()
    notes = []                                             # anything that could not be read
    try:
        rc = _rcp(ip, [c for c, _ in RCP_CMDS], [c for c, _ in RCP_LISTS])
    except OSError as e:
        rc = {}
        notes.append(f'RCP (port 5555) could not be reached: {e}')
    try:
        sh = _shell(ip, SHELL_CMDS)
    except OSError as e:
        sh = {}
        notes.append(f'The shell (port 4444) could not be reached: {e}')
    try:
        helps = _shell(ip, ['help ' + c for c in HELP_CMDS], 'Roku help: ') if sh else {}
    except OSError as e:
        helps = {}
        notes.append(f'The shell help could not be read: {e}')

    _begin('Scanning for open network ports')
    openp = [(p_, KNOWN_PORTS.get(p_, 'not known')) for p_ in _scan(ip)]
    _end(True, ', '.join(str(p_) for p_, _ in openp))
    _begin('Reading the unit\'s web page: Status')
    st_code, st_srv, st_body = _http(ip, 80, '/SoundBridgeStatus.html')
    _end(st_code == 200, st_srv if st_code == 200 else st_body[:60])
    _begin('Reading the unit\'s web page: Configuration (nothing is submitted)')
    cf_code, _s2, cf_body = _http(ip, 80, '/SoundBridgeConfig.html')
    _end(cf_code == 200, '' if cf_code == 200 else cf_body[:60])
    _begin('Reading the unit\'s language resource file')
    ls_code, _s3, ls_body = _http(ip, 80, '/FS/archive/SoundBridgeStrings.txt')
    _end(ls_code == 200, f'{len(ls_body):,} characters' if ls_code == 200 else ls_body[:60])
    _begin('Reading the unit\'s web page: Presets')
    pr_code, _s4, pr_body = _http(ip, 80, '/SoundBridgePresets.html')
    _end(pr_code == 200, '')
    _begin('Reading the unit\'s web page: Now Playing')
    np_code, _s5, np_body = _http(ip, 80, '/SoundBridgeNP.html')
    _end(np_code == 200, '')
    _begin('Checking which model icons the unit serves')
    icons = [(m_,) + _http_len(ip, f'/{m_}icon.gif') for m_ in ICON_MODELS]
    _end(True, '')
    _begin('Measuring how quickly the unit answers')
    lat = _latency(ip)
    _end(True, '')
    shots = []
    for ttl, pth, hgt in SHOT_PAGES:
        _begin('Screenshot of the unit\'s web page: ' + ttl)
        if hide:
            _end(True, 'skipped in a shareable copy')
            continue
        uri = _shot(ip, pth, hgt)
        shots.append((ttl, uri))
        _end(bool(uri), '' if uri else 'no Edge or Chrome found, or it did not draw the page')
    alt = ''
    if any(p == 8080 for p, _ in openp):
        a_code, a_srv, a_body = _http(ip, 8080, '/', 4000)
        m = re.search(r'<title>(.*?)</title>', a_body, re.S | re.I)
        alt = f'HTTP {a_code}' + (f', server `{a_srv}`' if a_srv else '') + (f', page title "{_strip(m.group(1))}"' if m else '')
    _begin('Capturing what the display shows now')
    try:
        pic = _display_png(ip)
    except Exception:                                          # a picture is a bonus: never fail the report over it
        pic = ''
    _end(bool(pic), '' if pic else 'not available for this display')
    _begin('Reading the connection banners')
    bann = _banners(ip)
    _end(True, '')
    _begin('Reading the web server\'s headers')
    whd = _web_headers(ip)
    _end(True, '')
    _begin('Asking for every web file the firmware names')
    winv = _web_inventory(ip)
    _end(True, f'{sum(1 for w_ in winv if w_[1] == 200)} of {len(winv)} found')
    _begin('Pinging the unit from this PC')
    png = _ping(ip)
    _end(bool(png), (f'{png.get("avg", "?")} ms, TTL {png.get("ttl", "?")}' if png else 'ping did not run'))
    _begin('Asking for its Bonjour (mDNS) services')
    mdn = _mdns(ip)
    _end(True, 'it answered' if mdn else 'no answer')
    _begin('Timing the display\'s update counter')
    drate, did = _display_rate(ip)
    _end(did is not None, f'{drate:.0f} updates a second' if drate else ('counter did not move' if did is not None else 'not read'))
    _begin('Reading the flash (ROM) size')
    rom = display.romcheck() if sh else {'roms': [], 'limit': None, 'raw': '', 'error': 'shell unreachable'}
    _end(bool(rom['roms']), (f'update limit {rom["limit"]:,} bytes' if rom['limit'] else rom['error']))
    try:                                                         # a second reading, a minute later: the exact clock speed and the memory trend
        sh2 = _shell(ip, ['uptime', 'cycles', 'memstat'], 'Roku shell (second reading): ') if sh else {}
    except OSError:
        sh2 = {}

    adv_md = ''
    if advanced:
        try:
            adv_md, adv_notes = _advanced(ip)
            notes += adv_notes
        except Exception as e:
            adv_md = f'The advanced tests failed: {e}'
    v = lambda c: _val(rc.get(c), c)
    name, sw, mac = v('GetFriendlyName'), v('GetSoftwareVersion'), v('GetMACAddress') or v('GetUniqueId')
    dtype = _clean(sh.get('displaytype', ''), 'displaytype')
    dl = dtype.lower()
    model = ''
    for key, mdl in (('large', 'M2000'), ('small', 'M1000 or M1001'), ('lcd', 'M500'), ('text', 'M500'), ('char', 'M500')):
        if key in dl:
            model = mdl
            break
    when = time.strftime('%Y-%m-%d %H:%M:%S')
    vtxt = _clean(sh.get('version', ''), 'version')
    swv = sw or (vtxt.splitlines()[0] if vtxt else '')
    logtxt = _clean(sh.get('log', ''), 'log')
    cnt = _counters(logtxt)
    ps_low = sh.get('ps', '').lower()
    wifi_thread = bool(re.search(r'wifi|bgw|agere|atmel', ps_low))
    shell_list = _clean(sh.get('?', ''), '?')
    shell_names = re.findall(r'^\s*([a-z][\w]*)\s+-', shell_list, re.M)
    rcp_names = sorted({m.group(1) for l in rc.get('help', []) for m in [re.match(r'^\s*(?:help:\s*)?([A-Z][A-Za-z]+)', l)] if m})
    big = max((b for _, b, _ in rom['roms']), default=0)
    mb = lambda b: f'{b // 1048576} MB' if b >= 1048576 else f'{b // 1024} KB'
    roms = ', '.join(f'ROM {i}: {b:,} bytes ({mb(b)}, {s} sectors)' for i, b, s in rom['roms']) or rom['error'] or 'not read'

    # --- the firmware file in the app
    fwpath, fwsize, fwtxt = None, 0, ''
    _begin('Checking the firmware file in the app')
    try:
        import fwserver
        fwpath, fwsize = fwserver._file()
        if fwpath:
            fwtxt = f'The firmware file in this app\'s firmware folder is `{os.path.basename(fwpath)}`, {fwsize:,} bytes (MD5 {fwserver._md5(fwpath)}). '
            if rom['limit']:
                fwtxt += ('It is **too big** for this unit: the limit is %s bytes, so this unit would refuse it.' % f'{rom["limit"]:,}') if fwsize > rom['limit'] else 'It fits within this unit\'s limit.'
        else:
            fwtxt = 'There is no firmware file in the app\'s firmware folder.'
    except Exception as e:                                           # the report must never fail over this
        fwtxt = f'The firmware file could not be checked: {e}'
    _end(True, fwtxt[:80])

    # --- problems and notices
    probs = []
    if v('GetRequiredSetupSteps') and v('GetInitialSetupComplete').lower().startswith('complete'):
        probs.append(('Notice', f'The unit says first-time setup is complete, yet still lists these steps as outstanding: {v("GetRequiredSetupSteps")}.'))
    if v('GetWiFiNetworkSelection') and not wifi_thread and sh:
        probs.append(('Notice', 'A Wi-Fi network is selected' + ('' if hide else f' ("{v("GetWiFiNetworkSelection")}")') + ', but there is no working Wi-Fi interface (no Wi-Fi card is in use). It is on Ethernet.'))
    if v('GetLinkStatus') and 'link' not in v('GetLinkStatus').lower():
        probs.append(('Problem', f'The network link does not read "Link" (it reads "{v("GetLinkStatus")}").'))
    fr = re.search(r'Bytes Free\s*=\s*(\d+)', sh.get('memstat', ''))
    if fr and int(fr.group(1)) < 2000000:
        probs.append(('Problem', f'Free memory is low: {int(fr.group(1)):,} bytes.'))
    for k in ('InternetRadioRebuffers', 'InternetRadioRecvTimeout', 'UpnpRebuffers', 'UpnpRecvTimeout', 'DaapRebuffers', 'DaapRecvTimeout', 'Mp3Rebuffers'):
        if cnt.get(k):
            probs.append(('Notice', f'The usage log shows {k} = {cnt[k]} (stream drop-outs).'))
    if rom['limit'] and fwpath and fwsize > rom['limit']:
        probs.append(('Notice', f'The firmware file in the app ({fwsize:,} bytes) is bigger than this unit\'s update limit ({rom["limit"]:,} bytes), so it cannot be used to update this unit.'))
    if 'DNS 2: 0.0.0.0' in sh.get('ifconfig', ''):
        probs.append(('Info', 'There is no second DNS server set (DNS 2 is 0.0.0.0).'))
    for n_, st_, sz_, mx_ in _parse_ps(sh.get('ps', '')):
        if sz_ and mx_ / sz_ >= 0.8:
            probs.append(('Notice', f'Thread "{n_}" has used {100 * mx_ // sz_}% of its stack.'))
    if model.startswith('M1000'):
        probs.append(('Info', 'The M1000 and M1001 report the same display type, so this report cannot say which one this is. The flash size is the clue.'))
    if any(p == 8080 for p, _ in openp):
        probs.append(('Info', 'Port 8080 is open as well as port 80, and answers with the same web server and page (see "Network ports").'))
    if prs_n_via(pr_body, pr_code):
        probs.append(('Info', prs_n_via(pr_body, pr_code)))
    for st in JOB['steps']:
        if st['ok'] is False and 'Wi-Fi' not in st['label'] and 'WiFi' not in st['label'] and 'GetCurrentNowPlayingIndex' not in st['label']:     # that one errors whenever nothing is queued
            probs.append(('Notice', f'A read did not succeed: {st["label"]}' + (f' ({st["detail"]})' if st['detail'] else '') + '.'))
    for n in notes:
        probs.append(('Problem', n))

    md = [f'# SoundBridge diagnostics: {name or ip}', '',
          f'Generated {when} by the Roku SoundBridge Display app' + (f' (version {app_ver})' if app_ver else '') + f', in {time.time() - started:.0f} seconds.',
          '', 'Everything below was read from the unit. Only read-only questions were asked; nothing was changed, and the unit was not restarted.'
          + (' **Addresses, the network name, music servers and presets have been hidden in this copy, so it is safe to share.**' if hide else '')]

    md.append(_sec('Summary', _table([
        ['Name', name], ['Model (from its display type)', f'{model or "not worked out"}' + (f' ({dtype.splitlines()[0]})' if dtype else '')],
        ['Software version', swv], ['Boot mode', v('GetBootMode')], ['MAC address', mac], ['IP address', v('GetIPAddress') or ip],
        ['Network link', v('GetLinkStatus')], ['Flash chips', roms],
        ['Largest software update it will accept', f'{rom["limit"]:,} bytes' if rom['limit'] else 'not known'],
        ['Uptime', _clean(sh.get('uptime', ''), 'uptime')], ['Power state', v('GetPowerState')],
    ])))

    verdict = (f'This is a **{model or "SoundBridge (model not worked out)"}**' + (f' with a {mb(big)} flash chip' if big else '') + f', running software **{swv or "unknown"}**' +
               (f', connected by **{"Ethernet" if "ENET" in sh.get("ifconfig", "") else "Wi-Fi" if wifi_thread else "an unknown link"}**. ' if sh else '. ') +
               (f'Wi-Fi: {"a Wi-Fi thread is running" if wifi_thread else "no Wi-Fi is in use"}. ' if sh else '') +
               (f'Largest update it will accept: **{rom["limit"]:,} bytes**. ' if rom['limit'] else '') + fwtxt)
    md.append(_sec('Verdict', verdict))
    md.append(_sec('Problems and notices', ('\n'.join(f'- **{lv}:** {tx}' for lv, tx in probs)) if probs else 'Nothing unusual was found.'))

    # --- what changed since the last report (filled in once the rest is built)
    prev_tabs, prev_when = None, ''
    prevpath = os.path.join(OUT_DIR, (re.sub(r'[^0-9A-Fa-f]+', '-', mac or '').strip('-').upper() or '_') + '.md')
    try:
        if not hide and os.path.isfile(prevpath):
            with open(prevpath, encoding='utf-8') as f:
                prev_tabs = _tables(f.read())
            prev_when = time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(prevpath)))
    except OSError:
        prev_tabs = None
    changes_idx = len(md)
    md.append('')

    if pic:
        md.append(_sec('What the display showed', f'The screen at the moment of the report (512 x 32, doubled in size):\n\n![The display]({pic})'))

    p = display.PROFILES
    pm = 'M2000' if model == 'M2000' else ('M500' if model == 'M500' else ('M1000' if model.startswith('M1000') else ''))
    md.append(_sec('Display and model', _table([
        ['Display type reported by the unit', dtype or '(no reply)'],
        ['Display size the app uses', f'{p[pm]["w"]} x {p[pm]["h"]} pixels' + (' (text only)' if p[pm].get('text') else '') if pm else 'unknown'],
        ['App model setting', str((S.cfg or {}).get('model', 'auto'))],
        ['App detection result', display.DET['model'] or '(none)'],
    ])))

    md.append(_sec('Network', _table([
        ['MAC address', v('GetMACAddress')], ['Unique id', v('GetUniqueId')], ['IP address', v('GetIPAddress')], ['Link', v('GetLinkStatus')],
        ['Wi-Fi network chosen', '(hidden)' if hide else v('GetWiFiNetworkSelection')], ['Wi-Fi network joined', '(hidden)' if hide else v('GetConnectedWiFiNetwork')], ['Wi-Fi signal', v('GetWiFiSignalQuality')],
    ])) + '\nThe unit\'s own interface report (`ifconfig`):\n\n' + _code(_clean(sh.get('ifconfig', ''), 'ifconfig')) + '\n\nAnd RCP `GetIfConfig`:\n\n' + _code('\n'.join(rc.get('GetIfConfig', []))))

    md.append(_sec('Firmware', _table([['Software version (RCP)', sw], ['Boot mode', v('GetBootMode')]]) + '\n\nThe shell\'s `version`:\n\n' + _code(vtxt)))
    md.append(_sec('ROM and flash', 'The unit\'s own `romcheck` output:\n\n' + _code(_clean(sh.get('romcheck', ''), 'romcheck')) +
                   '\n\nThe update limit is the biggest chip\'s capacity minus three 64 KB sectors. ' + fwtxt))

    web = ''
    if st_code == 200:
        web += '### Status page (`/SoundBridgeStatus.html`)\n\n' + _table(_web_status(st_body)) + '\n\n'
    if cf_code == 200:
        cfg_rows = _web_config(cf_body)
        if hide:
            cfg_rows = [[a, ('(hidden)' if a == 'NewFriendlyName' else b)] for a, b in cfg_rows]
        web += '### Configuration page (`/SoundBridgeConfig.html`): what is currently chosen\n\nRead only: the page was fetched and nothing was submitted.\n\n' + _table(cfg_rows, ('Setting', 'Current value')) + '\n\n'
    if ls_code == 200:
        nl = len([l for l in ls_body.split('\n') if l.strip()])
        langs, nstr = _parse_strings(ls_body)
        menu_now = [l.split(':', 1)[1].strip() for l in rc.get('ListLanguages', []) if l.startswith('ListLanguages:') and not re.search(r'ListResult', l)]
        lrows = [[c, LANG_NAMES.get(c, c), a, b, 'yes' if MENU_NAME.get(c) in menu_now else 'no'] for c, (a, b) in sorted(langs.items(), key=lambda kv: -kv[1][0])]
        web += (f'### Language resource file (`/FS/archive/SoundBridgeStrings.txt`)\n\n{len(ls_body):,} characters, {nstr:,} menu texts. This is the text for the unit\'s menus; the unit\'s web page lets you replace it with your own. '
                'Per language: how many texts it has, and how many of those differ from the English text (the rest are the English wording left in place).\n\n' + _table(lrows, ('Code', 'Language', 'Texts', 'Different from English', 'In the unit\'s menu')) + '\n' + _fw_language_note(winv))
    md.append(_sec('The unit\'s own web pages', web or 'The unit\'s web server did not answer.'))
    md.append(_sec('Network ports', f'A plain connection was tried on ports 1 to 1100 and {len(EXTRA_PORTS)} well-known higher ones (the connection is closed at once and nothing is sent). Every port not listed did not answer.\n\n' +
                   _table([[str(pt), wh] for pt, wh in openp], ('Open port', 'Use')) + ('\n\nPort 8080: ' + alt if alt else '')))
    bt = [[f'{pt} ({KNOWN_PORTS.get(pt, "")})', (bann.get(pt) or '(nothing said)').replace('\n', ' / ')] for pt in (4444, 5555)]
    md.append(_sec('Network checks',
                   '### What the unit says when connected to\n\n' + _table(bt, ('Port', 'First thing it says')) +
                   '\n\n### Ping from this PC (5 tries)\n\n' + (_table([['Lost', png.get('loss', '-')], ['Fastest / average / slowest', f'{png.get("min", "-")} / {png.get("avg", "-")} / {png.get("max", "-")} ms'], ['TTL (a clue to the network stack: 255 is typical of an embedded stack)', png.get('ttl', '-')]]) if png else 'The ping did not run.') +
                   '\n\n### Web server headers\n\n' + _table(whd, ('Request', 'Status', 'Headers it sent back')) +
                   '\n\n### Bonjour (mDNS)\n\n' + ('The unit answered a service question with: ' + ', '.join('`' + x_ + '`' for x_ in mdn[:20]) if mdn else 'A direct and a multicast Bonjour question for the list of services got no answer from the unit, so what it advertises could not be read this way.')))
    inv = [[p_, 'found' if st_ == 200 else f'not found ({st_})', f'{n_:,}' if st_ == 200 else '', h_ if st_ == 200 else ''] for p_, st_, n_, h_ in winv]
    md.append(_sec('Web files the unit serves', 'Each file the firmware names for its web server, asked for in turn (GET only). The fingerprint is the first 8 characters of the file\'s MD5.\n\n' + _table(inv, ('File', 'Result', 'Bytes', 'Fingerprint'))))
    keys = re.findall(r'^(CK_\w+)\s*$', _clean(sh.get('irman list', ''), 'irman list'), re.M)
    if keys:
        try:
            import rcp as _rcp_mod
            mine = set(_rcp_mod.REMOTE_KEYS)
        except Exception:
            mine = set()
        extra = [k_ for k_ in keys if k_ not in mine]
        md.append(_sec('Remote keys the unit accepts', f'`irman list` gives the {len(keys)} remote-control key names the unit understands:\n\n' + ', '.join('`' + k_ + '`' for k_ in keys) +
                       (f'\n\nThis app\'s remote offers {len(mine & set(keys))} of them. Keys on the unit that the app does not use: ' + ', '.join('`' + k_ + '`' for k_ in extra) + '.' if mine else '') +
                       '\n\nSeveral belong to other models in the shared firmware (AM and FM radio, alarm, snooze, rotary dial), so the list is what the software understands, not what this unit\'s remote has.'))

    md.append(_sec('Memory', _code(_clean(sh.get('memstat', ''), 'memstat'))))

    # --- speed, clock, threads, response times
    mu = re.search(r'([\d.]+)\s*seconds', sh.get('uptime', ''))
    mc = re.search(r'(\d{6,})', sh.get('cycles', ''))
    up_s = float(mu.group(1)) if mu else 0.0
    cyc = int(mc.group(1)) if mc else 0
    mhz = cyc / up_s / 1e6 if up_s > 1 and cyc else 0.0
    mhz_exact, dt_exact = 0.0, 0.0
    try:
        c2 = int(re.search(r'(\d{6,})', sh2.get('cycles', '')).group(1))
        dt_exact = float(sh2['cycles@']) - float(sh['cycles@'])
        mhz_exact = (c2 - cyc) / dt_exact / 1e6 if dt_exact > 5 else 0.0
    except (AttributeError, KeyError, ValueError, TypeError):
        mhz_exact = 0.0
    used2 = re.search(r'Bytes Used\s*=\s*(\d+)', sh2.get('memstat', ''))
    drift_s = None
    try:
        import datetime
        stamp = float((rc.get('GetTime@') or ['0'])[0])
        unit_dt = datetime.datetime.strptime(v('GetDate') + ' ' + v('GetTime'), '%m-%d-%Y %H:%M:%S')
        drift_s = (unit_dt - datetime.datetime.fromtimestamp(stamp)).total_seconds()
    except (ValueError, TypeError):
        drift_s = None
    d_, r_ = divmod(int(up_s), 86400)
    h_, r_ = divmod(r_, 3600)
    updur = f'{d_} d {h_} h {r_ // 60} min' if up_s else ''
    mm = {k: int(x) for k, x in re.findall(r'(Total Bytes|Bytes Used|Bytes Free|High Watermark|Largest Free Block)\s*=\s*(\d+)', sh.get('memstat', ''))}
    pc = lambda a, b: f'{100 * a / b:.0f}%' if b else ''
    md.append(_sec('Processor, clock and memory', _table([
        ['Processor speed', (f'{mhz_exact:.1f} MHz (cycle counter over {dt_exact:.0f} seconds); ' if mhz_exact else '') + (f'about {mhz:.0f} MHz (cycle count divided by uptime)' if mhz else 'not worked out')],
        ['Uptime', updur], ['Last started', time.strftime('%Y-%m-%d %H:%M', time.localtime(time.time() - up_s)) if up_s else ''],
        ['Unit clock compared with this PC', (f'{drift_s:+.0f} seconds' + (' (a whole number of hours: a time-zone difference, not drift)' if abs(drift_s) >= 1800 and min(abs(drift_s) % 3600, 3600 - abs(drift_s) % 3600) < 120 else '')) if drift_s is not None else 'not worked out'],
        ['Memory in total', f'{mm.get("Total Bytes", 0):,} bytes'], ['Memory in use', f'{mm.get("Bytes Used", 0):,} bytes ({pc(mm.get("Bytes Used", 0), mm.get("Total Bytes", 0))})'],
        ['Highest memory use so far', f'{mm.get("High Watermark", 0):,} bytes ({pc(mm.get("High Watermark", 0), mm.get("Total Bytes", 0))})'],
        ['Largest free block', f'{mm.get("Largest Free Block", 0):,} bytes'],
        ['Memory in use, a minute later', f'{int(used2.group(1)):,} bytes ({int(used2.group(1)) - mm.get("Bytes Used", 0):+,})' if used2 else 'not read'],
        ['Display update counter', (f'about {drate:.0f} a second' if drate else f'at {did:,}, and it did not move over 2 seconds (it counts changes of the picture)') if did is not None else 'not read'],
    ])))
    ps_rows = sorted(_parse_ps(sh.get('ps', '')), key=lambda r: -(r[3] / r[2] if r[2] else 0))
    md.append(_sec('Thread stack use', 'How much of its stack each thread has used at most (`ps`). A thread close to 100% is at risk of running out.\n\n' +
                   _table([[n, st, f'{sz:,}', f'{mx:,}', pc(mx, sz)] for n, st, sz, mx in ps_rows], ('Thread', 'State', 'Stack bytes', 'Most used', 'Of stack')) if ps_rows else 'The thread list could not be read.'))
    md.append(_sec('Response times', 'Milliseconds, measured from this PC over your network. Best and average of several tries.\n\n' +
                   _table([[k, (f'{r[0]:.1f}', f'{r[1]:.1f}', r[2]) if r else ('-', '-', 0)] if False else [k, f'{r[0]:.1f}' if r else '-', f'{r[1]:.1f}' if r else '-', r[2] if r else 0] for k, r in lat.items()], ('Test', 'Best', 'Average', 'Tries'))))

    # --- presets as the unit holds them
    prs = _parse_presets(pr_body) if pr_code == 200 else []
    if prs:
        wh = [_where(a) for _, _n, _k, a in prs]
        via = sum(1 for w in wh if w[0] == 'via this PC')
        if hide:
            ptxt = f'{len(prs)} presets are stored; {via} of them go through this PC\'s relay and {len(prs) - via} go direct. (Names and addresses hidden.)'
        else:
            ptxt = (f'{len(prs)} presets are stored in the unit. {via} go through this PC\'s relay (they stop working when this app or PC is off) and {len(prs) - via} go direct. Stream addresses are shown as the host only.\n\n' +
                    _table([[("ABC"[(sl - 1) // 6] + str((sl - 1) % 6 + 1)) if 1 <= sl <= 18 else sl, nm, kd, f'{w[0]}: {w[1]}'] for (sl, nm, kd, _a), w in zip(prs, wh)], ('Slot', 'Name', 'Type', 'Goes to')))
        md.append(_sec('Presets as the unit holds them', ptxt))
    nps = _strip(np_body) if np_code == 200 else ''
    if nps:
        vm = re.search(r'NAME="gPageVolume"[^>]*VALUE="(\d+)"', np_body, re.I)
        md.append(_sec('The unit\'s Now Playing page', _table([['What it says', re.sub(r'^SoundBridge - Now Playing Status & Control\s*', '', nps).split(' Volume')[0] or nps],
                                                                ['Volume shown', vm.group(1) if vm else ''], ['Repeat', 'off' if 'rpt-off' in np_body else 'on'], ['Shuffle', 'off' if 'shuf-off' in np_body else 'on'],
                                                                ['Page refreshes itself every', '10 seconds' if 'Refresh" content="10"' in np_body else 'not set']])))
    same = {}
    for m_, st_, n_, h_ in icons:
        same.setdefault((n_, h_), []).append(m_)
    md.append(_sec('Model icons the unit serves', 'The firmware names a web-page icon for each model. Which ones are served, and whether any two are the very same picture:\n\n' +
                   _table([[m_, 'served' if st_ == 200 else f'not found ({st_})', f'{n_:,} bytes' if st_ == 200 else '', h_ if st_ == 200 else ''] for m_, st_, n_, h_ in icons], ('Icon', 'Result', 'Size', 'Fingerprint')) +
                   '\n\nIdentical fingerprints (' + '; '.join(' = '.join(v_) for v_ in same.values() if len(v_) > 1 and v_) + ') mean those icons are one picture, so the unit serves them whatever its own model is and they do not identify it.'))
    if not hide:
        sh_md = ''.join(f'### {t_}\n\n![{t_}]({u_})\n\n' for t_, u_ in shots if u_)
        md.append(_sec('Screenshots of the unit\'s web interface', ('The unit\'s own pages, drawn by this PC\'s browser (headless Edge or Chrome) straight from the unit. These show addresses, names and stream addresses, so a shareable copy leaves them out.\n\n' + sh_md) if sh_md else 'No screenshots could be taken (no Edge or Chrome was found, or it did not draw the pages).'))
    md.append(_sec('Running threads', 'What the unit is running (`ps`). The names show which features are active: for example a Wi-Fi thread only appears when a Wi-Fi card is working.\n\n' + _code(_clean(sh.get('ps', ''), 'ps'))))

    nz = [[k, f'{c:,}'] for k, c in cnt.items() if c]
    summ = []
    if cnt.get('InternetRadioPlayTime'):
        summ.append(f'{cnt["InternetRadioPlayTime"] // 60} min {cnt["InternetRadioPlayTime"] % 60} s of internet radio')
    summ.append('some stream drop-outs' if any(c for k, c in cnt.items() if k.endswith(('Rebuffers', 'RecvTimeout'))) else 'no re-buffering or time-outs')
    md.append(_sec('Usage log', 'The unit\'s persistent log (`log`): a boot record followed by usage counters, probably zeroed when the unit restarts. In short: ' + '; '.join(summ) + '.\n\n' +
                   (_table(nz, ('Counter', 'Value')) if nz else '(every counter is 0)') + f'\n\n{len(cnt) - len(nz)} other counters are 0.\n\nThe raw output:\n\n' + _code(logtxt)))

    md.append(_sec('Clock and settings', _table([
        ['Unit time', v('GetTime')], ['Unit date', v('GetDate')], ['Time zone', v('GetTimeZone')], ['Menu language', v('GetLanguage')],
        ['Standby mode', v('GetOption standbyMode')], ['Start-up behaviour', v('GetOption bootMode')],
        ['First-time setup complete', v('GetInitialSetupComplete')], ['Setup steps still to do', v('GetRequiredSetupSteps')],
        ['Scroll long info (option)', v('GetOption scrollLongInfo')], ['Skip unchecked items (option)', v('GetOption skipUnchecked')],
        ['WMA Lossless threshold, kbps (option)', v('GetOption wmaThreshold')], ['Data upload (option)', v('GetOption dataUpload')],
        ['Shell `time`', _clean(sh.get('time', ''), 'time')], ['Processor cycles', _clean(sh.get('cycles', ''), 'cycles')],
    ])))
    md.append(_sec('Playback and sources', _table([
        ['Playback state', v('GetTransportState')], ['Volume', v('GetVolume')], ['Current view', v('GetVisualizer')], ['View mode', v('GetVisualizerMode')],
        ['Connected music server', '(hidden)' if hide else v('GetConnectedServer')], ['Server in use', '(hidden)' if hide else v('GetActiveServerInfo')],
        ['Server capabilities', v('ServerGetCapabilities')], ['Current song', v('GetCurrentSongInfo')], ['Elapsed time', v('GetElapsedTime')], ['Total time', v('GetTotalTime')],
        ['Queue position', v('GetCurrentNowPlayingIndex')], ['Browse position', v('GetCurrentContainerPath')], ['Terms of service address', v('GetTermsOfServiceUrl')],
        ['Progress messages', v('GetProgressMode')], ['List result type', v('GetListResultType')], ['Data result type', v('GetDataResultType')],
    ])))
    for c, label in (('ListServers', 'Music servers seen'), ('ListPresets', 'Radio presets'), ('ListLanguages', 'Menu languages offered')):
        ls = [l for l in rc.get(c, []) if l.startswith(c + ':') and not re.search(r'ListResult(Size|End)', l)]
        if hide and c != 'ListLanguages':
            md.append(_sec(label, f'(hidden: {len(ls)} listed)'))
        else:
            md.append(_sec(label, ('\n'.join('- ' + l[len(c) + 1:].strip() for l in ls)) if ls else '(nothing listed)'))

    fmts = [f for f in ('Wma', 'AacPlus', 'Aac', 'Mp3', 'Wav', 'Aiff', 'Alac') if f + 'PlayTime' in cnt]
    srcs = [s_ for s_ in ('InternetRadio', 'Daap', 'Upnp', 'Rsp', 'Radio', 'Flash') if s_ + 'Connect' in cnt]
    vizs = [l.split(':', 1)[1].strip() for l in rc.get('ListVisualizers', []) if l.startswith('ListVisualizers:') and not re.search(r'ListResult', l)]
    feat = [['Wi-Fi', 'a Wi-Fi thread is running' if wifi_thread else 'no Wi-Fi thread is running (no card in use, or not supported)'],
            ['CompactFlash monitor', 'present (`cf_mon`)' if 'cf_mon' in ps_low else 'not seen'],
            ['Music server (UPnP / Slim) threads', 'present' if ('upnp' in ps_low or 'slim' in ps_low) else 'not seen'],
            ['Internet radio', 'present (`RokuRadioThread`)' if 'rokuradio' in ps_low else 'not seen'],
            ['Audio formats the unit keeps counters for', ', '.join(f.upper().replace('PLUS', '+') for f in fmts) or 'not read'],
            ['Source types the unit keeps counters for', ', '.join(srcs) or 'not read'],
            ['Views (visualizers)', ', '.join(vizs) or 'not read'],
            ['Graphical display (screens drawn by this app)', 'no, text only' if model == 'M500' else ('yes' if model else 'unknown')],
            ['Remote (RCP) commands', f'{len(rcp_names)} listed' if rcp_names else 'not read'],
            ['Shell commands', f'{len(shell_names)} listed' if shell_names else 'not read']]
    md.append(_sec('Supported features', _table(feat, ('Feature', 'Evidence')) + '\n\n### Shell commands the unit lists\n\n' + _code(shell_list) +
                   '\n\n### RCP commands the unit lists\n\n' + (', '.join('`' + n + '`' for n in rcp_names) if rcp_names else '(not read)') +
                   '\n\nThe firmware image contains more shell commands than a unit shows, so this is what is exposed, not everything it can do.'))
    md.append(_sec('Fonts', _fonts_section()))
    htx = {c: _clean(helps.get('help ' + c, ''), 'help ' + c) for c in HELP_CMDS}
    hl = [f'### `{c}`\n\n' + _code(t) for c, t in htx.items() if t and not t.startswith('help: No help for')]
    nohelp = [c for c, t in htx.items() if not t or t.startswith('help: No help for')]
    md.append(_sec('What each shell command does (its own help text)', 'From `help <command>`. Left out on purpose, so that nothing is near them: ' + ', '.join('`' + c + '`' for c in sorted(HELP_SKIP - {'help', '?'})) + '.\n\nNo help text is available for: ' + (', '.join('`' + c + '`' for c in nohelp) or 'none') + '.\n\n' + '\n\n'.join(hl)))

    md.append(_sec('How the app sees it', _table([
        ['Roku address in the app', ip], ['Model setting', str((S.cfg or {}).get('model', 'auto'))],
        ['Display the app draws for', f'{display.profile()["w"]} x {display.profile()["h"]}' + (' (text only)' if display.profile()['text'] else '')],
        ['Last error', S.last_error or '(none)'],
    ])))
    if speak_note:
        notes.append(speak_note)
    if _SPK['on']:
        notes.append('Spoken progress was on: the unit was playing the app\'s own speech clips during this run, so the playback rows may show that.')
    if notes:
        md.append(_sec('Things that could not be read', '\n'.join('- ' + n for n in notes)))
    if adv_md:
        md.append(_sec('Advanced tests (these changed settings and put them back)', adv_md))
    md.append(_sec('What was and was not asked', 'Read-only RCP queries: ' + ', '.join('`' + c + '`' for c, _ in RCP_CMDS) + ', ' + ', '.join('`' + c + '`' for c, _ in RCP_LISTS) +
                   '.\n\nRead-only shell commands: ' + ', '.join('`' + c + '`' for c in SHELL_CMDS) + ', and `help` for ' + str(len(HELP_CMDS)) + ' commands.\n\nWeb pages fetched (GET only, nothing posted): Status, Configuration, Presets, Now Playing, the language resource file and the model icons, and the pages are drawn in a headless browser for the screenshots' +
                   (', and the front page on port 8080' if alt else '') + '. Ports 1 to 1100 and a list of higher ones were tried with a plain connection, the unit was pinged, its web server\'s headers and files were fetched (GET, HEAD and OPTIONS only), a Bonjour question was sent, and the display\'s update counter was read three times. The shell `irman list` command only lists key names. The display picture comes from RCP `GetDisplayData`.\n\n' + ('Advanced tests were switched on: see that section. Still not used: restart, update, flash, manufacturing or network-setting commands.' if advanced else 'Not used: any setting, restart, update, flash or manufacturing command.')))

    _begin('Comparing with the last report')
    if prev_tabs is not None:
        cur = _tables('\n'.join(md))
        diffs = [f'- **{k[1]}** ({k[0]}): {prev_tabs[k]} → {cur[k]}' for k in cur if k in prev_tabs and k[1] not in VOLATILE and cur[k] != prev_tabs[k]]
        md[changes_idx] = _sec('Changes since the last report', f'Compared with the report saved {prev_when}: ' + ('\n\n' + '\n'.join(diffs) if diffs else 'nothing has changed (ignoring the clock, uptime and playback).'))
    else:
        md[changes_idx] = _sec('Changes since the last report', 'No earlier report was found for this unit, so there is nothing to compare with.' if not hide else 'Not compared: this is a shareable copy.')
    _end(True)

    _begin('Writing the report')
    text = '\n'.join(md).replace('\n\n\n', '\n\n') + '\n'
    if hide:
        text = _mask(text)
        sec = [name, v('GetWiFiNetworkSelection'), v('GetConnectedWiFiNetwork'), v('GetConnectedServer'), v('GetActiveServerInfo')]
        for c_ in ('ListServers', 'ListPresets'):
            for l_ in rc.get(c_, []):
                if l_.startswith(c_ + ':'):
                    sec.append(re.sub(r'\s*\b\d{1,3}(\.\d{1,3}){3}\b.*', '', l_[len(c_) + 1:]).strip())
        sec += [p_[1] for p_ in prs if len(p_) > 1]
        text = _scrub(text, sec)
    macs = re.sub(r'[^0-9A-Fa-f]+', '-', mac or '').strip('-').upper()               # the file is named after the MAC address (colons are not allowed in Windows file names)
    safe = 'roku' if hide else (re.sub(r'[^A-Za-z0-9._-]+', '-', (name or 'roku')).strip('-') or 'roku')
    fname = (f'shareable-{safe}-{time.strftime("%Y%m%d-%H%M%S")}' if hide else (macs or f'{safe}-{time.strftime("%Y%m%d-%H%M%S")}')) + '.md'
    try:
        os.makedirs(OUT_DIR, exist_ok=True)
        path = os.path.join(OUT_DIR, fname)
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
    except OSError as e:
        _end(False, f'could not save: {e}')
        return {'ok': True, 'file': fname, 'path': '', 'markdown': text, 'error': f'Could not save the file ({e}); it is shown here instead.'}
    _end(True, fname)
    return {'ok': True, 'file': fname, 'path': path, 'markdown': text, 'error': ''}


def start(app_ver=None, wake=None, hide=False, advanced=False, speak_port=0):
    """Begin a diagnostics run in the background. Returns {'ok', 'error'}. Only one runs at a time."""
    if S.shell is None or not S.cfg.get('ip'):
        return {'ok': False, 'error': 'No Roku is connected, so there is nothing to read.'}
    with _lock:
        if JOB['running']:
            return {'ok': True, 'error': ''}
        JOB.update(running=True, total=len(RCP_CMDS) + len(RCP_LISTS) + len(SHELL_CMDS) + len(HELP_CMDS) + EXTRA_STEPS + 1 + (ADV_STEPS if advanced else 0), n=0, steps=[], result=None, at=time.time())
    _wake[0] = wake
    spk_note = _spk_begin(str(S.cfg.get('ip') or ''), speak_port) if speak_port else ''

    def run():
        res = {'ok': False, 'error': 'The report could not be made.'}
        try:
            res = report(app_ver, hide, advanced, spk_note)
        except Exception as e:                                       # never leave the page waiting
            res = {'ok': False, 'error': f'The report failed: {e}'}
        finally:
            _spk_finish(bool(res.get('ok')))
            with _lock:
                JOB['result'] = res
                JOB['running'] = False
            with _lock:
                n_, t_ = JOB['n'], JOB['total']
            _roku_says(n_, t_, 'Report saved' if res.get('ok') else 'Diagnostics failed', done=True, secs=4)
    threading.Thread(target=run, daemon=True).start()
    return {'ok': True, 'error': ''}


def status(since=0):
    """What the page polls: progress, the steps so far, and the finished report once there is one."""
    with _lock:
        return {'running': JOB['running'], 'n': JOB['n'], 'total': JOB['total'], 'steps': [dict(x) for x in JOB['steps']], 'result': JOB['result']}


def last_saved():
    """The newest saved report in the diagnostics folder: {'ok', 'file', 'path', 'when', 'markdown'}; ok False when there is none."""
    try:
        fs = [os.path.join(OUT_DIR, f) for f in os.listdir(OUT_DIR) if f.lower().endswith('.md')]
        if not fs:
            return {'ok': False, 'error': 'No report has been saved yet. Run the diagnostics first.'}
        f = max(fs, key=os.path.getmtime)
        with open(f, encoding='utf-8') as fh:
            return {'ok': True, 'file': os.path.basename(f), 'path': f, 'when': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(os.path.getmtime(f))), 'markdown': fh.read()}
    except OSError:
        return {'ok': False, 'error': 'No report has been saved yet. Run the diagnostics first.'}
