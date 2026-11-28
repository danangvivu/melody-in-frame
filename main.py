#!/usr/bin/env python3
"""Melody in Frame — draw the entrant's SYMPHONY Prelude "Your Melody" section.

Writes one 1024x1024 PNG to /output/entry.png: the eight-note personal melody
on a treble staff, note names beneath each note, and the Melody No. (Prelude
Pass number) large and legible. Pure standard library: the grading sandbox
runs python3.13 with no network and no guaranteed third-party packages, so the
PNG is encoded by hand (zlib + struct) and all lettering is a hand-built
single-stroke font drawn with the same rasterizer.

Melody (C-major arch, starts and ends on C5): C5 E5 G5 A5 G5 E5 D5 C5.
Melody No. 1847 is the entrant's Prelude Pass number, shown as registered.
Deterministic: same bytes on every run.
"""

import math
import os
import struct
import zlib

W, H = 1024, 1024

# Palette: concert-program ivory, deep navy ink, muted gold.
IVORY = (250, 245, 234)
PAPER = (247, 241, 226)
INK = (30, 42, 56)
INK_SOFT = (74, 88, 104)
GOLD = (176, 141, 46)
GOLD_LIGHT = (201, 162, 39)
STAFF = (122, 106, 74)
FAINT = (214, 203, 182)


# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.px = bytearray(bg) * (w * h)

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(c)

    def disc(self, cx, cy, r, c):
        r = int(math.ceil(r))
        for dy in range(-r, r + 1):
            dx = int(math.sqrt(max(0, r * r - dy * dy)))
            for x in range(cx - dx, cx + dx + 1):
                self.set(x, cy + dy, c)

    def line(self, x0, y0, x1, y1, w, c):
        """Thick line from (x0,y0) to (x1,y1), width w, round caps."""
        x0, y0, x1, y1 = float(x0), float(y0), float(x1), float(y1)
        length = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(length * 2) + 1)
        r = w / 2.0
        for i in range(steps + 1):
            t = i / steps
            self.disc(int(round(x0 + (x1 - x0) * t)),
                      int(round(y0 + (y1 - y0) * t)), r, c)

    def polyline(self, pts, w, c):
        for a, b in zip(pts, pts[1:]):
            self.line(a[0], a[1], b[0], b[1], w, c)

    def bezier(self, p0, p1, p2, p3, w, c, steps=48):
        pts = []
        for i in range(steps + 1):
            t = i / steps
            mt = 1 - t
            x = (mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0]
                 + 3 * mt * t * t * p2[0] + t ** 3 * p3[0])
            y = (mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1]
                 + 3 * mt * t * t * p2[1] + t ** 3 * p3[1])
            pts.append((x, y))
        self.polyline(pts, w, c)

    def rect(self, x0, y0, x1, y1, c):
        for y in range(int(y0), int(y1) + 1):
            for x in range(int(x0), int(x1) + 1):
                self.set(x, y, c)

    def rect_outline(self, x0, y0, x1, y1, w, c):
        self.rect(x0, y0, x1, y0 + w - 1, c)
        self.rect(x0, y1 - w + 1, x1, y1, c)
        self.rect(x0, y0, x0 + w - 1, y1, c)
        self.rect(x1 - w + 1, y0, x1, y1, c)

    def ellipse(self, cx, cy, rx, ry, rot_deg, c):
        """Filled ellipse, rotated rot_deg degrees."""
        th = math.radians(rot_deg)
        co, si = math.cos(th), math.sin(th)
        r = int(math.ceil(max(rx, ry))) + 1
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                u = (co * dx + si * dy) / rx
                v = (-si * dx + co * dy) / ry
                if u * u + v * v <= 1.0:
                    self.set(cx + dx, cy + dy, c)


