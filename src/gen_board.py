#!/usr/bin/env python3
"""Board data generator for Queen Bee (Atari 8-bit, GRAPHICS 8).

Board: hexagonal board of 37 hexes (radius 3). Bees sit on the 96 hex vertices.
Each vertex has 2 or 3 neighbours along hex edges.

Coordinates are (R, C) in 'text units' taken from the rules' ASCII diagram:
  horizontal edge = 4 columns, diagonal edge = (3 rows, 3 columns).
A hex with centre (R, C) has vertices, in cyclic order:
  top-left, top-right, right, bottom-right, bottom-left, left.
"""
import math

ANGLES = [90, 30, -30, -90, -150, 150]        # Queen start markers (6 on board)
CFG = {2: [0, 3], 3: [0, 2, 4], 4: [1, 2, 4, 5]}   # marker indices per player count
FORMT = [1, 2, 3, 3, 3, 2, 2, 2]               # type per formation slot (see formation())
STICKMAP = {7: 0, 6: 1, 14: 2, 10: 3, 11: 4, 9: 5, 13: 6, 5: 7}  # STICK value -> dir 0..7 (E,NE,N,...)

DIG = [[0x18, 0x38, 0x18, 0x18, 0x18, 0x18, 0x7E, 0x00],
       [0x3C, 0x66, 0x06, 0x0C, 0x18, 0x30, 0x7E, 0x00],
       [0x3C, 0x66, 0x06, 0x1C, 0x06, 0x66, 0x3C, 0x00],
       [0x0C, 0x1C, 0x3C, 0x6C, 0x7E, 0x0C, 0x0C, 0x00]]
LET = [[0x3C, 0x66, 0x66, 0x66, 0x66, 0x3C, 0x0E, 0x00],   # Q queen
       [0xC3, 0xC3, 0xC3, 0xDB, 0xDB, 0xFF, 0x66, 0x00],   # W worker
       [0x7E, 0x60, 0x60, 0x7C, 0x60, 0x60, 0x60, 0x00]]   # F warrior


