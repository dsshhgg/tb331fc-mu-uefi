# REPORT-USB：TB331FC v8「USB Storage / Internal Storage 选了没反应」的失败层定位

- 对象固件：`D:\uefi_boot_b_release_v8.img`，3,153,920 B，SHA-256 `c30a651f3265dfd589442fdef447e5496dc1217e0ca84f10a2cb4d7d8612eea5`（本轮再次本地复算一致）
- 日期：2026-11-28 · 任务：t18（usb-boot，团队 tb331fc-wide-probe）
- 性质：**纯离线、只读**。未连接平板、未刷写、未执行任何 UEFI/SEC 代码、未写/未格式化 U 盘、未改镜像与源码、未产出任何可刷镜像，未给出 Install/Format/Flash 命令。

**证据等级标注**

| 标注 | 含义 |
|---|---|
| 【源码】 | 直读 Mu / mu_plus / SiliciumPkg 源码（本地副本）逐行得出，可复算 |
| 【PE 字符串】 | 直读 v8 解压后的内层 FV / 模块 PE 的 ASCII 或 UTF-16 字面量，可复算 |
| 【文件分析】 | 直读工作盘上的文件/二进制（哈希、BPB、BCD 结构、模块表） |
| 【推断】 | 以上证据 + 通用 UEFI 规范推导，**未上机** |
| 【未证】 | 无本地证据，只能上机或看屏幕 |

---

# 0. 结论速览

**Q1「USB Storage / Internal Storage 是什么语义？」**

**不是文件浏览器，也不是"打开某个卷"。** 它是 BDS 的一个**引导项**：选中 → `LoadImage` 一个固定 GUID 的 UEFI 应用 `MsBootPolicy`，并给它传 3 字节参数字符串（`"USB"` / `"SDD"`）→ 该应用 `EfiBootManagerConnectAll()` 后枚举 `gEfiSimpleFileSystemProtocolGuid` 句柄，按 USB / 非 USB 过滤、排序，**逐个卷**调用 `EfiBootManagerBoot`，最终由 `BmExpandMediaDevicePath()` 在**该卷根**上拼出 `\EFI\BOOT\BOOTAA64.EFI` 去加载。【源码】+【PE 字符串】双证（见 §3）。

**Q2「选了没反应」的失败层？**

可分辨的失败层共 9 层（§4.2 表）。**目前最强的假设不是"USB 软件栈坏了"，而是"U 盘在这份固件里根本没被枚举成文件系统"**（L3/L4），理由是三重否定证据：

1. v8 的**模块表里没有**板级 OTG 驱动 `Tb331fcOtgDxe`（GUID `3C7E1A54-…`，0 命中）；
2. v8 内层 FV 里 **`Tb331fcOtg` / `SC89601` / `FSA4480` / `RT1711` 四个字符串全部 0 命中**；
3. 该板 OTG 需要**三颗芯片**（SC89601D 升压 VBUS → FSA4480 通 D+/D- → RT1711H 给 CC 上 Rp），Android 侧由内核驱动完成，UEFI 侧无人做。

而 v8 的 USB**软件**栈（`XhciDxe`/`UsbBusDxe`/`UsbKbDxe`/`UsbMassStorageDxe`/`UsbConfigDxe`/`UsbPwrCtrlDxe`/`EnhancedFatDxe`）**齐全且在 APRIORI 里排在 BDS 之前**。【PE 字符串】【文件分析】

**Q3「零风险下一步？」**

先花 **90 秒**做三个免工具判读（U 盘 LED / 选中后是否冻结约 6 秒 / 菜单里是否有 `Power Off`、`Exit`），再决定要不要做 U 盘改造。**如果 U 盘根本没被枚举，bootonly 实验一个字节的信息量都不会增加**——所以必须"先分层、后造盘"，顺序写在 §5。

**关键提醒（本轮新发现，两条都会改变现场判读）**

- 屏幕上那段提示的**真实文案是 `Failed to Find an Operating System!`**（NoBootOS.bmp 的位图文字），v8 里**不存在** `Failed to boot Operating System` 这个字符串（ASCII/UTF-16 双搜为 −1）。见 §2.1。
- v8 的 **Power（确认）键映射是好的**：`BootManagerMenuApp` 里含 `Power Off` / `Exit` / `UEFI Misc Device` 三个**只有打了 `Boot-Manager.patch` 才会出现**的字符串 ⇒ 该补丁在 v8 里已生效。因此"选了没反应"**不能**归因于"Power 键不响应"。见 §2.2。

---

# 1. 证据底座

## 1.1 固件

| 项 | 值 | 来源 |
|---|---|---|
| v8 文件 | 3,153,920 B，SHA-256 `c30a651f…12eea5` | 复算一致 |
| Android boot header | v4，`kernel_size=3145840`，`ramdisk_size=0` | windows-v8-baseline |
| 内嵌 FD | 文件偏移 `0x1070`，`FvLength=0x300000`（3 MiB） | 同上 |
| 内层 FVMAIN | 5,574,664 B，SHA-256 `87b7e1e6…b342`，94 个 FFS，末尾余量 1,112 B | 同上 |
| 解压副本 | `work\woa\windows-v8-baseline\inner_fv.bin`（本轮所有模块/字符串取证都基于它） | 【文件分析】 |

## 1.2 v8 内与本题相关的模块（FVMAIN 相对偏移）

| FVMAIN 偏移 | 大小 | 模块 | 对本题的作用 |
|---|---|---|---|
| `0x3326E0` | 346,766 | **BdsDxe**（`6d33944a-ec75-4855-a54d-809c75241f6c`） | 含 `MsBootOptionsLib`（注册 `Internal Storage`/`USB Storage`）+ `UefiBootManagerLib` + `PlatformBootManagerUnableToBoot` |
| `0x295E20` | 90,160 | XhciDxe（APRIORI idx 52） | USB 主控 |
| `0x2ABE50` | 21,556 | UsbBusDxe（idx 53） | USB 总线 |
| `0x2B1288` | 15,922 | UsbKbDxe（idx 54） | USB 键盘 → ConIn |
| `0x2B50C0` | 13,380 | UsbMassStorageDxe（idx 55） | USB 大容量存储 |
| `0x3C3848` | 275,512 | MassStorage(app)（`fb14ecd8-…`） | **设备模式**把 UFS 暴露给 PC，不是浏览器 |
| `0x4080E0` | 76,934 | UsbConfigDxe（`ebf342fe-…`） | 端口/角色/VBUS 管理（见 §4.4） |
| `0x41AD68` | 66,660 | BootManagerMenuApp（`eec25bdc-…`） | 用户看到的菜单 |
| `0x42B1D0` | 318,524 | **MsBootPolicy**（`50670071-478f-4be7-ad13-8754f379c62f`） | 真正干活的那个 EFI 应用 |
| `0x478E10` | 6,708 | UFPLoader（`cc680c97-…`） | 前端设置页，与本问题无关 |

