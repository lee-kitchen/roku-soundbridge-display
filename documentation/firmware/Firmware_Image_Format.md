# SoundBridge firmware image: what is known about its contents

Subject: the SoundBridge 3.0.44 software image, as `firmware/update.rok` (2,393,476 bytes) and its unpacked main program `documentation/firmware/main.bin` (2,811,710 bytes).
Written 15 December 2026. Everything here comes from reading the two files. No unit was involved in any of it, and nothing was flashed.

This document describes the image itself: the file layout, checksums, load address, sizes and what is still unknown. The fonts, graphics and text have their own documents: [Firmware_Fonts.md](Firmware_Fonts.md), [Firmware_Graphics.md](Firmware_Graphics.md) and [Firmware_Strings.md](Firmware_Strings.md). For how a unit installs an update, the size limit and what was tried on the M2000, see [Firmware_Notes.md](Firmware_Notes.md).

Confidence: where a statement is marked **confirmed**, it was checked against the file (a checksum matched, or the file rebuilds byte for byte). Where it says **inferred**, it is a reading of the evidence that has not been proved.

## At a glance

| Item | Value |
|---|---|
| Version | 3.0.44 (the version string is in the image) |
| File size | 2,393,476 bytes |
| MD5 of the whole file | `1d6c6bb1bdc055b2026bb72a834c6960` |
| Processor of the main program | Blackfin (little-endian) |
| Main program, inflated | 2,811,710 bytes, loaded at address `0x114d0` (**confirmed** by 754 address loads that line up with strings; *exact only for boot record 37, where the strings are: see [Firmware_Further_Findings.md](Firmware_Further_Findings.md), section 1*) |
| Models named inside | M400, M500, M1000, M2000, M1001, R1000 and a "WMM" entry. One image appears to serve all of them (**inferred**) |
| Signature | None found. Only checksums (listed below) |

## Layout of update.rok

The file is a sequence of chunks, then a trailer. All numbers are little-endian. A chunk is:

```
'UKOR'  length(4)  2 bytes  tag(8, written backwards)  ...
```

The length counts from the byte after the length field plus 2, so a chunk ends at `start + 10 + length`. Tags are stored backwards: `VER1ZLIB` appears in the file as `BILZ1REV`.

| Offset | Size | What | Notes |
|---|---|---|---|
| 0x0 | 24 | Header record, tag `MODE1RUN` | Points at 0x802e |
| 0x18 | 32,790 | Loader | A Blackfin boot stream. Contains zlib inflate code and the text "loader: bootsplash" |
| 0x802e | 1,408,652 | Main program, tag `VER1ZLIB` | A zlib stream, see below |
| 0x15fec4 | 951,964 | Resources, tag `VER1ZRES` | An index plus 137 zlib streams, see below |
| 0x24856a | 26 | Trailer, tag `ROKU` | Length 16, then an MD5 |

### Main program chunk (0x802e)

After the tag come five 32-bit fields, then the zlib stream:

| Field | Value | Meaning |
|---|---|---|
| 1 | 0x2ce014 = 2,940,948 | End address of the program once loaded, code plus zeroed data. It is 129,238 bytes more than the inflated size. The loader keeps its unpacking area above it (**confirmed** from the loader code, [LOADER-IMAGE.md](LOADER-IMAGE.md)) |
| 2 | 0x157e70 = 1,408,624 | Length of the zlib stream |
| 3 | 0xbe074263 | CRC32 of the zlib stream (**confirmed**) |
| 4 | 0x2ae73e = 2,811,710 | Inflated size |
| 5 | 0x10ab0e01 | CRC32 of the inflated image (**confirmed**) |

The inflated image is exactly `documentation/firmware/main.bin`.

### Resources chunk (0x15fec4)

After the tag come two 32-bit fields, then the payload:

| Field | Value | Meaning |
|---|---|---|
| 1 | 951,948 | Payload length (it runs to the trailer) |
| 2 | 0x342b02b5 | CRC32 of the payload (**confirmed**) |

