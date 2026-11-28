# TB331FC · Windows ARM64 UEFI 落地：存储布局离线可行性研究

状态：**已完成（6 问全部作答）**
日期：2026-11-27
约束：纯离线文件分析；**未连接设备、未执行 adb/fastboot/dd/9008、未修改任何既有文件**；只新建本目录。

---

## 0. 一句话推荐

> **把 `logdump`（64 MiB，LUN4，零 GPT 改动、不在 ABL 24 项 critical 表、离线样本 64 MiB 非零率 0.00%）重格式化成 FAT16 / 4096 B 逻辑扇区 / 4 KiB 簇，灌入 6.909 MiB 的 `esp-template-bootonly`（`\EFI\BOOT\BOOTAA64.EFI` + `\EFI\Microsoft\Boot\{bootmgfw.efi,BCD,fonts,resources}` + `\boot\boot.sdi`），验"BDS 能否找到并启动它、报 `0xc000000f`"。**
>
> - **不要改 BDS、不要改 `uefiplat.cfg`、不要动 `abl`、不要建 super 逻辑分区、不要动 GPT** —— 四条"要改什么"的答案全是"不用改"（依据见 §3）。
> - **454 MiB 完整模板在本机内部无处可放**（最大安全候选 `lenovocust` 300 MiB，差 154 MiB）；要看 Windows Setup 只能插 U 盘，而 OTG 5V 尚未实机验证。
> - 上机后**第一件事**必须先确认 `UFSDxe` 报给 `BlockIo` 的 `Media->BlockSize` 是 4096 还是 512（本地证据不足，`str_ufsdxe.txt` 里没有 BlockSize 串）。

## 目录
| 段落 | 内容 | 起始行 |
|---|---|---|
| §5 空间账 | 真实 GPT 分区表、super 余量、每方案字节数、18,196 B 账差 | 41 |
| §1 ESP 放哪 | 5 个候选逐条评估（A/B/C/D/E） | 129 |
| §2 4 KiB 扇区 | 固件 Fat 驱动 + BPB 实读 + FAT 类型门槛 + `bluetooth_a` 反例 | 202 |
| §3 BDS 加载前提 | 两个 BDS 的区分、Mu 链源码级追通、原厂链可疑 | 289 |
| §4 最小可行落地 | 方案 S vs L、步骤、判读表、BCD 实读 | 351 |
| §6 不动 Android | 剩余路线、代价清单 | 408 |
| 附录 A | 候选对比表（一张表） | 436 |
| 附录 B | 一句话推荐（重复） | 451 |
| 附录 C | 证据标注约定 | 454 |
| 附录 D | 我没有做的事 | 459 |
| 附录 E | 候选分区"可写性"三方交叉核对（GPT attr / ABL critical / vbmeta） | 472 |
| 附录 F | Q3 补强：`BootOrder` 插入位置 + 真正 connect 的是 MsBootPolicy | 491 |
| 附录 G | **原厂 QcomBds 那条链：`ASSERT(0)` + 死循环（推翻"活代码会自动启动"的乐观读法）** | 510 |

> 注：本文件是"先落骨架、逐项追加"的产物，因此**章节顺序按落盘顺序**（§5→§1→§2→§3→§4→§6），不是任务列表的顺序。行号以当前文件为准。
>
> **最该先看的三段**：§3.1（Mu 的 BDS 到底怎么找 `BOOTAA64.EFI`，源码级）、附录 G（为什么原厂那条**不能**作为方案）、§4.3（最小可行步骤与判读表）。

---
# 进度：Q5 空间账 + Q1 分区候选【已落盘 第 1 批】

## 5. 空间账（先把数字钉死）

### 5.1 真实分区表（来源：live GPT dump，不是 partition.xml）
【文件分析】`work\device-profile\05_gpt.txt`（由 `parse_gpt.py` 解析 `TB331FC\刷机包\TB331FC_ZUI_16.0.544\image\gpt_main*.bin` 生成；固件原始 GPT 镜像，非人工编造）
- **LUN0 逻辑扇区 = 4096 B**（`05_gpt.txt:2`），`last_usable=3252135`，`alt_lba=3252140`。
- GPT 里 **`userdata` 的 last_lba=3252135，与 first_lba=3252136 相等、size=0** —— 这是出厂 GPT 模板，真实尺寸由 `patch0.xml` 的 4 条 patch 用 `NUM_DISK_SECTORS-6` 在刷机时填进去【文件分析 `patch0.xml`】。
- 实机 `userdata` 真实尺寸只能按 LUN0 容量反推：内核 bootlog 报 `30169088 4096-byte logical blocks`（`win-boot-plan\REPORT.md:46`），故 userdata ≈ `30169082 - 3252136 + 1 = 26,916,947` 扇区 = **110,251,814,912 B ≈ 102.68 GiB**。【推断，误差 0 是理想值；实际末扇区可能少 1~5 扇区给 GPT 备份】

LUN0 全部 14 项（`05_gpt.txt:6-19`，字节由 lba×4096 换算）：
| # | 名称 | first_lba | last_lba | 字节 | 说明 |
|---|---|---|---|---|---|
| 0 | ssd | 6 | 7 | 8,192 | 占位 |
| 1 | persist | 8 | 8199 | 33,554,432 | 32 MiB |
| 2 | misc | 8200 | 8455 | 1,048,576 | 1 MiB |
| 3 | keystore | 8456 | 8583 | 524,288 | 512 KiB |
| 4 | oemowninfo | 8584 | 8839 | 1,048,576 | 1 MiB（attr bit60=只读） |
| 5 | lenovolock | 8840 | 8967 | 524,288 | 512 KiB |
| 6 | **lenovocust** | 8968 | 85767 | **314,572,800 (300 MiB)** | 当前头 4 KB 全零（`07_heads_hexdump.txt`） |
| 7 | lenovoraw | 85768 | 89863 | 16,777,216 | 16 MiB |
| 8 | frp | 89864 | 89991 | 524,288 | 512 KiB |
| 9 | **super** | 89992 | 3235719 | **12,884,901,888 (12 GiB)** | 动态分区，见 5.3 |
| 10 | vbmeta_system_a | 3235720 | 3235735 | 65,536 | 只读 |
| 11 | vbmeta_system_b | 3235736 | 3235751 | 65,536 | 只读 |
| 12 | metadata | 3235752 | 3252135 | 67,108,864 | 64 MiB |
| 13 | **userdata** | 3252136 | 30169082(实测) | **≈110.25 GB** | 模板里 size=0，实写时撑到盘尾 |

LUN4（A/B 槽 + 一堆单槽）关键项（`05_gpt.txt:51-115`）：
| 名称 | 字节 | 现状 |
|---|---|---|
| modem_a | 188,743,680 (180 MiB) | **FAT16，4 KiB/扇区，实测余 140.91 MiB** |
| bluetooth_a | 1,048,576 (1 MiB) | **FAT12@4K（BPB 自称 FAT16/64 MiB，与实物不符，见 Q2）** |
| modem_b / bluetooth_b | 同上 | B 槽镜像 |
| **logdump** | 67,108,864 (64 MiB) | 头 4 KB 全零；离线 `logdump.bin` 64 MiB **非零率 0.00%** |
| **rawdump** | 134,217,728 (128 MiB) | 头 4 KB 是 `Raw_Dmp!` 超级块（**在用**） |
| **splash** | 34,226,176 (32.64 MiB) | 头 4 KB 全零 |
| logfs | 8,388,608 (8 MiB) | 离线 dump 非零率 0.01%（有内容，ABL 日志） |
| spunvm / toolsfv / cateloader | 8/1/2 MiB | 有用途 |
| boot_a | 100,663,296 (96 MiB) | **A 槽引导，必须不动** |
| vendor_boot_a | 100,663,296 (96 MiB) | 同上 |
| recovery_a | 104,857,600 (100 MiB) | 同上 |
| dtbo_a | 25,165,824 (24 MiB) | 同上（注意：任务给的"96–100 MiB 各"里 dtbo 实际只有 24 MiB） |
| init_boot_a | 8,388,608 (8 MiB) | 同上 |

> 【文件分析】`abl-cmd-surface\REPORT.md:305-307` 的 critical 表含 `devinfo/partition/cdt/frp/...` 共 24 项；`modem`/`bluetooth`/`boot`/`vendor_boot`/`recovery`/`dtbo` **都不在** critical 表 ⇒ 都是 fastboot 可写分区。

### 5.2 每种方案要多少字节
| 方案 | 最小体积 | 若放完整模板 |
|---|---|---|
| 只放 bootonly（BOOTAA64.EFI+BCD+boot.sdi+fonts+bootres） | **7,245,029 B = 6.909 MiB**（实测 13 个文件） | — |
| bootonly + `sources\boot.wim`（469 MB WIM） | 6.909 + 447.2 = **~454.1 MiB** | **476,179,892 B = 454.121 MiB**（实测 14 文件） |
| 再加 install.wim(3.46 GiB) 用于真装 | — | 不可能塞进任何候选分区 |

【文件分析】两个模板的逐文件字节已在表格里；`esp-template\README-M3.txt` 自己写着 `454.1 MiB → FAT32 >= 480 MiB (use 512 MiB)`。

