# 许可证分析（逐组）

## 1. 结论速览

| 组 | 文件数 | 许可状态 | 可公开？ |
|---|---:|---|---|
| G1 `tb331fc_overlay` 自有平台包（.dsc/.fdf/.inc/.dec/两库） | 11 | **派生自 Mu-Silicium / EDK2 模板**（BSD-2-Clause-Patent），overlay 仓库**无 LICENSE 文件** | ✅ 可，但**必须保留上游版权头并补一条 SPDX** |
| G2 `tb331fc_overlay` 自有脚本与配置（README、toml、2 个 .py、.gitignore） | 5 | 无任何许可声明（作者未声明） | ⚠️ 需作者（LzwPluto / 本机用户）明确选择许可，建议 BSD-2-Clause-Patent 与上游一致 |
| G3 CI workflow | 1 | 无声明 | ⚠️ 同上 |
| G4 `Binaries/tb331fc/**` OEM Qualcomm EFI + .inf 壳 + .depex + RawFiles | 122 | **Qualcomm 专有**（`Copyright (c) 2017-2021, Qualcomm Technologies Inc. All rights reserved.`），无再分发许可 | ❌ 排除 |
| G5 `ClockDxe.patched.efi` | 1 | OEM 二进制 + 第三方修改 | ❌ 排除（双重） |
| G6 `Binaries/generic/…/XhciDxe`、`XhciPciEmulationDxe` | (在 Mu-Silicium 子模块) | 来自 `Project-Silicium/Device-Binaries`，该仓库 API `license: null` | ❌ 排除 |
| G7 `Mu-Silicium` / `Mu_Basecore` / `mu_plus` / `mu_oem_sample` / EDK2 | 整树 | BSD-2-Clause-Patent（Mu-Silicium `LICENSE` 1920 B，多版权） | ❌ 不由本仓库分发；只发布**引脚**与 URL |
| G8 `Silicium-ACPI`（ACPI 表生成，`AcpiTables` 模块来源） | 子模块 | 未逐一核；仓内未见 LICENSE | ⚠️ 只发布 URL + 引脚，不复制内容 |
| G9 v8 二进制 | 1 | 含 OEM DXE | ❌ 排除（任务要求） |

## 2. G1：平台包的许可证细节

`tb331fc.dsc` 头部保留完整上游版权：

```
#  Copyright (c) 2011 - 2022, ARM Limited. All rights reserved.
#  Copyright (c) 2014, Linaro Limited. All rights reserved.
#  Copyright (c) 2015 - 2020, Intel Corporation. All rights reserved.
#  Copyright (c) 2018, Bingxing Wang. All rights reserved.
#  Copyright (c) Microsoft Corporation.
```

`tb331fc.fdf` 有 `SPDX-License-Identifier: BSD-2-Clause-Patent`。
`DeviceBuild.py` 有 `Copyright (c) Microsoft Corporation.` + `SPDX-License-Identifier: BSD-2-Clause-Patent`。

**缺口**：以下 6 个文件**既没有版权头也没有 SPDX**：
`MemoryMapLib.c`、`MemoryMapLib.inf`、`ConfigurationMapLib.c`、`ConfigurationMapLib.inf`、`DXE.inc`、`APRIORI.inc`、`RAW.inc`、`tb331fc.dec`（空文件）。

其中 `MemoryMapLib.c` / `ConfigurationMapLib.c` 的数据表明显是从 TB331FC 原厂 `xbl.elf` 的 `uefiplat.cfg` 提取后整理（文件内注释即写 `from TB331FC stock xbl.elf uefiplat.cfg`）。**这类事实性数据（地址/长度）通常不构成受版权保护的表达**，但表格的组织方式沿用了 Mu-Silicium 其它设备包的写法，因此：

> 建议公开时在这 8 个文件顶部补：
> `Copyright (c) 2026, LzwPluto.` + `SPDX-License-Identifier: BSD-2-Clause-Patent`，
> 并注明「内存映射与配置数值取自 Lenovo TB331FC 原厂 xbl.elf，仅作事实数据使用」。

## 3. overlay 仓库自身没有 LICENSE —— 必须在发布前补

`E:\rom\TB331FC_UEFI\tb331fc_overlay` 内**不存在** `LICENSE` / `COPYING` / `NOTICE`，只有 `README.md`。
GitHub API 层面会显示 `license: null`。

后果：即使文件本身可公开，**接收方无法从仓库得知授权条款**。发布前必须二选一：

- 加 `LICENSE`（建议与上游一致的 BSD-2-Clause-Patent），或
- 在 `README.md` 里显式写明「本仓库以 BSD-2-Clause-Patent 发布，见所引上游 LICENSE」。

## 4. G4：为什么 OEM EFI 一定不能发

1. 二进制内嵌 `Copyright (c) 2017-2021, Qualcomm Technologies Inc. All rights reserved.` 与 55 处 `non-hlos-*` 厂商构建路径（t10 对 v13 FD 的同源结论，v8 的 FD 同样含这些字符串）。
2. 来源是设备自身 `xbl.elf` —— 这是 Lenovo 随设备分发的固件组件，**没有任何随附许可允许第三方再分发**。
3. 上游托管仓库 `Project-Silicium/Device-Binaries` 自身 `license: null`，也不能作为授权来源。
4. `.inf` 壳文件虽然由脚本生成，但其 `FILE_GUID` 指向 OEM 模块，且与 `.efi`/`.depex` 一一配套，脱离二进制无意义，一并排除。

## 5. G5：`ClockDxe.patched.efi` 的特殊性

它是 OEM `ClockDxe.efi` 在文件偏移 `0x3244` 做了 `c3 fe ff 54` → `1f 20 03 d5`（`b.cc` → `nop`）的补丁版本。
即便某些司法辖区认为「为互操作性做的最小修改」可主张，**首发方仍是在分发 Qualcomm 的二进制**，风险不因补丁而降低。
若确实需要公开这个修复，正确做法是**只公开补丁描述**（偏移、原字节、新字节、目的），由使用者对自己的副本施加 —— 这与我们处理 `EnvDxe` 的方式一致。

## 6. 与 t10 结论的一致性

t10 已就 v13 FD 得出同一结论：Qualcomm 专有内容 + 上游 `license: null` + Mu 树 LICENSE 不覆盖 OEM 产物 ⇒ 不分发。
v8 的 FD 属同一批次构建（同为 `Binaries/tb331fc` + `Binaries/generic` 组合），结论相同，**不再重复展开**。
