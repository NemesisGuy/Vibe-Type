"""In-depth tests for core.tts.map_symbols_for_speech (audit Phase 1)."""
import unittest

from core.tts import map_symbols_for_speech as m


class TestSymbolMapper(unittest.TestCase):
    def test_arrow_to_words(self):
        self.assertEqual(m("Settings -> Audio I/O"), "Settings to Audio I/O")
        self.assertEqual(m("a \u2192 b"), "a to b")
        self.assertEqual(m("c \u2190 d"), "c left arrow d")

    def test_digraphs(self):
        self.assertEqual(m("x >= 5"), "x greater than or equal to 5")
        self.assertEqual(m("a && b || c"), "a and b or c")
        self.assertEqual(m("a => b"), "a implies b")

    def test_math_symbols(self):
        out = m("temp \u2264 100\u00b0C \u00b15 \u00d7 2 \u00f7 4 \u2260 3")
        self.assertIn("less than or equal to", out)
        self.assertIn("degrees", out)
        self.assertIn("plus or minus", out)
        self.assertIn("times", out)
        self.assertIn("divided by", out)
        self.assertIn("not equal to", out)

    def test_punctuation_normalized(self):
        out = m("He said \u201chello\u201d \u2014 it\u2019s fine")
        self.assertIn('"hello"', out)
        self.assertIn("it's", out)

    def test_ascii_code_symbols(self):
        out = m(r"C:\Users\file_name.txt a@b.com #tag | pipe")
        self.assertIn("backslash", out)
        self.assertIn("underscore", out)
        self.assertIn(" at ", out)
        self.assertIn("hash", out)
        self.assertIn("pipe", out)

    def test_stars_checks_bullets(self):
        out = m("\u2605 50% \u2713 \u2022 item")
        self.assertIn("star", out)
        self.assertIn("checkmark", out)
        self.assertIn("bullet", out)

    def test_non_ascii_letters_preserved(self):
        # Multilingual TTS must keep CJK / accented letters untouched.
        jp = "\u3053\u3093\u306b\u3061\u306f \u2192 \u4e16\u754c"
        self.assertEqual(m(jp), "\u3053\u3093\u306b\u3061\u306f to \u4e16\u754c")
        self.assertIn("caf\u00e9", m("caf\u00e9 r\u00e9sum\u00e9"))

    def test_emoji_dropped_not_crashed(self):
        self.assertEqual(m("hi \U0001f600!"), "hi !")

    def test_plain_text_unchanged(self):
        s = "normal sentence with no symbols."
        self.assertEqual(m(s), s)

    def test_idempotent(self):
        sample = "a \u2192 b \u2605 \u2014 x >= 5"
        self.assertEqual(m(m(sample)), m(sample))

    def test_empty_and_symbol_only(self):
        self.assertEqual(m(""), "")
        self.assertEqual(m("\U0001f600").strip(), "")


if __name__ == "__main__":
    unittest.main()
