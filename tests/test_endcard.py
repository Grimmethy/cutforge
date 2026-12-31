"""Closing card: logo + one line of text at the film's size, held 3-4 s as the last shot.

Uses a generated logo in a temp folder. ffmpeg is never run: the render-path test runs the job inline
and fails before ffmpeg starts.
"""

import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from PIL import Image, ImageDraw

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "server"))

from core import assemble, endcard, timeline  # noqa: E402


class _InlineThread:
    """Stands in for threading.Thread: start() runs the job at once, so no waiting is needed."""

    def __init__(self, target, daemon=None):
        self._target = target

    def start(self):
        self._target()


class EndcardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.logo = os.path.join(self.tmp, "logo.png")
        Image.new("RGB", (400, 200), (20, 40, 90)).save(self.logo)
        self.card = os.path.join(self.tmp, "endcard.png")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def settings(self, text="Screaming Goat Collectibles"):
        return {"logo_path": self.logo, "logo_text": text}

    def timeline_dict(self):
        return {"width": 1080, "height": 1920,
                "shots": [{"id": "a", "image": "x.png", "duration_s": 3.0, "motion": "zoom_in", "overlay": None}]}

    def test_card_matches_film_size_for_both_presets(self):
        for preset in ("reel9x16", "ad16x9"):
            p = timeline.PRESETS[preset]
            out = os.path.join(self.tmp, preset + ".png")
            endcard.make_card(p["width"], p["height"], out, self.settings())
            with Image.open(out) as im:
                self.assertEqual(im.size, (p["width"], p["height"]))

    def test_long_line_is_drawn_smaller_and_fits(self):
        draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        text = "A very long closing line for the card " * 3
        start, max_w = 120, 500
        size, font = endcard.fit_font(draw, text, max_w, start)
        self.assertLess(size, start)
        self.assertLessEqual(draw.textlength(text, font=font), max_w)

    def test_card_is_last_shot_held_3_to_4_seconds(self):
        out = endcard.with_card(self.timeline_dict(), self.card, self.settings())
        self.assertEqual(len(out["shots"]), 2)
        last = out["shots"][-1]
        self.assertEqual(last["image"], self.card)
        self.assertGreaterEqual(last["duration_s"], 3.0)
        self.assertLessEqual(last["duration_s"], 4.0)

    def test_no_logo_setting_gives_no_card(self):
        tl = self.timeline_dict()
        self.assertIs(endcard.with_card(tl, self.card, {"logo_path": "", "logo_text": ""}), tl)
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(endcard.settings_from_env()["logo_path"], "")

    def test_missing_logo_names_the_file(self):
        missing = os.path.join(self.tmp, "no-such-logo.png")
        with self.assertRaises(endcard.EndcardError) as cm:
            endcard.make_card(1080, 1920, self.card, {"logo_path": missing, "logo_text": ""})
        self.assertIn(missing, str(cm.exception))

    def test_render_ends_with_error_naming_missing_logo(self):
        src = os.path.join(self.tmp, "shot.png")
        Image.new("RGB", (1080, 1920), (0, 0, 0)).save(src)
        out_root = os.path.join(self.tmp, "out")
        tl = timeline.normalise({"title": "t", "slug": "film-x", "preset": "reel9x16",
                                 "shots": [{"id": "a", "image": src, "duration_s": 3}]})
        missing = os.path.join(self.tmp, "missing-logo.png")
        with mock.patch.object(assemble, "OUT", out_root), \
                mock.patch.object(assemble.threading, "Thread", _InlineThread), \
                mock.patch.dict(os.environ, {"CUTFORGE_LOGO_PATH": missing}):
            jid = assemble.start(tl, settings={"films_folder": "", "postforge_address": ""})
        job = assemble.job(jid)
        self.assertEqual(job["status"], "error")
        self.assertIn(missing, job["error"])
        self.assertFalse(os.path.exists(os.path.join(out_root, "film-x", "final.mp4")))


if __name__ == "__main__":
    unittest.main()
