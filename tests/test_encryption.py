"""Tests for core.encryption roundtrip (DPAPI-backed key on Windows)."""
import unittest

from core.encryption import decrypt, encrypt


class TestEncryption(unittest.TestCase):
    def test_roundtrip(self):
        secret = "sk-test-1234567890"
        token = encrypt(secret)
        self.assertNotEqual(token, secret)
        self.assertEqual(decrypt(token), secret)

    def test_empty_passthrough(self):
        self.assertEqual(encrypt(""), "")
        self.assertEqual(decrypt(""), "")

    def test_unicode_roundtrip(self):
        secret = "pässwörd-\u2192-test"
        self.assertEqual(decrypt(encrypt(secret)), secret)

    def test_plaintext_passthrough_on_bad_token(self):
        # Legacy/plaintext values are returned unchanged (documented fallback).
        self.assertEqual(decrypt("not-a-token"), "not-a-token")


if __name__ == "__main__":
    unittest.main()
