"""Film-level captions: name, condition and retail price, drawn in the top band of the frame.

Pure module: no I/O, no timers, no ffmpeg calls. `layout` decides where each line goes and how big it is;
`drawtext_chain` turns those lines into ffmpeg drawtext filters.

Text widths are ESTIMATED, not measured: Pillow is not a dependency of this project, so each glyph is
taken as GLYPH_EM times the font size (a conservative average for DejaVu Sans Bold). The estimate is
used by both the fit step and the tests, so a line that passes here fits the frame as drawn.

SAFE_TOP and BAND_BOTTOM are named fractions of the frame height. They are set by estimate for the
phone-app overlay area and have NOT been checked against a live phone UI; verify at 375 px after merge.

Only the fields in ALLOWED_FIELDS are ever drawn. Any other caption field is refused by name.
"""

ALLOWED_FIELDS = ("retail_price", "name", "condition")

# (field, size scale vs. the base size) top to bottom: the retail price is the small heading line.
LINES = (("retail_price", 0.55), ("name", 1.0), ("condition", 0.7))

MAX_LINE_WIDTH_PX = 1080      # a caption line may not be wider than this
SIDE_MARGIN = 0.04            # horizontal margin, fraction of frame width
SAFE_TOP = 0.12               # captions start below this fraction of the height (estimate, see docstring)
BAND_BOTTOM = 0.30            # captions must end above this fraction of the height (estimate)
BASE_DIVISOR = 24             # base font size = frame height / this
MIN_SIZE = 24                 # never draw smaller than this many pixels
GLYPH_EM = 0.7                # estimated glyph advance as a fraction of font size
LINE_GAP = 8                  # pixels between lines
FADE_IN_S = 0.6
FADE_OUT_S = 0.8


class CaptionError(ValueError):
    pass


def clean_fields(raw):
    """Validate the film caption fields and return a cleaned dict. Raises CaptionError naming a refused field."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise CaptionError("caption must be an object")
    out = {}
    for key, value in raw.items():
        if key not in ALLOWED_FIELDS:
            raise CaptionError("caption field %r is not allowed (allowed: %s)" % (key, ", ".join(ALLOWED_FIELDS)))
        text = str(value if value is not None else "").strip()
        if text:
            out[key] = text[:80]
    return out


def text_width(text, size):
    """Estimated rendered width in pixels of `text` at font size `size`."""
    return len(text) * GLYPH_EM * size


def _fit(text, size, avail):
    """Largest size, at most `size` and at least MIN_SIZE, whose estimated width fits `avail`; None if none does."""
    s = size
    while s >= MIN_SIZE:
        if text_width(text, s) <= avail:
            return s
        s -= 1
    return None


def layout(fields, w, h, total_s):
    """Lines to draw for a film: a list of {field, text, size, y}; [] when there are no caption fields.

    Each line is shrunk until its estimated width fits the frame minus margins (and never wider than
    MAX_LINE_WIDTH_PX). Raises CaptionError if a line cannot fit even at MIN_SIZE, or the lines do not
    fit inside the top band.
    """
    fields = clean_fields(fields)
    if not fields:
        return []
    avail = min(MAX_LINE_WIDTH_PX, w - 2 * int(w * SIDE_MARGIN))
    base = max(MIN_SIZE, h // BASE_DIVISOR)
    band_top, band_bottom = int(h * SAFE_TOP), int(h * BAND_BOTTOM)
    out, y = [], band_top
    for field, scale in LINES:
        if field not in fields:
            continue
        text = fields[field]
        size = _fit(text, max(MIN_SIZE, int(base * scale)), avail)
        if size is None:
            raise CaptionError("caption field %r is too long to fit %d px even at %d px" % (field, avail, MIN_SIZE))
        line_h = int(size * 1.2)
        if y + line_h > band_bottom:
            raise CaptionError("caption field %r does not fit the top band of the frame" % field)
        out.append({"field": field, "text": text, "size": size, "y": y})
        y += line_h + LINE_GAP
    return out


def esc(text):
    """Escape a value for drawtext text=... inside a single-quoted filter value."""
    return (text.replace("\\", "\\\\").replace("'", "’").replace(":", "\\:").replace("%", "\\%")
            .replace(",", "\\,"))


def drawtext_chain(lines, h, total_s, font):
    """Comma-joined drawtext filters for `lines`: centred, dark outline, alpha fade in and out over the film."""
    border = max(2, h // 270)
    fade_out_at = max(0.0, total_s - FADE_OUT_S)
    alpha = "if(lt(t,%g),t/%g,if(gt(t,%.3f),(%.3f-t)/%g,1))" % (FADE_IN_S, FADE_IN_S, fade_out_at, total_s, FADE_OUT_S)
    return ",".join(
        "drawtext=fontfile='%s':text='%s':fontsize=%d:fontcolor=white:borderw=%d:bordercolor=black@0.85:"
        "x=(w-text_w)/2:y=%d:alpha='%s':enable='between(t,0,%.3f)'"
        % (font, esc(line["text"]), line["size"], border, line["y"], alpha, total_s)
        for line in lines)