同时存在：`FatPkg/EnhancedFatDxe`（APRIORI idx 28）、`DiskIoDxe`(23)、`PartitionDxe`(24)、`UFSDxe`(27)、`UsbPwrCtrlDxe`、`UsbDeviceDxe`、`UsbMsdDxe`、`UsbfnDwc3Dxe`、`XhciPciEmulationDxe`、`ChargerExDxe`、`QcomChargerDxe`。【PE 字符串】

**不存在**：

- `Tb331fcOtgDxe`（GUID `3C7E1A54-9B2D-4E61-8F03-5A6D2C4B9E17`）—— FVMAIN 全表 0 命中；
- 字符串 `Tb331fcOtg` / `SC89601` / `FSA4480` / `RT1711` —— 0 命中；
- EFI Shell：`Internal UEFI Shell` / `Shell.efi` / `UEFI Interactive Shell` 全部 0 命中（与 windows-v8-baseline §2.1 一致）。

> **注**：`work\woa\otg-driver` 那一轮确实编出了 `Tb331fcOtgDxe.efi`（21,504 B）并装进了**另一份** FD（`fd-dxe-audit\str_otg.txt` 就是在有该模块的镜像上取证的，`FV+0x2DE0C0`）。**v8 不含它。** 这两件事不要混。

## 1.3 U 盘（只读实测，F:）

| 项 | 值 |
|---|---|
| 卷 | FAT32，BPB：`BytesPerSec=512`、`SecPerClus=64` ⇒ **簇 32,768 B**、`Reserved=33`、`NumFATs=2`、`TotSec32=122,879,937` ⇒ 60,000 MiB |
| `\EFI\BOOT\BOOTAA64.EFI` | 1,789,800 B，SHA-256 `d4956d30…85bc58`，PE32+ AArch64 Subsystem=10，**带 MS 签名**（`dir[4] security` 9,576 B） |
| `\EFI\Microsoft\Boot\bootmgfw.efi` | 1,789,800 B，SHA-256 **与之逐字节相同**（`d4956d30…85bc58`） |
| `\EFI\Microsoft\Boot\BCD` | 16,384 B，另有 `BCD.LOG` 16,384 B、`BCD.LOG1/2` 0 B |
| `\EFI\Microsoft\Boot\fonts\` | `segmono_boot.ttf` 45,828 / `segoen_slboot.ttf` 102,684 / `wgl4_boot.ttf` 50,056 |
| `\EFI\Microsoft\Boot\resources\` | `bootres.dll` 160,616 / `bootres_hci.dll` 102,248 |
| `\boot\boot.sdi` | 3,170,304 B |
| `\sources\boot.wim` | 468,933,976 B（ARM64 22621.1，index1=Windows PE，index2=Windows Setup） |
| **除 `sources\boot.wim` 外合计** | **12 文件 / 7,244,104 B = 6.909 MiB**（这就是 §5.1 bootonly 的素材总量） |

---

# 2. 三条先要纠正/确认的事实

## 2.1 【PE 字符串】屏幕那句提示的真实文案是 `Failed to Find an Operating System!`

v8 内层 FV 里有 3 个 BMP（都在 FFS 的 RAW 段里）：

| FVMAIN 偏移 | 大小 | 尺寸 | 内容（本轮解出来看过） |
|---|---|---|---|
| `0x4E6EB4` | 91,078 | 300×300 | 白框 "Si / 28.085" + `Project Silicium` ⇒ **BootLogo.bmp** |
| `0x4FD2BC` | 91,078 | 300×300 | 警告三角 `!` + **`Failed to Find an Operating System!`** ⇒ **NoBootOS.bmp** |
| `0x5136C4` | 251,078 | 500×500 | 平板线框图标 ⇒ **MassStorage.bmp** |

`Failed to boot Operating System` 在 v8 的 ASCII 与 UTF-16 里**都搜不到**（−1）；`No Operating System Found! Please make sure that an OS is Installed.` 只存在于 **BdsDxe**（`FV+0x385C74`），而它是 `DisplayBootGraphic(BG_NO_BOOT_OS)` **失败时**才走的文本兜底（`SiliciumPkg/Library/BootManagerLib/BootManager.c:211-215`）。

⇒ **判读含义**：

- 看到**带三角图标的图形提示** = 位图显示成功 = 走的是 `PlatformBootManagerUnableToBoot()` 的图形分支（`BootManager.c:211`），随后 `Stall(10 s)` → `ResetSystem(EfiResetShutdown)`（`:218-221`）——与"出现提示后约 10 秒自动关机"完全吻合。
- 若看到的是**纯文本** `No Operating System Found!…`，那说明位图没显示出来，属于另一种状态（BMP 段丢了）。
- 现场请**逐字**复核一次文案：`Find an` ≠ `boot`。如果不是这两个之一，说明机器上跑的不是这份 v8，全篇结论都要重来。

## 2.2 【PE 字符串】v8 的确认键是好的，菜单还多了两项

`BootManagerMenuApp`（`FV+0x41AD68`，66,660 B）里含三处**只有 `Boot-Manager.patch` 才会产生**的 UTF-16 字面量：

| 字面量 | FVMAIN 偏移 | 补丁出处 |
|---|---|---|
| `Power Off` | `0x429074` | `Boot-Manager.patch:42`（新增菜单项） |
| `Exit` | `0x428C34` | `Boot-Manager.patch:47`（新增菜单项） |
| `UEFI Misc Device` | `0x429154` | `Boot-Manager.patch:22`（改 `IgnoreBootOption`） |

同补丁最关键的一条是把 **`case 0x0102:`（高通 ButtonsDxe 的 `SCAN_SUSPEND`）当作确认键**（`Boot-Manager.patch:113-119`）。上述字符串证据说明补丁已编进 v8。

⇒ **"选了没反应"不是"按了没生效"**。而且这给了一条**现场 10 秒可查的指纹**：菜单里应当出现 **`Power Off`** 和 **`Exit`** 两项（列表末尾），且**不应**出现 `Internal UEFI Shell 2.0`（v8 没编 Shell，该项注册失败后被删，`MsBootOptionsLib.c:446-463`）。

> 若现场菜单里**没有** `Power Off` / `Exit` → 说明平板上的镜像不是这份 v8（或菜单不是 `BootManagerMenuApp`），**先停下来核对哈希**，后面的判读全部作废。

## 2.3 【文件分析】U 盘侧的"货物"是完好的

- `BOOTAA64.EFI` 与 `bootmgfw.efi` **逐字节相同**（同为 `d4956d30…85bc58`）⇒ 这就是 WOA 圈的标准做法：把 `bootmgfw.efi` 复制成 `\EFI\Boot\bootaa64.efi`，让固件的可移动介质默认路径捡到它。
- **BCD 结构完好**（本轮自写只读解析）：`regf` 头、序列号 285/285 一致、`root_cell=0x20`、`hive_bins_size=0x3000`、**3 个 hbin / 56 个 nk / 38 个 value cell**；`Objects` 下 8 个对象，含
  - `{9dea862c-5cdd-4e70-acc1-f32b344d4795}`（Windows Boot Manager 对象）
  - `{7619dcc9-fafe-11d9-b411-000476eba25f}`（Windows Boot Loader 对象）
  - 字面量 `WinPE ARM64 (M3 boot test)`、`\boot\boot.sdi`、`\sources\boot.wim`、`\windows\system32\boot\winload.efi`、`\windows`、`Windows Setup`、`en-US`
- **BCD 里没有写死卷**：`partition=`、`\Device\HarddiskVolume`、`HarddiskVolume`、`locate`、`ramdisk` 全部 0 命中 ⇒ 设备元素只能是"boot 设备"（相对本卷）。这与 `win-storage-plan\REPORT.md:394-400` 的结论一致，**意味着整棵树拷到任意 FAT 卷根就能用，不需要 bcdedit 改**。
- 32 KiB 簇：Windows 给 58.6 GiB FAT32 的默认值，属 FAT32 规范内；**【推断】** EDK2 `EnhancedFatDxe` 可正常挂载（WOA 社区通行做法），但**在本 FD 上未实机验证**。

⇒ 磁盘上的东西**不足以解释"没反应"**。问题在它之前的层。

---

# 3. Q1 —— 菜单项到底是什么语义

## 3.1 【源码】注册链：菜单项 = 一个指向 FV 内某个 EFI 应用的引导项

`work\woa\fd-dxe-audit\src\PcBdsPkg\Library\MsBootOptionsLib\MsBootOptionsLib.c`

```c
:26  #define MS_SDD_BOOT       L"Internal Storage"
:27  #define MS_SDD_BOOT_PARM  "SDD"
:28  #define MS_USB_BOOT       L"USB Storage"
:29  #define MS_USB_BOOT_PARM  "USB"
:30  #define MS_PXE_BOOT       L"PXE Network"
:31  #define MS_PXE_BOOT_PARM  "PXE"

