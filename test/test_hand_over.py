import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))

from core import hand_over as ho  # noqa: E402


class FakeResponse:
    def __init__(self, status=200):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeUrlopen:
    """Stands in for urllib.request.urlopen; records every call, never opens a socket."""

    def __init__(self, result=None, error=None):
        self.result = result or FakeResponse(200)
        self.error = error
        self.calls = []

    def __call__(self, req, timeout=None):
        self.calls.append((req, timeout))
        if self.error is not None:
            raise self.error
        return self.result


class HandOverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cf-handover-")
        self.films = os.path.join(self.tmp, "films")
        os.makedirs(self.films)
        self.src = os.path.join(self.tmp, "final.mp4")
        with open(self.src, "wb") as f:
            f.write(b"fake mp4 bytes")
        self.settings = {"films_folder": self.films, "postforge_address": "http://pf.local:8000"}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_with(self, fake, timeline=None, settings=None):
        with mock.patch.object(ho.urllib.request, "urlopen", fake):
            return ho.hand_over(self.src, "my-film", timeline, settings or self.settings)

    def sent_body(self, fake):
        req, _ = fake.calls[0]
        return json.loads(req.data.decode("utf-8"))

    # ai_label rule
    def test_ai_pictures_false_gives_ai_label_false(self):
        fake = FakeUrlopen()
        self.run_with(fake, timeline={"ai_pictures": False})
        self.assertFalse(self.sent_body(fake)["ai_label"])

    def test_missing_timeline_key_or_true_gives_ai_label_true(self):
        for tl in (None, {}, {"ai_pictures": True}):
            with self.subTest(timeline=tl):
                fake = FakeUrlopen()
                self.run_with(fake, timeline=tl)
                self.assertTrue(self.sent_body(fake)["ai_label"])

    # off: no folder or no address
    def test_no_films_folder_is_off_and_touches_nothing(self):
        fake = FakeUrlopen()
        before = set(os.listdir(self.films))
        result = self.run_with(fake, settings={"postforge_address": "http://pf.local"})
        self.assertEqual(result["hand_over"], "off")
        self.assertTrue(result["reason"])
        self.assertEqual(fake.calls, [])
        self.assertEqual(set(os.listdir(self.films)), before)

    def test_no_address_is_off_and_touches_nothing(self):
        fake = FakeUrlopen()
        before = set(os.listdir(self.films))
        result = self.run_with(fake, settings={"films_folder": self.films, "postforge_address": ""})
        self.assertEqual(result["hand_over"], "off")
        self.assertEqual(fake.calls, [])
        self.assertEqual(set(os.listdir(self.films)), before)

    # sent: copy, POST body, headers
    def test_2xx_reply_is_sent_with_expected_body_and_headers(self):
        fake = FakeUrlopen(FakeResponse(200))
        result = self.run_with(fake, timeline={"ai_pictures": False}, settings=dict(self.settings, timeout_seconds=5))
        self.assertEqual(result, {"hand_over": "sent", "reason": "ok"})

        req, timeout = fake.calls[0]
        self.assertEqual(req.full_url, "http://pf.local:8000/api/film/hand-over")
        self.assertEqual(timeout, 5)
        self.assertEqual(self.sent_body(fake), {"path": f"{self.films}/my-film.mp4", "ai_label": False})
        headers = {k.lower(): v for k, v in req.headers.items()}
        self.assertEqual(headers["content-type"], "application/json")
        self.assertEqual(headers["x-postforge"], "1")

    def test_film_is_copied_into_folder_without_part_file_left(self):
        fake = FakeUrlopen()
        self.run_with(fake)
        dest = os.path.join(self.films, "my-film.mp4")
        with open(dest, "rb") as f:
            self.assertEqual(f.read(), b"fake mp4 bytes")
        self.assertFalse(os.path.exists(dest + ".part"))

    def test_default_timeout_used_when_not_set(self):
        fake = FakeUrlopen()
        settings = {"films_folder": self.films, "postforge_address": "http://pf.local"}
        self.run_with(fake, settings=settings)
        _, timeout = fake.calls[0]
        self.assertEqual(timeout, ho.DEFAULT_TIMEOUT_SECONDS)

    # failed: never raises
    def assert_failed(self, result):
        self.assertEqual(result["hand_over"], "failed")
        self.assertIsInstance(result["reason"], str)
        self.assertTrue(result["reason"])

    def test_url_error_is_failed(self):
        fake = FakeUrlopen(error=urllib.error.URLError("connection refused"))
        self.assert_failed(self.run_with(fake))

    def test_timeout_is_failed(self):
        fake = FakeUrlopen(error=TimeoutError("timed out"))
        self.assert_failed(self.run_with(fake))

    def test_500_reply_is_failed(self):
        err = urllib.error.HTTPError("http://pf.local/api/film/hand-over", 500, "boom", {}, None)
        fake = FakeUrlopen(error=err)
        result = self.run_with(fake)
        self.assert_failed(result)
        self.assertIn("500", result["reason"])

    def test_non_2xx_success_path_is_failed(self):
        fake = FakeUrlopen(FakeResponse(302))
        self.assert_failed(self.run_with(fake))

    def test_missing_source_file_is_failed_and_does_not_post(self):
        fake = FakeUrlopen()
        with mock.patch.object(ho.urllib.request, "urlopen", fake):
            result = ho.hand_over(os.path.join(self.tmp, "nope.mp4"), "my-film", None, self.settings)
        self.assert_failed(result)
        self.assertEqual(fake.calls, [])


if __name__ == "__main__":
    unittest.main()
