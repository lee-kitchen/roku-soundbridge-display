# Loader image analysis

This analysis is based on the loader slice in the supplied update and an
exploratory disassembly, not on running it on hardware or on a complete
understanding of the code.

## Identity and role

- Original update file range: `[0x000018, 0x00802E)`, 32,790 bytes.
- Extracted file: [loader.bin](loader.bin).
- SHA-256: `35f9bc04b0c781d34e383f327c677120afa076e074eee518e8b0873803000c39`.
- Its text includes fragments identifying a Roku BlackFin mode loader version
  `3.0.44`, and a 2005 Roku copyright.

The strings suggest a loader component for a BlackFin-based system. They do
not identify the exact processor model, prove the complete boot sequence or
establish which device models can use the image.

## What its messages indicate

The binary contains messages referring to a bootsplash, reading serial flash,
decompressing and loading mode code, an emulator, and failure or reboot paths.
It also contains zlib-style decompression error messages and the version
string `1.2.2` near them. These are static observations; without tracing the
code, they do not prove which paths run, in what order, or the exact library
version in active use.

Selected readable strings and fragments are listed below. Offsets are relative
to `loader.bin`, not the original update:

| Loader offset | Observed text or category | What it suggests |
| --- | --- | --- |
| `0x2974` | `Evesham` | A brand check for the start-up logo (answered 19 December 2026; see "Evesham, 1.2.2 and the boot flags" below). |
| `0x2C94` | `loader: bootsplash` | A message associated with a bootsplash. |
| `0x4CA8–0x4F20` | Decompression error messages | Invalid compressed data, headers and checks are among the reported errors. |
| `0x4CFC`, `0x509C` | `1.2.2` | A version-like string near decompression diagnostics; its exact meaning remains unverified. |
| `0x4F3C`, `0x4F44` | `safe`, `run` | Lowercase mode labels near loader messages. |
| `0x4F68`, `0x4F88` | Serial-flash read and decompression timing fragments | The loader contains messages for these operations; their runtime order is not proven. |
| `0x4FC0` | Emulator-related message | A message describes an emulator and going idle. |
| `0x4FEC–0x501C` | Failure, idle and reboot fragments | Messages associated with failure handling. |
| `0x5034`, `0x503C` | `Safe`, `Run` | Capitalized mode labels. |
| `0x504E`, `0x5060` | Roku BlackFin and loader-version fragments | Identify the component and its version. |

[loader-strings.txt](loader-strings.txt) lists all 830 printable ASCII
sequences of at least three bytes found in the loader, with both loader and
update-file offsets. This is a mechanical scan, not a list of confirmed
messages: many short sequences are coincidental machine-code bytes, and
message fragments are not necessarily complete or independently used.

The loader's candidate code also checks a compressed-section header, reads
the corresponding bytes, checks CRCs and calls a decompression-like routine.
Those fields match the supplied main stream, as detailed below. Actual
execution on a device remains unverified.

The decoded main image also contains readable text, including a RomPager
version string at main-image offset `0x203D43`, an HTTP client usage string at
`0x232952`, and a SoundBridge shell version string at `0x26D53A`. These
offsets refer to the **decoded main image**, not the original update file.
The separate
[interface text resource](rom-map/resources/IDR_SOUNDBRIDGE_STRINGS.txt)
contains the multilingual user-facing messages.

## Candidate block structure

The extracted loader slice begins with `FF 00`. Starting immediately
afterward, the remaining bytes fit **nine consecutive records** with this
candidate layout:

1. A four-byte little-endian address-like value.
2. A four-byte little-endian payload length.
3. A two-byte little-endian control-like value.
4. That many payload bytes.

This interpretation reaches the exact end of the loader slice without gaps
or overlaps: two initial bytes, nine 10-byte candidate headers, and 32,698
payload bytes total 32,790 bytes. The two initial bytes also form the upper
half of the preceding initial header's four-byte field; see
[UPDATE-HEADER.md](UPDATE-HEADER.md). The framing is a strong structural fit,
not yet proof of the official format or what each control bit means. The
address-like values might be load destinations, but that has not been
confirmed against processor documentation or device execution.

Offsets in this table are relative to the start of `loader.bin`. Add `0x18`
to obtain the corresponding update-file offset.

