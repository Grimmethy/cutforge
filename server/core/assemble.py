"""Timeline -> final.mp4 with ffmpeg only.

One filter graph: every still gets a Ken-Burns move (zoompan on a 1.5x upscale so the move is smooth),
an optional drawtext overlay, then the clips are chained with xfade crossfades, with a fade in from
black at the start and out at the end. Each clip is made `crossfade_s` longer than its slot so the
overlaps cancel out and the film is exactly sum(duration_s) long. No audio yet (-an).
"""

import os
import re
import subprocess
import threading
import time
import uuid

from . import timeline
from .hand_over import hand_over
from . import sound

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get("CUTFORGE_OUT") or os.path.join(ROOT, "output")
FONT = os.environ.get("CUTFORGE_FONT") or "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def hand_over_settings():
    """Hand-over settings from the environment, read when a film finishes; unset or empty means off."""
    return {"films_folder": os.environ.get("CUTFORGE_FILMS_FOLDER") or "",
            "postforge_address": os.environ.get("CUTFORGE_POSTFORGE_ADDRESS") or ""}


def music_settings():
    """Music folder and list file from the environment, read when a film is rendered; either unset means off."""
    folder = os.environ.get("CUTFORGE_MUSIC_DIR") or ""
    list_file = os.environ.get("CUTFORGE_MUSIC_LIST") or ""
    if not (folder and list_file):
        return None
    return {"folder": folder, "list_file": list_file, "ledger": os.path.join(OUT, "music_ledger.json")}


OVERSAMPLE = 1.5
ZOOM = 0.12      # how far a move travels (12 %)

_jobs = {}
_lock = threading.Lock()


def _esc(text):
    """Escape for ffmpeg drawtext text=... inside a single-quoted filter value."""
    return (text.replace("\\", "\\\\").replace("'", "’").replace(":", "\\:").replace("%", "\\%")
            .replace(",", "\\,"))


def _motion(motion, n):
    """zoompan z/x/y expressions for a clip of `n` output frames."""
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if motion == "zoom_in":
        return "1+%g*on/%d" % (ZOOM, n), cx, cy
    if motion == "zoom_out":
        return "%g-%g*on/%d" % (1 + ZOOM, ZOOM, n), cx, cy
    if motion == "pan_right":
        return "%g" % (1 + ZOOM), "(iw-iw/zoom)*on/%d" % n, cy
    if motion == "pan_left":
        return "%g" % (1 + ZOOM), "(iw-iw/zoom)*(1-on/%d)" % n, cy
    return "1", cx, cy


def _overlay_xy(pos, w, h):
    m = int(w * 0.04)
    return {"top_left": (str(m), str(m)), "top_center": ("(w-text_w)/2", str(m)),
            "bottom_center": ("(w-text_w)/2", "h-text_h-%d" % m), "center": ("(w-text_w)/2", "(h-text_h)/2")}[pos]


