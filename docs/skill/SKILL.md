---
name: lenovo-tb331fc-uefi-bringup
description: >-
  End-to-end Mu-Silicium (Project Mu / EDK2) UEFI bringup, build, patching,
  debugging, and Slot B flashing workflow specifically verified on real hardware
  for Lenovo Xiaoxin Pad 2024 (TB331FC / p255, Qualcomm Snapdragon 685 4G
  SM6225-AD / Divar). Use when extracting TB331FC stock xbl.elf DXEs, building
  or modifying tb331fcPkg, packaging uncompressed GKI v4 boot_b.img, diagnosing
  on-device UEFI screen/display/UFS/button issues, or extending TB331FC UEFI
  (e.g. UEFI Shell, GRUB, Linux/Windows PE boot, ACPI DSDT).
---

# Lenovo Xiaoxin Pad 2024 (`TB331FC`) — Mu-Silicium UEFI Bringup Skill

## Overview
This skill packages the **hardware-verified** workflow for building, debugging, and extending **Project Mu / Mu-Silicium UEFI** on **Lenovo Xiaoxin Pad 2024 (`TB331FC` / `p255`)** powered by Qualcomm Snapdragon 685 4G (`SM6225-AD` / `Divar`).

Everything in this skill has been verified on a real `TB331FC` tablet:
- `1200×2000` 32bpp display via `SimpleFbDxe` at `0x5C000000` (`UNCACHED_UNBUFFERED_XN`)
- All 41 stock Qualcomm DXE drivers + 4 RawFiles extracted from `xbl.elf`
- `BootManagerMenuApp` graphical menu + physical Volume Up / Volume Down / Power (Confirm) buttons
- UFS `LUN 0` internal storage + SD card + USB Host (`XhciDxe`) + Mass Storage mode

## Hard Safety Rules (NEVER VIOLATE)
1. **Slot A is sacred**: NEVER flash `boot_a`, `vendor_boot_a`, `init_boot_a`, or any `_a` partition. Keep Slot A strictly for stock Android / HyperOS fallback.
2. **Slot B only**: Always flash UEFI to **`boot_b` only** (`fastboot flash boot_b uefi_boot_b.img && fastboot --set-active=b && fastboot reboot`).
3. **Battery floor**: Do not run on-device UEFI boot tests below ~10% battery / 3.7V. Fastboot/UEFI draws 5–8W with backlight on, exceeding a PC USB 2.0 port's 2.5W supply; low-voltage brownouts mimic UEFI crashes.
4. **Always keep a rollback path**: Return to stock Android / HyperOS at any time via:
   ```bash
   fastboot --set-active=a
   fastboot reboot
   ```

## Hardware Baseline
See [references/01-hardware-memory-map.md](references/01-hardware-memory-map.md) for the full verified memory map, register map, and configuration table. Key constants:
- **SoC**: `DivarPkg` (`SM6225-AD`, `SOC_TYPE = 1`)
- **Framebuffer**: `0x5C000000`, size `0x01000000`, resolution **`1200×2000`** (`0x4b0 × 0x7d0`, 32bpp), cache attribute **`UNCACHED_UNBUFFERED_XN`**
- **UEFI FD**: `0x5F400000` (`0x00300000` = 3 MiB), leaving stock XBL FD at `0x5FC00000` as `"FD Reserved"`
- **DXE Heap**: `0x63900000` (`0x04500000` = 69 MiB, avoiding `0x53800000` PIL `no-map` region)
- **GKI Boot Image**: Android Boot Header **v4**, **uncompressed** ARM64 `BootShim + SILICIUM_UEFI.fd`, `ramdisk_size = 0`, `text_offset = 0x0`, `flags = 0xa`

## Quick Start (End-to-End Build)
Run inside Linux / WSL2 Ubuntu 24.04 (with `clang`, `lld`, `mono-devel`, `nasm`, `uuid-dev`, `gcc-aarch64-linux-gnu`, `python3-venv`):

```bash
# 1. Extract & patch all 41 DXEs + 4 RawFiles from TB331FC stock xbl.elf
python3 scripts/tb331fc_uefi_tool.py extract-xbl \
  --xbl /path/to/xbl.elf \
  --work-dir /tmp/xbl_out \
  --out-dir /path/to/Mu-Silicium/Binaries/tb331fc \
  --report /tmp/xbl_report.json

# 2. Apply verified TB331FC quirks (HideUfsLun4 + Power Button 0x0102 confirm)
python3 scripts/tb331fc_uefi_tool.py apply-quirks \
  --mu-root /path/to/Mu-Silicium \
  --patch references/Boot-Manager.patch

# 3. Build RELEASE (or DEBUG for on-screen FrameBufferSerialPortLib logs)
cd /path/to/Mu-Silicium
export CLANGPDB_AARCH64_PREFIX=aarch64-linux-gnu-
python3 build_uefi.py -d tb331fc -r RELEASE

# 4. Package uncompressed GKI v4 boot_b.img (text_offset=0x0, flags=0xa, ramdisk=0)
python3 scripts/tb331fc_uefi_tool.py pack-v4 \
  --mu-root /path/to/Mu-Silicium \
  --target RELEASE \
  --output /path/to/uefi_boot_b.img

# 5. Offline-verify the generated Slot B boot image
python3 scripts/tb331fc_uefi_tool.py verify-v4 \
  --image /path/to/uefi_boot_b.img \
  --output /tmp/verify_report.json
```

