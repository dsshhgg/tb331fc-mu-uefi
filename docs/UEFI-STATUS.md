# TB331FC Mu UEFI 阶段记录

## 已在本机实证

- 2026-11-27 的 stock v4 handoff `main` 候选：在既定 B 槽 control/main 对照流程中，外置探针显示大块标记和可解码宽条，同次回到 Recovery。现场解得 EL1、`SCTLR_EL1.M=0`、`SCTLR_EL1.C=0`。这证明**附加 Image 桩执行和返回 Linux 的路径**。
- 2026-11-28 的大号地址遥测尚未完成。已刷细条版显示彩帧并返回 OrangeFox，A 槽 Android 和十个启动分区随后恢复核验通过；地址记录太细，未成功解码。
- 用户公开截图/UniXNU 社区端口显示 SM6225 同 SoC 的 TB128FU 可运行 UniXNU/XNU。它不是本机端口通过证据，也不是 Windows ARM 兼容证据。

## 尚无本机证据

1. 大尺寸 `kernel_size/image_size` 完整通过目标设备 ABL G2。
2. FD 字节实际进入被信任的载入内存、布局/完整校验成功。
3. Mu FD 入口/FV 跳转成功，或 SEC、DXE/BDS、UEFI 菜单、Windows 启动。

历史实验镜像 v14（2026-11-26 23:53:52 +08:00 一次 b 槽尝试）只有 Lenovo logo 与人工救援记录：`t+176.329 s` 主机复见 fastboot 出于用户手动按键，不是自动返回或超时，且当次未独立读回候选；不能推断是 ABL 拒绝或 SEC 已运行。更早的 v13（同日 21:42:01）才是 `t+396.6 s` ABL 自行回到 fastboot —— 两个数字、两种归因不可互换。2026-11-27 `layout-return` 扩尺寸尝试的颜色与 Recovery 证据矛盾，故判未定，不能当作 G2 失败证据。旧双图报告包含 SEC takeover 镜像的生成说明，其产物与哈希只用于隔离归档，不代表获准执行。

## 载体约束摘要

原 stock v4 `ramdisk_size=0`、`second_size=0`。ABL 按外层 `kernel_size` 复制未压缩 Image payload；本机交接入口为 Image 基址，`x0` 为 FDT、`x1–x3=0`。Inner `image_size=0x29c0000` 是 G2 空间校验，外层 `kernel_size` 是复制字节数。不能把缩小 inner `image_size` 当作完整 FD 已装入的证据。PE `.data/BSS` 虚拟末端是 `0x29c0000`，必须证明内核使用和清零边界，才可讨论其中放载荷。

按历史 OF+544 Recovery 条件模型，窗口对 FD 后置布局的余量依赖真实 `region_top−KernelLoadAddr`：两个 1 MiB 不同的假设分别给出约 −0.5 MiB 与 +0.5 MiB。相关输入尚未实测；条件算术不是可刷放行。

## 下一步闸门

- 离线：完成宽条/大字遥测；从最终机器码和整图复核零隙占用、外层复制长度、原厂入口回跳、全部修改区间及录像解码器。要求两份独立读码、每份校验通过、值一致。失败则改遥测协议，不重刷旧细条图。
- 若另行决定进行实测：须先新鲜读取完整设备基线、锁定写者，保留 A 与 B 的 OrangeFox+544，完整备份/读回，仅临时写 `boot_b`，一次触发、连续录像、同次回 Recovery，然后切 A、全量恢复原 `boot_b`、核十区。旧授权不自动延伸至新变体。
- 窗口得到可信值后，先离线重做 FD 后置布局约束和独立审查。第一张完整 FD 测试最多只允许源 CRC/状态输出后返回，不能复制到固定目的地址，也不能跳到 FD 或 SEC。SEC、DXE/BDS 是后续独立项目，需新的单独设计和授权。

完整历史镜像、原始录像、设备序列号和含身份/凭据的事件流不在公开仓库中。
