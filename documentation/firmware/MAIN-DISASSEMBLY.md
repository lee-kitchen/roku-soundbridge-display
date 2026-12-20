# The main program, disassembled and annotated

Written 19 December 2026, from `main.bin` only (the inflated main program of the 3.0.44 `update.rok`). Nothing was sent to a SoundBridge and nothing was flashed. **Confirmed** means read directly from the code (or, where it says so, matched against the M2000); **inferred** means a reading of the evidence that has not been proved.

## What was made

The whole main program was disassembled, not just the hand-picked ranges in `updater-disassembly.txt`, and the listing was annotated:

| File | What it holds |
|---|---|
| `annotate_main.py` | The script that lays out the program and annotates the listing (below) |
| `disasm/functions.tsv` | 12,985 functions: start, end, size, name if known, callers, how many times its address is stored in data, and the first strings it uses |
| `disasm/strings.tsv` | 3,875 strings the code loads, each with the functions that use it |
| `disasm/shell-commands.tsv` | 87 shell commands from the command tables: name, handler address, help text |
| `disasm/main-annotated.txt` | The full listing (about 47 MB, 799,018 instructions). **Not stored in git**: make it again as below |

In the listing every function gets a header with its name, its address range, who calls it and where its address is stored in data. Every call shows the name of its target, and every place the code loads the address of a string shows the text.

### Making it again

The disassembler is GNU binutils 2.42 built for `bfin-elf` (the build script used is in `~/bfwork/build.sh`; it runs in WSL Ubuntu and installs to `/opt/bfin`).

```sh
python annotate_main.py layout main.bin disasm
# then, in disasm/ (from WSL):
bfin-elf-objdump -D -z -b binary -m bfin --adjust-vma=0x3c code.bin > code.dis
bfin-elf-objdump -D -z -b binary -m bfin --adjust-vma=0xffa08000 l1.bin > l1.dis
# back in this folder:
python annotate_main.py annotate disasm
```

`layout` walks the 49 boot records ([MAIN-IMAGE.md](MAIN-IMAGE.md)) and places each at its own address, so every address in the outputs is a memory address. It disassembles `0x3c` to `0x1ee9ec` (records 1 to 31, code and some data) and the on-chip L1 code at `0xffa08000` (records 46 to 48). `test_annotate_main.py` checks the layout and the command tables.

### How functions are found and named

There are no symbols in the image, so all of this is **inferred**:

- **Starts:** the targets of `CALL` instructions; every prologue (`LINK`, or a hand-made `[--SP] = RETS`), moved back over the `SSYNC`, register pushes and argument moves the compiler puts in front of it; and code addresses stored in data (C++ virtual-method tables and callback tables) that land just after the end of another function. A function runs to the next start.
- **Names** (151 of 12,985), in order of trust:
  1. 32 read by hand from their code (listed in `KNOWN` in the script; the font, resource, memory, string and MD5 routines found below);
  2. 69 from the shell command tables (`shell_<command>`);
  3. 50 from debug text the function prints, such as `ShellPlayer::OnDisplayStolen()` or `memTestDataBus: ...`, used only when the text names a C++ method or an identifier that no other function prints.
- **Limits:** the sweep is linear, so data inside the code area also comes out as instructions (runs of `ILLEGAL` are data). The compiler sometimes moves `LINK` well into a function, and then the function is split in two (for example `font_set_script_priority` appears as `0x8a2da` and `0x8a308`); a "stored in data" note on such a false start is usually a coincidental number. Calls through pointers (`CALL (P2)`) are not followed, so many functions show no callers. String references are found only where an address is loaded in two halves (`R1.L`, `R1.H`), which is how this compiler loads almost every address.

## Findings

### 1. How the fonts are loaded (confirmed)

`fonts_load_all` (`0x8a3c6`), called once from `Driver_Init`, builds every font at start-up. For each one it allocates a 104-byte font object, looks up the resource **by its name as text** (`"ID_FONT_ZURICH_16"`), reads the header and adds the font to a list. Each font is given a **family number**, and several fonts share one:

| Family | Fonts, in the order they are registered |
|---:|---|
| 1 | `FIXED_8`, `FIXED_GEN_PUNC_8` |
| 2 | `ZURICH_16`, `ZURICH_GEN_PUNC_16`, `HIRAKATA_16`, `CJK_16`, `CHT_14`, `CHS_14`, `CJK_COMPAT_16`, `HALFWIDTH_FORMS_16`, `GREEK_CYRILLIC_16` |
| 3 | `ZURICH_32`, `ZURICH_GEN_PUNC_32`, `HIRAKATA_16`, `CJK_16`, `CHT_14`, `CHS_14`, `CJK_COMPAT_16`, `HALFWIDTH_FORMS_16`, `GREEK_CYRILLIC_16` |
| 10 | `ZURICH_16` |
| 11 | `ZURICH_LITE_16` |
| 12 | `FIXED_16` (only if the resource exists; its bytes are also used as key material, see section 4) |
| 14 | `MS_SANS_SERIF_16` |

`font_find_family` (`0x89520`) also maps family 7 to family 3.

**The family number is the number the shell's `font` command takes. This was checked against the unit:** `cjk_display_test.py` drew Japanese, Chinese and Korean with fonts 1, 2, 3, 11, 12 and 14 on the M2000 ([Firmware_Notes.md](Firmware_Notes.md)). Only fonts 2 and 3 drew the Japanese and Chinese characters, and they are the only families above with the kana and CJK fonts in them.

**The order within a family follows the language.** `font_register` (`0x8a13a`) does not just append: it keeps each family sorted by a priority that depends on the font's **script code** (header offset 12, section 2), with fonts of equal priority kept in the order they were registered. `font_set_script_priority` (`0x8a2da`) sets those priorities: Western 2, the three CJK scripts 1, the shared fonts (punctuation, Greek and Cyrillic, compatibility forms) 0. Called with 1, 2 or 3 it raises that one CJK script to 5. So the three Han fonts, whose ranges overlap, take turns at the front: `CHT_14` for script 1 (traditional Chinese), `CHS_14` for 2 (simplified Chinese), `CJK_16` for 3 (Japanese). With no CJK script chosen, `CJK_16` wins because it was registered first. That the argument follows the menu language is **inferred**; it is called again from `0x8a37c`, which is reached from `0x17967c`.

