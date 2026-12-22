#!/usr/bin/env python3
"""Regenerate qbdata.asm, assemble queenbee_main.asm + qbdata.asm, and test the routines
in a 6502 emulator (py65). Joystick/CIO parts cannot be emulated here and are not tested."""
import random
import sys

import asm6502 as A
import gen_board as G
from py65.devices.mpu6502 import MPU

MAIN = open('queenbee_main.asm').read()
DATA, INFO = G.generate()
open('qbdata.asm', 'w').write(DATA)          # regenerate the board tables

MEM, SYM, RUN = A.assemble(MAIN + "\n" + DATA)
NB = INFO['nb']
ALLV = INFO['allv']
HIVE = INFO['hive']
OFF = INFO['off']
FORMC_CHOSEN = INFO['forms']
FORMT = G.FORMT
SENT = 0xF000
SCREEN = 0x8000
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
        print("FAIL:", msg)


def fresh():
    m = MPU()
    for a, v in MEM.items():
        m.memory[a] = v
    m.memory[SENT] = 0xEA
    m.memory[SYM['WAITJ']] = 0x60          # real-time waits (sound, AI display) skipped
    m.memory[SYM['SCR']] = SCREEN & 0xFF
    m.memory[SYM['SCR'] + 1] = SCREEN >> 8
    return m


def call(m, name, limit=3000000):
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
    return n


def zp(m, name):
    return m.memory[SYM[name]]


def setzp(m, name, v):
    m.memory[SYM[name]] = v & 0xFF


def arr(m, base, v):
    return m.memory[SYM[base] + v]


def setarr(m, base, v, val):
    m.memory[SYM[base] + v] = val & 0xFF


def ref_path(S, T, V, occ):
    """Brute force: exists a V-step walk S->T with no immediate reversal and empty intermediates."""
    def rec(path):
        if len(path) == V + 1:
            return path[-1] == T
        for n in NB[path[-1]]:
            if len(path) >= 2 and n == path[-2]:
                continue
            if len(path) < V and n in occ:
                continue
            if rec(path + [n]):
                return True
        return False
    return rec([S])


def clear_board(m):
    for v in range(96):
        setarr(m, 'OWN', v, 0)
        setarr(m, 'TYP', v, 0)
    for p in range(5):
        m.memory[SYM['ALIVE'] + p] = 0
        m.memory[SYM['FIRST'] + p] = 0


def put(m, v, owner, typ):
    setarr(m, 'OWN', v, owner)
    setarr(m, 'TYP', v, typ)


# ---------------------------------------------------------------- tests
def test_tables():
    m = fresh()
    for v in range(96):
        for k in range(3):
            exp = NB[v][k] if len(NB[v]) > k else 0xFF
            got = m.memory[SYM['NB%d' % k] + v]
            check(got == exp, "NB%d[%d]" % (k, v))


def test_setup():
    for n in (2, 3, 4):
        m = fresh()
        setzp(m, 'NP', n)
        call(m, 'SETUP')
        clear_expected = {}
        for p in range(n):
            for k, v in enumerate(FORMC_CHOSEN[n][p]):
                exp_owner, exp_type = p + 1, FORMT[k]
                check(arr(m, 'OWN', v) == exp_owner and arr(m, 'TYP', v) == exp_type,
                      "setup %dp P%d bee %d at vertex %d" % (n, p + 1, k, v))
        total = sum(1 for v in range(96) if arr(m, 'OWN', v))
        check(total == 8 * n, "setup %dp: %d bees on board" % (n, total))
        for p in range(1, n + 1):
            check(m.memory[SYM['ALIVE'] + p] == 1, "setup %dp alive %d" % (n, p))
        check(zp(m, 'CUR') == FORMC_CHOSEN[n][0][0], "setup %dp cursor" % n)
        check(zp(m, 'WIN') == 0 and zp(m, 'PLR') == 0 and zp(m, 'SEL') == 0xFF, "setup flags")


