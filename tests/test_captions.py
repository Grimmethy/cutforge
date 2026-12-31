"""Tests for server/core/captions.py and its wiring. No ffmpeg, no network, no model."""

import os
import shutil
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server.core import captions, timeline, assemble  # noqa: E402


def _timeline(tmp, caption=None):
    img = os.path.join(tmp, "a.png")
    with open(img, "wb") as fh:
        fh.write(b"not really a png, only checked for existence")
    t = {"slug": "test-film", "preset": "reel9x16", "shots": [
        {"id": "s1", "image": img, "duration_s": 3.0, "motion": "zoom_in"},
        {"id": "s2", "image": img, "duration_s": 3.0, "motion": "pan_left"}]}
    if caption is not None:
        t["caption"] = caption
    return t


class CaptionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_forty_letter_name_fits_1080_px(self):
        name = "A" * 40
        lines = captions.layout({"name": name}, 1080, 1920, 3.0)
        name_line = [ln for ln in lines if ln["field"] == "name"][0]
        width = captions.text_width(name, name_line["size"])
        self.assertLessEqual(width, 1080)
        self.assertGreaterEqual(name_line["size"], captions.MIN_SIZE)

    def test_disallowed_field_refused_by_name(self):
        with self.assertRaises(captions.CaptionError) as ctx:
            captions.clean_fields({"name": "Lamp", "cost": "12"})
        self.assertIn("cost", str(ctx.exception))
        with self.assertRaises(timeline.TimelineError) as ctx:
            timeline.normalise(_timeline(self.tmp, {"owner": "x"}))
        self.assertIn("owner", str(ctx.exception))

    def test_start_refuses_disallowed_field_before_any_job(self):
        with self.assertRaises(timeline.TimelineError) as ctx:
            assemble.start(timeline.normalise(_timeline(self.tmp, {"trade": "plumbing"})))
        self.assertIn("trade", str(ctx.exception))

    def test_no_caption_leaves_graph_unchanged(self):
        plain = timeline.normalise(_timeline(self.tmp))
        empty = timeline.normalise(_timeline(self.tmp, {}))
        graph_plain, _ = assemble.build_graph(plain)
        graph_empty, _ = assemble.build_graph(empty)
        self.assertEqual(graph_plain, graph_empty)
        self.assertNotIn("fade=t=out", graph_plain.split("fade=t=in")[0])
        self.assertEqual(captions.layout({}, 1080, 1920, 6.0), [])

    def test_caption_graph_adds_filters_only_when_fields_given(self):
        cap = timeline.normalise(_timeline(self.tmp, {"name": "Oak table"}))
        graph, out = assemble.build_graph(cap)
        self.assertEqual(out, "vout")
        self.assertIn("bordercolor=black", graph)

    def test_lines_centred_and_inside_top_band(self):
        fields = {"retail_price": "$250", "name": "Walnut sideboard", "condition": "Good, minor scuffs"}
        lines = captions.layout(fields, 1080, 1920, 6.0)
        self.assertEqual(len(lines), 3)
        for ln in lines:
            self.assertGreaterEqual(ln["y"], int(1920 * captions.SAFE_TOP))
            self.assertLessEqual(ln["y"] + int(ln["size"] * 1.2), int(1920 * captions.BAND_BOTTOM))
        chain = captions.drawtext_chain(lines, 1920, 6.0, "/f.ttf")
        self.assertEqual(chain.count("x=(w-text_w)/2"), 3)

    def test_outline_and_fade_present(self):
        lines = captions.layout({"name": "Lamp"}, 1080, 1920, 6.0)
        chain = captions.drawtext_chain(lines, 1920, 6.0, "/f.ttf")
        self.assertIn("bordercolor=black@0.85", chain)
        self.assertIn("alpha='if(lt(t,", chain)

    def test_layout_is_fast(self):
        start = time.time()
        captions.layout({"retail_price": "$1", "name": "A" * 40, "condition": "C" * 40}, 1080, 1920, 6.0)
        self.assertLess(time.time() - start, 1.0)


if __name__ == "__main__":
    unittest.main()
