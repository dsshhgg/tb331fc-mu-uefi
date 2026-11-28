# 二进制资产：本轮不分发（再分发条件不明）

两枚历史二进制已核验存在、哈希吻合、IMG 内的 FD 与独立 FD 文件逐字节相同；但**本轮不上传**。原因属于「再分发条件不明」，不是「来源不明」。

| 对象 | 字节 | SHA-256 |
|---|---:|---|
| `Mu-tb331fc-v14.img`（历史实验镜像） | 1355776 | `d2ad8866bbb9d310e1465b2360cded16be9b5e6c62cd7c5cbb629969db145fa5` |
| `payload-v13-DEBUG.fd`（上述 IMG 内的原始 FD） | 3145728 | `2b0e97509cab8be906d6a9915d43f90e99dee3be591107baf8400a650ada3ef6` |

## 已核验的一致性

- IMG 头 `kernel_size=1350965`、`page_size=2048`，内核段以 gzip 起（`1f 8b`）。
- 解压后长 3146240 B；自解压结果 `+0x200` 起 3145728 B 与 FD 文件的 SHA-256 **完全相同**（逐字节差异 0）。
- FD 是 compact FV：`_FVH` 在 `0x28`、`FvLength=0x300000`、`HeaderLength=0x48`；`+0x1000` 是 SEC 入口（`msr spsel,#1; isb; mov x20,x0`），TE 头在 `0x158`（`ImageBase=0x5fc00000`、`EntryRVA=0x1000`）。

## 不发布的理由（三条各自独立）

1. **FD 内嵌 Qualcomm 专有内容。** FVMAIN 里出现 55 处 `non-hlos-*` 厂商构建路径与 `Copyright (c) 2017-2021, Qualcomm Technologies Inc. All rights reserved.` 的 cfg 文本；这些 DXE 模块来自 OEM 内部构建，未随任何公开仓库给出再分发许可。
2. **二进制来源仓库无许可证。** 这些 EFI 二进制属 `Project-Silicium/Device-Binaries`（自设备主引导器抽取）；该仓库在 GitHub API 中 `license: null`，仓库内也没有 LICENSE 文件。
3. **Mu 树的 LICENSE 不覆盖它们。** `uefi-tb128fu` 的 LICENSE 是 BSD-2-Clause 风格、覆盖 Mu/EDK2 侧源码；`Binaries/` 子模块里的 OEM 产物不在其授权范围内。

要让其中任一可再分发，至少需要一项：上游书面许可；或换成**仅由开源组件重编、不含 OEM DXE** 的等价 FD；或改走「构建脚本 + 输入清单」（本仓库已含后者的全部入口）。

## v14 是什么、不是什么

- **是**：历史实验镜像。2026-11-27 单次上机只见 Lenovo logo、b 槽尝试计数 7→6，约 396.6 秒后重新出现 fastboot（随后人工救援）。
- **不是**：可用刷机版。它内含原有转交固件入口代码（`adr x1,_Payload` → 拷 3 MiB FD → `dc cvac`/`ic iallu` → `br x5`），但**没有 SEC、DXE/BDS 或 Windows 的实机正证**；「只见 logo」也不能推断是 ABL 拒绝还是 SEC 已运行。
- 本轮只处理上面两枚历史产物。旧双图报告里的 SEC takeover 构建路径与产物**不发布、也不进入本仓库**。

## 复现口径

需要自行提供两件本地输入：与 README 哈希匹配的 96 MiB 原厂基线，以及由公开 Mu 源码树自行构建的 3 MiB FD。仓库不提供 OEM 镜像、设备备份、分区镜像或录像。
