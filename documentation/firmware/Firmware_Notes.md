# SoundBridge firmware and software upgrade notes

Unit tested: SoundBridge M2000, software 3.0.44 Release, Blackfin revision 3, 12 December 2026.
For what is inside the firmware image itself see [Firmware_Image_Format.md](Firmware_Image_Format.md), with the fonts, graphics and text in [Firmware_Fonts.md](Firmware_Fonts.md), [Firmware_Graphics.md](Firmware_Graphics.md) and [Firmware_Strings.md](Firmware_Strings.md). For the servers the firmware names and where presets are stored, see [Firmware_Servers_and_Presets.md](Firmware_Servers_and_Presets.md). This file is about the update process.

Sources: the unit's own shell (port 4444, read-only commands only) and strings read from `documentation/firmware/main.bin` and `firmware/update.rok`. Nothing was flashed.

## Summary: does one update.rok fit every model? (15 December 2026)

Short answer: **no, the working assumption is that there are multiple ROM builds, sized to the flash chip fitted, and this file is one of them, not a universal one.**

What is established, in order of confidence:

1. **The flash chip sets the limit, not the model name.** The update code reads the chip's ID at start-up and looks up its capacity in a table; the accepted size is that capacity minus three 64 KB sectors. Confirmed against the M2000 (chip ID 0x14, 2 MB, limit 1,900,544 bytes, matching the unit's own refusal point). The code lists further entries for 4 MB, 1 MB and 512 KB chips (see "The update limit depends on the flash chip" below); those are read from the code, not tested on other hardware.
2. **This `update.rok` (2,393,476 bytes) does not fit the M2000's chip**, and cannot be the file the M2000 installed, because the owner updated this unit years ago from Roku's live server and it still runs 3.0.44 today.
3. **This file is almost certainly the M1001 build.** The owner got it from the archive.org copy the Lyrion write-up points to, and an M1001 was flashed from that exact copy. Combined with point 1, that makes it the build for whatever chip size the M1001 has (probably 4 MB, by elimination against the M2000's 2 MB and the 1,900,544-byte line).
4. **A third-party article (Andrew B. Powers, 2020)** says the second generation (including the M1001) "had a larger flash ROM" than the first generation (M500, M1000, M2000), with no figure given. This is consistent with 1 to 3 but is a magazine summary, not a Roku specification.
5. **The image itself is built to run on several hardware variants**, not just one model: it carries drivers for five display types, two Ethernet chips, and several Wi-Fi paths (Agere/Atmel CompactFlash cards and the Philips BGW200/BGW211), and it reads the hardware at start-up to decide which to use. This supports a "union build per chip size" picture rather than one universal build: a bigger chip can hold the superset of code and resources; a smaller one needs a trimmed build.
6. **Revised twice. The Chinese-specific fonts look genuinely absent; the Wi-Fi microcode is now unclear.** The M2000 draws Han characters correctly, but `RCP ListLanguages` shows it offers Japanese as a menu language and not Chinese, so the earlier drawing test could not actually prove the Chinese fonts are present; this part is a solid, direct read of the unit. Removing `ID_FONT_CHS_14` and `ID_FONT_CHT_14` (315,836 bytes) alone still leaves the file 177,096 bytes over the M2000's limit; removing the 9 Wi-Fi/decoder microcode resources as well (217,960 bytes) brings it to 1,859,680 bytes, 40,864 bytes under the limit — the first combination found that fits. But this unit has a CompactFlash Wi-Fi card that simply was not fitted when `ifconfig` and `ps` were read, so "no Wi-Fi interface, no Wi-Fi thread" says nothing about whether the microcode is actually present; it would look the same either way. Reading the unit again with the card inserted would test the Wi-Fi half directly; the font half does not depend on it.
7. **Not settled:** what exactly differs in a 2 MB-sized build (main program size against resource placement); whether the M1001's chip has actually been read with `romcheck`; and whether the shell commands the M2000 doesn't expose (`flashburn`, `httpget`, `srbset`, the Wi-Fi and BGW commands, and others) are compiled out of a smaller build or only hidden at run time on every build alike. That last thread was not pursued further.

See the dated sections below for the evidence behind each point.

## What the unit reports

| Check | Result |
|---|---|
| `version` | 3.0.44 Release, blackfin revision 3 |
| `romcheck` | Rom 0: 512 KB (8 sectors of 64 KB). Rom 1: 2 MB (32 sectors of 64 KB) |
| `memstat` | 13,343 KB total, 5,207 KB used |
| `ifconfig` | DHCP, DNS 1 = the router (192.168.1.1), DNS 2 = none |
| `softwareupgrade checklocal` | "upgrade not available" (no card, nothing to find) |
| `softwareupgrade checknet` | **ErrorDNSFailed** |
| `nslookup soundbridgeupgrade.rokulabs.com` | Non-existent domain, so the Roku update site is gone |

## softwareupgrade (shell, port 4444)

`softwareupgrade net|checknet|local|checklocal`. It takes no URL or file name. There is no login on the shell.

- `checknet` and `net` ask `http://soundbridgeupgrade.rokulabs.com/cgi-bin/check-for-upgrades` (plain HTTP, hard-coded in the firmware). The answer is in HTTP headers: `Url`, `Versionnumber`, `Md5sum`, `Bytesize`, `PromptUrl`.
- The unit then downloads whatever `Url` says, so the file can come from any address.
- Order of steps: downloading, copying, **verifying the MD5**, erasing flash, burning, verifying, reboot. A wrong MD5 stops it before the erase.
- Errors in the firmware: DNS failed, HTTP result, timeout, out of memory, upgrade too large, newer upgrade available, MD5 verification failed, flash erase / burn / verify failed, can't run with a server connected, upgrade in progress, awaiting post-upgrade reboot.
- The same code is behind the RCP commands `CheckSoftwareUpgrade` and `ExecuteSoftwareUpgrade` (port 5555).
- No signature or key check was found. The only integrity check is the MD5 the server supplies. (The "header crc mismatch" message is the loader checking the file format.)
- `local` / `checklocal` look on local storage (CF card). The file name is probably `UPDATE.ROK`, but that is a guess from the strings. There is also a separate card route using `sd:/Roku Update Authorization.txt`, which writes the internal NAND. (Corrected 15 December: that route is for a retail demo unit's NAND, not the main firmware. See "The CF card route, what the firmware says" below.)

## The files in the firmware folder

- `update.rok`: 2,393,476 bytes, MD5 `1d6c6bb1bdc055b2026bb72a834c6960`. Compressed (it barely shrinks further). Contains the version string 3.0.44, the same as the unit now runs. It has a ROKU header and a trailer.
- `x/main.bin`: 2,811,710 bytes. Appears to be an unpacked image. How it was made is not recorded.

## What stops a local upgrade today

1. `soundbridgeupgrade.rokulabs.com` does not resolve, and the router (a Vodafone Ultra Hub) has no known way to override a DNS name. The unit's only DNS server is the router.
2. `py/fwserver.py` deliberately sends a wrong MD5, so the unit stops before it writes.

## Ways round it, without flashing

- **DNS route:** run a small DNS server on this PC that answers only that one name, and point the unit at it with `ipset` (this changes the unit's network settings). Then the existing dry run in `fwserver.py` can be tested end to end: the unit asks, downloads and rejects the file. Port 80 is free on this PC.
- **Card route:** put `UPDATE.ROK` on a CF card and run `checklocal`. This needs a CF card and reader, and the exact file name is unconfirmed.

## Recovery

The manuals say Safe Mode starts if the software is corrupted, or by powering on while holding any remote button. Its menu offers software update, network setup and factory defaults.

## Result of the first real try (13 December 2026)

With the DNS server and update trial running, the unit's `softwareupgrade checknet` returned "upgrade available: 3.0.99" (the trial's offer). `softwareupgrade net` then stopped with **ErrorUpgradeTooLarge** before it asked for the file. Nothing was downloaded or written and the unit stayed on 3.0.44. Offered size: 2,393,476 bytes, which is 296,324 bytes over 2 MiB (the size of Rom 1). *Answered later:* the limit is 1,900,544 bytes on this unit's 2 MB chip (see "The update limit depends on the flash chip" below).

The unit's request carries its identity: `mymac=<MAC>&myver=3.0.44`. It also posts a usage report to `/cgi-bin/debug4` first.

The unit is now set to a manual address (192.168.1.149, DNS 1 = the PC, DNS 2 = the router). To undo: `ipset`, choose A (automatic), reboot.

## Inside update.rok (read-only analysis, no unit involved)

All 2,393,476 bytes are accounted for. Chunks start with the bytes `UKOR` (ROKU spelled backwards) and a 4-byte little-endian length. Tags are stored backwards too.

| Offset | What | Size |
|---|---|---|
| 0x0 | Header record, tag `MODE1RUN`, points at 0x802e | 24 |
| 0x18 | Blackfin boot stream: the loader. Contains zlib inflate code and "loader: bootsplash" | 32,790 |
| 0x802e | `VER1ZLIB` chunk: the main program, zlib-compressed. Inflates to exactly `x/main.bin` (2,811,710 bytes, MD5 79a91ca7...) | 1,408,652 |
| 0x15fec4 | `VER1ZRES` chunk: resources (bitmaps, language text and certificates, listed as `ID_...`) | 951,964 |
| 0x24856a | Trailer: `ROKU`, length 16, then an MD5 | 26 |

- The chunk header for the main program holds the compressed size, the inflated size (0x2ae73e = 2,811,710) and the CRC32 of the inflated image (0x10ab0e01, confirmed).
- **The trailer MD5 (`d9c9d422ea215745528de598c4c56121`) is the MD5 of everything before the trailer, and it matches.** So the file is complete and undamaged. The MD5 of the whole file is `1d6c6bb1bdc055b2026bb72a834c6960`. *Answered later:* the network route compares the server's `Md5sum` header with the MD5 of the **whole file**; the card route compares the trailer value with the MD5 of everything before the trailer (see "Update code trace" below).
- No signature was found anywhere: only these checksums. The updater also checks no model, version or header field before it erases the flash ([UPDATER-FINDINGS.md](UPDATER-FINDINGS.md), "What the updater checks before it erases the flash").
- The resources include `ID_WMDRM_DEVICE_CERT`, `ID_APPLE_ITUNES_CERT` and `ID_APPLE_FAIRPLAY_CERT`. Keep the file private.
- The header field 0x2ce014 (2,940,948) is in the main program's chunk header. It is 129,238 bytes more than the inflated size, so it is most likely the program's memory footprint (code plus zeroed data), not a flash size. *Confirmed 19 December 2026:* the loader uses it as the end of the loaded program and keeps its unpacking area above it ([LOADER-IMAGE.md](LOADER-IMAGE.md)). See "Format of update.rok, fully decoded" below.

## What is still unknown

- **Confirmed by the owner (17 December 2026):** the only known successful use of this `update.rok` is on an M1001, where it installed. Whether this build would run on an M2000 is not determined: the M2000's update check refuses a file of this size before downloading (see "Finding the size limit"), so it has never been tried there, and it is larger than the M2000's whole 2 MB chip.
- Why other people could flash an M1001 with this file (see "Why the file is over the limit" below). Whether the M1001's limit is higher than the M2000's has not been tested.

*Revised 19 December 2026.* Which MD5 the unit checks, where `checklocal` looks and what the size limit is have since been answered from the code: see "Update code trace" and "The update limit depends on the flash chip" below.

## Getting the firmware out of the unit

- **No built-in way.** The shell (33 commands) and RCP (149 commands) have nothing that reads out or dumps flash or memory. `romcheck` only prints the ROM sizes.
- **Hidden commands exist but are not available.** The firmware contains `flashburn` (bulk erase and write), `flashverify` (compare ROM with a buffer), `flashprotect` (write protection of the M25P40 safe-mode boot ROM), `httpget`, `md5`, `ftpsettings`, `ftpaudiorec` and `mediadir`/`mediacopy`. On this unit each one answers "command not found". Nothing here switches them on, and none of them reads flash out: they write it or compare it. `flashverify` is read-only, but it needs `httpget` to load a buffer first.
- **Chips.** Rom 0 (512 KB) is an ST M25P40 serial flash and is the "safe mode" boot ROM. Rom 1 is 2 MB. Settings live in a second flash ("CascadeSettings").
- **A hardware read** is the only real way: an SPI programmer and a SOIC clip on the chips with the unit powered off (for example flashrom). That needs the case opened.
- **Software image.** `update.rok` is the shipped 3.0.44 image and `x/main.bin` is its unpacked main program. Both match the running version, but nothing proves they match the chips byte for byte.

## Finding the size limit (13 December 2026)

The trial now has a test mode (`advertise`, `cut` in `/api/fwtrial`): it claims a size and hangs up after `cut` bytes, so a download can never complete. The unit then stops with `ErrorTimeoutReceivingData` after "DownloadingUpgrade 0%". It never reaches the copy, MD5 or erase steps, so nothing could be written. Each try was `softwareupgrade net` from the shell.

| Advertised size | Result |
|---|---|
| 2,393,476 and 2,000,000 | ErrorUpgradeTooLarge (before any download) |
| 1,937,500, 1,906,250, 1,902,343, 1,901,366 | ErrorUpgradeTooLarge |
| 1,900,390 and below (1.5 MB tried) | Download started, then ErrorTimeoutReceivingData |

The limit is between 1,900,390 and 1,901,366 bytes, which fits **29 sectors of 64 KB = 1,900,544 bytes**. Rom 1 has 32 sectors, so 3 are probably kept back. The check uses the size the server advertises, before any download.

So `update.rok` (2,393,476 bytes) is about 493 KB too big. The loader plus the main program is only about 1.44 MB, so the resources chunk (952 KB) is probably stored somewhere other than Rom 1, or the file is a different packaging. That is not confirmed.

## Unit set back to normal (13 December 2026)

`ipset` with A (automatic), then a reboot. The unit again has a DHCP address (192.168.1.149) with the router as its only DNS server. The update trial on the PC is switched off, so nothing depends on the PC any more.

## Format of update.rok, fully decoded (15 December 2026)

Moved to its own document: [Firmware_Image_Format.md](Firmware_Image_Format.md). It covers the chunk layout, every checksum, the resource index and the rebuild rules. The short version: the resources header checksum (`0x342b02b5`) is a plain CRC32 of the resource payload, and a file rebuilt from its parts is byte-identical to the original.

## Why the file is over the limit (inference, 15 December 2026)

The limit found on the M2000 is 1,900,544 bytes (29 sectors of 64 KB). Sizes of `update.rok` with parts taken out, built in memory only and not saved:

| Variant | Size | Against the limit |
|---|---|---|
| As shipped | 2,393,476 | 492,932 over |
| Without the three CJK fonts (`ID_FONT_CJK_16`, `ID_FONT_CHT_14`, `ID_FONT_CHS_14`) | 1,812,336 | 88,208 under |
| Also without `ID_BGW200_MICROCODE`, `ID_AGERE_MICROCODE_3`, `ID_AGERE_MICROCODE_4` | 1,719,340 | 181,204 under |

The three CJK fonts alone are 580,908 bytes, which is more than the 492,932 the file is over by. So this looks like the full international image, including the Japanese and Chinese fonts. The likely explanations for other people flashing an M1001 with it are either that the M1001 has more room than the M2000, or that they flashed a build without those fonts. The first would only be proved by testing an M1001's limit; the second by seeing their file. **Neither has been confirmed.**

Cautions:

- A file with resources removed has **not** been tried on any unit. The firmware may fail or crash if it looks up a font or microcode that is missing (the Wi-Fi microcode is chosen by the radio chip, so removing the wrong one could break Wi-Fi). Do not flash a trimmed file to a unit that cannot be recovered. Safe Mode is the only way back (see Recovery).
- The size check happens before any download, using the advertised `Bytesize`, so a trimmed file can be tested against the limit with the existing no-write trial first. That still writes nothing.
- The file contains the WMDRM device certificate and the Apple iTunes and FairPlay certificates. Keep it, and anything rebuilt from it, private.

## The CF card route, what the firmware says (15 December 2026)

Offline only: strings in `documentation/firmware/main.bin` and the model notes in `documentation/manuals/Models_Comparison.md`. No unit was touched and no card was tried.

**Does the unit have a card slot?**

- **M1000 and M2000:** a CompactFlash slot on the left side. Its documented use is the 802.11b Wi-Fi card.
- **M1001:** no card slot (the v2.5 guide), because Wi-Fi is built in.
- **So the card route cannot be used on an M1001.** Anyone who flashed an M1001 must have used the network route (the shell's `softwareupgrade net`, or the RCP `ExecuteSoftwareUpgrade`), most likely with their own server in place of the dead Roku one. That is the route this project already uses, so the size limit applies to it and to the M1001's own limit, which has not been measured.

**What the firmware contains for the local route**

- The file name `UPDATE.ROK` is a literal at 0x23197e, in the same data as the network check's fields (`mymac`, `myver`, `Url`, `Versionnumber`, `Md5sum`, `Bytesize`, `PromptUrl`). This supports the guess that `softwareupgrade local` and `checklocal` look for that file name. The folder or drive it looks in is not shown by the strings, so it is still unknown.
- Three storage prefixes exist in the firmware: `sd:/`, `cf:/` and `nand:/`. `cf://` is also used when browsing songs, so the unit does read files from a CF card.
- The messages for the local route are the same ones as for the network route (`CheckingUpgradeAvailability`, `CopyingUpgrade`, `ErrorUpgradeTooLarge` and so on), so it probably shares the same size check. *Confirmed later from the code* ("Update code trace" below).

**The `Roku Update Authorization.txt` route is not the main firmware**

The strings around it (`sd:/demojuicer.bin`, `cf:/rokudemo.lib`, `sd:/rokudemo.lib`, `nand:/rokudemo.lib`, "Beginning Internal Nand Flash Update...", "Updating internal demo nand...", "internal nand not detected", "juicer file too small", "juicer file too large", "Remove Card and Re-Power.") describe loading demo content into the internal NAND of a retail demo unit. It is not a way to flash the main software, and it should be left alone.

**Shell commands that mention the NAND** (strings only; availability on this unit not checked): `idnand` ("read the chip ID back from the NAND FLASH"), `nandimage` and `nandverify` ("Copy an image from a URL to the NAND", "Verify an image from a URL to the NAND"). The earlier check found the other hidden commands answered "command not found", so these probably do too.

**Still unknown**

- Which physical card or drive `checklocal` and `local` read. *Partly answered:* the code looks for `UPDATE.ROK` in the root of each mounted volume and applies the same size check ("Update code trace" below); which device each volume is has not been seen.
- Whether the M2000 mounts an ordinary CF storage card (a Wi-Fi card is a CF I/O card). The firmware reads `cf://` music, which suggests it can.
- What the card must hold: probably FAT, with `UPDATE.ROK` at the top level.
- Whether any of this works on the M1001: it has no slot, so the card route does not exist for it.

**Next, if a card is available:** put a harmless file named `UPDATE.ROK` (not the real firmware) on a FAT-formatted CF card and run the read-only `checklocal` from the shell, to see whether the unit finds a file and what it says about it. `checklocal` only checks; it does not write.

## Reading the update code in main.bin: where it stands (15 December 2026)

Goal: find out whether the unit keeps a downloaded update in RAM or writes it somewhere before applying it, and what `checklocal` reads from a card. Not finished. Parked at the time; a later disassembly (see the update code trace below) answers part of it. Originally parked until a Blackfin disassembler was available.

**What is known**

- `documentation/firmware/main.bin` is Blackfin code, little-endian, **loaded at address `0x114d0`** (file offset + 0x114d0 = memory address). Found by matching the 32-bit address loads (`Rn.L` / `Rn.H` pairs) in the code to the positions of strings; 754 of them line up.
  - *Correction 17 December 2026:* `main.bin` is 49 boot records, and the offset-to-address sum changes by 10 at every record header. `0x114d0` is exact only in record 37 (where the strings are). For the update code (record 5), memory address = file offset − 4, so the offsets below are very nearly the memory addresses already. See [Firmware_Further_Findings.md](Firmware_Further_Findings.md), section 1.
- The update code, as file offsets (add 0x114d0 for the address):
  - `0x57fcc` to `0x59cf8`: the checker and downloader. It uses the strings `mymac`, `myver`, `Url`, `Versionnumber`, `Md5sum`, `Bytesize` and `PromptUrl`, and names `UPDATE.ROK` (reference at `0x585f8`).
  - `0x5f7f6` to `0x60040`: the update steps and error names (`CheckingUpgradeAvailability`, `DownloadingUpgrade`, `CopyingUpgrade`, `ErrorUpgradeTooLarge`, `EraseFailed`, `BurnFailed`, `VerifyFailed` and others). This block of references repeats several times, probably one copy for the shell, one for RCP and so on.
- The shell help text for `softwareupgrade` is referenced from about `0x5f790`.

**What is not known**

- Whether the download is held whole in RAM, and what `CopyingUpgrade` copies from and to. *Answered 19 December 2026 from the code:* both routes allocate one memory buffer the size of the file (`0x192ece` card, `0x193018` network, after the size check) and read the whole file into it; the MD5 check, burn and verify all work from that buffer. Nothing is written anywhere before the erase.
- Which drive and folder `checklocal` and `local` read. *Answered:* the root of each mounted volume (see below).

**To continue**

- **Disassembler:** needs a Blackfin one. The standard is `bfin-elf-objdump` from GNU binutils (the old Analog Devices Blackfin toolchain had Windows installers). IDA Pro also supports Blackfin. This PC has no C compiler, so building binutils here is not practical. Command: `bfin-elf-objdump -D -b binary -m bfin --adjust-vma=0x114d0 main.bin`.
  - *Correction 17 December 2026:* `main.bin` is a boot-record stream, so a single `--adjust-vma` cannot give correct addresses for the whole file. Disassemble one record's payload at a time, at that record's own address (see [Firmware_Further_Findings.md](Firmware_Further_Findings.md), section 1).
- **Alternative with no code reading:** run the no-write update trial with an advertised size under the limit (about 1.5 MB) and a download that never completes, and read the shell's `memstat` during the download to see whether used memory grows by about the file size. This needs the same DNS and `ipset` change as before, which is undone afterwards (see "Unit set back to normal").

## Update code trace (from a disassembly, 15 December 2026)

A separate static analysis of the same file, with a Blackfin disassembly of the update code, is in [UPDATER-FINDINGS.md](UPDATER-FINDINGS.md) (see also [MAIN-IMAGE.md](MAIN-IMAGE.md) and [LOADER-IMAGE.md](LOADER-IMAGE.md)). It is a reading of the code, not a test on a unit. Points that bear on this document:

- **The size limit is worked out in the code:** the maximum is the flash size minus three erase sectors. For the 2 MB chip (the image names an `M25P16`) that is 2,097,152 &minus; 3 &times; 65,536 = **1,900,544 bytes**, the same figure found by testing the M2000. So the three held-back sectors are no longer just a guess from the number.
- **The card route has the same check.** The local path compares the file size with the same maximum and reports `ErrorUpgradeTooLarge`, so putting `update.rok` on a card would not get round the limit.
- **`checklocal` only looks for a file called `UPDATE.ROK`** in the root of a mounted volume. It does not check the file's contents.
- **Two different checksums.** The card route checks the MD5 stored in the 26-byte trailer (over everything before it). The network route checks the `Md5sum` header against the MD5 of the whole download, trailer included.
- **What an update does:** erase the flash (a bulk erase of the chip), write the whole file from offset zero, then read it back and compare. It reports `ErasingFlash`, `BurningFlash` and `VerifyingFlash` as it goes.
- **No redirects are followed** on the update check or the download, and no signature check was found.

## The update limit depends on the flash chip (15 December 2026)

The size limit is not fixed per model. At start-up the firmware reads the flash chip's ID code and fills in a table entry for it; the most an update may be is the chip's capacity minus three 64 KB sectors. The sector counts were read from the instructions in `main.bin` (stores to the table entry at offset 4, near `0x8894a` to `0x88aaa`); the chip names are the strings `M25P32 (4 Mb)`, `M25P16 (2 Mb)`, `M25P80 (1 Mb)`, `M25P40 (512 Kb)` and `M25P20 (256 Kb)` at `0x23a2c6` onwards.

| Chip ID code | Chip named | Sectors | Flash | Update limit | `update.rok` (2,393,476 bytes) |
| --- | --- | ---: | --- | ---: | --- |
| 0x15 | M25P32 | 64 | 4 MB | 3,997,696 | fits |
| 0x14 | M25P16 | 32 | 2 MB | 1,900,544 | too large by 492,932 |
| 0x13 | M25P80 | 16 | 1 MB | 851,968 | too large |
| 0x12 | M25P40 | 8 | 512 KB | 327,680 | too large |

- **Confirmed on the unit:** the M2000 reports Rom 1 as 32 sectors of 64 KB, which is the 0x14 row, and its refusal point (1,900,390 to 1,901,366 bytes) brackets 1,900,544.
- **Inferred, not tested:** the other rows. The pairing of ID code to chip name is by order and sector count. Code 0x11 uses a different instruction form and was not decoded (probably a 256 KB chip).
- **What it suggests:** this one file can only be accepted where Rom 1 is the 4 MB chip. If the M1001 has one, that would explain why others could flash it with `update.rok` while the M2000 refuses it. Nothing found online confirms or refutes this (searched 15 December 2026).
- **Does not prove backwards compatibility.** The size check is one of several; the image also names models (M400, M500, M1000, M2000, M1001, R1000), but no source says it has been run on all of them.

## What the M2000 tells us about its own update (15 December 2026)

**Facts from the owner and from tests on the unit**

- **The unit was updated from Roku's server.** The owner updated this M2000 years ago, while the update server was still running. It now reports software 3.0.44 Release. So the server sent this unit a 3.0.44 build that fitted its flash.
- **Its flash is 2 MB.** `romcheck` (15 December 2026): Rom 0 = 524,288 bytes, 8 sectors; Rom 1 = 2,097,152 bytes, 32 sectors; 65,536 bytes per sector. The update code writes the downloaded file from offset zero for its whole length, so the file this unit received was at most 1,900,544 bytes (the update limit) and in any case under 2,097,152.
- **The `update.rok` in this repository is 2,393,476 bytes (identical copies at `firmware/update.rok` and `firmware/FlashCardUpdate/update.rok`). It cannot be the file this M2000 installed.** It is 492,932 bytes over the limit and 296,324 over the whole chip.
- **It draws Han characters, but that does not by itself mean it has the Chinese fonts.** `cjk_display_test.py` drew `A 日本語 中文 漢字 한` on the display with six of the unit's fonts and read the screen back. With the Zurich fonts (font numbers 2 and 3) the Japanese and Chinese test characters drew correctly; Hangul showed an empty box. The other fonts showed boxes for every non-Western character. See ![the display read back](images/firmware-unit-cjk-display-test.png). **At the time this was read as the unit having both Japanese and Chinese fonts, but the test cannot tell them apart:** `中文` and `漢字` use Han ideographs that `ID_FONT_CJK_16` (the Japanese-style font) also covers, so the drawing says nothing about whether `ID_FONT_CHS_14`/`ID_FONT_CHT_14` (Chinese-specific) are present. The later check below (`ListLanguages`) points the other way: Japanese is offered, Chinese is not.

**Where our file came from.** The owner downloaded this `update.rok` from archive.org, the copy the Lyrion write-up points to (the owner's account; the hash was not compared with a second copy). So it is the file the M1001 owners flashed (one M1001 went from 2.4.4 to 3.0.44 with it). That makes it a build known to install on an M1001, and, by the size rule, probably one for a unit with a 4 MB flash chip. This is inferred: the M1001's chip has not been read.

**What follows (inferred)**

- **The trimmed-fonts idea does not fit.** Earlier in this document, removing `CJK_16`, `CHT_14` and `CHS_14` (580,908 bytes) brings `update.rok` to 1,812,336 bytes, under the limit. This was read as meaning the unit, which got a file under the limit, still draws CJK so its build did not simply leave those fonts out; a later check (`ListLanguages`, see below) suggests it is the two Chinese-specific fonts that are left out, while the Japanese one stays, which does fit the size once the Wi-Fi microcode is removed too.
- **The M2000 build was a different file.** Either its main program was smaller (for instance without some of the Wi-Fi code blocks), or its resources are stored somewhere other than Rom 1. Which is not known.
- **Our file is probably the M1001 build** (see where it came from, above), and so probably for a 4 MB flash chip. This is the working assumption: builds differ by hardware, and the server chose which to send. It does not yet explain how a 2 MB unit holds CJK fonts.
- **The server could send a different file to each unit.** The check sends `mymac` and `myver`, and can send `srb` (256 bytes read from flash; very probably holds the model and serial, since `srbset` writes them). The reply carries its own `Url`, `Md5sum` and `Bytesize`. No Roku server code survives, so its rules are unknown. The model names inside `update.rok` (M400, M500, M1000, M2000, M1001, R1000) may simply be a shared header.

**Online search (15 December 2026)**

Nothing found confirms which file went to which model, or the flash chip of any model. No Roku release notes or compatibility list for 3.0.44 survive. Forum posts only show owners treating 3.0.44 as the newest version they have seen; a tester ran 3.0.44 and 3.0.52 on R1000s, M1001s and newer M1000s, and had no M500s, older M1000s or M2000s. Roku's download pages are gone.

**Article by Andrew B. Powers (read 15 December 2026)**

[Roku SoundBridge: saving a timeless network music player with nginx proxy](https://www.andrewbpowers.com/stories/2020/12/8/roku-soundbridge-saving-a-timeless-network-music-player-with-nginx-proxy) (8 December 2020) is about an nginx proxy for HTTPS radio streams, not about updating firmware. Its relevant statements, in its own words:

- The first generation is the M500, M1000 and M2000. The second generation includes "the M1001 as the successor to the M1000".
- "The second-generation SoundBridge models, including the M1001, were based on a different audio architecture than the first-generation M500, M1000, and M2000."
- The second generation "had a larger flash ROM, and Wi-Fi was built in." No size is given.
- It does not mention the R1000, ROM sizes in numbers, a firmware file or an update method.

This supports the working assumption: the M1001 (second generation) has more flash than the M2000 (first generation), and the two generations may need different builds. It is a magazine-style summary by a third party, not a Roku specification, so it gives no figures.

## Comparing the M2000 with the image, and what the image supports (15 December 2026)

**On the unit (read-only commands, port 4444):** `version` 3.0.44 Release (Blackfin revision 3); `displaytype` Large VFD; `ifconfig` shows a single Ethernet interface (`ENET`, MAC in the Roku range 00:0D:4B), no Wi-Fi interface; `romcheck` 2 MB and 512 KB; `memstat` about 13.3 MB of RAM. The unit's shell lists 29 commands (saved in `unit-shell-m2000-3.0.44.txt`).

**In the image (strings in `main.bin`)**

- **One image supports many hardware variants, chosen at start-up.** It names the models M400, M500, M1000, M2000, M1001 and R1000 (MR1000 in one place), each with its own web-page icon (`/M2000icon.gif` and so on). It has display drivers for a 16x2 LCD, small VFD, large VFD, small direct VFD and small-and-tall direct VFD, and the `displaytype` command reports which one it found. It has two Ethernet drivers (D-Link DE-220 and Davicom DM9000AE) and several Wi-Fi paths: Agere and Atmel CompactFlash cards, and the Philips BGW200 and BGW211 adapters (with their microcode in the resources). It also names CompactFlash and NAND storage commands.
- **This is evidence for a union build.** The code looks up what hardware it is on rather than being built per model. So a file with all of it in is plausible for a larger chip, and a build for a 2 MB chip would have had to leave much of it out.
- **The unit exposes fewer shell commands than the image contains.** The image registers well over 60 (for example `flashburn`, `flashverify`, `flashprotect`, `httpget`, `md5`, `htplay`, `ftpsetup`, `mediadir`, `mediacopy`, `idnand`, `checkcfmemcard`, `netstat`, `allpixelson`, `threadstack`, `setessid`, `setwirelessregion`, `srbset`, `srbdump`, `srbdecode`, and the BGW200 commands `phreset`, `phstats` and others). The M2000 lists 29, and `help` for the others answers "unknown command" (`help mfg` answers "No help for mfg"). Two readings, not yet told apart: (1) the same build hides them at run time (a release setting or an unrun `mfg` mode), or (2) the unit's build was compiled without them, which would make it a different build from this file. `srbmod` is the only `srb` command the unit lists.
- **The word "Release" is in the image** (`0x246e78`), so the "Release" the unit reports does not by itself separate the two builds.

**How the shell registers its commands: answered 19 December 2026.** The gate exists. In this image the hidden commands are compiled in but kept in a separate list, and the `mfg` command registers them only when the MD5 of its argument matches a digest stored in the image (a factory password); otherwise it does nothing ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 5). Reading 1 therefore fits. It does not prove that the unit's own build is this file: the size limit says it cannot be.

**Still open:** which parts a 2 MB build left out. Running `mfg` on the unit would not answer that, and the password is not in the image, so there is no reason to try it.

*Update 17 December 2026:* the hidden commands are compiled into this image. Each command table is handed to the shell in slices: every command the M2000 lists goes through one registration routine, and every hidden one through another that keeps it in a separate list. That fits reading 1 (hidden at run time). What makes the shell use the separate list was deliberately not traced. See [Firmware_Further_Findings.md](Firmware_Further_Findings.md), section 3.

## Checked the unit again: menu languages and running threads (15 December 2026)

Two more read-only checks on the M2000, both from its documented, working commands.

**`ps` (shell, port 4444):** 21 threads. Alongside the expected ones (`ConsoleShell`, `CascadeSettings`, `kadak_ipstack`, `cascade_sntpd`, `mDNSResponder`, `UPnPMan`, `MusicServerMan`, `SlimDiscoMan`, `RokuRadioThread`, the telnet listeners) there is a `cf_mon` thread (watches the CompactFlash slot), but **no Wi-Fi-specific thread** (no `WifiTask`, no BGW-named thread, no Agere-named thread). **This unit does have a CompactFlash Wi-Fi card; it was simply not fitted when this was read (15 December 2026).** So this result says nothing about whether the Wi-Fi/decoder microcode resources are present in this unit's build: with no card inserted, those threads would not start either way. A read-only check with the card fitted (`ifconfig`, `ps`, RCP `ListWiFiNetworks`/`GetWiFiSignalQuality`) would actually test it: if Wi-Fi comes up normally, the microcode is present after all, and the Wi-Fi-microcode part of the fit below is wrong; the Chinese-fonts finding is unaffected either way, since it came from `ListLanguages`, not from the Wi-Fi state.

**RCP `ListLanguages` (port 5555):** returns 9 menu languages: English, Deutsch, Español, Français, Français canadien, Italiano, Nederlands, Svenska, 日本語 (Japanese). **Neither Chinese option is offered** (`IDR_SOUNDBRIDGE_STRINGS` in `update.rok` has 11 languages, including both Simplified and Traditional Chinese). `RCP GetLanguage` reports English in use; `ListVisualizers` lists all 6 visualisers; `GetBootMode` repeats "Release".

**This corrects an earlier reading in this document.** The CJK display test below drew Han characters correctly and was read as "the unit has CJK fonts", stated as going against a trimmed-fonts build. That test used characters shared between `ID_FONT_CJK_16` (Han ideographs, used for the Japanese menu) and the Chinese-specific `ID_FONT_CHS_14`/`ID_FONT_CHT_14` fonts, so it could not tell them apart. `ListLanguages` can: Japanese is offered and draws correctly; Chinese is not offered at all. The simplest reading is that **this unit's installed build has `ID_FONT_CJK_16` but not `ID_FONT_CHS_14` or `ID_FONT_CHT_14`.**

**Does a trimmed build like that actually fit?** Removing just the two Chinese fonts (209,284 + 106,552 = 315,836 bytes) brings `update.rok` to 2,077,640 bytes, still 177,096 bytes over the M2000's 1,900,544-byte limit. Removing the 9 Wi-Fi and decoder microcode resources as well (217,960 bytes: `ID_DECODER_MICROCODE`, `ID_BGW200_MICROCODE`, `ID_BGW200_PARSER_CODE`, `ID_BGW211_MICROCODE`, the four Agere blocks, `ID_BROADCOM_MICROCODE`) brings it to **1,859,680 bytes, 40,864 bytes under the limit.** That is the first combination found that actually fits, but it is now the weaker half of the two: the unit has a CompactFlash Wi-Fi card that was simply not inserted when `ps` and `ifconfig` were read, so those results do not show the microcode is actually missing, only that no card was in use at the time. Fitting the card and reading `ifconfig`/`ps`/RCP Wi-Fi commands again would settle whether the microcode half of this guess is right.

**Tried, inconclusive (15 December 2026).** The owner inserted the unit's own CompactFlash Wi-Fi card to test this directly. The unit did not boot with the card fitted (it did not come up on Ethernet either), so no read was possible. The card was removed and the unit power-cycled; Ethernet came back exactly as before (`ifconfig` confirmed). This does not show anything about the Wi-Fi/decoder microcode question either way: a boot failure with a card fitted is consistent with several unrelated causes (the card itself, a first-time Wi-Fi setup step, or something else), so it is not treated as evidence for or against the microcode being present. The test was not repeated, to avoid further risk to the unit's normal operation. **The Wi-Fi-microcode half of the "what makes a 2 MB build fit" guess stays open**; the Chinese-fonts half (from `ListLanguages`) is unaffected and stands as the stronger of the two findings.

**Still not settled:** whether `ListLanguages` omitting Chinese reflects what is actually in this unit's resources, or a fixed menu list hidden on every build regardless (in which case even the bigger file would hide it the same way, and this would prove nothing about size); and, separately, whether the Wi-Fi microcode is really absent or just unused with no card fitted (see above — this unit does have a card, it just was not inserted when read). Comparing `ListLanguages` on an M1001, reading the unit again with its Wi-Fi card fitted, or finding a unit known to run the exact file in this repository, would settle both.

**What would settle it**

1. Compare the MD5 of the 3.0.44 copy on archive.org (pointed to by the Lyrion write-up) with ours, `1d6c6bb1bdc055b2026bb72a834c6960`.
2. Ask an M1001 owner for the output of `romcheck` (the Rom 1 size shows the chip).
3. Run the app's update trial against an old-software unit of another model and keep the request log (the query string, including whether `srb` is sent). Redact the MAC address, serial number and `srb` value before sharing.
4. Ask anyone who updated an M2000 from Roku's server what file size and version they saw.

## Read-only diagnostics of the M2000: what it adds (16 December 2026)

The app's Diagnostics page read this unit (3.0.44, wired, no Wi-Fi card fitted) with read-only questions only. Everything below is one unit.

- **The unit's installed language file contains Chinese.** `/FS/archive/SoundBridgeStrings.txt` (392,362 bytes, 764 menu texts) holds 11 language codes: English, German, Spanish, French, Canadian French, Italian, Dutch, Swedish, Japanese, Traditional Chinese and Simplified Chinese. Traditional (724 texts differ from English) and Simplified (721) are properly translated, yet `ListLanguages` offers only 9 languages and no Chinese. This bears on the earlier reading of "no Chinese in the menu": the Chinese **texts** are installed, so the menu is not short of them. It is not evidence either way about the Chinese **fonts**, which are a different resource. If the build was trimmed to fit 2 MB, the language texts were not what was cut. There is still no Korean.
- **The unit's language file is byte-for-byte the one in the supplied `update.rok`.** The unit serves it at 392,362 bytes with MD5 `b46eb433...` (first 8 characters); the decoded `IDR_SOUNDBRIDGE_STRINGS.txt` from the image is the same size and checksum, with all 764 keys and every text identical. So this M2000 carries the same text resource as the supplied 3.0.44 image. That makes it likely they are the same release, and it means the 2 MB-sized build did not drop text resources. Whatever lets the installed firmware fit in 2 MB, it is not the language texts. (The web pages cannot be compared the same way: the image stores them compressed.)
- **Clock and memory.** The `cycles` counter ran at 400.0 MHz over 60 seconds. `memstat` gave 13,664,255 bytes in total, 37% in use, 72% at its highest.
- **Ports.** Only 80 (web), 4444 (shell), 5555 (RCP) and 8080 (the same web server) answered in the range 1 to 10000. Ping TTL is 255. Bonjour questions got no reply.
- **More settings.** `GetOption` also answers `scrollLongInfo` (1), `skipUnchecked` (0), `wmaThreshold` (400) and `dataUpload` (0). The web Configuration page shows the network time server and the WMA Lossless threshold.
- **Remote keys.** `irman list` names 74 keys, including AM and FM radio, alarm, snooze, scan and a rotary dial, which belong to other models in the shared firmware.
- **Model icons.** The web server serves `M2000icon.gif` (1,135 bytes), `R1000icon.gif` (2,247) and one 1,312-byte file for the M1000, M1001, M500 and M400 names. It does not serve `MR1000icon.gif`. The icons do not identify the model.
- **Presets.** 16 of the 18 stored presets point at this PC's relay (the app), so they only play while the app runs.

See `documentation/manuals/Models_Comparison.md` ("What a connected M2000 reports") for how this fits the model comparison.
