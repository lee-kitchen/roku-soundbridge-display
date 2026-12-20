# Firmware updater: exploratory Blackfin trace

This is a static analysis of the supplied 3.0.44 image, not a device test.
The [selected disassembly](updater-disassembly.txt) is exploratory: candidate
record address-like values were used as instruction addresses, but actual
loading and execution have not been verified. Linear disassembly can
interpret data as code, and objdump's register-value comments can be wrong
across branches. Its `0x0x` call-target spelling is a display quirk.

Addresses below are **candidate addresses**, not offsets in `update.rok`.
Decoded-image offsets refer to [main.bin](main.bin), which is compressed in
the update. The two cannot be converted by a fixed offset. The footer offsets
explicitly identified as update-file offsets are the exception.

## What the code suggests

The decoded main image has 49 candidate records. Payloads 1–31 form the
contiguous candidate range `[0x0000003C, 0x001EE9EC)`; they were joined
without their record headers and disassembled with GNU objdump 2.47 for
Blackfin, using base `0x3C`. References to data were resolved against the
candidate address-like values and lengths of the other records. A bounded,
independent disassembly confirmed the footer-check instructions. See
[MAIN-IMAGE.md](MAIN-IMAGE.md) for the record format and its limitations.

| Evidence | Candidate address | Decoded `main.bin` offset |
| --- | ---: | ---: |
| Upgrade command dispatch | `0x0005F790` | `0x0005F79E` |
| Upgrade-check worker calls metadata routine | `0x00192C42` | `0x00192D18` |
| Network metadata routine | `0x00192560` | `0x00192636` |
| Footer-check routine | `0x00193192` | `0x00193268` |
| Upgrade execution worker | `0x00193274` | `0x0019334A` |
| MD5-like initialization | `0x000DF0A0` | `0x000DF0FE` |

### Workflow at a glance