def build_board():
    hexes = []
    for m in range(-3, 4):
        n = 7 - abs(m)
        R0 = 3 if m % 2 == 0 else 6
        kmin = -(n // 2)
        for k in range(kmin, kmin + n):
            hexes.append((R0 + 6 * k, 5 + 7 * m))
    assert len(hexes) == 37
    hv = [[(R - 3, C - 2), (R - 3, C + 2), (R, C + 5), (R + 3, C + 2), (R + 3, C - 2), (R, C - 5)]
          for (R, C) in hexes]
    allv = sorted({v for vs in hv for v in vs})
    assert len(allv) == 96, len(allv)
    idx = {v: i for i, v in enumerate(allv)}
    nb = [set() for _ in allv]
    hexidx = []
    for vs in hv:
        ids = [idx[v] for v in vs]
        hexidx.append(ids)
        for i in range(6):
            a, b = ids[i], ids[(i + 1) % 6]
            nb[a].add(b)
            nb[b].add(a)
    nb = [sorted(s) for s in nb]
    assert all(len(s) in (2, 3) for s in nb)
    return hexes, allv, hexidx, nb


def formation_options(M, hexes, hexidx, nb):
    """Queen on vertex M. Pattern = middle hex of a 3-hex column, as in the rules diagram:
    queen M; workers on the two hex vertices next to M; warriors on the three far vertices;
    workers on the outer neighbours of the two near vertices."""
    opts = []
    for hi, ids in enumerate(hexidx):
        if M not in ids:
            continue
        p = ids.index(M)
        L = [ids[(p + j) % 6] for j in range(6)]
        H = set(ids)
        o1 = [n for n in nb[L[1]] if n not in H]
        o5 = [n for n in nb[L[5]] if n not in H]
        if len(o1) != 1 or len(o5) != 1:
            continue
        f = [M, L[1], L[2], L[3], L[4], L[5], o1[0], o5[0]]
        if len(set(f)) != 8:
            continue
        cR, cC = hexes[hi]
        score = math.hypot(cC - 5, -2 * (cR - 3))   # prefer the column pointing inward
        opts.append((score, f))
    return sorted(opts, key=lambda t: t[0])


def markers(hexes, allv, hexidx, nb):
    """Returns, per angle index, the list of candidate formations (best first)."""
    deg2 = [i for i in range(96) if len(nb[i]) == 2]     # outer boundary vertices
    res, used = [], set()
    for th in ANGLES:
        dx, dy = math.cos(math.radians(th)), math.sin(math.radians(th))

        def proj(i):
            R, C = allv[i]
            return C * dx + (-2 * R) * dy
        for c in sorted(deg2, key=lambda i: -proj(i)):
            if c in used:
                continue
            opts = formation_options(c, hexes, hexidx, nb)
            if opts:
                res.append([f for _, f in opts])
                used.add(c)
                break
        else:
            raise SystemExit('no marker for angle %d' % th)
    return res


def choose_formations(opts_by_marker):
    """For each player count, pick one formation per player (disjoint), preferring best scores."""
    chosen = {}
    for n, mk in CFG.items():
        def bt(i, used, acc):
            if i == len(mk):
                return acc
            for f in opts_by_marker[mk[i]]:
                if not used.intersection(f):
                    r = bt(i + 1, used | set(f), acc + [f])
                    if r is not None:
                        return r
            return None
        r = bt(0, set(), [])
        assert r is not None, "no disjoint formations for %d players" % n
        chosen[n] = r
    return chosen


def cursor_tables(allv, nb):
    tabs = [[0xFF] * 96 for _ in range(8)]
    for v in range(96):
        R, C = allv[v]
        for k in range(8):
            best = None
            for n in nb[v]:
                Rn, Cn = allv[n]
                ang = math.degrees(math.atan2(-2 * (Rn - R), Cn - C))
                diff = abs((ang - 45 * k + 180) % 360 - 180)
                if diff <= 67.5 and (best is None or diff < best[0]):
                    best = (diff, n)
            if best:
                tabs[k][v] = best[1]
    return tabs


def layout(allv):
    Rs = sorted({R for R, C in allv})
    Cs = sorted({C for R, C in allv})
    assert len(Rs) <= 15 and len(Cs) <= 16, (len(Rs), len(Cs))
    off, cen = [], []
    for R, C in allv:
        yi, xi = Rs.index(R), Cs.index(C)
        bx, top = 6 + 2 * xi, 5 + 12 * yi
        off.append(top * 40 + bx)
        cen.append((bx * 8 + 8, top + 5))
    return off, cen


# ---- GTIA mode 10 (80x192, 9 colours), cells are 4 pixels x 10 lines ------
# pixel values: 0 surround + border + honey rings (PCOLR0), 1-3 players 1-3 (PCOLR1-3),
# 4 lines/stripes (COLOR0), 5 hive / crown (COLOR1), 6 white highlight (COLOR2),
# 7 player 4 (COLOR3), 8 hex fill (COLBK)
CELLH = 10
PVAL = [1, 2, 3, 7]
BEE = {
    1: ["G..G", "GGGG", "BBBB", "BBBB", "BBBB", "BBBB", "BBBB", "BBBB", ".BB.", "...."],  # queen: crown, big
    2: ["....", "....", "....", "....", ".BB.", "BBBB", ".BB.", "....", "....", "...."],  # worker: small
    3: ["....", "L..L", ".BB.", "BBBB", "LLLL", "BBBB", "LLLL", ".BB.", ".LL.", "...."],  # warrior: striped
}
CURSOR = ["W..W", "W..W", "....", "....", "....", "....", "....", "....", "W..W", "W..W"]
SELECT = ["WWWW", "....", "....", "....", "....", "....", "....", "....", "....", "WWWW"]


def glyph(rows, body=None):
    """-> 32 bytes: per row d0, d1, keep0, keep1 (screen = screen AND keep OR data)."""
    out = []
    for r in rows:
        vals = []
        for ch in r:
            vals.append({'.': None, 'B': body, 'L': 4, 'G': 5, 'W': 6}[ch])
        d, k = [], []
        for i in (0, 2):
            hi, lo = vals[i], vals[i + 1]
            d.append(((hi or 0) << 4) | (lo or 0))
            k.append((0 if hi is not None else 0xF0) | (0 if lo is not None else 0x0F))
        out += [d[0], d[1], k[0], k[1]]
    return out


def piece_table():
    tab = []
    for o in range(4):                 # index o*3 + t-1
        for t in (1, 2, 3):
            tab.append(glyph(BEE[t], PVAL[o]))
    tab.append(glyph(CURSOR))          # 12
    tab.append(glyph(SELECT))          # 13
    return tab


def bitmap(hexes_v, nb, cen, hive_idx):
    """hexes_v: list of 6-vertex lists. Returns 7680 bytes in mode-10 nibble format."""
    W, H = 80, 192
    pix = [[0] * W for _ in range(H)]

    def inside(poly, X, Y):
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
    polys = [[cen[v] for v in vs] for vs in hexes_v]
    hive_poly = polys[hive_idx]
    hx = sum(p[0] for p in hive_poly) / 6.0
    hy = sum(p[1] for p in hive_poly) / 6.0
    for y in range(H):
        for x in range(W):
            X = 4 * x + 2
            for hi, poly in enumerate(polys):
                if inside(poly, X, y):
                    pix[y][x] = 5 if hi == hive_idx else 8
                    break
    # honey rings inside the hive hex: yellow fill, orange rings, dark centre
    for y in range(H):
        for x in range(W):
            if pix[y][x] != 5:
                continue
            d = math.hypot((4 * x + 2 - hx) / 14.0, (y - hy) / 8.5)
            if 0.72 <= d < 0.95 or 0.36 <= d < 0.55:
                pix[y][x] = 0
            elif d < 0.18:
                pix[y][x] = 4

    def put(X, Y):
        x = X // 4
        if 0 <= x < W and 0 <= Y < H:
            pix[Y][x] = 4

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
    for a in range(96):
        for b in nb[a]:
            if b > a:
                line(*cen[a], *cen[b])
    bmp = bytearray(7680)
    for y in range(H):
        for i in range(40):
            bmp[y * 40 + i] = (pix[y][2 * i] << 4) | pix[y][2 * i + 1]
    return bmp, (int(hx), int(hy))


def emit_bytes(name, vals):
    out = [name]
    for i in range(0, len(vals), 16):
        out.append("    .byte " + ",".join("$%02X" % v for v in vals[i:i + 16]))
    return out


def generate():
    hexes, allv, hexidx, nb = build_board()
    opts = markers(hexes, allv, hexidx, nb)
    chosen = choose_formations(opts)
    tabs = cursor_tables(allv, nb)
    off, cen = layout(allv)
    hive_i = hexes.index((3, 5))
    hive_hex = hexidx[hive_i]
    hiveflags = [1 if v in hive_hex else 0 for v in range(96)]
    bmp, (hx, hy) = bitmap(hexidx, nb, cen, hive_i)
    ind_off = 5 * 40 + 1                       # 96: turn indicator, left margin
    hive_off = (hy - 5) * 40 + (hx - 8) // 8   # 97: hive centre (winner)

    forms = chosen

    L = []
    L.append("; ---- generated by gen_board.py : board tables (do not edit by hand) ----")
    L.append("    ORG $4000")
    L += emit_bytes("BMAP", list(bmp))
    L.append("    ORG $5E00")
    for k in range(3):
        L += emit_bytes("NB%d" % k, [nb[v][k] if len(nb[v]) > k else 0xFF for v in range(96)])
    L += emit_bytes("VOFFL", [o & 0xFF for o in off] + [ind_off & 0xFF, hive_off & 0xFF])
    L += emit_bytes("VOFFH", [o >> 8 for o in off] + [ind_off >> 8, hive_off >> 8])
    for k in range(8):
        L += emit_bytes("CN%d" % k, tabs[k])
    L.append("CNTAB")
    L.append("    .word " + ",".join("CN%d" % k for k in range(8)))
    dm = [0xFF] * 16
    for stick, d in STICKMAP.items():
        dm[stick] = d
    L += emit_bytes("DIRMAP", dm)
    # FORMC[(n-2)*32 + (p-1)*8 + k] = vertex of bee k of player p, for an n-player game
    formc = []
    for n in (2, 3, 4):
        for p in range(4):
            formc += chosen[n][p] if p < n else [0] * 8
    L += emit_bytes("FORMC", formc)
    L += emit_bytes("FORMT", FORMT)
    L += emit_bytes("HIVEF", hiveflags)
    # DIST: steps along the lines from each point to the nearest hive point (for the AI)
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
    L += emit_bytes("DIST", dist)
    pt = piece_table()
    L.append("PIECEPTR")
    L.append("    .word " + ",".join("PT%d" % i for i in range(len(pt))))
    for i, p in enumerate(pt):
        L += emit_bytes("PT%d" % i, p)
    return "\n".join(L) + "\n", dict(hexes=hexes, allv=allv, nb=nb, forms=forms,
                                     hive=hive_hex, off=off + [ind_off, hive_off],
                                     bmp=bytes(bmp), glyphs=pt)


if __name__ == "__main__":
    import sys
    text, info = generate()
    out = sys.argv[1] if len(sys.argv) > 1 else "qbdata.asm"
    with open(out, "w") as f:
        f.write(text)
    print("vertices", len(info["allv"]), "hexes", len(info["hexes"]))
    print("formations by player count (queen position, bees):")
    for n in (2, 3, 4):
        for p in range(n):
            f = info["forms"][n][p]
            print("  %dp P%d queen %s bees %s" % (n, p + 1, info["allv"][f[0]], [info["allv"][v] for v in f]))
