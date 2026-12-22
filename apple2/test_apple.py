#!/usr/bin/env python3
"""Tests for the Apple II version of Queen Bee, in the py65 6502 emulator.

  - boots QUEENBEE.DSK through a simulated Disk II (nibble-level, timed latch,
    stepper motor) and checks the game lands intact at $4000
  - game logic: setup, move rules against a brute-force reference, computer games
  - screen: every hi-res byte after redraws against a reference renderer
  - keyboard play: title screen keys, moving a bee with W/A/S/D and SPACE, ESC
  - title text and the speaker routines
"""
import random
import sys

from py65.devices.mpu6502 import MPU

import build_dsk

R = build_dsk.build()
MEM, SYM = R['game'], R['gsym']
INFO = build_dsk.gen_apple.generate()[1]
NB, FORMS, VX, VY = INFO['nb'], INFO['forms'], INFO['vx'], INFO['vy']
BMP, GL = INFO['bmp'], INFO['glyphs']
FORMT = build_dsk.gen_apple.G.FORMT
SENT = 0xF000
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
        print("FAIL:", msg)


# ---------------------------------------------------------------- emulation
class Machine(list):
    """64K of memory plus keyboard, speaker and (optionally) a Disk II in slot 6."""

    def __init__(self):
        super().__init__([0] * 65536)
        self.keys = []
        self.clicks = 0
        self.mpu = None
        self.disk = None

    def __getitem__(self, a):
        if isinstance(a, int) and 0xC000 <= a <= 0xC0FF:
            if a == 0xC000:
                if not self.keys:
                    raise KeyboardInterrupt("no more keys")
                if self.keys[0] is None:            # None = one poll with no key waiting
                    self.keys.pop(0)
                    return 0
                return self.keys[0] | 0x80
            if a == 0xC010:
                if self.keys:
                    self.keys.pop(0)
                return 0
            if a == 0xC030:
                self.clicks += 1
                return 0
            if self.disk and 0xC0E0 <= a <= 0xC0EF:
                return self.disk.io(a & 15, self.mpu.processorCycles)
            return 0
        return list.__getitem__(self, a)

    def __setitem__(self, a, v):
        if isinstance(a, int) and 0xC000 <= a <= 0xC0FF:
            self.__getitem__(a)                 # soft switches react to writes too
            return
        list.__setitem__(self, a, v)


TRANS = [0x96, 0x97, 0x9A, 0x9B, 0x9D, 0x9E, 0x9F, 0xA6, 0xA7, 0xAB, 0xAC, 0xAD, 0xAE, 0xAF, 0xB2, 0xB3,
         0xB4, 0xB5, 0xB6, 0xB7, 0xB9, 0xBA, 0xBB, 0xBC, 0xBD, 0xBE, 0xBF, 0xCB, 0xCD, 0xCE, 0xCF, 0xD3,
         0xD6, 0xD7, 0xD9, 0xDA, 0xDB, 0xDC, 0xDD, 0xDE, 0xDF, 0xE5, 0xE6, 0xE7, 0xE9, 0xEA, 0xEB, 0xEC,
         0xED, 0xEE, 0xEF, 0xF2, 0xF3, 0xF4, 0xF5, 0xF6, 0xF7, 0xF9, 0xFA, 0xFB, 0xFC, 0xFD, 0xFE, 0xFF]


def enc44(v):
    return [(v >> 1) | 0xAA, v | 0xAA]


def enc62(data):
    """256 bytes -> 343 nibbles, standard DOS 3.3 6-and-2 encoding (PRENIB16 order)."""
    nbuf1, nbuf2 = [0] * 256, [0] * 86
    x, y = 0, 2                             # DOS 3.3 PRENIB16, step by step
    while True:
        y = (y - 1) & 0xFF
        b = data[y]
        for _ in range(2):                  # LSR A / ROL NBUF2,X  (twice)
            nbuf2[x] = ((nbuf2[x] << 1) | (b & 1)) & 0xFF
            b >>= 1
        nbuf1[y] = b
        x += 1
        if x == 0x56:
            x = 0
            if y == 0:
                break
    nbuf2 = [v & 0x3F for v in nbuf2]
    seq = [nbuf2[x] for x in range(0x55, -1, -1)] + nbuf1          # written $55..0, then 0..255
    out, prev = [], 0
    for v in seq:
        out.append(TRANS[v ^ prev])
        prev = v
    out.append(TRANS[prev])
    return out


