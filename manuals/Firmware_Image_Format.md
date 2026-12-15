# SoundBridge firmware image: what is known about its contents

Subject: the SoundBridge 3.0.44 software image, as `firmware/update.rok` (2,393,476 bytes) and its unpacked main program `firmware/x/main.bin` (2,811,710 bytes).
Written 15 December 2026. Everything here comes from reading the two files. No unit was involved in any of it, and nothing was flashed.

This document describes the image itself. For how a unit installs an update, the size limit and what was tried on the M2000, see [Firmware_Notes.md](Firmware_Notes.md).

Confidence: where a statement is marked **confirmed**, it was checked against the file (a checksum matched, or the file rebuilds byte for byte). Where it says **inferred**, it is a reading of the evidence that has not been proved.

## At a glance

| Item | Value |
|---|---|
| Version | 3.0.44 (the version string is in the image) |
| File size | 2,393,476 bytes |
| MD5 of the whole file | `1d6c6bb1bdc055b2026bb72a834c6960` |
| Processor of the main program | Blackfin (little-endian) |
| Main program, inflated | 2,811,710 bytes, loaded at address `0x114d0` (**confirmed** by 754 address loads that line up with strings) |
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
| 1 | 0x2ce014 = 2,940,948 | Most likely the program's memory footprint (**inferred**). It is 129,238 bytes more than the inflated size |
| 2 | 0x157e70 = 1,408,624 | Length of the zlib stream |
| 3 | 0xbe074263 | CRC32 of the zlib stream (**confirmed**) |
| 4 | 0x2ae73e = 2,811,710 | Inflated size |
| 5 | 0x10ab0e01 | CRC32 of the inflated image (**confirmed**) |

The inflated image is exactly `firmware/x/main.bin`.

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

### Font character coverage

Each font's header holds the first and last character code it covers (Unicode values), and a name. Read from the headers of all 16 character fonts:

| Resource | Characters covered | Name in header | Used for (**inferred** from the range) |
|---|---|---|---|
| `ID_FONT_FIXED_8` | U+0020 to U+00FF | Fixed8 | Western text, 8-pixel fixed font |
| `ID_FONT_FIXED_16` | U+0020 to U+00FF | Fixed16 | Western text, 16-pixel fixed font |
| `ID_FONT_FIXED_GEN_PUNC_8` | U+2000 to U+206F | Fixed8 | General punctuation (dashes, quotes, bullets) |
| `ID_FONT_ZURICH_16` | U+0020 to U+00FF | ZurichBold16 | Western text, the main bold display font |
| `ID_FONT_ZURICH_LITE_16` | U+0020 to U+00FF | ZurichLite16 | Western text, lighter weight |
| `ID_FONT_ZURICH_32` | U+0020 to U+00FF | ZurichBold32 | Western text, large |
| `ID_FONT_ZURICH_GEN_PUNC_16` and `_32` | U+2000 to U+206F | ZurichCnBT120, ZurichCnBT32 | General punctuation for the Zurich fonts |
| `ID_FONT_MS_SANS_SERIF_16` | U+0020 to U+00FF | SansSerif16 | Western text, sans-serif |
| `ID_FONT_GREEK_CYRILLIC_16` | U+0370 to U+046F | MicrosoftSansSerif16 | Greek and Cyrillic |
| `ID_FONT_HIRAKATA_16` | U+3000 to U+30FF | KochiGothic16 | Japanese punctuation, hiragana and katakana |
| `ID_FONT_HALFWIDTH_FORMS_16` | U+FF60 to U+FF9F | KochiGothic16 | Half-width katakana |
| `ID_FONT_CJK_16` | U+4E00 to U+9FFF | KochiGothic16 | Han characters (Japanese style) |
| `ID_FONT_CHS_14` | U+3000 to U+9FFF | Arphic (simplified) | Simplified Chinese |
| `ID_FONT_CHT_14` | U+3000 to U+9FFF | Arphic (traditional) | Traditional Chinese |
| `ID_FONT_CJK_COMPAT_16` | U+FE30 to U+FFE5 | Arphic | CJK compatibility and full-width forms |

