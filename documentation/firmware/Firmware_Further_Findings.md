# Further analysis of update.rok (17 December 2026)

A second pass over the same `update.rok` (SHA-256 `f6eefe65…a03ab51`), working only from the file and the earlier extracts. Sections 1 to 5 sent nothing to the SoundBridge; section 6 is a live playback test on it. Where a result was checked against the real M2000, the check used figures the diagnostics tool had already saved (`diagnostics/shareable-roku-20261216-234913.md`), not a new request.

Summary:

1. **The built-in web server is fully decoded.** All 63 files it holds are listed. The 22 GIFs that "would not decode" were stored in 496-byte chunks, and all now decode (23 picture entries; the M1000 and M1001 icons share one picture). The tokenised pages, stylesheets, script and UPnP files are turned back into text. **Sixteen files match what the M2000 actually serves, byte for byte** (one after filling in its single live value).
2. **Correction: the `0x114d0` load address is only right for part of `main.bin`.** The main program is a stream of 49 boot records. Each 10-byte record header shifts the offset-to-address sum, so the code offsets in `Firmware_Notes.md` do not convert with `+0x114d0`.
3. **Hidden shell commands are in this build.** They are registered through a separate routine from the commands the M2000 lists. This settles the "two readings" question in `Firmware_Notes.md` in favour of reading 1 (hidden at run time).
4. **Five resources were already packed before the build**, which is why they look random. Their format is still unknown.
5. **The Wi-Fi firmware is identified:** Philips BGW200 build 7.14.05.26.06 (26 May 2006), BGW211 (11 July 2006), and Agere Hermes II images.
6. **The M2000 works as a UPnP renderer, including queueing the next song** (tested on the unit; section 6).

## 1. The main program is a stream of boot records

`main.bin` walks exactly as 49 records, each a 4-byte address, a 4-byte length, a 2-byte flag word and the data (see also [MAIN-IMAGE.md](MAIN-IMAGE.md)). Laying each record at its address gives the program as it sits in memory: low memory from `0x3c` to `0x1ee9ec` (code and data) and `0x200000` to `0x2b0dc8` (mostly data, strings and the web files).

Because every record header takes 10 bytes in the file but none in memory, **memory address minus file offset changes by 10 at every record**:

| Records | File offsets | Memory address = file offset + |
|---|---|---|
| 1 | `0x18`–`0x10016` | `0x24` |
| 5 (holds the update code) | `0x40038`–`0x50036` | `-0x4` |
| 31 | `0x1e0108`–`0x1eeaf4` | `-0x108` |
| 32 | `0x1eeafe`–`0x1feafc` | `0x11502` |
| 37 | `0x23eb26`–`0x24eb24` | **`0x114d0`** |
| 43 | `0x29e5ac`–`0x29f934` | `0x11494` |

**What this corrects.** `Firmware_Notes.md` gives the load address as `0x114d0`, found by matching address loads to strings. That figure is exact only inside record 37, where most strings are, and within about `0x3c` for records 32 to 43. For code (records 1 to 31) it is wrong by about `0x114d0`. The update code at file offset `0x57fcc`, for example, runs at `0x57fc8`, not `0x6949c`. The addresses in [UPDATER-FINDINGS.md](UPDATER-FINDINGS.md) and `updater-disassembly.txt` are memory addresses and agree with this table. In the table that follows (and in all addresses below), "address" means memory address.

## 2. The built-in web server

### How the files are stored

The web server (Allegro RomPager 4.32) keeps a table of objects. Each entry holds a pointer to the path (such as `/prev.gif`), a pointer to a list of parts, the byte length and a content-type code (`1` GIF, `0` HTML page, `3` form handler, `0xa` icon, `0xc` CSS, `0xd` XML, `0x1b` JavaScript).

- **Pictures and the icon** are stored as chunks. Each chunk is a 2-byte **big-endian** length followed by up to 496 bytes. A GIF of 959 bytes is a 496-byte chunk, then a 4-byte gap (two padding bytes and the next length), then 463 bytes. **That gap is why an ordinary GIF reader failed** about 500 bytes into every image. With the chunks joined, all 22 distinct pictures decode.
- **Pages, stylesheets, the script and the XML files** are lists of parts. Text parts use one byte for each of 96 common HTML phrases (byte `0x80 + n` is entry *n* of a table at `0x215564`, e.g. `0xd3` = ` content=`, `0xb9` = `<html>`). Phrases may contain other phrase bytes. `0xff` followed by `@` to `F` inserts one of seven brand settings (table at `0x211e8c`):

