#!/usr/bin/env python3
"""One square cartoon: a golden retriever denying everything.

Stdlib only. Draws the whole scene procedurally on a supersampled
pixel buffer, box-downscales it, and writes /output/entry.png.
Fixed seed, no clock, no network: every run is byte-identical.
"""

import math
import os
import random
import struct
import zlib

W = 1024
SS = 2
OUT = os.path.join(os.environ.get("OUTPUT_DIR", "/output"), "entry.png")

INK = (58, 36, 21)
WALL = (243, 226, 193)
WALL_SHADE = (232, 210, 172)
FLOOR = (176, 122, 74)
FLOOR_DARK = (146, 96, 54)
TEAL = (20, 85, 90)
TEAL_LIGHT = (31, 110, 114)
TEAL_DARK = (13, 60, 66)
TEAL_UNDER = (96, 160, 158)
CAVITY = (24, 30, 30)
GOLD = (232, 163, 61)
GOLD_LIGHT = (246, 190, 92)
GOLD_DARK = (196, 122, 38)
EAR = (176, 102, 34)
CREAM = (252, 238, 205)
FLUFF = (255, 252, 246)
FLUFF_SHADE = (214, 208, 196)
NOSE = (40, 26, 22)
FRAME_WOOD = (110, 72, 40)


class Canvas:
    """Tiny RGB rasterizer working in 1024-space, stored at SS scale."""

    def __init__(self):
        self.w = W * SS
        self.px = bytearray(self.w * self.w * 3)

    def _set(self, x, y, rgb):
        if 0 <= x < self.w and 0 <= y < self.w:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(rgb)

    def fill_all(self, rgb):
        self.px[:] = bytes(rgb) * (self.w * self.w)

    def rect(self, x0, y0, x1, y1, rgb):
        xa, xb = int(x0 * SS), int(x1 * SS)
        ya, yb = int(y0 * SS), int(y1 * SS)
        row = bytes(rgb) * max(0, xb - xa)
        for y in range(max(0, ya), min(self.w, yb)):
            i = (y * self.w + max(0, xa)) * 3
            self.px[i:i + len(row)] = row

    def ellipse(self, cx, cy, rx, ry, rgb, outline=None, ow=0):
        if outline is not None and ow > 0:
            self.ellipse(cx, cy, rx + ow, ry + ow, outline)
        ya = int((cy - ry) * SS)
        yb = int((cy + ry) * SS)
        for y in range(ya, yb + 1):
            t = ((y / SS) - cy) / ry
            if abs(t) > 1:
                continue
            half = rx * math.sqrt(1 - t * t)
            xa = int((cx - half) * SS)
            xb = int((cx + half) * SS)
            if xb < xa:
                continue
            row = bytes(rgb) * (xb - xa + 1)
            yy = min(max(y, 0), self.w - 1)
            i = (yy * self.w + max(0, xa)) * 3
            self.px[i:i + len(row)] = row

    def polygon(self, pts, rgb, outline=None, ow=0):
        ys = [p[1] for p in pts]
        ya, yb = int(min(ys) * SS), int(max(ys) * SS)
        n = len(pts)
        for y in range(ya, yb + 1):
            fy = y / SS
            hits = []
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= fy < y1) or (y1 <= fy < y0):
                    hits.append(x0 + (fy - y0) * (x1 - x0) / (y1 - y0))
            hits.sort()
            for k in range(0, len(hits) - 1, 2):
                xa, xb = int(hits[k] * SS), int(hits[k + 1] * SS)
                if xb < xa:
                    continue
                row = bytes(rgb) * (xb - xa + 1)
                yy = min(max(y, 0), self.w - 1)
                i = (yy * self.w + max(0, xa)) * 3
                self.px[i:i + len(row)] = row
        if outline is not None and ow > 0:
            self.stroke(pts + [pts[0]], outline, ow)

    def stamp(self, cx, cy, r, rgb):
        self.ellipse(cx, cy, r, r, rgb)

    def stroke(self, pts, rgb, width):
        r = width / 2.0
        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            steps = max(2, int(math.hypot(x1 - x0, y1 - y0) * SS / 2))
            for s in range(steps + 1):
                t = s / steps
                self.stamp(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, rgb)

    def rounded(self, x0, y0, x1, y1, rad, rgb, outline=None, ow=0):
        pts = []
        for cx, cy, a0 in ((x1 - rad, y0 + rad, -90), (x1 - rad, y1 - rad, 0),
                           (x0 + rad, y1 - rad, 90), (x0 + rad, y0 + rad, 180)):
            for k in range(9):
                a = math.radians(a0 + k * 11.25)
                pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
        self.polygon(pts, rgb, outline, ow)

    def downscale(self):
        out = bytearray(W * W * 3)
        sw = self.w
        for y in range(W):
            for x in range(W):
                r = g = b = 0
                for dy in range(SS):
                    base = ((y * SS + dy) * sw + x * SS) * 3
                    for dx in range(SS):
                        i = base + dx * 3
                        r += self.px[i]
                        g += self.px[i + 1]
                        b += self.px[i + 2]
                j = (y * W + x) * 3
                n = SS * SS
                out[j] = r // n
                out[j + 1] = g // n
                out[j + 2] = b // n
        return bytes(out)


