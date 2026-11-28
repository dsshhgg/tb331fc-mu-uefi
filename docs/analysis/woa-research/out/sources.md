# 证据清单（逐条 URL / 本机路径）

> 采集时间：2026-11-26 13:29–13:45 +08:00。GitHub 走 `api.github.com` 直连 + `raw.githubusercontent` 经 `127.0.0.1:18080` pinned-DNS CONNECT 代理。
> 标注：**[API]** = GitHub REST 元数据；**[RAW]** = 原文文件；**[DOC]** = 微软文档；**[LOCAL]** = 本盘文件。

## A. 平台树候选

| # | 证据 | 类型 | 取到的事实 |
|---|---|---|---|
| A1 | https://github.com/Project-Silicium/Mu-Silicium | [API] | 描述 "Project Mu UEFI Ports for ARM64-Based Devices"；BSD-2-Clause；main；★641；size 128,523 KB；pushed 2026-11-25T14:50:34Z |
| A2 | https://github.com/Project-Silicium/Mu-Silicium/blob/main/README.md | [RAW] | 许可证原文：「All code except drivers in GPLDrivers & GPLApplications & GPLLibrary directories are licensed under BSD-2-Clause」；Credits 指向 mu_andromeda_platforms / mu_aloha_platforms |
| A3 | https://github.com/Project-Silicium/Mu-Silicium/blob/main/Building.md | [RAW] | `git clone --recursive`；约 5 GB；`python3 build_uefi.py -d [codename]`；Windows 需 LLVM/VS BuildTools/GnuMake32，Linux 用 `./setup_env.sh -p apt` |
| A4 | https://github.com/Project-Silicium/Mu-Silicium/blob/main/.gitmodules | [RAW] | 子模块：`Binaries`→Project-Silicium/Device-Binaries；`Common/Mu`→microsoft/mu_plus **release/202608**；`Mu_Basecore`→microsoft/mu_basecore **release/202608**；`Common/Mu_OEM_Sample`；`Silicium-ACPI`；openssl(pin) |
| A5 | https://github.com/Project-Silicium/Mu-Silicium/blob/main/Silicon/Qualcomm/DivarPkg/DivarPkg.dsc.inc | [RAW] | **SM6225 证据**：`SOC_TYPE==0 → "Snapdragon (TM) 680 @ 2.40 GHz"/SM6225`，`==1 → 685/SM6225-AD`；`PcdAcpiDefaultOemTableId|0x2020205241564944`；`PcdAcpiDefaultOemRevision|0x6225`；GICD 0xF200000 / GICR 0xF300000；cores 8 / clusters 2；`-march=armv8.2-a+crypto+rcpc`；`PlatformSecLib|DivarPkg/Library/PlatformSecLib/PlatformSecLib.inf` |
| A6 | https://github.com/Project-Silicium/Mu-Silicium/blob/main/Silicon/Silicium/SiliciumPkg/SiliciumPkg.dsc.inc | [RAW] | `[Components]` 顺序：`SiliciumPkg/Sec/Sec.inf` → `MdeModulePkg/Core/Dxe/DxeMain.inf`（**无 PEI**）；Debug 分区：RELEASE 挂 `BaseDebugLibNull`/`BaseSerialPortLibNull`，DEBUG 挂 `FrameBufferSerialPortLib`+`BaseDebugLibSerialPort`；含 `SimpleFbDxe`、`BdsDxe`、`AcpiTableDxe`、`AcpiPlatformDxe`、`BootGraphicsResourceTableDxe`、`DtPlatformDxe`、`RamManagerDxe`、`SmBiosTableDxe` |
| A7 | https://github.com/Project-Silicium/Mu-Silicium/blob/main/Silicon/Qualcomm/QcomPkg/QcomPkg.dsc.inc | [RAW] | LibraryClasses：`PlatformPeiLib`、`RamManagerLib`、`RfsProtectionLib`、`DeviceBootManagerLib`、`PlatformBootOptionsLib`、`ErrataPatchesLib`、`SmBiosTableLib`、`ConfigurationMapHelperLib`、`ArmSmmuDetachLib`；Components：`DisplayReEnablerDxe`、`Applications/MassStorage` |
| A8 | https://github.com/Project-Silicium/Mu-Silicium/blob/main/Status.md （本机副本 `E:\rom\work\woa\upstream-research\_fetch\Status.md`，234 KB） | [RAW]+[LOCAL] | `tapas`（Redmi Note 12，SM6225）：Display ✅ / Internal Storage ✅ / Side Buttons ✅ / USB Host ✅ / USB Device ❌ / Mass Storage ❌ / **Windows Boot ✅** / Linux Boot ✅；`spes`（Redmi Note 11）同构且 **Windows Boot ✅** |
| A9 | https://github.com/edk2-porting/edk2-msm | [API] | "Broken edk2 port for Qualcomm platforms xD"；BSD-2-Clause；master；★2612；30,747 KB；pushed 2026-03-07；tags v2.0rc2… |
| A10 | https://github.com/edk2-porting/edk2-msm/blob/master/configs/sm6225.conf | [RAW] | 全文 2 行：`FD_BASE=0xCE000000`、`FD_SIZE=0x00700000` |
| A11 | https://github.com/edk2-porting/edk2-msm/tree/master/Silicon/Qualcomm/sm6225 | [API] | `AcpiTables/{FADT,GTDT,MADT}.{aml,dsl}`、`Include/Configuration`、`Library/{MsPlatformDevicesLib, PlatformMemoryMapLib, PlatformPeiLib, PlatformPrePiLib, SOCSmbiosInfoLib}`、`sm6225.dec` |
| A12 | https://github.com/edk2-porting/edk2-msm/tree/master/Platform/Qualcomm/sm6225 | [API] | `sm6225.dsc`、`sm6225.fdf`、`Apriori.fdf.inc`、`dxe.fdf.inc` |
| A13 | https://github.com/edk2-porting/edk2-msm/blob/master/.gitmodules | [RAW] | tianocore/edk2 pin `5801910013757bd626f67ed77eea6c16a176eebf`；edk2-platforms pin `d8232e8816fafb875a3656dda788b6681bc25149`；`Platform/EFI_Binaries`→edk2-msm-binary；simple-init(GPL)；tools/Installer |
| A14 | https://github.com/microsoft/mu_tiano_platforms | [API] | "Project Mu Virtual Platform Firmware"；main；`Platforms/` **仅** `QemuArmVirtPkg`、`QemuQ35Pkg` |
| A15 | https://github.com/microsoft/mu_plus/tree/main | [API] | 包：AdvLoggerPkg/HidPkg/MfciPkg/MsApplicationPkg/MsCorePkg/MsGraphicsPkg/MsWheaPkg/PcBdsPkg/TpmTestingPkg/UefiTestingPkg/XmlSupportPkg（**无 Qcom**） |
| A16 | https://github.com/microsoft/mu_basecore | [API] | "Project Mu BaseCore"；默认分支 `release/202608`；含 `BaseTools`、`MdePkg`、`MdeModulePkg`、`ArmPkg`、`ArmPlatformPkg`、`FatPkg`、`SecurityPkg`… |
| A17 | https://github.com/WOA-Project/mu_andromeda_platforms | [API] | "Project Mu UEFI Firmware for Surface Duo Devices"；BSD-2；★186；`Platforms/{AndromedaPkg, MbedTlsPkg, OpensslPkg, QcomModulePkg, SurfaceDuo1Pkg, SurfaceDuo2Pkg, SurfaceDuoACPI}`；`Silicon/QC`；**旧 URL `WOA-Project/SurfaceDuoPkg` 现 302 到这里** |
| A18 | https://github.com/Project-Aloha/mu_aloha_platforms | [API] | "Port of mu_andromeda_platforms for other qualcomm based devices"；BSD-2；★240；`Platforms/{AndromedaPkg, CranePkg, IstariPkg, KaanapaliPkg, KailuaPkg, KodiakPkg, KonaPkg, MooreaPkg, NapaliPkg, NazgulPkg, RennellPkg, SurfaceDuo1Pkg, SurfaceDuo2Pkg, WaipioPkg, WarlockPkg}`；**无 Divar/SM6225** |
| A19 | https://github.com/Project-Aloha/mu_aloha_platforms/blob/main/Platforms/KodiakPkg/Kodiak.dsc | [RAW] | 顶部 Secure Boot keystore 原文：`WOAMSMNILE-PK.der`、`MicCorKEKCA2011_2011-06-24.der`、`microsoft_corporation_kek_2k_ca_2023.der`、`MicWinProPCA2011_2011-10-19.der`、`windows_uefi_ca_2023.der`、`MicCorUEFCA2011_2011-06-27.der`、`microsoft_uefi_ca_2023.der`、`microsoft_option_rom_uefi_ca_2023.der`、`Artifacts/Aarch64/DefaultDbx.bin` |
| A20 | https://github.com/WOA-Project/SurfaceDuo-Guides | [API]+[RAW] | 安装/状态文档目录；`WindowsCompatibility.md`、`InstallWindows.md`、`Terminology.md`（BMR/SFPD 定义） |
| A21 | https://github.com/KernelZero123/UEFI-xun | [API] | 描述 "Mu-Silicium UEFI for the Redmi Pad SE (xun, **SM6225**)"；**默认分支 `mu-pure`**；pushed 2026-11-03 |
| A22 | https://github.com/xVanTuring/uefi-tb128fu | [API] | 描述 "Mu-Silicium UEFI for the Lenovo Xiaoxin Pad 2022 (TB128FU, **SM6225**) with UniXNU and DarwinBoot"；BSD-2；分支 `tb128fu`；pushed 2026-11-19（本机树的来源） |
| A23 | https://github.com/WOA-Project 组织仓库一览 | [API] | ★数：SurfaceDuo-Guides 380、mu_andromeda_platforms 186、Lumia950XLPkg 381、Qualcomm-Reference-Drivers 185、WOA-Deployer 92、WOA-Deployer-Lumia 485、WoA-Installer-Rpi 836 |

