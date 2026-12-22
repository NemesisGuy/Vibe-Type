"""Tests for core.logging_utils.TimestampedStream (stdout line timestamps)."""
import io
import re
import unittest

from core.logging_utils import TimestampedStream, install_timestamped_stdout

TS_RE = re.compile(r"\[\d{2}:\d{2}:\d{2}\.\d{3}\] ")


class TestTimestampedStream(unittest.TestCase):
    def test_each_line_gets_one_timestamp(self):
        base = io.StringIO()
        stream = TimestampedStream(base)
        stream.write("first line\nsecond line\n")
        out = base.getvalue()
        self.assertEqual(len(TS_RE.findall(out)), 2)
        self.assertTrue(TS_RE.match(out))
        self.assertIn("first line\n", out)
        self.assertIn("second line\n", out)

    def test_line_split_across_writes_timestamps_once(self):
        base = io.StringIO()
        stream = TimestampedStream(base)
        stream.write("hel")
        stream.write("lo\nwor")
        stream.write("ld\n")
        out = base.getvalue()
        self.assertEqual(len(TS_RE.findall(out)), 2)
        self.assertIn("hello\n", out)
        self.assertTrue(out.endswith("world\n"))

    def test_no_timestamp_for_blank_lines_or_empty_writes(self):
        base = io.StringIO()
        stream = TimestampedStream(base)
        self.assertEqual(stream.write(""), 0)
        stream.write("\n\n")
        stream.write("x\n")
        out = base.getvalue()
        self.assertEqual(len(TS_RE.findall(out)), 1)
        self.assertTrue(out.startswith("\n\n["))

    def test_write_returns_input_length(self):
        base = io.StringIO()
        stream = TimestampedStream(base)
        self.assertEqual(stream.write("abc\n"), 4)

    def test_delegates_attributes(self):
        base = io.StringIO()
        stream = TimestampedStream(base)
        self.assertEqual(stream.getvalue, base.getvalue)
        stream.flush()  # must not raise


class TestInstallTimestampedStdout(unittest.TestCase):
    def test_install_wraps_stdout_once(self):
        import sys
        original = sys.stdout
        try:
            self.assertTrue(install_timestamped_stdout())
            self.assertIsInstance(sys.stdout, TimestampedStream)
            self.assertFalse(install_timestamped_stdout())
        finally:
            sys.stdout = original


if __name__ == "__main__":
    unittest.main()
