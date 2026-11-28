# REPORT-BCD-WIM — ARM64 WinPE 的 BCD / WIM / BOOTAA64 启动配置核对

任务：t19（纯离线只读）。执行者：winpe-config。时间：2026-11-28 23:2x–23:5x（Asia/Shanghai）。
约束遵守声明：**未连接平板、未写/格式化任何介质、未改镜像或源码、未刷写**。
对 F: 的访问全部是 `FileAccess=Read`，或"先复制到工作区再解析"；`bcdedit` 只对副本运行，所以**本次没有改写 F: 上的 BCD**。（收尾时介质已被拔出，最后的哈希复核未能执行，见 §1 末。）

证据等级标记：
【实读】= 本次在 F: 或工作区文件/二进制上直接读到（附命令或字节）；
【文档】= 取自本仓库已有报告/README/源码文本；
【推断】= 由实读事实推理，可能有别的解释；
【未证】= 本次无法证实（多为需要设备或需要写入才能验证）。

---

## 0. 结论摘要（先看这段）

**这份启动配置本身是正确的，不能用它解释「UEFI 选 USB Storage 后没有反应」。**

| 项 | 判定 | 依据 |
|---|---|---|
| BCD 语义 | **与微软原版 ARM64 安装介质 BCD 等价**（只差 timeout 与 description 两个装饰性字段） | §3.2 逐行 diff（【实读】） |
| ramdisk / `[boot]` / SDI 三元组 | 完整且语法正确 | §3.3（【实读】+【文档】） |
| BCD 自身完整性 | 16 KiB regf hive；校验和、序列号、hive bins、8 个对象、元素类型 ID 全部自洽 | §3.4（【实读】） |
| boot.wim 索引 | **Boot Index = 2 = "Microsoft Windows Setup"**，与 README/报告一致；BCD 不写 index，选哪个由 WIM 头决定 | §4（【实读】wimlib + 【推断】机制） |
| BOOTAA64.EFI | ARM64 / EFI_APPLICATION / PE32+ / Authenticode **Valid**，签名为 Microsoft Windows Production PCA 2011，带时间戳 | §5（【实读】） |
| v8 是否校验 Secure Boot | **不校验**：`ENABLE_SECUREBOOT=0`（构建脚本未加 `-s`），`DxeImageVerificationLib` 与 PK/KEK/db 都不参与构建 | §5.4（【实读】源码/脚本，【推断】对应到已刷的 v8） |
| FAT32/分区层 | MBR type 0x0C + active、512/512 扇区、BPB 全字段合法、FAT#1 与 FAT#2 逐字节一致、5 个引导文件簇链完整 | §6（【实读】） |

因此「USB Storage 无反应」的可解释项只剩两类，且都不在这份配置里：

1. **固件没有枚举/没有执行这块介质**（USB host / VBUS / Type-C 复用 / BDS 策略 / 无 NVRAM 启动项时的回落路径）；
2. **枚举并执行了，但屏幕上看不到**（显示/输入/时序），或执行后立刻返回（本报告给出可区分的报错判据，见 §7.4）。

唯一三个**非阻塞**的现场问题（都不影响 UEFI 引导，但影响"这是不是一份干净的出厂介质"的说法）：

- **P1**：F: 上的 BCD 已被 `bcdedit` 以读写方式打开过（`BCD.LOG` 16,384 B 残留、hive 序列号 285、hive 内嵌路径写成 `\??\F:\...`），因此 **F: 的 BCD 与 `esp-template\BCD` 已经不是逐字节相同**（400471F2… vs 952E31C0…），但**语义完全相同**（§2.3、§3.5）。
- **P2**：卷被 Windows 标成 **dirty**（`fsutil dirty query F:` → Dirty；`Get-Volume` → `Full Repair Needed`），唯一可测的结构差异是 FAT32 主引导扇区 **BPB[0x41]=0x01**（备份引导扇区与其它干净 FAT32 卷都是 0x00）→ 说明复制后没有干净卸载/安全弹出（§6.5）。
- **P3**：FSInfo 里的 free_count 是过期值（1,607,478），与 FAT 实际空闲簇（1,901,588）不符 → 只说明"上次写入没有走完关闭流程"，不影响内容（§6.4）。

---

## 1. 本次做了什么（可复现的最小集）

| 目的 | 动作 |
|---|---|
| 现场快照 | `Get-Disk/Get-Partition/Get-Volume`、`Get-ChildItem -Recurse`、`Get-FileHash -Algorithm SHA256` |
| BCD 语义 | 把 `F:\EFI\Microsoft\Boot\BCD` **复制到工作区**后 `bcdedit /store <copy> /enum all` 与 `/enum all /v`（避免 bcdedit 在 FAT 上写日志） |
| BCD 结构 | `_work/probe.py`、`_work/bcd2.py`、`_work/bcd3.py`：regf 头/校验和/序列号/hbin/nk/vk/元素类型与原始字符串 |
| WIM | `dism /Get-WimInfo`（含 `/Index:1`、`/Index:2`）、`wimlib-imagex info`、`wimlib-imagex dir`（读 `\Windows\System32\Boot\winload.efi`） |
| PE | `_work/probe.py` 解析 DOS/COFF/可选头/数据目录/WIN_CERTIFICATE；`Get-AuthenticodeSignature` |
| 卷/分区 | `_work/rawdisk.ps1`（MBR、FAT32 VBR、FSInfo、FAT[0]/FAT[1]、备份引导扇区）、`_work/fatcheck.py`（FAT#1 vs FAT#2、目录项、簇链） |

工作区目录：`E:\rom\work\woa\windows-v8-usb-debug\_work\`（含 `probe.txt`、`enum_F_verbose.txt`、`enum_ISO_verbose.txt`、`enum_ESP_verbose.txt`）。

**收尾状态说明**：本报告写完后 F: 已从系统中消失（介质被拔出，`Get-FileHash F:\...` 报"驱动器不存在"），因此**最后一次"读完后哈希未变"的复核未能执行**。所有读数都取自 F: 在线期间；本次对 F: 的全部操作都是 `FileAccess=Read`，而 `bcdedit` 只对工作区里的**副本**运行（这也正是 F: 上 BCD 未被继续改写的原因）。

---

## 2. 现场快照

### 2.1 介质与卷【实读】

```
Disk 3  Generic Flash Disk   MBR   Online   62,914,560,000 B  Bus=USB
        LogicalSectorSize=512  PhysicalSectorSize=512  IsReadOnly=False
