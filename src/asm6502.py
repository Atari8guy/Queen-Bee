#!/usr/bin/env python3
"""Minimal two-pass 6502 assembler (MADS-like subset) used to build and test queenbee.

Supported: labels ('name:'), equates ('name = expr'), ORG, .BYTE, .WORD,
all official 6502 mnemonics, #, (zp,X), (zp),Y, (abs), zp/abs/indexed modes,
'<' and '>' byte operators, '+'/'-' in expressions, $hex, %bin, decimal.
One statement per line. Comments start with ';'.
"""
import re

T = {
    'ADC': dict(imm=0x69, zp=0x65, zpx=0x75, abs=0x6D, absx=0x7D, absy=0x79, indx=0x61, indy=0x71),
    'AND': dict(imm=0x29, zp=0x25, zpx=0x35, abs=0x2D, absx=0x3D, absy=0x39, indx=0x21, indy=0x31),
    'ASL': dict(acc=0x0A, zp=0x06, zpx=0x16, abs=0x0E, absx=0x1E),
    'BCC': dict(rel=0x90), 'BCS': dict(rel=0xB0), 'BEQ': dict(rel=0xF0), 'BMI': dict(rel=0x30),
    'BNE': dict(rel=0xD0), 'BPL': dict(rel=0x10), 'BVC': dict(rel=0x50), 'BVS': dict(rel=0x70),
    'BIT': dict(zp=0x24, abs=0x2C), 'BRK': dict(imp=0x00),
    'CLC': dict(imp=0x18), 'CLD': dict(imp=0xD8), 'CLI': dict(imp=0x58), 'CLV': dict(imp=0xB8),
    'CMP': dict(imm=0xC9, zp=0xC5, zpx=0xD5, abs=0xCD, absx=0xDD, absy=0xD9, indx=0xC1, indy=0xD1),
    'CPX': dict(imm=0xE0, zp=0xE4, abs=0xEC), 'CPY': dict(imm=0xC0, zp=0xC4, abs=0xCC),
    'DEC': dict(zp=0xC6, zpx=0xD6, abs=0xCE, absx=0xDE), 'DEX': dict(imp=0xCA), 'DEY': dict(imp=0x88),
    'EOR': dict(imm=0x49, zp=0x45, zpx=0x55, abs=0x4D, absx=0x5D, absy=0x59, indx=0x41, indy=0x51),
    'INC': dict(zp=0xE6, zpx=0xF6, abs=0xEE, absx=0xFE), 'INX': dict(imp=0xE8), 'INY': dict(imp=0xC8),
    'JMP': dict(abs=0x4C, ind=0x6C), 'JSR': dict(abs=0x20),
    'LDA': dict(imm=0xA9, zp=0xA5, zpx=0xB5, abs=0xAD, absx=0xBD, absy=0xB9, indx=0xA1, indy=0xB1),
    'LDX': dict(imm=0xA2, zp=0xA6, zpy=0xB6, abs=0xAE, absy=0xBE),
    'LDY': dict(imm=0xA0, zp=0xA4, zpx=0xB4, abs=0xAC, absx=0xBC),
    'LSR': dict(acc=0x4A, zp=0x46, zpx=0x56, abs=0x4E, absx=0x5E),
    'NOP': dict(imp=0xEA),
    'ORA': dict(imm=0x09, zp=0x05, zpx=0x15, abs=0x0D, absx=0x1D, absy=0x19, indx=0x01, indy=0x11),
    'PHA': dict(imp=0x48), 'PHP': dict(imp=0x08), 'PLA': dict(imp=0x68), 'PLP': dict(imp=0x28),
    'ROL': dict(acc=0x2A, zp=0x26, zpx=0x36, abs=0x2E, absx=0x3E),
    'ROR': dict(acc=0x6A, zp=0x66, zpx=0x76, abs=0x6E, absx=0x7E),
    'RTI': dict(imp=0x40), 'RTS': dict(imp=0x60),
    'SBC': dict(imm=0xE9, zp=0xE5, zpx=0xF5, abs=0xED, absx=0xFD, absy=0xF9, indx=0xE1, indy=0xF1),
    'SEC': dict(imp=0x38), 'SED': dict(imp=0xF8), 'SEI': dict(imp=0x78),
    'STA': dict(zp=0x85, zpx=0x95, abs=0x8D, absx=0x9D, absy=0x99, indx=0x81, indy=0x91),
    'STX': dict(zp=0x86, zpy=0x96, abs=0x8E), 'STY': dict(zp=0x84, zpx=0x94, abs=0x8C),
    'TAX': dict(imp=0xAA), 'TAY': dict(imp=0xA8), 'TSX': dict(imp=0xBA), 'TXA': dict(imp=0x8A),
    'TXS': dict(imp=0x9A), 'TYA': dict(imp=0x98),
}
SIZE = {'imp': 1, 'acc': 1, 'imm': 2, 'zp': 2, 'zpx': 2, 'zpy': 2, 'indx': 2, 'indy': 2,
        'rel': 2, 'abs': 3, 'absx': 3, 'absy': 3, 'ind': 3}
