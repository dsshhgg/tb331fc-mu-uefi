#!/usr/bin/env python3
"""Independent offline validation of final images (does not import build.py)."""
from pathlib import Path
import argparse
from collections import Counter
import hashlib
import re
import struct
import subprocess

H = Path(__file__).resolve().parent
SIZE = 100663296
K = 0x1000
STUB, END = 0x2919a00, 0x291a000
VMA, PRIMARY = 0x2918a00, 0x2550000
LEN = 0x1e0
GATE = 0x90


def require(cond, explain):
    if not cond:
        raise SystemExit('FAIL: ' + explain)


def u(b, o, n=4, endian='little'):
    return int.from_bytes(b[o:o+n], endian)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def pinned(path, sha, length=None):
    b = path.read_bytes()
    require(digest(b) == sha and (length is None or len(b) == length), str(path))
    return b


def sign(x, bits):
    return (x ^ (1 << (bits-1))) - (1 << (bits-1))


def branch(op, pc):
    require(op >> 26 == 5, f'not a B opcode: {op:08x}')
    return pc + (sign(op & 0x3ffffff, 26) << 2)


def adr(op, pc):
    require((op & 0x9f00001f) == 0x10000009, 'not ADR x9')
    return pc + sign(((op >> 5) & 0x7ffff) << 2 | ((op >> 29) & 3), 21)


def diff_ranges(old, new):
    """Compare entire files, skipping equal pages; collect contiguous byte runs."""
    require(len(old) == len(new), 'length mismatch')
    a, b = memoryview(old), memoryview(new)
    runs = []
    for p in range(0, len(a), 0x1000):
        aa, bb = a[p:p+0x1000], b[p:p+0x1000]
        if aa == bb:
            continue
        for i, (x, y) in enumerate(zip(aa, bb), p):
            if x != y:
                if runs and runs[-1][1] == i:
                    runs[-1][1] += 1
                else:
                    runs.append([i, i+1])
    return runs


def fmt(runs):
    return f'{sum(e-s for s,e in runs)} differing bytes; half-open file ranges:\n' + '\n'.join(
        f'  [0x{s:08x}, 0x{e:08x})' for s,e in runs)


def v4(b, size, target):
    require(b[:8] == b'ANDROID!' and [u(b,i) for i in (8,12,0x14,0x28,0x62c)] == [size,0,0x630,4,0],
            'v4 header fields')
    require(b[K+0x38:K+0x3c] == b'ARMd' and u(b,K) == 0xfa405a4d and branch(u(b,K+4),4) == target,
            'Image header/entry')
    require(u(b,K+8,8) == 0 and u(b,K+16,8) == 0x29c0000 and size <= 0x29c0000,
            'Image header text_offset / image_size')
    f = b[-64:]
    require(f[:4] == b'AVBf' and tuple(u(f,o,8,'big') for o in (12,20,28)) == (0x2cac000,0x2cac000,0x380)
            and b[0x2ca8000:0x2ca8004] == b[0x2cac000:0x2cac004] == b'AVB0', 'AVB metadata identity')


def extract(out, tag, img, off, length, vma, label):
    path = out / (tag + '.' + label + '.from-img.bin')
    path.write_bytes(img[off:off+length])
    return subprocess.check_output(['aarch64-linux-gnu-objdump','-D','-b','binary','-m','aarch64',
                                    f'--adjust-vma={vma:#x}', path.name], cwd=out, text=True)


def instructions(dis):
    for line in dis.splitlines():
        m = re.fullmatch(r'\s*([a-f0-9]+):\s+([a-f0-9]{8})\s+(\S+)\s*(.*)', line)
        if m:
            pc, word, op, args = m.groups()
            yield int(pc,16), int(word,16), op, args.split('//')[0].strip().lower()