| Code | Value |
|---|---|
| `@` | `SoundBridge` (page-name prefix: `@Style.css` becomes `SoundBridgeStyle.css`) |
| `A` | `Verdana, Arial, Helvetica, sans-serif` |
| `B` | `http://www.rokulabs.com/` |
| `C` | `@B` + `products/soundbridge/` |
| `D` | `#ffffff` |
| `E` | `#330066` (the Roku purple) |
| `F` | `#000000` |

  These look like the settings an OEM build would change (**inferred**). Other parts are filled in when the page is served: message keys (replaced by the menu text in the chosen language), current values, form fields, buttons and repeated rows.

### Checked against the M2000

The diagnostics run saved the size and MD5 of each file the M2000 served. The offline extraction gives the same size and the same MD5 for:

- all 13 player-button GIFs (`prev`, `next`, `play-i/-a`, `pause-i/-a`, `stop-i/-a`, `rpt-one/-all/-off`, `shuf-on/-off`)
- `SoundBridgePresetScript.js` (8,825 bytes)
- `SoundBridgePresetStyle.css` (617 bytes)
- `SoundBridgeStyle.css` (1,899 bytes), once its one live value, the banner picture, is filled with `header.gif`. So the M2000 is served the plain SoundBridge banner, not the radio or OEM one.

The HTML pages cannot be compared this way, because their live values (names, times, settings) differ on every fetch.

### The 63 files

| Kind | Files |
|---|---|
| Pages | `/SoundBridge.html`, `/SoundBridgeNP.html` (Now Playing), `/SoundBridgePresets.html`, `/SoundBridgeConfig.html`, `/SoundBridgeStatus.html`, `/Status.html`, `/Error.html`, `/Disabled.html`, `/DisabledNP.html` |
| Form handlers | `/Forms/SoundBridgeConfig_1` to `_10`, `/Forms/SoundBridgeNP_1` and `_2`, `/Forms/SoundBridgePresets_1` |
| Style and script | `/SoundBridgeStyle.css`, `/SoundBridgePresetStyle.css`, `/SoundBridgePresetScript.js` |
| UPnP | `/DeviceDescription.xml` (device type `urn:schemas-upnp-org:device:MediaRenderer:1`), `/AvTransport.xml`, `/ConnMgr.xml`, `/RenderCtl.xml` |
| Other | `/RCP` (the control protocol over HTTP), `/Allegro`, `/favicon.ico`, eight `/RpError/...` pages |
| Pictures | 13 player buttons; banners `/header.gif`, `/header-radio.gif`, `/header-oem.gif` (700×100); model icons `/M400icon.gif`, `/M500icon.gif`, `/M1000icon.gif` and `/M1001icon.gif` (the same picture), `/M2000icon.gif`, `/R1000icon.gif`, `/MR100icon.gif` (48×48) |

![All 22 pictures](images/firmware-web-images.png)

**Two pictures point to a product beyond the SoundBridge range.** `/MR100icon.gif` shows the word **miuro**, and `/header-oem.gif` reads **Roku POWERED**. The image also contains the text `miuro.com` and the model name `MR1000`. So this firmware has a model profile for a third-party "Roku powered" product called miuro (model MR100/MR1000). The firmware does not say who made it or whether it shipped.

**The configuration page** (now readable in `webpages/decoded/SoundBridgeConfig.html`) has these sections: player name; language, with a link to the current language file, an upload form for a replacement and a "revert to factory" button; standby and restart options; date and time formats; time zone and network time server; and a bitrate setting. The language upload was already known from the live unit (see `Models_Comparison.md`).

### Files