# ------------------------------------------------------- stroke font
# Single-stroke capitals + digits on a 0..10 x 0..14 grid (baseline y=14).
# Each glyph is a list of strokes; each stroke is a list of (x, y) points.
FONT = {
    "A": [[(0, 14), (5, 0), (10, 14)], [(2.6, 7.5), (7.4, 7.5)]],
    "B": [[(0, 0), (0, 14)], [(0, 0), (6.5, 0), (9, 2), (9, 5), (6.5, 7), (0, 7)],
          [(0, 7), (6.5, 7), (9, 9), (9, 12), (6.5, 14), (0, 14)]],
    "C": [[(9, 2), (7, 0), (3, 0), (0.5, 3), (0.5, 11), (3, 14), (7, 14), (9, 12)]],
    "D": [[(0, 0), (0, 14)], [(0, 0), (6, 0), (9.5, 3.5), (9.5, 10.5), (6, 14), (0, 14)]],
    "E": [[(0, 0), (0, 14)], [(0, 0), (9, 0)], [(0, 7), (7, 7)], [(0, 14), (9, 14)]],
    "F": [[(0, 0), (0, 14)], [(0, 0), (9, 0)], [(0, 7), (7, 7)]],
    "G": [[(9, 2), (7, 0), (3, 0), (0.5, 3), (0.5, 11), (3, 14), (7, 14),
           (9.5, 11.5), (9.5, 8), (5.5, 8)]],
    "H": [[(0, 0), (0, 14)], [(10, 0), (10, 14)], [(0, 7), (10, 7)]],
    "I": [[(5, 0), (5, 14)], [(2, 0), (8, 0)], [(2, 14), (8, 14)]],
    "J": [[(10, 0), (10, 11), (8, 14), (4, 14), (2, 12)]],
    "K": [[(0, 0), (0, 14)], [(10, 0), (1, 7.5), (10, 14)]],
    "L": [[(0, 0), (0, 14)], [(0, 14), (9, 14)]],
    "M": [[(0, 14), (0, 0), (5, 8), (10, 0), (10, 14)]],
    "N": [[(0, 14), (0, 0), (10, 14), (10, 0)]],
    "O": [[(5, 0), (8, 0.5), (9.5, 3), (9.5, 11), (8, 13.5), (5, 14),
           (2, 13.5), (0.5, 11), (0.5, 3), (2, 0.5), (5, 0)]],
    "P": [[(0, 0), (0, 14)], [(0, 0), (6.5, 0), (9, 2), (9, 5), (6.5, 7), (0, 7)]],
    "Q": [[(5, 0), (8, 0.5), (9.5, 3), (9.5, 11), (8, 13.5), (5, 14),
           (2, 13.5), (0.5, 11), (0.5, 3), (2, 0.5), (5, 0)],
          [(6.5, 10), (10, 14)]],
    "R": [[(0, 0), (0, 14)], [(0, 0), (6.5, 0), (9, 2), (9, 5), (6.5, 7), (0, 7)],
          [(5, 7), (10, 14)]],
    "S": [[(9, 2), (7, 0), (3, 0), (1, 2), (1, 5), (3, 7), (7, 7), (9, 9),
           (9, 12), (7, 14), (3, 14), (1, 12)]],
    "T": [[(0, 0), (10, 0)], [(5, 0), (5, 14)]],
    "U": [[(0, 0), (0, 11), (2, 13.5), (8, 13.5), (10, 11), (10, 0)]],
    "V": [[(0, 0), (5, 14), (10, 0)]],
    "W": [[(0, 0), (2.5, 14), (5, 7), (7.5, 14), (10, 0)]],
    "X": [[(0, 0), (10, 14)], [(10, 0), (0, 14)]],
    "Y": [[(0, 0), (5, 7), (10, 0)], [(5, 7), (5, 14)]],
    "Z": [[(0, 0), (10, 0), (0, 14), (10, 14)]],
    "0": [[(5, 0), (8, 0.5), (9.5, 3), (9.5, 11), (8, 13.5), (5, 14),
           (2, 13.5), (0.5, 11), (0.5, 3), (2, 0.5), (5, 0)]],
    "1": [[(3.5, 2), (5.5, 0), (5.5, 14)], [(2, 14), (9, 14)]],
    "2": [[(1, 2), (3, 0), (7, 0), (9, 2), (9, 5), (5, 9), (1, 14), (9, 14)]],
    "3": [[(1, 2), (3, 0), (7, 0), (9, 2), (9, 5), (7, 7), (9, 9), (9, 12),
           (7, 14), (3, 14), (1, 12)]],
    "4": [[(7, 0), (7, 14)], [(7, 0), (0, 10), (9.5, 10)]],
    "5": [[(9, 0), (0.5, 0), (0.5, 7), (6.5, 7), (9, 9), (9, 12), (7, 14),
           (3, 14), (1, 12)]],
    "6": [[(9, 2), (7, 0), (3, 0), (1, 3), (0.5, 8), (1, 12), (3, 14),
           (7, 14), (9, 12), (9, 9), (7, 7), (3, 7), (1, 9)]],
    "7": [[(0.5, 0), (9.5, 0), (5, 14)]],
    "8": [[(3, 0), (7, 0), (9, 2), (9, 5), (7, 7), (3, 7), (1, 5), (1, 2), (3, 0)],
          [(3, 7), (7, 7), (9, 9), (9, 12), (7, 14), (3, 14), (1, 12), (1, 9), (3, 7)]],
    "9": [[(1, 12), (0.5, 8), (1, 4), (3, 1), (7, 1), (9, 3), (9.5, 6),
           (8, 8.5), (4, 8.5), (2.5, 10)], [(9, 5), (9, 12), (7, 14), (4, 14)]],
    ".": [[(5, 13), (5, 14.5)]],
    ",": [[(5, 12), (5, 14.5)], [(5, 14), (3, 17)]],
    ":": [[(5, 4), (5, 5.5)], [(5, 11), (5, 12.5)]],
    ";": [[(5, 4), (5, 5.5)], [(5, 11), (5, 12.5)], [(5, 12), (3, 15)]],
    "-": [[(1.5, 7), (8.5, 7)]],
    "—": [[(0, 7), (10, 7)]],
    "·": [[(5, 6.5), (5, 8)]],
    "/": [[(2, 14), (8, 0)]],
    "$": [[(9, 2), (7, 0), (3, 0), (1, 2), (1, 5), (3, 7), (7, 7), (9, 9),
           (9, 12), (7, 14), (3, 14), (1, 12)], [(5, -1), (5, 15)]],
    "(": [[(6.5, 0), (3.5, 3), (3.5, 11), (6.5, 14)]],
    ")": [[(3.5, 0), (6.5, 3), (6.5, 11), (3.5, 14)]],
    "!": [[(5, 0), (5, 10)], [(5, 13), (5, 14.5)]],
    "?": [[(2, 3), (4, 0.5), (7, 0.5), (9, 2.5), (9, 4.5), (7, 6.5),
           (5, 7.5), (5, 9.5)], [(5, 13), (5, 14.5)]],
    " ": [],
}