The visual workflow in the [ROM map](rom-map/index.html#ref-updater) follows
the successful-looking paths in this image. It is not a verified device
procedure. In particular, the local and network paths reach the common digest
check with **different expected digests and different digest lengths**.

| Stage | Candidate local path | Candidate network path |
| --- | --- | --- |
| Source | Open a local-looking file and determine its length | Obtain or reuse metadata including URL, digest and expected size |
| Size check | Reject a file larger than the calculated maximum | Reject an expected size larger than the calculated maximum |
| Read | Copy in chunks of at most 8,192 bytes | After a 200 response, read in chunks of at most 2,048 bytes |
| Expected digest | Extract the digest from the 26-byte footer | Copy the metadata `Md5sum` value |
| Digest input | File excluding the final 26 bytes | All downloaded bytes, up to the expected size |
| Common continuation | Compare digests, then erase, burn and verify | Compare digests, then erase, burn and verify |

These are static control-flow observations, not proof that every device uses
these paths. A read that returns fewer bytes than requested reaches an error
path. The code increments progress after successful chunks. The supplied
update's full-file and footer digests are different, so a proxy cannot assume
they are interchangeable.

### Entry points and acquisition

- The command dispatcher compares against `net`, `checknet`, `local` and
  `checklocal`. The corresponding branches call candidate wrappers
  `0x0016F538`, `0x0016F4B4`, `0x0016F4EA` and `0x0016F4D2`, respectively.
  The names suggest network and local execution or checking; they do not
  establish how the command is exposed or authorized.
- A worker initialized with `CheckNetUpgrade` leads to a routine at
  `0x00192C0C`, which calls the metadata routine at `0x00192560`. This
  association uses an apparent dispatch table, so its runtime use is inferred.
- The metadata routine references
  `http://soundbridgeupgrade.rokulabs.com/cgi-bin/check-for-upgrades` (string
  at candidate `0x00283F44`, decoded offset `0x272A92`). It also passes the
  names `mymac` and `myver`, a six-byte colon-separated formatting template,
  and `3.0.44` to helper routines. A helper result is compared with `200`.
  The request and response trace is described below.
- The execution path has separate local and network-looking acquisition
  branches. The branch at `0x00192E2A` emits the `CopyingUpgrade` state and
  reads data in chunks no larger than `0x2000` bytes through a helper. An
  `UPDATE.ROK` string is referenced elsewhere, and interface text asks about
  an SD-card upgrade; this does not prove which storage devices are supported.
  No firmware upload through the web interface has been demonstrated.

### Local update discovery

The following is a static trace of the supplied image, not a tested device
procedure. It connects the local check and copy paths to the filename, but
does not identify the physical medium behind a mounted volume.

1. The `checklocal` command branch at `0x0005F7CC–0x0005F80A` calls
   `0x0016F4D2`. Its result selects the message `upgrade available` or
   `upgrade not available`; the command's availability and authorization on
   a real device are not established.
2. The wrapper calls `0x0019243E`, which initializes an empty output string
   and passes the virtual path `/`, a zero traversal argument, and a callback
   pointer to `0x00083F54`. The initialized pointer at `0x0021E334` is
   `0x00192850` (decoded `main.bin` offset `0x20CE3C`). This association
   assumes that pointer has not been replaced at runtime.
3. The scanner's `/` branch visits up to two active volume entries and
   calls the directory-walking helper `0x00083D5A`. The zero traversal
   argument bypasses its subdirectory-descent path. Under this interpretation
   the check looks at entries directly in the selected volume roots; their
   physical devices, mount names, ordering and filename case behavior are
   not established.
4. The callback compares an entry name with `UPDATE.ROK` at
   `0x00192864–0x00192886` and, on a match, constructs an output path from
   the supplied directory and entry names. The check derives its result from
   the constructed output string. This is a filename-presence check: the
   traced check routine and callback do not perform the updater's footer,
   digest or model checks. The filesystem helpers and runtime behavior are
   not fully verified, so it is not a guaranteed device-side dry run.
5. The local execution worker at `0x00192E2A` independently calls the same
   scanner and callback again before opening and copying the selected file.
   The subsequent footer and digest checks precede the flash-related stages
   described below. A successful availability check therefore does not prove
   the file is valid, compatible or the same file later selected for copying.

The interface contains an “Upgrade from SD card?” prompt, but this shared
filesystem trace alone does not prove that every SD slot is mounted, that
other local media cannot be searched, or that any particular model accepts
this image. Do not select an upgrade on the strength of the filename check.

### Update-check protocol: static reconstruction

The metadata routine adds `mymac` and `myver` to its request through
`0x00040ACA`, then calls `0x00042918`, which passes `GET` to the HTTP
transaction helper `0x00042030`. The parameter serialization path uses
`%s=%s&` and removes the final separator. The MAC format string is
`%02X:%02X:%02X:%02X:%02X:%02X`; `myver` is `3.0.44` in this image.
That is not necessarily the version already installed on a particular device.
Character escaping and optional fields mean the exact request target and
parameter order have not been independently established.

The check performs a second GET if the first result is not 200
(`0x00192644–0x00192652`, `0x00192768–0x00192778`). It then interprets the
second result; the code does not perform that retry after a 200 response
with missing metadata. The return value called a status can also represent
client-side errors, so this is not limited to HTTP error responses.

An additional `srb` parameter is conditional. At
`0x0019277E–0x0019284A`, one hardware-related branch selects entry 0,
checks its field at `+4`, reads 256 bytes at the ROM-relative offset
`entry[0] - 256`, and encodes them as hexadecimal for `srb`. Here `entry[0]`
is the capacity-like field at byte offset 0, not a byte in the entry. Its
meaning and sensitivity are unknown; do not share device-specific values.

The response metadata appears to be in **HTTP response headers**, rather
than an established JSON, XML or body format:

- The transaction code reads response lines at `0x000424BC`, splits field
  lines at a colon, lowercases the field name, skips leading spaces and
  inserts each pair into the client map at `+0x2774`
  (`0x000424F0–0x000425B4`).
- The metadata routine looks up `Url`, `Versionnumber`, `Md5sum` and
  `Bytesize` using `0x0004173E`, which lowercases the requested name and
  searches that same map. The names occur at decoded offsets `0x272A42`,
  `0x272A46`, `0x272A56` and `0x272A5E`.
- The metadata routine checks for HTTP status 200; it converts `Bytesize`
  in base 10 at `0x0019274A`. The download path also checks for status 200.
  The acquisition routine can use metadata already present instead of always
  making a new check.
- With a 200 response, the routine starts with size zero and looks up the
  four fields in the order shown. A missing lookup branches to a common
  zero-size check; a size that converts to zero reaches the same branch.
  That branch clears the metadata strings and reports state 14,
  `NoUpgradeAvailable` (`0x00192662–0x00192752`). This does not establish
  all handling of empty, negative, malformed or oversized numeric values.
- `Versionnumber` is stored and passed on as metadata, but the traced
  metadata routine does not establish a newer-than comparison. A decision
  elsewhere or on the server remains possible.

The HTTP client contains redirect machinery: it looks for `location`, checks
whether the parsed status text begins with `3`, and follows the location only
when its redirect counter is positive (`0x00042604–0x0004273E`). Both client
constructors initialize that counter to zero, and no counter-setting call was
found in the traced update-check or download setup. Consequently redirects
are **not expected to be followed on these traced paths**, subject to
untraced indirect behavior and device execution.

For orientation only, the apparent shape is:

```text
HTTP/1.x 200 OK
Url: <download URL>
Versionnumber: <version>
Md5sum: <download digest>
Bytesize: <decimal byte count>
```

This is **not a tested server response or a complete proxy specification**.
The exact HTTP version, required headers, malformed-field handling, version
decisions and any server-side rules are not fully established. The default
client string `Roku SoundBridge/3.0` occurs
in the HTTP client, but transmission on every request has not been verified.
No server was contacted. The endpoint uses plain HTTP, and MD5 does not
authenticate either the server or the update.

### Update size limit

The execution worker calculates a candidate maximum from values in a
hardware-dependent table. At `0x001932AA–0x001932CE` it initializes an
index, attempts to select entry 1, reads two fields through helpers at
`0x00087222` and `0x000871C6`, then calculates:

```text
maximum = entry[0] - 3 × entry[8]
```

In the candidate local-copy path, an unsigned comparison at `0x00192ECA`
branches to state 19, `ErrorUpgradeTooLarge`, when the file size exceeds
that maximum. The candidate network path performs the same comparison at
`0x00193010` using its expected size. Equality is not rejected by either
comparison. These are candidate instruction addresses; runtime behavior has
not been tested.

Here `0` and `8` are byte offsets within the table entry.
The initialization code at `0x000888DE` and `0x000889A8` provides one
particularly relevant case: for a detected identifier `0x14`, it stores
`0x200000` (2,097,152) and `0x10000` (65,536) in the two fields. Nearby it
references the image string `M25P16 (2 Mb)`. If this is the selected table
entry and no other constraint intervenes, the calculation yields:

```text
2,097,152 - (3 × 65,536) = 1,900,544 bytes (0x1D0000)
```

That is approximately **1.90 MB** (decimal), or **1.8125 MiB**. The supplied
`update.rok` is **2,393,476 bytes**, 492,932 bytes over that conditional
limit. This gives a concrete explanation for the reported roughly 1.9 MB
limit, but does not establish that the user's device selects that entry or
that its currently installed updater is the code in this update. Other
hardware entries have different values; no universal limit is established.
The image label and code suggest flash geometry, but the exact hardware
configuration and meaning of the reserved space need device-side confirmation.
Do not flash the image or change the limit on the basis of this calculation.

### Two digest paths

The local-looking branch calls `0x00193192` after copying the file and before
its digest-related operations. That routine requires an input larger than
26 bytes, compares the first ten bytes of the final 26 against the constant
below, and converts the following 16 bytes to lowercase hexadecimal:

```text
52 4f 4b 55 10 00 00 00 10 00  [16 digest bytes]
 R  O  K  U
```

For this local branch, the candidate input length is reduced by 26 at
`0x00193368`. The network branch instead copies the string at worker offset
`+0x28`, loads the full downloaded length at `0x00193594`, and jumps directly
to `0x0019336C`, bypassing that footer routine and subtraction. The metadata
routine writes the `Md5sum` field into the string object at worker offset
`+0x24`; `+0x28` is the string pointer later used by the worker.

Both branches then report `VerifyingMD5`, feed their selected input length to
the digest helper at `0x00193396`, and compare the resulting hexadecimal
text with the selected expected string at `0x001933DC`. The initializer
behind that helper
loads the characteristic MD5 initial words `0x67452301`, `0xEFCDAB89` and
their complements at `0x000DF0A0`. A mismatch, or a malformed local footer,
can lead to `ErrorMD5VerificationFailed`. Thus the network path appears to
check the metadata digest over the **entire downloaded object**, whereas
the local path checks the embedded footer digest over the preceding prefix.
It is not established whether a network-delivered object must have a footer
or whether a separate caller or other code checks one.

For the supplied original update specifically, the last 26 bytes begin at
**update-file offset** `0x24856A`, the digest begins at `0x248574`, and the
16 digest bytes match MD5 of `[0x000000, 0x24856A)`.

| Digest | Value for the supplied `update.rok` |
| --- | --- |
| Entire file, 2,393,476 bytes | `1d6c6bb1bdc055b2026bb72a834c6960` |
| Prefix excluding 26-byte footer | `d9c9d422ea215745528de598c4c56121` |
| Embedded footer digest | `d9c9d422ea215745528de598c4c56121` |

These digest values describe this exact original file, not a confirmed server
response. Whether other signature or compatibility checks occur remains
unknown. MD5 alone does not authenticate an update.

### Flash-related stages and failures

The state-to-message jump table at candidate `0x00245330` (decoded offset
`0x233E56`) relates numeric states to strings. In the execution worker, after
the digest comparison, states and helper calls appear in this order on the
successful-looking path:

| State | Call following the state | Failure state |
| --- | --- | --- |
| `ErasingFlash` (4) | `0x00087B32` at `0x001933FE` | `ErrorFlashEraseFailed` (24) |
| `BurningFlash` (5) | `0x000884D0` at `0x00193422` | `ErrorFlashBurnFailed` (25) |
| `VerifyingFlash` (6) | `0x0008770C` at `0x00193446` | `ErrorFlashVerifyFailed` (26) |
| `SavingAdditionalData` (7) | Further helpers | Not fully traced |

Further tracing reveals the following:

- The erase helper checks the selected entry index, then its serial-looking
  branch sends byte `0x06` at `0x00087BC0` and `0xC7` at `0x00087C7C`.
  These resemble serial-flash write-enable and chip-erase commands. Their
  exact effect and selected physical chip are not independently verified.
- A separate diagnostic path logs `performing bulk erase of flash rom %d`
  and calls the same erase helper at `0x0005BBE2`. This strongly corroborates
  a bulk erase of the selected ROM, not merely an erase of the image's written
  byte range. Effects on every hardware branch are not established.
- The burn helper at `0x000884D0` checks an index, nonzero length and buffer,
  and whether offset plus length exceeds the table capacity. It divides
  writes at boundaries derived from field `+0x0C` (`0x00088572–0x00088582`)
  and its serial-looking path sends `0x02` before data bytes.
- The verification helper at `0x0008770C` performs similar bounds checks.
  Its serial-looking path sends `0x0B`, reads in blocks up to 1,024 bytes,
  and compares the read buffer against the input using the byte-comparison
  helper at `0x001C2730` (`0x00087848–0x00087858`).
- The worker passes offset zero and the **original acquired length**, not
  the shortened local MD5 length, to both burn and verify at `0x00193414`
  and `0x00193438`. Thus the local-looking path appears to include the
  footer in the data passed to those helpers. This is not a confirmed
  physical flash layout.

Selected instructions from those helper branches, with intervening
instructions omitted:

```text
00087BBE  R1 = 0x6 (X);
00087BC0  CALL 0x00087340;
00087C78  R1 = 0xC7 (X);
00087C7C  CALL 0x00087340;
0008868E  R1 = 0x2 (X);
00088690  CALL 0x00087340;
000877F0  R0 = 0x400 (X);
00087854  CALL 0x001C2730;
```

The other hardware branches, exact erase target, power-loss behavior,
additional-data contents and reboot path remain unverified. Other branches
report timeouts, missing files, read errors, out-of-memory and size errors.

### Flash layout clues: ROM-relative, not a physical map

The resource scanner at `0x001792A0` initializes a ROM selector, attempts to
select entry 1 and reads 26-byte headers starting at offset zero through
`0x00087548`. It recognizes markers represented by the on-media bytes
`UKOR`, `NUR1`, `EDOM`, `SERZ` and `1REV`, and follows header values to
locate the resource directory. A separate filesystem scanner around
`0x0015C7B2` also walks flash records and calculates a filesystem location.
These routines print discovered flash addresses; they do not establish fixed
physical addresses across devices.

The resource scanner's steps match bytes in the supplied update:

| Update-file offset | Observed structure |
| ---: | --- |
| `0x000000` | `UKOR` header with `NUR1` / `EDOM`; the little-endian value at `0x12` points to `0x00802E` |
| `0x00802E` | `UKOR` / `BILZ` section; its length is `0x157E8C` |
| `0x15FEC4` | Next header, `UKOR` / `SERZ` / `1REV` |
| `0x15FEDE` | After the 26-byte resource header, `DNIR` / `1REV` directory |

For this file, `0x00802E + 10 + 0x157E8C = 0x15FEC4`, and
`0x15FEC4 + 26 = 0x15FEDE`. This 26-byte section-header skip is distinct
from the final 26-byte MD5 footer. The match supports the interpretation
that these sections can be located in the ROM-relative image written by the
updater; it does not prove a specific device's chip mapping or partition
layout. The firmware also has strings for a safe-mode boot ROM, primary and
secondary serial flash, and absence of a second flash; those strings do not
identify the hardware in a particular unit.

### Compatibility and the updater already installed

Candidate code at `0x0006F3AC–0x0006F46C` reads a hardware-related structure
and selects model labels including `M1001`. Other model labels occur in the
image. This shows model-aware code, but does **not** establish that the
supplied update will be accepted by, or is safe for, any named model. The
traced updater checks size and digest as described above; a complete
model-compatibility check has not been identified. That is not proof that
no such check exists, including elsewhere or on the server.

In the execution worker, the successful-looking path acquires the image,
checks the selected digest, and then proceeds toward erase
(`0x00193342–0x001933FE`). The traced instructions do not explicitly
compare a model label in that interval. Some helpers and earlier callers
remain incompletely characterized, and the loader applies further structural
checks at boot; the observed sequence is not a compatibility guarantee.
The update check sends a MAC-derived parameter and can send `srb`, so a
server might use information unavailable in the `mymac` or `srb` names alone;
server-side selection has not been observed.

### What the updater checks before it erases the flash (19 December 2026)

*Added from the full disassembly ([MAIN-DISASSEMBLY.md](MAIN-DISASSEMBLY.md)).
Addresses are memory addresses in `disasm/main-annotated.txt`; they agree
with the candidate addresses above. Read from the code, not tested on a unit.*

The execution worker `0x193274` (with its two parts `0x192e2a`, card, and
`0x192fa4`, network, which the function finder splits off) was read from
start to the erase call. Each update state number was matched to its name
through the jump table at `0x245330` (state 0 `CheckingUpgradeAvailability`
up to state 27 `Success`). Every check on the way, in order. What the
first four helpers test is **inferred** from the error each one leads to;
the branches and error numbers themselves are read directly.

| Step | Code | Fails with |
| --- | --- | --- |
| Initial setup has been done (`fn_160846`, which reads `SB_SETTINGS`) | `0x1932d0` | 8 `ErrorInitialSetupRequired` |
| Not already waiting for the reboot after an update (`fn_19240e`) | `0x1932e4` | 15 `ErrorAwaitingPostUpgradeReboot` |
| No other update running (`fn_1929a8`) | `0x1932f6` | 16 `ErrorUpgradeInProgress` |
| Not connected to a music server (`fn_15fd2e`) | `0x193312` | 17 `ErrorCantRunWithServerConnected` |
| **Network only:** the update check (`0x192560`) must return 27. It returns 27 whenever the reply has `Url`, `Versionnumber`, `Md5sum` and `Bytesize` headers, and 14 `NoUpgradeAvailable` when `Url` is missing. `Versionnumber` is read and kept but **never compared** with the running version | `0x192ffc` | the check's own state |
| **Card only:** `UPDATE.ROK` found in the root of a mounted volume and opened | `0x192e6c`–`0x192ec8` | 21 `ErrorFileNotFound`, 22 `ErrorFileReadError` |
| Size no larger than chip size minus three sectors | `0x192eca` card, `0x193010` network | 19 `ErrorUpgradeTooLarge` |
| One memory buffer of that size can be allocated; the whole file is read into it | `0x192ece` / `0x193018` | 13 `ErrorOutOfMemory`, 20 `ErrorTimeoutReceivingData`, 22, 12 `ErrorHTTPResult` |
| **Card only:** the last 26 bytes start `ROKU 10 00 00 00 10 00` (`0x193192`) | `0x193360` | 23 `ErrorMD5VerificationFailed` |
| MD5 matches (whole file against `Md5sum`; or file without trailer against the trailer) | `0x1933dc` | 23 `ErrorMD5VerificationFailed` |

After that the worker calls `fn_179bb8` (an empty routine: a single `RTS`),
sets a flag in the resource table descriptor at `0x21c648` (`fn_17908a`; this
appears to mark the in-flash resources as no longer usable, since the flash
is about to change), reports `ErasingFlash` and erases the chip.

**So nothing about the file's contents is checked beyond the MD5** (and, for
the card route, the trailer's first ten bytes). There is no model check, no
version check, no signature, and no check of the `ROKU` headers, the chunk
CRC32 or the boot records before the erase. A file with a correct MD5 is
written whatever it holds, and any check of its structure happens only at
the next start-up, in the loader ([LOADER-IMAGE.md](LOADER-IMAGE.md)). This
is why the size limit is the only thing that stopped the M2000 trial, and
it is also the main risk: a wrong but well-checksummed file would be flashed
and found bad only on reboot. **Confirmed** for this image's code; whether
the updater installed on a given unit is the same code is not established
(see above).

`ErrorNewerUpgradeAvailable` (18) is never set by this worker; no caller
that sets it was found.

The supplied file describes its own updater, not necessarily the updater
currently running on the device. To narrow that uncertainty without flashing,
record the firmware version displayed by the device and, if already
available, preserve the original matching update file or non-destructive
update-check logs. Redact MAC addresses, serial numbers, `srb` values,
credentials and other identifiers before sharing. A displayed version is a
clue, not proof that two installed firmware builds are byte-identical.

## Safety and open questions

This trace does not show a complete updater protocol, demonstrate that this
image can be edited safely, or identify every validation check. Candidate
addresses and static paths are not proof that a particular device executes
them. No update was modified or flashed; do not flash a rebuilt image based
only on this analysis. The old server should not be assumed operational.