- `webpages/decoded/` holds the 16 text files: 9 pages, 2 stylesheets, 1 script and 4 UPnP files. Values that the unit fills in are shown as `[placeholders]`, except in the saved `SoundBridgeStyle.css`, where the one such value is filled with `header.gif` (what the M2000 is served). `webpages/decoded/pictures/` holds the 23 pictures and the favicon, as the original GIF and ICO bytes.
- `extract_web.py` rebuilds all of these from `main.bin`: `python extract_web.py main.bin IDR_SOUNDBRIDGE_STRINGS_table.tsv <new folder>`. It reads only and will not write into a folder that already exists.
- The earlier `webpages/page1.html` to `page9.html` are raw cuts of the same data and can be ignored.

## 3. Shell commands: present, but registered separately

The command tables in the image hold runs of 16-byte entries: the name, the address of the code that runs it, the help text and a zero word. The automated extraction in `disasm/shell-commands.tsv` (19 December) lists **87** command-table entries — 24 of the 29 that the M2000 lists, plus every hidden command named in `Firmware_Notes.md`. (An earlier manual read of the tables counted 89; the extractor is the authoritative figure, and the small difference is one or two short, help-less runs that it does not treat as a command table. The other five listed commands — `ps`, `mfg`, `sketch`, `irman` and `rcp` — are registered some other way.)

Listed and hidden commands sit side by side in the same tables. For example, `romcheck` (listed) is between `stop` and `flashburn` (both hidden). The code hands each table to the shell in slices, through one of two routines:

- **every command the M2000 lists** goes through one routine (`0x16515c`), which adds it to the shell's ordinary list;
- **every hidden command** goes through the other (`0x166b5e`), which keeps it in a separate list.

The `media…` group (`mediadir`, `mediacopy` and others) chooses between the two at start-up, after a check that probably concerns local storage (**inferred**). On the M2000 it ends up hidden. `ftpsetup` and `ftpaudiorec` use the ordinary routine but are not listed on the M2000, so something else holds them back. This was not followed further.

**What this settles.** `Firmware_Notes.md` left two readings open: hidden at run time (1), or left out of the M2000's build (2). In this image the hidden commands are compiled in and set apart deliberately, so the split between the two lists alone does not show a different build. Reading 1 fits. It does not prove that the M2000's own build is this file: the size limit still says it cannot be.

What makes the shell use the second list was **not** traced here. Several of those commands write the flash. *Update 19 December 2026:* it is now traced. The `mfg` command checks the MD5 of its argument against a stored digest and, on a match, registers the separate list; see [MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 5.

## 4. Resources that were packed before the build

Five resources are stored in the update's resource section as zlib "stored" blocks: exactly 11 bytes more than their content, with no compression. Their content is close to random (7.6 to 7.9 bits per byte for the larger ones). So they were already compressed or encrypted when the image was built, which explains why earlier attempts to read them failed.

| Resource | Bytes |
|---|---:|
| `ID_DECODER_MICROCODE` | 1,760 |
| `ID_FONT_HANFORD_LCD_BITMAP` | 608 |
| `ID_BROADCOM_MICROCODE` | 488 |
| `ID_FONT_EXTENTS_ZURICH_32` | 119 |
| `ID_BITMAP_PROGRESS_ANIM` | 75 |

Tried without success: raw deflate, zlib, gzip, LZMA and bzip2 at offsets 0 to 8; and a repeating XOR key of 1 to 32 bytes on `ID_FONT_EXTENTS_ZURICH_32` (if it were a table of character widths, the right key would make it small numbers; none does). Their names are in the main program's resource list, so they are used. Reading them would need the code that loads them.

*Update 19 December 2026:* the code that loads three of them has been read ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 4). `ID_FONT_EXTENTS_ZURICH_32`, `ID_BITMAP_PROGRESS_ANIM` and `ID_BROADCOM_MICROCODE` are not used as a font, a picture or microcode: their bytes are only copied into one buffer that a protected routine reads. That routine was deliberately not followed further.

## 5. Wi-Fi and other microcode

