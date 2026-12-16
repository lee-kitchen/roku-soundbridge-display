"""Remote control of the SoundBridge over RCP (port 5555): transport, volume, presets, library browsing.
Runs on background worker threads (one for browsing, one for status) so a slow library list never freezes the display loop."""
import codecs
import itertools
import queue
import re
import socket
import threading
import time

from util import S


class RcpJob:
    def __init__(self, jid, cmds):
        self.id = jid
        self.cmds = cmds
        self.done = False
        self.error = ''
        self.results = []                      # list of list[str] (lines per command)


class RcpChannel:
    def __init__(self):
        self.ip = ''
        self.sock = None
        self.dec = None
        self.q = queue.Queue()
        self.jobs = {}
        self.ids = itertools.count(1)
        self.thread = None
        self.lock = threading.Lock()

    def set_ip(self, ip):
        if ip != self.ip:
            self.ip = ip
            self._close()
        if self.thread is None:
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()

    def enqueue(self, cmds):
        jid = next(self.ids)
        j = RcpJob(jid, list(cmds))
        with self.lock:
            self.jobs[jid] = j
            self.jobs.pop(jid - 60, None)
        self.q.put(j)
        return jid

    def get(self, jid):
        return self.jobs.get(jid)

    def _close(self):
        try:
            if self.sock:
                self.sock.close()
        except OSError:
            pass
        self.sock = None

    def _ensure(self):
        if self.sock is not None:
            return
        self._close()
        s = socket.create_connection((self.ip, 5555), timeout=3)
        s.setblocking(False)
        self.sock = s
        self.dec = codecs.getincrementaldecoder('utf-8')('replace')
        self._read_until(None, 0.8, 0.3)                              # discard the banner

    def _read_until(self, end_test, timeout, idle):
        """Read until end_test(text) passes (or timeout). end_test None = just drain until the line has been idle."""
        buf = ''
        start = last = time.time()
        while time.time() - start < timeout:
            got = False
            try:
                while True:
                    b = self.sock.recv(65536)
                    if not b:
                        raise RuntimeError('connection closed by the Roku')
                    buf += self.dec.decode(b)
                    got = True
            except (BlockingIOError, InterruptedError):
                pass
            if got:
                last = time.time()
                if end_test is not None and end_test(buf):
                    time.sleep(0.06)
                    try:
                        while True:
                            b = self.sock.recv(65536)
                            if not b:
                                break
                            buf += self.dec.decode(b)
                    except (BlockingIOError, InterruptedError):
                        pass
                    break
            else:
                if end_test is None and time.time() - last > idle:
                    break
                time.sleep(0.008)
        return buf

    def _run_one(self, cmd):
        if cmd == 'Hangup':
            self._close()
            return ['Hangup: OK']
        if cmd == 'Reconnect':
            self._close()
            self._ensure()                                            # fresh TCP session (the device keeps server state per session)
            return ['Reconnect: OK']
        self.sock.sendall((cmd + '\r\n').encode('utf-8'))
        name = cmd.split(' ')[0]
        is_list = name.startswith('List') or name.startswith('Search')
        if is_list:
            def end(s):
                tail = s[-160:]
                if 'TransactionComplete' in tail or 'Error' in tail:
                    return True
                return 'ListResultEnd' in tail and 'TransactionInitiated' not in s
        else:
            def end(s):
                if (name + ': ') not in s or not s.endswith('\n'):
                    return False
                return 'TransactionInitiated' not in s or 'TransactionComplete' in s
        text = self._read_until(end, 120 if is_list else 20, 0.3)
        return [ln.rstrip('\r') for ln in text.split('\n') if ln.rstrip('\r')]

    def _run(self):
        while True:
            job = self.q.get()
            try:
                if not (len(job.cmds) == 1 and job.cmds[0] == 'Hangup'):
                    self._ensure()
                for cmd in job.cmds:
                    job.results.append(self._run_one(cmd))
            except Exception as e:
                job.error = str(e)
                self._close()
            job.done = True