:484 RegisterFvBootOption (&gMsBootPolicyFileGuid, MS_SDD_BOOT, (UINTN)-1, LOAD_OPTION_ACTIVE, (UINT8 *)MS_SDD_BOOT_PARM, sizeof (MS_SDD_BOOT_PARM));
:485 RegisterFvBootOption (&gMsBootPolicyFileGuid, MS_USB_BOOT, (UINTN)-1, LOAD_OPTION_ACTIVE, (UINT8 *)MS_USB_BOOT_PARM, sizeof (MS_USB_BOOT_PARM));
:486 RegisterFvBootOption (&gMsBootPolicyFileGuid, MS_PXE_BOOT, (UINTN)-1, LOAD_OPTION_ACTIVE, (UINT8 *)MS_PXE_BOOT_PARM, sizeof (MS_PXE_BOOT_PARM));
:487 RegisterFvBootOption (PcdGetPtr (PcdShellFile), INTERNAL_UEFI_SHELL_NAME, ...);   // 本 FD 无 Shell → 建失败 → 删
```

`RegisterFvBootOption`（`:402-467`）→ `CreateFvBootOption`（路径 = `FvFile(gMsBootPolicyFileGuid)` + `OptionalData`）→ `EfiBootManagerAddLoadOptionVariable`（`:435`）。`Position=(UINTN)-1` 会被 clamp 成"追加到末尾"（`win-storage-plan\REPORT.md:493-501` 已逐行核过）。

**⇒ 菜单里那两行的本质是：`Boot####` 变量 → `FvFile(50670071-…)` + OptionalData `"USB"` / `"SDD"`。**

## 3.2 【源码】选中之后：`MsBootPolicy` 做了什么

`work\woa\fd-dxe-audit\src\PcBdsPkg\MsBootPolicy\MsBootPolicy.c`

```c
:10  #define USB_DRIVE_SECOND_CHANCE_DELAY_S  6
:12  mDefaultBootSequence[] = { MsBootHDD, MsBootUSB, MsBootPXE4, MsBootPXE6, MsBootDone };
:19  mUsbBootSequence[]     = { MsBootUSB, MsBootDone };      // ← "USB Storage"
:28  mSddBootSequence[]     = { MsBootHDD, MsBootDone };      // ← "Internal Storage"

:614  switch (*Parameters) {
:615    case 'U': BootSequence = mUsbBootSequence; break;      // "USB"
:621    case 'S': BootSequence = mSddBootSequence; break;      // "SDD"
:636  EfiBootManagerConnectAll ();                            // 本链唯一的全连接点
:638  CleanLoadOptions (LoadOptionTypeBoot);

:667    case MsBootHDD:  ... SelectAndBootDevice (&gEfiSimpleFileSystemProtocolGuid, FilterNoUSB);  break;
:675    case MsBootUSB:
:681      Status = SelectAndBootDevice (&gEfiSimpleFileSystemProtocolGuid, FilterOnlyUSB);
:682      if (Status == EFI_NOT_FOUND) {                 // ← 只在这一种返回值下
:687        PauseToLetUsbDrivesEnumerateThroughHubs ();  //    暂停 6 秒（:563）
:688        Status = SelectAndBootDevice (&gEfiSimpleFileSystemProtocolGuid, FilterOnlyUSB);  // 再试一次
:710  GraphicStatus = SetGraphicsConsoleMode (GCM_NATIVE_RES);
:716  GraphicStatus = DisplayBootGraphic (BG_SYSTEM_LOGO);     // 退出前重画 Silicium logo
```

`SelectAndBootDevice`（`:314-404`）：

```c
:328  Status = gBS->LocateHandleBuffer (ByProtocol, ByGuid /*SimpleFileSystem*/, ..., &HandleCount, &Handles);
:342  FilterHandles (Handles, &HandleCount, ByFilter);
:344  if (HandleCount == 0) { return EFI_NOT_FOUND; }          // ← 关键分支，见 §4.2 L3
:349  SortHandles (Handles, HandleCount);
:352  for (Index = 0; Index < HandleCount; Index++) {
:367    if (MsBootPolicyLibIsDeviceBootable (Handles[Index])) {
:368      EfiBootManagerInitializeLoadOption (&BootOption, ..., L"MsTemp",
:374                                        DevicePathFromHandle (Handles[Index]), ...);  // ← 路径只到分区，无文件名
:387      EfiBootManagerBoot (&BootOption);
:388      Status = BootOption.Status;
:392      if (Status == EFI_SUCCESS) break;                    // 成功才 break，否则换下一个卷
```

过滤器定义（`:93-99` + `bmlib\MsBootPolicyLib\MsBootPolicy.c:49-62`）：

- `FilterOnlyUSB` = 设备路径里含 `MSG_USB_DP` / `MSG_USB_CLASS_DP` / `MSG_USB_WWID_DP` 之一才保留；
- `FilterNoUSB` = 反过来（UFS/eMMC/SD 上的 FAT 卷全部通过）。

**"路径只到分区"怎么变成 `\EFI\BOOT\BOOTAA64.EFI`？** 在 `EfiBootManagerBoot` 内部：
`work\woa\fd-dxe-audit\src\bm\BmBoot.c:2052` `BmGetNextLoadOptionBuffer()` → `:1745-1746` `BmGetNextLoadOptionDevicePath()` → 末尾是 `EndDevicePath` ⇒ `:1106 BmExpandMediaDevicePath()` → `:1133 NextFullPath = FileDevicePath (Handle, EFI_REMOVABLE_MEDIA_FILE_NAME);`