| Record | Candidate header offset | Address-like value | Payload bytes | Control-like value |
| ---: | ---: | ---: | ---: | ---: |
| 0 | `0x0002` | `0xFF800000` | 4 | `0x0010` |
| 1 | `0x0010` | `0x00FF0000` | 66 | `0x0000` |
| 2 | `0x005C` | `0x00FF0100` | 7,922 | `0x0000` |
| 3 | `0x1F58` | `0x00FF1FF4` | 2,568 | `0x0000` |
| 4 | `0x296A` | `0x00FF2A00` | 10,030 | `0x0000` |
| 5 | `0x50A2` | `0x00FF5130` | 64 | `0x0000` |
| 6 | `0x50EC` | `0xFFA08000` | 10 | `0x0000` |
| 7 | `0x5100` | `0xFFA10000` | 12,024 | `0x0000` |
| 8 | `0x8002` | `0xFFA13FF0` | 10 | `0x8008` |

The first candidate record begins at update-file offset `0x1A`. Loader code
reads the preceding initial header through `0x19`, supporting that boundary.
The historical `loader.bin` extraction begins two bytes earlier and remains
unchanged.

The loader's version and diagnostic strings occur in the payload of
candidate record 4. We have not classified every record as executable code,
data, a hardware write or anything else.

## Boot checks and failure paths

The candidate startup-like sequence calls `0x00FF0EE0` at `0x00FF0018`.
The code in that function is consistent with the following successful-looking
run-mode path:

1. Read and check an initial `UKOR` record, size `0x10`, control `0x0010`
   and on-media tag `NUR1EDOM` (`0x00FF0FC2–0x00FF1068`).
2. Use the record's field at update-file offset `0x12` as the offset for
   another read. For this file it is `0x802E`, the main section's start.
3. Check another `UKOR` header, a length greater than 28, control bit 4,
   and on-media tag `BILZ1REV` (`0x00FF10EA–0x00FF1146`). Apply several
   memory and length bounds checks before reading the compressed data.
4. Compute a CRC-like value over the compressed data and compare it with
   the main header at `0x8048` (`0x00FF11F6–0x00FF1228`).
5. Call `0xFFA12E18`, which has a zlib-style decompression flow, compare
   its result and decoded length, then compare a CRC-like value over the
   decoded data with the header at `0x8050` (`0x00FF1252–0x00FF1330`).
6. Interpret candidate decoded records, including control-bit tests and
   calls to a memory-transfer helper. The full transfer and execution
   semantics remain unverified.

The compressed and decoded bytes in the supplied file independently yield
CRC-32 values `0xBE074263` and `0x10AB0E01`, matching those respective
header fields. The instruction sequence therefore strongly supports their
use as boot-time integrity checks, not merely coincidental header values.
These are not cryptographic authentication checks.

## What the loader checks at start-up, and what it ignores (19 December 2026)

*Read from the run path in [loader-disassembly.txt](loader-disassembly.txt) (`0xFF0EE0` onwards), not tested on a unit. The question was whether a file with a rebuilt, smaller resources chunk would get past the loader.*

Every test the loader makes on the run path, in order (any failure goes to the failure path at `0xFF0F80`):

| What | Test | Code |
|---|---|---|
| First header | Tag `UKOR`, length 16, control exactly `0x0010` | `0xFF0FFE`–`0xFF1016` |
| Its body | `NUR1`, `EDOM`; the main-chunk offset (`0x12`) non-zero; the memory ceiling (`0x16`, `0x00FF0000`) non-zero and no more than 16 MB | `0xFF103C`–`0xFF1072` |
| Main chunk header | Tag `UKOR`, length more than 28, control bit 4 set | `0xFF10EA`–`0xFF1102` |
| Its body | `BILZ`, `1REV`; the zlib length fits inside the chunk; inflated size + 8 below the ceiling | `0xFF1122`–`0xFF115A` |
| Room to unpack | The inflated program is staged at ceiling − inflated size (rounded up to 4), the compressed data just below that. The compressed area must start at least 256 KB (`0x40000`) up, and the staging area must start above **field 1 of the main header** (`0x2ce014`) | `0xFF115C`–`0xFF1190` |
| Compressed data | CRC32 equals field 3 | `0xFF11F6`–`0xFF1228` |
| Inflate | Inflated length equals field 4, CRC32 equals field 5 | `0xFF1252`–`0xFF1330` |
| Boot records | Walks the 49 records of the inflated program: a record with control bit 4 clear is copied to its address by `0xFF0E4E` (a failed copy is a failure); a record with bit 15 set ends the walk and starts the program. What a record with bit 4 set does was not followed | `0xFF1386`–`0xFF141E` |

