# 候选白名单（17 个文件 / 40419 B）

来源仓库：`E:\rom\TB331FC_UEFI\tb331fc_overlay`，分支 `main`，HEAD `743f0f142525f342e7a9c1021a40f366ed7e9291`，
作者 `LzwPluto <3261885184@qq.com>`，仅 2 个提交（`ac484cd` 初版、`743f0f1` 实机验证版）。

## A 组：可直接进入候选（15 个）

判定依据：文件由 LzwPluto 本人撰写（overlay 是该用户自有仓库），不含 OEM 二进制、不含本机路径、不含凭据、不含第三方许可不明内容。

| # | 路径 | 字节 | SHA-256 |
|---:|---|---:|---|
| 1 | `README.md` | 1940 | `7951ce723bd3252426fbce967290fd91075cd0b3f9c453b39c83af19a092e4ed` |
| 2 | `.gitignore` | 46 | `dbb35fcd6a397ecb07708b04c9af877a1f7ddff07ec8f9768027cb1867d9d1e8` |
| 3 | `Resources/Configs/tb331fc.toml` | 386 | `7de0262551cf630a1c4707580bf183153d8c0220453ab4568745bc478c90add4` |
| 4 | `scripts/verify_boot_img.py` | 2352 | `b93010a526722ad4f0926c74b112ee1a3f7ba91c5787c531e5b7ba587b4fa650` |
| 5 | `Platforms/Lenovo/tb331fcPkg/DeviceBuild.py` | 8037 | `eaf3dcc9cabe3cf5e01c979ee76eac37bcaf91042d6f92ab696820b45f19a7fb` |
| 6 | `Platforms/Lenovo/tb331fcPkg/tb331fc.dec` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| 7 | `Platforms/Lenovo/tb331fcPkg/tb331fc.dsc` | 2445 | `5aba033c7aed5b04740f4de4a08ea229ea740a7a4da8a6329112979777da7855` |
| 8 | `Platforms/Lenovo/tb331fcPkg/tb331fc.fdf` | 2168 | `df73953e3e76c735620563785c5dc06e1444b27278dc1b07ca5c8941a6519706` |
| 9 | `Platforms/Lenovo/tb331fcPkg/Include/APRIORI.inc` | 4733 | `f4f853ced7c8c5346e1300a74fc0329c3f2a529e09b802356ea736b6a72f28f2` |
| 10 | `Platforms/Lenovo/tb331fcPkg/Include/DXE.inc` | 4712 | `c53f7890870ded520b0eb6820030badd6360cb51650f208af5c518396d3f1e93` |
| 11 | `Platforms/Lenovo/tb331fcPkg/Include/RAW.inc` | 623 | `2a294fe76d61b19eb5db05382713298c3be37f120a8678e4463d917527f29f5d` |
| 12 | `Platforms/Lenovo/tb331fcPkg/Library/ConfigurationMapLib/ConfigurationMapLib.c` | 1507 | `d5ae53dcd551d6e209dccf8f253271683126c847dcfddcd85a0d04c319156b4c` |
| 13 | `Platforms/Lenovo/tb331fcPkg/Library/ConfigurationMapLib/ConfigurationMapLib.inf` | 406 | `d43514ac5ee1f0758fe3bec0e73c5ff2f4f9b31e0d3546377c54e9214cc6a7b7` |
| 14 | `Platforms/Lenovo/tb331fcPkg/Library/MemoryMapLib/MemoryMapLib.c` | 6279 | `9410488c1b9a5045d245ecf715ceb792aa130b9314dc15e7239d60a66b521272` |
| 15 | `Platforms/Lenovo/tb331fcPkg/Library/MemoryMapLib/MemoryMapLib.inf` | 413 | `159424f05f845ecb993029636bd30ac167784697855a654bf95c7a202a3378ae` |

## B 组：可进入候选，但**发布前必须处理**（2 个）

| # | 路径 | 字节 | 阻断点 | 需要的处理 |
|---:|---|---:|---|---|
| 16 | `scripts/pack_v4_uncompressed.py` | 1370 | 4 处本机绝对路径：`/home/pluto/uefi_work/…`（3 处）、`/mnt/d/TB331FC_UEFI/`、`/mnt/d/TB331FCLinux/tools/mkv4.py` | 改为命令行参数 / 环境变量，或发布时注明「示例路径，需自行改」 |
| 17 | `.github/workflows/build_uefi.yml` | 3002 | `git clone --depth=1` Mu-Silicium **未锁提交** ⇒ CI 结果不可复现；且会 `cp -r overlay/Binaries/tb331fc` 拷入 OEM 二进制 | 固定 `Mu-Silicium` 到具体 commit（`30cadfb4…` 或实测对应的那个），并把 `Binaries` 依赖改为显式声明「需自备」 |

## C 组：明确排除（不进入候选）

| 内容 | 数量 | 排除理由 |
|---|---:|---|
| `Binaries/tb331fc/**/*.efi` | 42 | **OEM Qualcomm 二进制**，从本机 `xbl.elf` 抽出；无任何再分发许可；不是 LzwPluto 的作品 |
| `Binaries/tb331fc/**/*.inf` | 41 | 同上（为包装 OEM EFI 而生成的 INF 壳，FILE_GUID 指向 OEM 模块） |
| `Binaries/tb331fc/**/*.depex` | 35 | 同上（OEM 依赖表达式，从 OEM 二进制解出） |
| `Binaries/tb331fc/RawFiles/{SecParti.cfg,uefipil.cfg,QcomChargerCfg.cfg,BATTERY.PROVISION}` | 4 | OEM 配置文件（含充电/电池/安全分区参数） |
| `Binaries/tb331fc/QcomPkg/Drivers/ClockDxe/ClockDxe.patched.efi` | 1 | **被修改过的 OEM 二进制**（0x3244 处 `c3feff54`→`1f2003d5`）。既是 OEM 内容又是第三方修改，双重排除 |
| `Binaries/tb331fc/MdeModulePkg/.../{DiskIoDxe,PartitionDxe}.efi` | 2 | EDK2 二进制的「工作版本」替换；上游源码公开，无需分发二进制 |
| `D:/uefi_boot_b_release_v8.img` | 1 | 任务明确要求排除 v8 二进制 |
| `Mu-Silicium` 整树（含 `Binaries/` 子模块） | — | 上游第三方工程，不由本仓库分发；只发布**引脚**（见 PROVENANCE §3） |

## 合计

- A 组 15 + B 组 2 = **17 个文件，40419 B**
- C 组排除：122 个 `Binaries/tb331fc` 文件 + v8 镜像 + 上游整树
