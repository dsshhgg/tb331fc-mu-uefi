#!/usr/bin/env python3
"""Unpack the v8 compact FV: locate the GUID_DEFINED (LZMA) section, decompress,
then enumerate the inner FV's FFS files and identify modules and ACPI tables.

Read-only: input is D:/uefi_boot_b_release_v8.img; outputs land in this dir.
"""
import hashlib
import json
import lzma
import re
import struct
import sys
from pathlib import Path

IMG = Path(r"D:\uefi_boot_b_release_v8.img")
OUT = Path(__file__).resolve().parent
FD = 0x1070

# EFI GUIDs we care about (stored as Data1 LE, Data2 LE, Data3 LE, Data4 BE)
LZMA_GUID = bytes.fromhex("98584eee14395242" + "9d6e" + "dc7bd79403cf")
FFS_TYPES = {0x01: "RAW", 0x02: "FREEFORM", 0x03: "SECURITY_CORE", 0x04: "PEI_CORE",
             0x05: "DXE_CORE", 0x06: "PEIM", 0x07: "DRIVER", 0x08: "COMBINED_PEIM_DRIVER",
             0x09: "APPLICATION", 0x0A: "SMM", 0x0B: "FIRMWARE_VOLUME_IMAGE",
             0x0C: "COMBINED_SMM_DXE", 0x0D: "SMM_CORE", 0x0E: "MM_STANDALONE",
             0x0F: "MM_CORE_STANDALONE", 0xF0: "FFS_PAD"}
SEC = {0x01: "COMPRESSION", 0x02: "GUID_DEFINED", 0x03: "DISPOSABLE", 0x10: "PE32",
       0x11: "PIC", 0x12: "TE", 0x13: "DXE_DEPEX", 0x14: "VERSION", 0x15: "USER_INTERFACE",
       0x16: "COMPATIBILITY16", 0x17: "FV_IMAGE", 0x18: "FREEFORM_SUBTYPE_GUID",
       0x19: "RAW", 0x1B: "PEI_DEPEX", 0x1C: "SMM_DEPEX"}


def gs(b):
    return "%08x-%04x-%04x-%02x%02x-%02x%02x%02x%02x%02x%02x" % (
        struct.unpack_from("<I", b, 0)[0], struct.unpack_from("<H", b, 4)[0],
        struct.unpack_from("<H", b, 6)[0], b[8], b[9], b[10], b[11], b[12], b[13], b[14], b[15])


def walk_ffs(buf, start, end):
    pos, out = start, []
    while pos + 24 <= end:
        attr = buf[pos + 0x13]
        if attr & 0x01:
            size = struct.unpack_from("<Q", buf, pos + 0x18)[0]
            hdr = 32
        else:
            size = int.from_bytes(buf[pos + 0x14:pos + 0x17], "little")
            hdr = 24
        ft = buf[pos + 0x12]
        if size < hdr or pos + size > end or size == 0:
            break
        out.append({"off": pos, "type": ft, "attr": attr, "size": size, "hdr": hdr,
                    "guid": gs(buf[pos:pos + 16])})
        pos += size
        if pos % 8:
            pos += 8 - (pos % 8)
    return out


def first_section(buf, pos, hdr):
    if pos + hdr + 4 > len(buf):
        return None
    ssz = int.from_bytes(buf[pos + hdr:pos + hdr + 3], "little")
    st = buf[pos + hdr + 3]
    return {"off": pos + hdr, "size": ssz, "type": st, "type_name": SEC.get(st, hex(st))}


def ucs2(data):
    out, cur, i, n = [], [], 0, len(data) - 1
    while i < n:
        lo, hi = data[i], data[i + 1]
        if hi == 0 and 0x20 <= lo <= 0x7E:
            cur.append(chr(lo)); i += 2; continue
        if len(cur) >= 3:
            out.append("".join(cur))
        cur = []
        i += 2 if (hi == 0 or lo == 0) else 1
    if len(cur) >= 3:
        out.append("".join(cur))
    return out


