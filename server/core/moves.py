"""Shot moves between two chosen frames.

A frame is (cx, cy, w) in pixels of the original picture: centre x, centre y and width. The height
follows from the video shape: h = w * video_h / video_w. A move runs from frame A to frame B,
eased, and never leaves the picture: a box that crosses an edge is shifted by the smallest amount
that puts it inside (same width), and the shift is reported as a note (step, dx, dy).

Step p of n uses q = p/n and the eased value e = 0.6*(3q^2 - 2q^3) + 0.4*q. Its slope is largest at
q = 0.5, where it is 1.3, so a pan of D pixels moves the centre by at most 1.3*D/n between
neighbouring steps. Clamping is continuous, so it adds no jump.

Frames are drawn with Pillow's transform (EXTENT, bicubic), which samples part-pixel boxes smoothly.
"""

import os

from PIL import Image, ImageOps

EPS = 1e-6


def ease(q):
    return 0.6 * (3 * q * q - 2 * q * q * q) + 0.4 * q


def frame_height(w, video_w, video_h):
    return w * video_h / float(video_w)


def picture_size(path):
    """(width, height) of the picture as it is drawn (EXIF rotation applied)."""
    with Image.open(path) as im:
        w, h = im.size
        if im.getexif().get(274) in (5, 6, 7, 8):
            w, h = h, w
    return w, h


def validate_frame(pic_w, pic_h, video_w, video_h, frame, label="frame"):
    """Raise ValueError naming `label` if the frame cannot fit in the picture at all."""
    try:
        cx, cy, w = (float(v) for v in frame)
    except (TypeError, ValueError):
        raise ValueError("%s must be three numbers: centre x, centre y, width" % label)
    if not w > 0:
        raise ValueError("%s: width must be more than 0" % label)
    if w > pic_w + EPS:
        raise ValueError("%s: width %g is wider than the picture (%d)" % (label, w, pic_w))
    h = frame_height(w, video_w, video_h)
    if h > pic_h + EPS:
        raise ValueError("%s: height %g is taller than the picture (%d)" % (label, h, pic_h))
    return cx, cy, w


def _inside(x0, y0, x1, y1, pic_w, pic_h):
    dx = -x0 if x0 < 0 else (pic_w - x1 if x1 > pic_w else 0.0)
    dy = -y0 if y0 < 0 else (pic_h - y1 if y1 > pic_h else 0.0)
    return dx, dy


def eased_boxes(pic_w, pic_h, video_w, video_h, n, a, b):
    """n+1 boxes (x0, y0, x1, y1) from frame a to frame b, plus clamp notes [(step, dx, dy)]."""
    if n < 1:
        raise ValueError("n must be at least 1")
    ax, ay, aw = validate_frame(pic_w, pic_h, video_w, video_h, a, "frame A")
    bx, by, bw = validate_frame(pic_w, pic_h, video_w, video_h, b, "frame B")
    boxes, notes = [], []
    for p in range(n + 1):
        e = ease(p / float(n))
        cx, cy, w = ax + (bx - ax) * e, ay + (by - ay) * e, aw + (bw - aw) * e
        h = frame_height(w, video_w, video_h)
        x0, y0, x1, y1 = cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0
        dx, dy = _inside(x0, y0, x1, y1, pic_w, pic_h)
        if dx or dy:
            notes.append((p, dx, dy))
            x0, x1, y0, y1 = x0 + dx, x1 + dx, y0 + dy, y1 + dy
        boxes.append((x0, y0, x1, y1))
    return boxes, notes


def render_move(picture_path, out_dir, count, video_w, video_h, a, b):
    """Write `count` frames (00000.png ...) of the move, first = A, last = B. Returns the clamp notes."""
    os.makedirs(out_dir, exist_ok=True)
    with Image.open(picture_path) as raw:
        img = ImageOps.exif_transpose(raw).convert("RGB")
    boxes, notes = eased_boxes(img.size[0], img.size[1], video_w, video_h, max(1, count - 1), a, b)
    for i, box in enumerate(boxes[:count]):
        frame = img.transform((video_w, video_h), Image.EXTENT, box, Image.BICUBIC)
        frame.save(os.path.join(out_dir, "%05d.png" % i))
    return notes