| Resource | What it is |
|---|---|
| `ID_BGW200_MICROCODE` (112,456 bytes) | ARM firmware for the Philips BGW200 Wi-Fi chip: "WLAN SOFTWARE BUILD VERSION 7.14.05.26.06", "Copyright 2006 Philips Semiconductors Inc.", built 26 May 2006, "BUILD FOR RELEASE" |
| `ID_BGW200_PARSER_CODE` (4,428 bytes) | small ARM program, same vector-table start as the BGW200 firmware |
| `ID_BGW211_MICROCODE` (235,044 bytes) | ARM firmware for the BGW211, built 11 July 2006; WPA messages ("IBSS WPA is not supported") |
| `ID_AGERE_MICROCODE_1` to `_4` (406, 8,944, 5,496 and 47,364 bytes) | images for Agere's **Hermes II** chip, used in CompactFlash Wi-Fi cards. Each starts with its own length in 16-bit words (for example `0x5c81` × 2 + 2 = 47,364) and the tag `0x0857`. `_2` contains "HERMES 2" and a default "non-specified SSID !!"; `_1` is mostly zeros |
| `ID_BROADCOM_MICROCODE`, `ID_DECODER_MICROCODE` | packed; see section 4 |

This agrees with `NETWORK-AND-WIFI.md`: one image carrying drivers for the Philips modules and for Agere-based CF cards. Which one the M2000's Wi-Fi card uses has not been read from the card.

## 6. The M2000 as a UPnP renderer (tested 17 December 2026)

A live test on the M2000 (3.0.44), using its address directly. Two 6-second test tones (WAV) were served from the PC; nothing was changed on the unit except what it played.

- **The description and services answer.** `/DeviceDescription.xml` on port 80 gives a `MediaRenderer:1` named "Roku SoundBridge M2000" (DLNA `DMP-1.00`), with RenderingControl, ConnectionManager and AVTransport at `/UD/?0`, `/UD/?1` and `/UD/?2`. `GetTransportInfo`, `GetMediaInfo`, `GetPositionInfo` and `GetVolume` all answer.
- **`SetAVTransportURI` and `Play` work.** The unit fetched the first file at once and played it.
- **`SetNextAVTransportURI` works, and the unit moves on by itself.** Two seconds after the next file was queued, the unit fetched it (well before it was needed). When the first file ended, the reported track changed from 1 to 2 with no action from the PC, the second file played, and the unit stopped on its own at the end. Each call returned 200 with no fault.
- **It reports the track number and position, but not the address.** `TrackURI` and `CurrentURI` read "unknown track uri" throughout, so a controller has to remember what it sent.
- **It was not found by discovery.** Neither a general nor a targeted SSDP search got a reply, and no announcements arrived in 20 seconds. Either the unit does not use SSDP, or the PC's firewall dropped the replies; this test cannot tell which. Control by known address works regardless. **Correction 18 December 2026:** the unit does answer. The test PC has a second (virtual) network adapter, and a search sent without choosing an adapter went out on that one. Sent from the LAN address, an `ssdp:all` search got a reply from the M2000 with `/DeviceDescription.xml` on port 80.

**Second test, with Lyrion songs (17 December 2026).** Three MP3 songs from the Lyrion server on the PC (`/music/<id>/download`, about 3 minutes each), sent by address with title and artist:

- **The unit moved on by itself twice:** "Arrival" to "Ring, ring" to "So long", each at the end of the song, with no action from the PC. The next song was queued with `SetNextAVTransportURI` a few seconds into the current one each time, so queueing works repeatedly, as a queue needs.
- **It reports the title back** from the metadata it was sent (`TrackMetaData`), and the track number and position. `TrackDuration` is always `0:00:00`.
- **Seek is not supported:** `Seek` (REL_TIME) is refused with error 710, "Seek mode not supported".
- **The app's Now Playing screen worked** with this playback: about 8 to 12 seconds after the song started, the display showed the cover, title, album and elapsed time against the song's length.
- Not tried: FLAC (the Lyrion library has only MP3s), pausing, and a queue that runs out while the app is also driving the unit through RCP.

**Used by the app (built 17 December 2026).** The Lyrion bridge now plays its queue this way: `bin/py/avt.py` sends the song now and the next one, the unit moves on by itself, and the app falls back to the older playlist-file method if the unit does not accept UPnP. Tested through the app with a 16-song album: automatic moves to the next song, and Next and Previous, all worked. Not yet tried: FLAC, pausing, the fallback in practice.

## Still open

- The format of the five packed resources. (Three are not fonts, pictures or microcode at all; see the update at the end of section 4.)
- Who made the miuro (MR100/MR1000), and whether it shipped.
- UPnP playback was tested with WAV tones and three Lyrion MP3s (section 6); FLAC and pausing are untested, and Seek is not supported.
