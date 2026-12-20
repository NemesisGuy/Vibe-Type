"""Tests for core.process_job Job Object assignment (audit B12)."""
import subprocess
import sys
import unittest

from core.process_job import assign_child_to_job


class TestProcessJob(unittest.TestCase):
    def test_assign_real_child(self):
        if sys.platform != "win32":
            self.skipTest("Windows Job Objects only")
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        try:
            self.assertTrue(assign_child_to_job(child))
        finally:
            child.kill()
            child.wait(timeout=5)

    def test_assign_none_is_safe(self):
        self.assertFalse(assign_child_to_job(None))


if __name__ == "__main__":
    unittest.main()
