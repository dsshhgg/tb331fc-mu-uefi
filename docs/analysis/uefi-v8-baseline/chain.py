#!/usr/bin/env python3
"""v8: APRIORI dispatch order, EFI Shell presence, SSDT content, DSDT USB check."""
import json
import re
import struct
from pathlib import Path

D = Path(__file__).resolve().parent
inner = (D / "inner_fv.bin").read_bytes()
rep = json.loads((D / "unpack.json").read_text("utf-8"))

KNOWN = {
    "d6a2cb7f-6a18-4e2f-b43b-9920a733700a": "DxeCore",
    "80cf7257-87ab-47f9-a3fe-d50b76d89541": "PcdDxe",
    "90a49afd-422f-08ae-9611-e788d3804845": "EnvDxe",
    "b8d9777e-d72a-451f-9bdb-bafb52a68415": "ArmCpuDxe",
    "de371f7c-dec4-4d21-adf1-593abcc15882": "ArmGicDxe",
    "4c6e0267-c77d-410d-8100-1495911a989d": "MetronomeDxe",
    "49ea041e-6752-42ca-b0b1-7344fe2546b7": "ArmTimerDxe",
    "dcfd1e6d-788d-4ffc-8e1b-ca2f75651a92": "SimpleFbDxe",
    "cccb0c28-4b24-11d5-9a5a-0090273fc14d": "GraphicsConsoleDxe",
    "6b38f7b4-ad98-40e9-9093-aca2b5a253c4": "DiskIoDxe",
    "1fa1f39e-feff-4aae-bd7b-38a070a3b609": "PartitionDxe",
    "961578fe-b6b7-44c3-af35-6bc705cd2b1f": "EnhancedFatDxe",
    "0d35cd8e-97ea-4f9a-96af-0f0d89f76567": "UFSDxe",
    "b7f50e91-a759-412c-ade4-dcd03e7f7c28": "XhciDxe",
    "240612b7-a063-11d4-9a3a-0090273fc14d": "UsbBusDxe",
    "9fb4b4a7-42c0-4bcd-8540-9bcc6711f83e": "UsbMassStorageDxe",
    "2d2e62cf-9ecf-43b7-8219-94e7fc713dfe": "UsbKbDxe",
    "ebf342fe-b1d3-4ef8-957c-8048606ff671": "UsbConfigDxe",
    "50670071-478f-4be7-ad13-8754f379c62f": "MsBootPolicy",
    "eec25bdc-67f2-4d95-b1d5-f81b2039d11d": "BootManagerMenuApp",
}

# --- APRIORI ---
print("=== APRIORI file (fc510ee7) ===")
for m in rep["modules"]:
    if m["guid"].startswith("fc510ee7"):
        off = m["fvrel"]
        # section header inside the FFS file
        ffs_hdr = 24
        body = inner[off + ffs_hdr: off + m["size"]]
        ssz = int.from_bytes(body[0:3], "little")
        st = body[3]
        print("  FFS at fvrel 0x%x size=%d section type=0x%02x size=%d" % (off, m["size"], st, ssz))
        payload = body[4:ssz]
        # APRIORI section: block size 4 (or 8 in newer). Try 4-byte GUIDs.
        n = len(payload) // 16
        print("  entries (16-byte GUIDs, %d raw):" % n)
        for k in range(n):
            g = payload[k * 16:(k + 1) * 16]
            gs = "%08x-%04x-%04x-%02x%02x-%02x%02x%02x%02x%02x%02x" % (
                struct.unpack_from("<I", g, 0)[0], struct.unpack_from("<H", g, 4)[0],
                struct.unpack_from("<H", g, 6)[0], g[8], g[9], g[10], g[11], g[12], g[13], g[14], g[15])
            print("    [%2d] %s  %s" % (k, gs, KNOWN.get(gs, "")))

# --- EFI Shell ---
print("\n=== EFI Shell ===")
SHELL_GUID = bytes.fromhex("83a5047c3e9e1c4f" + "ad65" + "e05268d0b4d1")
hit = inner.find(SHELL_GUID)
print("  EDK2 Shell file GUID present: %s (%s)" % (hit >= 0, hex(hit) if hit >= 0 else "-"))
for tok in (b"Shell", b"shell.efi", b"Shell.efi"):
    print("  %-10r ascii=%d utf16=%d" % (tok, inner.count(tok),
                                          inner.count(tok.decode().encode("utf-16-le"))))
# any *.efi strings at all
efis = sorted({m.group(0).decode("latin-1") for m in re.finditer(rb"[A-Za-z0-9_\-]{2,20}\.efi", inner)})
print("  *.efi strings: %s" % (efis or "none"))
efis_u = sorted({m.group(0).decode("utf-16-le", "ignore") for m in re.finditer(
    rb"(?:[A-Za-z0-9_\-]\x00){2,20}\.\x00e\x00f\x00i\x00", inner)})
print("  *.efi (utf16): %s" % (efis_u or "none"))

# --- SSDT ---
print("\n=== SSDT ===")
a = next(t for t in rep["acpi_tables"] if t["sig"] == "SSDT")
ssdt = inner[a["off"]:a["off"] + a["len"]]
print("  %d B oem=%s/%s rev=%d sum=%d" % (len(ssdt), a["oem"], a["tid"], a["rev"], sum(ssdt) % 256))
print("  hex: " + " ".join("%02x" % b for b in ssdt))

# --- DSDT USB / display devices ---
print("\n=== DSDT devices present ===")
dsdt = (D / "dsdt.aml").read_bytes()
segs = [m.group(1).decode() for m in re.finditer(rb"\x08([A-Z_][A-Z0-9_]{3})", dsdt)]
dev_like = [s for s in segs if s not in ("PSUB", "SOID", "SIDS", "SIDV", "SVMJ", "SVMI",
                                          "SDFE", "SFES", "SIDM", "SOSN", "PLST", "RMTB",
                                          "RMTX", "RFMB", "RFMS", "RFAB", "RFAS", "TPMA",
                                          "TDTV", "TCMA", "TCML")]
print("  NameSegs: %s" % dev_like)
for tok in (b"USB0", b"PNP0D10", b"PNP0D0D", b"GPU0", b"MDSS", b"DISPLAY", b"TPZG",
            b"QCOM24A5", b"ACPI0007", b"ACPI0010", b"PNP0CA1", b"QCOM0497"):
    print("  %-10s x%d" % (tok.decode(), dsdt.count(tok)))
print("\n  => USB host ACPI device: %s" % ("PRESENT" if (b"USB0" in dsdt or b"PNP0D10" in dsdt) else "ABSENT"))

# --- table set completeness ---
print("\n=== ACPI table set ===")
for t in rep["acpi_tables"]:
    print("  %-5s %5d B rev=%d %s/%s" % (t["sig"], t["len"], t["rev"], t["oem"], t["tid"]))
print("  XSDT/RSDP: %s" % ("present" if any(t["sig"] in ("XSDT",) for t in rep["acpi_tables"]) else
                            "not as a table entry (built at runtime by AcpiTableDxe)"))
