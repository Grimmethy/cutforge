"""Timeline schema: the one shape CutForge assembles.

    {
      "title": "Enough", "slug": "enough",            # slug names output/<slug>/
      "preset": "ad16x9",                              # see PRESETS (or give width/height/fps)
      "crossfade_s": 0.35,
      "shots": [
        {"id": "d01_bell", "image": "/abs/path.png", "duration_s": 3.0,
         "motion": "zoom_in",                          # zoom_in|zoom_out|pan_left|pan_right|hold
         "overlay": {"text": "DAY 1", "from_s": 0, "to_s": 1.5, "position": "top_left"},   # optional
         "move": {"from": [cx, cy, w], "to": [cx, cy, w]}}   # optional, pixels of the picture; replaces motion
      ]
    }

`audio` (optional) is a list of {"file": "/abs/path.mp3", "start": 0.0, "volume": 1.0} entries; each file must exist and start must be >= 0.

`duration_s` is the time the shot owns on the final timeline: crossfades overlap neighbouring
shots, so the total length is the sum of the durations.
"""

import os
import re

PRESETS = {
    "ad16x9": {"width": 1920, "height": 1080, "fps": 30, "label": "Ad / YouTube 16:9 1920x1080"},
    "reel9x16": {"width": 1080, "height": 1920, "fps": 30, "label": "Reel 9:16 1080x1920"},
    "square": {"width": 1080, "height": 1080, "fps": 30, "label": "Square 1080x1080"},
    "preview": {"width": 960, "height": 540, "fps": 24, "label": "Quick preview 960x540"},
}
PUBLIC_PRESETS = ("ad16x9", "reel9x16", "square")
MOTIONS = ("zoom_in", "zoom_out", "pan_left", "pan_right", "hold")
POSITIONS = ("top_left", "top_center", "bottom_center", "center")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
MAX_SHOTS = 400


class TimelineError(ValueError):
    pass


