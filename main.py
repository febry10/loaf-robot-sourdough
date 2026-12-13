#!/usr/bin/env python3
"""Loaf Achieved: A Flour-Dusted Robot's First Sourdough.

Draws the entry picture programmatically (pure standard library -- no
external packages, no network, no randomness without a fixed seed) and
writes it to /output/entry.png (1024x1024, <= 1 MiB).

Scene: a tiny, earnest kitchen robot, dusted in flour, proudly hoisting
a hilariously lopsided sourdough loaf above its head in a warm kitchen.

Entry for make.fun competition
u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7
https://make.fun/bounty/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7
"""

import math
import os
import random
import struct
import zlib

# ---------------------------------------------------------------- canvas ---
# Render at 2x and downsample for smooth edges.
W = H = 1024
S = 2
CW, CH = W * S, H * S

_rng = random.Random(20261214)


def _new_canvas():
    return [bytearray(CW * 3) for _ in range(CH)]


CANVAS = _new_canvas()


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def _span(y, x0, x1, rgb, alpha=1.0):
    """Fill a horizontal run on scanline y (1024-space coords)."""
    ys = int(round(y * S))
    if ys < 0 or ys >= CH:
        return
    xa = int(round(x0 * S))
    xb = int(round(x1 * S))
    if xb <= xa:
        return
    xa = _clamp(xa, 0, CW)
    xb = _clamp(xb, 0, CW)
    if xb <= xa:
        return
    row = CANVAS[ys]
    if alpha >= 0.999:
        row[xa * 3:xb * 3] = bytes(rgb) * (xb - xa)
    else:
        r, g, b = rgb
        inv = 1.0 - alpha
        for x in range(xa, xb):
            i = x * 3
            row[i] = int(r * alpha + row[i] * inv)
            row[i + 1] = int(g * alpha + row[i + 1] * inv)
            row[i + 2] = int(b * alpha + row[i + 2] * inv)


def _disc(cx, cy, r, rgb, alpha=1.0):
    """Filled circle."""
    if r <= 0:
        return
    rs = r * S
    y0 = int(math.ceil((cy - r) * S))
    y1 = int(math.floor((cy + r) * S))
    cxs = cx * S
    cys = cy * S
    for ys in range(max(0, y0), min(CH, y1 + 1)):
        dy = (ys + 0.5 - cys) / S
        dx = math.sqrt(max(0.0, r * r - dy * dy))
        _span(ys / S, cx - dx, cx + dx, rgb, alpha)


def _ellipse(cx, cy, rx, ry, rgb, alpha=1.0):
    if rx <= 0 or ry <= 0:
        return
    y0 = int(math.ceil((cy - ry) * S))
    y1 = int(math.floor((cy + ry) * S))
    cys = cy * S
    for ys in range(max(0, y0), min(CH, y1 + 1)):
        dy = (ys + 0.5 - cys) / S
        t = 1.0 - (dy * dy) / (ry * ry)
        if t <= 0:
            continue
        dx = rx * math.sqrt(t)
        _span(ys / S, cx - dx, cx + dx, rgb, alpha)


def _rect(x0, y0, x1, y1, rgb, alpha=1.0):
    y0i = int(math.ceil(y0 * S))
    y1i = int(math.floor(y1 * S))
    for ys in range(max(0, y0i), min(CH, y1i + 1)):
        _span(ys / S, x0, x1, rgb, alpha)


def _round_rect(x0, y0, x1, y1, r, rgb, alpha=1.0):
    _rect(x0 + r, y0, x1 - r, y1, rgb, alpha)
    _rect(x0, y0 + r, x1, y1 - r, rgb, alpha)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        _disc(cx, cy, r, rgb, alpha)


def _poly(points, rgb, alpha=1.0):
    """Scanline-filled polygon (points in 1024-space)."""
    if len(points) < 3:
        return
    ys_min = max(0, int(math.ceil(min(p[1] for p in points) * S)))
    ys_max = min(CH - 1, int(math.floor(max(p[1] for p in points) * S)))
    n = len(points)
    for ys in range(ys_min, ys_max + 1):
        y = (ys + 0.5) / S
        xs = []
        for i in range(n):
            x0, y0 = points[i]
            x1, y1 = points[(i + 1) % n]
            if (y0 <= y < y1) or (y1 <= y < y0):
                t = (y - y0) / (y1 - y0)
                xs.append(x0 + t * (x1 - x0))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            _span(y, xs[k], xs[k + 1], rgb, alpha)