The payload is an index followed by the data.

- **Index.** The tag `VER1RIND` (written `DNIR1REV`), a count (137), then 137 entries of 76 bytes. Each entry is: offset into the data, stored size, inflated size (three 32-bit values), then a 64-byte zero-padded name such as `ID_FONT_CJK_16`.
- **Data.** The resources one after another. **Each resource is its own zlib stream**, and each is zero-padded to a 4-byte boundary (154 bytes of padding in total). All 137 inflate to exactly the size the index gives.

### Trailer (0x24856a)

`ROKU`, length 16, `10 00`, then the **MD5 of every byte before the trailer** (**confirmed**: `d9c9d422ea215745528de598c4c56121`).

### Rebuilding

The file can be rebuilt from its parts, byte for byte. This was done with a script kept outside the project (`rokpack.py` in the session scratch folder), which rebuilds the unchanged file to the same MD5 as the original. To make a changed file: replace or drop resources, re-pack the data with 4-byte padding, rewrite the index offsets and count, then recompute (1) the payload length and CRC32, (2) the chunk length (payload + 16) and (3) the trailer MD5.

## What the resources contain

137 resources: 941,370 bytes stored and 1,950,591 bytes inflated.

| Kind | Count | Stored bytes | Share of stored |
|---|---|---|---|
| Fonts (`ID_FONT_*`) | 18 | 600,900 | 64% |
| Wi-Fi and decoder microcode (`ID_*_MICROCODE`) | 8 | 216,179 | 23% |
| Text strings (`IDR_SOUNDBRIDGE_STRINGS`) | 1 | 113,724 | 12% |
| Bitmaps (`ID_BITMAP_*`, small black-and-white icons and splash screens) | 105 | 3,361 | under 1% |
| Certificates | 3 | 3,350 | under 1% |
| Other (`ID_BGW200_PARSER_CODE`, `IDR_DEMO_SCRIPT`) | 2 | 3,856 | under 1% |

**Fonts** (stored bytes, inflated bytes):

| Name | Stored | Inflated |
|---|---|---|
| `ID_FONT_CJK_16` | 265,076 | 431,064 |
| `ID_FONT_CHT_14` | 209,281 | 399,248 |
| `ID_FONT_CHS_14` | 106,551 | 239,348 |
| `ID_FONT_HIRAKATA_16` | 2,660 | 6,936 |
| `ID_FONT_ZURICH_32` | 3,903 | 13,980 |
| `ID_FONT_ZURICH_16`, `_LITE_16`, `_GEN_PUNC_16`, `_GEN_PUNC_32`, `ID_FONT_EXTENTS_ZURICH_32` | small | |
| `ID_FONT_FIXED_8`, `_FIXED_16`, `_FIXED_GEN_PUNC_8` | small | |
| `ID_FONT_MS_SANS_SERIF_16`, `_GREEK_CYRILLIC_16`, `_CJK_COMPAT_16`, `_HALFWIDTH_FORMS_16`, `ID_FONT_HANFORD_LCD_BITMAP` | small | |

The three CJK fonts alone are 580,908 stored bytes, which is 62% of the whole resources chunk.

**Microcode** (stored bytes): `ID_BGW211_MICROCODE` 119,192, `ID_BGW200_MICROCODE` 63,708, `ID_AGERE_MICROCODE_4` 25,440, `ID_AGERE_MICROCODE_3` 3,619, plus `ID_AGERE_MICROCODE_1` and `_2`, `ID_BROADCOM_MICROCODE` and `ID_DECODER_MICROCODE`. The names suggest firmware for several Wi-Fi chips and the audio decoder.

**Certificates:** `ID_WMDRM_DEVICE_CERT`, `ID_APPLE_ITUNES_CERT` and `ID_APPLE_FAIRPLAY_CERT`. These are third-party device certificates. Keep the image, and anything rebuilt from it, private.

### Fonts, graphics and text, in their own documents