def bez(p0, p1, p2, p3, steps=24):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def blob_points(cx, cy, rx, ry, wobble, rng, lobes=9):
    pts = []
    phase = rng.uniform(0, 6.28)
    for i in range(48):
        a = i / 48 * 2 * math.pi
        k = 1 + wobble * math.sin(lobes * a + phase)
        pts.append((cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
    return pts


def fluff_puff(c, cx, cy, r, rng):
    """One cloud of stuffing: shaded rim, bright top, ink-free edge."""
    bumps = []
    for _ in range(7):
        a = rng.uniform(0, 6.28)
        d = rng.uniform(0, r * 0.55)
        bumps.append((cx + d * math.cos(a), cy + d * math.sin(a) * 0.7,
                      r * rng.uniform(0.42, 0.68)))
    for bx, by, br in bumps:
        c.ellipse(bx, by + br * 0.22, br, br * 0.82, FLUFF_SHADE)
    for bx, by, br in bumps:
        c.ellipse(bx, by, br, br * 0.82, FLUFF)


def room(c):
    c.fill_all(WALL)
    c.rect(0, 788, W, W, FLOOR)
    for i in range(6):
        y = 816 + i * 36
        c.stroke([(0, y), (W, y)], FLOOR_DARK, 3)
    for x in (140, 430, 720, 950):
        c.stroke([(x, 788), (x - 60, W)], FLOOR_DARK, 3)
    c.rect(0, 756, W, 792, (250, 242, 224))
    c.stroke([(0, 756), (W, 756)], INK, 4)
    c.stroke([(0, 792), (W, 792)], INK, 4)


def crooked_frame(c):
    cx, cy, ang = 196, 232, math.radians(-10)
    ca, sa = math.cos(ang), math.sin(ang)

    def rot(x, y):
        return (cx + x * ca - y * sa, cy + x * sa + y * ca)

    outer = [rot(-118, -88), rot(118, -88), rot(118, 88), rot(-118, 88)]
    c.polygon(outer, FRAME_WOOD, INK, 6)
    inner = [rot(-96, -66), rot(96, -66), rot(96, 66), rot(-96, 66)]
    c.polygon(inner, (168, 205, 220))
    hill = [rot(-96, 66), rot(-40, 6), rot(10, 40), rot(55, -2), rot(96, 34), rot(96, 66)]
    c.polygon(hill, (110, 168, 96))
    sun = rot(58, -38)
    c.ellipse(sun[0], sun[1], 24, 24, (250, 205, 84), INK, 4)


def sofa(c):
    # backrest and its two intact side cushions
    c.rounded(84, 386, 940, 714, 54, TEAL_DARK, INK, 7)
    c.rounded(116, 416, 402, 668, 40, TEAL, INK, 6)
    c.rounded(622, 416, 908, 668, 40, TEAL, INK, 6)
    c.rounded(140, 440, 378, 640, 32, TEAL_LIGHT)
    c.rounded(646, 440, 884, 640, 32, TEAL_LIGHT)
    # seat base front
    c.rounded(112, 692, 912, 862, 36, TEAL, INK, 7)
    c.stroke([(140, 806), (884, 806)], TEAL_DARK, 5)
    # intact side seat cushions
    c.rounded(192, 640, 414, 728, 30, TEAL_LIGHT, INK, 6)
    c.rounded(610, 640, 832, 728, 30, TEAL_LIGHT, INK, 6)
    # arms
    c.rounded(42, 516, 200, 846, 58, TEAL, INK, 7)
    c.rounded(824, 516, 982, 846, 58, TEAL, INK, 7)
    c.ellipse(121, 548, 72, 34, TEAL_LIGHT, INK, 5)
    c.ellipse(903, 548, 72, 34, TEAL_LIGHT, INK, 5)
    # little wooden feet
    c.rect(120, 856, 158, 892, FRAME_WOOD)
    c.rect(866, 856, 904, 892, FRAME_WOOD)


def burst_cushion(c, rng):
    # dark hollow where the middle cushion used to be, wide enough
    # that its black wedges still show beside the dog
    c.ellipse(512, 688, 212, 84, CAVITY, INK, 6)
    # torn fabric flaps peeled back and curling away on both sides
    for side in (-1, 1):
        # one half of the split cushion, tipped outward like a banana
        # peel: thick slab, jagged torn edge facing the dog, the pale
        # foam core exposed along the tear
        cx, cy = 512 + side * 218, 676
        ang = math.radians(side * 24)
        ca, sa = math.cos(ang), math.sin(ang)

        def rot(x, y, cx=cx, cy=cy, ca=ca, sa=sa):
            return (cx + x * ca - y * sa, cy + x * sa + y * ca)

        slab = [rot(-side * 118, -52), rot(side * 104, -58),
                rot(side * 128, -18), rot(side * 128, 34),
                rot(side * 100, 60), rot(-side * 104, 56)]
        torn = []
        for i in range(7):
            t = i / 6
            torn.append(rot(-side * (104 + (22 if i % 2 else 0)),
                            56 - 108 * t))
        c.polygon(slab + torn, TEAL, INK, 7)
        top = [rot(-side * 104, -40), rot(side * 96, -46),
               rot(side * 112, -14), rot(-side * 96, -6)]
        c.polygon(top, TEAL_LIGHT)
        foam = []
        for i in range(7):
            t = i / 6
            foam.append(rot(-side * (76 + (20 if i % 2 else 0)),
                            50 - 96 * t))
        foam += [rot(-side * 122, -46), rot(-side * 126, 54)]
        c.polygon(foam, (250, 232, 178), INK, 5)
        for i in range(1, 6, 2):
            x0, y0 = torn[i]
            c.stroke([(x0, y0), (x0 - side * 20, y0 - 10)],
                     (250, 240, 200), 5)
    # stuffing boiling out of the hollow, behind the dog
    for cx, cy, r in ((372, 656, 66), (652, 656, 66), (440, 612, 56),
                      (584, 612, 56), (512, 600, 60),
                      (330, 700, 52), (694, 700, 52)):
        fluff_puff(c, cx, cy, r, rng)
    # one cushion spring has escaped and stands boinging by the dog
    coil = []
    for i in range(41):
        t = i / 40
        coil.append((306 + 24 * math.sin(t * 22), 740 - 150 * t))
    c.stroke(coil, (110, 114, 122), 7)
    c.ellipse(306, 584, 28, 11, (110, 114, 122), INK, 4)


def retriever(c, rng):
    # feathery tail plume curling up over the right seat cushion
    tail = bez((604, 780), (716, 766), (812, 706), (822, 622))
    tail += bez((822, 622), (788, 688), (700, 736), (600, 726))[1:]
    c.polygon(tail, GOLD_LIGHT, INK, 6)
    for t in (0.25, 0.5, 0.75):
        i = int(t * 24)
        x, y = tail[i]
        c.stroke([(x, y), (x - 44, y + 30)], GOLD_DARK, 5)

    # haunches the dog is planted on
    c.ellipse(404, 748, 104, 88, GOLD, INK, 7)
    c.ellipse(620, 748, 104, 88, GOLD, INK, 7)
    c.ellipse(372, 806, 66, 34, GOLD_LIGHT, INK, 6)
    c.ellipse(652, 806, 66, 34, GOLD_LIGHT, INK, 6)

    # upright torso, chest pushed out
    torso = []
    torso += bez((512, 452), (404, 470), (372, 600), (388, 742))
    torso += bez((388, 742), (430, 800), (594, 800), (636, 742))[1:]
    torso += bez((636, 742), (652, 600), (620, 470), (512, 452))[1:]
    c.polygon(torso, GOLD, INK, 7)

    # front legs straight and prim; their tops hide under the blaze
    for x0 in (440, 524):
        c.rounded(x0, 580, x0 + 60, 806, 26, GOLD_LIGHT, INK, 6)
    # pale chest blaze over the leg tops
    blaze = blob_points(512, 590, 68, 104, 0.10, rng, lobes=7)
    c.polygon(blaze, CREAM)

    # big floppy ears first so the skull overlaps their tops
    for side in (-1, 1):
        ear = []
        ear += bez((512 + side * 84, 268), (512 + side * 196, 284),
                   (512 + side * 214, 440), (512 + side * 172, 540))
        ear += bez((512 + side * 172, 540), (512 + side * 112, 556),
                   (512 + side * 92, 456), (512 + side * 90, 356))[1:]
        ear += bez((512 + side * 90, 356), (512 + side * 90, 300),
                   (512 + side * 84, 278), (512 + side * 84, 268))[1:]
        c.polygon(ear, EAR, INK, 7)
        for k in range(3):
            wave = bez((512 + side * (128 + k * 22), 336 + k * 10),
                       (512 + side * (158 + k * 20), 420),
                       (512 + side * (150 + k * 16), 486),
                       (512 + side * (124 + k * 14), 522))
            c.stroke(wave, GOLD_DARK, 6)

    # skull
    c.ellipse(512, 376, 140, 124, GOLD, INK, 7)
    c.ellipse(512, 300, 104, 62, GOLD_LIGHT)

    # muzzle
    c.ellipse(512, 452, 88, 64, CREAM, INK, 6)
    c.ellipse(512, 424, 42, 28, NOSE)
    c.ellipse(496, 414, 13, 8, (120, 96, 88))
    c.stroke([(512, 450), (512, 468)], INK, 5)
    # dead-flat mouth, one corner barely lifted: total denial
    mouth = bez((468, 488), (496, 492), (534, 490), (558, 480))
    c.stroke(mouth, INK, 6)

    # eyes at half mast: lids lowered over the top half of each eye,
    # pupils level with the viewer, brows raised in pure innocence
    for side in (-1, 1):
        ex = 512 + side * 56
        c.ellipse(ex, 382, 20, 21, (255, 255, 255), INK, 5)
        c.ellipse(ex, 390, 10, 12, NOSE)
        c.ellipse(ex - 4, 385, 3, 4, (255, 255, 255))
        lid = [(ex - 22, 380), (ex - 20, 362), (ex, 354), (ex + 20, 362),
               (ex + 22, 380), (ex + 10, 372), (ex - 10, 372)]
        c.polygon(lid, GOLD)
        c.stroke([(ex - 23, 378), (ex - 8, 371), (ex + 10, 371),
                  (ex + 23, 377)], INK, 7)
        # brows lifted high and nearly flat: who, me?
        brow = bez((ex - 24, 322), (ex - 6, 313), (ex + 12, 313),
                   (ex + 26, 320))
        c.stroke(brow, GOLD_DARK, 7)


def fluff_everywhere(c, rng):
    # mound burying the seat front and the dog's base
    mound = [(210, 800, 66), (300, 826, 78), (402, 842, 84), (512, 852, 92),
             (622, 842, 84), (724, 826, 78), (814, 800, 66),
             (258, 756, 54), (766, 756, 54), (356, 792, 60), (668, 792, 60)]
    for cx, cy, r in mound:
        fluff_puff(c, cx, cy, r, rng)
    # drifts spilling onto the floor
    for cx, cy, r in ((150, 926, 66), (282, 950, 76), (420, 968, 80),
                      (560, 972, 82), (700, 962, 78), (836, 940, 70),
                      (940, 912, 54), (96, 884, 46), (512, 922, 54)):
        fluff_puff(c, cx, cy, r, rng)
    # tufts parked on both armrests
    fluff_puff(c, 118, 520, 44, rng)
    fluff_puff(c, 906, 520, 44, rng)
    # airborne drift, kept clear of the face
    placed = 0
    while placed < 30:
        x = rng.uniform(50, 974)
        y = rng.uniform(60, 720)
        if 350 < x < 674 and 210 < y < 770:
            continue
        r = rng.uniform(13, 34)
        fluff_puff(c, x, y, r, rng)
        placed += 1
    # the evidence the dog is ignoring: crown, ear, nose
    fluff_puff(c, 512, 244, 52, rng)
    fluff_puff(c, 356, 470, 30, rng)
    fluff_puff(c, 572, 428, 20, rng)


def front_paws(c):
    """Prim paws planted on top of the fluff mound, side by side."""
    for x0 in (440, 524):
        c.ellipse(x0 + 30, 838, 40, 24, CREAM, INK, 6)
        for dx in (-14, 14):
            c.stroke([(x0 + 30 + dx, 846), (x0 + 30 + dx, 858)], INK, 4)


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(W):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(
            ">I", zlib.crc32(body) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    rng = random.Random(20261215)
    c = Canvas()
    room(c)
    crooked_frame(c)
    sofa(c)
    burst_cushion(c, rng)
    retriever(c, rng)
    fluff_everywhere(c, rng)
    front_paws(c)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    write_png(OUT, c.downscale())


if __name__ == "__main__":
    main()