def main():
    raw = IMG.read_bytes()
    rep = {"image": str(IMG), "bytes": len(raw),
           "sha256": hashlib.sha256(raw).hexdigest()}
    fv_len = struct.unpack_from("<Q", raw, FD + 0x20)[0]
    files = walk_ffs(raw, FD + struct.unpack_from("<H", raw, FD + 0x30)[0], FD + fv_len)
    rep["outer_files"] = files

    # find the compressed FV image file
    target = None
    for f in files:
        if f["type"] == 0x0B:
            target = f
            break
    if not target:
        rep["error"] = "no FV_IMAGE file"
        (OUT / "unpack.json").write_text(json.dumps(rep, indent=2), "utf-8")
        print("no FV_IMAGE file found"); return 1
    s = first_section(raw, target["off"], target["hdr"])
    rep["compressed_section"] = s
    sec_off = s["off"]
    data_guid = raw[sec_off + 4:sec_off + 20]
    rep["section_data_guid"] = gs(data_guid)
    rep["section_guid_is_lzma"] = data_guid == LZMA_GUID
    hdr_sz = struct.unpack_from("<H", raw, sec_off + 20)[0]
    rep["guid_section_header_size"] = hdr_sz
    body = raw[sec_off + hdr_sz: sec_off + s["size"]]
    rep["compressed_body_bytes"] = len(body)

    inner = None
    for fmt, label in ((lzma.FORMAT_ALONE, "lzma-alone"), (lzma.FORMAT_AUTO, "auto")):
        try:
            inner = lzma.decompress(body, format=fmt)
            rep["decompressor"] = label
            break
        except Exception as e:
            rep["decompress_error_" + label] = str(e)[:200]
    if inner is None:
        # try skipping the 13-byte alone header manually
        try:
            inner = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(body)
            rep["decompressor"] = "alone-stream"
        except Exception as e:
            rep["decompress_error_stream"] = str(e)[:200]
    if inner is None:
        (OUT / "unpack.json").write_text(json.dumps(rep, indent=2), "utf-8")
        print("decompression failed:", {k: v for k, v in rep.items() if "error" in k}); return 2

    rep["inner_fv_bytes"] = len(inner)
    rep["inner_fv_sha256"] = hashlib.sha256(inner).hexdigest()
    (OUT / "inner_fv.bin").write_bytes(inner)

    # inner FV header
    sig_at = inner.find(b"_FVH")
    rep["inner_fv_sig_offset"] = sig_at
    fv0 = sig_at - 0x28
    rep["inner_fv_offset"] = fv0
    rep["inner_fv_length"] = struct.unpack_from("<Q", inner, fv0 + 0x20)[0]
    rep["inner_fv_hdr_len"] = struct.unpack_from("<H", inner, fv0 + 0x30)[0]
    end = fv0 + rep["inner_fv_length"]
    files2 = walk_ffs(inner, fv0 + rep["inner_fv_hdr_len"], end)
    rep["inner_file_count"] = len(files2)

    mods = []
    for f in files2:
        sec = first_section(inner, f["off"], f["hdr"])
        name = ""
        pe_off = None
        if sec and sec["type"] == 0x15:      # USER_INTERFACE holds the UTF-16 name
            name = ucs2(inner[sec["off"] + 4: sec["off"] + sec["size"]])[:1]
            name = name[0] if name else ""
        body2 = inner[f["off"]:f["off"] + f["size"]]
        p = body2.find(b"PE\x00\x00")
        if p < 0:
            p = body2.find(b"VZ\x00")
        if p >= 0:
            pe_off = p
        mods.append({"fvrel": f["off"] - fv0, "type": f["type"],
                     "type_name": FFS_TYPES.get(f["type"], hex(f["type"])),
                     "size": f["size"], "guid": f["guid"], "ui_name": name,
                     "section0": sec["type_name"] if sec else None,
                     "image_at": pe_off})
    rep["modules"] = mods

    # ACPI tables inside the inner FV
    acpi = []
    for sig in (b"DSDT", b"SSDT", b"APIC", b"FACP", b"GTDT", b"PPTT", b"XSDT"):
        start = 0
        while True:
            m = inner.find(sig, start)
            if m < 0:
                break
            if m + 36 <= len(inner):
                irl = struct.unpack_from("<I", inner, m + 4)[0]
                if 36 <= irl <= 0x100000 and m + irl <= len(inner):
                    acpi.append({"sig": sig.decode().strip(), "off": m, "len": irl,
                                 "rev": inner[m + 8],
                                 "oem": inner[m + 10:m + 16].decode("latin-1").rstrip("\x00 "),
                                 "tid": inner[m + 16:m + 24].decode("latin-1").rstrip("\x00 ")})
            start = m + 1
    rep["acpi_tables"] = acpi

    # keyword sweep over the decompressed inner FV
    kws = ["GraphicsOutput", "SimpleFb", "GraphicsConsole", "BootManager", "BdsDxe",
           "BootMenuPolicy", "MsBootPolicy", "Shell", "UsbHost", "Xhci", "XHCI",
           "UsbBus", "UsbMassStorage", "UsbKb", "UsbConfig", "UFSDxe", "Ufs",
           "ScmDxe", "SdccDxe", "DiskIo", "PartitionDxe", "EnhancedFat", "Fat",
           "SimpleFileSystem", "AcpiTable", "AcpiPlatform", "DSDT", "SSDT",
           "BOOTAA64", "\\EFI\\BOOT", "Qualcomm", "Silicium", "Mu_Basecore",
           "QcomPkg", "Divar", "tb331fc", "Tb331fc", "tb128fu", "Binaries",
           "non-hlos", "boot_images"]
    sweep = {}
    for kw in kws:
        sweep[kw] = {"ascii": len(re.findall(re.escape(kw.encode()), inner)),
                     "utf16": len(re.findall(re.escape(kw.encode("utf-16-le")), inner))}
    rep["keyword_sweep"] = sweep

    (OUT / "unpack.json").write_text(json.dumps(rep, indent=2), "utf-8", errors="replace")

    L = []
    L.append("v8 unpack (read-only)")
    L.append("image %s %d B sha256 %s" % (IMG.name, len(raw), rep["sha256"]))
    L.append("outer FV 0x%x len 0x%x ; files: %s" %
             (FD, fv_len, [(FFS_TYPES.get(f["type"]), f["size"]) for f in files]))
    L.append("compressed section: %s guid=%s hdr=%d body=%d B -> %d B (%s)" %
             (s["type_name"], rep["section_data_guid"], hdr_sz,
              rep["compressed_body_bytes"], len(inner), rep["decompressor"]))
    L.append("inner FV: off=0x%x len=0x%x hdr=0x%x files=%d" %
             (fv0, rep["inner_fv_length"], rep["inner_fv_hdr_len"], len(files2)))
    L.append("")
    L.append("modules (%d):" % len(mods))
    for m in mods:
        L.append("  +0x%06x %-18s %-38s %7d  %s" %
                 (m["fvrel"], m["type_name"], m["guid"], m["size"], m["ui_name"]))
    L.append("")
    L.append("ACPI tables: %d" % len(acpi))
    for a in acpi:
        L.append("  %-5s len=%6d rev=%d oem=%r/%r" % (a["sig"], a["len"], a["rev"], a["oem"], a["tid"]))
    L.append("")
    L.append("keyword sweep:")
    for kw, v in sweep.items():
        if v["ascii"] or v["utf16"]:
            L.append("  %-18s %d / %d" % (kw, v["ascii"], v["utf16"]))
    (OUT / "unpack.txt").write_text("\n".join(L) + "\n", "utf-8")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