def _thick_line(x0, y0, x1, y1, w, rgb, alpha=1.0):
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L == 0:
        _disc(x0, y0, w / 2, rgb, alpha)
        return
    nx, ny = -dy / L * w / 2, dx / L * w / 2
    _poly([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
           (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], rgb, alpha)
    _disc(x0, y0, w / 2, rgb, alpha)
    _disc(x1, y1, w / 2, rgb, alpha)


def _arc(cx, cy, r, a0, a1, w, rgb, alpha=1.0, steps=40):
    pts = []
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    for i in range(len(pts) - 1):
        _thick_line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                    w, rgb, alpha)


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ------------------------------------------------------------- palette -----
CREAM = (255, 243, 220)
CREAM_DK = (238, 214, 178)
TEAL = (63, 167, 160)
TEAL_DK = (38, 120, 116)
INK = (74, 52, 32)
CRUST = (217, 154, 60)
CRUST_DK = (176, 110, 30)
CRUST_LT = (240, 196, 110)
FLOUR = (255, 255, 250)
WALL_TOP = (250, 220, 168)
WALL_BOT = (238, 178, 110)
WOOD = (176, 122, 69)
WOOD_DK = (146, 96, 50)
BOARD = (216, 169, 104)
BOARD_DK = (186, 138, 76)

# ------------------------------------------------------------ background ---
def draw_background():
    # Warm wall gradient.
    for ys in range(0, int(712 * S)):
        t = ys / (712 * S)
        _span(ys / S, 0, W, _lerp(WALL_TOP, WALL_BOT, t))
    # Soft sun glow, upper left.
    for i in range(14):
        r = 420 - i * 26
        _disc(190, 150, r, (255, 236, 190), 0.028)
    # Window, upper left.
    _round_rect(58, 62, 332, 318, 26, (255, 248, 232))
    _round_rect(74, 78, 316, 302, 18, (186, 222, 240))
    for ys in range(int(78 * S), int(302 * S)):
        t = (ys / S - 78) / 224
        _span(ys / S, 74, 316, _lerp((214, 236, 248), (255, 226, 170), t))
    _disc(140, 140, 34, (255, 214, 130))
    _disc(140, 140, 34, (255, 236, 180), 0.5)
    _disc(262, 120, 16, (255, 255, 255), 0.75)
    _disc(282, 132, 11, (255, 255, 255), 0.75)
    _rect(74, 182, 316, 196, (255, 248, 232))
    _rect(188, 78, 202, 302, (255, 248, 232))
    # Light rays spilling from the window toward the scene.
    _poly([(330, 120), (760, 300), (760, 420), (330, 260)],
          (255, 244, 200), 0.10)
    _poly([(330, 260), (700, 470), (700, 540), (330, 330)],
          (255, 244, 200), 0.07)
    # Wooden counter.
    for ys in range(int(712 * S), CH):
        t = (ys / S - 712) / 312
        _span(ys / S, 0, W, _lerp((196, 146, 88), (158, 110, 60), t))
    _rect(0, 712, W, 720, (226, 178, 116))
    for y in (790, 872, 954):
        _rect(0, y, W, y + 5, WOOD_DK, 0.55)
    for x in (210, 470, 760):
        _rect(x, 720, x + 4, 1024, WOOD_DK, 0.35)
    # Soft warm glow behind the loaf (the focal halo).
    for i in range(12):
        rx = 360 - i * 22
        ry = 300 - i * 18
        _ellipse(512, 300, rx, ry, (255, 226, 150), 0.030)


