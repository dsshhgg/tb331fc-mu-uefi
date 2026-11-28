# v8 基线：最小 WinPE 启动验证设计（离线）

对象：`D:/uefi_boot_b_release_v8.img`，3153920 B，SHA-256 `c30a651f3265dfd589442fdef447e5496dc1217e0ca84f10a2cb4d7d8612eea5`（已本地复算一致）。
用户报告的可用性仅限「本机能进 UEFI / 出现 Silicium Logo」，**不外推**到所有菜单项、所有外设、所有 Superspeed 口。

本报告只读离线得出，未连设备、未改 v8、未制作可刷镜像、未重分区、未发布 v8、未执行任何启动代码。

---

## 0. 先修正上一轮对「卡 Logo」的判断

用户新录像：`26.88 s` 处显示 Silicium Logo 后出现 **`Failed to boot Operating System`**。

这不是 Logo 卡死。该字符串来自 `MsBootPolicy` 的 NoBootOS 分支（`NoBootOS.bmp` / `BootLogo.bmp` 都在 v8 内），含义是 **BDS 已经跑完、枚举了所有启动项、没找到可启动的 OS**。因此 v8 上 SEC → DXE → BDS → BootManager 这条链**已到达 BDS**；缺的是「可被 BDS 选中的启动目标」。这是本轮设计的前提，也把 t4 的「未见菜单」从「可能挂在驱动」改写为「菜单未出现或不等待」。

---

## 1. v8 的结构（反提结论）

| 层 | 值 |
|---|---|
| Android boot header | v4，`kernel_size=3145840`，`ramdisk_size=0`，`second_size=0`，`cmdline` 空，`signature_size=0` |
| 外层 FV | 文件偏移 `0x1070`，`FvLength=0x300000`（3 MiB），`HeaderLength=0x48` |
| 外层 FFS | 2 个：SECURITY_CORE `9affb503…` 57272 B；FV_IMAGE `9e21fd93…` 921054 B |
| 压缩节 | GUID_DEFINED `ee4e5898-3914-4259-9d6e-dc7bd79403cf`（LZMA），体 921006 B |
| 内层 FVMAIN | 解压后 5574664 B（`0x551000`），hdr `0x48`，**94 个 FFS**，sha256 `87b7e1e6…b342` |
| FVMAIN 余量 | 最后一个 FFS 结束于 `0x550ba8`，距 `0x551000` 仅 **1112 B**（与 t4 一致） |

复算脚本：`unpack_v8.py`（解压 + FFS 遍历）、`modules.py`（模块表）、`facts.json`（所有引用数值）。

---

## 2. 已证 / 待证

### 2.1 已证（离线可核，且有录像侧证）

| 能力 | 证据 |
|---|---|
| GOP / 帧缓冲 | `SimpleFbDxe`（APRIORI idx 61）在 FVMAIN 内；`BootLogo.bmp`、`NoBootOS.bmp`、`MassStorage.bmp` 三个 BMP 字符串在 FVMAIN，且用户录像显示 Logo 与失败提示**实际显示出来** → GOP + BMP + `GraphicsConsoleDxe` 全部工作 |
| BDS / 启动管理 | `BootManagerMenuApp` `eec25bdc…` 66660 B、`MsBootPolicy` `50670071…` 318524 B、`MassStorage(app)` `fb14ecd8…` 275512 B；`\EFI\BOOT\BOOTAA64.EFI` 作为 UTF-16 常量出现 **3 次**（MsBootPolicy / BootManagerMenuApp / MassStorage），并伴随 `CDROM`、`PXE`、`UsbHID`、`CHAP_BI`、`CHAP_UNI` 策略名 → 短格式 BOOTAA64 回退路径存在 |
| 存储栈 | `DiskIoDxe`(23) → `PartitionDxe`(24) → `UFSDxe`(27) → `EnhancedFatDxe`(28) 全在 APRIORI，顺序正确（先 DiskIo/Partition，后 FS） |
| USB 主机栈（UEFI 层） | `XhciDxe`(52) → `UsbBusDxe`(53) → `UsbKbDxe`(54) → `UsbMassStorageDxe`(55)，另有 `UsbConfigDxe` `ebf342fe…` 76934 B |
| ACPI | 6 张表：DSDT `QCOMM/SM6225` 4420 B（校验和归零）、SSDT `MSFT` 61 B、APIC 724 B rev5、FACP 276 B rev6、GTDT 156 B、PPTT 414 B（后四张 `QCOM/QCOMEDK2`）。XSDT/RSDP 由 AcpiTableDxe 运行时生成，属正常 |
| Windows UFS 绑定依据 | DSDT 有 `UFS0`，`_HID = \QCOM24A5`、`_CID = ACPIQCOM24A5`、`_CCA`、`_CRS` → 与 Windows inbox `storufs` 的匹配名一致（t4 结论，本报告复核成立） |
| 固件内无 EFI Shell | FVMAIN 内 `"Shell"`（UTF-16）0 次、`shell.efi` 0 次、EDK2 Shell 文件 GUID `83a5047c-9e3e-4f1c-ad65-e05268d0b4d1` 不存在 |

