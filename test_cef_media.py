"""Test the acceptance criteria independently of the native browser."""
import unittest

from cef_trial import LABELS, passed


class PlaybackGate(unittest.TestCase):
    def test_video_requires_completion_audio_and_frames(self):
        good = ["Ended", 1000, 8983, 43203, 15]
        for name in (LABELS[0], LABELS[1], LABELS[3]):
            self.assertTrue(passed(name, good))
            for i, bad in enumerate(["Timeout", 949, 0, 0, 14]):
                row = good.copy()
                row[i] = bad
                with self.subTest(name=name, values=row):
                    self.assertFalse(passed(name, row))

    def test_audio_only_still_requires_decoded_signal(self):
        name = LABELS[2]
        self.assertTrue(passed(name, ["Ended", 2176, 9307, 98157, 0]))
        self.assertFalse(passed(name, ["Ended", 1899, 9307, 98157, 0]))
        self.assertFalse(passed(name, ["Ended", 2176, 9307, -1, 0]))
        self.assertFalse(passed(name, ["Unsupported", 0, 0, 0, 0]))


if __name__ == "__main__":
    unittest.main()