The three biggest resource groups are described in separate documents:

- **[Firmware_Fonts.md](Firmware_Fonts.md):** the font format (fully decoded), the characters each of the 16 fonts covers, and every font drawn, including Japanese and Chinese.
- **[Firmware_Graphics.md](Firmware_Graphics.md):** the 105 black-and-white bitmaps: their format, the groups, and all 104 decoded pictures drawn.
- **[Firmware_Strings.md](Firmware_Strings.md):** the 764 messages in 11 languages, with the format, the key groups and the authors' own comments.
- **[Firmware_Servers_and_Presets.md](Firmware_Servers_and_Presets.md):** the servers and services named in the main program, what the unit reports, the embedded web pages, and where radio presets are stored.
- **[Firmware_Map.html](Firmware_Map.html):** an interactive storage map of the whole image (open in a browser). Hover or click a block for what it holds, open the main program or the 137 resources, and see how the file compares with the flash.

All 137 resources, the loader and the main program are also saved as files in `documentation/firmware/` (`rom-map/resources/`, `bitmaps/`, `webpages/`, `loader.bin`, `main.bin`; see `rom-map/resources/_index.tsv`).

### Other resources

- **`IDR_DEMO_SCRIPT`** (6,755 bytes inflated): a UTF-8 text script for demo mode on retail demo units, with sections per model (`begin M500`, `begin M1000`, and so on).
- **`ID_BGW200_PARSER_CODE`** (4,428 bytes inflated): starts with a repeating `40 f1 9f e5` pattern. That is the ARM instruction `ldr pc, [pc, #0x140]`, repeated like a vector table, so this looks like ARM code for the BGW200 Wi-Fi chip rather than Blackfin code (**inferred**).
  - *Update 20 December 2026:* **confirmed** as a small ARM start-up program that runs at `0x26000` on the BGW200. The main program byte-swaps it and sends it over SPI before the microcode ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 8).
