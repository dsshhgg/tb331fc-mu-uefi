#!/usr/bin/env python3
"""Reproduce the historical TB331FC address-probe image without device access."""
import argparse
import hashlib
from pathlib import Path
import struct

STOCK_HASH = '2510b098380a573a40ee6600aa9124ced06a047c14c21e6bf7cd596fbbc3c14b'
STUB_HASH = '4be1c4e2652f71da760cd7e40f19c836ee4b2d474ebada8f4c86b6bce08b43ff'
OUTPUT_HASH = '736692dd0fa2bc1c6099c1a4043817205fcc46d481525d114805c3ab04bc790e'


def verified(path, size, digest):
    data = path.read_bytes()
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit(f'Unexpected input: {path.name}')
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('stock', 'stub', 'output'):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    stock = bytearray(verified(a.stock, 0x6000000, STOCK_HASH))
    stub = verified(a.stub, 1144, STUB_HASH)
    struct.pack_into('<I', stock, 8, 0x2919a00)
    struct.pack_into('<I', stock, 0x1004, 0x14a4627f)
    stock[0x2919a00:0x2919a00 + len(stub)] = stub
    digest = hashlib.sha256(stock).hexdigest()
    if digest != OUTPUT_HASH:
        raise SystemExit(f'Unexpected output digest: {digest}')
    with a.output.open('xb') as f:
        f.write(stock)
    print(digest)


if __name__ == '__main__':
    main()