SHIFTS = {'ASL', 'LSR', 'ROL', 'ROR'}
TOKEN = re.compile(r'\$[0-9A-Fa-f]+|%[01]+|\d+|[A-Za-z_][A-Za-z0-9_]*|[+\-()<>]')


class AsmError(Exception):
    pass


def evaluate(expr, syms, pass_no, where):
    expr = expr.strip()
    if expr.startswith('<'):
        return evaluate(expr[1:], syms, pass_no, where) & 0xFF
    if expr.startswith('>'):
        return (evaluate(expr[1:], syms, pass_no, where) >> 8) & 0xFF
    py = []
    pos = 0
    for m in TOKEN.finditer(expr):
        if expr[pos:m.start()].strip():
            raise AsmError('%s: bad expression %r' % (where, expr))
        pos = m.end()
        t = m.group(0)
        if t[0] == '$':
            py.append(str(int(t[1:], 16)))
        elif t[0] == '%':
            py.append(str(int(t[1:], 2)))
        elif t.isdigit():
            py.append(t)
        elif t[0].isalpha() or t[0] == '_':
            if t in syms:
                py.append(str(syms[t]))
            elif pass_no == 1:
                py.append('4096')
            else:
                raise AsmError('%s: undefined symbol %s' % (where, t))
        else:
            py.append(t)
    if expr[pos:].strip():
        raise AsmError('%s: bad expression %r' % (where, expr))
    return eval(' '.join(py), {'__builtins__': {}}, {})


def classify(mn, arg):
    a = arg.strip()
    if a == '':
        return ('acc' if mn in SHIFTS else 'imp'), ''
    if mn in T and 'rel' in T[mn]:
        return 'rel', a
    if a.upper() == 'A' and mn in SHIFTS:
        return 'acc', ''
    if a.startswith('#'):
        return 'imm', a[1:]
    m = re.match(r'^\((.*),\s*[Xx]\)$', a)
    if m:
        return 'indx', m.group(1)
    m = re.match(r'^\((.*)\),\s*[Yy]$', a)
    if m:
        return 'indy', m.group(1)
    m = re.match(r'^\((.*)\)$', a)
    if m:
        return 'ind', m.group(1)
    m = re.match(r'^(.*),\s*[Xx]$', a)
    if m:
        return 'absx', m.group(1)
    m = re.match(r'^(.*),\s*[Yy]$', a)
    if m:
        return 'absy', m.group(1)
    return 'abs', a


def pick_mode(mode, val, tab, where):
    if mode == 'abs':
        if val < 256 and 'zp' in tab:
            return 'zp'
        if 'abs' in tab:
            return 'abs'
    if mode == 'absx':
        if val < 256 and 'zpx' in tab:
            return 'zpx'
        return 'absx'
    if mode == 'absy':
        if val < 256 and 'zpy' in tab:
            return 'zpy'
        return 'absy'
    return mode


