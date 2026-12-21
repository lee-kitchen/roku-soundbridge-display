# Roku SoundBridge firmware extraction findings

## Files

- `loader.bin` — the historical 32,790-byte loader slice beginning at
  `0x18`. Its first two bytes also belong to a preceding header field;
  candidate loader records begin at `0x1A`.
- `main.bin` — the main decoded firmware payload, 2,811,710 bytes. It is the
  output of a zlib stream in `update.rok`.
- `rom-map/index.html` — an interactive local update-file map with
  section-by-section explanations, a colour-coded resource map and a resource
  browser. Its page-wide search covers displayed findings, resource names,
  interface messages and demo lines, but not raw binary contents. Its topics
  are collapsible; map links open the relevant section
  automatically. It also includes searchable views of all interface messages and
  the full demo script, plus inferred glyph samples from 16 bitmap fonts.
  Findings documents, an updater workflow diagram and disassembly listings are
  included in collapsible sections; binary downloads and image previews remain
  separate files. The
  `rom-map/resources/` directory contains all 137 decoded resources, and
  `rom-map/images/` contains 104 inferred SVG bitmap previews. The map is not
  a verified physical flash-memory layout.
- `extract_rom.py` — the script used to extract the resources and create the
  map. It requires the exact original `update.rok` and the findings and listing
  files in this folder, and refuses to overwrite an existing `rom-map` directory.
  It looks for `update.rok` in the folder above its own, which in this
  repository is `documentation/`, not `firmware/`. On 17 December 2026 the map
  was rebuilt by running a copy of the script and its documents in a scratch
  folder with `update.rok` placed above it; only `rom-map/index.html` changed.
- `lossless/` — all original update bytes split into 144 ordered segments,
  including original compressed streams, padding and footer. Its
  `verified-roundtrip.bin` was reconstructed byte-for-byte from those pieces.
- `lossless_rom.py` — extraction and **unchanged** reconstruction tool. It
  validates the original, every segment and the reconstructed image; it does
  not rebuild modified resources.
- `inspect_update.py` — read-only integrity and structure checks for files
  resembling this run-mode update. It does not require the original hash or
  prove that an image is authentic, compatible or safe to flash.
- `LANGUAGES-AND-FONTS.md` — inventory of the 11 language codes, text
  resources and 18 font-related resources.
- `UPDATE-HEADER.md` — byte-level header analysis and unresolved record-length
  questions.
- `LOADER-IMAGE.md` — loader diagnostics and its candidate nine-record layout.
- `RESET-MEMORY-FINDINGS.md` — processor-manual evidence and limitations for
  resets and SDRAM retention; no board-specific retention is established.
- `PF10-MANUAL-FINDINGS.md` — processor-manual GPIO and pin-multiplexing
  evidence; the device's PF10 wiring remains unknown.
- `loader-disassembly.txt` — exploratory Blackfin disassembly of three
  candidate loader payloads, using unverified candidate base addresses.
- `MAIN-IMAGE.md` — the candidate 49-record layout of the decompressed main
  image and a newly observed header-field relationship.
- `UPDATER-FINDINGS.md` — updater workflow, inferred HTTP headers, local and
  network digest paths, flash-record scanning and model compatibility limits.
- `updater-disassembly.txt` — selected exploratory Blackfin instruction ranges;
  addresses depend on the unverified candidate record layout.
- `loader-strings.txt` — an automatic listing of printable sequences in the
  loader, with loader and original-file offsets; many short matches are noise.
- `NETWORK-AND-WIFI.md` — wireless, WPA and network findings with evidence and
  compatibility limitations.

The resource directory includes three certificate-named files that may contain
sensitive data. Keep the generated folder private and review it before sharing.

## Offline inspection

From the project directory, inspect this file or substitute the path to another
candidate update:

```sh
python3 firmware/inspect_update.py update.rok
```

The inspector reads only; it creates no output files. It checks the observed
initial, main, resource and footer layout; section lengths; main compressed
and decoded CRC-32 values; resource-section CRC-32; resource zlib streams
and decoded lengths; and the footer's MD5 of the file prefix. It also reports
the full-file MD5 and SHA-256. It stops at the first failed check with a
nonzero exit status. It accepts structurally similar files without requiring
the supplied file's hash, but other formats or versions may be rejected as
unsupported even if valid for a device.

To bound resource use, the inspector limits input and individual decoded
streams to 64 MiB each, and total decoded resources to 256 MiB. These are
**tool limits**, not firmware or hardware limits. It does not validate
loader instructions, every record field, device-specific checks or model
compatibility. CRC-32 and MD5 are not authentication: even a file that passes
all checks may be altered, incompatible or unsafe to flash.

## Findings

- `update.rok` is 2,393,476 bytes and begins with the four-byte `UKOR` marker.
- The main zlib stream begins at offset `0x8054`. It consumes 1,408,624 bytes
  and ends at offset `0x15FEC4`; decompression succeeds and reaches the zlib
  end-of-stream marker.
- The stream leaves 952,000 bytes of the original update after it. These bytes
  contain additional structured firmware data and compressed streams, so this
  folder is a partial extraction, not a complete unpacking of the update.