def test_pathchk(trials=600):
    rng = random.Random(1234)
    m = fresh()
    mismatches = 0
    for t in range(trials):
        clear_board(m)
        S = rng.randrange(96)
        density = rng.choice([0.0, 0.1, 0.25, 0.4])
        occ = {v for v in range(96) if rng.random() < density and v != S}
        occ.add(S)
        for v in occ:
            put(m, v, rng.randrange(1, 5), rng.randrange(1, 4))
        T = rng.randrange(96)
        while T == S:
            T = rng.randrange(96)
        V = rng.randrange(1, 4)
        setzp(m, 'SRCV', S)
        setzp(m, 'DSTV', T)
        setzp(m, 'STEPS', V)
        call(m, 'PATHCHK')
        got = zp(m, 'OKF') == 1
        exp = ref_path(S, T, V, occ)
        if got != exp:
            mismatches += 1
            if mismatches < 5:
                print("path mismatch S=%d T=%d V=%d occ=%s got=%s exp=%s" % (S, T, V, sorted(occ), got, exp))
    check(mismatches == 0, "PATHCHK vs reference: %d mismatches in %d trials" % (mismatches, trials))
    print("PATHCHK random trials:", trials, "mismatches:", mismatches)


def set_turn(m, plr, cur=None):
    setzp(m, 'PLR', plr)
    setzp(m, 'SEL', 0xFF)
    setzp(m, 'TURNDN', 0)
    setzp(m, 'SCR', SCREEN & 0xFF)
    if cur is not None:
        setzp(m, 'CUR', cur)


def test_move_flow():
    """Select and move on the real setup, using the reference to find a legal move."""
    m = fresh()
    setzp(m, 'NP', 2)
    call(m, 'SETUP')
    p1 = [v for v in range(96) if arr(m, 'OWN', v) == 1]
    done = False
    for src in p1:
        typ = arr(m, 'TYP', src)
        occ = {v for v in range(96) if arr(m, 'OWN', v)}
        for dst in range(96):
            if dst == src or arr(m, 'OWN', dst) == 1:
                continue
            if ref_path(src, dst, typ, occ):
                set_turn(m, 1, src)
                call(m, 'ACTION')                   # select
                check(zp(m, 'SEL') == src, "select own bee")
                setzp(m, 'CUR', dst)
                call(m, 'ACTION')                   # move
                check(zp(m, 'TURNDN') == 1, "legal move ends turn")
                check(arr(m, 'OWN', dst) == 1 and arr(m, 'OWN', src) == 0, "legal move applied")
                check(arr(m, 'TYP', dst) == typ, "moved bee keeps type")
                check(m.memory[SYM['FIRST'] + 1] == 1, "first turn recorded")
                done = True
                break
        if done:
            break
    check(done, "found a legal opening move")

    # illegal: a 1-step queen-style target that the bee cannot reach
    m = fresh()
    setzp(m, 'NP', 2)
    call(m, 'SETUP')
    src = [v for v in range(96) if arr(m, 'OWN', v) == 1 and arr(m, 'TYP', v) == 2][0]
    occ = {v for v in range(96) if arr(m, 'OWN', v)}
    bad = [d for d in range(96) if d != src and arr(m, 'OWN', d) != 1
           and not ref_path(src, d, 2, occ)]
    set_turn(m, 1, src)
    call(m, 'ACTION')
    setzp(m, 'CUR', bad[0])
    call(m, 'ACTION')
    check(zp(m, 'TURNDN') == 0 and arr(m, 'OWN', src) == 1, "illegal move rejected")
    check(zp(m, 'SEL') == src, "selection kept after illegal move")

    # pass: fire on an empty point with nothing selected
    m = fresh()
    setzp(m, 'NP', 2)
    call(m, 'SETUP')
    empty = [v for v in range(96) if arr(m, 'OWN', v) == 0][0]
    set_turn(m, 1, empty)
    call(m, 'ACTION')
    check(zp(m, 'TURNDN') == 1, "pass ends turn")


