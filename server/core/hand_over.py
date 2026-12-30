"""Hand a finished film to PostForge's films list.

The film is copied into the films folder shared with PostForge (via a .part file that is then
replaced into place), and PostForge is told about it with one POST. hand_over never raises: every
problem comes back as {"hand_over": "failed", "reason": ...} so the caller can record it.
"""

import json
import os
import shutil
import urllib.error
import urllib.request

DEFAULT_TIMEOUT_SECONDS = 30


def _ai_label(timeline):
    """False only when the timeline explicitly says ai_pictures is false; otherwise True."""
    if isinstance(timeline, dict) and timeline.get("ai_pictures") is False:
        return False
    return True


def hand_over(film_path, slug, timeline, settings):
    """Copy the film into the films folder and announce it to PostForge.

    Returns {"hand_over": "off"|"sent"|"failed", "reason": str}. Never raises.
    """
    try:
        settings = settings or {}
        films_folder = settings.get("films_folder") or ""
        address = settings.get("postforge_address") or ""
        if not films_folder or not address:
            return {"hand_over": "off", "reason": "no films folder or PostForge address configured"}
        timeout = settings.get("timeout_seconds") or DEFAULT_TIMEOUT_SECONDS

        dest = f"{films_folder}/{slug}.mp4"
        part = dest + ".part"
        try:
            shutil.copyfile(film_path, part)
            os.replace(part, dest)
        except OSError as e:
            return {"hand_over": "failed", "reason": f"copy to films folder failed: {e}"}

        ai_label = _ai_label(timeline)
        body = json.dumps({"path": dest, "ai_label": ai_label}).encode("utf-8")
        req = urllib.request.Request(
            address.rstrip("/") + "/api/film/hand-over",
            data=body,
            method="POST",
            headers={"Content-Type": "application/json", "X-PostForge": "1"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", None) or resp.getcode()
        except urllib.error.HTTPError as e:
            return {"hand_over": "failed", "reason": f"PostForge answered HTTP {e.code}"}
        except (urllib.error.URLError, OSError) as e:
            return {"hand_over": "failed", "reason": f"could not reach PostForge: {e}"}

        if not (200 <= int(status) < 300):
            return {"hand_over": "failed", "reason": f"PostForge answered HTTP {status}"}
        return {"hand_over": "sent", "reason": "ok"}
    except Exception as e:  # the contract: never raise
        return {"hand_over": "failed", "reason": f"unexpected error: {e}"}
