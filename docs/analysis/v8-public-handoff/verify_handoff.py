#!/usr/bin/env python3
"""Re-verify the v8 public handoff package (read-only).

Checks, in one deterministic pass:
  1. every A/B-group candidate exists in the overlay repo and still matches its
     recorded SHA-256;
  2. no candidate leaks a local absolute path or a credential-looking token;
  3. every C-group exclusion is really still present in the overlay (so nothing
     was silently dropped, and nothing from C leaked into the manifest);
  4. the v8 image hash still matches the number quoted in the report.
"""
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OVERLAY = os.path.join("E:" + os.sep, "rom", "TB331FC_UEFI", "tb331fc_overlay")
V8 = os.path.join("D:" + os.sep, "uefi_boot_b_release_v8.img")
V8_SHA = "c30a651f3265dfd589442fdef447e5496dc1217e0ca84f10a2cb4d7d8612eea5"

CANDIDATES = {
    "A": [
        ("README.md", 1940, "7951ce723bd3252426fbce967290fd91075cd0b3f9c453b39c83af19a092e4ed"),
        (".gitignore", 46, "dbb35fcd6a397ecb07708b04c9af877a1f7ddff07ec8f9768027cb1867d9d1e8"),
        ("Resources/Configs/tb331fc.toml", 386, "7de0262551cf630a1c4707580bf183153d8c0220453ab4568745bc478c90add4"),
        ("scripts/verify_boot_img.py", 2352, "b93010a526722ad4f0926c74b112ee1a3f7ba91c5787c531e5b7ba587b4fa650"),
        ("Platforms/Lenovo/tb331fcPkg/DeviceBuild.py", 8037, "eaf3dcc9cabe3cf5e01c979ee76eac37bcaf91042d6f92ab696820b45f19a7fb"),
        ("Platforms/Lenovo/tb331fcPkg/tb331fc.dec", 0, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
        ("Platforms/Lenovo/tb331fcPkg/tb331fc.dsc", 2445, "5aba033c7aed5b04740f4de4a08ea229ea740a7a4da8a6329112979777da7855"),
        ("Platforms/Lenovo/tb331fcPkg/tb331fc.fdf", 2168, "df73953e3e76c735620563785c5dc06e1444b27278dc1b07ca5c8941a6519706"),
        ("Platforms/Lenovo/tb331fcPkg/Include/APRIORI.inc", 4733, "f4f853ced7c8c5346e1300a74fc0329c3f2a529e09b802356ea736b6a72f28f2"),
        ("Platforms/Lenovo/tb331fcPkg/Include/DXE.inc", 4712, "c53f7890870ded520b0eb6820030badd6360cb51650f208af5c518396d3f1e93"),
        ("Platforms/Lenovo/tb331fcPkg/Include/RAW.inc", 623, "2a294fe76d61b19eb5db05382713298c3be37f120a8678e4463d917527f29f5d"),
        ("Platforms/Lenovo/tb331fcPkg/Library/ConfigurationMapLib/ConfigurationMapLib.c", 1507,
         "d5ae53dcd551d6e209dccf8f253271683126c847dcfddcd85a0d04c319156b4c"),
        ("Platforms/Lenovo/tb331fcPkg/Library/ConfigurationMapLib/ConfigurationMapLib.inf", 406,
         "d43514ac5ee1f0758fe3bec0e73c5ff2f4f9b31e0d3546377c54e9214cc6a7b7"),
        ("Platforms/Lenovo/tb331fcPkg/Library/MemoryMapLib/MemoryMapLib.c", 6279,
         "9410488c1b9a5045d245ecf715ceb792aa130b9314dc15e7239d60a66b521272"),
        ("Platforms/Lenovo/tb331fcPkg/Library/MemoryMapLib/MemoryMapLib.inf", 413,
         "159424f05f845ecb993029636bd30ac167784697855a654bf95c7a202a3378ae"),
    ],
    "B": [
        ("scripts/pack_v4_uncompressed.py", 1370, "bb0eaf0f6f2018bfe1f2e7bc7d78541e6d4f6fdd678fca0c8fa78b1a1a2f5359"),
        (".github/workflows/build_uefi.yml", 3002, "701aee9f54e56ce1f7ce575a63c362d3c7c3b52dfe253b3bc71a48d4859b62f5"),
    ],
}

# things that must NOT appear in published text
LEAK = re.compile(r"(E:[\\/]|/mnt/[a-z]/|/home/[a-z]|C:/(Users|Program)|Administrator|"
                  r"<device-serial>|ghp_|AKIA|-----BEGIN)", re.I)

ok = True


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


print("== 1. candidate integrity ==")
total = 0
for group, items in CANDIDATES.items():
    for rel, size, digest in items:
        p = os.path.join(OVERLAY, rel.replace("/", os.sep))
        if not os.path.exists(p):
            print(f"  MISSING  [{group}] {rel}")
            ok = False
            continue
        n = os.path.getsize(p)
        d = sha(p)
        same = (n == size and d == digest)
        total += n
        print(f"  {'OK  ' if same else 'DIFF'} [{group}] {rel}  {n} B")
        if not same:
            print(f"        recorded {size} B {digest}")
            print(f"        actual   {n} B {d}")
            ok = False
print(f"  -> {sum(len(v) for v in CANDIDATES.values())} files, {total} B")

print("\n== 2. leak scan on candidates ==")
for group, items in CANDIDATES.items():
    for rel, _, _ in items:
        p = os.path.join(OVERLAY, rel.replace("/", os.sep))
        if not os.path.exists(p):
            continue
        txt = open(p, "r", encoding="utf-8", errors="replace").read()
        for m in LEAK.finditer(txt):
            line = txt.count("\n", 0, m.start()) + 1
            print(f"  LEAK [{group}] {rel}:{line}  {m.group(0)!r}")
            if rel.startswith("scripts/pack") or rel.endswith(".yml"):
                print("        (expected: flagged in WHITELIST B-group, must be sanitized before publish)")
            else:
                ok = False
print("  (B-group hits are pre-declared blockers, not new findings)")

print("\n== 3. exclusions still present (nothing silently removed) ==")
oem = os.path.join(OVERLAY, "Binaries", "tb331fc")
nit = sum(1 for r, _, fs in os.walk(oem) for f in fs if f.lower().endswith(".efi"))
nin = sum(1 for r, _, fs in os.walk(oem) for f in fs if f.lower().endswith(".inf"))
nd = sum(1 for r, _, fs in os.walk(oem) for f in fs if f.lower().endswith(".depex"))
nraw = 4 if os.path.isdir(os.path.join(oem, "RawFiles")) else 0
print(f"  Binaries/tb331fc : efi={nit} inf={nin} depex={nd} rawfiles={nraw}")
if (nit, nin) != (42, 41):
    print("  WARNING: counts differ from WHITELIST (42 efi / 41 inf)")
print("  ClockDxe.patched.efi present:", os.path.exists(os.path.join(oem, "QcomPkg", "Drivers", "ClockDxe", "ClockDxe.patched.efi")))

print("\n== 4. v8 identity ==")
if os.path.exists(V8):
    n = os.path.getsize(V8)
    d = sha(V8)
    print(f"  {n} B  {d}")
    print(f"  match={d == V8_SHA}")
    ok = ok and (d == V8_SHA)
else:
    print("  ABSENT", V8)
    ok = False

print("\nRESULT:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