- **Microcode resources** (`ID_*_MICROCODE`): not looked at beyond their sizes.
  - *Update 20 December 2026:* how each is loaded, the Agere part headers and the BGW211 start-up handshake are in [MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 8.
  - *Update 17 December 2026:* identified: Philips BGW200 build 7.14.05.26.06 (26 May 2006), BGW211 (11 July 2006), and Agere Hermes II images for CF Wi-Fi cards. `ID_BROADCOM_MICROCODE` and `ID_DECODER_MICROCODE` are packed. See [Firmware_Further_Findings.md](Firmware_Further_Findings.md), sections 4 and 5.

## What the main program contains

Found by reading strings and the address loads in `main.bin`. This document did not disassemble the code. A separate trace of the update code is in [UPDATER-FINDINGS.md](UPDATER-FINDINGS.md).

- **Load address `0x114d0`:** file offset plus `0x114d0` gives the memory address.
  - *Correction 17 December 2026:* this is exact only inside boot record 37 (file `0x23eb26` to `0x24eb24`), where most strings are. Every 10-byte record header changes the sum, and for code (records 1 to 31) memory address is close to the file offset itself. See [Firmware_Further_Findings.md](Firmware_Further_Findings.md), section 1.
- **Code and data:** code is spread through the first 0x1d0000 bytes of the file, and most of the text strings sit from about 0x220000 onwards.
- **Update code:** file offsets `0x57fcc` to `0x59cf8` hold the update check and download code (it uses `mymac`, `myver`, `Url`, `Versionnumber`, `Md5sum`, `Bytesize`, `PromptUrl` and names `UPDATE.ROK`). Offsets `0x5f7f6` to `0x60040` hold the update steps and error names, repeated several times.
- **Shell:** 33 commands, including `softwareupgrade`, `font`, `romcheck` and `memstat`. The firmware also contains commands that are switched off on the M2000 tested (`flashburn`, `flashverify`, `flashprotect`, `httpget`, `md5`, `nandimage`, `nandverify`, `idnand` and others). They answer "command not found".
- **Other protocols present:** RCP (149 commands, port 5555), UPnP, iTunes-related code (there are Apple certificates in the resources), a web server and a built-in demo-unit updater (`demojuicer.bin`, `rokudemo.lib`).
- **Storage prefixes:** the code knows `sd:/`, `cf:/` and `nand:/`.
- **Embedded web-page pictures (not decoded):** 22 GIF headers (`GIF89a` or `GIF87a`) sit together at file offsets 0x1efddc to 0x1ff6aa. They are 13 small images of 41 by 42 or 40 by 42 (10 and 3; all about 1 KB except one of about 6 KB), three banners of 700 by 100 (about 7, 12 and 18 KB in the file) and six icons of 48 by 48. They look like the buttons, banner and icons of the unit's built-in web pages. A normal GIF decoder cannot read them: the headers are fine (a 64-colour palette in the first one), but the image data does not run to a proper end, so they may be stored cut up or in some wrapped form. Not worked out.
  - *Update 17 December 2026: decoded.* They are stored in chunks of up to 496 bytes, each starting with a 2-byte big-endian length, which is what broke ordinary readers. All 22 decode; the 13 player buttons match the files the M2000 serves byte for byte. They are the web server's player buttons, banners and model icons (including a "miuro" MR100 icon and a "Roku POWERED" banner). See [Firmware_Further_Findings.md](Firmware_Further_Findings.md), section 2, and `webpages/decoded/pictures/`.
- **Embedded web pages:** there is HTML and CSS text near 0x205523 and 0x20c470 (for example `font-family: verdana,arial,helvetica,sans-serif`), the unit's own web pages.
- **Hard-coded addresses:** `soundbridgeupgrade.rokulabs.com` (update check and a usage report to `/cgi-bin/debug4`), `time.rokulabs.com`, `services1.radioroku.com` and several `www.rokulabs.com` pages. These services are gone or unreliable.

## Sizes and where the image sits in flash

| Fact | Source |
|---|---|
| Rom 0 is 512 KB (8 sectors of 64 KB), an ST M25P40 serial flash, and holds the "safe mode" boot software | `romcheck` and strings on the M2000 |
| Rom 1 is 2 MB (32 sectors of 64 KB) | `romcheck` on the M2000 |
| Settings live in a separate flash ("CascadeSettings") | strings |
| The update check rejects anything advertised above about 1,900,544 bytes (29 sectors) | Tests on the M2000, 13 December 2026 |
| Everything before the resources (header, loader and main program) is 1,441,476 bytes | this document |
| Whole `update.rok` is 2,393,476 bytes, which is more than Rom 1 can hold | |

The resources chunk (about 952 KB) cannot be in Rom 1 together with the loader and main program, because the total is larger than 2 MB. Where the resources actually live on the unit is **not known** (**inferred** possibilities: another flash chip, or not stored in this form).

Sizes of the image with parts taken out, built in memory only and never written to a file:

| Variant | Size | Against 1,900,544 |
|---|---|---|
| As shipped | 2,393,476 | 492,932 over |
| Without the three CJK fonts | 1,812,336 | 88,208 under |
| Also without `ID_BGW200_MICROCODE`, `ID_AGERE_MICROCODE_3` and `_4` | 1,719,340 | 181,204 under |

None of these has been tried on a unit. The firmware may fail if a resource it looks up is missing.

## Not yet known

*Revised 19 December 2026.* Questions answered since this list was first written are listed after it, with where each answer is.

**Contents not identified**

- `ID_FONT_HANFORD_LCD_BITMAP` (608 bytes) and `ID_DECODER_MICROCODE` (1,760 bytes): near-random contents, and the code never looks them up by these plain names. They may be among the resource names the protected routine stores scrambled ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 4).
- What the protected routine does with the three resources it collects (`ID_FONT_EXTENTS_ZURICH_32`, `ID_BITMAP_PROGRESS_ANIM`, `ID_BROADCOM_MICROCODE`). It looks like key handling, probably for the DRM certificates, and was deliberately not followed.
- A few tables not matched to any standard: WMA's Huffman decoding tables (stored in a form unlike FFmpeg's), three WMA gain-style tables, two sparse AAC tables, the exact filter layout of the sample-rate converter blocks, and six random-looking WMA records left alone as possible DRM data ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 10). Which C++ class each method table belongs to cannot be found from this file, because the program stores no class names (section 8).