### 5.3 super 余量（关键：比想象的小）
【文件分析】`work\system-profile\lpdump.txt`
- `Size: 12884901888 bytes`，`First sector: 2048`（**注意这是 512 B 单位**，因 lp 元数据按 512 B 计）
- 已分配的 extent 最大到 `super 14246304`（=`vendor_dlkm_a` 尾）→ 已用 **7,294,107,648 B = 6.79 GiB**
- **空闲 = 5,590,794,240 B ≈ 5.21 GiB**（不是我一开始以为的 12 GiB 全空）
- `virtual_ab_device`，`_b` 组所有 6 个分区 extents **全为空**（`lpdump.txt:15-66`）→ 所谓"5.21 GiB 空闲"其实是给 OTA 快照/`_b` 槽预留的。
- 组上限：`qti_dynamic_partitions_a` / `_b` 各 `12876513280 B`，`default` 组 `0 bytes`。

⇒ 在 super 里建一个 **≥454 MiB 的新逻辑分区**技术上放得下（5.21 GiB 余量），但必须 `lpmake` 重排 + 把 metadata slot 一起写，**且会把 `_b` 槽的预留吃掉一块**。

### 5.4 与现有分区的冲突判定
| 候选 | 体积是否够 | 冲突 |
|---|---|---|
| `logdump` 64 MiB | 装 bootonly(6.9 MiB) **够**；装 454 MiB **不够**（差 7 倍） | 无 GPT 冲突，但它是 ABL/固件的 dump 目标区 |
| `splash` 32.64 MiB | 装 bootonly 够；装 454 MiB **不够** | 无 GPT 冲突；splash 被 `DisplayDxe`/开机动画用 |
| `lenovocust` 300 MiB | 装 bootonly 够；**装 454 MiB 差 154 MiB** | 无 GPT 冲突；当前 4 KB 全零，看似未用（未证） |
| `modem_a` 180 MiB（余 140.91） | 装 bootonly 够；装 454 MiB **不够**（只剩 140.91 MiB） | 会破坏 modem 固件卷；**readonly attr** |
| `rawdump` 128 MiB | 装 bootonly 够；装 454 MiB 不够 | 头 4 KB 有 `Raw_Dmp!` 超级块 → **在用，不能动** |
| `userdata` 110 GB | 全都能装 | 需要缩容（改 GPT）或建文件 |
| `super` 余 5.21 GiB | 全都能装 | 要 lpmake 重排 + 写 metadata |
| 外置 U 盘 | 全都能装 | 需 USB host 可用（Q1） |

**结论**：**能装 454 MiB 完整模板的"零 GPT 改动"位置一个也没有**；能装 6.9 MiB bootonly 的零 GPT 改动位置有 4 个（logdump / splash / lenovocust / modem_a 余量）。

---
## 5.5 一处 18,196 B 的账差已被我核对掉（可复算）
| 来源 | 数值 |
|---|---|
| `esp-template\README-M3.txt` 自称 | 476,161,696 B = 454.1 MiB |
| 我实测（`Get-ChildItem -Recurse` 14 个文件求和） | **476,179,892 B** |
| 差 | **18,196 B** |
拆解：`18,196 = 16,384 (BCD.LOG) + 1,812 (README-M3.txt 自身)` —— 即 README 在算体积时**没把自己和 `BCD.LOG` 算进去**。⇒ 两个数都对，只是口径不同。**选分区大小时用 476,179,892 B**（含 README 与 LOG 的实际落地量），取整 **454.2 MiB**。
同理 bootonly：README 自称 `7,227,720 B`，我实测 **7,245,029 B**，差 **17,309 B** = `16,384 (BCD.LOG) + 925 (README-M3.txt)` —— 口径同样自洽。
---
# 第 2 批：Q1 ESP 放哪（逐候选）

## 先确立一条硬约束（决定所有候选的生死）
【文件分析】`work\woa\fd-dxe-audit\modules.txt` 是本仓库**我们自己那版 Mu FD**（`w1-v13\out\payload-v13-DEBUG.fd`，见 `fd-dxe-audit\parse_log.txt:1`）的模块清单。与"能不能看见一个卷"相关的只有：
```
36  DiskIoDxe      37 PartitionDxe     38 Fat(EnhancedFatDxe)   39 EnglishDxe
49  UFSDxe         62..70 Usb*Dxe      75 BdsDxe   92 MsBootPolicy(APP)
```
**没有任何动态分区（liblp / super）解析器**，也没有 loop/镜像文件挂载能力。`PartitionDxe` 只认 GPT/MBR/El Torito（`pe\037_*.bin` 里有 `CR has Bad Signature`、`CheckPEntryArrayCRC`、`EL TORITO SPECIFICATION` 等串）。

⇒ **UEFI 与 Windows 都只能看见"GPT 分区表里的分区"**。推论（很关键）：
1. `super` 里新建的逻辑分区，**固件与 Windows 都看不见**（要看得见就必须把它变成 GPT 分区，= 动 GPT）。
2. `userdata` 里的一个文件（哪怕写成 FAT 镜像），**固件没有 loop 设备可挂**，Windows 也不会从一个普通文件引导。

【推断，基于 EDK2 PartitionDxe 语义】GPT 条目的**类型 GUID 不影响**是否产生块设备：只要 16 字节类型 GUID 非全零，PartitionDxe 就建 BlockIo；是否是 ESP 类型（C12A7328）只影响"操作系统愿意当 ESP 用"。所以 `logdump`/`splash`/`lenovocust` 这类私有类型分区**依然可能被固件的 Fat 驱动接上去**。

## 候选 A：userdata 里的文件
| 项 | 结论 |
|---|---|
| 可行性 | **不可行**（当 ESP 用） |
| 理由 | ① 无 loop 设备，固件挂不了"文件里的 FAT"；② userdata 本身是 Android 的 `/data`（f2fs/ext4 + FBE 加密，`E:\rom\docs\救砖速查卡_TB331FC.md:134` 记「原厂 /data 是加密 f2fs」），Fat 驱动解析它的超级块必然失败；③ Windows 侧同理，且 Setup 不会把 userdata 当启动卷 |
| 要动什么 | 要把它**整个重新格式化成 FAT** → 等于抹掉用户数据；或缩容后新建分区（= 动 GPT，见候选 E） |
| 能否回滚 | 只放文件是可回滚的；但"格式化"不可回滚 |
| 失败症状 | BDS 枚举到该卷但读 BPB 失败 → `Volume Corrupt`/`invalid BlockIo BlockSize`；Windows 侧 `0xC0000225` / Setup 里看不到盘 |

## 候选 B：super 里新建逻辑分区（fastbootd 建）
| 项 | 结论 |
|---|---|
| 可行性 | **不可行**（当前固件/Windows 都看不见），除非同时改 GPT |
| 理由 | 见上面硬约束 ①。另外 lpdump 显示 super 是 `virtual_ab_device`、`_b` 槽 6 个 extents 全空（`system-profile\lpdump.txt:15-66`），剩下 5.21 GiB 是给 OTA 快照/`_b` 槽的，不是闲钱 |
| 要动什么 | ① `lpmake` 重排 metadata（v10.2，3 个 metadata slot，`lpdump.txt:2-5`）；② 把新逻辑分区**物理上落到** super 的 extent 里；③ 再改 GPT 把它暴露成一个真分区（这一步才是致命的） |
| 能否回滚 | **难**：metadata 三槽写坏会让 Android 认不出 super → 起不来；回滚要 9008 重刷 super.img |
| 失败症状 | Android 侧 `liblp` 解析失败 → `/system` 挂不上 → 卡 logo/panic；fastbootd 报 "Not enough space to create logical partition"；UEFI 侧**什么都没发生**（根本看不见） |
| 附注 | 【文件分析】fastbootd 建逻辑分区确实存在，但**它只改 super 内部**；`super` 这个 GPT 条目本身不变。所以这条路对"让 UEFI 看见 ESP"零收益 |

## 候选 C：少用物理分区（推荐候选池）
全部来自 `device-profile\05_gpt.txt`（live GPT，4096 B 逻辑扇区）：

