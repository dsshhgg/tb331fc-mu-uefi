# TB331FC 屏幕 90 Hz 与应用 90 FPS：离线核查

**范围**：纯离线 + 公开资料。未连接设备、未改配置/镜像、未超频、未刷机、未绕过任何反作弊。
**可复算**：[check.py](check.py) → [CHECK-OUTPUT.txt](CHECK-OUTPUT.txt)（`python -B E:\rom\work\tb331fc-90fps-research\check.py`）。

---

## 0. 一句话结论

**面板的 90 Hz 是「已证的物理模式且是唯一模式」；「应用 90 FPS」在本机两套 ROM 上默认都不成立，因为 `ro.surface_flinger.game_default_frame_rate_override=60` 把游戏层的目标帧率票投到 60，而面板没有第二个 timing 可以切。** 90 Hz 屏幕上看到的 60 fps = 每帧被重复一次（present 间隔在 11.11 / 22.22 ms 间摆动），不是"掉帧到 60"。

---

## 1. 已证（文件/实机读数，可复算）

| 事实 | 值 | 证据 |
|---|---|---|
| 活动面板节点 | `qcom,mdss_dsi_panel_p255_hx83102j_fhd_video`（"hx83102j video mode dsi boe panel"） | [dtbo_01_0x954D.dts:1767](E:/rom/work/dtwork/dtbo460/dtbo_01_0x954D.dts#L1767)；运行期由 cmdline 钉死：[dmesg_key2.txt:3](E:/rom/work/device-profile/hw2/dmesg_key2.txt#L3) |
| 物理分辨率 | 1200 × 1920，`panel-orientation="180"` | 同上；[display.txt:1](E:/rom/work/device-profile/hw2/display.txt#L1) |
| 帧率 | **`panel-framerate = <0x5a>` = 90**，节点内**只有 `timing@0` 一个 timing** | dtbo:1687 附近的单 timing；`check.py` §1 已逐个 timing 计数 |
| 时序 | hfp/hbp/hpw = 185/40/20；vfp/vbp/vpw = 118/12/8 | 同上 |
| 推算 | htotal 1445、vtotal 2058、**pixel clock = 267,642,900 Hz @90**；vsync = 11.111 ms | `check.py` §2 |
| 模式类型 | `dsi_video_mode` + `non_burst_sync_event` + DSC slice 600×20 | dtbo 节点；[DXE_Panel_p255_hx83102j_fhd_video.xml:29,34,40,41](E:/rom/work/img-xbl/cfg/DXE_Panel_p255_hx83102j_fhd_video.xml#L34) |
| 运行期确实 90 | `Successfully bind display panel '…hx83102j_fhd_video'`、`dsi_display_set_mode … hactive=1200, vactive=1920, fps=90`、`dumpsys display` = `1200x1920x90vid` | dmesg_key2.txt:211 / :567；display.txt:4 |
| 游戏层默认帧率票 | **`ro.surface_flinger.game_default_frame_rate_override = 60`**（运行期实测值） | [getprop.txt:1815](E:/rom/work/device-profile/hw/getprop.txt#L1815)；来源文件 [system_build.prop:259](E:/rom/work/interconnect-components-20261128/cfg/system_build.prop#L259)（Xiaomi missi:17 系统分区） |
| 该键在原厂的分布 | **ZUI16 本地全部 prop（vendor/r16 prop.default/img-firmware）都没有这个键**；只有 ZUI17 的 vendor 里才有（`=60`，且旁边 `enable_frame_rate_override=false`） | `check.py` §5 已逐文件探测；ZUI17 侧见 [vendor/build.prop:64,143](E:/rom/work/vendor/lenovo/TB331FC/proprietary/vendor/build.prop#L64) |
| 刷新率"总开关" | 原厂 ZUI16：`ro.config.lgsi.default_refreshrate=0`；ZUI17：`=120` + `available_refreshrates=0` + `widen_range_*=0` | [r16__prop.default:294](E:/rom/work/img-zui-diff/work/x/r16__prop.default#L294)；[r17__prop.default:314-317](E:/rom/work/img-zui-diff/work/x/r17__prop.default#L314) |
| QTI 侧刷新优化 | `vendor.display.enable_optimize_refresh=1`；`disable_idle_time_video/hdr=1`、`idle_time=0` | getprop.txt:2124 / 2115 等 |
| 省电侧限帧入口 | `persist.sys.smartpower.limit.max.refresh.rate=120`、`…normal.max.refresh.rate.support=120`、`intercept.enable=true` | getprop.txt:1060-1062、1059 |

**关键结构事实**：面板 DT 里没有第二套 timing，也没有 `qsync`/`dyn_refresh` 子节点（`check.py` §1 枚举为 `['0']`）。所以 DisplayModeDirector 能投的"物理模式"只有一个 90 Hz；任何 60/120 的选择都发生在**框架投票层**，不会改变 DSI 输出节拍。

---

## 2. 推断（证据支持，仍有别的解释）

1. **澎湃4 移植上"游戏 90 fps"默认不成立**：运行期 `game_default_frame_rate_override=60`（来源 Xiaomi `missi` system 分区）。AOSP `DisplayModeDirector` 对"游戏类"层使用 `GAME_DEFAULT_FRAME_RATE` 票（默认 60），因此除非应用自己 `Surface.setFrameRate(90)` 或指定 preferredDisplayModeId，否则目标是 60。
2. **原厂 ZUI16 里没有这条 override 键**，只有 ZUI17 才加上（并同时写 `enable_frame_rate_override=false`）。所以原厂的"游戏帧率"结论**不能从 prop 推断**，必须先实测——这是两侧证据等级的真实差别。
2. **120 的痕迹是平台常量，不是本机能力**：`smartpower.limit.max.refresh.rate=120`、ZUI17 的 `default_refreshrate=120`，都超出本面板唯一的 90 Hz。它们会被 mode 列表夹到 90（或直接无效），不构成"能上 120"。
3. **"90 Hz 下重复帧"的形态可预测**：60 fps 内容在 11.111 ms vsync 上，present 间隔会在 11.1 / 22.2 ms 之间交替（或 16.67 ms 被量化到 1 或 2 个 vsync），总平均仍是 16.67 ms。这就是"看起来 90 Hz 但游戏只有 60 fps"的判据。
4. **不要用 DT 把面板改 60 Hz**：DSC `slice-height=20` 是按 90 Hz 帧结构配的，移植文档明确记录过"跑 60 Hz 会花屏"（[TB331FC-FULL-PORT-GUIDE.md](E:/rom/work/kernel-research/ref/TB331FC-FULL-PORT-GUIDE.md) §4.4）。而且本机 DT 根本没有 60 Hz timing，改它等于自造未审时序。

---

## 3. 未知（本任务不覆盖，需有授权的实机测量）

- 原厂 ZUI16 是否给"游戏空间/性能模式"另发一张更高的票（本地无 ZUI16 的 framework 反编译，只有 prop）。
- 澎湃4 侧 `miperf`/`turbosched`/`smartpower` 是否在游戏前台时改写帧率票；现有 dump 只到 boot 后，无游戏会话。
- 温控是否限帧：已采 dmesg 里**没有任何 thermal/cooling/LMH 相关行**（仅 WLAN 一条 thermal stats 发送失败），只能算"未观测到"，不能算"不存在"。持续负载下的表现完全未测。
- 单款游戏的实际行为（未给游戏名，本报告不假定任何游戏可解锁高帧率）。

---

## 4. 怎么区分「90 Hz 显示 + 60 fps 重复帧」与「真 90 fps」

全部为**只读**测量，不需要改任何东西；由有设备授权的会话执行：

| 手段 | 真 90 fps 的样子 | 60 fps 重复帧的样子 |
|---|---|---|
| `dumpsys SurfaceFlinger --latency <layer>` | 相邻 present 时间差稳定 ≈ 11.11 ms | 差值在 11.11 / 22.22 ms 之间摆动；累计仍对齐 90 Hz 网格 |
| `dumpsys gfxinfo <pkg> framestats` | 每帧 `FrameTimeline` 的 present 间隔 11.11 ms，无 `late`/`dropped` | `presentType` 出现成对的同内容帧；`dequeueBuffer`→`present` 跨度 > 11.11 ms |
| Perfetto（`gfx` + `android.surfaceflinger.frametimeline`） | 每条 `FrameTimeline` slice 的 `vsyncId` 连续递增且 `jankType=NONE` | `vsyncId` 跳号（每帧占 2 个 vsync），或同 `presentedFrameId` 跨 2 个 vsync |
| `dumpsys display` | `mActiveModeId` 指向 90 Hz 且 `renderFrameRate≈90` | `mActiveModeId` 仍 90，但 `renderFrameRate≈60`（这正是"物理 90 / 渲染 60"的直接证据） |
| `dumpsys SurfaceFlinger` 的 Display 段 | 无 `refresh-rate` 切换记录 | 出现 60 的 `DisplayModeId`/投票记录（说明只是票，不改 DSI） |

判读纪律：**先看 `mActiveModeId` 是否 90**（决定物理层），**再看 `renderFrameRate`/present 间隔**（决定应用层）。两者混在一起就会把"面板 90"误当成"游戏 90 fps"。

---

## 5. 原厂 vs 移植：各自优先验证什么

| | 原厂 ZUI16（A14/544） | 澎湃4 移植（当前出货镜像） |
|---|---|---|
| 已证 | 面板/时序/90 Hz 与移植相同（同一 dtbo、同一 XBL XML） | 同上，且运行期 `fps=90` 有 dmesg |
| 首选验证 | ① `dumpsys display` 的 `mActiveModeId` 与 `renderFrameRate`；② 游戏会话下 `--latency`/frametime 是否有 60 的票 | ① 同上；② 检查 `smartpower.intercept`/`miperf` 是否把游戏钉在 60；③ 确认 `game_default_frame_rate_override=60` 是否被 澎湃 SF 消费（本地无源码，只能靠测量） |
| 已知差异 | 本地 prop 树里**无** `game_default_frame_rate_override`、无 `enable_frame_rate_override`（ZUI17 才有后者）；默认 60 来自 AOSP 内建值，未在本机核实 | 运行期确实读到 `game_default_frame_rate_override=60`，但本地 prop 树里**没有** `enable_frame_rate_override`，说明 override 处于"允许"状态 |
| 风险点 | 面板只有 90 Hz，UI 里若出现"刷新率"选项可能是惰性的 | 120 的 smartpower 常量与 90 Hz 面板不匹配，属平台常量漂移，不是可调能力 |

---

## 6. 最小可撤销建议（按代价从低到高）

1. **先只测不改**：只读 `dumpsys display` / `--latency` / `framestats`，确认到底卡在哪一层（物理 90 已证，问题几乎必然在渲染票）。
2. **运行时、可撤销、无需改镜像**：`adb shell cmd game set --fps 90 <pkg>`（AOSP game mode API，重启即失效、不写分区、不碰反作弊）。只有在第 1 步确认"票=60 且应用不自己申请帧率"时才值得试；不保证所有游戏生效。
3. **不要**用 `setprop` 改 `ro.*`（不可写）；不要改 dtbo 加 60 Hz timing（未审时序 + DSC 失配）；不要超频/改温控。
4. 若要长期改善，正确做法是**应用侧**申请 `Surface.setFrameRate(90, ...)` 或系统侧按游戏名单下发帧率票——这属于 ROM 侧设计决策，需单独评审，不在本任务授权内。

---

## 7. 复核命令

```powershell
python -B E:\rom\work\tb331fc-90fps-research\check.py
```
输出全部落盘到 `CHECK-OUTPUT.txt`；脚本只读，不写本目录之外任何文件。