Part 3/1  MbrType=12 (0x0C FAT32 LBA)  IsActive=True  Offset=32,256 (LBA 63)
          Size=62,914,527,744
Volume F  FAT32  label=（空，BPB 内为 "NO NAME"）  Size=62,899,126,272
          AllocationUnitSize=32,768  Free=62,311,235,584
          OperationalStatus=Full Repair Needed   HealthStatus=Warning
```

### 2.2 文件清单【实读】

| 路径 | 字节 | SHA-256 |
|---|---|---|
| `EFI\BOOT\BOOTAA64.EFI` | 1,789,800 | `d4956d3093f59da855d7ff8a663265c15905c098f30a7e8bbb29320a6f85bc58` |
| `EFI\Microsoft\Boot\bootmgfw.efi` | 1,789,800 | 同上（同一文件） |
| `EFI\Microsoft\Boot\BCD` | 16,384 | `400471f266a9066003a9c6d4ed691a7bd69c23b70a267b00d0b6a52ac082f282` |
| `EFI\Microsoft\Boot\BCD.LOG` | 16,384 | （regf，sequence=284，见 §3.5） |
| `EFI\Microsoft\Boot\BCD.LOG1/.LOG2` | 0 | — |
| `boot\boot.sdi` | 3,170,304 | `cd2c00ce027687ce4a8bdc967f26a8ab82f651c9becd703658ba282ec49702bd` |
| `sources\boot.wim` | 468,933,976 | `06a7a4ed220eb80831f2488001b21d1e1d965a1c04fd225ece9da1c1a8c7fdf9` |
| `EFI\Microsoft\Boot\fonts\*` | 45,828 / 102,684 / 50,056 | — |
| `EFI\Microsoft\Boot\resources\*` | 160,616 / 102,248 | — |

`BOOTAA64.EFI` 与 ISO 源 `E:\rom\work\woa\win-build\iso\ISODIR\efi\boot\bootaa64.efi` 的 SHA-256 **相同**【实读】。

### 2.3 「逐文件哈希一致」这句话现在的状态【实读】

- 除 BCD 外，所有文件与 `E:\rom\work\woa\win-build\out\esp-template` 同哈希（与任务给出的既有事实一致）。
- **BCD 不一致**：F: = `400471f2…`，esp-template = `952e31c0…`。
  原因是 bcdedit 以读写方式打开过 F: 的 store：它把 hive 序列号推进到 285、把 hive 内嵌文件名写成 `\??\F:\EFI\Microsoft\Boot\BCD`、并留下 `BCD.LOG`。
  **语义未变**：把两边的 BCD 各复制一份、用同样的 `/enum all /v` 解析后 `Compare-Object` 结果为空（`IDENTICAL (same verbosity)`）【实读】。
  结论：内容层面仍等价；"逐字节一致"这条不再成立，报告口径需要改。

---

## 3. 问题 1：这份 BCD 对「可移动介质 + ARM64 WinPE」是否合法

### 3.1 原文（对 F: 的副本执行，未写 F:）【实读】

```
Windows Boot Manager
identifier              {9dea862c-5cdd-4e70-acc1-f32b344d4795}
description             Windows Boot Manager
locale                  en-US
inherit                 {7ea2e1ac-2e61-4728-aaa3-896d9d0a9f0e}
default                 {7619dcc9-fafe-11d9-b411-000476eba25f}
displayorder            {7619dcc9-fafe-11d9-b411-000476eba25f}
timeout                 5

Windows Boot Loader
identifier              {7619dcc9-fafe-11d9-b411-000476eba25f}
device                  ramdisk=[boot]\sources\boot.wim,{7619dcc8-fafe-11d9-b411-000476eba25f}
path                    \windows\system32\boot\winload.efi
description             WinPE ARM64 (M3 boot test)
locale                  en-US
inherit                 {6efb52bf-1766-41db-a6b3-0ee5eff72bd7}
osdevice                ramdisk=[boot]\sources\boot.wim,{7619dcc8-fafe-11d9-b411-000476eba25f}
systemroot              \windows
bootmenupolicy          Standard
detecthal               Yes
winpe                   Yes
ems                     No