| 分区 | 字节 | 现内容证据 | 能装 6.9 MiB bootonly? | 能装 454 MiB? | 风险 |
|---|---|---|---|---|---|
| `logdump` | 67,108,864 (64 MiB) | 头 4 KB 全零；离线 `work\woa\logdump.bin` 64 MiB **非零率 0.00%** | ✅ | ❌（差 7 倍） | ABL/UEFI 的 dump 落盘目标，可能被覆盖 |
| `splash` | 34,226,176 (32.64 MiB) | 头 4 KB 全零 | ✅ | ❌ | 开机图/显示资源，可能被 `DisplayDxe` 读 |
| `lenovocust` | 314,572,800 (300 MiB) | 头 4 KB 全零；**本轮最大且最可能空闲** | ✅ | ❌（差 154 MiB） | 联想自定义区，用途未证（可能放校准/序列号/区域配置） |
| `rawdump` | 134,217,728 (128 MiB) | 头 4 KB = `Raw_Dmp!` 超级块（在用） | 技术上可以，**但会破坏在用的 dump 卷** | ❌ | 高：Modem/内存 dump 依赖 |
| `logfs` | 8,388,608 (8 MiB) | 离线 dump 非零率 0.01%（有 ABL 日志） | ⚠️ 装 bootonly 后**只剩 1.48 MiB**（8 − 6.909），几乎无余量 | ❌ | ABL 日志区，不要动 |
| `modem_a` | 188,743,680 (180 MiB，**实余 140.91 MiB**) | 已是 **FAT16 / 4096 B 扇区**（`NON-HLOS.bin` BPB 实读：`BytsPerSec=4096, SecPerClus=4, TotSec32=46080`，与 180 MiB 分区完全吻合） | ✅ | ❌（只剩 140.91 MiB） | **GPT attr bit60 = 只读**；且在 `abl-cmd-surface` 的 readonly 列表里；破坏 modem 固件卷 |
| `bluetooth_a` | 1,048,576 (1 MiB) | **BPB 与实物不一致**：BPB 说 `BytsPerSec=4096, TotSec32=16384`（=64 MiB），实物只有 1 MiB（`02_part_dump.txt` 实测 1,048,576） | ❌ 太小 | ❌ | **高危**：FAT 驱动按 BPB 会读到分区外（落进 `abl_a`），直接排除 |
| `metadata` | 67,108,864 (64 MiB) | Android metadata（快照/OTA 状态） | ✅ 空间够 | ❌ | 极高：动它 Android OTA/开机校验崩 |
| A 槽 `boot_a`/`vendor_boot_a`/`recovery_a`/`dtbo_a`/`init_boot_a` | 96/96/100/24/8 MiB | Android 引导 | 装得下 but **禁止** | ❌ | 一票否决（任务约束：A 槽必须可启动） |

结论：**能零 GPT 改动的候选池 = logdump / splash / lenovocust（+ modem_a 余量，但只读+风险高）**，且**都装不下 454 MiB**。

## 候选 D：外置 U 盘（XHCI + USB host）
| 项 | 结论 |
|---|---|
| 可行性 | **驱动栈齐全，但供电未证**（本机 top1 技术债）|
| 证据 | 【文件分析】`modules.txt:62-70` 有 `XhciPciEmulation / XhciDxe / UsbBusDxe / UsbKbDxe / UsbMassStorageDxe / UsbMsdDxe / UsbDeviceDxe / UsbConfigDxe`，`modules.txt:57` 有 `UsbPwrCtrlDxe`，`modules.txt:58` 还有我们自研的 `Tb331fcOtgDxe`；`Fat` 在同一 FV。⇒ 只要有 VBUS，U 盘的 FAT32 会被挂上并被 BDS 当 `USB Media` 引导。 |
| 未证 | 【未证】VBUS 5V / fsa4480 数据通路 —— `win-boot-plan\REPORT.md:29` 明确写着「top1 = UEFI 里的 USB host 供电链路：`TopazOtgDxe` 的 sc89601d 版 + fsa4480 数据通路切换」，且 v14 探针没有实机确认。 |
| 要动什么 | **不动设备任何存储**（只改 U 盘） |
| 能否回滚 | 天然可逆：拔盘即回 |
| 失败症状 | 插盘后 BDS 里没有 `USB Media` 项；`UsbBusDxe` 报 `No Response`/`Time out`；或 U 盘枚举到但读 0 扇区 → `Device Error`。屏幕点不动（USB 键鼠同样依赖 VBUS） |
| 空间 | 512 MiB FAT32 可装 454.1 MiB 模板；4 GiB 以下 FAT32 还能放 `install.wim 3.46 GiB`（`win-build\REPORT.md:330`） |

## 候选 E：缩 userdata / 改 GPT（作为"唯一能装完整模板"的内部方案）
| 项 | 结论 |
|---|---|
| 可行性 | 技术可行，但**是唯一需要重写 GPT 的路** |
| 要动什么 | ① 先把 userdata 缩容（它是 f2fs 加密 `/data`，要先解密或接受丢数据）；② 改写 LUN0 的 primary+backup GPT（加 ESP 条目）；③ 重新 patch `last_usable`/`alt_lba`（`patch0.xml` 已有 `NUM_DISK_SECTORS-6` 的 8 条 patch 逻辑，可照抄） |
| 能否回滚 | **只有备份过 GPT + userdata 才可回滚**；`rom-workspace` 技能里已有"`fastboot flash partition` 一票否决"的教训，`abl-cmd-surface` 也把 `partition` 列进 24 项 critical 分区（fastboot 拒写，只能 9008） |
| 失败症状 | GPT CRC 错 → `PartitionDxe` 打 `Could not install erase block protocol for partition` / `Backup GPT CRC does not match` → 固件可能仍按备份表走，也可能什么都看不到；Android 侧 `by-name` 缺项 → 起不来 |
| 空间 | 需要 ≥ 480 MiB（FAT32 门槛）给 ESP；再加 MSR 16 MiB + Windows 本体（装完 ~20 GiB 起） |

---
# 第 3 批：Q2 4 KiB 逻辑扇区的影响

## 2.1 事实基线
【文件分析】`win-boot-plan\REPORT.md:46`（转引设备内核 bootlog）
```
[sda] 30169088 4096-byte logical blocks (124 GB/115 GiB)
[sdb] 2048 4096-byte logical blocks (8.00 MiB)
```
- UFS 控制器 `0x04804000`，IRQ `0x184`，DSDT 里 `UFS0` `_HID=QCOM24A5`（`win-boot-plan:92`；并警告勿用 3477 B 净化版 DSDT）。
- LUN0 `30169088 × 4096 = 123,572,584,448 B = 115.09 GiB`，与 GPT dump 的 `last_usable=3252135 + userdata` 自洽（我算得 userdata ≈ 102.68 GiB）。
- 【文件分析】`partition.xml` 的 `parser_instructions` 里写着 `SECTOR_SIZE_IN_BYTES = 4096`；`rawprogram0.xml` 每行 `SECTOR_SIZE_IN_BYTES="4096"`，`PrimaryGPT` 占 `num_partition_sectors="6"`（= 24 KiB，与 `gpt_main0.bin` 24,576 B 完全一致）。⇒ **整个刷机/分区栈都是 4 KiB 扇区单位，不是 512 B**。

## 2.2 固件侧（Mu / EDK2）——**能正确工作，但有两条硬限制**
### (a) `Fat` 驱动显式只接受 4 种 BlockSize
【文件分析】从 `fd-dxe-audit\pe\038_961578fe-…bin`（EnhancedFatDxe，54,272 B）里抽出的**唯一一条** BlockSize 相关错误串：
```
%a invalid BlockIo BlockSize %u for FAT filesystem on MediaId %u. Must be 512B, 1KB, 2KB, or 4KB
```
⇒ **4096 在允许列表里**。反过来说：任何非 512/1024/2048/4096 的 BlockIo 都会被这个驱动直接拒掉。本机 UFS 是 4096，**正好通过**。

### (b) BPB 可以声明 `BytsPerSec = 4096`，但**必须与真实 BlockIo 一致**
今天我实测了本机两个 FAT 卷的 BPB（`TB331FC\刷机包\TB331FC_ZUI_16.0.544\image\` 里的原厂镜像）：
```
NON-HLOS.bin (modem_a, 180 MiB 分区)
  0x00: EB 3C 90 4D 53 44 4F 53 35 2E 30   ("MSDOS5.0")
  BytsPerSec(0x0B)=4096  SecPerClus(0x0D)=4  RsvdSecCnt(0x0E)=1  NumFATs(0x10)=2
  RootEntCnt(0x11)=512   TotSec16(0x13)=0    FatSz16(0x16)=6
  TotSec32(0x20)=46080 → 46080×4096 = 188,743,680 B = 180.00 MiB  ✅ 与 GPT 完全吻合
  FAT 表实读：11515 个簇（16384 B/簇），已用 2297，**空闲 9018 簇 = 140.91 MiB**

BTFM.bin (bluetooth_a, 声称 64 MiB, 实物 1 MiB)
  BytsPerSec=4096  SecPerClus=4  TotSec32=16384 → 64 MiB（**与实物 1,048,576 B 矛盾**）
  按实物重算：数据区起点 45,056 B，只有 **61 个簇**能落进分区 → FAT12 域
