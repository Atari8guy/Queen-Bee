#!/usr/bin/env python3
"""Build QUEENBEE.XEX from queenbee.asm with the bundled asm6502 assembler.
Usage: python3 build_xex.py [source.asm] [output.xex]"""
import os
import re
import sys
import asm6502 as A


def load(path):
    """Read a source file, expanding MADS  icl 'file'  includes."""
    out = []
    for line in open(path):
        m = re.match(r"\s+icl\s+'([^']+)'", line, re.I)
        if m:
            out.append(load(os.path.join(os.path.dirname(path), m.group(1))))
        else:
            out.append(line)
    return ''.join(out)


src = sys.argv[1] if len(sys.argv) > 1 else 'queenbee.asm'
dst = sys.argv[2] if len(sys.argv) > 2 else 'QUEENBEE.XEX'
mem, sym, run = A.assemble(load(src))
addrs = sorted(mem)
segs, s = [], addrs[0]
p = s
for a in addrs[1:]:
    if a != p + 1:
        segs.append((s, p))
        s = a
    p = a
segs.append((s, p))
out = bytearray([0xFF, 0xFF])
for s, e in segs:
    out += bytes([s & 255, s >> 8, e & 255, e >> 8]) + bytes(mem[a] for a in range(s, e + 1))
out += bytes([0xE0, 0x02, 0xE1, 0x02, run & 255, run >> 8])      # RUNAD
open(dst, 'wb').write(out)
print('%s: %d bytes, segments %s, run $%04X' % (dst, len(out), ', '.join('$%04X-$%04X' % x for x in segs), run))