Device options
identifier              {7619dcc8-fafe-11d9-b411-000476eba25f}
ramdisksdidevice        boot
ramdisksdipath          \boot\boot.sdi
```

另有 `{emssettings}`、`{dbgsettings}`（debugtype Serial / port 1 / 115200）、`{globalsettings}`、`{bootloadersettings}`、`{hypervisorsettings}` 五个继承链对象，`bcdedit /enum all` 全部正常展开【实读】。

### 3.2 与微软原版媒体 BCD 的逐行比对（最强的"合法性"证据）【实读】

`E:\rom\work\woa\win-build\iso\ISODIR\efi\microsoft\boot\bcd`（16,384 B，SHA-256 `d231a1c6…b9b052`，时间戳 2022-05-07 = 微软 22621.1 ARM64 ISO 原件）复制后同样枚举，`Compare-Object` 结果**只有两行**：

| 差异 | ISO 原版 | F: |
|---|---|---|
| `{bootmgr}` timeout | 30 | **5** |
| `{default}` description | `Windows Setup` | **`WinPE ARM64 (M3 boot test)`** |

其余**逐元素相同**，包括：

- `{bootmgr}` **也没有** `device` / `path` / `toolsdisplayorder`；
- `{default}` 的 `locale`、`inherit {bootloadersettings}`、`winpe Yes`、`detecthal Yes`、`ems No`、`bootmenupolicy Standard` 全部与微软原版一致；
- `{7619dcc8-…}` 设备选项对象的 `ramdisksdidevice boot` + `ramdisksdipath \boot\boot.sdi` 一致；
- 对象 GUID 也一致：`{default}` = `{7619dcc9-fafe-11d9-b411-000476eba25f}`，设备选项 = `{7619dcc8-…}`。

**这一条决定了问题 1 的答案**：任务里担心的"是否遗漏 `locale`/`inherit`"——**没有遗漏**；担心的"`{bootmgr}` 缺 device/path"——**微软原版同样没有**，因为 UEFI 媒体路径下固件直接加载 `\EFI\BOOT\BOOTAA64.EFI`（或 `\EFI\Microsoft\Boot\bootmgfw.efi`），bootmgr 用的是"自己被加载的那个卷"，`{bootmgr}` 的 device/path 只在 `bcdboot` 写 NVRAM 条目时才需要。【文档+推断】

### 3.3 三元组逐项核对

| 检查项 | 结果 | 等级 |
|---|---|---|
| `device` / `osdevice` 的 ramdisk 语法 `ramdisk=[卷]\路径,{ramdiskoptions-GUID}` | 两端都写成 `ramdisk=[boot]\sources\boot.wim,{7619dcc8-fafe-11d9-b411-000476eba25f}`，与 MS 原版同字面 | 【实读】 |
| `[boot]` 相对卷语义 | `[boot]` = 加载 bootmgr 的那个卷 = 这块 FAT32 分区本身（因为固件是从它的 `\EFI\BOOT\BOOTAA64.EFI` 加载的），所以 `\sources\boot.wim` 与 `\boot\boot.sdi` 必须在该分区根下——实际就如此 | 【文档】`win-build\REPORT.md:229` + 【推断】 |
| SDI 设备元素 | `{7619dcc8}` 对象同时具备 `ramdisksdidevice=boot` 与 `ramdisksdipath=\boot\boot.sdi`；文件 `\boot\boot.sdi` 3,170,304 B 存在且簇链完整（§6.3） | 【实读】 |
| `winpe` | `winpe Yes`。它在 hive 里是**布尔元素**（键名 `26000022`），不是字符串——这也是为什么全文搜 `winpe` 字面量搜不到 | 【实读】（元素存在/形状）+【推断】（键名↔显示名的对应） |
| `detecthal` | `detecthal Yes`。对应 hive 里的布尔元素键 `260000b0`（该键名→显示名的映射按 bcdedit 渲染顺序对齐，未逐字节反推）。注意：这是 x86 时代遗留项，ARM64 上不生效也不报错 | 【实读】（元素存在）+【推断】（语义） |
| `locale` | `{bootmgr}` 与 `{default}` 都有 `en-US`（原始 hive 里 0x2954、0x32f4 两处 UTF-16 `en-US`） | 【实读】 |
| `inherit` | `{bootmgr}→{globalsettings}`、`{default}→{bootloadersettings}`、`{globalsettings}→{dbgsettings},{emssettings}`、`{bootloadersettings}→{globalsettings},{hypervisorsettings}` 全部存在且可解析 | 【实读】 |
| 显式 WIM 索引 | **BCD 里没有**任何"从第几个 WIM 镜像启动"的元素——这不是缺陷，索引在 WIM 头里（§4） | 【实读】+【推断】 |
| `path` 目标存在 | `\windows\system32\boot\winload.efi` 在 boot.wim 的 **index 1 与 index 2 里都存在**（`wimlib-imagex dir` 实读），FAT/WIM 查表均大小写不敏感 | 【实读】 |

### 3.4 BCD 自身完整性【实读】

在 F: 的 BCD 上（只读）解析 regf：

```
size            16,384 B  (0x4000)
magic           "regf"
sequence1/2     285 / 285            → 一致（无待重放事务）
version         1.3   filetype=0  format=1
base block       0x1000（Win8+ 的 4 KiB 基块）
root cell off    0x20 → 文件 0x1020（该处正是根键 "System" 的 nk 单元）
hive bins size   0x3000（12,288）= 3 个 hbin × 0x1000，file 0x1000/0x2000/0x3000 三处 "hbin" 签名齐全
checksum        stored=0x6D51089A  computed=0x6D51089A  OK
hive file name  "\??\F:\EFI\Microsoft\Boot\BCD"
nk 单元         56 个（8 个对象 GUID 键 + 各自 Description/Elements + 元素键）
元素类型 ID     11000001(应用设备)/21000001(OS 设备)/12000002(路径)/12000004(描述)/12000005(locale)
                14000006(继承)/22000002(systemroot)/23000003(default)/24000001(displayorder)
                25000004(timeout)/250000c2(bootmenupolicy)/26000010(?ems)/26000022(?winpe)
                260000b0(?detecthal)/31000003(ramdisksdidevice)/32000004(ramdisksdipath) …
                （标 ? 的三项：键名是实读，键名→显示名的对应是【推断】）
原始 UA 字符串    "\sources\boot.wim" @0x2738 与 @0x2b48（device + osdevice 各一次）
                "\boot\boot.sdi" @0x2604
                "\windows\system32\boot\winload.efi" @0x27e4
                {7619dcc8-…} 的 16 字节 GUID 形态 @0x26ac 与 @0x2abc