def track_nibbles(dsk, t, vol=254):
    out = [0xFF] * 48
    for p in range(16):
        L = build_dsk.DOS_SKEW[p]
        data = dsk[(t * 16 + L) * 256:(t * 16 + L + 1) * 256]
        out += [0xD5, 0xAA, 0x96] + enc44(vol) + enc44(t) + enc44(p) + enc44(vol ^ t ^ p)
        out += [0xDE, 0xAA, 0xEB] + [0xFF] * 6
        out += [0xD5, 0xAA, 0xAD] + enc62(data) + [0xDE, 0xAA, 0xEB] + [0xFF] * 20
    return out


class DiskII:
    CYCLES_PER_NIBBLE = 32          # real drives give ~32.7; a little faster = stricter

    def __init__(self, dsk, start_offset=0):
        self.tracks = [track_nibbles(dsk, t) for t in range(35)]
        self.ht = 0                 # half-track under the head
        self.phases = [False] * 4
        self.motor = True
        self.last = None
        self.offset = start_offset

    def io(self, reg, cyc):
        if reg < 8:                 # stepper phases: even = off, odd = on
            ph, on = reg >> 1, bool(reg & 1)
            self.phases[ph] = on
            if on:
                if ph == (self.ht + 1) % 4 and self.ht < 68:
                    self.ht += 1
                elif ph == (self.ht - 1) % 4 and self.ht > 0:
                    self.ht -= 1
            return 0
        if reg == 8:
            self.motor = False
            return 0
        if reg == 9:
            self.motor = True
            return 0
        if reg == 0xC:
            if self.ht & 1:
                return random.randrange(256) & 0x7F    # between tracks: no data
            trk = self.tracks[self.ht >> 1]
            i = (cyc // self.CYCLES_PER_NIBBLE + self.offset)
            v = trk[i % len(trk)]
            if i == self.last:
                return v & 0x7F     # this nibble was already taken: wait for the next
            self.last = i
            return v
        return 0


def game_machine():
    m = MPU()
    mem = Machine()
    mem.mpu = m
    for a, v in MEM.items():
        mem[a] = v
    mem[SENT] = 0xEA
    for name in ('WAITJ', 'TONE'):          # no real-time waits or tone loops in tests
        mem[SYM[name]] = 0x60
    mem[SYM['CURON']] = 1                   # as START sets it
    m.memory = mem
    return m


def call(m, name, limit=20000000):
    addr = SYM[name] if isinstance(name, str) else name
    ret = SENT - 1
    m.memory[0x1FE] = ret & 0xFF
    m.memory[0x1FF] = ret >> 8
    m.sp = 0xFD
    m.pc = addr
    n = 0
    while m.pc != SENT:
        m.step()
        n += 1
        if n > limit:
            raise RuntimeError("timeout in %s at %04X" % (name, m.pc))


def zp(m, name):
    return m.memory[SYM[name]]


def setzp(m, name, v):
    m.memory[SYM[name]] = v & 0xFF


def arr(m, base, v):
    return m.memory[SYM[base] + v]


# ---------------------------------------------------------------- references
def ref_ends(S, V, occ):
    ends = set()

    def rec(path):
        if len(path) == V + 1:
            ends.add(path[-1])
            return
        for n in NB[path[-1]]:
            if len(path) >= 2 and n == path[-2]:
                continue
            if len(path) < V and n in occ:
                continue
            rec(path + [n])
    rec([S])
    return ends


def ref_legal_moves(m, plr):
    occ = {v for v in range(96) if arr(m, 'OWN', v)}
    first = m.memory[SYM['FIRST'] + plr]
    moves = set()
    for s in range(96):
        if arr(m, 'OWN', s) != plr:
            continue
        for t in ref_ends(s, arr(m, 'TYP', s), occ):
            o = arr(m, 'OWN', t)
            if o == plr or (o and not first):
                continue
            moves.add((s, t))
    return moves


def hires(m):
    """The 192 visible rows of hi-res page 1 as lists of 40 bytes."""
    return [[m.memory[build_dsk.gen_apple.hires_row_addr(y) + i] for i in range(40)] for y in range(192)]


def ref_screen(m, plr, cur, sel):
    rows = [list(BMP[y * 40:(y + 1) * 40]) for y in range(192)]

    def ov(col, top, g):
        for r in range(10):
            for i in range(2):
                rows[top + r][col + i] = (rows[top + r][col + i] & g[4 * r + 2 + i]) | g[4 * r + i]
    for v in range(96):
        o, t = arr(m, 'OWN', v), arr(m, 'TYP', v)
        if o:
            ov(VX[v], VY[v], GL[(o - 1) * 3 + t - 1])
        if sel == v:
            ov(VX[v], VY[v], GL[13])
        if cur == v:
            ov(VX[v], VY[v], GL[12])
    if plr:
        ov(VX[96], VY[96], GL[(plr - 1) * 3])
    return rows, ov


# ---------------------------------------------------------------- tests
def test_boot(runs=3):
    rng = random.Random(3)
    for run in range(runs):
        m = MPU()
        mem = Machine()
        mem.mpu = m
        m.memory = mem
        dsk = R['dsk']
        mem.disk = DiskII(dsk, start_offset=rng.randrange(6000))
        # what the Disk II boot ROM does: sector 0 to $0800, then [$0800] sectors of track 0
        t0 = [dsk[build_dsk.DOS_SKEW[p] * 256:(build_dsk.DOS_SKEW[p] + 1) * 256] for p in range(16)]
        for i, b in enumerate(t0[0]):
            mem[0x800 + i] = b
        for p in range(1, mem[0x800]):
            for i, b in enumerate(t0[p]):
                mem[0x800 + p * 256 + i] = b
        m.x = 0x60                          # slot 6
        m.sp = 0xFD
        m.pc = 0x0801
        steps = 0
        while m.pc != 0x4000 and steps < 30000000:
            m.step()
            steps += 1
        ok = m.pc == 0x4000 and all(mem[0x4000 + i] == R['game_img'][i] for i in range(0x4000))
        secs = m.processorCycles / 1023000.0
        print("boot run %d: %s, head on half-track %d, motor %s, %.1f s of Apple time"
              % (run + 1, "game loaded intact" if ok else "FAILED", mem.disk.ht,
                 "on" if mem.disk.motor else "off", secs))
        check(ok, "boot run %d loads the game to $4000-$7FFF and jumps there" % (run + 1))
        check(not mem.disk.motor, "boot turns the motor off")


def test_encoder_selfcheck():
    """The test's own 6-and-2 encoder must round-trip through the loader's decode rules."""
    rng = random.Random(1)
    data = [rng.randrange(256) for _ in range(256)]
    nib = enc62(data)
    dec = {v: i for i, v in enumerate(TRANS)}
    vals, prev = [], 0
    for n in nib[:-1]:
        prev ^= dec[n]
        vals.append(prev)
    nbuf2 = [0] * 86
    for k, v in enumerate(vals[:86]):
        nbuf2[0x55 - k] = v
    nbuf1 = vals[86:]
    out = []
    x = 0x56
    for y in range(256):                     # POSTNIB, step by step
        x -= 1
        if x < 0:
            x = 0x55
        a = nbuf1[y]
        c = nbuf2[x] & 1
        nbuf2[x] >>= 1
        a = (a << 1) | c
        c = nbuf2[x] & 1
        nbuf2[x] >>= 1
        a = ((a << 1) | c) & 0xFF
        out.append(a)
    check(out == data, "6-and-2 encoder and POSTNIB agree")


def test_setup():
    for n in (2, 3, 4):
        m = game_machine()
        setzp(m, 'NP', n)
        call(m, 'SETUP')
        ok = all(arr(m, 'OWN', v) == p + 1 and arr(m, 'TYP', v) == FORMT[k]
                 for p in range(n) for k, v in enumerate(FORMS[n][p]))
        total = sum(1 for v in range(96) if arr(m, 'OWN', v))
        check(ok and total == 8 * n, "setup %d players" % n)


def test_paths(trials=300):
    rng = random.Random(1234)
    m = game_machine()
    bad = 0
    for t in range(trials):
        for v in range(96):
            m.memory[SYM['OWN'] + v] = 0
        S = rng.randrange(96)
        occ = {v for v in range(96) if rng.random() < 0.25 and v != S} | {S}
        for v in occ:
            m.memory[SYM['OWN'] + v] = 1
        T = rng.choice([v for v in range(96) if v != S])
        V = rng.randrange(1, 4)
        setzp(m, 'SRCV', S)
        setzp(m, 'DSTV', T)
        setzp(m, 'STEPS', V)
        call(m, 'PATHCHK')
        if (zp(m, 'OKF') == 1) != (T in ref_ends(S, V, occ)):
            bad += 1
    check(bad == 0, "move rules match the reference (%d mismatches)" % bad)


def test_screen():
    m = game_machine()
    setzp(m, 'NP', 4)
    call(m, 'HGRON')
    call(m, 'SETUP')
    setzp(m, 'PLR', 1)
    q = FORMS[4][0][0]
    setzp(m, 'CUR', q)
    setzp(m, 'SEL', 0xFF)
    call(m, 'DRAWALL')
    check(hires(m) == ref_screen(m, 1, q, 0xFF)[0], "screen after DRAWALL")
    setzp(m, 'TURNDN', 0)
    call(m, 'ACTION')
    check(zp(m, 'SEL') == q and hires(m) == ref_screen(m, 1, q, q)[0], "screen after selecting")
    cur = q
    for step in range(10):
        nxt = NB[cur][step % len(NB[cur])]
        setzp(m, 'CUR', nxt)
        setzp(m, 'VV', cur)
        call(m, 'CELLDRAW')
        setzp(m, 'VV', nxt)
        call(m, 'CELLDRAW')
        cur = nxt
        check(hires(m) == ref_screen(m, 1, cur, q)[0], "cursor walk step %d" % step)
    setzp(m, 'WIN', 2)
    call(m, 'WINSCREEN')
    rows, ov = ref_screen(m, 2, 0xFF, 0xFF)
    ov(VX[97], VY[97], GL[14 + 1])
    for r in range(15):
        ov(0, 5 + 12 * r, GL[3])
        ov(38, 5 + 12 * r, GL[3])
    check(hires(m) == rows, "win screen")
    return m


def test_keys():
    # title: W (3 players), d D (3 computers), A (2), S (2 players, 2 computers), A (1), SPACE
    m = game_machine()
    m.memory.keys = [ord('W'), ord('d'), ord('D'), ord('A'), ord('S'), ord('A'), ord(' ')]
    try:
        call(m, 'START')
    except KeyboardInterrupt:
        pass
    check(zp(m, 'NP') == 2 and zp(m, 'NC') == 1, "title keys set players/computers (%d/%d)"
          % (zp(m, 'NP'), zp(m, 'NC')))
    check(zp(m, 'PLR') == 1 and zp(m, 'CUR') == FORMS[2][0][0], "game started, player 1 to move")

    # move a bee with the keyboard: walk the cursor with W/A/S/D only
    dirs = {0: 'D', 2: 'W', 4: 'A', 6: 'S'}
    tabs = build_dsk.gen_apple.G.cursor_tables(INFO['allv'], NB)

    def keypath(a, b):
        prev = {a: None}
        q = [a]
        while q:
            v = q.pop(0)
            if v == b:
                break
            for k, ch in dirs.items():
                n = tabs[k][v]
                if n != 0xFF and n not in prev:
                    prev[n] = (v, ch)
                    q.append(n)
        out = []
        while prev[b]:
            v, ch = prev[b]
            out.append(ch)
            b = v
        return out[::-1]
    src, dst = sorted(ref_legal_moves(m, 1))[0]
    cur = zp(m, 'CUR')
    keys = keypath(cur, src) + [' '] + keypath(src, dst) + [' ']
    m2 = m
    m2.memory.keys = [ord(c) for c in keys]
    setzp(m2, 'TURNDN', 0)
    try:
        call(m2, 'TLOOP')
    except KeyboardInterrupt:
        pass
    check(arr(m2, 'OWN', dst) == 1 and arr(m2, 'OWN', src) == 0, "keyboard move %d->%d (%s)"
          % (src, dst, ''.join(keys)))
    # ESC during a turn sets QUITF
    m2.memory.keys = [27]
    call(m2, 'TURN')
    check(zp(m2, 'QUITF') == 1, "ESC quits to the title")


def test_after_computer_turn():
    """Regression: a computer turn leaves CUR = $FF; the next human key press must not
    draw outside the board (the bug Brett saw as residue in the lower right)."""
    m = game_machine()
    setzp(m, 'NP', 2)
    setzp(m, 'NC', 1)
    call(m, 'HGRON')
    call(m, 'SETUP')
    m.memory[SYM['FIRST'] + 1] = 1
    setzp(m, 'PLR', 2)
    call(m, 'AITURN')
    check(zp(m, 'CUR') == 0xFF, "computer turn leaves the cursor off")
    setzp(m, 'PLR', 1)
    m.memory.keys = [ord(c) for c in 'DSAWDDSS']
    try:
        call(m, 'TURN')
    except KeyboardInterrupt:
        pass
    cur = zp(m, 'CUR')
    check(cur < 96, "cursor stays on the board (%d)" % cur)
    check(hires(m) == ref_screen(m, 1, cur, 0xFF)[0], "screen clean after a computer turn and key moves")
    # the turn starts on player 1's queen
    m.memory.keys = []
    try:
        call(m, 'TURN')
    except KeyboardInterrupt:
        pass
    q = [v for v in range(96) if arr(m, 'OWN', v) == 1 and arr(m, 'TYP', v) == 1][0]
    check(zp(m, 'CUR') == q, "human turn starts with the cursor on your queen")

    # blinking: with no key for a while the cursor disappears, a key brings it back
    m.memory.keys = [None] * 3200
    try:
        call(m, 'TWAIT')
    except KeyboardInterrupt:
        pass
    check(zp(m, 'CURON') == 0 and hires(m) == ref_screen(m, 1, 0xFF, 0xFF)[0], "cursor blinks off")
    m.memory.keys = [ord('d')]
    call(m, 'TWAIT')
    check(m.a == ord('D') and zp(m, 'CURON') == 1 and hires(m) == ref_screen(m, 1, q, 0xFF)[0],
          "a key shows the cursor again")


def test_title():
    m = game_machine()
    setzp(m, 'NP', 3)
    setzp(m, 'NC', 2)
    call(m, 'TITLE')

    def row(r):
        a = build_dsk.gen_apple.text_row_addr(r)
        return ''.join(chr(m.memory[a + c] & 0x7F) if m.memory[a + c] >= 0xA0 else
                       ('[%s]' % chr(m.memory[a + c])) for c in range(40))
    check('Q U E E N    B E E' in row(2), "title row")
    check('THE 1974 BOARD GAME BY KEITH BUDDEN' in row(4), "credit row")
    check(row(7).rstrip().endswith('[3]') and row(8).rstrip().endswith('[2]'),
          "player counts shown inverse: %r %r" % (row(7).strip(), row(8).strip()))
    for r in range(24):
        print('   |' + row(r) + '|')


def test_selfplay():
    for np_ in (2, 3, 4):
        m = game_machine()
        setzp(m, 'NP', np_)
        setzp(m, 'NC', np_)
        call(m, 'HGRON')
        call(m, 'SETUP')
        turns, bad = 0, 0
        seed = 1
        while zp(m, 'WIN') == 0 and turns < 600:
            seed = (seed * 75 + 74) % 65537
            setzp(m, 'SEEDL', seed & 0xFF or 1)
            call(m, 'NEXTP')
            legal = ref_legal_moves(m, zp(m, 'PLR'))
            call(m, 'AICHOOSE')
            if legal and (zp(m, 'BESTS'), zp(m, 'BESTD')) not in legal:
                bad += 1
            call(m, 'AITURN')
            turns += 1
        print("computer game, %d players: P%d won after %d turns" % (np_, zp(m, 'WIN'), turns))
        check(bad == 0 and zp(m, 'WIN') != 0, "computer game %dp legal and finishes" % np_)


def test_sound():
    m = MPU()
    mem = Machine()
    mem.mpu = m
    for a, v in MEM.items():
        mem[a] = v
    mem[SENT] = 0xEA
    m.memory = mem
    setzp(m, 'TP', 100)
    setzp(m, 'TNL', 50)
    setzp(m, 'TNH', 1)
    c0 = m.processorCycles
    call(m, 'TONE')
    cyc = (m.processorCycles - c0) / 306.0
    check(mem.clicks == 306, "TONE clicks 306 times (%d)" % mem.clicks)
    print("TONE half period: %.0f cycles (generator assumes %d)" % (cyc, 100 * 9 + 19))
    check(abs(cyc - (100 * 9 + 19)) < 12, "TONE timing matches the generator's model")
    mem.clicks = 0
    mem[SYM['WAITJ']] = 0x60
    call(m, 'FANFARE')
    check(mem.clicks > 500, "fanfare plays (%d clicks)" % mem.clicks)


def main():
    test_encoder_selfcheck()
    test_boot()
    test_setup()
    test_paths()
    test_screen()
    test_keys()
    test_after_computer_turn()
    test_title()
    test_selfplay()
    test_sound()
    print("RESULT:", "ALL PASS" if not failures else "%d FAILURES" % len(failures))
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
