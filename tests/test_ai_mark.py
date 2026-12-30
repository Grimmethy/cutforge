"""The AI label mark survives the timeline check and the assemble route. No ffmpeg, no network."""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))

import app as cutforge_app  # noqa: E402


class AiMarkTests(unittest.TestCase):
    def assemble(self, **fields):
        with tempfile.TemporaryDirectory() as folder:
            picture = os.path.join(folder, "a.png")
            open(picture, "wb").close()
            body = {"slug": "film", "preset": "preview", "shots": [{"id": "s", "image": picture, "duration_s": 1.0}], **fields}
            with mock.patch.object(cutforge_app.shutil, "which", return_value="ffmpeg"), \
                    mock.patch.object(cutforge_app.assemble, "start", return_value="job") as start:
                answer = cutforge_app.app.test_client().post("/api/assemble", json=body)
        return answer, start

    def test_the_mark_is_kept_and_counts_as_yes_when_missing(self):
        for fields, want in (({}, True), ({"ai_pictures": True}, True), ({"ai_pictures": False}, False)):
            answer, start = self.assemble(**fields)
            self.assertEqual(answer.status_code, 200, answer.get_json())
            self.assertIs(start.call_args.args[0]["ai_pictures"], want)

    def test_a_mark_that_is_no_yes_or_no_is_refused(self):
        for value in ("false", 0, None):
            answer, start = self.assemble(ai_pictures=value)
            self.assertEqual(answer.status_code, 400)
            start.assert_not_called()


if __name__ == "__main__":
    unittest.main()
