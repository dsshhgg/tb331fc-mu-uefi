# TB331FC OTG 供电 + Type-C 通路切换 · 移植报告

- 设备：Lenovo 小新 Pad 2024 **TB331FC**（`khaje` / **SM6225-AD**，骁龙 685）
- 目标：UEFI 下让 USB-C 口进入 **host（OTG 5V）** 状态，使 Windows 安装时键盘/鼠标/U 盘可用
- 参考实现：`topaz-woa/uefi/TopazOtgDxe`（同 SoC 家族 SM6225，Redmi Note 12 4G）
- 本机取证设备：adb `<device-serial>`，KSU root，原厂 ZUI 16.0.544（A14 / SDK 34）
- 产出位置：`E:\rom\work\woa\otg-driver\`
- 日期：2026-11-24

---

## 0. 一句话结论

**能移植，而且已经编译通过并装进 FV。** 但和 topaz 的 `bq2589x` 路线**不是改几个常量**：TB331FC 的 OTG 是
**三颗芯片串起来**（SC89601D 升压 → FSA4480 模拟开关 → RT1711H CC 角色），且三者分别在**三条不同的 GENI I2C 总线**上；
topaz 只有一颗 bq2589x 且与 TCPC 同总线。GENI polled-FIFO 那一套可以原样复用（同 SoC、同寄存器布局），
换的是基址表、引脚/时钟表和一整套寄存器语义。

已编译：`Tb331fcOtgDxe.efi` 21,504 B，GUID `3C7E1A54-…` 已出现在 `FVMAIN.Fv`，`Mu-tb331fc.img` 由 1,234,944 → 1,239,040 B。
**未上机验证**（本任务边界：不刷机）。最后一次构建 2026-11-24 20:05，`artifacts/` 内为该次产物。

---

## 1. 硬件差异清单

### 1.1 三颗芯片、三条总线（这是与 topaz 最大的结构差异）

| 器件 | 7-bit 地址 | **所在 SE / I2C 总线** | 引脚 | 作用 |
|---|---|---|---|---|
| **SC89601D master** | `0x6B` | **SE2** `0x04A88000` / i2c-1 | GPIO **6/7**（qup2） | 主充 + **升压 = OTG 5V 来源** |
| **SC89601D slave** | `0x6B` | **SE1** `0x04A84000` / i2c-0 | GPIO **4/5**（qup1） | 主从双充的从机（并联充电） |
| **FSA4480** | `0x42` | **SE1** `0x04A84000` / i2c-0 | 同上 | **D+/D- 模拟开关**（USB2 通断） |
| **RT1711H** | `0x4E` | **SE5** `0x04A94000` / i2c-2 | GPIO **14/15**（qup5） | Type-C **CC 角色**（Rp=host） |
| AW35615 | `0x22` | SE5 / i2c-2 | 同上 | 第二颗 TCPC，DT 里 `status=okay` 但**不是**本口的主 TCPC（rt1711h 才是，`intr_gpio` 同一个 GPIO 93） |
| mm8013c10 | `0x55` | SE2 / i2c-1 | — | 电量计（与本任务无关） |
| PM8008 / AW883xx / SN-NCI / 背光 | 0x08,0x09 / 0x34,0x35 / 0x28 / 0x11 | SE1 / i2c-0 | — | 同总线邻居，**不要碰** |

> topaz 是 `bq2589x@0x6A` 与 `rt1711h@0x4E` **同在 SE1**，只需要开一条总线；TB331FC 必须**顺序切换到三条 SE**
> （同一时刻只有一个 SE 有效，这是我驱动里 `GeniOpen(index)` 反复调用的原因）。

### 1.2 寄存器级对照（必须改的常量）

下表左列是 topaz `TopazOtgDxe.c` 的做法，右列是 TB331FC 实测/反编译得到的值。

| 功能 | topaz（bq2589x） | TB331FC（SC89601D） | 证据 |
|---|---|---|---|
| OTG 使能 | `REG 0x03 bit5` `OTG_CONFIG`（`:655`） | **`REG 0x01 bit5`** | `sc8960x_set_otg` 反编译：字段指针 `[+64]`=F5=`0x01[5]` |
| 充电使能 | 同 `0x03` 其它位 | **`REG 0x01 bit4`**，与 OTG **互斥**（`set_otg` 同时写 `bit5=EN`、`bit4=!EN`） | 同上 `[+72]`=F6=`0x01[4]` |
| 看门狗 | `REG 0x07[5:4]`（`:649` 清 0x30） | **`REG 0x05[5:4]`** | DT `sc8960x,wdt-timer=0` ↔ `parse_dt` 表项 → F17 |
| VBUS 状态 | `REG 0x0B[7:5]` `VBUS_STAT`（`:660,664`） | **`REG 0x0A bit7` `VBUS_GD`** | 见 §5.2 证明 |
| 升压电压 | 无（bq2589x 固定） | `REG 0x06[5:4]` + `REG 0x0D[2:1]`，源值 DT `vboost=0x0C` | DT ↔ `hw_init` 计算 |
| 升压限流 | topaz **未设置**（依赖 bq2589x 默认，`:620-666` 不碰 0x02） | **`REG 0x02 bit7`**（DT `iboost=1`） | F9 = `0x02[7]`，`set_boost_ilmt` 写它 |
| 故障寄存器 | `REG 0x0C`（读两次清） | 未使用（本次不做故障上报） | — |
| D+/D- 通路 | **无开关，直连** | **FSA4480**：`0x05=0x18`、`0x04=0x98` | Linux `fsa4480.c` 寄存器表 |
| Type-C CC | `rt1711h` 同总线，只读日志（`:645`） | **必须写** `RT1711H 0x1A = 0x05`（Rp default） | `tcpci_rt1711h.c` 的 `start_drp_toggling` RP/CC 位域 |
| I2C 引脚 | GPIO4/5，func `qup1`（`:57-59`） | 主充 6/7 `qup2`；FSA+从充 4/5 `qup1`；TCPC 14/15 `qup5` | DT `pinctrl@400000/qupv3_seN_i2c_pins` |
| TLMM 基址 | `0x00400000 + 0x00100000 + pin*0x1000`（`:55-56`） | **完全一致**（三 tile：south/east/west，我们用的脚全在 WEST） | `pinctrl-sm6225.c` `PINGROUP(4, WEST, qup1…)` |
| GCC | `GCC_QUP_VOTE=0x7900C`，comm bits 6..9 | **一致**；每 SE 一个 vote bit | `gcc-sm6225.c` |
| SE1 时钟 | `halt 0x1F274 / rcg 0x1F278 / bit11` | **一致** | 同上 |
| SE2 时钟 | （topaz 当触摸用）`0x1F3A4 / 0x1F3A8 / bit12` | 用于**主充** | 同上 |
| SE5 时钟 | 未使用 | `halt 0x1F734 / rcg 0x1F738 / **bit15**` | 同上 |
| 关机前清 OTG | poweroff 分支里清 `0x03 bit5`（`:592-594`） | 同思路需清 `0x01 bit5`，**本驱动未接线**（没有菜单） | — |

### 1.3 DT 拿到的 SC89601D 配置（原样，供对照）

主充（i2c-1 `0x6b`）：`vboost=0x0c` `iboost=1` `wdt-timer=0` `vbat-volt=0x54` `vsys-min=5` `vac-ovp=3`
`en-termination=1` `charge-timer=1` `itermination=2` `ipre-chg=2` `vindpm-track=0` `auto-dpdm-en=0`
`pfm-dis=0` `top-off-timer=0` `vbat-low-otg=0` `ntc-pin-dis=1`，`intr_gpio = GPIO 36`。

从充（i2c-0 `0x6b`）：与主充基本相同，差异 `vindpm-track=1` `vrechg-volt=0`，
另有 **`ce_gpio = GPIO 75`**、`intr_gpio = GPIO 84`。

> 也就是说：**从充有 CE 脚、主充没有**。主充靠寄存器使能，从充的 CE 由内核驱动拉高。

---

## 2. 驱动实现方案

### 2.1 文件与函数（`Platforms/Lenovo/tb331fcPkg/Drivers/Tb331fcOtgDxe/`）

| 文件 | 行 | 内容 |
|---|---|---|
| `Tb331fcOtgDxe.c` | 1-40 | 头注释：三芯片拓扑 + 寄存器事实 + 顺序约束 |
| | 53-79 | `mLog`/`LogAdd`：RELEASE 下 DEBUG 被裁掉，日志另存内存（沿用 topaz 思路，`:35-51`） |
| | 83-93 | TLMM / GCC 常量（基址 `0x00400000`、WEST `+0x00100000`、vote `0x7900C`） |
| | 98-104 | **`gTb331fcSe[]`：三条 SE 的基址/时钟/引脚/功能号**（topaz 只有两条且用途不同） |
| | 155-306 | GENI 寄存器表 + `GeniCancel` / `GeniWaitDone` / `GeniI2cWrite` / `GeniI2cRead` / `ClocksOn` / `GeniInit` —— **从 `TopazOtgDxe.c:57-190,308` 原样复用**，只把 `mSeBase` 改成可切换 |
| | 397-427 | `GeniOpen(index)`：先 mux 引脚、再投票时钟、再 `GeniInit`；**topaz 的 `:309-314` 只有单 SE 版本** |
| | 431-489 | `RegRead` / `RegWrite` / `RegUpdate`（读-改-写，带旧值回传，供回滚） |
| | 493-542 | 设备地址 + 全部寄存器位定义（每条都注明出处） |
| | 554-597 | `ScProbe`：连续 3 次读 `0x01`，`0xFF` 视为浮空/不在位 |
| | 600-742 | **`ScOtgEnable`：OTG 使能 5 步序列 + 校验 + 回滚**（核心） |
| | 745-801 | `FsaUsbPathOn`：先 `0x05=0x18` 再 `0x04=0x98`，回读校验 |
| | 804-869 | `TcpciSetSourceRole`：VID/PID 双重校验后写 `0x1A=0x05` |
| | 873-… | `Tb331fcOtgEntry`：串联 + 失败即撤销升压 |

### 2.2 SC89601D 的 OTG 使能序列（安全切到 5V）

```
① ScProbe                     读 0x01 三次，0xFF = 不在位 → 直接退出（不动任何寄存器）
② VBUS 门禁                   读 0x0A；bit7(VBUS_GD)=1 → 外部已在供 VBUS，拒绝开 OTG，仅记日志
③ 关看门狗                    0x05[5:4] = 00      （DT wdt-timer=0；否则芯片若干十秒后自复位）
④ 升压电压                    0x06[5:4] = 2；0x0D[2:1] = 2      （由 DT vboost=0x0C 推出）
⑤ 升压限流                    0x02[7] = 1                       （DT iboost=1）
⑥ 从充停充                    切到 SE1，读改写 slave 0x01：bit4(充电使能)=0
⑦ 主充切换                    切回 SE2，写 master 0x01：bit5(OTG)=1 且 bit4(充电)=0（一次写入，不留"双开"窗口）
⑧ 等待                       100 ms（升压软启 + VBUS 建立）
⑨ 回读校验                    读 0x01：必须 bit5=1 且 bit4=0；否则判定失败
⑩ 失败回滚                    写回原始 0x01（充电恢复），若从充被改过也恢复
```

**为什么"外部 VBUS 存在就拒绝"**：`VBUS_GD` 表示连接器上已有外部电源。此时再开升压就是**两路对顶**。
用户真正需要的场景（USB-C 扩展坞 / OTG 转接头）本身不供 VBUS，`VBUS_GD` 读到 0，正常放行；
插充电器或自供电扩展坞才读到 1 —— 这种情况保持 sink 才是对的。
（如果想强行覆盖，把 `ScOtgEnable` 里那段 `if ((r0a & SC_STATUS_VBUS_GD) != 0)` 注释掉即可，位置见 `Tb331fcOtgDxe.c:634`。）

### 2.3 FSA4480 的 D+/D- 通路切换

FSA4480 复位后**所有开关断开**，SoC 的 D+/D- 根本没接到连接器 —— 只开升压会得到"有 5V、无数据"的死状态。序列（与 Linux `fsa4480_set()` 的 USB2 分支一致）：

```
0x05 SWITCH_SELECT = 0x18   (bits[4:3]=11 → USB 通路)
0x04 SWITCH_ENABLE = 0x98   (bit7=device enable, bits[4:3]=11 → USB enable)
回读 0x04 必须等于 0x98，否则写 0x00 关闭并判失败
```

USB2 与 CC 方向无关（只有 SuperSpeed 才需要翻 lane），所以**不需要 orientation**，固定值即可。

### 2.4 RT1711H（Type-C 角色）

```
读 0x00/0x01 = VID，0x02/0x03 = PID
两者都等于 0x29CF/0x1711 才继续（否则说明不是这颗片，跳过，不动它）
读 0x1A，若 [3:0] == 0x05 已是对的就跳过
写 0x1A = 0x05   (bits[7:6]=00 Rp default USB，bits[3:2]=01 CC1=Rp，bits[1:0]=01 CC2=Rp)
```

不写这一步，扩展坞在 CC 上看不到 Rp 终接，**即使 VBUS 有 5V 也不会 attach**。

### 2.5 超时与失败回滚

| 环节 | 超时/重试 | 失败后果 |
|---|---|---|
| 单次 I2C 事务 | `GeniWaitDone` 20000 µs 轮询；NACK→`EFI_NOT_FOUND`，其它错→`EFI_DEVICE_ERROR`，无完成→`EFI_TIMEOUT` 并 cancel/abort | 上层按错误处理 |
| 充电 IC 在位探测 | 3 次 × 5 ms 间隔 | 直接退出，**不写任何寄存器** |
| OTG 写入校验 | 100 ms 后回读一次 | 回滚到原始 `0x01`（充电恢复） |
| FSA4480 | 写入后回读 | 关 FSA（写 0x00）**并撤销 OTG 升压**（避免"有压无数据"） |
| RT1711H | VID/PID 不符即跳过 | 仅日志，不影响其它两步 |

任何路径都 `return EFI_SUCCESS`（不阻断启动），错误只进日志缓冲 + `DEBUG`。

---

## 3. 时序表

| # | 动作 | 访问 | 寄存器/值 | 之后等待 | 失败处理 |
|---|---|---|---|---|---|
| 1 | mux GPIO6/7 → qup2，2 mA，无偏置 | TLMM `0x00506000/0x00507000` | `0x08` | — | — |
| 2 | 投 GCC vote（wrapper bits6-9 + bit12） | `0x0147900C` | OR `0x00000FC0`\|`1<<12` | 轮询 CBCR bit31 清 | 记日志继续 |
| 3 | SE2 初始化（FIFO、100 kHz、8bpw） | `0x04A88000` | 见 `GeniInit` | ~1 ms | 返回 `EFI_UNSUPPORTED` |
| 4 | 探测充电 IC | SE2 `0x6B` reg `0x01` | 读 | 3×5 ms | 退出 |
| 5 | **VBUS 门禁** | SE2 `0x6B` reg `0x0A` | bit7 | — | 读到 1 → 拒绝并退出 |
| 6 | 关看门狗 | reg `0x05` | `[5:4]=0` | — | 退出 |
| 7 | 升压电压 | reg `0x06` / `0x0D` | `0x2?` / `0x04` | — | 退出 |
| 8 | 升压限流 | reg `0x02` | `bit7=1` | — | 退出 |
| 9 | mux GPIO4/5 → qup1 + SE1 初始化 | — | `0x04` | — | 记为非致命 |
| 10 | 从充停充 | SE1 `0x6B` reg `0x01` | `bit4=0` | — | 非致命（仅日志） |
| 11 | mux GPIO6/7 + SE2 重开 | — | — | — | 退出（此时尚未升压） |
| 12 | **主充切 OTG** | reg `0x01` | `bit5=1, bit4=0` | **100 ms** | 回滚 |
| 13 | 回读校验 | reg `0x01` | 必须 `0x2?` | — | 回滚 |
| 14 | FSA4480 通路 | SE1 `0x42` `0x05`,`0x04` | `0x18`,`0x98` | 各 1 次写 | 关 FSA + **撤销升压** |
| 15 | RT1711H 角色 | SE5 `0x4E` `0x1A` | `0x05` | 1 ms | 仅日志 |

总时长上限约 3 次探测重试 × 5 ms + 100 ms 校验等待 + 十余次 I2C 事务（100 kHz 下每字节 ~90 µs），**< 200 ms**。

---

## 4. 已改动文件 / 接线

| 文件 | 改动 |
|---|---|
| `Drivers/Tb331fcOtgDxe/Tb331fcOtgDxe.c` | 新增（915 行） |
| `Drivers/Tb331fcOtgDxe/Tb331fcOtg.h` | 新增（SE 描述结构 + 原型） |
| `Drivers/Tb331fcOtgDxe/Tb331fcOtgDxe.inf` | 新增（`DXE_DRIVER`，`Depex TRUE`，GUID `3C7E1A54-9B2D-4E61-8F03-5A6D2C4B9E17`） |
| `Include/DXE.inc:69` | `+ INF tb331fcPkg/Drivers/Tb331fcOtgDxe/Tb331fcOtgDxe.inf`，插在 **`UsbPwrCtrlDxe.inf` 之后、`AdcDxe` 之前**，即 `UsbfnDwc3Dxe`/`XhciDxe` **之前**（把 VBUS 提前建立） |
| `tb331fc.dsc`（`[Components]` 末尾） | `+ tb331fcPkg/Drivers/Tb331fcOtgDxe/Tb331fcOtgDxe.inf` |

`Silicon/` 下一行未动。补丁：`patch/tb331fc-otg-wiring.patch`。

---

## 5. 证据链（为什么不是盲改）

### 5.1 SC89601D 寄存器映射怎么来的

1. 设备上拉取 **`/vendor/lib/modules/sc8960x_charger.ko`**（212,320 B，符号表完整未 strip）。
2. `sc8960x_reg_fields` @ `.rodata+0x2658`，**73 × `struct reg_field`**（`{reg,lsb,msb,id_size,id_offset}`，20 B/条），
   逐条解出 `REG/LSB/MSB` —— 全表见 `evidence_module.txt`。
3. `sc8960x_set_otg` 反编译：函数取 `[struct+64]` 与 `[struct+72]` 两个 field 指针，
   分别写 `enable` 与 `!enable`；而 field 指针在 probe 里按 `24 + 8*i` 顺序存放
   （首个 `devm_regmap_field_alloc` 用 `.rodata+0x2658` = F0，循环从 `.rodata+0x266c` 起、stride `0x14`），
   由此 `+64 → F5 = REG 0x01[5]`、`+72 → F6 = REG 0x01[4]`。
4. `sc8960x_parse_dt` 把 21 个 DT 属性与结构体偏移 `0x260..0x2b0` 一一对应（`adrp/add` 重定位 addend 是**十六进制**，
   解析字符串后即可对齐），再与 `hw_init` 里 `(字段号, 值来源)` 配对表交叉验证 → 得到
   `wdt-timer → F17 = 0x05[5:4]`、`vboost → F23 = 0x06[5:4]`（低位另走 F61 = `0x0D[2:1]`）、
   `iboost → F9 = 0x02[7]`。完整表见 `evidence_module.txt`。

### 5.2 `VBUS_GD = 0x0A bit7` 的证明（三重独立）

- 字符串 `read VBUS_GD failed` 位于 `.rodata+0x535`，只被 **0x5e54/0x5e5c** 引用 → 落在
  `sc8960x_get_charge_stat`（0x5d9c）内；
- 该函数**第一条**读取就是 field 指针 `[x20+360]`，`(360-24)/8 = F42 = REG 0x0A[7]`；
- 同一条读取的另一错误分支打印 `sc8960x read field %d fail` 且立即数 `w2 = 0x2a = 42` —— 字段号自证。
- 语义侧：该值为 0 时函数直接返回"未充电"状态；非 0 才去读 `CHG_STAT`（F33 = `0x08[4:3]`，
  报错串 `read CHG_STAT failed`）。即"先看有没有 VBUS，再看充到哪一步"。

### 5.3 FSA4480 / RT1711H

- FSA4480：`linux-tb331fc/drivers/usb/typec/mux/fsa4480.c` 的宏表 —— `0x04 SWITCH_ENABLE`
  （`BIT(7)` device、`GENMASK(4,3)` USB）、`0x05 SWITCH_SELECT`（`SEL_USB = GENMASK(4,3)`）。
- RT1711H：`tcpci_rt1711h.c:213-253` 的 `rt1711h_start_drp_toggling()` ——
  Rp 分支写 `RP_VAL << 6 | CC1=Rp | CC2=Rp`，Rd 分支写 `CC_RD/CC_RD`；
  `TCPC_ROLE_CTRL = 0x1A` 由厂商模块 `tcpc_rt1711h.ko` 的寄存器描述表 `.data+0x3b8` 首字段 `0x1a` 直接确认。

### 5.4 引脚与时钟

- `pinctrl-sm6225.c:760-771`：`PINGROUP(4|5, WEST, qup1…)`、`(6|7, WEST, qup2…)`、`(14|15, WEST, qup5…)`
  → 全部在 **WEST tile**，基址 `0x00400000 + 0x00100000`（DT `pinctrl@400000 reg=<0x00400000 0x00C00000>`，覆盖到 `0x1000000`）。
- DT `qupv3_seN_i2c_active`：`function=qupN`、`drive-strength=2`、`bias-disable` → 写 `func<<2`。
- `gcc-sm6225.c`：SE1/SE2/SE5 的 `halt_reg`/`cmd_rcgr`/`enable_mask`（见 §1.2 表），与 topaz 对 SE1 的取值完全一致 —— 同一颗 SoC，可以复用。

### 5.5 现场寄存器（只读）

`/sys/kernel/debug/regmap/1-006b/registers`（master）：`0x00 = 0x0e`；
`0-006b`（slave）：`0x00 = 0x0a`。
两个 regmap 的 `max_register` 都是 0，所以只有 `0x00` 可读 —— **这也是为什么必须靠 `.ko` 反编译**取全表。
另外 `usb/online=1`、`usb/present=1`、`voltage_now=4,635,822 µV`，即取证时**正插着充电器**（这也是
`VBUS_GD` 门禁逻辑的现实场景）。

> 取证动作全部只读：读 DT、读 sysfs、`mount -t debugfs`（为了拿 regmap dump）、`adb pull` 模块文件。
> **没有向任何充电器/FSA/TCPC 寄存器写过值**，设备状态未被改变。

---

## 6. 编译验证

```bash
wsl -d ub -u root
cd /root/woa/uefi-tb128fu
python3 build_uefi.py -d tb331fc -r RELEASE
```

结果（2026-11-24 19:56）：

| 项 | 值 |
|---|---|
| 返回码 | **0x00000000**，`PROGRESS - Success`，21 s |
| 编译告警 | 无（`-Wall -Werror` 通过） |
| 产物 | `Build/tb331fcPkg/RELEASE_CLANGPDB/AARCH64/Tb331fcOtgDxe.efi` **21,504 B** |
| FFS | `FV/Ffs/3C7E1A54-9B2D-4E61-8F03-5A6D2C4B9E17*`（含 `.dpx`＝Depex TRUE、`.pe32`、`.ui`） |
| 装入 FV | `FVMAIN.Fv` 中该 GUID 出现 **1** 次 |
| 整机镜像 | `Mu-tb331fc.img` 1,234,944 → **1,239,040 B**（+4,096，LZMA 后） |
| 后置校验 | `0049 Images Verified` |

⚠️ **FVMAIN 已 99% 满（5,629,888 / 5,632,000，仅剩 2,112 B）**。本次刚好塞进去了，
但**下一个驱动会溢出**；再往里加东西前要先改 `tb331fc.fdf` 里 `FVMAIN` 的尺寸。

---

## 7. 回滚

改前备份在 WSL：`/root/woa/backup_tb331fc_pkg_20261124/`（`Include/` + `tb331fc.dsc`）。
该包在 git 里原本是干净的（`git status --porcelain` 无输出）。

```bash
cd /root/woa/uefi-tb128fu
cp -a /root/woa/backup_tb331fc_pkg_20261124/Include Platforms/Lenovo/tb331fcPkg/
cp -a /root/woa/backup_tb331fc_pkg_20261124/tb331fc.dsc Platforms/Lenovo/tb331fcPkg/
rm -rf Platforms/Lenovo/tb331fcPkg/Drivers/Tb331fcOtgDxe
python3 build_uefi.py -d tb331fc -r RELEASE
```

或直接 `git checkout -- Platforms/Lenovo/tb331fcPkg`（仅当该包无其它未提交改动）。
本任务**没有刷机、没有动设备镜像分区**；`Mu-tb331fc.img` 只是重新生成了文件。

---

## 8. 风险与「必须实测确认」清单

驱动已按证据写死，但下面 9 项**只在纸面闭合**，上机必须验。每项都给了测量方法。

| # | 待确认 | 为什么不确定 | 怎么测（不改代码） |
|---|---|---|---|
| 1 | **`0x01 bit5` 真能拉起 5V** | 来自 `set_otg` 反编译，未经硬件验证 | 刷 UEFI 后**用 USB 电流表**（或带电流显示的 C 口线）看 VBUS 5V / 是否有 ~100 mA；无表则插 U 盘看是否枚举 |
| 2 | **`0x01 bit4` 是充电使能且必须清** | 同上 | Android 侧插充电器时用 `debugfs` 读不到（`max_register=0`），只能靠行为：若清 bit4 后整机不再充电即为正确 |
| 3 | **`VBUS_GD = 0x0A[7]`** | 反编译+字符串+字段号三重印证，仍非实测 | Android 下插/拔充电器，用一段**只读**内核模块或 `i2c-pmic` 侧读 `0x0A`；或看 UEFI 日志里 `pre: cfg1=.. status=..` 是否随插拔变化（`status` 最高位） |
| 4 | **升压电压编码** `0x06[5:4]=2`+`0x0D[2:1]=2` ⇒ 5.0V？ | 由 DT `vboost=0x0C` 反推，`0x0C`→V 的映射表无 datasheet | 上机量 VBUS 实际电压；若不是 5.0V，按 datasheet 的 VBOOST 真值表改 `SC_VBOOST_VALUE`（`Tb331fcOtgDxe.c:521`） |
| 5 | **`wdt-timer=0` ⇒ 看门狗真禁用** | DT 值 0 与"字段 00=禁用"是推断 | 开 OTG 后**静置 2 分钟以上**再插 U 盘；若几十秒后失效能立刻复现，则说明 WDT 没关（需查 `0x05[5:4]` 真实编码） |
| 6 | **从充停充是否必要/是否影响 boost** | `double_charger_logic` 在厂商驱动里，语义未完全展开 | 两个变体各测一次：保留/去掉 `ScOtgEnable` 里 slave 那一步（`Tb331fcOtgDxe.c:675-686`），看 5V 是否更稳 |
| 7 | **FSA4480 无需 orientation** | 依 Linux USB2 分支，DM/DP 方向未实测 | 插 U 盘；若设备管理器认到"未知设备"而非正常枚举，试着把 `FSA_SW_SEL_USB` 改成 `0x30`（反向）再测 |
| 8 | **RT1711H `0x1A=0x05` 足够** | TCPCI 标准值，但本口 `role_def=5`（DRP）来自 DT | 读 `/sys/class/typec/port0/data_role`；更直接的是插扩展坞后看 CC 是否 attach。若 attach 失败，试 `0x1A=0x07`（DRP 切换） |
| 9 | **`0x92 = 0x71` magic 未实现** | 厂商 `hw_init` 每次启动都写它，用途未明（疑似解锁保护区） | 若 1/5/6 都正常则不需要；若 OTG 开关无效，**优先补这一条**（`RegWrite(SC_ADDR, 0x92, 0x71)` 放在 §2.2 第③步之前） |

补充两条工程风险：

- **DXE 顺序**：`Tb331fcOtgDxe` 排在 `UsbPwrCtrlDxe` 之后、`UsbfnDwc3Dxe`/`XhciDxe` 之前。
  若实测发现 `UsbfnDwc3Dxe` 把 dwc3 又拽回 device 模式（表现为 U 盘不认），把 INF 移到
  `XhciDxe`/`UsbBusDxe` **之后**（topaz 就是放在 `UsbConfigDxe` 之后），或加一个 `ReadyToBoot` 回调重放 §2.2。
- **关机自启**：topaz 在 poweroff 前清 OTG，否则 VBUS 残留会让 PMIC 认为"插着线"而自动开机
  （`TopazOtgDxe.c:588-599`）。本驱动没有菜单入口，**未实现该清理**；等接入 BDS/WinRE 菜单时按
  `0x01 bit5=0, bit4=1` 补上。

---

## 9. 交付物清单

```
E:\rom\work\woa\otg-driver\
├─ REPORT.md                      ← 本文
├─ patch\
│  ├─ tb331fc-otg-wiring.patch    ← DXE.inc + dsc 两处接线改动（unified diff）
│  └─ tree\Platforms\Lenovo\tb331fcPkg\
│     ├─ Drivers\Tb331fcOtgDxe\{Tb331fcOtgDxe.c, Tb331fcOtgDxe.inf, Tb331fcOtg.h}
│     ├─ Include\DXE.inc          ← 已接线版本
│     └─ tb331fc.dsc              ← 已接线版本
├─ artifacts\
│  ├─ Tb331fcOtgDxe.efi           ← 编译产物（21,504 B）
│  ├─ Tb331fcOtgDxe.map
│  └─ Mu-tb331fc.img              ← 重新生成的整机 UEFI 镜像（1,239,040 B）
├─ evidence_device.txt            ← 设备 DT / 引脚 / 现场寄存器（只读取证）
├─ evidence_module.txt            ← .ko 反编译得到的 field 表 / DT→寄存器映射 / 时钟表
└─ _ref\                          ← 参考实现 TopazOtgDxe 源码 + topaz 补丁 + 4 个厂商 .ko
```

参考实现：`_ref/TopazOtgDxe/`（完整模块目录，主文件 `TopazOtgDxe.c` 667 行 + `TopazOtg.h` + `.inf` +
`WinRe.c`/`AbSlot.c` 等同 INF 的兄弟文件），`_ref/topaz-patches/`（含 `mu-topazotg.diff` 即 topaz 的接线方式），
厂商模块：`_ref/ko/{sc8960x_charger,upm6910_charger,fsa4480-i2c,tcpc_rt1711h}.ko`。
`_scratch/` 是取证/反编译用的一次性脚本与反汇编中间产物（`_out/hw_init.txt`、`_out/parse_dt.txt` 等），
非交付内容，保留以便复核。