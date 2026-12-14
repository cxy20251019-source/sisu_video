"""Shared V2 project paths, timing and media validation."""

import hashlib
import json
import re
import subprocess
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SMOKE = ROOT / "build" / "smoke_test"


def load(path):
    obj = json.loads(path.read_text(encoding="utf-8-sig"))
    if obj.get("schemaVersion") != "2.0":
        raise ValueError(f"{path}: expected schemaVersion 2.0")
    return obj


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


SPEC = load(ROOT / "docs/brief.json")["technicalSpec"]
W, H, FPS = (SPEC["canvas"][key] for key in ("width", "height", "fps"))
SR = SPEC["audio"]["sampleRate"]
SPF = SR // FPS
assert SR % FPS == 0


def build_dir(root):
    return root if root == SMOKE else root / "build"


def storyboard(root):
    path = root / "storyboard.json"
    board = load(path if path.exists() else root / "docs/storyboard.json")
    if "utterances" in board:
        board["utterances"] = normalize_rows(board["utterances"])
    return board


def normalize_rows(rows):
    """Accept the script appendix's original field names and V2 shorthand."""
    result = []
    for row in rows:
        item = row.copy()
        for old, new in (("utterance_id","id"), ("spoken_text","text"),
                         ("subtitle_text","subtitleText"), ("pause_after_ms","pauseAfterMs")):
            if old in item:
                item[new] = item.pop(old)
        result.append(item)
    return result


def index(rows):
    result = {}
    for row in rows:
        key = row["id"]
        if not re.fullmatch(r"[\w.-]+", key) or key in result:
            raise ValueError(f"Invalid or duplicate id: {key}")
        result[key] = row
    return result


def digest(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def run(*args, cwd=None, env=None):
    p = subprocess.run(args, capture_output=True, cwd=cwd, env=env)
    log = p.stderr.decode("utf-8", errors="replace")
    if p.returncode:
        raise RuntimeError(f"{args[0]} failed ({p.returncode})\n{log[-3000:]}")
    return p.stdout.decode("utf-8-sig", errors="replace"), log


def ff(*args, cwd=None, verbose=False):
    return run("ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel",
               "info" if verbose else "error", "-filter_threads", "4",
               "-filter_complex_threads", "4", *args, cwd=cwd)[1]


def probe(path):
    if not path.is_file():
        raise FileNotFoundError(path)
    output, _ = run("ffprobe", "-v", "error", "-show_streams", "-show_format",
                    "-of", "json", path)
    return json.loads(output)


def stream(info, kind):
    for s in info["streams"]:
        if s["codec_type"] == kind:
            return s
    raise ValueError(f"{info['format']['filename']}: no {kind} stream")


def samples(path):
    with wave.open(str(path), "rb") as f:
        if (f.getframerate(), f.getnchannels(), f.getsampwidth()) != (SR, 2, 2):
            raise ValueError(f"{path}: expected 48 kHz stereo 16-bit WAV")
        n = f.getnframes()
        if n <= 0 or len(f.readframes(n)) != n * 4:
            raise ValueError(f"{path}: empty or truncated WAV")
        return n
