import hashlib
import struct
import unittest
import zlib

from extract_rom import SOURCE
from inspect_update import InspectionError, inspect


class InspectUpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = SOURCE.read_bytes()

    def test_original_and_layout_preserving_changes_are_inspected(self):
        result = inspect(self.original)
        self.assertEqual(result["size"], 2393476)
        self.assertEqual(result["resource_count"], 137)
        self.assertEqual(result["prefix_md5"], "d9c9d422ea215745528de598c4c56121")

        # A changed, internally consistent fixture demonstrates there is no original-hash pin.
        changed = bytearray(self.original)
        changed[0x1B] ^= 1
        changed[-16:] = hashlib.md5(changed[:-26], usedforsecurity=False).digest()
        self.assertNotEqual(inspect(changed)["sha256"], result["sha256"])

    def test_corruption_is_reported_at_the_relevant_check(self):
        for offset, message in (
            (0x8054, "Compressed main-image CRC-32"),
            (0x8050, "Decoded main-image CRC-32"),
            (0x15FEEA, "Resource-section CRC-32"),
            (-1, "Footer MD5"),
        ):
            with self.subTest(offset=offset):
                data = bytearray(self.original)
                data[offset] ^= 1
                with self.assertRaisesRegex(InspectionError, message):
                    inspect(data)

    def test_invalid_zlib_is_not_hidden_by_a_matching_crc(self):
        data = bytearray(self.original)
        data[0x8054] = 0
        struct.pack_into("<I", data, 0x8048, zlib.crc32(data[0x8054:0x15FEC4]))
        with self.assertRaisesRegex(InspectionError, "Main image zlib stream"):
            inspect(data)

    def test_invalid_resource_directory_is_rejected_even_with_matching_crc(self):
        data = bytearray(self.original)
        struct.pack_into("<I", data, 0x15FEE6, 0xFFFFFFFF)
        struct.pack_into("<I", data, 0x15FEDA, zlib.crc32(data[0x15FEDE:0x24856A]))
        with self.assertRaisesRegex(InspectionError, "Resource directory"):
            inspect(data)

    def test_truncation_unsupported_headers_and_oversized_declarations(self):
        for data, message in (
            (self.original[:12], "Initial header"),
            (self.original[:-1], "Footer"),
            (b"XXXX" + self.original[4:], "Unsupported initial header"),
            (self.original + b"x", "Unexpected data after the footer"),
        ):
            with self.subTest(message=message):
                with self.assertRaisesRegex(InspectionError, message):
                    inspect(data)
        oversized = bytearray(self.original)
        struct.pack_into("<I", oversized, 0x804C, 0xFFFFFFFF)
        with self.assertRaisesRegex(InspectionError, "64 MiB decoded-size limit"):
            inspect(oversized)


if __name__ == "__main__":
    unittest.main()