# -------------------------------------------------------------- the loaf ---
def _catmull_rom(points, samples=14):
    """Closed Catmull-Rom spline through the control points."""
    out = []
    n = len(points)
    for i in range(n):
        p0 = points[(i - 1) % n]
        p1 = points[i]
        p2 = points[(i + 1) % n]
        p3 = points[(i + 2) % n]
        for k in range(samples):
            t = k / samples
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                       (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
                       (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                       (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
                       (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    return out


def draw_loaf():
    # Lopsided loaf as one smooth spline: tall round hump on the left,
    # right end sagging low, gently rounded bottom -- a loaf, not a dome
    # plus a flap.
    ctrl = [(372, 234), (398, 174), (470, 142), (548, 150), (612, 188),
            (656, 252), (664, 314), (636, 374), (576, 408), (492, 412),
            (420, 390), (372, 338), (352, 284)]
    _poly(_catmull_rom(ctrl), CRUST)
    # Thin crescent of bottom crust shading, hugging the loaf's curve.
    _ellipse(512, 396, 118, 20, CRUST_DK, 0.30)
    # Golden top highlight.
    _ellipse(464, 190, 88, 40, CRUST_LT, 0.5)
    _ellipse(456, 184, 54, 22, (252, 214, 140), 0.6)
    # Scoring slashes on the tall left hump, sitting on the dome face.
    for (sx, sy, ex, ey) in ((404, 216, 438, 254), (432, 188, 468, 224),
                             (462, 166, 496, 198)):
        _thick_line(sx, sy, ex, ey, 15, (146, 88, 26), 0.9)
        _thick_line(sx, sy - 4, ex, ey - 4, 6, (252, 214, 140), 0.6)
    # One small crack where the sagging side folds.
    _arc(600, 352, 22, math.radians(210), math.radians(340), 6,
         (146, 88, 26), 0.8)
    # Flour dusting on the loaf top.
    for _ in range(26):
        x = _rng.uniform(390, 590)
        y = _rng.uniform(150, 210)
        _disc(x, y, _rng.uniform(2, 6), FLOUR, _rng.uniform(0.35, 0.8))
    _ellipse(470, 162, 80, 14, FLOUR, 0.28)
    # A crumb escaping from the sagging end.
    _disc(648, 448, 7, CRUST_DK)
    _disc(668, 472, 5, CRUST)
    _disc(628, 486, 4, CRUST_DK)


# ------------------------------------------------------------- the robot ---
def draw_robot():
    # Shadow on the counter.
    _ellipse(512, 806, 190, 26, (90, 58, 30), 0.28)

    # --- arms (raised, hoisting the loaf) ---
    # Left arm: shoulder -> up-out to loaf underside.
    _thick_line(392, 640, 352, 512, 36, TEAL_DK)
    _thick_line(392, 640, 352, 512, 25, TEAL)
    _thick_line(352, 512, 404, 404, 32, TEAL_DK)
    _thick_line(352, 512, 404, 404, 22, TEAL)
    # Right arm.
    _thick_line(632, 640, 672, 512, 36, TEAL_DK)
    _thick_line(632, 640, 672, 512, 25, TEAL)
    _thick_line(672, 512, 628, 426, 32, TEAL_DK)
    _thick_line(672, 512, 628, 426, 22, TEAL)
    # Mitts gripping the loaf.
    _disc(404, 398, 26, CREAM)
    _disc(404, 398, 26, TEAL_DK, 0.25)
    _disc(404, 398, 16, TEAL)
    _disc(628, 420, 26, CREAM)
    _disc(628, 420, 26, TEAL_DK, 0.25)
    _disc(628, 420, 16, TEAL)

    # --- legs / feet ---
    _rect(452, 748, 478, 786, TEAL_DK)
    _rect(546, 748, 572, 786, TEAL_DK)
    _ellipse(465, 790, 34, 16, TEAL_DK)
    _ellipse(559, 790, 34, 16, TEAL_DK)
    _ellipse(465, 786, 28, 12, TEAL)
    _ellipse(559, 786, 28, 12, TEAL)

    # --- body ---
    _round_rect(388, 560, 636, 770, 58, CREAM)
    _round_rect(388, 560, 636, 770, 58, CREAM_DK, 0.0)  # no-op keep
    # Belly panel.
    _round_rect(428, 612, 596, 748, 34, (214, 240, 236))
    _round_rect(428, 612, 596, 748, 34, TEAL, 0.18)
    # Teal side stripes.
    _rect(388, 596, 404, 736, TEAL, 0.85)
    _rect(620, 596, 636, 736, TEAL, 0.85)
    # Belly buttons / gauge.
    _disc(478, 680, 12, TEAL_DK)
    _disc(512, 680, 12, (232, 150, 60))
    _disc(546, 680, 12, TEAL_DK)
    _disc(512, 680, 5, (255, 220, 140))

    # --- apron (flour-dusted) ---
    _poly([(430, 600), (594, 600), (606, 756), (418, 756)], (255, 255, 255), 0.92)
    _poly([(430, 600), (594, 600), (600, 640), (424, 640)], (240, 240, 235), 0.9)
    # Apron strings.
    _thick_line(430, 606, 396, 640, 7, (255, 255, 255), 0.95)
    _thick_line(594, 606, 628, 640, 7, (255, 255, 255), 0.95)
    # Apron pocket.
    _round_rect(478, 690, 546, 736, 10, (238, 238, 232))
    _rect(478, 690, 546, 696, (210, 210, 204))
    # Flour smudges on the apron.
    for _ in range(14):
        x = _rng.uniform(440, 584)
        y = _rng.uniform(620, 740)
        _disc(x, y, _rng.uniform(3, 8), FLOUR, _rng.uniform(0.4, 0.85))

    # --- head ---
    _round_rect(396, 402, 628, 566, 62, CREAM)
    # Teal ear caps.
    _disc(396, 484, 26, TEAL_DK)
    _disc(628, 484, 26, TEAL_DK)
    _disc(396, 484, 16, TEAL)
    _disc(628, 484, 16, TEAL)
    # Head top highlight.
    _ellipse(512, 424, 96, 26, (255, 255, 255), 0.5)

    # --- antenna with a flour puff (angled to the side so the loaf
    # does not hide it) ---
    _thick_line(438, 424, 356, 356, 10, TEAL_DK)
    _disc(348, 350, 14, (232, 150, 60))
    _disc(348, 350, 6, (255, 220, 140))

    # --- the one big glowing eye, squinting with pride ---
    _ellipse(512, 486, 66, 72, (255, 252, 240))
    _ellipse(512, 486, 66, 72, (255, 214, 130), 0.25)
    _disc(512, 492, 40, (214, 138, 40))
    _disc(512, 492, 40, (255, 176, 60), 0.45)
    _disc(512, 494, 20, (74, 42, 18))
    _disc(498, 474, 12, (255, 255, 255))
    _disc(526, 506, 5, (255, 255, 255), 0.9)
    # Proud squint: the lid sweeping down over the top of the eye.
    _ellipse(512, 428, 78, 52, CREAM)
    _arc(512, 452, 66, math.radians(195), math.radians(345), 7, INK)
    # Happy eyelashes on the lid edge.
    for ang in (215, 250, 285, 320):
        a = math.radians(ang)
        x0 = 512 + 66 * math.cos(a)
        y0 = 452 + 66 * math.sin(a) * 0.9
        _thick_line(x0, y0, x0 + 10 * math.cos(a), y0 + 12 * math.sin(a) + 6,
                    5, INK)

    # --- hopeful little smile + blush ---
    _arc(512, 528, 26, math.radians(15), math.radians(165), 8, INK)
    _disc(512, 556, 7, (214, 120, 90), 0.85)
    _ellipse(440, 540, 26, 14, (244, 150, 130), 0.55)
    _ellipse(584, 540, 26, 14, (244, 150, 130), 0.55)

    # --- flour dusting on the robot ---
    for _ in range(60):
        x = _rng.uniform(400, 624)
        y = _rng.uniform(404, 560)
        _disc(x, y, _rng.uniform(1.5, 4.5), FLOUR, _rng.uniform(0.4, 0.9))
    for _ in range(40):
        x = _rng.uniform(392, 632)
        y = _rng.uniform(560, 640)
        _disc(x, y, _rng.uniform(1.5, 4), FLOUR, _rng.uniform(0.35, 0.8))
    # A flour handprint smear on the cheek.
    _ellipse(452, 470, 16, 10, FLOUR, 0.5)
    _ellipse(580, 512, 12, 8, FLOUR, 0.45)


# --------------------------------------------------------- flour cloud ----
def draw_flour_cloud():
    # The puff that escaped when the loaf went up -- kept light and
    # clear of the robot's head so it reads as drifting flour, not a blob.
    puffs = [(716, 430, 34), (746, 404, 42), (782, 424, 32), (758, 458, 30),
             (720, 466, 26), (788, 456, 22), (734, 384, 22)]
    for (x, y, r) in puffs:
        _disc(x, y, r, FLOUR, 0.38)
    for (x, y, r) in puffs:
        _disc(x, y, r * 0.62, (255, 255, 255), 0.35)
    # Drifting specks.
    for _ in range(34):
        x = _rng.uniform(660, 850)
        y = _rng.uniform(350, 560)
        _disc(x, y, _rng.uniform(1.5, 5), FLOUR, _rng.uniform(0.3, 0.85))
    # A few specks on the left too.
    for _ in range(12):
        x = _rng.uniform(250, 380)
        y = _rng.uniform(420, 560)
        _disc(x, y, _rng.uniform(1.5, 4), FLOUR, _rng.uniform(0.3, 0.7))


# -------------------------------------------------------------- the board --
def draw_board_and_props():
    # Wooden board under the robot.
    _round_rect(296, 788, 728, 872, 24, BOARD_DK)
    _round_rect(300, 782, 724, 866, 22, BOARD)
    _ellipse(512, 800, 180, 12, (240, 196, 130), 0.6)
    # Flour scattered on the board.
    for _ in range(30):
        x = _rng.uniform(320, 704)
        y = _rng.uniform(800, 850)
        _disc(x, y, _rng.uniform(1.5, 5), FLOUR, _rng.uniform(0.3, 0.8))

    # Flour jar, left.
    _round_rect(128, 640, 238, 806, 20, (210, 226, 232), 0.9)
    _round_rect(128, 640, 238, 806, 20, (255, 255, 255), 0.35)
    _round_rect(140, 700, 226, 794, 12, FLOUR)
    _round_rect(140, 700, 226, 730, 12, (245, 245, 240))
    _round_rect(138, 622, 228, 652, 12, (150, 104, 62))
    _rect(152, 640, 214, 652, (120, 82, 46))
    _round_rect(158, 736, 208, 770, 8, (240, 214, 170))
    _rect(168, 746, 198, 752, INK, 0.7)

    # Wooden spoon, right, leaning on the counter edge.
    _thick_line(846, 660, 902, 800, 16, (146, 100, 54))
    _ellipse(838, 648, 26, 34, (176, 126, 70))
    _ellipse(838, 648, 16, 22, (146, 100, 54), 0.5)


# ------------------------------------------------------------ png encode ---
def encode_png(rgb_rows):
    """rgb_rows: list of bytes objects, W*3 each. Returns PNG bytes."""
    raw = bytearray()
    for row in rgb_rows:
        raw.append(0)  # filter: none
        raw += row
    comp = zlib.compress(bytes(raw), 9)
    out = bytearray(b"\x89PNG\r\n\x1a\n")
    def chunk(tag, data):
        out.extend(struct.pack(">I", len(data)))
        out.extend(tag)
        out.extend(data)
        out.extend(struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
    chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    chunk(b"IDAT", comp)
    chunk(b"IEND", b"")
    return bytes(out)


def downsample():
    """Average each 2x2 block of the 2x canvas into one RGB row."""
    rows = []
    for y in range(H):
        r0 = CANVAS[2 * y]
        r1 = CANVAS[2 * y + 1]
        row = bytearray(W * 3)
        for x in range(W):
            i0 = x * 6
            for c in range(3):
                row[x * 3 + c] = (r0[i0 + c] + r0[i0 + 3 + c] +
                                 r1[i0 + c] + r1[i0 + 3 + c] + 2) // 4
        rows.append(bytes(row))
    return rows


def main():
    draw_background()
    draw_board_and_props()
    draw_loaf()
    draw_robot()
    draw_flour_cloud()
    png = encode_png(downsample())
    os.makedirs("/output", exist_ok=True)
    with open("/output/entry.png", "wb") as f:
        f.write(png)
    print(f"wrote /output/entry.png: {len(png)} bytes, {W}x{H}")


if __name__ == "__main__":
    main()
