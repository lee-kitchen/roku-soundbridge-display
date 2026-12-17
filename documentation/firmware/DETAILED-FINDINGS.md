# Detailed firmware findings

These observations come from inspecting the supplied `update.rok` and the
extracted binaries. A string or resource name indicates what is present in
the image; it does not prove a feature works on every SoundBridge model.

## Loader and main program

`loader.bin` is the 32,790-byte sequence at offset `0x18` in the update. It
contains a Roku BlackFin loader version string (`3.0.44`), messages about
reading serial flash and decompressing code, and zlib error strings. The
version is the loader version, not necessarily the overall firmware version.

`main.bin` is the decompressed 2,811,710-byte main payload. It is not a
standard executable identified by the macOS `file` command, and it has not
been reconstructed into source code. Selected candidate payloads have since
been disassembled for exploratory updater tracing.

The extracted loader slice begins with two bytes belonging to the preceding
initial-header field, followed by a candidate nine-record layout; see
[LOADER-IMAGE.md](LOADER-IMAGE.md) for the observed values and limitations.
An exploratory Blackfin disassembly produces coherent instructions and
cross-record call targets, but the entry point and runtime behavior are not
confirmed.
The decompressed main image fits a separate candidate 49-record stream; see
[MAIN-IMAGE.md](MAIN-IMAGE.md) for its boundaries and a possible relationship
to a main-header field.
The [updater trace](UPDATER-FINDINGS.md) links candidate instructions to
network metadata, footer MD5 checking, and flash-related status and failure
paths. It is static evidence, not proof of device execution or safe flashing.

The main payload also contains software and shell version strings identifying
`3.0.44 Release`. These strings identify the software version embedded in
this image, but have not been independently checked against a device.

Readable strings in the payload point to:

- A web interface using Allegro RomPager Advanced version 4.32.
- Music-server functionality including UPnP and DAAP, and references to
  Internet radio and playlists.
- Audio format references including MP3, AAC, ALAC, WMA, WAV, AIFF and PCM.
- Ethernet, Wi-Fi and DHCP configuration and diagnostic messages.
- References to the KADAK KwikNet TCP/IP stack.
- Legacy Roku upgrade, time and radio service addresses. Their presence does
  not establish that the services still exist or are reachable.

These are static indicators only: they do not establish which features are
enabled, licensed, compatible with current services, or available on a
particular device. See [NETWORK-AND-WIFI.md](NETWORK-AND-WIFI.md) for a
detailed breakdown of the Wi-Fi and WPA references.

## Resource section

The main compressed stream ends at original file offset `0x15FEC4`, where
another `UKOR`-marked section begins. Its header contains `SERZ1REV` and
`DNIR1REV` byte sequences. The section includes a directory of 137 entries,
beginning at `0x15FEEA`, followed by compressed resource data at `0x162796`.

The observed directory entries are 76 bytes each: three little-endian 32-bit
values followed by a 64-byte, null-terminated name field. The values describe
the resource's offset relative to the data start, compressed size and
uncompressed size. Every entry was independently decompressed as a zlib
stream; all 137 reached the end of their stream and matched the declared
uncompressed length. This verifies decompression, not the meaning or integrity
of each resource beyond zlib's built-in check.

| Resource category | Entries | Examples |
| --- | ---: | --- |
| Bitmaps | 105 | Playback controls, navigation, splash screens |
| Fonts | 18 | Zurich, fixed-width, CJK and Greek/Cyrillic resources |
| Hardware microcode and decoder data | 9 | BGW200, BGW211, Agere and Broadcom |
| Certificate-named resources | 3 | Windows Media DRM and Apple-related entries |
| Text resources | 2 | SoundBridge strings and demo script |

The resource section has not been fully interpreted. Certificate-named
resources were exported as raw files as part of the complete resource
extraction, but were not examined for key material. They may be sensitive:
keep the extracted folder private and review it before sharing.

## Lossless container extraction

The `lossless/` folder preserves every byte in the original update as 144
contiguous, ordered segments: six sections before the resource data, 137
original compressed-resource blocks including their padding, and a footer.
The manifest records each segment's original byte range and SHA-256. The
folder and files are private to the current user because some resource data
may be sensitive.

`lossless/verified-roundtrip.bin` was assembled from those segments. Its
2,393,476 bytes compare identically to `update.rok`, and both have SHA-256
`f6eefe6515a07751390785eb4b4e2725558af78d751da4e18a93d8715a03ab51`.
This proves the split preserves all bytes of this particular update, including
bytes whose purpose is not understood; it does not prove that the extraction
fully explains the firmware's internal code or data structures.

From the project directory, another unchanged reconstruction can be made with:

```sh
python3 firmware/lossless_rom.py rebuild firmware/lossless/another-roundtrip.bin
```

The output must not already exist. Reconstruction checks the individual
segments and the original image hash, so it intentionally rejects edits.
Changing a decoded file in `rom-map/resources/` does not change this
round-trip. Do not treat it as a modified-resource builder.

## Container fields verified so far

Offsets below are absolute offsets in `update.rok`; ranges are start-inclusive,
end-exclusive. Integer fields are little-endian. These findings are based on
this one image and may not apply to other versions. See
[UPDATE-HEADER.md](UPDATE-HEADER.md) for a byte-by-byte analysis of the first
26 bytes and the relationship to the historical extraction split.

