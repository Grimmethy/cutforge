import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))

from PIL import Image  # noqa: E402

from core import assemble, moves, timeline  # noqa: E402

VW, VH = 270, 480


class MovesTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.pic = os.path.join(self.dir, "pic.png")
        Image.new("RGB", (4000, 1200), (90, 120, 150)).save(self.pic)

    def test_first_and_last_box_match_frames(self):
        a, b = (500, 600, 400), (3500, 600, 400)
        boxes, notes = moves.eased_boxes(4000, 1200, VW, VH, 20, a, b)
        self.assertEqual(len(boxes), 21)
        for box, f in ((boxes[0], a), (boxes[-1], b)):
            h = f[2] * VH / VW
            want = (f[0] - f[2] / 2, f[1] - h / 2, f[0] + f[2] / 2, f[1] + h / 2)
            for g, t in zip(box, want):
                self.assertAlmostEqual(g, t, delta=1e-6)
        self.assertEqual(notes, [])

    def test_frame_partly_outside_is_moved_inside(self):
        a, b = (100, 600, 400), (2000, 600, 400)  # A is 100 px past the left edge
        boxes, notes = moves.eased_boxes(4000, 1200, VW, VH, 10, a, b)
        self.assertTrue(notes)
        self.assertEqual(notes[0][0], 0)
        self.assertAlmostEqual(notes[0][1], 100, delta=1e-6)
        for x0, y0, x1, y1 in boxes:
            self.assertGreaterEqual(x0, -1e-9)
            self.assertGreaterEqual(y0, -1e-9)
            self.assertLessEqual(x1, 4000 + 1e-9)
            self.assertLessEqual(y1, 1200 + 1e-9)
            self.assertAlmostEqual(x1 - x0, 400, delta=1e-6)

    def test_pan_of_3000_px_has_no_jump(self):
        n = 60
        boxes, _ = moves.eased_boxes(4000, 1200, VW, VH, n, (500, 600, 400), (3500, 600, 400))
        centres = [(b[0] + b[2]) / 2 for b in boxes]
        for c0, c1 in zip(centres, centres[1:]):
            self.assertLessEqual(abs(c1 - c0), 1.3 * 3000 / n + 1e-6)

    def test_frame_wider_than_picture_raises(self):
        with self.assertRaises(ValueError) as cm:
            moves.eased_boxes(4000, 1200, VW, VH, 10, (500, 600, 5000), (3500, 600, 400))
        self.assertIn("frame A", str(cm.exception))
        with self.assertRaises(ValueError):
            moves.validate_frame(4000, 1200, VW, VH, (500, 600, 0), "frame A")

    def test_render_move_writes_frames_at_video_size(self):
        out = os.path.join(self.dir, "m")
        moves.render_move(self.pic, out, 5, VW, VH, (500, 600, 400), (3500, 600, 400))
        files = sorted(os.listdir(out))
        self.assertEqual(files, ["%05d.png" % i for i in range(5)])
        with Image.open(os.path.join(out, files[0])) as im:
            self.assertEqual(im.size, (VW, VH))

    def _tl(self, move):
        shots = [{"id": "a", "image": self.pic, "duration_s": 2, "motion": "zoom_in"},
                 {"id": "b", "image": self.pic, "duration_s": 2, "motion": "pan_left"}]
        if move:
            shots[0]["move"] = move
        return timeline.normalise({"slug": "t", "preset": "reel9x16", "shots": shots})

    def test_normalise_keeps_valid_and_rejects_bad_move(self):
        tl = self._tl({"from": [500, 600, 400], "to": [3500, 600, 400]})
        self.assertEqual(tl["shots"][0]["move"], {"from": [500.0, 600.0, 400.0], "to": [3500.0, 600.0, 400.0]})
        self.assertNotIn("move", tl["shots"][1])
        with self.assertRaises(timeline.TimelineError):
            self._tl({"from": [500, 600, 9000], "to": [3500, 600, 400]})
        with self.assertRaises(timeline.TimelineError):
            self._tl({"from": [500, 600, 400]})

    def test_graph_and_command_for_move_shot(self):
        tl = self._tl({"from": [500, 600, 400], "to": [3500, 600, 400]})
        plain = self._tl(None)
        graph = assemble.build_graph(tl)[0].split(";\n")
        self.assertNotIn("zoompan", graph[0])
        self.assertIn("zoompan", graph[1])
        self.assertEqual(graph[1], assemble.build_graph(plain)[0].split(";\n")[1])
        cmd = assemble.build_command(tl, "g.txt", "o.mp4")
        i = cmd.index("-framerate")
        self.assertTrue(cmd[i + 3].endswith("%05d.png"))
        self.assertEqual(cmd[cmd.index("-i", i + 3) + 1], self.pic)


if __name__ == "__main__":
    unittest.main()
