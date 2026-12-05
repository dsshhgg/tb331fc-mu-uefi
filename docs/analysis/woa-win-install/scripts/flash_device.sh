#!/system/bin/sh
# Write the prebuilt ESP and Windows partition images into the tablet, then
# switch to the UEFI boot slot and reboot.
#
# Prerequisites (host side):
#   adb push esp11.img /data/local/tmp/esp11.img
#   adb push win11.vhd /data/local/tmp/win11.vhd      (20 GiB fixed VHD)
#   adb push flash_device.sh /data/local/tmp/
#
# Partition map on this device: sda15 = windows (42.68 GiB), sda16 = esp (5 GiB).
# The VHD's NTFS partition starts at file offset 1 MiB, hence skip=1 (bs=1M).
# Set SKIP_WINDOWS=1 to flash only the ESP.
set -e
SKIP_WINDOWS=${SKIP_WINDOWS:-0}

echo "=== before ==="
df -h /data | tail -1

echo "=== ESP -> sda16 ==="
dd if=/data/local/tmp/esp11.img of=/dev/block/sda16 bs=1M conv=fsync 2>&1 | tail -1

if [ "$SKIP_WINDOWS" != "1" ]; then
  echo "=== Windows NTFS -> sda15 (skip first 1 MiB of the VHD) ==="
  dd if=/data/local/tmp/win11.vhd of=/dev/block/sda15 bs=1M skip=1 count=20479 conv=fsync 2>&1 | tail -1
fi

sync
echo "=== verify: first 4 MiB of sda16 / sda15 ==="
dd if=/dev/block/sda16 bs=1M count=4 2>/dev/null | sha256sum
dd if=/dev/block/sda15 bs=1M count=4 2>/dev/null | sha256sum

echo "=== clean temp files ==="
rm -f /data/local/tmp/esp11.img /data/local/tmp/win11.vhd

echo "=== switch to UEFI slot (b) and reboot ==="
bootctl set-active-boot-slot 1
sync
reboot
