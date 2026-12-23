"""Set FINCH_CODEC to a Cisco 2.7.0 library for the native test."""
import base64
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import openh264 as codec
from media_samples import MP4


def sample():
    return codec.units(memoryview(base64.b64decode(MP4)))


class CodecTests(unittest.TestCase):
    def test_mp4(self):
        stream = sample()
        self.assertEqual(next(stream), 67)
        units = list(stream)
        self.assertEqual(len(units), 15)
        self.assertTrue(all(unit.startswith(b'\0\0\0\1') for unit in units))

    def test_bad_container(self):
        with self.assertRaises(ValueError):
            list(codec.units(memoryview(b'\0\0\0\1moov')))

    @unittest.skipUnless(codec.TARGET, 'unsupported architecture')
    def test_tampering(self):
        with patch.object(codec.c, 'CDLL') as load:
            with self.assertRaisesRegex(ValueError, 'integrity'):
                list(codec.frames(Path(__file__), []))
            load.assert_not_called()

    @unittest.skipUnless(os.environ.get('FINCH_CODEC'), 'optional local decoder')
    def test_native(self):
        stream = sample()
        next(stream)
        frames = list(codec.frames(Path(os.environ['FINCH_CODEC']), stream))
        self.assertEqual(len(frames), 15)
        self.assertTrue(all((w, h, len(pic)) == (160, 90, 21600) for w, h, pic in frames))
        self.assertNotEqual(frames[0][2], frames[-1][2])


if __name__ == '__main__':
    unittest.main()
