"""Compile a V2 storyboard, cache individual shots, mix, subtitle, encode and verify."""

import argparse
import hashlib
import json
import math
import re
import shutil
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from cards import PALETTE, font_report, render_card, face
from common import (ROOT, SMOKE, FPS, H, W, SR, SPEC, build_dir, digest, ff, probe,
                    run, save, stream)
from sound import measure, mix
from timeline import compile_project

SIZE = f"{W}x{H}"
FILL = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1"
ENC = ["-an", "-c:v", "libx264", "-threads", "6", "-preset", "fast", "-crf", "14",
       "-pix_fmt", "yuv420p", "-r", str(FPS)]


def version():
    return run("ffmpeg", "-version")[0].splitlines()[0]


OCCLUSION_WIPES = {
    "book_wipe",
    "page_wipe",
    "pillar_wipe",
    "ribbon_wipe",
    "glass_pillar_wipe",
    "cloud_wipe",
}


def speed_ramp_pts_expr(ramp_kind: str | None, src_dur: float, dst_dur: float, stretch: float) -> str:
    """Zero-jitter pure temporal Speed-Ramp (non-linear S-curve acceleration/deceleration on native 3D frames)."""
    if not ramp_kind or src_dur <= 0.1 or dst_dur <= 0.1:
        return f"settb=AVTB,setpts=(PTS-STARTPTS)*{stretch:.12f}"
    # Normalize input timestamp t_in = (PTS - STARTPTS)*TB into p in [0, 1] across src_dur
    p = f"clip(((PTS-STARTPTS)*TB)/{src_dur:.6f},0,1)"
    if ramp_kind == "ease_in":
        # Starts calm (~0.85x), cruises naturally, then accelerates smoothly (~2.4x) along 3D trajectory into the cut!
        out_t = f"({dst_dur:.6f}*(1.20*{p}-0.20*pow({p},4)))"
    elif ramp_kind == "ease_out":
        # Catches incoming momentum (~2.0x) and gracefully decelerates into calm documentary contemplation (~0.88x)!
        q = f"(1-{p})"
        out_t = f"({dst_dur:.6f}*(1-(1.16*{q}-0.16*pow({q},4))))"
    else:
        return f"settb=AVTB,setpts=(PTS-STARTPTS)*{stretch:.12f}"
    return f"settb=AVTB,setpts='({out_t})/TB'"


def cache_key(clip, encoder, incoming_tr=None):
    asset = clip["asset"]
    state = dict(asset=asset, frames=clip["frames"], canvas=SPEC["canvas"], encoder=encoder,
                 speedRamp=asset.get("speedRamp"), renderer=digest(Path(__file__)))
    if asset["type"] in ("card", "data") or "badge" in asset or "motto" in asset:
        state.update(palette=PALETTE, fonts=font_report(), cards=digest(Path(__file__).with_name("cards.py")))
    return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()


def valid_clip(path, frames):
    try:
        v = stream(probe(path), "video")
        return (int(v["nb_frames"]) == frames and Fraction(v["avg_frame_rate"]) == FPS and
                v["width"] == W and v["height"] == H and v["pix_fmt"] == "yuv420p")
    except (OSError, RuntimeError, KeyError, ValueError):
        return False


