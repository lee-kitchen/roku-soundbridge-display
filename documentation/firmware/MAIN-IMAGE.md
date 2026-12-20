# Decompressed main image: structural findings

These observations apply to the supplied update only. They include byte-level
analysis and exploratory Blackfin disassembly, not execution on a SoundBridge.

## A second candidate record stream

The [main image](main.bin) is the 2,811,710-byte output of the update's main
zlib stream. Starting at decoded-image offset `0x000000`, the entire image
fits 49 consecutive records with the same **candidate** header layout found
in the loader:

1. A four-byte little-endian address-like value.
2. A four-byte little-endian payload length.
3. A two-byte little-endian control-like value.
4. Exactly that many payload bytes.

The 49 headers occupy 490 bytes and their payloads occupy 2,811,220 bytes.
Walking them in order reaches the exact end of `main.bin`, with no gaps or
overlaps **in the decoded file**. Forty payloads are exactly 65,534 bytes.
This is a strong structural fit, not independent proof of the official
format, actual load addresses or control-bit meanings.

**Update 17 December 2026:** laying the records at their addresses gives a memory
image in which the web server's internal pointers, the shell command tables and
the updater's address loads all resolve consistently, which supports these
addresses. Because each 10-byte header shifts the offset-to-address sum, the
single load address `0x114d0` used in `Firmware_Notes.md` holds only for
record 37. See [Firmware_Further_Findings.md](Firmware_Further_Findings.md),
section 1.

| Candidate records | Decoded-image header offset | Address-like range | Observation |
| --- | ---: | --- | --- |
| 0 | `0x000000` | `0xFF800000–0xFF800004` | Four-byte payload; control-like value `0x0010`. |
| 1–31 | `0x00000E` onward | `0x0000003C–0x001EE9EC` | Adjacent address-like ranges. |
| 32–43 | `0x1EEAF4` onward | `0x00200000–0x002B0DC8` | Another group of adjacent address-like ranges. |
| 44–45 | `0x29F934` onward | `0x002C0000–0x002CE014` | Two adjacent address-like ranges; the last payload is four bytes. |
| 46–48 | `0x2AD95C` onward | `0xFFA08000–0xFFA08E32` | Three records with high address-like values; there is a gap between the first two ranges. The last control-like value is `0x8000`. |

Address-like ranges are start-inclusive and end-exclusive, computed by adding
the candidate payload length to the address-like value. They are **not**
decoded-image offsets and have not been verified as actual memory addresses.
The low-valued groups have gaps between `0x001EE9EC` and `0x00200000` and
between `0x002B0DC8` and `0x002C0000`. Do not fill these gaps or treat them as
bytes missing from the original update: the decoded-file record stream itself
is complete.

## Previously unexplained main-header value

The little-endian value at original update-file offset `0x8040` is
`0x002CE014`. It matches the highest end-exclusive address-like value among
the 45 candidate records with address-like values below `0x01000000`:
record 45 has value `0x002CE010` and a four-byte payload.

This relationship is measurable in this image. It does **not** establish
whether the field means an image size, an end address, an allocation
requirement or something else. Four records have larger address-like values,
so `0x002CE014` is not the highest value across all records.

## Candidate model selection

The following is a static trace using the inferred record addresses above;
it has not been tested on hardware. It suggests that model labels are selected
from an initialized hardware profile, rather than merely appearing as unused
text in the shared image.

An initializer at `0x00077920` calls `0x0007B508`, checks its result and
dispatches through a seven-entry table at `0x0024A888`. Six branches write a
profile number into the word at `0x00204DB4`; the seventh takes a different
path. Another initializer at `0x0008E978` reads that word via `0x00073A94`
and writes a model enumeration into its object's `+0x08` field. The model
enumeration is used to select a label in a `DemoMode` initialization context
at `0x0006F3AC`.

| Result of `0x0007B508` | Profile written | Label selected later |
| ---: | ---: | --- |
| 0 | 1 | `M500` |
| 1 | 2 | `M400` |
| 2 | 4 | `M2000` |
| 3 | 3 | `M1000` |
| 4 | 5 | `M1001` or `R1000` |
| 5 | 6 | `M1001` or `R1000` |
| 6 | No profile written in this branch | Not established by this branch |

For profiles 5 and 6, the later initializer calls `0x00080444`. This writes
the indices `0x28` through `0x2B` to `0x20100000`, reading a byte from
`0x20100002` after each write. It combines the four bytes little-endian and
returns true for `0x90000A46` or `0x90100A46`. A true result selects `M1001`;
a false result selects `R1000`. The physical device behind those accesses,
and whether this distinction holds on all actual units, are not established.

The earlier routine `0x0007B508` inspects the word at `0xFFB00FF4`, compares
it with several constants, and can call further routines that access
peripheral-register addresses. Some branches also use indirect calls, so the
complete physical source and meaning of each result remain unresolved.
The initializer also assigns model-specific fields through a second table,
but their meanings have not been verified.

Profile values 0 and 7 take another conditional path and both select `WMM`
as the later label. *Answered 19 December 2026:* `WMM` is the **Wi-Fi Media
Module**. The text resource has `SR_PRODUCT_NAME_WMM` = "Wi-Fi Media Module"
and an empty `SR_MODEL_NAME_WMM`, alongside the other products (SoundBridge,
SoundBridge Radio, miuro, and Evesham's "M-bridge"). It is presumably Roku's
module for building into other makers' products. A stored initial zero in the
image does not establish a device's runtime profile. No exact `M400PX` label
or connection from this model-selection path to update acceptance has been
found. In particular, this trace does not establish firmware compatibility,
Wi-Fi capabilities, or a safe way to change a model.

## Other evidence in the decoded image

The main image contains embedded HTML/HTTP-related fragments, as well as
references to audio formats, UPnP, DAAP and network configuration. These
are static bytes: their presence does not establish a complete website,
runtime behaviour or current service compatibility.

Selected candidate payloads have been disassembled and updater-related paths
traced; see [UPDATER-FINDINGS.md](UPDATER-FINDINGS.md) and the
[selected listing](updater-disassembly.txt). The full image and runtime
behavior remain unverified. This analysis does not support editing or safely
repacking it. The original, unchanged update remains the only verified
reconstruction.