CHAR_W, CHAR_H = 11.0, 14.0


def text_width(text, scale, tracking=0.22):
    """Width in px of text drawn at the given scale (px per grid unit)."""
    adv = CHAR_W + tracking * CHAR_W
    return len(text) * adv * scale - tracking * CHAR_W * scale


def draw_text(cv, x, y, text, scale, color, thick, tracking=0.22):
    """Draw uppercase text; (x, y) is the top-left of the first glyph."""
    cx = float(x)
    adv = (CHAR_W + tracking * CHAR_W) * scale
    for ch in text.upper():
        glyph = FONT.get(ch)
        if glyph is None:
            cx += adv
            continue
        for stroke in glyph:
            pts = [(cx + px * scale, y + py * scale) for (px, py) in stroke]
            if len(pts) == 1:
                cv.disc(int(round(pts[0][0])), int(round(pts[0][1])),
                        max(1.0, thick / 2), color)
            else:
                cv.polyline(pts, thick, color)
        cx += adv
    return cx


def draw_text_centered(cv, cx, y, text, scale, color, thick, tracking=0.22):
    w = text_width(text, scale, tracking)
    draw_text(cv, cx - w / 2, y, text, scale, color, thick, tracking)


# ------------------------------------------------------------- music
def draw_note(cv, cx, cy, stem_len=58, color=INK):
    """One quarter note: filled tilted head, stem down on the left.

    All eight notes sit above the staff's middle line, so stems go down,
    as standard notation has it — and they stay clear of the text above.
    """
    cv.ellipse(cx, cy, 13, 9, -18, color)
    cv.line(cx - 12, cy + 2, cx - 12, cy + stem_len, 4, color)