def test_capture_rules():
    m = fresh()
    clear_board(m)
    # P1 queen at a, P2 worker next to it at b; P2 queen far away at c
    a = 0
    b = NB[a][0]
    c = 95
    put(m, a, 1, 1)
    put(m, b, 2, 2)
    put(m, c, 2, 1)
    m.memory[SYM['ALIVE'] + 1] = 1
    m.memory[SYM['ALIVE'] + 2] = 1
    m.memory[SYM['FIRST'] + 1] = 0           # P1 has not moved yet
    set_turn(m, 1, a)
    call(m, 'ACTION')
    setzp(m, 'CUR', b)
    call(m, 'ACTION')
    check(zp(m, 'TURNDN') == 0 and arr(m, 'OWN', b) == 2, "no capture on first turn")

    m.memory[SYM['FIRST'] + 1] = 1           # later turn: capture allowed
    set_turn(m, 1, a)
    call(m, 'ACTION')
    setzp(m, 'CUR', b)
    call(m, 'ACTION')
    check(zp(m, 'TURNDN') == 1 and arr(m, 'OWN', b) == 1, "capture of worker")
    check(m.memory[SYM['ALIVE'] + 2] == 1, "worker capture keeps player alive")

    # now capture the enemy queen -> player 2 out, player 1 wins (2 players)
    put(m, c, 2, 1)
    cq = NB[b][0]
    put(m, cq, 2, 1)                         # enemy queen right next to our bee at b
    m.memory[SYM['ALIVE'] + 2] = 1
    # P1's bee at b is now a worker (type 2) -- make it a queen to test queen capture
    put(m, b, 1, 1)
    set_turn(m, 1, b)
    call(m, 'ACTION')
    setzp(m, 'CUR', cq)
    call(m, 'ACTION')
    check(m.memory[SYM['ALIVE'] + 2] == 0, "queen capture eliminates player")
    check(zp(m, 'WIN') == 1, "last player standing wins")


def test_hive_win():
    m = fresh()
    clear_board(m)
    h = HIVE[0]
    h_list = [v for v in range(96) if m.memory[SYM['HIVEF'] + v]]
    check(len(h_list) == 6, "six hive points")
    hv = h_list[0]
    q = [n for n in NB[hv] if n not in h_list][0]
    put(m, q, 1, 1)
    put(m, 95 if 95 not in h_list else 94, 2, 1)
    m.memory[SYM['ALIVE'] + 1] = 1
    m.memory[SYM['ALIVE'] + 2] = 1
    m.memory[SYM['FIRST'] + 1] = 1
    set_turn(m, 1, q)
    call(m, 'ACTION')
    setzp(m, 'CUR', hv)
    call(m, 'ACTION')
    check(zp(m, 'TURNDN') == 1 and zp(m, 'WIN') == 1, "queen into hive wins")


GL = INFO['glyphs']
BMP = INFO['bmp']
OFFS = INFO['off']


def ref_overlay(scr, off, g):
    for r in range(10):
        for i in range(2):
            a = off + 40 * r + i
            scr[a] = (scr[a] & g[4 * r + 2 + i]) | g[4 * r + i]


def ref_screen(m, plr, cur, sel):
    scr = bytearray(BMP)
    for v in range(96):
        o, t = arr(m, 'OWN', v), arr(m, 'TYP', v)
        if o:
            ref_overlay(scr, OFFS[v], GL[(o - 1) * 3 + t - 1])
        if sel == v:
            ref_overlay(scr, OFFS[v], GL[13])
        if cur == v:
            ref_overlay(scr, OFFS[v], GL[12])
    if plr:
        ref_overlay(scr, OFFS[96], GL[(plr - 1) * 3])
    return scr


def screen(m):
    return bytes(m.memory[SCREEN:SCREEN + 7680])


def test_redraw():
    m = fresh()
    setzp(m, 'NP', 4)
    call(m, 'COPYBM')
    call(m, 'SETUP')
    setzp(m, 'CUR', 0xFF)
    setzp(m, 'PLR', 0)
    call(m, 'DRAWALL')
    check(screen(m) == bytes(ref_screen(m, 0, 0xFF, 0xFF)), "start position (4 players)")
    # game: player 1, cursor on own queen, select it, move cursor around with CELLDRAW
    setzp(m, 'PLR', 1)
    q = FORMC_CHOSEN[4][0][0]
    setzp(m, 'CUR', q)
    setzp(m, 'SEL', 0xFF)
    call(m, 'DRAWALL')
    check(screen(m) == bytes(ref_screen(m, 1, q, 0xFF)), "game screen after DRAWALL")
    call(m, 'ACTION')                         # select queen
    check(screen(m) == bytes(ref_screen(m, 1, q, q)), "screen after selecting")
    cur = q
    for step in range(12):                    # walk the cursor, redraw only two cells
        nxt = NB[cur][step % len(NB[cur])]
        setzp(m, 'OLDC', cur)
        setzp(m, 'CUR', nxt)
        setzp(m, 'VV', cur)
        call(m, 'CELLDRAW')
        setzp(m, 'VV', nxt)
        call(m, 'CELLDRAW')
        cur = nxt
        check(screen(m) == bytes(ref_screen(m, 1, cur, q)), "cursor walk step %d" % step)
    # win screen leaves the board intact except the hive centre and margins
    setzp(m, 'WIN', 3)
    call(m, 'WINSCREEN')
    exp = ref_screen(m, 3, 0xFF, 0xFF)
    ref_overlay(exp, OFFS[97], GL[6])
    for r in range(15):
        ref_overlay(exp, (5 + 12 * r) * 40 + 1, GL[6])
        ref_overlay(exp, (5 + 12 * r) * 40 + 38, GL[6])
    check(screen(m) == bytes(exp), "win screen")
    m2 = fresh()
    call(m2, 'COPYBM')
    check(screen(m2) == BMP, "bitmap copied to screen")


