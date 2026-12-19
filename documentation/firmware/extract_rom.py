#!/usr/bin/env python3
"""Extract the indexed resources from the inspected SoundBridge update."""

import hashlib
import html
import json
import os
from pathlib import Path
import re
import struct
import zlib


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / "update.rok"
DEST = ROOT / "rom-map"
EXPECTED_SHA256 = "f6eefe6515a07751390785eb4b4e2725558af78d751da4e18a93d8715a03ab51"
_PACKED = ("Stored with no zlib compression and near-random contents: packed or encrypted "
           "before the image was built; not decoded. See Firmware_Further_Findings.md, section 4.")
_POOLED = (" The code does not use it as its name suggests: it only copies the bytes into one buffer "
           "that a protected routine reads (MAIN-DISASSEMBLY.md, section 4).")
_UNNAMED = " The code never looks it up by this plain name (MAIN-DISASSEMBLY.md, section 4)."
_KEYED = (" Its exact bytes are also run through MD5 to build a 16-byte key, so changing it probably "
          "breaks something unrelated (MAIN-DISASSEMBLY.md, section 4).")
RESOURCE_NOTES = {
    "ID_BITMAP_PROGRESS_ANIM": _PACKED + _POOLED,
    "ID_FONT_EXTENTS_ZURICH_32": _PACKED + _POOLED,
    "ID_FONT_HANFORD_LCD_BITMAP": _PACKED + _UNNAMED,
    "ID_DECODER_MICROCODE": "Audio decoder data (from the name). " + _PACKED + _UNNAMED,
    "ID_BROADCOM_MICROCODE": "Broadcom Wi-Fi data (from the name). " + _PACKED + _POOLED,
    "ID_FONT_FIXED_16": ("Candidate bitmap font (shell font 12); sample glyphs are shown in the font section."
                         + _KEYED),
    "ID_BITMAP_SMALL_ROKUSPLASH": "Bitmap preview (the start-up logo); column/bit interpretation is inferred." + _KEYED,
    "ID_BGW200_MICROCODE": ("ARM firmware for the Philips BGW200 Wi-Fi module: WLAN SOFTWARE BUILD "
                            "VERSION 7.14.05.26.06, Philips Semiconductors, 26 May 2006."),
    "ID_BGW200_PARSER_CODE": "Small ARM program for the BGW200 Wi-Fi module (inferred).",
    "ID_BGW211_MICROCODE": "ARM firmware for the Philips BGW211 Wi-Fi module, built 11 July 2006.",
    "ID_AGERE_MICROCODE_1": "Agere Hermes II Wi-Fi chip image (CompactFlash cards); mostly zeros.",
    "ID_AGERE_MICROCODE_2": "Agere Hermes II Wi-Fi chip image (CompactFlash cards); contains HERMES 2.",
    "ID_AGERE_MICROCODE_3": "Agere Hermes II Wi-Fi chip image (CompactFlash cards).",
    "ID_AGERE_MICROCODE_4": "Agere Hermes II Wi-Fi chip image (CompactFlash cards); the largest.",
}
INDEX_OFFSET = 0x15FEEA
DATA_OFFSET = 0x162796
RESOURCE_COUNT = 137
ENTRY_SIZE = 76
SECTION_COLORS = ("#5da9ff", "#59d5bc", "#80d9ff", "#728cff",
                  "#eaba57", "#ed9e70", "#ce81c8", "#aab5c5")
REFERENCE_IDS = {
    "UPDATE-HEADER.md": "ref-update-header",
    "LOADER-IMAGE.md": "ref-loader-image",
    "RESET-MEMORY-FINDINGS.md": "ref-reset-memory",
    "PF10-MANUAL-FINDINGS.md": "ref-pf10-manual",
    "MAIN-IMAGE.md": "ref-main-image",
    "UPDATER-FINDINGS.md": "ref-updater",
    "LANGUAGES-AND-FONTS.md": "ref-languages-fonts",
    "NETWORK-AND-WIFI.md": "ref-network-wifi",
    "DETAILED-FINDINGS.md": "ref-detailed-findings",
    "Firmware_Further_Findings.md": "ref-further-findings",
    "MAIN-DISASSEMBLY.md": "ref-main-disassembly",
    "loader-disassembly.txt": "ref-loader-disassembly",
    "loader-strings.txt": "ref-loader-strings",
    "updater-disassembly.txt": "ref-updater-disassembly",
}


def load_references():
    return {name: (ROOT / name).read_text(encoding="utf-8") for name in REFERENCE_IDS}


def reference_link(target):
    if target in REFERENCE_IDS:
        return "#" + REFERENCE_IDS[target]
    if target == "rom-map/index.html":
        return "#section-details"
    if target.startswith("rom-map/index.html#"):
        return "#" + target.partition("#")[2]
    if target.startswith("rom-map/"):
        return target.removeprefix("rom-map/")
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", target) or target.startswith("/"):
        raise ValueError(f"Unsupported reference link: {target}")
    return "../" + target


def reference_inline(text):
    pattern = r"`([^`]+)`|\*\*(.+?)\*\*|(!?)\[([^\]]+)\]\(([^)]+)\)"
    parts = []
    end = 0
    for match in re.finditer(pattern, text):
        parts.append(html.escape(text[end:match.start()]))
        code, strong, bang, label, target = match.groups()
        if code is not None:
            parts.append(f"<code>{html.escape(code)}</code>")
        elif strong is not None:
            parts.append(f"<strong>{reference_inline(strong)}</strong>")
        elif bang:
            parts.append(f'<img src="{html.escape(reference_link(target), quote=True)}" alt="{html.escape(label, quote=True)}" style="max-width:100%">')
        else:
            parts.append(f'<a href="{html.escape(reference_link(target), quote=True)}">{html.escape(label)}</a>')
        end = match.end()
    parts.append(html.escape(text[end:]))
    return "".join(parts)


def render_reference_markdown(content):
    """Render the headings, tables, lists and code used in the findings files."""
    lines = content.splitlines()
    result = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif line.startswith("```"):
            i += 1
            start = i
            while i < len(lines) and not lines[i].startswith("```"):
                i += 1
            if i == len(lines):
                raise ValueError("Unclosed code block in findings")
            result.append(f'<pre class="reference-code">{html.escape(chr(10).join(lines[start:i]))}</pre>')
            i += 1
        elif re.match(r"^#{1,6} ", line):
            level = min(len(line) - len(line.lstrip("#")) + 2, 6)
            result.append(f"<h{level}>{reference_inline(line.lstrip('# ').strip())}</h{level}>")
            i += 1
        elif line.startswith("|") and i + 1 < len(lines) and re.fullmatch(r"[| :\-]+", lines[i + 1]):
            def cells(row):
                return [reference_inline(cell.strip()) for cell in row.strip().strip("|").split("|")]

            headers = cells(line)
            i += 2
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                row = cells(lines[i])
                if len(row) != len(headers):
                    raise ValueError("Invalid table row in findings")
                rows.append("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>")
                i += 1
            result.append(
                '<div class="table-wrap"><table><thead><tr>'
                + "".join(f"<th>{cell}</th>" for cell in headers)
                + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>"
            )
        elif re.match(r"^(?:- |\d+\. )", line):
            ordered = not line.startswith("- ")
            tag = "ol" if ordered else "ul"
            items = []
            while i < len(lines) and re.match(r"^(?:\d+\. |\- )", lines[i]):
                current = re.sub(r"^(?:\d+\. |\- )", "", lines[i])
                i += 1
                while i < len(lines) and lines[i].startswith("  "):
                    current += " " + lines[i].strip()
                    i += 1
                items.append(f"<li>{reference_inline(current)}</li>")
            result.append(f"<{tag}>{''.join(items)}</{tag}>")
        else:
            paragraph = [line.strip()]
            i += 1
            while i < len(lines) and lines[i].strip() and not re.match(r"^(?:#{1,6} |```|\||- |\d+\. )", lines[i]):
                paragraph.append(lines[i].strip())
                i += 1
            result.append(f"<p>{reference_inline(' '.join(paragraph))}</p>")
    return "\n".join(result)


