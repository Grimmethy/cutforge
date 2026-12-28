"""CutForge -- Flask backend.

ffmpeg-only video assembly: stills + timeline + voice + music + SFX -> final.mp4.

A thin Flask app in the house style: serves the web UI in web/, takes a timeline JSON (see
server/core/timeline.py), assembles it with ffmpeg (server/core/assemble.py) and serves the MP4. Imports
a timeline from StoryForge over HTTP. Binds 127.0.0.1 only and is embedded as an <iframe> in the
agent-manager dashboard (Forges group).
"""

import json
import os
import re
import shutil
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, jsonify, request, send_file, send_from_directory  # noqa: E402

from core import assemble, timeline  # noqa: E402

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
WEB_DIR = os.path.join(ROOT, "web")
BACKLOG = os.path.join(ROOT, "Docs", "BACKLOG.md")
PORT = int(os.environ.get("CUTFORGE_PORT", "7434"))
STORYFORGE_URL = (os.environ.get("STORYFORGE_URL") or "http://localhost:7437").rstrip("/")

INFO = {
    "tagline": "ffmpeg-only video assembly: stills + timeline + voice + music + SFX -> final.mp4",
    "role": "Turns finished stills and a timeline description into a finished MP4 using `ffmpeg` only (no NLE, no UI editing). First usable ad is a motion montage: per-shot pan/zoom/hold/crossfade plus text overlay, with narration, music and SFX mixed under it. Also the engine for Instagram Reels made from the showcase photos PostForge already posts as stills.",
    "phase": "Phase 2 (AdForge roadmap)",
    "port": 7434,
    "consumes": "PromptForge stills, VoiceForge VO + music + SFX, later VideoForge clips on hero shots",
    "consumed_by": "AdForge (step sequencer), PostForge (Reels)",
    "deps": [
        "ffmpeg on PATH (version check)",
        "Timeline JSON schema (per-shot pan, zoom, hold, crossfade, text overlay)"
    ],
    "risks": [
        "Reels need a publicly reachable video URL; there is no video hosting yet.",
        "Commercial licensing of any music/SFX used (CC0 / ad-cleared only; enforced in VoiceForge's library).",
        "ffmpeg encode on the shared box competes with the pipeline for CPU; run at low priority."
    ],
    "routes": [
        {"method": "GET", "path": "/api/storyforge/stories | story | timeline", "desc": "import a timeline from StoryForge (proxied over HTTP)"},
        {"method": "GET", "path": "/api/outputs", "desc": "finished films; GET /api/output/<slug>/final.mp4 streams one"},
        {
            "method": "POST",
            "path": "/api/assemble",
            "desc": "stills + timeline JSON (+ VO, music, SFX) -> output/<slug>/final.mp4; returns {job_id}"
        },
        {
            "method": "GET",
            "path": "/api/job/<id>",
            "desc": "poll an assemble job"
        },
        {
            "method": "GET",
            "path": "/api/presets",
            "desc": "output presets (ad 16:9, Reel 9:16 1080x1920, square)"
        }
    ]
}

app = Flask(__name__, static_folder=None)


@app.after_request
def _no_frame_block(resp):
    # embedded as an <iframe> in the agent-manager dashboard
    resp.headers.pop("X-Frame-Options", None)
    resp.headers["Cache-Control"] = "no-store"
    return resp


def read_backlog():
    out, section = [], None
    if not os.path.exists(BACKLOG):
        return out
    with open(BACKLOG, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("## "):
                section = {"section": line[3:].strip(), "items": []}
                out.append(section)
            m = re.match(r"\s*- \[( |x)\] (.*)", line)
            if m and section is not None:
                section["items"].append({"done": m.group(1) == "x", "text": m.group(2).strip()})
    return out


@app.route("/")
def index():
    return send_from_directory(WEB_DIR, "index.html")


@app.route("/<path:path>")
def static_files(path):
    if path.startswith("api/"):
        return jsonify({"error": "not found"}), 404
    if os.path.isfile(os.path.join(WEB_DIR, path)):
        return send_from_directory(WEB_DIR, path)
    return send_from_directory(WEB_DIR, "index.html")


@app.route("/api/health")
def health():
    return jsonify({"ok": True, "app": "cutforge", "stub": False})


@app.route("/api/cutforge/config")
def config():
    return jsonify({**INFO, "url": os.environ.get("CUTFORGE_URL", "http://localhost:%d" % PORT), "stub": False})


@app.route("/api/backlog")
def backlog():
    return jsonify(read_backlog())


def _get_json(url, timeout=20):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read())


@app.route("/api/presets")
def presets():
    return jsonify({k: timeline.PRESETS[k] for k in timeline.PUBLIC_PRESETS} | {"_motions": list(timeline.MOTIONS)})


@app.route("/api/assemble", methods=["POST"])
def assemble_route():
    try:
        tl = timeline.normalise(request.get_json(silent=True) or {})
    except timeline.TimelineError as e:
        return jsonify({"error": str(e)}), 400
    if not shutil.which("ffmpeg"):
        return jsonify({"error": "ffmpeg is not installed"}), 503
    return jsonify({"job_id": assemble.start(tl), "duration_s": timeline.total_duration(tl), "shots": len(tl["shots"])})


@app.route("/api/job/<jid>")
def job_get(jid):
    j = assemble.job(jid)
    return (jsonify(j), 200) if j else (jsonify({"error": "unknown job"}), 404)


@app.route("/api/outputs")
def outputs():
    out = []
    if os.path.isdir(assemble.OUT):
        for slug in sorted(os.listdir(assemble.OUT)):
            p = assemble.final_path(slug)
            if timeline.SLUG_RE.match(slug) and os.path.isfile(p):
                out.append({"slug": slug, "bytes": os.path.getsize(p), "mtime": int(os.path.getmtime(p)),
                            "url": "/api/output/%s/final.mp4" % slug})
    return jsonify(out)


@app.route("/api/output/<slug>/final.mp4")
def output_file(slug):
    p = assemble.final_path(slug) if timeline.SLUG_RE.match(slug) else ""
    if not os.path.isfile(p):
        return jsonify({"error": "not found"}), 404
    return send_file(p, mimetype="video/mp4", conditional=True, download_name=slug + ".mp4",
                     as_attachment=request.args.get("download") == "1")


# StoryForge import (sibling, over HTTP only) -------------------------------------------------------

@app.route("/api/storyforge/stories")
def sf_stories():
    try:
        return jsonify(_get_json(STORYFORGE_URL + "/api/stories"))
    except Exception as e:
        return jsonify({"error": "StoryForge is not reachable (%s)" % (e,)}), 502


@app.route("/api/storyforge/story")
def sf_story():
    sid = request.args.get("story") or ""
    if not timeline.SLUG_RE.match(sid):
        return jsonify({"error": "story is required"}), 400
    try:
        return jsonify(_get_json("%s/api/stories/%s" % (STORYFORGE_URL, sid)))
    except Exception as e:
        return jsonify({"error": "StoryForge: %s" % (e,)}), 502


@app.route("/api/storyforge/timeline")
def sf_timeline():
    q = urllib.parse.urlencode({k: v for k, v in request.args.items() if k in ("cast", "include", "preset")})
    sid = request.args.get("story") or ""
    if not timeline.SLUG_RE.match(sid):
        return jsonify({"error": "story is required"}), 400
    try:
        return jsonify(_get_json("%s/api/stories/%s/timeline?%s" % (STORYFORGE_URL, sid, q)))
    except Exception as e:
        return jsonify({"error": "StoryForge: %s" % (e,)}), 502


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=PORT, threaded=True)
