# 来源与版本引脚（含不能证实项）

## 1. v8 本体

| 项 | 值 | 来源 |
|---|---|---|
| 路径 | `D:/uefi_boot_b_release_v8.img` | 用户报告 |
| 大小 | 3153920 B | 本地复算一致 |
| SHA-256 | `c30a651f3265dfd589442fdef447e5496dc1217e0ca84f10a2cb4d7d8612eea5` | 本地复算一致 |
| 可用性 | 用户报告「可用 UEFI」+ 新录像 26.88 s 出现 Silicium Logo 后 `Failed to boot Operating System` | 用户报告 / 录像 |
| 结构 | Android boot header **v4**，`kernel_size=3145840`，`ramdisk=0`，内嵌 3 MiB FD（FV@`0x1070`，`FvLength=0x300000`） | t15 离线反提 |

## 2. 源码仓库（**两个不同来源，不能混为一谈**）

### 2.1 `tb331fc_overlay`（LzwPluto 自有，平台包 + 脚本 + CI）

| 项 | 值 |
|---|---|
| 路径 | `E:\rom\TB331FC_UEFI\tb331fc_overlay` |
| HEAD | `743f0f142525f342e7a9c1021a40f366ed7e9291`（2026-11-28 21:08:17 +0800） |
| 提交信息 | `Verified on-device UEFI boot on Lenovo TB331FC (1200x2000, EnvDxe & ClockDxe patches, FD@0x5F400000, uncompressed v4)` |
| 历史 | `ac484cd` 初版 → `743f0f1` 实机验证版（**仅 2 个提交**） |
| 作者 | `LzwPluto <3261885184@qq.com>`（全部提交） |
| remote | **无**（本地仓库，未配置远端） |
| LICENSE / NOTICE | **均不存在**（只有 `README.md`）← 见 LICENSE-REPORT §3 |
| 未提交改动 | `Platforms/Lenovo/tb331fcPkg/Library/MemoryMapLib/MemoryMapLib.c`：`Display Reserved` 的 `WRITE_THROUGH_XN` → `UNCACHED_UNBUFFERED_XN` |
| 跟踪文件 | 139 个（其中 `Binaries/tb331fc` 122 个 OEM 二进制/壳文件） |

### 2.2 `Mu-Silicium`（上游工程）

| 项 | 值 |
|---|---|
| 路径 | `E:\rom\TB331FC_UEFI\Mu-Silicium` |
| HEAD | `30cadfb43a8c2a234117a5503ca5b5c0058116c1`（2026-11-25 14:50:34 +0000，`The great exynos exynosisation (#2201)`，作者 Umer Uddin） |
| remote | `https://github.com/Project-Silicium/Mu-Silicium.git`（经 `gh-proxy.com` 镜像配置） |
| 子模块引脚（index） | `Binaries` → `f878f9911485d6060620a08c098f25e8dd0de1324`；`Mu_Basecore` → `c96049e1353260dadb7477a5ab70dec868db6c65`；`Silicium-ACPI` → `f798933508a8750e75af3ea65ad63424fa8da0ac` |
| 子模块 URL（`.gitmodules`） | `Binaries` → `Project-Silicium/Device-Binaries.git`；`Common/Mu` → `microsoft/mu_plus.git`（release/202608）；`Common/Mu_OEM_Sample` → `microsoft/mu_oem_sample.git`（release/202608）；`Mu_Basecore` → `microsoft/mu_basecore.git`（release/202608）；`Silicium-ACPI` → `Project-Silicium/Silicium-ACPI.git`；`openssl` → `openssl/openssl.git` @ `67b5686b4419b4cb8caa502711c41815f5279751` |
| LICENSE | 存在，1920 B，BSD-2-Clause 风格多版权声明（Andrei Warkentin / Apple / ARM / Bingxing Wang / DuoWoA / Intel / Linaro / Microsoft / Samuel Tulach / AOSP / Linux Foundation / Travis Geiselbrecht） |
| 工作区状态 | **12 个未跟踪文件** = `Platforms/Lenovo/tb331fcPkg/*` 全套；且该套内容**比 overlay 旧**（见 §4.2） |

> **注意**：`Mu-Silicium` 里的 `Platforms/Lenovo/tb331fcPkg` 是**旧版**（`DXE Heap=0x53F00000`、`UEFI FD=0x5FC00000`、`Display Reserved=WRITE_THROUGH_XN`、`PcdFrameBufferHeight=1920`），
> 与 `/root/woa/uefi-tb128fu` 的 HEAD `df16ff0`（`TB331FC(khaje): add device pkg (Windows-on-ARM baseline)`）同源，**不是** overlay 的现行版本。
> 以 overlay 为准。

## 3. 构建与封装工具链

| 环节 | 工具 | 版本/证据 |
|---|---|---|
| EDK2/Mu 构建 | `build_uefi.py`（Mu-Silicium 自带，17835 B）+ `edk2-pytool-extensions`（`pip-requirements.txt`） | 已在 CI 中调用 |
| 平台构建入口 | `Platforms/Lenovo/tb331fcPkg/DeviceBuild.py`（`edk2_platform_build` / `edk2_update` / `edk2_parse` 全套 SettingsManager） | overlay 内 |
| 编译器 | `CLANGPDB_AARCH64_PREFIX=aarch64-linux-gnu-`（clang + lld-link） | `build_in_wsl.sh` / CI 一致 |
| BootShim | `BootShim/BootShim.bin`（352 B，`ARMd` magic @`0x38`） | 本机实测存在 |
| Android v4 打包 | `pack_v4_uncompressed.py`（overlay）+ `mkv4.py`（**外部依赖，路径 `/mnt/d/TB331FCLinux/tools/mkv4.py`，不在本仓库**） | 见 VERIFY §3 |
| 验证 | `scripts/verify_boot_img.py`（校验 `ANDROID!`、header v4、`ramdisk=0`、`ARMd`、`text_offset=0`、`flags=0xa`、FD ≥ 3 MiB、总长 < 96 MiB） | overlay 内 |