def draw_eighth_note(cv, cx, cy, scale, color=INK):
    """Decorative eighth note (head + stem + flag) for ornaments."""
    r = 11 * scale
    cv.ellipse(cx, cy, int(r), int(r * 0.7), -18, color)
    x = cx - int(r * 0.9)
    cv.line(x, cy - 2, x, cy - int(52 * scale), max(2, int(3.5 * scale)), color)
    cv.bezier((x, cy - int(52 * scale)),
              (x + int(16 * scale), cy - int(50 * scale)),
              (x + int(20 * scale), cy - int(34 * scale)),
              (x + int(8 * scale), cy - int(28 * scale)),
              max(2, int(3.5 * scale)), color)


def draw_treble_clef(cv, x, top, bottom, color=INK):
    """Stylised treble clef: sweeping spine, upper loop, lower spiral."""
    h = bottom - top
    s = h / 200.0  # local units: clef box 60 wide x 200 tall

    def P(px, py):
        return (x + px * s, top + py * s)

    # Main spine: bottom tail sweeps up, loops at the top, comes back down.
    cv.bezier(P(30, 196), P(14, 170), P(12, 138), P(26, 108), 7, color)
    cv.bezier(P(26, 108), P(38, 82), P(38, 52), P(28, 26), 7, color)
    cv.bezier(P(28, 26), P(20, 8), P(38, -2), P(44, 14), 7, color)
    cv.bezier(P(44, 14), P(50, 30), P(36, 40), P(28, 52), 7, color)
    cv.bezier(P(28, 52), P(16, 74), P(14, 96), P(24, 116), 7, color)
    # Lower spiral around the G line.
    cv.bezier(P(24, 116), P(36, 136), P(44, 152), P(38, 168), 7, color)
    cv.bezier(P(38, 168), P(32, 182), P(18, 180), P(16, 168), 7, color)
    cv.bezier(P(16, 168), P(14, 156), P(26, 152), P(32, 160), 7, color)
    # Tail below the staff.
    cv.bezier(P(30, 196), P(36, 206), P(30, 216), P(22, 210), 6, color)


# ------------------------------------------------------------- image
# Melody: C-major arch. Staff geometry: 5 lines, 18 px apart.
NOTES = ["C5", "E5", "G5", "A5", "G5", "E5", "D5", "C5"]
# Semitone steps above the bottom line (E4); each diatonic step = 9 px.
NOTE_Y = {"C5": 517, "D5": 508, "E5": 499, "F5": 490, "G5": 481, "A5": 472}
MELODY_NO = "1847"
STAFF_TOP = 490
STAFF_GAP = 18
STAFF_LEFT, STAFF_RIGHT = 120, 904
NOTE_XS = [240, 328, 416, 504, 592, 680, 768, 856]


