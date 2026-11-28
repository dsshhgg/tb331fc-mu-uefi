# TB331FC stock handoff control/main 完成报告

2026-11-27 UTC+08:00，唯一设备写者 stock-b-baseline。Control 与 main 各触发一次，均观察到 Recovery ADB，随后 fastboot 实读 b 并返回 a Android。lead 核验的用户照片分别显示 control 的洋红/白头与 main 的绿/深灰/黑/深灰周期，主图按既定图例解码为 EL1、M=0、C=0。原 boot_b 与原 vendor_boot_b 已恢复，正常重启 a 后十个启动分区完整 SHA256 与本轮起始基线一致。最终验收时间12:42:19.876。

前一阶段 b Recovery 基线凭据见 [基线报告](../stock-b-baseline-run/STATUS.md)。本阶段由 lead 在基线完整回滚后明确续接，control 现场照片门禁通过后再放行 main。

## 实机流程与端点

| 项目 | control | main |
|---|---|---|
| 主机源及boot_b完整96MiB SHA256 | c20d59221c9f75d5064eb145db201bea56d54fe64fdfaf137ecf942743867eb4 | 139e2234c878f443d1637fa950c30156a43b75a97ff8b703f938ff4f8df22207 |
| vendor_boot_b完整96MiB SHA256 | d526c77b243c5277fd6fb715c9108f9bdc6f7728359ee19a383bc0442ed7a8a1 | 同左，main准备期间仅换boot_b |
| 写后全量读回及十区阶段预期核验 | 12:30:30.527通过 | 12:37:47.955通过 |
| 触发前状态 | a Android1，root，current/active0，merge none，电98% | a Android1，root，current/active0，merge none，电97% |
| T0，adb reboot recovery完成 | 12:31:03.328 | 12:38:32.477 |
| 重启前next/current | 1/0 | 1/0 |
| 首个采样ADB recovery | 12:31:20.822，T0+17.500秒 | 12:38:56.670，T0+24.188秒 |
| Recovery到bootloader命令完成 | 12:31:53.630，exit0 | 12:39:25.361，exit0 |
| fastboot getvar current-slot | 12:31:59.828，b，exit0 | 12:39:31.548，b，exit0 |
| 切a、独立读a、重启 | 全部exit0 | 全部exit0 |
| a Android确认及阶段十区核验 | 12:33:02.063确认，12:33:05.157全hash通过 | 12:40:34.021确认，12:40:36.810全hash通过 |

两轮都在 a Android 下按源size/全SHA核验、push独立tmp、设备文件size/全SHA、定向toybox dd bs4096 conv=fsync、sync、完整块设备sha256sum的次序执行。每条变更单独保存真实退出码。全部设备目标命令指定<device-serial>，fastboot devices仅用于发现。

Main 的T0预告后留15秒录像准备，再按同一触发路线执行一次。两轮采样未记录9008/900E。枚举采样间隔限制了对短暂状态的观察，首个ADB采样时间也只作为观测时间。

## 用户照片与判读归属

以下图像身份、画面内容及解码由 lead 核验用户上传原图后回传，本设备执行者没有另读原图。文件名作为附件身份记录，本目录未复制照片。

| 图像 | SHA256 | lead回传的画面证据 |
|---|---|---|
| control附件1795753880534.jpg | 7fbc2d1af0fe9a9078d44d2a02dff9cc19f48e0c15c8e5ccbb1c45c194e9c496 | 水印12:31，近全屏洋红及左侧细白条，符合control A标记 |
| main附件1795754330535.jpg | 68a0a1149cfd8d0f689de607ced43b5253a052108b68ae1805b1ddb6130cc4df | 水印12:38，稳定绿/深灰/黑/深灰周期，EL1、M=0、C=0 |
| main第二次上传1795754384962.jpg | 同上一行 | lead确认同SHA的重复附件 |

本轮取得的是已锁定main图在该b槽Recovery交接路径的EL/M/C状态标记以及同次Recovery和可恢复回程证据。后续UEFI接管仍需单独目标区与生命周期等门禁。