| Offset | Observed value | Evidence |
| --- | --- | --- |
| `0x12` | `0x802E` | Matches the file offset of the next `UKOR` section; loader code uses the value for a subsequent ROM-relative read. |
| `0x16` | `0x00FF0000` | A four-byte field crossing the historical header/loader split; loader code uses it in bounds calculations. |
| `0x8038` | `BILZ1REV` | Reversing each four-byte word yields `ZLIBVER1`. |
| `0x8040` | `0x002CE014` | Matches the highest end of the low-address-like candidate main-image records; its meaning is unverified. |
| `0x8044` | `1,408,624` | Compressed main stream length. |
| `0x8048` | `0xBE074263` | CRC-32 of `[0x8054, 0x15FEC4)`. |
| `0x804C` | `2,811,710` | Decompressed main stream length. |
| `0x8050` | `0x10AB0E01` | CRC-32 of the decompressed main image. |
| `0x15FECE` | `SERZ1REV` | Reversing four-byte words yields `ZRESVER1`. |
| `0x15FED6` | `951,948` | Length of `[0x15FEDE, 0x24856A)`. |
| `0x15FEDA` | `0x342B02B5` | CRC-32 of `[0x15FEDE, 0x24856A)`. |
| `0x15FEDE` | `DNIR1REV` | Reversing four-byte words yields `RINDVER1`. |
| `0x15FEE6` | `137` | Number of resource directory entries. |
| `0x24856A` | 26-byte footer | Starts with `ROKU`, followed by 32-bit and 16-bit values of `16`. |
| `0x248574` | 16-byte digest | Raw MD5 digest of `[0x000000, 0x24856A)`. |

Resource offsets are relative to `0x162796`. Each compressed stream is
followed by zero to three zero bytes, aligning the next resource's relative
offset to four bytes. The last resource has one trailing zero before the
footer. The preserved compressed blocks include this padding; the resource
directory's compressed lengths do not.

The main compressed and uncompressed CRCs, resource-section CRC, all 137
zlib stream checksums, and footer MD5 validate. CRCs and MD5 detect accidental
corruption but do not establish authenticity or rule out an additional
signature, checksum or device-side verification. Several header fields remain
unexplained. To support edited resources safely, further work must determine
how all affected lengths and offsets are generated, account for the identified
checksums and any additional device-side checks, then test edited builds
without flashing hardware.

## Offline image inspector

The read-only `inspect_update.py` checks the observed run-mode layout, main
and resource CRCs, resource zlib streams and footer MD5 without requiring the
original image's hash. From the project directory:

```sh
python3 firmware/inspect_update.py update.rok
```

It reports the full-file MD5 separately from the footer's prefix MD5 and
rejects malformed, unsupported or over-limit inputs. Its 64 MiB input and
per-stream decoded limits and 256 MiB total decoded-resource limit protect
the tool; they are not device limits. A passing result does not authenticate
the file, validate its loader instructions, establish compatibility or make
flashing safe. See [README.md](README.md) for the scope of the checks.

## ROM map and bitmap previews

Open [rom-map/index.html](rom-map/index.html) locally to browse the original
file's section offsets and all 137 extracted resources. Each entry lists its
original compressed offset and size, decoded size and a link to its raw
decoded file. A JSON manifest is included in the same folder.

Of the 105 bitmap-named resources, 104 fit an inferred column-oriented
monochrome format and have generated SVG previews. The display colors and
orientation have not been verified against a physical device.
`ID_BITMAP_PROGRESS_ANIM` does not fit that format and remains available only
as raw data. Sixteen font-related resources also fit a candidate bitmap-glyph
layout and have representative glyph previews; see
[LANGUAGES-AND-FONTS.md](LANGUAGES-AND-FONTS.md). Two other font-related
resources and the hardware resource formats remain unidentified.

**Update 17 December 2026:** five resources (`ID_BITMAP_PROGRESS_ANIM`, the two
font resources above, `ID_DECODER_MICROCODE` and `ID_BROADCOM_MICROCODE`) are
stored as zlib stored blocks with near-random contents, so they were packed
before the image was built. The Wi-Fi microcode is identified: Philips BGW200
build 7.14.05.26.06 (26 May 2006), BGW211 (11 July 2006) and Agere Hermes II
images. The web server's files, including 22 GIF pictures, are decoded. See
[Firmware_Further_Findings.md](Firmware_Further_Findings.md).

## Text resources

Two resources decode as UTF-8 text:

- `IDR_SOUNDBRIDGE_STRINGS` expands to 392,362 bytes. It contains 764 named
  message entries, each with entries tagged `eng`, `ger`, `spa`, `fre`, `que`,
  `ita`, `dut`, `swe`, `jpn`, `cht` and `chs`. A language tag does not
  guarantee that every message has been translated.
- `IDR_DEMO_SCRIPT` expands to 6,755 bytes and describes demo-mode behaviour.
  Its comments reference product designators M500, M1000, M1000-A, M1001,
  M2000 and R1000. These references alone do not prove this update is safe to
  install on any of those devices.

## Scope and safety

The folder now contains the loader, main payload and all 137 indexed
resources. This does not mean that every internal structure in the firmware
has been decoded. No firmware has been modified or tested on hardware. Do not
flash an edited or repackaged image based on this analysis: package integrity
checks, model compatibility and recovery procedures remain unverified.