RC_B = RcpChannel()      # browsing (stateful: remembers the current container), one long-lived connection
RC_S = RcpChannel()      # status polling and quick controls
RC_N = RcpChannel()      # the Now playing screen's own channel

REMOTE_KEYS = ('CK_POWER', 'CK_BRIGHTNESS', 'CK_MENU', 'CK_SEARCH', 'CK_EXIT', 'CK_NORTH', 'CK_SOUTH', 'CK_WEST', 'CK_EAST', 'CK_SELECT', 'CK_PREVIOUS', 'CK_PLAY', 'CK_STOP',
               'CK_NEXT', 'CK_PAUSE', 'CK_SHUFFLE', 'CK_REPEAT', 'CK_ADD', 'CK_VOLUME_UP', 'CK_VOLUME_DOWN',
               'CK_SOURCE', 'CK_INTERNET_RADIO', 'CK_LAST_MUSIC_SERVER', 'CK_PLAYLISTS')
RC_ALLOWED = {'Play', 'Pause', 'PlayPause', 'Stop', 'Next', 'Previous', 'Shuffle', 'Repeat', 'SetVolume', 'GetVolume', 'GetTransportState', 'GetPowerState',
              'Reconnect', 'Hangup', 'ListServers', 'ServerConnect', 'ServerDisconnect', 'GetConnectedServer', 'GetActiveServerInfo', 'ListContainerContents',
              'ContainerEnter', 'ContainerExit', 'GetCurrentContainerPath', 'ListPresets', 'PlayPreset', 'QueueAndPlay', 'QueueAndPlayOne', 'PlayIndex',
              'ListNowPlayingQueue', 'NowPlayingClear', 'GetCurrentNowPlayingIndex', 'GetCurrentSongInfo', 'GetElapsedTime', 'GetTotalTime', 'GetPresetInfo',
              'ClearWorkingSong', 'SetWorkingSongInfo', 'SetPreset', 'PlayStation', 'IrDispatchCommand', 'SetVisualizer', 'GetVisualizer', 'SetVisualizerMode', 'GetVisualizerMode',
              'GetFriendlyName', 'SetFriendlyName', 'GetLanguage', 'GetTimeZone', 'ListTimeZones', 'SetTimeZone', 'GetTime', 'GetDate', 'SetTime', 'SetDate', 'GetSoftwareVersion', 'GetBootMode',
              'GetIPAddress', 'GetMACAddress', 'GetLinkStatus', 'ListLanguages', 'SetLanguage', 'GetOption', 'SetOption', 'NowPlayingRemoveAt', 'GetIfConfig', 'Reboot',
              'ListWiFiNetworks', 'GetWiFiNetworkSelection', 'SetWiFiNetworkSelection', 'SetWiFiPassword', 'GetConnectedWiFiNetwork', 'GetWiFiSignalQuality'}