`EFI_REMOVABLE_MEDIA_FILE_NAME` 在 AArch64 下就是 `\EFI\BOOT\BOOTAA64.EFI`。

## 3.3 【PE 字符串】v8 侧的对照证据（全部落在预期模块里）

| 字面量 | 命中数 | 所在模块（FVMAIN 偏移） |
|---|---|---|
| `Internal Storage` | 1 | **BdsDxe** `0x38495C`（= `MsBootOptionsLib` 的字面量） |
| `USB Storage` | 1 | **BdsDxe** `0x384984` |
| `\EFI\BOOT\BOOTAA64.EFI` | **3** | BdsDxe `0x384CB4` / BootManagerMenuApp `0x429404` / **MsBootPolicy `0x477254`** |
| `MsTemp` | 1 | **MsBootPolicy** `0x476E64`（⇒ `SelectAndBootDevice` 的"临时引导项"代码确实编进去了） |
| `No Operating System Found!` | 1 | **BdsDxe** `0x385C74`（`PlatformBootManagerUnableToBoot` 的文本兜底） |
| `[Volume Up] Boot Manager`（ASCII） | 1 | **BdsDxe** `0x3840B4`（`ComboMessage`，超时期间显示在屏底） |
| `[Volume Up] Exit Mass Storage`（ASCII） | 1 | **MassStorage(app)** `0x4065D8` |
| `Power Off` / `UEFI Misc Device` | 各 1 | **BootManagerMenuApp** `0x429074` / `0x429154` |

⇒ v8 里 `Internal Storage` / `USB Storage` 这两个字面量**只出现一次**、且**只存在于 BdsDxe**，说明它们是"注册引导项时用的描述串"，**不是某个浏览器的标题串**。

## 3.4 语义结论（判定）

| # | 命题 | 判定 | 依据 |
|---|---|---|---|
| 1 | 菜单项 = 打开文件浏览器 | **否** | 【源码】全链无任何 `EFI_FILE_PROTOCOL` 目录枚举/列表 UI；【PE 字符串】v8 无 EFI Shell（`Internal UEFI Shell` 等 0 命中）；菜单项只是 `Boot####` |
| 2 | 菜单项 = 直接尝试 `\EFI\BOOT\BOOTAA64.EFI` | **是** | 【源码】§3.2 全链 + `BmBoot.c:1133`；【PE 字符串】三个模块各含该常量 |
| 3 | `USB Storage` = 只试 **USB 上的** SFS 卷 | **是** | 【源码】`mUsbBootSequence = {MsBootUSB}` + `FilterOnlyUSB`（`MsBootPolicy.c:19-22, 681`） |
| 4 | `USB Storage` 失败会回退到内部存储 | **否** | 【源码】`mUsbBootSequence` 只有一项，`MsBootDone` 即退出（`:643-707`） |
| 5 | `Internal Storage` = 只试 **非 USB** 的 SFS 卷（UFS 上所有 FAT 分区） | **是** | 【源码】`mSddBootSequence = {MsBootHDD}` + `FilterNoUSB`（`:28-31, 673`） |
| 6 | 两个菜单项都会去加载 `\EFI\BOOT\BOOTAA64.EFI` | **是** | 两者最终都走 `EfiBootManagerBoot(分区路径)` → `BmExpandMediaDevicePath` |
| 7 | `MassStorage` / `[Volume Up] Exit Mass Storage` 与本题无关 | **是** | 【PE 字符串】它是独立 app（`fb14ecd8-…`），做的是**设备模式**（把 UFS LUN 给 PC），没有浏览器、也不读 U 盘 |

**一句话**：

> 选 `USB Storage` ≠ "打开 U 盘"；它等于 **"对每一个带 USB 设备路径的 SimpleFileSystem 卷，尝试加载该卷根目录下的 `\EFI\BOOT\BOOTAA64.EFI`"**。所以"没反应"意味着：**要么一个这样的卷都没有，要么有卷但那个文件没被成功读出来/加载起来。**

---

# 4. Q2 —— "选了没反应"能落在哪些层，怎么区分

## 4.1 从"按下 Power"到"菜单重画"的完整执行链

```
[0] BootManagerMenuApp 收到 0x0102/Power
      └ BootFromSelectOption(选择项) → EfiBootManagerBoot(Boot####)
[1] LoadImage  FvFile(MsBootPolicy) + OptionalData "USB"        ← 读 FV 内 PE
[2] MsBootPolicyEntry: switch('U') → mUsbBootSequence
[3] EfiBootManagerConnectAll()                                  ← 连 UFS/USB 全部控制器与子设备
[4] LocateHandleBuffer(SimpleFileSystem) → FilterOnlyUSB
      ├ 句柄数 = 0 → EFI_NOT_FOUND → [4a] 6 秒暂停 → 再枚举一次 → 仍 0 → 返回 EFI_NOT_FOUND
      └ 句柄数 > 0 → SortHandles → 对每个卷：
[5]     EfiBootManagerBoot(分区设备路径)
          ├ BmExpandMediaDevicePath → FileDevicePath(卷, "\EFI\BOOT\BOOTAA64.EFI")
          ├ GetFileBufferByFilePath  ← 读文件（FAT 驱动 + USB 读盘）
          │    └ 失败 → FileBuffer=NULL → Status=EFI_NOT_FOUND → BootOption->Status → 换下一个卷（屏上无任何输出）
          └ 成功 → LoadImage(FileBuffer) → StartImage
               ├ LoadImage 失败 → 同上静默返回（BmBoot.c:2092-2131）
               └ StartImage 返回 → BootOption->Status = 返回值（BmBoot.c:2198-2200）
[6] MsBootPolicyEntry 收尾：SetGraphicsConsoleMode + DisplayBootGraphic(BG_SYSTEM_LOGO)（:709-719）→ 返回
[7] 回到 BootManagerMenuApp：BdsSetConsoleMode(TRUE) + DrawBootPopupMenu() ⇒ 菜单重画
      （若无按键进入菜单，则是 BDS 主循环继续下一项 → 最后 PlatformBootManagerUnableToBoot → NoBootOS.bmp → 10 s → 关机）
```

> 注：`[7]` 的两种走法解释了为什么同一个故障在"录像"里表现为 `NoBootOS → 关机`，在"手动选菜单"里表现为"菜单又回来了"。

## 4.2 失败层表（含每层"能不能看出来"）

