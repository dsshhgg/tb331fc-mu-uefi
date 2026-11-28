# v8 公开交付：白名单 / 来源 / 许可 复验包

本目录只做**审查用**的资料整理：给 captain 一份「哪些文件可以公开、哪些不行、依据是什么」的清单。
**没有发布任何东西，没有网络写入，没有改共享发布树或原工程，没有连设备。**

| 文件 | 内容 |
|---|---|
| `WHITELIST.md` | 候选文件清单（含每个文件的判定与理由） |
| `PROVENANCE.md` | 来源链、版本引脚、v8 与源码的对应关系（含**不能证实**的部分） |
| `LICENSE-REPORT.md` | 逐组许可证分析 |
| `VERIFY.md` | 复验命令、实测结果、待 captain 决定的阻塞项 |
| `manifest.json` | 机器可读清单（路径 / 字节 / SHA-256 / 判定） |
| `verify_handoff.py` | 复验脚本（只读），`python -B verify_handoff.py` → `RESULT: PASS` |

> 下文提到的文件路径，除特别注明外均**相对于 `tb331fc_overlay` 仓库根**（`E:\rom\TB331FC_UEFI\tb331fc_overlay`），
> 不是本目录下的文件。`README.md` / `WHITELIST.md` 等无路径前缀的名字指本目录内的报告。

## 一句话结论

- **可公开（17 个文件，40419 B）**：`tb331fc_overlay` 里 LzwPluto 自己写的平台包、配置、脚本、README、CI workflow —— 但其中 **2 个文件必须先处理**（`scripts/pack_v4_uncompressed.py` 有本机路径，`.github/workflows/build_uefi.yml` 上游未锁版本）。
- **不可公开**：`Binaries/tb331fc/**`（42 个 OEM Qualcomm EFI + 43 个 .inf + 35 个 .depex + 4 个 RawFile），来源是设备自身 `xbl.elf`，许可不明；`ClockDxe.patched.efi` 还是**改过的** OEM 二进制。
- **不可复制**：v8 二进制本身（按任务要求排除）。
- **不能声称**：`tb331fc_overlay` HEAD `743f0f1` 能复现 v8。**v8 内嵌 FD 的 SHA-256 与本地任何一份构建产物都不相同**，而且 HEAD 提交里的 `MemoryMapLib.c` 与工作区不一致。详见 `PROVENANCE.md` §4。
