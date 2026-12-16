"""Spoken progress for the diagnostics: short MP3 clips made on this PC (Windows' own voices, encoded with ffmpeg), cached in
diagnostics/speech and served to the Roku as plain http audio, so it can say what is happening while the checks run."""
import hashlib
import os
import socket
import subprocess
import tempfile

import proxy
from util import DATA

DIR = os.path.join(DATA, 'diagnostics', 'speech')
PAD = 5                                  # seconds of silence after the words: the Roku replays a finished clip, so the replay starts in silence and is stopped there


def available():
    return os.name == 'nt' and bool(proxy.find_ffmpeg())


def make(text):
    """The MP3 file name (inside DIR) that says `text`, making it first if it is not cached. '' if it could not be made."""
    name = hashlib.md5(('v2:' + text).encode('utf-8')).hexdigest()[:12] + '.mp3'
    path = os.path.join(DIR, name)
    if os.path.isfile(path):
        return name
    ff = proxy.find_ffmpeg()
    if not ff or os.name != 'nt':
        return ''
    os.makedirs(DIR, exist_ok=True)
    wav = os.path.join(tempfile.gettempdir(), 'rokuspeech-' + name + '.wav')
    ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "$s.SetOutputToWaveFile($env:ROKU_TTS_WAV); $s.Speak($env:ROKU_TTS_TEXT); $s.Dispose()")
    env = dict(os.environ, ROKU_TTS_WAV=wav, ROKU_TTS_TEXT=text)
    try:
        subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], env=env, capture_output=True, timeout=40)
        subprocess.run([ff, '-y', '-loglevel', 'error', '-i', wav, '-af', 'apad=pad_dur=' + str(PAD), '-ar', '44100', '-ac', '2', '-b:a', '128k', path], capture_output=True, timeout=40)
    except (OSError, subprocess.SubprocessError):
        return ''
    finally:
        try:
            os.remove(wav)
        except OSError:
            pass
    return name if os.path.isfile(path) else ''


def read(name):
    """The bytes of a cached clip, or None (the name is checked, so nothing outside DIR can be asked for)."""
    if not name.endswith('.mp3') or '/' in name or '\\' in name or '..' in name:
        return None
    try:
        with open(os.path.join(DIR, name), 'rb') as f:
            return f.read()
    except OSError:
        return None


def url_for(ip, port, name):
    """The address the Roku can fetch the clip from (this PC's address on the network it shares with the Roku)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((ip, 9))
        me = s.getsockname()[0]
    finally:
        s.close()
    return f'http://{me}:{port}/speech/{name}'
