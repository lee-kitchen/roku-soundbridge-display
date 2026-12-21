#!/usr/bin/env python3
"""Render the firmware Markdown notes to themed, self-contained HTML for the
Firmware_How_It_Works.html master viewer.

Layout:
- Generated note pages go in  documentation/firmware/html/  (committed).
- The hand-built pages stay at the firmware root and are NOT touched:
  Firmware_How_It_Works.html, Firmware_Map.html, Firmware_Builder.html
  (and ../manuals/Roku-RCP-commands.html).
- The Connect guide renders beside its source in documentation/guides/ (a standalone
  deliverable), and disasm/shell-commands.tsv renders into html/ as a table.

Links are rewritten path-aware: every reference is resolved against the source
file's location and re-expressed relative to the output file, so .md->.html,
asset paths (../images/...) and cross-folder links all stay correct from the
subfolder. The .md files remain the source of truth; re-run after editing them.

Dependency: `pip install markdown` (build-time only).  Usage: python build_doc_html.py
"""
import os
import re
import sys
import html as _html

try:
    import markdown
except ImportError:
    sys.exit("This build needs the 'markdown' package:  python -m pip install markdown")

HERE = os.path.dirname(os.path.abspath(__file__))              # .../documentation/firmware
DOCS = os.path.dirname(HERE)                                   # .../documentation
OUT = os.path.join(HERE, "html")                              # generated notes land here
BLUEPRINT = os.path.join(HERE, "Firmware_How_It_Works.html")
HUB = os.path.join(DOCS, "index.html")                        # top-level documentation home
MANUALS = os.path.join(DOCS, "manuals")

# Hand-built pages that are never generated or deleted by this script.
HANDBUILT = {"Firmware_How_It_Works.html", "Firmware_Map.html", "Firmware_Builder.html",
             "Firmware_Emulator.html"}

