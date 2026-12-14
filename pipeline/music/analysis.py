"""Measurements only. No reference signals enter the rendering path."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

import numpy as np
from scipy import ndimage, signal, fft

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT/'build/music'
WORK.mkdir(parents=True,exist_ok=True)
SR = 48000
BANDS = [0, 80, 100, 250, 500, 1000, 2000, 4000, 5000, 8000, 12000, 24000]


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def db(v):
    return round(float(20*np.log10(max(v, 1e-10))), 4)


def rms(x):
    return float(np.sqrt(np.mean(x*x, dtype='d')))


def spectrum(x):
    power = 0
    for ch in x.T:
        freq, psd = signal.welch(ch, SR, nperseg=16384, noverlap=8192, detrend=False)
        power += psd.astype('d')
    power *= 100 / power.sum()

    def band(lo, hi):
        return round(float(power[(freq >= lo) & (freq < hi)].sum()), 5)

    return dict(spectrumPercent={f'{l}-{h}': band(l, h) for l, h in zip(BANDS, BANDS[1:])},
                centroidHz=round(float(freq @ power) / 100, 2),
                warmth100to500Pct=band(100, 500), presence1to5kPct=band(1000, 5000),
                airOver8kPct=band(8000, 24001), over4kHzPercent=band(4000, 24001))


def rhythm(x):
    # 10ms hop, compressed positive spectral flux, local median subtraction.
    mono = signal.resample_poly(x.mean(1), 1, 4)
    frames = np.lib.stride_tricks.sliding_window_view(mono, 512)[::120]
    mag = abs(fft.rfft(frames * np.hanning(512).astype('f')))[:, 2:220]
    flux = np.maximum(0, np.diff(np.log1p(30*mag), axis=0)).mean(1)
    flux = np.maximum(0, flux-ndimage.median_filter(flux, 35))
    peaks, _ = signal.find_peaks(flux, distance=8, prominence=.65*flux.std())
    z = flux - np.mean(flux)
    ac = signal.correlate(z, z, mode='full', method='fft')[len(z)-1:]
    ac /= ac[0]
    lags = signal.find_peaks(ac[:151], distance=4)[0]
    lags = [i for i in lags if i >= 27]
    # Report competing subdivisions, including possible half/double tempi.
    ranked = sorted(lags, key=lambda i: ac[i], reverse=True)
    candidates = [dict(bpm=round(6000/int(i), 2), autocorrelation=round(float(ac[i]), 4))
                  for i in ranked[:6]]
    return dict(onsetsPerSec=round(len(peaks)*SR/len(x), 3), pulseCandidates=candidates)


def measure(x):
    blocks = x[:len(x)//SR*SR].reshape(-1, SR*2)
    env = np.sqrt(np.mean(blocks*blocks, axis=1))
    active = env[env > env.max()*.01]
    l, r = x.T
    return dict(durationSec=len(x)/SR, rmsDbFS=db(rms(x)), peakDbFS=db(abs(x).max()),
                active1sRmsP10P50P90DbFS=[db(a) for a in np.percentile(active, [10, 50, 90])],
                perSecondRmsDbFS=[db(a) for a in env],
                sideMidDb=db(rms(l-r)/rms(l+r)), stereoCorrelation=round(float(
                    np.mean(l*r, dtype='d')/(rms(l)*rms(r))), 4),
                **spectrum(x), **rhythm(x))
