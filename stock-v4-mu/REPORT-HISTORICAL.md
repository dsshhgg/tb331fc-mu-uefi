# stock v4 Mu loader 双候选构建报告（纯离线；原图本轮已上机，后续限制见补充记录）

> 【补充】工作区记录显示 A 候选 `layout-return.img` 于 2026-11-27 写入 `boot_b` 并全量读回；当次照片/Recovery 端点缺失，结果未判定，日志报告已恢复原件。见 `../a-run-triage/REPORT.md`。旧 §9 的建议不构成当前放行，请勿据旧候选重试。
>
> 后续离线复核：缩小 inner `image_size` 而仍将完整 3 MiB Mu FD 放在其后，不会让 FD 进入 ABL 按外头 `kernel_size` 复制的范围。stock v4 的 boot ramdisk/second size 为零；入口 `x0=FDT`、`x1-x3=0`，未发现可使用的内核启动 ABI 来读取未加载的尾随 FD。若扩大复制/声明范围，则重新面对尚未闭合的 Recovery G2。未构建新候选，未再次刷写。以上为 lead 离线复核，尚无独立 reviewer 结论。
>
> 本文原始构建报告的日期标签在本会话中未能交叉验证，故按原文保留，不能将其当成 device-event 时间戳。

<!-- previous heading was superseded; the following body records the original two-candidate build -->

# 原构建报告正文（保留）

**原记录日期请见构建时日志；文件名/标题中的 2026-01-27 是原报告文本记录，不能由本补充核实设备发生时间。**

**离线声明：本轮全程未运行任何设备命令（adb/fastboot/EDL/串口/pnputil），未生成任何设备命令，未做放行判断，未刷任何分区。只读 `work\a17dump`、`work\woa\w1-v1*`、`work\tools`，只写 `work\woa\stock-v4-mu-loader\`。**

---

## 0. 交付物与结论摘要

| 交付 | 路径 | 字节 | SHA256 |
|---|---|---|---|
| A 图 G2 layout-return 候选 | `out\layout-return.img` | 100663296 | `f8659b9060ab41afbdb80d6c4cdcbfc8e6f97ab804d499d1f12982666242f829` |
| B 图 irreversible SEC 候选 | `out\sec-takeover.img` | 100663296 | `22f81a3926f208b3ff1a32385d4605968dedb3da5b10b30695339061d7abb0a4` |
| 自校验全文 | `out\selfcheck.txt` / `out\selfcheck.json` | — | 19 项全部 ok |
| 本报告 | `out\REPORT.md` | — | — |

- 两图均沿用**已证 v4 未压缩载体**（stock boot_a，SHA256 前缀 `2510b098`，实算一致）。
- **两图逐字节一致，只有 gate 分支点一字之差**（外加该差在 AVB hash 摘要里的密码学连带，见 §5）。
- A/B 均带 **SEC 入口内部标记**（FD+0x1000 改向 FD+0x400 的 marker），跳 SEC 前的涂色不能冒充 SEC 标记（§6）。
- 桩硬约束 7 条逐条自查通过（§7）。
- **一处已知偏差**：最终图内 FD 片段哈希 ≠ brief 写的 `2b0e97…`（SEC 标记补丁必然改 137 字节），以"源 FD 哈希命中 + 图内差异仅限标记补丁"为等价判据，见 §4.2 / §8.1。

---

## 1. 坐标系与装载布局（重要：先读这节）

v4 内核 payload 从文件第 2 页起，本工程统一：

> **Image 偏移 = 文件偏移 − 0x1000**（即 ARM64 Image 相对偏移；运行时 VA = KernelLoadAddr + Image 偏移）。

| 对象 | Image 偏移 | 文件偏移 | 说明 |
|---|---|---|---|
| 内核入口 primary_entry | 0x2550000 | 0x2551000 | 桩回程目标（相对分支） |
| 桩 | 0x2918a00 | 0x2919a00 | stock kernel_size 处 = 历史已证桩位；落在天然零隙 [0x2919a00, 0x291a000) |
| PE .data 残留（keepout） | 0x2919000..0x2919a00 | **0x291a000..0x291aa00**（0xa00 B，2339 非零字节） | 一字不改，见 §8.2 |
| 3 MiB Mu FD | 0x29c0000..0x2cc0000 | **0x29c1000..0x2cc1000** | 紧接 stock image_size=0x29c0000 之后 |
| 新 outer kernel_size / 新 inner image_size | 0x2cc0000 | — | == FD_Image 尾，同步扩 |
| 新 AVB vbmeta | 0x2cc1000 | 0x2cc1000 | avbtool 追加；footer 在 0x5ffffc0 |

**与 brief 表述的两处坐标差异（决策点，已在实现与校验中双向标注）：**

1. brief 写"FD 放在**文件偏移** [0x29c0000, 0x2cc0000)"。实现取 **Image 偏移 [0x29c0000, 0x2cc0000) = 文件偏移 [0x29c1000, 0x2cc1000)**。理由：(a) 上一轮已核的 `loader.S` 常量 `FD_OFFSET=0x29c0000` 是 Image 约定（其 SOURCE 差值依赖此约定），brief 说"按此做"；(b) 只有 Image 约定能让 `kernel_size == image_size == 0x2cc0000 == FD 尾` 三点严格同步。若 lead 独立复核后认定必须取字面文件偏移 0x29c0000，只需在 `build.py` 把 `FD_FILE/` `FD_IMAGE` 平移 0x1000 并同步改 `loader.S` 的 `FD_OFFSET`（一处常量），其余全部不变。
2. brief 写 keepout 为 "Image+0x291aa00 .. 0x291b000 那 0xa00 字节"。实测的原厂 PE .data 残留是 **文件 [0x291a000, 0x291aa00) = 0xa00 B**（2339 非零字节；已证载体 kernel_size=0x2919a00 的复制区恰好覆盖到它）。实现把 **文件 [0x291a000, 0x291b000) 整体（4 KiB）都按 keepout 处理**，两种读法都不碰（§4.9 证据）。

---

## 2. 构建命令与产物

一键复现：`python E:\rom\work\woa\stock-v4-mu-loader\build.py`（构建 + 19 项自校验 + 落盘）。实际执行的外部命令全文留档 `out\_build\build-commands.txt`，摘要：

```
wsl -d ub -- bash -c "… aarch64-linux-gnu-as … sec-marker.S → marker.o/bin + 反汇编"
wsl -d ub -- bash -c "… aarch64-linux-gnu-as loader.S --defsym FDCRC=0x6ba80917 --defsym TAKEOVER=0|1 → stub-a/b.bin + 反汇编 + nm"
python E:\rom\work\tools\avbtool.py add_hash_footer --image <img> --partition_name boot \
       --partition_size 100663296 --algorithm NONE --salt 00…00
