#!/usr/bin/env python3
"""Offline analysis of D:/uefi_boot_b_release_v8.img (read-only).

Parses the Android boot v4 header, extracts the embedded 3 MiB firmware
volume, enumerates its FFS files, and reports:
  * module list (GUID/type/size) with name lookup from known EDK2/Mu/
    Qualcomm driver names found in each PE's UI section;
  * whether UNICODE strings for GOP, Boot Manager, EFI Shell, USB, UFS,
    FAT, ACPI appear in the volume;
  * the ACPI table header set, if any.

Writes JSON + a plain text summary next to this script. Never writes
outside the output directory and never touches the image.
"""
import hashlib
import json
import os
import re
import struct
import sys
from pathlib import Path

IMG = Path(r"D:\uefi_boot_b_release_v8.img")
OUT = Path(__file__).resolve().parent
WANT_SHA = "c30a651f3265dfd589442fdef447e5496dc1217e0ca84f10a2cb4d7d8612eea5"

FFS_TYPES = {
    0x01: "RAW", 0x02: "FREEFORM", 0x03: "SECURITY_CORE", 0x04: "PEI_CORE",
    0x05: "DXE_CORE", 0x06: "PEIM", 0x07: "DRIVER", 0x08: "COMBINED_PEIM_DRIVER",
    0x09: "APPLICATION", 0x0A: "SMM", 0x0B: "FIRMWARE_VOLUME_IMAGE",
    0x0C: "COMBINED_SMM_DXE", 0x0D: "SMM_CORE", 0x0E: "MM_STANDALONE",
    0x0F: "MM_CORE_STANDALONE", 0xF0: "FFS_PAD",
}


def guid_str(b):
    d1, d2, d3 = struct.unpack_from("<IHH", b, 0)
    return "%08x-%04x-%04x-%02x%02x-%02x%02x%02x%02x%02x%02x" % (
        d1, d2, d3, b[8], b[9], b[10], b[11], b[12], b[13], b[14], b[15])


def walk_ffs(buf, fv_off):
    """Walk FFS files inside the FV that starts at fv_off (its _FVH at +0x28)."""
    fv_len = struct.unpack_from("<Q", buf, fv_off + 0x20)[0]
    hdr_len = struct.unpack_from("<H", buf, fv_off + 0x30)[0]
    pos = fv_off + hdr_len
    end = fv_off + fv_len
    out = []
    while pos + 24 <= end:
        name = buf[pos:pos + 16]
        ftype = buf[pos + 0x12]
        attr = buf[pos + 0x13]
        if attr & 0x02:                       # FFS_ATTRIB_LARGE_FILE
            size = int.from_bytes(buf[pos + 0x14:pos + 0x17], "little")
            hdr = 32
        else:
            size = struct.unpack_from("<I", buf, pos + 0x14)[0]
            hdr = 24
        if size < hdr or pos + size > end or size == 0:
            break
        out.append({
            "file_offset": pos,
            "fv_relative": pos - fv_off,
            "guid": guid_str(name),
            "type": ftype,
            "type_name": FFS_TYPES.get(ftype, "0x%02x" % ftype),
            "size": size,
            "hdr": hdr,
        })
        pos += size
        if pos % 8:
            pos += 8 - (pos % 8)
    return out, fv_len, hdr_len, pos, end


def ucs2_runs(data, name):
    """Collect UTF-16LE strings of printable ASCII, length >= 3."""
    out = []
    i = 0
    n = len(data) - 1
    cur = []
    while i < n:
        lo, hi = data[i], data[i + 1]
        if hi == 0 and 0x20 <= lo <= 0x7E:
            cur.append(chr(lo))
            i += 2
            continue
        if len(cur) >= 3:
            out.append("".join(cur))
        cur = []
        i += 2 if (hi == 0 or lo == 0) else 1
    if len(cur) >= 3:
        out.append("".join(cur))
    return out


def ascii_runs(data, minlen=4):
    return [m.group(0).decode("latin-1")
            for m in re.finditer(rb"[\x20-\x7e]{%d,}" % minlen, data)]


