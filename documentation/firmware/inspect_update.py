#!/usr/bin/env python3
"""Read-only checks for update images resembling the supplied run-mode package."""

import argparse
import hashlib
from pathlib import Path
import struct
import sys
import zlib


MAX_IMAGE_SIZE = 64 * 1024 * 1024
MAX_DECODED_SIZE = 64 * 1024 * 1024
MAX_RESOURCE_TOTAL = 256 * 1024 * 1024


class InspectionError(ValueError):
    """The input is malformed, failed a check, or uses an unsupported format."""


def section(data, start, size, description):
    if start < 0 or size < 0 or start + size > len(data):
        raise InspectionError(f"{description} is truncated or outside the file.")
    return data[start:start + size]


def unpack(data, start, format_string, description):
    layout = struct.Struct(format_string)
    return layout.unpack(section(data, start, layout.size, description))


def decode_zlib(data, expected_size, description):
    if expected_size > MAX_DECODED_SIZE:
        raise InspectionError(f"{description} exceeds the 64 MiB decoded-size limit.")
    try:
        decoder = zlib.decompressobj()
        decoded = decoder.decompress(data, expected_size + 1)
    except zlib.error as exc:
        raise InspectionError(f"{description} zlib stream is invalid: {exc}") from exc
    if (len(decoded) != expected_size or not decoder.eof or decoder.unused_data
            or decoder.unconsumed_tail):
        raise InspectionError(f"{description} zlib stream or decoded length is invalid.")
    return decoded


def inspect(data):
    if len(data) > MAX_IMAGE_SIZE:
        raise InspectionError("Input exceeds the 64 MiB file-size limit.")

    marker, length, flags, tag, main_offset, _ = unpack(
        data, 0, "<4sIH8sII", "Initial header"
    )
    if (marker, length, flags, tag) != (b"UKOR", 16, 0x10, b"NUR1EDOM"):
        raise InspectionError("Unsupported initial header; expected the observed run-mode layout.")
    if main_offset < 26:
        raise InspectionError("Main-section offset overlaps the initial header.")

    marker, length, flags, tag, _, packed_size, packed_crc, decoded_size, decoded_crc = unpack(
        data, main_offset, "<4sIH8sIIIII", "Main header"
    )
    if marker != b"UKOR" or tag != b"BILZ1REV" or not flags & 0x10:
        raise InspectionError("Unsupported main-section header.")
    if length != 28 + packed_size:
        raise InspectionError("Main-section length does not match the compressed length.")
    main_start = main_offset + 38
    compressed = section(data, main_start, packed_size, "Compressed main image")
    if zlib.crc32(compressed) != packed_crc:
        raise InspectionError("Compressed main-image CRC-32 does not match.")
    decoded = decode_zlib(compressed, decoded_size, "Main image")
    if zlib.crc32(decoded) != decoded_crc:
        raise InspectionError("Decoded main-image CRC-32 does not match.")

    resource_offset = main_start + packed_size
    marker, length, flags, tag, resource_size, resource_crc = unpack(
        data, resource_offset, "<4sIH8sII", "Resource header"
    )
    if marker != b"UKOR" or tag != b"SERZ1REV" or flags != 0x8010:
        raise InspectionError("Unsupported resource-section header.")
    if length != 16 + resource_size:
        raise InspectionError("Resource-section length does not match its data length.")
    resource_start = resource_offset + 26
    resources = section(data, resource_start, resource_size, "Resource section")
    if zlib.crc32(resources) != resource_crc:
        raise InspectionError("Resource-section CRC-32 does not match.")
    directory_tag, count = unpack(resources, 0, "<8sI", "Resource directory header")
    if directory_tag != b"DNIR1REV":
        raise InspectionError("Unsupported resource directory.")
    data_start = 12 + count * 76
    section(resources, 0, data_start, "Resource directory")
    total_decoded = 0
    for index in range(count):
        offset, packed, size = unpack(resources, 12 + index * 76, "<III", "Resource entry")
        total_decoded += size
        if total_decoded > MAX_RESOURCE_TOTAL:
            raise InspectionError("Resources exceed the 256 MiB total decoded-size limit.")
        content = section(resources, data_start + offset, packed, f"Resource {index}")
        decode_zlib(content, size, f"Resource {index}")

    footer_offset = resource_start + resource_size
    footer = section(data, footer_offset, 26, "Footer")
    if footer[:10] != b"ROKU" + struct.pack("<IH", 16, 16):
        raise InspectionError("Unsupported footer header.")
    if footer_offset + 26 != len(data):
        raise InspectionError("Unexpected data after the footer.")
    prefix_md5 = hashlib.md5(data[:footer_offset], usedforsecurity=False).digest()
    if prefix_md5 != footer[10:]:
        raise InspectionError("Footer MD5 does not match the file prefix.")
    return {
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "full_md5": hashlib.md5(data, usedforsecurity=False).hexdigest(),
        "prefix_md5": prefix_md5.hex(),
        "main_offset": main_offset,
        "packed_size": packed_size,
        "packed_crc": packed_crc,
        "decoded_size": decoded_size,
        "decoded_crc": decoded_crc,
        "resource_offset": resource_offset,
        "resource_crc": resource_crc,
        "resource_count": count,
        "footer_offset": footer_offset,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="Update file to read; never modified")
    args = parser.parse_args()
    try:
        with args.image.open("rb") as file:
            data = file.read(MAX_IMAGE_SIZE + 1)
        result = inspect(data)
    except (OSError, InspectionError) as exc:
        print(f"Inspection failed: {exc}", file=sys.stderr)
        return 1
    print(f"File size: {result['size']:,} bytes")
    print(f"SHA-256: {result['sha256']}")
    print(f"Full-file MD5: {result['full_md5']}")
    print(f"Main section: 0x{result['main_offset']:X}; "
          f"compressed {result['packed_size']:,} bytes, CRC-32 {result['packed_crc']:08X}; "
          f"decoded {result['decoded_size']:,} bytes, CRC-32 {result['decoded_crc']:08X}")
    print(f"Resource section: 0x{result['resource_offset']:X}; "
          f"CRC-32 {result['resource_crc']:08X}; {result['resource_count']} zlib streams checked")
    print(f"Footer: 0x{result['footer_offset']:X}; prefix MD5 {result['prefix_md5']} matches")
    print("Observed-layout checks passed; this does not prove authenticity, compatibility, or flash safety.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
