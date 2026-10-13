"""CutForge -- Flask backend (STUB).

ffmpeg-only video assembly: stills + timeline + voice + music + SFX -> final.mp4.

This is a scaffold in the house style (compare adforge/scriptforge/characterforge): a thin Flask app that
serves the static web UI in web/, a health route, a config route describing the planned contract, and the
backlog from Docs/BACKLOG.md. The planned /api/* routes return 501 until they are built. Binds 127.0.0.1 only
and is embedded as an <iframe> in the agent-manager dashboard (Forges group).
"""

import os
import re

from flask import Flask, jsonify, send_from_directory

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
WEB_DIR = os.path.join(ROOT, "web")
BACKLOG = os.path.join(ROOT, "Docs", "BACKLOG.md")
PORT = int(os.environ.get("CUTFORGE_PORT", "7434"))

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
    return jsonify({"ok": True, "app": "cutforge", "stub": True})


@app.route("/api/cutforge/config")
def config():
    return jsonify({**INFO, "url": os.environ.get("CUTFORGE_URL", "http://localhost:%d" % PORT), "stub": True})


@app.route("/api/backlog")
def backlog():
    return jsonify(read_backlog())


def _not_built(*_a, **_k):
    return jsonify({"error": "not built yet", "app": "cutforge", "see": "Docs/PRODUCT_SPEC.md"}), 501


app.add_url_rule("/api/assemble", endpoint="r0", view_func=_not_built, methods=["POST"])
app.add_url_rule("/api/job/<job_id>", endpoint="r1", view_func=_not_built, methods=["GET"])
app.add_url_rule("/api/presets", endpoint="r2", view_func=_not_built, methods=["GET"])

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=PORT, threaded=True)
