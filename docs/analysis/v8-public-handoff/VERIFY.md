# 复验报告

复验脚本：`verify_handoff.py`（只读；不写任何外部路径，不改 overlay，不改 v8）。

```
python -B verify_handoff.py      # -> RESULT: PASS, exit 0
```

## 1. 候选完整性 —— 17/17 通过

逐个比对「路径 + 字节数 + SHA-256」，全部 OK：

```
OK   [A] README.md                                                  1940 B
OK   [A] .gitignore                                                   46 B
OK   [A] Resources/Configs/tb331fc.toml                             386 B
OK   [A] scripts/verify_boot_img.py                                2352 B
OK   [A] Platforms/Lenovo/tb331fcPkg/DeviceBuild.py                8037 B
OK   [A] Platforms/Lenovo/tb331fcPkg/tb331fc.dec                      0 B
OK   [A] Platforms/Lenovo/tb331fcPkg/tb331fc.dsc                   2445 B
OK   [A] Platforms/Lenovo/tb331fcPkg/tb331fc.fdf                   2168 B
OK   [A] Platforms/Lenovo/tb331fcPkg/Include/APRIORI.inc           4733 B
OK   [A] Platforms/Lenovo/tb331fcPkg/Include/DXE.inc               4712 B
OK   [A] Platforms/Lenovo/tb331fcPkg/Include/RAW.inc                623 B
OK   [A] .../Library/ConfigurationMapLib/ConfigurationMapLib.c     1507 B
OK   [A] .../Library/ConfigurationMapLib/ConfigurationMapLib.inf    406 B
OK   [A] .../Library/MemoryMapLib/MemoryMapLib.c                   6279 B
OK   [A] .../Library/MemoryMapLib/MemoryMapLib.inf                  413 B
OK   [B] scripts/pack_v4_uncompressed.py                           1370 B
OK   [B] .github/workflows/build_uefi.yml                          3002 B
-> 17 files, 40419 B
```

## 2. 泄漏扫描

只有 **B 组已声明的** 5 处命中，全部在 `scripts/pack_v4_uncompressed.py`：

| 行 | 内容 | 性质 |
|---:|---|---|
| 6–8 | `/home/pluto/uefi_work/Mu-Silicium/...` | 本机绝对路径（且本机 `/home/pluto` 不存在） |
| 9 | `/mnt/d/TB331FC_UEFI/{OUT_NAME}` | 本机绝对路径 |
| 26 | `/mnt/d/TB331FCLinux/tools/mkv4.py` | 本机绝对路径 + **外部依赖** |

A 组 15 个文件：**0 命中**（无 `E:\`、无 `/mnt/`、无 `/home/`、无序列号 `<device-serial>`、无 token/私钥特征）。

## 3. 排除项仍然在位（确认没有被「顺手删掉」）

```
Binaries/tb331fc : efi=42  inf=41  depex=35  rawfiles=4   (= 122 个文件，与 tracking 数一致)
ClockDxe.patched.efi present: True
```

## 4. v8 身份

```
3153920 B  c30a651f3265dfd589442fdef447e5496dc1217e0ca84f10a2cb4d7d8612eea5   match=True
```

## 5. 额外做的离线核对（本轮新证据）

| 核对 | 结果 |
|---|---|
| v8 内嵌 FD（`offset 0x1070`，长 `0x300000`）SHA-256 | `7ba915d89bee08f2d7263ca22943a978a7f30043e762989ed74aac6d0a8b6818` |
| v8 内层 FVMAIN SHA-256 | `87b7e1e61cb10d1f30106cb1ced1cad661aa5c90778de20912af6cb72867b342`（5574664 B，94 个 FFS） |
| `/root/woa/uefi-tb128fu` RELEASE FD（11-26 13:43）内层 | `0cca85e8…`（5632008 B） ✗ 不等于 v8 |
| `/root/woa/uefi-tb128fu` DEBUG FD（11-26 14:13）内层 | `b7117cc6…`（6512648 B） ✗ 不等于 v8 |
| `E:\rom\TB331FC_UEFI\SILICIUM_UEFI.fd`（11-28 20:12）内层 | `0cc06143…`（5574664 B） ✗ 不等于 v8 |
| overlay HEAD 的 `MemoryMapLib.c` vs 工作区 | **不一致**：HEAD 是 `WRITE_THROUGH_XN`，工作区是 `UNCACHED_UNBUFFERED_XN` |
| `Mu-Silicium\Platforms\Lenovo\tb331fcPkg` | 是**旧版**（`DXE Heap 0x53F00000`、`UEFI FD 0x5FC00000`、`PcdFrameBufferHeight 1920`），与 `/root/woa/uefi-tb128fu` HEAD `df16ff0` 同源；**不是** overlay 现版本 |
| v8 尾部 | 3984 B 零填充（最后非零字节 `3149935`），与 overlay `pack_v4_uncompressed.py` 的 64 KiB 对齐算法**对不上**，说明打包链路中间还有未入库的一步 |

## 6. 需要 captain 决策/处理才能发布（阻塞项）

| # | 阻塞项 | 影响 | 建议处理 |
|---:|---|---|---|
| 1 | overlay 仓库**无 LICENSE** | 接收方无法知悉授权 | 加 `LICENSE`（BSD-2-Clause-Patent）或在 README 显式声明 |
| 2 | `pack_v4_uncompressed.py` 5 处本机路径 | 泄漏本机目录结构；别人无法运行 | 改参数化（`argparse`/env），或发布时标注「示例路径需改」 |
| 3 | CI workflow 未锁 Mu-Silicium 提交 | CI 不可复现；会拉最新上游 | 固定 `Mu-Silicium` 到具体 commit |
| 4 | 8 个文件无版权头/SPDX | 授权链不完整 | 补 `Copyright (c) 2026, LzwPluto` + `SPDX-License-Identifier: BSD-2-Clause-Patent` |
| 5 | README 写 `1200×1920`，`tb331fc.dsc` 写 `2000` | 文档自相矛盾 | 统一为实测的 1200×2000 |
| 6 | v8 不可逐字节复现（§5） | 不能宣称「构建即得 v8」 | 公开说明用「设计与参数一致」，并列出未锁定项 |
| 7 | `Binaries/tb331fc`（122 个 OEM 文件） | 不能用「仓库自带」方式分发 | 公开说明改为「需自备，从自有设备 `xbl.elf` 提取」 |

## 7. 边界确认

- 未连设备、未刷写、未重启、未执行任何 UEFI/SEC 代码。
- 未发布任何文件、未做任何网络写入。
- 未改动 `E:\rom\release\tb331fc-mu-uefi`（共享发布树）、未改动 `tb331fc_overlay`、未改动 `Mu-Silicium`。
- 只读访问：`D:\uefi_boot_b_release_v8.img`、overlay 与 Mu-Silicium 仓库、`/root/woa/uefi-tb128fu` 的构建产物（复制到 `E:\rom\work\woa\_fd_*.bin` 仅用于比对，比对后应删除）。
- 本目录新增文件全部落在 `E:\rom\work\woa\v8-public-handoff\`。