```
⇒ 结论有两层：
1. **"FAT 卷在 4K UFS 上能不能被认出来"——原厂自己已经回答了：能。** modem_a 就是一个 4 KiB 扇区的 FAT16，出厂即如此，Android 侧挂 `/vendor/firmware_mnt`，固件侧同款 Fat 驱动。（这是**最强的正面证据**，比任何文档推测都硬。）
2. **但"卷大小"与"BPB 声明"必须自洽**，否则 Fat 驱动会按 BPB 去读分区之外。`bluetooth_a` 就是反例：BPB 自称 64 MiB、实物 1 MiB，多出来的 63 MiB 落在 `abl_a` 上。**这个分区绝对不能当 ESP 候选**。

### (c) 4 KiB 扇区带来的 FAT 类型门槛（本次实算，可直接用于选址）
以 **1 个逻辑扇区 = 1 个簇**（4 KiB/簇，最省 FAT 表的配置）：
| 簇数 | 卷大小上界 | FAT 类型 |
|---|---|---|
| ≤ 4084 | ≤ 15.95 MiB | FAT12 |
| 4085 – 65524 | 15.96 – 255.95 MiB | FAT16 |
| ≥ 65525 | ≥ **255.96 MiB** | FAT32 |
与本机候选对照：
```
lenovocust 300 MiB  -> 76800 簇 -> FAT32 ✅
modem_a    180 MiB  -> 46080 簇 -> FAT16
rawdump    128 MiB  -> 32768 簇 -> FAT16
logdump     64 MiB  -> 16384 簇 -> FAT16
splash   32.64 MiB  ->  8356 簇 -> FAT16
metadata   64 MiB   -> 16384 簇 -> FAT16
bluetooth_a  1 MiB  ->   256 簇 -> FAT12  ← BPB 却写 FAT16
```
【推断】`esp-template\README-M3.txt` 要求 `FAT32 >= 480 MiB`，因为模板里有 **`boot.wim` 469 MB 单文件**；FAT16 的单文件上限是 4 GiB（不受 4K 扇区影响），所以**即使是 FAT16 的 64 MiB 卷也放不下 469 MB 的 wim**（是容量不够，不是格式不够）。
⇒ **bootonly（6.909 MiB）可以放进 64 MiB FAT16 卷**（logdump/splash），不用 FAT32。

## 2.3 Windows 侧——`storufs` 认 4K，FAT 挂载无 4K 门槛
【文件分析】
- `C:\Windows\INF\storufs.inf` 本机实读：`%ACPI\QCOM24A5.DeviceDesc%=UfsQualcomm8996Install, ACPI\QCOM24A5`，`ExcludeFromSelect=ACPI\QCOM24A5`；`C:\Windows\System32\drivers\storufs.sys` 存在。ISO `boot.wim` 里同一对文件也在（`win-boot-plan:96`，`win-build\REPORT.md` §）。
- `C:\Windows\System32\drivers\fastfat.sys` 443,904 B，其字符串里有 `bytesPerSector`（用于 `FsRtlGetSectorSizeInformation`）——【推断】FAT 栈按"扇区大小"工作，4K 扇区属于 Windows 早已支持的 4Kn 情形（WinPE 的 `format`/`diskpart` 可建 4K 卷）。
- **但**：`storufs` 从未在本机跑过（无 Windows 环境），`boot.wim` 也从未在真机引导过（`win-build\REPORT.md:326`：「ISO 从未在真机引导过」）⇒ 这一层整体标 **【未证】**。

## 2.4 一句话回答 Q2
> **固件侧：能认。原厂 `modem_a` 就是 4096 B 扇区的 FAT16 实证据；我们这版 Mu 的 EnhancedFatDxe 明确把 4KB 列进允许值。Windows 侧：`storufs` 的 HID 匹配已实锤，4Kn 是 Windows 支持范围，但两者都没在真机上跑过 → 【未证】。**
> **真正的坑不在 4 KiB 本身，而在 FAT 类型门槛（≥256 MiB 才 FAT32）和"BPB 必须与分区等大"（`bluetooth_a` 是反例）。**

## 2.5 未能证实的部分（诚实标注）
1. `fd-dxe-audit` 里的 Fat 模块来自**我们自编的 Mu FD**（`parse_log.txt:1` → `w1-v13\out\payload-v13-DEBUG.fd`），**不是原厂 xbl 里的 Fat**。原厂 xbl 的 Fat 我没抽出来对比（`bds-chainload\dxe_fv.bin` 是原厂 DXE，但我没单独比两个 Fat 模块）。→ 若要用原厂链，建议补一次 `bds-chainload\dxe_fv.bin` 里 Fat 模块的串比对。
2. 没验证 `UFSDxe` 报告的 `Media->BlockSize` 到底是 4096 还是 512（`str_ufsdxe.txt` 里**没有** BlockSize 相关串，只有 `Geometry desc` / `Read: NumHalfSectors`）。→ **这是最该上机确认的一条**：若 UFSDxe 报 512，则所有 FAT 卷都要按 512 B 建。
3. `PartitionDxe` 的 GPT 解析在 4096 B 扇区下是否按"LogicalBlockSize"读 LBA —— EDK2 的 `PartitionDxe` 用 `BlockIo->Media->BlockSize`，理论上自洽，但没实机验证。

---
## 2.6 `bluetooth_a` 的 BPB 有两重不一致（所以"排除"是硬结论，不是保守）
我把 `BTFM.bin`（1,028,096 B）的 BPB 完整算了一遍：
```
BytsPerSec=4096  SecPerClus=4  RsvdSecCnt=1  NumFATs=2  RootEntCnt=512
TotSec16=0       FatSz16=3     TotSec32=16384
```
两重不一致：
1. **总量不一致**：`TotSec32=16384 × 4096 = 67,108,864 B = 64 MiB`，而分区 / 镜像实物只有 **1,048,576 B（1 MiB）**，且 `02_part_dump.txt` 实测 `/dev/block/sde5` 就是 1,048,576 B。⇒ **多出来的 63 MiB 落在 `abl_a`（LUN4 lba 56838 起）**。
2. **格式与 FAT 表尺寸自相矛盾**：按 `TotSec32=16384` 算，簇数 ≈ 16373（> 4085）⇒ 必须 FAT16 ⇒ FAT 表至少需要 `ceil((16373+2)×2 / 4096) = 8` 个扇区；但 `FatSz16=3`（只有 3 个扇区 = 12,288 B）。⇒ **按 BPB 声明根本装不下 FAT16 表的 8 个扇区**。
3. 按实物 1 MiB 重算：数据区起点 `(1 + 2×3 + 4)×4096 = 45,056 B`，能落进分区的簇只有 **61 个** ⇒ 本该是 **FAT12**（我实读 FAT12 表：free=4 / used=57，与"几乎写满"一致）。
⇒ **这个卷无论按 BPB 还是按实物，都既不是合法的 1 MiB 卷，也不匹配它的分区大小。** 放进 ESP 候选池会让 Fat 驱动读过界。**排除是硬结论。**

---
# 第 4 批：Q3 BDS 加载前提 —— **会，但走的是另一条链，不是 DefaultBDSBootApp**

## 3.0 先分清两个"BDS"（这是本问最容易混淆的地方）
| | 原厂 XBL 里的 BDS | 我们自己那版 Mu FD 里的 BDS |
|---|---|---|
| 载体 | `xbl.img` ph16 段（`0x5FC00000`，2,229,248 B） | `w1-v13\out\payload-v13-DEBUG.fd`（3,145,728 B），被 `fd-dxe-audit\parse_log.txt:1` 记录为审计对象 |
| 模块名 | `QcomBds`（`5a50aa81-cae...`，110,592 B） | `BdsDxe`（`6d33944a-ec75-4855-a54d-809c75241f6c`，386,048 B，`modules.txt:75`）|
| 来源 | Qualcomm 私有 | EDK2 `MdeModulePkg/Universal/BdsDxe` + MS `PcBdsPkg`（源码就在 `fd-dxe-audit\src\`）|
| `DefaultBDSBootApp="LinuxLoader"` 这条配置 | **就是它读的**（`qcombds.asm` `0x107dc`）| 与它无关，Mu 的 BDS 不读 `uefiplat.cfg` |
| 找 `\EFI\BOOT\BOOTAA64.EFI` | **有活代码**，但调用链可疑（见 3.2）| **有，且能从源码完整追通**（见 3.1）|

> 任务背景写的是"TB331FC 走 UEFI → Windows ARM64 路线"，而这条路线用的是 **Mu 自编 FD**（刷 boot 分区，不碰 xbl）。所以**能否自动找到 `\EFI\BOOT\BOOTAA64.EFI` 要以 Mu 的 BdsDxe 为准**；原厂 QcomBds 只在"想借原厂固件链载"时才相关。

## 3.1 Mu BdsDxe：**会自动找，但入口是"Internal Storage"这个引导项**
【文件分析，源码级】逐条追通（`fd-dxe-audit\src\`）：

1. `SiliciumPkg.dsc.inc:475` 编入 `MdeModulePkg/Universal/BdsDxe/BdsDxe.inf`；`:479` 编入 `PcBdsPkg\MsBootPolicy\MsBootPolicy.inf`（**这是一个独立 EFI APPLICATION**，`modules.txt:92` 印证：`sub=10`=EFI_APPLICATION）。
2. `BdsEntry.c:927` → `PlatformBootManagerBeforeConsole()`。
3. `bmlib\BootManagerLib\BootManager.c:48` → `MsBootOptionsLibRegisterDefaultBootOptions()`。
4. `PcBdsPkg\Library\MsBootOptionsLib\MsBootOptionsLib.c:484-487` 注册 **4 个 FV 引导项**：
   ```
   "Internal Storage"  FvFile=gMsBootPolicyFileGuid  OptionalData="SDD"
   "USB Storage"       FvFile=gMsBootPolicyFileGuid  OptionalData="USB"
   "PXE Network"       FvFile=gMsBootPolicyFileGuid  OptionalData="PXE"
   "Internal UEFI Shell 2.0"  FvFile=PcdShellFile     （本 FD 没编 Shell → 该项创建失败后被删除，`MsBootOptionsLib.c:446-463`）
   ```
5. BDS 主循环 `BdsEntry.c:1135-1146` → 按 `BootOrder` 逐项 `EfiBootManagerBoot`。`Internal Storage` 是**首次空变量时**的第 0 项；若变量里已有别的 `Boot####`，它会因 `Position=(UINTN)-1` 被 clamp 到末尾（详见附录 F1）。
6. 该引导项跑起来 = **MsBootPolicy app**，`PcBdsPkg\MsBootPolicy\MsBootPolicy.c:636` 先 `EfiBootManagerConnectAll()`，然后 `:622` 因为参数首字母是 `'S'` → `mSddBootSequence = { MsBootHDD }`（`:28-31`）。
7. `MsBootHDD` 分支（`:667-673`）→ `SelectAndBootDevice(&gEfiSimpleFileSystemProtocolGuid, FilterNoUSB)`。
8. `SelectAndBootDevice`（`:315-404`）：枚举所有 SimpleFileSystem 句柄 → `FilterNoUSB`（`:94-99`，**只排除 USB，UFS 的每个 FAT 分区都通过**）→ `SortHandles` 排序 → 逐个 `EfiBootManagerBoot(&BootOption)`，其中 `BootOption.FilePath = DevicePathFromHandle(handle)`，**只到分区节点，不含文件名**。
9. `EfiBootManagerBoot`（`bmlib\BmBoot.c:2052`）→ `BmGetNextLoadOptionBuffer`（`bmLoadOption.c:1399`）→ `BmGetNextLoadOptionDevicePath`（`bmBoot.c:1745`）：`IsDevicePathEnd(Node)` 为真 → **`BmExpandMediaDevicePath`** → `bmBoot.c:1133`：**`FileDevicePath(Handle, EFI_REMOVABLE_MEDIA_FILE_NAME)`**。
10. `EFI_REMOVABLE_MEDIA_FILE_NAME` 在本架构下 = `\EFI\BOOT\BOOTAA64.EFI`。**硬证据**：`pe\075_6d33944a-…bin` 里 UTF-16 串 `\EFI\BOOT\BOOTAA64.EFI` 在偏移 **`0x591c0`**（=364,992），紧跟 `BOOTAA64.EFI`（`0x59214`）；同模块**没有** `BOOTX64.EFI`（我逐字节搜过，返回 -1）。
11. 文件存在与否的判据在 `bmLoadOption.c:1411-1428`：`GetFileBufferByFilePath` + `BmIsLoadOptionPeHeaderValid`，失败就 `FileBuffer=NULL` 并继续下一个卷（`BmExpandMediaDevicePath`：`FullPath!=NULL` 时返回 NULL → 循环退出）。⇒ **它会挨个卷试，不是只试第一个。**