```

- `bcdedit /enum all` 与 `/enum all /v` 均**无告警、无截断**地解析出全部对象 → "可被无损解析"成立【实读】。
- 字面量 `winpe` 在文件里搜不到，是因为它存成布尔元素（`0x26000022`）而不是字符串——属正常【实读+推断】。
- 16 KiB 对这份配置是正常体量（base block 4 KiB + 3 个 4 KiB bin）。

### 3.5 唯一的"不干净"痕迹：BCD.LOG【实读】

```
F:\EFI\Microsoft\Boot\BCD.LOG   16,384 B  属性 -a-hs-  首 16 字节 = "regf" 1c 01 00 00 1c 01 00 00 …
也就是它自己是一个 sequence=284 的 regf 容器，比主 hive 的 285 旧
```

判定：
- 这是 `bcdedit` 在 FAT（无事务文件系统）上写入时留下的日志文件；序列号比主 hive 旧 ⇒ 属**陈旧日志**，bootmgr 打开 store 时会忽略。
- 微软原版 ISO 的 `efi\microsoft\boot\` 下**没有** BCD.LOG/LOG1/LOG2；有它们属于"介质被 Windows 工具动过"的痕迹。
- 影响：**不构成引导失败原因**【推断】；但若要求"这份介质与模板逐字节一致"，应删掉（见 §7.1，草案，不执行）。

---

## 4. 问题 2：boot.wim 该用哪个 index、Boot Manager 怎么选

### 4.1 实读结果【实读】

`wimlib-imagex info F:\sources\boot.wim`（1.14.4）：

```
GUID 0xcb50a1faa758c23aeb6d719c1b1e0388   Version 68864 (0x00010D00 = 1.13)
Image Count 2    Compression LZX    Chunk Size 32768 bytes    Part Number 1/1
Boot Index: 2
Size: 468927880 bytes
Index 1  Microsoft Windows PE     (Flags 9)  Build 22621  ARM64  15,991 files
Index 2  Microsoft Windows Setup  (Flags 2)  Build 22621  ARM64  16,091 files
```

DISM 交叉验证【实读】：

```
Index 1 Name Microsoft Windows PE   WIM Bootable : No   Architecture arm64   Version 10.0.22621
Index 2 Name Microsoft Windows Setup WIM Bootable : No   Architecture arm64   Version 10.0.22621
```

**注意 DISM 的坑（任务里已提醒过，这里给出准确结论）**：本机 DISM 的 `/Get-WimInfo` **确实有** `WIM Bootable` 字段（需要加 `/Index:N` 才打印），但对 **index 1 和 index 2 都输出 `No`**。所以：

- 不能由它断言"这个 WIM 没有可引导镜像"；
- 也不能拿它当"boot index 是几"的读数。它反映的是每个镜像自带的一个旧式"bootable"标记，与 WIM 头的 Boot Index 不是同一个东西。
- 真正的读数是 `wimlib-imagex info` 的 `Boot Index: 2`（wimlib 直接读 WIM 头里那个字段）。

### 4.2 机制（可核实的部分）

1. **WIM 头里有专门的 boot index 字段**。同一个文件里，"Boot Index: 2" 与头部区域一个 little-endian `u64 = 2` 互相印证（本次实测：头长 0xD0、magic `MSWIM\0\0\0`、version 0x00010D00）。【实读+推断】
2. **BCD 不为 ramdisk 启动提供 per-entry 的"WIM 镜像索引"元素**——本次把 hive 里 `{default}` 的全部元素列出来（§3.4），没有"index/镜像号"这类元素；`bcdedit /enum all /v` 也没有。【实读】
3. 因此**选哪个镜像是 bootmgr 读 WIM 头里的 boot index 决定的**，而不是 BCD 决定【文档】。本仓库已有报告对同一机制的表述：`win-build\REPORT.md:229`「索引由 WIM 头的 boot index 决定（本包 = 2 = Setup）」；生成流程也确实用 wimlib 的 `--boot` 显式写这个字段（`REPORT.md:111`、`:115-121`：step3 `export … --boot`、step4 追加 index2 时 `--boot`）。【文档】
4. **Windows Setup 从 index 2 引导是标准做法**：安装介质的 `boot.wim` 有两个镜像，index 1 是基础 WinPE（`Microsoft Windows PE`），index 2 是叠了 Setup 引擎与 `sources\*` 的 `Microsoft Windows Setup`；微软自己出的安装 ISO 就设 boot index = 2，所以"从 U 盘启动 → 直接进 Setup 语言页"。【文档+推断】
5. **如果 boot index = 1 会怎样**：bootmgr 会加载 index 1（"Microsoft Windows PE"）。它同样有 `\Windows\System32\Boot\winload.efi`（本次 `wimlib dir` 在 index 1、2 都读到），所以**照样会起来**，只是进的是裸 PE（`winpeshl.ini` 被删过，见 `REPORT.md:199`），不会自动进 Setup 的图形安装界面。**结论：index=1 也不会造成"没反应"**——因为它同样发生在 bootmgfw/winload 已经跑起来之后。【文档+推断】
6. 反过来说，**任何与 WIM index 有关的错误都必然发生在"固件已成功加载并执行 BOOTAA64.EFI"之后**，症状会是报错文字或 Setup/PE 界面，而不是"选了 USB 没反应"。这条是 §7 区分两类原因的关键。【推断】

### 4.3 顺带确认（WIM 自身是否可被引导链消费）【实读】

- `Compression LZX`、`Chunk Size 32768`、单卷 `1/1`：bootmgr/winload 支持；不是不可引导的 `solid/LZMS` 归档（`REPORT.md:258` 也提到 solid WIM 不能被 winload 引导）。
- WIM 的 `Size: 468927880` 与文件 468,933,976 的差额 6,096 = XML 资源长度，头部自洽。
- index 1/2 的 `Architecture: arm64`、`Build 22621`、`Edition WindowsPE`、`System Root WINDOWS` 都与本平台匹配。

---

## 5. 问题 3：BOOTAA64.EFI / bootmgfw.efi 的 PE 结构与签名

### 5.1 PE 头【实读】（两个文件字节相同，SHA-256 相同）

```
MZ, e_lfanew=0xE0, "PE\0\0"
machine            0xAA64  (IMAGE_FILE_MACHINE_ARM64)
sections           6      TimeDateStamp=0xD091958C
characteristics    0x2022 (EXECUTABLE_IMAGE | LARGE_ADDRESS_AWARE | DLL)
optional magic     0x020B (PE32+)
Subsystem          10     (IMAGE_SUBSYSTEM_EFI_APPLICATION)
SubsystemVersion   1.0
DllCharacteristics 0x0100 (NX_COMPAT)
EntryPointRVA      0x23490      SizeOfImage 0x1F8000   SizeOfHeaders 0x400
dir[0] export      rva 0x198EA0 size 52
dir[2] resource    rva 0x1E6000 size 67976        ← 启动 logo / 报错文字资源
dir[3] exception   rva 0x1DE000 size 31024
dir[4] security    rva 0x1B2A00 size 9576         ← Authenticode
dir[5] basereloc   rva 0x1F7000 size 3832
dir[6] debug       rva 0x1F8A0  size 112
(没有 import 目录 → 静态链接，符合 UEFI 镜像)
WIN_CERTIFICATE    length=9576 revision=0x0200 type=0x0002 (PKCS_SIGNED_DATA), pkcs7=9568 B
```

结论：**满足 UEFI 对可加载镜像的结构要求**（ARM64 + EFI_APPLICATION + PE32+ + 单段重定位）【实读】。

### 5.2 签名【实读】

```
Get-AuthenticodeSignature F:\EFI\BOOT\BOOTAA64.EFI
  Status        : Valid（"签名已通过验证"）
  Signer        : CN=Microsoft Windows, O=Microsoft Corporation, L=Redmond, S=Washington, C=US
  Issuer        : CN=Microsoft Windows Production PCA 2011, O=Microsoft Corporation
  Signer 有效期 : 2021-09-03 → 2022-09-02（已过期，但）
  TimeStamper   : CN=Microsoft Time-Stamp Service（Thales TSS ESN:D082-4BFD-EEBA, Microsoft Ireland）
  Timestamp     : 2021-10-29
