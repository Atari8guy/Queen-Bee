#!/usr/bin/env python3
"""Build the self-booting Apple II disk image QUEENBEE.DSK (and QBAPPLE.BIN).

  python3 build_dsk.py            regenerate aqbdata.asm, assemble, write the files

Layout (140K, 35 tracks x 16 sectors, DOS 3.3 sector order as .dsk files use):
  track 0      boot.asm, loaded to $0800-$17FF by the Disk II boot ROM
  tracks 1-4   the game, $4000-$7FFF; physical sector s of track t = page $40+(t-1)*16+s
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'src'))
import asm6502 as A            # noqa: E402
import gen_apple               # noqa: E402

# .dsk files hold sectors in DOS 3.3 logical order; physical sector p is logical DOS_SKEW[p]
DOS_SKEW = [0, 7, 14, 6, 13, 5, 12, 4, 11, 3, 10, 2, 9, 1, 8, 15]


def load(path):
    """Read a source file, expanding MADS  icl 'file'  includes."""
    out = []
    for line in open(path):
        m = re.match(r"\s+icl\s+'([^']+)'", line, re.I)
        out.append(load(os.path.join(os.path.dirname(path), m.group(1))) if m else line)
    return ''.join(out)


def image(mem, start, end):
    """Bytes start..end-1 from an assembled memory dict (gaps are 0)."""
    assert min(mem) >= start and max(mem) < end, "code outside $%04X-$%04X" % (start, end)
    return bytes(mem.get(a, 0) for a in range(start, end))


def build(write=True):
    text, _ = gen_apple.generate()
    with open(os.path.join(HERE, 'aqbdata.asm'), 'w') as f:
        f.write(text)
    game, gsym, _ = A.assemble(load(os.path.join(HERE, 'qbapple.asm')))
    boot, bsym, _ = A.assemble(load(os.path.join(HERE, 'boot.asm')))
    assert bsym['FIRSTPG'] == 0x40 and bsym['ENDPG'] == 0x80
    boot_img = image(boot, 0x0800, 0x1800)
    game_img = image(game, 0x4000, 0x8000)
    dsk = bytearray(35 * 16 * 256)

    def put(track, phys, data):
        off = (track * 16 + DOS_SKEW[phys]) * 256
        dsk[off:off + 256] = data

    for p in range(16):
        put(0, p, boot_img[p * 256:(p + 1) * 256])
    for page in range(64):
        put(1 + page // 16, page % 16, game_img[page * 256:(page + 1) * 256])
    used = max(game) + 1
    if write:
        with open(os.path.join(HERE, 'QUEENBEE.DSK'), 'wb') as f:
            f.write(dsk)
        with open(os.path.join(HERE, 'QBAPPLE.BIN'), 'wb') as f:
            f.write(game_img[:used - 0x4000])
    return dict(dsk=bytes(dsk), game=game, gsym=gsym, boot=boot, bsym=bsym,
                boot_img=boot_img, game_img=game_img, used=used)


if __name__ == '__main__':
    r = build()
    print('QUEENBEE.DSK: %d bytes; game $4000-$%04X (%d pages), boot code ends $%04X'
          % (len(r['dsk']), r['used'] - 1, (r['used'] - 0x4000 + 255) // 256,
             r['bsym']['TRANS'] + 63))