## Utility Script (`scripts/tb331fc_uefi_tool.py`)
All subcommands write structured outputs to files and exit non-zero on error:
- `extract-xbl`: Locates `_FVH` (`-0x28`) in stock `xbl.elf`, unpacks with `uefi-firmware-parser`, packages all 41 required DXEs + 4 RawFiles with valid `.inf` wrappers, automatically patches `EnvDxe.efi` (`0x5fbc` `LockLib` -> `EFI_SUCCESS`), and generates `ClockDxe.patched.efi` (`0x3244` `b.cc` -> `nop`).
- `apply-quirks`: Injects `HideUfsLun4()` into `QcomPkg/Library/PlatformBootManagerLib/PlatformBootManager.c` (hiding firmware-only UFS LUN 4 `D33F1985-F107-4A85-BE38-68DC7AD32CEA` before BDS `ConnectAll`) and installs `references/Boot-Manager.patch` (mapping Qualcomm Power Key `0x0102` to Confirm).
- `pack-v4`: Patches `BootShim.bin` ARM64 header (`text_offset=0x0`, `flags=0xa`) and writes an uncompressed Android Boot Header v4 image with `ramdisk_size=0`.
- `verify-v4`: Validates `ANDROID!` magic, `header_version==4`, `ramdisk_size==0`, `ARMd` magic at `+0x38`, `text_offset==0x0`, `flags==0xa`, FD size >= 3 MiB, and total size < 96 MiB (`boot_b` limit).

## On-Device Bringup & Debugging Protocol
When making changes (e.g., adding `UEFI Shell`, `GRUB`, `DisplayDxe`, or custom ACPI `DSDT`), always follow this loop:
1. **Build `DEBUG` first** (`-r DEBUG`): `SiliciumPkg` automatically enables `FrameBufferSerialPortLib`, printing every SEC/DXE/BDS log line directly onto the 1200×2000 screen.
2. **Watch for the 3-second boot window**: Press **Volume Up** as soon as the `14 Si Project Silicium` logo appears to enter `BootManagerMenuApp`. Inside the menu: **Volume Up/Down** = move, **Power** = confirm.
3. **If a driver hangs in `ConnectAll()`**: Log every handle's `DevicePath` right before `gBS->ConnectController()` in `SiliciumPkg/Library/BootManagerLib/BootManager.c` (see [references/02-six-hardware-pitfalls-and-fixes.md](references/02-six-hardware-pitfalls-and-fixes.md)).
4. **Build `RELEASE` once verified** so `BaseSerialPortLibNull` removes debug text overlay and gives a clean graphical UI.

## Common Mistakes (The 6 Verified TB331FC Pitfalls)
Detailed root causes and disassembly evidence are in [references/02-six-hardware-pitfalls-and-fixes.md](references/02-six-hardware-pitfalls-and-fixes.md):
1. **Using `gzip` + `text_offset=0x5FC00000` + 5-byte dummy ramdisk** -> Tablet freezes on Lenovo Logo with zero output. Must use `pack-v4` (uncompressed, `text_offset=0x0`, `flags=0xa`, `ramdisk_size=0`).
2. **Unpatched `EnvDxe.efi`** -> `ASSERT AutoGen.c +584: !EFI_ERROR (Status)` (`Not Found`). Must patch `0x5fbc` (`c00180d20000f0f2` -> `e0031faa1f2003d5`).
3. **Unpatched `ClockDxe.efi`** -> IPS LCD turns solid white right when `ClockDxe` resets display clocks. Must use `ClockDxe.patched.efi` (`0x3244` `c3feff54` -> `1f2003d5`).
4. **`Display Reserved` set to `WRITE_THROUGH_XN`** -> ARMv8 Kryo 265 treats Write-Through as Write-Back, trapping `SimpleFbDxe` menu text in L1/L2 cache. Must use `UNCACHED_UNBUFFERED_XN`.
5. **Scanning UFS LUN 4 (`D33F1985-...`)** -> `ConnectAll` hangs permanently after mounting 3 FAT partitions. Must run `HideUfsLun4()` before BDS `ConnectAll` (keeps UFS LUN 0 user storage intact).
6. **Unpatched `BootManagerMenu.c`** -> Volume Up/Down work, but Power button does nothing because Qualcomm `ButtonsDxe` sends `SCAN_SUSPEND` (`0x0102`) instead of `\r`. Must apply `references/Boot-Manager.patch`.
