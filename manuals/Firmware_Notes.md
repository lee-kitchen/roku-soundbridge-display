# SoundBridge firmware and software upgrade notes

Unit tested: SoundBridge M2000, software 3.0.44 Release, Blackfin revision 3, 12 December 2026.
Sources: the unit's own shell (port 4444, read-only commands only) and strings read from `firmware/x/main.bin` and `firmware/update.rok`. Nothing was flashed.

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
- `local` / `checklocal` look on local storage (CF card). The file name is probably `UPDATE.ROK`, but that is a guess from the strings. There is also a separate card route using `sd:/Roku Update Authorization.txt`, which writes the internal NAND.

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

With the DNS server and update trial running, the unit's `softwareupgrade checknet` returned "upgrade available: 3.0.99" (the trial's offer). `softwareupgrade net` then stopped with **ErrorUpgradeTooLarge** before it asked for the file. Nothing was downloaded or written and the unit stayed on 3.0.44. Offered size: 2,393,476 bytes, which is 296,324 bytes over 2 MiB (the size of Rom 1). What the limit really is has not been found.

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
- **The trailer MD5 (`d9c9d422ea215745528de598c4c56121`) is the MD5 of everything before the trailer, and it matches.** So the file is complete and undamaged. The MD5 of the whole file is `1d6c6bb1bdc055b2026bb72a834c6960`. Which of the two the unit compares with the server's `Md5sum` header is unknown.
- No signature was found anywhere: only these checksums.
- The resources include `ID_WMDRM_DEVICE_CERT`, `ID_APPLE_ITUNES_CERT` and `ID_APPLE_FAIRPLAY_CERT`. Keep the file private.
- The header field 0x2ce014 (2,940,948) is not understood. It may be the size the unit checks.

## What is still unknown

- Which size the unit compares in `ErrorUpgradeTooLarge`, and the limit. It may be the advertised `Bytesize`, the file, the inflated size, or the field above.
- Where update.rok came from, and whether the unit would take it at all.
- Whether the unit compares the header MD5 with the whole file or with the trailer value.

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
