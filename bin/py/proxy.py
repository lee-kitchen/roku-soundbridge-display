"""An audio relay for the old Roku, which cannot play https streams or HLS (.m3u8) playlists.
The Roku asks this PC for  http://<pc>:8090/radio?u=<stream address>  and gets back a plain http audio stream:
  - https / http streams are passed straight through,
  - .m3u / .pls playlists are resolved to the stream they name,
  - HLS (.m3u8) is followed segment by segment and the audio is lifted out of the MPEG-TS segments (AAC or MP3 frames)."""
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request

UA = 'roku-display-ui/1.0'
AUDIO_TYPES = {0x0F: 'audio/aac', 0x11: 'audio/aac', 0x03: 'audio/mpeg', 0x04: 'audio/mpeg'}
PLAYLIST_TYPES = ('application/x-mpegurl', 'application/vnd.apple.mpegurl', 'audio/x-mpegurl', 'audio/mpegurl', 'audio/x-scpls', 'application/pls+xml')


class ProxyError(Exception):
    pass


def find_ffmpeg():
    """ffmpeg.exe next to the app (the ffmpeg folder), or anywhere on the PATH; '' when it is not installed."""
    here = os.path.dirname(os.path.abspath(__file__))
    for p in (os.path.join(here, '..', '..', 'ffmpeg', 'ffmpeg.exe'), os.path.join(here, '..', 'ffmpeg', 'ffmpeg.exe')):
        if os.path.isfile(p):
            return os.path.abspath(p)
    w = shutil.which('ffmpeg')
    if w:
        return w
    base = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Microsoft', 'WinGet', 'Packages')     # where winget puts it before the PATH is refreshed
    if os.path.isdir(base):
        for d in os.listdir(base):
            if d.lower().startswith('gyan.ffmpeg'):
                for root, _dirs, files in os.walk(os.path.join(base, d)):
                    if 'ffmpeg.exe' in files:
                        return os.path.join(root, 'ffmpeg.exe')
    return ''


