"""Makes the web app's icons and splash screens (run it again after changing the design below):

    python make_icons.py

Writes into this folder: icon.svg, favicon.ico, favicon-32.png, apple-touch-icon.png, icon-192.png, icon-512.png, icon-maskable-512.png,
the iPhone / iPad launch screens (splash-*.png), manifest.webmanifest, and head-tags.html (the <link> tags that ui.html carries).
The picture: the SoundBridge's blue-green display, with a bouncing block equaliser, on a dark chassis."""
import json
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(os.path.dirname(HERE), 'fonts')
TEAL = (98, 242, 224)
CHASSIS_TOP, CHASSIS_BOT = (44, 46, 51), (19, 20, 22)
NAME = 'Roku Soundbridge Display'
SHORT = 'Roku Display'


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def chassis(S):
    g = Image.new('RGB', (1, S))
    for y in range(S):
        g.putpixel((0, y), lerp(CHASSIS_TOP, CHASSIS_BOT, y / max(1, S - 1)))
    return g.resize((S, S))


def draw_icon(S, kind='square', simple=False):
    """kind: 'square' (full bleed), 'rounded' (rounded corners, transparent outside), 'maskable' (full bleed, picture inside the safe zone)."""
    K = 4                                                             # draw large, then shrink: smooth edges
    N = S * K
    c = 0.74 if kind == 'maskable' else 1.0
    img = chassis(N).convert('RGBA')
    d = ImageDraw.Draw(img)
    cx = cy = N / 2
    # the display window
    lw, lh = 0.72 * N * c, (0.46 if simple else 0.42) * N * c
    ly = cy - 0.04 * N * c if not simple else cy
    box = (cx - lw / 2, ly - lh / 2, cx + lw / 2, ly + lh / 2)
    rad = 0.055 * N * c
    d.rounded_rectangle((box[0] - 0.02 * N * c, box[1] - 0.02 * N * c, box[2] + 0.02 * N * c, box[3] + 0.02 * N * c), rad * 1.3, fill=(58, 61, 67) if not simple else (40, 42, 47))
    d.rounded_rectangle(box, rad, fill=(0, 0, 0))
    # the equaliser, built from blocks
    bars = [0.38, 0.66, 0.92, 0.55, 0.8, 0.45, 0.7] if not simple else [0.45, 0.9, 0.62, 0.8]
    n = len(bars)
    pad = 0.09 * lw
    inner_w, inner_h = lw - 2 * pad, lh - 2 * 0.16 * lh
    gap = 0.2 * inner_w / n
    bw = (inner_w - gap * (n - 1)) / n
    seg = inner_h / 9.0
    glow = Image.new('RGBA', (N, N), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    layer = Image.new('RGBA', (N, N), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    x0 = box[0] + pad
    base = box[3] - 0.16 * lh
    for i, v in enumerate(bars):
        x = x0 + i * (bw + gap)
        k = max(1, int(round(v * 9)))
        for j in range(k):
            y1 = base - j * seg
            y0 = y1 - seg * 0.78
            ld.rectangle((x, y0, x + bw, y1), fill=TEAL + (255,))
            gd.rectangle((x, y0, x + bw, y1), fill=TEAL + (255,))
    glow = glow.filter(ImageFilter.GaussianBlur(0.02 * N * c))
    img = Image.alpha_composite(img, Image.eval(glow, lambda v: v))
    img = Image.alpha_composite(img, layer)
    d = ImageDraw.Draw(img)
    if not simple:                                                    # a lit LED and two keys under the display
        ky = box[3] + 0.10 * N * c
        d.ellipse((box[0] + 0.01 * N * c, ky - 0.014 * N * c, box[0] + 0.039 * N * c, ky + 0.014 * N * c), fill=TEAL + (255,))
        for i in range(2):
            kx = box[2] - (2 - i) * 0.13 * N * c
            d.rounded_rectangle((kx, ky - 0.018 * N * c, kx + 0.10 * N * c, ky + 0.018 * N * c), 0.018 * N * c, fill=(74, 77, 84))
    img = img.resize((S, S), Image.LANCZOS)
    if kind == 'rounded':
        m = Image.new('L', (S * K, S * K), 0)
        ImageDraw.Draw(m).rounded_rectangle((0, 0, S * K - 1, S * K - 1), int(0.22 * S * K), fill=255)
        m = m.resize((S, S), Image.LANCZOS)
        img.putalpha(ImageChops.multiply(img.getchannel('A'), m))
    return img


def font(name, px):
    return ImageFont.truetype(os.path.join(FONTS, name), px)


def splash(W, H):
    img = Image.new('RGB', (W, H), (14, 15, 17))
    # a soft glow behind the icon
    gl = Image.new('RGB', (W, H), (0, 0, 0))
    gd = ImageDraw.Draw(gl)
    r = int(min(W, H) * 0.34)
    gd.ellipse((W / 2 - r, H * 0.44 - r, W / 2 + r, H * 0.44 + r), fill=(10, 52, 48))
    gl = gl.filter(ImageFilter.GaussianBlur(min(W, H) * 0.16))
    img = ImageChops.add(img, gl)
    s = int(min(W, H) * 0.32)
    ic = draw_icon(s, 'rounded')
    img.paste(ic, ((W - s) // 2, int(H * 0.44 - s / 2)), ic)
    d = ImageDraw.Draw(img)
    f1 = font('ChakraPetch-SemiBold.ttf', int(min(W, H) * 0.052))
    f2 = font('ShareTechMono-Regular.ttf', int(min(W, H) * 0.034))
    y = int(H * 0.44 + s / 2 + min(W, H) * 0.07)
    d.text((W / 2, y), NAME, font=f1, fill=(226, 222, 214), anchor='mt')
    d.text((W / 2, y + int(min(W, H) * 0.085)), 'SoundBridge remote and display', font=f2, fill=TEAL, anchor='mt')
    return img


# (css width, css height, pixel ratio) of the iPhones and iPads that can add a web app to the home screen
DEVICES = [
    (320, 568, 2), (375, 667, 2), (414, 736, 3), (375, 812, 3), (414, 896, 2), (414, 896, 3), (360, 780, 3), (390, 844, 3), (428, 926, 3),
    (393, 852, 3), (430, 932, 3), (402, 874, 3), (440, 956, 3),
    (768, 1024, 2), (810, 1080, 2), (820, 1180, 2), (834, 1112, 2), (834, 1194, 2), (1024, 1366, 2),
]


def main():
    out = lambda n: os.path.join(HERE, n)
    big = draw_icon(1024, 'rounded')
    draw_icon(180, 'square').convert('RGB').save(out('apple-touch-icon.png'), optimize=True)
    draw_icon(192, 'rounded').save(out('icon-192.png'), optimize=True)
    draw_icon(512, 'rounded').save(out('icon-512.png'), optimize=True)
    draw_icon(512, 'maskable').convert('RGB').save(out('icon-maskable-512.png'), optimize=True)
    draw_icon(32, 'rounded', True).save(out('favicon-32.png'), optimize=True)
    ico = [draw_icon(s, 'rounded', True) for s in (16, 32, 48)]
    ico[2].save(out('favicon.ico'), format='ICO', sizes=[(16, 16), (32, 32), (48, 48)], append_images=[ico[0], ico[1]])
    big.resize((512, 512), Image.LANCZOS).save(out('icon-512-preview.png'), optimize=True)
    # an SVG for browsers that draw their tab icon from one: the same picture, as shapes
    bars = [0.38, 0.66, 0.92, 0.55, 0.8, 0.45, 0.7]
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2c2e33"/><stop offset="1" stop-color="#131416"/></linearGradient>',
           '<filter id="b"><feGaussianBlur stdDeviation="1.6"/></filter></defs><rect width="100" height="100" rx="22" fill="url(#g)"/>',
           '<rect x="12" y="25" width="76" height="46" rx="6" fill="#3a3d43"/><rect x="14" y="27" width="72" height="42" rx="5" fill="#000"/>']
    lw, pad = 72, 6.5
    inner_w = lw - 2 * pad
    gap = 0.2 * inner_w / 7
    bw = (inner_w - gap * 6) / 7
    seg = (42 - 2 * 6.7) / 9
    for i, v in enumerate(bars):
        x = 14 + pad + i * (bw + gap)
        for j in range(max(1, round(v * 9))):
            y1 = 69 - 6.7 - j * seg
            svg.append(f'<rect x="{x:.2f}" y="{y1 - seg * 0.78:.2f}" width="{bw:.2f}" height="{seg * 0.78:.2f}" fill="#62f2e0"/>')
    svg.append('<circle cx="15.5" cy="80" r="1.4" fill="#62f2e0"/><rect x="63" y="78.2" width="10" height="3.6" rx="1.8" fill="#4a4d54"/><rect x="76" y="78.2" width="10" height="3.6" rx="1.8" fill="#4a4d54"/></svg>')
    open(out('icon.svg'), 'w', encoding='utf-8').write(''.join(svg))
    tags = ['<link rel="icon" href="/pwa/icon.svg" type="image/svg+xml">', '<link rel="icon" href="/pwa/favicon-32.png" sizes="32x32" type="image/png">',
            '<link rel="shortcut icon" href="/favicon.ico">', '<link rel="apple-touch-icon" href="/pwa/apple-touch-icon.png">',
            '<link rel="manifest" href="/manifest.webmanifest">', '<meta name="theme-color" content="#161719">',
            '<meta name="apple-mobile-web-app-capable" content="yes">', '<meta name="mobile-web-app-capable" content="yes">',
            f'<meta name="apple-mobile-web-app-title" content="{SHORT}">', '<meta name="apple-mobile-web-app-status-bar-style" content="black">']
    for (w, h, r) in DEVICES:
        n = f'splash-{w * r}x{h * r}.png'
        splash(w * r, h * r).save(out(n), optimize=True)
        tags.append(f'<link rel="apple-touch-startup-image" href="/pwa/{n}" media="(device-width: {w}px) and (device-height: {h}px) and (-webkit-device-pixel-ratio: {r}) and (orientation: portrait)">')
    open(out('head-tags.html'), 'w', encoding='utf-8').write('\n'.join(tags) + '\n')
    manifest = {
        'name': NAME, 'short_name': SHORT, 'description': 'Remote control and screen designer for the Roku SoundBridge display',
        'start_url': '/', 'scope': '/', 'display': 'standalone', 'orientation': 'any', 'background_color': '#0e0f11', 'theme_color': '#161719',
        'icons': [{'src': '/pwa/icon-192.png', 'sizes': '192x192', 'type': 'image/png', 'purpose': 'any'},
                  {'src': '/pwa/icon-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'any'},
                  {'src': '/pwa/icon-maskable-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'},
                  {'src': '/pwa/icon.svg', 'sizes': 'any', 'type': 'image/svg+xml'}]}
    open(out('manifest.webmanifest'), 'w', encoding='utf-8').write(json.dumps(manifest, indent=2))
    print('done:', len(DEVICES), 'launch screens,', 'icons and manifest in', HERE)


if __name__ == '__main__':
    main()