For this file the staging area runs from `0xD418BC` up to `0xFF0000`, and the compressed data from `0xBE9A44`. That explains two fields that were open:

- **`0x00FF0000` in the first header** is the top of the memory the loader may use, which is also where the loader itself sits ([UPDATE-HEADER.md](UPDATE-HEADER.md)).
- **Field 1 of the main header (`0x2ce014`)** is the end of the program once loaded, including its zeroed data ([MAIN-IMAGE.md](MAIN-IMAGE.md) found it equals the end of record 45). The loader uses it as the lowest address the staging area may start at, so unpacking cannot overwrite where the program is being copied to. **Confirmed** as how the loader uses it.

**What it does not look at.** The loader never reads past the main chunk. It has no reference to the resources tags (`SERZ`, `DNIR`) and does not read the MD5 trailer. Those tags do not occur in `loader.bin` at all; the only tags it compares are `UKOR`, `NUR1`/`EDOM` and `BILZ`/`1REV`. So **a rebuilt resources chunk cannot stop the loader**, as long as the first header and the main chunk are left byte for byte as they are.

**Where the resources are checked instead: the main program.** The main program finds and reads them itself ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md), section 3b). Its checks are lighter still: the chunk tags, the index tag, version and count, and each resource's inflated size. It does not check the resources chunk's CRC32.

## Evesham, 1.2.2 and the boot flags (19 December 2026)

*Read from the loader code and data; not tested on a unit.*

**`Evesham` chooses the start-up logo.** The routine at `0xFF03D6` reads the **last 256 bytes of the flash chip** into memory at address 0 (`0xFF03E6`–`0xFF03FC`). This is the block the main program sends as `srb` and that the shell's `srbset` writes ([UPDATER-FINDINGS.md](UPDATER-FINDINGS.md)). The routine then looks at it:

- If the byte at offset 4 is zero, it copies 16 bytes from offset 5 and searches them for the text `Evesham` (`0xFF044A`–`0xFF0480`, using the substring search at `0xFF037E`).
- If `Evesham` is found, it uses the 492-byte picture at `0xFF2B34`. Otherwise, and whenever the read fails or byte 4 is not zero, it uses the 254-byte picture at `0xFF2A34` (`0xFF0408`–`0xFF0448`).

The main program's text resource names an Evesham product, `SR_PRODUCT_NAME_EVESHAM` = "M-bridge", and the resources hold an `ID_BITMAP_SMALL_MBRIDGESPLASH` logo. So `Evesham` is an OEM brand: units whose `srb` block names Evesham show the M-bridge start-up logo. (Evesham is probably the UK computer maker Evesham Technology, selling the unit as the M-bridge; that was not checked.) That the two pictures are the Roku and M-bridge logos is **inferred** from this; they were not decoded.

**`1.2.2` is the zlib version.** Both copies sit with zlib's own error messages ("invalid distance code", "invalid literal/length code"), and the inflate routine at `0xFFA12E18` follows zlib's flow. This is zlib 1.2.2 (released October 2004), which fits a 2005 loader. It is the library's version string, not a Roku version.

**Bit 4 and bit 15 of the control value are the Blackfin boot-stream flags.** The loader's record walk (`0xFF1386`–`0xFF141E`) copies a record whose bit 4 is clear, skips one whose bit 4 is set, and stops at bit 15. That is the boot-stream format Analog Devices uses for these processors: a 10-byte header (address, count, flags), where flag `0x0010` means **ignore this block** and `0x8000` means **final block**. Both streams in this file follow its usual pattern: each starts with a 4-byte ignored block for address `0xFF800000` (the loader's record 0, and record 0 of `main.bin`) and ends with a final block.