### 2.2 待证（本报告**不**下结论）

1. **菜单是否出现**：录像只到 26.88 s 的失败提示，未见 BootManagerMenuApp 画面。可能是 `PcdPlatformBootTimeOut` 到时直落 NoBootOS，也可能是按键窗口未被抓住。**未证菜单可见/可导航。**
2. **USB 口是否能带载**：v8 的 DSDT 中 `USB0` 存在，但只有 `_ADR`/`_S0W`/`_PLD`/`_UPC`/`_CRS`，**没有 `_HID`，也没有独立的 `PNP0D10` 节点**（全表 0 次）。而在历史 3734 B 的 DSDT 里 `PNP0D10` 是有的 —— 说明 v8 换成 4420 B 表后，**Windows 层**的 USB 主机没有 ACPI 绑定依据；UEFI 层 `XhciDxe` 不依赖 ACPI，所以两件事必须分开看。
3. **OTG/VBUS 供电**：v8 内无 `Tb331fcOtgDxe`（t4 结论），字符串也无 `FSA4480` / `SC89601` / `RT1711` / `FSA4480` 的板级配置名；仅有 `UsbPwrCtrl`(17)、`ChargerEx`(6)、`QcomCharger*`(64) 这类充电侧符号。**「缺某个自定义 DXE」不等于「实机一定没 VBUS」**——真实供电可能来自 PD 充电器、HUB 或 BDS 之前的充电策略继承，必须实测确认，不能靠缺席推断。
4. **`UsbMassStorageDxe` 后是否有 FAT 分区可挂**：UEFI 层驱动在，但没有外部介质接入时自然没有 `SimpleFileSystem` 实例。这不等于驱动坏。
5. **WinPE 侧前置**：`storufs` 能绑 UFS0 只是「存储类」一环；WinPE 还要 `bootmgfw.efi` 能拿到 GOP 帧缓冲、计时器（GTDT/`ArmTimerDxe` 在）、以及 UEFI 运行时的 `SetVirtualAddressMap` 路径。这些在 v8 内**没有实测证据**。

---

## 3. 外部介质路径：可以想，但不能假定

先说清楚三种「外部介质」在 v8 上的真实处境：

| 路径 | UEFI 层结论 | Windows/WinPE 层结论 |
|---|---|---|
| **USB 优盘（短格式 `\EFI\BOOT\BOOTAA64.EFI`）** | 驱动链齐全，BOOTAA64 常量存在 → **理论可枚举**；但取决于口是否供电（2.2 第 2、3 条未证） | USB 主机在 DSDT 无 `_HID`/`PNP0D10` → **WinPE 内不一定有 USB 主机驱动**，与 UEFI 层是两件事 |
| **USB 优盘（长格式 `\EFI\Microsoft\Boot\bootmgfw.efi`）** | MsBootPolicy 含 `\EFI\MICROSOFT\BOOT\POLICIES\0.pol` → 微软策略路径存在 | 同上 |
| **设备模式 MassStorage（把平板当盘给 PC）** | `MassStorage(app)` 275512 B 在 v8 内 | 只暴露 UFS LUN，写入即改 Android 分区 → **本任务禁止** |

所以本轮**不**假定「插上优盘就能启动」。而且即便 UEFI 能加载，WinPE 若认不到 USB 主机，仍会在 WinPE 启动早期丢盘。

**因此建议的第一验证不是「从优盘启动 WinPE」，而是「确认 BDS 是否枚举到外部介质」**——这一步即使失败也不损失任何信息，且完全不动盘面。

---

## 4. 最小阶段方案（每阶段都不改 Android 分区）

