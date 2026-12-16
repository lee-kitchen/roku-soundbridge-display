# Update header: byte-level analysis

This analysis describes the first 26 bytes of the supplied `update.rok`,
SHA-256 `f6eefe6515a07751390785eb4b4e2725558af78d751da4e18a93d8715a03ab51`.
Offsets are absolute file offsets. The lossless extraction splits at 24
bytes, but the loader trace provides evidence for a 26-byte initial record.
Only one update image was available for comparison.

## Bytes and observed fields

```text
Offset  Bytes
0x0000  55 4b 4f 52 10 00 00 00 10 00 4e 55 52 31 45 44
0x0010  4f 4d 2e 80 00 00 00 00 ff 00
```

| Offset | Bytes | Observation | Confidence |
| --- | --- | --- | --- |
| `0x00–0x03` | `55 4b 4f 52` | ASCII `UKOR`; the main and resource sections begin with the same four bytes. | Directly observed |
| `0x04–0x07` | `10 00 00 00` | Little-endian `0x10` (16). The loader reads 16 bytes after the 10-byte record header. | Supported by loader trace |
| `0x08–0x09` | `10 00` | Little-endian `0x0010`; the main section has the same value at the corresponding position, while the resource section has `0x8010`. | Directly observed; purpose unknown |
| `0x0A–0x0D` | `4e 55 52 31` | ASCII `NUR1`; reversing these four bytes gives `1RUN`. | Directly observed |
| `0x0E–0x11` | `45 44 4f 4d` | ASCII `EDOM`; reversing these four bytes gives `MODE`. Together with the preceding word this gives `1RUNMODE`. | Directly observed; tag semantics unknown |
| `0x12–0x15` | `2e 80 00 00` | Little-endian `0x0000802E`. The loader uses this value as the offset for a subsequent flash read; it matches the next `UKOR` in this file. | Supported by loader trace and file bytes |
| `0x16–0x19` | `00 00 ff 00` | Little-endian `0x00FF0000`. The loader uses it in bounds and memory-space calculations; its complete meaning remains unknown. | Supported by loader trace |

The existing extracted loader slice begins at `0x18`, **inside** the
four-byte field at `0x16–0x19`. Candidate loader records begin at `0x1A`.
The split is retained to preserve the original extraction and its hashes;
its first two bytes are not independently established as a loader prefix.

## Comparisons with other sections

All three `UKOR` sections have a 32-bit little-endian value at section offset
`+4`, a 16-bit value at `+8`, and eight marker-like bytes at `+10`. Reversing
each four-byte marker word gives `1RUNMODE`, `ZLIBVER1` and `ZRESVER1`,
respectively. This repeated layout is evidence of related record structures,
not proof that all fields have the same meaning.

| Section | Start | Value at `+4` | `start + 8 + value` | `start + 10 + value` | Observed boundary |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial header / loader split | `0x000000` | `0x10` | `0x000018` | `0x00001A` | Loader reads 16 bytes after a 10-byte header; candidate loader records begin at `0x00001A` |
| Main compressed section | `0x00802E` | `0x157E8C` | `0x15FEC2` | `0x15FEC4` | Resource section begins at `0x15FEC4` |
| Resource section | `0x15FEC4` | `0x0E869C` | `0x248568` | `0x24856A` | Footer begins at `0x24856A` |

The earlier two-byte discrepancy arose from the extraction split at `0x18`:
the loader trace reads the initial record as a 10-byte header plus 16 data
bytes, ending at `0x1A`. This also matches the first candidate loader-record
header. The later section boundaries fit `start + 10 + value` for this image,
but that does not prove a universal rule for every record type.

## Additional evidence and limitations

- The loader trace at candidate `0x00FF0FC2–0x00FF10AA` checks the initial
  `UKOR` marker, 16-byte size and `0x0010` control, compares `NUR1EDOM`,
  then uses the field at `0x12` for the next flash read. Separately, the main
  image's resource scanner uses the same field
  (`0x00179364–0x00179396`). These are static candidate addresses, not
  evidence of execution on a particular device.
- The footer contains an MD5 digest of the complete file prefix up to the
  footer, so the first 24 bytes are included in that observed integrity
  calculation. No separate header-specific checksum has been identified.
  MD5 does not establish authenticity, and device-side checks are unknown.
- The image is an update package, not a confirmed physical flash dump. The
  value `0x802E` is a file offset here and is used as a ROM-relative read
  offset in the traced code, not a confirmed physical chip address.
- The unchanged lossless reconstruction preserves these bytes exactly. The
  existing tool rejects modifications and does not create edited updates.

Further progress would benefit from another known-good update for the same
device family or device-side evidence. Do not flash a modified file on the
basis of this analysis.