| # | 失败层 | 具体机制 | 预期可见差异 | 为什么常常看不出来 | 当前证据指向 |
|---|---|---|---|---|---|
| **L0** | 确认键没送进 app | `ButtonsDxe` 发 `0x0102`，app 未映射 | 菜单完全不动、连"选中项"都不变 | —— | **已排除**：v8 有 `case 0x0102` 补丁的指纹字符串（§2.2）【PE 字符串】；该按键码本身已在真机验证过（skill `02-six-hardware-pitfalls-and-fixes.md` Pitfall 6） |
| **L1** | `MsBootPolicy` 没被 `LoadImage` | `FvFile(GUID)` 找不到 / PE 校验失败 | 菜单立刻回来（<0.3 s） | 无任何日志 | **低**：该模块在 FV 内、AArch64 Subsystem=10，是标准 FFS（【文件分析】） |
| **L2** | `ConnectAll` 挂死 / 超时 | ①`EnhancedFatDxe` 探测 **UFS LUN 4** 会永久挂死（skill Pitfall 5，真机实测过）②XHCI 连接不响应端口走超时重试 | **永久冻结在菜单**（不会自己回来，需长按电源）；或冻结数十秒后被看门狗重启 | 没有进度提示 | **已排除**：v8 的 `SiliciumPkg/Library/BootManagerLib/BootManager.c`（242 行）里**没有** `HideUfsLun4()`，overlay 也无该文件；但更关键的是——录像在 **26.88 s** 就到了 NoBootOS，说明默认链（内部→USB→PXE）**每一项都跑完返回了**，`ConnectAll` 没有挂死【推断】 |
| **L3** | **一个 USB SFS 句柄都没有** | ①口没供电（无 5V）②D+/D- 没通 ③控制器仍在 device 模式 ④枚举失败 ⑤有盘但 FAT 挂不上 | **冻结 ≈ 6 秒**（`PauseToLetUsbDrivesEnumerateThroughHubs`，`MsBootPolicy.c:10,682-692`）后菜单回来 | 6 s 是**唯一的"输出"**，且是负向信号 | **最可能**：v8 无板级 OTG 驱动（§1.2 三重否定）【PE 字符串】【推断】 |
| **L4** | 有 SFS 句柄但被过滤掉 | 设备路径里没有 `MSG_USB_DP/CLASS/WWID` | 同 L3（也是 6 s） | 同上 | 低：USB 大容量存储必然带 `MSG_USB_DP`【源码】 |
| **L5** | 有卷但读不到 `\EFI\BOOT\BOOTAA64.EFI` | 文件名大小写/FAT 读错误/文件被挪走 | **几乎瞬间**返回（无 6 s） | `GetFileBufferByFilePath` 失败只写 `BootOption->Status`，`BmBoot.c:2092-2131` 全是 DEBUG | 若 L3 被排除，则此层或 L6 优先 |
| **L6** | `LoadImage` 失败 | ①PE 不合法（机器类型/Subsystem）②内存不足 ③签名策略拒绝 | 同 L5（瞬间返回） | 同上；`SecurityStubDxe` 拒绝时只返回 `EFI_SECURITY_VIOLATION` | ①③基本排除：PE 头合法且带 MS 签名；`ENABLE_SECUREBOOT` 在 overlay 的 `tb331fc.dsc` 里没有定义（`DeviceBuild.py:158` 只是把它转发进构建环境），`SecureBootHandler` 整段被 `#if ENABLE_SECUREBOOT == 1` 编掉【文件分析】 |
| **L7** | `StartImage` 后 bootmgfw 自己失败 | BCD 解析 / WIM 缺失 / `winload` 失败 | **屏上会出现 Windows Boot Manager 的报错画面**（含 `File:` 行 + 状态码） | —— | 现场**没看到**任何 Windows 画面 ⇒ 说明还没到这一层 |
| **L8** | 到了 BDS 但压根没选中这一项 | `BootOrder` 被别的项挡在前面 | 与 L3 难分 | `BootOrder` 只能上机看 | 低：菜单里能看见这两项就说明它们**在** `BootOrder` 里（菜单只列 `BootOrder` 中的项） |

## 4.3 为什么"看不见"是结构性的，不是运气不好

1. **v8 是 RELEASE 构建**：`DEBUG()` 宏在 `MDEPKG_NDEBUG` 下整体编译掉，且 RELEASE 用 `BaseSerialPortLibNull`（无串口）。只有 DEBUG 版才有 `FrameBufferSerialPortLib` 把日志打在屏上。
2. **这条链上所有诊断都走 DEBUG**：`MsBootPolicy.c` 的 `"No handles survived filtering!"`、`"Second chance USB boot failed!"`、`"Device %s was blocked from booting"` 全是 `DEBUG()`；`BmBoot.c:2092-2131` 的加载失败也只 `REPORT_STATUS_CODE`（无消费者）。
3. **`BootManagerMenuApp` 是循环的**：一次失败后它直接重画菜单，所以"失败"和"什么都没做"在视觉上完全一样。
4. **`PlatformBootManagerUnableToBoot` 只给一张图** + 10 秒后关机，没有任何分层信息。

⇒ **在不动固件的前提下，能拿到的信息只有"时长"和"外部硬件的反应"（LED/电流/键盘灯）。** 这正是 §5 的设计依据。

### 4.3.1 用录像时长做一次反向校验

现有录像：**26.88 s** 处出现 Silicium Logo + `Failed to Find an Operating System!`。按默认链（无按键 → `BootOrder` 逐项）做一次粗算【推断】：

| 段 | 预计耗时 | 说明 |
|---|---|---|
| `PcdPlatformBootTimeOut` 倒计时 + `[Volume Up] Boot Manager` 提示 | ~3 s | BDS 超时窗口 |
| Boot option #0 `Internal Storage` = 一次 `MsBootPolicy("SDD")` | 2–4 s | `ConnectAll`（含 UFS 各 FAT 卷挂载）+ 逐卷试 `BOOTAA64` |
| Boot option #1 `USB Storage` = 一次 `MsBootPolicy("USB")` | **6.5–9 s** | 同样一次 `ConnectAll`；**若 0 个 USB SFS 句柄则再加 6 s**（`MsBootPolicy.c:10,682-692`） |
| Boot option #2 `PXE Network` = `MsBootPolicy("PXE")` | 5–12 s | `StartNetworking()` + DHCP 超时（无网线时最慢） |
| `PlatformBootManagerUnableToBoot` 显示位图 | 0 s | 位图立即出现 |
| （位图之后另有 `Stall(10 s)` → 关机） | 10 s | 与"提示后自动关机"吻合 |

合计 ≈ **17 s（USB 有句柄时）** 或 ≈ **23–26 s（USB 无句柄时）**。实测 **26.88 s 更接近后者**。
⇒ **【推断】** 这条录像本身就偏向"USB 枚举为 0（含那次 6 s 重试）"，而不是"有句柄但文件读不到"。
⚠️ 这只是量级校验（`ConnectAll` 与 DHCP 耗时没标定过），**不能替代 §5.0 的秒表实测**；但它足以把"L2 挂死"排掉——挂死的话根本到不了 26.88 s。

## 4.4 关于"板级 USB host 使能"缺失的证据与边界

**已知（Android 侧，来自 `work\woa\otg-driver\REPORT.md`）**：TB331FC 的 OTG 是三颗片子串起来的——