```

中间产物（`out\_build\`）：`fd-patched.fd`（补丁后 FD）、`marker.bin/disasm.txt`（140 B）、`stub-a.bin/stub-b.bin`（各 920 B）、`stub-a.disasm.txt/stub-b.disasm.txt/marker.disasm.txt`、`diff-A-vs-stock.txt/diff-B-vs-stock.txt`（全量改动区间清单）、`*.pre-avb`（AVB footer 重建前的整图副本，可作"无 footer 备选"）。

**AVB 注意**：avbtool 对已带 footer 的镜像会按旧 footer 的 `original_image_size`（stock=0x2cac000，落在 FD 内）**截断后重建**，直接调用会砍掉 FD 尾 84 KiB。build.py 因此先在 0x5ffffc0 覆写一个 `original_image_size=0x2cc1000`（=FD 尾）的合成 footer 再调 avbtool，只截掉无用零尾。`--salt` 显式固定（Windows 无 /dev/urandom，且保证可复现）。

---

## 3. 源码改动（相对上一轮中断时的三个文件）

### loader.S（改 3 处，其余逐字未动）
1. **CHECK 宏**：CRC32 查表从 256 项 1 KiB 字节表改为 **16 项 64 B nibble 表**，字节循环改两步 nibble（13 条/字节）。多项式/init/xorout 不变（`0xedb88320` 反射、`0xffffffff`/`0xffffffff`，IEEE=zlib），已在构建机用 Python 逐步模拟与 `binascii.crc32` 对拍通过。**动机：桩总长 1792 B > 天然零隙 0x600 B（1536 B），压缩到 920 B 后整桩可放进零隙，一个原厂字节都不用覆盖。** 分块 16 KiB、192 块、1 秒计数器死线、CNTFRQ=0 fail-closed 语义不变。
2. **发布循环**（commit_copy 之后）：`dc civac`/16 B 改为 **`dc cvac` 按 CTR_EL0.DminLine 行长**（bic 对齐、xor 精确终止、全程无标志写），对齐 Mu BootShim 发布语义；随后仍是 `ic iallu → dsb sy → isb → br 0x5FC00000`。
3. **crc_table 生成器**：256 项×8 轮 → 16 项×4 轮。
   未动：SOURCE/ADR 自定位、source_guard 形态与不重叠守卫、PAINT/HOLD、`ownership_gate` 的 TAKEOVER 二选一（A/B 唯一差异点）、回跳 `b .Lstart-(0x2918a00-0x2550000)`。

### sec-marker.S（未改）
沿用上一轮源码：`msr spsel,#1`（重放被跳过的 SEC 首指令）+ `isb` → 256 KiB 白/黑交替条纹涂满 0x5c000000..0x5cf00000 → `dc civac` 清 → 1 秒保持 → 相对 `b` 回 FD+0x1004。
注：上一轮遗留的 `sec-test.o` 是旧版（2 秒保持）试装件，**已作废**，以源码重装的 `out\_build\marker.o` 为准。

