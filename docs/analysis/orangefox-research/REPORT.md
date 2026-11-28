# 调研报告：TB331FC（khaje / SM6225-AD）第三方 Recovery 可行性 & 自定义 UEFI 作为引导新通道

> 日期：2026-11-21 · 性质：纯调研，未改任何仓库、未碰设备
> 输入底座：本机 2026-10/11 实测结论（ABL recovery 原厂签名白名单、`fastboot boot` unknown command、9008 全套、自编 Mu-tb331fc.img 已产出）
> 证据等级标注：【实测】= 本机已验证 ·【上游文档】= 项目源码/官方文档逐字核对 ·【社区帖子】= 社区发布内容 ·【推断】= 由证据推演

---

## 0. 一页结论表

| # | 问题 | 结论 | 证据等级 | 关键依据 |
|---|---|---|---|---|
| 1 | Mu-Silicium / Renegade UEFI 能不能引导 Linux / Android payload？ | **能引导"任何 EFI PE/COFF 应用"**：BDS 走 MsBootPolicy → 固定路径 `\EFI\BOOT\BOOTAA64.EFI`（UFS/USB 的首个 FAT）。不能直接解析 Android boot.img；但**本机原厂内核自带 EFI stub**（`CONFIG_EFI=y/CONFIG_EFI_STUB=y`），所以 GRUB2 arm64-efi → kernel Image + OF ramdisk + DTB 三连可行。Renegade 系 UEFI 引导 mainline Linux 有 Lumia 先例 | 【实测】内核配置；【上游文档】Mu 源码；【社区帖子】Lumia |
| 2 | OrangeFox 上游有没有 khaje/SM6225 支持？ | **有，且是官方一级支持**：OF 官方统一支持 topaz/tapas/sapphire/creek（Redmi Note 12/13 4G 等，同 SM6225-AD），R12.0 stable 在役，支持 A13–16 解密；recovery.img 100MB 与本机 recovery 分区同尺寸。小米同 SoC 能刷进第三方 recovery ⇒ **ABL recovery 白名单是联想 OEM 自加，不是 khaje 平台固有** | 【上游文档】orangefox.download 设备页+release JSON |
| 3 | 社区有没有人在 khaje / 小新Pad2024 上做成过 TWRP/OF？ | **没有**。GitHub 只有移植树（yxyyds666/TB331FC-TWRP、chkndrp/sm6225ad-recovery），无任何"能在 TB331FC 上启动"的实证；酷安 0 成案（weiPluto 只做过 GSI）；上代小新 Pad Plus 有 OF 成案，反衬本代 ABL 之墙 | 【社区帖子】+【实测】本机历次被拦 |
| 4 | UEFI MassStorage + fastbootd 能覆盖 recovery 的哪些用途？ | OrangeFox 六大典型用途中，**五项有替代通道**（刷镜像/备份恢复/root/清data/文件管理，含 MassStorage 暴露 UFS LU0 整盘）；仅"直接刷 recovery zip"和"解密 data 的 GUI 便利"没有对等替代 | 【上游文档】MassStorage.c 源码；【实测】9008/fastbootd/root 链 |
| — | 下一步建议 | **C → B**：先真机验证 UEFI（只能 `fastboot flash boot`，不能 `fastboot boot`，建议刷 b 槽）；UEFI 一旦能出菜单，B 路线成本骤降——纯文件放置（GRUB+Image+ramdisk+dtbo 合并后的 DTB），无需重编 UEFI | 【推断】（建立在上述实测+上游文档之上） |

**一句话总结**：UEFI 是一条绕开 ABL recovery 白名单的**结构性新通道**，而且因为原厂内核自己就带 EFI stub，它比想象中便宜——不需要 LinuxLoader，只要 UEFI 能起来、能认 USB/UFS 的 FAT，一个 GRUB 就能把 OrangeFox 的 kernel+ramdisk 点火。

---

## 1. 问题一：Mu-Silicium / Renegade UEFI 的引导机制与 payload 能力

### 1.1 BDS 实际机制（逐行读源码的结论）【上游文档】

