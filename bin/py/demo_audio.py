"""Makes the Demo's soundtrack: bin/demo/demo.mp3 and bin/demo/timeline.json.

Run it by hand when the script in demo.py changes (it is not run by the app):   python bin/py/demo_audio.py
It needs Windows (the narration uses its built-in voice) and ffmpeg (to convert the narration and to make the MP3). The music is original,
synthesised here from square and triangle waves and noise, in the style of an 80s arcade game; nothing in it is taken from a recording.
The narration for each scene is spoken first, the scene is made as long as its narration needs, and the start time of every scene is written
to timeline.json, which is what the app follows while the Roku plays the sound."""
import array
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import demo          # noqa: E402
import proxy         # noqa: E402

SR = 22050
OUT = demo.DIR
LEAD_IN = 0.35       # the narration starts this long after its scene appears
TAIL = 5.0           # music left after the last scene: a long pause at the end, and the sound is stopped before it finishes so the Roku does not start it again


def tts_wav(text, path):
    ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Rate = 0; "
          "$s.SetOutputToWaveFile($env:ROKU_TTS_WAV); $s.Speak($env:ROKU_TTS_TEXT); $s.Dispose()")
    subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], env=dict(os.environ, ROKU_TTS_WAV=path, ROKU_TTS_TEXT=text), capture_output=True, timeout=60, check=True)