def sound_only(url, head, write):
    """A video (a TV recording on a media server: MPEG-TS with MPEG-2 video and MP2 sound, say) -> its sound as an MP3
    stream, for the Roku, which plays sound only. head(ctype) sends the reply's headers, write(bytes) the stream.
    The video is read straight from the server as the Roku plays, so nothing is kept on this PC."""
    ff = find_ffmpeg()
    if not ff:
        raise ProxyError('ffmpeg is not installed: it is needed to take the sound out of a video')
    if not re.match(r'^http://', url, re.I):
        raise ProxyError('only http addresses can be converted')
    for i in range(5):                                      # a recorder whose disk is spinning up answers "not found" for a few seconds
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA, 'Range': 'bytes=0-0'}), timeout=10) as r:   # a real read: a Humax answers HEAD even for a recording it will not send
                r.read(1)
            break
        except Exception as e:
            if i == 4:
                raise ProxyError('the media server would not send it (' + str(getattr(e, 'reason', e) or e.__class__.__name__) + ')')
            time.sleep(2)
    proc = subprocess.Popen([ff, '-hide_banner', '-loglevel', 'error', '-user_agent', UA, '-reconnect', '1', '-reconnect_streamed', '1', '-reconnect_delay_max', '5',
                             '-i', url, '-map', '0:a:0', '-vn', '-sn', '-dn', '-c:a', 'libmp3lame', '-b:a', '192k', '-ac', '2', '-ar', '44100', '-f', 'mp3', 'pipe:1'],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    try:
        first = proc.stdout.read(4096)
        if not first:
            raise ProxyError('there is no sound in it that ffmpeg can read')
        head('audio/mpeg')
        write(first)
        while True:
            b = proc.stdout.read(16384)
            if not b:
                break
            write(b)                                        # raises OSError when the Roku stops listening
    finally:
        try:
            proc.kill()
        except OSError:
            pass


def _open(url, timeout=15, meta=False):
    if not re.match(r'^https?://', url, re.I):
        raise ProxyError('only http and https addresses can be relayed')
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Icy-MetaData': '1' if meta else '0'})
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except Exception as e:
        raise ProxyError(str(getattr(e, 'reason', e)) or e.__class__.__name__)


def _text(url):
    with _open(url) as r:
        return r.read(2000000).decode('utf-8', 'replace')


def demux_ts(data):
    """One MPEG-TS segment -> (content type, the audio frames inside it)."""
    pmt_pid = apid = atype = None
    out = []
    cur = None                                                  # the PES packet being assembled
    for k in range(len(data) // 188):
        p = data[k * 188:(k + 1) * 188]
        if p[0] != 0x47:
            continue
        pid = ((p[1] & 0x1F) << 8) | p[2]
        pusi = bool(p[1] & 0x40)
        afc = (p[3] >> 4) & 3
        i = 4
        if afc in (2, 3):
            i += 1 + p[4]
        if afc in (0, 2) or i >= 188:
            continue
        pl = p[i:]
        if pid == 0 and pmt_pid is None and pusi:
            pl = pl[1 + pl[0]:]
            slen = ((pl[1] & 0x0F) << 8) | pl[2]
            j = 8
            while j + 4 <= min(len(pl), 3 + slen - 4):
                prog = (pl[j] << 8) | pl[j + 1]
                if prog:
                    pmt_pid = ((pl[j + 2] & 0x1F) << 8) | pl[j + 3]
                    break
                j += 4
        elif pmt_pid is not None and pid == pmt_pid and apid is None and pusi:
            pl = pl[1 + pl[0]:]
            slen = ((pl[1] & 0x0F) << 8) | pl[2]
            pinfo = ((pl[10] & 0x0F) << 8) | pl[11]
            j = 12 + pinfo
            end = min(len(pl), 3 + slen - 4)
            while j + 5 <= end:
                st = pl[j]
                ep = ((pl[j + 1] & 0x1F) << 8) | pl[j + 2]
                il = ((pl[j + 3] & 0x0F) << 8) | pl[j + 4]
                if st in AUDIO_TYPES and apid is None:
                    apid, atype = ep, st
                j += 5 + il
        elif apid is not None and pid == apid:
            if pusi:
                if cur is not None:
                    out.append(_pes_payload(cur))
                cur = bytearray(pl)
            elif cur is not None:
                cur += pl
    if cur is not None:
        out.append(_pes_payload(cur))
    if atype is None:
        raise ProxyError('no audio found in the stream segment (it may be encrypted or not MPEG-TS)')
    return AUDIO_TYPES[atype], b''.join(out)


def _pes_payload(b):
    if len(b) < 9 or b[0] != 0 or b[1] != 0 or b[2] != 1:
        return b''
    return bytes(b[9 + b[8]:])


def _hls_segments(base, text):
    segs, seq, target = [], 0, 6.0
    m = re.search(r'#EXT-X-MEDIA-SEQUENCE:(\d+)', text)
    if m:
        seq = int(m.group(1))
    m = re.search(r'#EXT-X-TARGETDURATION:(\d+)', text)
    if m:
        target = float(m.group(1))
    if '#EXT-X-KEY:METHOD=AES' in text:
        raise ProxyError('this HLS stream is encrypted')
    if '#EXT-X-MAP' in text:
        raise ProxyError('this HLS stream uses fragmented MP4, which cannot be relayed')
    n = 0
    for ln in text.splitlines():
        ln = ln.strip()
        if ln and not ln.startswith('#'):
            segs.append((seq + n, urllib.parse.urljoin(base, ln)))
            n += 1
    return segs, '#EXT-X-ENDLIST' in text, target


def _pick_variant(base, text):
    best, bw = None, -1
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if ln.startswith('#EXT-X-STREAM-INF'):
            m = re.search(r'BANDWIDTH=(\d+)', ln)
            b = int(m.group(1)) if m else 0
            if i + 1 < len(lines) and b > bw and lines[i + 1].strip() and not lines[i + 1].startswith('#'):
                best, bw = urllib.parse.urljoin(base, lines[i + 1].strip()), b
    if not best:
        raise ProxyError('no stream listed in the HLS playlist')
    return best


def _resolve_playlist(url, text):
    """A plain .m3u / .pls (not HLS) -> the first stream address inside it."""
    for ln in text.splitlines():
        ln = ln.strip()
        m = re.match(r'(?i)^File\d+=(\S+)', ln)
        if m:
            return urllib.parse.urljoin(url, m.group(1))
        if ln and not ln.startswith('#') and not ln.startswith('['):
            return urllib.parse.urljoin(url, ln)
    raise ProxyError('the playlist is empty')


class Relay:
    """head(content_type) is called once before the first byte; write(bytes) pushes to the client and raises OSError once it has gone."""

    METAINT = 16000

    def __init__(self, head, write, mp3=True, on_meta=None, icy_out=False):
        self.head, self.raw_write, self.sent_head = head, write, False
        self.on_meta, self.icy_out, self.title, self.sent_title = on_meta, icy_out, '', None
        self.pend, self.lock = b'', threading.Lock()
        self.want_mp3, self.proc, self.reader, self.dead = mp3, None, None, False

    def write(self, b):
        """Audio to the client; with ICY on, the station/track title is woven in every METAINT bytes."""
        if not self.icy_out:
            return self.raw_write(b)
        with self.lock:
            self.pend += b
            while len(self.pend) >= self.METAINT:
                chunk, self.pend = self.pend[:self.METAINT], self.pend[self.METAINT:]
                if self.title != self.sent_title:
                    body = ("StreamTitle='" + self.title.replace("'", "") + "';").encode('latin-1', 'replace')[:4064]
                    body += b'\x00' * (-len(body) % 16)
                    meta = bytes([len(body) // 16]) + body
                    self.sent_title = self.title
                else:
                    meta = b'\x00'
                self.raw_write(chunk + meta)

    def _set_title(self, title):
        title = ' '.join(str(title).split())[:200]
        if title != self.title:
            self.title = title
            if self.on_meta:
                self.on_meta(title)

    def _start_mp3(self, ff):
        """AAC in, MP3 out: the old Roku plays MP3."""
        self.proc = subprocess.Popen([ff, '-hide_banner', '-loglevel', 'error', '-fflags', 'nobuffer', '-probesize', '16384', '-analyzeduration', '0', '-f', 'aac', '-i', 'pipe:0', '-vn', '-c:a', 'libmp3lame', '-b:a', '128k', '-ac', '2',
                                      '-flush_packets', '1', '-f', 'mp3', 'pipe:1'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

        def pump():
            try:
                while True:
                    b = self.proc.stdout.read(4096)
                    if not b:
                        break
                    self.write(b)
            except OSError:
                pass
            self.dead = True
            try:
                self.proc.kill()                                # the client went away: unblock the writer and stop ffmpeg
            except OSError:
                pass
        self.reader = threading.Thread(target=pump, daemon=True)
        self.reader.start()

    def _out(self, ctype, b):
        if ctype in ('audio/aac', 'audio/aacp') and self.want_mp3:
            ff = find_ffmpeg()
            if ff:
                if self.proc is None:
                    self.head('audio/mpeg')
                    self.sent_head = True
                    self._start_mp3(ff)
                if self.dead:
                    raise OSError('client gone')
                try:
                    self.proc.stdin.write(b)
                    self.proc.stdin.flush()
                except OSError:
                    raise OSError('converter stopped')
                return
        if not self.sent_head:
            self.head(ctype)
            self.sent_head = True
        self.write(b)

    def close(self):
        if self.proc is not None:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
            if self.reader:
                self.reader.join(3)
            try:
                self.proc.kill()
            except OSError:
                pass

    def run(self, url):
        for _ in range(4):                                      # a playlist may point at another playlist
            r = _open(url, meta=True)
            ct = (r.headers.get('Content-Type') or '').split(';')[0].strip().lower()
            metaint = int(r.headers.get('icy-metaint') or 0)
            if metaint:
                return self._icy_stream(r, ct, metaint)
            first = r.read(1024)
            lead = first.lstrip()[:10]
            texty = (ct in PLAYLIST_TYPES or lead[:7] == b'#EXTM3U' or lead.lower() == b'[playlist]'
                     or url.lower().split('?')[0].endswith(('.m3u8', '.m3u', '.pls')))
            if not texty:
                self._out(ct if ct.startswith('audio/') else 'audio/mpeg', first)
                while True:
                    b = r.read(8192)
                    if not b:
                        return
                    self._out(ct if ct.startswith('audio/') else 'audio/mpeg', b)
            text = (first + r.read(2000000)).decode('utf-8', 'replace')
            r.close()
            if '#EXT-X-' in text:
                return self._hls(url, text)
            url = _resolve_playlist(url, text)
        raise ProxyError('too many nested playlists')

    def _icy_stream(self, r, ct, metaint):
        """A Shoutcast/Icecast stream with in-band titles: pass the audio on and keep the StreamTitle."""
        ctype = ct if ct.startswith('audio/') else 'audio/mpeg'
        while True:
            audio = b''
            while len(audio) < metaint:
                b = r.read(metaint - len(audio))
                if not b:
                    return
                audio += b
            self._out(ctype, audio)
            n = r.read(1)
            if not n:
                return
            ln = n[0] * 16
            if ln:
                meta = b''
                while len(meta) < ln:
                    b = r.read(ln - len(meta))
                    if not b:
                        return
                    meta += b
                m = re.search(rb"StreamTitle='(.*?)';", meta.rstrip(b'\x00'), re.S)
                if m:
                    self._set_title(m.group(1).decode('utf-8', 'replace'))

    def _hls(self, url, text):
        if '#EXT-X-STREAM-INF' in text:
            url = _pick_variant(url, text)
            text = _text(url)
        played, first = set(), True
        while True:
            segs, ended, target = _hls_segments(url, text)
            if first and not ended:
                segs = segs[-3:]                                # start near the live edge
            new = [s for s in segs if s[0] not in played]
            for seq, su in new:
                played.add(seq)
                with _open(su, 30) as r:
                    data = r.read()
                ctype, audio = demux_ts(data)
                self._out(ctype, audio)
            first = False
            if ended:
                return
            if not new:
                time.sleep(max(1.0, target / 2))
            if len(played) > 200:
                played = set(sorted(played)[-50:])
            text = _text(url)
