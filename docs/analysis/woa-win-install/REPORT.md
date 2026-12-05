# 在 TB331FC 上装 Windows（WOA = Windows on ARM）：走到哪、卡在哪、下一步

记录时间：2026-12-05。设备：联想小新 Pad 2024（TB331FC / SM6225-AD Divar），
刷了自制 Mu-Silicium UEFI 到 `boot_b`，Android 17 在 `_a` 槽可正常启动。
Windows 来源：`install-slim-22621-arm64.wim`（Windows 11 Pro 22621.1 ARM64，en-US，
展开约 17.5 GB 文件 / 8.9 GB 硬链接去重后实际约 8.6 GB）。

本文只写**在真机上验证过的事实**，以及由这些事实推出的路线。未验证的会标明。

---

## 1. 分区现状（真机读回，GPT 32 项，sda 逻辑扇区 4096 B）

总 30,169,088 扇区 = 115.09 GiB。与本文相关的是尾部三项：

| # | 名 | 扇区区间 | 大小 |
|---|---|---|---|
| 14 | userdata | 3252136..17670055 | 55 GiB（Android 数据） |
| 15 | windows | 17670144..28858365 | 42.68 GiB |
| 16 | esp | 28858366..30169085 | 5.00 GiB |

改造工具在 `E:\rom\work\woa\win-build\gpt\gpt3.py`（`plan` / `apply`，读 `_work\gpt_live.bin`
重写 head(3 扇区)/tail(2 扇区)，双 CRC 自校验）。改表后必须重启 Android 才会出现新分区节点。

**截至本文写作时：`sda15` 从未被格式化过**（首扇区是随机残值，不是 NTFS），
也就是说这台平板**还没有真正安装过 Windows**；此前"开机了"的画面是 WinPE。

---

## 2. 启动链（已打通）

固件（自制 Mu-Silicium UEFI，烧在 `boot_b`）→ ESP 上的 `\EFI\Boot\bootaa64.efi`
（或 `\EFI\Microsoft\Boot\bootmgfw.efi`）→ BCD → winload。

槽位切换：`adb shell su -c 'bootctl set-active-boot-slot 1'`（0=a，1=b）。
刷 UEFI 用 `fastboot flash boot_b <img>` + `fastboot --set-active=b`。

**注意**：`sda7` 是联想预置的 300 MiB WINPE 盘（LABEL `WINPE`，UUID `5D7E-904A`，
BPB 为 512 B 扇区 / 8 扇区簇 / 32 保留扇区 / 2 FAT / FATsize32 600）。
固件原先优先启动它——即使我们写了 ESP 也照样进原厂 PE。
已把该盘 `\EFI` 改名 `\EFI_OFF`（用 WSL `mtools` 的 `mren`，因为 Android 挂不上 512 扇区 FAT），
备份镜像 `winpe-stock-backup.img`（314,572,800 B）留作还原。

---

## 3. 三条硬约束（都是真机撞出来的）

### 3.1 ESP 的 FAT 必须用 512 字节逻辑扇区

- **512 B 扇区 FAT32**：bootmgr 能正常读，PE 起得来（红底窗口那次即证）。
- **4096 B 扇区 FAT32**：bootmgr 读 300 MB 级 ramdisk WIM 失败 → `0xc0000225`，
  用 301 MB 与 453 MB 两版 WIM 各复现一次。**不是 PE 缺组件，是扇区大小。**
- **Android 侧**：512 B 扇区 FAT 挂不上，`dmesg` 明确
  `FAT-fs (sda16): logical sector size too small for device (logical sector size = 512)`；
  4096 能挂。所以 **ESP 只能在电脑上离线做镜像再 dd 进 `sda16`**，不能在 Android 里挂载编辑。

### 3.2 原厂精简 PE 里 diskpart 是坏的

`sda7` 那份 298 MB PE 少了 VDS/COM 组件，任何 `diskpart` 调用都报
`DiskPart encountered an error starting the COM services.`
于是 `assign letter=`、`list volume` 全废，靠盘符找 ESP 的脚本必然失败。
完整 PE（453 MB，含 diskpart/vds/vdsutil）能起，但 4K 扇区 ESP 上又过不了 3.1。

> 结论：**不要在平板内部的 PE 里走"格式化 + dism apply + bcdboot"那套**。
> 除非换一个带 VDS 的 PE 且 ESP 是 512 扇区——两条同时满足才成立。

### 3.3 不要用 DISM 挂载修改 ARM64 PE 的 WIM

DISM mounted+commit 过的 wim 在这台固件上必然 `0xc0000225`。
可行的注入方式只有 `wimlib-imagex update`（遇到 delete 不存在的路径会 error 49 中止，
所以逐条判断存在性）。PE 内的 `startnet.cmd` 必须 CRLF，LF 会让 cmd 解析异常。

---

## 4. 选定的部署路线：电脑端预装成品 → 整块写进分区

别人能"直接装进平板内部"，本质都是**平板里已有完整系统分区**，或者用能用的安装器。
我们两条都不满足（PE 装不了盘、无第二系统），所以走等价路线：
在电脑上把 Windows 展开成一块**已安装好**的分区镜像，再原样写进 `sda15`。
写完系统就住在平板内部 UFS 上，开机直接进桌面，不依赖电脑、USB 或 PE。

### 4.1 制作 Windows 分区镜像（Windows 主机侧）