def build_graph(tl):
    """The ffmpeg -filter_complex script for a normalised timeline, and the final output label."""
    w, h, fps, xf = tl["width"], tl["height"], tl["fps"], tl["crossfade_s"]
    big_w, big_h = int(w * OVERSAMPLE) // 2 * 2, int(h * OVERSAMPLE) // 2 * 2
    n_shots = len(tl["shots"])
    parts, labels = [], []
    for i, s in enumerate(tl["shots"]):
        length = s["duration_s"] + (xf if i < n_shots - 1 else 0.0)
        n = max(2, round(length * fps))
        z, x, y = _motion(s["motion"], n)
        chain = ("[%d:v]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,"
                 "zoompan=z='%s':x='%s':y='%s':d=%d:s=%dx%d:fps=%d,setsar=1" % (i, big_w, big_h, big_w, big_h, z, x, y, n, w, h, fps))
        ov = s.get("overlay")
        if ov:
            ox, oy = _overlay_xy(ov["position"], w, h)
            chain += (",drawtext=fontfile='%s':text='%s':fontsize=%d:fontcolor=white:borderw=%d:bordercolor=black@0.85:"
                      "x=%s:y=%s:enable='between(t,%g,%g)'" % (FONT, _esc(ov["text"]), max(24, h // 14), max(2, h // 270), ox, oy, ov["from_s"], ov["to_s"]))
        chain += ",format=yuv420p[v%d]" % i
        parts.append(chain)
        labels.append("v%d" % i)
    cur, offset = labels[0], 0.0
    for i in range(1, n_shots):
        offset += tl["shots"][i - 1]["duration_s"]
        out = "x%d" % i
        parts.append("[%s][%s]xfade=transition=fade:duration=%g:offset=%.3f[%s]" % (cur, labels[i], xf, offset, out))
        cur = out
    total = timeline.total_duration(tl)
    parts.append("[%s]fade=t=in:st=0:d=0.6,fade=t=out:st=%.3f:d=0.8,format=yuv420p[vout]" % (cur, max(0.0, total - 0.8)))
    return ";\n".join(parts), "vout"


def build_command(tl, graph_path, out_path):
    cmd = ["nice", "-n", "15", "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-progress", "pipe:1", "-nostats"]
    for s in tl["shots"]:
        cmd += ["-i", s["image"]]
    cmd += ["-filter_complex_script", graph_path, "-map", "[vout]", "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-pix_fmt", "yuv420p", "-r", str(tl["fps"]), "-movflags", "+faststart", out_path]
    return cmd


def out_dir(slug):
    return os.path.join(OUT, slug)


def final_path(slug):
    return os.path.join(out_dir(slug), "final.mp4")


def start(tl, settings=None):
    """Assemble `tl` (already normalised) on a background thread; returns the job id.

    `settings` (films_folder, postforge_address, timeout_seconds) drives the hand-over after a
    finished film. None reads CUTFORGE_FILMS_FOLDER and CUTFORGE_POSTFORGE_ADDRESS at finish time;
    unset or empty means nothing is copied or sent.
    """
    jid = uuid.uuid4().hex[:10]
    total = timeline.total_duration(tl)
    job = {"id": jid, "slug": tl["slug"], "status": "running", "progress": 0.0, "duration_s": total, "error": None,
           "started": int(time.time()), "output": None,
           "hand_over": None, "reason": None, "track": None}
    with _lock:
        _jobs[jid] = job

    def go():
        d = out_dir(tl["slug"])
        os.makedirs(d, exist_ok=True)
        graph, _ = build_graph(tl)
        gpath = os.path.join(d, "filtergraph.txt")
        with open(gpath, "w", encoding="utf-8") as fh:
            fh.write(graph)
        tmp = os.path.join(d, "final.partial.mp4")
        tmp_music = os.path.join(d, "final.music.partial.mp4")
        try:
            music = music_settings()
            picked = None
            if music:
                # checked before the picture is rendered, so a refused track stops the render by its name
                wanted = os.path.basename(tl["audio"][0]["file"]) if tl.get("audio") else None
                picked = sound.pick_track(music["folder"], music["list_file"], music["ledger"], wanted)
            p = subprocess.Popen(build_command(tl, gpath, tmp), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            for line in p.stdout:
                m = re.match(r"out_time_us=(\d+)", line)
                if m and total:
                    job["progress"] = round(min(0.99, int(m.group(1)) / 1e6 / total), 3)
            err = p.stderr.read()
            if p.wait() != 0:
                raise RuntimeError(err.strip().splitlines()[-1] if err.strip() else "ffmpeg failed")
            if picked:
                sound.mux(tmp, picked, tmp_music, total)
                os.replace(tmp_music, final_path(tl["slug"]))
                os.remove(tmp)
                sound.record_use(music["ledger"], os.path.basename(picked), jid, int(time.time()))
                job["track"] = os.path.basename(picked)
            else:
                os.replace(tmp, final_path(tl["slug"]))
            with open(os.path.join(d, "timeline.json"), "w", encoding="utf-8") as fh:
                import json
                json.dump(tl, fh, indent=2)
            job.update(status="done", progress=1.0, output=final_path(tl["slug"]))
        except Exception as e:
            job.update(status="error", error=str(e) or e.__class__.__name__)
            for leftover in (tmp, tmp_music):
                if os.path.exists(leftover):
                    os.remove(leftover)
        if job["status"] == "done":
            films_settings = settings if settings is not None else hand_over_settings()
            res = hand_over(final_path(tl["slug"]), tl["slug"], tl, films_settings)
            job.update(hand_over=res["hand_over"], reason=res["reason"])

    threading.Thread(target=go, daemon=True).start()
    return jid


def job(jid):
    return _jobs.get(jid)
