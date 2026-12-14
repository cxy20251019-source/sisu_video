"""Build the Cinema-Trailer Master BGM + Original SFX bed synced to build/timeline.json.

Layers tasteful, 100% original SciPy/NumPy movie-trailer sound design (deep sub-bass booms,
reverse risers, silky airy whooshes, glass/brass harmonic chimes, and a sample-accurate 2.0s
breath silence right after U12) onto the V3 original soundtrack (`assets/audio/bgm_original.wav`).
"""

import hashlib
import json
import math
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, filtfilt

ROOT = Path(__file__).resolve().parents[1]
SR = 48000


def read_wav_stereo(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        assert wf.getframerate() == SR and wf.getnchannels() == 2 and wf.getsampwidth() == 2
        raw = wf.readframes(wf.getnframes())
    arr = np.frombuffer(raw, dtype=np.int16).astype(np.float64).reshape(-1, 2) / 32768.0
    return arr


def write_wav_stereo(path: Path, data: np.ndarray) -> str:
    clipped = np.clip(data, -0.92, 0.92)
    pcm = np.round(clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setparams((2, 2, SR, 0, "NONE", "not compressed"))
        wf.writeframes(pcm.tobytes())
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def add_stereo(buf: np.ndarray, t_sec: float, sig: np.ndarray) -> None:
    i0 = int(round(t_sec * SR))
    if i0 >= len(buf):
        return
    src_start = 0
    if i0 < 0:
        src_start = -i0
        i0 = 0
    n = min(len(sig) - src_start, len(buf) - i0)
    if n > 0:
        buf[i0:i0 + n] += sig[src_start:src_start + n]


def sub_boom(dur=2.4, f_start=64.0, f_end=33.0, amp=0.38) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    # Smooth pitch drop + warm second-harmonic chest punch
    freq = f_end + (f_start - f_end) * np.exp(-t * 5.2)
    phase = 2.0 * math.pi * np.cumsum(freq) / SR
    env = (1.0 - np.exp(-t * 95.0)) * np.exp(-t * 1.95)
    body = np.sin(phase) + 0.24 * np.sin(2.0 * phase) * np.exp(-t * 4.5)
    mono = amp * env * np.tanh(body * 1.15)
    # Subtle stereo width on the upper transient only
    rng = np.random.default_rng(1949)
    air = rng.standard_normal((n, 2))
    b, a = butter(3, [90.0 / (SR / 2), 620.0 / (SR / 2)], btype="band")
    air = filtfilt(b, a, air, axis=0) * (amp * 0.22 * np.exp(-t * 6.5))[:, None]
    return mono[:, None] + air


def reverse_riser(dur=1.45, amp=0.22, seed=77) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    u = t / dur
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal((n, 2))
    # Dual-band accelerating crystalline air sweep
    b1, a1 = butter(3, [260.0 / (SR / 2), 1600.0 / (SR / 2)], btype="band")
    b2, a2 = butter(3, [1400.0 / (SR / 2), 5200.0 / (SR / 2)], btype="band")
    low_band = filtfilt(b1, a1, noise, axis=0)
    hi_band = filtfilt(b2, a2, noise, axis=0)
    # Rising harmonic D-major shimmer underneath
    f_rise = 293.66 * (1.0 + 0.5 * (u ** 2.2))  # D4 -> A4 glide
    ph = 2.0 * math.pi * np.cumsum(f_rise) / SR
    tone = (0.35 * np.sin(ph) + 0.20 * np.sin(2.0 * ph))[:, None]
    env = (u ** 2.6) * (1.0 - np.clip((u - 0.96) / 0.04, 0.0, 1.0))
    sig = amp * env[:, None] * (low_band * (1.0 - 0.6 * u)[:, None] + hi_band * (0.2 + 1.1 * u)[:, None] + 0.45 * tone)
    return sig


def silky_whoosh(dur=0.95, amp=0.20, bright=True, seed=2026) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    u = t / dur
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal((n, 2))
    lo = 350.0 if bright else 160.0
    hi = 3800.0 if bright else 1800.0
    b, a = butter(3, [lo / (SR / 2), hi / (SR / 2)], btype="band")
    w = filtfilt(b, a, noise, axis=0)
    # Smooth bell envelope with subtle stereo pan L->R
    env = np.sin(math.pi * u) ** 1.8
    pan_l = np.cos(0.5 * math.pi * (0.25 + 0.5 * u))
    pan_r = np.sin(0.5 * math.pi * (0.25 + 0.5 * u))
    return amp * env[:, None] * np.column_stack([w[:, 0] * pan_l, w[:, 1] * pan_r])


def crystal_shimmer(dur=3.2, notes=(587.33, 880.0, 1174.66, 1479.98), amp=0.11) -> np.ndarray:
    """Warm D-major crystalline bell shimmer (D5, A5, D6, F#6)."""
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    out = np.zeros((n, 2), dtype=np.float64)
    for k, f in enumerate(notes):
        env = (1.0 - np.exp(-t * (14.0 - k * 2.0))) * np.exp(-t * (0.95 + k * 0.25))
        det_l = np.sin(2.0 * math.pi * (f * 0.9993) * t + k * 0.7)
        det_r = np.sin(2.0 * math.pi * (f * 1.0007) * t + k * 1.1)
        w = 1.0 / (1.0 + 0.45 * k)
        out[:, 0] += w * env * det_l
        out[:, 1] += w * env * det_r
    return amp * out


def prestige_hit(dur=2.6, amp=0.28) -> np.ndarray:
    """Warm orchestral low-D + bell resonance for DC01 astrolabe reveal."""
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    env = (1.0 - np.exp(-t * 60.0)) * np.exp(-t * 1.35)
    sig = (
        0.75 * np.sin(2.0 * math.pi * 73.42 * t)   # D2
        + 0.45 * np.sin(2.0 * math.pi * 146.83 * t) # D3
        + 0.25 * np.sin(2.0 * math.pi * 220.00 * t) # A3
        + 0.14 * np.sin(2.0 * math.pi * 587.33 * t) * np.exp(-t * 1.8) # D5 chime
    )
    out = (amp * env * np.tanh(sig * 0.95))[:, None] + crystal_shimmer(dur, amp=0.07)
    return out


def main():
    tl = json.loads((ROOT / "build/timeline.json").read_text(encoding="utf-8"))
    clips = {c["id"]: c for c in tl["clips"]}
    utts = {u["id"]: u for u in tl["utterances"]}
    total_samples = int(tl["totalSamples"])

    bgm_src = ROOT / "assets/audio/bgm_original.wav"
    bgm = read_wav_stereo(bgm_src)
    # Pad or trim cleanly to at least total_samples + 4*SR
    target_len = max(len(bgm), total_samples + 2 * SR)
    bed = np.zeros((target_len, 2), dtype=np.float64)
    bed[:min(len(bgm), target_len)] = bgm[:min(len(bgm), target_len)]

    # Build dedicated trailer SFX layer
    sfx = np.zeros_like(bed)

    # 1. Cold Open (0.0s): Hero Unfinished Card appears in obsidian-sapphire void
    add_stereo(sfx, 0.02, sub_boom(dur=2.4, f_start=54.0, f_end=34.0, amp=0.34))
    add_stereo(sfx, 0.08, crystal_shimmer(dur=3.0, amp=0.10))

    # 2. Card Eruption Beat (t=3.0s inside S01): reverse riser -> BOOM + silky whoosh!
    add_stereo(sfx, 1.55, reverse_riser(dur=1.45, amp=0.22, seed=101))
    add_stereo(sfx, 2.98, sub_boom(dur=2.2, f_start=68.0, f_end=33.0, amp=0.40))
    add_stereo(sfx, 2.95, silky_whoosh(dur=1.15, amp=0.24, bright=True, seed=102))
    add_stereo(sfx, 3.05, crystal_shimmer(dur=3.4, notes=(587.33, 739.99, 880.0, 1174.66), amp=0.11))

    # 3. S01 -> S02 flash-bloom transition into 1949 Edison tungsten filament
    t_s02 = clips["S02"]["startFrame"] / 30.0
    add_stereo(sfx, t_s02 - 0.85, reverse_riser(dur=0.90, amp=0.16, seed=103))
    add_stereo(sfx, t_s02 - 0.12, silky_whoosh(dur=0.95, amp=0.20, bright=False, seed=104))
    add_stereo(sfx, t_s02 + 0.02, sub_boom(dur=1.9, f_start=56.0, f_end=34.0, amp=0.28))
    add_stereo(sfx, t_s02 + 0.05, crystal_shimmer(dur=2.8, notes=(440.0, 587.33, 880.0), amp=0.09))

    # 4. S04b -> S05 (pages take flight across Blue-Dome Library) & optional S06
    if "S05" in clips:
        t_s05 = clips["S05"]["startFrame"] / 30.0
        add_stereo(sfx, t_s05 - 0.30, silky_whoosh(dur=1.10, amp=0.16, bright=True, seed=105))
        add_stereo(sfx, t_s05 + 0.10, crystal_shimmer(dur=2.4, notes=(587.33, 880.0, 1174.66), amp=0.07))
    if "S06" in clips:
        t_s06 = clips["S06"]["startFrame"] / 30.0
        add_stereo(sfx, t_s06 - 0.25, silky_whoosh(dur=0.90, amp=0.18, bright=True, seed=106))
        add_stereo(sfx, t_s06 + 0.05, crystal_shimmer(dur=2.2, notes=(587.33, 880.0, 1174.66), amp=0.07))

    # 5. S11 -> DC01 (3D brass armillary globe reveal) & S13 / S14 (AI Corpus Dome & LLM Hall)
    if "DC01" in clips:
        t_dc01 = clips["DC01"]["startFrame"] / 30.0
        add_stereo(sfx, t_dc01 - 0.90, reverse_riser(dur=0.95, amp=0.15, seed=107))
        add_stereo(sfx, t_dc01 - 0.04, prestige_hit(dur=2.6, amp=0.26))
    if "S13" in clips:
        t_s13 = clips["S13"]["startFrame"] / 30.0
        add_stereo(sfx, t_s13 - 0.35, silky_whoosh(dur=1.15, amp=0.15, bright=True, seed=109))
        add_stereo(sfx, t_s13 + 0.15, crystal_shimmer(dur=3.0, notes=(587.33, 880.0, 1174.66, 1479.98), amp=0.08))
    if "S14" in clips:
        t_s14 = clips["S14"]["startFrame"] / 30.0
        add_stereo(sfx, t_s14 - 0.55, reverse_riser(dur=0.80, amp=0.12, seed=110))
        add_stereo(sfx, t_s14 + 0.05, crystal_shimmer(dur=3.2, notes=(440.0, 587.33, 880.0, 1174.66), amp=0.08))

    # 6. Emotional Climax S16 (77-year open book handoff) & S17 (dawn panorama) & S18 (sky finale)
    t_s16 = clips["S16"]["startFrame"] / 30.0
    t_s17 = clips["S17"]["startFrame"] / 30.0
    t_s18 = clips["S18"]["startFrame"] / 30.0
    if tl.get('editRevision') in (8, 9):
        # Follow the musical phrase under the narration through the dawn / book edit.
        t_s16 = utts['U13']['startSample']/SR - .54
        t_s17 = utts['U14']['startSample']/SR - 1.1
    add_stereo(sfx, t_s16 + 0.10, crystal_shimmer(dur=3.4, notes=(587.33, 739.99, 880.0, 1174.66), amp=0.09))
    add_stereo(sfx, t_s17 - 0.15, prestige_hit(dur=2.4, amp=0.22))
    add_stereo(sfx, t_s18 + 0.25, crystal_shimmer(dur=3.8, notes=(587.33, 880.0, 1174.66, 1760.0), amp=0.09))

    # 6b. Tasteful physical air-whoosh SFX synced to every 3D in-camera occlusion wipe!
    wipe_types = {"book_wipe", "page_wipe", "pillar_wipe", "ribbon_wipe", "glass_pillar_wipe", "cloud_wipe"}
    for idx_c, prev_c in enumerate(tl["clips"][:-1], 1):
        tr = prev_c.get("transition")
        if tr in wipe_types and prev_c.get("overlapFrames"):
            t_start = tl["clips"][idx_c]["startFrame"] / 30.0
            dur_w = prev_c["overlapFrames"] / 30.0
            bright = tr in ("page_wipe", "ribbon_wipe", "glass_pillar_wipe", "cloud_wipe")
            amp_w = 0.11 if tr == "cloud_wipe" else (0.14 if bright else 0.16)
            add_stereo(sfx, t_start + 0.04, silky_whoosh(dur=max(0.75, dur_w * 0.92), amp=amp_w, bright=bright, seed=300 + idx_c))

    # Keep the score continuous across the cut. The fine paper noises begin
    # on the page in the booth and continue over the first frame of the card.
    if tl.get('editRevision') in (8, 9):
        sfx *= .49
        def at(sid):
            return clips[sid]["startFrame"]/30
        add_stereo(sfx,at("S05")-.58,silky_whoosh(1.12,.135,True,805))
        add_stereo(sfx,at("S07")-.78,silky_whoosh(1.32,.155,False,807))
        rng = np.random.default_rng(871)
        for sid,offsets in [('S04b',[1.33,1.75,3.49,4.26,5.04,7.75]),
                            ('S09',[1.05,2.48,3.51,4.64,4.79,4.98,5.24,5.62,5.83,6.03,6.38,6.92,7.27])]:
            for j,sec in enumerate(offsets):
                length = rng.uniform(.068,.19)
                t=np.arange(round(length*SR))/SR
                filt=butter(2,[1250,4800],btype="bandpass",fs=SR)
                dry=filtfilt(*filt,rng.normal(size=t.size))
                env=np.sin(np.pi*t/length)**2*(.83+.17*np.sin(218*t))
                scratch=(.060*dry*env)[:,None]*np.array([[.8,1.]])
                add_stereo(sfx,at(sid)+sec,scratch)
        add_stereo(sfx,at("S11")-.18,silky_whoosh(.55,.043,True,811))
    mixed = bed + sfx

    # 7. Graceful 2.0-second emotional breath right after U12 (as camera glides past S14 glass to starry Blue-Dome Library)
    s_start = int(utts["U12"]["endSample"])
    s_end = min(total_samples, s_start + 2 * SR)
    if tl.get('editRevision') in (8, 9):
        s_start = utts['U12']['startSample'] + utts['U12']['words'][-1]['end']
        s_end = min(s_end,utts['U13']['startSample']-round(.40*SR))
    fade_n = int(0.35 * SR)
    if s_start > fade_n and s_end + fade_n < len(mixed):
        ramp_down = 0.5 * (1.0 + np.cos(np.linspace(0.0, math.pi, fade_n)))
        ramp_up = 0.5 * (1.0 - np.cos(np.linspace(0.0, math.pi, fade_n)))
        mixed[s_start - fade_n:s_start] *= (0.14 + 0.86 * ramp_down)[:, None]
        mixed[s_start:s_end] *= 0.14
        mixed[s_end:s_end + fade_n] *= (0.14 + 0.86 * ramp_up)[:, None]

    # Gentle tail fade-out over the last 1.2s of the film
    tail_n = int(1.2 * SR)
    if total_samples > tail_n:
        tail_ramp = 0.5 * (1.0 + np.cos(np.linspace(0.0, math.pi, tail_n)))
        mixed[total_samples - tail_n:total_samples] *= tail_ramp[:, None]
        mixed[total_samples:] = 0.0

    # Soft peak safety ceiling (-1.5 dBFS)
    peak = float(np.max(np.abs(mixed)))
    if peak > 0.84:
        mixed *= 0.84 / peak

    out_path = ROOT / "assets/audio/bgm_trailer_master.wav"
    sha = write_wav_stereo(out_path, mixed)

    # Update manifests/audio.json BGM entry
    audio_path = ROOT / "manifests/audio.json"
    audio = json.loads(audio_path.read_text(encoding="utf-8"))
    audio["bgm"] = {
        "path": "assets/audio/bgm_trailer_master.wav",
        "gainDb": -13.0,
        "ducking": True,
        "durationSec": round(len(mixed) / SR, 3),
        "sampleRate": SR,
        "channels": 2,
        "codec": "pcm_s16le",
        "silenceSamples": [s_start, s_end],
        "sha256": sha,
    }
    audio_path.write_text(json.dumps(audio, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[TrailerAudio] Built {out_path} ({len(mixed)/SR:.2f}s, silence={s_start/SR:.2f}..{s_end/SR:.2f}s, sha={sha[:16]})", flush=True)


if __name__ == "__main__":
    main()
