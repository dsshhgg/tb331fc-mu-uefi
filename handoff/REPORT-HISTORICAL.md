# TB331FC：stock v4 可返回交接状态探针

**2026-11-27：control 和 main 已完成实机验证。** [同轮照片与读数](../stock-handoff-probe-run/PHOTO-EVIDENCE.md) 证实原厂 v4 未压缩载体可 `ADR → BR` 到独立附加载荷，观测到 `CurrentEL=1`、`SCTLR_EL1.M=0`、`SCTLR_EL1.C=0` 后仍进入原厂 Recovery。[同轮写读与回滚状态](../stock-handoff-probe-run/STATUS.md) 由唯一设备写者记录。

以下是上机前构建与离线审计记录。此探针不嵌 FD、不碰 `0x5fc00000`、不进入 SEC。构建本身未读写设备或共享 WSL 源树。

| 候选（均为 100,663,296 B） | SHA-256 | 预期同次顺序 |
|---|---|---|
| [main](release/boot_a-stock-handoff-main.img) | `139e2234c878f443d1637fa950c30156a43b75a97ff8b703f938ff4f8df22207` | A 洋红白头约 2 s → B 交接状态宽条约 2 s → 原厂 Recovery |
| [control](release/boot_a-stock-handoff-control.img) | `c20d59221c9f75d5064eb145db201bea56d54fe64fdfaf137ecf942743867eb4` | A 洋红白头约 4 s → 原厂 Recovery；不执行 B（B 字节仍装载） |

## 证据基线