**⇒ 结论：不需要改 BDS。** 只要把 `\EFI\BOOT\BOOTAA64.EFI`（AArch64 PE32+，`Subsystem=10`）放进 **任何一个非 USB 的 FAT 卷**，Mu 的 BDS 就会在 `Internal Storage` 这项里枚举到它并启动。

**注意两个"不"**：
- **不是** EDK2 的 PlatformRecovery 兜底：`dsc:97` 明确 `PcdPlatformRecoverySupport|FALSE`；`BdsEntry.c:1160-1167` 那段"platform recovery 关掉后仍走平台默认文件路径"的代码被 `MU_CHANGE TCBZ2523 // Bds should NEVER boot anything the platform has not specified.` **整段注释掉了**。所以纯 EDK2 语义下的 `\EFI\BOOT\BOOTAA64.EFI` 自动回落**在本 FD 里不存在**，能用的只有上面那条 MsBootPolicy 链。
- **不是** `DefaultBDSBootApp`：那是原厂 QcomBds 的机制，Mu 完全不读 `uefiplat.cfg`。

**必须满足的前提（缺一不可）**：
| # | 前提 | 状态 |
|---|---|---|
| P1 | `MsBootPolicy` app 在 FD 里 | ✅ `modules.txt:92` |
| P2 | `MsBootOptionsLibRegisterDefaultBootOptions` 被调用 | ✅ 源码 `BootManager.c:48` |
| P3 | UEFI 变量可写（要写 `BootOrder`/`Boot####`） | 【未证】原厂是 `AllowNonPersistentVarsInRetail=0x1`（可退化 volatile）；Mu 用 `VariableRuntimeDxe`（`modules.txt:16`），后端是 `uefivarstore` 分区，**能不能在这个 512 KiB 私有格式分区上写，只能上机看** |
| P4 | UFS 的 GPT 分区被 `PartitionDxe` 建成 `SimpleFileSystem` 句柄 | 【未证】`UFSDxe` 报的 BlockSize 是 512 还是 4096 未实测（Q2.5） |
| P5 | 该卷上的 FAT 能被 `Fat` 驱动挂上 | ✅ 4K 在允许列表（Q2），原厂 modem_a 实证 |

## 3.2 原厂 QcomBds：有扫描函数，但**不能承诺**
【文件分析】`bds-chainload\qcombds.asm` + `REPORT.md:149-168`
- `\EFI\BOOT\BOOTAA64.EFI` 的 UTF-16 字面量在 `0x16c94` / `0x17490`；
- 扫描函数 `0xd21c`（打开该文件后校验 `Machine==0xAA64`、`Subsystem==0x0A`）；`0xd21c` 被 `0x1728`、`0x17bc`、`0xdfe8`、`0xf514` 调用；
- 但**"枚举卷→建引导项"的那个函数体在 `0x1988`**（我这次重新定位：`0x1988` 是函数入口，`0x19a0` 只是它栈帧里的第 6 条 `stp`，之前的报告把它当成函数入口了）。它的**唯一调用者**是 `0x1c5c`（`asm:811` → `1c90: bl 0x1988`），而 `0x1c5c` 的调用者是 `0x1f7c` 和 `0x203c`；其中 `0x1f7c` 那条路径最后是 `0x1f90-0x1fa8`：打印 + `b 0x1fa8`（**自己跳自己 = 死循环**），旁边常量 `0x33d`/`0x228` 是典型的断言行号。
- ⇒ **【未证】无法离线断定这条扫描在正常启动流程里一定被执行**；它更像是"找不到 FV 时的兜底/断言路径"。原报告（`bds-chainload\REPORT.md:147-168`、`:336`）把它标为"活代码"是偏乐观的读法，我这里给出更保守的判断。

**若要借原厂 QcomBds 链载，需要改什么**：只能改 `abl` 分区（`DefaultBDSBootApp` → `LaunchAppFromGuidedFv` 的 FvName GUID `046fae99-…` 常量硬编在固件里）——而 `abl_a` 在 `abl-cmd-surface\REPORT.md:305` 的 24 项 critical 表里，fastboot **拒刷**，只能 9008；且改坏即失去 Android 启动链。**⇒ 不推荐，也没必要**（Mu 那条已经通了）。

## 3.3 Q3 一句话
> **Mu 的 BdsDxe 会自动找 `\EFI\BOOT\BOOTAA64.EFI`（已从源码逐行追通 + PE 里 `0x591c0` 的 UTF-16 常量复核），不需要改 BDS、不需要改 `uefiplat.cfg`、不需要动 `abl`。唯一前提是"UEFI 变量能写"和"UFS 分区能变成 SimpleFileSystem 句柄"这两条只能上机验的事。原厂 QcomBds 那条虽然也有扫描代码，但调用链可疑，不应作为方案基础。**

---
# 第 5 批：Q4 最小可行落地

## 4.1 两级方案对比
| | 方案 S（bootonly，6.909 MiB） | 方案 L（完整模板，454.121 MiB） |
|---|---|---|
| 内容 | `\EFI\BOOT\BOOTAA64.EFI`(1,789,800) + `\EFI\Microsoft\Boot\{bootmgfw.efi,BCD,fonts,resources}` + `\boot\boot.sdi`(3,170,304)。**`\sources\` 故意为空** | 同 S + `\sources\boot.wim`(468,933,976) |
| 实测字节 | **7,245,029 B = 6.909 MiB**（13 文件） | **476,179,892 B = 454.121 MiB**（14 文件） |
| 能证明什么 | `BOOTAA64.EFI` 被固件 LoadImage、PE 校验过、BCD 解析过、`boot.sdi` 找到 —— 然后 `winload`/Boot Manager 报 **`0xc000000f`**（找不到 `\sources\boot.wim`） | 一路到 Windows Setup 语言页；`Shift+F10` 出 cmd |
| **不能**证明什么 | Setup、存储、输入、`storufs`、4K 路径 —— **负向报错本身不算证据**（`win-next-boot-assets\REPORT.md:51` 已写死这条纪律） | `storufs` 是否绑上 UFS（要看 Setup 里 `diskpart → list disk` 有没有 Disk 0） |
| 放哪（零 GPT 改动） | `logdump`(64 MiB FAT16) / `splash`(32.64 MiB FAT16) / `lenovocust`(300 MiB FAT32) 三选一 | **没有**（最大候选 300 MiB < 454 MiB） |
| 放哪（要改 GPT） | userdata 缩容后新建 480 MiB ESP | 同左（≥512 MiB 更稳） |
| 放哪（外置） | 任意 FAT16 U 盘 | 512 MiB FAT32 U 盘（`install.wim` 3.46 GiB 也放得下，`win-build\REPORT.md:330`） |
| 风险 | 低（一个目录；删掉即回滚） | 中（占 454 MiB；仍可删） |

## 4.2 推荐：**先 S 后 L，且 S 用 `logdump`**
理由：
1. **S 是唯一能在"不碰 GPT、不碰 super、不碰 A 槽"的前提下立刻做的实验**，成本 6.9 MiB + 一次重格式化 64 MiB 分区。
2. S 的**唯一判据**是屏幕上出现 `0xc000000f` / Boot Manager 的"找不到 WIM"报错，或 BDS 里出现名为该卷的引导项 —— 这直接回答了"BOOTAA64 + BCD + boot.sdi 这条链通不通"，也就是**UEFI 侧最核心的未知**。
3. S 失败时不需要 454 MiB 的搬运代价就能知道卡在哪一层。
4. `logdump` 优先于 `splash`：splash 可能在 `DisplayDxe` 开机图阶段被读（会覆盖我们的文件），logdump 是**被动 dump 目标**，不主动读。`lenovocust` 虽然最大且头 4 KB 全零，但**用途完全未证**（联想自定义区，可能装校准/区域/序列号），风险高于 logdump。

⚠️ **必须先做的两件事（都不在本次授权内）**：
- 把 `logdump` 现有内容读出备份（离线 dump 显示 64 MiB **全零**，`work\woa\logdump.bin` 非零率 0.00%，该文件 `LastWriteTime = 2026-11-24 00:03:28` —— 【文件分析】但那是三天前的取证，**上机前应重新 dd 一次确认**）。
- 确认"格式化 logdump 不破坏 Android 启动"：`abl-cmd-surface` 的 24 项 critical 表里**没有 logdump**，`vbmeta` 描述符也不覆盖它（`bds-chainload\REPORT.md:202`）⇒ 【推断】可安全重格式化。

## 4.3 最小可行步骤（全部**未执行**，需 lead 授权）
```
0. 备份：adb shell su -c 'dd if=/dev/block/by-name/logdump of=/data/local/tmp/logdump.bak bs=1M' → pull
1. 造 FAT 卷：把 logdump 格式化成 FAT16 / 4096 B 逻辑扇区 / 4 KiB 簇
   （不要用 bluetooth_a —— 它 BPB 与实物不符，见 Q2）