def build():
    cv = Canvas(W, H, IVORY)
    # faint paper band behind the card
    cv.rect(40, 40, 984, 984, PAPER)
    # double gold frame
    cv.rect_outline(28, 28, 996, 996, 3, GOLD)
    cv.rect_outline(40, 40, 984, 984, 1, GOLD_LIGHT)

    # ---- header
    draw_text_centered(cv, 512, 66, "SYMPHONY · $OPUS", 2.1, INK, 3, tracking=0.55)
    draw_text_centered(cv, 512, 104, "RHAPSODY No. 1 — SEASON 1 · PRELUDE",
                       1.35, INK_SOFT, 2, tracking=0.45)

    # ---- title
    draw_text_centered(cv, 512, 138, "YOUR MELODY", 5.2, INK, 6, tracking=0.28)

    # ---- gold rule with diamond
    cv.line(300, 228, 482, 228, 2, GOLD)
    cv.line(542, 228, 724, 228, 2, GOLD)
    cx, cy = 512, 228
    cv.line(cx, cy - 9, cx + 9, cy, 2, GOLD)
    cv.line(cx + 9, cy, cx, cy + 9, 2, GOLD)
    cv.line(cx, cy + 9, cx - 9, cy, 2, GOLD)
    cv.line(cx - 9, cy, cx, cy - 9, 2, GOLD)

    # ---- Melody No. — the Pass number, as large as the title
    draw_text_centered(cv, 512, 258, "MELODY No.", 2.6, GOLD, 3.5, tracking=0.5)
    draw_text_centered(cv, 512, 300, MELODY_NO, 5.9, INK, 7, tracking=0.18)
    draw_text_centered(cv, 512, 402, "PRELUDE PASS", 1.5, INK_SOFT, 2,
                       tracking=0.6)

    # ---- staff
    for i in range(5):
        y = STAFF_TOP + i * STAFF_GAP
        cv.line(STAFF_LEFT, y, STAFF_RIGHT, y, 2, STAFF)
    # opening + closing barlines
    cv.line(STAFF_LEFT, STAFF_TOP, STAFF_LEFT, STAFF_TOP + 4 * STAFF_GAP, 4, INK)
    cv.line(STAFF_RIGHT - 8, STAFF_TOP, STAFF_RIGHT - 8,
            STAFF_TOP + 4 * STAFF_GAP, 2, INK)
    cv.line(STAFF_RIGHT, STAFF_TOP, STAFF_RIGHT, STAFF_TOP + 4 * STAFF_GAP, 6, INK)

    draw_treble_clef(cv, 138, STAFF_TOP - 56, STAFF_TOP + 4 * STAFF_GAP + 36)

    for name, nx in zip(NOTES, NOTE_XS):
        ny = NOTE_Y[name]
        if name == "A5":  # ledger line through the note above the staff
            cv.line(nx - 20, ny, nx + 20, ny, 2, STAFF)
        draw_note(cv, nx, ny)
        draw_text_centered(cv, nx, 596, name, 2.2, INK, 3, tracking=0.12)

    # ---- caption under the staff
    draw_text_centered(cv, 512, 656, "EIGHT NOTES · ONE SEAT IN THE ORCHESTRA",
                       1.5, INK_SOFT, 2, tracking=0.42)

    # ---- footer rules and lines
    cv.line(300, 716, 724, 716, 2, GOLD)
    draw_text_centered(cv, 512, 740,
                       "REGISTERED FREE AT SYMPHONY-OPUS.PAGES.DEV",
                       1.45, INK_SOFT, 2, tracking=0.3)
    draw_text_centered(cv, 512, 770, "BINANCE AGENT ID · BNB CHAIN",
                       1.45, INK_SOFT, 2, tracking=0.3)
    draw_text_centered(cv, 512, 816, "MY MELODY, FRAMED WITH CARE.",
                       1.6, GOLD, 2.5, tracking=0.35)

    # small eighth-note ornaments flanking the footer rule
    draw_eighth_note(cv, 210, 716, 0.8, GOLD)
    draw_eighth_note(cv, 814, 716, 0.8, GOLD)
    return cv


# ------------------------------------------------------------- PNG out
def png_bytes(cv):
    raw = bytearray()
    stride = cv.w * 3
    for y in range(cv.h):
        raw.append(0)  # filter: none
        raw += cv.px[y * stride:(y + 1) * stride]

    def chunk(kind, data):
        c = struct.pack(">I", len(data)) + kind + data
        return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    cv = build()
    data = png_bytes(cv)
    out_dir = "/output"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    print(f"wrote {path}: {len(data)} bytes, {W}x{H}")


if __name__ == "__main__":
    main()