This also explains the `UKOR` headers. Every chunk header in `update.rok` is laid out as a boot-stream block with the ignore flag. The first header, for example, is address `UKOR`, count 16, flags `0x0010`. So a processor booting from offset 0 of the flash skips these headers and loads the loader records straight after. The resources chunk's `0x8010` adds the final flag. **Confirmed** for the loader's own walk; that the processor's built-in boot ROM reads the flash the same way is **inferred** from the format.

**Safe mode: where the marker comes from.** Safe mode is chosen by the `EFAS` (`SAFE`) marker at address 0 ("Candidate loader trace" below). The full disassembly of the main program (all 49 records, including the on-chip code) has no instruction that builds `0x53414645` or either of its halves, and the bytes `EFAS` and `SAFE` occur nowhere in `main.bin`, `loader.bin` or any resource. The loader builds the value only to compare with it (`0xFF0DF2`, `0xFF14F2`). So **nothing in `update.rok` writes the safe-mode marker.** It must come from code outside this file, most likely the 512 KB boot chip the firmware calls the safe-mode boot ROM ([Firmware_Notes.md](Firmware_Notes.md)). That chip is also where holding a remote button at power-on would be noticed. This is **inferred**: reading that chip is the only way to confirm it.

## Candidate safe-mode selection

### Documented user procedure

