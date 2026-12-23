"""Build guard tests, independent of the installed Qt runtime."""
import unittest
from unittest.mock import patch

from build_desktop import RUNTIME, check_features, check_runtime, release_config


class EngineChecks(unittest.TestCase):
    def test_sdk_configurations(self):
        prefix = 'CMAKE_CONFIGURATION_TYPES:STRING='
        self.assertEqual(release_config(''), 'Release')
        self.assertEqual(release_config(prefix + 'RelWithDebInfo;Debug'), 'RelWithDebInfo')
        self.assertEqual(release_config(prefix + 'Debug;Release'), 'Release')
        with self.assertRaises(SystemExit):
            release_config(prefix + 'Debug')

    def test_bundled_codecs_required(self):
        codecs = 'QT_FEATURE_webengine_proprietary_codecs:INTERNAL=ON\n'
        bundled = 'QT_FEATURE_webengine_system_ffmpeg:INTERNAL=OFF\n'
        check_features(codecs + bundled)
        for cache in (codecs, bundled, codecs.replace('=ON', '=OFF') + bundled,
                      codecs + bundled.replace('=OFF', '=ON')):
            with self.subTest(cache=cache), self.assertRaises(SystemExit):
                check_features(cache)

    @patch('build_desktop.subprocess.check_output')
    def test_runtime_mismatch(self, probe):
        probe.return_value = ' '.join(RUNTIME)
        check_runtime('python')
        for index in range(len(RUNTIME)):
            versions = list(RUNTIME)
            versions[index] = '0.0.0'
            probe.return_value = ' '.join(versions)
            with self.subTest(index=index), self.assertRaises(SystemExit):
                check_runtime('python')


if __name__ == '__main__':
    unittest.main()
