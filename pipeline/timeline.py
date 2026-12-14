"""Compile shots on an integer frame grid and speech on the matching sample grid."""

from cards import font_report
from common import (FPS, SR, SPF, build_dir, digest, index, load, probe,
                    samples, save, storyboard, stream)


def timestamp(n):
    secs, ms = divmod(round(n * 1000 / SR), 1000)
    mins, s = divmod(secs, 60)
    h, m = divmod(mins, 60)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def compile_project(root):
    out = build_dir(root)
    board = storyboard(root)
    visual, audio, caps = (load(root/f"manifests/{s}.json") for s in ("visual","audio","captions"))
    assets = index(visual["assets"])
    shots = board["shots"]
    if not index(shots):
        raise ValueError("No shots")
    clips = []
    end = incoming = 0
    for i, shot in enumerate(shots):
        asset = assets[shot["visualId"]].copy()
        if "zoom" in shot:
            asset["zoom"] = shot["zoom"]
        if "speedRamp" in shot:
            asset["speedRamp"] = shot["speedRamp"]
        kind = asset["type"]
        n = round(shot["durationSec"] * FPS)
        transition = shot.get("transitionOut") or {}
        overlap = round(transition.get("durationSec", 0) * FPS)
        if overlap < 0 or incoming + overlap >= n or (overlap and i == len(shots)-1):
            raise ValueError(f"{shot['id']}: invalid overlap or duration")
        if kind in ("video", "still"):
            path = root / asset["path"]
            info = probe(path)
            video = stream(info, "video")
            asset["sha256"] = digest(path)
            if kind == "video":
                trim = asset.get("trimStartSec", 0)
                seconds = float(video.get("duration", info["format"].get("duration", 0)))
                asset["sourceDurationSec"] = seconds - trim
                if trim < 0 or seconds <= trim:
                    raise ValueError(f"{path}: invalid trim")
                if shot.get("engine") == "i2v_hero":
                    asset["stretch"] = max(1., n/FPS/(seconds-trim))
                elif seconds + 1/FPS < trim + n/FPS:
                    raise ValueError(f"{path}: video shorter than requested trim")
            else:
                a,b = asset.get("zoom", [1,1.075])
                if not (1 <= a <= 2 and 1 <= b <= 2):
                    raise ValueError(f"{path}: invalid zoom")
        elif kind not in ("card","data"):
            raise ValueError(f"Unknown asset type: {kind}")
        start = end - incoming
        end = start + n
        if shot.get("overlayBadge"):
            asset["badge"] = dict(text=shot["overlayBadge"], top=shot["id"]=="S03")
        clips.append(dict(id=shot["id"], asset=asset, startFrame=start, endFrame=end,
                          frames=n, overlapFrames=overlap, transition=transition.get("type","fade")))
        incoming = overlap

    by_shot = index(clips)
    rows = audio["utterances"]
    utterances = index(rows)
    if not utterances:
        raise ValueError("No narration. Run tts_sapi.py or supply PCM narration.")
    if "utterances" in board:
        if set(index(board["utterances"])) != set(utterances):
            raise ValueError("Narration IDs changed. Regenerate audio and captions.")
        rows = []
        for request in board["utterances"]:
            item = utterances[request["id"]]
            if any(item.get(k) != request.get(k) for k in ("text","ttsText","subtitleText")):
                raise ValueError(f"{item['id']}: narration changed, regenerate audio")
            timing = ("shotId","offsetSec","startSec","pauseAfterMs")
            rows.append({**{k:v for k,v in item.items() if k not in timing},
                         **{k:request[k] for k in timing if k in request}})
    if caps["timeBase"] != "utterance_samples" or caps["sampleRate"] != SR:
        raise ValueError("Caption time base mismatch")
    cursor = 0
    for row in rows:
        path = root / row["path"]
        n = samples(path)
        if n != row["samples"] or (row.get("sha256") and digest(path) != row["sha256"]):
            raise ValueError(f"Stale audio metadata: {path}")
        if "shotId" in row and "startSec" in row:
            raise ValueError(f"{row['id']}: ambiguous start")
        base = cursor
        if "shotId" in row:
            base = by_shot[row["shotId"]]["startFrame"] * SPF
        elif "startSec" in row:
            base = round(row["startSec"] * SR)
        start = base + round(row.get("offsetSec", 0) * SR)
        row.update(startSample=start, endSample=start+n)
        cursor = start+n+round(row.get("pauseAfterMs",0)*SR/1000)
    rows.sort(key=lambda r:r["startSample"])
    cursor = 0
    for row in rows:
        if row["startSample"] < cursor or row["endSample"] > end*SPF:
            raise ValueError(f"{row['id']}: speech overlaps or exceeds timeline ({row['endSample']/SR:.3f}s)")
        cursor = row["endSample"]

    placed = index(rows)
    cues = []
    for cue in caps["cues"]:
        row = placed[cue["utteranceId"]]
        a,b = cue["startSample"], cue["endSample"]
        if not (0 <= a < b <= row["samples"]) or not cue["text"].strip():
            raise ValueError(f"Invalid cue: {cue}")
        cues.append(dict(utteranceId=row["id"], startSample=row["startSample"]+a,
                         endSample=row["startSample"]+b, text=cue["text"]))
    if {c["utteranceId"] for c in cues} != set(placed):
        raise ValueError("Missing captions")
    lines = []
    cursor = 0
    cues.sort(key=lambda c:c["startSample"])
    # Title art lives inside the frame. The lower matte always carries speech.
    if board.get("revision", 0) in (8, 9):
        for row in rows:
            part = [c for c in cues if c["utteranceId"] == row["id"]]
            if "".join(c["text"] for c in part) != row["text"] or row["text"] != row["spokenText"]:
                raise ValueError(f"{row['id']}: transcript differs from narration")
            if not row.get("words"):
                raise ValueError(f"{row['id']}: missing word timestamps")
    visible = []
    for c in cues:
        a,b = c["startSample"], c["endSample"]
        if a < cursor or timestamp(a) == timestamp(b):
            raise ValueError(f"Overlapping or empty caption: {c}")
        cursor = b
        visible.append(c)
        lines.extend([str(len(visible)), f"{timestamp(a)} --> {timestamp(b)}", c["text"], ""])
    if "S17" in by_shot and not board.get("mottoInCaptionsOnly"):
        s17_utts = [r["id"] for r in rows if r.get("shotId") == "S17"]
        if s17_utts:
            shot = by_shot["S17"]
            shot["asset"]["motto"] = [
                dict(text=c["text"], atSec=c["startSample"]/SR-shot["startFrame"]/FPS)
                for c in cues if c["utteranceId"] == s17_utts[0]]
    music = audio.get("bgm")
    if music:
        stream(probe(root / music["path"]), "audio")
    fonts = font_report()
    timeline = dict(schemaVersion="2.0", fps=FPS, sampleRate=SR, totalFrames=end,
                    totalSamples=end*SPF, durationSec=end/FPS, clips=clips, utterances=rows,
                    captions=visible, allCaptions=cues, bgm=music, fonts=fonts)
    timeline["editRevision"] = board.get("revision")
    save(out/"timeline.json", timeline)
    (out/"captions.srt").write_text("\n".join(lines)+"\n", encoding="utf-8")
    return timeline