def assemble(text):
    """Returns (memory dict addr->byte, symbols dict, list of (addr) for RUN if any)."""
    lines = text.splitlines()
    syms = {}
    mem = {}
    run = None
    for pass_no in (1, 2):
        pc = 0
        for lineno, raw in enumerate(lines, 1):
            where = 'line %d' % lineno
            body = raw.split(';', 1)[0]
            line = body.strip()
            if not line:
                continue
            if body[:1] not in (' ', '\t') and re.match(r'^[A-Za-z_]\w*$', line):
                syms[line] = pc              # MADS/XASM style: label alone in column 1
                continue
            m = re.match(r'^([A-Za-z_]\w*):\s*(.*)$', line)
            if m:
                syms[m.group(1)] = pc
                line = m.group(2).strip()
                if not line:
                    continue
            m = re.match(r'^([A-Za-z_]\w*)\s*=\s*(.+)$', line)
            if m:
                syms[m.group(1)] = evaluate(m.group(2), syms, pass_no, where)
                continue
            parts = line.split(None, 1)
            mn = parts[0].upper()
            arg = parts[1] if len(parts) > 1 else ''
            if mn == 'ORG':
                pc = evaluate(arg, syms, pass_no, where)
                continue
            if mn == 'RUN':
                run = evaluate(arg, syms, pass_no, where)
                continue
            if mn in ('INI', 'ICL', 'END', 'OPT'):
                continue
            if mn in ('.BYTE', '.BY'):
                items, cur, q = [], '', False
                for ch in arg:
                    if ch in ('"', "'"):
                        q = not q
                        cur += ch
                    elif ch == ',' and not q:
                        items.append(cur)
                        cur = ''
                    else:
                        cur += ch
                items.append(cur)
                for e in items:
                    e = e.strip()
                    if e[:1] == "'" and e[-1:] == "'":    # MADS: 'ATASCII'
                        for ch in e[1:-1]:
                            if pass_no == 2:
                                mem[pc] = ord(ch)
                            pc += 1
                        continue
                    v = evaluate(e, syms, pass_no, where)
                    if pass_no == 2:
                        if not -128 <= v <= 255:
                            raise AsmError('%s: byte out of range %d' % (where, v))
                        mem[pc] = v & 0xFF
                    pc += 1
                continue
            if mn in ('.WORD', '.DW'):
                for e in arg.split(','):
                    v = evaluate(e, syms, pass_no, where)
                    if pass_no == 2:
                        mem[pc] = v & 0xFF
                        mem[pc + 1] = (v >> 8) & 0xFF
                    pc += 2
                continue
            if mn not in T:
                raise AsmError('%s: unknown mnemonic %s' % (where, mn))
            tab = T[mn]
            mode, expr = classify(mn, arg)
            if mode == 'rel':
                target = evaluate(expr, syms, pass_no, where)
                off = target - (pc + 2)
                if pass_no == 2 and not -128 <= off <= 127:
                    raise AsmError('%s: branch out of range (%d)' % (where, off))
                if pass_no == 2:
                    mem[pc] = tab['rel']
                    mem[pc + 1] = off & 0xFF
                pc += 2
                continue
            val = evaluate(expr, syms, pass_no, where) if expr != '' else 0
            if mode in ('abs', 'absx', 'absy', 'ind') and mode == 'ind' and 'ind' not in tab:
                raise AsmError('%s: bad mode' % where)
            mode = pick_mode(mode, val, tab, where)
            if mode not in tab:
                raise AsmError('%s: %s does not support mode %s' % (where, mn, mode))
            opc = tab[mode]
            size = SIZE[mode]
            if pass_no == 2:
                if mode in ('imm', 'zp', 'zpx', 'zpy', 'indx', 'indy') and val > 255:
                    raise AsmError('%s: value $%X too large for byte operand' % (where, val))
                mem[pc] = opc
                if size == 2:
                    mem[pc + 1] = val & 0xFF
                if size == 3:
                    mem[pc + 1] = val & 0xFF
                    mem[pc + 2] = (val >> 8) & 0xFF
            pc += size
    return mem, syms, run