def request(body):
    """body: { ch: 'b'|'s', cmds: [...] } -> job id. Only whitelisted commands are accepted (no Reboot, factory reset, upgrade, sockets...)."""
    cmds = [str(c).strip() for c in list(body.get('cmds') or [])[:24]]
    if not cmds:
        raise ValueError('no commands')
    for c in cmds:
        m = re.match(r'^([A-Za-z]+)( [^\r\n]{1,200})?$', c)
        if not m or m.group(1) not in RC_ALLOWED:
            raise ValueError(f'command not allowed: {c}')
        if m.group(1) == 'SetVolume' and not re.match(r'^SetVolume (\d{1,3})$', c):
            raise ValueError('bad volume')
        if m.group(1) == 'SetWorkingSongInfo' and not re.match(r'^SetWorkingSongInfo (url|title|artist|playlistURL|remoteStream|format) \S.{0,190}$', c):
            raise ValueError('bad working song field')
        if m.group(1) == 'PlayStation' and not re.match(r'^PlayStation http://\S{4,190}$', c):
            raise ValueError('bad station address')
        if m.group(1) == 'IrDispatchCommand' and c.split(' ', 1)[-1] not in REMOTE_KEYS:
            raise ValueError('that remote key is not allowed')
        if m.group(1) == 'SetVisualizer' and not re.match(r'^SetVisualizer (%s)$' % 'Horizontal VU-Meter|Clock|Vertical VU-Meter|Voice Print|Frequency Analyzer|Oscilloscope', c):
            raise ValueError('unknown view')
        if m.group(1) == 'SetVisualizerMode' and c not in ('SetVisualizerMode full', 'SetVisualizerMode partial'):
            raise ValueError('unknown view mode')
        if m.group(1) == 'SetFriendlyName' and not re.match(r"^SetFriendlyName [A-Za-z0-9 ._'-]{1,32}$", c):
            raise ValueError('bad name')
        if m.group(1) == 'GetOption' and not re.match(r'^GetOption (standbyMode|bootMode)$', c):
            raise ValueError('that option is not allowed')
        if m.group(1) == 'SetOption' and not re.match(r'^SetOption (standbyMode (clock|screenOff)|bootMode (lastState|standby|lastSource|serverList))$', c):
            raise ValueError('that option is not allowed')
        if m.group(1) == 'SetLanguage' and not re.match(r'^SetLanguage \d{1,2}$', c):
            raise ValueError('bad language')
        if m.group(1) == 'SetTimeZone' and not re.match(r'^SetTimeZone \d{1,2}$', c):
            raise ValueError('bad time zone')
        if m.group(1) == 'SetTime' and not re.match(r'^SetTime ([01]\d|2[0-3]):[0-5]\d:[0-5]\d$', c):
            raise ValueError('bad time')
        if m.group(1) == 'SetDate' and not re.match(r'^SetDate (0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])-(19|20)\d\d$', c):
            raise ValueError('bad date')
        if m.group(1) == 'SetWiFiNetworkSelection' and not re.match(r'^SetWiFiNetworkSelection [^\r\n"\\]{1,32}$', c):
            raise ValueError('bad network name')
        if m.group(1) == 'SetWiFiPassword' and not re.match(r'^SetWiFiPassword [^\r\n]{1,63}$', c):
            raise ValueError('bad Wi-Fi password')
        if m.group(1) == 'Reboot' and c != 'Reboot':
            raise ValueError('bad restart command')
        if m.group(1) == 'NowPlayingRemoveAt' and not re.match(r'^NowPlayingRemoveAt \d{1,4}$', c):
            raise ValueError('bad queue position')
        if m.group(1) == 'SetPreset' and not re.match(r'^SetPreset [A-C][1-6] working$', c):
            raise ValueError('bad preset command')
    names = {c.split(' ')[0] for c in cmds}
    if names & {'PlayStation', 'PlayPreset', 'QueueAndPlay', 'QueueAndPlayOne', 'PlayIndex', 'Next', 'Previous'}:
        S.stream_title = ''
        S.station_name = str(body.get('station') or '')[:40] if names & {'PlayStation', 'PlayPreset'} else ''
    ch = RC_B if body.get('ch') == 'b' else RC_S
    ch.set_ip(str(S.cfg['ip']))
    return ch.enqueue(cmds)


def job_json(jid, ch):
    c = RC_B if ch == 'b' else RC_S
    j = c.get(jid)
    if not j:
        return {'done': True, 'error': 'unknown job', 'results': []}
    mask = lambda t: 'SetWiFiPassword ****' if t.startswith('SetWiFiPassword ') else t         # the password is never handed back
    return {'done': bool(j.done), 'error': j.error,
            'results': [{'cmd': mask(j.cmds[i]), 'lines': [mask(x) for x in j.results[i]]} for i in range(len(j.results))]}