The [SoundBridge user guide](../manuals/m1001-userguide-v2.5.pdf#page=26)
(printed page 48, PDF page 26) says to unplug the unit, then reconnect
power while holding **any remote-control button** during boot-up. It says
“Safe Mode” appears over the Roku logo, followed by a limited System
Configuration menu. The guide also describes automatic safe-mode entry
when software becomes corrupted.

The guide says stored settings are not recalled in safe mode, so language
and Wi-Fi region must be entered again; networking may also need to be
configured. This is not the same as selecting **Reset to Factory
Defaults**, which the guide says erases presets, Internet radio favorites,
network settings and other customizations. The manual describes intended
behavior, not a test of this specific device or update.

How the remote-button procedure relates to the candidate address-zero
comparison below remains unknown. In particular, the guide does not
identify the code that recognizes the remote signal or writes the marker.

In the candidate record-1 sequence at `0x00FF0000`, the first call, after
stack setup, is the marker comparison at `0x00FF0DF0`. That routine reads
address zero and returns without an infrared or GPIO read in its instruction
sequence. This ordering is evidence about this candidate sequence only:
the actual entry point is unverified, earlier boot stages and indirect
hardware mechanisms are not excluded, and later calls were not all proved
irrelevant. No connection between a remote signal and safe-mode selection
has been identified. In particular, it does not establish that an RCP
remote-key event can request safe mode.

### Candidate loader trace

The candidate startup code calls `0x00FF0DF0` before the main loader
function. The instructions at `0x00FF0DF0–0x00FF0E0E` read a 32-bit
value from candidate memory address `0x00000000`, compare it with
`0x53414645` (the little-endian bytes `EFAS`), and store a 16-bit value at
candidate address `0x00FF5148`: zero if equal, one if unequal.

The loader function later reads that value at `0x00FF0F02–0x00FF0F46`:
zero selects the `safe` label and the branch at `0x00FF1430`; nonzero selects
the `run` label and the run-mode branch. The safe branch checks a separate
`UKOR` record, size `0x10`, control `0x0010` and `EFAS` / `EDOM` markers
(`0x00FF1430–0x00FF1518`), corresponding to word-reversed `SAFE` / `MODE`.
The trace includes intervening calls, so it has not ruled out other writes
to the stored value.

### Intervening calls

The candidate startup sequence calls the following functions in this order:

| Candidate address | Observation |
| --- | --- |
| `0x00FF0DF0` | Reads the word at address zero and writes the zero-or-one mode value at `0x00FF5148`. |
| `0x00FF1B7C` | Performs register-like writes and calls `0x00FF0DDC`, which **reads** the mode value. Its result selects a `Safe` or `Run` label for an output routine. |
| `0x00FF0ABC` | Has conditional paths, calls multiple helpers and contains code associated with the bootsplash. |
| `0x00FF0EE0` | Reads the mode for the lowercase label, calls other routines including `0x00FF180A`, then reads the mode again to choose a branch. |

An exact search of the three decoded candidate loader payloads finds three
explicit constructions of `0x00FF5148`: the read in `0x00FF0DDC`, the
write in `0x00FF0DF0`, and the pointer used by `0x00FF0EE0`. No second
direct construction was found in those payloads. This is **not proof** that
the intervening routines cannot change the value: pointers, indexed writes,
DMA, hardware effects or unexamined code can reach an address without
constructing that exact constant. The bootsplash path in particular has
several calls and indirect memory operations; it has not been exhaustively
proved free of such writes.

### What the branches read

The mode is also passed as an argument to the read helper at `0x00FF1924`.
That helper calls `0x00FF164C`, where the mode and a separately initialized
value at `0x00FF516C` affect register-like writes. Thus the mode appears
to influence how the read source is selected, not just the printed label.
The exact chip, bus wiring and physical source for each value remain unknown.

The supplied [ADSP-BF533 Hardware Reference, revision 3.4](bf533_hwr_Rev3.4.pdf)
also covers the BF531 and BF532. Its register tables identify `0xFFC00504`
as `SPI_FLG`, `0xFFC00704` as `FIO_FLAG_C` and `0xFFC00708` as
`FIO_FLAG_S` (printed pages B-6 and B-8). It describes the flag pins and
write-one-to-clear/set registers on printed pages 14-5 and 14-8–14-9, and
SPI flag control on page 10-12. These identifications apply if the target
actually uses the corresponding processor family; the device has not been
examined.

On that interpretation, `0x00FF164C` chooses a flag mask from the mode
and the separately initialized value at `0x00FF516C`. During the subsequent
read, `0x00FF197A–0x00FF197C` writes the mask to the flag-clear register,
and `0x00FF1A8C–0x00FF1A98` writes it to the flag-set register. For
configured outputs, these operations drive the selected flag low and then
high. The candidate masks are:

| Value at `0x00FF516C` | Safe mode (0) | Run mode (1) | Other observed action |
| ---: | --- | --- | --- |
| 0 | `0x0004`, PF2 | `0x0008`, PF3 | Different flag masks. |
| 1 | `0x0004`, PF2 | `0x0004`, PF2 | Writes the mode as a 16-bit value to `0x20000000`. |
| 2 | `0x0004`, PF2 | `0x0010`, PF4 | Different flag masks; the initialization path also sets the PF4 direction bit. |

This supports a **board-dependent source-selection mechanism**, potentially
using different select signals. It does not show whether those signals lead
to separate flash chips, regions selected by other circuitry, or something
else. The conditions that select each hardware configuration and the
meaning of the write to `0x20000000` are not fully established. The manual
places that address at the start of external asynchronous bank 0 (printed
pages 17-3 and 17-10); it does not identify what this board connects there.

For the safe branch, the candidate instruction sequence is:

```text
read 10 bytes from selected source, offset 0
  -> check UKOR, payload length 16, control 0x0010
read 16 bytes from selected source, offset 10
  -> check first eight bytes EFAS EDOM
continue at selected-source offset 26
  -> enter the shared record-reading path
```

On the shared path, the next record is checked for `UKOR` and `NUR1EDOM`
before the code follows its main-section offset and checks `BILZ1REV`.
The nonzero/run branch starts that shared path at selected-source offset
zero instead. In other words, the safe branch appears to expect a 26-byte
outer record before a run-like record. This is a deduction from candidate
instructions, not an independently observed safe-mode image.

The initial address-zero comparison and the later offset-zero serial read
are **different operations**. In the safe case, their expected first
four bytes are respectively `EFAS` and `UKOR`. They therefore cannot both
be the same unchanged bytes of the same mapping at the times they are
read; changing mappings, contents or read sources remain possible. This
does not identify the contents at address zero or prove how they were
initialized.

### Address zero and boot

The supplied [processor manual](bf533_hwr_Rev3.4.pdf#page=700) places
address `0x00000000` at the start of the external SDRAM address space
(printed pages 17-2–17-3). Its SDRAM bank-control register defaults to
disabled on reset; accesses to the disabled SDRAM space cause a bus error
(printed page 17-45). The manual's reset-vector table instead identifies
the on-chip boot ROM or external asynchronous memory as the starting point,
depending on boot-mode pins (printed page 4-40).

If this firmware actually runs on that processor family and uses its
documented mapping, the loader's address-zero comparison is therefore a
read from the SDRAM address window, not directly from the serial read
operation. For the check to see `EFAS`, SDRAM would need to be accessible
and contain those bytes when the instruction runs. The manual does not
establish which earlier stage, retained state or other mechanism supplies
them, nor whether this particular device uses that processor.

For SPI master boot, the manual identifies PF2 as the boot ROM's device
select (printed page 3-19). PF2 is also the mask selected by the candidate
loader's safe branch in all three configurations in the table above. This
is a useful correspondence, not proof that the boot ROM and the loader
access the same chip or that the device actually uses SPI master boot.

### Marker and restart investigation

We have **not identified a writer of `EFAS` at address zero**. The following
offline checks narrow the question without ruling out other mechanisms:

- Neither `EFAS` nor `SAFE` occurs as four consecutive bytes in the decoded
  `main.bin` or the historical `loader.bin` slice. This does not rule out
  instructions constructing the value: the loader itself does exactly that
  using separate immediate values.
- A linear scan of the joined candidate main-code range found no direct
  construction using either of the loader's two immediate halves,
  `0x4645` and `0x5341`. Other constructions, indirect writes, and code
  outside that range remain possible.
- The candidate nine loader records and 49 main records in this update have
  no address-like payload range covering zero, assuming the inferred record
  framing and ordinary non-wrapping address arithmetic. This does not rule
  out later software writes or a separate boot image.

One reboot-related path is clearer. Candidate code at `0x00036E74` refers
to the `reboot: rebooting...` message and calls `0x00036E3E` with
`0xABCD1394`. That routine may call a function pointer before passing the
value to `0x00036AFC`. The value `0xABCD1394` is **not** the `EFAS`
marker.

The callback can now be traced further, assuming the candidate record
addresses and initialized data are loaded as interpreted:

1. The decoded main payload contains `0x00035354` at candidate address
   `0x002009D4` (decoded offset `0x1EF4D2`). At `0x000353B2–0x000353C2`,
   code reads that word and passes it, with a zero argument, to
   `0x00036824`. That helper stores the pointer and argument at
   `0x00200A90` and `0x00200A94`, respectively. Those two locations are
   initially zero in the candidate payload.
2. `0x00036E3E` calls the stored pointer if nonzero. The candidate callback
   at `0x00035354` calls an indirect method on an object from `0x002009C8`,
   then calls `0x001BEFD2` with argument 50; the units and ultimate effects
   of that helper have not been established.
3. The same initialization routine obtains that object by calling
   `0x0008E7B0` with `10`. Its corresponding constructor installs the
   candidate method table `0x00223CF8` and the mask `0x0400` (`1 << 10`).
   The table's entry used by the callback at `+0x24` is `0x0008DF10`
   (decoded offset `0x21282E`); the adjustment at `+0x20` is zero.
4. With that unmodified table, `0x0008DF10` calls another table method,
   `0x0008E500`, and writes the object's mask to `0xFFC00704`. The latter
   address is the processor family's `FIO_FLAG_C` register: if configured
   as an output, a write of `0x0400` clears PF10. `0x0008E500` conditionally
   updates the same mask in the direction and input-enable registers
   `0xFFC00730` and `0xFFC00740`; see the manual's printed pages B-8–B-9.

This makes the initialized callback look like a PF10 output operation,
not a direct `EFAS` store. Calls within the indirect method and the helper
after it have not been fully traced; a marker writer has not been ruled out
there. The audio-related paths below provide a separate clue to its purpose.

### PF10 and audio-related paths

The following links depend on the same candidate main-image record mapping,
the initialized pointer values and method tables, and no later replacement
of those values:

- The initialization code at `0x00035464–0x0003547A` invokes the PF10
  object's table entry at `+0x14` with arguments 2 and 0. In the initialized
  table this resolves to `0x0008DF80`, which routes those arguments to the
  clear operation at `0x0008DF10`. Thus this path appears to initialize
  PF10 low, subject to the processor pin configuration.
- The word at `0x002009DC` initially contains `0x0003527A` (decoded
  `main.bin` offset `0x1EF4DA`). Initialization copies it to callback slot
  `0x0020077C` at `0x000354E6–0x000354FA`. Function `0x0003527A` operates
  on the same PF10 object: argument 1 selects the method at `0x0008DF48`,
  which writes the mask to the flag-set register; other arguments select
  the clear method at `0x0008DF10`.
- The initialized method table at `0x00220790` contains pointers to
  `0x00022784` and `0x00024236`. The latter path contains the diagnostic
  `AudioPlaybackDeviceAD1980::SetSampleRate ERROR: InitAD1980 failed!`
  and another naming `InitAudioDMA`. This ties the method table to an
  audio-device path, not merely to a nearby string.
- In the path at `0x00022784`, argument values 0, 1 and 2 select calls
  to an audio-register helper. The code then saves the supplied state at
  object offset `0x34190` and invokes the callback at `0x0020077C` with
  that state. The helper itself references an
  `AudioPlaybackDeviceAD1980::WriteRegister()` diagnostic.
- The arguments to that helper and callback are:

  | State | Register `0x38` | Register `0x76` | PF10 callback |
  | --- | --- | --- | --- |
  | 0 | `0x8080` | `0x0420` | clear |
  | 1 | `0x8080` | `0x0000` | set |
  | 2 | `0x0000` | `0x0420` | clear |

  These are requested operations, not proof that the codec or pin responds.
  The callback is conditional on its pointer being nonzero.
- The initialized table's `+0xC4` entry is `0x00022784`, and its `+0xCC`
  entry is `0x00021DCA`. At `0x00021690`, a Boolean request selects state 1
  for false or state 2 for true, unless the byte at object offset `0x341BC`
  is nonzero. The request is saved at `0x34194` even while that byte blocks
  the state-setting call. With its third argument zero, the helper skips an
  unchanged request; with that argument nonzero, it reapplies the request.
- The `0x00021DCA` method sets the blocking byte from its argument. A
  nonzero argument calls the state-setting table entry with state 0; a zero
  argument calls `0x00021690` with the saved request and the reapply flag
  set. Under the initialized table and callback, this temporarily selects
  the state that clears PF10 and then reapplies the saved state. This is
  control-flow evidence, not a confirmed name or physical purpose for it.
- The sample-rate-related path calls that callback with zero at
  `0x000242A2–0x000242BA`. After the calls associated with AD1980 and
  audio-DMA initialization succeed, it calls the callback again with the
  saved state at `0x00024340–0x0002435A`. Its error branches need not
  reach this restoration. A second initialization-looking path similarly
  invokes the callback with zero and later with the saved state.

Together these observations are strong **static evidence** that this PF10
callback participates in an audio-related control sequence. They do not
identify the attached circuit, prove whether it is an amplifier, mute,
reset or power signal, or show what happens on a particular model. The
processor manual also describes PF10's alternate PPI function; actual pin
multiplexing and board wiring remain unknown. See
[PF10 manual findings](PF10-MANUAL-FINDINGS.md).

At `0x00036B78–0x00036BA0`, the latter routine writes `0x0AD6` to
`0xFFC00200`, writes `1` to `0xFFC00204`, then writes `0x8000` to
`0xFFC00200`. The [processor manual](bf533_hwr_Rev3.4.pdf#page=676)
identifies these as the watchdog control and count registers (printed
pages 15-50–15-54 and B-3). For this processor family, the sequence is
consistent with disabling the watchdog, loading a one-count interval,
then enabling it with a reset event. The code loops afterward. This
supports a watchdog-driven restart path, not a demonstrated safe-mode
request. Several other callers also reach this restart routine, while some
call the lower-level watchdog routine directly and therefore bypass this
callback. No write of `EFAS` was found in the traced direct restart code.

The loader's separate failure path executes `RAISE 1`. The manual describes
that instruction as a core-only software reset (printed page 3-17), distinct
from a watchdog reset. The subsequent boot sequence depends on configuration;
neither reset path proves automatic recovery or a transition to safe mode.
For the manual's SDRAM and reset limitations, see
[reset and SDRAM findings](RESET-MEMORY-FINDINGS.md).

### Processor clue

The decoded main image contains the diagnostic string
`Analog Devices Blackfin BF531 Revision %ld detected.` at decoded offset
`0x23A80A` (candidate address `0x0024BCE4`). Candidate main code at
`0x0008DA92–0x0008DAA8` calls `0x00036872`, then supplies its result and
that string to another function. The routine at `0x00036872–0x00036884`
reads a 32-bit value at `0xFFC00014` and returns its upper four bits.
This is stronger evidence of a BF531-oriented build than the generic
BlackFin loader string alone.

```text
0x0008DA92  CALL 0x00036872
0x0008DA98  R1.L = 0xBCE4
0x0008DA9C  R1.H = 0x0024
0x0008DAA0  R2 = R0
0x0008DAA8  CALL 0x00165B4A
```

The candidate address for the string comes from record 36 of the decoded
main image; see [MAIN-IMAGE.md](MAIN-IMAGE.md) for the mapping caveats.
The message names the processor in a fixed string; the traced instructions
do not independently compare a processor identifier with `BF531`. It does
not prove the processor fitted to a particular device, which firmware is
currently installed there, or what occupies address zero. Candidate
addresses depend on the inferred record mapping and have not been
confirmed by execution.

What places a value at address zero, whether hardware buttons can influence
it, and how this code is entered are unknown. The supplied update file
starts with `UKOR`, but that fact alone does not determine the device's
runtime mode. The branch is not a verified recovery procedure.

Multiple failed checks converge on `0x00FF0F80`. That path prints a
failure message and, depending on another condition, either prints an idle
message and loops or prints a reboot message, executes `RAISE 1` and loops.
The emulator-related diagnostic is consistent with one idle path, but the
condition has not been independently verified. A reboot message and
instruction do not prove an automatic switch to safe mode or recovery after
an interrupted flash. No recovery or power-loss behavior has been tested.

## First Blackfin disassembly

GNU objdump with Blackfin support decoded candidate records 1, 2 and 7.
The [exploratory listing](loader-disassembly.txt) uses each record's
address-like field as its assumed base. These are linear disassemblies:
embedded data can appear as instructions, and the listing does not establish
which instructions execute.

The start of record 1 is particularly coherent under this interpretation.
It sets the stack pointer to `0xFFB00FF0`, makes four direct calls, writes
values to address-like locations, and ends with a synchronization instruction,
`RAISE 1` and a self-loop. The four direct call destinations all lie within
record 2's candidate range, and their bytes decode to plausible instruction
sequences. This strengthens the candidate address interpretation, but
doesn't establish the actual entry point or device boot sequence.

One of those destinations, `0x00FF0ABC`, constructs `0xFFA12CE2` and calls it
indirectly. That address falls within record 7's candidate range; the bytes
there decode as a plausible function prologue. This cross-record relationship
is additional evidence that the address-like fields are meaningful.
The purpose of the called routines and the hardware registers they access
has not yet been verified.

The disassembler was run on individual payloads, with `-D -b binary -m bfin`
and `--adjust-vma` set to the candidate address-like field. It was not run
directly on the headers as though they were executable code. Record 4 begins
with readable strings and record 3 also contains data-like bytes; forcing
those bytes through a disassembler yields misleading instructions.

## Other observations

- Candidate records 1–5 have address-like values in the `0x00FF....` range.
  Their candidate address ranges do not overlap; records 2–5 have gaps of
  two, four and two bytes respectively between consecutive ranges. This is
  consistent with separate aligned blocks, but does not prove a memory map.
- Candidate records 6–8 have address-like values in the `0xFFA0....` and
  `0xFFA1....` ranges. Their purpose and relationship to records 1–5 are
  unknown.
- Record 5's 64-byte payload consists entirely of zero bytes. Its purpose
  could be initialization or padding, but neither has been established.
- Record 4 contains the `safe` and `run` labels, timing messages,
  decompression diagnostics and loader-version fragments. Having these
  strings together does not prove which instructions refer to them.
- An exact scan found no standard PNG, GIF, JPEG/JFIF or gzip signatures in
  the loader slice. This does not rule out a splash image in another format
  or a signature-free or compressed representation.

## Integrity and editing implications

The loader bytes are included in the observed MD5 digest stored in the update
footer. The unchanged lossless reconstruction preserves them exactly. We have
not identified a separate loader-specific checksum, nor ruled out additional
device-side checks.

The current reconstruction tool accepts only the original bytes. There is no
verified way yet to edit the loader, regenerate an accepted update or safely
flash one. The candidate record interpretation and address-like values must
not be treated as a device memory map.
