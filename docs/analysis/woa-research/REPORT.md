# TB331FC 走「自建 UEFI → 启动 Windows」的现成平台树调研

> 会话性质：**纯离线检索**。全程未接触 USB/设备，未运行 adb/fastboot/EDL。
> 取证方式：GitHub REST API（api.github.com 本机直连可用）+ `raw.githubusercontent` 经 pinned-DNS CONNECT 代理（`E:\rom\work\of-ci\tmp\dnsproxy.py`，`127.0.0.1:18080`）+ `learn.microsoft.com` 文档直读 + 本盘文件实读。
> 标注约定：**【事实】**＝我读到的原文/本盘字节；**【推断】**＝我的推理，未验证；**【未找到】**＝检索过但没找到，附关键词。
> 本文不重复论证「ABL 已把控制权交到我们手里」这一前提（lead 已证）。

---

## 0. 结论速览

| # | 结论 | 依据 | 强度 |
|---|---|---|---|
| **A** | **同 SoC（SM6225 / Divar）的现成 Mu 平台树确实存在，而且是主线上游，不是民间 fork** | 【事实】`Project-Silicium/Mu-Silicium` 的 `Silicon/Qualcomm/DivarPkg/DivarPkg.dsc.inc` 里 `SOC_TYPE` 明确切 `Snapdragon 680 / SM6225` 与 `685 / SM6225-AD`，`PcdAcpiDefaultOemRevision=0x6225`，GIC 0xF200000/0xF300000，`-march=armv8.2-a+crypto+rcpc` | 强（源码直读） |
| **B** | **同 SoC 有「Windows Boot ✅」的上游状态记录**（不是只有 Linux） | 【事实】上游 `Status.md`：`tapas`（Redmi Note 12 4G，SM6225）与 `spes`（Redmi Note 11，SM6225 家族）均 `Display ✅ / Internal Storage ✅ / Side Buttons ✅ / USB Host ✅ / Windows Boot ✅ / Linux Boot ✅`（`USB Device ❌ / Mass Storage ❌`） | 强 |
| **C** | **我们「编不了」不是缺上游，是本机树被裁成了两段**：Windows 侧 `E:\rom\work\woa\tb331fc\uefi-tb128fu\` 只有 `Platforms\`(18 文件) + `Resources\`(2 文件)；缺 `Silicon/`、`Mu_Basecore/`、`Common/Mu`、`Binaries/`、`BaseTools` | 【事实】本盘枚举；【事实】`build-v5\build.log` 显示 **2026-11-23 23:43 在 WSL `/root/woa/uefi-tb128fu/` 里 DEBUG+RELEASE 双双构建成功（0048 Images Verified，产物 1,234,944 B）**，路径里正是 `Silicon/Qualcomm/DivarPkg` + `Silicon/Silicium/SiliciumPkg` + `Silicon/Qualcomm/QcomPkg` + `Mu_Basecore` | 强 |
| **D** | **Mu 路线不需要我们写 DDR 初始化**：整条 `[Components]` 链从 `Sec.inf` 直接到 `DxeMain.inf`，**没有任何 PEI 模块** | 【事实】`SiliciumPkg/SiliciumPkg.dsc.inc:379-391`（`Sec`→`DxeMain`）；`DivarPkg.dsc.inc` 只有 `PlatformSecLib` 一个 SEC 库 | 强（决定了工作量级） |
| **E** | **时钟/PMIC/UFS PHY/显示这些「必须自己写」的部分，在同 SoC 上已有预编译二进制可复用** | 【事实】本机 `tb331fcPkg/Include/DXE.inc` 里 40+ 条 `INF Binaries/tapas/QcomPkg/Drivers/...`（UFSDxe、ClockDxe、VcsDxe、PmicDxeLa、HALIOMMUDxe、UsbFnDwc3Dxe、XhciDxe、TzDxe/ScmDxeLA、RngDxe…），并专门注释「Use Binary Version of these two Drivers to Make UFS work correct」 | 强（本盘直读） |
| **F** | **微软官方 Mu 仓库里没有 Qualcomm 平台**：`mu_tiano_platforms` 的 `Platforms/` 只有 `QemuArmVirtPkg`、`QemuQ35Pkg`；`mu_plus` 11 个包无 Qcom | 【事实】API 列目录 | 强 |
| **G** | **Windows 侧真正卡点是「能力边界」不是「代码」**：Win11 硬性要求 `UEFI + Secure Boot capable + TPM 2.0`；Mu-Silicium 只做了 Secure Boot（DB/KEK/PK keystore），**没有 TPM** | 【事实】learn.ms Win11 requirements 原文；【事实】`mu_aloha_platforms/Platforms/KodiakPkg/Kodiak.dsc` 顶部就是 PK/KEK/DB/DBX der 文件清单（含 Microsoft 各代 CA） | 强 |

---

## 1. 任务 1：逐一核查「高通 + 开源 ARM64 UEFI」的现成平台树

### 1.1 `Project-Silicium/Mu-Silicium`（**最接近的一家，首选**）

| 项 | 值 |
|---|---|
| URL | https://github.com/Project-Silicium/Mu-Silicium |
| 分支/标签 | `main`（默认）；tag `v4.1 / v4.0 / v3.9 … v0.1`（共 20+ 个，最新 `v4.1`） |
| 描述（原文） | "Project Mu UEFI Ports for ARM64-Based Devices" |
| 许可证 | **BSD-2-Clause**；例外：`GPLDrivers`/`GPLApplications`/`GPLLibrary` 目录为 GPLv2+（README 原文） |
| 规模 | ★641，仓库 128,523 KB；`git clone --recursive` 约 **5 GB**（`Building.md` 原文） |
| 更新时间 | pushed 2026-11-25T14:50:34Z |
| 构建 | `python3 build_uefi.py -d <设备代号>`；支持 Windows（LLVM + VS BuildTools + GnuMake32）与 Linux（`./setup_env.sh -p apt`） |
| 关键子模块 | `Binaries` → `Project-Silicium/Device-Binaries`；`Common/Mu` → `microsoft/mu_plus` **release/202608**；`Mu_Basecore` → `microsoft/mu_basecore` **release/202608**；`Common/Mu_OEM_Sample` → `microsoft/mu_oem_sample`；`Silicium-ACPI` → `Project-Silicium/Silicium-ACPI`；`openssl`（pin 到具体 commit） |

**支持的 SoC（`Silicon/Qualcomm/` 下 25 个 SoC 包，全部列出）**：
`BlackboltPkg, BonitoPkg, CedrosPkg, **DivarPkg**(=SM6225/SM6225-AD), HanaPkg, KaanapaliPkg, KailuaPkg, KamortaPkg, KodiakPkg, KonaPkg, LahainaPkg, LanaiPkg, MolokaiPkg, MooreaPkg, NapaliPkg, NazgulPkg, NetraniPkg, NicobarPkg, PakalaPkg, PalawanPkg, PalimaPkg, QcomPkg, RennellPkg, StarlordPkg, StraitPkg, WaipioPkg`
（另有 `Silicon/MediaTek`、`Silicon/Nvidia`、`Silicon/Samsung`、`Silicon/Silicium`）

**设备平台（`Platforms/`）**：Asus / LG / **Lenovo**（`9707fPkg`、`a850lcPkg`、`j706fPkg`）/ Motorola / Nintendo / Nothing / OnePlus / Qualcomm / Realme / Samsung / **Xiaomi**（37 个，含 `tapasPkg`、`spesPkg`、`fogPkg`、`miatollPkg`…）/ ZTE
→ **没有 tb128fu / tb331fc 条目**（Lenovo 只有 9707f、a850lc、j706f）⇒ 我们的设备层是自建的 fork，不在上游。

**DivarPkg 里 SM6225 的具体证据（原文摘录，`Silicon/Qualcomm/DivarPkg/DivarPkg.dsc.inc`）**：
```
USE_PHYSICAL_TIMER = 1
HAS_PSCI_MEMPROTECT_FAILING_ERRATA = 1
!include QcomPkg/QcomPkg.dsc.inc
-march=armv8.2-a+crypto+rcpc
PcdAcpiDefaultOemTableId|0x2020205241564944      # "DIVAR" 的字节序反写
PcdAcpiDefaultOemRevision|0x6225
PcdCoreCount|8   PcdClusterCount|2
PcdGicDistributorBase|0xF200000  PcdGicRedistributorsBase|0xF300000
SOC_TYPE==0 -> "Snapdragon (TM) 680 @ 2.40 GHz" / "SM6225"
SOC_TYPE==1 -> "Snapdragon (TM) 685 @ 2.80 GHz" / "SM6225-AD"
PlatformSecLib|DivarPkg/Library/PlatformSecLib/PlatformSecLib.inf
```

**是否含 UFS / 显示 / ACPI**：

| 能力 | 位置（原文事实） | 说明 |
|---|---|---|
| UFS | 不在 `DivarPkg`，在**预编译二进制**：本机 `DXE.inc` 的 `Binaries/tapas/QcomPkg/Drivers/UFSDxe/UFSDxe.inf`；且 `DiskIoDxe`/`PartitionDxe` 也走二进制版，注释「Use Binary Version of these two Drivers to Make UFS work correct」 | UFS 驱动是 blob，源码不在 Mu-Silicium |
| 显示 | `SiliciumPkg/Drivers/SimpleFbDxe`（开源；`USE_CUSTOM_DISPLAY_DRIVER=0` 时用它）；`Binaries/tapas/QcomPkg/Drivers/DisplayDxe`（面板自定义，blob） | SimpleFb 依赖 ABL 继续扫描输出 splash 缓冲 |
| ACPI | 开源框架 `MdeModulePkg/Universal/Acpi/{AcpiPlatformDxe,AcpiTableDxe,BootGraphicsResourceTableDxe}` + 设备包自带 `AcpiTables.inf`（本机：`DSDT.aml` + `Common/SSDT.aml` + `Divar/{APIC,FACP,GTDT,PPTT}.aml`） | SoC 级表由 `Divar/` 目录提供 |
| 输入/按键 | `SiliciumPkg/Drivers/{KeypadDxe,KeypadDeviceDxe}` + `Binaries/.../ButtonsDxe` | |
| Secure Boot | `SiliciumPkg/SecureBoot-Keys.inc` + `SecurityStubDxe`/`DxeImageVerificationLib`（`ENABLE_SECUREBOOT` 开关） | |
| RNG | `SiliciumPkg/Library/DxeRngLib`；SoC 侧 `Binaries/tapas/QcomPkg/SocPkg/DivarPkg/Drivers/RNGDxe`（本机 DXE.inc 第 87 行） | |

**离 TB331FC 有多远**：设备层我们**已经写完**（`tb331fcPkg` 18 个文件：dsc/fdf/DeviceBuild.py/AcpiTables/Include{DXE,APRIORI,RAW}/Library{MemoryMapLib,ConfigurationMapLib}）。**缺的只是「把上游装回来」**：`Silicon/`、`Mu_Basecore/`、`Common/Mu`、`Common/Mu_OEM_Sample`、`Binaries/`、`Silicium-ACPI/` —— 即 `git clone --recursive` 一次的量。SoC 专属项（DDR 初始化 / 时钟 / UFS PHY / PMIC）**都不需要自己写**：DDR 归 ABL（Mu 无 PEI），时钟/UFS/PMIC 是 `DivarPkg`/`tapas` 的同 SoC 二进制。
**FD 窗口复用**：我们的 `Resources/Configs/tb331fc.toml` 用 `base=0x5FC00000 size=0x300000`，与上游 `tapas`/`fog` 完全同参（`Resources/Configs/tapas.toml` 原文一致）⇒ **直接沿用，无需改 MemoryMapLib 的窗口契约**。

### 1.2 `edk2-porting/edk2-msm`（第二条路：纯 edk2，不依赖 Mu，也有 SM6225 包）

| 项 | 值 |
|---|---|
| URL | https://github.com/edk2-porting/edk2-msm |
| 分支/标签 | `master`（默认；另有 `raven_initial`、`fixci-202511`、`J0SH1X-patch-1`）；tag `v2.0rc2 / v2.0rc1 / v1.1.1 / v1.1 / v1.0.6 …` |
| 描述（原文） | "Broken edk2 port for Qualcomm platforms xD"；README：*"usable EDK2 UEFI environment for modern Qualcomm SoCs… boot manager for multi-booting mainline Linux, Android and optionally **Windows** on certain SoCs"* |
| 许可证 | **BSD-2-Clause**（`GPLDrivers` 为 GPLv2，README 原文） |
| 规模 | ★2612，30,747 KB；pushed 2026-03-07（**八个月没动**） |
| 子模块 | `Common/edk2` → tianocore/edk2（pin `5801910…`）；`Common/edk2-platforms`（pin `d8232e8…`）；`Platform/EFI_Binaries` → `edk2-porting/edk2-msm-binary`；`GPLDrivers/Library/SimpleInit` → BigfootACA/simple-init；`tools/Installer` → MollySophia/Flashable_UEFI_Installer |

**SoC 列表（`Silicon/Qualcomm/` + `Platform/Qualcomm/` 两侧都有）**：
`msm8998, sdm660, sdm670, sdm845, **sm6225**, sm6375, sm7125, sm7150, sm7325, sm8150, sm8250, sm8350, sm8475, sm8550`（+ 共享 `QcomPkg`）
设备配置 `configs/devices/*.conf` 85 个；`configs/sm6225.conf` 原文只有两行：
```
FD_BASE=0xCE000000
FD_SIZE=0x00700000
```
**Lenovo 在这里只有 `Platform/Lenovo/sm8250`**（对应 tb371fc / tb-9707f：`configs/devices/tb371fc.conf`、`tb-9707f.conf` 两份 `SOC_PLATFORM="SM8250"` 的原厂 Lenovo 平板配置）⇒ **没有 khaje/tb331fc 条目**。

**SM6225 包内容（原文事实，`.aml`/`.dsl` 都在）**：
```
Silicon/Qualcomm/sm6225/  AcpiTables/{FADT.aml,FADT.dsl,GTDT.aml,GTDT.dsl,MADT.aml,MADT.dsl}
                          Include/Configuration
                          Library/{MsPlatformDevicesLib, PlatformMemoryMapLib, PlatformPeiLib, PlatformPrePiLib, SOCSmbiosInfoLib}
                          sm6225.dec
Platform/Qualcomm/sm6225/ Apriori.fdf.inc, dxe.fdf.inc, sm6225.dsc, sm6225.fdf
```

**是否含 UFS/显示/ACPI**：ACPI 有（FADT/GTDT/MADT 的 `.dsl` 源码可改，这是它相对 Mu 优势）；UFS/显示靠 `Platform/EFI_Binaries` 二进制子模块；BDS 有（`dxe.fdf.inc`）。
**离 TB331FC 多远**：比 Mu-Silicium 远一档 —— ① 它是 **edk2** 而非 Mu，`tb331fcPkg` 的 `!include DivarPkg/DivarPkg.dsc.inc` / `PlatformSecLib` 契约全不适用，得重写成 edk2 风格；② FD 窗口是 `0xCE000000/7M`，与我们要用的 `0x5FC00000/3M` 不同，`PlatformMemoryMapLib` 要重算；③ 但它的 **ACPI `.dsl` 源码 + FADT/MADT/GTDT 取值**是 Mu 路线拿不到的可读参考（Mu 侧这些是 `.aml` 或子模块里的 ASL）。

### 1.3 微软官方三仓：没有 Qualcomm 平台

| 仓库 | 事实 | 与任务的关系 |
|---|---|---|
| `microsoft/mu_tiano_platforms` | "Project Mu Virtual Platform Firmware"；`main`；★86；pushed 2026-11-26；`Platforms/` **只有** `QemuArmVirtPkg`、`QemuQ35Pkg`；topics 里只有 qemu/ovmf/uefi | **无 Qcom 目标**，不能当平台树；可当 QEMU 参考与 Mu 构建范式 |
| `microsoft/mu_plus` | 包：`AdvLoggerPkg, HidPkg, MfciPkg, MsApplicationPkg, MsCorePkg, MsGraphicsPkg, MsWheaPkg, PcBdsPkg, TpmTestingPkg, UefiTestingPkg, XmlSupportPkg` | 提供 `PcBdsPkg/MsBootPolicy`（Mu-Silicium BDS 用到）、`MsGraphicsPkg`（Mu 开机画面） |
| `microsoft/mu_basecore` | "Project Mu BaseCore"；默认分支 `release/202608`（另有 `release/202511`、`release/202502`…）；★292；含 `BaseTools, MdePkg, MdeModulePkg, ArmPkg, ArmPlatformPkg, FatPkg, ShellPkg, SecurityPkg, EmbeddedPkg, CryptoPkg, NetworkPkg, UefiCpuPkg…` | **这就是我们本机缺的「底座」**（BaseTools + MdePkg 全在这一个仓里） |

### 1.4 Surface Duo / Andromeda / Aloha 谱系（架构参考，无 SM6225）

| 仓库 | 事实 | 说明 |
|---|---|---|
| `WOA-Project/mu_andromeda_platforms` | "Project Mu UEFI Firmware for Surface Duo Devices"，BSD-2，★186，main；`Platforms/`：`AndromedaPkg, MbedTlsPkg, OpensslPkg, QcomModulePkg, SurfaceDuo1Pkg, SurfaceDuo2Pkg, SurfaceDuoACPI`，`Silicon/QC` | **`WOA-Project/SurfaceDuoPkg` 这个老 URL 现在 302 到它**（API 查 `SurfaceDuoPkg` 返回的是 `mu_andromeda_platforms`）；Mu-Silicium 的 README 明确写「以它为 Base」 |
| `Project-Aloha/mu_aloha_platforms` | "Port of mu_andromeda_platforms for other qualcomm based devices"，BSD-2，★240，main；SoC 平台：`AndromedaPkg, CranePkg, IstariPkg, KaanapaliPkg, KailuaPkg, **KodiakPkg**, KonaPkg, MooreaPkg, NapaliPkg, NazgulPkg, RennellPkg, SurfaceDuo1Pkg, SurfaceDuo2Pkg, WaipioPkg, WarlockPkg`；`Silicon/QC`（子模块形式） | **没有 Divar / SM6225**。但它带 `build_uefi.py` + `Dockerfile` + SecureBoot keystore（Kodiak.dsc 顶部：PK/KEK×3/DB×5/DBX，含 `MicCorKEKCA2011`、`windows_uefi_ca_2023.der`、`microsoft_option_rom_uefi_ca_2023.der`）⇒ **Secure Boot 起点的现成模板** |
| `WOA-Project/Lumia950XLPkg` | ★381，BSD-2 | 老一代（MSM8994/8992）架构参考：同样是「Mu + 设备 pkg + 预编译 UEFI 二进制」 |
| `WOA-Project/Qualcomm-Reference-Drivers` | ★185 | 这是 **Windows 侧驱动**（为 WoA 提供 UFS/USB/GPIO 等的 Windows driver），不是固件；关键词 `WOA-Project` + `Qualcomm-Reference-Drivers` |
| `WOA-Project/WOA-Deployer` (★92) / `WOA-Deployer-Lumia`（★485，MIT） | 部署工具（把 WoA 铺进设备） | 装 Win 的现成流程参考，本任务只作旁证 |

### 1.5 同 SoC 上的「自制 UEFI」先例（不是上游，但同 SoC 同形态）

| 仓库 | 事实（原文） | 价值 |
|---|---|---|
| `KernelZero123/UEFI-xun` | 描述："Mu-Silicium UEFI for the Redmi Pad SE (xun, **SM6225**)"；**默认分支是 `mu-pure`（不是 master）**，★0，pushed 2026-11-03 | 同 SoC、同 shim、同 FD 窗口的第二份手写设备层；本机 `upstream-research/REPORT.md` 记其 README 自述「真机跑起来、能看到 Si 启动画面 + Boot Manager」，且是 `fastboot boot`（RAM 启动） |
| `xVanTuring/uefi-tb128fu` | 描述："Mu-Silicium UEFI for the Lenovo Xiaoxin Pad 2022 (**TB128FU, SM6225**) with UniXNU and DarwinBoot"；BSD-2；分支 `tb128fu`；pushed 2026-11-19 | **我们本机树的来源**（`E:\rom\work\woa\tb331fc\uefi-tb128fu\` 是它的裁剪拷贝）。注意它连 tb128fu 都没进上游 `Status.md`（本机 `upstream-research/REPORT.md` §F 已核） |
| `UsedNametag/edk2-sm6350`、`qaz6750/edk2-sm7150`、`0xSelenicDove/edk2-msm-munch`、`edk2-porting/edk2-msm8998` | 都是 `edk2-msm` 的 SoC/机型 fork（GitHub 搜索 `edk2 msm` 结果，★3~188） | 说明「按 SoC fork 一条树」是这个社区的常规做法，不丢人；但都**不含 SM6225** |

### 1.6 检索过、但**没找到**的方向（照实写）

| 方向 | 关键词（我实际用的） | 结果 |
|---|---|---|
| 微软官方 Mu 里的 Qcom 平台 | `mu_tiano_platforms qualcomm platform`、`mu_tiano_platforms Platforms Qcom ARM`、API 列 `Platforms/` | **【未找到】**：只有 Qemu 两个包 |
| 「XBL UEFI replacement」类项目 | `edk2 snapdragon`、`XBL UEFI replacement`、`qualcomm uefi aarch64 abootimg` | **【未找到】**任何「替换 XBL 本身」的成功项目；社区全部走「boot 分区放 BootShim + FD」（`edk2-msm`、Mu-Silicium 都是这个形态） |
| Snapdragon 6xx 的独立「UFS+simplefb+ACPI 三件套」仓库 | API 搜索 `qualcomm uefi`（★排序前 25）、`edk2 msm`（前 20） | **【未找到】**独立的三件套仓；SM6225 的三件套只存在于 `Mu-Silicium/DivarPkg`+`Binaries/tapas` 与 `edk2-msm/sm6225` 这两处 |
| Bing/通用 web 搜索 | `mu_tiano_platforms qualcomm`、`edk2 qualcomm snapdragon uefi port` | **检索无效**：本机 `web_search` 走 keyless Bing fallback，返回的是微软官网/雪球 `MU` 股票等噪声，全程未采信其结论（已在 `upstream-research/REPORT.md` 同样记录过） |

---

## 2. 任务 2：Windows on ARM 在非 Surface 设备上的部署先例

### 2.1 `bootmgfw.efi` 对固件的最低要求（按可查证据写）

| 要求 | 证据（原文） | 对 TB331FC 的影响 |
|---|---|---|
| **ACPI 表必须有**：RSDP→(R)XSDT→`FADT`、`MADT`、`DBG2`、`BGRT`、`FPDT`、`DSDT`（`SSDT` 可选、`CSRT` 仅在非标 CSR 时需要） | 【事实】learn.ms「ACPI system description tables」原文段落，逐一列出 RSDT 里必须指向的表 | 本机 `AcpiTables.inf` 已有 `DSDT/SSDT/APIC/FACP/GTDT/PPTT`，**但没有 DBG2/BGRT/FPDT** ⇒ 需补（BGRT 由 `BootGraphicsResourceTableDxe` 生成，FPDT 一般由 Mu/edk2 的 FPDT 驱动或省） |
| **ARM 必须有 `GTDT`**（GIT/GIC timer） | 【事实】同上：「As with the interrupt controller, there's a standard timer description table… for Arm systems that utilize the GIT timer, ACPI's GTDT can be used」 | 本机 `AcpiTables.inf` 已引 `Divar/GTDT.aml`（**该文件不在本机树里，见 §4 缺件**） |
| **ARM 的 `MADT` 里 GIC 结构**：每个 GIC 一条，GIC Distributor 一条，boot CPU 的 GIC 必须排第一 | 【事实】同上 MADT 段 | SoC 级 `Divar/APIC.aml` 决定；`DivarPkg.dsc.inc` 已给 GICD `0xF200000`、GICR `0xF300000` |
| **`DBG2`：「Microsoft requires a debug port on all systems」** | 【事实】同上 DBG2 段原文 | 我们的 payload「零输出」正是缺 debug 通道；DBG2 是 Windows 侧要求，反过来也提示**该先把 UART/串口描述补齐** |
| **硬件简化 ACPI 平台**：FADT `HARDWARE_REDUCED_ACPI`(bit20) 必须置位（未实现 ACPI 固定硬件时） | 【事实】同上 FADT 段；`mu_aloha`/`Divar` 这类 SoC 平台正是 hardware-reduced | Mu 的 `AcpiTableDxe` 生成 FADT 时是否置位 → 需看设备 FADT.asl（本机只有 `.aml`，需反编译确认） |
| **GOP 要求** | 【未找到】learn.ms 没有「bootmgfw 必须 GOP」明文；【推断】Windows 引导期用 `EFI_GRAPHICS_OUTPUT_PROTOCOL`（`GraphicsConsoleDxe`/`BootGraphicsResourceTableDxe` 都消费它）；Mu 的 `SimpleFbDxe` 即生产 GOP | 我们用 `SimpleFbDxe`（`USE_CUSTOM_DISPLAY_DRIVER=0`）够用 |
| **UEFI 版本下限** | 【未找到】明确「bootmgfw 需要 UEFI ≥2.x」的微软文档。可查到的相关原文只有 bcdboot 文档里「By the UEFI 2.3.1 spec, the default firmware settings should open `\efi\boot\bootx64.efi`」 | 结论只能说：**UEFI 2.3.1 是「无 NVRAM 条目时的默认路径」依据**，不是什么版本硬门槛（**【推断】**） |
| **`EFI_RNG_PROTOCOL` 是否必需** | 【未找到】「必需」的微软明文。存在的是协议文档 `EFI_RNG_PROTOCOL`；Mu-Silicium 实现了 `DxeRngLib` + SoC `RngDxe`，说明社区把它当**事实必需** | **【推断】**建议保留 RNG（成本几乎为 0：本机 `DXE.inc` 已引 `DivarPkg/Drivers/RNGDxe`） |
| **Win11 硬门槛**：`System firmware: UEFI, Secure Boot capable` + `TPM version 2.0` | 【事实】learn.ms「Windows 11 requirements」原文 | TB331FC 侧：Secure Boot **可做**（Mu-Silicium/Aloha 都有 keystore）；**TPM 没有**（高通 SoC 有 QSEE/fTPM 可能，但 Mu 树未见 fTPM 驱动）⇒ 装 Win11 需绕过检查，或走 Win10 |

### 2.2 「非高通签名 XBL 的自制 UEFI 上装过 WoA」——**有，而且就是同 SoC**

| 证据 | 内容 |
|---|---|
| 【事实】Mu-Silicium `Status.md`：`tapas`（Redmi Note 12 4G / SM6225）与 `spes`（Redmi Note 11 / SM6225 家族）**Windows Boot: ✅** | 这两台都是「原厂高通签名 ABL + 我们自己的 BootShim 把 FD 拷进去跑」= 与 TB331FC 计划完全同构；**它们不是 Surface、也不是高通签名的 XBL-UEFI 链** |
| 【事实】同页 `USB Device Mode ❌`、`Mass Storage ❌`（需 Device Mode） | ⇒ **装系统不能指望设备模式**；能用的通道是 `USB Host Mode ✅`（U 盘/读卡器），或 `Internal Storage ✅`（把 install.wim 塞进 UFS 上的分区） |
| 【事实】`Status.md`（本机 `_fetch` 副本 234 KB）里 SM6225 段只有 `spes`/`tapas` 两条；`tb128fu`/`tb331fc` 一条都没有 | ⇒ **我们的机型是零先例**，成败只能按同 SoC 的「形态」外推 |
| 【推断·来自本机 prior 报告】成败关键因素清单（按 #1745/#2163/#2182/#2096 归纳）：① 先证明 ABL 真的跳进我们的镜像（stub 法）；② 必须 DEBUG 构建才有输出（RELEASE 的 FB 串口/DebugLib 是 Null）；③ 内存映射（`MemoryMapLib` 描述符）错会让 DXE 早期死掉，且 release 下无输出；④ Mu 无 PEI，完全依赖 ABL 做完时钟/RPMh/DDR 初始化；⑤ DTB 必须来自本机（否则早期挂死） | 这张清单是我们树里最贵的知识，**不要在写 Sec/PEI 上重新花时间** |

### 2.3 ESP 标准布局与「精简 ESP + install.wim 落地」的正确顺序

**【事实】**（learn.ms `BCDBoot Command-Line Options`、`Capture and apply a Windows image using a single .WIM` 原文）：

1. 分区：`diskpart /s CreatePartitions-UEFI.txt`（GPT；ESP + Windows 分区 + Windows RE 分区）。
2. **先把镜像铺到 Windows 分区**：`dism /Apply-Image /ImageFile:<install.wim> /Index:1 /ApplyDir:W:\`。
3. **再生成引导**：`W:\Windows\System32\bcdboot W:\Windows /s S:` —— UEFI 下它把 boot 环境文件拷进 **`\Efi\Microsoft\Boot`**，并在同一个分区创建 BCD store（`%WINDIR%\System32\Config\BCD-Template` 为模板）。
4. 有 `W:\Windows` 才能跑 bcdboot ⇒ **顺序不可颠倒**（先 bcdboot 后铺镜像 = 没有 boot 文件可拷）。
5. 恢复：`copy W:\Windows\System32\Recovery\Winre.wim → R:\Recovery\WindowsRE\` 然后 `reagentc /Setreimage /Path R:\Recovery\WindowsRE /Target W:\Windows`。
6. **NVRAM 那条很关键**：默认 `bcdboot` 会往固件 NVRAM 写一条 "Windows Boot Manager"；**用 `/s` 则不写**，转而依赖固件默认路径 —— 文档原文：「By the UEFI 2.3.1 spec, the default firmware settings should open the file: `\efi\boot\bootx64.efi` in the ESP」。
   → **【推断】**对我们这种「自制固件 + NVRAM 不可靠（Mu 用 `PcdEmuVariableNvModeEnable=TRUE` 走变量模拟）」的场景，**应该把 `bootmgfw.efi` 另存一份为 `\EFI\BOOT\BOOTAA64.EFI`**（ARM64 的可移动介质默认名，UEFI 规范 `BOOT<ARCH>.EFI` 命名规则），让 BDS 不依赖 NVRAM 条目也能命中。
   → 反过来，Mu-Silicium 的 BDS 有 `BootManagerMenuApp` + `PlatformBootOptionsLib`，会枚举 ESP 上的 `\EFI\Microsoft\Boot\bootmgfw.efi`；两条路都留着最稳。

**ESP 标准落地清单（合并上面的原文）**：
```
ESP (FAT32)                     Windows 分区
\EFI\Microsoft\Boot\            \Windows\...
  bootmgfw.efi  ← BCD 引导入口   \Windows\System32\Config\BCD-Template（模板来源）
  BCD           ← 引导数据库
\EFI\BOOT\BOOTAA64.EFI          ← 可选「免 NVRAM」兜底（推断建议）
```

### 2.4 WoA 对 DSDT 的依赖有多硬：能不能用「最小 DSDT」先开起来

| 问题 | 答案 | 依据 |
|---|---|---|
| DSDT 是「必须有」吗 | **是**（RSDT 必须指向 DSDT；设备与特性都在 DSDT/SSDT 里声明） | 【事实】learn.ms ACPI 文档原文 |
| 最小 DSDT 能不能先跑起来 | **【推断】能到「内核起来并蓝屏/停在缺设备」，不能到「安装界面可用」**：`bootmgfw`+`winload` 依赖 ACPI 枚举 CPU（`ACPI0007` 处理器设备）、定时器（GTDT 已有）、中断控制器（MADT 已有）；存储与显示是「设备枚举」问题，DSDT 缺 UFS/显示节点时系统仍能启动到「找不到磁盘」 | 【事实】本机已有 `E:\rom\work\woa\acapi_tmp\src\DSDT_Minimal.asl`（**只有 8 个 `ACPI0007` CPU 设备 + `_STA`，零存储/零显示/零 GPIO**），说明前任会话已在这条路上试过；【推断】它的定位是「先证明 ACPI 链通」而不是「能装系统」 |
| 真正的最小可用 DSDT 要哪些节点 | CPU×8（`ACPI0007`）+ UFS/存储控制器 + 显示（`SimpleFb` 走 GOP，DSDT 里可先不描述面板）+ 电源/按钮（`PNP0C0C`/`PNP0C0E`）+ 定时器已由 GTDT 给 | 【推断】基于 §2.1 表；`Kodiak.dsc`/`SurfaceDuoACPI` 说明社区做法是**按机写整份 DSDT**（`SPLIT_DSDT=true`、`USE_IASL=true` 是 `edk2-msm` 的构建开关，见 `configs/devices/tb371fc.conf`） |
| 硬依赖排序（从硬到软） | **ACPI 表结构（RSDT/FADT/MADT/GTDT/DSDT）> 存储（UFS）> 输入/显示 > 其它外设** | 【推断】 |

---

## 3. 任务 3：让 `bootmgfw.efi` 在 TB331FC 上跑到安装界面，最少需要哪些 UEFI 组件

**先把「有没有 PEI」定死**：Mu 路线里 **`[Components]` 从 `SiliciumPkg/Sec/Sec.inf` 直接到 `MdeModulePkg/Core/Dxe/DxeMain.inf`，中间没有任何 `*Pei*.inf`**（【事实】`SiliciumPkg.dsc.inc:379-391`）。`MemoryInitPeiLib` 只是被 SEC/PrePi 复用的**库**，不是 PEI 阶段。⇒ **不需要写 PEI，也不需要写 DDR 初始化**（DDR 由 ABL/XBL 在交棒前做完）。

来源标记：**开源**＝上游开源代码可直接编；**Blob**＝同 SoC 预编译二进制（`Binaries/tapas/*`，本机 `DXE.inc` 已列）；**自写**＝设备层（我们已有）；**可选/可裁**＝能去掉。

| # | 组件 | 类别 | 依据（本机 or 上游路径） | 能不能裁 |
|---|---|---|---|---|
| 1 | `SiliciumPkg/Sec/Sec.inf`（SEC，AArch64 `PlatformHelper.S`） | **开源** | 上游 `SiliciumPkg/Sec`；`DivarPkg` 只提供 `PlatformSecLib` | ❌ 不能（入口在这） |
| 2 | `DivarPkg/Library/PlatformSecLib`（clocks/PMIC/early UART） | **开源** | `DivarPkg.dsc.inc` 末行 | ❌ 不能 |
| 3 | `MdeModulePkg/Core/Dxe/DxeMain.inf`（DXE core） | **开源** | `SiliciumPkg.dsc.inc:391` | ❌ |
| 4 | `Pcd.inf`（PCD database） | **开源** | `:396` | ❌ |
| 5 | `ArmPkg/Drivers/{CpuDxe,ArmGicDxe,TimerDxe}` | **开源** | `:401-403` | ❌（CPU/GIC/定时器是 Win 的命门） |
| 6 | Runtime：`RuntimeDxe`、`VariableRuntimeDxe`、`ResetSystemRuntimeDxe`、`CapsuleRuntimeDxe`、`MetronomeDxe`、`RealTimeClockRuntimeDxe`、`EmbeddedMonotonicCounter`、`StatusCodeRouter/Handler` | **开源** | `:408-419` | Variable ❌（Win 要写 boot 变量）；Capsule 可裁；StatusCode 只在 DEBUG 有意义 |
| 7 | `SecurityStubDxe`（+`DxeImageVerificationLib` 若开 SecureBoot） | **开源** | `:425-430` | 可裁（不开 SecureBoot 时是空壳，但 **Win11 要 Secure Boot capable**） |
| 8 | `DiskIoDxe` / `PartitionDxe` / `EnglishDxe` / `FatPkg` | **Blob（UFS 场景）** | 本机 `DXE.inc`：这两个 Disk 驱动走 `Binaries/tapas/...`（注释：UFS 要二进制版） | ❌ 不能裁（没有它读不到 ESP） |
| 9 | **UFS**：`UFSDxe` + `SdccDxe`（+`TLMM/I2C/SPMI/ADC/Vcs/Clock/HALIOMMU` 依赖） | **Blob** | 本机 `DXE.inc` `Binaries/tapas/QcomPkg/Drivers/UFSDxe`；上游 `DivarPkg`/`QcomPkg` 不提供源码 | ❌ 不能（Win 的磁盘在这） |
| 10 | 显示：`SiliciumPkg/Drivers/SimpleFbDxe`（`USE_CUSTOM_DISPLAY_DRIVER=0`） | **开源** | 本机 `tb331fc.dsc`：`USE_CUSTOM_DISPLAY_DRIVER=0`，FB 1200×1920×32 | ❌（要 GOP/装系统界面）；`DisplayDxe`（面板 blob）**可裁** |
| 11 | `GraphicsConsoleDxe` + `ConSplitter/ConPlatform` + `PrintDxe` | **开源** | `:462,478-479,475` | ❌（安装界面要输出） |
| 12 | USB：`XhciPciEmulationDxe`+`XhciDxe`+`UsbBusDxe`+`UsbKbDxe`+`UsbMassStorageDxe` | **Blob+开源** | 本机 `DXE.inc` `Binaries/generic/...Xhci*` + Mde 的三个 | ❌（`USB Host ✅` 是装系统的唯一通道） |
| 13 | USB Device 侧：`UsbfnDwc3Dxe`/`UsbDeviceDxe`/`UsbConfigDxe`/`UsbMsdDxe`/`UsbPwrCtrlDxe` | **Blob** | 本机 `DXE.inc` | ✅ **可裁**（上游 Status 里 `USB Device ❌`，本来就不工作） |
| 14 | PMIC/充电：`PmicDxeLa`、`QcomChargerDxeLA`、`ChargerExDxe`、`AdcDxe`、`TsensDxe`、`ButtonsDxe` | **Blob** | 本机 `DXE.inc` | 部分可裁（装系统阶段可无电池/温感；但**关掉 PMIC 可能直接掉电**） |
| 15 | TZ/Security：`TzDxeLA`、`ScmDxeLA`、`ShmBridgeDxeLA`、`HashDxe`、`CipherDxe`、`MacDxe`、`PILDxe` | **Blob** | 本机 `DXE.inc` | **别裁**：UFS 时钟/电源上下电常经 SCM（【推断】） |
| 16 | `ChipInfoDxe`/`PlatformInfoDxe`/`DDRInfoDxe`/`EnvDxe`/`SmemDxe`/`ULogDxe`/`NpaDxe`/`GLinkDxe` | **Blob** | 本机 `DXE.inc`/`APRIORI.inc` | 少数可裁（ULog/Npa/GLink）；`Smem`/`Env` 是其它驱动的依赖，别动 |
| 17 | ACPI：`AcpiTableDxe`+`AcpiPlatformDxe`+`BootGraphicsResourceTableDxe`（BGRT） | **开源** | `:495-497`；本机 `AcpiTables/AcpiTables.inf` 提供 DSDT/SSDT/APIC/FACP/GTDT/PPTT | ❌（§2.1 的硬要求） |
| 18 | `SmbiosDxe` + `SmBiosTableDxe` | **开源** | `:489-490` | 【推断】可裁（Win 装机能过），但**掉一次 SMBIOS 会让 Win 认不出机型**，成本很低，建议留 |
| 19 | `BdsDxe` + `MsBootPolicy` + `BootManagerMenuApp` + `DxeRngLib`(RNG) + SoC `RngDxe` | **开源 + Blob(RNG)** | `:470-474,507`；本机 `DXE.inc` `DivarPkg/Drivers/RNGDxe` | ❌ BDS 是引导入口；`BootManagerMenuApp` 可裁（少个菜单） |
| 20 | `EmbeddedPkg/Drivers/DtPlatformDxe` + DTB | **开源 + 设备数据** | `:502`；本机 `Resources/DTBs/tb331fc.dtb`(1,290,690 B) | ❌（同 SoC 早期挂死的主因之一：DTB 必须本机） |
| 21 | 我们的设备层：`tb331fcPkg`（dsc/fdf/`MemoryMapLib`/`ConfigurationMapLib`/`DXE.inc`/`APRIORI.inc`/`RAW.inc`/`DeviceBuild.py`/`AcpiTables`） | **自写（已完成）** | 本机 18 文件；`build-v5/build.log` 证明编过 | — |
| 22 | `TpmTestingPkg`（mu_plus）、`AdvLoggerPkg`、`HidPkg`、`FmpDevicePkg`、`NetworkPkg` | **无关** | mu_plus 包清单 | ✅ 可裁 |

**信息增益 / 成本排序**（每一步都能单独证伪一条假设，成本＝一次构建 + 一次刷/RAM-boot）：

| 序 | 动作 | 信息增益 | 成本 | 为什么排这儿 |
|---|---|---|---|---|
| **1** | 把上游装回来（`git clone --recursive` Mu-Silicium，BSD-2）→ `build_uefi.py -d tapas` 先编**上游 tapas**，确认工具链在本机可复现 | ★★★ 最高：把「编不了」变成「能编」；顺带验证子模块/代理可用 | 5 GB 下载 + 一次构建 | 本机 `build-v5` 已成功过，重复成本最低 |
| **2** | `-r DEBUG` 构建 tb331fc（本机 2026-11-23 已成功过 DEBUG）→ FB 串口输出（`FrameBufferSerialPortLib` 在 DEBUG 才挂） | ★★★ 决定后面所有判断：能出字＝链路通；不出字＝问题在 SEC 之前或调用链 | 一次构建 + 一次 RAM-boot | 【事实】`SiliciumPkg.dsc.inc:161-167`：RELEASE 挂 `BaseDebugLibNull`+`BaseSerialPortLibNull`，所以 **RELEASE 天生哑巴** |
| **3** | `kernel_compression="none"`（绕开 gzip） | ★★ 证伪「联想 ABL 不解 gzip」 | 一行 toml + 一次构建 | 同 SoC 上游全用 gzip，但 Lenovo 无先例 |
| **4** | 补 `Divar/{APIC,FACP,GTDT,PPTT}.aml` + `Common/SSDT.aml`（**本机缺这 5 个**） | ★★ 否则 ACPI 阶段起不来 | 从上游复制 | 本机 `AcpiTables/AcpiTables.inf` 已引用它们（见 §4） |
| **5** | 换 `USE_CUSTOM_DISPLAY_DRIVER=0` 保持（已保持）+ 确认 `MemoryMapLib` 有 "Display Reserved"/"UEFI FD" 描述符 | ★★ DEBUG 出字的前提 | 读代码 | 本机 `tb331fc.toml` 注释已写「SimpleFbDxe 靠 MemoryMapLib 的 Display Reserved」 |
| **6** | 裁 `UsbFn*/UsbMsd/UsbConfig`（USB Device 侧）+ `BootManagerMenuApp` | ★ 省 ~几十 KB，减少早期失败点 | 小 | 上游 Status：`USB Device ❌`，本来不指望 |
| **7** | Secure Boot：先关（`ENABLE_SECUREBOOT=0`），到装完 Win 再开 | ★ 降低一次失败维度 | 小 | `Aloha/Kodiak.dsc` 的 keystore 模板可后补 |
| **8** | 写/补 DSDT（UFS + CPU + 电源），把 DBG2 补上 | ★★ 决定能不能「装」而不是「启动」 | 大（要 IASL + 反编译原厂 ACPI） | 本机已有 `DSDT_Minimal.asl`（8 CPU）与 `tapas-DSDT-xhci.dsl` |

---

## 4. 本机现状取证（决定「下一步成本」的那几条）

| 观察 | 证据 |
|---|---|
| 本机树只有两层 | `E:\rom\work\woa\tb331fc\uefi-tb128fu\`：`Platforms\Lenovo\tb331fcPkg\`（18 文件）+ `Resources\{Configs\tb331fc.toml, DTBs\tb331fc.dtb}` |
| 缺的二进制 ACPI 表（**具体 5 个文件名**） | 【事实】`tb331fcPkg\AcpiTables\AcpiTables.inf` 的 `[Binaries]` 段：`ASL|DSDT.aml`、`ASL|Common/SSDT.aml`、`ASL|Divar/APIC.aml`、`ASL|Divar/FACP.aml`、`ASL|Divar/GTDT.aml`、`ASL|Divar/PPTT.aml`；而该目录**只有 `DSDT.aml`（3,734 B）** |
| SoC 级 PCD 由 `DivarPkg.dsc.inc` 提供（不在本机） | 【事实】`tb331fc.dsc:36` `!include DivarPkg/DivarPkg.dsc.inc`；`SOC_TYPE=1`（SM6225-AD）、`PcdSystemMemoryBase 0x40000000`、栈 `0x5FF90000`、FB `1200×1920×32` |
| 二进制驱动层路径指向 `tapas`（同 SoC） | 【事实】`Include\DXE.inc`、`Include\APRIORI.inc` 全量 `Binaries/tapas/...`（含 `SocPkg/DivarPkg/Drivers/RNGDxe`） |
| **曾经编过** | 【事实】`E:\rom\work\woa\build-v5\build.log`：`DEBUG rc=0 elapsed=133s`、`PROGRESS - Success`、`0048 Images Verified`、产物 `Mu-tb331fc-v5-release.img` 1,234,944 B（2026-11-23 23:43）；编译路径含 `Silicon/Qualcomm/DivarPkg`、`Silicon/Silicium/SiliciumPkg`、`Silicon/Qualcomm/QcomPkg`、`Mu_Basecore` |
| **现在编不了的真实原因** | 【事实】`wsl -l` 有 `Ubuntu`，但 `wsl -e bash` 报 `WSL2: ERROR_PATH_NOT_FOUND`（`ext4.vhdx` 挂不上）⇒ **不是树缺件，是 WSL 实例起不来**（`【推断】`：修 WSL 或重新 clone 到 Windows 侧即可） |
| 我们已在设备层做过额外工作 | 【事实】`otg-driver\patch\tree\Platforms\Lenovo\tb331fcPkg\Drivers\Tb331fcOtgDxe\Tb331fcOtgDxe.c`（26,810 B）+ `tb331fc-otg-wiring.patch`；`acapi_tmp\src\DSDT_Minimal.asl`、`tapas-DSDT-xhci.dsl`、`tapas-dsdt-xhci.diff` |

---

## 5. 未找到 / 未验证清单（禁止脑补）

1. **【未找到】** 微软官方「bootmgfw 对 UEFI 版本号下限」的明文（关键词：`windows uefi firmware requirements`、`bootmgfw uefi version`）。
2. **【未找到】**「`EFI_RNG_PROTOCOL` 是 bootmgfw 必需」的明文；只见协议文档 + 社区实现（Mu 的 `DxeRngLib`/`RngDxe`）。
3. **【未验证】** `Project-Silicium/Device-Binaries`（`Binaries` 子模块）里 `tapas/` 的实际内容 —— GitHub API 查询时撞上 **60 次/小时限额**（`403`，reset 14:21），raw 未试。**但本机 `DXE.inc` + `build-v5/build.log` 已间接证明这批二进制存在且被编进 FD。**
4. **【未验证】** 本机 `AcpiTables.inf` 引用的 `Divar/*.aml` 到底由哪个子模块提供（`Silicium-ACPI` 是唯一候选，但**未读其内容**）。
5. **【未找到】** 任何「替换 XBL 本身（XBL UEFI replacement）」的成功项目；社区全走 boot 分区 + BootShim。
6. **【未找到】** Lenovo SM6225 设备的任何 Mu-Silicium/edk2-msm 记录（`Platforms/Lenovo` 仅 9707f/a850lc/j706f；`Platform/Lenovo` 仅 sm8250）。
7. **【未验证】** Win11 在这类无 TPM 自制固件上的实际安装可行性（只有「Win11 要求 TPM 2.0」的官方原文 + 社区 `Windows Boot ✅` 但**未写明是 Win10 还是 Win11**）。

---

## 6. 给 lead 的一句话建议（≤200 字）

**只选一家改，选 `Project-Silicium/Mu-Silicium`（BSD-2，`Silicon/Qualcomm/DivarPkg` 就是 SM6225/SM6225-AD，`Platforms/Xiaomi/tapasPkg` 是 Windows Boot ✅ 的同 SoC 参考）。** 因为它把最贵的四件事都做完了：无 PEI（DDR 归 ABL）、时钟/PMIC/UFS 走同 SoC 预编译二进制、`SimpleFb` 出画面、ACPI/SecureBoot 框架齐全；而我们缺的 `tb331fcPkg` 已经写完并在 11-23 编过。别去从零写 SEC/PEI，也别指望 `mu_tiano_platforms`（它只有 Qemu）。真正的门槛不在代码，在**同 SoC 的 tapas 与你这台 Lenovo 的 ABL 差异**：先用 DEBUG 构建 + stub 把「ABL 是否真跳进来、SEC 之后死在哪」切开，再谈 Windows。
