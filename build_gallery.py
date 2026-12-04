#!/usr/bin/env python3
"""Rebuild the photo grid on photography.html from the files in img/snaps/.

After adding or deleting a photo in img/snaps/, run python build_gallery.py
to update the page.

What it does:
  1. Shrinks any photo whose long side is over 1600 px to 1400 px (same size as
     the existing ones), applies the phone's rotation and drops EXIF/GPS data.
  2. Reads each photo's real width and height.
  3. Orders the photos so the three columns (and the two-column phone/tablet
     layout) end at nearly the same height.
  4. Writes the <li> entries between the GALLERY markers in photography.html.

Existing captions, thumbnail labels and alt text in photography.html are kept.
A new photo gets its caption from its file name (flow-state.jpg -> "Flow state").
Edit that photo's <li> in photography.html to customize its text.
"""
import html
import random
import re
import sys
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
SNAPS = ROOT / "img" / "snaps"
PAGE = ROOT / "photography.html"
START, END = "<!-- GALLERY:START -->", "<!-- GALLERY:END -->"
EXTS = {".jpg", ".jpeg", ".png", ".webp"}
SHRINK_ABOVE, SHRINK_TO = 1600, 1400


def prepare(path):
    """Shrink and un-rotate in place if needed; return (width, height)."""
    with Image.open(path) as im:
        w, h = ImageOps.exif_transpose(im).size
        if max(w, h) > SHRINK_ABOVE:
            im = ImageOps.exif_transpose(im)
            im.thumbnail((SHRINK_TO, SHRINK_TO), Image.LANCZOS)
            params = {}
            if path.suffix.lower() in {".jpg", ".jpeg"}:
                im = im.convert("RGB")
                params = {"quality": 85, "optimize": True, "progressive": True}
            im.save(path, **params)
            w, h = im.size
            print(f"shrunk {path.name} to {w}x{h}")
    return w, h


def existing_meta():
    """Captions, alt text and thumbnail labels, keyed by file name."""
    meta = {}
    text = PAGE.read_text(encoding="utf-8")
    for m in re.finditer(
        r'<li><a href="img/snaps/([^"]+)" data-cap="([^"]*)"><img [^>]*?alt="([^"]*)"[^>]*>'
        r'(?:\s*<span>([^<]*)</span>)?', text
    ):
        name, caption, alt, label = m.groups()
        meta[html.unescape(name)] = tuple(map(html.unescape, (caption, alt, caption if label is None else label)))
    return meta


def default_caption(name):
    s = Path(name).stem.replace("-", " ").replace("_", " ").strip()
    return s[:1].upper() + s[1:]


def column_heights(heights, n, gap):
    """Mimic CSS column balancing: smallest column height that fits the photos
    in order (photos never split), then the heights the columns actually get."""
    lo, hi = max(heights), sum(heights) + gap * len(heights)
    for _ in range(40):
        mid = (lo + hi) / 2
        cols, cur = 1, 0.0
        for h in heights:
            if cur and cur + h + gap > mid:
                cols, cur = cols + 1, 0.0
            cur += h + gap
        lo, hi = (mid, hi) if cols > n else (lo, mid)
    cols, cur, out = 1, 0.0, []
    for h in heights:
        if cur and cur + h + gap > hi + 1e-9:
            out.append(cur)
            cur = 0.0
        cur += h + gap
    out.append(cur)
    out += [0.0] * (n - len(out))
    return out[:n]


def spread(order, aspects):
    """Worst gap between the tallest and shortest column, over 3 and 2 columns."""
    hs = [aspects[i] for i in order]
    s3 = column_heights(hs, 3, 0.05)
    s2 = column_heights(hs, 2, 0.03)
    return (max(s3) - min(s3)) * 1.0 + (max(s2) - min(s2)) * 0.5


def arrange(names, aspects):
    """Search for an order whose columns end level (deterministic)."""
    idx = list(range(len(names)))
    if len(idx) < 4:
        return idx
    rng = random.Random(2027)
    best, best_s = idx[:], spread(idx, aspects)
    cur, cur_s = best[:], best_s
    for step in range(60000):
        i, j = rng.sample(idx, 2)
        cand = cur[:]
        cand[i], cand[j] = cand[j], cand[i]
        s = spread(cand, aspects)
        if s <= cur_s or rng.random() < 0.002:
            cur, cur_s = cand, s
            if s < best_s:
                best, best_s = cand[:], s
        if best_s < 0.01:
            break
    return best


def main():
    files = sorted(p for p in SNAPS.iterdir() if p.suffix.lower() in EXTS)
    if not files:
        sys.exit("No photos found in img/snaps/")
    meta = existing_meta()
    sizes = [prepare(p) for p in files]
    aspects = [h / w for w, h in sizes]
    order = arrange([p.name for p in files], aspects)

    items = []
    for i in order:
        p, (w, h) = files[i], sizes[i]
        cap, alt, label = meta.get(p.name, (default_caption(p.name),) * 3)
        e = lambda s: html.escape(s, quote=True)
        items.append(
            f'      <li><a href="img/snaps/{e(p.name)}" data-cap="{e(cap)}">'
            f'<img src="img/snaps/{e(p.name)}" alt="{e(alt)}" width="{w}" height="{h}" '
            f'loading="lazy"><span>{e(label)}</span></a></li>'
        )

    page = PAGE.read_text(encoding="utf-8")
    a, b = page.find(START), page.find(END)
    if a < 0 or b < 0:
        sys.exit("GALLERY markers missing in photography.html")
    new = page[: a + len(START)] + "\n" + "\n".join(items) + "\n      " + page[b:]
    if new != page:
        PAGE.write_text(new, encoding="utf-8")
        print(f"photography.html updated: {len(items)} photos")
    else:
        print("photography.html already up to date")


if __name__ == "__main__":
    main()