def reference_section(name, title, references):
    content = references[name]
    body = (render_reference_markdown(content) if name.endswith(".md")
            else f'<pre class="reference-code">{html.escape(content)}</pre>')
    if name == "UPDATER-FINDINGS.md":
        body = """<section class="upgrade-workflow" aria-labelledby="upgrade-workflow-title">
<h3 id="upgrade-workflow-title">Firmware upgrade workflow</h3>
<p>Static reconstruction of successful-looking paths in this image. Hardware detection,
entry selection and execution on a particular device are not confirmed.</p>
<div class="workflow-step"><strong>Flash configuration and limit</strong><br>
Use a hardware-dependent table entry; calculate capacity minus three blocks.</div>
<div class="workflow-arrow" aria-hidden="true">↓</div>
<div class="workflow-branches">
<div class="workflow-lane"><h4>Local-looking path</h4>
<div class="workflow-step"><strong>Copy file</strong><br>Check length against limit; read in chunks up to 8,192 bytes.</div>
<div class="workflow-arrow" aria-hidden="true">↓</div>
<div class="workflow-step"><strong>Check footer and MD5</strong><br>Read footer digest; calculate MD5 excluding the last 26 bytes.</div></div>
<div class="workflow-lane"><h4>Network-looking path</h4>
<div class="workflow-step"><strong>Metadata and download</strong><br>Obtain or reuse URL, size and digest; the update check appears to receive these in HTTP headers. Check size; read in chunks up to 2,048 bytes.</div>
<div class="workflow-arrow" aria-hidden="true">↓</div>
<div class="workflow-step"><strong>Check metadata MD5</strong><br>Calculate MD5 over the complete downloaded object; this branch bypasses the local footer check.</div></div>
</div>
<div class="workflow-arrow" aria-hidden="true">↓</div>
<div class="workflow-step"><strong>Digest matches?</strong><br>On mismatch, report an MD5 verification error rather than proceeding.</div>
<div class="workflow-arrow" aria-hidden="true">↓</div>
<div class="workflow-step workflow-risk"><strong>Erase → burn → verify</strong><br>
The shared erase helper is associated with a bulk erase of the selected ROM;
burn and verification receive the original acquired length. Each stage has a failure path.</div>
<div class="workflow-arrow" aria-hidden="true">↓</div>
<div class="workflow-step"><strong>Save additional data → completion state</strong><br>
The data, final reboot behavior and other checks remain unverified.</div>
<p>Arrows show the apparent success path, not every failure or cancellation branch.
MD5 is an integrity check, not authentication. Do not flash based on this diagram.</p>
</section>""" + body
    return (f'<details class="reference" id="{REFERENCE_IDS[name]}">'
            f"<summary>{html.escape(title)}</summary>{body}</details>")


def parse_string_entries(content):
    entries = []
    seen = set()
    current = None
    language = None
    for line_number, line in enumerate(content.decode("utf-8-sig").splitlines(), 1):
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        key_match = re.fullmatch(r"SR_[A-Z0-9_]+", text)
        if key_match:
            if text in seen:
                raise ValueError(f"Duplicate message key on line {line_number}: {text}")
            seen.add(text)
            current = {"key": text, "values": {}}
            entries.append(current)
            language = None
            continue
        value_match = re.fullmatch(r'([a-z]{3})\s+"(.*)"', text)
        if value_match and current is not None:
            language, value = value_match.groups()
            if language in current["values"]:
                raise ValueError(f"Duplicate language on line {line_number}: {language}")
            current["values"][language] = value
            continue
        continuation = re.fullmatch(r'"(.*)"', text)
        if continuation and current is not None and language is not None:
            current["values"][language] += continuation.group(1)
            continue
        raise ValueError(f"Unrecognised strings resource line {line_number}")
    expected_languages = {"eng", "ger", "spa", "fre", "que", "ita", "dut", "swe", "jpn", "cht", "chs"}
    if len(entries) != 764 or any(set(entry["values"]) != expected_languages for entry in entries):
        raise ValueError("Unexpected message count or language set in strings resource")
    return entries


def category(name):
    if name.startswith("ID_BITMAP_"):
        return "Bitmap"
    if name.startswith("ID_FONT_"):
        return "Font"
    if "CERT" in name:
        return "Certificate-named"
    if name.startswith("IDR_"):
        return "Text"
    return "Hardware data"


def column_bitmap_svg(width, column_bytes, data):
    height = column_bytes * 8
    pixels = []
    for x in range(width):
        for y in range(height):
            byte = data[x * column_bytes + y // 8]
            if byte & (0x80 >> (y % 8)):
                pixels.append(f"M{x} {y}h1v1h-1z")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" shape-rendering="crispEdges">'
        f'<path fill="#66f3c2" d="{"".join(pixels)}"/></svg>'
    )


def bitmap_svg(content):
    if len(content) < 4:
        return None
    width, column_bytes = struct.unpack_from("<HH", content)
    if not (1 <= width <= 256 and 1 <= column_bytes <= 8):
        return None
    data_size = ((width + 7) & ~7) * column_bytes
    if len(content) != 4 + data_size:
        return None
    return column_bitmap_svg(width, column_bytes, content[4:])


def parse_bitmap_font(content):
    if len(content) < 56:
        raise ValueError("Font header is truncated")
    fixed_width, height = content[:2]
    first, last = struct.unpack_from("<II", content, 4)
    count = struct.unpack_from("<H", content, 14)[0]
    unit = struct.unpack_from("<I", content, 52)[0]
    if not (1 <= height <= 32 and first <= last <= 0x10FFFF and unit > 0):
        raise ValueError("Invalid candidate font header")
    glyph_count = last - first + 1
    column_bytes = (height + 7) // 8
    if count:
        data_start = 56 + count * 2
        if count != glyph_count or data_start > len(content):
            raise ValueError("Invalid candidate font index")
        ends = struct.unpack_from(f"<{count}H", content, 56)
        if any(a > b for a, b in zip(ends, ends[1:])):
            raise ValueError("Candidate font offsets are not monotonic")
        expected = data_start + ends[-1] * unit * column_bytes
    else:
        if not fixed_width:
            raise ValueError("Fixed-width candidate font has zero width")
        data_start = 56
        ends = None
        expected = data_start + glyph_count * fixed_width * column_bytes
    if len(content) != expected:
        raise ValueError("Candidate font data does not match its header")
    return {
        "content": content, "first": first, "last": last, "ends": ends,
        "unit": unit, "fixed_width": fixed_width, "column_bytes": column_bytes,
        "data_start": data_start,
    }


def font_glyph(font, codepoint):
    if not font["first"] <= codepoint <= font["last"]:
        raise ValueError("Character is outside the candidate font range")
    index = codepoint - font["first"]
    ends = font["ends"]
    if ends is None:
        start = index * font["fixed_width"]
        end = start + font["fixed_width"]
    else:
        start = (ends[index - 1] if index else 0) * font["unit"]
        end = ends[index] * font["unit"]
    stride = font["column_bytes"]
    return end - start, stride, font["content"][
        font["data_start"] + start * stride:font["data_start"] + end * stride
    ]


def font_samples(content):
    font = parse_bitmap_font(content)
    result = []
    for character in "Aa0@ΑΩЖЯあア日中漢国國、。…“”ーｱｶ！＄～":
        codepoint = ord(character)
        if not font["first"] <= codepoint <= font["last"]:
            continue
        width, stride, data = font_glyph(font, codepoint)
        if width and any(data):
            label = f"{character} U+{codepoint:04X}"
            result.append(
                f'<figure class="font-glyph" aria-label="{html.escape(label, quote=True)}">'
                f'{column_bitmap_svg(width, stride, data)}'
                f'<figcaption>{html.escape(label)}</figcaption></figure>'
            )
        if len(result) == 4:
            break
    if not result:
        raise ValueError("No visible sample glyphs found in candidate font")
    return "".join(result)


def read_resources(source):
    if hashlib.sha256(source).hexdigest() != EXPECTED_SHA256:
        raise ValueError("The update does not match the firmware this extractor was built for.")
    if INDEX_OFFSET + RESOURCE_COUNT * ENTRY_SIZE != DATA_OFFSET:
        raise ValueError("Unexpected resource directory layout.")
    resources = []
    seen = set()
    for index in range(RESOURCE_COUNT):
        pos = INDEX_OFFSET + index * ENTRY_SIZE
        offset, packed, unpacked = struct.unpack_from("<III", source, pos)
        name = source[pos + 12:pos + ENTRY_SIZE].split(b"\0", 1)[0].decode("ascii")
        if not name or not all(c.isupper() or c.isdigit() or c == "_" for c in name):
            raise ValueError(f"Invalid resource name in entry {index}.")
        if name in seen:
            raise ValueError(f"Duplicate resource name: {name}")
        seen.add(name)
        start = DATA_OFFSET + offset
        if start + packed > len(source):
            raise ValueError(f"Resource outside the update: {name}")
        decoder = zlib.decompressobj()
        content = decoder.decompress(source[start:start + packed])
        if not decoder.eof or decoder.unused_data or len(content) != unpacked:
            raise ValueError(f"Invalid zlib stream or size for {name}.")
        resources.append({
            "index": index,
            "name": name,
            "category": category(name),
            "offset": start,
            "compressed_size": packed,
            "uncompressed_size": unpacked,
            "content": content,
        })
    return resources