## B. 同 SoC 的 Lenovo 配置（edk2-msm，作为对照）

| # | 证据 | 类型 | 事实 |
|---|---|---|---|
| B1 | https://github.com/edk2-porting/edk2-msm/blob/master/configs/devices/tb371fc.conf | [RAW] | `SOC_PLATFORM="SM8250"`、`VENDOR_NAME="Lenovo"`、`BOOTIMG_HEADER_VERSION=1`、`SPLIT_DSDT=true`、`USE_IASL=true` |
| B2 | https://github.com/edk2-porting/edk2-msm/blob/master/configs/devices/tb-9707f.conf | [RAW] | 同上（Lenovo Legion Y700，SM8250） |
| B3 | https://github.com/edk2-porting/edk2-msm/tree/master/Platform/Lenovo | [API] | **只有 `sm8250`** ⇒ SM6225 的联想机型零记录 |
| B4 | 本机 `E:\rom\work\woa\woa-research\out\_tb371fc.conf`、`_tb-9707f.conf`、`_sm7125.conf`、`_miatoll-huaxing.conf` | [LOCAL] | 上述 raw 的落地副本 |
| B5 | https://github.com/edk2-porting/edk2-msm/blob/master/configs/devices/spes.conf | [RAW] | **`SOC_PLATFORM="SM6225"`**、`VENDOR_NAME="Xiaomi"`、`BOOTIMG_HEADER_VERSION=1` ⇒ 证明 `spes`（Redmi Note 11）确为 SM6225，与 `Mu-Silicium/Status.md` 的 `Windows Boot ✅` 是同一条 |
| B6 | Mu-Silicium `Resources/Configs/{tapas,spes,fog,a52q}.toml`（raw 直读） | [RAW] | `tapas/spes/fog` 三份均 `base = 0x5FC00000` + `header_version = 1`；`a52q` 为 `0x9FD00000` ⇒ 我们 `tb331fc.toml` 与同族三份**逐字同参** |