**Behaviour not fully traced** (the code is now readable: [MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md))

- A complete table of which screen uses which font family. Font choices are stored on display objects at run time, often through virtual calls; what the code shows directly, including when families 1 and 3 are offered, is in section 1.

**Needs a unit or another file**

- What writes the safe-mode marker. Nothing in `update.rok` does; it is probably the 512 KB safe-mode boot chip, which is not in this file ([LOADER-IMAGE.md](LOADER-IMAGE.md)).

- What the resources chunk is used for at install time and where it ends up on the unit, and so how the M2000's firmware fits in its 2 MB flash.
- Whether the M1000 and M1001 accept this same image and what their size limits are.
- Whether the image on the unit's chips matches this file byte for byte. A hardware read of the flash chips is the only way to check.
- Whether the updater installed on a unit is the same code as the one in this file (the checks below are read from this file's code).

### Answered since this list was first written

- **The 22 embedded GIFs:** stored in chunks of up to 496 bytes; all decode ([Firmware_Further_Findings.md](Firmware_Further_Findings.md), section 2).
- **Font header bytes 2 and 3:** the widest character, and the width of the box drawn for a missing character. Offsets 12 and 14 are also known: the script code and the number of table entries ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 2).
- **`ID_FONT_EXTENTS_ZURICH_32`:** not a font or size data. Its bytes are only collected for the protected routine, as are those of `ID_BITMAP_PROGRESS_ANIM` and `ID_BROADCOM_MICROCODE` (section 4 of the same document).
- **Korean and other scripts:** no font covers them. The M2000 shows an empty box, and the code draws one for any character no font in the family has (section 1 of the same document, and [Firmware_Notes.md](Firmware_Notes.md)).
- **Missing fonts:** a missing font resource is left out of its family and start-up carries on (sections 3 and 3a of the same document).
- **Missing resources of every kind** (19 December 2026): every caller of `resource_find` and of the bitmap loader was read. A missing bitmap is not drawn, a missing font is left out, a missing Wi-Fi microcode stops only that Wi-Fi module, and a missing certificate turns off its feature; only `IDR_SOUNDBRIDGE_STRINGS` is essential. Bitmaps total 3.4 KB, so only dropping the three CJK fonts (581 KB) would bring the file under the 2 MB chip's limit ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 3a).
- **What checks a rebuilt resources chunk** (19 December 2026): not the loader, which reads only the first header and the main chunk (tags, sizes, memory bounds, both CRC32s). The main program finds the resources by walking the chunk headers and checks only the tags, the index's tag, version and count, and each resource's inflated size (a wrong size is an assertion failure). The resources chunk's CRC32 is never checked on the unit ([LOADER-IMAGE.md](LOADER-IMAGE.md), "What the loader checks at start-up"; [MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 3b).
- **Header fields** (19 December 2026): field 1 of the main header (`0x2ce014`) is the end of the loaded program; the loader keeps its unpacking area above it. `0x00FF0000` in the first header is the top of the memory the loader may use. Bit 15 of a chunk's control value marks the last chunk ([UPDATE-HEADER.md](UPDATE-HEADER.md)).
- **The `SR_` message groups** (19 December 2026): `SR_PS_` presets, `SR_UP_` the format line of a track's details, `SR_SW_` the first-run setup wizard, `SR_SM_` the standby clock ([Firmware_Strings.md](Firmware_Strings.md)).
- **Loader labels and flags** (19 December 2026): `Evesham` picks an OEM start-up logo from the brand text in the last 256 bytes of flash. `1.2.2` is the zlib version. Control bit 4 is the Blackfin boot-stream "ignore block" flag and bit 15 "final block", which is why every `UKOR` header is skipped when booting ([LOADER-IMAGE.md](LOADER-IMAGE.md), "Evesham, 1.2.2 and the boot flags").
- **`WMM`** is the Wi-Fi Media Module, one of the products in the text resource ([MAIN-IMAGE.md](MAIN-IMAGE.md)).
- **Font header bytes 48–51**: a source size in tenths of a point and a small adjustment, not read by the firmware (inferred; [MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 2).
- **The extra bytes after 40 of the bitmaps** are zero padding: every bitmap stores its columns rounded up to a multiple of 8, and the firmware never reads the padding ([Firmware_Graphics.md](Firmware_Graphics.md)).
- **The five unidentified data areas** (19 December 2026). The first is the start of the program's global variables. The 118 KB area holds the C++ method tables and module data, plus AES encryption tables at its end. The 16 KB area is the MP3 decoder's tables. The 168 KB area holds C library data, about 97 KB of sample-rate-converter coefficients, WMA decoder tables and scheduler data. The "last 9.5 KB" is zeroed variables followed by the 3.4 KB of code that runs from on-chip memory ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 7).
- **The MP3 decoder's tables** (20 December 2026): all matched to the MPEG audio standards. They are the 32 Huffman code tables and their linbits, the scale-factor bands for all nine sample rates including MPEG-2.5, n^(4/3), pretab, slen, intensity-stereo ratios, and the sample-rate, bitrate and frame-size tables. Only the decoder at `0xec3e2`–`0xf4d70` uses them ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 9).
- **The other audio tables** (20 December 2026). The AAC decoder (code at the start of the program) and its tables are matched to the AAC standard, including the sample-rate rows, band edges and TNS coefficients. WMA's critical bands, LSP codebook, sine/cosine and other number tables and 15 ASF object GUIDs are identified. The sample-rate converter has ten coefficient blocks (about 97 KB, not 67 KB), one per input rate from 8 to 96 kHz ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 10).
- **The MP3 IMDCT and synthesis windows** are confirmed against the standard's formulas and table (section 9 of the same document).
- **The `ID_BGW211_MICROCODE` header**: the file is a chain of 63 ARM load records, each with a length, a type and a load address (section 8).
- **When the Text Size menu offers families 1 and 3**: `FIXED_8` only for Western menu languages, `ZURICH_32` only on displays 32 pixels tall (inferred; [MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 1).
- **What the updater checks before flashing** (19 December 2026): setup done, no update already running or awaiting reboot, no music server connected, size, and MD5 (plus the trailer's first ten bytes on the card route). No model, version, signature or structure check before the chip is erased ([UPDATER-FINDINGS.md](UPDATER-FINDINGS.md), "What the updater checks before it erases the flash").
- **The update code:** traced in [UPDATER-FINDINGS.md](UPDATER-FINDINGS.md). `checklocal` only looks for a file named `UPDATE.ROK` in the root of each mounted volume; the copy, footer and MD5 checks come later. The whole program is now disassembled, so the rest can be read in context.
- **The main font is a user setting.** The Display Settings "Text Size" menu writes `SB_FONT_ID` and `SB_TWO_LINE_FONT_ID` and applies the choice through `font_copy_into_family_2`, so the main display font can be changed from the unit's own menu, offered as fonts 10, 11, 12 and 14 ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 1).
- **The hidden shell commands** are unlocked by the `mfg` command, which checks the MD5 of its argument against a stored digest and then registers the separate command list. They are compiled into this build, not left out ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 5).

## Method

The loader, chunk and resource structure were read with short Python scripts. The checksums were matched against standard CRC32 and MD5. The 154 bytes of padding were found by rebuilding the file and comparing, and the load address by matching Blackfin address-load instruction pairs (`Rn.L`, `Rn.H`) against string positions. Everything can be repeated from the two files in `firmware/`.
