import os
import shutil
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ["CUTFORGE_OUT"] = tempfile.mkdtemp(prefix="cf-out-")

from PIL import Image  # noqa: E402

import app as forge  # noqa: E402
from core import assemble, timeline  # noqa: E402


def make_images(n, size=(320, 180)):
    d = tempfile.mkdtemp(prefix="cf-img-")
    paths = []
    for i in range(n):
        p = os.path.join(d, "s%d.png" % i)
        Image.new("RGB", size, (40 * i % 255, 90, 160)).save(p)
        paths.append(p)
    return paths


def tl_for(paths, **kw):
    return {"slug": "t", "preset": "preview", "crossfade_s": 0.3,
            "shots": [{"id": "s%d" % i, "image": p, "duration_s": 1.0} for i, p in enumerate(paths)], **kw}


class TimelineTests(unittest.TestCase):
    def test_defaults_and_total(self):
        tl = timeline.normalise(tl_for(make_images(3)))
        self.assertEqual(timeline.total_duration(tl), 3.0)
        self.assertEqual((tl["width"], tl["height"]), (960, 540))
        self.assertEqual(tl["shots"][0]["motion"], "zoom_in")

    def test_rejects_bad_timelines(self):
        imgs = make_images(2)
        for bad in (tl_for([]), tl_for(imgs, slug="Bad Slug"), tl_for(imgs, preset="nope"),
                    tl_for(["/nope/missing.png"]), tl_for(imgs, shots=[{"id": "a", "image": imgs[0], "duration_s": "x"}]),
                    tl_for(imgs, shots=[{"id": "a", "image": imgs[0], "motion": "spin"}]),
                    tl_for(imgs, shots=[{"id": "a", "image": imgs[0]}, {"id": "a", "image": imgs[1]}]),
                    tl_for(imgs, shots=[{"id": "a", "image": imgs[0], "overlay": {"text": " "}}])):
            with self.assertRaises(timeline.TimelineError):
                timeline.normalise(bad)

    def test_crossfade_is_clamped_to_half_the_shortest_shot(self):
        tl = timeline.normalise(tl_for(make_images(2), crossfade_s=5))
        self.assertLess(tl["crossfade_s"], 0.5)


class GraphTests(unittest.TestCase):
    def test_graph_chains_every_shot_and_escapes_overlay_text(self):
        t = tl_for(make_images(3))
        t["shots"][1]["overlay"] = {"text": "DAY 2: it's 50%, ok"}
        graph, out = assemble.build_graph(timeline.normalise(t))
        self.assertEqual(out, "vout")
        self.assertEqual(graph.count("zoompan"), 3)
        self.assertEqual(graph.count("xfade"), 2)
        self.assertIn("xfade=transition=fade:duration=0.3:offset=1.000", graph)
        self.assertIn("xfade=transition=fade:duration=0.3:offset=2.000", graph)
        self.assertIn("DAY 2\\: it’s 50\\%\\, ok", graph)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class EndToEndTests(unittest.TestCase):
    def test_assemble_makes_a_film_of_the_summed_length(self):
        c = forge.app.test_client()
        t = tl_for(make_images(3))
        t["shots"][0]["overlay"] = {"text": "DAY 1"}
        t["shots"][1]["motion"] = "pan_left"
        r = c.post("/api/assemble", json=t)
        self.assertEqual(r.status_code, 200, r.get_json())
        jid = r.get_json()["job_id"]
        for _ in range(120):
            j = c.get("/api/job/" + jid).get_json()
            if j["status"] != "running":
                break
            time.sleep(0.5)
        self.assertEqual(j["status"], "done", j.get("error"))
        mp4 = c.get("/api/output/t/final.mp4")
        self.assertEqual(mp4.status_code, 200)
        self.assertGreater(len(mp4.data), 1000)
        import subprocess
        dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", assemble.final_path("t")]))
        self.assertAlmostEqual(dur, 3.0, delta=0.15)
        self.assertEqual([o["slug"] for o in c.get("/api/outputs").get_json()], ["t"])


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.c = forge.app.test_client()

    def test_health_config_backlog_index(self):
        self.assertEqual(self.c.get("/api/health").get_json()["app"], "cutforge")
        self.assertFalse(self.c.get("/api/cutforge/config").get_json()["stub"])
        self.assertTrue({s["section"] for s in self.c.get("/api/backlog").get_json()})
        self.assertEqual(self.c.get("/").status_code, 200)

    def test_bad_requests_are_json_errors(self):
        r = self.c.post("/api/assemble", json={"slug": "x"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("shots", r.get_json()["error"])
        self.assertEqual(self.c.get("/api/job/nope").status_code, 404)
        self.assertEqual(self.c.get("/api/output/..%2Fx/final.mp4").status_code, 404)
        self.assertEqual(self.c.get("/api/nope").status_code, 404)
        self.assertEqual(self.c.get("/api/presets").get_json()["ad16x9"]["width"], 1920)


if __name__ == "__main__":
    unittest.main()
