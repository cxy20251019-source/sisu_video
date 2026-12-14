"""Type 1 MIDI on a sample-aligned film clock. Only MuseScore General is loaded."""
import os, shutil
from pathlib import Path
import json
import struct
import subprocess
import warnings

import numpy as np
from scipy.io import wavfile
from analysis import WORK, SR, digest, db, rms, spectrum

SF = Path(os.getenv('SISU_SOUNDFONT', str(WORK/'MuseScore_General.sf2')))
FS = os.getenv('SISU_FLUIDSYNTH') or shutil.which('fluidsynth')
warnings.filterwarnings('ignore', category=wavfile.WavFileWarning)


def vlq(n):
    assert n >= 0
    out = bytes([n & 127])
    while n > 127:
        n >>= 7
        out = bytes([128 + (n & 127)]) + out
    return out


def track(name, events, seconds):
    data = bytearray(b'\0\xff\x03'+vlq(len(name))+name.encode())
    pos = 0
    for tick, msg in sorted(events, key=lambda e:e[0]):
        data.extend(vlq(tick-pos)+msg)
        pos = tick
    data.extend(vlq(seconds*2000-pos)+b'\xff\x2f\0')
    return b'MTrk'+struct.pack('>I',len(data))+data


def midi(path, selection, markers=None, seconds=150):
    clock = [(0,b'\xff\x51\x03\x07\xa1\x20')]
    for s,t in (markers or {}).items():
        clock.append((round(t*2000), b'\xff\x06'+vlq(len(s))+s.encode()))
    tracks = [track('Film clock', clock, seconds)]
    tracks.extend(track(p,ev,seconds) for p,ev in selection.items())
    path.write_bytes(b'MThd'+struct.pack('>IHHH',6,1,len(tracks),1000)+b''.join(tracks))


def render(name, events, seconds=150):
    if not FS or not SF.is_file(): raise RuntimeError('Set SISU_FLUIDSYNTH and SISU_SOUNDFONT, see README.md')
    path = WORK/(name+'.mid')
    midi(path, {name: events}, seconds=seconds)
    out = path.with_suffix('.wav')
    subprocess.run([str(FS), '-niq', '-R','0','-C','0','-r',str(SR),'-g','.46',
                    '-O','float','-T','wav','-F',str(out),str(SF),str(path)],check=True)
    return out
