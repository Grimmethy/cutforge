"""Music for a finished film: pick a licensed track, fade it out over the last 2 s, join it to the picture.

The picture stream is copied, never encoded again. Tracks come from one folder; a JSON list file says where
each came from and whether commercial use is allowed:

    {"tune_1.mp3": {"source": "original, computed 2026-12-26", "commercial_use_allowed": true}, ...}

A small ledger (JSON list of {track, film_id, at}) records each use so the track used longest ago comes next.
Nothing here runs at import time.
"""

import json
import os
import subprocess

FADE_S = 2


class TrackRefused(ValueError):
    """A track is not usable; the message carries the track name."""


def load_list(list_file):
    """Eligible entries only: {name: entry} with a non-empty source and commercial_use_allowed true."""
    try:
        with open(list_file, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as e:
        raise TrackRefused("music list file unreadable: %s (%s)" % (list_file, e))
    if not isinstance(data, dict):
        raise TrackRefused("music list file is not an object: %s" % list_file)
    ok = {}
    for name, entry in data.items():
        if (isinstance(entry, dict) and str(entry.get("source") or "").strip()
                and entry.get("commercial_use_allowed") is True):
            ok[name] = entry
    return ok


def read_ledger(ledger_path):
    try:
        with open(ledger_path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return []
    return data if isinstance(data, list) else []


def record_use(ledger_path, track, film_id, now):
    """Append one use. The only writer of the ledger."""
    rows = read_ledger(ledger_path)
    rows.append({"track": track, "film_id": film_id, "at": now})
    d = os.path.dirname(ledger_path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = ledger_path + ".partial"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=2)
    os.replace(tmp, ledger_path)


def pick_track(folder, list_file, ledger_path, requested=None):
    """Path of the track to use. `requested` is a track file name; it must be an eligible listed entry.

    Without `requested`, the eligible listed track present in `folder` that was used longest ago wins
    (never used first, ties by name). Files in the folder that are not listed are never picked.
    """
    eligible = load_list(list_file)
    if requested is not None:
        name = os.path.basename(str(requested))
        if name not in eligible:
            raise TrackRefused("track not in list: %s" % name)
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            raise TrackRefused("track file missing: %s" % name)
        return path
    present = sorted(n for n in eligible if os.path.isfile(os.path.join(folder, n)))
    if not present:
        raise TrackRefused("no usable track for list file %s" % list_file)
    last = {}
    for i, row in enumerate(read_ledger(ledger_path)):
        if isinstance(row, dict):
            last[row.get("track")] = i
    best = min(present, key=lambda n: (last.get(n, -1), n))
    return os.path.join(folder, best)


def build_mux_command(film, track, out, length_s):
    """ffmpeg argv: copy the picture, cut the track to `length_s`, fade it out over the last 2 s."""
    fade_start = max(0, length_s - FADE_S)
    graph = "[1:a]apad,afade=t=out:st=%g:d=%d[a]" % (fade_start, FADE_S)
    return ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", film, "-i", track,
            "-filter_complex", graph, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac",
            "-t", "%g" % length_s, "-movflags", "+faststart", out]


def mux(film, track, out, length_s):
    p = subprocess.run(build_mux_command(film, track, out, length_s), capture_output=True, text=True)
    if p.returncode != 0:
        lines = (p.stderr or "").strip().splitlines()
        raise RuntimeError(lines[-1] if lines else "ffmpeg mux failed")