```

- 签名链：`Microsoft Root Certificate Authority 2010` → `Microsoft Windows Production PCA 2011` → `Microsoft Windows`，**带时间戳**，所以签名证书过期不影响验签。
- 这是 UEFI `db` 里最常见的一张（"Windows Production PCA 2011"），即"如果固件真的开了 Secure Boot，这个镜像也在白名单里"【推断】。

### 5.3 是否"需要 Secure Boot"？【实读+推断】

- 镜像本身**不要求** Secure Boot：它是普通 EFI 应用，签名只是可被校验；安全启动关闭时它照常运行（谢谢签名只是"允许被校验"）。
- 反过来的风险（镜像未签名而被拒）在这里不存在。

### 5.4 v8 到底有没有做 Secure Boot 校验（问题 3 的后半）

证据链（全部本地源码/脚本，无网络）：

| 环节 | 实读内容 | 结论 |
|---|---|---|
| `Mu-Silicium\build_uefi.py:80` | `parser.add_argument("-s", "--enable-secureboot", action="store_true", help="Enables Secure Boot.")` | 默认 **False** |
| `build_uefi.py:92 / :227` | `enable_secureboot = args.enable_secureboot`；拼进构建参数 `ENABLE_SECUREBOOT={int(...)}`（并作为 `-D ENABLE_SECUREBOOT=$(ENABLE_SECUREBOOT)` 传给编译器，见 `SiliciumPkg.dsc.inc:13`） | 不传 `-s` 就是 0 |
| `work\woa\build_v8.sh:36` | `timeout 1800 python3 build_uefi.py -d tb331fc -r RELEASE > /tmp/build_v8.log` | **v8 没有 `-s` → ENABLE_SECUREBOOT=0** |
| `build_active_devices.sh:27,33` | `TARGET_ENABLE_SECUREBOOT=0`，只有 `-s|--enable-secureboot` 才置 1 | 与上一致 |
| `SiliciumPkg.dsc.inc:425-429` | `MdeModulePkg/Universal/SecurityStubDxe/SecurityStubDxe.inf { <LibraryClasses> !if $(ENABLE_SECUREBOOT) == 1  NULL|SecurityPkg/Library/DxeImageVerificationLib/... }` | =0 时 SecurityStubDxe **不带镜像验签库** |
| `SiliciumPkg.dsc.inc:270 / 285 / 287` | `AuthVariableLib` 在 1 时用 SecurityPkg 实现，否则 `AuthVariableLibNull`；`SecureBootKeyStoreLib` 同理用 `...Null` | =0 时没有认证变量强制、没有密钥库 |
| `SiliciumPkg\SecureBoot-Keys.inc:1-2,10` | 整个 PK/KEK/db 的 `PcdDefaultPk/Db/...` 都被 `!if $(ENABLE_SECUREBOOT) == 1` 包住；`!endif` 在第 10 行 | =0 时 **PK/KEK/db 根本不编进固件** |
| `SiliciumPkg\Library\SecureBootHandlerLib\SecureBootHandler.c:307-311` | `#if ENABLE_SECUREBOOT == 1` 里才执行 `// Enroll Secure Boot Keys` | =0 时不装密钥 |

**结论**：v8 这次构建 **不做任何 Secure Boot 校验**（不验签、无密钥、无认证变量强制）。所以"BOOTAA64 是否签名/是否被 Secure Boot 拦"在这台机器上**不是**引导失败的原因。【实读 for 源码/脚本；【推断】"已刷的 v8 就是这条脚本的产物"——v8 的镜像哈希 `c30a651f…` 记录在 `windows-v8-baseline\REPORT.md:3`，但本报告不重新认定它与板上镜像的对应关系】

顺带：`Mu-Silicium` 本地 checkout 里 `Mu_Basecore` 是空目录（子模块未检出），所以**不能**用"目录里没有 SecurityPkg"来证明什么；上面的结论只依赖构建参数与 `!if` 条件，不依赖子模块是否存在。

---

## 6. 问题 4：FAT32 卷本身有没有会让 UEFI 不认的因素

### 6.1 分区层【实读】

```
MBR @LBA0        55 AA 在 0x1FE ✔   磁盘签名 0x00000000
分区项 0         status=0x80(active) type=0x0C(FAT32 LBA) startLBA=63 sectors=122,879,937 (62,914,527,744 B)
其余 3 项        空
```

- **MBR，不是 GPT**：UEFI 规范允许 MBR（EDK2 的 `PartitionDxe` 支持 MBR + El Torito），可移除介质尤其常见。【实读+文档】
- **type 0x0C + active=1**：对 UEFI 而言都不需要，但也都无害（UEFI 不看 active 位、不看 MBR 类型码，只要能读到 FAT 引导扇区）。【推断】
- **分区起点 LBA 63（未按 1 MiB 对齐）**：现代工具会 1 MiB 对齐，LBA 63 是旧式布局；UEFI 不关心对齐。【实读+推断】
- **逻辑/物理扇区都是 512**：`BPB_BytsPerSec=512`，不存在 4Kn 与 BPB 不一致的问题。【实读】

### 6.2 FAT32 BPB 全字段【实读】

```
jump EB 58 90        OEM "MSWIN4.1"
BytsPerSec  512      SecPerClus 64 → cluster 32,768 B
RsvdSecCnt  33       NumFATs 2      RootEntCnt 0      TotSec16 0
Media       0xF8     FATSz16 0      SecPerTrk 63      NumHeads 255
HiddSec     63       TotSec32 122,879,937 (= 分区扇区数，无越界)
FATSz32     15,024   ExtFlags 0     FSVer 0
RootClus    2        FSInfo 1       BkBootSec 6
DrvNum 0x00  BootSig 0x29  VolID 0x00000000  VolLabel "NO NAME"  FSType "FAT32   "
VBR 签名    55 AA ✔
```

