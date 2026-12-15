#!/usr/bin/env python3
"""Preserve and reconstruct every byte of the inspected update, without edits."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import zlib

from extract_rom import DATA_OFFSET, ROOT, SOURCE, read_resources


DEST = ROOT / "lossless"
RESOURCE_END = 0x24856A
EXPECTED_SIZE = 0x248584


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pieces(source):
    resources = read_resources(source)
    if len(source) != EXPECTED_SIZE:
        raise ValueError("Unexpected update length.")
    main = zlib.decompress(source[0x8054:0x15FEC4])
    if zlib.crc32(source[0x8054:0x15FEC4]) != struct.unpack_from("<I", source, 0x8048)[0]:
        raise ValueError("Main compressed-image CRC does not match.")
    if zlib.crc32(main) != struct.unpack_from("<I", source, 0x8050)[0]:
        raise ValueError("Main decoded-image CRC does not match.")
    if zlib.crc32(source[0x15FEDE:RESOURCE_END]) != struct.unpack_from("<I", source, 0x15FEDA)[0]:
        raise ValueError("Resource-section CRC does not match.")
    if source[RESOURCE_END:RESOURCE_END + 10] != b"ROKU" + struct.pack("<IH", 16, 16):
        raise ValueError("Unexpected footer header.")
    if hashlib.md5(source[:RESOURCE_END], usedforsecurity=False).digest() != source[RESOURCE_END + 10:]:
        raise ValueError("Footer MD5 does not match.")

    segments = [
        ("sections/01-update-header.bin", 0, 0x18),
        ("sections/02-loader.bin", 0x18, 0x802E),
        ("sections/03-main-header.bin", 0x802E, 0x8054),
        ("sections/04-main-compressed.zlib", 0x8054, 0x15FEC4),
        ("sections/05-resource-header.bin", 0x15FEC4, 0x15FEEA),
        ("sections/06-resource-directory.bin", 0x15FEEA, DATA_OFFSET),
    ]
    for i, item in enumerate(resources):
        start = item["offset"]
        end = resources[i + 1]["offset"] if i + 1 < len(resources) else RESOURCE_END
        if end < start + item["compressed_size"]:
            raise ValueError(f"Overlapping resource: {item['name']}")
        segments.append((f"compressed-resources/{i:03d}-{item['name']}.bin", start, end))
    segments.append(("sections/07-footer.bin", RESOURCE_END, len(source)))
    position = 0
    result = []
    for path, start, end in segments:
        if start != position or end <= start:
            raise ValueError(f"Gap or overlap at {start:#x}.")
        content = source[start:end]
        result.append({"path": path, "start": start, "end": end, "sha256": digest(content)})
        position = end
    if position != len(source):
        raise ValueError("Segments do not cover the whole input.")
    return result


def extract():
    source = SOURCE.read_bytes()
    segments = pieces(source)
    os.umask(0o077)
    DEST.mkdir(mode=0o700)
    (DEST / "sections").mkdir(mode=0o700)
    (DEST / "compressed-resources").mkdir(mode=0o700)
    for item in segments:
        (DEST / item["path"]).write_bytes(source[item["start"]:item["end"]])
    manifest = {"size": len(source), "sha256": digest(source), "segments": segments}
    (DEST / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Preserved {len(segments)} contiguous segments in {DEST}")


def assemble(directory):
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if manifest["size"] != EXPECTED_SIZE:
        raise ValueError("Unexpected manifest size.")
    chunks = []
    position = 0
    root = directory.resolve()
    for item in manifest["segments"]:
        path = (root / item["path"]).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Segment path is outside the extraction directory.")
        if item["start"] != position or item["end"] <= position:
            raise ValueError("Segments are not contiguous.")
        chunk = path.read_bytes()
        if len(chunk) != item["end"] - item["start"] or digest(chunk) != item["sha256"]:
            raise ValueError(f"Segment differs from the original: {item['path']}")
        chunks.append(chunk)
        position = item["end"]
    output = b"".join(chunks)
    if position != manifest["size"] or digest(output) != manifest["sha256"]:
        raise ValueError("Reconstructed image does not match the manifest.")
    # The parser also pins the original image hash and checks the known CRCs.
    pieces(output)
    return output


def rebuild(output):
    data = assemble(DEST)
    os.umask(0o077)
    with output.open("xb") as file:
        file.write(data)
    print(f"Reconstructed {len(data)} bytes; SHA-256 {digest(data)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("extract")
    rebuild_parser = subcommands.add_parser("rebuild")
    rebuild_parser.add_argument("output", type=Path, help="New output file; never overwrites")
    args = parser.parse_args()
    if args.command == "extract":
        extract()
    else:
        rebuild(args.output)


if __name__ == "__main__":
    main()
