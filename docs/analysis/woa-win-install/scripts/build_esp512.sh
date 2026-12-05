#!/bin/bash
# Build a 512 MiB FAT32 ESP image with 512-byte logical sectors.
#
# Why 512 and not 4096: on this firmware bootmgr fails to read a large ramdisk
# WIM from a 4096-byte-sector FAT volume (0xc0000225), while 512 works.
# Android cannot mount a 512-byte-sector FAT either ("logical sector size too
# small"), so this image is built off-device and written with dd.
#
# Inputs:
#   $STAGE  directory containing EFI/ (bootaa64.efi, Microsoft/Boot/{bootmgfw.efi,BCD,fonts,...})
#           The BCD must be the one authored with bcdedit /createstore on a PC.
# Output:
#   $OUT (default esp11.img)
set -e
STAGE=${STAGE:-/mnt/e/rom/tb331fc-mu-uefi/docs/analysis/woa-win-install/esp-stage}
OUT=${OUT:-/mnt/e/rom/work/woa/win-build/_work/esp11.img}
SIZE=${SIZE:-512M}

rm -f "$OUT"
truncate -s "$SIZE" "$OUT"
mkfs.vfat -F 32 -n ESP "$OUT"
export MTOOLS_SKIP_CHECK=1
mcopy -s -i "$OUT" "$STAGE/EFI" ::/
echo '=== tree ==='
mdir -i "$OUT" ::/
mdir -i "$OUT" ::/EFI/Microsoft/Boot
mdir -i "$OUT" ::/EFI/Boot
echo '=== fsck (read only) ==='
fsck.vfat -n "$OUT" || true
sha256sum "$OUT"
