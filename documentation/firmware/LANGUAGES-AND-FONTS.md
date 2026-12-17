# Languages, text and fonts

These are static observations from the extracted resources. Their presence
does not guarantee that every model exposes every language or renders every
character correctly.

## User-interface text

The decoded [SoundBridge strings](rom-map/resources/IDR_SOUNDBRIDGE_STRINGS.txt)
resource is 392,362 bytes of UTF-8 with a byte-order mark and CRLF line
endings. It contains 764 named message entries, each with a value for 11
language codes. Some values span multiple quoted lines.
The [ROM map message browser](rom-map/index.html#interface-strings) lists
every key and language value and supports searching across all languages.

The firmware's own current-language labels identify the codes as:

| Code | Language | Values differing from English |
| --- | --- | ---: |
| `eng` | English | — |
| `ger` | German | 707 |
| `spa` | Spanish | 707 |
| `fre` | French | 702 |
| `que` | Canadian French | 700 |
| `ita` | Italian | 682 |
| `dut` | Dutch | 691 |
| `swe` | Swedish | 704 |
| `jpn` | Japanese | 699 |
| `cht` | Traditional Chinese | 724 |
| `chs` | Simplified Chinese | 721 |

The final column compares the stored text with the English value after
joining quoted continuation lines. It is not a translation-quality score:
identical values may be appropriate, and different values may still be
incomplete. Each language also has three empty values, which may be
intentional.

Message keys and their associated text cover areas such as playback, browsing,
radio, network setup, device settings, software updates, error messages and
the web interface. Some values contain formatting placeholders such as `%s`,
`%d` and `$product`, as well as escaped quotes and multiline text.

If these strings are edited later, preserve the original encoding, line
endings, syntax and placeholders. The parser's full rules and firmware
validation behavior have not been independently established; changing a
decoded text file alone does **not** rebuild the update.

## Demo-mode script

The separate [demo script](rom-map/resources/IDR_DEMO_SCRIPT.txt) is 6,755
bytes of UTF-8 text. It contains settings and commands for demo-mode text,
visualizations, playback displays, volume and timeouts. Its comments
reference M500, M1000, M1000-A, M1001, M2000 and R1000 designators; this is
not proof that this firmware is suitable for all of them. The
[ROM map demo browser](rom-map/index.html#demo-script) displays every line
and supports line-based searching.

### Candidate external script and fallback

Exploratory main-image disassembly suggests that demo mode can try an
external file before using the embedded script. Addresses here are inferred
from the candidate records, not confirmed runtime addresses:

1. The demo initialization path at `0x0006F3F8` calls `0x0006E318`, which
   calls the stream initializer at `0x0006E178`.
2. When a path-like value is available, `0x0006E254–0x0006E2AA` takes its
   prefix through the first `/` and appends `demo-script.txt` (decoded
   `main.bin` offset `0x23905A`). It constructs a stream and passes the
   resulting path to a virtual method. The method resolved from the
   candidate table at `0x002288A8` reaches the filesystem helper
   `0x00083C34`; a nonnegative result takes the success branch.
3. If this path does not yield a stream, the initializer looks up the
   embedded resource `IDR_DEMO_SCRIPT` (decoded offset `0x23906A`) at
   `0x0006E206–0x0006E252` and wraps its data in a different stream.
   The reader at `0x0006E318` then consumes lines and skips lines starting
   with `#`.

### Library selection and activation clues

The candidate discovery routine at `0x0006D320` initializes a cached
selection. On the ordinary library-search branch it attempts to open
`cf:/rokudemo.lib`, then `sd:/rokudemo.lib` if the first open fails; an
additional condition can allow a final `nand:/rokudemo.lib` check. A
successful open selects the corresponding `cf:/`, `sd:/` or `nand:/`
prefix. This initial check does not itself establish that the library
contents are valid. Once the discovery flag is set, later calls return
without repeating this search; the flag's complete lifecycle is unverified.
The branch controlling the NAND check refers to `SB_SETTINGS` and
`SB_SETUP_COMPLETE`, among other checks; their full meaning here is unknown.

The relationship to the script is more direct than a nearby string:
`0x0006DA22` passes the selected prefix to a manager lookup. The candidate
lookup at `0x0015DB54` searches for a matching type-4 entry and copies its
identifier into the demo object's path handle. At `0x0006E1CC`,
`0x000F5F92` uses that handle to recover the entry's name before the script
path is constructed. If the matching name is `cf:/`, `sd:/` or `nand:/`,
the resulting candidate path is respectively `cf:/demo-script.txt`,
`sd:/demo-script.txt` or `nand:/demo-script.txt`.

The lookup depends on a matching registered entry, not simply the script
filename. With no selected prefix, `0x0006DA22` does not populate that handle.
Thus, on this traced initialization path, the script alone is not shown to
select its own volume or enable demo mode. This is not a proof that no
other code path can do so. The discovery routine also checks settings and a
separate SD-card update-related pair; their complete effects remain unclear.

The Boolean helper at `0x0006DA00` returns whether the cached prefix is
nonzero, and is used by other code, including a branch at `0x00052604` that
also requires the manager lookup to succeed. This links discovery to a
demo-related decision, but does not establish a complete power-on-to-demo
sequence or a supported user procedure. The selected volume, timing, media
support, file validation, and behavior on an actual device remain untested.

The same discovery routine also checks `sd:/demojuicer.bin` and an
authorization-named file; nearby strings refer to an internal NAND update.
Their full effects have not been established. **Do not create or use those
files to test the script.** No device or firmware was modified.

## Font resources

There are 18 decoded resources with font-related names. Sixteen fit a
candidate monochrome bitmap-font layout. Interpreting their stored character
ranges as Unicode and the pixel data as vertical columns produces recognizable
Latin, Greek, Cyrillic, Japanese and Chinese glyphs. The
[ROM map](rom-map/index.html#font-resources) shows a few examples from each
of these fonts. This is strong evidence for the interpretation, but device
rendering, spacing, colors and the meanings of all header fields remain
unverified.

The candidate layout, with offsets relative to the **decoded resource**, is:

| Offset | Observed interpretation |
| ---: | --- |
| `0x00` | Width for the two fixed-width resources; other values are not fully understood. |
| `0x01` | Candidate bitmap height in bits: 8, 16 or 32 in the resources examined. |
| `0x04`, `0x08` | Little-endian 32-bit first and last character values, inclusive. |
| `0x0E` | Little-endian 16-bit index count: zero for the two fixed-width fonts, otherwise the size of the character range. |
| `0x10` | Font-name-like ASCII text within the following 32 bytes; bytes after its terminator are not consistently padding. |
| `0x34` | Little-endian 32-bit multiplier applied to indexed offsets. |
| `0x38` | For indexed fonts, one little-endian 16-bit cumulative end offset per character, followed by pixel data. For fixed-width fonts, pixel data begins here. |

For indexed fonts, subtract the preceding end offset (or zero for the first
character), then multiply by the `0x34` value to obtain the glyph width in
columns. Each column has `ceil(height / 8)` bytes, with the most significant
bit at the top. Equal consecutive offsets yield an empty glyph. The final
offset, multiplier and column size account exactly for the remaining resource
bytes in all 14 indexed candidates. The two fixed-width resources likewise
fit their range, width and data length exactly.

For example, `ID_FONT_FIXED_8` covers `U+0020` through `U+00FF` using
six-byte glyphs. Its candidate `A` starts at decoded-resource offset
`0xFE` and the bytes `7e 88 88 88 7e 00` render as a recognizable A.
`ID_FONT_CJK_16` covers `U+4E00` through `U+9FFF`; its candidate `中` starts
at decoded-resource offset `0xA838` and renders as that character. These
are offsets in individual decompressed resources, **not** positions in
`update.rok`.

| Resource names | Decoded bytes |
| --- | ---: |
| `ID_FONT_ZURICH_16` | 3,606 |
| `ID_FONT_ZURICH_32` | 13,980 |
| `ID_FONT_EXTENTS_ZURICH_32` | 119 |
| `ID_FONT_HIRAKATA_16` | 6,936 |
| `ID_FONT_CJK_16` | 431,064 |
| `ID_FONT_CHT_14` | 399,248 |
| `ID_FONT_CHS_14` | 239,348 |
| `ID_FONT_CJK_COMPAT_16` | 4,832 |
| `ID_FONT_HALFWIDTH_FORMS_16` | 1,192 |
| `ID_FONT_GREEK_CYRILLIC_16` | 4,290 |
| `ID_FONT_FIXED_8` | 1,400 |
| `ID_FONT_FIXED_GEN_PUNC_8` | 646 |
| `ID_FONT_FIXED_16` | 3,640 |
| `ID_FONT_ZURICH_GEN_PUNC_16` | 1,086 |
| `ID_FONT_ZURICH_GEN_PUNC_32` | 3,156 |
| `ID_FONT_HANFORD_LCD_BITMAP` | 608 |
| `ID_FONT_ZURICH_LITE_16` | 3,278 |
| `ID_FONT_MS_SANS_SERIF_16` | 3,226 |

The formats of `ID_FONT_EXTENTS_ZURICH_32` and
`ID_FONT_HANFORD_LCD_BITMAP` remain unidentified. These resources have not
been converted into standard installable desktop fonts. Editing a decoded
font does not rebuild the update and has not been tested on hardware.

**Update 17 December 2026:** both are stored as zlib stored blocks (11 bytes of
overhead, no compression) with near-random contents, so they were packed or
encrypted before the image was built. Standard decompressors and short XOR keys
do not open them. See [Firmware_Further_Findings.md](Firmware_Further_Findings.md), section 4.

## Display images

The update also contains 105 bitmap-named resources. The map shows inferred
previews for 104, including playback and navigation icons and splash images.
The remaining animation-named resource has not yet been decoded.
It is one of the five packed resources described in
[Firmware_Further_Findings.md](Firmware_Further_Findings.md), section 4.

For all 104 previews, a candidate four-byte header contains a little-endian
16-bit width and a little-endian 16-bit number of bytes per column. The
remaining data fits that column size times the width rounded up to a multiple
of eight; all extra padded-column bytes are zero in these resources. Bits
are displayed most-significant first, as in the font previews. For example,
`ID_BITMAP_SMALL_PLAY` has width 16, two bytes per column and 32 pixel-data
bytes. These observations support the visual previews, but do not establish
their display colors or orientation on physical hardware.