### 阶段 A（推荐第一个验证，**零盘面改写**）
**目标**：确认 BDS 会不会把 USB 优盘当成启动候选。
**做法**：v8 保持现刷状态不动；准备一个 FAT32 优盘，只放 `\EFI\BOOT\BOOTAA64.EFI`（内容可先用一个能立刻在屏上出可辨识画面的最小 ARM64 EFI 应用，或直接放 Windows 安装介质的 `bootmgfw.efi` 改名）；插到平板 Type-C；进 B 槽启动；看 26 s 前后是否从 `Failed to boot Operating System` 变成进入该 EFI 或出现不同提示。
**判读**：
- 出现 `Failed to boot Operating System` 一字未变 → BDS 未把该盘算作候选（供电或枚举问题）；
- 提示变化 / 进入 EFI → 外部介质路径在 UEFI 层成立，可进阶段 B。
**不改任何分区、不重刷、不切槽的默认起点就是这里。**

### 阶段 B（仅当阶段 A 显示「枚举不到」时）
**目标**：排除 VBUS 供电这个最廉价的可疑点。
**做法**：改用**有源 USB Hub**（自带电源）接优盘，平板只提供数据。有源 Hub 旁路平板 OTG 升压，能把「供电不足」与「驱动缺失」分开。
**判读**：若换成有源 Hub 后能被枚举 → 结论是 VBUS/OTG 供电（板级），不是 XHCI 驱动问题；若仍不能 → 转向 BDS 策略/端口复用（`USBC`/`MUXC` 两个 ACPI 节点指向 Type-C 复用器，可能默认走充电而非 Host）。

### 阶段 C（仅当 A/B 都失败，且决定要用内建介质）
**目标**：在不碰 Android 分区的前提下给出一个可被 BDS 挂载的 FAT 视图。
**候选**：把最小 EFI 应用塞进 FVMAIN —— **但 FVMAIN 只剩 1112 B，装不下任何 EFI**，必须删/换模块，属盘面改写，风险显著上升。**本阶段不建议现在做**，只登记为后续选项。

---

## 5. 明确停止条件

出现下列任一情况立即停手，不进入下一阶段：

1. 阶段 A 后出现**任何**分区哈希变化、Android 无法启动、或需要重新刷 `boot_b` 才能恢复 → 停，先回 A 槽核十区。
2. 设备在阶段 A/B 里出现 `9008` / `900E`、长时间无 USB 身份、或需要长按电源 → 停。
3. 任何阶段要求「改 `boot_a` / `recovery_a` / `misc` / `super` / `userdata`」→ 停，本任务不允许。
4. 任何阶段要求用 `MassStorage(app)` 往 UFS LUN 写 FAT → 停（等价改 Android 分区）。
5. 阶段 A 提示完全不变、阶段 B 有源 Hub 也无效 → 停在这一层，把「USB 口 Host 能力」作为独立课题，不再往 WinPE 推。
6. 需要为塞模块而删除 FVMAIN 现有 DXE（1112 B 余量下的唯一出路）→ 停，等新的模块裁剪方案。

---

## 6. 与 WinPE 的距离（一句话）

已证：**能显示、能跑 BDS、能找到 UFS 并给 Windows 提供 `storufs` 匹配依据**。
未证：**BDS 能否枚举外部介质**、**WinPE 内 USB 主机是否有驱动**、**`bootmgfw` 在 1200×2000 帧缓冲上的实际行为**。
所以「v8 + 优盘 = WinPE」目前只是待验假设；最小可证伪的一步是阶段 A，成本为零盘面改写。

---

## 7. 文件清单

| 文件 | 用途 |
|---|---|
| `REPORT.md` | 本报告 |
| `facts.json` | 所有引用数值（哈希、偏移、表长、模块存在性） |
| `unpack.json` / `unpack.txt` | 解压与 FFS 遍历原始结果 |
| `modules.json` | 94 个 FFS 的类型/GUID/大小/已识别名 |
| `apriori.json` | 72 条 APRIORI 顺序 |
| `inner_fv.bin` | 解压出的 FVMAIN（离线分析用，**不发布**） |
| `dsdt.aml` | 4420 B DSDT（离线分析用，**不发布**） |
| `unpack_v8.py` / `modules.py` / `apriori2.py` / `facts.py` / `dsdt.py` / `chain.py` / `identify.py` / `analyze_v8.py` | 可复跑的只读分析脚本 |
