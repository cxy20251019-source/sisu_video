"""Sample-accurate narration assembly, optional music and two-pass EBU R128 normalization."""

import json
import re
import wave

from common import SR, SPEC, build_dir, ff, samples

TARGET = SPEC["audio"]["targetLufs"]
PEAK = SPEC["audio"]["truePeakMaxDb"] - 0.6  # allow headroom for AAC encoding
NORM = f"loudnorm=I={TARGET}:TP={PEAK}:LRA=11"


def measure(path):
    log = ff("-i", path, "-vn", "-af", NORM + ":print_format=json",
             "-f", "null", "-", verbose=True)
    stats = json.loads(re.findall(r'\{\s*"input_i"[^}]*\}', log)[-1])
    if stats["input_i"] == "-inf":
        raise ValueError("Silent audio")
    return stats


def mix(root, timeline):
    out = build_dir(root)
    voice = out/"narration.wav"
    total = timeline["totalSamples"]
    with wave.open(str(voice), "wb") as f:
        f.setparams((2,2,SR,0,"NONE","not compressed"))
        for row in timeline["utterances"]:
            f.writeframesraw(bytes((row["startSample"]-f.tell())*4))
            with wave.open(str(root/row["path"]), "rb") as source:
                f.writeframesraw(source.readframes(row["samples"]))
        f.writeframesraw(bytes((total-f.tell())*4))
    music = timeline["bgm"]
    source = voice
    if music:
        source = out/"mix.wav"
        graph = (f"[1:a]aresample={SR},aformat=channel_layouts=stereo,atrim=end_sample={total},"
                 f"asetpts=N/SR/TB,volume={float(music.get('gainDb',-18))}dB[bed];")
        if music.get("ducking", True):
            graph += ("[0:a]asplit=2[vo][key];[bed][key]sidechaincompress=threshold=0.025:"
                      "ratio=6:attack=12:release=320[duck];[vo][duck]")
        else:
            graph += "[0:a][bed]"
        graph += "amix=inputs=2:duration=first:normalize=0[mix]"
        ff("-i", voice, "-stream_loop", "-1", "-i", root/music["path"],
           "-filter_complex", graph, "-map", "[mix]", "-c:a", "pcm_f32le", source)
    m = measure(source)
    filt = (f"{NORM}:measured_I={m['input_i']}:measured_LRA={m['input_lra']}:"
            f"measured_TP={m['input_tp']}:measured_thresh={m['input_thresh']}:"
            f"offset={m['target_offset']}:linear=false,alimiter=limit=0.77:level=false:attack=3:release=50,"
            f"aresample={SR},apad,atrim=end_sample={total}")
    result = out/"master.wav"
    ff("-i", source, "-af", filt, "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", result)
    if samples(result) != total:
        raise ValueError("Mix sample count mismatch")
    return result