def main():
    if not IMG.exists():
        print("ABSENT:", IMG)
        return 2
    raw = IMG.read_bytes()
    rep = {
        "image": str(IMG),
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "sha256_expected": WANT_SHA,
        "sha256_match": hashlib.sha256(raw).hexdigest() == WANT_SHA,
    }

    # ---- Android boot header (v3/v4 layout) ----
    rep["boot_magic"] = raw[0:8].decode("latin-1")
    rep["kernel_size"] = struct.unpack_from("<I", raw, 8)[0]
    rep["ramdisk_size"] = struct.unpack_from("<I", raw, 12)[0]
    rep["os_version"] = struct.unpack_from("<I", raw, 16)[0]
    rep["header_size"] = struct.unpack_from("<I", raw, 20)[0]
    rep["header_version"] = struct.unpack_from("<I", raw, 40)[0]
    cmd = raw[44:44 + 1536].split(b"\x00", 1)[0]
    rep["cmdline"] = cmd.decode("latin-1")
    rep["signature_size"] = struct.unpack_from("<I", raw, 1580)[0]
    last_nz = max((i for i, v in enumerate(raw) if v), default=-1)
    rep["last_nonzero_offset"] = last_nz
    rep["trailing_zero_bytes"] = len(raw) - 1 - last_nz

    # kernel occupies page 0..kernel_size; the FV is page-aligned inside it
    ksize = rep["kernel_size"]
    kstart = 0x1000
    rep["kernel_file_range"] = [kstart, kstart + ksize]

    # ---- locate _FVH ----
    fv_hits = [i - 0x28 for i in range(kstart, kstart + ksize - 4)
               if raw[i:i + 4] == b"_FVH"]
    rep["fv_candidates"] = fv_hits
    if not fv_hits:
        (OUT / "analysis.json").write_text(json.dumps(rep, indent=2), "utf-8")
        print("no _FVH found")
        return 1
    fv_off = fv_hits[0]
    rep["fv_offset_in_file"] = fv_off
    rep["fv_offset_in_kernel"] = fv_off - kstart
    rep["fv_length"] = struct.unpack_from("<Q", raw, fv_off + 0x20)[0]
    rep["fv_attributes"] = hex(struct.unpack_from("<I", raw, fv_off + 0x2C)[0])
    rep["fv_header_length"] = struct.unpack_from("<H", raw, fv_off + 0x30)[0]
    fv = raw[fv_off:fv_off + rep["fv_length"]]
    rep["fv_sha256"] = hashlib.sha256(fv).hexdigest()

    # ---- FFS walk (block-aligned FVs may pad to 8; try both) ----
    files, fv_len, hdr_len, walked_to, fv_end = walk_ffs(raw, fv_off)
    if not files or len(files) < 10:
        files = []
        pos = fv_off + hdr_len
        while pos + 24 <= fv_end:
            name = raw[pos:pos + 16]
            ftype = raw[pos + 0x12]
            attr = raw[pos + 0x13]
            if attr & 0x02:
                size = int.from_bytes(raw[pos + 0x14:pos + 0x17], "little")
                hdr = 32
            else:
                size = struct.unpack_from("<I", raw, pos + 0x14)[0]
                hdr = 24
            if size < hdr or pos + size > fv_end or size == 0:
                break
            files.append({"file_offset": pos, "fv_relative": pos - fv_off,
                          "guid": guid_str(name), "type": ftype,
                          "type_name": FFS_TYPES.get(ftype, "0x%02x" % ftype),
                          "size": size, "hdr": hdr})
            pos += size
    rep["ffs_count"] = len(files)
    rep["ffs_walked_to"] = walked_to
    rep["fv_end"] = fv_end

    # ---- identify each file: look for a UI section (UTF-16 name) ----
    for f in files:
        body = raw[f["file_offset"]:f["file_offset"] + f["size"]]
        names = [s for s in ucs2_runs(body[24:], "ui")
                 if 2 <= len(s) <= 48 and re.fullmatch(r"[A-Za-z0-9 _./()\-]+", s)]
        # PE32 image name heuristic: the .efi / driver name usually appears in
        # the UI section, else the first plausible token.
        f["ui_candidates"] = names[:6]
        pe = body.find(b"PE\x00\x00")
        f["pe_offset_in_file"] = pe if pe >= 0 else None
        if pe >= 0:
            machine = struct.unpack_from("<H", body, pe + 4)[0]
            subsystem = struct.unpack_from("<H", body, pe + 0x5C)[0]
            f["pe_machine"] = hex(machine)
            f["pe_subsystem"] = subsystem
    rep["ffs"] = files

    # ---- keyword sweep across the whole volume (ASCII + UTF-16) ----
    keywords = [
        "GraphicsOutput", "GOP", "SimpleFb", "GraphicsConsole",
        "BootManager", "BdsDxe", "BootMenu", "BootOption", "BootOrder",
        "Shell", "Shell.efi", "EFI Shell",
        "UsbHost", "Xhci", "XHCI", "UsbBus", "UsbMassStorage", "UsbKbDxe",
        "UFS", "UFSDxe", "SdccDxe", "eMMC", "DiskIo", "PartitionDxe",
        "Fat", "EnhancedFat", "SimpleFileSystem",
        "ACPI", "DSDT", "SSDT", "APIC", "FACP", "GTDT", "PPTT", "XSDT", "RSDP",
        "BootAA64", "BOOTAA64.EFI", "\\EFI\\BOOT",
        "Qualcomm", "Silicium", "Mu_Basecore", "QcomPkg", "Divar",
        "non-hlos", "boot_images",
    ]
    sweep = {}
    for kw in keywords:
        a = len(re.findall(re.escape(kw.encode()), fv))
        u = len(re.findall(re.escape(kw.encode("utf-16-le")), fv))
        sweep[kw] = {"ascii": a, "utf16": u}
    rep["keyword_sweep"] = sweep

    # ---- ACPI table headers (4-byte signature + plausible length/csum) ----
    acpi = []
    for sig in (b"DSDT", b"SSDT", b"APIC", b"FACP", b"GTDT", b"PPTT", b"XSDT", b"RSD PTR "):
        for m in re.finditer(re.escape(sig), fv):
            off = m.start()
            if off + 36 > len(fv):
                continue
            irl = struct.unpack_from("<I", fv, off + 4)[0]
            if 36 <= irl <= 0x100000 and off + irl <= len(fv):
                acpi.append({
                    "signature": sig.decode("latin-1").strip(),
                    "fv_offset": off, "length": irl,
                    "oem_id": fv[off + 10:off + 16].decode("latin-1").rstrip("\x00 "),
                    "oem_table_id": fv[off + 16:off + 24].decode("latin-1").rstrip("\x00 "),
                    "revision": fv[off + 8],
                })
    # de-duplicate by (sig, offset)
    seen, acpi_u = set(), []
    for a in acpi:
        k = (a["signature"], a["fv_offset"])
        if k not in seen:
            seen.add(k)
            acpi_u.append(a)
    rep["acpi_tables"] = acpi_u

    # ---- vendor build paths (provenance) ----
    paths = sorted({m.group(0).decode("latin-1")
                    for m in re.finditer(rb"/[A-Za-z0-9_./\-]{6,160}", fv)
                    if b"boot_images" in m.group(0) or b"/home/" in m.group(0)})
    rep["vendor_build_paths_sample"] = paths[:8]
    rep["vendor_build_paths_count"] = len(paths)

    (OUT / "analysis.json").write_text(json.dumps(rep, indent=2), "utf-8")

    # ---- human summary ----
    lines = []
    lines.append("v8 offline analysis (read-only)")
    lines.append("image  %s  %d B  sha256 %s  match=%s"
                 % (rep["image"], rep["bytes"], rep["sha256"], rep["sha256_match"]))
    lines.append("boot   v%d  kernel_size=%d  ramdisk=%d  cmdline=%r  sig=%d"
                 % (rep["header_version"], rep["kernel_size"], rep["ramdisk_size"],
                    rep["cmdline"], rep["signature_size"]))
    lines.append("fv     file 0x%x (kernel+0x%x)  len 0x%x  hdr 0x%x  files %d"
                 % (fv_off, rep["fv_offset_in_kernel"], rep["fv_length"],
                    rep["fv_header_length"], rep["ffs_count"]))
    lines.append("acpi   %d table headers" % len(acpi_u))
    for a in acpi_u[:12]:
        lines.append("       %-8s len=%6d oem=%s/%s rev=%d"
                     % (a["signature"], a["length"], a["oem_id"],
                        a["oem_table_id"], a["revision"]))
    lines.append("")
    lines.append("ffs files:")
    for f in files:
        ui = ",".join(f["ui_candidates"][:2])
        lines.append("  +0x%06x %-5s %-38s %8d  pe=%s %s"
                     % (f["fv_relative"], f["type_name"], f["guid"], f["size"],
                        f["pe_offset_in_file"], ui))
    lines.append("")
    lines.append("keyword sweep (ascii/utf16):")
    for kw, v in sweep.items():
        if v["ascii"] or v["utf16"]:
            lines.append("  %-20s %d / %d" % (kw, v["ascii"], v["utf16"]))
    (OUT / "analysis.txt").write_text("\n".join(lines) + "\n", "utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