- The loader contains strings identifying it as a Roku BlackFin `-Mode Loader`
  version `3.0.44` (copyright 2005).
- The decoded payload is binary firmware data, not source code. Its internal
  sections and the remaining update data have not been fully parsed.
- The remaining data has a resource directory with 137 entries; each entry's
  zlib stream was successfully decompressed and checked against its declared
  uncompressed size. See [DETAILED-FINDINGS.md](DETAILED-FINDINGS.md).

## SHA-256

| File | SHA-256 |
| --- | --- |
| `update.rok` | `f6eefe6515a07751390785eb4b4e2725558af78d751da4e18a93d8715a03ab51` |
| `loader.bin` | `35f9bc04b0c781d34e383f327c677120afa076e074eee518e8b0873803000c39` |
| `main.bin` | `fe9a0f41b664c21387a02281037155fb030314eebefcb38c6419541e29f5813d` |

The original `update.rok` was left unchanged.

## Companion documents and the storage map

A second, independent analysis of the same file sits alongside the findings above. It decodes the fonts, bitmaps, message text and embedded services, and ends in an interactive map:

- `Firmware_Builder.html` — a browser tool that repacks an `update.rok` into a smaller custom build that fits the 2 MB flash of the M500/M1000/M2000. Load your own file, toggle resources (drop the CJK fonts, trim unused Wi-Fi firmware), watch a live size gauge against the 1,900,544-byte limit, optionally patch the reported version, and download a verified file. Runs entirely in the browser with a built-in byte-exact self-test; ships with no firmware. **Building files is safe; flashing a device is not — read the in-page warning.**
- `Firmware_How_It_Works.html` — the **master viewer** for the whole project: a plain-language guide that summarises every area and links into the Markdown notes (the source of truth). Interactive boot flow, a "what it decides to show" explorer (language, display height, brand, Wi-Fi hardware — with live logo previews), the update/flash process, the on-device UI, the control surfaces and the music services. Self-contained; open it in a browser, no internet needed.
- `html/` and `build_doc_html.py` — browsable, themed HTML copies of every `.md` note in this folder, linked from the master viewer above. The `.md` files are the source of truth; after editing any note, regenerate the HTML with `python build_doc_html.py` (needs `pip install markdown`). The three hand-built pages at the folder root (this viewer, `Firmware_Map.html`, `Firmware_Builder.html`) are not generated.
- `Firmware_Map.html` — an interactive storage map of the update file: hover or click each block, open the main program and the 137 resources, see every resource by type with its picture, and compare the file with the flash limit. Open it in a browser (it uses `images/` and `bitmaps/` in this folder).
- `Firmware_Notes.md` — the update process: shell commands, the update check, the size limit that rejects this file on the M2000.
- `Firmware_Image_Format.md` — file layout, checksums, load address, sizes.
- `Firmware_Fonts.md`, `Firmware_Graphics.md`, `Firmware_Strings.md` — the 18 fonts (decoded and drawn), the 105 bitmaps and the 764 messages in 11 languages.
- `Firmware_Servers_and_Presets.md` — the servers the firmware names and where radio presets are stored.
- `Firmware_Display_Layouts.md` — the on-device UI: the home menu, the Now Playing layout controls, the six visualizers, the Settings and Song Info screens, and the Standby clock (21 December 2026).
- `Firmware_Demo_Mode.md` — how the retail demo mode starts: the `rokudemo.lib` search on CF, SD and NAND, the demo script, and what is unknown (21 December 2026).
- `Firmware_Radio_Protocol.md` — the Roku Radio replies the unit expects: XML (`response`, `result`, `Stations`, `Station` and so on), gzip-compressed, with every tag the parser checks (21 December 2026); the basis for replacing the dead endpoints.
- `Firmware_Menus.md` — every on-screen menu with exact text and navigation, and which items work or fail now that Roku's servers are gone (21 December 2026); it is the data source for the emulator.
- `Firmware_Web_UI.md` — the built-in web UI on port 80, page by page, and how one adaptive UI serves every model (product name, model icons, the standard/OEM/radio header banners, branding), with a per-model matrix (21 December 2026).
- `Firmware_Further_Findings.md` — second pass (17 December 2026): the web server fully decoded and checked against the M2000, the boot-record address correction, how hidden shell commands are registered, the packed resources and the Wi-Fi firmware versions.
- `MAIN-DISASSEMBLY.md`, `annotate_main.py` and `disasm/` — the whole main program disassembled and annotated (19 December 2026): 12,985 functions, the strings each one uses, the shell command tables, and findings on how fonts and resources are loaded. The full listing is made again with the script (see the document).
- `webpages/decoded/` and `extract_web.py` — the web server's 63 files as readable text and original pictures, and the script that extracts them from `main.bin`.
- `images/`, `bitmaps/`, `webpages/`, `IDR_SOUNDBRIDGE_STRINGS_table.tsv` — pictures and extracts used by those documents.
- `cjk_display_test.py` — draws Japanese, Chinese and Korean text on a connected SoundBridge with its own fonts and reads the screen back (`python cjk_display_test.py <roku-ip>`). It only changes the display. Its result for the tested M2000 is in `Firmware_Notes.md`.
