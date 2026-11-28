#!/usr/bin/env python3
"""Identify v8 inner-FV modules by known GUID, check EFI Shell / BDS / storage chain,
and scan the DSDT for the device IDs Windows needs."""
import json
import re
import struct
from pathlib import Path

D = Path(__file__).resolve().parent
inner = (D / "inner_fv.bin").read_bytes()
rep = json.loads((D / "unpack.json").read_text("utf-8"))

KNOWN = {
    # EDK2 / Mu core
    "d6a2cb7f-6a18-4e2f-b43b-9920a733700a": "DxeCore",
    "80cf7257-87ab-47f9-a3fe-d50b76d89541": "PcdDxe",
    "90a49afd-422f-08ae-9611-e788d3804845": "EnvDxe",
    "d93ce3d8-a7eb-4730-8c8e-cc466a9ecc3c": "ReportStatusCodeRouterRuntimeDxe",
    "6c2004ef-4e0e-4be4-b14c-340eb4aa5891": "StatusCodeHandlerRuntimeDxe",
    "b601f8c4-43b7-4784-95b1-f4226cb40cee": "RuntimeDxe",
    "b8d9777e-d72a-451f-9bdb-bafb52a68415": "ArmCpuDxe",
    "de371f7c-dec4-4d21-adf1-593abcc15882": "ArmGicDxe",
    "4c6e0267-c77d-410d-8100-1495911a989d": "MetronomeDxe",
    "49ea041e-6752-42ca-b0b1-7344fe2546b7": "ArmTimerDxe",
    "dcfd1e6d-788d-4ffc-8e1b-ca2f75651a92": "SimpleFbDxe",
    "cccb0c28-4b24-11d5-9a5a-0090273fc14d": "GraphicsConsoleDxe",
    "fc510ee7-ffdc-11d4-bd41-0080c73c8881": "FvSimpleFileSystemDxe?/FreeformFile",
    # storage chain
    "6b38f7b4-ad98-40e9-9093-aca2b5a253c4": "DiskIoDxe",
    "1fa1f39e-feff-4aae-bd7b-38a070a3b609": "PartitionDxe",
    "961578fe-b6b7-44c3-af35-6bc705cd2b1f": "EnhancedFatDxe",
    "0d35cd8e-97ea-4f9a-96af-0f0d89f76567": "UFSDxe",
    "5bd181db-0487-4f1a-ae73-820e165611b3": "SdccDxe?",
    # USB host chain
    "b7f50e91-a759-412c-ade4-dcd03e7f7c28": "XhciDxe",
    "240612b7-a063-11d4-9a3a-0090273fc14d": "UsbBusDxe",
    "9fb4b4a7-42c0-4bcd-8540-9bcc6711f83e": "UsbMassStorageDxe",
    "2d2e62cf-9ecf-43b7-8219-94e7fc713dfe": "UsbKbDxe",
    "9a00771f-36d4-4dd5-8916-c48ed9b16b86": "UsbMouseDxe?",
    "ebf342fe-b1d3-4ef8-957c-8048606ff671": "UsbConfigDxe?",
    # ACPI
    "7e374e25-8e01-4fee-87f2-390c23c606cd": "AcpiTables.inf",
    # Qualcomm
    "8e9bd160-b184-11df-94e2-0800200c9a66": "DALSys",
    "af9763a2-033b-4109-8e17-56a98d380c92": "HWIODxeDriver",
    "f541d663-4a48-40aa-aabf-ff158ccae34c": "SmemDxe",
    # apps
    "fb14ecd8-9432-48b8-a692-ae4bc19d568b": "MassStorage (app)",
    "eec25bdc-67f2-4d95-b1d5-f81b2039d11d": "BootManagerMenuApp",
    "50670071-478f-4be7-ad13-8754f379c62f": "MsBootPolicy",
    "cc680c97-94ce-4c09-a377-4bed5e6e9cb9": "UFPLoader",
}

print("=== module map (inner FV) ===")
found = {}
for m in rep["modules"]:
    g = m["guid"]
    nm = KNOWN.get(g) or m["ui_name"] or ""
    if nm:
        found[nm] = g
        print("  +0x%06x %-26s %-38s %7d  %s" %
              (m["fvrel"], m["type_name"], g, m["size"], nm))

print("\n=== required-chain presence ===")
def has(x):
    return "YES" if x in found else "NO"
chain = [
    ("GOP / framebuffer", ["SimpleFbDxe"]),
    ("text console on GOP", ["GraphicsConsoleDxe"]),
    ("BDS boot menu UI", ["BootManagerMenuApp"]),
    ("boot policy app", ["MsBootPolicy"]),
    ("DiskIo", ["DiskIoDxe"]),
    ("Partition (GPT/MBR)", ["PartitionDxe"]),
    ("FAT filesystem", ["EnhancedFatDxe"]),
    ("USB host controller", ["XhciDxe"]),
    ("USB bus", ["UsbBusDxe"]),
    ("USB mass storage (BOT)", ["UsbMassStorageDxe"]),
    ("USB keyboard", ["UsbKbDxe"]),
    ("UFS block device", ["UFSDxe"]),
    ("ACPI tables", ["AcpiTables.inf"]),
]
for label, keys in chain:
    st = ", ".join("%s=%s" % (k, has(k)) for k in keys)
    print("  %-24s %s" % (label, st))

print("\n=== EFI Shell / BOOTAA64 fallback strings ===")
for kw in ("Shell", "Shell.efi", "EFI Shell", "\\EFI\\BOOT", "BOOTAA64", "BootOrder",
           "BootManagerMenu", "Internal Shell"):
    a = len(re.findall(re.escape(kw.encode()), inner))
    u = len(re.findall(re.escape(kw.encode("utf-16-le")), inner))
    print("  %-18s ascii=%d utf16=%d" % (kw, a, u))

print("\n=== UTF-16 strings containing EFI\\BOOT ===")
pat = "\\EFI\\BOOT".encode("utf-16-le")
start = 0
while True:
    i = inner.find(pat, start)
    if i < 0:
        break
    s = i
    while s > 0 and inner[s - 2] != 0 or (inner[s - 1] != 0 and s > 0):
        s -= 2
    chunk = inner[max(0, i - 40):i + 80]
    txt = chunk.decode("utf-16-le", "ignore")
    print("  @0x%06x %r" % (i, txt))
    start = i + 2

print("\n=== DSDT device IDs ===")
# find DSDT
dsdt = None
for a in rep["acpi_tables"]:
    if a["sig"] == "DSDT":
        dsdt = inner[a["off"]:a["off"] + a["len"]]
        print("  DSDT @0x%x len=%d rev=%d oem=%s/%s" % (a["off"], a["len"], a["rev"], a["oem"], a["tid"]))
if dsdt:
    for hid in (b"QCOM24A5", b"QCOM24A6", b"PNP0D10", b"ACPI0007", b"QCOM2512",
                b"QCOM24A4", b"UFS0", b"USB0", b"GPU0", b"QCOM2501"):
        n = dsdt.count(hid)
        if n:
            print("    HID %-10s x%d" % (hid.decode(), n))
    # decode _HID strings generically
    ids = sorted({m.group(0).decode() for m in re.finditer(rb"QCOM[0-9A-F]{4}", dsdt)})
    print("    all QCOM ids: %s" % ids)
    ids2 = sorted({m.group(0).decode() for m in re.finditer(rb"PNP[0-9A-F]{4}", dsdt)})
    print("    all PNP ids : %s" % ids2)
