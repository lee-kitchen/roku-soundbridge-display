import hashlib
import os
import tempfile
import unittest
from pathlib import Path

import annotate_main as am

MAIN = Path(__file__).with_name('main.bin')


class AnnotateMainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        am.cmd_layout(str(MAIN), cls.tmp.name)
        cls.out = Path(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def md5(self, name):
        return hashlib.md5((self.out / name).read_bytes(), usedforsecurity=False).hexdigest()

    def test_records_walk_to_the_end(self):
        recs = am.walk_records(MAIN.read_bytes())
        self.assertEqual(len(recs), 49)
        self.assertEqual(recs[1][0], 0x3C)
        self.assertEqual(recs[46][0], 0xFFA08000)

    def test_layout_is_stable(self):
        self.assertEqual(self.md5('code.bin'), '43f48cc45e697d0f33c922011404f2f5')
        self.assertEqual(self.md5('l1.bin'), '7ce0c334a3fb1f89970c14885ff02924')
        self.assertEqual(self.md5('low.bin'), '6e05b55dfed478839adf44a6ed77b625')

    def test_shell_tables_include_hidden_and_single_entries(self):
        mem = (self.out / 'low.bin').read_bytes()
        strings = am.find_strings(mem)
        rows = am.shell_tables(mem, strings, lambda a: am.CODE_START <= a < am.CODE_END and a % 2 == 0)
        names = {n for _a, n, _f, _h in rows}
        self.assertEqual(len(rows), 87)
        for name in ('romcheck', 'flashburn', 'httpget', 'wifiscan', 'nandimage', 'consoleredirect'):
            self.assertIn(name, names)
        # registered some other way (Firmware_Further_Findings.md, section 3)
        for name in ('ps', 'mfg', 'sketch', 'irman', 'rcp'):
            self.assertNotIn(name, names)

    def test_font_resource_names_sit_where_the_findings_say(self):
        mem = (self.out / 'low.bin').read_bytes()
        self.assertEqual(am.string_at(mem, am.find_strings(mem), 0x24BA1C), 'ID_FONT_ZURICH_16')


if __name__ == '__main__':
    os.chdir(Path(__file__).parent)
    unittest.main()