**How a character is drawn.** `font_draw_char` (`0x899bc`) walks the fonts of the family in that order and uses the first whose first-to-last character range holds the character. So the CJK fonts are fall-backs behind the Western one. If no font in the family has the character, `font_draw_missing_glyph_box` (`0x89864`) draws an empty box instead. This explains the M2000 result that Hangul "showed an empty box" rather than a blank.

**Swapping the main font at run time (confirmed).** `font_copy_into_family_2` (`0x8a1f0`) takes a family number, copies that family's first font into family 2 if it is 16 pixels high, and removes family 2's existing Western font (script 0, covering at least space to `z`). It is reached from the **Display Settings "Text Size" menu**: the setting handlers at `0x1c1e8` and `0x7de68` read and write two stored settings, `SB_FONT_ID` and `SB_TWO_LINE_FONT_ID`, and apply the choice through this routine. The menu text is `SR_DS_TEXT_SIZE` ("Text Size"), and the list of choices is built at `0x7ce2a`, which offers font families **10 (`ZURICH_16`), 11 (`ZURICH_LITE_16`), 12 (`FIXED_16`) and 14 (`MS_SANS_SERIF_16`)**, with 1 (`FIXED_8`) and 3 (`ZURICH_32`) added under conditions. So the main display font is an ordinary user setting, saved to flash and applied at start-up and on change: it can be changed from the unit's own menu, no flashing involved. This also means a replaced `ZURICH_16`, `ZURICH_LITE_16`, `MS_SANS_SERIF_16` or `FIXED_16` resource would show up directly as a Text Size choice.

**Which screens use which family (partly answered, 19 December 2026).** Text is not drawn by naming a font. Each display object holds a family number in a field. The graphics routines read that field and look the family up with `font_find_family`: the methods in the tables at `0x24a81c`–`0x24a878` (`0x756f6`, `0x75c3e`, `0x75c4a`, `0x75cc8`, `0x7657e`), the text-measuring routine `0x76468` (53 callers) and the text-drawing routine `0x79832` (10 callers). The field is mostly filled in when a screen is built or its style changes, often through C++ virtual calls, so a complete screen-by-screen table cannot be read off the code. What the code does show directly:

- **Family 2**, the main 16-pixel font that follows the Text Size setting: dialogs (`0x72f1e`, beside `DialogView`, stores 2 into its font field), the preset messages (`0x10cfc2`, `0x10d70c`, `0x10daa6`) and the setup wizard (`0x161798`, which reads `SB_FONT_ID`). Most menu and browse text goes through the same objects.
- **Family 1** (`FIXED_8`, 8 pixels): the visualizer screens around `0x159fa2`–`0x15b958` (beside the "Oscilloscope" visualizer) and `0x71402`.
- **Family 3** (`ZURICH_32`): also reachable as family 7, which `font_find_family` maps to 3. It is a **Text Size choice on tall displays only**. The menu (`0x7ce2a`) always offers 12, 14, 11 and 10. It adds 3 when the display value read by `0x73a64` (the word at `0x204dc2`) is at least 4 (`0x7d158`–`0x7d16e`). That value is probably the display height in 8-pixel rows, so 4 means a 32-pixel display like the M2000's large one (**inferred**).
- **Family 1 is offered only for Western languages.** The menu adds `FIXED_8` when `0x179d72` returns 1 (`0x7d0fe`–`0x7d112`). That routine compares the current language code with three codes at `0x281d94`–`0x281d9c`, the last of which is `jpn`. It returns 2 for a match and 1 otherwise. So the 8-pixel font, which has no kana or Chinese, is hidden while the menu is in Japanese or Chinese (the other two codes are presumably `cht` and `chs`; only `jpn` was read).
- **Icons follow the font.** The list screens at `0x39a50` and `0xd6cfc` measure their own font (`0x76468`) and pick the `IT_SMALL`, `IT_LARGE` or `IT_HUGE` icon set from the result, so a larger Text Size choice brings larger icons with it.

**Inferred** beyond the constants quoted. For changing the look of the display, the practical answer stands: family 2 (`ZURICH_16`, or whichever Text Size font is chosen) carries almost all text.

### 2. The font header, more of it read (confirmed)

`font_init_from_header` (`0x89f68`) and `font_get_metrics` (`0x895da`) read these header fields. It adds to the table in [Firmware_Fonts.md](Firmware_Fonts.md):

| Offset | Size | Use in the code |
|---|---|---|
| 0 | 1 | Fixed width; 0 means proportional. Returned as the font's fixed width and "is fixed" flag |
| 1 | 1 | Height in pixels. Bytes per column = (height + 7) / 8 |
| 2 | 1 | **Widest character in pixels.** `font_get_metrics` returns the largest value across every font of the family, so layout code can size things to it |
| 3 | 1 | **Used only for the missing-character box**, which is (byte 2 + byte 3 + 1) / 2 pixels wide. Probably a typical character width (8 in `ZURICH_16`, whose widest is 17) (**inferred**) |
| 4, 8 | 4 each | First and last character |
| 12 | 2 | **Script code**, which sets the font's priority in its family (section 1): 0 Western, 1 traditional Chinese (`CHT_14`), 2 simplified Chinese (`CHS_14`), 3 Japanese (`HIRAKATA_16`, `CJK_16`), 200 shared (the punctuation, Greek and Cyrillic, half-width and compatibility fonts). The priority table also has codes 100 and 101, and 100 makes the font object point at a different structure (`0x2057e4`); no font in this image uses either |
| 14 | 2 | **Number of table entries.** For a proportional font it must equal last − first + 1 and must not be 0, otherwise the firmware reports an assertion failure (`assert_failed`). The pixel data starts at 56 + 2 × this value |
| 52 | 2 | Step size `q`. Total columns = last table entry × `q` |