def normalise(t):
    """Validate a timeline dict and return a cleaned copy (defaults filled). Raises TimelineError."""
    if not isinstance(t, dict):
        raise TimelineError("timeline must be an object")
    slug = str(t.get("slug") or "").strip()
    if not SLUG_RE.match(slug):
        raise TimelineError("slug must be lowercase letters, digits, - or _")
    preset = t.get("preset") or "ad16x9"
    base = dict(PRESETS.get(preset) or {})
    if not base:
        raise TimelineError("unknown preset %r (have: %s)" % (preset, ", ".join(PRESETS)))
    for k in ("width", "height", "fps"):
        if t.get(k):
            try:
                base[k] = int(t[k])
            except (TypeError, ValueError):
                raise TimelineError("%s must be a whole number" % k)
    if not (64 <= base["width"] <= 4096 and 64 <= base["height"] <= 4096 and 1 <= base["fps"] <= 60):
        raise TimelineError("width/height/fps out of range")
    ref = PRESETS[preset]
    if base["width"] != ref["width"] or base["height"] != ref["height"]:
        raise TimelineError("frame size %dx%d does not match preset %s (%dx%d)"
                            % (base["width"], base["height"], preset, ref["width"], ref["height"]))
    base["width"] -= base["width"] % 2
    base["height"] -= base["height"] % 2
    try:
        xf = float(t.get("crossfade_s", 0.35))
    except (TypeError, ValueError):
        raise TimelineError("crossfade_s must be a number")
    shots = t.get("shots")
    if not isinstance(shots, list) or not shots:
        raise TimelineError("shots must be a non-empty list")
    if len(shots) > MAX_SHOTS:
        raise TimelineError("too many shots (max %d)" % MAX_SHOTS)
    out, seen = [], set()
    for i, s in enumerate(shots):
        where = "shot %d" % (i + 1)
        if not isinstance(s, dict):
            raise TimelineError("%s must be an object" % where)
        sid = str(s.get("id") or "s%d" % (i + 1))
        if sid in seen:
            raise TimelineError("%s: duplicate id %r" % (where, sid))
        seen.add(sid)
        img = str(s.get("image") or "")
        if not img.lower().endswith(IMAGE_EXT) or not os.path.isfile(img):
            raise TimelineError("%s (%s): image not found: %s" % (where, sid, img or "(none)"))
        try:
            d = float(s.get("duration_s", 3))
        except (TypeError, ValueError):
            raise TimelineError("%s (%s): duration_s must be a number" % (where, sid))
        if not 0.2 <= d <= 120:
            raise TimelineError("%s (%s): duration_s must be between 0.2 and 120" % (where, sid))
        motion = s.get("motion") or "zoom_in"
        if motion not in MOTIONS:
            raise TimelineError("%s (%s): unknown motion %r (have: %s)" % (where, sid, motion, ", ".join(MOTIONS)))
        move = _move(s.get("move"), img, base, "%s (%s)" % (where, sid))
        ov = s.get("overlay")
        if ov:
            if not isinstance(ov, dict) or not str(ov.get("text") or "").strip():
                raise TimelineError("%s (%s): overlay needs text" % (where, sid))
            pos = ov.get("position") or "top_left"
            if pos not in POSITIONS:
                raise TimelineError("%s (%s): unknown overlay position %r" % (where, sid, pos))
            ov = {"text": str(ov["text"]).strip()[:80], "from_s": float(ov.get("from_s", 0)),
                  "to_s": float(ov.get("to_s", min(d, 1.5))), "position": pos}
        shot = {"id": sid, "image": img, "duration_s": d, "motion": motion, "overlay": ov or None}
        if move:
            shot["move"] = move
        out.append(shot)
    xf = max(0.0, min(xf, min(x["duration_s"] for x in out) / 2.0 - 0.01)) if len(out) > 1 else 0.0
    ai = t.get("ai_pictures", True)
    if not isinstance(ai, bool):
        raise TimelineError("ai_pictures must be true or false")
    return {"title": str(t.get("title") or slug)[:80], "slug": slug, "preset": preset, **base,
            "crossfade_s": round(xf, 3), "shots": out, "audio": _audio(t.get("audio")), "ai_pictures": ai}


def _move(m, image, base, where):
    """Validate an optional {"from": [cx, cy, w], "to": [cx, cy, w]} move (pixels of the picture)."""
    if m is None:
        return None
    if not isinstance(m, dict):
        raise TimelineError("%s: move must be an object with from and to" % where)
    from . import moves
    try:
        pw, ph = moves.picture_size(image)
        frames = [moves.validate_frame(pw, ph, base["width"], base["height"], m.get(k), "move %s" % k)
                  for k in ("from", "to")]
    except ValueError as e:
        raise TimelineError("%s: %s" % (where, e))
    except OSError:
        raise TimelineError("%s: picture could not be read" % where)
    return {"from": list(frames[0]), "to": list(frames[1])}


def _audio(entries):
    """Validate the optional top-level audio list and return cleaned entries. Raises TimelineError."""
    if entries is None:
        return []
    if not isinstance(entries, list):
        raise TimelineError("audio must be a list")
    out = []
    for i, a in enumerate(entries):
        where = "audio %d" % (i + 1)
        if not isinstance(a, dict):
            raise TimelineError("%s must be an object" % where)
        f = str(a.get("file") or "")
        if not os.path.isfile(f):
            raise TimelineError("%s: file not found: %s" % (where, f or "(none)"))
        try:
            start = float(a.get("start", 0))
            volume = float(a.get("volume", 1.0))
        except (TypeError, ValueError):
            raise TimelineError("%s: start and volume must be numbers" % where)
        if start < 0:
            raise TimelineError("%s: start must be >= 0" % where)
        out.append({"file": f, "start": start, "volume": volume})
    return out


def total_duration(tl):
    return round(sum(s["duration_s"] for s in tl["shots"]), 3)