2. 灌入 bootonly：把 esp-template-bootonly\ 整棵树拷到卷根（EFI\BOOT\BOOTAA64.EFI、EFI\Microsoft\Boot\*、boot\boot.sdi）
3. 回读校验：dd 读回前 512 B 看 BPB（BytsPerSec 必须 = 4096），再读 FAT 目录确认路径
4. 重启 → 观察三件事：① BDS 里是否多出一项 ② 是否出 Boot Manager ③ 是否报 0xc000000f
5. 回滚：dd 把 step0 的备份写回 logdump（或直接 fastboot erase logdump —— 它不在 critical 表）
```
**预期结果（判读表）**：
| 现象 | 含义 |
|---|---|
| BDS 多出一项、点进去进 Boot Manager 后报 `0xc000000f` | ✅ **UEFI 引导链全通**，只差 WIM |
| BDS 没有任何变化 | ① UEFI 变量写不进（P3 挂）② 分区没变成 SFS（P4 挂）③ FAT 没挂上（P5 挂）—— 三者要靠 `map -r`/串口区分 |
| 黑屏/卡 logo | BOOTAA64 被 LoadImage 但 `StartImage` 崩（多半是 GOP/显示问题，不是存储） |
| 出现 `.EFI` 名字但一闪而过 | PE 校验通过、BCD 读失败（BCD 的 `[boot]` 语义依赖"bootmgfw 所在卷"，见下） |

**BCD 的一个硬约束**（【文件分析】`win-build\REPORT.md:229`）：`[boot]` = bootmgfw 自己所在分区，所以 `\sources\boot.wim` 与 `\boot\boot.sdi` **必须在同一个卷上**。我实读了模板 BCD（`esp-template\EFI\Microsoft\Boot\BCD`，16,384 B）：
```
UTF-16 串位置：  \boot\boot.sdi   @ 0x2604 (9732)
                 \sources\boot.wim @ 0x2738 (10040) 与 @ 0x2B48 (11080)
ASCII 串：无（BCD 是纯 UTF-16 存储）
```
⇒ BCD 里**没有**写死卷 GUID，只有相对路径，所以"整棵树拷到任意 FAT 卷根"就能用，**不需要 `bcdedit` 改** —— 这一点已用文件内容核实，不是推测。

## 4.4 什么时候必须上 L（454 MiB）
- 只有当 S 通过、且下一步要**看 Setup 认不认 UFS** 时才需要 L。
- L 的落地位置**必须**是：① 外置 512 MiB FAT32 U 盘，或 ② 缩 userdata 后的新 ESP。**二者都要么依赖未证的 OTG VBUS，要么要动 GPT。**
- 【文件分析】L 里的 `boot.wim` 已 `wimlib-imagex info` 实读：`Image Count: 2, Boot Index: 2, Compression: LZX, Size: 468,927,880`，index1="Microsoft Windows PE"，index2="Microsoft Windows Setup"，ARM64 22621.1。**WIM 本身没问题**；`storufs.inf/sys` 在 index 2 里（`win-boot-plan:96`）。

---
# 第 6 批：Q6 不动 Android 的报价

## 6.1 严格约束下的剩余路线
约束：**A 槽（`boot_a`/`init_boot_a`/`vendor_boot_a`/`recovery_a`/`dtbo_a`/`vbmeta_a`…）完全不动；`super` 布局不动（不建/不删逻辑分区、不写 metadata）。**
⇒ 排除：super 内建 ESP（Q1-B）、缩 userdata 改 GPT（Q1-E，会动 GPT 但不动 A 槽，严格说 GPT 也"动了"）、写 boot 分区。
⇒ **剩下只有一条：把 `\EFI\BOOT\BOOTAA64.EFI` 放进"某个既有的、非启动关键路径的物理分区"，而该分区必须能重格式化成 FAT。**

可行子集（按风险从低到高）：
| 排序 | 分区 | 容量 | 能装 | 代价 |
|---|---|---|---|---|
| ① | `logdump` | 64 MiB | bootonly ✅ / 完整模板 ❌ | 占用固件 dump 落点（dump 时可能被覆盖，需重刷）；离线样本全零但需上机复验 |
| ② | `splash` | 32.64 MiB | bootonly ✅ / 完整 ❌ | 开机图资源位；被 `DisplayDxe` 读的概率高于 logdump |
| ③ | `lenovocust` | 300 MiB | bootonly ✅ / 完整 ❌（差 154 MiB） | **用途完全未证**；若是校准/区域配置，格式化会丢 |
| ④ | `modem_a` 的余量（140.91 MiB 空闲，已是 FAT16/4K） | 140.91 MiB 可用 | bootonly ✅ / 完整 ❌ | **代价最大**：`modem_a` 是 modem 固件卷（`readonly` bit60、Android 挂 `/vendor/firmware_mnt`）；写文件=改 modem 固件卷；虽然 **141 MB 空闲**且 `vbmeta` 不覆盖它（`bds-chainload:202`），但任何 modem 侧按名取文件的行为都可能受影响 |
| ⑤ | 外置 U 盘 | 任意 | **完整模板 ✅** | 依赖 `Tb331fcOtgDxe` VBUS + fsa4480 —— **未证**（`win-boot-plan:29` top1 技术债） |

## 6.2 代价清单（诚实版）
1. **装不成 Windows，只能验"能不能引导"**。Windows Setup 一旦要写盘，就必须自己建 ESP（GPT 类型 `C12A7328`）+ MSR + Windows 分区 ⇒ **必然改 GPT**。所以"不动 GPT"这条约束**上限就是引导验证**，不可能走到装完。
2. **完整模板（454 MiB）在内部无处可放**：最大的安全候选 300 MiB（lenovocust）也差 154 MiB；唯一内部可行需要动 GPT（缩 userdata）。⇒ 想看 Setup，只能靠 U 盘。
3. **U 盘路线依赖未证的 OTG**：`modules.txt:62-70` 驱动栈齐、`:57` `UsbPwrCtrlDxe` 在、`:58` 自研 `Tb331fcOtgDxe` 在，但 `win-boot-plan:29` 明确 VBUS/fsa4480 未实机确认。**若 OTG 不通，本约束下这条路直接死**。
4. **每次实验都要重刷那个分区**：`logdump`/`splash` 被固件用过之后，我们的文件可能被覆盖，下次开机前要重新灌。
5. **`userdata` 始终是"看得见但用不了"**：它是 f2fs + FBE 加密的 `/data`，FAT 驱动解析必然失败；Windows Setup 也不会把它当候选（除非格式化 = 丢数据）。
6. **`4 KiB` 扇区的最后一道未证**：`UFSDxe` 报给 `BlockIo` 的 `Media->BlockSize` 到底是 4096 还是 512（`str_ufsdxe.txt` 里**没有** BlockSize 串）—— 这直接决定"我们该按 512 还是 4096 建 FAT 卷"。**上机第一件事就该确认它。**

## 6.3 Q6 一句话
> **严格"不动 A 槽 + 不改 super"时，唯一的内部路线是"把 `logdump`（首选，64 MiB）或 `splash`（32.64 MiB）重格式化成 FAT16/4K 卷，灌 6.9 MiB 的 bootonly"；代价是只能验到"UEFI 能起 bootmgfw"，永远到不了 Windows Setup，且每次开机可能被固件覆盖需重灌。想看 Setup 则只能插 U 盘（完整 454 MiB），而 U 盘依赖尚未实机验证的 OTG 5V。**

---
# 附录 A 候选对比表（一张表看完）

| # | 候选 | 能装 6.9 MiB | 能装 454 MiB | 要动什么 | 回滚 | 失败症状 | 结论 |
|---|---|---|---|---|---|---|---|
| A | userdata 里的文件 | ✗ | ✗ | 需格式化（丢数据）或改 GPT | 格式化不可逆 | Fat 读 BPB 失败 → `Volume Corrupt` | **不可行** |
| B | super 内建逻辑分区（fastbootd） | ✓(5.21 GiB 余) | ✓ | lpmake 重排 metadata + 物理落 extent（**仍不可见**，还要改 GPT） | 难（9008 刷 super.img） | Android 认不出 super → 卡 logo；UEFI 侧毫无变化 | **不可行** |
| C1 | logdump 64 MiB | ✓ | ✗ | 重格式化 FAT16/4K | ✓ 删目录 | 无变化 / `0xc000000f` | **★ 首选** |
| C2 | splash 32.64 MiB | ✓ | ✗ | 同上 | ✓ | 开机图可能覆盖 | 次选 |
| C3 | lenovocust 300 MiB | ✓ | ✗（差 154 MiB） | 同上 | ✓（但内容不明） | 同上 | 备选 |
| C4 | rawdump 128 MiB | ✓ | ✗ | 同上 | 需备份 | 破坏在用 `Raw_Dmp!` 卷 | ✗ 排除 |
| C5 | bluetooth_a 1 MiB | ✗ | ✗ | — | — | **BPB 自称 64 MiB → 读到 `abl_a`** | ✗✗ 高危排除 |
| C6 | modem_a 余 140.91 MiB | ✓ | ✗ | 改 modem 固件卷（已是 FAT16/4K） | 需原厂 `NON-HLOS.bin` | modem 侧取文件失败 | 谨慎 |
| D | 外置 U 盘 | ✓ | ✓ | 无（只改 U 盘） | ✓ 拔盘 | 无 `USB Media` 项 / 超时 | **完整模板唯一安全路**，但 OTG 未证 |
| E | 缩 userdata + 改 GPT | ✓ | ✓ | 缩 f2fs（需解密/丢数据）+ 改 primary/backup GPT + patch last_usable | 仅备份后可行 | GPT CRC 错 → 分区全丢 | 最高危 |

# 附录 B 一句话推荐
> **先用 `logdump`（64 MiB，零 GPT 改动、不在 critical 表、离线样本全零）做成 FAT16/4096 B 扇区卷，灌 6.909 MiB 的 `esp-template-bootonly`，验"BDS 能否找到 `\EFI\BOOT\BOOTAA64.EFI` 并起 bootmgfw、报 `0xc000000f`"（方案 S）；完整 454 MiB 模板只在"要验 Setup 认不认 UFS"时才需要，且当前只能走外置 U 盘（OTG 未证），内部无处可放。**

# 附录 C 证据标注约定
- 【文件分析】= 直读工作盘文件/二进制得出，可复算
- 【推断】= 文件 + 通用规范推导，未上机
- 【未证】= 无本地证据，需上机或联网

# 附录 D 我没有做的事 / 明确边界
1. **未连接任何设备**，未执行 adb / fastboot / dd / 9008（本任务禁止设备操作）。
2. **未修改任何既有文件**：只新建 `work\woa\win-storage-plan\REPORT.md`。`fd-dxe-audit`、`bds-chainload`、`win-build` 等目录都是**只读**引用。
3. **未格式化/未写入任何分区**，未生成任何 FAT 镜像，未跑 `mkfs.vfat`（本机也没有该工具：`mkfs.vfat`/`mformat`/`mkfs.fat` 均 NOT FOUND）。
4. **未实机验证**的 4 条：
   - `UFSDxe` 报告的 `Media->BlockSize` 是 4096 还是 512；
   - `PartitionDxe` 在 4096 B 逻辑扇区下能否把 UFS 的 GPT 分区建成 SimpleFileSystem 句柄；
   - Mu 的 `VariableRuntimeDxe` 能否在 `uefivarstore` 这个 Qualcomm 私有格式分区上持久写 `BootOrder`/`Boot####`；
   - `Tb331fcOtgDxe` 是否真的拉起 VBUS / fsa4480 是否切通。
