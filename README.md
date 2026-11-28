# TB331FC Mu UEFI bring-up

This repository contains **research sources and diagnostics**, not a bootable Mu UEFI or Windows release. The historical `layout-return` carrier is documented but not distributed. The address probe reads the AArch64 handoff registers, displays encoded values through the existing splash buffer, and returns to the original Linux entry. It neither embeds nor executes a Mu firmware volume.

## 接手资料 / Handoff

- [接手指南](docs/HANDOFF.md)：复现入口、下一轮验收与回滚边界。
- [实测记录](docs/EVIDENCE.md)：已证行为、镜像哈希、未解码限制。
- [装载窗口](docs/WINDOW.md)：ABL 预算的条件算例与待验证假设。
- [构建输入与宽条草稿](docs/INPUTS.md)：可复现输入、源码状态和待验证项。
- [交接探针 main/control](handoff/README.md)：已实测源码、离线构建和独立整图校验。
- [可返回 FD 源校验草案](stock-v4-mu/README.md)：只读源 CRC，不复制 FD、不跳 SEC。
- [UEFI 阶段状态](docs/UEFI-STATUS.md)与[验证计划](docs/TEST-PLAN.md)：实测边界、未证项、分阶段验收与回滚。
- [二进制资产说明](docs/BINARIES.md)：历史 v14 镜像与 FD 的哈希、一致性核验，以及本轮**不分发**的原因。
- [SHA256SUMS.txt](SHA256SUMS.txt)：本仓库已发布文件与未分发二进制的全量哈希清单。

## Device evidence

On Lenovo TB331FC, using slot B with ZUI 16.0.544 vendor_boot and the tested OrangeFox recovery, the fine-stripe probe displayed its telemetry frame and returned to OrangeFox in the same boot. The recording did not yield two complete, checksum-valid copies of the address fields, so **the actual load window is unmeasured**. The original boot_b was restored, slot A Android boot completed, and all ten checked startup partition digests matched the pre-test baseline. SEC, DXE and Windows were not tested by this probe.

## Offline build

With Python 3 and GNU AArch64 binutils installed:

```sh
aarch64-linux-gnu-as -o probe.o address-probe.S
aarch64-linux-gnu-objcopy -O binary -j .text probe.o probe.bin
python3 build.py /path/to/your/verified-stock-boot.img probe.bin window-probe.img
```

The builder requires the exact 96 MiB baseline with SHA-256 `2510b098380a573a40ee6600aa9124ced06a047c14c21e6bf7cd596fbbc3c14b`, and the exact historical probe bytes. Expected output SHA-256: `736692dd0fa2bc1c6099c1a4043817205fcc46d481525d114805c3ab04bc790e`. It preserves the original AVB metadata, which **does not authenticate the modified image**. No partition images, OEM firmware, device backups, serial numbers, or recordings are included. A [wide-stripe research draft and input checklist](docs/INPUTS.md) is included separately; it is not a verified boot image or flash release.
