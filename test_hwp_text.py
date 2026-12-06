import unittest
from pathlib import Path

import hwp_text

SAMPLE = Path('/home/hermes/.hermes/profiles/for-study/cache/scratch/djtc/djtc-2026-340.hwp')


@unittest.skipUnless(SAMPLE.exists(), 'sample HWP not present on this host')
class HwpTextTest(unittest.TestCase):
    def test_extracts_correction_table_text(self):
        text = hwp_text.extract_text(str(SAMPLE))
        self.assertIn('회계학개론(20)', text)
        self.assertIn('회계학개론으로 오타 수정', text)

    def test_no_cjk_noise_from_control_codes(self):
        text = hwp_text.extract_text(str(SAMPLE))
        self.assertNotIn('捤獥汤捯', text)
        self.assertNotIn('氠瑢', text)
        self.assertNotIn('汤捯', text)

    def test_rejects_non_hwp_file(self):
        with self.assertRaises(Exception):
            hwp_text.extract_text(__file__)


if __name__ == '__main__':
    unittest.main()