### build.py（新建）
构建编排 + 19 项自校验 + 落盘；无任何设备 I/O。

---

## 4. 自校验逐项（全文见 out\selfcheck.txt / selfcheck.json）

### 4.1 头部反提（校验 1，A/B 各一）— ok
两图均为：`size=100663296`；outer `ANDROID!`/`kernel_size=0x2cc0000`/`header_size=0x630`/v4；inner `text_offset=0x0`、`image_size=0x2cc0000`、`flags=0xa`、`ARMd`；`code0=0xfa405a4d`（未动）、`code1=0x14a4627f` → 反解落点 Image+0x2918a00。新布局自洽：`kernel_size == image_size == 0x2cc0000 == FD_Image 尾`。

### 4.2 FD 片段（校验 2，A/B 各一）— ok（含 1 条已声明偏差）
- 位置/长度：**文件 0x29c1000（Image+0x29c0000），0x300000 B（3145728）**。
- 源 FD 选定实算：`work\woa\w1-v13\out\payload-v13-DEBUG.fd` SHA256 = **`2b0e97509cab8be906d6a9915d43f90e99dee3be591107baf8400a650ada3ef6`**，与 brief 期望一致（w1-v12 的 payload-RELEASE.fd 哈希 `4e51d1ce…` 不符，已弃）。
- 图内 FD 片段 SHA256 = `2877adc945d3dd02726ed42c8cce19c53662100f282d9b7ed4560ba5cd0c7608`（= 补丁后 FD）。
- 图内片段 vs 源 FD 差异**仅限 SEC 标记补丁**：`[0x400,0x48c)` 标记桩（133 个差异字节）+ `[0x1000,0x1004)` 入口改向 4 B；其余 0x2fff73 B 逐字节相同。
- **偏差声明**：brief 自校验 2 写"SHA256 应等于 2b0e97…"。最终图不可能满足——brief 自身又要求 SEC 入口标记（必须改写 FD+0x1000 首指令并在 FD+0x400 零腔放标记桩）。等价判据如上，两项都已证。

### 4.3 FD 首字与首跳（校验 3）— ok
FD+0 = `0x14000400`，反解目标 = FD+0x1000。

### 4.4 SEC TE / 结构区（校验 4）— ok
- SEC TE @ FD+0x158：`ImageBase=0x5fc00000`、`EntryRVA=0x1000`。
- `_FVH` @ FD+0x28（全 FD 仅此一处；brief 说"FD 末尾的 _FVH"，实测结构都在 FD 头部 0x0..0x200）。
- ZeroVector(0x0..0x10)/FV 头/TE 头及 FD+0x1004 之后全部与源 FD 逐字节相同；FD 首 4 KiB 内只有 `[0x400,0x48c)` 腔（原全零）+ `[0x1000,0x1004)` 入口字被动过。
- 桩尾/填充没有覆盖 FD 任何结构（桩在 0x2919d98 截止，FD 从 0x29c1000 起，相隔 663 KiB）。

### 4.5 A/B 差异（校验 5）— ok，见 §5

### 4.6 尺寸与整图 SHA256（校验 6）— ok，见 §0