- `SC89601D`（主充，SE2 `0x04A88000`/`0x6B`，**`REG 0x01 bit5` 开升压 = VBUS 5V 的唯一已知来源**）
- `FSA4480`（SE1 `0x42`，`0x05=0x18`、`0x04=0x98` 才把 **D+/D- 接到连接器**；复位后全断）
- `RT1711H`（SE5 `0x4E`，`0x1A=0x05` 给 CC 上 Rp，否则外设/扩展坞 attach 不上）

三者全在 I2C 上，**Android 内核驱动才会动它们**。

**v8 里没有对应驱动**（§1.2）：没有 `Tb331fcOtgDxe`，也没有任何 `SC89601/FSA4480/RT1711` 字符串。

**generic 栈里确实有相关钩子，但不能等同于"已经接上这块板"**：

`UsbConfigDxe`（v8 `0x4080E0`）的 PE 字符串含 `UsbEnableVbus`、`Usb30EnableVbus`、`Usb30GetVbusSt`、`Usb30InitHost`、`GetChargerPortType`、`UsbPortGetCcOutStatus`、`Set CC line failed`、`UFP and Type-C`、`DFP and Type-C`、`HandlePortPartnerXtach`、`UpdateLaneNumber`；
`UsbPwrCtrlDxe` 含 `UsbPwrCtrlLib_SetVbusEn`、`UsbPwrCtrlLib_SetSrcMaxOutputCurrent`、`UsbPwrCtrlLib_SetSnkMaxInputCurrent`、`UsbPwrCtrlLib_SetVconnEn`、`UsbPwrCtrlLib_GetVbusDetect`、`UsbPwrCtrlLib_GetVbusSourceOK`、`UsbPwrCtrlLib_GetHSUsbChgPortType`、`UsbPwrCtrlLib_GetTypeCPortStatus`、`UsbPwrCtrlLib_GetPDStatus`、`UsbPwrCtrlLib_GetUsbIDStatus`。【PE 字符串】

⇒ **【推断】** 这些是**高通参考实现**：它们能拉 `VBUS_EN`、能读 Type-C 状态，但**前提是板级配置把 `VBUS_EN` 指到本板的升压使能、把 CC 状态指到本板的 TCPC**。TB331FC 的升压使能是 `SC89601D` 的 I2C 位（`0x01 bit5`），这块板还有 `FSA4480` 这个 USB2 模拟开关在数据通路上——**两条都不是"一个 PMIC GPIO"能替代的**。
**【未证】** generic 驱动在 TB331FC 上到底有没有把 5V 拉起来、有没有把 D+/D- 接通；只能由 §5 的现场判读回答。

## 4.5 明确回答：是不是驱动问题？

> **目前没有证据证明是"驱动问题"（指 UEFI 里 USB 软件栈写坏 / 有 bug）。**
> 也没有证据证明它是好的。
>
> 有证据的是**另一件事**：v8 **缺一个板级驱动**——把 Type-C 口切到 host、开 5V、接通 D+/D-、给 CC 上 Rp 的那套动作，在 v8 里**没有任何代码会做**。这与"软件栈有缺陷"是两类问题：前者是"没装"（缺模块），后者是"装错了"（有 bug）。
> 判据方向也不同：如果是软件栈有 bug，换一个**普通 U 盘/键盘**应当仍无反应，但会留下枚举痕迹（例如 6 s 冻结但键盘灯亮）；如果是**没有供电/没接数据线**，则**LED 不亮、电流表读不到 5V、键盘灯也不亮**——这三条都能在不刷机的前提下当场验证。

---

# 5. Q3 —— 不重刷固件、不改平板分区的实验设计

## 5.0 实验 0（先做这个，90 秒，零成本）：三个免工具判读

**目的**：在造任何盘之前，先把 L3（根本没枚举）与 L5/L6（枚举了但文件/加载出问题）分开。

| 步骤 | 动作 | 看什么 | 记什么 |
|---|---|---|---|
| 0-A | U 盘插上平板（保持现状），进 B 槽、Volume Up 进菜单 | **U 盘指示灯是否亮/闪** | 亮 / 不亮 |
| 0-B | 菜单里确认是否有 `Power Off`、`Exit` 两项（列表末尾） | 有 / 无 | **无 → 停，先核 v8 哈希** |
| 0-C | 选 `Internal Storage`，用秒表计时到菜单重画 | 耗时（秒） | 记 T_HDD |
| 0-D | 选 `USB Storage`，同样计时 | 耗时（秒） | 记 T_USB |
| 0-E | （有 USB 键盘的话）把键盘插上，在菜单里按方向键 | 高亮是否移动；键盘 CapsLock/NumLock 灯 | 能动 / 不能动 |

**判读表（实验 0）**

| 观测组合 | 结论 | 置信度 |
|---|---|---|
| **T_USB − T_HDD ≥ 5 s**（≈6–7 s 的冻结） | **一个 USB SimpleFileSystem 句柄都没有**（L3）。U 盘在固件里"不存在" | 高（源码级必然性：只有 `EFI_NOT_FOUND` 才进 6 s 分支） |
| T_USB ≈ T_HDD（都在 1–2 s 内） | **有** USB SFS 句柄，失败发生在 L5/L6（文件读不到 / `LoadImage` 失败） | 高 |
| T_USB 特别长（>20 s）或看门狗重启 | `ConnectAll` 在某个端口上卡住（L2） | 中 |
| **选中后永久不回来**（几分钟都不回、只能长按电源） | `ConnectAll` 挂死（L2，最可能是 `EnhancedFatDxe` 探测 UFS LUN 4） | 高 |
| **0-A 灯不亮 + 0-E 键盘灯不亮/不能用** | **VBUS 5V 没建立**（或 D+/D- 没通）⇒ L3 的硬件子因 | 高（对"供电"这一子因） |
| 0-A 灯亮但 0-E 键盘无效、T_USB ≥ 5 s | 有 5V 但**数据/角色**不通（FSA4480 或 host 模式） | 中 |
| 0-A 灯亮 + 键盘能用 + T_USB ≥ 5 s | 供电与 USB 通路**都好**，问题只在大容量存储/FAT 侧（L4） | 中 |
| 0-A 灯亮 + 键盘能用 + T_USB ≈ 0 | 通路全通，卡在文件/PE 层（L5/L6）→ 立刻做实验 1 | 高 |

> 说明：`T_USB − T_HDD` 用**差值**而不是绝对值，是为了抵掉 `ConnectAll` 连 UFS 的固定开销。

**若实验 0 判出"L3（根本没有 USB SFS 句柄）"——到此为止，不要做 bootonly。** 改造 U 盘内容不会改变"盘没被看见"这个事实，只会浪费一次上机时间。

## 5.1 实验 1：bootonly 变体（U 盘侧改动，零固件风险）

**只有当实验 0 给出"有 USB SFS 句柄"（T_USB ≈ T_HDD）或"通路全通"时才做。**

**目的**：把"UEFI → PE → BCD → Windows Boot Manager"这条链与"读 WIM / 解压 / winload"切开。缺 `boot.wim` 时，若前面全通，Boot Manager 必然报 **`0xc000000f`**（`\sources\boot.wim` 不存在）。看到这个报错就等于拿到了"UEFI 侧全通"的硬证据。