5. **未做**的对比：原厂 `xbl.img` 里的 `Fat` 模块 vs 我们 Mu FD 里的 `Fat` 模块（我只读了后者，前者只在 `bds-chainload\dxe_fv.bin` 里确认存在，没抽出来比串）。
6. **`logdump.bin` 取证时间已核（本条已闭环）**：`work\woa\logdump.bin`（67,108,864 B）的 `LastWriteTime` = **2026-11-24 00:03:28**，即三天前从本机 dd 出来的，非零率 0.00%。同批还有 `logfs.bin`（8,388,608 B @ 2026-11-24 12:05，非零率 0.01%）与 `uefivarstore.bin`（524,288 B @ 2026-11-24 12:04，非零 1,010 B）。⇒ "logdump 现在是空的"有取证时间支撑；上机前仍建议再 dd 一次（中间可能被固件写过）。
7. **未做**的联网核实：Mu/edk2-msm 社区是否有"把 ESP 放在非 ESP 类型 GPT 分区"的先例（本次没检索，若需要另开一轮）。
---
# 附录 E 候选分区的"可写性"三方交叉核对（补强证据）

一个分区能不能被我们改，必须同时过三道关：**GPT attr、ABL critical 表、vbmeta 覆盖**。我把候选逐个核了：

| 分区 | GPT attr（`05_gpt.txt`） | 在 ABL 24 项 critical 表（`abl-cmd-surface:305`）? | 在 vbmeta 描述符（`bds-chainload:202`）? | 结论 |
|---|---|---|---|---|
| `logdump` | `0x0000000000000000`（**非只读**，`05_gpt.txt:109`） | ❌ 不在 | ❌ 不覆盖 | ✅ **可写** |
| `splash` | `0x0000000000000000`（非只读，`:103`） | ❌ 不在 | ❌ 不覆盖 | ✅ 可写（但可能被显示驱动读） |
| `lenovocust` | `0x0000000000000000`（非只读，`:12`） | ❌ 不在 | ❌ 不覆盖 | ✅ 可写（用途未证） |
| `rawdump` | `0x0000000000000000`（非只读，`:108`） | ❌ 不在 | ❌ 不覆盖 | ⚠️ 技术可写，但**在用**（`Raw_Dmp!` 超级块） |
| `modem_a` | `0x1000000000000000`（**bit60 只读**，`:54`） | ❌ 不在 | ❌ 不覆盖 | ⚠️ 可写但破坏 modem 固件卷 |
| `bluetooth_a` | `0x1000000000000000`（只读，`:55`） | ❌ 不在 | ❌ 不覆盖 | ❌ **排除**（BPB 与实物不符，见 Q2） |
| `metadata` | `0x0000000000000000`（非只读，`:18`） | 第二张表 `0xb20d8`（`misc/metadata/userdata`） | ❌ | ❌ 极高危（Android OTA 状态） |
| `boot_a`/`vendor_boot_a`/`recovery_a`/`dtbo_a`/`init_boot_a` | 各异 | `recovery_a` 只读；其余非只读 | ✅ **在 vbmeta 描述符里** | ❌ 一票否决 |

> 补充：`abl-cmd-surface\REPORT.md:313` 还记着一张"第二张表（`0xb20d8`，3 条）：`misc` / `metadata` / `userdata`"——用于另一类锁态判断。**`logdump`/`splash`/`lenovocust` 三张表都不在**，这是它们能成为候选的机制级理由。

**GPT attr bit60（read-only）实读清单**（`device-profile\10_stats.txt`，46 项）里有 `modem_a`、`bluetooth_a`、`oemowninfo`、`uefivarstore`、`recovery_a/b`、`vbmeta*` 等；**`logdump`、`splash`、`lenovocust`、`rawdump` 都不在其中**。【文件分析】
---
# 附录 F Q3 两处细节补强（已复核源码）

## F1 "Internal Storage" 一定排在 `BootOrder` 里，且 `Position=-1` 会被 clamp 到末尾
`MsBootOptionsLib.c:484-487` 调 `RegisterFvBootOption(..., Position=(UINTN)-1, ...)` →
`MsBootOptionsLib.c:435` `EfiBootManagerAddLoadOptionVariable(&NewOption, (UINTN)-1)` →
`bmLoadOption.c:353` **`Position = MIN (Position, OptionOrderSize / sizeof (UINT16));`**
⇒ `(UINTN)-1` 被 clamp 成"当前 `BootOrder` 长度"，即**追加到末尾**。

后果（重要）：**如果 `uefivarstore` 里原本存在别的 `Boot####`（比如指向 boot 分区/别的 EFI），"Internal Storage" 会排在它们后面**。首次空变量时它自然是第 0 项。⇒ 实测时若没反应，先看 `BootOrder` 里谁在前面。

【文件分析】`bmLoadOption.c:516-527` 还把重排后的 `BootOrder` 以 `EFI_VARIABLE_NON_VOLATILE` 写回，并 `ASSERT_EFI_ERROR` —— **变量写不进去时会 ASSERT 卡住**（release build 里 ASSERT 被编译掉时才静默继续）。这是 P3（变量可写）的机制级证据：**P3 挂了不是"没反应"，很可能是"卡在 ASSERT"**。