def to_pcm(ff, src):
    """A spoken clip as a list of floats at SR (mono), lightly filtered so it sits well with the music."""
    raw = subprocess.run([ff, '-v', 'error', '-i', src, '-af', 'highpass=f=180,lowpass=f=7000,acompressor=threshold=-18dB:ratio=3,volume=1.6', '-ar', str(SR), '-ac', '1', '-f', 's16le', '-'],
                         capture_output=True, check=True).stdout
    a = array.array('h')
    a.frombytes(raw[:len(raw) // 2 * 2])
    return [x / 32768.0 for x in a]


# ---- the music ---------------------------------------------------------------------------------------------------------------------------
BPM = 138
STEP = 60.0 / BPM / 4                                   # one sixteenth note, in seconds
N = {n: i for i, n in enumerate(['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'])}


def hz(name, octave):
    return 440.0 * 2 ** ((N[name] + 12 * octave - (9 + 12 * 4)) / 12.0)


# chords of the loop (A minor: Am F C G), each as (root, third, fifth)
CHORDS = [(('A', 2), ('C', 4), ('E', 4)), (('F', 2), ('A', 3), ('C', 4)), (('C', 3), ('E', 4), ('G', 4)), (('G', 2), ('B', 3), ('D', 4))]
LEAD = [('E', 5), None, ('E', 5), ('D', 5), ('C', 5), None, ('A', 4), None, ('C', 5), ('D', 5), ('E', 5), None, ('G', 5), None, ('E', 5), None]


def add(buf, start, dur, f, kind, amp):
    i0 = int(start * SR)
    n = int(dur * SR)
    n = min(n, len(buf) - i0)
    if n <= 0:
        return
    ph = 0.0
    inc = f / SR
    for k in range(n):
        ph += inc
        x = ph - int(ph)
        if kind == 'sq':
            v = 1.0 if x < 0.5 else -1.0
        elif kind == 'p25':
            v = 1.0 if x < 0.25 else -1.0
        elif kind == 'p12':
            v = 1.0 if x < 0.125 else -1.0
        else:                                           # triangle
            v = 4.0 * abs(x - 0.5) - 1.0
        env = 1.0 - k / n
        buf[i0 + k] += v * amp * (env ** 0.6 if kind != 'tri' else min(1.0, env * 1.4))


def kick(buf, start, amp=0.55):
    i0 = int(start * SR)
    n = int(0.16 * SR)
    ph = 0.0
    for k in range(min(n, len(buf) - i0)):
        f = 40 + 110 * math.exp(-k / (0.025 * SR))
        ph += f / SR
        buf[i0 + k] += math.sin(2 * math.pi * ph) * amp * math.exp(-k / (0.07 * SR))


def noise(buf, start, dur, amp, rnd):
    i0 = int(start * SR)
    n = int(dur * SR)
    for k in range(min(n, len(buf) - i0)):
        buf[i0 + k] += (rnd.random() * 2 - 1) * amp * math.exp(-4.0 * k / n)


def music(total, plan):
    """plan(bar) -> set of layers for that bar: 'bass', 'drums', 'arp', 'lead', 'hat'."""
    buf = [0.0] * int(total * SR)
    rnd = random.Random(7)
    steps = int(total / STEP)
    for s in range(steps):
        t = s * STEP
        bar, st = divmod(s, 16)
        ch = CHORDS[bar % 4]
        layers = plan(bar)
        if 'bass' in layers:
            root = hz(*ch[0])
            if st in (0, 2, 4, 6, 8, 10, 12, 14):
                add(buf, t, STEP * 1.8, root * (2 if st in (6, 14) else 1), 'p25', 0.17)
        if 'arp' in layers:
            tone = ch[(0, 1, 2, 1)[st % 4]] if st % 2 == 0 else ch[(2, 1, 0, 1)[(st // 2) % 4]]
            add(buf, t, STEP * 0.9, hz(tone[0], tone[1] + 1), 'p12', 0.075)
        if 'lead' in layers and LEAD[st] is not None:
            add(buf, t, STEP * 1.9, hz(*LEAD[st]), 'sq', 0.085)
        if 'drums' in layers:
            if st in (0, 6, 8):
                kick(buf, t)
            if st in (4, 12):
                noise(buf, t, 0.13, 0.3, rnd)
        if 'hat' in layers and st % 2 == 1:
            noise(buf, t, 0.035, 0.1, rnd)
    return buf


def plan(bar):
    if bar < 2:
        return {'bass', 'drums'}
    if bar < 4:
        return {'bass', 'drums', 'hat', 'arp'}
    if bar % 16 in (8, 9, 10, 11):                      # a breakdown: no drums, just bass, arpeggio and the lead
        return {'bass', 'arp', 'lead'}
    if bar % 16 >= 12:
        return {'bass', 'drums', 'hat', 'arp', 'lead'}
    return {'bass', 'drums', 'hat', 'arp'}


def make(kd):
    """The soundtrack and timeline for one kind of demo (see demo.KINDS)."""
    ff = proxy.find_ffmpeg()
    if not ff or os.name != 'nt':
        sys.exit('This needs Windows (for the narration voice) and ffmpeg.')
    os.makedirs(OUT, exist_ok=True)
    print(f'--- {kd} ---', flush=True)
    tmp = tempfile.mkdtemp(prefix='rokudemo-')
    voice, scenes, t = [], [], 0.0
    for sid, say, mn, _patch in demo.scenes_for(kd):
        ln = float(mn)
        clip = None
        if say:
            w = os.path.join(tmp, sid + '.wav')
            tts_wav(say, w)
            clip = to_pcm(ff, w)
            ln = max(ln, LEAD_IN + len(clip) / SR + 0.9)
            voice.append((t + LEAD_IN, clip))
            print(f'{sid:9} narration {len(clip) / SR:5.1f}s  scene {ln:5.1f}s', flush=True)
        scenes.append({'id': sid, 'start': round(t, 2), 'len': round(ln, 2)})
        t += ln
    total = t + TAIL
    print(f'total {total:.1f}s: making the music...', flush=True)
    buf = music(total, plan)
    duck = [1.0] * len(buf)                                # the music dips under the voice
    ramp = int(0.25 * SR)
    for start, clip in voice:
        a, b = int(start * SR), min(len(buf), int(start * SR) + len(clip))
        for i in range(max(0, a - ramp), min(len(buf), b + ramp)):
            g = 0.42
            if i < a:
                g = 0.42 + 0.58 * (a - i) / ramp
            elif i >= b:
                g = 0.42 + 0.58 * (i - b) / ramp
            duck[i] = min(duck[i], g)
    out = [buf[i] * duck[i] * 0.9 for i in range(len(buf))]
    for start, clip in voice:
        i0 = int(start * SR)
        for k, v in enumerate(clip):
            if i0 + k < len(out):
                out[i0 + k] += v
    peak = max(1e-6, max(abs(x) for x in out))
    g = min(1.0, 0.92 / peak)
    fade = int(1.0 * SR)
    for i in range(fade):                                  # a one second fade at the end
        out[-1 - i] *= i / fade
    wav = os.path.join(tmp, 'mix.wav')
    with wave.open(wav, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(array.array('h', [int(max(-1.0, min(1.0, x * g)) * 32767) for x in out]).tobytes())
    mp3 = os.path.join(OUT, demo.files(kd)[0])
    subprocess.run([ff, '-y', '-v', 'error', '-i', wav, '-ar', str(SR), '-ac', '1', '-b:a', '56k', mp3], check=True)
    tlf = os.path.join(OUT, demo.files(kd)[1])
    with open(tlf, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'total': round(total, 2), 'audio': demo.files(kd)[0], 'scenes': scenes}, f, indent=1)
    print(f'wrote {mp3} ({os.path.getsize(mp3) // 1024} KB) and {tlf}', flush=True)


def main():
    ks = [a for a in sys.argv[1:] if a in demo.KINDS] or list(demo.KINDS)
    for k in ks:
        make(k)


if __name__ == '__main__':
    main()