- 【文件】[成功镜像](../paint-proof/out/boot_a-paint-return.img) 实算 SHA-256 `f9146ff3461a4b546a948172d9081ba1cf7d800b474ccc08be2ffd0056460d05`；文件 `+0x2919a00` 反提的历史 236 B 与 [历史桩](../paint-proof/out/paint_return_stub.S)对应的 `f82eb2c39890f4c3bdf8defa12e27672b1559c402ead637608b9340e11147f5c` 精确匹配。[构造报告](../paint-proof/out/REPORT-return.md#L225-L252) 本身是离线记录；实际历史由用户确认洋红、[同次日志](../paint-proof/out/run-paint-return.log#L1-L5) 记录 t+18.3 s 枚举 Recovery，两者联合支持原入口、写屏和返回，不以单次耗时反推精确驻留。
- 【文件】[原厂镜像](../../a17dump/boot_a.img) 实算 100,663,296 B，`2510b098380a573a40ee6600aa9124ced06a047c14c21e6bf7cd596fbbc3c14b`。本次未改这些输入。
- 【历史实机】[v14](../w1-v14/REPORT.md) 是另一条 v1/gzip/尾接 FDT 链。[v14 实机记录](../w1-v14-device-test2/REPORT.md#L13-L36) 只有 Logo，候选未做独立读回；t+176.329 s 为按键手动救援后的枚举，retry `7→6` 不是执行证据，不能推断自然超时、SEC 或 BootShim。对照 [交接/DT 审计](../win-next-entry-audit/REPORT.md#L81-L122) 与 [方向审查](../direction-review/REPORT.md#L5-L19)：v14 的文件链结构可审计，但现场 DT 选择和是否实际交班未闭合。本轮不改变 v14、DT 或伴随分区。

## 控制流和状态纪律

1. v4 上层 `kernel_size=0x2919a00`（相对原厂 `0x2918a00` 多 `0x1000`），arm64 `text_offset=0`、`image_size=0x29c0000`（与原厂一致）。`0x2918be0 ≤ 0x2919a00 ≤ 0x29c0000`：桩末、复制上界、内核声明上界关系成立；与成功镜像的 ABL 尺寸闸门完全相同。`kernel_size` 是复制大小，不要求数值等于 `image_size`。原厂 `code0` 在 `Image+0` 仍为 `fa405a4d`；成功路径 `code1` 在 `Image+4` 分支到 `Image+0x2918a00`。[ABL 公共交接反汇编](../abl-jump-analysis/full.asm#L7554-L7562) 也是向未偏移的装载入口跳；本候选无须假定绝对内核基址。
2. A 复用历史**相同最终画面和地址**：`[0x5c000000,0x5cf00000)` 15 MiB 洋红，头 64 KiB 最后覆白。相同 PoC 步长 64 B，`dsb sy; dc civac` 循环；末次屏障在读取定时器前。A 去掉了旧桩中未输出的 EL/SCTLR 分支，不等同于历史全部机器字。两张候选 A 完全同码。
3. **唯一镜像差异**文件 `0x2919a90`（32 位分支 word `14000001` 对 `14000046`）。main：桩 `+0x94 adr x9, +0x9c`；`+0x98 br x9`；`+0x9c bti j`（不实现 BTI 的核心视为 HINT）；只有到 B 内部才读 `CurrentEL`，按 EL 1/2/3 选择对应 `SCTLR_ELn`，其他编码不读任何 SCTLR。随后填 B 并 clean；B 的 `+0x1a4 b +0x1a8` 汇入共享段。control 的门直接到 `+0x1a8`，从不到 B。见 [main 门/目标](release/main.final-disasm.txt#L53-L78) 和 [control 门](release/control.final-disasm.txt#L53-L56)。
4. `+0x1a8` 为共同第二段等待；`+0x1d4` 以 x17 **原样恢复 DAIF**，`isb`，`+0x1dc b Image+0x2550000` 原厂 `primary_entry`，不是 `ret` 到 ABL。桩只用 x9–x17，始终不动 x0–x8、x18–x30、SP、NZCV，无 `BL/BLR`。NZCV 自 `code0` 原样传递；没有旧桩的事后 `ccmp` 重放。只读取 SCTLR、不切 MMU，不写 VBAR、TTBR、PSTATE.SP 或其它系统配置，不访问 FDT、不读取猜测地址、不写任意临时 RAM。PA 不由本次推断；写指令只访问以上历史 splash VA。屏幕字节不原样恢复，由后续原厂路径重建显示。[退出链及原厂入口反提](release/main.final-disasm.txt#L122-L149)。
5. 两阶段分别用 `2*CNTFRQ_EL0` 和 `CNTPCT_EL0` elapsed delta，频率为 0 则不等待，每段独立最多 `2^30` 次轮询（不是固定秒数上限）。正常主图和对照都有约 4 s 计时；主图多一次 B 15 MiB 填充/PoC clean，不能把秒表变化单独当成 B 证据。使用正常单调计数且时间差小于 `2^63` 的符号比较；异常频率/计数的可见时间不保证。**轮询有界不能处理寄存器 trap、数据/指令 abort、DSB 卡顿、外部 watchdog/复位**；本桩无异常向量替换或异常回退保证。未自修改代码，没有额外 I-cache publish；依赖已证 stock loader 的装载/取指链。`SCTLR.C=1` 是控制位读数，不代表 framebuffer、FD 或任意 VA 的实际 cache 属性。

## B 图例与上机前判读规则

[宽条与时序图](pattern.svg) 是线性缓冲示意，并非实机照片。A 仍是大片洋红 + 头白。B 在 15 MiB 中重复 15 次，每段 256 KiB（65,536 像素）；每 1 MiB 的地址顺序为 **`[EL, M, 黑隔条, C]`**。先识别黑隔条，两侧有意义的是相邻 M/C；按循环顺序可用相邻周期复核 EL。面板行距/扫描方向可能旋转、裁剪；需要在同次录像看得到清楚的重复顺序，不能只认一个局部 hue。B 输出原始像素值如下，R/B 互换的可见颜色也列出：

| 分段 | 0 / 值 1 | 值 2 | 值 3 / 未知 |
|---|---|---|---|
| EL | 1 绿色 `ff00ff00` | 2 白色 `ffffffff` | 3 青/黄 `ff00ffff`；未知红/蓝 `ffff0000` |
| M | 0 深灰 `ff404040` | 1 洋红 `ffff00ff` | 未知中灰 `ff808080` |
| 黑隔 | `ff000000` | — | — |
| C | 0 深灰 `ff404040` | 1 橙/天蓝 `ffff8000` | 未知中灰 `ff808080` |

上机由 lead 另行协调：确认获授权的同条件槽位及 Recovery 触发、实际候选落盘全量/覆盖范围读回、vendor_boot/DTBO 等伴随分区身份、原 Android 与手动救援路线可用；外部录像连续记录重启→A→B→同次原厂 Recovery。**不应为实验牺牲唯一已知可起的原厂槽，也不靠自动回落。**

| 观测 | 能下的结论 |
|---|---|
| control 有 A 并进原厂 Recovery；main 同次 A → 完整 B → 原厂 Recovery | 获得候选独立入口的正证、可辨认的 stock 交接 EL/M/C、以及同次原厂返回见证。没有证明旧 v1/gzip、其他地址可执行或 SEC 启动。 |
| main 有完整 B（包括未知编码），没进原厂 Recovery | 已进 B 并执行了足以显示条带的代码；未知编码不报告 M/C。不能宣告完成 B 的 cache/第二等待或返回；走救援。 |
| A 后无 B，但照常进原厂 Recovery | 原厂回程有见证，B 不可判：可能未观察到、扫描/时序变化、视频漏帧等；完整 B 从未出现不是 B 未执行的证明。 |
| main 有 A、无 B/返回，control 有 A、能返回 | 在有读回且其余条件相同的前提下，**新增路径是差异区**；不能只凭无 B 定位为 `BR`、特权寄存器、B 绘制/PoC 或外部中断/看门狗中的任何一项；需要同次异常/PC 证据进一步区分。 |
| 只有 Logo / retry 变化 / 手动 fastboot | 未取得自有执行正证。不重试全 FD、不恢复 v1/gzip 配色实验，先核对候选与回滚。 |

## 为什么本轮不复制 FD；测到 B 以后具体做什么

- 【文件】从锁定身份的 [v14 镜像](../w1-v14/out/Mu-tb331fc-v14.img) 反提 gzip，FD 是**解压后** `+0x200..+0x300200`，3,145,728 B，SHA-256 `2b0e97509cab8be906d6a9915d43f90e99dee3be591107baf8400a650ada3ef6`；FV `b +0x1000`，SEC TE ImageBase `0x5fc00000` / Entry RVA `0x1000`。这是文件来源身份，**不是 stock 装载中的源地址**。
- 【文件】本地 [原厂 XBL ELF](../../zui17_images/xbl.img) 的 ph16 `PT_LOAD` 将 `_FVH` 置于 `[0x5fc00000,0x5fe20400)`，区间与 3 MiB 目标 `[0x5fc00000,0x5ff00000)` 明确重叠 `0x220400`；ph1 的 hash/cert 声明地址亦在目标内。原厂 [内存图](../../img-xbl/cfg/FD_uefiplat.cfg#L9-L27) 整段声明 `UEFI FD`，末端紧接 SEC heap `[0x5ff00000,0x5ff8c000)`、vectors、页表、UEFI Stack。原厂 SEC 字面量的栈范围是 `[0x5ff90000,0x5ffd0000)`；[v14 SEC 的实际指令](../w1-v14/out/final-disasm.txt#L127-L171) 会选 SP bank、调用全局初始化、根据 EL 改系统状态、把同一栈区清零并改 SP，EL3 的旧分支还会自环。**文件不能证明交接后原厂 FD、异常向量/依赖或栈已死；候选不得以“正好在同一个地址”为可写性证明。** ABL 本体可能位于另一 FV 或经过重定位；不能因此假定对原厂 FD 的依赖已消失，更不能把 `br SEC` 说成可返回。
- **下一门先取地址证据，不扩大写区。** B 得到 EL/M/C 后，于同一 stock 条件用 `ADR` 取得可执行 PC，减去已知 kernel-relative 指令偏移，求本次 **实际 Image VA**；并采实际 x0（DTB VA），在验证上/下界后只读 FDT header，取得 totalsize/选择树；以解析样本 vendor_boot/DTBO、ABL 的 region/复制范围、保留内存与 HYP 区为离线交叉证据。`M=0` 仍需核对安全世界/EL2 stage-2；`M=1` 须按对应 EL 的 `TCR/TTBR`、必要时 HCR 等证据确定活动 regime/物理映射与权限，不能把 VA 自动当 PA；不要加未经证明不 trap 的 AT 或任意 VA load 来冒充安全检查。若无法获取区分范围的运行期证据，不给固定地址放行。
- **先验证源，再考虑独立目的地。** 现成 0x600 零隙不够，`image_size − kernel_size = 0xa6600` 也不是空闲承诺；要编入完整 FD 必须重做 v4 段布局校验，保持或验证伴随链，证明实测 `kernel_size` 复制长度、`image_size ≤ x0−ImageVA`（只在 x0 已确认且与该 stock ABL 检查等价时）以及文件布局不会吞既有数据/签名元数据；不能把外部尾随文件或 gzip 内容当作已装载源。第一项载荷测试可用受控小、已具备 loader 覆盖的只读数据，将 PC-relative `source` 和 `end` 与实际载入区核对，检查魔数/长度和完整校验并分别返回成功/失败标记；验全量 FD 时复用离线锁定哈希, 不写任何目标。不可信的库长度先做无回绕边界检查，再 dereference；确立独立稳定工作区需交叉验证 stage-1/2 映射、R/W/X、内核正文及 BSS、ramdisk/FDT、HYP、固件/运行时回调、SP/向量/页表、DMA/TZ 保留区。没有可确认的隔离窗口即停止。
- **实际进入 Mu 是独立阶段。** 待获得无冲突目的地，再验证一小段可返回副载入（先只读证据，再单独的复制/读回/cache 发布实验）；新写指令须验证 D-cache 到 PoU/PoC、I-cache 无效及 DSB/ISB 边界。之后对 Mu 固定链接基址与 SEC 的 stack/heap/page table/vector 配置作整体重布局或受支持重定位审计。在真实 SEC 启动前仍走各自可恢复探针；未经另行设计，启动真实 SEC 不承诺能回原内核。

## 可复现与字节交付

在 `E:\rom` 运行（`local-repro` 必须是尚不存在的简单目录名；脚本只写 `stock-uefi-handoff` 的子目录）：

```powershell
wsl -d ub -- python3 -B work/woa/stock-uefi-handoff/build.py local-repro
wsl -d ub -- python3 -B work/woa/stock-uefi-handoff/verify.py local-repro
wsl -d ub -- cmp work/woa/stock-uefi-handoff/release/boot_a-stock-handoff-main.img work/woa/stock-uefi-handoff/local-repro/boot_a-stock-handoff-main.img
wsl -d ub -- cmp work/woa/stock-uefi-handoff/release/boot_a-stock-handoff-control.img work/woa/stock-uefi-handoff/local-repro/boot_a-stock-handoff-control.img
```

[汇编](handoff.S) · [构建](build.py) · [独立脚本验证](verify.py) · [工具版本](release/tools.txt) · [两次构建 cmp 记录](release/repro-check.txt)。首次组装的全局 `_start` 引用触发 JUMP26 relocation，构建器按设计拒绝产镜像；修成同节局部标签才生成发行版。该失败目录未产候选。之后在独立目录完整重建双图，`cmp` 双图逐字节一致；两套发行文件的独立回读验证均通过。未运行 SoC 模拟器或设备。

以半开区间计，两张与成功图均仅在 `[0x2919a00,0x2919be0)` 内变化 **438 B**；与原厂图仅 `[0x9,0xa)`、`[0x1004,0x1007)` 与 480 B 桩范围内共变 **444 B**。原厂零隙 `[0x2919a00,0x291a000)` 外的所有已存 payload 保留。上层签名长度为零、AVB0 `0x2ca8000` 和 `0x2cac000`、AVBf `0x5ffffc0` 原位不变；footer 指向后一个 AVB0（长 `0x380`），**AVB 哈希/签名不因保留元数据而有效**，不能推广到不同解锁或验证状态。逐段精确 byte diff、原厂 XBL 样本哈希及原图元数据见 [验证原文](release/verification.txt)；完整机器码来自最终镜像，不是对象文件反汇编：

| 反提对象 | 字节 | SHA-256 |
|---|---:|---|
| [main 桩](release/main.stub.from-img.bin) / [反汇编](release/main.final-disasm.txt) | 480 | `3e0dffc4fad465d7416f049de64b7f2cdd0cd6be83e417b06cc7ab4a02d90677` |
| [control 桩](release/control.stub.from-img.bin) / [反汇编](release/control.final-disasm.txt) | 480 | `3903b31567ffd5fe6cee6d84cf22e50967a3c9a89043054dd27cde1a0cb14690` |
