"""Music for a finished film: command, refusal, rotation, and the silent default.

Temp folders only; the render step is stubbed. The real-ffmpeg test is skipped when ffmpeg is absent.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "server"))

from core import assemble, sound  # noqa: E402

ENV_KEYS = ("CUTFORGE_MUSIC_DIR", "CUTFORGE_MUSIC_LIST")


class Sync:
    """Stand-in for threading.Thread that runs the target at once."""

    def __init__(self, target=None, daemon=None):
        self.target = target

    def start(self):
        self.target()


class FakeFfmpeg:
    """Stand-in for the render process: creates its output file and exits 0."""

    def __init__(self, cmd, **kw):
        open(cmd[-1], "wb").close()
        self.stdout = []
        self.stderr = mock.Mock(read=lambda: "")

    def wait(self):
        return 0


def make_tl(slug, audio=None):
    return {"title": slug, "slug": slug, "width": 270, "height": 480, "fps": 10, "crossfade_s": 0.5,
            "shots": [{"image": "a.png", "duration_s": 3.0, "motion": "hold"}], "audio": audio or []}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.music = os.path.join(self.tmp, "music")
        os.makedirs(self.music)
        self.list_file = os.path.join(self.tmp, "list.json")
        self.ledger = os.path.join(self.tmp, "ledger.json")
        self.saved = {k: os.environ.pop(k, None) for k in ENV_KEYS}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        for k, v in self.saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v

    def add_tracks(self, entries):
        for name in entries:
            open(os.path.join(self.music, name), "wb").close()
        with open(self.list_file, "w") as fh:
            json.dump(entries, fh)


GOOD = {"source": "original tune", "commercial_use_allowed": True}


class CommandTests(unittest.TestCase):
    def test_copies_picture_fades_and_trims(self):
        cmd = sound.build_mux_command("f.mp4", "t.mp3", "o.mp4", 30.0)
        self.assertEqual(cmd[cmd.index("-c:v") + 1], "copy")
        self.assertEqual(cmd[cmd.index("-t") + 1], "30")
        self.assertIn("afade=t=out:st=28:d=2", cmd[cmd.index("-filter_complex") + 1])

    def test_short_film_fades_from_zero(self):
        cmd = sound.build_mux_command("f.mp4", "t.mp3", "o.mp4", 1.5)
        self.assertIn("afade=t=out:st=0:d=2", cmd[cmd.index("-filter_complex") + 1])
        self.assertEqual(cmd[cmd.index("-t") + 1], "1.5")


class RefusalTests(Base):
    def test_unlisted_and_ineligible_tracks_refused_with_name(self):
        self.add_tracks({"ok.mp3": GOOD,
                         "nosrc.mp3": {"source": "", "commercial_use_allowed": True},
                         "nocom.mp3": {"source": "x", "commercial_use_allowed": False}})
        open(os.path.join(self.music, "stray.mp3"), "wb").close()
        for name in ("stray.mp3", "nosrc.mp3", "nocom.mp3"):
            with self.assertRaises(sound.TrackRefused) as cm:
                sound.pick_track(self.music, self.list_file, self.ledger, name)
            self.assertIn(name, str(cm.exception))

    def test_unlisted_files_never_picked(self):
        self.add_tracks({"ok.mp3": GOOD})
        open(os.path.join(self.music, "stray.mp3"), "wb").close()
        for _ in range(3):
            p = sound.pick_track(self.music, self.list_file, self.ledger)
            self.assertEqual(os.path.basename(p), "ok.mp3")

    def test_job_error_carries_track_name_and_no_film(self):
        self.add_tracks({"ok.mp3": GOOD})
        os.environ["CUTFORGE_MUSIC_DIR"] = self.music
        os.environ["CUTFORGE_MUSIC_LIST"] = self.list_file
        out = os.path.join(self.tmp, "out")
        tl = make_tl("film1", [{"file": "/somewhere/unlisted_tune.mp3", "start": 0, "volume": 1}])
        with mock.patch.object(assemble, "OUT", out), mock.patch.object(assemble.threading, "Thread", Sync), \
                mock.patch.object(assemble.subprocess, "Popen", FakeFfmpeg):
            jid = assemble.start(tl, {"films_folder": "", "postforge_address": ""})
        job = assemble.job(jid)
        self.assertEqual(job["status"], "error")
        self.assertIn("unlisted_tune.mp3", job["error"])
        self.assertFalse(os.path.exists(os.path.join(out, "film1", "final.mp4")))


class RotationTests(Base):
    def test_longest_ago_first_and_never_twice_in_a_row(self):
        self.add_tracks({"a.mp3": GOOD, "b.mp3": GOOD, "c.mp3": GOOD})
        picks = []
        for i in range(7):
            picks.append(os.path.basename(sound.pick_track(self.music, self.list_file, self.ledger)))
            sound.record_use(self.ledger, picks[-1], "film%d" % i, 1000 + i)
        self.assertEqual(picks, ["a.mp3", "b.mp3", "c.mp3", "a.mp3", "b.mp3", "c.mp3", "a.mp3"])
        for x, y in zip(picks, picks[1:]):
            self.assertNotEqual(x, y)

    def test_two_tracks_alternate(self):
        self.add_tracks({"a.mp3": GOOD, "b.mp3": GOOD})
        picks = []
        for i in range(7):
            picks.append(os.path.basename(sound.pick_track(self.music, self.list_file, self.ledger)))
            sound.record_use(self.ledger, picks[-1], "f%d" % i, i)
        for x, y in zip(picks, picks[1:]):
            self.assertNotEqual(x, y)


class SilentTests(Base):
    def test_command_keeps_no_audio(self):
        cmd = assemble.build_command(make_tl("s"), "g.txt", "o.mp4")
        self.assertIn("-an", cmd)
        # argv captured from build_command before music existed
        self.assertEqual(cmd, ["nice", "-n", "15", "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-progress",
                               "pipe:1", "-nostats", "-i", "a.png", "-filter_complex_script", "g.txt", "-map", "[vout]",
                               "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
                               "-r", "10", "-movflags", "+faststart", "o.mp4"])

    def test_music_unset_leaves_job_silent(self):
        out = os.path.join(self.tmp, "out")
        with mock.patch.object(assemble, "OUT", out), mock.patch.object(assemble.threading, "Thread", Sync), \
                mock.patch.object(assemble.subprocess, "Popen", FakeFfmpeg), \
                mock.patch.object(assemble, "hand_over", return_value={"hand_over": None, "reason": None}), \
                mock.patch.object(sound, "mux") as mux:
            jid = assemble.start(make_tl("silent"), {"films_folder": "", "postforge_address": ""})
        job = assemble.job(jid)
        self.assertEqual(job["status"], "done")
        self.assertIsNone(job["track"])
        mux.assert_not_called()
        self.assertTrue(os.path.exists(os.path.join(out, "silent", "final.mp4")))

    def test_music_on_records_track_and_use(self):
        self.add_tracks({"a.mp3": GOOD})
        os.environ["CUTFORGE_MUSIC_DIR"] = self.music
        os.environ["CUTFORGE_MUSIC_LIST"] = self.list_file
        out = os.path.join(self.tmp, "out")

        def fake_mux(film, track, dest, length):
            self.assertEqual(length, 3.0)
            open(dest, "wb").close()

        with mock.patch.object(assemble, "OUT", out), mock.patch.object(assemble.threading, "Thread", Sync), \
                mock.patch.object(assemble.subprocess, "Popen", FakeFfmpeg), \
                mock.patch.object(assemble, "hand_over", return_value={"hand_over": None, "reason": None}), \
                mock.patch.object(sound, "mux", side_effect=fake_mux):
            jid = assemble.start(make_tl("scored"), {"films_folder": "", "postforge_address": ""})
        job = assemble.job(jid)
        self.assertEqual(job["status"], "done", job["error"])
        self.assertEqual(job["track"], "a.mp3")
        self.assertEqual(sound.read_ledger(os.path.join(out, "music_ledger.json"))[0]["track"], "a.mp3")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg not installed")
class RealMuxTests(Base):
    def probe(self, path, kind):
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", kind, "-show_entries", "stream=duration",
                            "-of", "csv=p=0", path], capture_output=True, text=True, check=True)
        return float(r.stdout.strip().splitlines()[0])

    def test_film_and_sound_same_length(self):
        film = os.path.join(self.tmp, "film.mp4")
        tone = os.path.join(self.tmp, "tone.wav")
        out = os.path.join(self.tmp, "out.mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black:s=64x64:r=10:d=3",
                        "-pix_fmt", "yuv420p", film], check=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=d=10", tone], check=True)
        sound.mux(film, tone, out, 3.0)
        self.assertAlmostEqual(self.probe(out, "v:0"), self.probe(out, "a:0"), delta=0.15)


if __name__ == "__main__":
    unittest.main()