def section_swatch(index):
    return f'<span class="swatch section-swatch" aria-hidden="true" style="background:{SECTION_COLORS[index]}"></span>'


def section_rows():
    sections = [
        ("Update header", 0x0, 0x18, "Historical header split; the initial record extends two bytes into the loader slice."),
        ("Loader image", 0x18, 0x802E, "Historical loader slice, beginning with two header-field bytes, then candidate records."),
        ("Main section header", 0x802E, 0x8054, "Main-image marker, compressed and decoded lengths, and CRC-32 values."),
        ("Main compressed image", 0x8054, 0x15FEC4, "Zlib-compressed firmware code and data, including updater and network references."),
        ("Resource section header", 0x15FEC4, 0x15FEEA, "Resource-section marker, length, CRC-32 and directory entry count."),
        ("Resource directory", 0x15FEEA, 0x162796, "137 names with offsets and compressed and decoded sizes."),
        ("Resource data", 0x162796, 0x24856A, "Compressed images, fonts, text, hardware and certificate-named resources, with padding."),
        ("Footer", 0x24856A, 0x248584, "ROKU marker and 16-byte MD5 of the preceding update bytes."),
    ]
    rows = []
    for index, (label, start, end, description) in enumerate(sections):
        rows.append(
            f'<tr><th><a class="section-label" href="#layout-{index}">{section_swatch(index)}{html.escape(label)}</a></th><td><code>0x{start:06X}</code></td>'
            f"<td><code>0x{end:06X}</code></td><td>{end-start:,}</td>"
            f"<td>{html.escape(description)}</td></tr>"
        )
    return sections, "\n".join(rows)