- **No font covers Korean.** Hangul (U+AC00 to U+D7A3) is outside every range above, so Korean text probably shows as blanks or placeholders (**inferred**, not tried).
- **No font covers** Arabic, Hebrew, Thai, Hindi and similar scripts either.
- The Arphic fonts are 13 by 14 pixels; the Kochi Gothic ones are 16.
- **Layout.** Only `ID_FONT_FIXED_16` has been decoded far enough to check: its 3,640 bytes are a 56-byte header followed by 224 characters of 16 bytes each, which looks like one bit per pixel, 8 pixels wide and 16 rows tall (**inferred** from the arithmetic, not rendered). `ID_FONT_FIXED_8` does not fit the same arithmetic, so the layout differs between fonts. The CJK fonts have a different header again.
- **Not decoded:** `ID_FONT_HANFORD_LCD_BITMAP` (608 bytes) and `ID_FONT_EXTENTS_ZURICH_32` (119 bytes). Their inflated contents look like random data (high entropy), which suggests they are stored in a second packing or encoding. They have not been identified.

The shell's `font` command only selects a built-in font by number (`font list` lists them). No way to load a font from outside the firmware was found.

### Graphics (bitmap resources)

105 resources named `ID_BITMAP_*` are small black-and-white pictures: playback controls, icons, the splash screens and so on. 104 of them are decoded and were rendered to a picture to check.

**Format (confirmed by rendering):**

- A 4-byte header: width in pixels (16-bit), then the height in bytes (16-bit), so the height in pixels is that number times 8.
- Then the pixels as **columns**, left to right. Each column is that many bytes, with the top pixel in the highest bit of the first byte and 1 meaning lit.
- Example: `ID_BITMAP_SMALL_PLAY` is 36 bytes: the header `10 00 02 00` (16 wide, 2 bytes = 16 tall) followed by 16 columns of 2 bytes.
- 40 of the 104 decoded bitmaps have a few **extra bytes after the columns** (1 to 14 bytes, and 3 on most of the `IT_LCD` ones). What they hold is not known.

**Sizes:** heights are 8, 16 or 32 pixels. Widths run from 4 to 103 pixels. The biggest is `ID_BITMAP_LARGE_ROKUSPLASH` at 103 by 32.

| Name pattern | Count | Size in pixels | What it is |
|---|---|---|---|
| `SMALL_*` | 10 | 8 to 90 wide, 16 tall | Transport buttons (fast forward, pause, play, rewind, stop), album, folder and song icons, and the small Roku and "bridge" splash logos |
| `LARGE_ROKUSPLASH` | 1 | 103 by 32 | The large "Roku" splash logo |
| `IT_SMALL_*` | 18 | 8 to 16 wide, 8 tall | Small status icons: play, pause, next, previous, stop, repeat, repeat-one, shuffle, speaker, lock, arrow, check, radio, favourite, unsupported format, song |
| `IT_LARGE_*` | 20 | 4 to 32 wide, 16 tall | The same set at 16 pixels, plus left and right arrows |
| `IT_HUGE_*` | 11 | 6 to 32 wide, 32 tall | The set at 32 pixels: speaker, lock, cross (unsupported format), music note, check, radio waves, heart, left and right arrows |
| `IT_2LCC_*` | 5 | 8 by 16 | Four arrows (left, right, up, down) and a text-entry cursor |
| `IT_LCD_*` | 25 | 5 to 6 wide, 8 tall | Tiny 8-pixel versions of the same icons for the smaller displays |
| `HORZ_LIST_SELECTION_*` | 4 | 8 to 16 | Selection arrows for one-line and two-line displays |
| `BELL_*`, `CLOCK_*`, `UP_DOWN_*`, `RECYCLE_*`, `NARROW_ARROW_*` | 10 | 7 to 17 | Alarm bell, clock, up-down arrows, recycle (repeat) symbol, narrow arrows |

"IT" most likely stands for iTunes, because these icons are for browsing and playing an iTunes library (**inferred** from the name and the music-library icons such as the song note and the favourite heart). The "bridge" logo is named `MBRIDGESPLASH`.

