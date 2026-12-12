#!/usr/bin/env python3
"""Write a fully transparent Xcursor theme named "default".

Cage (the kiosk compositor) always draws a pointer in the middle of the
screen, even with only a touchscreen. Pointing XCURSOR_PATH at this theme
makes that pointer invisible.

Usage: make-blank-cursors.py <output dir>   ->  <dir>/default/cursors/<name>
"""
import os
import struct
import sys

NAMES = [
    "default", "left_ptr", "arrow", "top_left_arrow", "pointer", "hand1", "hand2",
    "text", "xterm", "ibeam", "wait", "watch", "progress", "left_ptr_watch",
    "crosshair", "cross", "move", "grab", "grabbing", "not-allowed", "help",
    "col-resize", "row-resize", "all-scroll", "context-menu", "cell", "copy", "alias",
    "n-resize", "s-resize", "e-resize", "w-resize", "ne-resize", "nw-resize",
    "se-resize", "sw-resize", "ns-resize", "ew-resize", "nesw-resize", "nwse-resize",
]
IMAGE_TYPE = 0xFFFD0002


def xcursor_blank(sizes=(24, 32, 48)):
    """Xcursor file with one 1x1 fully transparent image per nominal size."""
    ntoc = len(sizes)
    header = struct.pack("<4sIII", b"Xcur", 16, 0x10000, ntoc)
    toc, chunks = b"", b""
    offset = 16 + ntoc * 12
    for size in sizes:
        chunk = struct.pack("<IIIIIIIII", 36, IMAGE_TYPE, size, 1, 1, 1, 0, 0, 0)
        chunk += struct.pack("<I", 0x00000000)          # one transparent ARGB pixel
        toc += struct.pack("<III", IMAGE_TYPE, size, offset + len(chunks))
        chunks += chunk
    return header + toc + chunks


def main():
    out = os.path.join(sys.argv[1], "default", "cursors")
    os.makedirs(out, exist_ok=True)
    data = xcursor_blank()
    for name in NAMES:
        with open(os.path.join(out, name), "wb") as f:
            f.write(data)
    with open(os.path.join(sys.argv[1], "default", "index.theme"), "w") as f:
        f.write("[Icon Theme]\nName=pi-marquee blank\nComment=Invisible pointer for the kiosk\n")
    print(f"Wrote {len(NAMES)} invisible cursors to {out}")


if __name__ == "__main__":
    main()