Offsets 48 to 51 (for example `78 00 ff ff` in `ZURICH_16`, `dc 00 fe ff` in `ZURICH_32`) are not read by any of these routines. 0x78 = 120 and 0xdc = 220 may be the design size in tenths of a point (`ZurichCnBT120` is one of the names), but that is a guess.

*Looked at again 19 December 2026.* Across all the fonts, read as two 16-bit values:

| Fonts | Offset 48 | Offset 50 |
|---|---:|---:|
| `ZURICH_16`, `ZURICH_LITE_16`, `ZURICH_GEN_PUNC_16` | 120 | −1 |
| `ZURICH_32`, `ZURICH_GEN_PUNC_32` | 220 | −2 |
| `CJK_16`, `HIRAKATA_16` | 120 | 0 |
| `HALFWIDTH_FORMS_16` | 110 | 0 |
| `MS_SANS_SERIF_16`, `GREEK_CYRILLIC_16` | 100 | 0 |
| `FIXED_8`, `FIXED_16`, `FIXED_GEN_PUNC_8`, `CHT_14`, `CHS_14`, `CJK_COMPAT_16` | 0 | 0 |

The first value fits a source size in tenths of a point (12, 22, 11 and 10 point), set only on fonts converted from outline typefaces; the hand-made fixed fonts and the Chinese fonts have 0. The second is small, negative only on Zurich, and doubles with the size, like a spacing or baseline adjustment. No code was found that reads either, so they look like converter output the firmware ignores. **Inferred**; changing them in a replacement font should have no effect.

### 3. Resources are looked up by name (confirmed)

`resource_find` (`0x17941e`, 20 callers) takes a resource name and returns a pointer and a size. It compares the name with `strcmp` against a table in memory (descriptor at `0x21c648`: entry count at `+0x10`, entries of 84 bytes with the name at `+0x14`). It returns 0 if the name is not there.

**A missing resource is handled at the lookup layer.** `font_construct_from_resource` (`0x8a03a`) leaves the font empty when the lookup fails, and the optional fonts (`FIXED_16`, `EXTENTS_ZURICH_32`) are skipped. The common resource loaders behave the same way: `0x78be2` (25 callers) and the pair `0x1aaeca`/`0x1aaf64` all return a zero or false result when `resource_find` fails, rather than crashing. So a missing resource does not by itself bring the firmware down. What the callers then do with the empty result is in section 3a.

### 3a. What happens when a resource is missing (confirmed, 19 December 2026)

All 26 calls to `resource_find` (in 20 functions) and all calls to the bitmap loader `0x78be2` and its wrapper `0x78c52` were listed with the resource name each one passes, and the code after each was read. The script used is `callers.py` in the session scratch folder; it reads `main-annotated.txt`.

**Bitmaps (131 loads in 30 functions).** The loader `0x78be2` fills a 16-byte bitmap object (data pointer, width, height, flags) and leaves it all zero if the resource is missing. The callers read (for example `0x39a50`) ignore its return value. Every routine that draws or copies a bitmap tests the data pointer first and returns without drawing when it is zero: `0x78926`, `0x790d8`, `0x7929a` and `0x78f3e` (the four drawing routines), `0x78b82` (copy), `0x78c7c` (clear) and `0x78cd2` (free). So **a missing bitmap is simply not drawn**. Its width and height read as 0, so a layout that places text after an icon closes up the gap.

**Fonts.** `font_construct_from_resource` (`0x8a03a`) sets the family field (`+0x18`) to 0 when the lookup fails, and `font_register` (`0x8a13a`) does not add a font with family 0 to any family (it goes to `0x894e8` instead). `fonts_load_all` registers every font this way, so **a missing font is left out of its family** and characters it would have drawn fall through to the next font in the family or to the missing-character box. If every font of a family were missing, `font_find_family` (`0x89520`) would return 0, which its callers may not expect; that case was not followed.

**Everything else:**

| Resource | Where | If missing |
|---|---|---|
| `ID_BGW211_MICROCODE` | `0x2a060` | Prints "Failed to load BGW211 firmware." and returns 0: that Wi-Fi module does not start |
| `ID_BGW200_MICROCODE`, `ID_BGW200_PARSER_CODE` | `0x2ab12`, `0x2affa` | Prints "Failed to load BGW200 firmware." / "BGW200 parser firmware not found." and gives up on that module |
| `ID_AGERE_MICROCODE_1` to `_4` | `0x1b8f30`–`0x1b8fde` (through `0x1795de`) | Returns error 0xff: the Agere Wi-Fi card does not start |
| `ID_BROADCOM_MICROCODE` | `0x1736b2` | Skips adding its bytes to the 1 KB key buffer (section 4) and carries on |
| `ID_BITMAP_PROGRESS_ANIM` | `0x53902` | Skips adding its bytes to the key buffer |
| `ID_BITMAP_SMALL_ROKUSPLASH` (second use) | `0x7c8ac` | Skips `keypool_stir_md5` |
| `ID_APPLE_ITUNES_CERT`, `ID_APPLE_FAIRPLAY_CERT` | `0x633da`, `0x635a4`, `0x63764` | Returns false; the feature that needs the certificate does not work |
| `IDR_DEMO_SCRIPT` | `0x6e210` | Returns without running the retail demo |
| `IDR_SOUNDBRIDGE_STRINGS` | `0x179fee`, `0x17a360`, `0x17a488` | Text lookups fail. This holds every message on the display: **never remove it** |
| Scrambled names | `0x1aaf34`, `0x1aafe0` (names decoded by `0x1aade4`), `0x19b3b6`, `0x19b576` | Part of the protected routine (section 4); not followed |

**What this means for a smaller image.** Nothing in the lookup path crashes when a resource is gone, but removing resources only helps if they are large. The 137 resources take 941,370 bytes in `update.rok` (compressed sizes):

