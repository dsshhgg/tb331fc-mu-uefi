#!/usr/bin/env python3
"""Parse the APRIORI GUID list (FFS@0x78, hdr=32, RAW section type 0x19)."""
import json
import struct
from pathlib import Path

D = Path(__file__).resolve().parent
inner = (D / "inner_fv.bin").read_bytes()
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
    "d93ce3d8-a7eb-4730-8c8e-cc466a9ecc3c": "ReportStatusCodeRouterRuntimeDxe",
    "6c2004ef-4e0e-4be4-b14c-340eb4aa5891": "StatusCodeHandlerRuntimeDxe",
    "f541d663-4a48-40aa-aabf-ff158ccae34c": "SmemDxe",
    "8e9bd160-b184-11df-94e2-0800200c9a66": "DALSys",
    "af9763a2-033b-4109-8e17-56a98d380c92": "HWIODxeDriver",
    "b601f8c4-43b7-4784-95b1-f4226cb40cee": "RuntimeDxe",
}
off = 0x78
hdr = 32
p = off + hdr
sz = int.from_bytes(inner[p:p + 3], "little")
st = inner[p + 3]
print("APRIORI FFS@0x%x hdr=%d -> section type=0x%02x size=%d" % (off, hdr, st, sz))
payload = inner[p + 4:p + sz]
n = len(payload) // 16
print("entries: %d" % n)
rows = []
for k in range(n):
    g = payload[k * 16:(k + 1) * 16]
    gs = "%08x-%04x-%04x-%02x%02x-%02x%02x%02x%02x%02x%02x" % (
        struct.unpack_from("<I", g, 0)[0], struct.unpack_from("<H", g, 4)[0],
        struct.unpack_from("<H", g, 6)[0], g[8], g[9], g[10], g[11], g[12], g[13], g[14], g[15])
    nm = KNOWN.get(gs, "")
    rows.append({"i": k, "guid": gs, "name": nm})
    if nm:
        print("  [%2d] %s  %s" % (k, gs, nm))
print("\nnamed entries: %d of %d" % (sum(1 for r in rows if r["name"]), n))
for nm in ("SimpleFbDxe", "GraphicsConsoleDxe", "DiskIoDxe", "UFSDxe", "XhciDxe",
           "UsbBusDxe", "UsbMassStorageDxe", "EnhancedFatDxe", "PartitionDxe"):
    idx = [r["i"] for r in rows if r["name"] == nm]
    print("  %-20s index=%s" % (nm, idx or "not in APRIORI"))
(D / "apriori.json").write_text(json.dumps(rows, indent=2), "utf-8")