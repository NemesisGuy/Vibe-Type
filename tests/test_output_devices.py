"""Tests for core.tts output device enumeration/resolution (audit B6)."""
import unittest
from unittest.mock import patch

import core.tts as tts


class FakePA:
    DEVICES = [
        {"name": "Speakers", "hostApi": 0, "maxOutputChannels": 2},
        {"name": "Speakers", "hostApi": 1, "maxOutputChannels": 2},
        {"name": "Headphones", "hostApi": 1, "maxOutputChannels": 2},
        {"name": "Microphone", "hostApi": 0, "maxOutputChannels": 0},
    ]
    HOSTAPIS = {0: "MME", 1: "Windows WASAPI"}

    def get_device_count(self):
        return len(self.DEVICES)

    def get_device_info_by_index(self, i):
        return self.DEVICES[i]

    def get_host_api_info_by_index(self, i):
        return {"name": self.HOSTAPIS[i]}

    def get_default_output_device_info(self):
        return {"index": 2}

    def terminate(self):
        pass


class TestOutputDevices(unittest.TestCase):
    def setUp(self):
        self.patch = patch.object(tts.pyaudio, "PyAudio", return_value=FakePA())
        self.patch.start()

    def tearDown(self):
        self.patch.stop()

    def test_details_skip_inputs(self):
        details = tts.get_output_device_details()
        self.assertEqual([d["index"] for d in details], [0, 1, 2])
        self.assertEqual(details[1]["hostapi"], "Windows WASAPI")

    def test_default_output_index(self):
        self.assertEqual(tts.get_default_output_device_index(), 2)

    def test_resolve_by_name_and_hostapi(self):
        cfg = {"audio": {"output_device_name": "Speakers", "output_device_hostapi": "Windows WASAPI", "output_device_index": 0}}
        self.assertEqual(tts.resolve_output_device_index(cfg), 1)

    def test_resolve_by_name_only(self):
        cfg = {"audio": {"output_device_name": "Headphones", "output_device_index": 0}}
        self.assertEqual(tts.resolve_output_device_index(cfg), 2)

    def test_resolve_falls_back_to_index(self):
        cfg = {"audio": {"output_device_name": "Unplugged", "output_device_index": 2}}
        self.assertEqual(tts.resolve_output_device_index(cfg), 2)

    def test_resolve_no_name_uses_index(self):
        self.assertEqual(tts.resolve_output_device_index({"audio": {"output_device_index": 5}}), 5)


if __name__ == "__main__":
    unittest.main()
