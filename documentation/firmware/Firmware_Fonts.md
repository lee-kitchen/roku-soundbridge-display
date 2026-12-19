# SoundBridge firmware fonts

How the 3.0.44 image stores its fonts, which characters each one covers, and what they look like drawn.

Part of the firmware documentation: [Firmware_Image_Format.md](Firmware_Image_Format.md) (the file layout and overview), [Firmware_Graphics.md](Firmware_Graphics.md) and [Firmware_Strings.md](Firmware_Strings.md). Written 15 December 2026, from reading `firmware/update.rok` only; no unit was involved. **Confirmed** means checked against the file; **inferred** means a reading of the evidence that has not been proved.

## Font character coverage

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

- **No font covers Korean.** Hangul (U+AC00 to U+D7A3) is outside every range above, so Korean text cannot be drawn. *Update 19 December 2026:* the M2000 showed an empty box for Hangul, and the code draws a box for any character no font in the family has (see [MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 1).
- **No font covers** Arabic, Hebrew, Thai, Hindi and similar scripts either.
- **Layout:** decoded, see "Font format" below. The Arphic fonts (`CHS_14`, `CHT_14`, `CJK_COMPAT_16`) are 13 columns wide; the others vary.
- **Not decoded:** `ID_FONT_HANFORD_LCD_BITMAP` (608 bytes) and `ID_FONT_EXTENTS_ZURICH_32` (119 bytes). Their inflated contents look like random data (high entropy), which suggests they are stored in a second packing or encoding. They have not been identified.
  - *Update 19 December 2026:* the code does not use `ID_FONT_EXTENTS_ZURICH_32` as a font or as widths. It only copies its bytes into a buffer that a protected routine reads; `ID_FONT_HANFORD_LCD_BITMAP` is never looked up by its plain name. See [MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 4.
  - *Update 17 December 2026:* both are stored in the update as zlib "stored" blocks (exactly 11 bytes of overhead, no compression), so they were already packed or encrypted before the image was built. Standard decompressors and short XOR keys do not open them. See [Firmware_Further_Findings.md](Firmware_Further_Findings.md), section 4.

The shell's `font` command only selects a built-in font by number (`font list` lists them). The numbers are the font families the firmware builds at start-up; [MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md) section 1 lists which fonts make up each one. No way to load a font from outside the firmware was found.

## Font format (decoded, confirmed by drawing every font)

Every character font follows one scheme. A 56-byte header, then a table, then the pixel columns. All numbers are little-endian.

| Offset | Size | Meaning |
|---|---|---|
| 0 | 1 | Fixed glyph width in pixels (8 for `FIXED_16`, 6 for `FIXED_8`), or 0 for a proportional font |
| 1 | 1 | Height in pixels (8, 16 or 32) |
| 2, 3 | 1 each | Byte 2 is the widest character in pixels; byte 3 sets the width of the box drawn for a missing character (read from the code on 19 December 2026, see [MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md) section 2). Not needed to draw the font |
| 4 | 4 | First character code |
| 8 | 4 | Last character code |
| 16 | 32 | Font name as text (`ZurichBold16`, `Fixed8`, `KochiGothic16`, ...), padded |
| 12, 14 | 2 each | Script code (0 Western, 1 traditional Chinese, 2 simplified Chinese, 3 Japanese, 200 shared) and the number of table entries, which must equal last − first + 1 (19 December 2026, see [MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md) section 2) |
| 52 | 4 | **Step size** `q`: how many columns one table unit stands for. 1 for most fonts, 4 for `CJK_16`, 13 for `CHS_14` and `CHT_14` |
| 56 | 2 x N | The table (N = last - first + 1). It is absent in the two fixed-width fonts, `FIXED_8` and `FIXED_16` |
| after the table | | The pixel columns |

- **Pixel columns:** each column is `ceil(height / 8)` bytes, the top pixel is the highest bit of the first byte, and 1 is lit. This is the same as the bitmaps.
- **The table:** entry `i` is the position where character `i` ends, counted in steps of `q` columns from the start of the pixel data. So character `i` occupies columns `table[i-1] * q` up to `table[i] * q`, where `table[-1]` is 0. A character whose end equals its start has no picture.
- **Fixed-width fonts:** no table. Character `i` starts at column `i` times the width.
- **Proof it is right:** for all 10 proportional Latin, Greek, kana and punctuation fonts, the size of the data after the table is exactly the last table value times the bytes per column (zero bytes left over). The two Chinese fonts divide exactly into whole 13-column glyphs (6,998 and 13,148). And every font draws readable text (pictures below).
- **Sparse Asian fonts:** the table covers every code point in the range, but most have no picture.

| Font | Code points in range | Characters with a picture | Step `q` |
|---|---|---|---|
| `CHS_14` (simplified Chinese) | 28,672 | 6,998 | 13 (one glyph per step) |
| `CHT_14` (traditional Chinese) | 28,672 | 13,148 | 13 |
| `CJK_16` (Japanese-style Han) | 20,992 | 12,157 | 4 |
| `CJK_COMPAT_16` | 438 | 150 | 1 |
| `HIRAKATA_16` | 256 | 199 | 1 |
| `HALFWIDTH_FORMS_16` | 64 | 63 | 1 |
| `GREEK_CYRILLIC_16` | 256 | 224 | 1 |
| `ZURICH_16`, `_LITE_16`, `MS_SANS_SERIF_16` | 224 | 192 | 1 |
| `ZURICH_32` | 224 | 224 | 1 |
| `FIXED_8`, `FIXED_16` | 224 | 224 | (fixed) |
| `ZURICH_GEN_PUNC_16` and `_32` | 112 | 59 | 1 |
| `FIXED_GEN_PUNC_8` | 112 | 61 | 1 |

The 32 empty characters in the 224-character Western fonts are the control codes 0x80 to 0x9f. In `ZURICH_16`, the Windows-1252 style position 0x85 holds an ellipsis and 0xA4 holds a euro sign, so the 0x80 to 0xFF range is not plain Latin-1.

## The fonts drawn

Drawn from the firmware by the decoder above: white pixels are lit pixels. Like the bitmaps, these are Roku's artwork, kept in `images/` next to this file.

**Western text.** The same sentence in each Western font, at 2 to 4 times size:

![The same sample sentence in the six Western fonts](images/firmware-fonts-western-samples.png)

**Every character of each Western font**, in code order, 16 per row. `ID_FONT_ZURICH_16` (the main bold display font) first:

![ZURICH_16, all characters](images/firmware-font-zurich_16.png)

![ZURICH_LITE_16, all characters](images/firmware-font-zurich_lite_16.png)

![MS_SANS_SERIF_16, all characters](images/firmware-font-ms_sans_serif_16.png)

![ZURICH_32, all characters](images/firmware-font-zurich_32.png)

![FIXED_16, all characters](images/firmware-font-fixed_16.png)

![FIXED_8, all characters](images/firmware-font-fixed_8.png)

**Punctuation, Greek and Cyrillic, half-width katakana, hiragana and katakana, and the compatibility forms.** Only the characters that exist are drawn. The Greek and Cyrillic block (U+0370 to U+046F) also has the archaic and extended letters:

![Punctuation, Greek and Cyrillic, half-width forms, kana and CJK compatibility fonts](images/firmware-fonts-symbols-and-scripts.png)

**Asian text.** Japanese, simplified Chinese, traditional Chinese, Greek and Cyrillic drawn with the firmware's own fonts. The last row tries Korean through the CJK fonts. It comes out completely blank, which confirms that no font has a Hangul glyph (the Latin letters in that row are blank too, only because those fonts hold no Latin):

![Japanese, Chinese, Greek, Cyrillic and Korean sample text](images/firmware-fonts-asian-samples.png)

The decoder is a short Python script kept outside the project (`fontdec.py` in the session scratch folder), like the rebuild script. The two fonts `ID_FONT_HANFORD_LCD_BITMAP` and `ID_FONT_EXTENTS_ZURICH_32` do not follow this layout and are still not decoded.

## Extracted files

Every font resource is saved, inflated, as `documentation/firmware/rom-map/resources/ID_FONT_*.bin`. `documentation/firmware/rom-map/resources/_index.tsv` lists all 137 resources with sizes and MD5s.
