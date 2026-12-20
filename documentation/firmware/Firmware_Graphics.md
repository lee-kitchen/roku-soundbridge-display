# SoundBridge firmware graphics

The small black-and-white pictures in the 3.0.44 image: the format they are stored in, what each group is for, and what they look like.

Part of the firmware documentation: [Firmware_Image_Format.md](Firmware_Image_Format.md) (the file layout and overview), [Firmware_Fonts.md](Firmware_Fonts.md) and [Firmware_Strings.md](Firmware_Strings.md). Written 15 December 2026, from reading `firmware/update.rok` only; no unit was involved. **Confirmed** means checked against the file; **inferred** means a reading of the evidence that has not been proved.

## Graphics (bitmap resources)

105 resources named `ID_BITMAP_*` are small black-and-white pictures: playback controls, icons, the splash screens and so on. 104 of them are decoded and were rendered to a picture to check.

**Format (confirmed by rendering):**

- A 4-byte header: width in pixels (16-bit), then the height in bytes (16-bit), so the height in pixels is that number times 8.
- Then the pixels as **columns**, left to right. Each column is that many bytes, with the top pixel in the highest bit of the first byte and 1 meaning lit.
- Example: `ID_BITMAP_SMALL_PLAY` is 36 bytes: the header `10 00 02 00` (16 wide, 2 bytes = 16 tall) followed by 16 columns of 2 bytes.
- 40 of the 104 decoded bitmaps have a few **extra bytes after the columns** (1 to 14 bytes, and 3 on most of the `IT_LCD` ones). **They are zero padding** (checked 19 December 2026): every one of the 104 bitmaps stores its columns rounded up to a multiple of 8, and the extra columns are all zero. A 5-wide `IT_LCD` icon holds 8 columns, and the 103-wide `LARGE_ROKUSPLASH` holds 104. The 64 bitmaps without extra bytes are already a multiple of 8 wide. **The firmware never reads the padding.** The loader `0x78be2` keeps only a pointer to the pixels (header + 4), the width (bytes 0–1) and the height (bytes 2–3 × 8). Every routine that draws or copies a bitmap stays within width × height, and none looks at the resource's length. So they can be dropped or left as they are in a replacement bitmap ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 3a).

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

*Update 17 December 2026:* it is one of five resources that were already packed before the image was built (stored with no zlib compression, contents near-random). See [Firmware_Further_Findings.md](Firmware_Further_Findings.md), section 4.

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

These pictures are Roku's artwork (the splash logos include the Roku name and logo). The PNG files are in `images/` next to this file. They can be redrawn at any time from `firmware/update.rok` with the format above.

## Extracted files

Each decoded bitmap is saved as its own PNG in `documentation/firmware/bitmaps/` (104 files, at actual size), and the inflated data of every resource is in `documentation/firmware/rom-map/resources/ID_BITMAP_*.bin`.

There are also 22 GIF images inside the main program (the unit's web pages), which are **not** decoded. They are described in [Firmware_Image_Format.md](Firmware_Image_Format.md) under "What the main program contains".
