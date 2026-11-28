#!/usr/bin/env python3
"""Final pass: correct FV-relative 8-byte alignment for the FFS walk, plus the
USB0 ACPI context. Produces modules.json / modules.txt used by the report."""
import json
import re
import struct
from pathlib import Path

D = Path(__file__).resolve().parent
inner = (D / "inner_fv.bin").read_bytes()

FV0 = inner.find(b"_FVH") - 0x28
FVLEN = struct.unpack_from("<Q", inner, FV0 + 0x20)[0]
HDRLEN = struct.unpack_from("<H", inner, FV0 + 0x30)[0]
print("inner FV at 0x%x len 0x%x hdr 0x%x" % (FV0, FVLEN, HDRLEN))

FFS_TYPES = {0x01: "RAW", 0x02: "FREEFORM", 0x03: "SECURITY_CORE", 0x04: "PEI_CORE",
             0x05: "DXE_CORE", 0x06: "PEIM", 0x07: "DRIVER", 0x08: "COMBINED_PEIM_DRIVER",
             0x09: "APPLICATION", 0x0A: "SMM", 0x0B: "FIRMWARE_VOLUME_IMAGE",
             0x0C: "COMBINED_SMM_DXE", 0x0D: "SMM_CORE", 0x0E: "MM_STANDALONE",
             0x0F: "MM_CORE_STANDALONE", 0xF0: "FFS_PAD"}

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
    "fc510ee7-ffdc-11d4-bd41-0080c73c8881": "APRIORI",
    "d93ce3d8-a7eb-4730-8c8e-cc466a9ecc3c": "ReportStatusCodeRouterRuntimeDxe",
    "6c2004ef-4e0e-4be4-b14c-340eb4aa5891": "StatusCodeHandlerRuntimeDxe",
    "f541d663-4a48-40aa-aabf-ff158ccae34c": "SmemDxe",
    "8e9bd160-b184-11df-94e2-0800200c9a66": "DALSys",
    "af9763a2-033b-4109-8e17-56a98d380c92": "HWIODxeDriver",
    "7e374e25-8e01-4fee-87f2-390c23c606cd": "AcpiTables",
    "fb14ecd8-9432-48b8-a692-ae4bc19d568b": "MassStorage(app)",
    "eec25bdc-67f2-4d95-b1d5-f81b2039d11d": "BootManagerMenuApp",
    "50670071-478f-4be7-ad13-8754f379c62f": "MsBootPolicy",
    "cc680c97-94ce-4c09-a377-4bed5e6e9cb9": "UFPLoader",
}


def gs(b):
    return "%08x-%04x-%04x-%02x%02x-%02x%02x%02x%02x%02x%02x" % (
        struct.unpack_from("<I", b, 0)[0], struct.unpack_from("<H", b, 4)[0],
        struct.unpack_from("<H", b, 6)[0], b[8], b[9], b[10], b[11], b[12], b[13], b[14], b[15])


pos = FV0 + HDRLEN
end = FV0 + FVLEN
mods = []
while pos + 24 <= end:
    attr = inner[pos + 0x13]
    if attr & 0x01:
        size = struct.unpack_from("<Q", inner, pos + 0x18)[0]
        hdr = 32
    else:
        size = int.from_bytes(inner[pos + 0x14:pos + 0x17], "little")
        hdr = 24
    ft = inner[pos + 0x12]
    if size < hdr or pos + size > end or size == 0:
        print("stop at fvrel 0x%x type=0x%02x attr=0x%02x size=%d" %
              (pos - FV0, ft, attr, size))
        break
    g = gs(inner[pos:pos + 16])
    name = KNOWN.get(g, "")
    if ft == 0x02 and g.startswith("a1e235de"):
        name = "SecParti.cfg"
    mods.append({"fvrel": pos - FV0, "type": ft, "type_name": FFS_TYPES.get(ft, hex(ft)),
                 "attr": attr, "size": size, "guid": g, "name": name})
    # step to next 8-byte boundary measured from the FV start
    nxt = pos + size
    rel = nxt - FV0
    if rel % 8:
        nxt = FV0 + rel + (8 - rel % 8)
    pos = nxt

print("files: %d ; walked to fvrel 0x%x (fv end 0x%x)" % (len(mods), pos - FV0, FVLEN))
print()
for m in mods:
    mark = "*" if m["name"] else " "
    print("%s fvrel 0x%06x %-18s attr=0x%02x %7d  %-38s %s" %
          (mark, m["fvrel"], m["type_name"], m["attr"], m["size"], m["guid"], m["name"]))

(D / "modules.json").write_text(json.dumps(mods, indent=2), "utf-8")

print("\n=== USB0 ACPI context ===")
dsdt = (D / "dsdt.aml").read_bytes()
i = dsdt.find(b"USB0")
print("  USB0 at 0x%x; context:" % i)
print("  " + " ".join("%02x" % b for b in dsdt[max(0, i - 16):i + 80]))
print("  ascii: " + "".join(chr(b) if 32 <= b < 127 else "." for b in dsdt[max(0, i - 16):i + 80]))