## C. 微软文档（bootmgfw / ACPI / 部署顺序 / Win11 门槛）

| # | 证据 | 类型 | 用到的原文要点 |
|---|---|---|---|
| C1 | https://learn.microsoft.com/en-us/windows-hardware/drivers/bringup/acpi-system-description-tables | [DOC] | Windows 用 EFI system table 找 RSDP（ACPI 5.0 §5.2.5.2）；RSDT 必须指向 **FADT、MADT、（可选 CSRT）、DBG2、BGRT、FPDT、DSDT、（可选 SSDT）**；ARM 需 GTDT；ARM MADT 里 GIC/GICD 结构、boot CPU 第一；**"Microsoft requires a debug port on all systems"（DBG2）**；hardware-reduced 平台需 FADT `HARDWARE_REDUCED_ACPI` bit20 |
| C2 | https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/bcdboot-command-line-options-techref-di | [DOC] | UEFI 下 bcdboot 把 boot 文件拷到 **`\Efi\Microsoft\Boot`** 并在同分区建 BCD store（模板 `%WINDIR%\System32\Config\BCD-Template`）；默认会写 NVRAM 条目，**用 `/s` 则不写**，转而依赖固件默认路径：「By the UEFI 2.3.1 spec, the default firmware settings should open the file: `\efi\boot\bootx64.efi`」 |
| C3 | https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/capture-and-apply-windows-using-a-single-wim | [DOC] | 顺序原文：`diskpart /s CreatePartitions-UEFI.txt` → `dism /Apply-Image /ImageFile:… /ApplyDir:W:\` → `W:\Windows\System32\bcdboot W:\Windows /s S:` → 拷 `winre.wim` + `reagentc /Setreimage` |
| C4 | https://learn.microsoft.com/en-us/windows/whats-new/windows-11-requirements | [DOC] | Win11 硬件要求原文：System firmware **UEFI, Secure Boot capable**；**TPM version 2.0**；内存 4 GB；存储 64 GB |
| C5 | https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/windows-boot-issues-troubleshooting | [DOC]（经 learn 搜索 API 摘要） | UEFI 机器启动第 2 阶段：Windows Boot Manager = **`\EFI\Microsoft\Boot\bootmgfw.efi`** |
| C6 | https://learn.microsoft.com/en-us/windows-hardware/drivers/bringup/efi-rng-protocol | [DOC]（经 learn 搜索 API 命中） | RNG 协议存在；但**没有**任何「bootmgfw 必需」字样（见报告 §5「未找到」） |
| C7 | `https://learn.microsoft.com/api/search?search=…` | [DOC API] | 本会话用它替代坏掉的 web_search 做文档定位（返回 JSON，可点进原文） |

