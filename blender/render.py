"""Render editable scenes in Blender 4.5. Keep intermediates in build/."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "build/blender"
SCENES = ROOT / "blender/scenes"
SHOTS = {
    "S01": ("S01_S02", 1, 258), "S02": ("S01_S02", 259, 570),
    "S03": ("S03", 1, 264), "S04b": ("S04b", 1, 291),
    "S05": ("S05", 1, 294), "S07": ("S07_S08", 1, 426),
    "S08": ("S07_S08", 427, 744), "S09": ("S09", 1, 276),
    "S11": ("S11", 1, 282), "DC01": ("DC01", 1, 264),
    "S13": ("S13", 1, 360), "S14": ("S14", 1, 405),
    "S17": ("S17", 1, 258), "S16": ("S16", 1, 306),
    "S18": ("S18", 1, 294),
}
PAGE = {"S04b": (292, 342), "S05": (343, 370)}


def worker():
    import bpy
    cfg = json.loads(sys.argv[-1])
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = cfg["span"]
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1920, 1080, 100
    r.fps, r.fps_base = 30, 1.0
    r.use_freestyle = False
    scene.eevee.taa_render_samples = cfg["samples"]
    if cfg["scene"] == "S01_S02":
        scene.camera = bpy.data.objects["Cinema_Cam_Book_Opening"]
    if cfg["alpha"]:
        page = next(o for o in bpy.data.objects["Manuscript leaf / left"].children if o.type == "MESH")
        for obj in scene.objects:
            if obj.type not in ("EMPTY", "LIGHT", "CAMERA") and obj != page:
                obj.hide_render = True
        r.film_transparent = True
        scene.use_nodes = False
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA" if cfg["alpha"] else "RGB"
    r.filepath = cfg["pattern"]
    bpy.ops.render.render(animation=True)


def render(sid, opts):
    blender = os.environ.get("BLENDER") or shutil.which("blender")
    if not blender:
        raise SystemExit("Set BLENDER to the path to blender.exe or add Blender to PATH.")
    folder = WORK / sid
    folder.mkdir(parents=True, exist_ok=True)
    name, start, stop = SHOTS[sid]
    def frames(scene, a, b, prefix="main", alpha=False):
        cfg = dict(span=[a, b], scene=scene, samples=opts.samples, alpha=alpha,
                   pattern=str(folder / (prefix + "####")))
        subprocess.run([blender, "-b", str(SCENES / (scene + ".blend")), "--disable-autoexec",
                        "--python-exit-code", "1", "-P", str(Path(__file__).resolve()),
                        "--", json.dumps(cfg)], check=True)
        return ["-framerate", "30", "-start_number", str(a), "-i", str(folder / (prefix + "%04d.png"))]
    if opts.frame is not None:
        f = opts.frame
        if sid == "S04b" and 292 <= f <= 342:
            frames("S04b_page", f, f)
        elif start <= f <= stop:
            frames(name, f, f)
        else:
            raise SystemExit("Frame outside shot")
        return
    inputs = frames(name, start, stop)
    count = stop - start + 1
    graph = []
    if sid in PAGE:
        a, b = PAGE[sid]
        inputs += frames("S04b_page", a, b, "page", sid == "S05")
        if sid == "S04b":
            count += b - a + 1
            graph = ["-filter_complex", "[0:v]trim=end_frame=291[x];[1:v]trim=end_frame=51[y];[x][y]concat=n=2:v=1:a=0"]
        else:
            graph = ["-filter_complex", "[0:v][1:v]overlay=eof_action=pass:repeatlast=0"]
    candidate = folder / (sid + ".mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, *graph, "-frames:v", str(count),
                    "-an", "-c:v", "libx264", "-crf", "13", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(candidate)], check=True)
    actual = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
              "-show_entries", "stream=nb_frames", "-of", "csv=p=0", str(candidate)])
    if int(actual) != count:
        raise ValueError("Unexpected frame count")
    if opts.publish:
        candidate.replace(ROOT / "assets/cinema" / candidate.name)
    else:
        print(candidate)


if __name__ == "__main__":
    if "bpy" in sys.modules:
        worker()
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("shots", nargs="+", choices=SHOTS)
        parser.add_argument("--samples", type=int, default=12)
        parser.add_argument("--frame", type=int, help="Render one source frame without compositing")
        parser.add_argument("--publish", action="store_true", help="Replace the matching shot after validation")
        args = parser.parse_args()
        for shot in args.shots:
            render(shot, args)