`ID_BITMAP_PROGRESS_ANIM` (75 bytes) does not follow this format and has high-entropy contents. It was not decoded.

**The pictures.** Drawn from the firmware by the decoder above (white pixels are lit pixels, each picture shown on a black background with a thin outline). The labels are the resource names with `ID_BITMAP_` removed.

*Transport buttons, folder/album/song icons and splash logos (`SMALL_*`, `LARGE_*`) at 3 times size:*

![Transport buttons, folder/album/song icons and splash logos (`SMALL_*`, `LARGE_*`) at 3 times size](images/firmware-bitmaps-splash-and-transport.png)

*`IT_SMALL_*`, 8 pixels tall, at 4 times size:*

![`IT_SMALL_*`, 8 pixels tall, at 4 times size](images/firmware-bitmaps-it-small.png)

*`IT_LARGE_*`, 16 pixels tall, at 4 times size:*

![`IT_LARGE_*`, 16 pixels tall, at 4 times size](images/firmware-bitmaps-it-large.png)

*`IT_HUGE_*`, 32 pixels tall, at 4 times size:*

![`IT_HUGE_*`, 32 pixels tall, at 4 times size](images/firmware-bitmaps-it-huge.png)

*`IT_2LCC_*` (16 tall) and `IT_LCD_*` (8 tall), at 4 times size:*

![`IT_2LCC_*` (16 tall) and `IT_LCD_*` (8 tall), at 4 times size](images/firmware-bitmaps-it-lcd-and-2lcc.png)

*Selection arrows, bell, clock, up-down, recycle and narrow arrows, at 4 times size:*

![Selection arrows, bell, clock, up-down, recycle and narrow arrows, at 4 times size](images/firmware-bitmaps-other.png)

These pictures are Roku's artwork (the splash logos include the Roku name and logo). The PNG files are in `manuals/images/` on this computer only: the project's `.gitignore` already leaves out `images/` and the `firmware/` folder, as material that belongs to others, so **the pictures are not in the GitHub repository and show as broken links when this file is viewed there**. They can be redrawn at any time from `firmware/update.rok` with the format above.

### Languages and text

`IDR_SOUNDBRIDGE_STRINGS` is a plain-text file (UTF-8, 392,362 bytes inflated). It has **764 message keys**, each named like `SR_WELCOME_MESSAGE`, and each key has **11 translations**:

| Code | Language |
|---|---|
| `eng` | English |
| `ger` | German |
| `spa` | Spanish |
| `fre` | French |
| `que` | French (Quebec; the entry I checked was the same as English) |
| `ita` | Italian |
| `dut` | Dutch |
| `swe` | Swedish |
| `jpn` | Japanese |
| `cht` | Traditional Chinese |
| `chs` | Simplified Chinese |

The text uses 1,275 distinct non-ASCII characters. **This is what the CJK fonts are for:** the Japanese and both Chinese menu languages need them, apart from showing song titles. There is no Korean menu language and no Korean font.

The file starts with a note, "Keep small. See Docs.", which suggests the authors knew this resource was heavy.

### Other resources

- **`IDR_DEMO_SCRIPT`** (6,755 bytes inflated): a UTF-8 text script for demo mode on retail demo units, with sections per model (`begin M500`, `begin M1000`, and so on).
- **`ID_BGW200_PARSER_CODE`** (4,428 bytes inflated): starts with a repeating `40 f1 9f e5` pattern. That is the ARM instruction `ldr pc, [pc, #0x140]`, repeated like a vector table, so this looks like ARM code for the BGW200 Wi-Fi chip rather than Blackfin code (**inferred**).
- **Microcode resources** (`ID_*_MICROCODE`): not looked at beyond their sizes.

## What the main program contains

Found by reading strings and the address loads in `main.bin`. The code itself has not been disassembled, because no Blackfin disassembler is available here.