基线中Recovery shell曾因设备adbd无法设置SELinux子进程上下文而退出134。本阶段未重复该查询，因此缺少Recovery内live slot/kernel属性。槽位证据保留为同次Recovery reboot bootloader后fastboot current b。用户静态照片保留了可辨颜色，精确持色时长与完整录像时序需以主会话保存素材进一步核对。

## 回滚与最终正常重启

12:40:48开始回滚，新鲜主机源和a身份核验通过。12:40:56.356定向写boot_b原件，12:40:57.546完整96MiB读回2510b098…；12:41:02.278定向写vendor_boot_b原完整备份，12:41:03.433完整96MiB读回2d462c8a…。两项dd conv=fsync、sync及SHA命令均exit0。

12:41:07.993重启前十分区全量核验通过，随后bootctl set-active-boot-slot 0、current0、active0逐条exit0。12:41:10.182正常adb reboot完成。12:42:16.019确认a Android完成启动，12:42:19.876重启后最终十区全量核验通过。

最终状态为 TB331FC / <device-serial>，sys.boot_completed1，slot_suffix_a，bootctl current/active0，a已成功标记且可启动，root可用，merge none，电量96%。

| 分区 | 最终完整块 SHA256 |
|---|---|
| boot_a / boot_b | 2510b098380a573a40ee6600aa9124ced06a047c14c21e6bf7cd596fbbc3c14b |
| vendor_boot_a | d526c77b243c5277fd6fb715c9108f9bdc6f7728359ee19a383bc0442ed7a8a1 |
| vendor_boot_b | 2d462c8ae230f0e8ca743d74e6736c4c603417cdfb68ac53fb8ede3fd1d9a424 |
| init_boot_a | 2d090fb59244cf3cf55b95478b98234f4a27615fd1c63220e685f76ae79bb01b |
| init_boot_b | b34259c89525e9f0f0c9d3e4bd1b76b0114b3eb595e58c13a00fb67a3043fe5d |
| recovery_a | af282b9d574142973c9b1dd232ff67237d2151227002b5b518ed2444d2d06c10 |
| recovery_b | ee0a86c05831f590ae7c2bf7e60030442c4b6cf08d5364a47553b5884b510fa4 |
| dtbo_a / dtbo_b | ac8fc83d0818aaf7154b790398020b8cc62de9a8310c7d329a45a08980ad0c09 |

misc起始与最终SHA256均45e7a8290d5011ca1c1590e57d35dc8e5349ab6bbf9fb0cf9600860b4b8187fc，仅作为只读凭据。12:42:40.286五个本轮tmp传输文件逐个解析绝对路径、核size/hash后删除，存在性复核均通过。

## 主机保留变更

基线阶段定向启用的USB\VID_18D1&PID_D001\5E367954 Recovery接口保留启用状态。该接口原ProblemCode22，启用后Problem0。凭据见 [主机USB记录](../stock-b-baseline-run/host-usb-recovery.md)。本阶段接口正常，驱动与其他设备配置未操作。

## 原始日志和脚本

- [设备执行脚本](run_probe.py)
- [Control原始UTF-8事件](control/events.jsonl)
- [Control T0](control/t0.json)
- [Main原始UTF-8事件](main/events.jsonl)
- [Main T0](main/t0.json)
- [两原件回滚、正常重启与最终核验日志](rollback/events.jsonl)

脚本复用 [基线采集与校验模块](../stock-b-baseline-run/run_baseline.py)，本阶段设置Recovery不再读shell。

| 已收集job | 工作 | 退出码 |
|---|---|---|
| pwsh-0b272645ac39472a | control准备 | 0 |
| pwsh-15f6b1d7cd594cb3 | control单次触发与监控 | 0 |
| pwsh-f8229ed426c9461d | control回a及阶段校验 | 0 |
| pwsh-ea0ecec712bc4563 | main准备 | 0 |
| pwsh-da7f10fa47cb43e9 | main单次触发与监控 | 0 |
| pwsh-909882bf86f146ec | main回a及阶段校验 | 0 |
| pwsh-d28e04fed57b4fdb | 两原件恢复与正常重启 | 0 |
| pwsh-f2759eee4bb24104 | 重启后a及最终十区校验 | 0 |

全部后台作业已收集，无设备任务运行。本阶段设备操作完成。
