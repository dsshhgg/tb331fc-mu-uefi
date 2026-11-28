# Lenovo Xiaoxin Pad 2024 (`TB331FC`) — UEFI Bringup Agent Skill

这是一套经过 **联想小新 Pad 2024（`TB331FC` / Snapdragon 685 4G `SM6225-AD`）实机验证** 的 AI Agent Skill，完整封装了从原厂 `xbl.elf` 提取驱动、打补丁、编译 `Mu-Silicium` UEFI、打包未压缩 GKI v4 `boot_b.img` 到实机排坑的全部经验与工具脚本。

## 目录结构
```text
lenovo-tb331fc-uefi-skill/
├── SKILL.md                                        # Agent 技能主指令（触发条件、安全红线、完整流程）
├── README.md                                       # 给朋友看的安装与使用说明
├── scripts/
│   └── tb331fc_uefi_tool.py                        # 统一 CLI 工具（extract-xbl / apply-quirks / pack-v4 / verify-v4）
└── references/
    ├── 01-hardware-memory-map.md                   # 实机校验过的内存表、分辨率(1200x2000)与 UFS LUN 布局
    ├── 02-six-hardware-pitfalls-and-fixes.md       # 6 个实机踩坑与精准修复方案（含反汇编证据）
    └── Boot-Manager.patch                          # 电源键(0x0102)映射为确认键的 CRLF 安全补丁
```

## 如何给 AI Agent 安装这个 Skill
把整个 `lenovo-tb331fc-uefi-skill` 文件夹复制到对应工具的 skills 目录即可：
- **Antigravity**: `~/.gemini/config/skills/lenovo-tb331fc-uefi-skill/`（或项目内 `.agents/skills/`）
- **Claude Code**: `~/.claude/skills/lenovo-tb331fc-uefi-skill/`（或项目内 `.claude/skills/`）
- **Codex**: `~/.agents/skills/lenovo-tb331fc-uefi-skill/`
- **Gemini CLI**: `~/.gemini/skills/lenovo-tb331fc-uefi-skill/`

安装后，直接对 AI 说：
> “帮我用 `lenovo-tb331fc-uefi-bringup` 技能为 TB331FC 编译 UEFI（或往 UEFI 菜单里加入 UEFI Shell / 打包新的 boot_b.img）”

## 实机刷写与回退速查（严格仅刷 Slot B）
> **切勿刷写 `boot_a` / `vendor_boot_a`！** 始终保留 Slot A 原厂系统兜底。

```bash
# 刷入 UEFI 到 Slot B 并启动
fastboot flash boot_b uefi_boot_b.img
fastboot --set-active=b
fastboot reboot

# 随时切回 Slot A 原厂 Android / HyperOS
fastboot --set-active=a
fastboot reboot
```

- **进菜单方式**：看到 **14 Si Project Silicium Logo** 时按一下 **音量加**。
- **菜单操作**：**音量加 / 音量减** 移动光标，**短按电源键** 确认。