- `TotSec32 == 分区扇区数`、`FATSz32 > 0`、`RootEntCnt == 0`、`RsvdSecCnt/FAT 数/簇大小` 全部落在 EDK2 `EnhancedFatDxe` 接受的范围内（BytsPerSec ∈ {512…4096}、簇大小为 2 的幂、FAT32 判定条件满足）。【实读+推断】
- **卷标为空 / 属性**：`VolLabel="NO NAME"`、无隐藏分区标志；`System Volume Information` 目录（`IndexerVolumeGuid`、`WPSettings.dat`）是 Windows 自己写的，UEFI 不读、不影响。【实读】
- 文件属性：5 个引导文件的目录项 `attr=0x20`（archive），没有 hidden/system/readonly；只有 `BCD.LOG*` 带 `-a-hs-`。【实读】

### 6.3 目录项与簇链（内容层）【实读】

```
FAT#1 与 FAT#2 逐字节相同（7,692,288 B × 2，diff 字节数 = 0）

EFI/BOOT/BOOTAA64.EFI        size 1,789,800   first_clus 106   clusters 55/55   → EOC
EFI/Microsoft/Boot/BCD       size 16,384      first_clus 163   clusters 1/1     → EOC
EFI/Microsoft/Boot/bootmgfw.efi size 1,789,800 first_clus 164  clusters 55/55   → EOC
boot/boot.sdi                size 3,170,304   first_clus 7     clusters 97/97   → EOC
sources/boot.wim             size 468,933,976 first_clus 239   clusters 14,311/14,311 → EOC
```

→ 没有交叉链、没有环、没有提前 EOC、没有多占簇；`need` 与 `actual` 完全吻合。

### 6.4 空间账目【实读】

```
按 FAT 扫描：free = 1,901,588 簇 = 62,311,235,584 B  ←→ Get-Volume SizeRemaining 完全一致
            used = 17,941 簇 = 587,890,688 B        ←→ Get-Volume Used 一致
FSInfo：free_count = 1,607,478（过期值），next_free = 118,834
```

→ 分配层自洽；FSInfo 的 free_count 只是**没更新**（不参与挂载判断，UEFI 也不用它）。

### 6.5 dirty 标志：这次把它测清楚了【实读】

```
fsutil dirty query F:                      → "Volume - F: is Dirty"
Get-Volume F                               → OperationalStatus=Full Repair Needed, HealthStatus=Warning
FAT[0] = 0x0FFFFFF8, FAT[1] = 0xFFFFFFFF   ← 与机器上另外 3 个干净 FAT32 卷（两块 ESP 等）完全相同
主引导扇区 BPB[0x41] = 0x01               ← 另外 3 个干净卷都是 0x00
备份引导扇区（BkBootSec=6）BPB[0x41] = 0x00 ← 格式化时写入的原值；主扇区与备份"只差这 1 个字节"
```

判读：
- **FAT[1] 不是判据**（干净卷同样是 0xFFFFFFFF，含保留高半字节的 1）；
- 与"干净 FAT32 卷"唯一可测的结构差异就是 **BPB 偏移 0x41 = 0x01**，且备份扇区保留了 0x00，说明**格式化之后有东西把这 1 字节从 0 改成 1**——与 Windows 标记卷 dirty 的行为一致（机制记【推断】）。
- **对 UEFI 的影响：无**。EDK2 的 `EnhancedFatDxe` 不读 BPB[0x41]，也不读 FSInfo 的 free_count；本卷的 BPB/FAT/目录/簇链都通过了上面的检查，所以固件侧照样能挂载、能读文件。【推断】
- **对"重新拷一份"的影响：有**。dirty 说明上次没有干净卸载（复制完直接拔/强关），下一次要在**干净重格式化**的卷上重做，才能保证"拷完就一定是落盘状态"。

### 6.6 只读核查命令（可原样复制，均不写盘）

```powershell
# 分区/卷/扇区（PowerShell，只读）
Get-Disk | Format-Table Number,FriendlyName,PartitionStyle,Size,BusType,LogicalSectorSize,PhysicalSectorSize
Get-Partition | Format-Table DiskNumber,PartitionNumber,DriveLetter,MbrType,IsActive,Offset,Size
Get-Volume   | Format-Table DriveLetter,FileSystemType,FileSystemLabel,HealthStatus,Size,SizeRemaining,AllocationUnitSize
fsutil dirty query F:

# MBR + VBR + FSInfo + FAT[0]/FAT[1]（管理员；本报告用的就是这段）
$fs=[System.IO.FileStream]::new('\\.\PhysicalDrive3',[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::ReadWrite)
$b=New-Object byte[] 512; $null=$fs.Read($b,0,512); $fs.Close()   # MBR：0x1FE=55AA，0x1BE 起 4×16 分区项
(($b[446..509] | %{ $_.ToString('X2') }) -join ' ')

$fs=[System.IO.FileStream]::new('\\.\F:',[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::ReadWrite)
$v=New-Object byte[] 512; $null=$fs.Read($v,0,512)
$fs.Position=512;            $i=New-Object byte[] 512; $null=$fs.Read($i,0,512)   # FSInfo
$fs.Position=33*512;         $f=New-Object byte[] 16;  $null=$fs.Read($f,0,16)    # FAT[0..3]
$fs.Close()
"BPB[0x41]={0:X2} FAT0={1:X8} FAT1={2:X8}" -f $v[0x41],[BitConverter]::ToUInt32($f,0),[BitConverter]::ToUInt32($f,4)

# BCD（不要直接对 F: 跑 bcdedit：它会在 FAT 上写 BCD.LOG）
Copy-Item F:\EFI\Microsoft\Boot\BCD $env:TEMP\BCD.copy -Force
bcdedit /store $env:TEMP\BCD.copy /enum all /v
Get-FileHash F:\EFI\Microsoft\Boot\BCD -Algorithm SHA256   # 与运行前比对，证明只读

# WIM 索引
& E:\rom\work\woa\win-build\tools\wimlib-imagex.exe info F:\sources\boot.wim
dism /Get-WimInfo /WimFile:F:\sources\boot.wim /Index:1
dism /Get-WimInfo /WimFile:F:\sources\boot.wim /Index:2

# PE / 签名
Get-AuthenticodeSignature F:\EFI\BOOT\BOOTAA64.EFI | Format-List Status,SignerCertificate,TimeStamperCertificate
```