def make_page(resources, string_entries, demo_script, font_contents=None, *, references):
    sections, rows = section_rows()
    languages = [
        ("eng", "English", None), ("ger", "German", 707),
        ("spa", "Spanish", 707), ("fre", "French", 702),
        ("que", "Canadian French", 700), ("ita", "Italian", 682),
        ("dut", "Dutch", 691), ("swe", "Swedish", 704),
        ("jpn", "Japanese", 699), ("cht", "Traditional Chinese", 724),
        ("chs", "Simplified Chinese", 721),
    ]
    language_rows = "".join(
        f"<tr><td><code>{code}</code></td><td>{name}</td>"
        f"<td>{count if count is not None else '—'}</td></tr>"
        for code, name, count in languages
    )
    font_contents = font_contents or {}
    font_rows = "".join(
        f'<tr><td><a href="resources/{html.escape(item["name"])}.bin" download>'
        f'{html.escape(item["name"])}</a>'
        f'<div class="font-samples">{font_samples(font_contents[item["name"]])}</div></td>'
        f'<td>{item["uncompressed_size"]:,} bytes</td></tr>'
        if item["name"] in font_contents else
        f'<tr><td><a href="resources/{html.escape(item["name"])}.bin" download>'
        f'{html.escape(item["name"])}</a><p>Format not identified</p></td>'
        f'<td>{item["uncompressed_size"]:,} bytes</td></tr>'
        for item in resources if item["category"] == "Font"
    )
    message_entries = []
    for entry in string_entries:
        key = html.escape(entry["key"])
        english = html.escape(entry["values"]["eng"])
        values = "".join(
            f'<tr><th scope="row">{html.escape(label)} <code>{code}</code></th>'
            f'<td><span class="string-value">{html.escape(entry["values"][code])}</span>'
            f'{"<em>(empty)</em>" if not entry["values"][code] else ""}</td></tr>'
            for code, label, _ in languages
        )
        message_entries.append(
            f'<details class="message-entry" id="message-{key}"><summary><code>{key}</code>'
            f'<span class="message-english">{english if english else "<em>(empty)</em>"}</span></summary>'
            f'<div class="table-wrap"><table><thead><tr><th>Language</th><th>Value</th>'
            f'</tr></thead><tbody>{values}</tbody></table></div></details>'
        )
    demo_lines = demo_script.splitlines()
    demo_rows = "".join(
        f'<span class="demo-line" id="demo-line-{number}" data-line="{number}">{html.escape(line)}</span>'
        for number, line in enumerate(demo_lines, 1)
    )
    hints = [
        "Roku identifier and container metadata.",
        "BlackFin loader component.",
        "Metadata and checksums for the main image.",
        "Compressed main firmware program.",
        "Metadata and checksum for the resource collection.",
        "Names, offsets and sizes of resources.",
        "Compressed graphics, fonts, text and hardware data.",
        "MD5 digest of the preceding update bytes.",
    ]
    total = sections[-1][2]
    blocks = []
    for index, ((name, start, end, _), color, hint) in enumerate(zip(sections, SECTION_COLORS, hints)):
        label = f"{name}: {hint} Offsets 0x{start:06X}–0x{end:06X}."
        blocks.append(
            f'<a href="#layout-{index}" title="{html.escape(label, quote=True)}" '
            f'aria-label="{html.escape(label, quote=True)}" '
            f'style="flex:{end-start};background:{color}"></a>'
        )
    category_colors = {
        "Bitmap": "#75b8ff",
        "Font": "#f0c45b",
        "Text": "#66e7ba",
        "Hardware data": "#d68be8",
        "Certificate-named": "#ff9d86",
    }
    resource_start, resource_end = sections[6][1:3]
    resource_span = resource_end - resource_start
    scaled_markers = []
    resource_markers = []
    cards = []
    for item in resources:
        name = item["name"]
        safe = html.escape(name)
        kind = html.escape(item["category"])
        color = category_colors[item["category"]]
        label = (
            f'{name} — {item["category"]}; index {item["index"]}; '
            f'update offset 0x{item["offset"]:06X}; '
            f'{item["compressed_size"]:,} compressed bytes'
        )
        safe_label = html.escape(label, quote=True)
        resource_href = f'#resource-{item["index"]}'
        left = (item["offset"] - resource_start) * 100 / resource_span
        width = item["compressed_size"] * 100 / resource_span
        scaled_markers.append(
            f'<a href="{resource_href}" title="{safe_label}" aria-label="{safe_label}" '
            f'style="left:{left:.8f}%;width:{width:.8f}%;background:{color}"></a>'
        )
        resource_markers.append(
            f'<a href="{resource_href}" title="{safe_label}" aria-label="{safe_label}" '
            f'style="background:{color}"></a>'
        )
        search = f"{name.lower()} {item['category'].lower()}"
        if name == "IDR_SOUNDBRIDGE_STRINGS":
            search += " sr_welcome_message let the music play"
        extension = "txt" if name in ("IDR_SOUNDBRIDGE_STRINGS", "IDR_DEMO_SCRIPT") else "bin"
        preview = item.get("preview")
        if preview:
            image = f'<div class="preview"><img src="images/{safe}.svg" alt="{safe} preview"></div>'
            note = "Bitmap preview; column/bit interpretation is inferred."
        elif item["category"] == "Bitmap":
            image = '<div class="preview muted">Preview unavailable</div>'
            note = "Bitmap-named resource uses a different or unidentified format."
        else:
            image = ""
            note = {
                "Text": (
                    "User-interface strings in 11 languages; includes SR_WELCOME_MESSAGE: Let the music play."
                    if name == "IDR_SOUNDBRIDGE_STRINGS"
                    else "UTF-8 demo script with device-specific commands and settings."
                ),
                "Font": (
                    "Candidate bitmap font; sample glyphs are shown in the font section."
                    if name in font_contents else "Font-related data; format not identified."
                ),
                "Hardware data": "Binary hardware or decoder data; format not decoded.",
                "Certificate-named": "Potentially sensitive binary data; contents not displayed.",
            }[item["category"]]
        note = RESOURCE_NOTES.get(name, note)
        browse = {
            "IDR_SOUNDBRIDGE_STRINGS": " · <a href=\"#interface-strings\">Browse all messages</a>",
            "IDR_DEMO_SCRIPT": " · <a href=\"#demo-script\">Browse the demo script</a>",
        }.get(name, "")
        if item["category"] == "Font":
            browse += ' · <a href="#font-resources">Font samples</a>'
        cards.append(
            f'<article class="card" id="resource-{item["index"]}" data-search="{html.escape(search, quote=True)}">'
            f'<div class="card-header"><h3>{safe}</h3><span>{kind}</span></div>{image}'
            f'<p>{html.escape(note)}</p><dl>'
            f'<div><dt>Index</dt><dd>{item["index"]}</dd></div>'
            f'<div><dt>Source offset</dt><dd>0x{item["offset"]:06X}</dd></div>'
            f'<div><dt>Compressed</dt><dd>{item["compressed_size"]:,} bytes</dd></div>'
            f'<div><dt>Extracted</dt><dd>{item["uncompressed_size"]:,} bytes</dd></div></dl>'
            f'<a href="resources/{safe}.{extension}" download>Download resource</a>'
            f'{browse}</article>'
        )
    category_legend = "".join(
        f'<li><span class="swatch" aria-hidden="true" style="background:{color}"></span>'
        f'{html.escape(category)} ({sum(item["category"] == category for item in resources)})</li>'
        for category, color in category_colors.items()
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SoundBridge firmware map</title>
<style>
:root{{color-scheme:dark; font-family:system-ui,-apple-system,sans-serif}}
*{{box-sizing:border-box}} body{{margin:0;background:#101722;color:#edf2f7;line-height:1.55}}
main{{max-width:1400px;margin:auto;padding:2rem 1.5rem}} h1{{font-size:clamp(2rem,4vw,3rem);margin-bottom:.2rem}}
.version-tag{{display:inline-block;vertical-align:middle;font-size:.38em;letter-spacing:0;padding:.35rem .65rem;border-radius:999px;background:#253d4a;color:#a7e5df}}
h2{{margin-top:2.5rem}} h3{{font-size:.9rem;overflow-wrap:anywhere;margin:0}}
p,.muted{{color:#b6c3d2}} a{{color:#80dfcf}} code{{color:#a7e5df}}
.lead{{max-width:850px}} .notice{{padding:1rem;border:1px solid #8e754a;border-radius:10px;background:#302a22}}
.bar{{display:flex;height:40px;border-radius:8px;overflow:hidden;background:#293548}}
.bar a{{display:block;min-width:12px}} .bar a:hover,.bar a:focus-visible{{box-shadow:inset 0 0 0 3px #fff;outline:none}}
.swatch{{display:inline-block;width:15px;height:15px;flex:none;border-radius:3px;margin-top:.25rem}}
.section-label{{display:inline-flex;align-items:center;gap:.6rem}}
.section-swatch{{margin:.1rem .5rem 0 0;vertical-align:baseline}}
.section-label .section-swatch{{margin:0}}
.resource-map{{border:1px solid #35475b;border-radius:8px;padding:1rem;margin:1.4rem 0;background:#192637}}
.resource-map h3{{font-size:1.05rem}} .resource-scale{{position:relative;height:34px;background:#344457;border-radius:4px}}
.resource-scale a{{position:absolute;top:0;bottom:0;min-width:1px}}
.resource-scale a:hover,.resource-scale a:focus-visible{{z-index:2;outline:2px solid white}}
.scale-labels{{display:flex;justify-content:space-between;font-size:.8rem;margin-top:.35rem}}
.resource-key{{display:flex;flex-wrap:wrap;gap:.4rem 1rem;list-style:none;padding:0}}
.resource-key li{{display:flex;align-items:center;gap:.4rem;font-size:.9rem}}
.resource-key .swatch{{margin:0}}
.resource-markers{{display:grid;grid-template-columns:repeat(auto-fill,minmax(24px,1fr));gap:4px}}
.resource-markers a{{display:block;height:24px;border-radius:3px}}
.resource-markers a:hover,.resource-markers a:focus-visible{{outline:2px solid white;outline-offset:1px}}
.resource-hint{{min-height:1.6em;overflow-wrap:anywhere}}
.message-entry{{border:1px solid #35475b;border-radius:6px;margin:.45rem 0;padding:.6rem 1rem;background:#192637}}
.message-entry summary{{cursor:pointer;overflow-wrap:anywhere}} .message-english{{display:block;margin-left:1rem;color:#c5d0dc;white-space:pre-wrap}}
.string-value{{white-space:pre-wrap;overflow-wrap:anywhere}}
.message-controls button{{background:#253d4a;color:#edf2f7;border:1px solid #527088;border-radius:5px;padding:.5rem .75rem;cursor:pointer;margin:.4rem .4rem 0 0}}
.demo-code{{background:#0b1520;border-radius:6px;padding:.75rem;overflow:auto}}
.demo-line{{display:block;white-space:pre-wrap;overflow-wrap:anywhere;min-height:1.55em;color:#d9e8e7}}
.demo-line::before{{content:attr(data-line);display:inline-block;width:4em;text-align:right;padding-right:1em;color:#8195a8;user-select:none}}
.table-wrap{{overflow-x:auto}} table{{width:100%;border-collapse:collapse;font-size:.88rem}}
th,td{{padding:.65rem;text-align:left;border-bottom:1px solid #334052}} th{{color:#dde7f3}}
.section-detail{{border:1px solid #35475b;border-radius:8px;background:#192637;margin:.7rem 0;padding:.8rem 1rem}}
.section-detail summary{{cursor:pointer;font-weight:650;color:#edf2f7}}
.section-detail li{{margin:.4rem 0;color:#c5d0dc}}
.reference{{border:1px solid #40566c;border-radius:6px;margin:.7rem 0;padding:.7rem 1rem;background:#111c29;scroll-margin-top:1rem}}
.reference>summary{{cursor:pointer;font-weight:650;color:#a7e5df}}
.reference h3,.reference h4,.reference h5{{font-size:1rem;margin:1.2rem 0 .4rem}}
.reference-code{{max-height:36rem;overflow:auto;padding:.75rem;background:#0b1520;color:#d9e8e7;white-space:pre}}
.upgrade-workflow{{margin:1rem 0;padding:1rem;border:1px solid #40566c;border-radius:8px;background:#0c1824}}
.upgrade-workflow h3{{margin:.1rem 0 .5rem}}
.workflow-step{{padding:.7rem;border:1px solid #47687b;border-radius:6px;background:#192d3c;color:#d7e6ed}}
.workflow-risk{{border-color:#b38853;background:#332b24}}
.workflow-arrow{{text-align:center;color:#80dfcf;font-size:1.3rem;line-height:1.2}}
.workflow-branches{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:.8rem}}
.workflow-lane{{padding:.7rem;border:1px solid #35475b;border-radius:6px}}
.workflow-lane h4{{margin:0 0 .6rem;color:#a7e5df}}
.topic{{border:1px solid #35475b;border-radius:10px;background:#151f2c;margin:.8rem 0;padding:.8rem 1rem;scroll-margin-top:1rem}}
.topic>summary{{cursor:pointer;color:#edf2f7}}
.topic>summary h2,.topic>summary h3{{display:inline;margin:0;font-size:1.15rem}}
.topic>summary:hover,.topic>summary:focus-visible{{color:#80dfcf}}
.topic>summary:focus-visible{{outline:2px solid #80dfcf;outline-offset:4px}}
.stats{{display:flex;flex-wrap:wrap;gap:.7rem}} .stat{{background:#1b2939;border:1px solid #33475b;border-radius:8px;padding:.7rem 1rem}}
input{{width:100%;max-width:540px;padding:.8rem;border:1px solid #527088;border-radius:8px;background:#182534;color:white;font:inherit}}
.page-search{{margin:1.5rem 0}} .search-results{{max-width:850px;max-height:24rem;overflow:auto;background:#192637;border:1px solid #35475b;border-radius:8px;padding:.5rem 1rem;margin-top:.7rem}}
.search-results ol{{padding-left:1.5rem}} .search-results li{{margin:.6rem 0;overflow-wrap:anywhere}}
.search-results small{{display:block;color:#b6c3d2}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,310px),1fr));gap:1rem;margin-top:1rem}}
.card{{background:#192637;border:1px solid #35475b;border-radius:10px;padding:1rem;min-width:0;scroll-margin-top:1rem}}
.card-header{{display:flex;justify-content:space-between;align-items:start;gap:.5rem}}
.card-header span{{font-size:.75rem;white-space:nowrap;color:#a0d8cf}}
.card p{{font-size:.85rem;min-height:2.6em}} .preview{{height:96px;display:flex;align-items:center;justify-content:center;background:#0b1520;border-radius:6px;margin-top:.8rem;overflow:hidden}}
.preview img{{image-rendering:pixelated;max-width:100%;max-height:90%;width:auto;height:auto;transform:scale(2);transform-origin:center}}
.font-samples{{display:flex;flex-wrap:wrap;gap:.5rem;margin-top:.5rem}}
.font-table td:first-child{{overflow-wrap:anywhere}}
.font-glyph{{margin:0;min-width:4rem;padding:.4rem;background:#0b1520;border-radius:6px;text-align:center}}
.font-glyph svg{{display:block;width:auto;height:48px;max-width:100%;margin:auto;image-rendering:pixelated}}
.font-glyph figcaption{{font-size:.7rem;white-space:nowrap;color:#c5d0dc;margin-top:.3rem}}
dl{{font-size:.8rem}} dl div{{display:flex;justify-content:space-between;gap:1rem}} dt{{color:#a8b7c8}} dd{{margin:0;text-align:right}}
[hidden]{{display:none!important}}
</style></head><body><main>
<h1>SoundBridge firmware map <span class="version-tag">Firmware 3.0.44 Release</span></h1>
<p class="lead">A local, static map of the supplied Roku update, with extracted resources and inferred bitmap previews.</p>
<div class="page-search">
<label for="page-search"><strong>Search the firmware map</strong></label><br>
<input id="page-search" type="search" placeholder="e.g. WPA, play, Japanese" autocomplete="off">
<p>Search findings, reference documents and listings, resource names, messages and demo lines; raw binary contents are not searched.</p>
<div class="search-results" id="page-search-results" hidden>
<p id="page-search-count" aria-live="polite"></p><ol id="page-search-list"></ol>
</div>
</div>
<div class="stats"><div class="stat">Original: {total:,} bytes</div>
<div class="stat">137 resources verified</div><div class="stat">104 bitmap previews</div></div>
<p class="notice"><strong>Keep this folder private.</strong> Three resources have certificate-related names and may contain sensitive material. They are included because a complete extraction was requested, but their contents are not displayed here. Do not publish the folder without reviewing it.</p>
<h2>ROM layout</h2><p>Offsets are in the original <code>update.rok</code>; end offsets are exclusive. Select a coloured section to open its details. Very small sections are widened in the bar for visibility.</p>
<nav class="bar" aria-label="Firmware section map">{"".join(blocks)}</nav>
<p>Open a section below to explore its contents.</p>
<details class="topic" id="section-details">
<summary><h2>Section-by-section details</h2></summary>
<div class="table-wrap"><table><thead><tr><th>Section</th><th>Start</th><th>End</th><th>Bytes</th><th>Contents</th></tr></thead><tbody>{rows}</tbody></table></div>
<p>This is a map of the supplied update file, not a confirmed physical flash-memory map. Select a section below for its observed contents, likely role and remaining unknowns. Offsets are file offsets; runtime addresses and device behaviour are not established.</p>
<details class="section-detail" id="layout-0">
<summary>{section_swatch(0)}1. Update header · 0x000000–0x000018 · 24 bytes</summary>
<p><strong>Likely role:</strong> identifies the update container and describes the following data. The historical extraction split at <code>0x18</code> falls inside the initial record; the traced loader reads through <code>0x19</code>.</p>
<div class="table-wrap"><table><thead><tr><th>Offset</th><th>Bytes / value</th><th>Observation</th></tr></thead><tbody>
<tr><td><code>0x00–0x03</code></td><td><code>55 4B 4F 52</code></td><td>ASCII <code>UKOR</code>; the main and resource sections share this marker.</td></tr>
<tr><td><code>0x04–0x07</code></td><td><code>10 00 00 00</code></td><td>Little-endian 16; the loader reads 16 data bytes after the 10-byte record header.</td></tr>
<tr><td><code>0x08–0x09</code></td><td><code>10 00</code></td><td>Little-endian <code>0x0010</code>; purpose unknown.</td></tr>
<tr><td><code>0x0A–0x11</code></td><td><code>NUR1EDOM</code></td><td>Reversing each four-byte word yields <code>1RUNMODE</code>; the tag's semantics are unknown.</td></tr>
<tr><td><code>0x12–0x15</code></td><td><code>2E 80 00 00</code></td><td>Little-endian <code>0x802E</code>; used as the next flash-read offset and matching the next <code>UKOR</code> in this file.</td></tr>
<tr><td><code>0x16–0x19</code></td><td><code>00 00 FF 00</code></td><td>Little-endian <code>0x00FF0000</code>; used in bounds calculations. The final two bytes are in the historical loader slice.</td></tr>
</tbody></table></div>
<p>The initial record ends at <code>0x1A</code> under the traced 10-byte-header interpretation, matching the first candidate loader-record header. This explains the earlier two-byte discrepancy but does not prove a universal rule for all records.</p>
<p>The original 24 bytes are covered by the observed whole-prefix footer MD5. That check does not establish authenticity. Model compatibility and device validation remain unknown.</p>
<p><a href="../lossless/sections/01-update-header.bin" download>Original header bytes</a></p>
{reference_section("UPDATE-HEADER.md", "Full header analysis", references)}
</details>
<details class="section-detail" id="layout-1">
<summary>{section_swatch(1)}2. Loader image · 0x000018–0x00802E · 32,790 bytes</summary>
<p><strong>Likely role:</strong> a BlackFin loader component associated with loading firmware. Its exact execution order and memory layout have not been verified on a device.</p>
<ul><li><strong>Observed:</strong> strings identify a Roku BlackFin loader version <code>3.0.44</code>, and reference serial-flash reads, decompression, bootsplash and loading or running mode code.</li>
<li>Readable strings also include <code>safe</code> and <code>run</code> mode labels, emulator and failure messages, decompression errors and <code>Evesham</code> (whose purpose is unknown). Strings alone do not prove execution order.</li>
<li>Two bytes from the preceding header field followed by nine candidate records account for the extracted slice. Each candidate record fits a little-endian 32-bit address-like value, 32-bit payload length and 16-bit control-like value, followed by its payload.</li>
<li>Blackfin disassembly of selected payloads produces a coherent startup-like sequence and calls into other candidate records. The address-like fields were used as assumed bases; linear disassembly can mistake data for instructions.</li>
<li><strong>Not established:</strong> the official format, the meaning of the control values, an entry point, runtime behavior or actual load addresses. The address-like values are not a verified memory map.</li></ul>
<div class="table-wrap"><table><thead><tr><th>Record</th><th>Header offset in loader</th><th>Address-like value</th><th>Payload bytes</th><th>Control-like value</th></tr></thead><tbody>
<tr><td>0</td><td><code>0x0002</code></td><td><code>0xFF800000</code></td><td>4</td><td><code>0x0010</code></td></tr>
<tr><td>1</td><td><code>0x0010</code></td><td><code>0x00FF0000</code></td><td>66</td><td><code>0x0000</code></td></tr>
<tr><td>2</td><td><code>0x005C</code></td><td><code>0x00FF0100</code></td><td>7,922</td><td><code>0x0000</code></td></tr>
<tr><td>3</td><td><code>0x1F58</code></td><td><code>0x00FF1FF4</code></td><td>2,568</td><td><code>0x0000</code></td></tr>
<tr><td>4</td><td><code>0x296A</code></td><td><code>0x00FF2A00</code></td><td>10,030</td><td><code>0x0000</code></td></tr>
<tr><td>5</td><td><code>0x50A2</code></td><td><code>0x00FF5130</code></td><td>64</td><td><code>0x0000</code></td></tr>
<tr><td>6</td><td><code>0x50EC</code></td><td><code>0xFFA08000</code></td><td>10</td><td><code>0x0000</code></td></tr>
<tr><td>7</td><td><code>0x5100</code></td><td><code>0xFFA10000</code></td><td>12,024</td><td><code>0x0000</code></td></tr>
<tr><td>8</td><td><code>0x8002</code></td><td><code>0xFFA13FF0</code></td><td>10</td><td><code>0x8008</code></td></tr>
</tbody></table></div>
<p>Offsets in this table are relative to the extracted loader; add <code>0x18</code> for update-file offsets. The first candidate record begins at update-file offset <code>0x1A</code>.</p>
<p>Records 1–5 have address-like values in the <code>0x00FF....</code> range, while records 6–8 use <code>0xFFA0....</code> or <code>0xFFA1....</code>. Record 5's payload is 64 zero bytes. These observations do not establish actual load addresses or the purpose of that zero-filled block.</p>
<p><a href="../loader.bin" download>Extracted loader</a> · <a href="../lossless/sections/02-loader.bin" download>Original loader bytes</a></p>
<p>The string listing is an automatic scan; many short matches are coincidental machine-code bytes rather than meaningful text.</p>
{reference_section("LOADER-IMAGE.md", "Full loader analysis", references)}
{reference_section("RESET-MEMORY-FINDINGS.md", "Reset and SDRAM findings", references)}
{reference_section("PF10-MANUAL-FINDINGS.md", "PF10 processor manual findings", references)}
{reference_section("loader-disassembly.txt", "Exploratory Blackfin disassembly", references)}
{reference_section("loader-strings.txt", "Printable loader strings", references)}
</details>
<details class="section-detail" id="layout-2">
<summary>{section_swatch(2)}3. Main section header · 0x00802E–0x008054 · 38 bytes</summary>
<p><strong>Likely role:</strong> describes the compressed main image and provides values suitable for checking it.</p>
<ul><li><strong>Observed:</strong> <code>UKOR</code> starts the section; the bytes at <code>0x8038</code> are <code>BILZ1REV</code> (four-byte word reversal gives <code>ZLIBVER1</code>).</li>
<li>Fields at <code>0x8044</code>, <code>0x8048</code>, <code>0x804C</code> and <code>0x8050</code> match the compressed length (1,408,624), compressed CRC-32 (<code>0xBE074263</code>), decoded length (2,811,710) and decoded CRC-32 (<code>0x10AB0E01</code>), respectively. The candidate loader trace compares both CRC-like values.</li>
<li>The value at <code>0x8040</code> is <code>0x002CE014</code>; it matches the highest end-exclusive address-like value among candidate main-image records below <code>0x01000000</code>. Its actual meaning is unverified; several records have higher address-like values.</li>
<li><strong>Not established:</strong> the meaning of every other field or whether further device-side checks apply.</li></ul>
<p><a href="../lossless/sections/03-main-header.bin" download>Original main header</a></p>
</details>
<details class="section-detail" id="layout-3">
<summary>{section_swatch(3)}4. Main compressed image · 0x008054–0x15FEC4 · 1,408,624 bytes</summary>
<p><strong>Likely role:</strong> carries the main firmware program and associated data in a compressed form.</p>
<ul><li><strong>Observed:</strong> this is one complete zlib stream. It expands to 2,811,710 bytes, and both compressed and decoded CRC-32 values match the main header.</li>
<li>The decoded image fits 49 consecutive candidate records with a 10-byte header (address-like value, length and control-like value) followed by each payload. The records account for all decoded bytes; 40 payloads are 65,534 bytes. Actual address and control meanings are unverified.</li>
<li>The decoded data contains software version <code>3.0.44 Release</code>, a web-server version string and references to audio, networking, radio, menus and diagnostics. These strings do not prove which features are enabled on a particular model.</li>
<li>Exploratory Blackfin tracing links update commands and metadata to an apparent footer MD5 check and flash-related stages. The instruction addresses are candidate values; runtime behavior has not been verified.</li>
<li>Update-check code references an old HTTP endpoint and the names <code>Url</code>, <code>Versionnumber</code>, <code>Md5sum</code> and <code>Bytesize</code>. A separate execution path reports MD5 verification, flash erase, burn and verification states, with corresponding failure paths. The complete protocol and low-level flash operations remain unverified.</li>
<li>A size check calculates a hardware-dependent maximum. One candidate 2 MiB flash configuration yields <strong>1,900,544 bytes</strong>, less than this 2,393,476-byte update. The configuration and updater installed on a specific device are not established; see the updater trace below.</li>
<li><strong>Disassembled in full (19 December 2026):</strong> with each record placed at its address, all code (<code>0x3C</code>–<code>0x1EE9EC</code> and the on-chip code at <code>0xFFA08000</code>) was disassembled and annotated: 12,985 functions, 151 of them named, and the 3,875 strings the code uses. See <a href="#main-disassembly">Main program disassembly</a>.</li>
<li><strong>Not established:</strong> what most of the 12,985 functions do. Only the font, resource-lookup and MD5 code has been read.</li></ul>
<p><a href="../main.bin" download>Decoded main image</a> · <a href="../lossless/sections/04-main-compressed.zlib" download>Original compressed stream</a></p>
{reference_section("MAIN-IMAGE.md", "Detailed main-image findings", references)}
{reference_section("UPDATER-FINDINGS.md", "Updater trace and findings", references)}
{reference_section("updater-disassembly.txt", "Selected updater disassembly", references)}
</details>
<details class="section-detail" id="layout-4">
<summary>{section_swatch(4)}5. Resource section header · 0x15FEC4–0x15FEEA · 38 bytes</summary>
<p><strong>Likely role:</strong> identifies and checks the resource collection and describes the directory that follows.</p>
<ul><li><strong>Observed:</strong> begins with <code>UKOR</code>; <code>SERZ1REV</code> at <code>0x15FECE</code> corresponds to <code>ZRESVER1</code> when reversing each four-byte word.</li>
<li>The length at <code>0x15FED6</code> is 951,948 bytes and the CRC-32 at <code>0x15FEDA</code> is <code>0x342B02B5</code>; both match the range <code>[0x15FEDE, 0x24856A)</code>.</li>
<li>The next marker is <code>DNIR1REV</code> (word-reversed <code>RINDVER1</code>); the count at <code>0x15FEE6</code> is 137. Other header fields and device-side validation remain unverified.</li></ul>
<p><a href="../lossless/sections/05-resource-header.bin" download>Original resource header</a></p>
</details>
<details class="section-detail" id="layout-5">
<summary>{section_swatch(5)}6. Resource directory · 0x15FEEA–0x162796 · 10,412 bytes</summary>
<p><strong>Likely role:</strong> an index allowing resources to be found by name and decompressed.</p>
<ul><li><strong>Observed:</strong> 137 entries of 76 bytes each. An entry contains three little-endian 32-bit values—offset relative to <code>0x162796</code>, compressed size and decoded size—followed by a 64-byte name field.</li>
<li>Example: <code>ID_BITMAP_SMALL_PLAY</code> is entry 5 at <code>0x160066</code>. Its relative offset is <code>0x0D50</code>, giving source offset <code>0x1634E6</code>; it has 40 compressed bytes and 36 decoded bytes.</li>
<li><strong>Not established:</strong> all device-side rules for directory order, name lookup or edited entries.</li></ul>
<p><a href="../lossless/sections/06-resource-directory.bin" download>Original directory bytes</a> · <a href="resources/ID_BITMAP_SMALL_PLAY.bin" download>Example decoded resource</a></p>
</details>
<details class="section-detail" id="layout-6">
<summary>{section_swatch(6)}7. Resource data · 0x162796–0x24856A · 941,524 bytes</summary>
<p><strong>Likely role:</strong> stores individually compressed assets used by the firmware. Resource names suggest their purposes, but actual runtime use has not been traced.</p>
<ul><li><strong>Observed:</strong> 137 zlib streams, each checked against its directory size. The collection includes 105 bitmap-named resources, 18 font-related resources, 9 hardware-data resources, 3 certificate-named resources and 2 text resources.</li>
<li>The 18 font-related resources account for 600,900 compressed bytes; the 105 bitmap-named resources account for 3,361 compressed bytes. These counts exclude inter-stream padding and do not indicate runtime memory use.</li>
<li>Streams are followed by zero to three zero padding bytes so the next relative offset is four-byte aligned. The final stream has one padding byte. The original compressed blocks, including padding, are preserved separately from decoded files.</li>
<li><strong>Not established:</strong> the full internal formats, rendering or hardware use of every asset. Certificate-named resources may be sensitive; keep the extraction private.</li></ul>
<p><a href="../lossless/compressed-resources/">Original compressed resource blocks</a> · <a href="#resources">Browse decoded resources</a></p>
<details class="topic" id="resource-map">
<summary><h3>Resource data: detailed view</h3></summary>
<div class="resource-map">
<p>Zoomed view of the resource-data section. The coloured ranges show compressed stream positions relative to this section; tiny streams are at least one pixel wide and may overlap.</p>
<nav class="resource-scale" aria-label="Resource streams by original byte position">{"".join(scaled_markers)}</nav>
<div class="scale-labels"><code>0x{resource_start:06X}</code><code>0x{resource_end:06X}</code></div>
<ul class="resource-key" aria-label="Resource type legend">{category_legend}</ul>
<p>Each tile below represents one indexed resource in file order. Tiles are equal-sized, <strong>not to scale</strong>; use them to select small or overlapping streams in the byte-position view. Hover or focus for its name and offset, then select to open its resource card.</p>
<p class="resource-hint" id="resource-hint" aria-live="polite">Select a resource marker for details.</p>
<nav class="resource-markers" aria-label="All indexed resources in file order">{"".join(resource_markers)}</nav>
</div>
</details>
<details class="topic" id="languages">
<summary><h3>Languages and text</h3></summary>
<p>The <a href="resources/IDR_SOUNDBRIDGE_STRINGS.txt">interface text</a> contains 764 named messages with values for each of 11 language codes. It is UTF-8 with a BOM and CRLF line endings; some values continue across quoted lines. The text covers playback, browsing, network setup, updates and the web interface.</p>
<p><strong>Welcome-message example:</strong> <code>SR_WELCOME_MESSAGE</code> has the English value <q>Let the music play</q>. The phrase starts at byte offset <code>0x39</code> in the decoded text resource. That resource's compressed stream starts at update-file offset <code>0x22B466</code>; the decoded-text offset is not an offset into the compressed update.</p>
<div class="table-wrap"><table><thead><tr><th>Code</th><th>Language</th><th>Values differing from English</th></tr></thead><tbody>{language_rows}</tbody></table></div>
<p>The comparison joins continuation lines and compares stored text; it is not a translation-quality score. Identical values can be appropriate, and different values can be incomplete. Each language has three empty values, which may be intentional. Language availability on individual devices has not been verified.</p>
<p>Some messages contain placeholders such as <code>%s</code>, <code>%d</code> and <code>$product</code>. Preserve syntax, placeholders, encoding and line endings if editing for future experiments; changing an extracted text file does not rebuild the update.</p>
<p>The separate <a href="resources/IDR_DEMO_SCRIPT.txt">demo script</a> contains demo-mode settings and commands, including product designators; their presence does not establish firmware compatibility.</p>
{reference_section("LANGUAGES-AND-FONTS.md", "Full languages and fonts findings", references)}
</details>
<details class="topic" id="interface-strings">
<summary><h3 id="strings-heading">IDR_SOUNDBRIDGE_STRINGS: all messages</h3></summary>
<p>All {len(string_entries):,} message keys are listed below with their English values. Open an entry to see all 11 languages. Search checks keys and every language. Quoted continuation lines are joined; source escapes such as <code>\\n</code> and <code>\\"</code> remain literal because their runtime interpretation is not verified. See the <a href="resources/IDR_SOUNDBRIDGE_STRINGS.txt">original extracted text</a> for exact formatting and comments.</p>
<label for="strings-filter">Search message keys or any language</label><br><input id="strings-filter" type="search" placeholder="e.g. SR_WELCOME_MESSAGE, music, WLAN">
<div class="message-controls"><button type="button" id="strings-expand">Expand visible messages</button><button type="button" id="strings-collapse">Collapse messages</button></div>
<p id="strings-count" aria-live="polite">{len(string_entries):,} messages</p>
<div id="strings-list">{"".join(message_entries)}</div>
</details>
<details class="topic" id="demo-script">
<summary><h3 id="demo-heading">IDR_DEMO_SCRIPT: full script</h3></summary>
<p>All {len(demo_lines):,} lines of the decoded demo script, including comments and blank lines. Search filters individual lines, so related context may be hidden. The <a href="resources/IDR_DEMO_SCRIPT.txt">original extracted script</a> retains its original encoding and line endings.</p>
<label for="demo-filter">Search demo script lines</label><br><input id="demo-filter" type="search" placeholder="e.g. M500, bootSplash, volume">
<p id="demo-count" aria-live="polite">{len(demo_lines):,} lines</p>
<div class="demo-code"><code id="demo-lines">{"".join(demo_rows)}</code></div>
</details>
<details class="topic" id="font-resources">
<summary><h3>Font resources</h3></summary>
<p>Sixteen of the 18 font-related resources fit a candidate bitmap-glyph layout. The samples below interpret stored character ranges as Unicode and columns as monochrome pixels; recognizable letters and Japanese and Chinese characters support that interpretation. The two remaining resources have not been decoded. Colors, exact metrics and device rendering remain unverified.</p>
<div class="table-wrap"><table class="font-table"><thead><tr><th>Resource and sample glyphs (inferred)</th><th>Decoded size</th></tr></thead><tbody>{font_rows}</tbody></table></div>
<p><strong>How the firmware uses them (read from the code, 19 December 2026).</strong> At start-up the fonts are grouped into the families that the shell's <code>font</code> command numbers: 1 <code>FIXED_8</code>; 2 <code>ZURICH_16</code> with the kana, CJK and Greek and Cyrillic fonts behind it; 3 the same behind <code>ZURICH_32</code>; 10 <code>ZURICH_16</code> alone; 11 <code>ZURICH_LITE_16</code>; 12 <code>FIXED_16</code>; 14 <code>MS_SANS_SERIF_16</code>. A character comes from the first font in the family that covers it, otherwise an empty box is drawn. The menu language decides which Han font is tried first. <code>EXTENTS_ZURICH_32</code> and <code>HANFORD_LCD_BITMAP</code> are not drawn as fonts at all. See <a href="#ref-main-disassembly">the disassembly findings</a>, sections 1 and 2.</p>
<p>See <a href="#ref-languages-fonts">full languages and fonts findings</a>.</p>
</details>
</details>
<details class="section-detail" id="layout-7">
<summary>{section_swatch(7)}8. Footer · 0x24856A–0x248584 · 26 bytes</summary>
<p><strong>Likely role:</strong> stores a whole-file integrity value. How the device uses it has not been verified.</p>
<ul><li><strong>Observed:</strong> begins with <code>ROKU</code>, followed by 32-bit and 16-bit little-endian values of 16. The 16 bytes at <code>0x248574</code> match the MD5 digest of <code>[0x000000, 0x24856A)</code>.</li>
<li>An apparent updater path checks the same footer marker and compares a calculated MD5 against its 16 digest bytes; see <a href="#ref-updater">updater trace</a>. Actual device execution has not been verified.</li>
<li><strong>Not established:</strong> whether the device enforces this digest or also checks a separate signature or other data. MD5 and CRC checks are not proof of authenticity.</li></ul>
<p><a href="../lossless/sections/07-footer.bin" download>Original footer bytes</a></p>
</details>
<p>Embedded version strings identify the software as <strong>3.0.44 Release</strong> and the loader as <strong>3.0.44</strong>. The main image includes references to music formats, network protocols and a web interface. These are static findings, not proof of device compatibility.</p>
</details>
<details class="topic" id="integrity">
<summary><h2>Integrity and lossless extraction</h2></summary>
<p>All original bytes were preserved in 144 ordered segments and reconstructed byte-for-byte; the original and reconstruction have matching SHA-256 hashes. The main-image CRCs, resource-section CRC, 137 zlib checksums and footer MD5 also validate. CRC and MD5 checks do not prove authenticity or rule out device-side checks.</p>
<p>The reconstruction tool rejects edits: it does not yet rebuild modified resources. No edited firmware has been tested on hardware. See the <a href="../lossless/manifest.json">lossless segment manifest</a>.</p>
{reference_section("DETAILED-FINDINGS.md", "Full detailed firmware findings", references)}
</details>
<details class="topic" id="network">
<summary><h2>Network and Wi-Fi</h2></summary>
<p>References below are in the <strong>decoded main image</strong>; these offsets are not positions in the original update file. They show what strings are present, not what a particular device or wireless card can successfully use.</p>
<div class="table-wrap"><table><thead><tr><th>Topic</th><th>Evidence</th><th>Decoded main offset</th></tr></thead><tbody>
<tr><th>Wireless scanning</th><td>Wireless network scanning diagnostic</td><td><code>0x27166E</code></td></tr>
<tr><th>WPA software</th><td><code>wpa_supplicant v0.4.9</code></td><td><code>0x274EE2</code></td></tr>
<tr><th>Personal authentication</th><td><code>WPA2-PSK</code> and <code>WPA-PSK</code> names</td><td><code>0x274AA6</code>, <code>0x274AB2</code></td></tr>
<tr><th>Enterprise authentication</th><td>WPA/WPA2 802.1X/EAP names; user-interface support is not confirmed</td><td><code>0x274B4A</code>, <code>0x274B62</code></td></tr>
<tr><th>Encryption</th><td><code>CCMP (AES)</code>, TKIP and WEP names</td><td><code>0x27150E</code> and nearby</td></tr>
<tr><th>Handshake diagnostics</th><td>WPA four-way handshake failure message</td><td><code>0x2717DA</code></td></tr>
</tbody></table></div>
<p>WPA/WPA2-PSK are authentication mode names; TKIP and CCMP/AES are cipher names. WEP and TKIP are obsolete. The interface text also includes Wi-Fi setup, unsupported encryption, authentication failure and Ethernet-related wireless-disable messages. BGW200/BGW211 and other wireless hardware paths are referenced, but support varies by device and has not been tested.</p>
<p>These findings do not establish compatibility with a specific router, radio band, enterprise network or WPA3. Do not share a Wi-Fi password.</p>
{reference_section("NETWORK-AND-WIFI.md", "Full network and Wi-Fi findings", references)}
</details>
<details class="topic" id="further-findings">
<summary><h2>Second pass (17 December 2026)</h2></summary>
<p>The built-in web server decoded and checked against a real M2000, a correction to the main-program load address, how hidden shell commands are registered, five resources packed before the build, and the Wi-Fi firmware versions. Decoded web files are in <a href="../webpages/decoded/">webpages/decoded/</a>.</p>
{reference_section("Firmware_Further_Findings.md", "Full second-pass findings", references)}
</details>
<details class="topic" id="main-disassembly">
<summary><h2>Main program disassembly (19 December 2026)</h2></summary>
<p>The whole main program was disassembled and annotated. Every function has a header naming it where possible, with its callers. Every call names its target, and every string the code loads is shown beside it. The tables are in <a href="../disasm/">disasm/</a>: <a href="../disasm/functions.tsv">functions</a>, <a href="../disasm/strings.tsv">strings used by code</a> and <a href="../disasm/shell-commands.tsv">shell commands</a>. The full 45 MB listing is not stored; <code>annotate_main.py</code> makes it again.</p>
<p>Findings: how fonts are loaded, grouped and drawn; the remaining font header fields; how resources are looked up by name; and three "packed" resources that turn out to feed a protected routine rather than being fonts, a picture or microcode.</p>
{reference_section("MAIN-DISASSEMBLY.md", "Full disassembly findings", references)}
</details>
<details class="topic" id="resource-directory">
<summary><h2>Resource directory</h2></summary>
<p>All entries were decompressed and checked against their stated sizes and zlib checksums. Image orientation, bit order and display colors are inferred, not verified against a device. One bitmap-named resource has an unidentified format.</p>
<label for="filter">Filter by name or category (also recognises the welcome message)</label><br><input id="filter" type="search" placeholder="e.g. bitmap, font, play, BGW">
<p id="count">{len(resources)} resources</p>
<div class="grid" id="resources">{"".join(cards)}</div>
<p>Raw files are under <code>resources/</code>; SVG previews are under <code>images/</code>. The unchanged reconstruction has not been tested on hardware, and edited firmware rebuilding is not yet supported.</p>
</details>
<script>
const input = document.getElementById('filter');
const cards = [...document.querySelectorAll('.card')];
input.addEventListener('input', () => {{
  const term = input.value.toLowerCase().trim();
  let visible = 0;
  for (const card of cards) {{ card.hidden = !card.dataset.search.includes(term); if (!card.hidden) visible++; }}
  document.getElementById('count').textContent = `${{visible}} of ${{cards.length}} resources`;
}});
const hint = document.getElementById('resource-hint');
for (const marker of document.querySelectorAll('.resource-scale a, .resource-markers a')) {{
  for (const event of ['mouseenter', 'focus']) {{
    marker.addEventListener(event, () => {{ hint.textContent = marker.getAttribute('aria-label'); }});
  }}
}}
function revealTarget(hash, scroll) {{
  if (!hash.startsWith('#')) return;
  const target = document.getElementById(hash.slice(1));
  if (!target) return;
  const card = target.closest('.card');
  if (card && card.hidden) {{
    input.value = '';
    input.dispatchEvent(new Event('input'));
  }}
  const message = target.closest('.message-entry');
  if (message && message.hidden) {{
    stringsFilter.value = '';
    stringsFilter.dispatchEvent(new Event('input'));
  }}
  if (target.classList.contains('demo-line') && target.hidden) {{
    demoFilter.value = '';
    demoFilter.dispatchEvent(new Event('input'));
  }}
  for (let element = target; element; element = element.parentElement) {{
    if (element.tagName === 'DETAILS') element.open = true;
  }}
  if (scroll) target.scrollIntoView();
}}
document.addEventListener('click', event => {{
  const link = event.target.closest('a[href^="#"]');
  if (link) revealTarget(link.getAttribute('href'), false);
}});
window.addEventListener('hashchange', () => revealTarget(location.hash, true));
const stringsFilter = document.getElementById('strings-filter');
const messages = [...document.querySelectorAll('.message-entry')];
stringsFilter.addEventListener('input', () => {{
  const term = stringsFilter.value.toLowerCase().trim();
  let visible = 0;
  for (const message of messages) {{
    message.hidden = !message.textContent.toLowerCase().includes(term);
    if (!message.hidden) visible++;
  }}
  document.getElementById('strings-count').textContent = `${{visible}} of ${{messages.length}} messages`;
}});
document.getElementById('strings-expand').addEventListener('click', () => {{
  for (const message of messages) if (!message.hidden) message.open = true;
}});
document.getElementById('strings-collapse').addEventListener('click', () => {{
  for (const message of messages) message.open = false;
}});
const demoFilter = document.getElementById('demo-filter');
const demoLines = [...document.querySelectorAll('.demo-line')];
demoFilter.addEventListener('input', () => {{
  const term = demoFilter.value.toLowerCase().trim();
  let visible = 0;
  for (const line of demoLines) {{
    line.hidden = !line.textContent.toLowerCase().includes(term);
    if (!line.hidden) visible++;
  }}
  document.getElementById('demo-count').textContent = `${{visible}} of ${{demoLines.length}} lines`;
}});
const pageSearch = document.getElementById('page-search');
const searchResults = document.getElementById('page-search-results');
const searchCount = document.getElementById('page-search-count');
const searchList = document.getElementById('page-search-list');
let searchIndex;
function buildSearchIndex() {{
  const entries = [];
  function add(element, label, text) {{
    const content = text.replace(/\\s+/g, ' ').trim();
    entries.push({{id: element.id, label, content, folded: content.toLowerCase()}});
  }}
  for (const section of document.querySelectorAll('.section-detail, .topic, .reference')) {{
    if (['section-details', 'interface-strings', 'demo-script'].includes(section.id)) continue;
    const copy = section.cloneNode(true);
    for (const nested of copy.querySelectorAll('details, .card')) nested.remove();
    add(section, section.querySelector('summary').textContent.trim(), copy.textContent);
  }}
  for (const card of cards) add(card, `Resource: ${{card.querySelector('h3').textContent}}`, card.textContent);
  for (const message of messages) add(message, `Message: ${{message.querySelector('summary code').textContent}}`, message.textContent);
  for (const line of demoLines) add(line, `Demo line ${{line.dataset.line}}`, line.textContent);
  return entries;
}}
pageSearch.addEventListener('input', () => {{
  const term = pageSearch.value.toLowerCase().trim().replace(/\\s+/g, ' ');
  searchList.replaceChildren();
  searchResults.hidden = !term;
  if (!term) return;
  if (!searchIndex) searchIndex = buildSearchIndex();
  const matches = searchIndex.filter(entry => entry.folded.includes(term));
  searchCount.textContent = matches.length > 50
    ? `${{matches.length}} results; showing the first 50`
    : `${{matches.length}} result${{matches.length === 1 ? '' : 's'}}`;
  for (const entry of matches.slice(0, 50)) {{
    const item = document.createElement('li');
    const link = document.createElement('a');
    link.href = `#${{entry.id}}`;
    link.textContent = entry.label;
    const snippet = document.createElement('small');
    const position = entry.folded.indexOf(term);
    const start = Math.max(0, position - 45);
    const end = Math.min(entry.content.length, position + term.length + 75);
    snippet.textContent = (start ? '…' : '') + entry.content.slice(start, end) + (end < entry.content.length ? '…' : '');
    item.append(link, snippet);
    searchList.append(item);
  }}
}});
revealTarget(location.hash, true);
</script></main></body></html>
"""


def main():
    source = SOURCE.read_bytes()
    references = load_references()
    resources = read_resources(source)
    strings = next(item["content"] for item in resources if item["name"] == "IDR_SOUNDBRIDGE_STRINGS")
    demo = next(item["content"] for item in resources if item["name"] == "IDR_DEMO_SCRIPT")
    font_contents = {
        item["name"]: item["content"] for item in resources
        if item["category"] == "Font" and item["name"] not in (
            "ID_FONT_EXTENTS_ZURICH_32", "ID_FONT_HANFORD_LCD_BITMAP",
        )
    }
    if len(font_contents) != 16:
        raise ValueError("Unexpected number of candidate bitmap fonts")
    string_entries = parse_string_entries(strings)
    demo_script = demo.decode("utf-8-sig")
    os.umask(0o077)
    DEST.mkdir(mode=0o700)
    resource_dir = DEST / "resources"
    image_dir = DEST / "images"
    resource_dir.mkdir(mode=0o700)
    image_dir.mkdir(mode=0o700)
    for item in resources:
        name = item["name"]
        content = item.pop("content")
        extension = "txt" if name in ("IDR_SOUNDBRIDGE_STRINGS", "IDR_DEMO_SCRIPT") else "bin"
        if extension == "txt":
            content.decode("utf-8-sig")
        (resource_dir / f"{name}.{extension}").write_bytes(content)
        if item["category"] == "Bitmap":
            svg = bitmap_svg(content)
            if svg is not None:
                (image_dir / f"{name}.svg").write_text(svg, encoding="utf-8")
                item["preview"] = True
    previews = sum(item.get("preview", False) for item in resources)
    if previews != 104:
        raise ValueError(f"Unexpected number of bitmap previews: {previews}")
    (DEST / "index.html").write_text(
        make_page(resources, string_entries, demo_script, font_contents, references=references),
        encoding="utf-8",
    )
    (DEST / "manifest.json").write_text(json.dumps(resources, indent=2) + "\n", encoding="utf-8")
    print(f"Extracted {len(resources)} resources and generated {previews} previews in {DEST}")


if __name__ == "__main__":
    main()