### 4.7 桩反汇编硬约束（校验 7/7b）— ok，见 §7

### 4.8 桩落位（校验 8）— ok
桩 920 B 落在天然零隙 [文件 0x2919a00, 0x291a000)（0x600 B，stock 中全零）内，实际占用 [0x2919a00, 0x2919d98)，**未覆盖任何原厂字节**。

### 4.9 PE .data 残留 keepout（校验 9）— ok
[文件 0x291a000, 0x291aa00)（0xa00 B，2339 非零字节，已证载体复制区实际覆盖）与保守扩展 [0x291aa00, 0x291b000) 均与 stock 逐字节相同——**没有清零**。

### 4.10 改动区间全清单（校验 10/10b）— ok
全量清单留档 `out\_build\diff-A-vs-stock.txt` / `diff-B-vs-stock.txt`（各 93450 段）。FD 区之外的改动共 74 段，实质是：
`[0x08,0x0c)` kernel_size、`[0x1004,0x1008)` code1、`[0x1010,0x1018)` image_size、桩区 [0x2919a00, 0x2919d98)（若干段，因桩内有零字节）、vbmeta 区 [0x2cc1000, 0x2cc1200)（零尾上新增）、footer 区 0x5ffffc0 起 3 段。FD 区 [0x29c1000, 0x2cc1000) 为新 FD 整体放置（stock 该处的 PE .data 残留尾段 / AVB0@0x2ca8000、0x2cac000 / 零尾被覆盖，其中 AVB0 被覆盖是 brief 明示的有意项；**0x2cac000 以前的残留尾段被 FD 覆盖属 FD 放置的必然结果**，brief 的 keepout 只点名 [0x291a000, …) 一带，未点名此处，如 lead 认为需保留请示下）。

### 4.11 AVB footer 重建（校验 11）— ok
`avbtool add_hash_footer --algorithm NONE` 成功。footer@0x5ffffc0：`AVBf v1.0 original_image_size=0x2cc1000 vbmeta_offset=0x2cc1000 vbmeta_size=0x200`；新 vbmeta(AVB0)@0x2cc1000，hash descriptor 覆盖 [0, 0x2cc1000)（含完整 FD 与桩）；avbtool 运行后 FD 片段仍与补丁后 FD 逐字节一致。旧 AVB0×2 与旧 AVBf 被覆盖（brief 有意项）。**签名语义不重建**（仅结构有效），未写 vbmeta 分区、未动设备可信分区。若需"无 footer"备选：`out\_build\*.pre-avb` 即重建前整图。

---

## 5. 两图差异点（交付要求：确切偏移与指令）

两图**只有两处**不同：

1. **gate 分支点（设计差异）**：stub+0x144 = **文件 0x2919b44（Image+0x2918b44）**，4 B 指令 `ownership_gate`，编码只差低字节：
   - A `layout-return.img`：`0x14000082`  → `b return_primary`（stub+0x34c：`msr daif,x17; isb; b <Image+0x2550000>`，回跳编码 `17f0dcab` 纯相对位移，不依赖装载基址）
   - B `sec-takeover.img`：`0x14000001` → `b precommit`（stub+0x148：EL1/M=0/C=0 复核 → 正向 16 B 复制 3 MiB FD → CTR 行长 `dc cvac` → dest CRC32 → `ic iallu`/DSB/ISB → `br 0x5FC00000`）
2. **vbmeta 内 32 B 摘要（连带差异，非独立改动）**：文件 `[0x2cc11a8, 0x2cc11c8)` = AVB hash descriptor 的 SHA256。摘要覆盖 [0, 0x2cc1000) 含 stub，gate 一字之差必然导致摘要不同。除这两处，两图 FD 片段、头部、桩其余字节全部相同（FDCRC 同值 0x6ba80917）。

B 图的 SEC 标记链（A/B 相同，只是 A 不会走到）：FD+0x1000 `0x17ffff00`（`b FD+0x400`）→ 标记桩（140 B）→ `b FD+0x1004` 回到 SEC 原第二条 `isb`，随后 `mov x20,x0` 等 SEC 原流程（x0=DTB 全程未被标记桩触碰）。

---

## 6. 标记图例与判读（对应 RUNBOOK "待审核图例"）