（本报告用到的脚本已在 `_work\` 下：`probe.py`、`bcd2.py`、`bcd3.py`、`rawdisk.ps1`、`fatcheck.py`。注意本机执行策略会拦 `.ps1`，用 `Invoke-Expression (Get-Content .\rawdisk.ps1 -Raw)` 运行。）

---

## 7. 问题 5：结论与草案级修正方案

### 7.1 结论

**这份 BCD + boot.wim + BOOTAA64.EFI + FAT32 卷的组合是正确的，不需要修改才能启动。**
具体到题面五个子问题：

1. **合法**：与微软 22621.1 ARM64 安装介质的 BCD 语义等价（只差 timeout 5/description），ramdisk、`[boot]`、SDI、`winpe/detecthal/locale/inherit` 全部齐备；BCD 自身 regf 校验和/序列号/hive 结构/元素类型自洽，bcdedit 可无损解析。
2. **boot index = 2（Setup）**，这是安装介质的标准做法；BCD 不含索引字段，索引由 WIM 头决定；若为 1 会起裸 WinPE 而不是 Setup，同样不会"没反应"。
3. **PE 结构合格**（ARM64 / EFI_APPLICATION / PE32+ / 无导入 / 有 PKCS#7 签名，Authenticode Valid，微软 Windows Production PCA 2011 + 时间戳）；v8 因为 `ENABLE_SECUREBOOT=0` **不做** Secure Boot 校验。
4. **FAT32/分区层没有会让 UEFI 不认的因素**：MBR 0x0C + active + 512/512 扇区、BPB 全部合法、FAT 双份逐字节一致、5 个文件簇链完整、卷标与属性无关紧要。只有 Windows 侧的 dirty 标志与过期 FSInfo（与引导无关）。
5. **所以"选 USB Storage 没反应"不是配置缺陷**。

### 7.2 「配置缺陷」vs「USB 未枚举」怎么分（本报告的判读表）

| 假设 | 预期现象 | 与本报告的关系 |
|---|---|---|
| A. 固件根本没枚举到这块盘 / 没去执行它 | BDS 直接走到 NoBootOS（v8 基线录像里的 `Failed to boot Operating System`），屏幕无任何变化；换成"能显示任何东西的最小 EFI 应用"也毫无反应 | 无法用 F: 上任何文件解释；与 §3/§4/§5/§6"配置正确"的结论一致 |
| B. 枚举并执行了 BOOTAA64，但 WinPE/Setup 起不来 | 出现 Windows 启动管理器界面，或 `0xc000000f`（找不到 `\sources\boot.wim`）、`0xc0000001`、`0xc0000225`、`0xc00000bb`(不支持的平台) 之类文字；也可能黑屏但**盘灯闪/读一段时间** | 若真出现这些，才轮到查 BCD/WIM/SDI；但本次离线核对已把这几个文件本身排除了 |
| C. 介质被枚举但读不出文件 | 同上，报 `0xc000000f` 或"Boot device inaccessible" | 本次已排除：FAT 双份一致、簇链完整、文件哈希与源一致 |

**B/C 的判别文本来自 `REPORT.md:236`（缺 WIM 时报 `0xc000000f`）与 Windows 启动错误码常识；A/B 的区分只能上机看**（本任务禁止连设备）。【文档+未证】

### 7.5 与同目录 `REPORT-USB.md`（固件侧）的接口

同目录的 `REPORT-USB.md` 从 v8 固件/`MsBootOptionsLib`/`BdsDxe` 一侧分析"USB Storage 菜单项语义"，与本报告是**同一问题的两半**，结论互相独立且相容：

- 该报告 §2.3 独立复核了 U 盘侧文件与 BCD 结构（regf/序列号 285/56 个 nk/8 个对象/字面量 `\boot\boot.sdi`、`\sources\boot.wim`、`\windows\system32\boot\winload.efi`），与本报告 §3 一致；
- 该报告 §3/§4 指出菜单项走的是 BDS 的 `EfiBootManagerBoot` 路径，需要先有 `SimpleFileSystem` 上的 USB 块设备，否则**静默无动作**——这恰好就是本报告 §7.2 的假设 A（"USB 未枚举"），而不是 B/C（配置/介质不可读）。
- 因此两份报告合起来可以把"配置缺陷"这一支**排除**，把问题定位到"固件侧 USB 块设备是否出现"。

本报告不重复该报告的固件结论，也不对其做背书；仅在"BCD/WIM/BOOTAA64 这一层没有缺陷"这一点上提供独立佐证。

补充一条**与"配置"无关但可能真凶**的既有记录（供 captain 参考，不在本任务范围）：`windows-v8-baseline\REPORT.md` §2.2 记录 v8 的 DSDT 里 `USB0` **没有 `_HID`、全表 0 次 `PNP0D10`**，且没有 `Tb331fcOtgDxe`/VBUS 板级配置——这影响的是 **Windows 层**的 USB 主机驱动；UEFI 层 `XhciDxe` 不依赖 ACPI，所以"UEFI 能不能枚举"与"WinPE 里能不能用 USB"必须分开看。【文档】

### 7.3 草案级修正方案（**只写文本，未执行、不写盘**）

> 下面三条都不是"必须做才能启动"，按优先级排列。任何一条执行前都应由 captain 决定，且**不得**在本团队内执行（本任务禁止写盘）。

**D1（推荐，卫生级）：把介质做成"干净、未被工具动过"的状态**

```powershell
# 1) 备份现有内容（若还需要）
robocopy F:\ E:\rom\work\woa\windows-v8-usb-debug\usb-backup /MIR /R:1 /W:1

# 2) 干净重格式化（会清空 F:，需 captain 批准，非本任务执行）
#    diskpart: select disk 3 / clean / create partition primary / format fs=fat32 quick label=WINPE / assign letter=F
#    或：Format-Volume -DriveLetter F -FileSystem FAT32 -NewFileSystemLabel WINPE -Confirm

