"""Tests for core.audio_capture device enumeration + name resolution (audit B6)."""
import unittest
from unittest.mock import patch

import core.audio_capture as ac


class FakePA:
    DEVICES = [
        {"name": "Mic A", "hostApi": 0, "maxInputChannels": 1},
        {"name": "Mic A", "hostApi": 1, "maxInputChannels": 1},
        {"name": "Camera Mic", "hostApi": 1, "maxInputChannels": 2},
        {"name": "Speakers", "hostApi": 0, "maxInputChannels": 0},
    ]
    HOSTAPIS = {0: "MME", 1: "Windows WASAPI"}

    def get_device_count(self):
        return len(self.DEVICES)

    def get_device_info_by_index(self, i):
        return self.DEVICES[i]

    def get_host_api_info_by_index(self, i):
        return {"name": self.HOSTAPIS[i]}

    def terminate(self):
        pass


class TestDeviceEnumeration(unittest.TestCase):
    def setUp(self):
        self.patch = patch.object(ac.pyaudio, "PyAudio", return_value=FakePA())
        self.patch.start()

    def tearDown(self):
        self.patch.stop()

    def test_get_input_devices_skips_outputs(self):
        devices = ac.get_input_devices()
        self.assertEqual(devices, {"0: Mic A": 0, "1: Mic A": 1, "2: Camera Mic": 2})

    def test_details_include_hostapi(self):
        details = ac.get_input_device_details()
        self.assertEqual(len(details), 3)
        self.assertEqual(details[1], {"index": 1, "name": "Mic A", "hostapi": "Windows WASAPI"})

    def test_resolve_by_name_and_hostapi(self):
        cfg = {"input_device_name": "Mic A", "input_device_hostapi": "Windows WASAPI", "input_device_index": 0}
        self.assertEqual(ac.resolve_input_device_index(cfg), 1)

    def test_resolve_by_name_only(self):
        cfg = {"input_device_name": "Camera Mic", "input_device_index": 0}
        self.assertEqual(ac.resolve_input_device_index(cfg), 2)

    def test_resolve_falls_back_to_index_when_name_gone(self):
        cfg = {"input_device_name": "Unplugged Mic", "input_device_index": 2}
        self.assertEqual(ac.resolve_input_device_index(cfg), 2)

    def test_resolve_no_name_uses_index(self):
        self.assertEqual(ac.resolve_input_device_index({"input_device_index": 5}), 5)


if __name__ == "__main__":
    unittest.main()
