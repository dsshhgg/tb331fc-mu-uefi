# 接手所需文件与验证顺序

## 已实测的细条探针

| 文件 | 用途 |
|---|---|
| [address-probe.S](../address-probe.S) | 已实测的 AArch64 桩源码，输出 ImageVA / x0 / SP / x30 |
| [build.py](../build.py) | 独立、离线封装脚本；检查输入和整张输出的哈希 |
| [README](../README.md#offline-build) | GNU AArch64 binutils + Python 3 复现命令 |
| [实测记录](EVIDENCE.md#数值标识) | 基线和输出的精确字节数、SHA-256，以及回程结果 |

唯一需要自行提供的构建输入是自己合法获取、哈希匹配的 96 MiB 基线 boot 镜像。不要用型号相同但哈希不同的镜像跳过检查。OrangeFox 和 544 vendor 只属于已测 **设备环境**，不是构建所需文件。仓库不分发 OEM 镜像、设备备份、刷写包或私人录像。

## 宽条版：可汇编的研究草稿，未放行

[wide-probe-draft.S](../wide-probe-draft.S) 是供接手者审核的源码快照，不是刷机文件。可用以下命令做离线检查，不生成 boot 镜像：

```sh
aarch64-linux-gnu-as -o wide-draft.o wide-probe-draft.S
aarch64-linux-gnu-readelf -r wide-draft.o
aarch64-linux-gnu-objdump -d wide-draft.o
```

它把正的 32 位 `x0 − ImageVA` 差值和 8 位 XOR 校验编码成 20 个四色符号（高位先发送），再加同步和尾标；120 个 128 KiB 色格共 15 MiB，包含四份记录。它**不输出两项原始地址**。不要用只接受历史桩哈希的构建脚本打包这个草稿。

独立复核要补齐三件事：从最终机器码验证寄存器、无重定位、精确写屏范围以及回跳；离线验证包括相邻同色在内的录像读码和至少两份校验一致记录；从最终 boot 镜像反提桩、核对全量哈希和允许的差分。通过之后才讨论临时替换 `boot_b` 的单次测量，并按[接手指南](HANDOFF.md)独立安排复核、授权及回滚。宽条探针不加载或执行 Mu 固件。
