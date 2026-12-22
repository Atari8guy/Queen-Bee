#!/usr/bin/env python3
"""Board data generator for Queen Bee, Apple II hi-res version.

Reuses the board geometry (96 points, start formations, cursor tables) from
../src/gen_board.py and produces Apple-specific data:

  - BMAP: the empty board as a linear 40x192 hi-res image (copied to $2000 by row tables)
  - YLO/YHI: hi-res row addresses, TXTL/TXTH: text row addresses
  - VX/VY: byte column and top line of each point's 14x10 pixel cell
  - glyphs (bees, cursor, selection) with hi-res palette bits
  - speaker tone tables (move buzz, capture buzz, beep, fanfare)

Hi-res colours: a lit pixel is violet (even x) or green (odd x) when the byte's
bit 7 is 0, blue (even x) or orange (odd x) when it is 1; two lit neighbours are white.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import gen_board as G  # noqa: E402

CELLH = 10
CLOCK = 1023000            # Apple II CPU clock (Hz)
TONE_OVH = 19              # TONE loop overhead per half cycle (cycles)
TONE_LOOP = 9              # TONE delay loop cycles per count
FRAME = CLOCK / 60.0

# player colours: (palette bit, pixel parity) - P1 orange, P2 blue, P3 green, P4 violet
PCOL = [(1, 1), (1, 0), (0, 1), (0, 0)]

# 7 colour pixels x 10 lines. B = player colour, W = white, L = black, . = see-through
BEE = {
    1: ["W..W..W", "WWWWWWW", ".BBBBB.", "BBBBBBB", "BBBBBBB", "BBBBBBB",
        "BBBBBBB", "BBBBBBB", ".BBBBB.", "..BBB.."],                       # queen: crown
    2: [".......", ".......", ".......", "..BBB..", ".BBBBB.", ".BBBBB.",
        ".BBBBB.", "..BBB..", ".......", "......."],                       # worker: small
    3: [".......", ".W...W.", "..W.W..", ".BBBBB.", "BBBBBBB", "LLLLLLL",
        "BBBBBBB", "LLLLLLL", ".BBBBB.", "...W..."],                       # warrior: striped
}
CURSOR = ["WWWWWWW", "W.....W", "W.....W", "W.....W", "W.....W", "W.....W",
          "W.....W", "W.....W", "W.....W", "WWWWWWW"]               # box, blinks in TWAIT
SELECT = ["WWWWWWW", ".......", ".......", ".......", ".......", ".......",
          ".......", ".......", ".......", "WWWWWWW"]


def glyph(rows, colour=None, odd=False):
    """-> 40 bytes: per line d0, d1, keep0, keep1 (screen = screen AND keep OR data).
    odd=True: the cell starts on an odd pixel (odd byte column), which swaps parity."""
    out = []
    for r in rows:
        data = [0, 0]
        keep = [0xFF, 0xFF]
        touched = [False, False]
        for j, ch in enumerate(r):
            if ch == '.':
                continue
            for k in (0, 1):                       # the two hi-res pixels of colour pixel j
                px = 2 * j + k
                b, bit = divmod(px, 7)
                touched[b] = True
                keep[b] &= ~(1 << bit) & 0xFF
                absparity = (px + (1 if odd else 0)) & 1
                on = False
                if ch == 'W':
                    on = True
                elif ch == 'B':
                    on = absparity == colour[1]
                if on:
                    data[b] |= 1 << bit
        for b in (0, 1):
            if touched[b] and colour is not None:
                keep[b] &= 0x7F                     # the bee sets this byte's palette bit
                data[b] |= colour[0] << 7
        out += [data[0], data[1], keep[0], keep[1]]
    return out


def piece_table():
    tab = []
    for o in range(4):                 # 0-11: (owner-1)*3 + type-1, cell on an even column
        for t in (1, 2, 3):
            tab.append(glyph(BEE[t], PCOL[o]))
    tab.append(glyph(CURSOR))          # 12
    tab.append(glyph(SELECT))          # 13
    for o in range(4):                 # 14-17: queens for the hive centre (odd column)
        tab.append(glyph(BEE[1], PCOL[o], odd=True))
    return tab


def hires_row_addr(y):
    return 0x2000 + (y & 7) * 0x400 + ((y >> 3) & 7) * 0x80 + (y >> 6) * 0x28


def text_row_addr(r):
    return 0x400 + (r & 7) * 0x80 + (r >> 3) * 0x28


def board_bitmap(hexidx, nb, cen, hive_i):
    W, H = 280, 192
    white = [[False] * W for _ in range(H)]

    def put(x, y):
        x &= ~1                                           # whole colour-pixel pair = white
        if 0 <= x < W - 1 and 0 <= y < H:
            white[y][x] = white[y][x + 1] = True

    def line(x0, y0, x1, y1):
        dx, sx = abs(x1 - x0), (1 if x0 < x1 else -1)
        dy, sy = -abs(y1 - y0), (1 if y0 < y1 else -1)
        err = dx + dy
        while True:
            put(x0, y0)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    # hive: the centre hexagon filled white with black honeycomb rings
    poly = [cen[v] for v in hexidx[hive_i]]
    hx = sum(p[0] for p in poly) / 6.0
    hy = sum(p[1] for p in poly) / 6.0

    def inside(X, Y):
        sgn = 0
        for i in range(6):
            x1, y1 = poly[i]
            x2, y2 = poly[(i + 1) % 6]
            c = (x2 - x1) * (Y - y1) - (y2 - y1) * (X - x1)
            if c != 0:
                if sgn == 0:
                    sgn = 1 if c > 0 else -1
                elif (c > 0) != (sgn > 0):
                    return False
        return True
    for y in range(H):
        for x in range(0, W, 2):
            if inside(x + 1, y):
                d = math.hypot((x + 1 - hx) / 15.0, (y - hy) / 8.5)
                ring = 0.70 <= d < 0.88 or 0.34 <= d < 0.52
                if not ring:
                    white[y][x] = white[y][x + 1] = True
    for a in range(96):
        for b in nb[a]:
            if b > a:
                line(*cen[a], *cen[b])
    bmp = bytearray(40 * H)
    for y in range(H):
        for i in range(40):
            v = 0
            for bit in range(7):
                if white[y][i * 7 + bit]:
                    v |= 1 << bit
            bmp[y * 40 + i] = v
    return bmp, (hx, hy)


def tone(freq, frames):
    """-> (loop count P, number of half cycles N) for the TONE routine."""
    half = CLOCK / (2.0 * freq)
    p = int(round((half - TONE_OVH) / TONE_LOOP))
    assert 1 <= p <= 255, (freq, p)
    n = int(round(2 * freq * frames / 60.0))
    return p, max(1, n)


def generate():
    hexes, allv, hexidx, nb = G.build_board()
    opts = G.markers(hexes, allv, hexidx, nb)
    forms = G.choose_formations(opts)
    tabs = G.cursor_tables(allv, nb)

    # same byte grid as the Atari version: point cells on even byte columns 6..36
    Rs = sorted({R for R, C in allv})
    Cs = sorted({C for R, C in allv})
    vx, vy, cen = [], [], []
    for R, C in allv:
        xi, yi = Cs.index(C), Rs.index(R)
        bx, top = 6 + 2 * xi, 5 + 12 * yi
        vx.append(bx)
        vy.append(top)
        cen.append((bx * 7 + 6, top + 5))            # centre of the 14x10 cell
    hive_i = hexes.index((3, 5))
    hive_hex = hexidx[hive_i]
    bmp, (hx, hy) = board_bitmap(hexidx, nb, cen, hive_i)
    # 96: turn indicator (left margin), 97: hive centre (odd column, uses glyphs 14-17)
    hive_col = int(round((hx - 6) / 7.0))
    vx += [0, hive_col]
    vy += [5, int(round(hy)) - 5]
    assert hive_col % 2 == 1, hive_col
    assert all(c % 2 == 0 for c in vx[:97]), "point cells must start on even columns"

    # WASD alone must reach every neighbour from every point
    for v in range(96):
        reach = {tabs[k][v] for k in (0, 2, 4, 6)} - {0xFF}
        assert set(nb[v]) <= reach, ("WASD cannot reach all neighbours of", v)

    hiveflags = [1 if v in hive_hex else 0 for v in range(96)]
    dist = [255] * 96
    q = list(hive_hex)
    for v in q:
        dist[v] = 0
    while q:
        v = q.pop(0)
        for n in nb[v]:
            if dist[n] == 255:
                dist[n] = dist[v] + 1
                q.append(n)

    L = ["; ---- generated by gen_apple.py : Apple II board tables (do not edit by hand) ----"]
    emit = G.emit_bytes
    for k in range(3):
        L += emit("NB%d" % k, [nb[v][k] if len(nb[v]) > k else 0xFF for v in range(96)])
    L += emit("VX", vx)
    L += emit("VY", vy)
    boff = [vy[v] * 40 + vx[v] for v in range(98)]
    L += emit("VOFFL", [o & 0xFF for o in boff])
    L += emit("VOFFH", [o >> 8 for o in boff])
    for k in range(8):
        L += emit("CN%d" % k, tabs[k])
    L.append("CNTAB")
    L.append("    .word " + ",".join("CN%d" % k for k in range(8)))
    formc = []
    for n in (2, 3, 4):
        for p in range(4):
            formc += forms[n][p] if p < n else [0] * 8
    L += emit("FORMC", formc)
    L += emit("FORMT", G.FORMT)
    L += emit("HIVEF", hiveflags)
    L += emit("DIST", dist)
    L += emit("YLO", [hires_row_addr(y) & 0xFF for y in range(192)])
    L += emit("YHI", [hires_row_addr(y) >> 8 for y in range(192)])
    L += emit("TXTL", [text_row_addr(r) & 0xFF for r in range(24)])
    L += emit("TXTH", [text_row_addr(r) >> 8 for r in range(24)])

    # sound: move buzz (12 steps), capture buzz (12 steps), beep, fanfare
    def atari_freq(n):
        return 63921.0 / (2 * (n + 1))
    buzz = [tone(atari_freq(50 + (i & 1) * 8 - i), 1) for i in range(12)]
    cbuzz = [tone(atari_freq(110 + (i & 1) * 8 - i), 1) for i in range(12)]
    L += emit("BZP", [p for p, n in buzz] + [p for p, n in cbuzz])
    L += emit("BZNL", [n & 0xFF for p, n in buzz] + [n & 0xFF for p, n in cbuzz])
    L += emit("BZNH", [n >> 8 for p, n in buzz] + [n >> 8 for p, n in cbuzz])
    bp, bn = tone(atari_freq(120), 6)
    L += emit("BEEPT", [bp, bn & 0xFF, bn >> 8])
    notes = [(523.25, 8), (659.26, 8), (783.99, 8), (1046.5, 16), (783.99, 6), (1046.5, 28)]
    tune = []
    for f, d in notes:
        p, n = tone(f, d)
        tune += [p, n & 0xFF, n >> 8]
    L += emit("TUNE", tune + [0])

    pt = piece_table()
    L.append("PIECEPTR")
    L.append("    .word " + ",".join("PT%d" % i for i in range(len(pt))))
    for i, p in enumerate(pt):
        L += emit("PT%d" % i, p)
    L += emit("BMAP", list(bmp))
    info = dict(allv=allv, nb=nb, forms=forms, hive=hive_hex, vx=vx, vy=vy,
                bmp=bytes(bmp), glyphs=pt, boff=boff)
    return "\n".join(L) + "\n", info


if __name__ == "__main__":
    text, info = generate()
    out = sys.argv[1] if len(sys.argv) > 1 else "aqbdata.asm"
    with open(out, "w") as f:
        f.write(text)
    print("wrote", out, "- hive centre column", info['vx'][97])
