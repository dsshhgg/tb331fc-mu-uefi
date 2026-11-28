#!/usr/bin/env python3
"""Offline rebuild of the historical stock v4 handoff main/control probes."""
import argparse
import hashlib
from pathlib import Path
import struct
import subprocess

ROOT=Path(__file__).resolve().parent
GAP,GAP_END=0x2919A00,0x291A000
SIZE=0x6000000
STOCK_SHA='2510b098380a573a40ee6600aa9124ced06a047c14c21e6bf7cd596fbbc3c14b'
CONTROL_SHA='c20d59221c9f75d5064eb145db201bea56d54fe64fdfaf137ecf942743867eb4'
MAIN_SHA='139e2234c878f443d1637fa950c30156a43b75a97ff8b703f938ff4f8df22207'


def digest(b): return hashlib.sha256(b).hexdigest()
def run(*args): return subprocess.check_output(args,text=True)
def need(ok,msg):
    if not ok: raise SystemExit(msg)
def bbranch(src,dst):
    d=dst-src
    need(d%4==0 and -(1<<27)<=d<(1<<27),'invalid B range')
    return 0x14000000|((d>>2)&0x03ffffff)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stock',type=Path)
    p.add_argument('out',type=Path)
    a=p.parse_args()
    base=a.stock.read_bytes()
    need(len(base)==SIZE and digest(base)==STOCK_SHA,'stock baseline identity mismatch')
    need(base[GAP:GAP_END]==bytes(GAP_END-GAP),'stock gap is not zero')
    a.out.mkdir(parents=True,exist_ok=False)
    for tag,mode in [('control',1),('main',0)]:
        obj=a.out/(tag+'.o'); binf=a.out/(tag+'.bin')
        run('aarch64-linux-gnu-as','--defsym',f'CONTROL={mode}','-o',str(obj),str(ROOT/'handoff.S'))
        rel=run('aarch64-linux-gnu-readelf','-r',str(obj))
        need('There are no relocations' in rel,rel)
        run('aarch64-linux-gnu-objcopy','-O','binary','-j','.text',str(obj),str(binf))
        stub2=binf.read_bytes()
        need(len(stub2)%4==0 and 236<=len(stub2)<=GAP_END-GAP,'stub extent')
        img=bytearray(base)
        struct.pack_into('<I',img,8,0x2919a00)
        img[GAP:GAP+len(stub2)]=stub2
        struct.pack_into('<I',img,0x1004,bbranch(4,GAP-0x1000))
        ref=CONTROL_SHA if tag=='control' else MAIN_SHA
        need(digest(img)==ref,f'{tag}: unexpected image hash')
        out=a.out/(f'boot_a-stock-handoff-{tag}.img')
        with out.open('xb') as f:f.write(img)
        print(out.name,len(img),digest(img))
        (a.out/(tag+'.symbols.txt')).write_text(run('aarch64-linux-gnu-nm','-n','--defined-only',str(obj)),encoding='utf8')
        (a.out/(tag+'.relocations.txt')).write_text(rel,encoding='utf8')
        ref=CONTROL_SHA if tag=='control' else MAIN_SHA
        (a.out/(tag+'.expected-sha256.txt')).write_text(ref+'\n',encoding='ascii')
    print('Historical published hashes:',CONTROL_SHA,MAIN_SHA)
    print('This validates reproducible offline construction only, not current-device readiness.')

if __name__=='__main__': main()