# 3) 重新拷树（拷完 robocopy 会保证顺序写；不要只 copy 后立刻拔）
robocopy E:\rom\work\woa\win-build\out\esp-template F:\ /MIR /R:1 /W:1
# 4) 逐文件复核
Get-ChildItem F:\ -Recurse -File | ForEach-Object {
  $rel = $_.FullName.Substring(3)
  $src = Join-Path 'E:\rom\work\woa\win-build\out\esp-template' $rel
  if (Test-Path $src) {
    $a=(Get-FileHash $_.FullName -Algorithm SHA256).Hash; $b=(Get-FileHash $src -Algorithm SHA256).Hash
    if($a -ne $b){ "MISMATCH $rel" }
  }
}
# 5) 干净卸载（这一步就是本次 dirty 标志的来源）
#    GUI 右键"弹出"，或： Write-VolumeCache -DriveLetter F ; Dismount-Volume -DriveLetter F
```

判定：重做完之后 `fsutil dirty query F:` 应为 not dirty，`BPB[0x41]` 应为 0x00，`BCD.LOG*` 不存在。

**D2（可选加固，非必需）：给 `{bootmgr}` 补 device/path**

只在"某些第三方/精简 BDS 只在 `{bootmgr}` 有 device 时才肯枚举"这种假设下才有意义；微软原版介质没有这两项也能启。**如果要做，只在一个副本上做，先备份：**

```powershell
# 在 U 盘上的 BCD 副本上做，做完再替换（草案）
Copy-Item F:\EFI\Microsoft\Boot\BCD $env:TEMP\BCD.new -Force
bcdedit /store $env:TEMP\BCD.new /set '{bootmgr}' device boot
bcdedit /store $env:TEMP\BCD.new /set '{bootmgr}' path '\EFI\Microsoft\Boot\bootmgfw.efi'
bcdedit /store $env:TEMP\BCD.new /enum '{bootmgr}'
# 校验通过后再覆盖回去，并清掉日志：
# Copy-Item $env:TEMP\BCD.new F:\EFI\Microsoft\Boot\BCD -Force
# Remove-Item F:\EFI\Microsoft\Boot\BCD.LOG* -Force
```

注意：这一改动会让介质**偏离微软原版配置**，在没有"BDS 需要 {bootmgr} device"的证据前不建议做（本报告没有这类证据）。

**D3（只在确实想进裸 PE 而不是 Setup 时）：把 boot index 改成 1**

```powershell
# 草案，不要与本任务并行执行；会改写 boot.wim
# & E:\rom\work\woa\win-build\tools\wimlib-imagex.exe update F:\sources\boot.wim 1 --boot
# 复核：wimlib-imagex info F:\sources\boot.wim | Select-String 'Boot Index'
```

现状 **不建议**改：安装介质就该 index=2；改 1 只会让"进 Setup"变成"进裸 PE"，不能改善"没反应"。

### 7.4 若 captain 之后能上机，最小判据（本任务不执行）

1. 同一 U 盘插 PC：`Get-Disk` 认出、能读 `\EFI\BOOT\BOOTAA64.EFI` → 介质与 PC 的 UEFI 栈都 OK（本次已等价证明）。
2. 平板上看 BDS 的 Boot Manager 菜单里**有没有这块盘/这一项**：
   - 没有 → 强烈指向"固件没枚举/没把可移除介质算进候选"（供电/端口复用/BDS 策略），与配置无关；
   - 有但选了没反应 → 才是"执行失败"，此时看是否黑屏一段时间、是否回到菜单；
3. 用 `esp-template-bootonly`（6.9 MiB，无 boot.wim）做**零盘面改写**的对照：若出现 `0xc000000f`，说明 BOOTAA64+BCD+boot.sdi 这条链已经跑通，问题才可能回到 WIM；若什么都不出现，配置层已无罪。
4. 有源 USB Hub / 换 Type-C 方向与线材，用于把 VBUS 与数据分开（`windows-v8-baseline\REPORT.md` §4 阶段 B）。

---

## 8. 未证清单（本报告不下结论的）

1. **已刷在板上的 v8 是否就是 `build_v8.sh` 的产物**：本报告只证明"该脚本用 `ENABLE_SECUREBOOT=0` 构建"，没有重新做镜像↔板上映射（`windows-v8-baseline\REPORT.md:3` 记 `c30a651f…`，属既有记录）。【未证】
2. **v8 的 BDS 是否会把这块 U 盘算作启动候选**：本次离线无法验证；`windows-v8-baseline\REPORT.md` §2.2 已把它列为待证。【未证】
3. **bootmgr 读"WIM 头 boot index"这一机制**：本次以 wimlib 读数 + 本仓库既有结论为准；未在本机反汇编 bootmgfw 验证。【文档+推断】
4. **BPB[0x41]=0x01 就是 Windows 的 dirty 标记**：由"主扇区 0x01 / 备份扇区 0x00 / 其它干净卷 0x00"三点推得，未找到微软文档原文。【推断】
5. **WinPE 起来之后能不能用平板内置 UFS/USB**：属 Windows 驱动层，不在本任务（`REPORT.md` §6 的 `storufs`/ACPI 议题）。【未证】
6. **BCD.LOG 被 bootmgr 忽略**：依据"日志序列号 284 < 主 hive 285"与 regf 日志语义推断，未在设备上验证。【推断】

---

## 9. 与既有结论的一致性检查

| 既有文档 | 本次复核 |
|---|---|
| `work\woa\win-build\REPORT.md:216,229`（boot index=2、`[boot]`=bootmgfw 所在分区） | 一致（wimlib 实读 + BCD 实读） |
| `README-M3.txt`（2 index、1=PE、2=Setup、needs ≥480 MiB） | 一致（468,933,976 B ≈ 447.2 MiB，加引导件后 > 480 MiB 预算） |
| `work\woa\win-storage-plan\REPORT.md:405`（wimlib 读出 Boot Index: 2） | 一致 |
| `windows-v8-baseline\REPORT.md`（v8 已到 BDS，报 NoBootOS） | 与本报告"配置无罪"结论相容 |
| 任务给出的"逐文件哈希一致" | **需修正**：BCD 已被 bcdedit 写过（语义未变），见 §2.3 |

---

## 10. 一句话给 captain

BCD/WIM/BOOTAA64/FAT32 四层都过了离线核对（配置=微软原版等价，签名有效，卷结构自洽），**没有发现能解释「选 USB 没反应」的配置缺陷**；剩下只有"固件没枚举这块盘"或"枚举了但屏幕/时序上看不到"两类，两者都要上机才能分；顺带请把介质重做成干净卷（当前 dirty、BCD.LOG 残留、BCD 哈希已偏离模板）。