def overlay_layers(asset):
    if "badge" in asset:
        badge = asset["badge"]
        top = badge["top"]
        # Tuck editorial badges cleanly inside the 2.13:1 cinema window (y=90..990).
        yield (badge["text"], (112, 146) if top else (W - 102, H - 134),
               "lm" if top else "rm", 34 if top else 26, .48, False)
    for i,line in enumerate(asset.get("motto", [])):
        # Place motto cleanly in the open sunrise sky above the SISU Blue-Dome Library (inside y=90..990 window).
        yield (line["text"], (W//2, 198 + i*104), "mm", 68, line["atSec"], True)


def title_image(text, xy, anchor, size, motto):
    font = face("serif" if motto or size>32 else "sans", size, 620 if motto else 450)
    mask = Image.new("L",(W,H))
    ImageDraw.Draw(mask).text(xy,text,font=font,anchor=anchor,fill=255)
    shade = Image.new("RGBA",(W,H),(6,12,24,0))
    shadow = mask.filter(ImageFilter.MaxFilter(9 if motto else 5)).filter(ImageFilter.GaussianBlur(14 if motto else 7))
    shade.putalpha(shadow.point(lambda n: int(n*(.82 if motto else .68))))
    ImageDraw.Draw(shade).text(xy,text,font=font,anchor=anchor,
                               fill="#f8f4ea" if motto else "#e8eef5",
                               stroke_width=0)
    return shade


def render_shot(root, clip, encoder, incoming_tr=None):
    cache = build_dir(root)/"cache"
    cache.mkdir(exist_ok=True)
    path = cache / (cache_key(clip, encoder, incoming_tr)+".mp4")
    n = clip["frames"]
    if path.exists() and valid_clip(path, n):
        return path, True
    asset = clip["asset"]
    kind = asset["type"]
    outgoing_tr = clip.get("transition") if clip.get("overlapFrames") else None
    with TemporaryDirectory(dir=cache) as temp:
        work = Path(temp)
        tmp = work/"shot.mp4"
        if kind == "still":
            # Only reached when neither an external clip nor a GPU take exists.
            inputs = ["-loop","1","-framerate",str(FPS),"-i",root/asset["path"]]
            filt = FILL.replace(":force_original", ":flags=lanczos:force_original")
        elif kind == "video":
            inputs = ["-ss", str(asset.get("trimStartSec",0)), "-i", root/asset["path"]]
            stretch = float(asset.get("stretch",1))
            src_dur = float(asset.get("sourceDurationSec", n / FPS))
            pts_f = speed_ramp_pts_expr(asset.get("speedRamp"), src_dur, n / FPS, stretch)
            filt = f"{pts_f},fps={FPS},{FILL},tpad=stop_mode=clone:stop={n}"
        elif kind == "card":
            render_card(asset).save(work/"card.png")
            inputs = ["-loop", "1", "-framerate", str(FPS), "-i", work/"card.png"]
            filt = "setsar=1"
        else:
            # Compress only the changing part of the count-up and hold its last frame.
            last = round((n-1)/1.65)
            for i in range(last+1):
                render_card(asset, i/max(1,last)/1.65 if i < last else 1).save(
                    work/f"frame{i:05}.png", compress_level=1)
            inputs = ["-framerate", str(FPS), "-i", work/"frame%05d.png"]
            filt = f"setsar=1,tpad=stop_mode=clone:stop={n}"
        layers = list(overlay_layers(asset))
        if layers:
            graph = [f"[0:v]{filt}[base0]"]
            for i,(text,xy,anchor,size,start,motto) in enumerate(layers,1):
                image = work/f"overlay{i}.png"
                title_image(text,xy,anchor,size,motto).save(image)
                inputs.extend(["-loop","1","-framerate",str(FPS),"-i",image])
                graph.append(f"[{i}:v]format=rgba,fade=in:st={start:.6f}:d=0.78:alpha=1,"
                             f"fade=out:st={n/FPS-.84:.6f}:d=0.54:alpha=1[title{i}]")
                graph.append(f"[base{i-1}][title{i}]overlay=shortest=1[base{i}]")
            ff(*inputs,"-filter_complex",";".join(graph),"-map",f"[base{len(layers)}]",
               "-frames:v",str(n),*ENC,tmp)
        else:
            ff(*inputs, "-vf", filt, "-frames:v", str(n), *ENC, tmp)
        if not valid_clip(tmp,n):
            raise ValueError(f"Invalid intermediate: {clip['id']}")
        tmp.replace(path)
    return path, False


CINEMA_TRANSITIONS = {
    "gold_bloom":  ("fadeslow", "gold_bloom"),
    "blue_bloom":  ("fadeslow", "blue_bloom"),
    "dawn_bloom":  ("fadeslow", "dawn_bloom"),
    "focus_glide": ("hblur",    None),
    "zoom_glide":  ("zoomin",   "blue_bloom"),
    "zoom_gold":   ("zoomin",   "gold_bloom"),
    "fadeslow":    ("fadeslow", None),
    "fade":        ("fadeslow", None),
    "dissolve":    ("fadeslow", None),
    "hblur":       ("hblur",    None),
    "zoomin":      ("zoomin",   None),
    "fadewhite":   ("fadeslow", "dawn_bloom"),
}


def generate_optical_bloom_png(kind: str, path: Path) -> None:
    """Create a silky 1920x1080 RGBA anamorphic lens-bloom & bokeh light-leak overlay."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (xx - W * 0.5) / (W * 0.5)
    ny = (yy - H * 0.5) / (H * 0.5)

    if kind == "gold_bloom":
        # Warm golden-hour Makoto Shinkai anamorphic streak + soft amber sunlit halo
        core = np.exp(-((nx - 0.12) ** 2 * 1.4 + (ny + 0.08) ** 2 * 2.2))
        streak = np.exp(-(ny ** 2 * 14.0 + nx ** 2 * 0.45)) * 0.65
        bokeh1 = np.exp(-((nx + 0.42) ** 2 * 7.5 + (ny - 0.18) ** 2 * 7.5)) * 0.42
        bokeh2 = np.exp(-((nx - 0.52) ** 2 * 9.0 + (ny + 0.24) ** 2 * 9.0)) * 0.36
        glow = np.clip(core * 0.72 + streak + bokeh1 + bokeh2, 0.0, 1.0)
        rgb = np.array([255.0, 224.0, 152.0], dtype=np.float32)
        max_a = 0.44
    elif kind == "blue_bloom":
        # Serene SISU cerulean-cyan starlight anamorphic flare
        core = np.exp(-((nx + 0.08) ** 2 * 1.3 + ny ** 2 * 2.0))
        streak = np.exp(-(ny ** 2 * 16.0 + nx ** 2 * 0.40)) * 0.72
        bokeh1 = np.exp(-((nx - 0.38) ** 2 * 7.0 + (ny + 0.14) ** 2 * 7.0)) * 0.38
        bokeh2 = np.exp(-((nx + 0.46) ** 2 * 8.5 + (ny - 0.22) ** 2 * 8.5)) * 0.34
        glow = np.clip(core * 0.68 + streak + bokeh1 + bokeh2, 0.0, 1.0)
        rgb = np.array([142.0, 214.0, 255.0], dtype=np.float32)
        max_a = 0.40
    else:
        # dawn_bloom: Luminous soft rose-gold sunrise mist veil (never harsh solid #FFFFFF)
        core = np.exp(-(nx ** 2 * 0.85 + (ny + 0.05) ** 2 * 1.25))
        streak = np.exp(-(ny ** 2 * 10.0 + nx ** 2 * 0.30)) * 0.55
        glow = np.clip(core * 0.82 + streak, 0.0, 1.0)
        rgb = np.array([255.0, 242.0, 216.0], dtype=np.float32)
        max_a = 0.50

    rgba = np.zeros((H, W, 4), dtype=np.uint8)
    # Soft white-hot center tint blending smoothly into warm/cool hue
    hot = np.clip(glow ** 2.2, 0.0, 1.0)[:, :, None]
    col = rgb[None, None, :] * (1.0 - 0.35 * hot) + 255.0 * (0.35 * hot)
    rgba[..., :3] = np.uint8(np.clip(col, 0, 255))
    rgba[..., 3] = np.uint8(np.clip(glow * max_a * 255.0, 0, 255))
    Image.fromarray(rgba, mode="RGBA").save(path, compress_level=2)


def encode(out, timeline, paths, wav, target):
    inputs, graph = [], []
    for i, path in enumerate(paths):
        inputs.extend(["-threads", "2", "-i", path])
        graph.append(f"[{i}:v]format=yuv444p,settb=1/{FPS},setpts=N[v{i}]")
    next_in = len(paths)
    head = "v0"
    bloom_events = []
    tr_root = out / "transitions_3d"
    for i, prev in enumerate(timeline["clips"][:-1], 1):
        n = prev["overlapFrames"]
        if n:
            raw_tr = prev["transition"]
            if not re.fullmatch("[a-z0-9_]+", raw_tr):
                raise ValueError(f"Invalid transition: {raw_tr}")
            start_f = timeline["clips"][i]["startFrame"]
            if raw_tr in OCCLUSION_WIPES:
                tdir = tr_root / raw_tr
                if not (tdir / "fg_001.png").is_file() or not (tdir / "mask_001.png").is_file():
                    raise FileNotFoundError(f"Missing 3D occlusion transition pack: {tdir}")
                mk_idx = next_in
                fg_idx = next_in + 1
                next_in += 2
                inputs.extend(["-framerate", str(FPS), "-i", str(tdir / "mask_%03d.png")])
                inputs.extend(["-framerate", str(FPS), "-i", str(tdir / "fg_%03d.png")])
                # Exact integer-frame split + RGB full-range maskedmerge behind passing 3D foreground + RGBA overlay!
                graph.append(f"[{head}]split=2[ha{i}][hb{i}]")
                graph.append(f"[ha{i}]trim=start_frame=0:end_frame={start_f},setpts=PTS-STARTPTS[apre{i}]")
                graph.append(f"[hb{i}]trim=start_frame={start_f}:end_frame={start_f + n},setpts=PTS-STARTPTS,format=gbrp[aov{i}]")
                graph.append(f"[v{i}]split=2[va{i}][vb{i}]")
                graph.append(f"[va{i}]trim=start_frame=0:end_frame={n},setpts=PTS-STARTPTS,format=gbrp[bov{i}]")
                graph.append(f"[vb{i}]trim=start_frame={n},setpts=PTS-STARTPTS[bpost{i}]")
                # Scale 30-frame 3D wipe sequence smoothly to exact `n` overlap frames so full sweep completes cleanly!
                ratio = n / 30.0
                graph.append(f"[{mk_idx}:v]setpts=PTS*{ratio:.6f},fps={FPS},trim=start_frame=0:end_frame={n},setpts=PTS-STARTPTS,format=gray,scale={W}:{H},format=gbrp[mk{i}]")
                graph.append(f"[{fg_idx}:v]setpts=PTS*{ratio:.6f},fps={FPS},trim=start_frame=0:end_frame={n},setpts=PTS-STARTPTS,format=rgba,scale={W}:{H}[fg{i}]")
                graph.append(f"[aov{i}][bov{i}][mk{i}]maskedmerge,format=yuv444p[mm{i}]")
                graph.append(f"[mm{i}][fg{i}]overlay=format=yuv444:shortest=1[ov{i}]")
                graph.append(f"[apre{i}][ov{i}][bpost{i}]concat=n=3:v=1:a=0,settb=1/{FPS},setpts=N[j{i}]")
                head = f"j{i}"
                continue
            xf_name, bloom_kind = CINEMA_TRANSITIONS.get(raw_tr, (raw_tr, None))
            dur = n / FPS
            offset = start_f / FPS
            op = f"xfade=transition={xf_name}:duration={dur:.9f}:offset={offset:.9f}"
            if bloom_kind:
                bloom_events.append((bloom_kind, offset, dur))
        else:
            op = "concat=n=2:v=1:a=0"
        graph.append(f"[{head}][v{i}]{op},settb=1/{FPS},setpts=N[j{i}]")
        head = f"j{i}"

    # Attach silky C-compiled anamorphic optical bloom overlays synced to non-occlusion bloom transitions
    bloom_dir = target.parent / "blooms"
    bloom_dir.mkdir(exist_ok=True)
    bloom_pngs = {}
    if bloom_events:
        for b_idx, (b_kind, b_off, b_dur) in enumerate(bloom_events):
            if b_kind not in bloom_pngs:
                bp = bloom_dir / f"{b_kind}.png"
                generate_optical_bloom_png(b_kind, bp)
                bloom_pngs[b_kind] = bp
            in_i = next_in
            next_in += 1
            inputs.extend(["-loop", "1", "-framerate", str(FPS), "-t", f"{b_dur:.6f}", "-i", bloom_pngs[b_kind]])
            d_in = b_dur * 0.46
            d_out = b_dur - d_in
            t_end = b_off + b_dur
            graph.append(
                f"[{in_i}:v]format=rgba,fade=in:st=0:d={d_in:.6f}:alpha=1,"
                f"fade=out:st={d_in:.6f}:d={d_out:.6f}:alpha=1,"
                f"setpts=PTS+{b_off:.6f}/TB[bl{b_idx}]"
            )
            nxt = f"bm{b_idx}"
            graph.append(
                f"[{head}][bl{b_idx}]overlay=eof_action=pass:shortest=0:"
                f"enable='between(t,{b_off:.6f},{t_end:.6f})'[{nxt}]"
            )
            head = nxt
    audio_idx = next_in

    font = timeline["fonts"]["sans"]["family"]
    font_path = Path(timeline["fonts"]["sans"]["path"])
    fonts_dir = target.parent / "fonts"
    fonts_dir.mkdir()
    shutil.copyfile(font_path, fonts_dir / font_path.name)
    font_option = fonts_dir.relative_to(out).as_posix()
    style = (f"FontName={font},FontSize=15,PrimaryColour=&H00F5F6F8,OutlineColour=&H99040810,"
             "BackColour=&H99040810,Outline=0.6,Shadow=0.6,Spacing=1.2,Alignment=2,"
             "MarginV=8,MarginL=24,MarginR=24")
    # Theatrical 2.13:1 widescreen matte letterbox bars (90px top/bottom) with clean cinema subtitles in the lower matte.
    letterbox = "drawbox=x=0:y=0:w=1920:h=90:color=black@1:t=fill,drawbox=x=0:y=990:w=1920:h=90:color=black@1:t=fill"
    # Keep libass paths relative, avoiding filter-graph escaping of Windows drive letters.
    graph.append(f"[{head}]{letterbox},subtitles=filename=captions.srt:fontsdir={font_option}:"
                 f"force_style='{style}',format=yuv420p[v]")
    # Size the final VBV to the locked delivery ceiling. Leave room for AAC,
    # container overhead and a full four-second encoder buffer.
    capacity = SPEC["delivery"]["maxFileSizeMb"] * 8_000_000
    vbv = int((capacity * .975 - 192_000 * timeline["durationSec"]) / (timeline["durationSec"] + 4))
    log = ff(*inputs, "-i", wav, "-filter_complex", ";".join(graph), "-map", "[v]",
             "-map", f"{audio_idx}:a", "-c:v", "libx264", "-threads", "8",
             "-preset", "fast", "-crf", "14", "-maxrate", str(vbv), "-bufsize", str(vbv * 4),
             "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", str(SR),
             "-ac", "2", "-movflags", "+faststart", target, cwd=out, verbose=True)
    selections = list(dict.fromkeys(line.split("fontselect: ")[-1] for line in log.splitlines()
                                    if "fontselect: " in line))
    (out/"encode.log").write_text(log, encoding="utf-8")
    return selections


def verify(path, timeline, fonts):
    info = probe(path)
    v,a = (stream(info,k) for k in ("video","audio"))
    fmt = info["format"]
    delivery = SPEC["delivery"]
    seconds = float(fmt["duration"])
    diff = abs(float(v["duration"]) - float(a["duration"]))
    size = path.stat().st_size
    measured = measure(path)
    lufs,peak = float(measured["input_i"]),float(measured["input_tp"])
    checks = dict(
        assetsPresent=True, mp4="mp4" in fmt["format_name"].split(","),
        videoCodec=v["codec_name"]=="h264", pixelFormat=v["pix_fmt"]=="yuv420p",
        resolution=(v["width"],v["height"])==(W,H),
        frameRate=Fraction(v["avg_frame_rate"])==Fraction(v["r_frame_rate"])==FPS,
        frameCount=int(v["nb_frames"])==timeline["totalFrames"],
        audioCodec=a["codec_name"]=="aac", stereo48k=int(a["sample_rate"])==SR and a["channels"]==2,
        sync=diff<=1/FPS and abs(float(a["start_time"])-float(v["start_time"]))<=1/FPS,
        fileSize=size<=delivery["maxFileSizeMb"]*1_000_000,
        duration=delivery["minDurationSec"]<=seconds<=delivery["maxDurationSec"],
        loudness=abs(lufs-SPEC["audio"]["targetLufs"])<=1,
        truePeak=peak<=SPEC["audio"]["truePeakMaxDb"],
        subtitleFont=bool(fonts) and all("failed" not in f.lower() for f in fonts))
    metrics = dict(durationSec=seconds, videoSec=float(v["duration"]), audioSec=float(a["duration"]),
                   avDeltaSec=diff, frames=int(v["nb_frames"]), fps=v["avg_frame_rate"],
                   resolution=[v["width"],v["height"]], pixelFormat=v["pix_fmt"], videoCodec=v["codec_name"],
                   audioCodec=a["codec_name"], sampleRate=int(a["sample_rate"]), channels=a["channels"],
                   bitRate=int(fmt["bit_rate"]), sizeBytes=size, integratedLufs=lufs, truePeakDbtp=peak)
    return checks,metrics


def render(root=ROOT, compile_only=False):
    out = build_dir(root)
    dest = out/"smoke_preview.mp4" if root==SMOKE else root/"outputs/final.mp4"
    report = dict(schemaVersion="2.0", status="FAILED", passed=False, stage="preflight",
                  output=str(dest), checks={"assetsPresent":False})
    try:
        timeline = compile_project(root)
        report.update(checks=dict(assetsPresent=True),fonts=timeline["fonts"])
        if compile_only:
            print(out/"timeline.json")
            return timeline
        limits = SPEC["delivery"]
        if not limits["minDurationSec"] <= timeline["durationSec"] <= limits["maxDurationSec"]:
            report["checks"]["duration"] = False
            raise ValueError(f"Timeline outside delivery duration range: {timeline['durationSec']} s")
        report["stage"] = "audio"
        wav = mix(root, timeline)
        report["stage"] = "shots"
        encoder = version()
        results = []
        clips_list = timeline["clips"]
        for idx_c, clip in enumerate(clips_list):
            inc_tr = clips_list[idx_c - 1]["transition"] if (idx_c > 0 and clips_list[idx_c - 1]["overlapFrames"]) else None
            path, hit = render_shot(root, clip, encoder, incoming_tr=inc_tr)
            results.append(dict(id=clip["id"], cacheHit=hit, path=str(path)))
            print(clip["id"], "cached" if hit else "rendered", flush=True)
        report.update(shots=results, ffmpeg=encoder, stage="encode")
        with TemporaryDirectory(dir=out) as tmp:
            candidate = Path(tmp)/"candidate.mp4"
            fonts = encode(out,timeline,[r["path"] for r in results],wav,candidate)
            report.update(stage="qa", subtitleFontSelections=fonts)
            checks,metrics = verify(candidate,timeline,fonts)
            report.update(checks=checks,metrics=metrics)
            if not all(checks.values()):
                raise ValueError(f"QA failed: {[k for k,v in checks.items() if not v]}")
            dest.parent.mkdir(exist_ok=True)
            candidate.replace(dest)
            shutil.copyfile(out/"captions.srt",dest.with_name("captions.srt"))
        report.update(stage="complete", status="PASS", passed=True)
        print(dest,metrics)
        return report
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        if not compile_only or "error" in report:
            save(out/"qa_report.json", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compile-only", action="store_true", help="Check all inputs and write the timeline and SRT")
    render(ROOT, parser.parse_args().compile_only)