## D. 本机文件（第一手证据）

| # | 路径 | 事实 |
|---|---|---|
| D1 | `E:\rom\work\woa\tb331fc\uefi-tb128fu\` | 只有 `Platforms\Lenovo\tb331fcPkg\`（18 文件）与 `Resources\`（`Configs\tb331fc.toml` 534 B、`DTBs\tb331fc.dtb` 1,290,690 B） |
| D2 | `…\tb331fcPkg\tb331fc.dsc` | `!include DivarPkg/DivarPkg.dsc.inc`；`SOC_TYPE=1`（SM6225-AD）；`USE_CUSTOM_DISPLAY_DRIVER=0`；`PcdSystemMemoryBase 0x40000000`；栈 `0x5FF90000`/0x40000；FB `1200×1920×32`；`PcdPlatformType="LA"` |
| D3 | `…\Resources\Configs\tb331fc.toml` | `[uefi_fd] base=0x5FC00000 size=0x300000`；`kernel_compression="gzip"`；`append_dtb=true`；`header_version=1`（与上游 tapas/fog 同参） |
| D4 | `…\tb331fcPkg\Include\DXE.inc` | 40+ 条 `INF Binaries/tapas/QcomPkg/Drivers/*`（UFSDxe、ClockDxe、VcsDxe、DALSYSDxe、PmicDxeLa、QcomChargerDxeLA、UsbFnDwc3Dxe、UsbDeviceDxe、UsbConfigDxe、UsbMsdDxe、TzDxeLA、ScmDxeLA、ShmBridgeDxeLA、RngDxe、DDRInfoDxe、TsensDxe、ButtonsDxe…）；注释「Use Binary Version of these two Drivers to Make UFS work correct」（指 DiskIoDxe/PartitionDxe） |
| D5 | `…\tb331fcPkg\Include\APRIORI.inc` | APRIORI DXE 顺序：DxeMain→Pcd→EnvDxe→Runtime/CPU/GIC/Timer→Smem/DAL/HWIO/ChipInfo/PlatformInfo/HALIOMMU/GLink/ULog/Npa/Vcs/Clock/ShmBridge/SCM→Disk/UFS/Fat→Variable→TLMM/SPMI→Pmic/PIL→BDS→I2C/ADC/UsbPwrCtrl/Charger/UsbFn→Xhci→USB→UsbMsd/UsbDevice/UsbConfig→Buttons/Tsens→SimpleFb→GPI/Hash/Cipher/Mac/RNG/DDRInfo→Console |
| D6 | `…\tb331fcPkg\AcpiTables\AcpiTables.inf` | `[Binaries]`: `DSDT.aml`、`Common/SSDT.aml`、`Divar/APIC.aml`、`Divar/FACP.aml`、`Divar/GTDT.aml`、`Divar/PPTT.aml`；而目录里**只有 `DSDT.aml`（3,734 B）** ⇒ 缺 5 个 |
| D7 | `E:\rom\work\woa\build-v5\build.log` | 「DEBUG rc=0 elapsed=133s」「PROGRESS - Success」「0048 Images Verified」「Log file … /root/woa/uefi-tb128fu/Build/BUILDLOG_tb331fcPkg.txt」；编译路径含 `Silicon/Qualcomm/DivarPkg`、`Silicon/Qualcomm/QcomPkg`、`Silicon/Silicium/SiliciumPkg`、`Mu_Basecore`；产物 `Mu-tb331fc-v5-release.img` 1,234,944 B（2026-11-23 23:41） |
| D8 | `wsl -l -q` 输出 + `wsl -e bash` | 有 `Ubuntu` 发行版；执行报 `WSL2: ERROR_PATH_NOT_FOUND`（`ext4.vhdx` 挂载失败）⇒ 当前无法在 WSL 里重编 |
| D9 | `E:\rom\work\woa\acapi_tmp\src\` | `DSDT_Minimal.asl`（仅 8×`ACPI0007` CPU）、`AcpiTables.inf`（DSDT/SSDT/APIC/FACP/GTDT/PPTT）、`tapas-DSDT-xhci.dsl`、`tapas-dsdt-xhci.diff`、`tapasPkg/{tapas.dsc,tapas.fdf}` |
| D10 | `E:\rom\work\woa\acapi_tmp\src\tapasPkg\tapas.dsc` | 与 tb331fc.dsc 同构（`!include DivarPkg/DivarPkg.dsc.inc`、`SOC_TYPE=1`、FB 1080×2400、SMBIOS Redmi Note 12 4G）⇒ 我们的设备包是照 tapas 抄的 |
| D11 | `E:\rom\work\woa\otg-driver\patch\tree\Platforms\Lenovo\tb331fcPkg\Drivers\Tb331fcOtgDxe\Tb331fcOtgDxe.c` | 26,810 B 自写 OTG DXE 驱动 + `tb331fc-otg-wiring.patch`(795 B) |
| D12 | `E:\rom\work\woa\upstream-research\REPORT.md`（269 行）+ `_fetch\`（`Status.md` 234 KB、`XT_tb128fu.toml`、`XT_BootShim.S`、`Sec.c`…） | 前任会话已建的知识库：Decision 表 C1–C12、issue #2096/#1745/#2163/#2182 归纳、BootShim 字节级结构、gzip 形态风险 |
| D13 | `E:\rom\work\woa\dnsproxy.py` → `E:\rom\work\of-ci\tmp\dnsproxy.py` | pinned A 记录：`github.com`→20.205.243.166 等；`raw.githubusercontent.com`→185.199.108.133；用法 `Invoke-WebRequest -Proxy http://127.0.0.1:18080` |
| D14 | 只读目录（本会话未写）：`w1-v11\`（out/scripts）、`win-assemble\`、`payload-forensics\`（out/scripts）、`of-clean\` | 仅列目录，未改动 |

## E. 检索无效/受限记录

| # | 现象 | 处理 |
|---|---|---|
| E1 | `web_search` 四个查询全部落到 keyless Bing fallback，返回微软官网/雪球 MU 股票等噪声（另有提示：native search 路由不支持或 29s 超时） | **未采信任何 web_search 结论**；改用 learn 搜索 API + GitHub API |
| E2 | GitHub REST 限额 60/h：13:19 前后用尽，`403`，reset 2026-11-26T14:21:54+08:00 | 之后改用 raw.githubusercontent（不经 API）与已有 local 副本；`Device-Binaries` 内容未验证 |
