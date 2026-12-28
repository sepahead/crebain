#!/usr/bin/env python3
"""Render and check the opaque large images behind the README "Zoom in" buttons.

Each listed vector drawing gets one opaque RGB PNG, 2,304 pixels wide, on a
white canvas. A fixed background keeps dark lettering readable on a dark page.
The button under a README figure opens that PNG; browser zoom enlarges it.
The vector source stays in the repository for larger magnification.

    python3 scripts/zoom_figures.py --write   # render PNGs, refresh the manifest
    python3 scripts/zoom_figures.py --check   # standard library only

--write needs rsvg-convert (librsvg) and Pillow. --check needs neither. It
fails when a source drawing changed after its PNG was rendered, when a PNG is
missing, transparent or the wrong size, or when a README button points at an
image that is not listed (or a listed image has no button).
"""

import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import struct
import subprocess
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "assets/figures/zoom-figures.tsv"
FIGURES = "assets/figures/"
BUTTON = "assets/zoom.svg"
BUTTON_SHA256 = "48a8945c01f45bbdca196fe82c3ffbc710a0cdccad7456147f1d0925233755da"
DOCS = ("README.md",)
WIDTH = 2304
LINK = re.compile(
    r'<a href="([^"]+)"><img src="((?:\.\./)*)'
    + re.escape(BUTTON)
    + r'" alt="Zoom in" width="100" height="28"></a>'
)


def fail(message):
    raise SystemExit(f"zoom figures: {message}")


def read_manifest():
    lines = (ROOT / MANIFEST).read_text(encoding="utf-8").splitlines()
    if not lines or not lines[0].startswith("# base: "):
        fail(f"{MANIFEST} must start with '# base: <url ending in />'")
    base = lines[0][len("# base: ") :].strip()
    if not base.startswith("https://") or not base.endswith("/"):
        fail("base must be an https URL ending in /")
    if lines[1:2] != ["image\theight\tsource\tsource_sha256"]:
        fail("second manifest line must be the column header")
    rows = []
    for line in lines[2:]:
        image, height, source, digest = line.split("\t")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.png", image):
            fail(f"bad image name {image!r}")
        rows.append(
            {"image": image, "height": int(height), "source": source, "sha": digest}
        )
    if not rows:
        fail("manifest lists no figures")
    for key in ("image", "source"):
        if len({r[key] for r in rows}) != len(rows):
            fail(f"duplicate {key} in manifest")
    return base, rows


