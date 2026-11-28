# stock v4 可返回 FD 源校验草案

[loader-return.S](loader-return.S) 从历史双图加载器的 A 路线整理而来：推导附加 FD 的源地址、检查边界，只读源数据并核对 IEEE CRC32，按结果涂色，再回原厂 `primary_entry`。源码中没有 FD 目标复制或跳转到 SEC 的分支。

本次仅用 `FDCRC=0` 试汇编并核对无重定位，没生成 boot 镜像。它与历史 A 图并非同一产物；当前不提供打包脚本或可刷镜像。旧双图的 SEC 分支、标记和生成器不纳入本公开版本。

未来复核需要本地获取具备来源的 96 MiB 原厂基线（见[根 README](../README.md)）和已审计的 3 MiB Mu FD。历史**未修改** FD 的 SHA-256 是 `2b0e97509cab8be906d6a9915d43f90e99dee3be591107baf8400a650ada3ef6`。未来应从实际纳入载体的 FD 字节计算 CRC，不沿用旧双图的修改后 FD CRC。

历史布局：FD 源起于 Image `0x29c0000`（文件 `0x29c1000`），外层复制长度和内层声明均扩到 `0x2cc0000`。历史写后读回不等于运行时已装载。先读[状态](../docs/UEFI-STATUS.md)和[验证计划](../docs/TEST-PLAN.md)，不要重试历史候选。