来源：[Project-Silicium/Mu-Silicium](https://github.com/Project-Silicium/Mu-Silicium)（main 分支，2026-11 快照），关键文件均已逐字核对：

引导链组装（自顶向下）：

```
tapas.dsc → DivarPkg.dsc.inc → QcomPkg.dsc.inc → SiliciumPkg.dsc.inc
```

- **BDS 主体**：`MdeModulePkg/Universal/BdsDxe/BdsDxe.inf` + `PcBdsPkg/MsBootPolicy/MsBootPolicy.inf`（mu_plus release/202608）+ 前端 `SiliciumPkg/Applications/UFPLoader`（UEFI Front Page）。
- **引导项注册**（`Silicon/Silicium/SiliciumPkg/Library/MsBootOptionsLib/MsBootOptionsLib.c`）：

```c
RegisterFvBootOption (&gMsBootPolicyFileGuid, L"Internal Storage", (UINTN)-1, LOAD_OPTION_ACTIVE, (UINT8 *)"SSD", ...);
RegisterFvBootOption (&gMsBootPolicyFileGuid, L"USB Storage",      (UINTN)-1, LOAD_OPTION_ACTIVE, (UINT8 *)"USB", ...);
RegisterFvBootOption (FixedPcdGetPtr (PcdUfpLoaderFile), L"FFU Mode", (UINTN)-1, LOAD_OPTION_HIDDEN, ...);
// + 平台项（QcomPkg）：一个隐藏的 "Mass Storage"（LOAD_OPTION_HIDDEN）
```

- **MsBootPolicy 的动作**（[mu_plus PcBdsPkg/MsBootPolicy/MsBootPolicy.c](https://github.com/microsoft/mu_plus/tree/release/202608/PcBdsPkg/MsBootPolicy)）：`MsBootHDD` = 枚举所有**非 USB** 的 `gEfiSimpleFileSystemProtocol` 句柄（即 UFS/eMMC 上的 FAT 分区），对每个句柄直接 `EfiBootManagerBoot`；`MsBootUSB` 同理只过滤 USB，且带 6 秒"USB 二次枚举"宽限。**没有 Windows/Linux 专属逻辑**——把句柄设备路径交给 UefiBootManagerLib 后，走的正是 UEFI 标准的可移动介质默认路径 `\EFI\BOOT\BOOTAA64.EFI`。
- 这就是 WOA 手机圈的标准玩法：装 Windows ARM 时把 `bootmgfw.efi` 复制成 ESP 的 `\EFI\Boot\bootaa64.efi` 即可被这些 UEFI 引导——**同一个入口天然接受任意 EFI 应用**（GRUB、efilinux、systemd-stub、甚至直接一个带 EFI stub 的 Linux 内核）。
- **组件佐证**：`SiliciumPkg.dsc.inc` 的 [Components] 里完整包含 `UsbBusDxe / UsbKbDxe / UsbMassStorageDxe / FatPkg(EnhancedFatDxe) / PartitionDxe / EmmcDxe / SdDxe` —— USB 大容量存储、USB 键盘（菜单导航）、FAT/GPT 解析全都在固件里。

**结论（问题一上半）**：Mu-Silicium 的 BDS **没有** LinuxLoader/efilinux 这类"Linux 专用 loader"，也不解析 Android boot.img；但它引导任意 `\EFI\BOOT\BOOTAA64.EFI` 的机制是通用的。payload 能力 = 一切 PE/COFF EFI 应用。【上游文档】

### 1.2 决定性新事实：本机原厂内核自带 EFI stub【实测】

来源：`E:\rom\work\port_tools\TB331FC-Kernel-main\config.gz`（原厂 ZUI16 内核 /proc/config.gz 存档，gzip 解包后 6953 行）：

```
CONFIG_EFI=y
CONFIG_EFI_STUB=y
CONFIG_EFI_GENERIC_STUB=y
CONFIG_EFI_PARTITION=y
CONFIG_EFI_PARAMS_FROM_FDT=y
CONFIG_EFI_EARLYCON=y
# CONFIG_EFI_ARMSTUB_DTB_LOADER is not set
# CONFIG_EFI_GENERIC_STUB_INITRD_CMDLINE_LOADER is not set
# CONFIG_KEXEC is not set  /  CONFIG_KEXEC_FILE is not set
```

含义：

1. **原厂 android13-5.15 内核的 `Image` 本身就是合法的 PE/COFF EFI 应用**（EFI stub），可以被任何 UEFI `LoadImage/StartImage` 直接加载。Android 时代以为"Android 内核不能走 EFI"的惯例在这台机器上不成立——GKI 内核带全 EFI 支持。
2. `CONFIG_EFI_PARAMS_FROM_FDT=y`：内核从 DTB 取 EFI 参数；**DTB 必须由 loader 提供**（见 1.4 的 GRUB `devicetree` 命令）。
3. initrd 走 EFI `LOAD_FILE2` 协议（GRUB ≥2.06 arm64-efi 的 `initrd` 命令默认实现）——`..._INITRD_CMDLINE_LOADER is not set` 只意味着不支持 `initrd=` 内核参数，不影响 GRUB 方式。
4. KEXEC 关闭与此路线无关（那是"先进系统再 kexec recovery"的死路，UEFI 路线绕开它）。

**推论（问题一下半）**：`Mu UEFI → BOOTAA64.EFI(GRUB2) → linux /Image + initrd /ramdisk.cpio.gz + devicetree /vb_dtb.dtb` 在机制上是通的。OrangeFox 的 kernel+ramdisk 从我们自己的 `dsshhgg/TB331FC-TWRP`（fox-12.1）recovery.img 解包即得（本地 `work\port_tools\TB331FC-OrangeFox\`）。

### 1.3 Renegade / Mu 系 UEFI 引导 Linux 的实证【社区帖子】

- **Lumia 系列（Renegade Project 血统）**：[Mainline4Lumia](https://mainline4lumia.github.io)（组织 [Mainline4Lumia](https://github.com/Mainline4Lumia)）长期维护 Lumia 950/950 XL 的 mainline Linux，走 Renegade 系 UEFI → EFI loader → mainline kernel；[KorelisLabs/lumia-1520-mainline](https://github.com/KorelisLabs/lumia-1520-mainline)（2026-11 仍在更新）描述为 "Mainline Linux / postmarketOS for the Nokia Lumia 1520 — display, touch, USB, SSH working"。这些设备与 TB331FC 同为"Android 时代高通 SoC + 第三方 Mu/Renegade UEFI"结构，证明**该结构引导 Linux 内核是有人做成过的**（未在本机复验，属先例证据）。
- **同仓库（Mu-Silicium）的近亲实证**：WOA-Project 生态用同一 MsBootPolicy 链在几十台 Android 手机上引导 Windows（BOOTAA64 路径），tapas（本机同 SoC）就在 Mu-Silicium 支持列表里——`fastboot flash boot` Mu-tapas/topaz 镜像后能进 Windows 安装，是本仓库已经在 SM6225-AD 上验证过的固件行为。【上游文档】
- **没有找到**"Mu-Silicium/Renegade UEFI 引导 **Android recovery**"的直接先例（搜索 GitHub API `khaje/efilinux/lumia mainline/Mu-Silicium linuxloader` 等组合，无命中）——Android recovery via UEFI 属【推断】，无先例背书。

### 1.4 从 UEFI 到 OrangeFox 的完整工程链（供下一步排期）【推断】

```
[现有] Mu-tb331fc.img ──fastboot flash boot──> ABL LinuxLoader(boot 路径无 recovery 白名单) 
      ──> Mu UEFI 菜单 ──> "USB Storage"/"Internal Storage" 
      ──> FAT:\EFI\BOOT\BOOTAA64.EFI (= GRUB2 arm64-efi)
      ──> GRUB: linux /Image (原厂内核, EFI stub)
             initrd /ramdisk.cpio.gz (OF TB331FC recovery ramdisk)
             devicetree /tb331fc.dtb (vb_dtb.dtb + fdtoverlay 合并 dtbo 后)
             cmdline: androidboot.*/console 等按需补
      ──> 原厂内核以 recovery 身份起来 (显示=mdss 驱动自举, 触摸=novatek+dtbo)
```

要点与风险（全部可以在 PC 侧离线准备，除最后一步上机）：

1. **DTBO 合并必须在 PC 侧做**：dtbo 的 apply 是 bootloader 的职责，ABL 平时会做，GRUB 不会。用 `fdtoverlay` 把 `dtbo.img` 里的 TB331FC overlay 合进 `vb_dtb.dtb` 再交给 GRUB（工具现成：dtc/fdtoverlay）。不合并的后果【推断】：触摸等外设可能失联。
2. **memory 节点**：本机 fdt0 的 memory 节点 reg=0（由 ABL 运行时填充）——EFI stub 会用 EFI 内存图回填 DTB memory 节点（`CONFIG_EFI_PARAMS_FROM_FDT` 配套逻辑），这正是 EFI stub 存在的意义，风险低【推断】。
3. **cmdline**：原厂 boot cmdline（`E:\rom\TB331FC\刷机包\...\vb_dtb.dtb` 的 /chosen + 我们的 UEFI 设备包报告 §4 记录）不含序列号，可直接沿用；OrangeFox init 需要的 `androidboot.*` 属性按 OF 树的默认要求补。
4. **ramdisk 格式**：OF ramdisk 是 gzip cpio，原厂内核 RD_GZIP 支持（recovery 本来就这么起）【实测背景】。
5. **UEFI 侧唯一可能要动的构建项**：当前 tb331fc.fdf 删掉了 FdtBlob 段（见 `work\woa\tb331fc\REPORT.md` §2），即固件里没有内置 DTB——但走 GRUB `devicetree` 命令就**不需要**改固件；只有想"无 GRUB 直启内核"时才要把它加回去。
6. **风险清单**【推断】：Mu UEFI 占用的内存区与内核 reserved-memory 是否全兼容（EFI stub 会保留自身区域，khaje DTB 保留区完整，理论冲突面小）；USB host 模式未验证（装 Windows 也依赖它，同一风险共享）；OF 触摸/显示在"没经过 ABL 而经过 UEFI"的状态下无先例。

---

## 2. 问题二：OrangeFox / TWRP 上游的 khaje（SM6225/bengal）支持

### 2.1 OrangeFox 官方：有，一级支持【上游文档】

来源：[orangefox.download 设备页](https://orangefox.download/device/65a5a3287ac2a93129dc9543)（页面内嵌官方 API JSON，逐字核对）：

- **设备名**：Xiaomi Redmi Note 12 4G / Redmi Note 13 4G（**topaz / tapas / sapphire / creek**），SoC 同为 SM6225-AD（骁龙 685，khaje）。
- **维护者**：DarthJabba9；统一树，R11.1 → R11.2(Beta) → R11.3(Stable) → **R12.0 Stable**（release id `69f5d0333ba4241a6c1e0965`，总下载 5.4 万+）。
- **R12.0 细节**：`OrangeFox-R12.0-topaz.zip` 71,347,643 B；**recovery.img 104,857,600 B = 0x6400000 = 100MB——与 TB331FC 的 recovery 分区尺寸一字不差**（khaje 平台的 recovery 分区几何一致）。
- **功能声明**："Supports topaz/tapas/sapphire/creek … Supports Android 13/14/15/16 decryption"；且官方 notes 明确警告：**"You cannot use fastboot boot. Do NOT even try it… flash recovery 需用 `fastboot flash recovery`"** —— 与本机"fastboot boot unknown command"互相印证：khaje 系 ABL（含小米版）普遍没有可用的 `fastboot boot`。
- 社区统一设备树：[chkndrp/device_xiaomi_sm6225ad-recovery](https://github.com/chkndrp/device_xiaomi_sm6225ad-recovery)（OFRP/TWRP/PBRP 三合一树，fox-12.1 分支，archived 但仍被 fork）。

### 2.2 TWRP 侧

- twrp.me 全站 403 反爬（curl 三种路径均 403/404），**官方 TWRP 是否收录 tapas 未能直接核实**【调研受限】；间接证据是 chkndrp 树同时带 `twrp/teamwin-recovery` topics，说明 TWRP 系（至少非官方构建）在 khaje 上有维护。
- 对本项目无实质影响：我们的 TWRP/OF 设备树 `dsshhgg/TB331FC-TWRP`（fox-12.1，本地 `work\port_tools\TB331FC-OrangeFox\`、`work\port_tools\TB331FC-TWRP-main\`）早已编出镜像，卡的从来不是树，是启动通道。

### 2.3 topaz 树对 TB331FC 移植的参考价值【推断】

| 维度 | 参考价值 | 说明 |
|---|---|---|
| SoC 初始化 / UFS / 驱动底座 | ★★★ | 同 SM6225-AD；OF-khaje 的显示/解密/FBE 路径可直接对照 |
| recovery.img 几何 | ★★★ | 100MB 同尺寸，说明 GKI 无内核 recovery（boot 提供内核）结构一致，TB331FC 同款 |
| A13–16 FBE 解密 | ★★ | OF tapas 的解密经验（metadata 凭据、keymaster）可搬到本机 GSI/A17 场景 |
| 面板/触摸 | ★ | 手机 1080×2400 vs 平板 1200×1920，触摸 IC 不同——**用我们自己的 TB331FC 树**，这块早解决 |
| **ABL 行为** | ★★★（反面佐证） | 小米 khaje 刷第三方 recovery 能起、`fastboot boot` 同样被禁 ⇒ **联想 ABL 的 recovery 白名单是 OEM 差异化配置，不是平台固有墙**——这同时解释了为什么"9008 降 ZUI15 abl 仍被拦"（ZUI15 abl 一样是联想签名链）：换哪版联想 ABL 都没用，绕过方向只能是非 recovery 分区通道（boot/UEFI） |

---

## 3. 问题三：社区里 khaje / 小新Pad2024 的 TWRP/OF 实战

### 3.1 GitHub（API 检索 `khaje`（79 仓）/ `TB331FC`/`sm6225 recovery` 等）【社区帖子】

| 仓库/项目 | 内容 | 状态 |
|---|---|---|
| [yxyyds666/TB331FC-TWRP](https://github.com/yxyyds666/TB331FC-TWRP) | TB331FC TWRP 树+Actions 编译，README 称"先刷我们的 vbmeta(flags 3) 再刷 recovery 可进" | 树在用；**其"可进"声明与本机 2026-10 实测冲突**（本机历次刷第三方 rec 一律回 fastboot，含对齐该 README 的尝试）——所谓 AVB 说法已被 ABL 白名单结论取代 |
| dsshhgg/TB331FC-TWRP（我们自己的发布） | fox-12.1，镜像编译成功 | 设备上进不去（白名单），自 10-18 未变【实测】 |
| [chkndrp/device_xiaomi_sm6225ad-recovery](https://github.com/chkndrp/device_xiaomi_sm6225ad-recovery) | 小米 khaje 系 OF/TWRP/PBRP 树 | 正常（针对小米机型） |
| [Farhad9790/khaje](https://github.com/Farhad9790/khaje)（khaje-unified 分支） | Shell 工具仓，2026-03 有过 khaje unified 动作 | 无 recovery 实证 |
| gitanillo87/TB331FC | 整机 LineageOS（深水区，需 extract blob） | 无 recovery/成品实证 |
| KorelisLabs/lumia-1520-mainline 等 | 非 khaje，问题一先例 | — |

**结论**：GitHub 上**没有任何"第三方 recovery 在 TB331FC 上启动成功"的公开实证**；所有现存仓都是移植树/工具，或声明与实测冲突。

### 3.2 酷安（coolapk.py 检索：`TB331FC`、`TB331FC TWRP`、`小新pad2024 twrp`、`小新pad recovery`、`小新Pad 2024 root`）【社区帖子】

- **TB331FC TWRP / 小新pad2024 twrp：0 结果**。`TB331FC` 全站仅 3 帖：weiPluto 的 HyperOS GSI 帖（[feed/73850847](https://www.coolapk.com/feed/73850847)，其技术记录《技术记录-踩坑与原理.md》本地有存档：内容是 GSI/蓝牙/相机/SELinux，**没有 recovery 方案**——前任也只论证了"不做 recovery，走 root+dmctl 在线改系统"这条路）；一个求 firehose mbn 的求助帖；一个泛工具合集帖。
- **对照样本**：上代 [小新 Pad Plus 有 OrangeFox](https://www.coolapk.com/feed/36454968)（Atomics，2022，内核 4.19）——说明联想平板生态做 recovery 是有先例的，本代做不成卡在 ABL 白名单（【实测】）而非社区没人尝试。
- 顺带发现的信号（与 recovery 无关但值得盯）：[feed/72059148](https://www.coolapk.com/feed/72059148)「小新pad2024 免bl root 真的成功了」（息流，2026-05）+ 网盘专员的"临时 root 免解 BL"系列帖——本机 BL 已官方解锁，此路对我们无增量价值，但说明社区对这台机器的玩法在往"绕 ABL/绕 BL"方向挤压，与我们 UEFI 路线同源。

### 3.3 XDA

web_search 后端（Bing 兜底）全程噪音，XDA 无法有效检索【调研受限】。鉴于该机为国内特供平板，XDA 有成案的概率本来就低；酷安 0 结果已具代表性。

---

## 4. 问题四：不做完整 recovery 时，MassStorage + fastbootd + 9008 的用途覆盖度

### 4.1 MassStorage 的真实能力【上游文档】

源码逐字核对（[QcomPkg/Applications/MassStorage/MassStorage.c](https://github.com/Project-Silicium/Mu-Silicium/tree/main/Silicon/Qualcomm/QcomPkg/Applications/MassStorage)）：

- 挂载的 LUN 是 **`gEfiUfsLU0Guid`——UFS 逻辑单元 0，即整块物理 UFS**（GPT、全部分区：boot/recovery/init_boot/super/userdata/persist/vbmeta…统统对 PC 可见，LU1–7 在代码里被注释掉未启用）。
- 交互极简：进入后屏显 "[Volume Up] Exit Mass Storage"，音量上退出；watchdog 关闭防中途复位。
- 前提条件（本机待验）：设备模式 USB 枚举正常（Binaries/tapas 同 SoC UEFI 驱动，`work\woa\tb331fc\REPORT.md` §5 风险 1 已标注）。
- **能力定位**：等于把手机变成一块"可被 Windows 磁盘管理器/dd 直接读写的裸盘"——备份/恢复任意分区不再需要 9008 的 XML 折腾，也不需要 root。

### 4.2 OrangeFox 典型用途逐项对照【实测】+【推断】

| OrangeFox 用途 | 现有替代通道 | 覆盖度 | 备注 |
|---|---|---|---|
| 刷 zip（ROM/模块/补丁包） | **fastbootd 刷逻辑分区**（system/product/system_ext，【实测】两年流程）+ 9008 整包 + debugfs 注入（rom-porting 方法论） | ⚠️ 部分覆盖 | zip 需先开包转镜像；比 OF 的"现场刷 zip"多 10–30 分钟工序 |
| 分区备份/恢复 | **9008 fh_loader 任意分区读写**（【实测】persist 案例）+ **MassStorage 整盘 dd**（【上游文档】待真机）+ root 后 `dd` | ✅ 完全覆盖 | MassStorage 若通，体验比 OF 还直接（PC 端 dd/WinHex） |
| 文件管理（/data/media） | root 后 adb/MTP（【实测】GSI+KSU 环境一直这么用） | ✅ 覆盖 | 无 GUI，但脚本化更强 |
| root（装 Magisk/KSU） | **KernelSU/APatch 修补 init_boot**（Playbook B，【实测】） | ✅ 完全覆盖 | 这本来就是"唯一活路"，从未依赖 recovery |
| 清 data / 格式化 | `fastboot -w`（【实测】）+ 9008 userdata_N 稀疏刷 | ✅ 完全覆盖 | |
| 解密 data（FBE 访问） | root 环境 vold/keymaster 凭据可达；GSI 全套流程已在用 | ⚠️ 部分覆盖 | 无 OF 的"一键解密浏览"便利 |
| adb sideload | 无（依赖 recovery 的 sideload 服务） | ❌ 无替代 | 但我们的发布物全部走 fastbootd/9008，sideload 从来不是需求 |
| 救砖兜底 | 9008（【实测】）+ 900E 转储取证 auto_900e.py（【实测】） | ✅ 完全覆盖 | 900E 现在还能读转储定位根因，比 OF 黑盒强 |

**结论（问题四）**：对本项目的真实工作流（移植/救砖/实验性 system），OrangeFox 六大用途里五项已有等价或更强通道；真正缺的只有"现场刷 zip"与"解密浏览"这两项便利功能。**如果 MassStorage 在真机上打通，recovery 的"分区手术"价值基本归零。**

---

## 5. 下一步建议（三选一）

### A. 死心，用现有通道组合
- 立场：9008 + fastbootd + root-adb + debugfs 已经覆盖 5/6 用途，UEFI 主线留给 Windows。
- 适用：如果 UEFI 真机验证失败，或没有兴趣再投入。
- 缺点：放弃了一条已被上游结构证明可走的新通道；"现场刷 zip"永远没有。

### B. 借 UEFI 引导链做 recovery（推荐，但排在 C 之后）
- 内容：UEFI 菜单出来后，在 USB FAT（或 UFS ESP）放 `BOOTAA64.EFI`=GRUB2 arm64-efi；GRUB 配 `linux /Image + initrd /ramdisk.cpio.gz + devicetree /tb331fc-merged.dtb`；物料全部离线可备（原厂内核【实测】带 EFI stub、OF TB331FC ramdisk 本地有、dtbo 合并用 fdtoverlay）。
- 成本：GRUB 可直接用发行版现成 arm64-efi 包；**不需要改 Mu-Silicium 构建**。真机试错风险低（失败=回 UEFI 菜单，不写分区）。
- 产出优先级建议：先证明"原厂内核能经 EFI stub 起来"（哪怕只到内核 panic/earlycon），再谈 OF 完整 UI。

### C. 先等 UEFI 真机验证（推荐的第一步；B 的前置）
- **注意：`fastboot boot` 在本机是 unknown command【实测】，任务书里"待真机 fastboot boot 验证"这条路径不存在**，OrangeFox 官方对同 SoC 小米机同样警告 `fastboot boot` 会砖。
- 正确姿势：`fastboot flash boot_b Mu-tb331fc.img` + `--set-active-slot b`（失败回滚= `--set-active-slot a`，或 9008 刷回 `boot_a.img` 原厂镜像，底牌齐备）。
- 验证清单：① UEFI 菜单是否出（SimpleFb 0x5C000000 帧 buffer 是否对）；② "USB Storage" 能否枚举 U 盘（同测 TopazOtgDxe 缺位影响）；③ MassStorage 能否在 PC 端看到整盘 UFS；④ USB 键盘/音量键菜单导航。

**最终建议：C →（通过后）→ B**。理由：B 的一切物料与机制证据都已闭合（内核 EFI stub【实测】、BOOTAA64 通道【上游文档】、Lumia 先例【社区帖子】），唯一未验的是 UEFI 本身能不能在这台机器上站起来——它同时服务 Windows 主线，投入不浪费；A 作为 B 失败后的默认归宿，无需现在决断。

---

## 附：证据源清单

| 类型 | 条目 |
|---|---|
| 本机实测 | 内核 config.gz（EFI stub）；ABL recovery 白名单、fastboot boot unknown command、9008/fastbootd/root 流程（tb331fc-flash-porting skill 底座）；`work\woa\tb331fc\REPORT.md`（UEFI 设备包） |
| 上游文档 | Mu-Silicium `SiliciumPkg.dsc.inc`、`MsBootOptionsLib.c`、`PlatformBootManager.c`、`PlatformBootOptions.c`、`QcomPkg.dsc.inc`、`MassStorage.c`（gh-proxy raw 逐字）；mu_plus `PcBdsPkg/MsBootPolicy/MsBootPolicy.c` |
| 官方发布 | [OrangeFox topaz/tapas 设备页](https://orangefox.download/device/65a5a3287ac2a93129dc9543)（R12.0 stable、100MB recovery.img、fastboot boot 禁令） |
| 社区帖子 | weiPluto [feed/73850847](https://www.coolapk.com/feed/73850847)；Atomics 小新PadPlus OF [feed/36454968](https://www.coolapk.com/feed/36454968)；免bl root [feed/72059148](https://www.coolapk.com/feed/72059148)；[chkndrp/device_xiaomi_sm6225ad-recovery](https://github.com/chkndrp/device_xiaomi_sm6225ad-recovery)；[yxyyds666/TB331FC-TWRP](https://github.com/yxyyds666/TB331FC-TWRP)；[Mainline4Lumia](https://mainline4lumia.github.io)；[KorelisLabs/lumia-1520-mainline](https://github.com/KorelisLabs/lumia-1520-mainline) |
| 调研受限 | twrp.me 403（官方收录未核实）；XDA 检索引擎噪音（未核实）；api.github.com 中途限流（`TB331FC` 定向搜索未跑完，但本地已知仓+khaje 全量搜索已覆盖） |
