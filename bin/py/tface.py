"""The typeface of a text screen (trains, flights...): a custom typeface, size and bold, or one of the Roku's built-in fonts, with
helpers to measure text, fit it to a width and make the text widgets that engine.invoke_custom_pass draws."""
import fonts
from util import FONT_H


class Face:
    def __init__(self, cfg):
        face, px, bold, font = str(cfg.get('face') or ''), int(cfg.get('px') or 14), bool(cfg.get('bold')), int(cfg.get('font') or 2)
        if face and not fonts.font_text(face, px, bold, '0', 32):
            face = ''                                                # a typeface that can't be used: fall back to the Roku font
        if font not in FONT_H:
            font = 2
        self.face, self.px, self.bold, self.font = face, px, bold, font
        lh = fonts.font_text(face, px, bold, '0', 32)['h'] if face else FONT_H[font]
        self.lh = max(1, min(32, int(lh)))
        self.key = f'{face}|{px}|{bold}|{font}'

    def fix(self, t):                                                 # the built-in fonts have no pound or degree sign
        t = str(t)
        return t if self.face else t.replace(chr(163), 'GBP').replace(chr(176), 'o')

    def w(self, t):
        if self.face:
            r = fonts.font_text(self.face, self.px, self.bold, t, 32)
            return int(r['w']) if r else 0
        return fonts.text_w(t, self.font)

    def fit(self, t, width):
        t = self.fix(t)
        while len(t) > 1 and self.w(t) > width:
            t = t[:-1]
        return t

    def widget(self, wid, x, y, w, text, align='left', scroll=False, speed=30, direction='left'):
        return {'id': wid, 'type': 'text', 'x': int(x), 'y': int(y), 'w': max(1, int(w)), 'h': self.lh, 'font': self.font, 'align': align, 'text': text,
                'fmt': '', 'entity': '', 'icon': '', 'size': 16, 'attach': True, 'face': self.face, 'px': self.px, 'bold': self.bold, 'scroll': scroll,
                'dir': direction, 'speed': int(speed), 'enabled': True}