**做法（全部在 PC 上操作 U 盘，不新建/不格式化任何分区，只挪走一个文件）**

1. 把 `F:\sources\boot.wim` **改名为** `F:\sources\boot.wim.off`（或挪到 PC 硬盘上）。**不要删**，这是唯一一个 448 MiB 的资产。
2. 其余文件保持原样。目标文件树（12 文件 / 7,244,104 B = 6.909 MiB，本轮实测）：

```
F:\
├─ EFI\BOOT\BOOTAA64.EFI                          1,789,800
├─ EFI\Microsoft\Boot\BCD                            16,384
├─ EFI\Microsoft\Boot\BCD.LOG                        16,384   (隐藏，保留原样)
├─ EFI\Microsoft\Boot\BCD.LOG1 / BCD.LOG2                 0
├─ EFI\Microsoft\Boot\bootmgfw.efi                1,789,800
├─ EFI\Microsoft\Boot\fonts\{segmono,segoen_sl,wgl4}_boot.ttf   198,568
├─ EFI\Microsoft\Boot\resources\bootres{,_hci}.dll   262,864
├─ boot\boot.sdi                                  3,170,304
└─ sources\                ← 空（boot.wim 已改名）
```

3. 安全弹出，插回平板，Volume Up 进菜单，选 `USB Storage`。

**预期（若链路全通）**：约 3–10 秒后被 **Windows Boot Manager 的报错页**取代，页面含 `Windows Boot Manager` / `Windows failed to start…` / `File: \sources\boot.wim` / `Status: 0xc000000f`。

**判读表（实验 1）**

| 现象 | 结论 | 下一步 |
|---|---|---|
| **出现 Windows Boot Manager 报错页、`File: \sources\boot.wim`、`0xc000000f`** | **UEFI 引导链全通**：USB 枚举 → FAT → `\EFI\BOOT\BOOTAA64.EFI` → PE 校验 → `StartImage` → BCD 解析 → 找 SDI/WIM。只差 WIM | 把 `boot.wim` 改回来；下一个未知项变成"WinPE 内部能不能看到 UFS/USB"（WinPE 侧问题，不是 UEFI 侧） |
| 报错页出现但 `File:` 写的是 `\boot\boot.sdi` | BCD 解析成功但 SDI 找不到（树没拷全） | 核对 `\boot\boot.sdi` 的路径与哈希 |
| 报错页出现但 `Status:` 不是 `0xc000000f`（例如 `0xc0000001`/`0xc0000225`/`0xc000000e`） | 已经进了 bootmgfw，但**设备/BCD 解析**另有问题 | 按状态码查（`0xc0000225` = 设备不可访问；`0xc000000e` = 找不到设备） |
| 屏幕出现**任何非 Silicium 的画面**（哪怕花屏）但很快回到菜单 | PE 被执行过，`StartImage` 中途退出（多为 GOP/显示，不是存储） | 记录画面特征；这条本身已是"链路通"的弱证据 |
| **与改造前完全相同**（Silicium logo → 菜单回来，且仍有 6 s 冻结） | **盘没被枚举**，与 boot.wim 无关 | 回到实验 0 的 L3 分支；bootonly 到此为止 |
| 黑屏/卡住不返回 | `StartImage` 后挂死（bootmgfw 或显示路径） | 长按电源重启；这仍是"链路走到 bootmgfw"的证据 |

**为什么这个实验"风险为零"**：只改了 U 盘上的文件名，固件与平板分区一个字节都没动；回滚 = 把 `boot.wim.off` 改回 `boot.wim`。

## 5.2 实验 2（可选，信息量最大）：把 `\EFI\BOOT\BOOTAA64.EFI` 换成一个"会说话"的探针

**目的**：区分"BDS 到底有没有加载我们的文件"。这一步能**直接**回答 L5/L6，而不是靠时长推断。

**素材（已存在，本轮已核过 PE 头，不需要新建/编译）**：
`work\woa\efi-probe\efi_probe.efi` —— 2,048 B，`e_lfanew=0x78`、`machine=0xAA64`、`optmagic=0x020B`（PE32+）、`Subsystem=10`（EFI_APPLICATION）、未 strip 重定位（`characteristics=0x0022`）。它的行为是：向 `ConOut` 打两行 ASCII，然后 `wfe` 死循环【文件分析】：

```
TB331FC-BDS-EFI-PROBE-OK
If you can read this, BDS loaded our EFI app.
```

**做法**：把 U 盘上的 `EFI\BOOT\BOOTAA64.EFI` 先备份成 `BOOTAA64.EFI.winpe`，再把 `efi_probe.efi` 复制过去并**改名**为 `BOOTAA64.EFI`；插回平板，进菜单选 `USB Storage`。

**判读**

| 现象 | 结论 |
|---|---|
| 屏上出现 `TB331FC-BDS-EFI-PROBE-OK` | **BDS 成功读出并启动了 U 盘上的 PE** ⇒ USB 枚举、FAT、文件读取、`LoadImage`、`StartImage` 全通。之前 bootmgfw 不显示东西的原因在 **bootmgfw 自己**（BCD/显示/WIM），与固件无关 |
| 只有 6 s 冻结 + 菜单回来 | 盘没被枚举（L3）——与探针内容无关 |
| 没有 6 s、菜单瞬间回来 | **有卷但读不到文件 / `LoadImage` 失败**（L5/L6）→ 下一步查路径大小写、文件是否真的落在 FAT 根上、PE 是否被截断 |
| 花屏/黑屏后不返回 | PE 被启动了但控制台不可用（GOP 路径问题），仍算"加载成功" |

> 注意：探针会**死循环不返回**，属预期；长按电源键强制重启即可（不是刷机，也不改任何分区）。

## 5.3 现场对照项清单（按顺序做，每项只回答一个问题）

