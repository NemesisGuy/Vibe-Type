"""Regression tests for MCP batch speech helpers."""

from __future__ import annotations

import unittest
from unittest import mock

import MCP.vibetts_mcp_server as http_server
import MCP.vibetts_mcp_stdio_server as stdio_server


class TestMcpBatch(unittest.TestCase):
    """Unit tests validating MCP batch speech behaviour."""

    def test_collect_batch_items_accepts_items_and_texts(self) -> None:
        """Ensure helper accepts both 'items' and 'texts' keys."""

        payload = {
            "items": [" Hello ", {"text": "World"}, {"text": ""}, None, 42],
            "texts": [" Extra ", {"text": " Batch "}],
        }
        self.assertEqual(
            http_server._collect_batch_items(payload),
            ["Hello", "World", "Extra", "Batch"],
        )

    def test_stdio_speak_batch_accepts_texts_keyword(self) -> None:
        """Verify stdio server tolerates extra kwargs and strips whitespace."""

        with mock.patch.object(stdio_server.core_tts, "speak_text") as speak_mock:
            result = stdio_server.speak_batch(
                None,
                texts=["  First  ", {"text": "Second"}, "   "],
                voice="am_adam",
                language="en",
                speed=1.0,
            )

        self.assertEqual(result, {"status": "accepted", "queued": 2})
        speak_mock.assert_has_calls([mock.call("First"), mock.call("Second")])


if __name__ == "__main__":
    unittest.main()