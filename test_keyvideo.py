"""Tests for accidentals in keyboard labels."""

import unittest

import numpy as np

import keyvideo as kv


def progression_chroma(*chords):
    return np.bincount([pitch for chord in chords for pitch in chord], minlength=12)


class PitchSpellingTests(unittest.TestCase):
    def test_f_major_uses_b_flat_and_d7_uses_f_sharp(self):
        chroma = progression_chroma((5, 9, 0), (10, 2, 5), (0, 4, 7), (5, 9, 0),
                                    (2, 6, 9, 0), (7, 10, 2), (9, 0, 4), (5, 9, 0), (5, 9, 0))
        key, names, scale = kv.key_spellings(chroma)
        self.assertEqual(key, "F メジャー")
        self.assertEqual(kv.chord_spellings(10 * len(kv.KINDS), names, scale)[10], "B♭")
        d7 = 2 * len(kv.KINDS) + 5
        self.assertEqual(names[6], "G♭")
        self.assertEqual(kv.chord_spellings(d7, names, scale)[6], "F♯")

    def test_minor_key_and_raised_leading_tone(self):
        chroma = progression_chroma((2, 5, 9), (2, 5, 9), (7, 10, 2), (9, 1, 4),
                                    (2, 5, 9), (10, 2, 5), (2, 5, 9))
        key, names, scale = kv.key_spellings(chroma)
        self.assertEqual(key, "D マイナー")
        self.assertEqual(names[10], "B♭")
        a7 = 9 * len(kv.KINDS) + 5
        self.assertEqual(kv.chord_spellings(a7, names, scale)[1], "C♯")

    def test_borrowed_chord_can_use_flats_in_a_sharp_key(self):
        chroma = progression_chroma((7, 11, 2), (0, 4, 7), (2, 6, 9), (7, 11, 2))
        key, names, scale = kv.key_spellings(chroma)
        self.assertEqual(key, "G メジャー")
        self.assertEqual(names[6], "F♯")
        self.assertEqual(names[10], "A♯")
        chord_names = kv.chord_spellings(10 * len(kv.KINDS), names, scale)
        self.assertEqual((chord_names[10], chord_names[2], chord_names[5]), ("B♭", "D", "F"))

    def test_no_key_for_silence(self):
        self.assertEqual(kv.key_spellings(np.zeros(12)), ("", kv.DEFAULT_NAMES, set()))


if __name__ == "__main__":
    unittest.main()