| # | 对照件 | 怎么做 | 说明什么 | **不**说明什么 |
|---|---|---|---|---|
| 1 | **U 盘指示灯** | 插上平板，暗环境看盘体 LED | 有 5V ⇒ VBUS 建立 | 不能证明数据通、不能证明枚举 |
| 2 | **USB 电流表 / 带显示的 C 口线**（若有） | 串在平板与 U 盘/转接头之间 | 读到 ~5 V ⇒ VBUS；读到几十~几百 mA ⇒ 盘在转 | 读不到 5 V 就是铁证：L3 的供电子因成立 |
| 3 | **小容量 USB 2.0 盘（≤8 GB，FAT32/FAT16）** | 把 bootonly（或探针）放到这只小盘上再试一次 | ①USB2 只需 HS PHY，不依赖 SS lane 配置；②小卷避开 32 KiB 簇/大 FAT 表；③有些老盘枚举更"皮实" | 若小盘也不认，不能归因于"盘太大/簇太大" |
| 4 | **带独立供电的 USB-C Hub / 扩展坞** | 平板接 Hub 的**上行 C 口**，U 盘插 Hub 的 A 口（Hub 用自带电源） | **把 VBUS 从平板身上摘掉**：U 盘由 Hub 供电。此时若仍不认 ⇒ 问题在数据/角色（FSA4480 或 host 模式），不是平板 5V 不足；若开始认 ⇒ 强指向平板 VBUS | Hub 的电源**不会**给平板的 VBUS 供电，所以这不能证明平板自己的升压是好的 |
| 5 | **USB 键盘（普通有线，Boot Protocol）** | 插上平板，在菜单里按方向键；看 CapsLock/NumLock 灯 | v8 把 `MSG_USB_CLASS_DP(0x03/0x01/0x01)` 通配地注册成了 ConIn（`SiliciumPkg/Include/Configuration/BootDevices.h` 里 `VendorId/ProductId=0xFFFF`），**任何** boot 键盘都能用 ⇒ 键盘能动 = 供电+枚举+HID 全通 | 键盘功耗 ≪ U 盘，键盘能用**不**代表 U 盘一定能枚举；但键盘完全不能用则强烈指向 VBUS |
| 6 | **平板接 PC**（反向） | UEFI 下把平板用数据线接 PC，在 PC 上看设备是否出现（fastboot/未知设备） | 能出现 ⇒ dwc3 控制器与 PHY 活着（device 模式） | 只证明 device 模式，**不**证明 host 模式 |
| 7 | **换 Type-C 转接头/线** | 换一个 A 口母座的 OTG 转接头 | 排除线材/CC 电阻问题 | 若两个转接头都一样，才可排除线材 |

## 5.4 判读总表（把实验 0/1/2 与对照项合成一张）

| 组合 | 层 | 结论 | 建议下一步（都不涉及刷机） |
|---|---|---|---|
| 灯不亮 + 键盘灯不亮 + T_USB−T_HDD ≥ 5 s | L3（供电） | 平板的 Type-C 在 UEFI 下**没进 host / 没开 5V** | 先做对照 4（有源 Hub）；仍不行 ⇒ 这条路在 v8 上**封死**，要推进只能改固件（加 OTG 驱动）或改走内部 FAT 分区方案——**那是另一个任务，需要重新授权** |
| 灯亮 + 键盘不能用 + 6 s | L3（数据/角色） | 有 5V 但 D+/D- 或 host 角色不通 | 对照 4、7；结论同上（板级） |
| 灯亮 + 键盘能用 + 6 s | L4 | USB 通路好，**大容量存储/FAT** 这一环出问题 | 换对照 3（小 USB2 盘、FAT16）再试；仍 6 s ⇒ 需要 DEBUG 固件才能看到 `UsbMassStorageDxe` 的具体失败 |
| 键盘能用 + T_USB ≈ T_HDD | L5/L6 | 有 SFS 句柄，卡在文件/PE 层 | 做实验 2（探针）精确区分 |
| 探针能打出两行 | —— | **UEFI 侧全通** | 回到 bootmgfw 自身（实验 1） |
| 实验 1 出 `0xc000000f`（`\sources\boot.wim`） | —— | **引导链全通**，只差 WIM | 恢复 `boot.wim`；后续是 WinPE 内部问题 |

## 5.5 停止条件（任一命中即停手，不再往下推）

1. 现场文案**不是** `Failed to Find an Operating System!`，或菜单里**没有** `Power Off`/`Exit` ⇒ 平板上的镜像不是这份 v8，全篇判读作废，先核哈希。
2. 任何步骤要求改 `boot_a`/`recovery_a`/`misc`/`super`/`userdata`/`logdump` 等平板分区 ⇒ 停（本任务不允许）。
3. 出现 9008/900E、长时间无 USB 身份、需要长按电源才能恢复 ⇒ 停。
4. 实验 0 已判出 L3，而对照 4（有源 Hub）也无效 ⇒ 停在这一层，把"Type-C host 能力"作为独立课题，不再往 WinPE/BCD 方向推。

---

# 6. 仍需上机验证（诚实清单）

| # | 未证项 | 为什么没法离线定 | 怎么测 |
|---|---|---|---|
| 1 | U 盘插平板时 VBUS 是否有 5 V | 需要电气测量或看 LED | 对照项 1 / 2 |
| 2 | generic `UsbConfigDxe`/`UsbPwrCtrlDxe` 在 TB331FC 上是否真的拉到 VBUS | 板级 config 与 PMIC GPIO 映射未证 | 对照项 1 / 2 / 4 |
| 3 | `FSA4480` 复位默认是否真把 D+/D- 断开 | 来自 `otg-driver` 对 Linux 驱动语义的解读，未在 UEFI 下实测 | 对照项 4 / 5（有源 Hub + 键盘组合最灵敏） |
| 4 | T_USB 与 T_HDD 的实测差值 | 只能上机秒表 | 实验 0 |
| 5 | `EnhancedFatDxe` 是否接受 32 KiB 簇的大 FAT32 | 本 FD 未实测；社区经验可行 | 对照项 3（小盘 FAT16）反证 |
| 6 | v8 的 `BootOrder` 里两项的先后 | 需要读 `uefivarstore` 或看菜单顺序 | 菜单截图 |

---

# 7. 交付边界

- 本报告**没有**生成任何镜像、FAT 卷、BCD 或 EFI 二进制；`work\woa\efi-probe\efi_probe.efi`（2,048 B）是 2026-11-24 既有产物，本轮只做了 PE 头校验。
- 本报告**没有**给出 Install / Format / Flash / dd / fastboot 任何一条命令。
- 本轮对 U 盘的全部访问都是**只读**（列目录、取哈希、读前 512 B BPB、读 BCD 前 16 KiB）。
- 本轮只新建 `work\woa\windows-v8-usb-debug\` 下的文件：本报告 + `_work\` 下的只读取证脚本与派生位图（见 §8）。**未改动任何既有报告或源码。**

# 8. 复算清单

| 文件 | 用途 |
|---|---|
| `_work\bcd_struct_check.py` | 只读解析 BCD 的 `regf`/hbin/nk 结构（本轮纠正了"hbin=0 / keys=0"的误判：真实为 3 hbin / 56 nk / 38 value） |
| `_work\bcd_strings.py` | 只读扫描 BCD 内的 UTF-16/ASCII 字面量（`\boot\boot.sdi`、`\sources\boot.wim`、`winload.efi`、无 `partition=`） |
| `_work\locate_literals.py` | 把 v8 内层 FV 的字面量映射到所属 FFS 模块（§3.3 那张表就是它跑出来的） |
| `_work\exit_off.py` | 定位 `Power Off` / `Exit` / `UEFI Misc Device` 三个补丁指纹的精确偏移（§2.2） |
| `_work\bmp2png.py` | 把 FV 里三个 BMP 段转 PNG，用于人工确认文案（§2.1） |
| `bmp_*_*.bmp` / `.png` | 从 v8 内层 FV 的 RAW 段直接切出的三个位图（**派生证据，非发布物**） |

关键数值都能复现：先用 `windows-v8-baseline\unpack_v8.py` 生成 `inner_fv.bin`，再 `python _work\locate_literals.py` 即可得到 §3.3 全部偏移。