def test_curhome():
    """A computer turn leaves CUR = $FF; a human turn must start on that player's queen."""
    m = fresh()
    setzp(m, 'NP', 3)
    call(m, 'SETUP')
    for p in (1, 2, 3):
        setzp(m, 'CUR', 0xFF)
        setzp(m, 'PLR', p)
        call(m, 'CURHOME')
        check(zp(m, 'CUR') == FORMC_CHOSEN[3][p - 1][0], "CURHOME puts the cursor on P%d's queen" % p)


def test_open():
    m = fresh()
    m.memory[0xE456] = 0x60                   # stub CIOV = RTS
    m.memory[0x58], m.memory[0x59] = 0x00, 0x90
    call(m, 'OPENGR8')
    check(zp(m, 'SCR') == 0 and m.memory[SYM['SCR'] + 1] == 0x90, "SCR taken from SAVMSC")
    io = 0x342 + 0x60
    check(m.memory[io] == 3, "IOCB6 command OPEN")
    check(m.memory[io + 2] | (m.memory[io + 3] << 8) == SYM['SNAME'], "IOCB6 buffer = S:")
    check(m.memory[io + 8] == 12 and m.memory[io + 9] == 8, "IOCB6 aux1=12 aux2=8 (GRAPHICS 8+16, no window)")
    check(m.memory[0x26F] == 0x80, "GPRIOR = $80 (GTIA mode 10)")
    check([m.memory[0x2C0 + i] for i in range(9)] == [MEM[SYM['COLTAB'] + i] for i in range(9)], "colours")


def scode(ch):
    c = ord(ch)
    return c + 64 if c < 32 else (c - 32 if c < 96 else c)


def test_title():
    m = fresh()
    m.memory[SCREEN + 2] = 0x80              # the OS draws its cursor at the left margin
    m.memory[0xE456] = 0x60
    m.memory[0x58], m.memory[0x59] = SCREEN & 0xFF, SCREEN >> 8
    for i in range(960):
        m.memory[SCREEN + i] = 0
    setzp(m, 'NP', 3)
    call(m, 'TITLE')
    io = 0x342 + 0x60
    check(m.memory[io + 8] == 12 and m.memory[io + 9] == 0, "title opens GRAPHICS 0")
    check(m.memory[0x26F] == 0, "title resets GTIA mode")
    check(m.memory[0x2F0] == 1 and all(m.memory[SCREEN + i] == 0 for i in range(40)), "title cursor hidden and blanked")

    def row(r):
        return ''.join(chr(m.memory[SCREEN + r * 40 + c]) for c in range(40))
    def expect(r, c, text):
        got = [m.memory[SCREEN + r * 40 + c + i] for i in range(len(text))]
        check(got == [scode(ch) for ch in text], "title row %d text %r" % (r, text))
    expect(2, 11, "Q U E E N    B E E")
    expect(9, 1, "UP/DOWN: PLAYERS  LEFT/RIGHT: COMPUTER")
    expect(8, 8, "COMPUTER PLAYERS:")
    expect(22, 4, "FIRE ON AN EMPTY POINT TO PASS.")
    expect(21, 7, "(NOT ON YOUR FIRST TURN).")
    expect(4, 4, "THE 1974 BOARD GAME BY KEITH BUDDEN")
    check(m.memory[SCREEN + 7 * 40 + 29] == 0x13 + 0x80, "player count shown (3, inverse)")
    setzp(m, 'NP', 4)
    call(m, 'SHOWNP')
    check(m.memory[SCREEN + 7 * 40 + 29] == 0x14 + 0x80, "player count updates (4)")


