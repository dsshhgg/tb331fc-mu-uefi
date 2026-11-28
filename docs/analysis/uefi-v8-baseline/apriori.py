#!/usr/bin/env python3
"""Dump the APRIORI FFS section correctly and confirm Shell absence."""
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
    "de371f7c-dec4-4d21-adf1-593abcc15882": "ArmGicDxe",
    "b8d9777e-d72a-451f-9bdb-bafb52a68415": "ArmCpuDxe",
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
}

m = next(x for x in rep["modules"] if x["guid"].startswith("fc510ee7"))
off = m["fvrel"]
body = inner[off + 24: off + m["size"]]
print("APRIORI FFS fvrel=0x%x size=%d ; first 48 body bytes: %s" %
      (off, m["size"], " ".join("%02x" % b for b in body[:48])))

# section: Size(3) Type(1). Walk sections.
p = 0
while p + 4 <= len(body):
    sz = int.from_bytes(body[p:p + 3], "little")
    st = body[p + 3]
    print("  section @+0x%x type=0x%02x size=%d" % (p, st, sz))
    if sz < 4 or p + sz > len(body):
        break
    if st == 0x16 or (st & 0x7F) == 0x16:      # EFI_SECTION_APRIORI
        payload = body[p + 4:p + sz]
        n = len(payload) // 16
        print("    apriori entries: %d" % n)
        for k in range(n):
            g = payload[k * 16:(k + 1) * 16]
            gs = "%08x-%04x-%04x-%02x%02x-%02x%02x%02x%02x%02x%02x" % (
                struct.unpack_from("<I", g, 0)[0], struct.unpack_from("<H", g, 4)[0],
                struct.unpack_from("<H", g, 6)[0], g[8], g[9], g[10], g[11], g[12], g[13], g[14], g[15])
            print("      [%2d] %s  %s" % (k, gs, KNOWN.get(gs, "")))
    p += (sz + 3) & ~3

print("\n=== Shell check (exhaustive) ===")
SHELL_GUID = bytes.fromhex("83a5047c" + "9e3e" + "4f1c" + "ad65e05268d0b4d1")
print("  Shell.efi file GUID ffffffff? using EDK2 Shell GUID:", SHELL_GUID.hex())
print("  present:", inner.find(SHELL_GUID) >= 0)
for pat, lab in ((b"Shell", "ascii 'Shell'"),
                 ("Shell".encode("utf-16-le"), "utf16 'Shell'"),
                 (b"shell.efi", "ascii shell.efi"),
                 ("shell.efi".encode("utf-16-le"), "utf16 shell.efi")):
    print("  %-18s %d" % (lab, len(re.findall(re.escape(pat), inner))))

print("\n=== ACPI node coverage in DSDT ===")
dsdt = (D / "dsdt.aml").read_bytes()
print("  has UFS0/QCOM24A5 (storufs target):", b"QCOM24A5" in dsdt)
print("  has ACPIQCOM24A5 (_CID):", b"ACPIQCOM24A5" in dsdt)
print("  has USB host (USB0 or PNP0D10):", (b"USB0" in dsdt) or (b"PNP0D10" in dsdt))
print("  has ACPI0007 (processors) x:", dsdt.count(b"ACPI0007"))
print("  has ACPI0010 (container/PPT):", b"ACPI0010" in dsdt)
print("  has PNP0CA1 (GIC?):", b"PNP0CA1" in dsdt)
print("  has QCOM0497:", b"QCOM0497" in dsdt)