### 颜色图例（已证 splash VA 0x5c000000..0x5cf00000，15 MiB 满屏 + 1 秒保持）
| 画面 | 像素 | 含义 | 出现者 |
|---|---|---|---|
| 满屏绿 | `0xff00ff00` | 桩执行 + FD 区 CRC32 通过（**装载布局验证成功**：ABL 完整装载了 0x2cc0000 新长度且 FD 区字节正确） | A、B 都有 |
| 满屏橙 | `0xffff8000` | 形态/守卫失败（x0 或源指针形状、EL/M/C 复核不过） | A、B 提交前 |
| 满屏红 | `0xffff0000` | FD 区 CRC32 失败（复制长度/落位错） | A、B 提交前 |
| 白/黑 256 KiB 交替条纹 | `0xffffffff` / `0xff000000` | **SEC 入口内部标记**（重放首指令后打标，再回 SEC） | 只有 B 走得到 |
| 黑屏停机 | — | B 复制提交后 dest CRC 失败 → wfe 自旋（不返回） | 只有 B |

### A 图区分的假设与判读
- **H_A1**：ABL G2/装载闸门接受 `kernel_size=image_size=0x2cc0000`（+2.75 MiB）的新布局，并完整装载含 FD 的新长度。
- **H_A0**：闸门拒绝或装载不完整。
- **通过**：出现绿色满屏 + 同一轮返回原厂 Recovery。绿屏本身就证明 ABL 把 kernel_size 长度装到了 FD 尾。
- **失败细分**：无任何颜色 = G2/更早拒绝；红 = 到达内核入口但装载不完整/落位错；橙 = 桩形态守卫失败；有颜色但不回 Recovery = 回程被破坏（先回滚再报告）。
- A 通过后，其 CRC/布局实证可直接迁移到 B（两图仅 gate 一字 + 摘要连带之差）。

### B 图区分的假设与判读
- **H_B1**：FD 正向复制 + CTR 行长发布 + `br 0x5FC00000` 后能进入 Mu SEC（白/黑条纹 = SEC 入口内部证据，不是跳前涂色）。
- **H_B0**：复制/发布/跳转/SEC 首条失败。
- **通过**：绿屏（loader 源校验）→ 白/黑条纹（SEC 标记）。**首见条纹不要当场重启**（RUNBOOK：保持录像记录后续）。
- **失败细分**：绿后无条纹 = 跳转或 SEC 前失败（黑屏停机 = dest CRC 失败这一类，与"SEC 立即崩"不可区分，判读时并列考虑）；橙/红 = 提交前失败（按 RUNBOOK 属"意外 Recovery"，作失败/异常回程处理）；无绿 = 同 A 的更早失败。
- **不承诺**：条纹之后的 SEC→DXE、BDS、Windows 均不在本候选承诺内（分阶段，凭条纹判定 SEC 入口即可）。

---

## 7. 桩硬约束逐条自查（对应 brief 7 条）

| # | 约束 | 结论 | 证据 |
|---|---|---|---|
| 1 | 不写 SP / LR / NZCV | ✅ | 反汇编审计：msr 仅 `daifset,#0xf`、`daif,x17`（x17 保存入口 DAIF）；无 adds/subs/cmp/ands 等标志写者；无 sp/x29/x30 引用。SEC 标记多一条 `msr spsel,#1`，是 brief 指定的被跳首指令重放（切栈选择，不写 SP 值） |
| 2 | 不 BL/BLR、无栈访问 | ✅ | 全文无 bl/blr/ret；无栈寻址 |
| 3 | x0 全程只读不解引用 | ✅ | x0 仅出现在 `lsr/orr/sub` 源操作数；无 [x0]、无写 x0 |
| 4 | 间接分支落点有 BTI j | ⚠️ 见 §8.4 | 桩内唯一间接分支 `br x9`（enter_fv → 0x5FC00000）；落点在哈希锁死的 Mu FD（FD+0 首字 0x14000400 直跳 FD+0x1000），无法加 BTI j。EL1 stage-1 关闭（已证 M=0）无 GP/BTI 检查。桩自身其余全是直接 b；回程是相对 b。SEC 标记全程直接分支 |
| 5 | 复制不覆盖取指/向量/SP/源指针/未读数据，正向不重叠 | ✅ | source_guard+precommit 证明 source_end ≤ x0 < 0x5FC00000 ≤ dest，源（Image+0x29c0000 起 3 MiB）与桩（止于 Image+0x2918d98）、目标（0x5FC00000 起）三者互斥；`ldp/stp [x9/#x10],#16` 正向 |
| 6 | FD 首 4 KiB 与 FD 后使用区不被桩尾/填充覆盖 | ✅ | 桩止于 0x2919d98（零隙内）；FD 仅被 SEC 标记补丁动了 [0x400,0x48c)+[0x1000,0x1004)（brief 指定），其余结构原样；FD 之后只有 AVB footer 重建（brief 有意） |
| 7 | B：正向 16 B ldp/stp、CTR 行长 dc cvac、ic iallu、DSB/ISB、br 0x5FC00000 | ✅ | 反汇编逐条核对；CRC32 算法与 zlib 对拍通过；源指针由 ADR 自定位 + 文件布局差值推出（非猜测 ImageVA、非 x0） |