def main():
    test_tables()
    test_setup()
    test_pathchk()
    test_move_flow()
    test_capture_rules()
    test_hive_win()
    test_redraw()
    test_open()
    test_curhome()
    test_title()
    test_iscpu()
    test_ai_legal()
    test_ai_choices()
    test_selfplay()
    test_sound()
    size = max(MEM) - min(MEM) + 1
    print("code+data bytes span:", size, "start $%04X  top $%04X" % (min(MEM), max(MEM)))
    print("RESULT:", "ALL PASS" if not failures else "%d FAILURES" % len(failures))
    return 0 if not failures else 1




# ------------------------------------------------------------------ AI tests
def ref_ends(S, V, occ):
    ends = set()
    def rec(path):
        if len(path) == V + 1:
            ends.add(path[-1]); return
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


def random_board(m, rng, nplayers=3):
    clear_board(m)
    for p in range(1, nplayers + 1):
        m.memory[SYM['ALIVE'] + p] = 1
        m.memory[SYM['FIRST'] + p] = rng.randrange(2)
    free = list(range(96))
    rng.shuffle(free)
    k = 0
    for p in range(1, nplayers + 1):
        for t in [1] + [rng.randrange(2, 4) for _ in range(rng.randrange(2, 8))]:
            put(m, free[k], p, t); k += 1


def test_ai_legal(trials=60):
    rng = random.Random(77)
    bad = 0
    for t in range(trials):
        m = fresh()
        random_board(m, rng)
        setzp(m, 'PLR', 1)
        call(m, 'AICHOOSE')
        legal = ref_legal_moves(m, 1)
        gen = {(m.memory[SYM['MLSRC'] + i], m.memory[SYM['MLDST'] + i]) for i in range(zp(m, 'NMOV'))}
        if gen != legal:
            bad += 1
            print("gen mismatch", sorted(gen - legal), sorted(legal - gen))
        if legal:
            mv = (zp(m, 'BESTS'), zp(m, 'BESTD'))
            if mv not in legal:
                bad += 1
                print("AI chose illegal", mv)
        # board must be unchanged after thinking
    check(bad == 0, "AI move generation/legality (%d problems)" % bad)


def test_ai_choices():
    # 1. takes the winning hive move
    m = fresh(); clear_board(m)
    hv = [v for v in range(96) if m.memory[SYM['HIVEF'] + v]]
    q = [n for n in NB[hv[0]] if n not in hv][0]
    put(m, q, 1, 1)
    far = max(range(96), key=lambda v: m.memory[SYM['DIST'] + v])
    put(m, far, 2, 1)
    for p in (1, 2):
        m.memory[SYM['ALIVE'] + p] = 1; m.memory[SYM['FIRST'] + p] = 1
    setzp(m, 'PLR', 1)
    call(m, 'AICHOOSE')
    check((zp(m, 'BESTS'), zp(m, 'BESTD')) == (q, hv[0]), "AI takes the winning hive move")
    # 2. captures the enemy queen when it can
    m = fresh(); clear_board(m)
    hvs = {v for v in range(96) if m.memory[SYM['HIVEF'] + v]}
    a = [v for v in range(96) if v not in hvs and not set(NB[v]) & hvs][0]
    b = NB[a][0]
    put(m, a, 1, 1); put(m, b, 2, 1)
    put(m, 95, 2, 2)
    for p in (1, 2):
        m.memory[SYM['ALIVE'] + p] = 1; m.memory[SYM['FIRST'] + p] = 1
    setzp(m, 'PLR', 1)
    call(m, 'AICHOOSE')
    check((zp(m, 'BESTS'), zp(m, 'BESTD')) == (a, b), "AI captures the enemy queen")
    # 3. never chooses a move that leaves its queen capturable when a safe move exists
    rng = random.Random(5)
    unsafe = 0; tested = 0
    for t in range(40):
        m = fresh(); random_board(m, rng, 2)
        for p in (1, 2): m.memory[SYM['FIRST'] + p] = 1
        setzp(m, 'PLR', 1)
        legal = ref_legal_moves(m, 1)
        if not legal: continue
        def queen_safe(mv):
            s, d = mv
            occ_own = {v: (arr(m, 'OWN', v), arr(m, 'TYP', v)) for v in range(96)}
            b = dict(occ_own); b[d] = b[s]; b[s] = (0, 0)
            if any(o == 2 and ty == 1 for o, ty in [occ_own[d]]):
                return True       # captured their queen: game over for them
            qpos = [v for v in range(96) if b[v] == (1, 1)]
            occ = {v for v in range(96) if b[v][0]}
            for v in range(96):
                if b[v][0] == 2:
                    if qpos and qpos[0] in ref_ends(v, b[v][1], occ):
                        return False
            return True
        wins = [mv for mv in legal if arr(m, 'TYP', mv[0]) == 1 and m.memory[SYM['HIVEF'] + mv[1]]]
        safe = [mv for mv in legal if queen_safe(mv)]
        if wins or not safe: continue
        call(m, 'AICHOOSE'); tested += 1
        if not queen_safe((zp(m, 'BESTS'), zp(m, 'BESTD'))):
            unsafe += 1
    print("queen-safety positions tested:", tested)
    check(unsafe == 0, "AI keeps its queen safe (%d unsafe of %d)" % (unsafe, tested))


