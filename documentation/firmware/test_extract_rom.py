import struct
import unittest
from html.parser import HTMLParser
from pathlib import PurePath

from extract_rom import (
    REFERENCE_IDS, SECTION_COLORS, bitmap_svg, font_glyph, load_references, make_page, parse_bitmap_font,
    parse_string_entries, render_reference_markdown,
)


LANGUAGES = ("eng", "ger", "spa", "fre", "que", "ita", "dut", "swe", "jpn", "cht", "chs")
REFERENCES = {name: "Reference <text>" for name in REFERENCE_IDS}


def sample_resource(first_english='eng "Hello"'):
    lines = []
    for index in range(764):
        lines.append(f"SR_TEST_{index}")
        for language in LANGUAGES:
            lines.append(first_english if index == 0 and language == "eng" else f'{language} ""')
    return ("\ufeff" + "\r\n".join(lines)).encode("utf-8")


class StringResourceTests(unittest.TestCase):
    def test_multiline_values_and_source_escapes_are_preserved(self):
        content = sample_resource('eng "Hello \\"world\\""\r\n " and more\\n"')
        entries = parse_string_entries(content)
        self.assertEqual(entries[0]["values"]["eng"], 'Hello \\"world\\" and more\\n')
        self.assertEqual(entries[0]["values"]["ger"], "")

    def test_duplicate_language_and_unknown_lines_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate language"):
            parse_string_entries(sample_resource('eng "one"\r\n eng "two"'))
        with self.assertRaisesRegex(ValueError, "Unrecognised"):
            parse_string_entries(sample_resource('eng "one"\r\n unexpected'))

    def test_message_and_demo_content_are_html_escaped(self):
        entries = parse_string_entries(sample_resource('eng "<img src=x>"'))
        page = make_page([], entries, 'text "<script>alert(1)</script>"\n\nend', references=REFERENCES)
        self.assertIn("&lt;img src=x&gt;", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn('class="demo-line" id="demo-line-2" data-line="2"></span>', page)
        self.assertIn('class="message-entry" id="message-SR_TEST_0"', page)
        self.assertIn('id="page-search"', page)

    def test_map_sections_are_collapsible_and_keep_link_targets(self):
        resource = {
            "index": 5, "name": "ID_BITMAP_SMALL_PLAY", "category": "Bitmap",
            "offset": 0x1634E6, "compressed_size": 40, "uncompressed_size": 36,
        }
        page = make_page([resource], parse_string_entries(sample_resource()), "", references=REFERENCES)

        class TopicParser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.details = []
                self.topics = {}
                self.parents = {}

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if tag == "details":
                    self.details.append(attrs.get("id"))
                    if attrs.get("class") == "topic":
                        self.topics[attrs["id"]] = "open" in attrs
                if "id" in attrs:
                    self.parents[attrs["id"]] = self.details[:]

            def handle_endtag(self, tag):
                if tag == "details":
                    self.details.pop()

        parser = TopicParser()
        parser.feed(page)
        self.assertEqual(set(parser.topics), {
            "resource-map", "section-details", "integrity", "network", "languages",
            "interface-strings", "demo-script", "font-resources", "resource-directory",
            "further-findings", "main-disassembly",
        })
        self.assertFalse(any(parser.topics.values()))
        self.assertIn("section-details", parser.parents["layout-5"])
        self.assertEqual(parser.parents["resource-map"], ["section-details", "layout-6", "resource-map"])
        for reference, parent in {
            "ref-update-header": "layout-0", "ref-loader-image": "layout-1",
            "ref-reset-memory": "layout-1",
            "ref-pf10-manual": "layout-1",
            "ref-loader-disassembly": "layout-1", "ref-loader-strings": "layout-1",
            "ref-main-image": "layout-3", "ref-updater": "layout-3",
            "ref-updater-disassembly": "layout-3", "ref-languages-fonts": "languages",
            "ref-detailed-findings": "integrity", "ref-network-wifi": "network",
            "ref-further-findings": "further-findings", "ref-main-disassembly": "main-disassembly",
        }.items():
            self.assertIn(parent, parser.parents[reference])
        self.assertNotIn('href="../UPDATER-FINDINGS.md"', page)
        self.assertNotIn('aria-label="Firmware section legend"', page)
        for color in SECTION_COLORS:
            self.assertEqual(page.count(f'class="swatch section-swatch" aria-hidden="true" style="background:{color}"'), 2)
        self.assertIn("137 names with offsets and compressed and decoded sizes.", page)
        self.assertIn("the initial record extends two bytes into the loader slice", page)
        self.assertIn("The first candidate record begins at update-file offset <code>0x1A</code>", page)
        for name in ("languages", "interface-strings", "demo-script", "font-resources"):
            self.assertEqual(parser.parents[name], ["section-details", "layout-6", name])
        for name in ("network", "integrity", "resource-directory"):
            self.assertEqual(parser.parents[name], [name])
        self.assertIn("resource-directory", parser.parents["resource-5"])

    def test_updater_workflow_shows_distinct_digest_paths(self):
        page = make_page([], [], "", references=REFERENCES)
        self.assertIn('aria-labelledby="upgrade-workflow-title"', page)
        self.assertIn("Calculate MD5 over the complete downloaded object", page)
        self.assertIn("calculate MD5 excluding the last 26 bytes", page)
        self.assertIn("this branch bypasses the local footer check", page)
        self.assertIn("appears to receive these in HTTP headers", page)
        self.assertIn("bulk erase of the selected ROM", page)
        self.assertIn("Do not flash based on this diagram", page)


class ReferenceTests(unittest.TestCase):
    def test_disassembly_headers_do_not_include_local_paths(self):
        references = load_references()
        for name in ("loader-disassembly.txt", "updater-disassembly.txt"):
            headers = [line.rsplit(":", 1)[0] for line in references[name].splitlines()
                       if line.endswith("file format binary")]
            self.assertTrue(headers, name)
            for header in headers:
                self.assertEqual(PurePath(header).name, header)
                self.assertNotIn("\\", header)

    def test_findings_render_with_internal_links_and_escaped_content(self):
        rendered = render_reference_markdown(
            "# Heading\n\n[Loader](LOADER-IMAGE.md) and [messages](rom-map/index.html#interface-strings).\n\n"
            "| Name | Value |\n| --- | --- |\n| `one` | **two** |\n\n"
            "- First\n  continued\n- <script>\n\n```text\n<x>\n```"
        )
        self.assertIn('href="#ref-loader-image"', rendered)
        self.assertIn('href="#interface-strings"', rendered)
        self.assertIn("<th>Name</th>", rendered)
        self.assertIn("<td><code>one</code></td>", rendered)
        self.assertIn("<strong>two</strong>", rendered)
        self.assertIn("<li>First continued</li>", rendered)
        self.assertIn("&lt;script&gt;", rendered)
        self.assertIn('<pre class="reference-code">&lt;x&gt;</pre>', rendered)
        self.assertNotIn("<script>", rendered)

    def test_invalid_fenced_code_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unclosed code block"):
            render_reference_markdown("```text\nunfinished")


class BitmapFontTests(unittest.TestCase):
    def test_fixed_width_glyphs_follow_character_range(self):
        header = bytearray(56)
        header[0:2] = bytes([2, 8])
        struct.pack_into("<II", header, 4, 65, 66)
        struct.pack_into("<I", header, 52, 1)
        font = parse_bitmap_font(bytes(header) + b"\x7e\x88\xfe\x92")
        self.assertEqual(font_glyph(font, 65), (2, 1, b"\x7e\x88"))
        self.assertEqual(font_glyph(font, 66), (2, 1, b"\xfe\x92"))
        with self.assertRaisesRegex(ValueError, "outside"):
            font_glyph(font, 64)

    def test_indexed_glyphs_use_cumulative_offsets_and_units(self):
        header = bytearray(56)
        header[1] = 16
        struct.pack_into("<II", header, 4, 65, 67)
        struct.pack_into("<H", header, 14, 3)
        struct.pack_into("<I", header, 52, 2)
        content = bytes(header) + struct.pack("<3H", 1, 1, 2) + b"abcdefgh"
        font = parse_bitmap_font(content)
        self.assertEqual(font_glyph(font, 65), (2, 2, b"abcd"))
        self.assertEqual(font_glyph(font, 66), (0, 2, b""))
        self.assertEqual(font_glyph(font, 67), (2, 2, b"efgh"))
        with self.assertRaisesRegex(ValueError, "does not match"):
            parse_bitmap_font(content[:-1])
        with self.assertRaisesRegex(ValueError, "not monotonic"):
            parse_bitmap_font(bytes(header) + struct.pack("<3H", 2, 1, 2) + b"abcdefgh")

    def test_bitmap_preview_ignores_padding_columns(self):
        svg = bitmap_svg(struct.pack("<HH", 1, 1) + b"\x80" + b"\xff" * 7)
        self.assertIn('viewBox="0 0 1 8"', svg)
        self.assertIn('d="M0 0h1v1h-1z"', svg)
        self.assertIsNone(bitmap_svg(struct.pack("<HH", 1, 1) + b"\x80"))


if __name__ == "__main__":
    unittest.main()
