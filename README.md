# 终末旅行（End Journey）

> PC 端 2D **生存经营 + Roguelike** — 设计文档 + 可玩原型

大战灭绝了人类，地下据点也已覆灭，唯有「昆仑」勘探程序仍在向地表派遣克隆人。你是地表 **唯一的人类**，驾驶车辆在废墟中向上，为早已无人接收的终止信号而战。

| 项目 | 说明 |
|------|------|
| **类型** | 生存经营 + Roguelike |
| **呈现** | 2D 平面 |
| **平台** | PC（单人） |
| **引擎** | Godot 4.6 + GDScript |
| **核心体验** | 紧张生存 · 孤独旅途叙事 · 反战主题 |

---

## 快速开始

### 运行游戏

1. 安装 [Godot 4.6](https://godotengine.org/)（GL Compatibility 即可）
2. 用 Godot 打开 **`game/project.godot`**
3. 按 **F5** 运行；主场景为 `scenes/menu/main_menu.tscn`

> **拉取新资源后先重新导入 / After pulling new assets, re-import first：** 若不经编辑器直接用命令行运行（`godot --path game`），新增的图片/音频不会自动导入，运行时会报 `res://.godot/imported/*.ctex` 找不到（例如夜间塔防的烘焙贴图）。先执行一次：
>
> ```bash
> godot --headless --path game --import
> ```
>
> 用编辑器打开工程时会自动导入，无需此步。

### 导出可执行文件（可选）

Windows 导出包不在 Git 仓库中（根目录 `.gitignore` 忽略了 `*.exe` / `*.pck` / `*.mp4`）。可用 Godot 4.6 打开 `game/project.godot`，按 `game/export_presets.cfg` 导出后再本地试玩。

### PR 自动检查

创建、更新或重新打开 PR 时，[GitHub Actions](.github/workflows/pr-checks.yml) 会并行运行 pytest 和数据校验。可在仓库根目录用 Python 3.12 复现。

```bash
python -m pip install pytest==8.4.2
python -m pytest -q
python tools/validate_data.py
```

数据校验只依赖 Python 标准库，检查 `game/data/` 下的 JSON 格式、重复键、剧情与对话引用、塔防波次中的敌人和数量。

Godot 无头检查默认关闭。在 GitHub 仓库 **Settings → Secrets and variables → Actions → Variables** 中添加仓库变量 `ENABLE_GODOT_CHECKS`，值设为 `true` 即可启用。Godot 4.6.3 会先导入资源，启动主场景两帧，再用独立的存档目录逐个运行 `game/tools/*_checks.gd`。

### 基本操作

详见 [docs/dev/游戏快速上手指南.md](./docs/dev/游戏快速上手指南.md)。简要：

- **WASD**：驾驶 / 室内步行
- **E**：下车进入建筑、交互
- **傍晚 F**：进入夜晚塔防布防
- 靠近物品自动拾取；搜集零件修复电梯，逐层向上

---

## 游戏简介

**终末旅行**是一款单人 PC 游戏。每局从零开始，玩家选择**难度**与**分队**获得开局加成，驾驶燃料有限的车辆在战后城市中探索、搜集资源并抵御威胁，以车辆为夜间据点。修复电梯逐层向上攀登，抵达顶层昆仑控制中心即为本局通关；失败则重来，新的克隆人再次出发。跨局在终端累积 NPC 遭遇情报，拼齐真相后可进入三选一终局。

### 核心循环

| 时段 | 玩家行为 |
|------|----------|
| **白天 / 傍晚** | 驾驶探索、下车搜集资源、遭遇智能机器 NPC 与剧情事件 |
| **夜晚** | 回车停泊，进入实时俯视角塔防，部署 7 种防御设施抵御波次敌人 |
| **层间推进** | 搜集零件修复电梯 → 进入上一层（原型 **3 层**；完整设计目标 5 层） |

### 已实现原型（摘要）

- 主菜单、难度/分队选择、开场序章与新手教程
- 程序化世界地图 + 驾驶/步行双模式探索
- 资源、背包、燃料、昼夜循环
- 夜晚塔防：7 种设施、多种敌人、波次、能源调度、策反与指挥官 AI
- 多条 NPC 剧情线、勘探日记、跨局 Meta 存档
- 顶层通信终端与终局流程框架
- PC 导出配置（见 `game/export_presets.cfg`）

---

## 仓库结构

```
LastTour/
├── README.md                          # 本文件
├── 最终游戏报告.md                     # 课程交付：玩法与关键技术说明
├── game/                              # ★ Godot 可玩原型（工程根目录）
│   ├── project.godot
│   ├── scenes/                        # 场景（菜单、主玩法、塔防、UI）
│   ├── scripts/                       # GDScript 源码
│   ├── data/                          # JSON 配置（敌人、塔、波次、对话、剧情）
│   ├── assets/                        # 游戏内图像、音频、瓦片
│   ├── tools/                         # 美术资源导入脚本
│   └── docs/                          # 工程内开发笔记
├── docs/                              # 项目文档
│   ├── design/                        # 正式设计文档（概念 / 技术 / 建议书 / 规范）
│   └── dev/                           # 开发笔记、计划、上手指南
├── 剧情/                              # NPC 剧情脚本与设定
├── assets/                            # 仓库级参考图与原始素材
│   ├── *.png                          # 概念草图、界面参考
│   ├── prologue/                      # 序章原图
│   └── reference/                     # 道具 / 场景参考（供 game/tools 导入）
├── ideas/                             # 组员 brainstorm 与实验稿
│   ├── misaka/
│   └── qwer/
└── tools/                             # 仓库级辅助脚本
```

---

## 文档索引

### 课程与正式设计

| 文档 | 说明 |
|------|------|
| [最终游戏报告.md](./最终游戏报告.md) | **课程报告**：游戏内容与关键技术（含流场寻路、威胁图、指挥官 AI 等） |
| [docs/design/终末旅行 — 游戏概念设计文档.md](./docs/design/终末旅行%20—%20游戏概念设计文档.md) | 概念设计主文档 |
| [docs/design/终末旅行 — 技术设计说明书.md](./docs/design/终末旅行%20—%20技术设计说明书.md) | 技术设计说明书 |
| [docs/design/游戏开发建议书.md](./docs/design/游戏开发建议书.md) | 建议书：受众、技术、工期、风险、美术 |
| [docs/design/游戏文档要求.md](./docs/design/游戏文档要求.md) | 设计流程与各阶段文档要求 |

### 开发与上手

| 文档 | 说明 |
|------|------|
| [docs/dev/游戏快速上手指南.md](./docs/dev/游戏快速上手指南.md) | 操作与资源含义速查 |
| [docs/dev/todo list.md](./docs/dev/todo%20list.md) | 项目待办与交付清单 |
| [docs/dev/note.md](./docs/dev/note.md) | 早期设计笔记 |
| [game/docs/day_night_parallel.md](./game/docs/day_night_parallel.md) | 昼夜系统并行开发说明 |
| [game/docs/night_td_wave_design.md](./game/docs/night_td_wave_design.md) | 塔防波次设计笔记 |

---

## 技术概览

| 类别 | 选型 |
|------|------|
| 引擎 / 语言 | Godot 4.6 · GDScript |
| 数据驱动 | JSON（塔、敌人、波次、对话、剧情、物品） |
| 跨局存档 | `user://meta.json`（MetaManager） |
| 版本控制 | Git |

**塔防子系统亮点**（详见 [最终游戏报告.md §3.3](./最终游戏报告.md)）：

- **流场寻路 + 多源 Dijkstra**：大量敌人 O(1) 采样方向，优于逐单位 A*
- **威胁影响图**：火力场注入寻路代价，高难度敌人绕开炮塔
- **指挥官多流场 AI**：集结、攻坚、佯攻
- **空间哈希分离转向**：群体移动 O(n) 分散，避免长龙堆叠

---

## 项目进度

| 阶段 | 状态 |
|------|------|
| 概念设计文档 | ✅ 初稿 v5 |
| 游戏建议书 | ✅ |
| 技术设计说明书 | ✅ |
| 可玩原型 | ✅ `game/` 可运行、可导出 |
| 游戏报告 | ✅ |
| 演示视频 | ✅ 已制作；`*.mp4` 被 `.gitignore` 忽略，不在本仓库中 |

---

## 许可与说明

本仓库为**大二下学期游戏设计课程**相关的设计文档与可玩原型，仅供学习与课程项目使用。

如有问题或协作需求，请在仓库 Issue 中讨论，或联系项目维护者。