## 4. v8 与源码的对应关系 —— **只能部分证实**

### 4.1 已证实（结构层面一致）

v8 的形状与 `tb331fc_overlay` 的设计参数吻合：

| 参数 | overlay 设计值 | v8 实测 | 一致 |
|---|---|---|---|
| FD 基址 | `0x5F400000`（`tb331fc.toml [uefi_fd] base`） | MemoryMapLib `UEFI FD = 0x5F400000`（工作区版本）且 `FD Reserved = 0x5FC00000` 保留原厂 XBL | ✅ |
| FD 大小 | `0x300000` | FV `FvLength=0x300000` | ✅ |
| Android header | `header_version = 4` | header v4 | ✅ |
| kernel 压缩 | `kernel_compression = "none"` | 无 gzip 魔数，未压缩 | ✅ |
| 分辨率 | `1200×2000`（`tb331fc.dsc` PcdFrameBufferWidth/Height） | 与实机录像的 Logo 比例不矛盾 | ✅（间接） |
| 帧缓冲缓存属性 | `UNCACHED_UNBUFFERED_XN`（**仅工作区**有此值） | 显示正常 | ✅（间接，指向工作区版本） |

### 4.2 不能证实（**关键缺口**）

**v8 内嵌 FD 的 SHA-256 与本地所有构建产物都不相同**，因此**没有任何一份现有源码树被证明能逐字节复现 v8**：

| 候选产物 | 全 FD SHA-256 | 内层 FVMAIN SHA-256 |
|---|---|---|
| **v8 内嵌 FD（目标）** | `7ba915d89bee08f2d7263ca22943a978a7f30043e762989ed74aac6d0a8b6818` | `87b7e1e61cb10d1f30106cb1ced1cad661aa5c90778de20912af6cb72867b342`（5574664 B） |
| `/root/woa/uefi-tb128fu` RELEASE（2026-11-26 13:43） | `4e51d1ce85ee29ec58c52896f2b8ab809f2b0ebef2a31d3a67dc1b94395c3ba8` | `0cca85e8…`（5632008 B） ✗ |
| `/root/woa/uefi-tb128fu` DEBUG（2026-11-26 14:13） | `2b0e97509cab8be906d6a9915d43f90e99dee3be591107baf8400a650ada3ef6` | `b7117cc6…`（6512648 B） ✗ |
| `E:\rom\TB331FC_UEFI\SILICIUM_UEFI.fd`（11-28 20:12） | `00a1d844c8982283707ce0bf29abcf51fe6eefc120250313e52aeef762f7fcc6` | `0cc06143…`（5574664 B） ✗ |

补充事实：

- v8 的 `kernel_size=3145840`，但 v8 文件里有 **3984 B 尾部零填充**（最后非零字节在 `3149935`）。这与 `pack_v4_uncompressed.py` 里「`img_size` 向上取 64 KiB」的写法对不上，说明 **v8 不是由 overlay 里这份 `pack_v4_uncompressed.py` 直接产出的**，或者中间还经过 `mkv4.py` 的另一套对齐逻辑。**具体哪一步产生 3984 B 零尾，未证实。**
- overlay 的 `scripts/pack_v4_uncompressed.py` 指向 `/home/pluto/uefi_work/`，而本机 `/home/pluto` **不存在**（`/home` 为空）。说明该脚本是在**另一台机器或另一个 WSL 发行版**上跑的；本机无法原位复跑。
- `build_in_wsl.sh` 指向 `WORK=/home/pluto/uefi_work`，同样不存在。
- CI workflow 的 `git clone --depth=1 Mu-Silicium` **未锁提交**，因此即使 CI 跑通也不能声称复现 2026-11-28 的 v8。

### 4.3 结论（写进任何公开说明都必须带上）

> **`tb331fc_overlay` HEAD `743f0f1` + 其工作区未提交改动，是与 v8 设计与参数一致的「最近似源码」，但不是可逐字节复现 v8 的证明。**
> 能说的：该仓库描述了 v8 的构建方法、FD 布局、内存映射、显示与启动配置。
> 不能说的：`git clone` 该仓库后 `build` 就能得到 SHA-256 相同的 v8。

## 5. 归属

| 内容 | 归属 |
|---|---|
| `tb331fc_overlay` 全部文件 | LzwPluto（`3261885184@qq.com`），但 `DeviceBuild.py` 等源自 Microsoft `mu_oem_sample` 模板，须保留 BSD-2-Clause-Patent 头 |
| `Mu-Silicium` / `Mu_Basecore` / `mu_plus` / `mu_oem_sample` | Microsoft + Project-Silicium 及其列名贡献者 |
| `Binaries/tb331fc/**`（OEM EFI） | **Qualcomm Technologies, Inc.**（含 `Copyright (c) 2017-2021, Qualcomm Technologies Inc. All rights reserved.`）；设备取自 Lenovo TB331FC 的 `xbl.elf` |
| `Binaries/generic/QcomPkg/Drivers/{XhciDxe,XhciPciEmulationDxe}` | 由 `Device-Binaries` 子模块提供，该仓库 `license: null` |
