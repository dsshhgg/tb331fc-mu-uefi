# CLEANUP：可再生的编译中间产物清理（t21）

- 日期：2026-11-28 · 执行：usb-boot（团队 tb331fc-wide-probe）
- 范围：**只删可证明能重新生成的构建中间物**。不删文档、报告、日志、证据、交付镜像。
- 方式：先逐项评估（存在性 → 是否构建副产物 → 报告/脚本是否说明可重生成 → 是否与保留件重复），再**一次一个**用 `Remove-Item -LiteralPath` 精确删除并记录字节数。
- 未使用通配符批量删除、未 `git clean`、未递归删除任何 `work/` 或 `release/` 目录、未改任何源码。

## 0. 一句话结论

**删除 6 个 96 MiB 级整图（其中 4 个是与保留件逐字节相同的副本、2 个是构建脚本每次运行都会重写的 AVB 前置中间件），共释放 603,979,776 B = 576.00 MiB = 0.5625 GiB。**
E: 可用空间 **18.62 GiB → 19.16 GiB**（`Get-PSDrive E` 实测，见 §4）。
**未删除任何 `.txt` / `*.from-img.bin` / `*.final-disasm.txt` / REPORT / 证据 / 交付镜像。**

---

## 1. 预检（删除前对 6 个目标的逐项核对）

| 检查项 | 做法 | 结果 |
|---|---|---|
| 绝对路径 | `Resolve-Path -LiteralPath`，与字面量逐字符比对 | 6/6 **完全一致**（无 8.3 短名、无 junction 重定向） |
| 是否目录 / 重解析点 | `(Get-Item -Force).PSIsContainer`、`Attributes -band ReparsePoint`、`LinkType` | 6/6 都是**普通文件**，`reparse=False`，`LinkType=''` |
| 父目录链 | 对 `E:\rom` → … → 各目标父目录逐级查 ReparsePoint | 12 级**全部** `reparse=False` |
| 允许范围 | 删除前在脚本里比对白名单前缀（3 个目录） | 6/6 命中白名单 |
| 重复性 | `Get-FileHash -Algorithm SHA256` 与保留件对拍 | 4 个副本 **IDENTICAL**；2 个 `.pre-avb` 与成品不同（属预期，见 §2.5） |

---

## 2. 删除清单（逐项给理由）

> 合计 **603,979,776 B = 576.00 MiB**（每个文件均 100,663,296 B = 96.00 MiB）