def png_shape(data):
    """Walk every chunk, verify CRCs, and require opaque 8-bit RGB."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        fail("PNG signature")
    i, tags, packed, shape = 8, [], [], None
    while i < len(data):
        size, tag = struct.unpack_from(">I4s", data, i)
        end = i + 8 + size
        if (
            end + 4 > len(data)
            or zlib.crc32(data[i + 4 : end]) != struct.unpack_from(">I", data, end)[0]
        ):
            fail("PNG chunk length or checksum")
        payload = data[i + 8 : end]
        if tag == b"IHDR":
            w, h, depth, colour, comp, filt, inter = struct.unpack(">IIBBBBB", payload)
            if (depth, colour, comp, filt, inter) != (8, 2, 0, 0, 0):
                fail("PNG must be 8-bit opaque RGB without interlacing")
            shape = (w, h)
        elif tag == b"IDAT":
            packed.append(payload)
        elif tag != b"IEND":
            fail(f"unexpected PNG chunk {tag!r}")
        tags.append(tag)
        i = end + 4
    if tags != [b"IHDR"] + [b"IDAT"] * len(packed) + [b"IEND"]:
        fail("PNG chunk order")
    w, h = shape
    raw = zlib.decompress(b"".join(packed))
    if len(raw) != (1 + 3 * w) * h:
        fail("PNG raster size")
    return shape


def _inline_root_vars(svg_text):
    """Resolve light-mode :root CSS custom properties for librsvg."""
    cleaned = re.sub(
        r"@media\s*\([^)]*prefers-color-scheme\s*:\s*dark[^)]*\)\s*\{(?:[^{}]|\{[^{}]*\})*\}",
        "",
        svg_text,
    )
    vars_map = {}
    for block in re.findall(r":root\s*\{([^}]*)\}", cleaned):
        for name, val in re.findall(r"(--[A-Za-z0-9_-]+)\s*:\s*([^;}\n]+)", block):
            vars_map[name] = val.strip()
    if not vars_map:
        return svg_text
    return re.sub(
        r"var\(\s*(--[A-Za-z0-9_-]+)\s*(?:,\s*([^)]+))?\)",
        lambda m: vars_map.get(m.group(1), (m.group(2) or "").strip() or m.group(0)),
        cleaned,
    )


def render(source):
    from PIL import Image  # only needed for --write

    src_path = ROOT / source
    raw_svg = src_path.read_text(encoding="utf-8")
    if "var(--" in raw_svg:
        resolved = _inline_root_vars(raw_svg).encode("utf-8")
        out = subprocess.run(
            ["rsvg-convert", "--width", str(WIDTH), "--background-color", "white"],
            input=resolved,
            check=True,
            capture_output=True,
        )
    else:
        out = subprocess.run(
            [
                "rsvg-convert",
                "--width",
                str(WIDTH),
                "--background-color",
                "white",
                str(src_path),
            ],
            check=True,
            capture_output=True,
        )
    with Image.open(BytesIO(out.stdout)) as im:
        im.load()
        if im.width != WIDTH or not 50 <= im.height <= 20000:
            fail(f"unexpected size {im.size} for {source}")
        if im.convert("RGBA").getchannel("A").getextrema() != (255, 255):
            fail(f"nonopaque canvas for {source}")
        rgb = im.convert("RGB")
        if not any(lo < hi for lo, hi in rgb.getextrema()):
            fail(f"uniform image for {source}")
        stream = BytesIO()
        rgb.save(stream, format="PNG", compress_level=9)
        return stream.getvalue(), im.height


def check(base, rows):
    if sha256((ROOT / BUTTON).read_bytes()).hexdigest() != BUTTON_SHA256:
        fail(f"{BUTTON} differs from the shared ecosystem button")
    listed = {r["image"] for r in rows}
    for r in rows:
        src = ROOT / r["source"]
        if not src.is_file():
            fail(f"missing source {r['source']}")
        if sha256(src.read_bytes()).hexdigest() != r["sha"]:
            fail(f"{r['source']} changed; run --write to re-render {r['image']}")
        png = ROOT / FIGURES / r["image"]
        if not png.is_file():
            fail(f"missing {FIGURES}{r['image']}")
        if png_shape(png.read_bytes()) != (WIDTH, r["height"]):
            fail(f"{r['image']} is not {WIDTH}x{r['height']}")
    on_disk = {p.name for p in (ROOT / FIGURES).glob("*.png")}
    if on_disk != listed:
        fail(f"unlisted or missing PNGs: {sorted(on_disk ^ listed)}")
    used = set()
    for doc in DOCS:
        text = (ROOT / doc).read_text(encoding="utf-8")
        depth = "../" * len(Path(doc).parent.parts)
        buttons = LINK.findall(text)
        if text.count(BUTTON) != len(buttons):
            fail(f"{doc}: malformed zoom button markup")
        for href, prefix in buttons:
            if prefix != depth:
                fail(f"{doc}: button image path must be {depth}{BUTTON}")
            if (
                not href.startswith(base + FIGURES)
                or href[len(base + FIGURES) :] not in listed
            ):
                fail(f"{doc}: zoom target {href} is not a listed figure")
            used.add(href[len(base + FIGURES) :])
    if used != listed:
        fail(f"listed figures without a button: {sorted(listed - used)}")
    print(f"Checked {len(rows)} zoom figures and their buttons.")


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    base, rows = read_manifest()
    if args.write:
        for r in rows:
            data, height = render(r["source"])
            (ROOT / FIGURES / r["image"]).write_bytes(data)
            r["height"] = height
            r["sha"] = sha256((ROOT / r["source"]).read_bytes()).hexdigest()
        lines = [f"# base: {base}", "image\theight\tsource\tsource_sha256"]
        lines += [
            f"{r['image']}\t{r['height']}\t{r['source']}\t{r['sha']}" for r in rows
        ]
        (ROOT / MANIFEST).write_text("\n".join(lines) + "\n", encoding="utf-8")
    check(base, rows)


if __name__ == "__main__":
    sys.exit(main())
