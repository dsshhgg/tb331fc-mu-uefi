# Analysis materials

This directory collects the offline analysis and driver work behind the TB331FC
UEFI bring-up. Everything here is text, scripts and our own source code; no
Qualcomm/OEM firmware blobs are redistributed.

| Path | Contents |
|---|---|
| `uefi-v8-baseline/` | Reverse analysis of the working `uefi_boot_b_release_v8.img`: boot header, module inventory, ACPI tables, driver chains |
| `menu-and-usb/` | Why the BDS `USB Storage` / `Internal Storage` entries silently return, and the audit of the ARM64 WinPE media (BCD / WIM / BOOTAA64 / FAT32) |
| `otg-driver/` | `Tb331fcOtgDxe` board driver source (SC89601D boost, FSA4480 mux, RT1711H CC), register map and wiring patch |
| `win-storage-plan/` | Where a Windows payload can live without touching the A slot, and what the Mu BDS actually scans for |
| `woa-research/` | Windows-on-ARM feasibility notes for this SoC |
| `orangefox-research/` | OrangeFox / custom recovery feasibility and the UEFI boot-option registration path |
| `display-90hz/` | Panel timing and refresh-rate research |
| `woa-win-install/` | Windows 11 ARM64 install path on this device: the three verified hard constraints (ESP FAT sector size, dead diskpart in the trimmed PE, DISM-vs-wimlib for ARM64 WIMs), the offline pre-applied image recipe and its scripts |
| `v8-public-handoff/` | Curated file list, provenance and licence audit for the `tb331fcPkg` sources |
| `../skill/` | The packaged bring-up skill: tool script, hardware map, six verified pitfalls, `Boot-Manager.patch` |

Notes:

- Device serial numbers were redacted to `<device-serial>` before publication.
- `v8-public-handoff/verify_handoff.py` keeps its scanner patterns, with the
  device serial literal replaced by that placeholder.
- Findings are labelled with their evidence level in the original documents.
