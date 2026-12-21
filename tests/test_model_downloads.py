"""Tests for core.model_downloads (first-run model fetching)."""
import os
import tempfile
import unittest
from unittest.mock import patch

import core.model_downloads as md


class TestDownloadFile(unittest.TestCase):
    def test_file_url_download_and_progress(self):
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "src.bin")
            with open(src, "wb") as f:
                f.write(b"x" * 5000)
            dest = os.path.join(td, "sub", "dest.bin")
            seen = []
            out = md.download_file("file:///" + src.replace("\\", "/"), dest,
                                   progress_cb=lambda d, t: seen.append((d, t)))
            self.assertEqual(out, dest)
            with open(dest, "rb") as f:
                self.assertEqual(f.read(), b"x" * 5000)
            self.assertFalse(os.path.exists(dest + ".part"))
            self.assertTrue(seen)
            self.assertEqual(seen[-1][0], 5000)


class TestModelUrls(unittest.TestCase):
    def test_whisper_url(self):
        self.assertTrue(md.whisper_model_url("small").endswith("ggml-small.bin"))
        self.assertIn("huggingface.co", md.whisper_model_url("base"))

    def test_download_whisper_dispatches(self):
        with patch.object(md, "download_file", return_value="/tmp/ggml-small.bin") as dl:
            out = md.download_whisper_model("small")
        self.assertTrue(out.endswith("ggml-small.bin"))
        url = dl.call_args[0][0]
        self.assertTrue(url.endswith("ggml-small.bin"))

    def test_parakeet_and_reuse_destinations(self):
        with patch.object(md, "download_file", return_value="x") as dl:
            md.download_parakeet()
            self.assertTrue(dl.call_args[0][1].endswith(md.PARAKEET_FILENAME))
            md.download_reuse()
            self.assertTrue(dl.call_args[0][1].endswith(md.REUSE_FILENAME))

    def test_silero_destination(self):
        with patch.object(md, "download_file", return_value="x") as dl:
            md.download_silero_vad()
            self.assertTrue(dl.call_args[0][1].endswith("ggml-silero-v5.1.2.bin"))


if __name__ == "__main__":
    unittest.main()
