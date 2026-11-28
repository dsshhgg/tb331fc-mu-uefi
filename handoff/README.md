# 已实测的 stock v4 交接对照探针

需要 Python 3、GNU AArch64 binutils，以及与根 README 所列 SHA-256 匹配的 96 MiB 原厂 boot 基线。以下操作仅在主机读写普通文件，不连接设备：

```sh
python3 -B handoff/build.py /path/to/stock.img /path/to/new-output-dir
python3 -B handoff/verify.py /path/to/stock.img /path/to/new-output-dir
```

构建器会核对完整输出哈希；独立校验器从最终图中抽取机器码，检查头部、全部字节差异、寄存器使用和返回入口。构建成功不代表能在别的设备或引导器上运行。输出镜像没有随仓库分发。

| 实测变体 | SHA-256 | 2026-11-27 观察 |
|---|---|---|
| control | `c20d59221c9f75d5064eb145db201bea56d54fe64fdfaf137ecf942743867eb4` | 洋红标记、白头，后进入原厂 Recovery |
| main | `139e2234c878f443d1637fa950c30156a43b75a97ff8b703f938ff4f8df22207` | 绿／深灰／黑／深灰多周期，解得 EL1、M=0、C=0，同次 Recovery |

以上 B 槽使用 544 vendor + 原厂 Recovery，与之后细条探针使用的 OrangeFox + 544 不同。两次均记录 Recovery ADB 和 B 槽身份，最后回 A 并核对十区。`M=0` 和 `C=0` 只描述当次 EL1 控制位，不证明 stage-2、指令缓存或任意地址权限。两张图不含 FD，也没有执行 SEC。
