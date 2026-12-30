"""Assembler hand-over tests: a stub ffmpeg and a fake PostForge on 127.0.0.1 only."""

import io
import json
import os
import shutil
import socket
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


class FakePostForge:
    """HTTP server on 127.0.0.1 with a free port; records every request it receives."""

    def __init__(self):
        self.requests = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n)
                headers = {k.lower(): v for k, v in self.headers.items()}
                outer.requests.append({"path": self.path, "headers": headers, "body": body})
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


def closed_loopback_address():
    """A 127.0.0.1 address with nothing listening on it (the port was bound, then closed)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return "http://127.0.0.1:%d" % port


class _Proc:
    def __init__(self, rc):
        self.rc = rc
        self.stdout = io.StringIO("")
        self.stderr = io.StringIO("" if rc == 0 else "stub ffmpeg failure")

    def wait(self):
        return self.rc


class StubFfmpeg:
    """Stands in for subprocess.Popen: writes fake bytes to the output path ffmpeg was given."""

    def __init__(self, rc=0):
        self.rc = rc
        self.calls = []

    def __call__(self, cmd, **kwargs):
        self.calls.append(cmd)
        if self.rc == 0:
            with open(cmd[-1], "wb") as fh:
                fh.write(b"fake mp4 bytes")
        return _Proc(self.rc)


def make_timeline(slug="my-film", ai_pictures=None):
    tl = {"slug": slug, "width": 320, "height": 240, "fps": 10, "crossfade_s": 0.5,
          "shots": [{"image": "a.png", "duration_s": 1.0, "motion": "zoom_in"},
                    {"image": "b.png", "duration_s": 1.0, "motion": "pan_right"}]}
    if ai_pictures is not None:
        tl["ai_pictures"] = ai_pictures
    return tl


class AssembleHandOverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cf-assemble-handover-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.films = os.path.join(self.tmp, "films")
        os.makedirs(self.films)
        self.pf = FakePostForge().start()
        self.addCleanup(self.pf.stop)
        out_patch = mock.patch.object(assemble, "OUT", os.path.join(self.tmp, "output"))
        out_patch.start()
        self.addCleanup(out_patch.stop)
        self.settings = {"films_folder": self.films, "postforge_address": self.pf.address}

    def run_job(self, tl, settings, rc=0):
        stub = StubFfmpeg(rc)
        with mock.patch.object(assemble.subprocess, "Popen", stub):
            jid = assemble.start(tl, settings)
            job = self.wait_for(jid)
        return job, stub

    def wait_for(self, jid, limit=20):
        deadline = time.time() + limit
        while time.time() < deadline:
            job = assemble.job(jid)
            if job["status"] == "error" or (job["status"] == "done" and job["hand_over"] is not None):
                return job
            time.sleep(0.02)
        self.fail("job did not finish: %r" % assemble.job(jid))

    def films_listing(self):
        return sorted(os.listdir(self.films))

    def test_all_addresses_used_are_loopback(self):
        self.assertTrue(self.pf.address.startswith("http://127.0.0.1:"))
        self.assertTrue(closed_loopback_address().startswith("http://127.0.0.1:"))

    def test_finished_film_is_copied_and_announced_once(self):
        job, stub = self.run_job(make_timeline(), self.settings)
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["hand_over"], "sent")
        self.assertEqual(len(stub.calls), 1)
        dest = os.path.join(self.films, "my-film.mp4")
        with open(dest, "rb") as fh:
            self.assertEqual(fh.read(), b"fake mp4 bytes")
        self.assertTrue(os.path.isfile(job["output"]))
        self.assertEqual(len(self.pf.requests), 1)
        req = self.pf.requests[0]
        self.assertEqual(req["path"], "/api/film/hand-over")
        self.assertEqual(json.loads(req["body"].decode("utf-8")), {"path": dest, "ai_label": True})
        self.assertEqual(req["headers"]["content-type"], "application/json")
        self.assertEqual(req["headers"]["x-postforge"], "1")

    def test_ai_pictures_false_sends_ai_label_false(self):
        job, _ = self.run_job(make_timeline(ai_pictures=False), self.settings)
        self.assertEqual(job["hand_over"], "sent")
        body = json.loads(self.pf.requests[0]["body"].decode("utf-8"))
        self.assertFalse(body["ai_label"])

    def test_closed_port_leaves_film_finished_and_records_failure(self):
        settings = {"films_folder": self.films, "postforge_address": closed_loopback_address()}
        job, _ = self.run_job(make_timeline(), settings)
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["hand_over"], "failed")
        self.assertTrue(job["reason"])
        self.assertTrue(os.path.isfile(job["output"]))
        self.assertEqual(self.pf.requests, [])

    def test_no_settings_copies_nothing_and_sends_nothing(self):
        job, _ = self.run_job(make_timeline(), None)
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["hand_over"], "off")
        self.assertEqual(self.films_listing(), [])
        self.assertEqual(self.pf.requests, [])

    def test_failed_assembly_sends_nothing(self):
        job, _ = self.run_job(make_timeline(), self.settings, rc=1)
        self.assertEqual(job["status"], "error")
        self.assertIsNone(job["hand_over"])
        self.assertEqual(self.films_listing(), [])
        self.assertEqual(self.pf.requests, [])

    def test_reassembling_same_slug_sends_again_and_replaces_file(self):
        self.run_job(make_timeline(), self.settings)
        job, _ = self.run_job(make_timeline(), self.settings)
        self.assertEqual(job["hand_over"], "sent")
        self.assertEqual(len(self.pf.requests), 2)
        paths = {json.loads(r["body"].decode("utf-8"))["path"] for r in self.pf.requests}
        self.assertEqual(paths, {os.path.join(self.films, "my-film.mp4")})
        self.assertEqual(self.films_listing(), ["my-film.mp4"])


if __name__ == "__main__":
    unittest.main()
