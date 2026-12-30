"""Hand-over settings come from CUTFORGE_FILMS_FOLDER and CUTFORGE_POSTFORGE_ADDRESS when a film finishes.

Stub ffmpeg and a loopback-only fake PostForge; nothing leaves 127.0.0.1.
"""

import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "server"))

from core import assemble  # noqa: E402

ENV_KEYS = ("CUTFORGE_FILMS_FOLDER", "CUTFORGE_POSTFORGE_ADDRESS")


class Loopback:
    """Fake PostForge on 127.0.0.1 with a free port; records each request body."""

    def __init__(self):
        self.requests = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                outer.requests.append({"path": self.path, "body": self.rfile.read(n)})
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.address = "http://127.0.0.1:%d" % self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


class _Proc:
    def __init__(self):
        self.stdout = io.StringIO("")
        self.stderr = io.StringIO("")

    def wait(self):
        return 0


def stub_popen(on_start=None):
    """Stands in for subprocess.Popen: runs on_start (if any), then writes fake bytes to the output path."""
    calls = []

    def popen(cmd, **kwargs):
        calls.append(cmd)
        if on_start:
            on_start()
        with open(cmd[-1], "wb") as fh:
            fh.write(b"fake mp4 bytes")
        return _Proc()

    return popen, calls


def make_timeline(slug="my-film"):
    return {"slug": slug, "width": 320, "height": 240, "fps": 10, "crossfade_s": 0.5,
            "shots": [{"image": "a.png", "duration_s": 1.0, "motion": "zoom_in"},
                      {"image": "b.png", "duration_s": 1.0, "motion": "pan_right"}]}


class HandOverSettingsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cf-handover-settings-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.films = os.path.join(self.tmp, "films")
        os.makedirs(self.films)
        self.pf = Loopback().start()
        self.addCleanup(self.pf.stop)
        out = mock.patch.object(assemble, "OUT", os.path.join(self.tmp, "output"))
        out.start()
        self.addCleanup(out.stop)

    def set_env(self, films=None, address=None):
        """Give the test its own os.environ: CUTFORGE_* keys cleared, then the given values set."""
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        for k in ENV_KEYS:
            os.environ.pop(k, None)
        if films is not None:
            os.environ["CUTFORGE_FILMS_FOLDER"] = films
        if address is not None:
            os.environ["CUTFORGE_POSTFORGE_ADDRESS"] = address

    def run_finish(self, on_start=None):
        """Start a job the way app.py does (no settings argument) and wait for it to finish."""
        popen, _ = stub_popen(on_start)
        with mock.patch.object(assemble.subprocess, "Popen", popen):
            jid = assemble.start(make_timeline(), None)
            deadline = time.time() + 20
            while time.time() < deadline:
                job = assemble.job(jid)
                if job["status"] == "error" or (job["status"] == "done" and job["hand_over"] is not None):
                    return job
                time.sleep(0.02)
        self.fail("job did not finish: %r" % assemble.job(jid))

    def films_listing(self):
        return sorted(os.listdir(self.films))

    def test_env_set_copies_and_announces_once(self):
        self.set_env(films=self.films, address=self.pf.address)
        job = self.run_finish()
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["hand_over"], "sent")
        dest = os.path.join(self.films, "my-film.mp4")
        self.assertEqual(self.films_listing(), ["my-film.mp4"])
        with open(dest, "rb") as fh:
            self.assertEqual(fh.read(), b"fake mp4 bytes")
        self.assertEqual(len(self.pf.requests), 1)
        self.assertEqual(self.pf.requests[0]["path"], "/api/film/hand-over")
        self.assertEqual(json.loads(self.pf.requests[0]["body"].decode("utf-8")),
                         {"path": dest, "ai_label": True})

    def test_env_set_after_start_before_finish_takes_effect(self):
        self.set_env()
        job = self.run_finish(on_start=lambda: os.environ.update(
            CUTFORGE_FILMS_FOLDER=self.films, CUTFORGE_POSTFORGE_ADDRESS=self.pf.address))
        self.assertEqual(job["hand_over"], "sent")
        self.assertEqual(self.films_listing(), ["my-film.mp4"])
        self.assertEqual(len(self.pf.requests), 1)

    def test_env_unset_copies_nothing_sends_nothing_and_records_off(self):
        self.set_env()
        job = self.run_finish()
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["hand_over"], "off")
        self.assertEqual(self.films_listing(), [])
        self.assertEqual(self.pf.requests, [])

    def test_env_empty_means_off(self):
        self.set_env(films="", address="")
        job = self.run_finish()
        self.assertEqual(job["hand_over"], "off")
        self.assertEqual(self.films_listing(), [])
        self.assertEqual(self.pf.requests, [])

    def test_unset_env_gives_empty_strings(self):
        self.set_env()
        self.assertEqual(assemble.hand_over_settings(),
                         {"films_folder": "", "postforge_address": ""})

    def test_empty_env_gives_empty_strings(self):
        self.set_env(films="", address="")
        self.assertEqual(assemble.hand_over_settings(),
                         {"films_folder": "", "postforge_address": ""})

    def test_each_value_under_its_own_key(self):
        self.set_env(films=self.films, address=self.pf.address)
        self.assertEqual(assemble.hand_over_settings(),
                         {"films_folder": self.films, "postforge_address": self.pf.address})

    def test_address_alone_does_not_fill_films(self):
        self.set_env(address=self.pf.address)
        self.assertEqual(assemble.hand_over_settings(),
                         {"films_folder": "", "postforge_address": self.pf.address})

    def test_films_read_at_call_time(self):
        self.set_env(films="/first")
        first = assemble.hand_over_settings()
        os.environ["CUTFORGE_FILMS_FOLDER"] = self.films
        second = assemble.hand_over_settings()
        self.assertEqual(first["films_folder"], "/first")
        self.assertEqual(second["films_folder"], self.films)


if __name__ == "__main__":
    unittest.main()