```
# 1) 20 GiB 固定 VHD，MBR 一个主分区（1 MiB 对齐），NTFS
diskpart /s scripts\make_win_part_vhd.txt

# 2) 直接展开镜像（不要挂 install.wim 改）
dism /Apply-Image /ImageFile:install-slim-22621-arm64.wim /Index:1 /ApplyDir:W:\

# 3) 注入首启应答文件 + 离线注册表
powershell -ExecutionPolicy Bypass -File scripts\post_apply.ps1
```

关键点：固定 VHD 的数据区就在文件偏移 0 处（尾部 512 B 是 VHD footer），
所以 `dd if=win11.vhd bs=1M skip=1 count=<分区MB>` 得到的就**正好是那块 NTFS 分区**。

`post_apply.ps1` 里做四件事：
- `\Windows\Panther\unattend.xml` = `scripts\unattend.xml`（specialize 自动跑 + 跳过 OOBE + 本地管理员 + 自动登录）；
- 离线 SYSTEM hive：`PagingFiles` 固定 2048–4096 MB、`HibernateEnabled=0`、`HiberbootEnabled=0`；
- 离线 SOFTWARE hive：`...\CurrentVersion\OOBE\BypassNRO=1`；
- 校验 `winload.efi`/`ntoskrnl.exe`/`bootmgfw.efi` 都在。

### 4.2 制作 512 B 扇区的 ESP（WSL 侧）

`scripts/build_esp512.sh`：`truncate 512M` → `mkfs.vfat -F 32` → `mcopy` 写入
ISO 的 `\EFI` 树（`bootaa64.efi`、`bootmgfw.efi`、`fonts`、`resources`），
BCD 换成自己用 `bcdedit /store` 生成的那份。

BCD 生成（主机侧，arch 无关）：

```
bcdedit /createstore BCD_new
bcdedit /store BCD_new /create {bootmgr} /d "Windows Boot Manager"
bcdedit /store BCD_new /set {bootmgr} timeout 3
bcdedit /store BCD_new /create /d "Windows 11 ARM64 (TB331FC)" /application osloader
bcdedit /store BCD_new /set {GUID} device partition=C:
bcdedit /store BCD_new /set {GUID} osdevice partition=C:
bcdedit /store BCD_new /set {GUID} path \Windows\system32\winload.efi
bcdedit /store BCD_new /set {GUID} systemroot \Windows
bcdedit /store BCD_new /set {bootmgr} default {GUID}
bcdedit /store BCD_new /set {bootmgr} displayorder {GUID}
```

`device partition=C:` 成立的前提：平板内**只有这一块 NTFS 卷**，Boot Manager 会把
第一个非 ESP 的 NTFS 卷认成 C:。这台机器满足。

### 4.3 写到平板（Android + root）

```
adb push esp11.img  /data/local/tmp/
adb shell su -c 'dd if=/data/local/tmp/esp11.img  of=/dev/block/sda16 bs=1M conv=fsync'
adb push win11.vhd  /data/local/tmp/
adb shell su -c 'dd if=/data/local/tmp/win11.vhd  of=/dev/block/sda15 bs=1M skip=1 count=20479 conv=fsync'
adb shell su -c 'bootctl set-active-boot-slot 1'
adb reboot
```

注意：`su -c` 里**一个 shell 只开一个块设备**比较稳（同一条 `su -c` 里连续 dd 第二个块设备
曾出现 `Permission denied`，拆成两条就正常）。写前可用"读 64 KiB 再原样写回"验证可写：

```
dd if=/dev/block/sda15 bs=64k count=1 of=/tmp/a.bin; md5sum /tmp/a.bin
dd if=/tmp/a.bin of=/dev/block/sda15 bs=64k count=1 conv=notrunc
dd if=/dev/block/sda15 bs=64k count=1 | md5sum
```

### 4.4 首次开机

specialize 自动跑 → 跳过 OOBE → 自动登录 `tb331fc`（空密码）→ 桌面。
首启会在 C: 下留 `win11-boot-stage.txt`（specialize 与 firstlogon 各写一行）和
`bcd-after-install.txt`，可用作进桌面证据。

---

## 5. 还没做 / 下一步

1. 按第 4 节把 `sda15` + `sda16` 写进去，实测首次开机（未验证，本文写作时镜像已被清理）。
2. 进桌面后：`testsigning on`，注入 `driverpack`（24 个 inf / 109 文件，12.5 MB）。
3. 触摸 `HimaxTouch` 需要 ACPI 节点，不能只灌驱动：
   现有 UEFI 底包是 v8，起不来；要用 exp22 底包重做带 SSDT 的 UEFI。
   别人给的 `boot_b_touch_*_ufs.img`（3.01 MB，带 UFS + 触摸）优先试这个。
4. 分区表里 `sda15` 是 42.68 GiB，先用 20 GiB 的 NTFS，进系统后 `diskpart extend`
   吃掉剩余，或改 GPT 把 windows 分区缩到 20 GiB 与文件系统对齐。

---

## 6. 复现用的关键文件

| 文件 | 说明 |
|---|---|
| `scripts/make_win_part_vhd.txt` | 造 20 GiB 固定 VHD + 1 MiB 对齐 NTFS 分区 |
| `scripts/post_apply.ps1` | 注入 unattend + 离线注册表 + 校验关键文件 |
| `scripts/unattend.xml` | 自动 specialize / 跳过 OOBE / 自动登录 |
| `scripts/build_esp512.sh` | 512 B 扇区 FAT32 ESP 镜像（WSL） |
| `scripts/flash_device.sh` | 平板侧 dd 写入 + 校验 + 切槽重启 |
| `src/tb331fcPkg/` | 平台包源码（DSC/FDF/DEC、DeviceBuild.py、Include、Library） |