CSS = """
:root{--bg:#14161a;--panel:#1c1f25;--panel2:#22262e;--line:#2c313a;--text:#e6e8ec;
 --muted:#9aa3b2;--accent:#62f2e0;--accent2:#ffcf6b;color-scheme:dark}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--text);
 font:15px/1.62 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--accent)}
.topbar{position:sticky;top:0;z-index:5;background:rgba(20,22,26,.92);
 backdrop-filter:blur(6px);border-bottom:1px solid var(--line);
 padding:10px 22px;font-size:13px;display:flex;gap:16px;align-items:center}
.topbar a{text-decoration:none;color:var(--muted)}
.topbar a:hover{color:var(--text)}
.topbar .sep{color:#434a55}
main{max-width:1500px;margin:0 auto;padding:30px 26px 96px}
h1{font-size:29px;line-height:1.2;margin:.1em 0 .5em}
h2{font-size:21px;margin:1.9em 0 .5em;padding-top:.4em;border-top:1px solid var(--line)}
h3{font-size:16px;margin:1.5em 0 .4em}
h4{font-size:14px;margin:1.2em 0 .3em;color:var(--muted)}
p,li{max-width:115ch}
li{margin:4px 0}
strong,b{color:#fff}
code{font-family:ui-monospace,Consolas,"Cascadia Mono",monospace;font-size:.9em;
 background:var(--panel);border:1px solid var(--line);border-radius:5px;padding:.06em .36em}
pre{background:var(--panel);border:1px solid var(--line);border-radius:10px;
 padding:14px 16px;overflow:auto}
pre code{background:none;border:0;padding:0}
blockquote{border-left:3px solid var(--accent);margin:14px 0;padding:6px 16px;
 color:var(--muted);background:var(--panel);border-radius:0 8px 8px 0}
table{border-collapse:collapse;width:100%;margin:14px 0;font-size:13.8px;
 display:block;overflow-x:auto}
th,td{text-align:left;padding:7px 11px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.3px;white-space:nowrap}
hr{border:0;border-top:1px solid var(--line);margin:30px 0}
img{max-width:100%;border-radius:8px}
"""

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{css}</style>
</head>
<body>
<div class="topbar"><a href="{back}">&larr; {backlabel}</a><span class="sep">/</span><span>{crumb}</span></div>
<main>
{body}
</main>
</body>
</html>
"""

# Map of absolute source path -> absolute output path, for every file we convert.
def build_convert_map():
    m = {}
    for name in sorted(os.listdir(HERE)):
        if name.endswith('.md'):
            m[os.path.join(HERE, name)] = os.path.join(OUT, name[:-3] + '.html')
    connect = os.path.join(DOCS, 'guides', 'Connect-Roku-SoundBridge-to-LMS.md')
    if os.path.exists(connect):
        m[connect] = os.path.join(DOCS, 'guides', 'Connect-Roku-SoundBridge-to-LMS.html')
    models = os.path.join(MANUALS, 'Models_Comparison.md')
    if os.path.exists(models):
        m[models] = os.path.join(MANUALS, 'Models_Comparison.html')
    irman = os.path.join(MANUALS, 'Roku-IRMAN-commands.md')
    if os.path.exists(irman):
        m[irman] = os.path.join(MANUALS, 'Roku-IRMAN-commands.html')
    tsv = os.path.join(HERE, 'disasm', 'shell-commands.tsv')
    if os.path.exists(tsv):
        m[tsv] = os.path.join(OUT, 'shell-commands.html')
    return m


CMAP = build_convert_map()
LINK = re.compile(r'(href|src)="([^"]+)"')


def resolve_link(target, src_dir, out_dir):
    """Re-express one link, found in a page rendered from src_dir and written to
    out_dir, so it stays correct. Converted docs point at their html/ output;
    everything else (assets, hand-built pages) stays where it is."""
    if re.match(r'(https?:|mailto:|//)', target) or target.startswith('#'):
        return target
    path, _, frag = target.partition('#')
    anchor = ('#' + frag) if frag else ''
    abs_t = os.path.normpath(os.path.join(src_dir, path))
    dest = CMAP.get(abs_t)
    if dest is None:
        if abs_t.endswith('.md'):          # non-converted doc with a sibling .html (manuals, etc.)
            dest = abs_t[:-3] + '.html'
        else:                               # asset, or a link already pointing at .html
            dest = abs_t
    rel = os.path.relpath(dest, out_dir).replace('\\', '/')
    return rel + anchor


def rewrite(body, src_dir, out_dir):
    return LINK.sub(lambda m: f'{m.group(1)}="{resolve_link(m.group(2), src_dir, out_dir)}"', body)


def first_title(md_text, fallback):
    for line in md_text.splitlines():
        if line.startswith('# '):
            return line[2:].strip()
    return fallback


def write_page(out_path, title, body):
    out_dir = os.path.dirname(out_path)
    os.makedirs(out_dir, exist_ok=True)
    # Firmware notes (in html/) go back to the firmware blueprint; top-level docs
    # (the Connect guide, the model comparison) go back to the documentation home.
    if os.path.normpath(out_dir) == os.path.normpath(OUT):
        target, backlabel = BLUEPRINT, "Firmware blueprint"
    else:
        target, backlabel = HUB, "Documentation home"
    back = os.path.relpath(target, out_dir).replace('\\', '/')
    page = PAGE.format(title=_html.escape(title), css=CSS, body=body, backlabel=backlabel,
                       back=back, crumb=_html.escape(os.path.basename(out_path)))
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(page)


def convert_md(src_path, out_path):
    with open(src_path, encoding='utf-8') as f:
        text = f.read()
    title = first_title(text, os.path.basename(src_path))
    body = markdown.markdown(
        text,
        extensions=['tables', 'fenced_code', 'sane_lists', 'toc', 'attr_list'],
        output_format='html5',
    )
    body = rewrite(body, os.path.dirname(src_path), os.path.dirname(out_path))
    write_page(out_path, title, body)


def convert_tsv(src_path, out_path, title):
    with open(src_path, encoding='utf-8') as f:
        rows = [ln.rstrip('\n').split('\t') for ln in f if ln.strip()]
    head, *data = rows
    cells = lambda cs, tag: ''.join(f'<{tag}>{_html.escape(c)}</{tag}>' for c in cs)
    thead = '<tr>' + cells(head, 'th') + '</tr>'
    tbody = '\n'.join('<tr>' + cells(r, 'td') + '</tr>' for r in data)
    body = (f'<h1>{_html.escape(title)}</h1>\n'
            f'<p>{len(data)} rows, rendered from <code>{os.path.basename(src_path)}</code>.</p>\n'
            f'<table><thead>{thead}</thead><tbody>\n{tbody}\n</tbody></table>')
    write_page(out_path, title, body)


def main():
    os.makedirs(OUT, exist_ok=True)
    written = []
    for src, dest in CMAP.items():
        if src.endswith('.md'):
            convert_md(src, dest)
        elif src.endswith('.tsv'):
            convert_tsv(src, dest, 'SoundBridge shell commands')
        written.append(dest)
    print(f'Wrote {len(written)} HTML file(s):')
    for p in sorted(written):
        print('  ' + os.path.relpath(p, DOCS).replace('\\', '/'))


if __name__ == '__main__':
    main()