| Group | Bytes in the file |
|---|---:|
| All bitmaps together | 3,361 |
| `ID_FONT_CJK_16`, `ID_FONT_CHT_14`, `ID_FONT_CHS_14` (Chinese and Japanese) | 580,908 |
| `ID_BGW211_MICROCODE`, `ID_BGW200_MICROCODE`, `ID_BGW200_PARSER_CODE` | 184,675 |
| `IDR_SOUNDBRIDGE_STRINGS` (must stay) | 113,724 |
| `ID_AGERE_MICROCODE_1` to `_4` | 31,014 |

The file is 492,932 bytes over the 2 MB chip's limit of 1,900,544. Removing the bitmaps cannot close that gap. Removing the three CJK fonts would: the file would be about 1,812,600 bytes. Chinese and Japanese text would then show as boxes, apart from the kana in `HIRAKATA_16`. The BGW microcode alone (185 KB) is not enough.

**This is not a recommendation to flash such a file.** It shows only that the firmware would not fall over at the missing resources. The main thing still unproven is that this build, which [Firmware_Notes.md](Firmware_Notes.md) takes to be the M1001 build, runs on M2000 hardware at all. (The loader does not read the resources chunk, and the main program reaches resources only by name and the index's offsets: section 3b.) The keyed resources in section 4 (`ID_FONT_FIXED_16`, `ID_BITMAP_SMALL_ROKUSPLASH`, `ID_BITMAP_PROGRESS_ANIM`, `ID_BROADCOM_MICROCODE`, `ID_FONT_EXTENTS_ZURICH_32`) must keep their exact bytes. The updater checks only size and MD5 before erasing the chip ([UPDATER-FINDINGS.md](UPDATER-FINDINGS.md)), so a file that fails at start-up would be found only after the old firmware was gone.

### 3b. How the resources chunk is found and checked (confirmed, 19 December 2026)

The loader never reads the resources ([LOADER-IMAGE.md](LOADER-IMAGE.md), "What the loader checks at start-up"). The main program finds them itself, the first time `resource_find` is called:

1. **Find the chunk** (`0x1792a0`). Starting at offset 0 of the main flash, it reads each 26-byte chunk header. The tag must be `UKOR` (otherwise "Header invalid"). If the next tag is `SERZ` + `1REV`, the resources start 26 bytes further on ("Found the resources at FLASH ROM address %x"). If it is `NUR1` + `EDOM` (the first header), the next chunk is at the offset that header holds. Otherwise the next chunk is at this one + 10 + its length. A chunk with control bit 15 set that is not the resources ends the search with "WARNING: FAILED TO FIND RESOURCES IN FLASH!!!". The chunk is found by walking, not at a fixed address, so it can move if the chunks before it change size.
2. **Read the index** (`0x1790be`). A 12-byte header: tag `DNIR` ("Invalid header tag for index"), version `1REV` ("Invalid version tag for index"), then the count. Then count × 76-byte entries (offset, stored size, inflated size, 64-byte name), which are copied into the 84-byte table `resource_find` searches. The data starts straight after the index, and each offset counts from there.
3. **Read a resource** (`resource_find`, `0x17941e`). Find the name with `strcmp`, read the stored bytes, inflate them (`0x1922ac`) and compare the result with the inflated size in the index. **A mismatch calls `assert_failed`**: unlike a missing name, a wrong size is not handled gracefully.

Only five functions use the table at `0x21c648`: the three above, `fn_17908a` (marks it unusable before an update erases the flash; see [UPDATER-FINDINGS.md](UPDATER-FINDINGS.md)) and `fn_178fc4` (frees the cached copy of a resource, by name, after the BGW Wi-Fi code has loaded its microcode). Nothing reaches a resource by a fixed position.

**Not checked anywhere on the unit:** the resources chunk's own CRC32 (field 2 of its header), its payload length beyond the walk, and the MD5 trailer. The 26-byte header is read but only its tags are compared.

So a rebuilt resources chunk must have correct tags (`UKOR`, `SERZ`/`1REV`, `DNIR`/`1REV`), the last-chunk bit, a correct chunk length so the walk lands on it, and for every entry an offset and inflated size that match the data. The rebuild script in [Firmware_Image_Format.md](Firmware_Image_Format.md) already rewrites all of these and the CRC32 as well. This settles what the firmware checks; it does not settle whether this build runs on M2000 hardware (section 3a).

### 4. The "packed" resources are not fonts or pictures (inferred, partly confirmed)

[Firmware_Further_Findings.md](Firmware_Further_Findings.md) section 4 lists five resources whose contents look random. The code explains three of them:

- `ID_FONT_EXTENTS_ZURICH_32` (in `fonts_load_all`), `ID_BITMAP_PROGRESS_ANIM` (in `0x537da`) and `ID_BROADCOM_MICROCODE` (in `SoundBridgeNet`) are **not used as a font, a picture or microcode**. Each is only passed to `blobpool_append` (`0xfe8d8`), which copies the bytes onto the end of one global 1 KB buffer (`0x210af0`). **Confirmed.**
- That buffer is read back by `blobpool_take` (`0xfe970`) for one large routine, `0x19b172`. It also looks up a resource whose name is stored scrambled (`OMP@PO…` at `0x21e5e0`), not as plain text like every other resource name.
- `keypool_stir_md5` (`0xea6fe`) keeps a 16-byte value (pointed to from `0x210450`) and replaces it with MD5(value ‖ data). It is run over **`ID_BITMAP_SMALL_ROKUSPLASH`** (the start-up logo) and **`ID_FONT_FIXED_16`**. The MD5 routines are standard (they start from the usual constants 0x67452301, 0xefcdab89, ...). **Confirmed.**

The deliberately scrambled name and the key built from other resources' bytes look like copy protection or key handling, probably for the DRM certificates (`ID_WMDRM_DEVICE_CERT`, `ID_APPLE_FAIRPLAY_CERT`). That is **inferred** and was deliberately not followed further: the aim here is to understand the firmware well enough to change fonts and text, not to recover keys.

`ID_FONT_HANFORD_LCD_BITMAP` and `ID_DECODER_MICROCODE` are never looked up by their plain names. They may be among the scrambled ones.

#### 4a. How the key routine is wired (mechanism only, 20 December 2026)

This records the **structure** of the protection code, to document what it is. It stops short of recovering any key, descrambling the hidden names or reversing the `mfg` digest: those produce a secret, and the understanding is in the wiring, not the secret.

- **The blob pool** lives in a small descriptor at `0x210af0`: field `+0x4` is the current length, `+0xc` the capacity, `+0x10` the base and `+0x14` a reallocation helper. `blobpool_append` (`0xfe8d8`) grows it (the first call allocates 1,024 bytes through `0x174c1e`) and `memcpy`s each resource's bytes onto the end. The three collectors run during normal start-up: `fonts_load_all`, `0x537da` (the progress bar) and `SoundBridgeNet`. So the bytes of those three resources are gathered into one buffer as a side effect of ordinary loading.
- **One consumer reads it back.** `blobpool_take` (`0xfe970`) is called only from `fn_19b172`, which `fn_0649b0` reaches — code sitting among the media-database handling ("WARNING: %ld databases ignored"), i.e. the **playback path**, not the firmware-install path. The collected bytes feed content handling; nothing in the updater touches them.
- **What `fn_19b172` does, in shape only.** It takes a 2,816-byte stack frame, takes the pool twice, `resource_find`s a resource whose name is stored scrambled (the `w3!&;i` bytes at `0x21e5cc`), allocates a 4 KB working area, and builds two fixed structures (about 360 and 520/592 bytes) through a family of small builder calls (`fn_163082` and its neighbours, which copy and accumulate, with no XOR of their own). The 16-byte running value kept by `keypool_stir_md5` (`0xea6fe`) is folded in. The result has the shape of a device-key / certificate setup assembled at run time from scattered bytes, so that no single resource holds it in the clear.
- **The `mfg` password**, for completeness, is the same idea from the other direction: the command MD5s its argument and compares the digest with the stored `807d3307…` (section 5). The mechanism is fully known; only the input word is withheld, and it is withheld by design.

That is the whole mechanism. Carrying it further — emitting the descrambled names, the assembled key, or a word whose MD5 matches the `mfg` digest — is the step that turns documentation into defeat, and it is deliberately not taken here. None of it bears on fitting firmware into the M2000's flash.

### 5. How the hidden shell commands are turned on (confirmed)

[Firmware_Further_Findings.md](Firmware_Further_Findings.md) section 3 found that the hidden shell commands (`flashburn`, `httpget`, `md5`, `nandimage` and the rest) are compiled in but kept in a separate 32-slot list at `0x2cab6c`, filled by `0x166b5e`, while the ordinary commands go through `0x16515c`. What moves them into the live list is now traced.

The handler for the `mfg` command (`0x166954`; its command-table entry's handler pointer at `0x216124` is `0x166954`) is the gate:

- Given the right argument, it computes the **MD5 of the argument string** and compares the hex digest against a value stored in the image, `807d3307ec30ccc55c7d3f0ef52bcb68`, using the standard MD5 routines (`md5obj_*` at `0x441dc`...).
- On a match it walks the `0x2cab6c` list and registers every command in it through the ordinary routine (`0x16515c`), so they become usable, and sets a one-byte flag at `0x21611c` to 1.
- `0x166948` just returns that flag; it is read from `0x199386` (the `ps` path). On a mismatch nothing is unlocked.

So the hidden commands are not a different build and are not tied to the hardware fitted: they are gated behind a manufacturing/test password whose MD5 must equal the stored digest. The stored value is only the MD5 of the expected input, so the input itself is not in the image. This is Roku's own factory gate; it is recorded here as the answer to "what turns the hidden commands on", and was not taken any further.

### 6. What this means for replacing a font

- **Safe to replace (by this reading):** `FIXED_8`, `ZURICH_16`, `ZURICH_LITE_16`, `ZURICH_32`, `MS_SANS_SERIF_16` and the punctuation fonts. They are only drawn.
- **Do not change:** `ID_FONT_FIXED_16` and `ID_BITMAP_SMALL_ROKUSPLASH`. Their exact bytes feed the MD5 value in section 4, so changing them probably breaks whatever uses that value, even if the font itself draws fine. Leave `ID_FONT_EXTENTS_ZURICH_32` alone too: despite its name it does not size `ZURICH_32`.
- **A replacement must:** keep the same first and last character; keep the script code at offset 12 (0 for a Western font); set offset 14 to last − first + 1; set byte 2 to its true widest character (layouts are sized from it); set byte 3 sensibly; and keep step size 1. No other check on font contents was found.
- **Choosing which font:** to change the main display text, replace `ZURICH_16` (families 2 and 10). Japanese and Chinese still come from the CJK fall-backs.

### 7. The unidentified data areas (19 December 2026)

[Firmware_Map.html](Firmware_Map.html) left five areas of `main.bin` unidentified. Each was mapped to its memory address through the boot records. For each, the code that loads an address inside it was listed, and the contents were tested for text, pointers, zeros and known tables. **Confirmed** where a known table or exact pattern was matched; otherwise **inferred** from who uses it.

| Area (file offset, size) | Memory | What it is |
|---|---|---|
| "Lookup tables" (`0x1ee000`, 7.5 KB) | `0x1edef8`–`0x2012de` | The last 2.8 KB of the code record (small constant tables, including the A–Z table) and then the **start of the initialised data** (record 32, from `0x200000`): global variables read by 38 functions all over the program. Inferred |
| "Constant tables" (`0x20cbb9`, 118 KB) | `0x21e0b1`–`0x23b4e4` | **Program data, with the encryption tables at its end.** The first 52 KB is referenced from 1,357 functions, roughly in code order. These are the C++ method tables and per-module constant data the constructors install (the method tables noted earlier are in it); inferred. The rest holds the **AAC decoder's tables** (section 10) and **AES tables**: encryption tables Te0–Te3 at `0x23649c`–`0x23749c`, two sets of decryption tables Td0–Td3 at `0x23849c` and `0x23a5e4`, and another Te0/Td0 pair stored the other way round at `0x235b74`. **Confirmed** by their standard first entries. They belong with the DRM code and were not followed further |
| "Binary data" (`0x240000`, 16 KB) | `0x2514d0`–`0x2554d0` | **The MP3 decoder's tables.** The standard MPEG-1 Layer III scale-factor band table for 44.1 kHz (0, 4, 8, … 418, 576) is at `0x2541b4`, and the MPEG bitrate table (32 … 320 kbit/s) at `0x254f54`. The rest is the MP3 Huffman code tables and the other standard tables. All are **confirmed** and listed in section 9, which also shows that the code using them (`0xec3e2`–`0xf4d70`) is the MP3 decoder |
| "Data tables" (`0x276000`, 168 KB) | `0x2874b2`–`0x2b14b2` | Four parts, by their users. **C library data** at the start: printf digits, `diouxX` and the like, used by `0x1bf890`–`0x1c5838`. **About 97 KB of sample-rate-converter coefficients** at `0x2880f0`–`0x2a05e0`: ten blocks, one for each input rate, loaded by `0x12ecfa` (section 10; the "nine blocks, 67 KB" first written here was wrong). **WMA decoder tables** at `0x2a05e0`–about `0x2afa60`, used by `0x1c810c`–`0x1d4d66`, the code beside the `WM/AlbumTitle` tags (section 10). **Thread and scheduler data** at the end, used by the `ps` command's code (`0x199f80`–`0x19a124`). Inferred from users |
| "End of program" (`0x2ac000`, 9.5 KB) | `0x2cc6c2`–`0x2ce014`, then on-chip | **Not data.** 6,478 bytes are the end of record 44, which is 57,360 bytes of zeros at `0x2c0000` (zeroed variables, stored in full). Then come record 45 (4 zero bytes, ending at `0x2ce014`, the value of the main header's field 1) and **records 46–48: 3,452 bytes of code** copied into the processor's on-chip instruction memory at `0xffa08000`, already disassembled as `l1.bin`. **Confirmed** |

### 8. How the Wi-Fi firmware is loaded (20 December 2026)

The microcode resources were identified by their text on 17 December ([Firmware_Further_Findings.md](Firmware_Further_Findings.md)). This adds what is in each file and how the main program sends it to its chip.

| Resource | What it is | How it is loaded |
|---|---|---|
| `ID_BGW200_MICROCODE` (112,456 bytes) | ARM program for the Philips BGW200 Wi-Fi module: "WLAN SOFTWARE BUILD VERSION 7.14.05.26.06", "Copyright 2006 Philips Semiconductors Inc.", built 26 May 2006 06:06:48, "BUILD FOR RELEASE". Its vector table sends reset to `0x20`, so it runs from address 0. **Confirmed** | `fn_02aae8`, after the parser code |
| `ID_BGW200_PARSER_CODE` (4,428 bytes) | **A second, small ARM program, confirmed as ARM.** It starts with the same vector table. Then come standard ARM start-up instructions: it clears two words at `0x29800` and `0x2a000`, then sets a stack for each processor mode (`mrs`/`msr cpsr` with modes 0x11, 0x12 and 0x17). Its vectors point to `0x26000`–`0x26060`, so it runs at `0x26000`, above the end of the microcode. It holds no text | `fn_02ae14` swaps every pair of bytes before sending it (`0x2b00a`–`0x2b02e`), then loads the microcode |
| `ID_BGW211_MICROCODE` (235,044 bytes) | Firmware for the BGW211 module. It holds source-file names (`../../mac/mgmt/mgmt_assoc.c` and others) but no version line. **It is a chain of 63 load records** (decoded 20 December 2026). Each starts with two 32-bit words. The first word's low 13 bits are the record's length counted from its third byte, and its top 16 bits are a type, `0x410` in every record. The second word is the load address. The first record (`f6 0f 10 04 00 c0 24 00`) loads 4,080 bytes at `0x24c000`. The records end exactly at the end of the file and fill nine address ranges: the main code at `0x0`–`0x1f16c`, the rest between `0x203400` and `0x273a08`. **The code is ARM**: it starts with an ARM branch and a table of `ldr pc` exception vectors, like the BGW200's. **Confirmed** as BGW211 by its name and its user | `fn_02a02e`: sent by `fn_0331f2`. That function reads each record header (`fn_032f7c`) and sends the data in pieces of up to 256 bytes, each with its type and the next address (`fn_03311a`). The program then writes `0xaa` to module register 5 and polls register 15 until it reads `0xab` (up to 1,048,575 tries). That reply means the module's firmware is running |
| `ID_AGERE_MICROCODE_1` to `_4` (406, 8,944, 5,496 and 47,364 bytes) | **Four parts of one Agere Hermes II image** for CompactFlash Wi-Fi cards (`_2` contains "HERMES 2"). The physical card is the USI CF-B-AG-01 ([WIFI-HARDWARE-RESEARCH.md](WIFI-HARDWARE-RESEARCH.md)). Each part starts with a header. Its first 16-bit word is the length of the rest in 16-bit words, which matches all four files exactly. The second word is always `0x0857`, and then come what look like load addresses (`0x60`, `0xc16`, `0x3320`, `0x4000`; inferred) | `fn_1b8f46` reads all four into one descriptor at `0x21eaec`–`0x21eb18`. It sends the image once through the Agere driver ("Agere Systems WaveLAN 802.11 END Driver v1.1.0"), then frees all four |

The BGW modules are reached through the processor's **SPI port**. The register-read and register-write helpers `fn_034c9e` and `fn_034cea` go down to `fn_17b2ca`, `fn_17b5a6` and `fn_17b752`, which use `0xffc00500`–`0xffc00514`, the BF533's SPI registers. The start-up code reads module register 13; a value of `0x34` leads to the BGW211 loader. The parser and microcode are the BGW200 route, and "Neither BGW200 nor BGW211" is printed when neither is found.

The program also recognises an **Atmel** CF Wi-Fi card ("Atmel CF 802.11 card was detected properly"). No Atmel firmware is among the resources, so that card must carry its own.

**What this means for the M2000:** a build for one Wi-Fi option needs only that option's firmware. The table in section 3a shows that each loader gives up cleanly when its file is missing.

**Not recoverable from this file:** the C++ class names. The program stores no class names (no RTTI), so the method tables in section 7 cannot be matched to named classes.

### 9. The MP3 decoder and its tables (20 December 2026)

Section 7 placed the MP3 tables in the "Binary data" area. Every table has now been matched against the MPEG audio standards (ISO 11172-3 for MPEG-1 and ISO 13818-3 for MPEG-2), entry by entry. Unless a row says otherwise, the match is **confirmed**. All numbers are stored as 32-bit words.

**Only the decoder uses them.** Twenty-two functions load an address in these tables, and all of them lie between `0xec3e2` and `0xf4d70`. That block is the MP3 decoder, and it contains no text. (A first count also listed functions near `0x114000`–`0x137000`. Those were false matches: the listing shows a register's value after only its low half has been loaded.)

| Memory | Table | Used by |
|---|---|---|
| `0x251338`–`0x253ee8` | **The 32 Huffman code tables.** These start 0x198 bytes before the "Binary data" block, in the block before it. Each entry is one 32-bit word. A final entry holds the code length in bits 8–11 and the decoded pair in the low byte, as x × 16 + y. Table 1 holds `0x100` (length 1, pair 0,0), `0x210` (length 2, pair 1,0) and `0x311`/`0x301` (length 3), exactly the standard's table 1. Table 33 holds the sixteen 4-bit codes in reverse value order, as the standard requires. Other entries link to sub-tables (inferred) | through the list below |
| `0x253ee8`–`0x253ff8` | **The list of Huffman tables**: 34 pairs of (linbits, address). Tables 0, 4 and 14 are empty, as in the standard. Tables 16–23 share one code table with linbits 1, 2, 3, 4, 6, 8, 10, 13. Tables 24–31 share another with linbits 4, 5, 6, 7, 8, 9, 11, 13. Then come the two quad tables A and B | `fn_0ec792`, `fn_0ec928` (Huffman decoding) |
| `0x253ff8`–`0x25452c` | **Scale-factor band edges for all nine sample rates**: 23 long-block and 14 short-block edges each. The order is MPEG-2 (22.05, 24, 16 kHz), then MPEG-1 (44.1, 48, 32 kHz), then MPEG-2.5 (11.025, 12, 8 kHz). The 44.1 kHz set is the one noted before at `0x2541b4`. The MPEG-2.5 rates are an extension to the standard that most decoders of the time supported | `fn_0ec3e2`, `fn_0ef464`–`fn_0f1bc6` (requantising, reordering, stereo) |
| `0x25452c`–`0x254770` | **The IMDCT windows for the four block types**, 36 values each, each already multiplied by the IMDCT's cosine term cos(π/72 · (2i + 19)). The normal, start and stop windows match the standard's sine windows to within 5 × 10⁻⁸ (Q31 rounding). The short-block entry is the 12-point window times half of cos(π/24 · (2i + 7)), followed by zeros | `fn_0ee0f4` |
| `0x254774`–`0x2547b4` | 2^(−n/4) in Q31 fixed point (1.0, 0.8409, 0.7071, 0.5946, 0.5 …), for the gain and scale factors. The word before it (`0x254770`) is used on its own | `fn_0ef1c4`; `fn_0ee960`, `fn_0ee9c6` |
| `0x2547b4`–`0x254bb8` | **n^(4/3) for n = 0 to 256**, with 1.0 = 2^20. Checked: entries 2, 8, 16, 64 and 256 give 2.520, 16, 40.317, 256 and 1625.499 | `fn_0ef1c4` (requantising) |
| `0x254bb8`–`0x254c10` | The pre-emphasis table (`pretab`: eleven 0s, then 1 1 1 1 2 2 3 3 3 2 0) | `fn_0ef464`, `fn_0ef6a4` |
| `0x254c10`–`0x254c90` | The `slen1` and `slen2` tables (scale-factor bit lengths) | `fn_0f0412` (reading scale factors) |
| `0x254c90`–`0x254ca4` | The four MPEG-1 scale-factor groups that can be reused from the first granule (0, 6, 11, 16, 21) | `fn_0f0412` |
| `0x254cb0`–`0x254dd0` | The MPEG-2 table of scale-factor bands per partition (6 × 3 × 4 entries, from 6 5 5 5 to 6 18 9 0). It is preceded by three words (0, 6, 12) | `fn_0f0412` |
| `0x254dd0`–`0x254de8` | Bit masks 1, 1, 3, 7, 15, 31 | `fn_0f0412` |
| `0x254de8`–`0x254ea0` | **Intensity-stereo ratios.** For MPEG-1, tan(i·π/12) / (1 + tan(i·π/12)) for i = 0–6 (0, 0.2113, 0.366, 0.5 …), forwards and reversed. For MPEG-2, two sets of 16 powers, 2^(−n/4) and 2^(−n/2) | `fn_0f0f00` (stereo processing) |
| `0x254eac`–`0x254edc` | Sample rates: 44100, 48000, 32000 / 22050, 24000, 16000 / 11025, 12000, 8000, each row ending in a 0. The three words before it (32, 8, 8) are used with it | `fn_0f2c74`, `fn_0f2dd0` (frame header) |
| `0x254edc`–`0x255044` | **Bitrates for every layer** (kbit/s): MPEG-1 Layers I, II and III, then MPEG-2 | `fn_0f2c74` |
| `0x255044`–`0x255068` | Samples per frame by version and layer (384, 1152, 1152 / 384, 1152, 576 …) | `fn_0f2da0`, `fn_0f2dd0` |
| `0x255068`–`0x255868` | **The synthesis filter-bank window**: the standard's 512-value window D[i] in Q30, in the decoder's own order. All 512 values are exact multiples of 1/65536, the step of the standard's printed table, and the largest is 1.144989014, the standard's centre value. This table runs past the end of the "Binary data" block | `fn_0f4b10`, `fn_0f4d70` |

The header tables cover Layers I and II too, but no Layer I or II bit-allocation tables were found here. The decoder is probably Layer III only (inferred). Nothing in these tables limits which MP3 files the unit can play beyond what the standard allows: all nine sample rates are handled, including the 8–12 kHz MPEG-2.5 rates.

### 10. The other audio tables: AAC, WMA and the sample-rate converter (20 December 2026)

**AAC** (in the 118 KB "Constant tables" area). The code at the very start of the program (`0x1cf0`–about `0x8800`) uses these tables, so it is the AAC decoder (inferred). The tables are **confirmed** against the AAC standard (ISO 14496-3):
- `0x235044`: one row per sample rate, giving the rate, the number of long-window bands with a pointer to their edges, the number of short-window bands with a pointer, and one more count. Examples: 96000 and 88200 with 41 long and 12 short bands; 64000 with 47 and 12; 48000 with 49 …, as in the standard.
- `0x22c758`: the long-window band edges for 44.1 and 48 kHz (0, 4, 8 … 48, 56, 64 … 96, 108, 120, 132, 144, 160, 176, 196, 216 …).
- `0x2351c4` and `0x2351e4`: the TNS filter coefficients for 3-bit and 4-bit resolution. The negative halves are −0.98481, −0.86603, −0.64279, −0.34202 and −0.99573 … −0.18375.
- Supporting number tables: a large sine table, sin(n·π/1024) in Q31, around `0x22aca8`–`0x22b000`; 1/√n in Q31 at `0x22b510`; and 2^(k/3) in Q30 at `0x2353d4`.
- Not identified: two sparse tables at `0x22b498` and `0x22c510` (every fourth word set).

**WMA** (`0x2a05e0`–about `0x2afa60`). FFmpeg's published WMA tables were used as the reference. Its Huffman, exponent-band and level tables do **not** appear here in FFmpeg's form, so this decoder stores them differently; it is probably Microsoft's own code. What could be matched:

| Memory | Table | |
|---|---|---|
| `0x2a0818` | The 25 critical-band frequencies (100, 200 … 15500, 24500 Hz), 16-bit | Confirmed |
| `0x2a08e4` | 2^(−n/2) in Q31 | Confirmed |
| `0x2a0d78` | 2^(n/4) in Q13 (0.7071, 0.8409, 1.0, 1.189 …) | Confirmed |
| `0x2a12fc`, `0x2a1b00` | sin and cos of n·π/2048, n = 0–512, Q30 | Confirmed |
| `0x2a2304`, `0x2a2b04` | sin and cos of n·π/512, 512 each, Q31 | Confirmed |
| `0x2a3304`–`0x2a3584` | **The LSP codebook**, ten rows, stored negated in Q30. It matches FFmpeg's `ff_wma_lsp_codebook` (1.98732877, 1.97944528 …; the second row 1.97260000 …), and the first row has only 8 values there too | Confirmed |
| `0x2a3584` | 256/(256 + n), n = 0–256, unsigned Q32 | Confirmed |
| `0x2a3988` | (256/(256 + n))^(1/4), n = 0–256 | Confirmed |
| `0x2a4354` | 1/n for n = 1–200, Q30 | Confirmed |
| `0x2a407c`–`0x2a4310` | **15 ASF object GUIDs**, 44 bytes each. They include the Header, File Properties, Stream Properties, Content Description, Data, Header Extension, Extended Content Description, Extended Stream Properties and **Content Encryption** objects. This is how the decoder finds its way through a `.wma` file | Confirmed |
| `0x2a0960`–`0x2a0d78` | Three gain-style tables, products of powers of 1.6^(1/4) and √3/2 | Purpose not identified |
| `0x2a0e7c`, `0x2a3d8c`, and six tables from `0x2a4674` to `0x2afa20` (3.7–23.6 KB each) | Lookup tables with long runs of repeated entries, the usual shape of Huffman decoding tables. The six large ones, used by `fn_1d2ae0` and `fn_1d3404`, are probably WMA's six coefficient tables (inferred from the count) | Inferred |
| `0x2a05e0`–`0x2a0818` | Six 52-byte records of random-looking bytes, reached through a pointer table at `0x2a4310` and also used by `0x1aade4`/`0x1aaf64` | **Not followed**: random bytes beside the Content Encryption handling may be DRM data |

**The sample-rate converter** (`0x2880f0`–`0x2a05e0`). `fn_12ecfa` is given the input and output rates. It works out their ratio and picks a coefficient block **by input rate alone**, so the output rate can be anything. **Confirmed** from the code:

| Input rate | Block | Size | Parameter |
|---|---|---|---|
| 8000 | `0x2880f0` | 7,448 | 16 |
| 11025 | `0x289e08` | 7,448 | 16 |
| 12000 | `0x28bb20` | 7,448 | 16 |
| 16000 | `0x28d838` | 7,448 | 16 |
| 22050 | `0x28f550` | 7,448 | 16 |
| 24000 | `0x291268` | 7,448 | 16 |
| 32000 | `0x292f80` | 13,720 | 32 |
| 44100 | `0x296518` | 13,720 | 32 |
| 48000 | `0x299ab0` | 13,720 | 32 |
| 96000 | `0x29d048` | 13,720 | 32 |

Any other rate fails an assertion. A second value, 98, is stored with every block. The coefficients are 32-bit and the blocks begin almost identically, which suggests filters of one design tuned for each rate (inferred). The 44.1 kHz and 48 kHz blocks start identically. Their exact filter layout was not worked out.

## Next steps this opens

- Follow the callers of `font_draw_char` to find which screen uses which family, and so which font is worth replacing for which part of the display.
- ~~Check what the callers of `resource_find` do with an empty result.~~ Done: section 3a.
- ~~Read the loader's start-up checks against a rebuilt resources chunk.~~ Done: the loader never reads it; the main program's checks are in section 3b.
- Name more functions from the C++ virtual-method tables (several sit between `0x221980` and `0x223a98`), and the RCP command handlers.
- The update code (`UPDATER-FINDINGS.md`) can now be read in context, with callers and names.
