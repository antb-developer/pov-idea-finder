"""Post images in the final shift.your.pov brand (black, amber, white), 1080x1350.

Two formats, both from the owner's brand kit:
  slides  3 slides: hook (white) -> shift line (amber) -> exact quote + credit
  single  "Most people think ..." (grey) -> SHIFT YOUR POV divider -> shift line (white)

In any text, {words in braces} are drawn in amber. Drawn at 2x and scaled down for smooth edges.
"""

import io
from functools import cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ASSETS = Path(__file__).resolve().parents[1] / "assets"
K = (0x0E, 0x0E, 0x10)
A = (0xF2, 0xB3, 0x00)
W = (0xFF, 0xFF, 0xFF)
G = (0xAA, 0xAA, 0xB0)
LN = (0x3A, 0x3A, 0x40)
WD, H, SS = 1080, 1350, 2
L = 110  # side margin
MW = WD - 2 * L


@cache
def font(size: int, weight: str = "ExtraBold") -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(ASSETS / "fonts" / f"InterDisplay-{weight}.otf"), size * SS)


@cache
def _icon_source() -> Image.Image:
    # The arrow-and-dot mark, cut from the final logo (same crop as the brand kit scripts).
    return Image.open(ASSETS / "logo.png").convert("RGBA").crop((250, 165, 795, 675))


def _icon(img: Image.Image, x: float, y: float, size: int) -> None:
    ic = _icon_source().resize((size * SS, int(size * SS * 510 / 545)), Image.LANCZOS)
    img.alpha_composite(ic, (int(x * SS), int(y * SS)))


def _w(d: ImageDraw.ImageDraw, text: str, f) -> float:
    return d.textlength(text, font=f) / SS


def _words(text: str, base) -> list[list[tuple[str, tuple]]]:
    """Split into words; each word is a list of (piece, colour). {...} may span several words."""
    accent, words = False, []
    for raw in text.split():
        pieces, cur = [], ""
        for ch in raw:
            if ch in "{}":
                if cur:
                    pieces.append((cur, A if accent else base))
                cur, accent = "", ch == "{"
            else:
                cur += ch
        if cur:
            pieces.append((cur, A if accent else base))
        if pieces:
            words.append(pieces)
    return words


def _lines(d, text: str, f, base, max_width: float = MW):
    space = _w(d, " ", f)
    lines, width = [[]], 0.0
    for word in _words(text, base):
        ww = sum(_w(d, t, f) for t, _ in word)
        if lines[-1] and width + space + ww > max_width:
            lines.append([])
            width = 0.0
        width += (space if lines[-1] else 0) + ww
        lines[-1].append(word)
    return lines


def _draw_lines(d, lines, f, y: float, size: int, lh: float) -> float:
    space = _w(d, " ", f)
    for line in lines:
        x = L
        for word in line:
            for t, colour in word:
                d.text((x * SS, y * SS), t, font=f, fill=colour, anchor="ls")
                x += _w(d, t, f)
            x += space
        y += size * lh
    return y


def _fit(d, text: str, base, size: int, weight: str, max_lines: int, min_size: int = 56):
    """Largest size (down to min_size) at which the text fits in max_lines."""
    while True:
        f = font(size, weight)
        lines = _lines(d, text, f, base)
        if len(lines) <= max_lines or size <= min_size:
            return f, lines, size
        size -= 4


def _canvas():
    img = Image.new("RGBA", (WD * SS, H * SS), K + (255,))
    return img, ImageDraw.Draw(img)


def _footer(img, d) -> None:
    """Icon + shift.your.pov wordmark, bottom centre."""
    f = font(40, "Bold")
    a, b = "shift.your.", "pov"
    wa, wb, isz, gap = _w(d, a, f), _w(d, b, f), 64, 18
    x, y = (WD - (isz + gap + wa + wb)) / 2, 1258
    _icon(img, x, y - isz * 0.8, isz)
    x += isz + gap
    d.text((x * SS, y * SS), a, font=f, fill=(200, 200, 205), anchor="ls")
    d.text(((x + wa) * SS, y * SS), b, font=f, fill=A, anchor="ls")


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.resize((WD, H), Image.LANCZOS).convert("RGB").save(buf, "PNG")
    return buf.getvalue()


def _big(text: str, colour, size: int) -> bytes:
    img, d = _canvas()
    f, lines, size = _fit(d, text, colour, size, "ExtraBold", max_lines=5)
    lh = 1.15
    _draw_lines(d, lines, f, (H - len(lines) * size * lh) / 2 + size * 0.85, size, lh)
    _footer(img, d)
    return _png(img)


def _quote(quote: str, speaker: str, role: str | None) -> bytes:
    img, d = _canvas()
    text = "“" + quote.strip().strip('“”"') + "”"
    f, lines, size = _fit(d, text, W, 64, "Bold", max_lines=7, min_size=44)
    lh = 1.25
    credit_f, role_f = font(36, "Bold"), font(32, "MediumItalic")
    total = len(lines) * size * lh + 70 + (46 if role else 0)
    y = _draw_lines(d, lines, f, (H - total) / 2 + size * 0.85, size, lh) + 40
    d.text((L * SS, y * SS), f"— {speaker}", font=credit_f, fill=A, anchor="ls")
    if role:
        d.text((L * SS, (y + 48) * SS), role, font=role_f, fill=G, anchor="ls")
    _footer(img, d)
    return _png(img)


def render_slides(hook: str, shift_line: str, quote: str, speaker: str, role: str | None = None) -> list[bytes]:
    """The locked 3-slide carousel. The shift line is amber by default unless it marks its own accents."""
    shift = shift_line if "{" in shift_line else "{" + shift_line + "}"
    return [_big(hook, W, 104), _big(shift, W, 100), _quote(quote, speaker, role)]


def render_single(most_people: str, shift_line: str) -> list[bytes]:
    """One image: belief -> SHIFT YOUR POV divider -> shifted line."""
    img, d = _canvas()
    belief = f"Most people think {most_people.strip().rstrip('.')}."
    fb, lb, sb = _fit(d, belief, G, 56, "Bold", max_lines=4, min_size=44)
    fs, ls, ss = _fit(d, shift_line, W, 68, "ExtraBold", max_lines=5, min_size=48)
    gap = 90
    hb, hs = len(lb) * sb * 1.25, len(ls) * ss * 1.2
    top = (H - 60 - (hb + gap * 2 + hs)) / 2  # 60: room for the footer
    _draw_lines(d, lb, fb, top + sb * 0.85, sb, 1.25)
    y = top + hb + gap
    # divider: line, icon, SHIFT YOUR POV, line
    label, fl = "SHIFT YOUR POV", font(30, "ExtraBold")
    lw = _w(d, label, fl) + 62
    x0 = (WD - lw) / 2
    d.rectangle([L * SS, (y - 1) * SS, (x0 - 24) * SS, (y + 1) * SS], fill=LN)
    d.rectangle([(x0 + lw + 24) * SS, (y - 1) * SS, (WD - L) * SS, (y + 1) * SS], fill=LN)
    _icon(img, x0, y - 22, 46)
    d.text(((x0 + 62) * SS, (y + 11) * SS), label, font=fl, fill=A, anchor="ls")
    _draw_lines(d, ls, fs, y + gap + ss * 0.85, ss, 1.2)
    _footer(img, d)
    return [_png(img)]
