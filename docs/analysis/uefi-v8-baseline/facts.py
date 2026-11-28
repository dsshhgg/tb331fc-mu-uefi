#!/usr/bin/env python3
"""Produce the numbers the report cites, in one deterministic pass."""
import hashlib
import json
import re
import struct
from pathlib import Path

D = Path(__file__).resolve().parent
IMG = Path(r"D:\uefi_boot_b_release_v8.img")
raw = IMG.read_bytes()
inner = (D / "inner_fv.bin").read_bytes()
dsdt = (D / "dsdt.aml").read_bytes()
rep = json.loads((D / "unpack.json").read_text("utf-8"))
mods = json.loads((D / "modules.json").read_text("utf-8"))

out = {}
out["image_bytes"] = len(raw)
out["image_sha256"] = hashlib.sha256(raw).hexdigest()
out["header_version"] = struct.unpack_from("<I", raw, 40)[0]
out["kernel_size"] = struct.unpack_from("<I", raw, 8)[0]
out["ramdisk_size"] = struct.unpack_from("<I", raw, 12)[0]
out["second_size"] = struct.unpack_from("<I", raw, 16)[0]
out["cmdline"] = raw[44:44 + 1536].split(b"\x00", 1)[0].decode("latin-1")
out["signature_size"] = struct.unpack_from("<I", raw, 1580)[0]
out["fv_off_in_file"] = 0x1070
out["outer_fv_len"] = struct.unpack_from("<Q", raw, 0x1070 + 0x20)[0]
out["outer_ffs"] = [{k: v for k, v in f.items()} for f in rep["outer_files"]]
out["inner_fv_bytes"] = len(inner)
out["inner_fv_sha256"] = hashlib.sha256(inner).hexdigest()
out["inner_ffs_count"] = len(mods)
out["acpi"] = rep["acpi_tables"]
out["dsdt_bytes"] = len(dsdt)
out["dsdt_oem"] = "%s/%s" % (dsdt[10:16].decode("latin-1").rstrip("\x00 "),
                             dsdt[16:24].decode("latin-1").rstrip("\x00 "))
out["dsdt_sum_zero"] = (sum(dsdt) % 256) == 0

# what Windows needs
out["has_qcom24a5"] = b"QCOM24A5" in dsdt
out["has_acpiqcom24a5_cid"] = b"ACPIQCOM24A5" in dsdt
out["has_pnp0d10"] = b"PNP0D10" in dsdt
out["has_usb0_dev"] = b"USB0" in dsdt
out["has_acpi0007"] = dsdt.count(b"ACPI0007")
out["has_acpi0010"] = b"ACPI0010" in dsdt
out["has_pnp0ca1"] = b"PNP0CA1" in dsdt

# module presence
names = {m["name"] for m in mods if m["name"]}
need = ["SimpleFbDxe", "GraphicsConsoleDxe", "BootManagerMenuApp", "MsBootPolicy",
        "DiskIoDxe", "PartitionDxe", "EnhancedFatDxe", "XhciDxe", "UsbBusDxe",
        "UsbMassStorageDxe", "UsbKbDxe", "UsbConfigDxe", "UFSDxe", "AcpiTables"]
out["modules_present"] = {n: (n in names) for n in need}
out["module_names"] = sorted(names)
out["shell_absent"] = (inner.count("Shell".encode("utf-16-le")) == 0 and
                       inner.count(b"Shell.efi") == 0)
out["bootaa64_string_copies"] = len(re.findall(re.escape("\\EFI\\BOOT\\BOOTAA64.EFI".encode("utf-16-le")), inner))

# USB host ACPI: USB0 exists but has no _HID in this table
i = dsdt.find(b"USB0")
seg = dsdt[i:i + 0x120]
out["usb0_has_hid"] = (b"_HID" in seg[:64])
out["usb0_has_upc"] = (b"_UPC" in seg)
out["usb0_has_pls_0"] = (b"_PLD" in seg)

print(json.dumps(out, indent=2, ensure_ascii=False))
(D / "facts.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), "utf-8")