def test_iscpu():
    m = fresh()
    for np_, nc in [(2, 0), (2, 1), (3, 2), (4, 4)]:
        setzp(m, 'NP', np_); setzp(m, 'NC', nc)
        res = []
        for p in range(1, np_ + 1):
            setzp(m, 'PLR', p); call(m, 'ISCPU'); res.append(m.p & 1)
        check(res == [1 if p > np_ - nc else 0 for p in range(1, np_ + 1)], "ISCPU %d/%d" % (np_, nc))


def test_selfplay():
    for np_ in (2, 3, 4):
        m = fresh()
        m.memory[SYM['WAITJ']] = 0x60                 # no real-time waits in the emulator
        setzp(m, 'NP', np_); setzp(m, 'NC', np_)
        call(m, 'SETUP')
        turns = 0; maxc = 0; illegal = 0
        while zp(m, 'WIN') == 0 and turns < 400:
            call(m, 'NEXTP')
            plr = zp(m, 'PLR')
            legal = ref_legal_moves(m, plr)
            before = [m.memory[SYM['OWN'] + v] for v in range(96)]
            c0 = m.processorCycles
            call(m, 'AICHOOSE')
            maxc = max(maxc, m.processorCycles - c0)
            after = [m.memory[SYM['OWN'] + v] for v in range(96)]
            if before != after: illegal += 1
            if legal and (zp(m, 'BESTS'), zp(m, 'BESTD')) not in legal: illegal += 1
            call(m, 'AITURN')
            turns += 1
        print("self-play %d players: winner P%d after %d turns, slowest think %.2f s" %
              (np_, zp(m, 'WIN'), turns, maxc / 1789773.0))
        check(illegal == 0, "self-play %dp legal and board restored" % np_)
        check(zp(m, 'WIN') != 0, "self-play %dp finishes" % np_)




def test_sound():
    m = fresh()
    log = []
    class Mem(list):
        def __setitem__(self, i, v):
            if i in (0xD200, 0xD201):
                log.append((i, v))
            list.__setitem__(self, i, v)
    m.memory = Mem(m.memory)
    setzp(m, 'SVOX', 0)
    call(m, 'BUZZ')
    tones = [v for a, v in log if a == 0xD200]
    check(len(tones) == 12 and log[-1] == (0xD201, 0), "buzz: 12 steps then silence")
    log.clear()
    call(m, 'FANFARE')
    notes = [v for a, v in log if a == 0xD200]
    check(notes == [60, 47, 40, 29, 40, 29] and log[-1] == (0xD201, 0), "fanfare notes then silence")
    # a real move buzzes, an illegal one does not
    m = fresh(); m.memory = Mem(m.memory); log.clear()
    setzp(m, 'NP', 2); call(m, 'SETUP')
    mv = sorted(ref_legal_moves(m, 1))[0]
    setzp(m, 'PLR', 1); setzp(m, 'SRCV', mv[0]); setzp(m, 'DSTV', mv[1]); call(m, 'MOVE')
    check(zp(m, 'OKF') == 1 and any(a == 0xD200 for a, v in log), "legal move makes a sound")


if __name__ == '__main__':
    sys.exit(main())
