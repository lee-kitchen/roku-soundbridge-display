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

### 3. Resources are looked up by name (confirmed)

`resource_find` (`0x17941e`, 20 callers) takes a resource name and returns a pointer and a size. It compares the name with `strcmp` against a table in memory (descriptor at `0x21c648`: entry count at `+0x10`, entries of 84 bytes with the name at `+0x14`). It returns 0 if the name is not there.

**A missing resource is handled at the lookup layer.** `font_construct_from_resource` (`0x8a03a`) leaves the font empty when the lookup fails, and the optional fonts (`FIXED_16`, `EXTENTS_ZURICH_32`) are skipped. The common resource loaders behave the same way: `0x78be2` (25 callers) and the pair `0x1aaeca`/`0x1aaf64` all return a zero or false result when `resource_find` fails, rather than crashing. So a missing resource does not by itself bring the firmware down. What each of the 20 callers then does with the empty result is the part still not checked, so this is not yet proof that a given microcode or bitmap can be removed.

### 4. The "packed" resources are not fonts or pictures (inferred, partly confirmed)

[Firmware_Further_Findings.md](Firmware_Further_Findings.md) section 4 lists five resources whose contents look random. The code explains three of them:

- `ID_FONT_EXTENTS_ZURICH_32` (in `fonts_load_all`), `ID_BITMAP_PROGRESS_ANIM` (in `0x537da`) and `ID_BROADCOM_MICROCODE` (in `SoundBridgeNet`) are **not used as a font, a picture or microcode**. Each is only passed to `blobpool_append` (`0xfe8d8`), which copies the bytes onto the end of one global 1 KB buffer (`0x210af0`). **Confirmed.**
- That buffer is read back by `blobpool_take` (`0xfe970`) for one large routine, `0x19b172`. It also looks up a resource whose name is stored scrambled (`OMP@PO…` at `0x21e5e0`), not as plain text like every other resource name.
- `keypool_stir_md5` (`0xea6fe`) keeps a 16-byte value (pointed to from `0x210450`) and replaces it with MD5(value ‖ data). It is run over **`ID_BITMAP_SMALL_ROKUSPLASH`** (the start-up logo) and **`ID_FONT_FIXED_16`**. The MD5 routines are standard (they start from the usual constants 0x67452301, 0xefcdab89, ...). **Confirmed.**

The deliberately scrambled name and the key built from other resources' bytes look like copy protection or key handling, probably for the DRM certificates (`ID_WMDRM_DEVICE_CERT`, `ID_APPLE_FAIRPLAY_CERT`). That is **inferred** and was deliberately not followed further: the aim here is to understand the firmware well enough to change fonts and text, not to recover keys.

`ID_FONT_HANFORD_LCD_BITMAP` and `ID_DECODER_MICROCODE` are never looked up by their plain names. They may be among the scrambled ones.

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

## Next steps this opens

- Follow the callers of `font_draw_char` to find which screen uses which family, and so which font is worth replacing for which part of the display.
- Check what the 20 callers of `resource_find` do with an empty result (the lookup itself is safe, section 3). That decides whether a trimmed image could fit the M2000.
- Name more functions from the C++ virtual-method tables (several sit between `0x221980` and `0x223a98`), and the RCP command handlers.
- The update code (`UPDATER-FINDINGS.md`) can now be read in context, with callers and names.
