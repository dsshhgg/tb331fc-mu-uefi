#!/usr/bin/env python3
"""DSDT decode for v8: list _HID/_CID/_ADR so we know which ACPI device IDs
Windows ARM64 will see (esp. the UFS controller that storufs binds to)."""
import json
import re
from pathlib import Path

D = Path(__file__).resolve().parent
inner = (D / "inner_fv.bin").read_bytes()
rep = json.loads((D / "unpack.json").read_text("utf-8"))
a = next(t for t in rep["acpi_tables"] if t["sig"] == "DSDT")
dsdt = inner[a["off"]:a["off"] + a["len"]]
(D / "dsdt.aml").write_bytes(dsdt)
print("DSDT %d B  oem=%s/%s rev=%d  checksum_sum=%d" %
      (len(dsdt), a["oem"], a["tid"], a["rev"], sum(dsdt) % 256))

# every 4-char AML NameSeg that follows a NameOp(0x08)
print("\nNameSegs (first 60):")
segs = []
for m in re.finditer(rb"\x08([A-Z_][A-Z0-9_]{3})", dsdt):
    segs.append(m.group(1).decode())
print("  " + ", ".join(segs[:60]))

print("\nall 4-8 char HID-like strings:")
ids = sorted({m.group(0).decode("latin-1") for m in re.finditer(rb"(?:QCOM|PNP|ACPI|ARMH|MSFT)[0-9A-Z]{3,4}", dsdt)})
for i in ids:
    print("  %s x%d" % (i, dsdt.count(i.encode())))

print("\n_UID / device blocks (grep QCOM24A5 context):")
for tok in (b"QCOM24A5", b"QCOM24A6", b"PNP0D10"):
    for m in re.finditer(re.escape(tok), dsdt):
        o = m.start()
        print("  %s @0x%x  ctx=%r" % (tok.decode(), o,
              dsdt[max(0, o - 24):o + 32]))

print("\nfull printable string table in DSDT (len>=4):")
strs = [s.decode("latin-1") for s in re.findall(rb"[\x20-\x7e]{4,}", dsdt)]
seen = []
for s in strs:
    if s not in seen:
        seen.append(s)
print("  " + " | ".join(seen[:40]))