def check_code(code, dis, tag):
    table = {pc-VMA:(word,op,args) for pc,word,op,args in instructions(dis)}
    require(sorted(table) == list(range(0,LEN,4)), 'complete stub disassembly')
    allowed = set('mrs msr isb dsb mov movk orr eor lsl lsr stp sub cbz cbnz tbz dc add b adr br bti'.split())
    for word, op, args in table.values():
        require(op in allowed, 'non-whitelisted instruction/flag writer: '+op)
        require(all(9 <= int(n) <= 17 for n in re.findall(r'\b[xw](\d+)\b',args)), 'protected GPR used')
        require(not re.search(r'\b(sp|wsp|lr|nzcv)\b',args), 'stack/LR/NZCV used')
    selector, pc = u(code,GATE), VMA+GATE
    require(branch(selector,pc) == VMA+(0x94 if tag=='main' else 0x1a8), 'gate target')
    require(adr(u(code,0x94),VMA+0x94) == VMA+0x9c and u(code,0x98) == 0xd61f0120
            and u(code,0x9c) == 0xd503249f, 'separate indirect target/BTI')
    require(branch(u(code,0x1a4),VMA+0x1a4) == VMA+0x1a8 and branch(u(code,0x1dc), VMA+0x1dc) == PRIMARY,
            'B continuation and primary_entry target')
    require([(i,a) for i,(_,op,a) in table.items() if op=='msr'] == [(4,'daifset, #0xf'),(0x1d4,'daif, x17')],
            'only DAIF writable and it is restored')
    require([i for i,(_,_,a) in table.items() if re.search(r'\b[wx]17\b', a)] == [0,0x1d4]
            and table[0][2] == 'x17, daif', 'DAIF save register reserved')
    require(Counter(a for _,op,a in table.values() if op=='mrs') == Counter({'x17, daif':1,
            'x10, currentel':1, 'x10, sctlr_el1':1, 'x10, sctlr_el2':1, 'x10, sctlr_el3':1,
            'x10, cntfrq_el0':2, 'x11, cntpct_el0':2, 'x13, cntpct_el0':2}), 'system read set')
    require([(i,a) for i,(_,op,a) in table.items() if op=='stp'] == [(0x20,'x12, x12, [x14], #16'),
            (0x38,'x12, x12, [x14], #16'), (0x140,'x11, x11, [x14], #16'), (0x150,'x12, x12, [x14], #16'),
            (0x160,'x10, x10, [x14], #16'), (0x170,'x13, x13, [x14], #16')], 'only known writes')
    require([(i,a) for i,(_,op,a) in table.items() if op=='dc'] == [(0x50,'civac, x14'),(0x190,'civac, x14')],
            'cache maintenance only in two known loops')
    require(code[0x64:0x90] == code[0x1a8:0x1d4], 'shared timer semantics (both finite polls)')
    for o in (0x64,0x1a8):
        words = [u(code,o+n*4) for n in range(11)]
        require(words[1] == 0x3400014a and words[2] == 0xd37ff94a and words[4] == 0xd2a8000f
                and words[8:] == [0xb6f8006e,0xd10005ef,0xb5ffff6f], 'timer zero, scale, budget and loop opcodes')
    return table


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stock', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    out = args.output.resolve()
    base = pinned(args.stock,'2510b098380a573a40ee6600aa9124ced06a047c14c21e6bf7cd596fbbc3c14b',SIZE)
    v4(base,0x2918a00,PRIMARY)
    require(base[STUB:END] == bytes(END-STUB) and base[END] == 0xd0, 'exact stock zero gap')
    rec = ['All lengths use bytes; offsets are file-relative unless specified.',
           'Android v4 kernel_size=0x2919a00, arm64 image_size=0x29c0000, text_offset=0; original stock kernel_size=0x2918a00.',
           'AVBf points to the AVB0 at 0x2cac000, length 0x380; note the separate AVB0 at 0x2ca8000.',
           'All stock/non-stock AVB metadata bytes preserved; no resigning or AVB validity claim.']
    bits = {}
    for tag, expected in [('main','139e2234c878f443d1637fa950c30156a43b75a97ff8b703f938ff4f8df22207'),
                          ('control','c20d59221c9f75d5064eb145db201bea56d54fe64fdfaf137ecf942743867eb4')]:
        path = out / f'boot_a-stock-handoff-{tag}.img'
        final = pinned(path,expected,SIZE)
        bits[tag] = final
        v4(final,0x2919a00,VMA)
        binary = final[STUB:STUB+LEN]
        require(binary == (out/f'{tag}.bin').read_bytes(),'final image bytes vs assembled .text')
        orig = diff_ranges(base, final)
        require(orig[:2] == [[9,10],[0x1004,0x1007]] and all(STUB<=i<j<=STUB+LEN for i,j in orig[2:]),
                'scope of stock→candidate differences')
        rec += ['', f'{path.name}: {SIZE} B sha256 {digest(final)}',
                f'extracted stub: {len(binary)} B sha256 {digest(binary)}', 
                'vs exact factory image: '+fmt(orig)]
        raw = extract(out,tag,final,K,8,0,'code01') + extract(out,tag,final,STUB,LEN,VMA,'stub') + \
              extract(out,tag,final,K+PRIMARY,24,PRIMARY,'primary')
        (out/f'{tag}.final-disasm.txt').write_text(raw,encoding='utf-8')
        check_code(binary, raw.split(f'{tag}.stub.from-img.bin:')[1].split(f'{tag}.primary.from-img.bin:')[0], tag)
    diff = diff_ranges(bits['main'],bits['control'])
    require(diff == [[STUB+GATE,STUB+GATE+1]],'main/control differ by exactly one byte in one branch word')
    rec += ['', 'main vs control: '+fmt(diff),
            f'main/control gate machine word: {u(bits["main"],STUB+GATE):08x}/{u(bits["control"],STUB+GATE):08x}',
            'PASS: input and output identities, full-image diff, extracted code, exclusive gate, register/return contract, and AVB metadata.']
    (out/'verification.txt').write_text('\n'.join(rec)+'\n',encoding='utf-8')
    print(rec[-1])


if __name__ == '__main__':
    main()
