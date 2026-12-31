"""Closing card: the company logo and one line of text on the logo's own background colour.

Settings come from the environment, so the repo names no company:
  CUTFORGE_LOGO_PATH  path to the logo picture; unset or empty means no closing card
  CUTFORGE_LOGO_TEXT  the one line of text under the logo (optional)

The card is a still at the film's size, held CARD_HOLD_S seconds as the last shot. A logo file
that does not exist raises EndcardError naming that file, so the render stops with that message.
"""

import os

from PIL import Image, ImageDraw, ImageFont

FONT = os.environ.get("CUTFORGE_FONT") or "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
CARD_HOLD_S = 3.5
CARD_NAME = "endcard.png"
TEXT_MAX_FRACTION = 0.9     # the line may use 90 % of the card width
START_FONT_FRACTION = 0.06  # first try: text 6 % of the card height
LOGO_MAX_W = 0.6
LOGO_MAX_H = 0.5


class EndcardError(RuntimeError):
    pass


def settings_from_env():
    """Closing-card settings from the environment; an empty logo path means no card."""
    return {"logo_path": os.environ.get("CUTFORGE_LOGO_PATH") or "",
            "logo_text": os.environ.get("CUTFORGE_LOGO_TEXT") or ""}


def with_card(tl, card_path, settings):
    """Copy of timeline `tl` with the card appended as its last shot; `tl` itself when no logo is set."""
    if not settings.get("logo_path"):
        return tl
    shot = {"id": "endcard", "image": card_path, "duration_s": CARD_HOLD_S, "motion": "hold", "overlay": None}
    return dict(tl, shots=list(tl["shots"]) + [shot])


def _font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        try:
            return ImageFont.load_default(size=size)
        except TypeError:
            return ImageFont.load_default()


def fit_font(draw, text, max_width, start_size):
    """Largest font size, stepping down from start_size, whose `text` fits in max_width; returns (size, font)."""
    size = start_size
    while size > 8:
        font = _font(size)
        if draw.textlength(text, font=font) <= max_width:
            return size, font
        size -= max(1, size // 10)
    return 8, _font(8)


def _text_colour(bg):
    r, g, b = bg[:3]
    return (255, 255, 255) if 0.299 * r + 0.587 * g + 0.114 * b < 128 else (0, 0, 0)


def make_card(width, height, out_path, settings):
    """Draw the closing card at width x height into out_path (PNG); returns out_path.

    Raises EndcardError naming the logo file when it does not exist.
    """
    logo_path = settings.get("logo_path") or ""
    if not os.path.isfile(logo_path):
        raise EndcardError("closing card: logo file not found: %s" % (logo_path or "(none)"))
    logo = Image.open(logo_path).convert("RGBA")
    bg = logo.getpixel((0, 0))[:3]
    canvas = Image.new("RGB", (width, height), bg)

    scale = min(width * LOGO_MAX_W / logo.width, height * LOGO_MAX_H / logo.height)
    lw, lh = max(1, int(logo.width * scale)), max(1, int(logo.height * scale))
    pic = logo.resize((lw, lh), Image.LANCZOS)

    text = (settings.get("logo_text") or "").strip()
    draw = ImageDraw.Draw(canvas)
    gap, text_h, font, t_top, t_left = 0, 0, None, 0, 0
    if text:
        _, font = fit_font(draw, text, int(width * TEXT_MAX_FRACTION), max(8, int(height * START_FONT_FRACTION)))
        l, t, r, b = draw.textbbox((0, 0), text, font=font)
        gap = int(height * 0.04)
        text_h, t_top, t_left = b - t, t, l
        text_w = r - l
    block = lh + (gap + text_h if text else 0)
    y = (height - block) // 2
    canvas.paste(pic, ((width - lw) // 2, y), pic)
    if text:
        x = (width - text_w) // 2 - t_left
        draw.text((x, y + lh + gap - t_top), text, font=font, fill=_text_colour(bg))
    canvas.save(out_path, "PNG")
    return out_path