### 2.1 `E:\rom\release\tmp\t10-handoff-rebuild\out\boot_a-stock-handoff-main.img`
- 字节：100,663,296（删除前 E: 可用 19,970,203,648 → 删除后 20,070,866,944，Δ = +100,663,296）
- **为什么可再生**：与保留件 `E:\rom\work\woa\stock-uefi-handoff\release\boot_a-stock-handoff-main.img` **逐字节相同**（SHA-256 `139e2234c878f443d1637fa950c30156a43b75a97ff8b703f938ff4f8df22207`，正是 `t10-handoff-rebuild\out\verification.txt:6` 记录的值）。本目录是那一次"owner 重建"的临时输出，**正本在 `stock-uefi-handoff\release\`**，源码 `handoff.S` + `build.py` 均保留。

### 2.2 `E:\rom\release\tmp\t10-handoff-rebuild\out\boot_a-stock-handoff-control.img`
- 字节：100,663,296（Δ = +100,663,296）
- **为什么可再生**：与 `stock-uefi-handoff\release\boot_a-stock-handoff-control.img` 逐字节相同（SHA-256 `c20d59221c9f75d5064eb145db201bea56d54fe64fdfaf137ecf942743867eb4`，见 `verification.txt:45`）。

### 2.3 `E:\rom\work\woa\stock-v4-window-probe\repro-window\control.img`
- 字节：100,663,296（Δ = +100,663,296）
- **为什么可再生**：与同目录树的保留件 `stock-v4-window-probe\out\control.img` 逐字节相同（SHA-256 `95a5c5ad4133302092eb9a40c00ff32982f0db6f9848783d7577daec4c9658a4`，记录在 `repro-window\REPORT.md:8`）。`repro-window\` 本身就是"再跑一遍生成器"的产物：`build.py` 把输出目录当命令行参数（`build.py:57-59`），`build.py:128-130` 写出两个 `.img`，`:150` 写 `REPORT.md`。⇒ 重跑 `python build.py repro-window` 即可原样得到。

### 2.4 `E:\rom\work\woa\stock-v4-window-probe\repro-window\window-probe.img`
- 字节：100,663,296（Δ = +100,663,296）
- **为什么可再生**：与 `stock-v4-window-probe\out\window-probe.img` 逐字节相同（SHA-256 `736692dd0fa2bc1c6099c1a4043817205fcc46d481525d114805c3ab04bc790e`，见 `repro-window\REPORT.md:7`）。同上一条，`build.py` 可重生成。

### 2.5 `E:\rom\work\woa\stock-v4-mu-loader\out\_build\layout-return.img.pre-avb`
- 字节：100,663,296（Δ = +100,663,296）
- **为什么可再生**：`build.py:31-32` 定义 `OUT/…/_build`，并在**每次构建**时把加 AVB footer **之前**的整图写进 `_build\<name>.pre-avb`（`build.py:202`（avbtool 失败时的"无 footer 备选"分支）与 `build.py:205`（成功分支，无条件写））。`build.py:14` 的目录说明与 `out\REPORT.md:69` 都把它登记为"中间产物（AVB footer 重建前的整图副本）"。
- **删除损失**：它是"无 footer 变体"的**唯一现存副本**（与成品 `out\layout-return.img` 不同：成品含 AVB footer/vbmeta）。但成品 `.img` 已保留，且该中间件由脚本确定性重写 ⇒ 需要时跑一次 `build.py` 即可复现。
- 删除前 SHA-256（供重建后比对）：`1416b40a3b223b33d74239645f102dc96c374c2af621bcf5d2056ee8ea949c44`

### 2.6 `E:\rom\work\woa\stock-v4-mu-loader\out\_build\sec-takeover.img.pre-avb`
- 字节：100,663,296（Δ = +100,663,296）
- **为什么可再生**：同上（`build.py:202/205`）。成品 `out\sec-takeover.img` 保留。
- 删除前 SHA-256（供重建后比对）：`b38aecc52609d9f0a133c45d504c28c25f9662ea20dfd38c8b920a6b31c07eea`

---

## 3. 跳过清单（逐项给原因）

### 3.1 明确属于"证据 / 规则禁止"，保留
| 路径 | 字节 | 保留原因 |
|---|---|---|
| `t10-handoff-rebuild\out\*.from-img.bin`（`control/main.stub/code01/primary`） | 8+24+480 ×2 | **从最终镜像反提的证据**，硬性禁止 |
| `t10-handoff-rebuild\out\*.final-disasm.txt` | 5,924 + 5,915 | 同上（反提反汇编） |
| `t10-handoff-rebuild\out\{control,main}.expected-sha256.txt`、`*.relocations.txt`、`*.symbols.txt`、`verification.txt` | 65/40/463 ×2 + 3,071 | `*.txt` 证据；且是"重建结果与预期一致"的判据 |
| `repro-window\REPORT.md` | 974 | `REPORT*.md`，硬性禁止；且它是"两次构建逐字节相同"的**唯一结论载体** |
| `repro-window\main.disasm.txt`、`*.relocs.txt`、`*.symbols.txt` | 10,440 + 40×2 + 300 | 反汇编/符号证据 |
| `stock-v4-mu-loader\out\_build\diff-A-vs-stock.txt`、`diff-B-vs-stock.txt` | 2,782,643 ×2 | 全量改动区间清单（证据），`out\REPORT.md:418` 明确引用了它 |
| `stock-uefi-handoff\release\*.stub.from-img.bin`、`*.final-disasm.txt`、`verification.txt`、`repro-check.txt`、`tools.txt` | 小 | 证据 / 规则禁止 |
| `otg-driver\artifacts\*`（含 `Tb331fcOtgDxe.efi`、`Tb331fcOtgDxe.map`） | 15,521（map） | 另一成员正在使用，硬性禁止 |

### 3.2 属于构建中间物，但删了没收益（体积可忽略）→ 跳过
| 路径 | 字节 | 原因 |
|---|---|---|
| `stock-v4-mu-loader\out\_build\{marker,stub-a,stub-b}.o` | 896 + 2,344 + 2,344 | 纯中间物，可 `build.py` 重生成，但合计 5.6 KB，收益为零 |
| `stock-v4-mu-loader\sec-test.o` | 896 | 同上 |
| `stock-v4-window-probe\wide.o`、`stock-uefi-handoff\release\{control,main}.o` | 1,440 + 1,704×2 | 同上（`release\*.o` 虽在候选 4 里，但 3.4 KB 不值得增加误删面） |
| `stock-v4-window-probe\repro-window\{control,main}.o`、`stock-v4-window-probe\out\{control,main}.o` | 2,176×4 | 同上 |
| `stock-v4-mu-review2\{loader-A,loader-B,sec-marker}.o`、`stock-handoff-address-design\{control,prototype}.o`、`paint-proof\_tmp\{paint,ctl,t}.o`、`w0-probe\work\{stub_psci,stub_wdt}.o`、`m0-exec\efi_probe2.obj`、`efi-probe\efi_probe.obj` | ≤2,344 / 941 | **位于评审/证据目录**，报告可能按文件名引用；合计 <15 KB |
| `stock-uefi-handoff\release\{control,main}.bin` | 480 ×2 | stub 二进制（可重生成），但仅 960 B；且与 `verify.py` 的"从镜像内提取"复核口径无关，保留更省事 |
| **小计** | **≈ 25 KB** | 全项目 `*.o/*.obj` 共 26 个，合计约 25 KB |

### 3.3 `*.fd`（规则禁止，即使体积可观）
| 路径 | 字节 | 原因 |
|---|---|---|
| `stock-v4-mu-loader\out\_build\fd-patched.fd` | 3,145,728 | 是 `_build` 里的中间产物（补丁后 FD），但**扩展名在禁止删除清单（不删 `.fd`）** ⇒ 不动。仅 3 MiB，保留成本低 |

### 3.4 交付镜像 / 设备回读（一律不删，已核对无重复）
| 路径 | 字节 | 原因 |
|---|---|---|
| `stock-uefi-handoff\release\boot_a-stock-handoff-{main,control}.img` | 96 MiB ×2 | 正本交付 |
| `stock-v4-window-probe\out\{window-probe,control}.img` | 96 MiB ×2 | 正本交付 |
| `stock-v4-mu-loader\out\{layout-return,sec-takeover}.img` | 96 MiB ×2 | 正本交付（含 AVB footer） |
| `paint-proof\out\*.img`（5 个） | 96 MiB ×5 | 各是一次上机实验的产物 |
| `ch-probe\out\*.img`（2 个） | 43,100,672 ×2 | 同上 |
| `m0-exec\backup\modem_a_full.img` | 126,877,696 | **分区备份**，绝不能删 |
| `rollback-audit\boot_b-layout-return-readback.img` | 96 MiB | **设备回读证据**，绝不能删 |
| `uke-analysis\…\persist.img` | 33,554,432 | 原厂镜像素材 |

> 附带核对：对上述 8 个大 `.img` 做了 SHA-256 两两比对，**没有任何一对逐字节相同**，因此"再删一个副本"这条路上没有可回收空间。
> 另有一条**一致性旁证**（不是清理项）：`rollback-audit\boot_b-layout-return-readback.img` 的 SHA-256 前 20 位 `F8659B9060AB41AF…` 与 `stock-v4-mu-loader\out\layout-return.img` 相同 ⇒ 设备回读与构建产物一致（两者都必须保留：一个是交付，一个是回读证据）。

### 3.5 按硬性规则完全未触碰的路径
`E:\rom\TB331FC_UEFI\`、`E:\rom\TB331FC\`、`E:\rom\yupei-ota_full-OS4.0.5.0.XPZCNM*`、`E:\rom\extracted\`、`E:\rom\release\TB331FC_HyperOS4_A17_FlashKit\`、`E:\rom\release\tb331fc-mu-uefi\`、`D:\uefi_boot_b_release_v8.img`。

---

## 4. 空间账目（`Get-PSDrive E` 实测）

| 时点 | Free | Used |
|---|---|---|
| 清理前（任务开始实测） | 19,970,203,648 B（18.598 GiB） | 446.83 GiB |
| 清理后（全部删除完成） | 20,574,183,424 B（19.161 GiB） | 446.29 GiB |
| 收尾复查（本报告落笔时） | **20,570,746,880 B = 19.158 GiB** | 446.29 GiB |

- **净释放：603,979,776 B = 576.00 MiB = 0.5625 GiB**（6 × 96 MiB，与上表 Δ 逐项吻合；复查时略降约 3.4 MB，是同一时间其它进程写盘所致，与本次清理无关）。
- 删除后三个目录的残留（全部是保留的证据/中间件）：`t10-handoff-rebuild` 21,438 B、`repro-window` 18,434 B、`_build` 8,742,913 B。

---

## 5. 范围内已无更多可回收空间（给下一步的判断依据）

1. **本项目构建中间物就这么多。** 全 `E:\rom\work\woa` 下 `*.pre-avb` 只有 2 个（已删），`*.o/*.obj` 合计约 25 KB（不值得删），`*.tmp` 0 个，`*.map` 仅 `otg-driver\artifacts` 那一个（在用，禁止）。
2. **最大的"非本项目"空间热点**（**本轮未动**，需用户/队长另行决定，因为都不是本项目构建物、归属不明）：
   `E:\rom\release\tmp\` 合计 **3,443,660,635 B ≈ 3.21 GiB / 2,523 个文件**，其中包含大量应用与其它工程的临时目录：`chongci-*`（OCR/页面截图测试，约 150 个目录）、`qq_setup_*`、`XiaomiClipboard`、`Steam++`、`WinGet`、`pip-*`、`dsh-workspace-changes-*`、`+~JF*.tmp`（8.3 MB）、`*.tmp.wav`、`Uninstall*.tmp`（6.7 MB）、`geek64.exe`（4.2 MB）、`adb.log`（6.2 MB）等；
   **另注意 `XiaomiClipboard` 的修改时间是今天 23:47，`release\tmp` 下有活跃进程在写**（本轮观察到多个 0 字节新 `.tmp`），批量清理有风险。
3. 若要继续腾空间，建议按"先归类、再问归属"的顺序：`release\tmp\chongci-*`（一次 OCR 批测的产物，可整体重跑）通常是性价比最高的一档，但它属于别的工程，**不在本任务授权内**。

---

## 6. 可审计的复现方式（不含通配符删除）

```powershell
# 预检（每个目标都做）
Resolve-Path -LiteralPath <path>                       # 必须与字面量一致
(Get-Item -LiteralPath <path> -Force).Attributes       # 不能含 ReparsePoint
Get-FileHash -LiteralPath <path> -Algorithm SHA256     # 与保留件对拍（副本类）
(Get-PSDrive E).Free                                   # 删除前后各取一次

# 删除（一次一个）
Remove-Item -LiteralPath <path> -Force
Test-Path -LiteralPath <path>                          # 必须 False
```

本轮实际执行的 6 条删除，全部经过上述四步；每条都记了 `size / free_before / free_after / delta / gone`（见 §2 各条）。