## F2 真正把 UFS 分区连上的是 MsBootPolicy 里的 `EfiBootManagerConnectAll()`
`BdsEntry.c` 里唯一的 `EfiBootManagerConnectAll()` 在 **`:509`**，条件 `ReconnectAll && LoadOptionType==Driver` —— **正常启动不会走到**。
真正那次全连接在 **`PcBdsPkg\MsBootPolicy\MsBootPolicy.c:636`**：`EfiBootManagerConnectAll (); // Connect All is required for this type of boot`，紧接着 `:638 CleanLoadOptions(LoadOptionTypeBoot)`。
⇒ BDS 自己不会主动 connect UFS 分区，**是 MsBootPolicy app 跑起来后才连**。这也解释了为什么"如果 `Internal Storage` 这条引导项没被创建/没被启动，就完全看不到任何文件卷"。
⇒ **P4（UFS 分区能否变成 SimpleFileSystem 句柄）的验证点就在这里**：MsBootPolicy 在 `:673` 走 `SelectAndBootDevice(SimpleFileSystem, FilterNoUSB)` 时枚举到的句柄数量，就是 UFS 侧到底有几个 FAT 卷的答案。若为 0，`STATUS` 会是 `EFI_NOT_FOUND`，然后 `:702` 不 break，`Index++` → `MsBootDone` → 函数返回 → 回到 BDS 主循环继续试下一项（`USB Storage` / `PXE Network`），最后 `PlatformBootManagerUnableToBoot`（`bmlib\BootManager.c:202`，显示 "No Operating System Found!" + 10 s 后 **关机**）。
⇒ **失败症状已可预测**：屏幕出 "No Operating System Found! Please make sure that an OS is Installed."，然后关机。**看到这句话 = 所有 FAT 卷都没被枚举到或被判不可启动**，不是"文件没放对"。
---
# 附录 G 原厂 QcomBds 那条链的进一步定位（比前一版更保守）

## G1 扫描/建引导项函数 `0x1988` 的调用位置
`bds-chainload\qcombds.asm` 里 `bl 0x1988` 只有 **1 处**（asm 行 811，地址 `0x1c90`），它属于函数 **`0x1c5c`**（`0x1c5c: sub sp,sp,#0x40` 起，`0x1cf4: ret` 止）。
`bl 0x1c5c` 有 **2 处**：
- `0x1f7c`（asm 行 998）—— 位于函数 `0x1cf8`（`0x1cf8: sub sp,sp,#0x60` 起）。
- `0x203c`（asm 行 1046）—— 位于函数 `0x1fc8`（USB 等待/轮询函数）。

## G2 `0x1cf8` 这条路径的终局：**ASSERT + CpuDeadLoop**
`0x1cf8` 函数体里我逐条读到：
```
1dd0  读 UEFI 变量（name@0x13608, GUID@0x19038）        ← 即前序报告说的 AttemptUSBFirst
1e30  cmp w10,#0x1 ；0x1e48 条件调用 0x1fc8             ← USB 优先等待
1e4c  读第二个变量（name@0x13640）                       ← 我实读该偏移为 BootNext（0x13664 才是 BootCurrent）
1e78  cmp x13,#0x2 ；1e80 b.ne 0x1fac                    ← 变量长度/类型校验
1f70  参数 (w0=1,w1=0,w2=0)
1f7c  bl 0x1c5c                                         ← 走 0x1988 枚举
1f80  参数 (w0=0,w1=0)
1f88  bl 0x1fc8
1f8c  bl 0xfdd0
1f90  打印 0x13000+0x73a / w1=0x33d / 0x13000+0x744
1fa8  b 0x1fa8                                          ← 自己跳自己 = CpuDeadLoop
```
**把三个操作数解出来**（我直接在这份 `mods\QcomBds.efi` 里按文件偏移取串，因为 `ImageBase=0`、VA==文件偏移）：
```
0x1373a = "QcomBds.c"                                    ← 断言用的 __FILE__
w1      = 0x33d = 829                                    ← 断言用的 __LINE__
0x13744 = "0"  (0x30 0x00)                               ← 表达式串（紧邻 0x13746 是 "gST->FirmwareVendor != ((void *) 0)"）
```
⇒ `0x1f90` 是标准 EDK2 `ASSERT` 的打印（`ASSERT %a +%d: %a`），`0x1fa8` 是 `CpuDeadLoop()`。**也就是说：这条把 `0x1988` 枚举出来的结果继续往下用的路径，终点是断言失败 + 死循环，而不是"成功建引导项并启动"。**

对照另一条：`0x203c` 在函数 `0x1fc8` 内部，调用完 `0x1c5c` 后 `cmp x0, #0x8000000000000015`（=0x15=21，带 0x8000… 高位 = 错误码形态），命中则 `b.eq 0x2080` —— 这是**"超时/没找到"的错误分支**，不是成功分支。

## G3 结论修正
- 前序报告 `bds-chainload\REPORT.md:147-168` 把"枚举→建引导项"判为"活代码"，**依据是反汇编到了那段指令**；但从**调用链**看，它只出现在 `AttemptUSBFirst`/USB 等待那条路径里，且终点是 ASSERT+死循环。
- **我这次的判断更保守**：不能承诺"原厂 BDS 会照 EDK2 规范自动枚举 FAT 卷并启动 `\EFI\BOOT\BOOTAA64.EFI`"。**原厂那条【未证】，Mu 那条已源码级追通（§3.1）。**

### 这也解释了前序报告 §6.3 的"实验设计"为何值得做
它建议"往 modem_a 丢 10 KB 探针 + 重启"验证 P5 —— 那次实验的**真实价值不是"验证会不会自动启动"，而是"验证到底走不走 `0x1988`"**。若重启后出现 "No Operating System Found" 而不是探针的输出，就说明 `0x1988` 根本没被执行到。

## G4 一个可直接用来判读的字符串（原厂侧）
`mods\QcomBds.efi` 里 `0x13770` 是 `"[QcomBds] Removable boot path\n"`，`0x13718` 是 `"[QcomBds] Failed to load FV !\n"`。⇒ 原厂 BDS 若真走到"可移除介质引导"分支，会打印 `Removable boot path`。**上机看到这句 = 走的是 removable 分支（不是我们关心的 Internal Storage 那类）；没看到 = 没走。**
## G5 两处断言已被我"按文件偏移取串"逐字解出（比前版更硬）
在 `mods\QcomBds.efi`（110,592 B，`ImageBase=0`、**VA == 文件偏移**）里直接按偏移读 ASCII：
| 偏移 | 内容 | 用途 |
|---|---|---|
| `0x13640` | UTF-16 `B\0o\0o\0t\0N\0e\0x\0t\0\0\0` | 变量名 **`BootNext`**（不是 `BootCurrent`；`BootCurrent` 在 `0x13664`）|
| `0x1373a` | `"QcomBds.c"` | 断言 `__FILE__` |
| `0x13744` | `"0"` | 断言表达式串（**`ASSERT (0)` = "不可达"断言**）|
| `0x13746` | `"gST->FirmwareVendor != ((void *) 0)"` | 另一条断言（在 `0x134c8` 那块是 `"!EFI_ERROR (Status)"`）|
| `0x135ac/0x135c0/0x135e0` | UTF-16 `USB Media` / `Removable Media` / `Non-removable Media` | 引导项描述串 |
| `0x1367c` | `"Could not find bootable ha…"` | 枚举失败时的错误打印（`0x1d98` → `DebugPrint`）|
| `0x1369c` | `"USB path found"` | USB 优先命中 |
| `0x13770` | `"[QcomBds] Removable boot path"` | 可移除介质分支 |

`0x1cf8` 函数体里的两条断言（我逐条读出的 `adrp+add` 目标）：
```
0x1db4: adrp x0,0x13000 / add #0x73a   → 0x1373a "QcomBds.c"
0x1db8: mov w1,#0x312                  → 786
0x1dbc: add x2,#0x4c8                  → 0x134c8 "!EFI_ERROR (Status)"
0x1fc0: bl 0x761c                      → ASSERT 打印
```
```
0x1f90: adrp x0,0x13000 / add #0x73a   → 0x1373a "QcomBds.c"
0x1f9c: mov w1,#0x33d                  → 829
0x1fa0: add x2,#0x744                  → 0x13744 "0"
0x1fa4: bl 0x761c                      → ASSERT 打印
0x1fa8: b 0x1fa8                       → CpuDeadLoop（自己跳自己）
```
⇒ **`QcomBds.c:829` 是一条 `ASSERT(0)`（不可达断言），后面紧跟死循环。** 这条路径就是 `0x1cf8` 的"走到底"分支：读 `AttemptUSBFirst` → 可能 `0x1fc8`（USB 等待）→ 读 `BootNext`（长度必须 2）→ 若 `BootNext` 存在就 `Boot%04X` 构造名字去起它（`0x13652` 有 `Boot%04X`）→ 起完/起不动 → `0x1c5c`（内含 `0x1988` 枚举）→ `0x1fc8` → `0xfdd0` → **`ASSERT(0)` + 死循环**。

**这意味着**：即使 `0x1988` 的枚举成功了，这条路径也不会拿结果去 `LoadImage`+`StartImage`——它按完枚举立刻断言"不可达"。⇒ 前序报告"活代码"的判断在**指令层面**没错（代码确实在），但在**行为层面**不能推出"会自动启动 `\EFI\BOOT\BOOTAA64.EFI`"。