---

## 8. 已知偏差与开放风险

1. **FD 片段哈希偏差（已声明）**：见 §4.2。等价判据已证。
2. **keepout 表述差异**：见 §1 决策点 2。实现取并集（文件 [0x291a000, 0x291b000) 全保），两种读法都安全。
3. **FD 放置的坐标决策**：见 §1 决策点 1。如需字面文件偏移，改动是一处常量 + build.py 两个常量。
4. **BTI 落点**：`br x9`→FD+0 无 BTI j（FD 哈希锁死无法加），依赖已证 EL1 M=0（无 stage-1 GP 检查）；stage-2/固件级执行检查无法静态排除——属判读字段，非前置拒绝条件（stock-v4-mu-review 明示）。
5. **G2 窗口风险（A 的实验对象）**：image_size +0x2c0000 后 G2（ABL 0xa3e8 `image_size ≤ DtbLoadAddr−KernelLoadAddr`）是否仍过取决于当次 companion/reserve 组合。ch-probe/paint-proof 模型下窗口 0x47FE000（71 MiB）余量充足；但 STOCK-B-RAMDISK-FINDING 对 live b Recovery 组合算出过 0xe92000 的紧窗口。**这正是 A 图要实证的**，离线不能定论。
6. **B 的 x0 守卫**：precommit 要求 `source_end(≈0x42cc0000) ≤ x0 < 0x5FC00000`。stock-handoff-address-review 预计 x0=0x43bfe000 满足；若当次 x0 落位不同，B 显橙→回 Recovery（异常回程）。
7. **dest CRC 失败无颜色**（wfe 停机）：黑屏与"SEC 立即崩"不可区分，B 失败判读并列两种。
8. **AVB 签名语义未重建**（--algorithm NONE，仅结构有效）。历史成功 paint 图连旧 AVB0/AVBf 都原样保留仍通过，风险低；但"结构有效"≠"验签通过"。

### 拒绝条件对照（stock-v4-mu-review §拒绝条件）
- 最终文件能证明完整 FD 片段及边界 → ✅ 不触发（§4.2-4.4）。
- 源 FD 与目标/当前代码不重叠、复制方向/保存状态成立 → ✅ 不触发（§7.5）。
- 首跳未被桩覆盖 → ✅ 不触发（§4.3/4.4）。
- 外头 G2 失败 → ⏳ A 的实测判读对象。
- 事先可恢复窗口 → RUNBOOK 已备（lead 责任，不属离线交付）。
- A 失败且无独立 SEC 见证 → 坚持 A 先行、两阶段分别放行（RUNBOOK 纪律）。
- EL1/M=0、x0 未解引用、固定地址未逐页静态证明 —— 单独不构成拒绝理由，保留为判读字段 ✅ 按此执行。

---

## 9. 下一步（不构成放行）

1. lead 按 RUNBOOK 独立复核最终文件：kernel_size/image_size/text_offset、FD 片段偏移（注意 §1 双坐标）/长度/首字/TE、两图 SHA256 与 §5 差异清单、桩反汇编。
2. 两阶段分别锁定候选与放行：先 A（G2 layout-return，可返回），后 B（irreversible SEC，不承诺返回）；标记图例按 §6 审核后填入 RUNBOOK。
3. 若 lead 对 §1 两个坐标决策有异议，先按其裁定重跑 `build.py`（秒级）再锁 SHA。
