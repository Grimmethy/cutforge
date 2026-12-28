"""Timeline schema, presets, and validator tests. Run: pytest tests/test_timeline.py

unittest-style so the repo's unittest convention holds; pytest collects these classes as-is.
"""

import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "server"))

import app as cutforge_app  # noqa: E402
from core import assemble, timeline  # noqa: E402


class _Files(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.img = os.path.join(cls.tmp, "still.png")
        cls.audio = os.path.join(cls.tmp, "music.mp3")
        for p in (cls.img, cls.audio):
            with open(p, "wb") as f:
                f.write(b"x")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def make(self, **kw):
        t = {"slug": "test-film",
             "shots": [{"id": "a", "image": self.img, "duration_s": 3},
                       {"id": "b", "image": self.img, "duration_s": 3}]}
        t.update(kw)
        return t


class ValidatorTests(_Files):
    def test_valid_timeline_passes(self):
        out = timeline.normalise(self.make())
        self.assertEqual((out["width"], out["height"]), (1920, 1080))
        self.assertEqual(out["audio"], [])

    def test_malformed_shot_duration_raises(self):
        bad = self.make(shots=[{"id": "a", "image": self.img, "duration_s": "abc"}])
        with self.assertRaises(timeline.TimelineError):
            timeline.normalise(bad)

    def test_unknown_motion_raises(self):
        bad = self.make(shots=[{"id": "a", "image": self.img, "motion": "spin"}])
        with self.assertRaises(timeline.TimelineError):
            timeline.normalise(bad)

    def test_frame_size_mismatch_raises(self):
        with self.assertRaises(timeline.TimelineError):
            timeline.normalise(self.make(preset="ad16x9", width=1080, height=1920))

    def test_matching_frame_size_accepted(self):
        out = timeline.normalise(self.make(preset="reel9x16", width=1080, height=1920))
        self.assertEqual((out["width"], out["height"]), (1080, 1920))

    def test_malformed_audio_raises(self):
        for audio in ([{"file": "/nonexistent/x.mp3"}],
                      [{"file": self.audio, "start": -1}],
                      [{"file": self.audio, "start": "soon"}],
                      "music"):
            with self.subTest(audio=audio):
                with self.assertRaises(timeline.TimelineError):
                    timeline.normalise(self.make(audio=audio))

    def test_valid_audio_kept(self):
        out = timeline.normalise(self.make(audio=[{"file": self.audio, "start": 1.5}]))
        self.assertEqual(out["audio"], [{"file": self.audio, "start": 1.5, "volume": 1.0}])


class ApiTests(_Files):
    def setUp(self):
        self.c = cutforge_app.app.test_client()

    def test_malformed_shot_returns_400_and_no_job(self):
        with mock.patch.object(assemble, "start") as start:
            bad = self.make(shots=[{"id": "a", "image": self.img, "duration_s": "abc"}])
            r = self.c.post("/api/assemble", json=bad)
        self.assertEqual(r.status_code, 400)
        start.assert_not_called()

    def test_frame_mismatch_returns_400_and_no_job(self):
        with mock.patch.object(assemble, "start") as start:
            r = self.c.post("/api/assemble", json=self.make(preset="square", width=1920, height=1080))
        self.assertEqual(r.status_code, 400)
        start.assert_not_called()

    def test_malformed_audio_returns_400_and_no_job(self):
        with mock.patch.object(assemble, "start") as start:
            r = self.c.post("/api/assemble", json=self.make(audio=[{"file": "/nonexistent/x.mp3"}]))
        self.assertEqual(r.status_code, 400)
        start.assert_not_called()

    def test_presets_lists_exactly_three(self):
        data = self.c.get("/api/presets").get_json()
        self.assertEqual(set(data) - {"_motions"}, {"ad16x9", "reel9x16", "square"})
        self.assertEqual((data["ad16x9"]["width"], data["ad16x9"]["height"]), (1920, 1080))
        self.assertEqual((data["reel9x16"]["width"], data["reel9x16"]["height"]), (1080, 1920))
        self.assertEqual((data["square"]["width"], data["square"]["height"]), (1080, 1080))


if __name__ == "__main__":
    unittest.main()