- **Load address `0x114d0`:** file offset plus `0x114d0` gives the memory address.
- **Code and data:** code is spread through the first 0x1d0000 bytes of the file, and most of the text strings sit from about 0x220000 onwards.
- **Update code:** file offsets `0x57fcc` to `0x59cf8` hold the update check and download code (it uses `mymac`, `myver`, `Url`, `Versionnumber`, `Md5sum`, `Bytesize`, `PromptUrl` and names `UPDATE.ROK`). Offsets `0x5f7f6` to `0x60040` hold the update steps and error names, repeated several times.
- **Shell:** 33 commands, including `softwareupgrade`, `font`, `romcheck` and `memstat`. The firmware also contains commands that are switched off on the M2000 tested (`flashburn`, `flashverify`, `flashprotect`, `httpget`, `md5`, `nandimage`, `nandverify`, `idnand` and others). They answer "command not found".
- **Other protocols present:** RCP (149 commands, port 5555), UPnP, iTunes-related code (there are Apple certificates in the resources), a web server and a built-in demo-unit updater (`demojuicer.bin`, `rokudemo.lib`).
- **Storage prefixes:** the code knows `sd:/`, `cf:/` and `nand:/`.
- **Embedded web-page pictures (not decoded):** 22 GIF headers (`GIF89a` or `GIF87a`) sit together at file offsets 0x1efddc to 0x1ff6aa. They are 13 small images of 41 by 42 or 40 by 42 (10 and 3; all about 1 KB except one of about 6 KB), three banners of 700 by 100 (about 7, 12 and 18 KB in the file) and six icons of 48 by 48. They look like the buttons, banner and icons of the unit's built-in web pages. A normal GIF decoder cannot read them: the headers are fine (a 64-colour palette in the first one), but the image data does not run to a proper end, so they may be stored cut up or in some wrapped form. Not worked out.
- **Embedded web pages:** there is HTML and CSS text near 0x205523 and 0x20c470 (for example `font-family: verdana,arial,helvetica,sans-serif`), the unit's own web pages.
- **Hard-coded addresses:** `soundbridgeupgrade.rokulabs.com` (update check and a usage report to `/cgi-bin/debug4`), `time.rokulabs.com`, `services1.radioroku.com` and several `www.rokulabs.com` pages. These services are gone or unreliable.

## Sizes and where the image sits in flash

| Fact | Source |
|---|---|
| Rom 0 is 512 KB (8 sectors of 64 KB), an ST M25P40 serial flash, and holds the "safe mode" boot software | `romcheck` and strings on the M2000 |
| Rom 1 is 2 MB (32 sectors of 64 KB) | `romcheck` on the M2000 |
| Settings live in a separate flash ("CascadeSettings") | strings |
| The update check rejects anything advertised above about 1,900,544 bytes (29 sectors) | Tests on the M2000, 13 December 2026 |
| Loader plus main program is 1,441,442 bytes (stored) | this document |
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

- What the resources chunk is used for at install time, and where it ends up on the unit.
- What field 1 of the main program header (0x2ce014) really is.
- The full layout of each font, and whether any of the fonts other than `FIXED_16` follow the same format.
- What the extra bytes after the pixel columns in 40 of the bitmaps are, and how `ID_BITMAP_PROGRESS_ANIM`, `ID_FONT_HANFORD_LCD_BITMAP` and `ID_FONT_EXTENTS_ZURICH_32` are packed.
- How the 22 embedded GIFs in the main program are stored, and whether there are other embedded pictures.
- Whether Korean, or any other script outside the list above, displays at all.
- What happens if a resource is missing or changed (nothing of the kind has been tried).
- Whether the M1000 and M1001 accept this same image and what their size limits are.
- Whether the image on the unit's chips matches this file byte for byte. A hardware read of the flash chips is the only way to check.
- The behaviour of the update code itself (RAM or storage buffering, what `checklocal` reads). This needs a Blackfin disassembler.

## Method

The loader, chunk and resource structure were read with short Python scripts. The checksums were matched against standard CRC32 and MD5. The 154 bytes of padding were found by rebuilding the file and comparing, and the load address by matching Blackfin address-load instruction pairs (`Rn.L`, `Rn.H`) against string positions. Everything can be repeated from the two files in `firmware/`.
